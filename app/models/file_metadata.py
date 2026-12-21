"""Data models for scanned file metadata and scan results."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

FILE_CATEGORIES: tuple[str, ...] = (
    "Documents",
    "Spreadsheets",
    "Presentations",
    "Images",
    "Videos",
    "Audio",
    "Archives",
    "Code",
    "Other",
)


def format_file_size(size_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    if size_bytes < 0:
        return "0 B"
    if size_bytes < 1024:
        return f"{size_bytes} B"

    units = ("KB", "MB", "GB", "TB", "PB")
    value = float(size_bytes)
    for unit in units:
        value /= 1024.0
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}"
    return f"{value:.1f} PB"


@dataclass(frozen=True, slots=True)
class FileMetadata:
    """Read-only filesystem metadata collected for a single discovered file."""

    name: str
    path: str
    extension: str
    size_bytes: int
    modified_at: datetime
    parent_dir: str
    relative_location: str
    category: str

    @property
    def display_size(self) -> str:
        """Return a human-readable representation of the file size."""
        return format_file_size(self.size_bytes)

    @property
    def display_type(self) -> str:
        """Return the uppercase extension label when present, otherwise the category."""
        if self.extension:
            return f"{self.extension.lstrip('.').upper()} · {self.category}"
        return self.category

    @property
    def display_modified(self) -> str:
        """Return a concise readable local timestamp."""
        return self.modified_at.strftime("%Y-%m-%d %H:%M")


@dataclass(frozen=True, slots=True)
class ScanError:
    """Describes a non-fatal error encountered while scanning a path."""

    path: str
    error_type: str
    message: str


@dataclass(frozen=True, slots=True)
class ScanResult:
    """Aggregated outcome of a single read-only directory scan."""

    root_path: str
    files: tuple[FileMetadata, ...]
    errors: tuple[ScanError, ...] = ()
    skipped_symlinks: int = 0
    cancelled: bool = False

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_size_bytes(self) -> int:
        return sum(item.size_bytes for item in self.files)

    @property
    def category_counts(self) -> dict[str, int]:
        counts = Counter(item.category for item in self.files)
        return dict(counts)

