"""Structured models for SHA-256 exact duplicate detection results."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.models.file_metadata import format_file_size


class DuplicateDetectionStatus(str, Enum):
    """Explicit outcome states for a duplicate detection run."""

    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class DuplicateFile:
    """Identity and digest information for one file inside a duplicate group."""

    name: str
    path: str
    size_bytes: int
    relative_location: str
    sha256: str

    @property
    def display_size(self) -> str:
        return format_file_size(self.size_bytes)


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    """Group of two or more files sharing identical size and SHA-256 digest."""

    sha256: str
    size_bytes: int
    files: tuple[DuplicateFile, ...]

    @property
    def copy_count(self) -> int:
        return len(self.files)

    @property
    def duplicated_bytes(self) -> int:
        """Total bytes occupied by extra copies beyond the first."""
        return self.size_bytes * max(0, len(self.files) - 1)

    @property
    def short_hash(self) -> str:
        return self.sha256[:12]

    @property
    def display_size(self) -> str:
        return format_file_size(self.size_bytes)

    @property
    def display_duplicated_size(self) -> str:
        return format_file_size(self.duplicated_bytes)


@dataclass(frozen=True, slots=True)
class DuplicateError:
    """Describes a non-fatal error encountered while hashing or validating a file."""

    path: str
    error_type: str
    message: str


@dataclass(frozen=True, slots=True)
class DuplicateScanResult:
    """Aggregated outcome of a read-only duplicate detection run."""

    root_path: str
    status: DuplicateDetectionStatus
    groups: tuple[DuplicateGroup, ...] = ()
    errors: tuple[DuplicateError, ...] = ()
    files_considered: int = 0
    files_hashed: int = 0
    skipped_symlinks: int = 0

    @property
    def group_count(self) -> int:
        return len(self.groups)

    @property
    def total_duplicate_files(self) -> int:
        return sum(group.copy_count for group in self.groups)

    @property
    def total_extra_copies(self) -> int:
        return sum(max(0, group.copy_count - 1) for group in self.groups)

    @property
    def total_duplicated_bytes(self) -> int:
        return sum(group.duplicated_bytes for group in self.groups)

