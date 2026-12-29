"""Structured models for local LLM file classification results and Ollama status."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

CLASSIFICATION_CATEGORIES: tuple[str, ...] = (
    "Work",
    "Education",
    "Finance",
    "Personal",
    "Projects",
    "Media",
    "Software and Development",
    "Other",
)


class ClassificationStatus(str, Enum):
    """Explicit outcome states for classifying a single file."""

    CLASSIFIED = "CLASSIFIED"
    UNCERTAIN = "UNCERTAIN"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class OllamaStatus:
    """Snapshot of local Ollama service availability and model readiness."""

    available: bool
    base_url: str
    configured_model: str
    model_available: bool
    installed_models: tuple[str, ...] = ()
    message: str = ""


@dataclass(frozen=True, slots=True)
class ClassificationResult:
    """Validated structured classification produced for a single discovered file."""

    source_path: str
    primary_category: str
    subcategory: str
    explanation: str
    confidence: float
    status: ClassificationStatus
    model_name: str
    classified_at: datetime
    used_extracted_content: bool = False
    error_message: str | None = None

    @property
    def confidence_label(self) -> str:
        if self.status is ClassificationStatus.FAILED:
            return "—"
        if self.status is ClassificationStatus.UNCERTAIN or self.confidence < 0.45:
            return f"Uncertain ({self.confidence:.0%})"
        if self.confidence >= 0.75:
            return f"High ({self.confidence:.0%})"
        return f"Medium ({self.confidence:.0%})"

    @property
    def display_status(self) -> str:
        labels = {
            ClassificationStatus.CLASSIFIED: "Classified",
            ClassificationStatus.UNCERTAIN: "Uncertain",
            ClassificationStatus.FAILED: "Failed",
            ClassificationStatus.CANCELLED: "Cancelled",
        }
        return labels.get(self.status, self.status.value)


@dataclass(frozen=True, slots=True)
class BatchClassificationResult:
    """Aggregated outcome of a sequential batch classification run."""

    results: tuple[ClassificationResult, ...]
    model_name: str
    cancelled: bool = False

    @property
    def classified_count(self) -> int:
        return sum(1 for r in self.results if r.status is ClassificationStatus.CLASSIFIED)

    @property
    def uncertain_count(self) -> int:
        return sum(1 for r in self.results if r.status is ClassificationStatus.UNCERTAIN)

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if r.status is ClassificationStatus.FAILED)

