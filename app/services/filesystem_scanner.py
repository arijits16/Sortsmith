"""Defensive, read-only recursive filesystem scanning service."""

from __future__ import annotations

import logging
import os
import stat
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.models.file_metadata import FileMetadata, ScanError, ScanResult

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None]
CancelCheck = Callable[[], bool]

_EXTENSION_CATEGORY_MAP: dict[str, str] = {
    # Documents
    ".pdf": "Documents",
    ".doc": "Documents",
    ".docx": "Documents",
    ".txt": "Documents",
    ".md": "Documents",
    ".rtf": "Documents",
    ".odt": "Documents",
    ".epub": "Documents",
    # Spreadsheets
    ".csv": "Spreadsheets",
    ".tsv": "Spreadsheets",
    ".xls": "Spreadsheets",
    ".xlsx": "Spreadsheets",
    ".ods": "Spreadsheets",
    # Presentations
    ".ppt": "Presentations",
    ".pptx": "Presentations",
    ".odp": "Presentations",
    ".key": "Presentations",
    # Images
    ".png": "Images",
    ".jpg": "Images",
    ".jpeg": "Images",
    ".gif": "Images",
    ".webp": "Images",
    ".svg": "Images",
    ".bmp": "Images",
    ".ico": "Images",
    ".tif": "Images",
    ".tiff": "Images",
    ".heic": "Images",
    # Videos
    ".mp4": "Videos",
    ".mkv": "Videos",
    ".mov": "Videos",
    ".avi": "Videos",
    ".wmv": "Videos",
    ".flv": "Videos",
    ".webm": "Videos",
    ".m4v": "Videos",
    # Audio
    ".mp3": "Audio",
    ".wav": "Audio",
    ".flac": "Audio",
    ".aac": "Audio",
    ".ogg": "Audio",
    ".m4a": "Audio",
    ".wma": "Audio",
    ".opus": "Audio",
    # Archives
    ".zip": "Archives",
    ".7z": "Archives",
    ".rar": "Archives",
    ".tar": "Archives",
    ".gz": "Archives",
    ".bz2": "Archives",
    ".xz": "Archives",
    ".tgz": "Archives",
    # Code
    ".py": "Code",
    ".js": "Code",
    ".ts": "Code",
    ".tsx": "Code",
    ".jsx": "Code",
    ".html": "Code",
    ".css": "Code",
    ".scss": "Code",
    ".json": "Code",
    ".yaml": "Code",
    ".yml": "Code",
    ".toml": "Code",
    ".xml": "Code",
    ".sql": "Code",
    ".sh": "Code",
    ".ps1": "Code",
    ".bat": "Code",
    ".c": "Code",
    ".cpp": "Code",
    ".h": "Code",
    ".hpp": "Code",
    ".cs": "Code",
    ".java": "Code",
    ".go": "Code",
    ".rs": "Code",
    ".rb": "Code",
    ".php": "Code",
    ".ipynb": "Code",
    ".r": "Code",
    ".kt": "Code",
    ".swift": "Code",
}

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)


def categorize_extension(extension: str) -> str:
    """Map a file extension to an initial extension-based category."""
    if not extension:
        return "Other"
    normalized = extension.lower()
    if not normalized.startswith("."):
        normalized = f".{normalized}"
    return _EXTENSION_CATEGORY_MAP.get(normalized, "Other")


def validate_scan_root(root_path: str | Path) -> Path:
    """Validate that `root_path` exists and is a readable directory."""
    if not str(root_path).strip():
        raise ValueError("No folder path was provided.")

    candidate = Path(root_path)
    if not candidate.exists():
        raise FileNotFoundError(f"Selected folder does not exist: {candidate}")
    if not candidate.is_dir():
        raise NotADirectoryError(f"Selected path is not a directory: {candidate}")
    return candidate.resolve()


