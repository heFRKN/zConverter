"""Still and animated image conversion (Pillow; ffmpeg only to read HEIC)."""

import io
import re
import struct
import subprocess
from collections.abc import Iterator
from pathlib import Path

from PIL import Image, ImageCms, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageSequence

from ..i18n import t
from .paths import ffmpeg_exe

HEIF = {"heic", "heif"}
FORMATS = ["jpg", "png", "webp", "avif", "gif", "bmp", "tiff", "ico", "icns", "pdf", "jp2", "tga", "ppm", "pcx",
           "dds", "qoi", "mp4"]
LOSSY = {"jpg", "webp", "avif", "jp2", "pdf"}       # have a quality setting
SIZE_LIMIT = {"jpg", "webp", "avif"}                # can aim for a file size
ANIMATED = {"gif", "webp", "png", "avif", "mp4"}    # keep every frame of an animated source
MERGE = {"pdf", "tiff", "gif", "webp", "mp4"}       # can hold several pictures in one file
RATIOS = {"1:1": 1.0, "circle": 1.0, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4, "4:5": 4 / 5,
          "3:2": 3 / 2, "2:3": 2 / 3, "21:9": 21 / 9}

_ALPHA = {"png", "webp", "avif", "gif", "tiff", "ico", "icns", "jp2", "tga", "dds", "qoi"}
_KEEPS_EXIF = {"jpg", "png", "webp", "avif", "tiff"}
_KEEPS_ICC = {"jpg", "png", "webp", "avif", "tiff"}
_PIL_NAMES = {"jpg": "JPEG", "jp2": "JPEG2000"}
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- reading

def open_image(path: str) -> Image.Image:
    if Path(path).suffix.lower().lstrip(".") in HEIF:
        return _open_heif(path)
    try:
        return Image.open(path)
    except (OSError, SyntaxError) as e:
        raise ValueError(t("Dosya açılamadı. Bozuk olabilir.")) from e


