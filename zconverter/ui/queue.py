"""The list of running and finished jobs, shared by the download and convert pages."""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from ..i18n import t, upper
from . import icons, theme
from .jobs import Job, JobManager
from .widgets import Badge, Card, ElidedLabel, ProgressLine, hbox, icon_button, label, link_button


class JobRow(Card):
    def __init__(self, job: Job, queue: "JobQueue", badge: str, title: str, meta: str):
        super().__init__(radius=10, padding=12)
        self.job = job
        self.queue = queue
        self.paths: list[str] = []

        self.title = ElidedLabel(title)
        self.title.setStyleSheet("font-weight: 600;")
        self.status = ElidedLabel(t("Sırada"), middle=True)
        self.status.setObjectName("Caption")
        self.bar = ProgressLine()

        self.btn_auth = QPushButton(" " + t("Giriş yap"))
        self.btn_auth.setIcon(icons.icon("key", theme.TEXT_2))
        self.btn_auth.setIconSize(QSize(15, 15))
        self.btn_auth.setMinimumHeight(30)
        self.btn_open = icon_button("folder", t("Klasörde göster"))
        self.btn_retry = icon_button("retry", t("Tekrar dene"))
        self.btn_x = icon_button("x", t("İptal et"))
        for b in (self.btn_auth, self.btn_open, self.btn_retry):
            b.hide()
        self.btn_auth.clicked.connect(lambda: queue.sign_in and queue.sign_in(self))
        self.btn_open.clicked.connect(self._open)
        self.btn_retry.clicked.connect(lambda: queue.retry(self))
        self.btn_x.clicked.connect(self._x)

        mid = QVBoxLayout()
        mid.setSpacing(4)
        mid.addWidget(self.title)
        mid.addWidget(self.status)
        mid.addSpacing(3)
        mid.addWidget(self.bar)
        self.layout().addLayout(hbox(Badge(badge), 4, mid, 14, label(meta, "Caption"), self.btn_auth,
                                     self.btn_retry, self.btn_open, self.btn_x, spacing=8, stretch=(mid,)))

        job.title.connect(self.title.setText)
        job.status.connect(self._status)
        job.progress.connect(self._progress)
        job.done.connect(self._done)
        job.failed.connect(self._failed)
        job.cancelled.connect(self._cancelled)

    def _status(self, text):
        self.status.setText(text)
        self.bar.set_value(None)

    def _progress(self, value, text):
        self.status.setText(text)
        self.bar.set_value(value)

    def _finished(self):
        self.btn_x.setToolTip(t("Listeden kaldır"))

    def _done(self, paths):
        self.paths = paths
        n = len(paths)
        parts = [t("Tamamlandı · {n} dosya", n=n) if n > 1 else t("Tamamlandı"), self.job.note,
                 str(Path(paths[0]).parent if n > 1 else Path(paths[0]))]
        self.status.setText(" · ".join(p for p in parts if p))
        self.bar.set_value(1.0)
        self.btn_open.show()
        self._finished()

    def _failed(self, msg, login):
        self.status.setText(msg)
        self.status.setToolTip(msg)
        self.status.setStyleSheet(f"color: {theme.ERROR};")
        self.bar.set_value(1.0, error=True)
        self.btn_retry.show()
        self.btn_auth.setVisible(login)
        self._finished()

    def _cancelled(self):
        self.status.setText(t("İptal edildi"))
        self.bar.set_value(0)
        self.btn_retry.show()
        self._finished()

    def _open(self):
        if not self.paths:
            return
        target = self.paths[0]
        if os.path.exists(target):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(target).parent)))

    def _x(self):
        if self.job.state in ("queued", "running"):
            self.job.cancel()
        else:
            self.queue.remove(self)


class JobQueue(QWidget):
    """describe(req) -> (badge, title, meta) for a new row. sign_in(row) handles its 'Sign in' button."""

    def __init__(self, manager: JobManager, describe: Callable, empty: str, open_output: Callable,
                 sign_in: Callable | None = None):
        super().__init__()
        self.manager = manager
        self.describe = describe
        self.sign_in = sign_in
        self.rows: list[JobRow] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addLayout(hbox(label(upper(t("Kuyruk")), "Section"), None, link_button(t("Klasörü aç"), open_output), 14,
                           link_button(t("Bitenleri temizle"), self.clear_finished)))
        lay.addSpacing(6)
        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(6)
        self.empty = label(empty, "Caption")
        self.empty.setMinimumHeight(48)
        self.list_lay.addWidget(self.empty)
        lay.addLayout(self.list_lay)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        manager.added.connect(self.add)

    def add(self, job: Job):
        self.empty.hide()
        row = JobRow(job, self, *self.describe(job.req))
        self.rows.insert(0, row)
        self.list_lay.insertWidget(0, row)

    def retry(self, row: JobRow):
        self.remove(row)
        self.manager.submit(row.job.req)

    def remove(self, row: JobRow):
        if row in self.rows:
            self.rows.remove(row)
        row.setParent(None)
        row.deleteLater()
        self.empty.setVisible(not self.rows)

    def clear_finished(self):
        for row in [r for r in self.rows if r.job.state in ("done", "cancelled", "failed")]:
            self.remove(row)
