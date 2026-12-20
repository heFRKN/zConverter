"""Convert local files: video, audio, animations, still frames and images. Everything runs on this
computer; the source file is never changed."""

import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..i18n import t
from . import files, images, media
from .downloader import Cancelled
from .paths import ffmpeg_exe

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ---------------------------------------------------------------- what can be made

VIDEO_CODECS = {  # container -> video codecs, default first
    "mp4": ["h264", "h265", "av1", "copy"],
    "mkv": ["h264", "h265", "av1", "vp9", "copy"],
    "webm": ["vp9", "vp8", "av1"],
    "mov": ["h264", "h265", "prores", "copy"],
    "avi": ["mpeg4", "h264"],
    "wmv": ["wmv2"],
    "m4v": ["h264", "h265"],
    "flv": ["h264"],
    "mpg": ["mpeg2"],
    "ts": ["h264", "h265", "mpeg2", "copy"],
    "ogv": ["theora"],
    "3gp": ["h264"],
}
CODEC_NAMES = {"h264": "H.264", "h265": "H.265 (HEVC)", "av1": "AV1", "vp9": "VP9", "vp8": "VP8",
               "prores": "ProRes", "mpeg4": "MPEG-4 (Xvid)", "mpeg2": "MPEG-2", "wmv2": "WMV", "theora": "Theora",
               "copy": "Kopyala (kayıpsız, hızlı)"}
AUDIO_FORMATS = ["mp3", "m4a", "wav", "flac", "ogg", "opus", "aac", "alac", "aiff", "wma", "m4r", "ac3", "mp2",
                 "wv", "caf", "au", "amr"]
PCM_FORMATS = {"wav", "aiff", "caf", "flac"}        # choose a bit depth
NO_BITRATE = PCM_FORMATS | {"alac", "wv", "au", "amr"}
ANIM_FORMATS = ["gif", "webp", "apng"]
FRAME_FORMATS = ["jpg", "png", "webp"]
QUALITIES = ("best", "high", "balanced", "small", "target")

_VIDEO_AUDIO = {"webm": "opus", "avi": "mp3", "wmv": "wma", "mpg": "mp2", "ogv": "ogg"}  # otherwise AAC
_QUALITY = {  # best, high, balanced, small
    "h264": (16, 20, 24, 29), "h265": (18, 23, 27, 32), "av1": (22, 28, 34, 42), "vp9": (20, 28, 34, 42),
    "vp8": (6, 12, 22, 34), "prores": (3, 2, 1, 0), "mpeg4": (2, 3, 5, 9), "wmv2": (2, 3, 5, 9),
    "mpeg2": (2, 3, 5, 9), "theora": (9, 8, 6, 4),
}
_RATES = {  # sample rates an encoder accepts, where that's restricted
    "opus": (8000, 16000, 24000, 48000), "mp3": (8000, 16000, 22050, 32000, 44100, 48000),
    "mp2": (16000, 22050, 32000, 44100, 48000), "ac3": (32000, 44100, 48000),
    "wma": (16000, 22050, 32000, 44100, 48000),
}
_MPEG2_FPS = {23.976: "24000/1001", 24: "24", 25: "25", 29.97: "30000/1001", 30: "30", 50: "50",
              59.94: "60000/1001", 60: "60"}  # the only rates MPEG-2 allows


class ConvertError(Exception):
    pass


