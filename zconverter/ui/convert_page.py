"""Convert files on this computer: add files, pick what they should become, queue them."""

from pathlib import Path

from PIL import ImageOps
from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFileDialog, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..core import files, images, media, probe
from ..core.convert import ConvertRequest, Options
from ..core.settings import Settings
from ..i18n import t, upper
from . import icons, theme
from .convert_options import AudioPanel, ImagePanel, VideoPanel
from .jobs import JobManager, run_async
from .location import SaveLocation, open_folder
from .queue import JobQueue
from .trim_editor import TrimEditor
from .widgets import Card, ElidedLabel, ProgressLine, Segmented, Thumb, Toggle, hbox, icon_button, label, link_button

LIST_HEIGHT = 264  # about five files; longer lists scroll


def _load(path: str) -> tuple[files.FileInfo, bytes | tuple | None]:
    """What's in the file, with a small preview: JPEG bytes, or (pixels, width, height)."""
    info = files.inspect(path)
    preview = None
    try:
        if info.kind == "image":
            im = images.open_image(path)
            im.draft("RGB", (256, 256))  # large JPEGs: decode a small version
            im.thumbnail((128, 128))
            im = ImageOps.exif_transpose(im).convert("RGBA")
            preview = im.tobytes(), im.width, im.height
        elif info.video is not None:
            preview = probe.frame(probe.Stream(path), min(1.0, (info.duration or 0) / 2), width=128)
    except Exception:
        pass  # the file itself is fine, it just has no picture to show
    return info, preview


class FileRow(QWidget):
    def __init__(self, path: str, page: "ConvertPage"):
        super().__init__()
        self.path = path
        self.info: files.FileInfo | None = None
        self.kind = files.kind_of(path)
        self.thumb = Thumb(56, 36)
        self.thumb.set_pixmap(None, Path(path).suffix.lstrip(".").upper()[:5])
        name = ElidedLabel(Path(path).name, middle=True)
        name.setToolTip(path)
        self.meta = label(t("Okunuyor"), "Caption")
        remove = icon_button("x", t("Listeden kaldır"))
        remove.clicked.connect(lambda: page.remove_file(self))
        self.setLayout(hbox(self.thumb, 4, name, 12, self.meta, remove, spacing=8, stretch=(name,), margins=(0, 4, 6, 4)))

    def loaded(self, info: files.FileInfo, preview):
        self.info, self.kind = info, info.kind
        parts = []
        if info.duration:
            parts.append(media.format_time(info.duration))
        if info.width:
            parts.append(f"{info.width} × {info.height}")
        if info.frames > 1:
            parts.append(t("{n} kare", n=info.frames))
        self.meta.setText(" · ".join([*parts, media.format_size(info.size)]))
        px = QPixmap()
        if isinstance(preview, tuple):
            data, w, h = preview
            px = QPixmap.fromImage(QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888))
        elif preview:
            px.loadFromData(preview)
        if not px.isNull():
            self.thumb.set_pixmap(px)

    def failed(self, message: str):
        self.kind = None  # left out when converting
        self.meta.setText(message)
        self.meta.setObjectName("Error")
        self.meta.style().polish(self.meta)


