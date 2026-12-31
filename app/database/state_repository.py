"""SQLite repository for workspace preferences, classification metadata, and plan summaries.

Does NOT store extracted document contents.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from app.database.operation_repository import DEFAULT_DB_PATH
from app.models.classification_result import ClassificationResult, ClassificationStatus
from app.models.organization_plan import OrganizationPlan

logger = logging.getLogger(__name__)

_STATE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classification_cache (
    source_path TEXT PRIMARY KEY,
    primary_category TEXT NOT NULL,
    subcategory TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL,
    model_name TEXT NOT NULL,
    classified_at TEXT NOT NULL,
    used_extracted_content INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS plan_summaries (
    plan_id TEXT PRIMARY KEY,
    instruction TEXT NOT NULL,
    source_root TEXT NOT NULL,
    created_at TEXT NOT NULL,
    affected_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    ambiguous_count INTEGER NOT NULL DEFAULT 0,
    validation_status TEXT NOT NULL
);
"""


class StateRepository:
    """Persists lightweight application state in Sortsmith's local SQLite database."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.available = False
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.executescript(_STATE_SCHEMA_SQL)
            self.available = True
        except (sqlite3.Error, OSError) as exc:
            logger.warning("StateRepository initialization failed for %s: %s", self.db_path, exc)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def set_preference(self, key: str, value: str) -> None:
        if not self.available:
            return
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO preferences (key, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    (key, value, now),
                )
        except sqlite3.Error as exc:
            logger.warning("Failed to save preference '%s': %s", key, exc)

    def get_preference(self, key: str, default: str = "") -> str:
        if not self.available:
            return default
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT value FROM preferences WHERE key = ?",
                    (key,),
                ).fetchone()
            return str(row["value"]) if row is not None else default
        except sqlite3.Error as exc:
            logger.warning("Failed to read preference '%s': %s", key, exc)
            return default

    def save_classifications(self, results: tuple[ClassificationResult, ...] | list[ClassificationResult]) -> None:
        if not self.available or not results:
            return
        try:
            with self._connect() as conn:
                conn.executemany(
                    """
                    INSERT INTO classification_cache (
                        source_path, primary_category, subcategory, explanation,
                        confidence, status, model_name, classified_at,
                        used_extracted_content, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_path) DO UPDATE SET
                        primary_category = excluded.primary_category,
                        subcategory = excluded.subcategory,
                        explanation = excluded.explanation,
                        confidence = excluded.confidence,
                        status = excluded.status,
                        model_name = excluded.model_name,
                        classified_at = excluded.classified_at,
                        used_extracted_content = excluded.used_extracted_content,
                        error_message = excluded.error_message
                    """,
                    [
                        (
                            r.source_path,
                            r.primary_category,
                            r.subcategory,
                            r.explanation,
                            float(r.confidence),
                            r.status.value,
                            r.model_name,
                            r.classified_at.isoformat(timespec="seconds"),
                            1 if r.used_extracted_content else 0,
                            r.error_message,
                        )
                        for r in results
                    ],
                )
        except sqlite3.Error as exc:
            logger.warning("Failed to persist classification results: %s", exc)

    def load_classifications(self) -> dict[str, ClassificationResult]:
        if not self.available:
            return {}
        try:
            with self._connect() as conn:
                rows = conn.execute("SELECT * FROM classification_cache").fetchall()
            loaded: dict[str, ClassificationResult] = {}
            for row in rows:
                try:
                    classified_at = datetime.fromisoformat(row["classified_at"])
                except ValueError:
                    classified_at = datetime.now()
                loaded[row["source_path"]] = ClassificationResult(
                    source_path=row["source_path"],
                    primary_category=row["primary_category"],
                    subcategory=row["subcategory"] or "",
                    explanation=row["explanation"] or "",
                    confidence=float(row["confidence"]),
                    status=ClassificationStatus(row["status"]),
                    model_name=row["model_name"],
                    classified_at=classified_at,
                    used_extracted_content=bool(row["used_extracted_content"]),
                    error_message=row["error_message"],
                )
            return loaded
        except sqlite3.Error as exc:
            logger.warning("Failed to load classification cache: %s", exc)
            return {}

    def save_plan_summary(self, plan: OrganizationPlan) -> None:
        if not self.available:
            return
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO plan_summaries (
                        plan_id, instruction, source_root, created_at,
                        affected_count, skipped_count, ambiguous_count, validation_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(plan_id) DO UPDATE SET
                        validation_status = excluded.validation_status
                    """,
                    (
                        plan.plan_id,
                        plan.instruction,
                        plan.source_root,
                        plan.created_at.isoformat(timespec="seconds"),
                        plan.affected_count,
                        plan.skipped_count,
                        plan.ambiguous_count,
                        plan.validation_status.value,
                    ),
                )
        except sqlite3.Error as exc:
            logger.warning("Failed to persist plan summary '%s': %s", plan.plan_id, exc)

