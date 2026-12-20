"""Reusable metric card widget for dashboard summaries."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.widgets.components import make_icon_chip


class StatCard(QFrame):
    """Clean white statistics card with title, value, caption, and icon."""

    def __init__(
        self,
        title: str,
        value: str,
        caption: str,
        icon_name: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("StatTitle")
        top_row.addWidget(self.title_label, 1)

        chip = make_icon_chip(
            icon_name,
            color="#52525B",
            chip_size=30,
            icon_size=15,
            parent=self,
        )
        top_row.addWidget(chip)

        self.value_label = QLabel(value, self)
        self.value_label.setObjectName("StatValue")

        self.caption_label = QLabel(caption, self)
        self.caption_label.setObjectName("StatCaption")
        self.caption_label.setWordWrap(True)

        layout.addLayout(top_row)
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