class ConvertPage(QWidget):
    def __init__(self, settings: Settings, manager: JobManager):
        super().__init__()
        self.settings = settings
        self.manager = manager
        self.rows: list[FileRow] = []
        self._kinds: list[str] = []
        self._trimmed: str | None = None  # path loaded in the trim editor
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(36, 30, 36, 28)
        root.setSpacing(6)
        root.addWidget(label(t("Dönüştür"), "H1"))
        root.addWidget(label(t("Video, ses ve fotoğraflarını başka biçimlere çevir. Her şey bu bilgisayarda yapılır, "
                               "asıl dosyana dokunulmaz."), "Sub"))
        root.addSpacing(14)

        # ---------------- files
        card = Card(padding=16)
        card.layout().setSpacing(10)
        root.addWidget(card)
        add = self._button("plus", t("Dosya ekle"), self._pick_files)
        add_dir = self._button("folder", t("Klasör ekle"), self._pick_folder)
        self.hint = label(t("ya da dosyaları pencereye sürükle"), "Caption")
        self.clear = link_button(t("Listeyi temizle"), self.clear_files)
        card.layout().addLayout(hbox(add, add_dir, 4, self.hint, None, self.clear))
        self.busy = ProgressLine()
        self.busy.hide()
        card.layout().addWidget(self.busy)
        self.list = QScrollArea()
        self.list.setWidgetResizable(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.list_lay = QVBoxLayout(inner)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(0)
        self.list_lay.addStretch(1)
        self.list.setWidget(inner)
        card.layout().addWidget(self.list)
        self.location = SaveLocation(settings)
        self.beside = Toggle(t("Asıl dosyanın yanına kaydet"), checked=settings.convert_beside)
        self.beside.toggled.connect(self._on_beside)
        self.location.setEnabled(not settings.convert_beside)
        card.layout().addLayout(hbox(self.location, 10, self.beside, stretch=(self.location,)))

        # ---------------- options
        self.options = Card(padding=20)
        c = self.options.layout()
        c.setSpacing(16)
        root.addSpacing(10)
        root.addWidget(self.options)
        self.tabs = Segmented([""])
        self.tabs.changed.connect(lambda _: self._show_kind())
        self.tab_hint = label(t("Her türün ayarı ayrı. Dönüştürünce hepsi kuyruğa girer."), "Caption")
        self.tab_row = QWidget()
        self.tab_row.setLayout(hbox(self.tabs, 4, self.tab_hint, None))
        c.addWidget(self.tab_row)
        self.panels = {"video": VideoPanel(AudioPanel()), "audio": AudioPanel(), "image": ImagePanel()}
        for panel in self.panels.values():
            c.addWidget(panel)

        self.trim_box = QWidget()
        tb = QVBoxLayout(self.trim_box)
        tb.setContentsMargins(0, 4, 0, 0)
        tb.setSpacing(10)
        tb.addLayout(hbox(label(upper(t("Kırp")), "Section"),
                          label(t("Tutamakları sürükle ya da zamanı yaz. Seçili aralık dönüştürülür."), "Caption"),
                          None, spacing=10))
        self.editor = TrimEditor()
        tb.addWidget(self.editor)
        c.addWidget(self.trim_box)

        self.go = QPushButton(t("Dönüştür"))
        self.go.setObjectName("Primary")
        self.go.setIcon(icons.icon("convert", "#FFFFFF"))
        self.go.setIconSize(QSize(16, 16))
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self.start)
        self.total = label("", "Caption")
        c.addLayout(hbox(None, self.total, 4, self.go))

        # ---------------- queue
        root.addSpacing(20)
        self.queue = JobQueue(manager, self._describe, t("Henüz bir şey yok. Dönüştürdüklerin burada görünecek."),
                              lambda: open_folder(settings.output_dir))
        root.addWidget(self.queue)
        root.addStretch(1)
        self._refresh()

    @staticmethod
    def _button(icon: str, text: str, action) -> QPushButton:
        b = QPushButton(" " + text)
        b.setIcon(icons.icon(icon, theme.TEXT_2))
        b.setIconSize(QSize(15, 15))
        b.setMinimumHeight(42)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: action())
        return b

    # ------------------------------------------------------------ files

    def _pick_files(self):
        def pattern(*sets):
            return " ".join(f"*.{e}" for s in sets for e in sorted(s))

        picked, _ = QFileDialog.getOpenFileNames(self, t("Dosya ekle"), "", ";;".join((
            f"{t('Desteklenen dosyalar')} ({pattern(files.VIDEO_IN, files.AUDIO_IN, files.IMAGE_IN)})",
            f"{t('Video')} ({pattern(files.VIDEO_IN)})", f"{t('Ses')} ({pattern(files.AUDIO_IN)})",
            f"{t('Görsel')} ({pattern(files.IMAGE_IN)})")))
        self.add_files(picked)

    def _pick_folder(self):
        if path := QFileDialog.getExistingDirectory(self, t("Klasör ekle")):
            self.add_files([path])

    def add_files(self, paths: list[str]):
        if not paths:
            return
        self.hint.setText(t("Dosyalar aranıyor"))
        run_async(lambda: files.expand(paths), self._add_found, self.hint.setText, self, pool=self.pool)

    def _add_found(self, paths: list[str]):
        have = {r.path for r in self.rows}
        new = [p for p in dict.fromkeys(str(Path(p)) for p in paths) if p not in have]
        self.hint.setText(t("ya da dosyaları pencereye sürükle") if paths else t("Desteklenen bir dosya bulunamadı."))
        for path in new:
            row = FileRow(path, self)
            self.rows.append(row)
            self.list_lay.insertWidget(self.list_lay.count() - 1, row)

            def ok(result, row=row):
                if row in self.rows:
                    row.loaded(*result)
                    self._refresh()

            def err(message, row=row):
                if row in self.rows:
                    row.failed(message)
                    self._refresh()

            run_async(lambda path=path: _load(path), ok, err, self, pool=self.pool)
        self._refresh()

    def remove_file(self, row: FileRow):
        self.rows.remove(row)
        row.setParent(None)
        row.deleteLater()
        self._refresh()

    def clear_files(self):
        for row in list(self.rows):
            self.remove_file(row)

    def _of(self, kind: str) -> list[FileRow]:
        return [r for r in self.rows if r.kind == kind]

    def _ready(self) -> list[FileRow]:
        return [r for r in self.rows if r.kind and r.info]

    # ------------------------------------------------------------ what's on screen

    def _refresh(self):
        self.list.setVisible(bool(self.rows))
        self.clear.setVisible(bool(self.rows))
        self.list.setFixedHeight(min(LIST_HEIGHT, 44 * len(self.rows)))
        loading = any(r.kind and not r.info for r in self.rows)
        self.busy.setVisible(loading)
        self.busy.set_value(None if loading else 0)

        current = self._kinds[self.tabs.index()] if self._kinds else None
        self._kinds = [k for k in files.KINDS if self._of(k)]
        names = {"video": t("Video"), "audio": t("Ses"), "image": t("Görsel")}
        self.options.setVisible(bool(self._kinds))
        self.tab_row.setVisible(len(self._kinds) > 1)
        if self._kinds:
            self.tabs.set_items([f"{names[k]} ({len(self._of(k))})" for k in self._kinds])
            self.tabs.set_index(self._kinds.index(current) if current in self._kinds else 0, animate=False, emit=False)
        n = len(self._ready())
        self.total.setText(t("{n} dosya", n=n) if n > 1 else "")
        self.go.setEnabled(n > 0 and not loading)
        self.panels["image"].set_count(len(self._of("image")))
        self._show_kind()

    def _show_kind(self):
        kind = self._kinds[self.tabs.index()] if self._kinds else None
        for k, panel in self.panels.items():
            panel.setVisible(k == kind)
        # trimming needs a single clip; with several, each is converted whole
        row = self._trim_row(kind)
        self.trim_box.setVisible(row is not None)
        if row is None:
            self.editor.stop()
        elif row.path != self._trimmed:
            self._trimmed = row.path
            stream = probe.Stream(row.path)
            self.editor.load(probe.MediaInfo(row.path, "", duration=row.info.duration,
                                             video=stream if row.info.video is not None else None,
                                             audio=stream if row.info.audio is not None else None))
        if not any(r.path == self._trimmed for r in self.rows):
            self._trimmed = None

    def _trim_row(self, kind: str | None) -> FileRow | None:
        rows = self._of(kind) if kind in ("video", "audio") else []
        return rows[0] if len(rows) == 1 and rows[0].info and (rows[0].info.duration or 0) > 1 else None

    def _on_beside(self, on: bool):
        self.settings.convert_beside = on
        self.settings.save()
        self.location.setEnabled(not on)

    # ------------------------------------------------------------ start

    def start(self):
        self.editor.stop()
        for kind in self._kinds:
            panel = self.panels[kind]
            rows = [r for r in self._of(kind) if r.info]
            trim = self._trim_row(kind)
            merged = kind == "image" and panel.merging
            for group in [rows] if merged else [[r] for r in rows]:
                if not group:
                    continue
                o = Options(gpu=self.settings.gpu, keep_date=self.settings.keep_date)
                panel.fill(o)
                if trim and group[0] is trim and trim.path == self._trimmed:
                    o.start, o.end = self.editor.range()
                self.manager.submit(ConvertRequest([r.path for r in group], panel.target, o,
                                                   "" if self.settings.convert_beside else self.settings.output_dir))

    @staticmethod
    def _describe(req: ConvertRequest) -> tuple[str, str, str]:
        first, o = Path(req.paths[0]), req.options
        title = first.name
        if len(req.paths) > 1:
            title += " " + t("ve {n} dosya daha", n=len(req.paths) - 1)
        fmt = {"alac": "M4A", "apng": "PNG"}.get(o.fmt, o.fmt.upper())
        meta = f"{first.suffix.lstrip('.').upper()} → {fmt}"
        if o.start is not None or o.end is not None:
            end = media.format_time(o.end) if o.end is not None else t("son")
            meta += f" · {media.format_time(o.start or 0)}–{end}"
        return fmt[:4], title, meta
