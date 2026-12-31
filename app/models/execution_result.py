"""Structured result models for plan execution, undo, and restart recovery."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.operation_record import OperationRecord, OperationStatus


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """Aggregated outcome of executing an approved organization plan."""

    plan_id: str
    operations: tuple[OperationRecord, ...]
    completed_count: int
    failed_count: int
    skipped_count: int
    needs_recovery_count: int
    cancelled: bool = False


@dataclass(frozen=True, slots=True)
class UndoResult:
    """Outcome of attempting to reverse a single completed move operation."""

    operation_id: str
    status: OperationStatus
    restored_path: str
    message: str
    record: OperationRecord | None = None


@dataclass(frozen=True, slots=True)
class RecoveryReport:
    """Summary of incomplete journal operations inspected after restart."""

    incomplete_count: int
    resolved_count: int
    needs_attention_count: int
    messages: tuple[str, ...]

