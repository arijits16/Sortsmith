"""Structured models for natural-language organization intents and plans."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.models.organization_action import OrganizationAction, ValidationStatus


@dataclass(frozen=True, slots=True)
class OrganizationRule:
    """Semantic grouping rule parsed from a user's natural-language request."""

    target_folder: str
    categories: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    extensions: tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True, slots=True)
class OrganizationIntent:
    """Validated semantic interpretation of a user organization instruction."""

    summary: str
    rules: tuple[OrganizationRule, ...]
    ambiguous: bool = False
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OrganizationPlan:
    """Complete, validated proposal returned by the organization planner."""

    plan_id: str
    instruction: str
    created_at: datetime
    source_root: str
    actions: tuple[OrganizationAction, ...]
    affected_count: int
    skipped_count: int
    ambiguous_count: int
    warnings: tuple[str, ...]
    validation_status: ValidationStatus