@dataclass
class Options:
    fmt: str = "mp4"
    # video
    codec: str = "h264"
    vquality: str = "high"          # see QUALITIES
    target_mb: float = 10
    resolution: int = 0             # short side in px, 0 = keep; never enlarges
    fps: float = 0
    fit: str = "crop"               # crop | pad | blur: how a new aspect ratio is reached
    stabilize: bool = False
    deinterlace: bool = False
    denoise_video: bool = False
    mute: bool = False
    gpu: bool = False
    # animation / frames
    anim_width: int = 480
    every: float = 1                # seconds between frames; 0 = every frame
    # audio
    bitrate: int = 192
    sample_rate: int = 0
    channels: int = 0
    bit_depth: int = 16
    volume: int = 100
    pitch: int = 0                  # semitones
    bass: int = 0                   # dB
    treble: int = 0
    normalize: bool = False
    denoise_audio: bool = False
    trim_silence: bool = False
    reverse: bool = False
    # time
    start: float | None = None
    end: float | None = None
    speed: float = 1.0
    fade_in: float = 0
    fade_out: float = 0
    # picture (video and images)
    aspect: str = ""                # a key of images.RATIOS
    rotate: int = 0                 # clockwise degrees
    flip: str = ""                  # any of "h", "v"
    brightness: int = 0             # -100..100
    contrast: int = 0
    saturation: int = 0
    grayscale: bool = False
    sharpen: bool = False
    watermark: str = ""
    watermark_pos: str = "br"       # t/b/c + l/r/c
    watermark_opacity: int = 70
    # images
    quality: int = 90
    lossless: bool = False
    max_kb: int = 0
    size_mode: str = ""             # "" | percent | long | exact
    size_value: int = 0
    width: int = 0
    height: int = 0
    keep_ratio: bool = True
    background: str = "white"
    auto_enhance: bool = False
    blur: int = 0
    seconds: float = 3              # per picture in a slideshow
    # output
    strip_meta: bool = False
    keep_date: bool = False


@dataclass
class ConvertRequest:
    paths: list[str]                # more than one only when images are merged
    target: str                     # video | audio | anim | frames | image
    options: Options = field(default_factory=Options)
    output_dir: str = ""            # "" = next to the source


# ---------------------------------------------------------------- encoders

