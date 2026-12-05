"""Background result loading and optional integration with the AI CLI."""

from dataclasses import dataclass
import json
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QRunnable, Signal

from .data import DataError, Pair, read_bundle


class BundleSignals(QObject):
    loaded = Signal(object)
    failed = Signal(str)


class BundleTask(QRunnable):
    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder
        self.signals = BundleSignals()

    def run(self):
        try:
            bundle = read_bundle(self.folder)
        except (DataError, OSError, ValueError) as error:
            self.signals.failed.emit(str(error))
        else:
            self.signals.loaded.emit(bundle)


@dataclass(frozen=True)
class AnalysisCommand:
    program: str
    prefix: tuple[str, ...] = ()


class AnalysisRunner(QObject):
    progress = Signal(str, int)
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self._read_stdout)
        self.process.readyReadStandardError.connect(self._read_stderr)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._process_error)
        self._output: Path | None = None
        self._stdout = b""
        self._stderr = b""
        self._reported_error = ""
        self._cancelled = False

    @property
    def active(self) -> bool:
        return self._output is not None

    def start(self, command: AnalysisCommand, pair: Pair, output: Path):
        if self.active:
            raise DataError("Một lần phân tích đang chạy.")
        output.mkdir(parents=True, exist_ok=False)
        self._output = output
        self._stdout = self._stderr = b""
        self._reported_error = ""
        self._cancelled = False
        self.progress.emit("Đang khởi động chương trình AI…", -1)
        args = [
            *command.prefix,
            "--front", str(pair.clips["front"].path),
            "--rear", str(pair.clips["rear"].path),
            "--pair-id", pair.pair_id,
            "--output-dir", str(output),
        ]
        self.process.start(command.program, args)

    def cancel(self):
        if self.active:
            self._cancelled = True
            self.process.kill()

    def _read_stdout(self):
        content = self._stdout + bytes(self.process.readAllStandardOutput())
        *lines, self._stdout = content.split(b"\n")
        for line in lines:
            self._read_event(line)
        self._stdout = self._stdout[-16384:]

    def _read_event(self, line: bytes):
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            return
        if not isinstance(event, dict):
            return
        status = event.get("status")
        message = event.get("message") or event.get("stage")
        if status == "running":
            percent = event.get("progress")
            if type(percent) is not int or not 0 <= percent <= 100:
                percent = -1
            self.progress.emit(str(message or "Đang phân tích…"), percent)
        elif status == "failed":
            self._reported_error = str(message or "Chương trình AI báo phân tích thất bại.")

    def _read_stderr(self):
        self._stderr = (self._stderr + bytes(self.process.readAllStandardError()))[-4096:]

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self.active:
            self._output = None
            self.failed.emit("Không khởi động được chương trình AI. " + self.process.errorString())

    def _finished(self, code, exit_status):
        if not self.active:
            return
        self._read_stdout()
        self._read_event(self._stdout)
        self._read_stderr()
        output, self._output = self._output, None
        if self._cancelled:
            self.cancelled.emit()
        elif code or exit_status != QProcess.ExitStatus.NormalExit or self._reported_error:
            message = self._reported_error or self._stderr.decode("utf-8", errors="replace").strip()
            self.failed.emit(message or f"Chương trình AI kết thúc với mã {code}.")
        elif not (output / "manifest.json").is_file():
            self.failed.emit("Chương trình AI đã kết thúc nhưng chưa tạo manifest.json.")
        else:
            self.completed.emit(output)
