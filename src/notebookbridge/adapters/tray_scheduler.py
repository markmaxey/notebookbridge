"""System Tray adapter and background scheduler implementation."""

import logging
import math
import threading
from collections.abc import Callable
from enum import StrEnum

logger = logging.getLogger(__name__)


class TraySchedulerStatus(StrEnum):
    """Execution status for the background tray scheduler."""

    STOPPED = "STOPPED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"


class TrayStatusIcon(StrEnum):
    """Status icons for the system tray applet."""

    IDLE = "IDLE"
    SYNCING = "SYNCING"
    PAUSED = "PAUSED"
    ERROR = "ERROR"


class TrayScheduler:
    """Thread-safe background scheduler for periodic document sync operations."""

    def __init__(
        self,
        interval_seconds: float = 60.0,
        sync_callback: Callable[[], None] | None = None,
    ) -> None:
        if (
            isinstance(interval_seconds, bool)
            or not isinstance(interval_seconds, int | float)
            or not math.isfinite(interval_seconds)
            or interval_seconds <= 0
        ):
            msg = "interval_seconds must be a positive number"
            raise ValueError(msg)
        self.interval_seconds = interval_seconds
        self.sync_callback = sync_callback
        self._status = TraySchedulerStatus.STOPPED
        self._sync_count = 0
        self._is_syncing = False
        self._last_error: Exception | None = None
        self._lock = threading.Lock()
        self._exec_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._wake_event = threading.Event()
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

    @property
    def is_syncing(self) -> bool:
        """Return True if a sync operation is currently in progress."""
        with self._lock:
            return self._is_syncing

    @property
    def last_error(self) -> Exception | None:
        """Return the last exception encountered during background sync execution."""
        with self._lock:
            return self._last_error

    def start(self) -> None:
        """Start background scheduler loop in a dedicated daemon thread."""
        with self._lock:
            if self._status != TraySchedulerStatus.STOPPED:
                return
            self._status = TraySchedulerStatus.RUNNING
            stop_event = threading.Event()
            wake_event = threading.Event()
            self._stop_event = stop_event
            self._wake_event = wake_event
            self._pause_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                args=(stop_event, wake_event),
                name="TraySchedulerThread",
                daemon=True,
            )
            self._thread.start()

    def pause(self) -> None:
        """Pause execution of periodic background sync jobs."""
        with self._lock:
            if self._status == TraySchedulerStatus.RUNNING:
                self._status = TraySchedulerStatus.PAUSED
                self._pause_event.set()
                self._wake_event.set()

    def resume(self) -> None:
        """Resume execution of background sync jobs."""
        with self._lock:
            if self._status == TraySchedulerStatus.PAUSED:
                self._status = TraySchedulerStatus.RUNNING
                self._pause_event.clear()
                self._wake_event.set()

    def stop(self) -> None:
        """Stop background scheduler thread cleanly."""
        with self._lock:
            if self._status == TraySchedulerStatus.STOPPED:
                return
            self._status = TraySchedulerStatus.STOPPED
            self._stop_event.set()
            self._pause_event.clear()
            self._wake_event.set()
            thread = self._thread
            self._thread = None

        if thread and thread.is_alive() and threading.current_thread() != thread:
            thread.join(timeout=2.0)

    def trigger_now(self) -> bool:
        """Trigger immediate sync execution outside interval timer using execution lock."""
        callback = self.sync_callback
        if not callback:
            return False
        if not self._exec_lock.acquire(blocking=False):
            logger.info("Sync execution already in progress, skipping trigger_now.")
            return False
        try:
            with self._lock:
                self._is_syncing = True
                self._last_error = None
            callback()
        except Exception as err:  # noqa: BLE001
            with self._lock:
                self._last_error = err
            logger.warning("Error executing background sync callback: %s", err)
            return False
        else:
            with self._lock:
                self._sync_count += 1
            return True
        finally:
            with self._lock:
                self._is_syncing = False
            self._exec_lock.release()

    def _run_loop(
        self,
        stop_event: threading.Event | None = None,
        wake_event: threading.Event | None = None,
    ) -> None:
        """Background thread execution loop."""
        active_stop = stop_event if stop_event is not None else self._stop_event
        active_wake = wake_event if wake_event is not None else self._wake_event
        while not active_stop.is_set():
            callback: Callable[[], None] | None = None
            acquired = False
            with self._lock:
                if active_stop.is_set():
                    break
                active_wake.clear()
                if (
                    not self._pause_event.is_set()
                    and self._status == TraySchedulerStatus.RUNNING
                    and self.sync_callback is not None
                    and self._exec_lock.acquire(blocking=False)
                ):
                    acquired = True
                    callback = self.sync_callback
                    self._is_syncing = True
                    self._last_error = None

            if acquired and callback is not None:
                try:
                    callback()
                except Exception as err:  # noqa: BLE001
                    with self._lock:
                        self._last_error = err
                    logger.warning("Error in background scheduler execution loop: %s", err)
                else:
                    with self._lock:
                        self._sync_count += 1
                finally:
                    with self._lock:
                        self._is_syncing = False
                    self._exec_lock.release()

            if active_stop.is_set():
                break
            active_wake.wait(timeout=self.interval_seconds)


class SystemTrayAdapter:
    """Wrapper adapter for System Tray menu interaction and OS desktop notifications."""

    def __init__(
        self,
        scheduler: TrayScheduler,
        notification_handler: Callable[[str, str], None] | None = None,
    ) -> None:
        self.scheduler = scheduler
        self.notification_handler = notification_handler

    @property
    def current_status_icon(self) -> TrayStatusIcon:
        """Return the current active tray status icon based on scheduler status."""
        if self.scheduler.is_syncing:
            return TrayStatusIcon.SYNCING
        if self.scheduler.last_error is not None:
            return TrayStatusIcon.ERROR
        if self.scheduler.status == TraySchedulerStatus.PAUSED:
            return TrayStatusIcon.PAUSED
        return TrayStatusIcon.IDLE

    def get_tooltip_text(self) -> str:
        """Return formatted tooltip text for the system tray applet."""
        return (
            f"NotebookBridge: {self.current_status_icon} | "
            f"Synced: {self.scheduler.sync_count} items"
        )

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

    def notify_session_expired(self) -> None:
        """Display desktop system tray warning popup prompting user to sign in again."""
        title = "NotebookBridge: Session Expired"
        message = (
            "Google NotebookLM session has expired. "
            "Open NotebookBridge and click 'Sign in to NotebookLM' to reconnect."
        )
        self.notify(title, message)

    def get_menu_actions(self) -> list[str]:
        """Return system tray menu options list."""
        return ["Start/Pause", "Sync Now", "Export Diagnostics", "Exit"]
