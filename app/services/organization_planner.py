"""Service facade for generating proposal-only file organization plans."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from app.agent.organization_agent import OrganizationAgent
from app.models.classification_result import ClassificationResult
from app.models.file_metadata import FileMetadata
from app.models.organization_plan import OrganizationPlan


class OrganizationPlannerService:
    """Coordinates natural-language organization planning for the desktop UI."""

    def __init__(self, agent: OrganizationAgent | None = None) -> None:
        self.agent = agent or OrganizationAgent()

    def generate_plan(
        self,
        *,
        source_root: str | Path,
        instruction: str,
        files: Sequence[FileMetadata],
        classifications: dict[str, ClassificationResult] | None = None,
        model: str | None = None,
    ) -> OrganizationPlan:
        """Return a validated, non-executed `OrganizationPlan`."""
        return self.agent.create_plan(
            source_root=source_root,
            instruction=instruction,
            files=files,
            classifications=classifications,
            model=model,
        )

