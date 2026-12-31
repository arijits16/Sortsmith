"""Background QObject worker for executing approved organization plans."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal, Slot

from app.models.organization_plan import OrganizationPlan
from app.services.operation_executor import OperationExecutor


class ExecutionWorker(QObject):
    """Runs `OperationExecutor.execute_plan` safely off the UI thread."""

    progress = Signal(int, int, str, int, int)
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()

    def __init__(
        self,
        plan: OrganizationPlan,
        executor: OperationExecutor,
        *,
        approved: bool,
        expected_sizes: dict[str, int] | None = None,
    ) -> None:
        super().__init__()
        self._plan = plan
        self._executor = executor
        self._approved = approved
        self._expected_sizes = expected_sizes
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        """Stop cleanly before starting the next operation."""
        self._cancel_event.set()

    @Slot()
    def run(self) -> None:
        try:
            result = self._executor.execute_plan(
                self._plan,
                approved=self._approved,
                expected_sizes=self._expected_sizes,
                progress_callback=lambda d, t, name, comp, fail: self.progress.emit(
                    d, t, name, comp, fail
                ),
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)
        finally:
            self.done.emit()

