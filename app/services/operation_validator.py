"""Just-in-time pre-execution validation to prevent unsafe moves and TOCTOU escapes."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)


@dataclass(frozen=True, slots=True)
class ValidationOutcome:
    """Result of validating a single move or undo operation immediately before execution."""

    allowed: bool
    reason: str
    file_size_bytes: int = 0
    sha256: str = ""


def compute_sha256(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 digest of a regular file using chunked reads."""
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def is_within_root(target: str | Path, resolved_root: str | Path) -> bool:
    norm_root = os.path.normcase(os.path.abspath(str(resolved_root)))
    norm_target = os.path.normcase(os.path.abspath(str(target)))
    try:
        return os.path.commonpath([norm_root, norm_target]) == norm_root
    except ValueError:
        return False


def is_link_or_junction(path: str | Path) -> bool:
    path_str = str(path)
    try:
        if os.path.islink(path_str):
            return True
    except OSError:
        return True

    isjunction = getattr(os.path, "isjunction", None)
    if callable(isjunction):
        try:
            if isjunction(path_str):
                return True
        except OSError:
            return True

    try:
        st = os.stat(path_str, follow_symlinks=False)
    except OSError:
        return False

    attrs = getattr(st, "st_file_attributes", 0) or 0
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _has_symlink_ancestor_inside_root(target: Path, resolved_root: Path) -> bool:
    """Check every existing ancestor between `target` and `resolved_root` for links/junctions."""
    current = target
    norm_root = os.path.normcase(os.path.abspath(str(resolved_root)))
    while True:
        norm_cur = os.path.normcase(os.path.abspath(str(current)))
        if norm_cur == norm_root:
            return False
        if current.exists() and is_link_or_junction(current):
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


class OperationValidator:
    """Validates source and destination invariants immediately before filesystem mutation."""

    def validate_move(
        self,
        *,
        source_root: str | Path,
        source_path: str | Path,
        destination_path: str | Path,
        expected_size: int | None = None,
        expected_sha256: str | None = None,
    ) -> ValidationOutcome:
        """Revalidate all safety invariants for moving `source_path` to `destination_path`."""
        root = Path(source_root).resolve()
        if not root.exists() or not root.is_dir():
            return ValidationOutcome(False, "Selected root directory does not exist.")

        src_raw = Path(source_path)
        dest_raw = Path(destination_path)

        # Reject path traversal segments before resolving.
        if ".." in src_raw.parts or ".." in dest_raw.parts:
            return ValidationOutcome(False, "Path traversal segment ('..') is forbidden.")

        src_abs = Path(os.path.abspath(str(src_raw)))
        dest_abs = Path(os.path.abspath(str(dest_raw)))

        if not is_within_root(src_abs, root):
            return ValidationOutcome(False, "Source file is outside the selected root folder.")
        if not is_within_root(dest_abs, root):
            return ValidationOutcome(False, "Destination path is outside the selected root folder.")

        if _has_symlink_ancestor_inside_root(src_abs, root):
            return ValidationOutcome(False, "Source path traverses a symlink or junction.")
        if _has_symlink_ancestor_inside_root(dest_abs.parent, root):
            return ValidationOutcome(False, "Destination path traverses a symlink or junction.")

        if not src_abs.exists():
            return ValidationOutcome(False, "Source file does not exist.")

        if is_link_or_junction(src_abs):
            return ValidationOutcome(False, "Source is a symbolic link or junction.")

        try:
            src_stat = os.stat(src_abs, follow_symlinks=False)
        except OSError as exc:
            return ValidationOutcome(False, f"Cannot inspect source file: {exc}")

        if not stat.S_ISREG(src_stat.st_mode):
            return ValidationOutcome(False, "Source path is not a regular file.")

        if dest_abs.exists() or is_link_or_junction(dest_abs):
            return ValidationOutcome(
                False,
                "Destination already exists; Sortsmith never overwrites files.",
            )

        if os.path.normcase(str(src_abs)) == os.path.normcase(str(dest_abs)):
            return ValidationOutcome(False, "Source and destination paths are identical.")

        if expected_size is not None and src_stat.st_size != expected_size:
            return ValidationOutcome(
                False,
                f"Source file size changed since planning ({expected_size} -> {src_stat.st_size}).",
            )

        actual_hash = ""
        if expected_sha256 is not None:
            try:
                actual_hash = compute_sha256(src_abs)
            except OSError as exc:
                return ValidationOutcome(False, f"Failed to verify source hash: {exc}")
            if actual_hash != expected_sha256:
                return ValidationOutcome(
                    False,
                    "Source file contents changed since planning (SHA-256 mismatch).",
                )

        return ValidationOutcome(
            allowed=True,
            reason="Validated",
            file_size_bytes=src_stat.st_size,
            sha256=actual_hash,
        )

