"""Background QObject worker for SHA-256 duplicate detection."""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal, Slot

from app.models.file_metadata import FileMetadata
from app.services.duplicate_detector import DuplicateDetector


class DuplicateWorker(QObject):
    """Runs `DuplicateDetector.detect` on a dedicated QThread."""

    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        root_path: str,
        files: Sequence[FileMetadata],
        detector: DuplicateDetector | None = None,
    ) -> None:
        super().__init__()
        self._root_path = root_path
        self._files = tuple(files)
        self._detector = detector or DuplicateDetector()
        self._cancel_event = threading.Event()
        self._last_emit = 0.0

    def request_cancel(self) -> None:
        """Request cooperative cancellation at the next safe checkpoint."""
        self._cancel_event.set()

    def _handle_progress(self, hashed: int, total: int, filename: str) -> None:
        now = time.monotonic()
        if hashed == 1 or hashed == total or (now - self._last_emit) >= 0.06:
            self._last_emit = now
            self.progress.emit(hashed, total, filename)

    @Slot()
    def run(self) -> None:
        """Execute duplicate detection off the UI thread."""
        try:
            result = self._detector.detect(
                self._root_path,
                self._files,
                progress_callback=self._handle_progress,
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)
        finally:
            self.done.emit()

