"""Automated tests for the Phase 2 read-only filesystem scanning engine."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from app.models.file_metadata import format_file_size
from app.services.filesystem_scanner import (
    FilesystemScanner,
    categorize_extension,
    validate_scan_root,
)


def test_format_file_size_units() -> None:
    assert format_file_size(0) == "0 B"
    assert format_file_size(512) == "512 B"
    assert format_file_size(1024) == "1.0 KB"
    assert format_file_size(1536) == "1.5 KB"
    assert format_file_size(1024 * 1024 * 2) == "2.0 MB"
    assert format_file_size(-10) == "0 B"


@pytest.mark.parametrize(
    ("extension", "expected"),
    [
        (".pdf", "Documents"),
        (".DOCX", "Documents"),
        ("txt", "Documents"),
        (".csv", "Spreadsheets"),
        (".xlsx", "Spreadsheets"),
        (".pptx", "Presentations"),
        (".png", "Images"),
        (".mp4", "Videos"),
        (".mp3", "Audio"),
        (".zip", "Archives"),
        (".py", "Code"),
        (".json", "Code"),
        (".unknown", "Other"),
        ("", "Other"),
    ],
)
def test_categorize_extension(extension: str, expected: str) -> None:
    assert categorize_extension(extension) == expected


def test_scan_recursive_metadata_and_read_only(tmp_path: Path) -> None:
    nested = tmp_path / "Reports" / "2026"
    nested.mkdir(parents=True)

    f1 = tmp_path / "notes.txt"
    f1.write_bytes(b"hello world")
    f2 = nested / "budget.xlsx"
    f2.write_bytes(b"x" * 2048)
    f3 = nested / "photo.JPG"
    f3.write_bytes(b"img")
    f4 = tmp_path / "README"
    f4.write_bytes(b"no ext")

    scanner = FilesystemScanner()
    progress_events: list[tuple[int, str]] = []
    result = scanner.scan(tmp_path, progress_callback=lambda c, d: progress_events.append((c, d)))

    assert result.file_count == 4
    assert result.total_size_bytes == 11 + 2048 + 3 + 6
    assert result.errors == ()
    assert result.skipped_symlinks == 0
    assert not result.cancelled
    assert len(progress_events) == 4
    assert progress_events[-1][0] == 4

    by_name = {item.name: item for item in result.files}
    assert by_name["notes.txt"].category == "Documents"
    assert by_name["notes.txt"].extension == ".txt"
    assert by_name["notes.txt"].size_bytes == 11
    assert by_name["notes.txt"].relative_location == "(root)"
    assert by_name["notes.txt"].path == str(f1.resolve())
    assert by_name["notes.txt"].parent_dir == str(tmp_path.resolve())

    assert by_name["budget.xlsx"].category == "Spreadsheets"
    assert by_name["budget.xlsx"].relative_location == "Reports/2026"

    assert by_name["photo.JPG"].category == "Images"
    assert by_name["photo.JPG"].extension == ".jpg"

    assert by_name["README"].category == "Other"
    assert by_name["README"].extension == ""

    # Confirm read-only: files remain untouched with identical contents.
    assert f1.read_bytes() == b"hello world"
    assert f2.read_bytes() == b"x" * 2048


def test_scan_empty_directory(tmp_path: Path) -> None:
    scanner = FilesystemScanner()
    result = scanner.scan(tmp_path)
    assert result.file_count == 0
    assert result.total_size_bytes == 0
    assert result.errors == ()
    assert result.category_counts == {}


def test_validate_and_scan_invalid_paths(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        validate_scan_root(missing)

    regular_file = tmp_path / "file.txt"
    regular_file.write_text("content", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        validate_scan_root(regular_file)

    with pytest.raises(ValueError):
        validate_scan_root("   ")


def test_scan_unicode_and_spaces_paths(tmp_path: Path) -> None:
    unicode_dir = tmp_path / "Project Notes — résumé 日本語"
    unicode_dir.mkdir()
    unicode_file = unicode_dir / "finances 2026 — naïve.csv"
    unicode_file.write_text("a,b\n1,2\n", encoding="utf-8")

    result = FilesystemScanner().scan(tmp_path)
    assert result.file_count == 1
    meta = result.files[0]
    assert meta.name == "finances 2026 — naïve.csv"
    assert meta.category == "Spreadsheets"
    assert "Project Notes" in meta.relative_location


def test_scan_handles_inaccessible_directory(tmp_path: Path) -> None:
    allowed_dir = tmp_path / "accessible"
    blocked_dir = tmp_path / "blocked"
    allowed_dir.mkdir()
    blocked_dir.mkdir()
    (allowed_dir / "ok.py").write_text("print('ok')\n", encoding="utf-8")
    (blocked_dir / "secret.txt").write_text("nope", encoding="utf-8")

    real_scandir = os.scandir

    def fake_scandir(path: str):
        if Path(path).resolve() == blocked_dir.resolve():
            raise PermissionError("Access denied")
        return real_scandir(path)

    with patch("app.services.filesystem_scanner.os.scandir", side_effect=fake_scandir):
        result = FilesystemScanner().scan(tmp_path)

    assert result.file_count == 1
    assert result.files[0].name == "ok.py"
    assert len(result.errors) == 1
    assert result.errors[0].error_type == "PermissionError"
    assert Path(result.errors[0].path).resolve() == blocked_dir.resolve()


def test_scan_handles_disappearing_file(tmp_path: Path) -> None:
    keep_file = tmp_path / "keep.txt"
    vanish_file = tmp_path / "vanish.txt"
    keep_file.write_text("stay", encoding="utf-8")
    vanish_file.write_text("gone", encoding="utf-8")

    real_scandir = os.scandir

    class _VanishingEntry:
        def __init__(self, wrapped: os.DirEntry[str]) -> None:
            self._wrapped = wrapped
            self.name = wrapped.name
            self.path = wrapped.path

        def is_symlink(self) -> bool:
            return self._wrapped.is_symlink()

        def is_dir(self, *, follow_symlinks: bool = True) -> bool:
            return self._wrapped.is_dir(follow_symlinks=follow_symlinks)

        def is_file(self, *, follow_symlinks: bool = True) -> bool:
            return self._wrapped.is_file(follow_symlinks=follow_symlinks)

        def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
            if self.name == "vanish.txt":
                raise FileNotFoundError("File removed during scan")
            return self._wrapped.stat(follow_symlinks=follow_symlinks)

    class _WrappedScandir:
        def __init__(self, ctx) -> None:
            self._ctx = ctx

        def __enter__(self):
            self._it = self._ctx.__enter__()
            return self

        def __exit__(self, exc_type, exc, tb):
            return self._ctx.__exit__(exc_type, exc, tb)

        def __iter__(self):
            return self

        def __next__(self):
            return _VanishingEntry(next(self._it))

    with patch(
        "app.services.filesystem_scanner.os.scandir",
        side_effect=lambda p: _WrappedScandir(real_scandir(p)),
    ):
        result = FilesystemScanner().scan(tmp_path)

    assert result.file_count == 1
    assert result.files[0].name == "keep.txt"
    assert len(result.errors) == 1
    assert result.errors[0].error_type == "FileNotFoundError"


def test_scan_skips_symlinks_and_junctions(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "inside.txt").write_text("inside", encoding="utf-8")
    (outside / "secret.txt").write_text("outside", encoding="utf-8")

    # Verify both real OS symlinks (when supported) and mocked symlink entries.
    link_path = root / "link_outside"
    try:
        os.symlink(outside, link_path, target_is_directory=True)
    except (OSError, NotImplementedError):
        # Non-privileged Windows sessions may forbid symlink creation; simulate cleanly.
        (root / "simulated_link").mkdir()
        with patch(
            "app.services.filesystem_scanner._is_link_or_junction",
            side_effect=lambda entry: entry.name == "simulated_link",
        ):
            result = FilesystemScanner().scan(root)
    else:
        result = FilesystemScanner().scan(root)

    assert result.file_count == 1
    assert result.files[0].name == "inside.txt"
    assert result.skipped_symlinks == 1


def test_scan_respects_cancellation(tmp_path: Path) -> None:
    for idx in range(5):
        (tmp_path / f"file_{idx}.txt").write_text("data", encoding="utf-8")

    calls = 0

    def cancel_after_two() -> bool:
        nonlocal calls
        calls += 1
        return calls > 3

    result = FilesystemScanner().scan(tmp_path, cancel_check=cancel_after_two)
    assert result.cancelled is True
    assert result.file_count < 5

