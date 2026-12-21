"""Background QObject worker for recursive filesystem scanning."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Signal, Slot

from app.services.filesystem_scanner import FilesystemScanner


class ScanWorker(QObject):
    """Runs `FilesystemScanner.scan` on a dedicated QThread."""

    progress = Signal(int, str)
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        root_path: str,
        scanner: FilesystemScanner | None = None,
    ) -> None:
        super().__init__()
        self._root_path = root_path
        self._scanner = scanner or FilesystemScanner()
        self._cancel_event = threading.Event()
        self._last_emit = 0.0

    def request_cancel(self) -> None:
        """Signal the scanner to stop cleanly at the next safe checkpoint."""
        self._cancel_event.set()

    def _handle_progress(self, count: int, current_dir: str) -> None:
        now = time.monotonic()
        if count == 1 or count % 25 == 0 or (now - self._last_emit) >= 0.06:
            self._last_emit = now
            self.progress.emit(count, current_dir)

    @Slot()
    def run(self) -> None:
        """Execute the filesystem scan and emit completion or failure signals."""
        try:
            result = self._scanner.scan(
                self._root_path,
                progress_callback=self._handle_progress,
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)
        finally:
            self.done.emit()

