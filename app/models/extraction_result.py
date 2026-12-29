"""Structured models for document content extraction results and limits."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

DEFAULT_MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB
DEFAULT_MAX_EXTRACTED_CHARS = 100_000
DEFAULT_MAX_PDF_PAGES = 200
DEFAULT_MAX_CSV_ROWS = 1_000


class ExtractionStatus(str, Enum):
    """Explicit outcome states for document content extraction."""

    SUCCESS = "SUCCESS"
    EMPTY = "EMPTY"
    UNSUPPORTED = "UNSUPPORTED"
    FAILED = "FAILED"
    TOO_LARGE = "TOO_LARGE"


@dataclass(frozen=True, slots=True)
class ExtractionLimits:
    """Configurable defensive resource limits for document extraction."""

    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES
    max_extracted_chars: int = DEFAULT_MAX_EXTRACTED_CHARS
    max_pdf_pages: int = DEFAULT_MAX_PDF_PAGES
    max_csv_rows: int = DEFAULT_MAX_CSV_ROWS


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Structured result returned by `DocumentExtractor.extract`."""

    source_path: str
    extension: str
    extracted_text: str
    status: ExtractionStatus
    extracted_at: datetime
    char_count: int
    word_count: int
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_truncated(self) -> bool:
        """Return True if extraction stopped or trimmed text due to configured limits."""
        return bool(self.metadata.get("truncated", False))

    @property
    def display_status(self) -> str:
        """Return a human-friendly status label for UI presentation."""
        labels = {
            ExtractionStatus.SUCCESS: "Extracted",
            ExtractionStatus.EMPTY: "No text found",
            ExtractionStatus.UNSUPPORTED: "Unsupported",
            ExtractionStatus.FAILED: "Failed",
            ExtractionStatus.TOO_LARGE: "Too large",
        }
        return labels.get(self.status, self.status.value)

