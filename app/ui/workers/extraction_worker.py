"""Background QObject worker for document text extraction."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal, Slot

from app.services.document_extractor import DocumentExtractor


class ExtractionWorker(QObject):
    """Runs `DocumentExtractor.extract` on a dedicated QThread."""

    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        file_path: str,
        extractor: DocumentExtractor | None = None,
    ) -> None:
        super().__init__()
        self._file_path = file_path
        self._extractor = extractor or DocumentExtractor()

    @Slot()
    def run(self) -> None:
        """Execute extraction off the UI thread and emit the structured result."""
        try:
            result = self._extractor.extract(self._file_path)
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)
        finally:
            self.done.emit()

