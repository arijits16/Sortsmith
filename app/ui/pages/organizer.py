"""AI Organizer page with natural-language intent planning and plan preview."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.classification_result import OllamaStatus
from app.models.organization_action import ActionType, ValidationStatus
from app.models.organization_plan import OrganizationPlan
from app.services.ollama_client import DEFAULT_MODEL_NAME
from app.ui.widgets.components import (
    CardFrame,
    SectionHeading,
    StatusBadge,
    make_primary_button,
    make_secondary_button,
)
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.page_header import PageHeader

EXAMPLE_PROMPTS: tuple[str, ...] = (
    "Organize my Downloads folder into documents, images and videos.",
    "Find duplicate files without deleting anything.",
    "Separate academic documents from personal files.",
    "Organize my project files into logical categories.",
)

_VALIDATION_BADGE_VARIANT: dict[ValidationStatus, str] = {
    ValidationStatus.PROPOSED: "neutral",
    ValidationStatus.VALIDATED: "success",
    ValidationStatus.INVALID: "warning",
    ValidationStatus.NEEDS_REVIEW: "info",
}


class AIOrganizerPage(QScrollArea):
    """Natural-language organization request and proposal-only plan preview interface."""

    generate_plan_requested = Signal(str)
    check_ollama_requested = Signal(str)
    model_changed = Signal(str)
    plan_rejected = Signal()
    execute_plan_requested = Signal(object)
    cancel_execution_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PageScrollArea")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._current_plan: OrganizationPlan | None = None

        content = QWidget(self)
        content.setObjectName("PageScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 20, 28, 24)
        layout.setSpacing(14)

        header = PageHeader(
            "AI Organizer",
            "Describe how you want your files structured in plain language. Sortsmith generates a "
            "validated, proposal-only plan before any filesystem changes.",
            content,
        )
        self.model_status_badge = StatusBadge(
            "Local AI · Checking...",
            variant="neutral",
            parent=header,
        )
        header.add_action(self.model_status_badge)
        layout.addWidget(header)

        # Local Ollama runtime configuration card
        model_card = CardFrame(content)
        model_layout = QHBoxLayout(model_card)
        model_layout.setContentsMargins(20, 14, 20, 14)
        model_layout.setSpacing(12)

        model_info = QVBoxLayout()
        model_info.setSpacing(2)
        model_info.addWidget(
            SectionHeading(
                "Local Ollama Model",
                "Used for local classification and organization planning (no external APIs)",
                model_card,
            )
        )
        self.ollama_status_label = QLabel(
            f"Default model: {DEFAULT_MODEL_NAME}. Click Check Status to inspect local Ollama.",
            model_card,
        )
        self.ollama_status_label.setObjectName("MutedText")
        self.ollama_status_label.setWordWrap(True)
        model_info.addWidget(self.ollama_status_label)
        model_layout.addLayout(model_info, 1)

        self.model_selector = QComboBox(model_card)
        self.model_selector.setObjectName("FilterCombo")
        self.model_selector.setEditable(True)
        self.model_selector.addItem(DEFAULT_MODEL_NAME)
        self.model_selector.setCurrentText(DEFAULT_MODEL_NAME)
        self.model_selector.currentTextChanged.connect(self.model_changed.emit)
        model_layout.addWidget(self.model_selector)

        self.check_ollama_button = make_secondary_button("Check Status", "cpu", model_card)
        self.check_ollama_button.clicked.connect(
            lambda: self.check_ollama_requested.emit(self.selected_model)
        )
        model_layout.addWidget(self.check_ollama_button)
        layout.addWidget(model_card)

        # Instruction composer card
        composer_card = CardFrame(content)
        composer_layout = QVBoxLayout(composer_card)
        composer_layout.setContentsMargins(20, 16, 20, 16)
        composer_layout.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.addWidget(
            SectionHeading(
                "Organization Instructions",
                "Plans generated here are proposals only — files are never moved in Phase 6",
                composer_card,
            ),
            1,
        )
        top_row.addWidget(StatusBadge("Proposal only", variant="success", parent=composer_card))
        composer_layout.addLayout(top_row)

        self.instruction_input = QPlainTextEdit(composer_card)
        self.instruction_input.setObjectName("InstructionInput")
        self.instruction_input.setPlaceholderText(
            "Example: Put invoices and financial documents into Finance, college notes into "
            "Education, and programming projects into Development."
        )
        self.instruction_input.setMinimumHeight(105)
        self.instruction_input.setMaximumHeight(160)
        composer_layout.addWidget(self.instruction_input)

        self.planning_progress = QProgressBar(composer_card)
        self.planning_progress.setObjectName("ScanProgress")
        self.planning_progress.setRange(0, 0)
        self.planning_progress.setTextVisible(False)
        self.planning_progress.setFixedHeight(4)
        self.planning_progress.setVisible(False)
        composer_layout.addWidget(self.planning_progress)

        action_row = QHBoxLayout()
        hint = QLabel(
            "Scan a folder in Explorer first. Existing classifications are reused automatically.",
            composer_card,
        )
        hint.setObjectName("MutedText")
        hint.setWordWrap(True)
        action_row.addWidget(hint, 1)

        clear_btn = make_secondary_button("Clear", parent=composer_card)
        clear_btn.clicked.connect(self.instruction_input.clear)
        action_row.addWidget(clear_btn)

        self.generate_button = make_primary_button("Generate Plan", "sparkles", composer_card)
        self.generate_button.clicked.connect(
            lambda: self.generate_plan_requested.emit(self.instruction_input.toPlainText().strip())
        )
        action_row.addWidget(self.generate_button)
        composer_layout.addLayout(action_row)
        layout.addWidget(composer_card)

        # Example prompts card
        prompts_card = CardFrame(content)
        prompts_layout = QVBoxLayout(prompts_card)
        prompts_layout.setContentsMargins(20, 14, 20, 16)
        prompts_layout.setSpacing(10)

        prompts_layout.addWidget(
            SectionHeading(
                "Example Prompts",
                "Click any example to load it into the instruction box above",
                prompts_card,
            )
        )

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        self.prompt_buttons: list[QPushButton] = []
        for idx, prompt in enumerate(EXAMPLE_PROMPTS):
            chip = QPushButton(prompt, prompts_card)
            chip.setObjectName("PromptChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(
                lambda _checked, text=prompt: self.instruction_input.setPlainText(text)
            )
            self.prompt_buttons.append(chip)
            grid.addWidget(chip, idx // 2, idx % 2)
            grid.setColumnStretch(idx % 2, 1)

        prompts_layout.addLayout(grid)
        layout.addWidget(prompts_card)

        # Organization Plan Preview card
        plan_card = CardFrame(content)
        plan_layout = QVBoxLayout(plan_card)
        plan_layout.setContentsMargins(20, 16, 20, 18)
        plan_layout.setSpacing(10)

        plan_header_row = QHBoxLayout()
        self.plan_heading = SectionHeading(
            "Organization Plan Preview",
            "No plan generated yet",
            plan_card,
        )
        plan_header_row.addWidget(self.plan_heading, 1)

        self.plan_status_badge = StatusBadge("Proposed", variant="neutral", parent=plan_card)
        self.plan_status_badge.setVisible(False)
        plan_header_row.addWidget(self.plan_status_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.reject_plan_button = make_secondary_button("Reject Plan", parent=plan_card)
        self.reject_plan_button.setVisible(False)
        self.reject_plan_button.clicked.connect(self.reject_plan)
        plan_header_row.addWidget(self.reject_plan_button)

        self.approve_execute_button = make_primary_button(
            "Approve & Execute Plan",
            "check-circle",
            plan_card,
        )
        self.approve_execute_button.setVisible(False)
        self.approve_execute_button.clicked.connect(self._on_approve_execute_clicked)
        plan_header_row.addWidget(self.approve_execute_button)

        self.cancel_execution_button = make_secondary_button("Cancel Execution", parent=plan_card)
        self.cancel_execution_button.setVisible(False)
        self.cancel_execution_button.clicked.connect(self.cancel_execution_requested.emit)
        plan_header_row.addWidget(self.cancel_execution_button)
        plan_layout.addLayout(plan_header_row)

        self.execution_progress_label = QLabel("", plan_card)
        self.execution_progress_label.setObjectName("MutedText")
        self.execution_progress_label.setVisible(False)
        plan_layout.addWidget(self.execution_progress_label)

        self.plan_warnings_label = QLabel("", plan_card)
        self.plan_warnings_label.setObjectName("MutedText")
        self.plan_warnings_label.setWordWrap(True)
        self.plan_warnings_label.setVisible(False)
        plan_layout.addWidget(self.plan_warnings_label)

        self.plan_stack = QStackedWidget(plan_card)
        empty = EmptyState(
            "cpu",
            "No organization plan yet",
            "Enter your instructions above and click Generate Plan to preview proposed folder "
            "moves, validation statuses, and warnings before execution.",
            self.plan_stack,
        )
        self.plan_stack.addWidget(empty)

        self.plan_table = QTableWidget(0, 6, self.plan_stack)
        self.plan_table.setObjectName("DataTable")
        self.plan_table.setHorizontalHeaderLabels(
            ["Action", "Status", "Source", "Proposed Destination", "Reason", "Warnings"]
        )
        self.plan_table.verticalHeader().setVisible(False)
        self.plan_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.plan_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.plan_table.setShowGrid(False)
        self.plan_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.plan_table.setMinimumHeight(200)

        header_view = self.plan_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.plan_stack.addWidget(self.plan_table)

        self.plan_stack.setCurrentIndex(0)
        plan_layout.addWidget(self.plan_stack)
        layout.addWidget(plan_card)

        layout.addStretch(1)
        self.setWidget(content)

    @property
    def selected_model(self) -> str:
        return self.model_selector.currentText().strip() or DEFAULT_MODEL_NAME

    @property
    def current_plan(self) -> OrganizationPlan | None:
        return self._current_plan

    def set_planning_busy(self, busy: bool) -> None:
        self.planning_progress.setVisible(busy)
        self.generate_button.setEnabled(not busy)

    def apply_ollama_status(self, status: OllamaStatus) -> None:
        """Update model selector choices and status badge from a live check."""
        self.ollama_status_label.setText(status.message)

        current = self.selected_model
        if status.installed_models:
            self.model_selector.blockSignals(True)
            self.model_selector.clear()
            choices = list(status.installed_models)
            if current not in choices:
                choices.insert(0, current)
            self.model_selector.addItems(choices)
            self.model_selector.setCurrentText(current)
            self.model_selector.blockSignals(False)

        if status.available and status.model_available:
            self.model_status_badge.setText(f"Ready · {status.configured_model}")
            self.model_status_badge.set_variant("success")
        elif status.available:
            self.model_status_badge.setText("Model missing")
            self.model_status_badge.set_variant("warning")
        else:
            self.model_status_badge.setText("Ollama offline")
            self.model_status_badge.set_variant("neutral")

    def show_plan(self, plan: OrganizationPlan) -> None:
        """Populate the preview table with a validated proposal-only plan."""
        self._current_plan = plan
        self.plan_heading.subtitle_label.setText(
            f"Plan {plan.plan_id} · {plan.affected_count} proposed move(s) · "
            f"{plan.skipped_count} skipped · {plan.ambiguous_count} need review (no changes made)"
        )
        self.plan_status_badge.setText(plan.validation_status.display_label)
        self.plan_status_badge.set_variant(
            _VALIDATION_BADGE_VARIANT.get(plan.validation_status, "neutral")
        )
        self.plan_status_badge.setVisible(True)
        self.reject_plan_button.setVisible(True)
        has_validated_moves = any(
            a.action_type is ActionType.MOVE
            and a.validation_status is ValidationStatus.VALIDATED
            for a in plan.actions
        )
        self.approve_execute_button.setVisible(True)
        self.approve_execute_button.setEnabled(has_validated_moves)

        if plan.warnings:
            self.plan_warnings_label.setText("Warnings: " + " | ".join(plan.warnings))
            self.plan_warnings_label.setVisible(True)
        else:
            self.plan_warnings_label.setVisible(False)

        self.plan_table.setRowCount(len(plan.actions))
        for row, action in enumerate(plan.actions):
            action_item = QTableWidgetItem(action.action_type.value)
            status_item = QTableWidgetItem(action.validation_status.display_label)
            src_name = Path(action.source_path).name
            src_item = QTableWidgetItem(src_name)
            src_item.setToolTip(action.source_path)

            dest_text = action.proposed_destination or "—"
            dest_item = QTableWidgetItem(dest_text)
            dest_item.setToolTip(dest_text)

            reason_item = QTableWidgetItem(action.reason)
            reason_item.setToolTip(f"{action.reason}\nEvidence: {action.classification_evidence}")

            warn_text = "; ".join(action.warnings) if action.warnings else "—"
            warn_item = QTableWidgetItem(warn_text)
            warn_item.setToolTip(warn_text)

            self.plan_table.setItem(row, 0, action_item)
            self.plan_table.setItem(row, 1, status_item)
            self.plan_table.setItem(row, 2, src_item)
            self.plan_table.setItem(row, 3, dest_item)
            self.plan_table.setItem(row, 4, reason_item)
            self.plan_table.setItem(row, 5, warn_item)

        self.plan_stack.setCurrentIndex(1)

    def set_execution_busy(self, busy: bool, status_text: str = "") -> None:
        self.approve_execute_button.setEnabled(not busy and self._current_plan is not None)
        self.reject_plan_button.setEnabled(not busy)
        self.generate_button.setEnabled(not busy)
        self.cancel_execution_button.setVisible(busy)
        self.execution_progress_label.setVisible(busy or bool(status_text))
        if status_text:
            self.execution_progress_label.setText(status_text)

    def _on_approve_execute_clicked(self) -> None:
        if self._current_plan is not None:
            self.execute_plan_requested.emit(self._current_plan)

    def reject_plan(self) -> None:
        """Discard the currently displayed proposal without touching any files."""
        self._current_plan = None
        self.plan_table.setRowCount(0)
        self.plan_heading.subtitle_label.setText("Plan rejected — no files were modified.")
        self.plan_status_badge.setVisible(False)
        self.reject_plan_button.setVisible(False)
        self.approve_execute_button.setVisible(False)
        self.cancel_execution_button.setVisible(False)
        self.execution_progress_label.setVisible(False)
        self.plan_warnings_label.setVisible(False)
        self.plan_stack.setCurrentIndex(0)
        self.plan_rejected.emit()
