"""Automated tests for Phase 4 SHA-256 exact duplicate detection."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from app.models.duplicate_group import DuplicateDetectionStatus
from app.services.duplicate_detector import DuplicateDetector
from app.services.filesystem_scanner import FilesystemScanner
from app.ui.main_window import MainWindow, load_stylesheet


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(load_stylesheet())
    return app


def _scan(root: Path):
    return FilesystemScanner().scan(root)


def test_identical_contents_same_name_diff_name_diff_dir_diff_ext(tmp_path: Path) -> None:
    sub_a = tmp_path / "folder_a"
    sub_b = tmp_path / "folder_b"
    sub_a.mkdir()
    sub_b.mkdir()

    payload = b"Sortsmith duplicate detection payload 12345"
    expected_hash = hashlib.sha256(payload).hexdigest()

    (tmp_path / "original.txt").write_bytes(payload)
    (sub_a / "original.txt").write_bytes(payload)  # same name, different dir
    (sub_a / "renamed_copy.txt").write_bytes(payload)  # different name
    (sub_b / "copied_data.bak").write_bytes(payload)  # different extension
    (tmp_path / "unique.txt").write_bytes(b"completely unique content")

    scan_result = _scan(tmp_path)
    dup_result = DuplicateDetector().detect(tmp_path, scan_result.files)

    assert dup_result.status is DuplicateDetectionStatus.COMPLETED
    assert dup_result.group_count == 1
    assert dup_result.files_considered == 5
    # Unique-size file must be excluded before hashing!
    assert dup_result.files_hashed == 4

    group = dup_result.groups[0]
    assert group.sha256 == expected_hash
    assert group.copy_count == 4
    assert group.size_bytes == len(payload)
    assert group.duplicated_bytes == len(payload) * 3
    assert {f.name for f in group.files} == {"original.txt", "renamed_copy.txt", "copied_data.bak"}


def test_same_size_different_contents_and_unique_files(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"AAAA")
    (tmp_path / "b.txt").write_bytes(b"BBBB")
    (tmp_path / "c.txt").write_bytes(b"UNIQUE_LEN")

    scan_result = _scan(tmp_path)
    dup_result = DuplicateDetector().detect(tmp_path, scan_result.files)

    assert dup_result.status is DuplicateDetectionStatus.COMPLETED
    assert dup_result.group_count == 0
    assert dup_result.files_hashed == 2  # a.txt and b.txt share size 4; c.txt skipped
    assert dup_result.total_duplicated_bytes == 0


def test_empty_files_grouped_accurately(tmp_path: Path) -> None:
    (tmp_path / "empty_1.txt").write_bytes(b"")
    (tmp_path / "empty_2.txt").write_bytes(b"")

    scan_result = _scan(tmp_path)
    dup_result = DuplicateDetector().detect(tmp_path, scan_result.files)

    assert dup_result.group_count == 1
    group = dup_result.groups[0]
    assert group.size_bytes == 0
    assert group.copy_count == 2
    assert group.duplicated_bytes == 0
    assert group.sha256 == hashlib.sha256(b"").hexdigest()


def test_large_file_chunked_hashing(tmp_path: Path) -> None:
    # 1.5 MiB repeated bytes hashed with small 64 KiB chunks.
    data = b"SORTSMITH!" * 150_000
    (tmp_path / "large_a.bin").write_bytes(data)
    (tmp_path / "large_b.bin").write_bytes(data)

    scan_result = _scan(tmp_path)
    dup_result = DuplicateDetector(chunk_size=65_536).detect(tmp_path, scan_result.files)

    assert dup_result.group_count == 1
    assert dup_result.groups[0].size_bytes == len(data)
    assert dup_result.groups[0].duplicated_bytes == len(data)


def test_missing_file_and_permission_error(tmp_path: Path) -> None:
    f1 = tmp_path / "keep1.txt"
    f2 = tmp_path / "keep2.txt"
    f3 = tmp_path / "gone.txt"
    f1.write_bytes(b"same")
    f2.write_bytes(b"same")
    f3.write_bytes(b"same")

    scan_result = _scan(tmp_path)
    f3.unlink()

    dup_result = DuplicateDetector().detect(tmp_path, scan_result.files)
    assert dup_result.group_count == 1
    assert dup_result.groups[0].copy_count == 2
    assert any(err.error_type == "FileNotFoundError" for err in dup_result.errors)

    # Simulate permission error on one file
    real_open = open

    def deny_keep2(path, mode="r", *args, **kwargs):
        if Path(path).name == "keep2.txt" and "b" in mode:
            raise PermissionError("Access denied")
        return real_open(path, mode, *args, **kwargs)

    with patch("builtins.open", side_effect=deny_keep2):
        perm_result = DuplicateDetector().detect(tmp_path, scan_result.files)

    assert any(err.error_type == "PermissionError" for err in perm_result.errors)
    assert perm_result.group_count == 0


def test_file_changing_during_hashing_is_discarded(tmp_path: Path) -> None:
    f1 = tmp_path / "stable.txt"
    f2 = tmp_path / "mutating.txt"
    f1.write_bytes(b"identical")
    f2.write_bytes(b"identical")

    scan_result = _scan(tmp_path)
    real_stat = os.stat
    stat_calls = {"count": 0}

    def mutating_stat(path, *, follow_symlinks=True):
        res = real_stat(path, follow_symlinks=follow_symlinks)
        if Path(path).name == "mutating.txt":
            stat_calls["count"] += 1
            # Simulate mtime changing between pre-hash (call 3) and post-hash (call 4) check.
            if stat_calls["count"] >= 4:
                return os.stat_result(
                    (
                        res.st_mode,
                        res.st_ino,
                        res.st_dev,
                        res.st_nlink,
                        res.st_uid,
                        res.st_gid,
                        res.st_size,
                        res.st_atime,
                        res.st_mtime + 10,
                        res.st_ctime,
                    )
                )
        return res

    with patch("app.services.duplicate_detector.os.stat", side_effect=mutating_stat):
        dup_result = DuplicateDetector().detect(tmp_path, scan_result.files)

    assert dup_result.group_count == 0
    assert any(err.error_type == "FileChangedError" for err in dup_result.errors)


def test_symlink_and_outside_root_protection(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()

    (root / "a.txt").write_bytes(b"dup")
    (root / "b.txt").write_bytes(b"dup")
    ext_file = outside / "outside.txt"
    ext_file.write_bytes(b"dup")

    scan_result = _scan(root)
    # Inject a forged FileMetadata pointing outside the root.
    from dataclasses import replace

    forged = replace(scan_result.files[0], name="outside.txt", path=str(ext_file.resolve()))
    dup_result = DuplicateDetector().detect(root, (*scan_result.files, forged))

    assert dup_result.group_count == 1
    assert dup_result.groups[0].copy_count == 2
    assert any(err.error_type == "PathBoundaryError" for err in dup_result.errors)


def test_cancellation(tmp_path: Path) -> None:
    for i in range(6):
        (tmp_path / f"dup_{i}.txt").write_bytes(b"same bytes")

    scan_result = _scan(tmp_path)
    calls = 0

    def cancel_soon() -> bool:
        nonlocal calls
        calls += 1
        return calls > 2

    dup_result = DuplicateDetector().detect(tmp_path, scan_result.files, cancel_check=cancel_soon)
    assert dup_result.status is DuplicateDetectionStatus.CANCELLED
    assert dup_result.files_hashed < 6


def test_explorer_background_duplicate_detection(qt_app: QApplication, tmp_path: Path) -> None:
    (tmp_path / "copy1.txt").write_bytes(b"duplicate content")
    (tmp_path / "copy2.txt").write_bytes(b"duplicate content")
    (tmp_path / "other.txt").write_bytes(b"unique")

    window = MainWindow()
    window.navigate_to("explorer")
    explorer = window.pages["explorer"]

    assert explorer.set_selected_folder(str(tmp_path)) is True
    assert not explorer.find_duplicates_button.isEnabled()

    scan_loop = QEventLoop()
    explorer.scan_completed.connect(lambda _r: scan_loop.quit())
    QTimer.singleShot(5000, scan_loop.quit)
    explorer.start_scan()
    scan_loop.exec()
    qt_app.processEvents()

    assert explorer.find_duplicates_button.isEnabled()

    dup_loop = QEventLoop()
    explorer.duplicates_completed.connect(lambda _r: dup_loop.quit())
    QTimer.singleShot(5000, dup_loop.quit)
    explorer.find_duplicates_button.click()
    assert explorer.is_detecting_duplicates is True
    # Concurrent duplicate scan must be blocked.
    assert explorer.start_duplicate_detection() is False
    dup_loop.exec()
    qt_app.processEvents()

    assert not explorer.duplicate_panel.isHidden()
    assert explorer.duplicate_panel.tree.topLevelItemCount() == 1
    assert explorer.duplicate_panel.tree.topLevelItem(0).childCount() == 2
    assert "1 group" in explorer.duplicate_panel.summary_badge.text()
    window.close()
