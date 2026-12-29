"""AI Organizer page (Phase 1 UI foundation)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.models.classification_result import OllamaStatus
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


class AIOrganizerPage(QScrollArea):
    """Natural-language organization request and planning interface."""

    generate_plan_requested = Signal(str)
    check_ollama_requested = Signal(str)
    model_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PageScrollArea")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget(self)
        content.setObjectName("PageScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(14)

        header = PageHeader(
            "AI Organizer",
            "Describe how you want your files structured in plain language. Sortsmith generates a "
            "reviewable plan before making any filesystem changes.",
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
                "Used for Phase 5 classification (no external APIs)",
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
        composer_layout.setContentsMargins(20, 18, 20, 18)
        composer_layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.addWidget(
            SectionHeading(
                "Organization Instructions",
                "Target model: Qwen 2.5 3B Instruct via Ollama (configurable)",
                composer_card,
            ),
            1,
        )
        top_row.addWidget(StatusBadge("Approval required", variant="success", parent=composer_card))
        composer_layout.addLayout(top_row)

        self.instruction_input = QPlainTextEdit(composer_card)
        self.instruction_input.setObjectName("InstructionInput")
        self.instruction_input.setPlaceholderText(
            "Example: Organize my Downloads folder into documents, images and videos, "
            "and flag exact duplicates for review without deleting anything."
        )
        self.instruction_input.setMinimumHeight(120)
        self.instruction_input.setMaximumHeight(180)
        composer_layout.addWidget(self.instruction_input)

        action_row = QHBoxLayout()
        hint = QLabel(
            "Natural-language organization planning becomes active in Phase 6. "
            "Use Explorer → Classify Files for Phase 5 local AI classification.",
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
        prompts_layout.setContentsMargins(20, 16, 20, 18)
        prompts_layout.setSpacing(12)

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

        # Empty planning / preview state
        plan_card = CardFrame(content)
        plan_layout = QVBoxLayout(plan_card)
        plan_layout.setContentsMargins(20, 18, 20, 18)
        plan_layout.setSpacing(8)

        plan_layout.addWidget(
            SectionHeading(
                "Organization Plan Preview",
                "No plan generated yet",
                plan_card,
            )
        )
        empty = EmptyState(
            "cpu",
            "Agent integration coming in Phases 5–6",
            "When local AI planning is connected, proposed folder moves, explanations, and "
            "duplicate notices will appear here for your explicit review and approval.",
            plan_card,
        )
        plan_layout.addWidget(empty)
        layout.addWidget(plan_card)

        layout.addStretch(1)
        self.setWidget(content)

    @property
    def selected_model(self) -> str:
        return self.model_selector.currentText().strip() or DEFAULT_MODEL_NAME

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
