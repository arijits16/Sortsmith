"""Safe, deterministic filesystem execution engine for approved organization plans."""

from __future__ import annotations

import errno
import logging
import os
import shutil
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.database.operation_repository import OperationRepository
from app.models.execution_result import ExecutionResult
from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
from app.models.organization_action import ActionType, ValidationStatus
from app.models.organization_plan import OrganizationPlan
from app.services.operation_validator import OperationValidator, compute_sha256

logger = logging.getLogger(__name__)

ExecutionProgressCallback = Callable[[int, int, str, int, int], None]
CancelCheck = Callable[[], bool]


def safe_move_file(source: Path, destination: Path, expected_sha256: str | None = None) -> str:
    """Move `source` to `destination` without ever overwriting an existing file.

    Prefers atomic `os.rename` on the same filesystem. On cross-filesystem moves
    (`EXDEV`), copies to a unique temporary file in the destination directory,
    verifies size and SHA-256 digest, atomically renames into place, and only
    then removes the original source as part of the controlled move.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Destination already exists: {destination}")

    digest_before = expected_sha256 or compute_sha256(source)

    try:
        os.rename(source, destination)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        # Controlled cross-filesystem move.
        temp_dest = destination.parent / f".sortsmith_tmp_{uuid.uuid4().hex}"
        try:
            shutil.copy2(source, temp_dest)
            src_size = os.stat(source).st_size
            tmp_size = os.stat(temp_dest).st_size
            if tmp_size != src_size:
                raise OSError("Cross-filesystem copy verification failed (size mismatch).")
            tmp_hash = compute_sha256(temp_dest)
            if tmp_hash != digest_before:
                raise OSError("Cross-filesystem copy verification failed (SHA-256 mismatch).")
            if destination.exists():
                raise FileExistsError(f"Destination appeared during copy: {destination}")
            os.rename(temp_dest, destination)
        except Exception:
            # Clean up incomplete temporary file if it exists.
            if temp_dest.exists():
                try:
                    os.unlink(temp_dest)
                except OSError:
                    pass
            raise
        else:
            # Source removal strictly completes a verified cross-filesystem move.
            os.unlink(source)

    if not destination.exists():
        raise OSError(f"Move verification failed: destination missing ({destination}).")
    return digest_before


class OperationExecutor:
    """Executes explicitly approved organization plans with full SQLite journaling."""

    def __init__(
        self,
        repository: OperationRepository,
        validator: OperationValidator | None = None,
    ) -> None:
        self.repository = repository
        self.validator = validator or OperationValidator()

    def execute_plan(
        self,
        plan: OrganizationPlan,
        *,
        approved: bool = False,
        expected_sizes: dict[str, int] | None = None,
        progress_callback: ExecutionProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
    ) -> ExecutionResult:
        """Execute validated MOVE actions from an explicitly user-approved plan."""
        if not approved:
            raise PermissionError(
                "Explicit user approval is required before executing any organization plan."
            )

        executable_actions = [
            action
            for action in plan.actions
            if action.action_type is ActionType.MOVE
            and action.validation_status is ValidationStatus.VALIDATED
        ]
        skipped_count = len(plan.actions) - len(executable_actions)

        records: list[OperationRecord] = []
        completed_count = 0
        failed_count = 0
        needs_recovery_count = 0
        cancelled = False
        total = len(executable_actions)
        size_hints = expected_sizes or {}

        for idx, action in enumerate(executable_actions, start=1):
            # Cancel only between operations — never halfway through an active move.
            if cancel_check and cancel_check():
                cancelled = True
                break

            op_id = f"op-{uuid.uuid4().hex[:12]}"
            started_at = datetime.now().isoformat(timespec="seconds")

            # Immediately revalidate before execution to minimize TOCTOU risk.
            outcome = self.validator.validate_move(
                source_root=plan.source_root,
                source_path=action.source_path,
                destination_path=action.proposed_destination,
                expected_size=size_hints.get(action.source_path),
            )

            if not outcome.allowed:
                record = OperationRecord(
                    operation_id=op_id,
                    plan_id=plan.plan_id,
                    root_path=plan.source_root,
                    source_path=action.source_path,
                    destination_path=action.proposed_destination,
                    operation_type=OperationType.MOVE,
                    started_at=started_at,
                    completed_at=datetime.now().isoformat(timespec="seconds"),
                    status=OperationStatus.FAILED,
                    file_size_bytes=0,
                    validation_info="Pre-execution validation failed",
                    error_details=outcome.reason,
                )
                self.repository.insert(record)
                records.append(record)
                failed_count += 1
                if progress_callback:
                    progress_callback(
                        idx, total, Path(action.source_path).name, completed_count, failed_count
                    )
                continue

            initial = OperationRecord(
                operation_id=op_id,
                plan_id=plan.plan_id,
                root_path=plan.source_root,
                source_path=action.source_path,
                destination_path=action.proposed_destination,
                operation_type=OperationType.MOVE,
                started_at=started_at,
                completed_at=None,
                status=OperationStatus.RUNNING,
                file_size_bytes=outcome.file_size_bytes,
                validation_info="Pre-execution validation passed",
                sha256=outcome.sha256 or None,
            )
            self.repository.insert(initial)

            try:
                digest = safe_move_file(
                    Path(action.source_path),
                    Path(action.proposed_destination),
                    expected_sha256=outcome.sha256 or None,
                )
            except (PermissionError, FileExistsError, FileNotFoundError, OSError) as exc:
                err_text = str(exc) or type(exc).__name__
                src_exists = Path(action.source_path).exists()
                dest_exists = Path(action.proposed_destination).exists()
                status = (
                    OperationStatus.NEEDS_RECOVERY
                    if (src_exists and dest_exists) or (not src_exists and not dest_exists)
                    else OperationStatus.FAILED
                )
                finished_at = datetime.now().isoformat(timespec="seconds")
                self.repository.update_status(
                    op_id,
                    status,
                    completed_at=finished_at,
                    error_details=err_text,
                )
                logger.warning("Move failed (%s) %s -> %s: %s", status.value, action.source_path, action.proposed_destination, err_text)
                updated = self.repository.get(op_id) or initial
                records.append(updated)
                if status is OperationStatus.NEEDS_RECOVERY:
                    needs_recovery_count += 1
                else:
                    failed_count += 1
            else:
                finished_at = datetime.now().isoformat(timespec="seconds")
                self.repository.update_status(
                    op_id,
                    OperationStatus.COMPLETED,
                    completed_at=finished_at,
                    sha256=digest,
                )
                updated = self.repository.get(op_id) or initial
                records.append(updated)
                completed_count += 1

            if progress_callback:
                progress_callback(
                    idx, total, Path(action.source_path).name, completed_count, failed_count
                )

        return ExecutionResult(
            plan_id=plan.plan_id,
            operations=tuple(records),
            completed_count=completed_count,
            failed_count=failed_count,
            skipped_count=skipped_count,
            needs_recovery_count=needs_recovery_count,
            cancelled=cancelled,
        )

