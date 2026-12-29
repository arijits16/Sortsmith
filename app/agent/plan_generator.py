"""Deterministic organization plan generator and path safety validator."""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path, PureWindowsPath

from app.models.classification_result import ClassificationResult, ClassificationStatus
from app.models.file_metadata import FileMetadata
from app.models.organization_action import (
    ActionType,
    OrganizationAction,
    ValidationStatus,
)
from app.models.organization_plan import (
    OrganizationIntent,
    OrganizationPlan,
    OrganizationRule,
)

_WINDOWS_INVALID_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def validate_destination_folder_name(folder: str) -> tuple[bool, str]:
    """Validate that a proposed logical folder name is safe and strictly relative."""
    if not folder or not folder.strip():
        return False, "Proposed destination folder name is empty."

    raw = folder
    if os.path.isabs(raw) or PureWindowsPath(raw).is_absolute():
        return False, f"Absolute external destination rejected: '{raw}'."

    if raw.startswith(("/", "\\")):
        return False, f"Rooted destination path rejected: '{raw}'."

    # Normalize slashes to inspect every path segment.
    segments = re.split(r"[\\/]+", raw)
    if any(seg in ("", ".", "..") for seg in segments):
        return False, f"Path traversal or empty segment rejected: '{raw}'."

    for seg in segments:
        if _WINDOWS_INVALID_CHARS.search(seg):
            return False, f"Invalid character in folder name: '{seg}'."
        if seg.endswith((" ", ".")):
            return False, f"Folder name cannot end with space or dot: '{seg}'."
        stem = seg.split(".")[0].upper()
        if stem in _WINDOWS_RESERVED_NAMES:
            return False, f"Reserved Windows device name rejected: '{seg}'."

    return True, ""


def _is_within_root(target: str, resolved_root: str) -> bool:
    norm_root = os.path.normcase(os.path.abspath(resolved_root))
    norm_target = os.path.normcase(os.path.abspath(target))
    try:
        return os.path.commonpath([norm_root, norm_target]) == norm_root
    except ValueError:
        return False


def _match_rule(
    meta: FileMetadata,
    classification: ClassificationResult | None,
    rules: tuple[OrganizationRule, ...],
) -> tuple[OrganizationRule | None, str]:
    """Match a single file deterministically against parsed semantic rules."""
    if classification is not None and classification.status is ClassificationStatus.CLASSIFIED:
        for rule in rules:
            if classification.primary_category in rule.categories:
                return rule, f"Matched category '{classification.primary_category}'"

    name_lower = meta.name.casefold()
    explanation_lower = classification.explanation.casefold() if classification else ""
    ext_lower = meta.extension.lower()

    for rule in rules:
        if ext_lower and ext_lower in rule.extensions:
            return rule, f"Matched extension '{ext_lower}'"
        for keyword in rule.keywords:
            if keyword and (keyword in name_lower or keyword in explanation_lower):
                return rule, f"Matched keyword '{keyword}'"

    return None, ""


def _format_evidence(classification: ClassificationResult | None) -> str:
    if classification is None:
        return "Unclassified (metadata only)"
    if classification.status is ClassificationStatus.FAILED:
        return f"Classification failed ({classification.error_message or 'error'})"
    if classification.status is ClassificationStatus.UNCERTAIN:
        return (
            f"Uncertain: {classification.primary_category} "
            f"({classification.confidence:.0%}) — {classification.explanation}"
        )
    return (
        f"{classification.primary_category}"
        + (f" / {classification.subcategory}" if classification.subcategory else "")
        + f" ({classification.confidence:.0%}) — {classification.explanation}"
    )


