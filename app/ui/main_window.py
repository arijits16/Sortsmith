"""Main Sortsmith desktop application shell."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.explorer import FileExplorerPage
from app.ui.pages.history import ActivityHistoryPage
from app.ui.pages.organizer import AIOrganizerPage
from app.ui.widgets.components import StatusBadge
from app.ui.widgets.sidebar import Sidebar

_THEME_PATH = Path(__file__).parent / "styles" / "theme.qss"

_PAGE_TITLES: dict[str, str] = {
    "dashboard": "Dashboard",
    "explorer": "Explorer",
    "organizer": "AI Organizer",
    "history": "Activity History",
}


def load_stylesheet() -> str:
    """Load the Sortsmith light-theme QSS stylesheet."""
    if not _THEME_PATH.is_file():
        return ""
    return _THEME_PATH.read_text(encoding="utf-8")


class MainWindow(QMainWindow):
    """Top-level Sortsmith window housing the sidebar, header bar, and page stack."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sortsmith")
        self.resize(1200, 760)
        self.setMinimumSize(960, 640)

        root = QWidget(self)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Fixed left sidebar
        self.sidebar = Sidebar(parent=root)
        self.sidebar.page_selected.connect(self.navigate_to)
        self.sidebar.settings_clicked.connect(
            lambda: self.show_notice(
                "Settings will be available in a future phase (including Ollama model selection)."
            )
        )
        root_layout.addWidget(self.sidebar)

        # Right column: top bar + optional notice bar + stacked pages
        right_col = QWidget(root)
        right_col.setObjectName("ContentViewport")
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        right_layout.addWidget(self._build_top_bar(right_col))
        right_layout.addWidget(self._build_notice_bar(right_col))

        self.page_stack = QStackedWidget(right_col)
        self.pages: dict[str, QWidget] = {}
        self._register_pages()
        right_layout.addWidget(self.page_stack, 1)

        root_layout.addWidget(right_col, 1)
        self.setCentralWidget(root)

        self.navigate_to("dashboard")

    def _build_top_bar(self, parent: QWidget) -> QFrame:
        bar = QFrame(parent)
        bar.setObjectName("TopBar")
        bar.setFixedHeight(54)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(8)

        prefix = QLabel("Sortsmith", bar)
        prefix.setObjectName("TopBarSection")
        sep = QLabel("/", bar)
        sep.setObjectName("TopBarSection")
        self.breadcrumb_label = QLabel("Dashboard", bar)
        self.breadcrumb_label.setObjectName("TopBarBreadcrumb")

        layout.addWidget(prefix)
        layout.addWidget(sep)
        layout.addWidget(self.breadcrumb_label)
        layout.addStretch(1)

        self.ai_badge = StatusBadge("AI Offline · Phase 5", variant="neutral", parent=bar)
        layout.addWidget(self.ai_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        return bar

    def _build_notice_bar(self, parent: QWidget) -> QFrame:
        self.notice_bar = QFrame(parent)
        self.notice_bar.setObjectName("NoticeBar")
        self.notice_bar.setVisible(False)

        layout = QHBoxLayout(self.notice_bar)
        layout.setContentsMargins(24, 8, 16, 8)
        layout.setSpacing(12)

        self.notice_label = QLabel("", self.notice_bar)
        self.notice_label.setObjectName("NoticeBarText")
        self.notice_label.setWordWrap(True)
        layout.addWidget(self.notice_label, 1)

        close_btn = QPushButton("Dismiss", self.notice_bar)
        close_btn.setObjectName("NoticeCloseButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.notice_bar.hide)
        layout.addWidget(close_btn)
        return self.notice_bar

    def _register_pages(self) -> None:
        dashboard = DashboardPage(self.page_stack)
        dashboard.navigate_requested.connect(self.navigate_to)
        dashboard.select_folder_requested.connect(self._on_dashboard_select_folder)

        explorer = FileExplorerPage(self.page_stack)
        explorer.notice_requested.connect(self.show_notice)

        organizer = AIOrganizerPage(self.page_stack)
        organizer.generate_plan_requested.connect(self._on_placeholder_generate_plan)

        history = ActivityHistoryPage(self.page_stack)

        self.pages = {
            "dashboard": dashboard,
            "explorer": explorer,
            "organizer": organizer,
            "history": history,
        }
        for page in self.pages.values():
            self.page_stack.addWidget(page)

    def navigate_to(self, key: str) -> None:
        """Switch the active page without recreating the window."""
        page = self.pages.get(key)
        if page is None:
            return
        self.page_stack.setCurrentWidget(page)
        self.sidebar.set_active(key)
        self.breadcrumb_label.setText(_PAGE_TITLES.get(key, key.title()))

    def show_notice(self, message: str) -> None:
        """Display a non-blocking informational banner below the top bar."""
        self.notice_label.setText(message)
        self.notice_bar.setVisible(True)

    def _on_dashboard_select_folder(self) -> None:
        self.navigate_to("explorer")
        explorer = self.pages["explorer"]
        if isinstance(explorer, FileExplorerPage):
            explorer.choose_folder()

    def _on_placeholder_generate_plan(self, instruction: str) -> None:
        if not instruction:
            self.show_notice(
                "Enter an organization instruction or pick an example prompt. "
                "Local AI planning will be activated in Phases 5–6."
            )
            return
        self.show_notice(
            "AI organization planning is not active yet — Ollama and agent integration "
            "will be implemented in Phases 5–6."
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        explorer = self.pages.get("explorer")
        if isinstance(explorer, FileExplorerPage):
            explorer.shutdown_worker()
        super().closeEvent(event)
