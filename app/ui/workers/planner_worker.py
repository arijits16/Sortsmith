"""Background QObject worker for generating organization plans."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal, Slot

from app.models.classification_result import ClassificationResult
from app.models.file_metadata import FileMetadata
from app.services.organization_planner import OrganizationPlannerService


class PlannerWorker(QObject):
    """Runs `OrganizationPlannerService.generate_plan` on a dedicated QThread."""

    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        *,
        source_root: str,
        instruction: str,
        files: Sequence[FileMetadata],
        classifications: dict[str, ClassificationResult] | None = None,
        model: str | None = None,
        service: OrganizationPlannerService | None = None,
    ) -> None:
        super().__init__()
        self._source_root = source_root
        self._instruction = instruction
        self._files = tuple(files)
        self._classifications = dict(classifications) if classifications else {}
        self._model = model
        self._service = service or OrganizationPlannerService()

    @Slot()
    def run(self) -> None:
        try:
            plan = self._service.generate_plan(
                source_root=self._source_root,
                instruction=self._instruction,
                files=self._files,
                classifications=self._classifications,
                model=self._model,
            )
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(plan)
        finally:
            self.done.emit()

