"""Intentional empty-state placeholder widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.widgets.components import make_icon_chip


class EmptyState(QWidget):
    """Centered empty-state view with icon, heading, description, and optional actions."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 36, 24, 36)
        outer.setSpacing(12)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        chip_row = QHBoxLayout()
        chip_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip_row.addWidget(
            make_icon_chip(
                icon_name,
                color="#3B5BDB",
                chip_size=46,
                icon_size=22,
                accent=True,
                parent=self,
            )
        )

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("EmptyStateTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.description_label = QLabel(description, self)
        self.description_label.setObjectName("EmptyStateDescription")
        self.description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.description_label.setWordWrap(True)
        self.description_label.setMinimumWidth(340)
        self.description_label.setMaximumWidth(480)

        self._actions_layout = QHBoxLayout()
        self._actions_layout.setContentsMargins(0, 4, 0, 0)
        self._actions_layout.setSpacing(8)
        self._actions_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        outer.addLayout(chip_row)
        outer.addWidget(self.title_label)
        outer.addWidget(self.description_label)
        outer.addLayout(self._actions_layout)

    def add_action(self, widget: QWidget) -> None:
        """Add an action button below the empty-state description."""
        self._actions_layout.addWidget(widget)
