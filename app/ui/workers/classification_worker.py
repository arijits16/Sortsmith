"""Background QObject workers for Ollama status checks and file classification."""

from __future__ import annotations

import threading
from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal, Slot

from app.models.extraction_result import ExtractionResult
from app.models.file_metadata import FileMetadata
from app.services.classification_service import ClassificationService
from app.services.ollama_client import OllamaClient


class OllamaStatusWorker(QObject):
    """Checks local Ollama availability and installed models off the UI thread."""

    finished = Signal(object)
    done = Signal()

    def __init__(
        self,
        model: str | None = None,
        client: OllamaClient | None = None,
    ) -> None:
        super().__init__()
        self._model = model
        self._client = client or OllamaClient()

    @Slot()
    def run(self) -> None:
        try:
            status = self._client.check_status(self._model)
            self.finished.emit(status)
        finally:
            self.done.emit()


class ClassificationWorker(QObject):
    """Sequentially classifies discovered files on a dedicated QThread."""

    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        files: Sequence[FileMetadata],
        *,
        model: str | None = None,
        extraction_cache: dict[str, ExtractionResult] | None = None,
        service: ClassificationService | None = None,
    ) -> None:
        super().__init__()
        self._files = tuple(files)
        self._model = model
        self._extraction_cache = dict(extraction_cache) if extraction_cache else {}
        self._service = service or ClassificationService()
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        """Request cooperative cancellation before the next file starts."""
        self._cancel_event.set()

    @Slot()
    def run(self) -> None:
        try:
            result = self._service.classify_batch(
                self._files,
                model=self._model,
                extraction_cache=self._extraction_cache,
                progress_callback=lambda done, total, name: self.progress.emit(done, total, name),
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)
        finally:
            self.done.emit()

