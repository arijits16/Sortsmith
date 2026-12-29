"""Multi-stage, read-only SHA-256 exact duplicate detection service."""

from __future__ import annotations

import hashlib
import logging
import os
import stat
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path

from app.models.duplicate_group import (
    DuplicateDetectionStatus,
    DuplicateError,
    DuplicateFile,
    DuplicateGroup,
    DuplicateScanResult,
)
from app.models.file_metadata import FileMetadata
from app.services.filesystem_scanner import validate_scan_root

logger = logging.getLogger(__name__)

DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB
_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)

DuplicateProgressCallback = Callable[[int, int, str], None]
CancelCheck = Callable[[], bool]


def _is_within_root(target: str, resolved_root: str) -> bool:
    norm_root = os.path.normcase(os.path.abspath(resolved_root))
    norm_target = os.path.normcase(os.path.abspath(target))
    try:
        return os.path.commonpath([norm_root, norm_target]) == norm_root
    except ValueError:
        return False


def _is_path_link_or_junction(path: str) -> bool:
    try:
        if os.path.islink(path):
            return True
    except OSError:
        return True

    isjunction = getattr(os.path, "isjunction", None)
    if callable(isjunction):
        try:
            if isjunction(path):
                return True
        except OSError:
            return True

    try:
        st = os.stat(path, follow_symlinks=False)
    except OSError:
        return False

    attrs = getattr(st, "st_file_attributes", 0) or 0
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


class DuplicateDetector:
    """Finds exact duplicate files via size pre-filtering and chunked SHA-256 hashing."""

    def __init__(self, chunk_size: int = DEFAULT_CHUNK_SIZE) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be a positive integer.")
        self.chunk_size = chunk_size

    def detect(
        self,
        root_path: str | Path,
        files: Sequence[FileMetadata],
        progress_callback: DuplicateProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
    ) -> DuplicateScanResult:
        """Identify exact duplicate groups among `files` strictly inside `root_path`."""
        resolved_root = str(validate_scan_root(root_path))

        errors: list[DuplicateError] = []
        skipped_symlinks = 0

        # Stage 1: Group valid candidate files within root by byte size.
        size_buckets: dict[int, list[FileMetadata]] = defaultdict(list)
        files_considered = 0

        for meta in files:
            abs_path = os.path.abspath(meta.path)
            if not _is_within_root(abs_path, resolved_root):
                logger.warning("Skipping candidate outside scan root: %s", abs_path)
                errors.append(
                    DuplicateError(
                        path=abs_path,
                        error_type="PathBoundaryError",
                        message="Skipped file outside the selected root folder.",
                    )
                )
                continue

            if _is_path_link_or_junction(abs_path):
                skipped_symlinks += 1
                logger.info("Skipping symlink/junction during duplicate scan: %s", abs_path)
                continue

            size_buckets[meta.size_bytes].append(meta)
            files_considered += 1

        # Stage 2: Exclude files whose size is unique within the scanned collection.
        candidates: list[FileMetadata] = []
        for bucket in size_buckets.values():
            if len(bucket) >= 2:
                candidates.extend(bucket)

        total_candidates = len(candidates)
        files_hashed = 0
        cancelled = False

        # Stage 3: Compute SHA-256 digests only for potential duplicates.
        hash_groups: dict[tuple[int, str], list[DuplicateFile]] = defaultdict(list)

        for meta in candidates:
            if cancel_check and cancel_check():
                cancelled = True
                break

            abs_path = os.path.abspath(meta.path)
            if not _is_within_root(abs_path, resolved_root):
                errors.append(
                    DuplicateError(
                        path=abs_path,
                        error_type="PathBoundaryError",
                        message="Skipped file outside the selected root folder.",
                    )
                )
                continue

            if _is_path_link_or_junction(abs_path):
                skipped_symlinks += 1
                continue

            try:
                digest, actual_size = self._hash_file_safely(abs_path, cancel_check)
            except _ScanCancelled:
                cancelled = True
                break
            except _FileChangedError as exc:
                logger.warning("File changed during hashing: %s", abs_path)
                errors.append(
                    DuplicateError(
                        path=abs_path,
                        error_type="FileChangedError",
                        message=str(exc),
                    )
                )
                continue
            except (FileNotFoundError, PermissionError, OSError) as exc:
                logger.warning("Unable to hash file %s: %s", abs_path, exc)
                errors.append(
                    DuplicateError(
                        path=abs_path,
                        error_type=type(exc).__name__,
                        message=str(exc) or "Unable to read file for hashing.",
                    )
                )
                continue

            files_hashed += 1
            if progress_callback is not None:
                progress_callback(files_hashed, total_candidates, meta.name)

            # Stage 4: Group verified files by matching (size, SHA-256) digest.
            hash_groups[(actual_size, digest)].append(
                DuplicateFile(
                    name=meta.name,
                    path=abs_path,
                    size_bytes=actual_size,
                    relative_location=meta.relative_location,
                    sha256=digest,
                )
            )

        # Stage 5: Return only groups containing at least two files.
        groups: list[DuplicateGroup] = []
        for (size_bytes, digest), group_files in hash_groups.items():
            if len(group_files) >= 2:
                sorted_files = tuple(
                    sorted(
                        group_files,
                        key=lambda f: (f.relative_location.casefold(), f.name.casefold()),
                    )
                )
                groups.append(
                    DuplicateGroup(
                        sha256=digest,
                        size_bytes=size_bytes,
                        files=sorted_files,
                    )
                )

        groups.sort(key=lambda g: (g.duplicated_bytes, g.size_bytes, g.copy_count), reverse=True)

        return DuplicateScanResult(
            root_path=resolved_root,
            status=(
                DuplicateDetectionStatus.CANCELLED
                if cancelled
                else DuplicateDetectionStatus.COMPLETED
            ),
            groups=tuple(groups),
            errors=tuple(errors),
            files_considered=files_considered,
            files_hashed=files_hashed,
            skipped_symlinks=skipped_symlinks,
        )

    def _hash_file_safely(
        self,
        abs_path: str,
        cancel_check: CancelCheck | None = None,
    ) -> tuple[str, int]:
        """Compute chunked SHA-256 while verifying metadata remains unchanged."""
        before_stat = os.stat(abs_path, follow_symlinks=False)
        if not stat.S_ISREG(before_stat.st_mode):
            raise OSError("Path is not a regular file.")

        hasher = hashlib.sha256()
        bytes_read = 0

        with open(abs_path, "rb") as handle:
            while True:
                if cancel_check and cancel_check():
                    raise _ScanCancelled()
                chunk = handle.read(self.chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
                bytes_read += len(chunk)

        after_stat = os.stat(abs_path, follow_symlinks=False)
        if (
            before_stat.st_size != after_stat.st_size
            or before_stat.st_mtime_ns != after_stat.st_mtime_ns
            or bytes_read != before_stat.st_size
        ):
            raise _FileChangedError(
                "File metadata changed while computing SHA-256; result discarded."
            )

        return hasher.hexdigest(), before_stat.st_size


class _FileChangedError(Exception):
    """Raised internally when a file changes while being hashed."""


class _ScanCancelled(Exception):
    """Raised internally to abort chunked hashing cleanly."""
