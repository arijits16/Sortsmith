"""Structured data models shared across Sortsmith layers."""

from __future__ import annotations

from app.models.classification_result import (
    CLASSIFICATION_CATEGORIES,
    BatchClassificationResult,
    ClassificationResult,
    ClassificationStatus,
    OllamaStatus,
)
from app.models.duplicate_group import (
    DuplicateDetectionStatus,
    DuplicateError,
    DuplicateFile,
    DuplicateGroup,
    DuplicateScanResult,
)
from app.models.execution_result import (
    ExecutionResult,
    RecoveryReport,
    UndoResult,
)
from app.models.extraction_result import (
    ExtractionLimits,
    ExtractionResult,
    ExtractionStatus,
)
from app.models.file_metadata import (
    FILE_CATEGORIES,
    FileMetadata,
    ScanError,
    ScanResult,
    format_file_size,
)
from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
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

__all__ = [
    "ActionType",
    "BatchClassificationResult",
    "CLASSIFICATION_CATEGORIES",
    "ClassificationResult",
    "ClassificationStatus",
    "DuplicateDetectionStatus",
    "DuplicateError",
    "DuplicateFile",
    "DuplicateGroup",
    "DuplicateScanResult",
    "ExecutionResult",
    "ExtractionLimits",
    "ExtractionResult",
    "ExtractionStatus",
    "FILE_CATEGORIES",
    "FileMetadata",
    "OllamaStatus",
    "OperationRecord",
    "OperationStatus",
    "OperationType",
    "OrganizationAction",
    "OrganizationIntent",
    "OrganizationPlan",
    "OrganizationRule",
    "RecoveryReport",
    "ScanError",
    "ScanResult",
    "UndoResult",
    "ValidationStatus",
    "format_file_size",
]
