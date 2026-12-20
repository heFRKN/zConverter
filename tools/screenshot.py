"""Capture README screenshots: python tools/screenshot.py <out_dir>"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zconverter.i18n import set_language  # noqa: E402

set_language(sys.argv[2] if len(sys.argv) > 2 else "en")  # before any UI module builds its text

from zconverter.core import profiles  # noqa: E402
from zconverter.core.downloader import Request  # noqa: E402
from zconverter.core.paths import ffmpeg_exe  # noqa: E402
from zconverter.core.settings import Settings  # noqa: E402
from zconverter.main import build_app  # noqa: E402
from zconverter.ui.jobs import Job  # noqa: E402
from zconverter.ui.window import MainWindow  # noqa: E402

DEMO_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs")
    out.mkdir(parents=True, exist_ok=True)
    app = build_app(sys.argv)
    win = MainWindow(Settings())
    win.resize(1200, 900)
    win.show()

    demo_dir = tempfile.TemporaryDirectory()

    def with_demo_files(convert_page):
        video = Path(demo_dir.name) / "Holiday.mp4"
        ff = [ffmpeg_exe(), "-y", "-loglevel", "error"]
        subprocess.run([*ff, "-f", "lavfi", "-i", "gradients=s=1280x720:d=8:c0=0x990033:c1=0x1b2a4a:speed=0.03", "-f",
                        "lavfi", "-i", "sine=220:d=8", "-pix_fmt", "yuv420p", str(video)], check=True)
        subprocess.run([*ff, "-i", str(video), "-vn", str(video.with_name("Interview.wav"))], check=True)
        subprocess.run([*ff, "-i", str(video), "-frames:v", "1", str(video.with_name("Photo.jpg"))], check=True)
        convert_page.add_files([demo_dir.name])
        convert_page.panels["video"]._toggle()

    page = win.download_page
    demo = [
        ("https://open.spotify.com/track/x", "audio", "mp3", "Rick Astley - Never Gonna Give You Up", "done"),
        ("https://x.com/NASA/status/1", "video", "mp4", "NASA - Liftoff", 0.62),
    ]
    for url, mode, fmt, title, state in demo:
        job = Job(Request(url, mode=mode, fmt=fmt))
        page.queue.add(job)
        job.title.emit(title)
        if state == "done":
            job.state = "done"
            job.done.emit([f"C:/Downloads/{title}.{fmt}"])
        else:
            job.progress.emit(state, "18.4 MB / 29.6 MB  ·  6.2 MB/sn  ·  0:02 kaldı")
    page.set_url(DEMO_URL)

    def select_range():
        ed = page.editor
        ed.timeline.set_range(4.0, 12.5)
        ed._sync()
        ed._load_cut("start")
        ed._load_cut("end")
        QTimer.singleShot(6000, shot_download)

    def shot_download():
        win.grab().save(str(out / "download.png"))
        win.group.button(1).setChecked(True)
        win._go(1)
        with_demo_files(win.convert_page)
        QTimer.singleShot(3000, shot_convert)

    def shot_convert():
        win.grab().save(str(out / "convert.png"))
        win.group.button(2).setChecked(True)
        win._go(2)
        prof_page = win.stack.currentWidget()
        prof_page.handle.setText("NASA")
        prof_page._fetched(profiles.fetch("NASA", "youtube"))
        prof_page.target.set_index(1)
        prof_page.ratio_seg.set_index(4)  # banner cropped to 3:1
        prof_page.target.set_index(0)
        prof_page.ratio_seg.set_index(2)  # circle profile picture
        QTimer.singleShot(2500, shot_profile)

    def shot_profile():
        win.grab().save(str(out / "profile.png"))
        win.group.button(3).setChecked(True)
        win._go(3)
        QTimer.singleShot(600, shot_rest)

    def shot_rest():
        win.grab().save(str(out / "settings.png"))
        win.group.button(4).setChecked(True)
        win._go(4)
        QTimer.singleShot(600, lambda: (win.grab().save(str(out / "legal.png")), app.quit()))

    QTimer.singleShot(7000, select_range)
    app.exec()


if __name__ == "__main__":
    main()
