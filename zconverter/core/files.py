"""Local files: which kind they are, and what's inside them (size, length, streams)."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from ..i18n import t
from . import images
from .paths import ffmpeg_exe

VIDEO_IN = set("mp4 m4v mov mkv webm avi wmv asf flv f4v mpg mpeg m2v vob ts mts m2ts 3gp 3g2 ogv mxf divx "
               "rm rmvb dv".split())
AUDIO_IN = set("mp3 m4a m4b m4r aac ogg oga opus flac wav aif aiff wma ac3 eac3 dts mp2 wv tta ape amr au caf "
               "mka spx tak mpc ra voc".split())
IMAGE_IN = set("jpg jpeg jfif png apng webp avif gif bmp dib tif tiff ico cur heic heif tga psd jp2 j2k jpx pcx "
               "ppm pgm pbm pnm dds icns qoi sgi xbm".split())
KINDS = ("video", "audio", "image")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class FileInfo:
    path: str
    kind: str                       # video | audio | image
    size: int = 0
    duration: float | None = None
    width: int = 0                  # as displayed (rotation and pixel shape applied)
    height: int = 0
    fps: float = 0.0
    sar: float = 1.0
    rate: int = 0                   # audio samples per second
    hdr: bool = False
    frames: int = 1                 # > 1 for animated images
    video: int | None = None        # ffmpeg stream indexes
    audio: int | None = None
    cover: int | None = None

    @property
    def ext(self) -> str:
        return Path(self.path).suffix.lower().lstrip(".")


def kind_of(path: str) -> str | None:
    ext = Path(path).suffix.lower().lstrip(".")
    for kind, exts in (("video", VIDEO_IN), ("audio", AUDIO_IN), ("image", IMAGE_IN)):
        if ext in exts:
            return kind
    return None


def expand(paths: list[str]) -> list[str]:
    """Supported files among paths; folders are searched with their subfolders."""
    out = []
    for p in map(Path, paths):
        found = sorted(f for f in p.rglob("*") if f.is_file()) if p.is_dir() else [p]
        out += [str(f) for f in found if kind_of(str(f))]
    return out


def inspect(path: str) -> FileInfo:
    kind = kind_of(path)
    if not kind:
        raise ValueError(t("Bu dosya türü desteklenmiyor."))
    info = FileInfo(path, kind, Path(path).stat().st_size)
    if kind == "image":
        if info.ext in images.HEIF:
            info.width, info.height = images.open_image(path).size
            return info
        try:
            with Image.open(path) as im:
                info.width, info.height = im.size
                info.frames = getattr(im, "n_frames", 1)
                if im.getexif().get(0x0112, 1) >= 5:  # stored sideways
                    info.width, info.height = info.height, info.width
        except (OSError, ValueError, SyntaxError) as e:
            raise ValueError(t("Dosya açılamadı. Bozuk olabilir.")) from e
        return info
    try:
        proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True, timeout=60,
                              stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise ValueError(t("Dosya açılamadı. Bozuk olabilir.")) from e
    _parse(info, proc.stderr.decode("utf-8", "replace"))
    if info.video is None and info.audio is None:
        raise ValueError(t("Dosya açılamadı. Bozuk olabilir."))
    if info.video is None:
        info.kind = "audio"  # e.g. an .mp4 or .webm that only holds sound
    return info


def _parse(info: FileInfo, text: str) -> None:
    if m := re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text):
        info.duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    # one block per stream: its own line plus the indented details under it
    for block in re.split(r"\n(?=\s*Stream #0:)", text)[1:]:
        m = re.match(r"\s*Stream #0:(\d+)[^\n]*?: (Video|Audio): ([^\n]*)", block)
        if not m:
            continue
        index, what, desc = int(m[1]), m[2], m[3]
        if what == "Audio":
            if info.audio is None:
                info.audio = index
                if r := re.search(r"(\d+) Hz", desc):
                    info.rate = int(r[1])
        elif "(attached pic)" in desc:
            info.cover = index
        elif info.video is None and (dim := re.search(r", (\d+)x(\d+)", desc)):
            info.video = index
            w, h = int(dim[1]), int(dim[2])
            if (s := re.search(r"SAR (\d+):(\d+)", desc)) and int(s[1]) and int(s[2]):
                info.sar = int(s[1]) / int(s[2])
            w = round(w * info.sar)
            if (r := re.search(r"rotation of (-?\d+)", block)) and abs(int(r[1])) % 180 == 90:
                w, h = h, w
            info.width, info.height = w, h
            if f := re.search(r"([\d.]+)(k?) (?:fps|tbr)", desc):
                info.fps = float(f[1]) * (1000 if f[2] else 1)
            info.hdr = "smpte2084" in desc or "arib-std-b67" in desc
    if info.kind == "audio":
        info.video = None
