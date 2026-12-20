from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..core.convert import Converter, ConvertRequest
from ..core.downloader import Cancelled, Downloader, Request, humanize, needs_login


class Job(QObject):
    title = Signal(str)
    progress = Signal(object, str)
    status = Signal(str)
    done = Signal(list)
    failed = Signal(str, bool)  # message, login would help
    cancelled = Signal()

    def __init__(self, req):
        super().__init__()
        self.req = req
        self.state = "queued"  # queued | running | done | failed | cancelled
        self.note = ""  # extra text for the finished row
        self._engine: Downloader | Converter | None = None

    def make_engine(self, emit: Callable) -> Downloader | Converter:
        return Downloader(replace(self.req), emit)

    def explain(self, error: Exception) -> tuple[str, bool]:
        return humanize(error), needs_login(error)

    def cancel(self):
        if self.state == "queued":
            self.state = "cancelled"
            self.cancelled.emit()
        elif self._engine:
            self._engine.cancel()


class ConvertJob(Job):
    req: ConvertRequest

    def make_engine(self, emit):
        return Converter(replace(self.req, options=replace(self.req.options)), emit)

    def explain(self, error):
        return str(error) or error.__class__.__name__, False


class _JobRunner(QRunnable):
    def __init__(self, job: Job):
        super().__init__()
        self.job = job

    def run(self):
        job = self.job
        if job.state != "queued":
            return
        engine = job._engine = job.make_engine(lambda kind, *a: getattr(job, kind).emit(*a))
        job.state = "running"
        try:
            paths = engine.run()
        except Cancelled:
            job.state = "cancelled"
            job.cancelled.emit()
        except Exception as e:
            job.state = "failed"
            job.failed.emit(*job.explain(e))
        else:
            job.state = "done"
            job.note = getattr(engine, "note", "")
            job.done.emit(paths)


class JobManager(QObject):
    added = Signal(Job)

    def __init__(self, parallel: int, job_type: type[Job] = Job):
        super().__init__()
        self.job_type = job_type
        self._jobs: list[Job] = []
        self.pool = QThreadPool(self)
        self.set_parallel(parallel)

    def set_parallel(self, n: int):
        self.pool.setMaxThreadCount(max(1, min(4, n)))

    def cancel_all(self):
        for job in self._jobs:
            if job.state in ("queued", "running"):
                job.cancel()

    def submit(self, req: Request | ConvertRequest) -> Job:
        job = self.job_type(req)
        self._jobs = [j for j in self._jobs if j.state in ("queued", "running")] + [job]
        self.added.emit(job)
        self.pool.start(_JobRunner(job))
        return job


class _Signals(QObject):
    ok = Signal(object)
    err = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn, signals):
        super().__init__()
        self.fn = fn
        self.signals = signals

    def run(self):
        try:
            result = self.fn()
        except Exception as e:
            self.signals.err.emit(str(e) or e.__class__.__name__)
        else:
            self.signals.ok.emit(result)


def run_async(fn: Callable, on_ok: Callable, on_err: Callable, parent: QObject,
              pool: QThreadPool | None = None, priority: int = 0) -> None:
    """Run fn on a thread pool and deliver the result on the GUI thread."""
    signals = _Signals(parent)
    signals.ok.connect(on_ok)
    signals.err.connect(on_err)
    signals.ok.connect(signals.deleteLater)
    signals.err.connect(signals.deleteLater)
    (pool or QThreadPool.globalInstance()).start(_Task(fn, signals), priority)