def _is_link_or_junction(entry: os.DirEntry[str]) -> bool:
    """Return True if a directory entry is a symlink or Windows junction/reparse point."""
    try:
        if entry.is_symlink():
            return True
    except OSError:
        return True

    isjunction = getattr(os.path, "isjunction", None)
    if callable(isjunction):
        try:
            if isjunction(entry.path):
                return True
        except OSError:
            return True

    try:
        file_stat = entry.stat(follow_symlinks=False)
    except OSError:
        return False

    attrs = getattr(file_stat, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _is_within_root(target: str, resolved_root: str) -> bool:
    """Verify `target` remains strictly within `resolved_root`."""
    norm_root = os.path.normcase(os.path.abspath(resolved_root))
    norm_target = os.path.normcase(os.path.abspath(target))
    try:
        return os.path.commonpath([norm_root, norm_target]) == norm_root
    except ValueError:
        return False


def _relative_location(parent_dir: str, resolved_root: str) -> str:
    """Return a readable location relative to the scan root."""
    try:
        rel = os.path.relpath(parent_dir, resolved_root)
    except ValueError:
        return parent_dir
    if rel in ("", "."):
        return "(root)"
    return rel.replace("\\", "/")


class FilesystemScanner:
    """Read-only iterative scanner that discovers files and collects metadata."""

    def scan(
        self,
        root_path: str | Path,
        progress_callback: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
    ) -> ScanResult:
        """Recursively scan `root_path` without modifying files or following links."""
        resolved_root_path = validate_scan_root(root_path)
        resolved_root = str(resolved_root_path)

        files: list[FileMetadata] = []
        errors: list[ScanError] = []
        skipped_symlinks = 0
        cancelled = False

        # Iterative DFS stack prevents recursion-depth failures on deeply nested trees.
        dir_stack: list[str] = [resolved_root]

        while dir_stack:
            if cancel_check and cancel_check():
                cancelled = True
                break

            current_dir = dir_stack.pop()
            if not _is_within_root(current_dir, resolved_root):
                logger.warning("Skipping path outside scan root: %s", current_dir)
                errors.append(
                    ScanError(
                        path=current_dir,
                        error_type="PathBoundaryError",
                        message="Skipped path outside the selected root folder.",
                    )
                )
                continue

            try:
                scandir_iter = os.scandir(current_dir)
            except (PermissionError, FileNotFoundError, OSError) as exc:
                logger.warning("Unable to open directory %s: %s", current_dir, exc)
                errors.append(
                    ScanError(
                        path=current_dir,
                        error_type=type(exc).__name__,
                        message=str(exc) or "Unable to access directory.",
                    )
                )
                continue

            with scandir_iter as entries:
                subdirectories: list[str] = []
                while True:
                    if cancel_check and cancel_check():
                        cancelled = True
                        break

                    try:
                        entry = next(entries)
                    except StopIteration:
                        break
                    except (PermissionError, FileNotFoundError, OSError) as exc:
                        logger.warning("Error reading entry in %s: %s", current_dir, exc)
                        errors.append(
                            ScanError(
                                path=current_dir,
                                error_type=type(exc).__name__,
                                message=str(exc) or "Unable to read directory entry.",
                            )
                        )
                        continue

                    if _is_link_or_junction(entry):
                        skipped_symlinks += 1
                        logger.info("Skipping symlink/junction: %s", entry.path)
                        continue

                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        is_file = entry.is_file(follow_symlinks=False)
                    except (PermissionError, FileNotFoundError, OSError) as exc:
                        logger.warning("Unable to inspect entry %s: %s", entry.path, exc)
                        errors.append(
                            ScanError(
                                path=entry.path,
                                error_type=type(exc).__name__,
                                message=str(exc) or "Unable to inspect filesystem entry.",
                            )
                        )
                        continue

                    if is_dir:
                        if _is_within_root(entry.path, resolved_root):
                            subdirectories.append(entry.path)
                        else:
                            skipped_symlinks += 1
                        continue

                    if not is_file:
                        continue

                    try:
                        file_stat = entry.stat(follow_symlinks=False)
                    except (PermissionError, FileNotFoundError, OSError) as exc:
                        logger.warning("Unable to stat file %s: %s", entry.path, exc)
                        errors.append(
                            ScanError(
                                path=entry.path,
                                error_type=type(exc).__name__,
                                message=str(exc) or "File became inaccessible during scan.",
                            )
                        )
                        continue

                    abs_path = os.path.abspath(entry.path)
                    if not _is_within_root(abs_path, resolved_root):
                        skipped_symlinks += 1
                        continue

                    name = entry.name
                    extension = os.path.splitext(name)[1].lower()
                    parent_dir = os.path.dirname(abs_path)
                    modified_at = datetime.fromtimestamp(file_stat.st_mtime)

                    files.append(
                        FileMetadata(
                            name=name,
                            path=abs_path,
                            extension=extension,
                            size_bytes=file_stat.st_size,
                            modified_at=modified_at,
                            parent_dir=parent_dir,
                            relative_location=_relative_location(parent_dir, resolved_root),
                            category=categorize_extension(extension),
                        )
                    )

                    if progress_callback is not None:
                        progress_callback(len(files), current_dir)

                if cancelled:
                    break

                # Preserve deterministic traversal order (reversed for LIFO stack).
                subdirectories.sort(key=lambda p: os.path.basename(p).casefold(), reverse=True)
                dir_stack.extend(subdirectories)

        files.sort(key=lambda item: (item.relative_location.casefold(), item.name.casefold()))

        return ScanResult(
            root_path=resolved_root,
            files=tuple(files),
            errors=tuple(errors),
            skipped_symlinks=skipped_symlinks,
            cancelled=cancelled,
        )

