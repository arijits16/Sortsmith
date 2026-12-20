"""Consistent top-of-page header widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


class PageHeader(QWidget):
    """Displays a page title, concise description, and optional right actions."""

    def __init__(
        self,
        title: str,
        description: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("PageTitle")

        self.description_label = QLabel(description, self)
        self.description_label.setObjectName("PageDescription")
        self.description_label.setWordWrap(True)

        text_col.addWidget(self.title_label)
        text_col.addWidget(self.description_label)

        outer.addLayout(text_col, 1)

        self._actions_layout = QHBoxLayout()
        self._actions_layout.setContentsMargins(0, 0, 0, 0)
        self._actions_layout.setSpacing(8)
        self._actions_layout.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        outer.addLayout(self._actions_layout)

    def add_action(self, widget: QWidget) -> None:
        """Append a button, badge, or control to the right side of the header."""
        self._actions_layout.addWidget(widget)

