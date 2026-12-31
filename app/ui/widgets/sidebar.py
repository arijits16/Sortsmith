"""Left navigation sidebar and reusable nav item button."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.icons import render_brand_pixmap, render_icon, render_pixmap


@dataclass(frozen=True)
class NavDestination:
    """Metadata describing a sidebar navigation entry."""

    key: str
    label: str
    icon_name: str


DEFAULT_DESTINATIONS: tuple[NavDestination, ...] = (
    NavDestination("dashboard", "Dashboard", "dashboard"),
    NavDestination("explorer", "Explorer", "folder"),
    NavDestination("organizer", "AI Organizer", "sparkles"),
    NavDestination("history", "Activity History", "history"),
)


class SidebarNavItem(QPushButton):
    """Checkable sidebar navigation button with active/inactive icon tints."""

    def __init__(
        self,
        destination: NavDestination,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(destination.label, parent)
        self.destination = destination
        self.setObjectName("NavItem")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(17, 17))
        self.setMinimumHeight(38)

        self._inactive_icon = render_icon(destination.icon_name, color="#52525B", size=17)
        self._active_icon = render_icon(destination.icon_name, color="#3B5BDB", size=17)
        self.setIcon(self._inactive_icon)
        self.toggled.connect(self._sync_icon)

    def _sync_icon(self, checked: bool) -> None:
        self.setIcon(self._active_icon if checked else self._inactive_icon)


class Sidebar(QFrame):
    """Fixed-width left navigation sidebar with Sortsmith branding."""

    page_selected = Signal(str)
    settings_clicked = Signal()
    about_clicked = Signal()

    def __init__(
        self,
        destinations: tuple[NavDestination, ...] = DEFAULT_DESTINATIONS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(236)

        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._items: dict[str, SidebarNavItem] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 14)
        layout.setSpacing(6)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 4, 14)
        brand_row.setSpacing(10)

        logo = QLabel(self)
        logo.setPixmap(render_brand_pixmap(size=32))
        logo.setFixedSize(32, 32)
        brand_row.addWidget(logo)

        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(1)

        title = QLabel("Sortsmith", self)
        title.setObjectName("BrandTitle")
        tagline = QLabel("Less clutter. More structure.", self)
        tagline.setObjectName("BrandTagline")
        brand_text.addWidget(title)
        brand_text.addWidget(tagline)
        brand_row.addLayout(brand_text, 1)

        layout.addLayout(brand_row)

        section_label = QLabel("WORKSPACE", self)
        section_label.setObjectName("SidebarSectionLabel")
        layout.addWidget(section_label)

        for destination in destinations:
            item = SidebarNavItem(destination, self)
            item.clicked.connect(
                lambda _checked, key=destination.key: self.page_selected.emit(key)
            )
            self._button_group.addButton(item)
            self._items[destination.key] = item
            layout.addWidget(item)

        layout.addStretch(1)

        divider = QFrame(self)
        divider.setObjectName("SidebarDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)

        self.settings_button = QPushButton("Settings", self)
        self.settings_button.setObjectName("NavItem")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setIcon(render_icon("settings", color="#52525B", size=17))
        self.settings_button.setIconSize(QSize(17, 17))
        self.settings_button.setMinimumHeight(36)
        self.settings_button.clicked.connect(self.settings_clicked.emit)
        layout.addWidget(self.settings_button)

        self.about_button = QPushButton("About Sortsmith", self)
        self.about_button.setObjectName("NavItem")
        self.about_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_button.setIcon(render_icon("shield", color="#52525B", size=17))
        self.about_button.setIconSize(QSize(17, 17))
        self.about_button.setMinimumHeight(34)
        self.about_button.clicked.connect(self.about_clicked.emit)
        layout.addWidget(self.about_button)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(10, 4, 8, 2)
        footer_row.setSpacing(6)
        shield_icon = QLabel(self)
        shield_icon.setPixmap(render_pixmap("shield", color="#71717A", size=13))
        footer_text = QLabel("Local-first · Review before move", self)
        footer_text.setObjectName("SidebarFooterLabel")
        footer_row.addWidget(shield_icon)
        footer_row.addWidget(footer_text, 1)
        layout.addLayout(footer_row)

    def set_active(self, key: str) -> None:
        """Select the sidebar item matching `key` without re-emitting click signals."""
        item = self._items.get(key)
        if item is not None:
            item.setChecked(True)

    @property
    def nav_items(self) -> dict[str, SidebarNavItem]:
        """Expose navigation buttons for inspection and automated tests."""
        return dict(self._items)

