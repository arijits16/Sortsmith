"""Safe undo and restart-recovery service backed by the SQLite operation journal."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path

from app.database.operation_repository import OperationRepository
from app.models.execution_result import RecoveryReport, UndoResult
from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
from app.services.operation_executor import safe_move_file
from app.services.operation_validator import OperationValidator

logger = logging.getLogger(__name__)


class UndoService:
    """Reverses completed moves safely and inspects interrupted operations."""

    def __init__(
        self,
        repository: OperationRepository,
        validator: OperationValidator | None = None,
    ) -> None:
        self.repository = repository
        self.validator = validator or OperationValidator()

    def undo_operation(self, operation_id: str) -> UndoResult:
        """Restore a completed MOVE operation back to its original path without overwriting."""
        original = self.repository.get(operation_id)
        if original is None:
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.FAILED,
                restored_path="",
                message=f"Operation '{operation_id}' was not found in the journal.",
            )

        if original.operation_type is not OperationType.MOVE:
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.FAILED,
                restored_path="",
                message="Only MOVE operations can be undone.",
            )

        if original.status is OperationStatus.ROLLED_BACK:
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.ROLLED_BACK,
                restored_path=original.source_path,
                message="This operation has already been rolled back.",
            )

        if original.status is not OperationStatus.COMPLETED:
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.FAILED,
                restored_path="",
                message=f"Operation status '{original.status.value}' cannot be safely undone.",
            )

        # Reverse direction: move destination_path back to source_path.
        outcome = self.validator.validate_move(
            source_root=original.root_path,
            source_path=original.destination_path,
            destination_path=original.source_path,
            expected_size=original.file_size_bytes or None,
            expected_sha256=original.sha256,
        )

        undo_id = f"undo-{uuid.uuid4().hex[:12]}"
        started_at = datetime.now().isoformat(timespec="seconds")

        if not outcome.allowed:
            failed_rec = OperationRecord(
                operation_id=undo_id,
                plan_id=original.plan_id,
                root_path=original.root_path,
                source_path=original.destination_path,
                destination_path=original.source_path,
                operation_type=OperationType.UNDO,
                started_at=started_at,
                completed_at=datetime.now().isoformat(timespec="seconds"),
                status=OperationStatus.FAILED,
                file_size_bytes=original.file_size_bytes,
                validation_info="Undo pre-validation failed",
                error_details=outcome.reason,
                reverses_operation_id=original.operation_id,
            )
            self.repository.insert(failed_rec)
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.FAILED,
                restored_path="",
                message=f"Cannot safely undo: {outcome.reason}",
                record=failed_rec,
            )

        undo_rec = OperationRecord(
            operation_id=undo_id,
            plan_id=original.plan_id,
            root_path=original.root_path,
            source_path=original.destination_path,
            destination_path=original.source_path,
            operation_type=OperationType.UNDO,
            started_at=started_at,
            completed_at=None,
            status=OperationStatus.RUNNING,
            file_size_bytes=outcome.file_size_bytes,
            validation_info="Undo pre-validation passed",
            sha256=outcome.sha256 or original.sha256,
            reverses_operation_id=original.operation_id,
        )
        self.repository.insert(undo_rec)

        try:
            digest = safe_move_file(
                Path(original.destination_path),
                Path(original.source_path),
                expected_sha256=original.sha256,
            )
        except Exception as exc:
            err_text = str(exc) or type(exc).__name__
            finished_at = datetime.now().isoformat(timespec="seconds")
            self.repository.update_status(
                undo_id,
                OperationStatus.NEEDS_RECOVERY,
                completed_at=finished_at,
                error_details=err_text,
            )
            logger.warning("Undo failed for %s: %s", operation_id, err_text)
            return UndoResult(
                operation_id=operation_id,
                status=OperationStatus.NEEDS_RECOVERY,
                restored_path="",
                message=f"Undo interrupted: {err_text}",
                record=self.repository.get(undo_id),
            )

        finished_at = datetime.now().isoformat(timespec="seconds")
        self.repository.update_status(
            undo_id,
            OperationStatus.COMPLETED,
            completed_at=finished_at,
            sha256=digest,
        )
        self.repository.update_status(
            original.operation_id,
            OperationStatus.ROLLED_BACK,
            validation_info=f"Rolled back by {undo_id}",
        )
        return UndoResult(
            operation_id=operation_id,
            status=OperationStatus.ROLLED_BACK,
            restored_path=original.source_path,
            message=f"Restored to {original.source_path}.",
            record=self.repository.get(undo_id),
        )

    def inspect_incomplete_operations(self) -> RecoveryReport:
        """Inspect operations left incomplete after a crash or restart.

        Never deletes or overwrites files. Ambiguous states are marked NEEDS_RECOVERY
        with clear guidance for manual inspection.
        """
        incomplete = self.repository.list_incomplete()
        resolved = 0
        attention = 0
        messages: list[str] = []

        for op in incomplete:
            src_exists = Path(op.source_path).exists()
            dest_exists = Path(op.destination_path).exists()
            now = datetime.now().isoformat(timespec="seconds")

            if dest_exists and not src_exists:
                self.repository.update_status(
                    op.operation_id,
                    OperationStatus.COMPLETED,
                    completed_at=now,
                    validation_info="Recovered: verified file present at destination.",
                )
                resolved += 1
                messages.append(f"{op.operation_id}: marked COMPLETED (file at destination).")
            elif src_exists and not dest_exists:
                self.repository.update_status(
                    op.operation_id,
                    OperationStatus.FAILED,
                    completed_at=now,
                    error_details="Interrupted before move; original file intact at source.",
                )
                resolved += 1
                messages.append(f"{op.operation_id}: marked FAILED (original intact at source).")
            else:
                self.repository.update_status(
                    op.operation_id,
                    OperationStatus.NEEDS_RECOVERY,
                    error_details=(
                        "Both source and destination exist."
                        if (src_exists and dest_exists)
                        else "Neither source nor destination found."
                    ),
                )
                attention += 1
                messages.append(
                    f"{op.operation_id}: NEEDS_RECOVERY (manual inspection required)."
                )

        return RecoveryReport(
            incomplete_count=len(incomplete),
            resolved_count=resolved,
            needs_attention_count=attention,
            messages=tuple(messages),
        )

