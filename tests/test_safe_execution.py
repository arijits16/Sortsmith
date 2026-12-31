"""Automated safety tests for Phase 7 execution engine, SQLite journal, and undo."""

from __future__ import annotations

import errno
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from app.database.operation_repository import OperationRepository
from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
from app.models.organization_action import (
    ActionType,
    OrganizationAction,
    ValidationStatus,
)
from app.models.organization_plan import OrganizationPlan
from app.services.operation_executor import OperationExecutor, safe_move_file
from app.services.operation_validator import OperationValidator, compute_sha256
from app.services.undo_service import UndoService


def _make_plan(root: Path, actions: list[OrganizationAction], plan_id: str = "plan-test1") -> OrganizationPlan:
    return OrganizationPlan(
        plan_id=plan_id,
        instruction="Test plan",
        created_at=datetime.now(),
        source_root=str(root.resolve()),
        actions=tuple(actions),
        affected_count=sum(1 for a in actions if a.action_type is ActionType.MOVE),
        skipped_count=sum(1 for a in actions if a.action_type is ActionType.SKIP),
        ambiguous_count=0,
        warnings=(),
        validation_status=ValidationStatus.VALIDATED,
    )


def _move_action(src: Path, dest: Path, status: ValidationStatus = ValidationStatus.VALIDATED) -> OrganizationAction:
    return OrganizationAction(
        source_path=str(src),
        proposed_destination=str(dest),
        reason="Test move",
        classification_evidence="Test evidence",
        action_type=ActionType.MOVE,
        validation_status=status,
    )


def test_execution_requires_explicit_approval(tmp_path: Path) -> None:
    repo = OperationRepository(tmp_path / "journal.db")
    executor = OperationExecutor(repo)
    src = tmp_path / "a.txt"
    src.write_text("hello", encoding="utf-8")
    plan = _make_plan(tmp_path, [_move_action(src, tmp_path / "Finance" / "a.txt")])

    with pytest.raises(PermissionError):
        executor.execute_plan(plan, approved=False)

    assert src.exists()
    assert repo.list_all() == ()


def test_successful_move_creates_directory_and_journals(tmp_path: Path) -> None:
    repo = OperationRepository(tmp_path / "journal.db")
    executor = OperationExecutor(repo)

    root = tmp_path / "workspace"
    root.mkdir()
    src = root / "invoice.pdf"
    src.write_bytes(b"%PDF-1.4 invoice body")
    dest = root / "Finance" / "2026" / "invoice.pdf"

    plan = _make_plan(root, [_move_action(src, dest)])
    result = executor.execute_plan(plan, approved=True)

    assert result.completed_count == 1
    assert result.failed_count == 0
    assert not src.exists()
    assert dest.exists()
    assert dest.read_bytes() == b"%PDF-1.4 invoice body"

    records = repo.list_all()
    assert len(records) == 1
    assert records[0].status is OperationStatus.COMPLETED
    assert records[0].sha256 == compute_sha256(dest)


def test_collision_missing_source_traversal_and_invalid_destination(tmp_path: Path) -> None:
    repo = OperationRepository(tmp_path / "journal.db")
    executor = OperationExecutor(repo)
    root = tmp_path / "root"
    root.mkdir()

    # Collision
    col_src = root / "dup.txt"
    col_dest = root / "Out" / "dup.txt"
    col_src.write_text("source", encoding="utf-8")
    col_dest.parent.mkdir(parents=True)
    col_dest.write_text("existing", encoding="utf-8")

    # Missing source
    missing_src = root / "missing.txt"
    missing_dest = root / "Out" / "missing.txt"

    # Path traversal
    trav_src = root / "ok.txt"
    trav_src.write_text("stay", encoding="utf-8")
    trav_dest = root / ".." / "escape.txt"

    # Outside root
    outside_dest = tmp_path / "outside.txt"

    plan = _make_plan(
        root,
        [
            _move_action(col_src, col_dest),
            _move_action(missing_src, missing_dest),
            _move_action(trav_src, trav_dest),
            _move_action(trav_src, outside_dest),
        ],
    )
    result = executor.execute_plan(plan, approved=True)

    assert result.completed_count == 0
    assert result.failed_count == 4
    # Existing destination file must NEVER be overwritten.
    assert col_dest.read_text(encoding="utf-8") == "existing"
    assert col_src.exists()
    assert trav_src.exists()


def test_file_changing_before_execution_and_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    src = root / "note.txt"
    src.write_bytes(b"original")
    dest = root / "Dest" / "note.txt"

    validator = OperationValidator()
    outcome = validator.validate_move(
        source_root=root,
        source_path=src,
        destination_path=dest,
        expected_size=999,
    )
    assert outcome.allowed is False
    assert "size changed" in outcome.reason.lower()

    # Hash mismatch
    hash_outcome = validator.validate_move(
        source_root=root,
        source_path=src,
        destination_path=dest,
        expected_sha256="0" * 64,
    )
    assert hash_outcome.allowed is False
    assert "sha-256 mismatch" in hash_outcome.reason.lower()

    # Simulated symlink escape on source
    with patch("app.services.operation_validator.is_link_or_junction", return_value=True):
        link_outcome = validator.validate_move(
            source_root=root,
            source_path=src,
            destination_path=dest,
        )
    assert link_outcome.allowed is False
    assert "link" in link_outcome.reason.lower() or "junction" in link_outcome.reason.lower()


