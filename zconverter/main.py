import os
import sys

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QDialog

from . import APP_NAME, AUTHOR, TERMS_VERSION, __version__
from .core.paths import app_dir, resource
from .core.settings import Settings
from .i18n import set_language, system_language
from .ui import icons, theme


def _prepare_streams():
    # A windowed build has no console; libraries that print must not crash.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def _write_chevron():
    path = app_dir() / "chevron.svg"
    path.write_text(icons.svg("chevron", theme.TEXT_2, 2), encoding="utf-8")
    return path


def build_app(argv) -> QApplication:
    _prepare_streams()
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{AUTHOR}.{APP_NAME}")
        except (AttributeError, OSError):
            pass
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(AUTHOR)
    font = QFont(theme.FONT_TEXT)
    font.setPixelSize(13)
    app.setFont(font)
    app.setStyleSheet(theme.stylesheet(_write_chevron()))
    icon_path = resource("assets/icon.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    return app


def _try_converting() -> str:
    """A picture to every image format, the last one a video, and that to a GIF."""
    import tempfile
    from pathlib import Path

    from PIL import Image

    from .core import images
    from .core.convert import Converter, ConvertRequest, Options

    made = []
    with tempfile.TemporaryDirectory() as tmp:
        src = str(Path(tmp) / "test.png")
        Image.new("RGB", (320, 240), "crimson").save(src)

        def convert(path, target, **options):
            made.append(Path(Converter(ConvertRequest([path], target, Options(**options), tmp), lambda *a: None).run()[0]))
            return str(made[-1])

        for fmt in images.FORMATS:
            video = convert(src, "image", fmt=fmt, seconds=1, watermark="zC")
        convert(video, "anim", fmt="gif")
        return " ".join(p.suffix for p in made)


def _selftest(app) -> int:
    """`zConverter.exe --selftest`: checks the bundled pieces work, writes selftest.txt in the app folder."""
    from PySide6.QtCore import QTimer

    from .core import probe
    from .ui.login_dialog import LoginDialog

    lines = []
    try:
        info = probe.probe("https://www.youtube.com/watch?v=jNQXAC9IVRw")
        lines.append(f"probe ok: {info.title} {info.duration}s")
        lines.append(f"frame ok: {len(probe.frame(info.video, 5))} bytes")
    except Exception as e:  # report, don't crash
        lines.append(f"probe/frame FAILED: {e}")
    try:
        info = probe.probe("https://www.tiktok.com/@nasa/video/7679483952507276558")
        lines.append(f"tiktok ok: {info.duration}s, frame {len(probe.frame(info.video, 3))} bytes")
    except Exception as e:
        lines.append(f"tiktok FAILED: {e}")
    try:
        lines.append("convert ok: " + _try_converting())
    except Exception as e:
        lines.append(f"convert FAILED: {e}")
    dlg = LoginDialog("reddit")
    dlg.show()

    def finish():
        lines.append(f"login browser cookies: {len(dlg._cookies)}")
        (app_dir() / "selftest.txt").write_text("\n".join(lines), encoding="utf-8")
        dlg.reject()
        app.quit()

    QTimer.singleShot(15000, finish)
    return app.exec()


def main() -> int:
    settings = Settings.load()
    set_language(settings.language or system_language())  # before any UI text is built
    app = build_app(sys.argv)
    if "--selftest" in sys.argv:
        return _selftest(app)
    from .ui.legal_page import ConsentDialog
    from .ui.window import MainWindow

    if settings.accepted_terms < TERMS_VERSION:
        if ConsentDialog().exec() != QDialog.DialogCode.Accepted:
            return 0
        settings.accepted_terms = TERMS_VERSION
        settings.save()
    win = MainWindow(settings)
    win.show()
    return app.exec()
