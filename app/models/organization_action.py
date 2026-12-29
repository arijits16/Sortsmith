"""Structured models for proposed file organization actions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ActionType(str, Enum):
    """Supported proposal action types (Phase 6 never executes actions)."""

    MOVE = "MOVE"
    SKIP = "SKIP"


class ValidationStatus(str, Enum):
    """Explicit validation states distinguishing proposal trust levels."""

    PROPOSED = "PROPOSED"
    VALIDATED = "VALIDATED"
    INVALID = "INVALID"
    NEEDS_REVIEW = "NEEDS_REVIEW"

    @property
    def display_label(self) -> str:
        labels = {
            ValidationStatus.PROPOSED: "Proposed",
            ValidationStatus.VALIDATED: "Validated",
            ValidationStatus.INVALID: "Invalid",
            ValidationStatus.NEEDS_REVIEW: "Needs review",
        }
        return labels.get(self, self.value)


@dataclass(frozen=True, slots=True)
class OrganizationAction:
    """Single proposed (non-executed) filesystem action inside a plan."""

    source_path: str
    proposed_destination: str
    reason: str
    classification_evidence: str
    action_type: ActionType
    validation_status: ValidationStatus
    warnings: tuple[str, ...] = ()

