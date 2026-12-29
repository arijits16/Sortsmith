"""Structured data models shared across Sortsmith layers."""

from __future__ import annotations

from app.models.duplicate_group import (
    DuplicateDetectionStatus,
    DuplicateError,
    DuplicateFile,
    DuplicateGroup,
    DuplicateScanResult,
)
from app.models.extraction_result import (
    ExtractionLimits,
    ExtractionResult,
    ExtractionStatus,
)
from app.models.file_metadata import (
    FILE_CATEGORIES,
    FileMetadata,
    ScanError,
    ScanResult,
    format_file_size,
)

__all__ = [
    "DuplicateDetectionStatus",
    "DuplicateError",
    "DuplicateFile",
    "DuplicateGroup",
    "DuplicateScanResult",
    "ExtractionLimits",
    "ExtractionResult",
    "ExtractionStatus",
    "FILE_CATEGORIES",
    "FileMetadata",
    "ScanError",
    "ScanResult",
    "format_file_size",
]
