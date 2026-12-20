"""Convert generated samples to every format with every option and check the results:

    python tools/check_convert.py [word]      only checks whose name contains the word
"""

import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zconverter.core import convert, files, images  # noqa: E402
from zconverter.core.convert import ConvertRequest, Converter, Options  # noqa: E402
from zconverter.core.downloader import Cancelled  # noqa: E402
from zconverter.core.paths import ffmpeg_exe  # noqa: E402

only = sys.argv[1] if len(sys.argv) > 1 else ""
failed = []
pool = ThreadPoolExecutor(6)
runs = []


def ff(*args):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", *map(str, args)], check=True)


def make_samples(d: Path):
    av = ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4", "-f", "lavfi", "-i", "sine=440:d=4:r=44100"]
    ff(*av, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-ac", "2", d / "klip %d ğüş.mp4")
    ff("-display_rotation", "90", "-i", d / "klip %d ğüş.mp4", "-c", "copy", d / "dik.mp4")
    ff(*av, "-vf", "setsar=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", d / "sar.mkv")
    ff(*av[:4], "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-x265-params",
       "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", d / "hdr.mp4")
    ff("-f", "lavfi", "-i", "sine=440:d=4:r=96000", "-af", "pan=5.1(side)|c0=c0|c1=c0|c2=c0|c3=c0|c4=c0|c5=c0",
       "-c:a", "flac", d / "cevre.flac")
    Image.linear_gradient("L").resize((300, 300)).convert("RGB").save(d / "kapak.jpg")
    ff("-f", "lavfi", "-i", "sine=440:d=4:r=44100", "-i", d / "kapak.jpg", "-map", "0", "-map", "1", "-c:v", "copy",
       "-disposition:v:0", "attached_pic", "-metadata", "title=Deneme", "-id3v2_version", "3", d / "sarki.mp3")
    base = Image.effect_mandelbrot((1200, 800), (-2, -1.5, 1, 1.5), 60).convert("RGB")
    exif = Image.Exif()
    exif[0x0112], exif[0x010F] = 6, "Kamera"
    base.save(d / "foto.jpg", exif=exif, quality=95)
    rgba = base.resize((300, 200)).convert("RGBA")
    rgba.putalpha(Image.linear_gradient("L").resize((300, 200)))
    rgba.save(d / "saydam.png")
    base.convert("CMYK").save(d / "cmyk.jpg")
    Image.linear_gradient("L").convert("I").point(lambda v: v * 256).convert("I;16").save(d / "gri16.png")
    Image.new("1", (50, 40), 1).save(d / "bir.bmp")
    steps = [Image.new("RGB", (120, 80), (i * 25, 40, 90)) for i in range(8)]
    steps[0].save(d / "hareketli.gif", save_all=True, append_images=steps[1:], duration=200, loop=0)


def check(name, src, target, options, test=None, count_out=None):
    if not only or only in name:
        runs.append(pool.submit(_check, name, src, target, options, test, count_out))


def _check(name, src, target, options, test, count_out):
    paths = [str(samples / s) for s in (src if isinstance(src, list) else [src])]
    began = time.time()
    try:
        out = Converter(ConvertRequest(paths, target, options, str(results)), lambda *a: None).run()
        if out[0].endswith(".pdf"):  # Pillow can't read PDF back
            assert Path(out[0]).read_bytes().count(b"/MediaBox") == len(paths), "pages"
            return
        info = files.inspect(out[0])
        assert info.size > 0, "empty file"
        if count_out:
            assert len(out) == count_out, f"{len(out)} files"
        if test:
            assert test(info) is not False, f"unexpected result: {info}"
    except Exception as e:
        failed.append(name)
        print(f"FAIL {name}: {type(e).__name__}: {e}")
    if time.time() - began > 20:
        print(f"slow {name}: {time.time() - began:.0f} s")


def near(a, b, tolerance=0.35):
    return a is not None and abs(a - b) <= tolerance


def px(path, at):
    return images.open_image(path).convert("RGB").getpixel(at)


def main():
    clip, song = "klip %d ğüş.mp4", "sarki.mp3"
    assert files.inspect(str(samples / clip)).fps == 30
    assert (files.inspect(str(samples / "dik.mp4")).width, files.inspect(str(samples / "sar.mkv")).width) == (360, 1280)
    assert files.inspect(str(samples / "hdr.mp4")).hdr

    for fmt, codecs in convert.VIDEO_CODECS.items():  # the two-pass checks use half the clip to stay quick
        for codec in codecs:
            for q in ("high",) if codec == "copy" else ("high", "target"):
                o = Options(fmt=fmt, codec=codec, vquality=q, target_mb=0.25, end=2.0 if q == "target" else None, sample_rate=44100 if q == "high" else 0)
                check(f"video {fmt} {codec} {q}", clip, "video", o,
                      lambda i, q=q, c=codec: i.kind == "video" and i.audio is not None and near(i.duration, 2 if q == "target" else 4)
                      and (i.width, i.height) == (640, 360) and (q != "target" or c == "prores" or i.size <= 250_000))
    v = Options(codec="h264")
    size = lambda w, h: lambda i: (i.width, i.height) == (w, h)  # noqa: E731
    check("video rotated source", "dik.mp4", "video", v, size(360, 640))
    check("video pixel shape", "sar.mkv", "video", v, size(1280, 360))
    check("video hdr", "hdr.mp4", "video", v, lambda i: not i.hdr)
    check("video rotate", clip, "video", replace(v, rotate=90, flip="hv"), size(360, 640))
    for fit, want in (("crop", (202, 360)), ("pad", (640, 1138)), ("blur", (640, 1138))):
        check(f"video 9:16 {fit}", clip, "video", replace(v, aspect="9:16", fit=fit), size(*want))
    check("video 240p", clip, "video", replace(v, resolution=240, fps=15), lambda i: i.height == 240 and i.fps == 15)
    check("video no enlarge", clip, "video", replace(v, resolution=2160), size(640, 360))
    check("video trim", clip, "video", replace(v, start=1.0, end=3.0, fade_in=.3, fade_out=.3), lambda i: near(i.duration, 2))
    check("video speed", clip, "video", replace(v, speed=4.0), lambda i: near(i.duration, 1))
    check("video slow", clip, "video", replace(v, speed=0.25), lambda i: near(i.duration, 16))
    check("video mute", clip, "video", replace(v, mute=True), lambda i: i.audio is None)
    check("video gpu", clip, "video", replace(v, gpu=True))
    check("video everything", clip, "video", replace(
        v, stabilize=True, deinterlace=True, denoise_video=True, sharpen=True, grayscale=True, brightness=10, contrast=10,
        saturation=-20, watermark="Örnek: 'yazı' ğ", watermark_pos="tl", normalize=True, denoise_audio=True, volume=150,
        aspect="1:1", fit="blur", strip_meta=True))
    for fmt in convert.ANIM_FORMATS:
        check(f"anim {fmt}", clip, "anim", Options(fmt=fmt, anim_width=200, watermark="zC"),
              lambda i: i.width == 200 and i.frames > 20)
    for fmt in convert.FRAME_FORMATS:
        check(f"frames {fmt}", clip, "frames", Options(fmt=fmt, every=1), count_out=4)
    check("frames all", clip, "frames", Options(fmt="jpg", every=0, end=1.0), count_out=30)

    for fmt in convert.AUDIO_FORMATS:
        for src in (song, "cevre.flac", clip):
            for extra in ({}, dict(sample_rate=22050, channels=1, bit_depth=24, bitrate=64)):
                check(f"audio {fmt} {src} {'alt' if extra else ''}", src, "audio", Options(fmt=fmt, **extra),
                      lambda i: i.kind == "audio" and (i.duration is None or near(i.duration, 4, 1)))
    a = Options(fmt="mp3")
    check("audio cover", song, "audio", replace(a, fmt="m4a", start=1.0), lambda i: i.cover is not None and near(i.duration, 3))
    check("audio strip", song, "audio", replace(a, strip_meta=True), lambda i: i.cover is None)
    check("audio speed pitch", song, "audio", replace(a, speed=2.0, pitch=5), lambda i: near(i.duration, 2))
    check("audio everything", song, "audio", replace(
        a, bass=6, treble=4, normalize=True, denoise_audio=True, trim_silence=True, reverse=True, fade_in=1, fade_out=1,
        volume=80), lambda i: near(i.duration, 4))

    for fmt in images.FORMATS:
        for src in ("foto.jpg", "saydam.png", "cmyk.jpg", "gri16.png", "bir.bmp", "hareketli.gif"):
            o = Options(fmt=fmt, seconds=1)
            want = 8 if src == "hareketli.gif" and fmt in images.ANIMATED else 1
            test = None if fmt in ("pdf", "mp4", "ico", "icns") else lambda i, w=want: i.frames == w
            check(f"image {fmt} {src}", src, "image", o, test)
    i = Options(fmt="jpg")
    exif = lambda x: dict(Image.open(x.path).getexif())  # noqa: E731
    check("image exif", "foto.jpg", "image", i,
          lambda x: (x.width, x.height) == (800, 1200) and exif(x).get(0x010F) == "Kamera" and exif(x).get(0x0112, 1) == 1)
    check("image strip", "foto.jpg", "image", replace(i, strip_meta=True), lambda x: not exif(x))
    check("image gri16", "gri16.png", "image", replace(i, fmt="png"), lambda x: 120 < px(x.path, (10, 128))[0] < 136)
    for fmt in images.SIZE_LIMIT:
        check(f"image max {fmt}", "foto.jpg", "image", replace(i, fmt=fmt, max_kb=20), lambda x: x.size <= 20_000)
    check("image percent", "foto.jpg", "image", replace(i, size_mode="percent", size_value=50), size(400, 600))
    check("image long", "foto.jpg", "image", replace(i, size_mode="long", size_value=600), size(400, 600))
    check("image width", "foto.jpg", "image", replace(i, size_mode="exact", width=100), size(100, 150))
    check("image exact", "foto.jpg", "image", replace(i, size_mode="exact", width=300, height=100, keep_ratio=False),
          size(300, 100))
    check("image everything", "saydam.png", "image", replace(
        i, fmt="png", aspect="circle", rotate=270, flip="h", brightness=10, contrast=10, saturation=20, sharpen=True,
        blur=2, auto_enhance=True, grayscale=True, watermark="çok uzun bir filigran yazısı " * 3), size(200, 200))
    many = ["foto.jpg", "saydam.png", "cmyk.jpg"]
    for fmt in images.MERGE:
        test = {"mp4": lambda x: near(x.duration, 3), "pdf": None}.get(fmt, lambda x: x.frames == 3)
        check(f"merge {fmt}", many, "image", Options(fmt=fmt, seconds=1), test)
    for run in runs:
        run.result()

    # cancelling leaves nothing behind
    before = set(results.rglob("*"))
    job = Converter(ConvertRequest([str(samples / clip)], "video", Options(fmt="webm", codec="av1"), str(results)),
                    lambda kind, *a: kind == "progress" and job.cancel())
    try:
        job.run()
        failed.append("cancel")
    except Cancelled:
        pass
    assert set(results.rglob("*")) == before, "cancel left files behind"
    assert not list(results.rglob("*.zc-part.*"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        samples, results = Path(tmp) / "in", Path(tmp) / "out"
        samples.mkdir()
        results.mkdir()
        make_samples(samples)
        main()
    print(f"{len(runs) - len(failed)}/{len(runs)} ok")
    sys.exit(1 if failed else 0)
