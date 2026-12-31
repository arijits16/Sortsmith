"""SQLite repository for Sortsmith's persistent operation journal."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
from app.utils.paths import get_app_data_dir

DEFAULT_DB_PATH = get_app_data_dir() / "sortsmith.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operations (
    operation_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL,
    root_path TEXT NOT NULL,
    source_path TEXT NOT NULL,
    destination_path TEXT NOT NULL,
    operation_type TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    validation_info TEXT NOT NULL DEFAULT '',
    error_details TEXT,
    sha256 TEXT,
    reverses_operation_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_operations_plan_id ON operations(plan_id);
CREATE INDEX IF NOT EXISTS idx_operations_status ON operations(status);
"""


class OperationRepository:
    """Persists and queries filesystem operation journal entries in SQLite."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    def insert(self, record: OperationRecord) -> None:
        """Persist a new operation journal record."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO operations (
                    operation_id, plan_id, root_path, source_path, destination_path,
                    operation_type, started_at, completed_at, status, file_size_bytes,
                    validation_info, error_details, sha256, reverses_operation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.operation_id,
                    record.plan_id,
                    record.root_path,
                    record.source_path,
                    record.destination_path,
                    record.operation_type.value,
                    record.started_at,
                    record.completed_at,
                    record.status.value,
                    record.file_size_bytes,
                    record.validation_info,
                    record.error_details,
                    record.sha256,
                    record.reverses_operation_id,
                ),
            )

    def update_status(
        self,
        operation_id: str,
        status: OperationStatus,
        *,
        completed_at: str | None = None,
        error_details: str | None = None,
        sha256: str | None = None,
        validation_info: str | None = None,
    ) -> None:
        """Update status and outcome metadata for an existing journal entry."""
        fields = ["status = ?"]
        params: list[object] = [status.value]

        if completed_at is not None:
            fields.append("completed_at = ?")
            params.append(completed_at)
        if error_details is not None:
            fields.append("error_details = ?")
            params.append(error_details)
        if sha256 is not None:
            fields.append("sha256 = ?")
            params.append(sha256)
        if validation_info is not None:
            fields.append("validation_info = ?")
            params.append(validation_info)

        params.append(operation_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE operations SET {', '.join(fields)} WHERE operation_id = ?",
                tuple(params),
            )

    def get(self, operation_id: str) -> OperationRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM operations WHERE operation_id = ?",
                (operation_id,),
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_all(self, *, status_filter: OperationStatus | None = None) -> tuple[OperationRecord, ...]:
        with self._connect() as conn:
            if status_filter is not None:
                rows = conn.execute(
                    "SELECT * FROM operations WHERE status = ? ORDER BY started_at DESC, rowid DESC",
                    (status_filter.value,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM operations ORDER BY started_at DESC, rowid DESC"
                ).fetchall()
        return tuple(self._row_to_record(r) for r in rows)

    def list_incomplete(self) -> tuple[OperationRecord, ...]:
        """Return operations left in PENDING, RUNNING, or NEEDS_RECOVERY states."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM operations
                WHERE status IN (?, ?, ?)
                ORDER BY started_at ASC, rowid ASC
                """,
                (
                    OperationStatus.PENDING.value,
                    OperationStatus.RUNNING.value,
                    OperationStatus.NEEDS_RECOVERY.value,
                ),
            ).fetchall()
        return tuple(self._row_to_record(r) for r in rows)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> OperationRecord:
        return OperationRecord(
            operation_id=row["operation_id"],
            plan_id=row["plan_id"],
            root_path=row["root_path"],
            source_path=row["source_path"],
            destination_path=row["destination_path"],
            operation_type=OperationType(row["operation_type"]),
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            status=OperationStatus(row["status"]),
            file_size_bytes=int(row["file_size_bytes"]),
            validation_info=row["validation_info"] or "",
            error_details=row["error_details"],
            sha256=row["sha256"],
            reverses_operation_id=row["reverses_operation_id"],
        )