def _open_heif(path: str) -> Image.Image:
    """Decode a HEIC photo with ffmpeg. Phones store them as a grid of tiles plus a rotation flag,
    neither of which ffmpeg 7 applies by itself."""
    # only the debug log lists the tiles
    info = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "debug", "-i", path], capture_output=True, timeout=60,
                          stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW).stderr.decode("utf-8", "replace")
    args = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-noautorotate", "-i", path]
    groups = [g for g in info.split("Stream group #")[1:] if "Tile Grid:" in g.split("\n", 1)[0]]
    # the photo itself is the default one; iPhones also store a brightness map as a second grid
    group = next((g for g in groups if "(default)" in g.split("\n", 1)[0]), groups[0] if groups else "")
    grid = re.search(r", (\d+)x(\d+)", group)
    tiles = re.findall(r"Stream #0:(\d+)[^\n]*Video:[^\n]*?, (\d+)x(\d+)[^\n]*\(dependent\)", group)
    # Windows writes BT.709 photos without naming the matrix; ffmpeg would guess BT.601 and shift the colours
    fix = "scale=in_color_matrix=bt709" if "unknown/bt709/" in info else "null"
    single = True
    if grid and tiles:
        w, h, tw, th = int(grid[1]), int(grid[2]), int(tiles[0][1]), int(tiles[0][2])
        cols, rows = -(-w // tw), -(-h // th)
        tiles = tiles[:cols * rows]
        if len(tiles) > 1:
            layout = "|".join(f"{i % cols * tw}_{i // cols * th}" for i in range(len(tiles)))
            inputs = "".join(f"[0:{i}]" for i, _, _ in tiles)
            args += ["-filter_complex", f"{inputs}xstack=inputs={len(tiles)}:layout={layout},crop={w}:{h}:0:0,{fix}[o]",
                     "-map", "[o]"]
            single = False
    if single:
        args += ["-vf", fix]
    args += ["-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-pix_fmt", "rgb24", "pipe:1"]
    proc = subprocess.run(args, capture_output=True, timeout=120, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    if proc.returncode or not proc.stdout:
        raise ValueError(t("Dosya açılamadı. Bozuk olabilir."))
    im = Image.open(io.BytesIO(proc.stdout))
    im.load()
    with open(path, "rb") as f:
        head = f.read(1 << 20)  # the boxes describing the image sit at the front
    im.info.pop("icc_profile", None)
    info_ = dict(im.info)
    if (pos := head.find(b"\x00\x00\x00\x09irot")) >= 0 and (turns := head[pos + 8] & 3):
        im = im.transpose((Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_180,
                           Image.Transpose.ROTATE_270)[turns - 1])
    if (pos := head.find(b"colrprof")) >= 4:
        size = struct.unpack(">I", head[pos - 4:pos])[0]
        info_["icc_profile"] = head[pos + 8:pos - 4 + size]
    im.info = info_
    return im


def _normalize(im: Image.Image) -> Image.Image:
    """Any Pillow mode -> L, RGB or RGBA, keeping the colours right."""
    info = dict(im.info)
    if im.mode.startswith("I"):
        im = im.convert("I").point(lambda v: v * (1 / 256)).convert("L")  # 16-bit greyscale
    elif im.mode in ("F", "1"):
        im = im.convert("L")
    elif im.mode == "CMYK":
        im = _to_srgb(im)
        info.pop("icc_profile", None)
    elif im.mode in ("LA", "La", "PA", "RGBa") or (im.mode == "P" and "transparency" in info):
        im = im.convert("RGBA")
    elif im.mode not in ("L", "RGB", "RGBA"):
        im = im.convert("RGB")
    elif im.mode == "RGB" and isinstance(info.get("transparency"), tuple):
        im = im.convert("RGBA")
    if im.mode == "L":
        info.pop("icc_profile", None)  # a grey profile would break an RGB copy
    im.info = info
    return im


def _to_srgb(im: Image.Image) -> Image.Image:
    icc = im.info.get("icc_profile")
    out = None
    if icc:
        try:
            out = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                            ImageCms.createProfile("sRGB"),
                                            outputMode="RGBA" if im.mode == "RGBA" else "RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # damaged profile: convert without it
    if out is None:
        out = im.copy() if im.mode in ("RGB", "RGBA") else im.convert("RGB")
    out.info.pop("icc_profile", None)
    return out


# ---------------------------------------------------------------- editing

def crop_box(w: int, h: int, ratio: float) -> tuple[int, int]:
    """Largest size with this ratio that fits inside w x h."""
    return max(1, min(w, round(h * ratio))), max(1, min(h, round(w / ratio)))


def _resize(im: Image.Image, o) -> Image.Image:
    w, h = im.size
    if o.size_mode == "percent":
        scale = o.size_value / 100
    elif o.size_mode == "long":
        scale = min(1.0, o.size_value / max(w, h))  # never enlarges
    elif o.size_mode == "exact" and o.width and o.height and not o.keep_ratio:
        return ImageOps.fit(im, (o.width, o.height), Image.Resampling.LANCZOS)  # crop to fill, never stretch
    elif o.size_mode == "exact" and (o.width or o.height):
        scale = min(s for s in (o.width / w, o.height / h) if s)
    else:
        return im
    size = max(1, round(w * scale)), max(1, round(h * scale))
    return im if size == im.size else im.resize(size, Image.Resampling.LANCZOS)


def edit(im: Image.Image, o) -> Image.Image:
    info = im.info
    if o.rotate:  # clockwise; Pillow counts the other way
        im = im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                           270: Image.Transpose.ROTATE_90}[o.rotate])
    if "h" in o.flip:
        im = ImageOps.mirror(im)
    if "v" in o.flip:
        im = ImageOps.flip(im)
    if o.aspect in RATIOS:
        im = ImageOps.fit(im, crop_box(*im.size, RATIOS[o.aspect]), Image.Resampling.LANCZOS)
    im = _resize(im, o)

    if o.auto_enhance or o.brightness or o.contrast or o.saturation or o.sharpen or o.blur or o.grayscale:
        alpha = im.getchannel("A") if im.mode == "RGBA" else None
        im = im.convert("RGB")
        if o.auto_enhance:
            im = ImageOps.autocontrast(im, cutoff=0.5, preserve_tone=True)
        for cls, amount in ((ImageEnhance.Brightness, o.brightness), (ImageEnhance.Contrast, o.contrast),
                            (ImageEnhance.Color, o.saturation)):
            if amount:
                im = cls(im).enhance(1 + amount / 100)
        if o.grayscale:
            im = ImageOps.grayscale(im).convert("RGB")
        if o.sharpen:
            im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))
        if o.blur:
            im = im.filter(ImageFilter.GaussianBlur(o.blur))
        if alpha:
            im.putalpha(alpha)
    if o.aspect == "circle":
        big = (im.width * 4, im.height * 4) if max(im.size) <= 4000 else im.size  # smooth edge
        mask = Image.new("L", big, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, big[0] - 1, big[1] - 1), fill=255)
        mask = mask.resize(im.size, Image.Resampling.LANCZOS)
        im = im.convert("RGBA")
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", im.size, 0), mask))
    if o.watermark.strip():
        out = im.convert("RGBA")
        out.alpha_composite(watermark_layer(im.size, o))
        im = out if im.mode == "RGBA" else out.convert("RGB")
    im.info = dict(info)
    return im


