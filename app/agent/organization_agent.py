"""Controlled organization agent coordinating intent parsing and plan generation."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

from app.agent.intent_parser import IntentParser
from app.agent.plan_generator import PlanGenerator
from app.models.classification_result import ClassificationResult
from app.models.file_metadata import FileMetadata
from app.models.organization_plan import OrganizationPlan
from app.services.filesystem_scanner import validate_scan_root

logger = logging.getLogger(__name__)


class OrganizationAgent:
    """Single transparent agent producing proposal-only organization plans."""

    def __init__(
        self,
        intent_parser: IntentParser | None = None,
        plan_generator: PlanGenerator | None = None,
    ) -> None:
        self.intent_parser = intent_parser or IntentParser()
        self.plan_generator = plan_generator or PlanGenerator()

    def create_plan(
        self,
        *,
        source_root: str | Path,
        instruction: str,
        files: Sequence[FileMetadata],
        classifications: dict[str, ClassificationResult] | None = None,
        model: str | None = None,
    ) -> OrganizationPlan:
        """Interpret `instruction` and build a validated proposal without modifying files."""
        validated_root = validate_scan_root(source_root)
        cleaned_instruction = instruction.strip()
        if not cleaned_instruction:
            raise ValueError("Please enter organization instructions before generating a plan.")

        # Reuse already-available classifications; never re-infer needlessly.
        intent = self.intent_parser.parse(cleaned_instruction, model=model)
        plan = self.plan_generator.generate(
            source_root=validated_root,
            instruction=cleaned_instruction,
            intent=intent,
            files=files,
            classifications=classifications,
        )
        logger.info(
            "Generated plan %s: status=%s affected=%d skipped=%d ambiguous=%d warnings=%d",
            plan.plan_id,
            plan.validation_status.value,
            plan.affected_count,
            plan.skipped_count,
            plan.ambiguous_count,
            len(plan.warnings),
        )
        return plan

