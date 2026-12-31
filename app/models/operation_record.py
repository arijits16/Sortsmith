"""Structured models for persistent filesystem operation journal records."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class OperationStatus(str, Enum):
    """Lifecycle states persisted in the SQLite operation journal."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"
    NEEDS_RECOVERY = "NEEDS_RECOVERY"

    @property
    def display_label(self) -> str:
        labels = {
            OperationStatus.PENDING: "Pending",
            OperationStatus.RUNNING: "Running",
            OperationStatus.COMPLETED: "Completed",
            OperationStatus.FAILED: "Failed",
            OperationStatus.ROLLED_BACK: "Rolled back",
            OperationStatus.NEEDS_RECOVERY: "Needs recovery",
        }
        return labels.get(self, self.value)


class OperationType(str, Enum):
    """Supported journaled filesystem operation types (no user deletion)."""

    MOVE = "MOVE"
    UNDO = "UNDO"


@dataclass(frozen=True, slots=True)
class OperationRecord:
    """Single journal entry tracking a planned, executed, or undone move."""

    operation_id: str
    plan_id: str
    root_path: str
    source_path: str
    destination_path: str
    operation_type: OperationType
    started_at: str
    completed_at: str | None
    status: OperationStatus
    file_size_bytes: int
    validation_info: str = ""
    error_details: str | None = None
    sha256: str | None = None
    reverses_operation_id: str | None = None

