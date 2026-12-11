"""System Tray adapter and background scheduler implementation."""

import logging
import threading
import time
from collections.abc import Callable
from enum import StrEnum

logger = logging.getLogger(__name__)


class TraySchedulerStatus(StrEnum):
    """Execution status for the background tray scheduler."""

    STOPPED = "STOPPED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"


class TrayScheduler:
    """Thread-safe background scheduler for periodic document sync operations."""

    def __init__(
        self,
        interval_seconds: float = 60.0,
        sync_callback: Callable[[], None] | None = None,
    ) -> None:
        self.interval_seconds = interval_seconds
        self.sync_callback = sync_callback
        self._status = TraySchedulerStatus.STOPPED
        self._sync_count = 0
        self._lock = threading.Lock()
        self._exec_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def status(self) -> TraySchedulerStatus:
        """Return the current scheduler status."""
        with self._lock:
            return self._status

    @property
    def sync_count(self) -> int:
        """Return total number of executed sync operations."""
        with self._lock:
            return self._sync_count

    def start(self) -> None:
        """Start background scheduler loop in a dedicated daemon thread."""
        with self._lock:
            if self._status != TraySchedulerStatus.STOPPED:
                return
            self._status = TraySchedulerStatus.RUNNING
            self._stop_event.clear()
            self._pause_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop, name="TraySchedulerThread", daemon=True
            )
            self._thread.start()

    def pause(self) -> None:
        """Pause execution of periodic background sync jobs."""
        with self._lock:
            if self._status == TraySchedulerStatus.RUNNING:
                self._status = TraySchedulerStatus.PAUSED
                self._pause_event.set()

    def resume(self) -> None:
        """Resume execution of background sync jobs."""
        with self._lock:
            if self._status == TraySchedulerStatus.PAUSED:
                self._status = TraySchedulerStatus.RUNNING
                self._pause_event.clear()

    def stop(self) -> None:
        """Stop background scheduler thread cleanly."""
        with self._lock:
            if self._status == TraySchedulerStatus.STOPPED:
                return
            self._status = TraySchedulerStatus.STOPPED
            self._stop_event.set()
            self._pause_event.clear()

        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=2.0)

    def trigger_now(self) -> bool:
        """Trigger immediate sync execution outside interval timer using execution lock."""
        if not self.sync_callback:
            return False
        if not self._exec_lock.acquire(blocking=False):
            logger.info("Sync execution already in progress, skipping trigger_now.")
            return False
        try:
            self.sync_callback()
        except Exception as err:  # noqa: BLE001
            logger.warning("Error executing background sync callback: %s", err)
            return False
        else:
            with self._lock:
                self._sync_count += 1
            return True
        finally:
            self._exec_lock.release()

    def _run_loop(self) -> None:
        """Background thread execution loop."""
        while not self._stop_event.is_set():
            if (
                not self._pause_event.is_set()
                and self.status == TraySchedulerStatus.RUNNING
                and self.sync_callback
                and self._exec_lock.acquire(blocking=False)
            ):
                try:
                    self.sync_callback()
                    with self._lock:
                        self._sync_count += 1
                except Exception as err:  # noqa: BLE001
                    logger.warning("Error in background scheduler execution loop: %s", err)
                finally:
                    self._exec_lock.release()
            # Sleep in short increments to allow rapid responsive shutdown
            step = 0.02
            elapsed = 0.0
            while elapsed < self.interval_seconds and not self._stop_event.is_set():
                time.sleep(step)
                elapsed += step


class SystemTrayAdapter:
    """Wrapper adapter for System Tray menu interaction and OS desktop notifications."""

    def __init__(
        self,
        scheduler: TrayScheduler,
        notification_handler: Callable[[str, str], None] | None = None,
    ) -> None:
        self.scheduler = scheduler
        self.notification_handler = notification_handler

    def notify(self, title: str, message: str) -> None:
        """Dispatch desktop notification via handler or logger fallback."""
        if self.notification_handler:
            try:
                self.notification_handler(title, message)
            except Exception as err:  # noqa: BLE001
                logger.warning(
                    "Notification handler raised exception, falling back to logger: %s", err
                )
                logger.info("Notification: %s - %s", title, message)
        else:
            logger.info("Notification: %s - %s", title, message)

    def get_menu_actions(self) -> list[str]:
        """Return system tray menu options list."""
        return ["Start/Pause", "Sync Now", "Export Diagnostics", "Exit"]