def watermark_layer(size: tuple[int, int], o) -> Image.Image:
    """Transparent picture of the given size holding just the watermark text. Also laid over videos."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    text = o.watermark.strip()

    def measure(px):
        try:
            font = ImageFont.truetype("segoeuib.ttf", px)
        except OSError:
            font = ImageFont.load_default(px)
        stroke = max(1, px // 18)
        return font, stroke, draw.textbbox((0, 0), text, font=font, stroke_width=stroke)

    px = max(10, round(min(size) * 0.05))
    font, stroke, box = measure(px)
    if box[2] - box[0] > size[0] * 0.9:  # long text: shrink to fit
        font, stroke, box = measure(max(6, int(px * size[0] * 0.9 / (box[2] - box[0]))))
    w, h, margin = box[2] - box[0], box[3] - box[1], round(min(size) * 0.03)
    x = {"l": margin, "r": size[0] - w - margin}.get(o.watermark_pos[-1], (size[0] - w) // 2)
    y = {"t": margin, "b": size[1] - h - margin}.get(o.watermark_pos[0], (size[1] - h) // 2)
    a = round(255 * o.watermark_opacity / 100)
    draw.text((x - box[0], y - box[1]), text, font=font, fill=(255, 255, 255, a), stroke_width=stroke,
              stroke_fill=(0, 0, 0, a // 2))
    return layer


def flatten(im: Image.Image, background: str) -> Image.Image:
    if im.mode != "RGBA":
        return im.convert("RGB")
    bg = Image.new("RGB", im.size, background)
    bg.paste(im, mask=im.getchannel("A"))
    return bg


# ---------------------------------------------------------------- frames

def frames(path: str, o) -> Iterator[tuple[Image.Image, int]]:
    """Every edited frame of a picture with its duration in ms (a still has one)."""
    src = open_image(path)
    for frame in ImageSequence.Iterator(src) if getattr(src, "n_frames", 1) > 1 else [src]:
        frame.load()
        ms = int(frame.info.get("duration") or 100)
        yield edit(_normalize(ImageOps.exif_transpose(frame)), o), ms


def frame_count(path: str) -> int:
    return 1 if Path(path).suffix.lower().lstrip(".") in HEIF else getattr(open_image(path), "n_frames", 1)


def canvas(im: Image.Image, size: tuple[int, int], background: str) -> Image.Image:
    """The picture centred on a canvas of exactly this size."""
    im = flatten(im, background)
    return im if im.size == size else ImageOps.pad(im, size, Image.Resampling.LANCZOS, color=background)


# ---------------------------------------------------------------- writing

def _prepare(im: Image.Image, fmt: str, o) -> Image.Image:
    info = im.info
    if info.get("icc_profile") and fmt not in _KEEPS_ICC:
        im = _to_srgb(im)
    if fmt not in _ALPHA:
        im = flatten(im, o.background)
    if fmt in ("ico", "icns"):
        n = min(256 if fmt == "ico" else 1024, max(im.size))
        im = ImageOps.pad(im.convert("RGBA"), (n, n), Image.Resampling.LANCZOS, color=(0, 0, 0, 0))
    elif fmt in ("dds", "qoi", "jp2") and im.mode == "L":
        im = im.convert("RGB")
    im.info = {k: v for k, v in info.items() if k in ("icc_profile", "exif")}
    return im


def _save_args(im: Image.Image, fmt: str, o, quality: int) -> dict:
    kw: dict = {}
    if fmt == "jpg":
        kw = dict(quality=quality, optimize=True, progressive=True, subsampling=0 if quality >= 90 else 2)
    elif fmt == "webp":
        kw = dict(quality=100, lossless=True) if o.lossless else dict(quality=quality, method=4)
    elif fmt == "avif":
        kw = dict(quality=quality, speed=7)
    elif fmt == "png":
        kw = dict(optimize=True)
    elif fmt == "jp2" and quality < 100:
        kw = dict(irreversible=True, quality_mode="rates", quality_layers=[max(1.0, (100 - quality) / 2)])
    elif fmt == "tiff":
        kw = dict(compression="tiff_lzw")
    elif fmt == "pdf":
        kw = dict(quality=quality, resolution=150)
    elif fmt == "ico":
        kw = dict(sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= im.width] or [im.size])
    if fmt in _KEEPS_ICC:
        kw["icc_profile"] = im.info.get("icc_profile")
    if fmt in _KEEPS_EXIF and not o.strip_meta:
        kw["exif"] = im.info.get("exif")
    return {k: v for k, v in kw.items() if v is not None}


def _encode(im: Image.Image, fmt: str, o, quality: int) -> bytes:
    out = io.BytesIO()
    im.save(out, _PIL_NAMES.get(fmt, fmt.upper()), **_save_args(im, fmt, o, quality))
    return out.getvalue()


def save_still(im: Image.Image, path: str, fmt: str, o) -> None:
    im = _prepare(im, fmt, o)
    data = _encode(im, fmt, o, o.quality)
    limit = o.max_kb * 1000
    while limit and fmt in SIZE_LIMIT and len(data) > limit:
        lo, hi, best = 10, o.quality, None
        while lo <= hi:  # highest quality that fits
            mid = (lo + hi) // 2
            data = _encode(im, fmt, o, mid)
            if len(data) <= limit:
                best, lo = data, mid + 1
            else:
                hi = mid - 1
        if best or max(im.size) <= 16:
            data = best or data
            break
        info = im.info  # even the lowest quality is too big: make the picture smaller
        im = im.resize((max(1, im.width * 4 // 5), max(1, im.height * 4 // 5)), Image.Resampling.LANCZOS)
        im.info = info
    Path(path).write_bytes(data)


def save_many(pages: list[Image.Image], durations: list[int], path: str, fmt: str, o) -> None:
    """Several pictures in one file: an animation, a PDF or a multi-page TIFF."""
    pages = [_prepare(p, fmt, o) for p in pages]
    kw = _save_args(pages[0], fmt, o, o.quality)
    kw.update(save_all=True, append_images=pages[1:])
    if fmt in ("gif", "webp", "png", "avif"):
        kw["duration"] = durations
        if fmt != "avif":
            kw["loop"] = 0
        if fmt == "gif":
            kw["disposal"] = 2
    pages[0].save(path, _PIL_NAMES.get(fmt, fmt.upper()), **kw)
