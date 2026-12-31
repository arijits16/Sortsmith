"""Explicit light-themed confirmation dialog for plan execution."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.components import (
    CardFrame,
    make_icon_chip,
    make_primary_button,
    make_secondary_button,
)


class ConfirmExecutionDialog(QDialog):
    """Readable, theme-consistent modal dialog summarizing a plan before execution."""

    def __init__(
        self,
        *,
        plan_id: str,
        move_count: int,
        skipped_count: int,
        root_folder: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ConfirmDialog")
        self.setWindowTitle("Confirm Plan Execution")
        self.setModal(True)
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        header_row = QHBoxLayout()
        header_row.setSpacing(12)
        header_row.addWidget(
            make_icon_chip(
                "shield",
                color="#3B5BDB",
                chip_size=40,
                icon_size=20,
                accent=True,
                parent=self,
            )
        )

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Confirm Plan Execution", self)
        title.setObjectName("DialogTitle")
        subtitle = QLabel(f"Plan ID: {plan_id}", self)
        subtitle.setObjectName("DialogSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col, 1)
        layout.addLayout(header_row)

        summary_card = CardFrame(self)
        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(16, 14, 16, 14)
        summary_layout.setSpacing(8)

        moves_label = QLabel(f"Validated moves to execute:  <b>{move_count}</b>", summary_card)
        moves_label.setObjectName("DialogBody")
        moves_label.setTextFormat(Qt.TextFormat.RichText)

        skipped_label = QLabel(f"Skipped / needs review:  <b>{skipped_count}</b>", summary_card)
        skipped_label.setObjectName("DialogBody")
        skipped_label.setTextFormat(Qt.TextFormat.RichText)

        root_label = QLabel(f"Root folder:  {root_folder}", summary_card)
        root_label.setObjectName("DialogBody")
        root_label.setWordWrap(True)

        summary_layout.addWidget(moves_label)
        summary_layout.addWidget(skipped_label)
        summary_layout.addWidget(root_label)
        layout.addWidget(summary_card)

        note = QLabel(
            "Files will never be overwritten or deleted. Every move is recorded in the "
            "SQLite operation journal and can be undone while the original path remains free.",
            self,
        )
        note.setObjectName("DialogNote")
        note.setWordWrap(True)
        layout.addWidget(note)

        button_row = QHBoxLayout()
        button_row.setSpacing(10)
        button_row.addStretch(1)

        cancel_btn = make_secondary_button("Cancel", parent=self)
        cancel_btn.clicked.connect(self.reject)
        button_row.addWidget(cancel_btn)

        confirm_btn = make_primary_button("Approve && Execute", "check-circle", self)
        confirm_btn.setDefault(True)
        confirm_btn.clicked.connect(self.accept)
        button_row.addWidget(confirm_btn)

        layout.addLayout(button_row)