class PlanGenerator:
    """Builds and deterministically validates proposal-only organization plans."""

    def generate(
        self,
        *,
        source_root: str | Path,
        instruction: str,
        intent: OrganizationIntent,
        files: Sequence[FileMetadata],
        classifications: dict[str, ClassificationResult] | None = None,
    ) -> OrganizationPlan:
        """Produce a validated `OrganizationPlan` without touching the filesystem."""
        resolved_root = str(Path(source_root).resolve())
        cls_map = classifications or {}
        plan_warnings: list[str] = list(intent.warnings)
        actions: list[OrganizationAction] = []

        # Validate folder names for all rules upfront.
        rule_validity: dict[str, tuple[bool, str]] = {
            rule.target_folder: validate_destination_folder_name(rule.target_folder)
            for rule in intent.rules
        }
        for folder, (ok, reason) in rule_validity.items():
            if not ok:
                plan_warnings.append(f"Invalid target folder '{folder}': {reason}")

        if not files:
            plan_warnings.append("No scanned files are available to organize.")

        if intent.ambiguous and not intent.rules:
            plan_warnings.append(
                "Instruction is ambiguous. Provide clearer category-to-folder instructions."
            )

        # Track proposed destination paths to detect collisions inside the same plan.
        proposed_dest_counts: dict[str, int] = {}

        preliminary: list[OrganizationAction] = []
        for meta in files:
            classification = cls_map.get(meta.path)
            evidence = _format_evidence(classification)

            # Uncertain classifications are flagged for user review rather than auto-planned.
            if classification is not None and classification.status is ClassificationStatus.UNCERTAIN:
                preliminary.append(
                    OrganizationAction(
                        source_path=meta.path,
                        proposed_destination="",
                        reason="Skipped because classification is uncertain.",
                        classification_evidence=evidence,
                        action_type=ActionType.SKIP,
                        validation_status=ValidationStatus.NEEDS_REVIEW,
                        warnings=("Uncertain classification requires manual review.",),
                    )
                )
                continue

            matched_rule, match_reason = _match_rule(meta, classification, intent.rules)
            if matched_rule is None:
                preliminary.append(
                    OrganizationAction(
                        source_path=meta.path,
                        proposed_destination="",
                        reason="No rule matched this file.",
                        classification_evidence=evidence,
                        action_type=ActionType.SKIP,
                        validation_status=ValidationStatus.PROPOSED,
                    )
                )
                continue

            folder_ok, folder_err = rule_validity[matched_rule.target_folder]
            if not folder_ok:
                preliminary.append(
                    OrganizationAction(
                        source_path=meta.path,
                        proposed_destination=matched_rule.target_folder,
                        reason=f"{match_reason}, but destination folder is invalid.",
                        classification_evidence=evidence,
                        action_type=ActionType.MOVE,
                        validation_status=ValidationStatus.INVALID,
                        warnings=(folder_err,),
                    )
                )
                continue

            dest_dir = Path(resolved_root).joinpath(
                *re.split(r"[\\/]+", matched_rule.target_folder.strip())
            )
            dest_path = dest_dir / meta.name
            dest_str = str(dest_path.resolve(strict=False))

            action_warnings: list[str] = []
            status = ValidationStatus.VALIDATED

            if not _is_within_root(dest_str, resolved_root):
                status = ValidationStatus.INVALID
                action_warnings.append("Resolved destination escapes the selected root directory.")
            elif os.path.normcase(os.path.abspath(meta.path)) == os.path.normcase(dest_str):
                # Already in the target folder — skip cleanly.
                preliminary.append(
                    OrganizationAction(
                        source_path=meta.path,
                        proposed_destination=dest_str,
                        reason="File is already inside the proposed destination folder.",
                        classification_evidence=evidence,
                        action_type=ActionType.SKIP,
                        validation_status=ValidationStatus.VALIDATED,
                    )
                )
                continue
            elif dest_path.exists():
                status = ValidationStatus.NEEDS_REVIEW
                action_warnings.append("A file already exists at the proposed destination path.")
                plan_warnings.append(f"Existing destination conflict: {dest_path}")

            if status is not ValidationStatus.INVALID:
                norm_dest = os.path.normcase(dest_str)
                proposed_dest_counts[norm_dest] = proposed_dest_counts.get(norm_dest, 0) + 1

            preliminary.append(
                OrganizationAction(
                    source_path=meta.path,
                    proposed_destination=dest_str,
                    reason=match_reason,
                    classification_evidence=evidence,
                    action_type=ActionType.MOVE,
                    validation_status=status,
                    warnings=tuple(action_warnings),
                )
            )

        # Second pass: flag duplicate proposed destination filenames within the same plan.
        for action in preliminary:
            if (
                action.action_type is ActionType.MOVE
                and action.proposed_destination
                and action.validation_status is not ValidationStatus.INVALID
            ):
                norm_dest = os.path.normcase(action.proposed_destination)
                if proposed_dest_counts.get(norm_dest, 0) > 1:
                    warning_msg = "Duplicate destination filename conflict inside this plan."
                    if warning_msg not in plan_warnings:
                        plan_warnings.append(warning_msg)
                    actions.append(
                        OrganizationAction(
                            source_path=action.source_path,
                            proposed_destination=action.proposed_destination,
                            reason=action.reason,
                            classification_evidence=action.classification_evidence,
                            action_type=action.action_type,
                            validation_status=ValidationStatus.NEEDS_REVIEW,
                            warnings=(*action.warnings, warning_msg),
                        )
                    )
                    continue
            actions.append(action)

        affected_count = sum(1 for a in actions if a.action_type is ActionType.MOVE)
        skipped_count = sum(1 for a in actions if a.action_type is ActionType.SKIP)
        ambiguous_count = sum(
            1 for a in actions if a.validation_status is ValidationStatus.NEEDS_REVIEW
        )
        invalid_count = sum(
            1 for a in actions if a.validation_status is ValidationStatus.INVALID
        )

        if invalid_count > 0:
            overall_status = ValidationStatus.INVALID
        elif ambiguous_count > 0 or intent.ambiguous:
            overall_status = ValidationStatus.NEEDS_REVIEW
        elif affected_count > 0:
            overall_status = ValidationStatus.VALIDATED
        else:
            overall_status = ValidationStatus.PROPOSED

        return OrganizationPlan(
            plan_id=f"plan-{uuid.uuid4().hex[:8]}",
            instruction=instruction.strip(),
            created_at=datetime.now(),
            source_root=resolved_root,
            actions=tuple(actions),
            affected_count=affected_count,
            skipped_count=skipped_count,
            ambiguous_count=ambiguous_count,
            warnings=tuple(dict.fromkeys(plan_warnings)),
            validation_status=overall_status,
        )