@lru_cache(maxsize=None)
def gpu_encoder(codec: str) -> str | None:
    """The first hardware encoder that really works on this computer."""
    family = {"h264": "h264", "h265": "hevc", "av1": "av1"}.get(codec)
    for vendor in ("nvenc", "qsv", "amf") if family else ():
        name = f"{family}_{vendor}"
        try:
            proc = subprocess.run([ffmpeg_exe(), "-loglevel", "quiet", "-f", "lavfi", "-i",
                                   "color=black:s=640x360:d=0.2", "-c:v", name, "-f", "null", "-"],
                                  capture_output=True, timeout=20, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired:
            continue
        if proc.returncode == 0:
            return name
    return None


def _video_args(codec: str, quality: str, bitrate: int | None, gpu: str | None, step: int = 0) -> list[str]:
    """bitrate (bits/s) is set when aiming for a file size, otherwise quality decides.
    step: 1 or 2 in a two-pass encode."""
    q = _QUALITY[codec][min(QUALITIES.index(quality), 3)]
    rate = ["-b:v", str(bitrate)] if bitrate else None
    pix = ["-pix_fmt", "yuv420p"]
    if gpu:
        if gpu.endswith("nvenc"):
            how = ["-preset", "p5", "-rc", "vbr", "-cq", str(q + 3), "-b:v", "0"]
        elif gpu.endswith("qsv"):
            how = ["-global_quality", str(q + 3)]
        else:
            how = ["-rc", "cqp", "-qp_i", str(q + 2), "-qp_p", str(q + 4)]
        return ["-c:v", gpu, *how, *pix]
    if codec == "h264":
        return ["-c:v", "libx264", "-preset", "medium", *(rate or ["-crf", str(q)]), *pix]
    if codec == "h265":
        return ["-c:v", "libx265", "-preset", "fast", "-x265-params",
                "log-level=error" + (f":pass={step}:stats=pass265" if step else ""),
                *(rate or ["-crf", str(q)]), *pix]
    if codec == "av1":
        return ["-c:v", "libaom-av1", "-cpu-used", "8", "-row-mt", "1", "-tiles", "2x2",
                *(rate or ["-crf", str(q), "-b:v", "0"]), *pix]
    if codec == "vp9":
        return ["-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1",
                *(rate or ["-crf", str(q), "-b:v", "0"]), *pix]
    if codec == "vp8":
        return ["-c:v", "libvpx", "-deadline", "good", "-cpu-used", "4", "-auto-alt-ref", "0",
                *(rate or ["-crf", str(q), "-b:v", "8M"]), *pix]
    if codec == "prores":
        return ["-c:v", "prores_ks", "-profile:v", str(q), "-pix_fmt", "yuv422p10le"]
    name = {"mpeg4": "mpeg4", "wmv2": "wmv2", "mpeg2": "mpeg2video", "theora": "libtheora"}[codec]
    tag = ["-vtag", "xvid"] if codec == "mpeg4" else []
    return ["-c:v", name, *tag, *(rate or ["-q:v", str(q)]), *pix]


def _audio_args(fmt: str, o: Options, source_rate: int = 0) -> list[str]:
    deep = o.bit_depth > 16
    codec = {
        "mp3": ["libmp3lame"], "ogg": ["libvorbis"], "opus": ["libopus"], "wma": ["wmav2"], "ac3": ["ac3"],
        "mp2": ["mp2"], "alac": ["alac"], "wv": ["wavpack"], "au": ["pcm_s16be"], "amr": ["libopencore_amrnb"],
        "wav": [f"pcm_s{o.bit_depth}le"], "caf": [f"pcm_s{o.bit_depth}le"], "aiff": [f"pcm_s{o.bit_depth}be"],
        "flac": ["flac", "-sample_fmt", "s32" if deep else "s16"],
    }.get(fmt, ["aac"])
    args = ["-c:a", *codec]
    if fmt == "amr":
        return [*args, "-ar", "8000", "-ac", "1", "-b:a", "12.2k"]
    if fmt not in NO_BITRATE:
        args += ["-b:a", f"{o.bitrate}k"]
    if o.sample_rate:
        rate, allowed = o.sample_rate, _RATES.get(fmt)
        if allowed:
            rate = next((r for r in allowed if r >= rate), allowed[-1])
        args += ["-ar", str(rate)]
    elif o.normalize or (source_rate > 48000 and fmt not in NO_BITRATE):
        args += ["-ar", "48000"]  # loudnorm leaves 192 kHz behind; lossy formats gain nothing above 48
    if o.channels or fmt == "wma":  # WMA has no surround
        args += ["-ac", str(o.channels or 2)]
    return args


# ---------------------------------------------------------------- filters

def audio_filters(o: Options, length: float | None) -> list[str]:
    """length: seconds of the output, when known."""
    f = []
    if o.denoise_audio:
        f.append("afftdn=nf=-25")
    if o.trim_silence:
        cut = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.1"
        f += [cut, "areverse", cut, "areverse"]
    if o.reverse:
        f.append("areverse")
    if o.pitch:
        f.append(f"rubberband=pitch={2 ** (o.pitch / 12):.6f}")
    speed = o.speed
    while speed > 2:
        f.append("atempo=2")
        speed /= 2
    while speed < 0.5:
        f.append("atempo=0.5")
        speed *= 2
    if abs(speed - 1) > 1e-6:
        f.append(f"atempo={speed:.6f}")
    if o.bass:
        f.append(f"bass=g={o.bass}")
    if o.treble:
        f.append(f"treble=g={o.treble}")
    if o.normalize:
        f.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    if o.volume != 100:
        f.append(f"volume={o.volume / 100:.2f}")
    if o.fade_in:
        f.append(f"afade=t=in:d={o.fade_in}")
    if o.fade_out:
        if length and not o.trim_silence:
            f.append(f"afade=t=out:st={max(0, length - o.fade_out):.3f}:d={o.fade_out}")
        else:  # where the end falls isn't known yet: fade from the other side
            f += ["areverse", f"afade=t=in:d={o.fade_out}", "areverse"]
    return f


def output_size(info: files.FileInfo, o: Options, target: str) -> tuple[int, int]:
    """Pixel size of the finished video, animation or frame."""
    w, h = info.width, info.height
    if o.rotate % 180:
        w, h = h, w
    if ratio := images.RATIOS.get(o.aspect):
        w, h = images.crop_box(w, h, ratio) if o.fit == "crop" else (max(w, round(h * ratio)), max(h, round(w / ratio)))
    scale = 1.0
    if target == "anim":
        scale = min(1.0, o.anim_width / w) if o.anim_width else 1.0
    elif o.resolution:
        scale = min(1.0, o.resolution / min(w, h))
    w, h = w * scale, h * scale
    if target == "video":  # most video codecs need even sizes
        return max(2, round(w / 2) * 2), max(2, round(h / 2) * 2)
    return max(1, round(w)), max(1, round(h))


def _first_filters(info: files.FileInfo, o: Options) -> list[str]:
    f = []
    if o.deinterlace:
        f.append("bwdif=mode=send_frame")
    if abs(info.sar - 1) > 0.001:
        f.append("scale=trunc(iw*sar/2)*2:ih,setsar=1")
    return f


def video_filters(info: files.FileInfo, o: Options, target: str, length: float | None) -> list[str]:
    f = _first_filters(info, o)
    if o.stabilize:
        f.append("vidstabtransform=input=shake.trf:smoothing=30:optzoom=1")
    if info.hdr:  # the outputs are 8-bit SDR
        f.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                 "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
    f += {90: ["transpose=1"], 180: ["hflip", "vflip"], 270: ["transpose=2"]}.get(o.rotate, [])
    if "h" in o.flip:
        f.append("hflip")
    if "v" in o.flip:
        f.append("vflip")
    if o.denoise_video:
        f.append("hqdn3d")

    w, h = output_size(info, o, target)
    if o.aspect not in images.RATIOS:
        f.append(f"scale={w}:{h}:flags=lanczos")
    elif o.fit == "crop":
        f.append(f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}")
    elif o.fit == "pad":
        f.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
    else:
        sw, sh = max(2, w // 16 * 2), max(2, h // 16 * 2)  # blur a small copy: same look, far faster
        f.append(f"split[fg][bg];[bg]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
                 f"gblur=sigma=6,scale={w}:{h},setsar=1[blur];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease"
                 f":flags=lanczos,setsar=1[sharp];[blur][sharp]overlay=(W-w)/2:(H-h)/2")
    f.append("setsar=1")

    if o.sharpen:
        f.append("unsharp=5:5:0.8")
    if o.brightness or o.contrast or o.saturation:
        f.append(f"eq=brightness={o.brightness / 250:.3f}:contrast={1 + o.contrast / 100:.3f}"
                 f":saturation={1 + o.saturation / 100:.3f}")
    if o.grayscale:
        f.append("hue=s=0")
    if target == "frames":
        if o.every:
            f.append(f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{o.every - 0.001:.3f})'")
        return f
    if o.speed != 1:
        f.append(f"setpts=PTS/{o.speed}")
    fps: float | str = o.fps or (12 if target == "anim" else 0)
    if not fps and info.fps and (o.speed > 1 or o.fmt == "mpg"):
        fps = min(info.fps, 60)
    if fps and target == "video" and o.codec == "mpeg2":
        fps = _MPEG2_FPS[min(_MPEG2_FPS, key=lambda x: abs(x - fps))]
    if fps:
        f.append(f"fps={fps}")
    if o.fade_in:
        f.append(f"fade=t=in:d={o.fade_in}")
    if o.fade_out and length:
        f.append(f"fade=t=out:st={max(0, length - o.fade_out):.3f}:d={o.fade_out}")
    return f


# ---------------------------------------------------------------- output names

def reserve(folder: Path, stem: str, ext: str) -> Path:
    """Create an empty file under a name nobody uses yet: 'x.mp3', 'x (2).mp3', …
    Creating it right away keeps two parallel jobs from picking the same name."""
    for n in range(1, 10000):
        path = folder / (f"{stem}.{ext}" if n == 1 else f"{stem} ({n}).{ext}")
        try:
            open(path, "x").close()
            return path
        except FileExistsError:
            continue
    raise ConvertError(t("Çıktı dosyası oluşturulamadı."))


# ---------------------------------------------------------------- the job

class Converter:
    def __init__(self, req: ConvertRequest, emit: Callable[..., None]):
        """emit(kind, *args): ("progress", fraction|None, str) ("status", str)"""
        self.req = req
        self.o = req.options
        self.emit = emit
        self.note = ""  # e.g. "12 MB → 3 MB", shown when finished
        self._cancel = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._tmp = Path()

    def cancel(self):
        self._cancel.set()
        if proc := self._proc:
            proc.kill()

    def _check(self):
        if self._cancel.is_set():
            raise Cancelled()

    def run(self) -> list[str]:
        source = Path(self.req.paths[0])
        folder = Path(self.req.output_dir) if self.req.output_dir else source.parent
        self.emit("status", t("Hazırlanıyor"))
        try:
            for p in self.req.paths:
                if not Path(p).is_file():
                    raise ConvertError(t("Dosya bulunamadı: {name}", name=Path(p).name))
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="zconverter-", ignore_cleanup_errors=True) as tmp:
                self._tmp = Path(tmp)
                if self.req.target == "frames":
                    return self._frames(source, folder)
                return [self._single(source, folder)]
        except PermissionError as e:
            raise ConvertError(t("Bu klasöre yazılamıyor. Başka bir kayıt yeri seç.")) from e

    def _single(self, source: Path, folder: Path) -> str:
        fmt = self.o.fmt
        ext = {"alac": "m4a", "apng": "png"}.get(fmt, fmt)
        final = reserve(folder, source.stem, ext)
        part = folder / f"{uuid.uuid4().hex}.zc-part.{ext}"  # next to the result, so the last step is a rename
        try:
            if self.req.target == "image":
                self._image(str(part))
            else:
                info = files.inspect(str(source))
                self._check()
                {"video": self._video, "audio": self._audio, "anim": self._anim}[self.req.target](info, str(part))
            self._check()
            os.replace(part, final)
        except BaseException:
            part.unlink(missing_ok=True)
            final.unlink(missing_ok=True)
            raise
        if self.o.keep_date:
            st = source.stat()
            os.utime(final, (st.st_atime, st.st_mtime))
        before = sum(Path(p).stat().st_size for p in self.req.paths)
        self.note = f"{media.format_size(before)} → {media.format_size(final.stat().st_size)}"
        return str(final)

    # ------------------------------------------------------------ ffmpeg

    def _input(self, info: files.FileInfo) -> list[str]:
        o, args = self.o, []
        if o.start:
            args += ["-ss", f"{o.start:.3f}"]
        if o.end is not None:
            args += ["-t", f"{o.end - (o.start or 0):.3f}"]
        return [*args, "-i", info.path]

    def _length(self, info: files.FileInfo, speed: float | None = None) -> float | None:
        """Seconds of the finished file."""
        end = self.o.end if self.o.end is not None else info.duration
        return (end - (self.o.start or 0)) / (speed or self.o.speed) if end else None

    def _meta(self) -> list[str]:
        return ["-map_metadata", "-1", "-map_chapters", "-1"] if self.o.strip_meta else []

    def _ffmpeg(self, args: list[str], length: float | None, label: str, span=(0.0, 1.0),
                feed: Iterable[bytes] | None = None):
        """Run ffmpeg inside the temp folder and report progress as a part (span) of the whole job.
        feed: raw data for its stdin."""
        self._check()
        self.emit("status", label)
        cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats", *args]
        with open(self._tmp / "log.txt", "w+b") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if feed else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=log, cwd=self._tmp, creationflags=_NO_WINDOW)
            self._proc = proc
            if self._cancel.is_set():  # cancelled while the process was starting
                proc.kill()
            feed_error: list[Exception] = []

            def write():
                try:
                    for chunk in feed:
                        proc.stdin.write(chunk)
                except BrokenPipeError:
                    pass  # ffmpeg stopped; its exit code tells why
                except Exception as e:
                    feed_error.append(e)
                    proc.kill()
                finally:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass

            writer = threading.Thread(target=write, daemon=True) if feed else None
            if writer:
                writer.start()
            for raw in proc.stdout:
                key, _, value = raw.decode("ascii", "replace").strip().partition("=")
                if key != "out_time_us" or not value.lstrip("-").isdigit():
                    continue
                done = max(0.0, int(value) / 1e6)
                text = f"{label}  ·  {media.format_time(done)}"
                if length:
                    text += f" / {media.format_time(length)}"
                    self.emit("progress", span[0] + min(1.0, done / length) * (span[1] - span[0]), text)
                else:
                    self.emit("progress", None, text)
            proc.wait()
            if writer:
                writer.join()
            self._proc = None
            self._check()
            if proc.returncode:
                log.seek(0)
                message = _explain(log.read().decode("utf-8", "replace"))
                raise feed_error[0] if feed_error else ConvertError(message)

    def _graph(self, info: files.FileInfo, length: float | None, extra: str = "") -> tuple[list[str], list[str]]:
        """(extra inputs, filter arguments) for a picture stream called [v]."""
        graph = f"[0:{info.video}]" + ",".join(video_filters(info, self.o, self.req.target, length))
        inputs: list[str] = []
        if self.o.watermark.strip():
            images.watermark_layer(output_size(info, self.o, self.req.target), self.o).save(self._tmp / "mark.png")
            inputs = ["-i", "mark.png"]
            graph += "[base];[base][1:v]overlay=0:0"
        return inputs, ["-filter_complex", graph + extra + "[v]", "-map", "[v]"]

    def _stabilize_pass(self, info: files.FileInfo) -> float:
        """Measure the camera shake first. Returns how much of the job's progress that used."""
        if not self.o.stabilize:
            return 0.0
        chain = ",".join([*_first_filters(info, self.o), "vidstabdetect=result=shake.trf:shakiness=6"])
        self._ffmpeg([*self._input(info), "-map", f"0:{info.video}", "-vf", chain, "-f", "null", "-"],
                     self._length(info, 1), t("Sarsıntı inceleniyor"), (0.0, 0.3))
        return 0.3

    # ------------------------------------------------------------ targets

    def _video(self, info: files.FileInfo, out: str):
        o = self.o
        if info.video is None:
            raise ConvertError(t("Bu dosyada görüntü yok."))
        length = self._length(info)
        sound = info.audio is not None and not o.mute
        tail = [*self._meta(), *(["-movflags", "+faststart"] if o.fmt in ("mp4", "mov", "m4v", "3gp") else []),
                *(["-f", "mp4"] if o.fmt == "m4v" else []), out]  # ffmpeg's own .m4v flavour refuses H.265
        if o.codec == "copy":
            maps = ["-map", f"0:{info.video}"] + (["-map", f"0:{info.audio}"] if sound else [])
            self._ffmpeg([*self._input(info), *maps, "-c", "copy", *tail], self._length(info, 1), t("Kopyalanıyor"))
            return

        bitrate = None
        if o.vquality == "target" and o.codec != "prores":
            if not length:
                raise ConvertError(t("Süresi bilinmeyen dosyada hedef boyut kullanılamaz."))
            total = o.target_mb * 8e6 * 0.95 / length  # leave room for the container
            if sound:
                o.bitrate = min(o.bitrate, next((b for b in (192, 128, 96, 64) if b * 1000 < total * 0.2), 48))
            bitrate = int(total - (o.bitrate * 1000 if sound else 0))
            if bitrate < 40_000:
                raise ConvertError(t("Bu süre için hedef boyut çok küçük. Boyutu artır ya da videoyu kırp."))
        audio = ["-an"]
        if sound:
            audio_fmt = _VIDEO_AUDIO.get(o.fmt, "aac")
            audio = ["-map", f"0:{info.audio}", *_audio_args(audio_fmt, o, info.rate),
                     *self._audio_chain(audio_fmt, length)]
        tag = ["-tag:v", "hvc1"] if o.codec == "h265" and o.fmt in ("mp4", "mov", "m4v") else []

        begin = self._stabilize_pass(info)
        inputs, graph = self._graph(info, length)
        head = [*self._input(info), *inputs, *graph]

        if bitrate:
            def step(n: int, rest: list[str], label: str, span):
                args = _video_args(o.codec, o.vquality, bitrate, None, n)
                passes = [] if o.codec == "h265" else ["-pass", str(n), "-passlogfile", "pass"]  # x265 has its own
                self._ffmpeg([*head, *args, *passes, *rest], length, label, span)

            middle = begin + (1 - begin) * 0.4
            step(1, ["-an", "-f", "null", "-"], t("İnceleniyor"), (begin, middle))
            for _ in range(4):  # encoders can overshoot, mostly on short clips: try again a little lower
                step(2, [*tag, *audio, *tail], t("Dönüştürülüyor"), (middle, 1.0))
                size = os.path.getsize(out)
                if size <= o.target_mb * 1e6:
                    return
                bitrate = int(bitrate * o.target_mb * 1e6 / size * 0.95)
            raise ConvertError(t("Bu süre için hedef boyut çok küçük. Boyutu artır ya da videoyu kırp."))

        def encode(gpu: str | None):
            self._ffmpeg([*head, *_video_args(o.codec, o.vquality, None, gpu), *tag, *audio, *tail], length,
                         t("Dönüştürülüyor"), (begin, 1.0))

        gpu = gpu_encoder(o.codec) if o.gpu else None
        try:
            encode(gpu)
        except ConvertError:
            if not gpu:
                raise
            encode(None)  # e.g. a size the graphics card doesn't take

    def _audio_chain(self, fmt: str, length: float | None) -> list[str]:
        chain = audio_filters(self.o, length)
        if fmt == "opus" and not self.o.channels:
            chain.append("aformat=channel_layouts=7.1|5.1|stereo|mono")  # opus refuses 5.1(side)
        return ["-af", ",".join(chain)] if chain else []

    def _audio(self, info: files.FileInfo, out: str):
        o, fmt = self.o, self.o.fmt
        if info.audio is None:
            raise ConvertError(t("Bu dosyada ses yok."))
        length = self._length(info)
        args = [*self._input(info), "-map", f"0:{info.audio}"]
        if info.cover is not None and not o.strip_meta and fmt in ("mp3", "m4a", "alac", "flac"):
            args += ["-map", f"0:{info.cover}", "-c:v", "copy", "-disposition:v:0", "attached_pic"]
        args += [*self._audio_chain(fmt, length), *_audio_args(fmt, o, info.rate), *self._meta()]
        args += {"mp3": ["-id3v2_version", "3"], "aiff": ["-write_id3v2", "1"], "m4r": ["-f", "ipod"]}.get(fmt, [])
        self._ffmpeg([*args, out], length, t("Dönüştürülüyor"))

    def _anim(self, info: files.FileInfo, out: str):
        if info.video is None:
            raise ConvertError(t("Bu dosyada görüntü yok."))
        length = self._length(info)
        begin = self._stabilize_pass(info)
        palette = ",split[g1][g2];[g1]palettegen=stats_mode=diff[pal];[g2][pal]paletteuse=dither=bayer:bayer_scale=3"
        codec = {"gif": ["-c:v", "gif", "-loop", "0"], "apng": ["-c:v", "apng", "-plays", "0", "-f", "apng"],
                 "webp": ["-c:v", "libwebp_anim", "-q:v", "75", "-loop", "0"]}[self.o.fmt]
        inputs, graph = self._graph(info, length, palette if self.o.fmt == "gif" else "")
        self._ffmpeg([*self._input(info), *inputs, *graph, *codec, "-an", out], length, t("Dönüştürülüyor"),
                     (begin, 1.0))

    def _frames(self, source: Path, folder: Path) -> list[str]:
        info = files.inspect(str(source))
        if info.video is None:
            raise ConvertError(t("Bu dosyada görüntü yok."))
        begin = self._stabilize_pass(info)
        inputs, graph = self._graph(info, None)
        codec = {"jpg": ["-c:v", "mjpeg", "-q:v", "2", "-pix_fmt", "yuvj420p"], "png": ["-c:v", "png"],
                 "webp": ["-c:v", "libwebp", "-q:v", "90"]}[self.o.fmt]
        name = f"{source.stem} - {t('kareler')}"
        out, n = folder / name, 2
        while True:  # a fresh folder, never mixed into an old one
            try:
                out.mkdir()
                break
            except FileExistsError:
                out = folder / f"{name} ({n})"
                n += 1
        try:
            # "%" in a folder name would be read as part of the number pattern
            pattern = str(out).replace("%", "%%") + os.sep + f"%05d.{self.o.fmt}"
            self._ffmpeg([*self._input(info), *inputs, *graph, "-fps_mode", "vfr", *codec, "-f", "image2", pattern],
                         self._length(info, 1), t("Kareler çıkarılıyor"), (begin, 1.0))
            made = sorted(str(p) for p in out.iterdir())
            if not made:
                raise ConvertError(t("Hiç kare çıkarılamadı."))
            return made
        except BaseException:
            shutil.rmtree(out, ignore_errors=True)
            raise

    # ------------------------------------------------------------ images

    def _image(self, out: str):
        o, fmt, paths = self.o, self.o.fmt, self.req.paths
        self.emit("status", t("Dönüştürülüyor"))
        if fmt == "mp4":
            return self._slideshow(out)
        if len(paths) > 1:
            pages = []
            for i, path in enumerate(paths, 1):
                self._check()
                self.emit("progress", (i - 1) / len(paths), f"{i}/{len(paths)} · {Path(path).name}")
                page = next(images.frames(path, o))[0]
                if fmt in ("gif", "webp"):
                    page = images.canvas(page, pages[0].size if pages else _canvas_size(page.size, o), o.background)
                pages.append(page)
            self.emit("status", t("Birleştiriliyor"))
            return images.save_many(pages, [round(o.seconds * 1000)] * len(pages), out, fmt, o)
        count = images.frame_count(paths[0])
        multipage = fmt in ("pdf", "tiff") and Path(paths[0]).suffix.lower() in (".tif", ".tiff")
        if count > 1 and (fmt in images.ANIMATED or multipage):
            pages, durations = [], []
            for i, (im, ms) in enumerate(images.frames(paths[0], o), 1):
                self._check()
                self.emit("progress", i / count, t("Kare {n} / {total}", n=i, total=count))
                pages.append(im)
                durations.append(ms)
            return images.save_many(pages, durations, out, fmt, o)
        images.save_still(next(images.frames(paths[0], o))[0], out, fmt, o)

    def _slideshow(self, out: str):
        """Pictures shown one after another, or an animated picture, as an MP4."""
        o, paths, rate = self.o, self.req.paths, 30
        w, h = _canvas_size(next(images.frames(paths[0], o))[0].size, o, 3840)
        size = (max(2, w // 2 * 2), max(2, h // 2 * 2))
        moving = len(paths) == 1 and images.frame_count(paths[0]) > 1

        def feed():
            due, written = 0.0, 0
            for path in paths:
                for im, ms in images.frames(path, o):
                    self._check()
                    due += ms / 1000 if moving else o.seconds
                    data = images.canvas(im, size, o.background).tobytes()
                    while written < round(due * rate):
                        yield data
                        written += 1
                    if not moving:
                        break

        self._ffmpeg(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(rate), "-i", "-",
                      "-vf", "scale=out_color_matrix=bt709:out_range=tv", *_video_args("h264", "high", None, None),
                      "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                      "-movflags", "+faststart", out],
                     None if moving else o.seconds * len(paths), t("Dönüştürülüyor"), feed=feed())


def _canvas_size(size: tuple[int, int], o: Options, limit: int = 1080) -> tuple[int, int]:
    """Photos are huge for an animation: unless a size was chosen, cap the long side."""
    scale = 1.0 if o.size_mode else min(1.0, limit / max(size))
    return max(1, round(size[0] * scale)), max(1, round(size[1] * scale))


def _explain(log: str) -> str:
    low = log.lower()
    if "no space left" in low:
        return t("Diskte yer kalmadı.")
    if "invalid data found" in low or "moov atom not found" in low:
        return t("Dosya açılamadı. Bozuk olabilir.")
    if "codec not currently supported in container" in low or "could not find tag for codec" in low:
        return t("Bu dosya yeniden kodlanmadan bu biçime kopyalanamıyor. Kodek olarak H.264 seç.")
    lines = [re.sub(r"^\[[^\]]*\]\s*", "", x).strip() for x in log.strip().splitlines()]
    return t("Dönüştürülemedi: ") + (lines[-1][:200] if lines else t("Bilinmeyen hata."))
