"""Read-only AI classification results panel embedded inside File Explorer."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.classification_result import (
    BatchClassificationResult,
    ClassificationStatus,
)
from app.ui.widgets.components import (
    CardFrame,
    SectionHeading,
    StatusBadge,
    make_secondary_button,
)


class ClassificationPanel(CardFrame):
    """Displays validated local LLM classifications, confidence, and explanations."""

    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(10)

        self.heading = SectionHeading(
            "AI Classification Results",
            "Local Ollama classification — read-only suggestions; no files are moved.",
            self,
        )
        top_row.addWidget(self.heading, 1)

        self.summary_badge = StatusBadge("0 classified", variant="neutral", parent=self)
        top_row.addWidget(self.summary_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.close_button = make_secondary_button("Hide", parent=self)
        self.close_button.clicked.connect(self.close_requested.emit)
        top_row.addWidget(self.close_button)
        layout.addLayout(top_row)

        self.summary_label = QLabel("Run Classify Files to analyze scanned files locally.", self)
        self.summary_label.setObjectName("MutedText")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, 6, self)
        self.table.setObjectName("DataTable")
        self.table.setHorizontalHeaderLabels(
            ["File", "Category", "Subcategory", "Confidence", "Status", "Explanation"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setMinimumHeight(140)
        self.table.setMaximumHeight(230)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def show_result(self, batch: BatchClassificationResult) -> None:
        """Render validated classification results from a batch run."""
        self.table.setRowCount(len(batch.results))

        parts = [
            f"Model: {batch.model_name}",
            f"{batch.classified_count} classified",
        ]
        if batch.uncertain_count:
            parts.append(f"{batch.uncertain_count} uncertain")
        if batch.failed_count:
            parts.append(f"{batch.failed_count} failed")
        if batch.cancelled:
            parts.append("cancelled early")
        self.summary_label.setText(" · ".join(parts))

        if batch.failed_count and batch.classified_count == 0:
            self.summary_badge.setText(f"{batch.failed_count} failed")
            self.summary_badge.set_variant("warning")
        elif batch.uncertain_count:
            self.summary_badge.setText(f"{batch.classified_count} classified")
            self.summary_badge.set_variant("info")
        else:
            self.summary_badge.setText(f"{batch.classified_count} classified")
            self.summary_badge.set_variant("success")

        for row, result in enumerate(batch.results):
            name_item = QTableWidgetItem(Path(result.source_path).name)
            name_item.setToolTip(result.source_path)

            cat_item = QTableWidgetItem(result.primary_category)
            sub_item = QTableWidgetItem(result.subcategory or "—")
            conf_item = QTableWidgetItem(result.confidence_label)
            status_item = QTableWidgetItem(result.display_status)

            explanation_text = (
                result.error_message
                if result.status is ClassificationStatus.FAILED and result.error_message
                else result.explanation
            )
            exp_item = QTableWidgetItem(explanation_text)
            exp_item.setToolTip(explanation_text)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, cat_item)
            self.table.setItem(row, 2, sub_item)
            self.table.setItem(row, 3, conf_item)
            self.table.setItem(row, 4, status_item)
            self.table.setItem(row, 5, exp_item)