def test_cross_filesystem_move_copies_verifies_and_removes_source(tmp_path: Path) -> None:
    src = tmp_path / "src.bin"
    dest = tmp_path / "sub" / "dest.bin"
    payload = b"cross device move payload 123456"
    src.write_bytes(payload)

    real_rename = os.rename
    calls = {"first": True}

    def fake_rename(s, d):
        # Force EXDEV on the initial rename attempt, allow temp -> dest rename.
        if calls["first"]:
            calls["first"] = False
            raise OSError(errno.EXDEV, "Cross-device link")
        return real_rename(s, d)

    with patch("app.services.operation_executor.os.rename", side_effect=fake_rename):
        digest = safe_move_file(src, dest)

    assert not src.exists()
    assert dest.exists()
    assert dest.read_bytes() == payload
    assert digest == compute_sha256(dest)


def test_permission_error_and_partial_failure_handling(tmp_path: Path) -> None:
    repo = OperationRepository(tmp_path / "journal.db")
    executor = OperationExecutor(repo)
    root = tmp_path / "root"
    root.mkdir()

    ok_src = root / "ok.txt"
    ok_src.write_text("ok", encoding="utf-8")
    fail_src = root / "fail.txt"
    fail_src.write_text("fail", encoding="utf-8")

    real_move = safe_move_file

    def fail_on_second(s: Path, d: Path, expected_sha256=None):
        if s.name == "fail.txt":
            raise PermissionError("Locked by another process")
        return real_move(s, d, expected_sha256=expected_sha256)

    plan = _make_plan(
        root,
        [
            _move_action(ok_src, root / "Done" / "ok.txt"),
            _move_action(fail_src, root / "Done" / "fail.txt"),
        ],
    )
    with patch("app.services.operation_executor.safe_move_file", side_effect=fail_on_second):
        result = executor.execute_plan(plan, approved=True)

    assert result.completed_count == 1
    assert result.failed_count == 1
    assert (root / "Done" / "ok.txt").exists()
    assert fail_src.exists()


def test_undo_success_collision_and_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "journal.db"
    root = tmp_path / "root"
    root.mkdir()
    src = root / "report.pdf"
    src.write_bytes(b"report content")
    dest = root / "Finance" / "report.pdf"

    repo1 = OperationRepository(db_path)
    exec_result = OperationExecutor(repo1).execute_plan(
        _make_plan(root, [_move_action(src, dest)]),
        approved=True,
    )
    move_op_id = exec_result.operations[0].operation_id

    # Simulate application restart by opening a fresh repository + UndoService.
    repo2 = OperationRepository(db_path)
    undo_service = UndoService(repo2)

    # First test collision: block original path with another file.
    src.write_bytes(b"blocking file")
    collision_res = undo_service.undo_operation(move_op_id)
    assert collision_res.status is OperationStatus.FAILED
    assert src.read_bytes() == b"blocking file"
    assert dest.exists()

    # Remove blocker and perform clean undo.
    src.unlink()
    ok_res = undo_service.undo_operation(move_op_id)
    assert ok_res.status is OperationStatus.ROLLED_BACK
    assert src.exists()
    assert src.read_bytes() == b"report content"
    assert not dest.exists()
    assert repo2.get(move_op_id).status is OperationStatus.ROLLED_BACK


def test_recovery_from_incomplete_operations(tmp_path: Path) -> None:
    db_path = tmp_path / "journal.db"
    repo = OperationRepository(db_path)
    root = tmp_path / "root"
    root.mkdir()

    # Case 1: file already at destination -> COMPLETED
    dest1 = root / "Done" / "a.txt"
    dest1.parent.mkdir()
    dest1.write_text("moved", encoding="utf-8")
    repo.insert(
        OperationRecord(
            operation_id="op-rec1",
            plan_id="p1",
            root_path=str(root),
            source_path=str(root / "a.txt"),
            destination_path=str(dest1),
            operation_type=OperationType.MOVE,
            started_at=datetime.now().isoformat(timespec="seconds"),
            completed_at=None,
            status=OperationStatus.RUNNING,
            file_size_bytes=5,
        )
    )

    # Case 2: file still at source -> FAILED
    src2 = root / "b.txt"
    src2.write_text("stay", encoding="utf-8")
    repo.insert(
        OperationRecord(
            operation_id="op-rec2",
            plan_id="p1",
            root_path=str(root),
            source_path=str(src2),
            destination_path=str(root / "Done" / "b.txt"),
            operation_type=OperationType.MOVE,
            started_at=datetime.now().isoformat(timespec="seconds"),
            completed_at=None,
            status=OperationStatus.PENDING,
            file_size_bytes=4,
        )
    )

    # Case 3: both exist -> NEEDS_RECOVERY (never overwrites or deletes!)
    src3 = root / "c.txt"
    dest3 = root / "Done" / "c.txt"
    src3.write_text("src", encoding="utf-8")
    dest3.write_text("dst", encoding="utf-8")
    repo.insert(
        OperationRecord(
            operation_id="op-rec3",
            plan_id="p1",
            root_path=str(root),
            source_path=str(src3),
            destination_path=str(dest3),
            operation_type=OperationType.MOVE,
            started_at=datetime.now().isoformat(timespec="seconds"),
            completed_at=None,
            status=OperationStatus.RUNNING,
            file_size_bytes=3,
        )
    )

    report = UndoService(repo).inspect_incomplete_operations()
    assert report.incomplete_count == 3
    assert report.resolved_count == 2
    assert report.needs_attention_count == 1
    assert repo.get("op-rec1").status is OperationStatus.COMPLETED
    assert repo.get("op-rec2").status is OperationStatus.FAILED
    assert repo.get("op-rec3").status is OperationStatus.NEEDS_RECOVERY
    # Both conflicting files preserved untouched.
    assert src3.exists() and dest3.exists()

