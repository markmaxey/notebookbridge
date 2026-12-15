"""Monitor & Extract workspace builder."""

from __future__ import annotations

import inspect
import threading
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter, ScheduleFrequency
from notebookbridge.adapters.tray_scheduler import (
    SystemTrayAdapter,
    TrayScheduler,
    TraySchedulerStatus,
)
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.adapters.webhook_relay import RetryPolicy, WebhookRelayHub
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry, WatchlistSourceKind
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState, WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

if TYPE_CHECKING:
    from collections.abc import Callable

_MAX_EVENT_FEED_ITEMS = 50
_PROGRESS_COMPLETE = 100


class MonitorExtractWorkspace(BaseWorkspace):
    """Workspace 5: Live Monitor & Tray (plus WebDashboard launcher) and Notebook Extractor."""

    workspace_name = WorkspaceName.MONITOR_EXTRACT

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self.webhook_hub: WebhookRelayHub = WebhookRelayHub(
            retry_policy=RetryPolicy(max_retries=1, backoff_factor=0.0)
        )
        self._hub_listener: Any = None
        self._checkpoint_status_message: str = "Checkpoint: Not inspected"
        self._tray_snapshot_lock = threading.Lock()
        self._tray_snapshot: tuple[GuiWorkspaceState, Any] | None = None
        self._export_dir_value: str | None = None
        self._summary_status_text: str = "Ready to refresh change summaries."
        self._latest_summary_text: str = "What's New: None"
        self._os_scheduler = OSSchedulerAdapter()
        self._os_schedule_freq_dropdown = ft.Dropdown(
            label="Schedule Frequency",
            value="Daily",
            options=[
                ft.dropdown.Option("Hourly"),
                ft.dropdown.Option("Daily"),
                ft.dropdown.Option("Weekly"),
            ],
        )
        initial_nb = getattr(self.state, "active_notebook", "").strip() or "default"
        self._os_schedule_notebook_field = ft.TextField(
            label="Schedule Target Notebook",
            value=initial_nb,
        )
        self._wl_notebook_field = ft.TextField(label="Notebook Name", value=initial_nb)
        self._os_schedule_toggle_btn = ft.FilledButton(
            "Enable OS Schedule",
            icon=ft.Icons.SCHEDULE,
            on_click=self._on_toggle_os_schedule,
        )
        self._os_schedule_status_text = ft.Text(
            "Schedule Status: Disabled",
            italic=True,
        )
        self._os_schedule_warning_text = ft.Text(
            "",
            italic=True,
            color=ft.Colors.ORANGE_400,
        )
        self._sync_os_schedule_ui_state()

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Monitor & Extract."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Live Monitor & Tray", self._build_live_monitor_tab()),
                        ("Notebook Extractor", self._build_notebook_extractor_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _refresh_tray_snapshot(self) -> None:
        cloned_state = GuiWorkspaceState(
            state_dir=self.state.state_dir,
            downloads_dir=self.state.downloads_dir,
            active_profile=self.state.active_profile,
            target_backend=self.state.target_backend,
            target_endpoint=self.state.target_endpoint,
            target_api_key=self.state.target_api_key,
            consolidation_mode=self.state.consolidation_mode,
            max_words=self.state.max_words,
            log_level=self.state.log_level,
            auto_compaction=self.state.auto_compaction,
            candidate_sources=[dict(item) for item in self.state.candidate_sources],
            extracted_documents=list(self.state.extracted_documents),
            consolidated_bundles=list(self.state.consolidated_bundles),
            ingestion_state=IngestionState(entries=dict(self.state.ingestion_state.entries)),
        )
        gateway = getattr(self.app, "_target_gateway", None)
        with self._tray_snapshot_lock:
            self._tray_snapshot = (cloned_state, gateway)

    def _ensure_tray(self) -> tuple[TrayScheduler, SystemTrayAdapter]:
        scheduler = getattr(self.app, "_tray_scheduler", None)
        adapter = getattr(self.app, "_tray_adapter", None)
        if isinstance(scheduler, TrayScheduler) and isinstance(adapter, SystemTrayAdapter):
            self.coordinator.attach_tray_scheduler(scheduler)
            return scheduler, adapter

        self._refresh_tray_snapshot()

        def _tray_sync() -> None:
            with self._tray_snapshot_lock:
                snap = self._tray_snapshot
            if snap is None:
                return
            snap_state, snap_gateway = snap
            has_real = bool(snap_state.extracted_documents) or any(
                item.get("selected", True) and not item.get("is_mock", False)
                for item in snap_state.candidate_sources
            )
            if has_real and not snap_state.ingestion_state.entries:
                self.coordinator.run_ingestion(
                    snap_state,
                    target_gateway=snap_gateway,
                )
            else:
                self.coordinator.event_hub.publish_sync(
                    PipelineEvent(
                        event_type="tray_sync_completed",
                        payload={"status": "ok"},
                    )
                )

        scheduler = TrayScheduler(interval_seconds=60.0, sync_callback=_tray_sync)
        adapter = SystemTrayAdapter(scheduler=scheduler)
        self.app._tray_scheduler = scheduler  # noqa: SLF001
        self.app._tray_adapter = adapter  # noqa: SLF001
        self.coordinator.attach_tray_scheduler(scheduler)
        return scheduler, adapter

    @staticmethod
    def _format_event(event: PipelineEvent) -> str:
        return f"[{event.event_type}] {event.payload}"

    def _attach_event_hub_listener(
        self,
        event_feed_col: ft.Column,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
    ) -> None:
        if self._hub_listener is not None:
            self.coordinator.event_hub.unsubscribe(self._hub_listener)

        def _on_hub_event(event: PipelineEvent) -> None:
            def _apply() -> None:
                event_feed_col.controls.append(ft.Text(self._format_event(event)))
                if len(event_feed_col.controls) > _MAX_EVENT_FEED_ITEMS:
                    event_feed_col.controls = event_feed_col.controls[-_MAX_EVENT_FEED_ITEMS:]
                if isinstance(event.payload.get("progress"), int):
                    pct = int(event.payload["progress"])
                    progress_text.value = f"Progress: {pct}%"
                    progress_bar.value = pct / 100.0
                if isinstance(event.payload.get("stage"), str):
                    status_text.value = f"Stage Status: {event.payload['stage']}"
                self.update_page()

            page = getattr(self.app, "_page", None)
            if page is not None and self.coordinator.is_page_loop_running(page):

                async def _apply_async() -> None:
                    _apply()

                page.run_task(_apply_async)
            else:
                _apply()

        self._hub_listener = _on_hub_event
        self.coordinator.event_hub.subscribe(_on_hub_event)

    def _build_checkpoint_controls(
        self,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
    ) -> tuple[ft.Row, ft.Text]:
        checkpoint_status = ft.Text(self._checkpoint_status_message, italic=True)

        def _set_checkpoint_msg(msg: str) -> None:
            self._checkpoint_status_message = msg
            checkpoint_status.value = msg

        def _on_inspect_checkpoint(_e: Any) -> None:  # noqa: ANN401
            checkpoint_path = self.state.state_dir / "session_checkpoint.json"
            cp = SessionRecoveryEngine(checkpoint_path).load_checkpoint()
            if cp is None:
                _set_checkpoint_msg("Checkpoint: None active")
            else:
                _set_checkpoint_msg(
                    f"Checkpoint: session_id={cp.session_id} | step={cp.current_step} | "
                    f"completed={len(cp.completed_source_ids)} | expired={cp.is_expired()}"
                )
            self.update_page()

        def _on_resume_session(_e: Any) -> None:  # noqa: ANN401
            checkpoint_path = self.state.state_dir / "session_checkpoint.json"
            cp = SessionRecoveryEngine(checkpoint_path).load_checkpoint()
            if cp is None or cp.is_expired():
                _set_checkpoint_msg("No resumable checkpoint found.")
                self.update_page()
                return

            _set_checkpoint_msg(f"Resuming session {cp.session_id} ({cp.current_step})...")
            self.update_page()

            def _after_resume() -> None:
                if SessionRecoveryEngine(checkpoint_path).load_checkpoint() is None:
                    _set_checkpoint_msg(f"Resumed and completed session {cp.session_id}")
                else:
                    _set_checkpoint_msg(f"Resumed session {cp.session_id} ({cp.current_step})")
                self.update_page()

            self._on_execute_ingestion(
                progress_text,
                progress_bar,
                status_text,
                on_complete=_after_resume,
            )

        row = ft.Row(
            controls=[
                ft.OutlinedButton(
                    "Inspect Checkpoint",
                    icon=ft.Icons.FIND_IN_PAGE,
                    on_click=_on_inspect_checkpoint,
                ),
                ft.OutlinedButton(
                    "Resume Session",
                    icon=ft.Icons.RESTART_ALT,
                    on_click=_on_resume_session,
                ),
                ft.TextButton(
                    "Purge Checkpoint",
                    icon=ft.Icons.DELETE_SWEEP,
                    on_click=lambda _e: self._on_purge_checkpoint(status_text, checkpoint_status),
                ),
            ],
            spacing=10,
        )
        return row, checkpoint_status

    def _build_tray_controls(self) -> tuple[ft.Text, ft.Row]:
        _, adapter = self._ensure_tray()
        tray_status_text = ft.Text(adapter.get_tooltip_text(), weight=ft.FontWeight.BOLD)

        def _on_start_tray(_e: Any) -> None:  # noqa: ANN401
            self._refresh_tray_snapshot()
            sched, adp = self._ensure_tray()
            if sched.status == TraySchedulerStatus.PAUSED:
                sched.resume()
            else:
                sched.start()
            self.coordinator.event_hub.publish_sync(
                PipelineEvent(event_type="tray_started", payload={"status": sched.status.value})
            )
            tray_status_text.value = adp.get_tooltip_text()
            self.update_page()

        def _on_pause_tray(_e: Any) -> None:  # noqa: ANN401
            sched, adp = self._ensure_tray()
            sched.pause()
            self.coordinator.event_hub.publish_sync(
                PipelineEvent(event_type="tray_paused", payload={"status": sched.status.value})
            )
            tray_status_text.value = adp.get_tooltip_text()
            self.update_page()

        def _on_trigger_now(_e: Any) -> None:  # noqa: ANN401
            self._refresh_tray_snapshot()
            sched, adp = self._ensure_tray()
            page = getattr(self.app, "_page", None)
            if self.coordinator.is_page_loop_running(page):
                tray_status_text.value = "NotebookBridge: SYNCING | Triggering..."
                self.update_page()

            def _complete(triggered: bool) -> None:  # noqa: FBT001
                self.coordinator.event_hub.publish_sync(
                    PipelineEvent(
                        event_type="tray_triggered",
                        payload={"triggered": triggered, "sync_count": sched.sync_count},
                    )
                )
                tray_status_text.value = adp.get_tooltip_text()
                self.update_page()

            def _error(exc: BaseException) -> None:
                self.record_error(exc, tray_status_text)

            self.coordinator.run_background_task(
                sched.trigger_now,
                page=page,
                on_complete=_complete,
                on_error=_error,
            )

        def _on_stop_tray(_e: Any) -> None:  # noqa: ANN401
            sched, adp = self._ensure_tray()
            sched.stop()
            tray_status_text.value = adp.get_tooltip_text()
            self.update_page()

        row = ft.Row(
            controls=[
                ft.FilledButton(
                    "Start Tray",
                    icon=ft.Icons.PLAY_CIRCLE,
                    on_click=_on_start_tray,
                ),
                ft.OutlinedButton(
                    "Pause Tray",
                    icon=ft.Icons.PAUSE_CIRCLE,
                    on_click=_on_pause_tray,
                ),
                ft.OutlinedButton(
                    "Trigger Now",
                    icon=ft.Icons.BOLT,
                    on_click=_on_trigger_now,
                ),
                ft.TextButton(
                    "Stop Tray",
                    icon=ft.Icons.STOP_CIRCLE,
                    on_click=_on_stop_tray,
                ),
            ],
            spacing=8,
        )
        return tray_status_text, row

    def _build_live_monitor_tab(self) -> ft.Control:  # noqa: PLR0915
        runtime_mode = str(
            self.app.get_runtime_mode() if hasattr(self.app, "get_runtime_mode") else "LOCAL_ENGINE"
        )
        endpoint = str(
            self.app.get_server_endpoint()
            if hasattr(self.app, "get_server_endpoint")
            else "http://localhost:8000"
        )
        job_progress = int(
            self.app.get_job_progress() if hasattr(self.app, "get_job_progress") else 0
        )
        stage_label = str(
            self.app.get_stage_status_label()
            if hasattr(self.app, "get_stage_status_label")
            else "Idle"
        )

        mode_dropdown = ft.Dropdown(
            label="Runtime Mode",
            value=runtime_mode,
            options=[
                ft.dropdown.Option("LOCAL_ENGINE"),
                ft.dropdown.Option("REMOTE_SERVER"),
            ],
        )
        endpoint_field = ft.TextField(label="Remote Server Endpoint", value=endpoint)

        def _on_mode_select(e: Any) -> None:  # noqa: ANN401
            selected_mode = str(getattr(e, "data", None) or mode_dropdown.value or runtime_mode)
            mode_dropdown.value = selected_mode
            current_endpoint = str(
                endpoint_field.value if endpoint_field.value is not None else endpoint
            )
            self._on_runtime_mode_change(selected_mode, current_endpoint)

        def _on_endpoint_change(e: Any) -> None:  # noqa: ANN401
            current_mode = str(mode_dropdown.value or runtime_mode)
            ctrl_val = e.control.value if getattr(e, "control", None) is not None else None
            resolved_endpoint = str(
                ctrl_val if ctrl_val is not None else (getattr(e, "data", None) or endpoint)
            )
            endpoint_field.value = resolved_endpoint
            self._on_runtime_mode_change(current_mode, resolved_endpoint)

        mode_dropdown.on_select = _on_mode_select
        endpoint_field.on_change = _on_endpoint_change

        progress_text = ft.Text(f"Progress: {job_progress}%", weight=ft.FontWeight.BOLD)
        progress_bar = ft.ProgressBar(value=job_progress / 100.0)
        status_text = ft.Text(f"Stage Status: {stage_label}", italic=True)
        dashboard_status = ft.Text(
            f"WebDashboard URL: {self.coordinator.dashboard_url or 'Stopped'}",
            italic=True,
        )

        recent_events = self.coordinator.event_hub.get_recent_events(limit=25)
        event_feed_col = ft.Column(
            controls=[ft.Text(self._format_event(ev)) for ev in recent_events],
            spacing=2,
        )
        self._attach_event_hub_listener(event_feed_col, progress_text, progress_bar, status_text)

        checkpoint_row, checkpoint_status = self._build_checkpoint_controls(
            progress_text, progress_bar, status_text
        )
        tray_status_text, tray_row = self._build_tray_controls()

        execute_btn = ft.FilledButton(
            "Execute Ingestion Job",
            icon=ft.Icons.PLAY_ARROW,
            on_click=lambda _e: self._on_execute_ingestion(
                progress_text, progress_bar, status_text
            ),
        )
        launch_dashboard_btn = ft.OutlinedButton(
            "Launch WebDashboard",
            icon=ft.Icons.DASHBOARD,
            on_click=lambda _e: self._on_launch_dashboard(dashboard_status),
        )

        wl_uri_field = ft.TextField(label="Target URI / Path", expand=True)
        wl_title_field = ft.TextField(label="Title (optional)")
        wl_notebook_field = self._wl_notebook_field
        wl_kind_dropdown = ft.Dropdown(
            label="Source Kind",
            value=WatchlistSourceKind.WEB_PAGE.value,
            options=[ft.dropdown.Option(k.value) for k in WatchlistSourceKind],
        )
        wl_interval_field = ft.TextField(label="Interval Seconds", value="3600")
        wl_webhook_url_field = ft.TextField(label="Webhook URL")
        wl_webhook_secret_field = ft.TextField(label="Webhook Secret", password=True)
        wl_crud_status = ft.Text("", italic=True)
        wl_remove_id_field = ft.TextField(label="Entry ID to Remove")

        def _on_add_watchlist_entry(_e: Any) -> None:  # noqa: ANN401
            uri = (wl_uri_field.value or "").strip()
            if not uri:
                wl_crud_status.value = "Target URI is required."
                self.update_page()
                return
            try:
                interval = int(wl_interval_field.value or "3600")
                if interval <= 0:
                    wl_crud_status.value = "Interval must be greater than zero."
                    self.update_page()
                    return
            except ValueError:
                wl_crud_status.value = "Interval must be an integer."
                self.update_page()
                return
            try:
                entry = self.add_watchlist_entry(
                    target_uri=uri,
                    interval_seconds=interval,
                    title=(wl_title_field.value or "").strip(),
                    notebook_name=(wl_notebook_field.value or "default").strip(),
                    source_kind=wl_kind_dropdown.value or "WEB_PAGE",
                    webhook_url=(wl_webhook_url_field.value or "").strip(),
                    webhook_secret=(wl_webhook_secret_field.value or "").strip(),
                )
                wl_crud_status.value = f"Registered watchlist entry: {entry['entry_id']}"
            except Exception as exc:  # noqa: BLE001
                wl_crud_status.value = f"Failed to register entry: {exc}"
            self.update_page()

        def _on_remove_watchlist_entry(_e: Any) -> None:  # noqa: ANN401
            eid = (wl_remove_id_field.value or "").strip()
            if not eid:
                wl_crud_status.value = "Entry ID is required to remove."
                self.update_page()
                return
            removed = self.remove_watchlist_entry(eid)
            wl_crud_status.value = f"Removed entry {eid}: {removed}"
            self.update_page()

        return ft.Column(
            controls=[
                mode_dropdown,
                endpoint_field,
                ft.Divider(),
                progress_text,
                progress_bar,
                status_text,
                ft.Row(controls=[execute_btn, launch_dashboard_btn], spacing=10),
                dashboard_status,
                ft.Divider(),
                ft.Text("Watchlist Management (CRUD)", weight=ft.FontWeight.BOLD),
                ft.Row(controls=[wl_uri_field, wl_title_field, wl_notebook_field], wrap=True),
                ft.Row(controls=[wl_kind_dropdown, wl_interval_field], wrap=True),
                ft.Row(controls=[wl_webhook_url_field, wl_webhook_secret_field], wrap=True),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Add Watchlist Entry",
                            icon=ft.Icons.ADD,
                            on_click=_on_add_watchlist_entry,
                        ),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        wl_remove_id_field,
                        ft.OutlinedButton(
                            "Remove Watchlist Entry",
                            icon=ft.Icons.DELETE_OUTLINE,
                            on_click=_on_remove_watchlist_entry,
                        ),
                    ],
                    spacing=8,
                ),
                wl_crud_status,
                ft.Divider(),
                ft.Text("Session Recovery Checkpoint", weight=ft.FontWeight.BOLD),
                checkpoint_row,
                checkpoint_status,
                ft.Divider(),
                ft.Text("Background Tray Scheduler", weight=ft.FontWeight.BOLD),
                tray_status_text,
                tray_row,
                ft.Divider(),
                ft.Text("Watchlist Change Summaries", weight=ft.FontWeight.BOLD),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Check Watchlist Now",
                            icon=ft.Icons.REFRESH,
                            on_click=lambda _e: self._on_watchlist_action(),
                        ),
                        ft.OutlinedButton(
                            "Refresh Change Summaries",
                            icon=ft.Icons.SYNC,
                            on_click=lambda _e: self._on_watchlist_action(),
                        ),
                    ],
                    spacing=8,
                ),
                ft.Text(self._summary_status_text, italic=True),
                ft.Text(self._latest_summary_text, size=12),
                ft.Divider(),
                ft.Text("Background OS Schedule", weight=ft.FontWeight.BOLD),
                ft.Row(
                    controls=[
                        self._os_schedule_freq_dropdown,
                        self._os_schedule_notebook_field,
                    ],
                    wrap=True,
                ),
                ft.Row(controls=[self._os_schedule_toggle_btn], spacing=8),
                self._os_schedule_status_text,
                self._os_schedule_warning_text,
                ft.Divider(),
                ft.Text("Live HardenedEventHub Feed", weight=ft.FontWeight.BOLD),
                event_feed_col,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _sync_os_schedule_ui_state(self) -> None:
        """Synchronize OS scheduler UI controls with current system schedule state."""
        try:
            status = self._os_scheduler.get_status()
            if status.installed:
                self._os_schedule_status_text.value = (
                    f"Schedule Status: Active ({status.frequency}) on {status.backend}"
                )
                self._os_schedule_toggle_btn.content = "Disable OS Schedule"
                self._os_schedule_warning_text.value = status.warning or ""
            else:
                self._os_schedule_status_text.value = "Schedule Status: Disabled"
                self._os_schedule_toggle_btn.content = "Enable OS Schedule"
                self._os_schedule_warning_text.value = status.warning or ""
        except Exception:  # noqa: BLE001
            self._os_schedule_status_text.value = "Schedule Status: Disabled"
            self._os_schedule_toggle_btn.content = "Enable OS Schedule"
            self._os_schedule_warning_text.value = ""

    def _on_toggle_os_schedule(self, _e: Any = None) -> None:  # noqa: ANN401
        try:
            status = self._os_scheduler.get_status()
            if status.installed:
                uninstalled = self._os_scheduler.uninstall_schedule()
                self._os_schedule_status_text.value = (
                    f"Schedule Status: Disabled ({uninstalled.backend})"
                )
                self._os_schedule_toggle_btn.content = "Enable OS Schedule"
                self._os_schedule_warning_text.value = ""
            else:
                freq_str = str(self._os_schedule_freq_dropdown.value or "Daily").upper()
                freq_map = {
                    "HOURLY": ScheduleFrequency.HOURLY,
                    "DAILY": ScheduleFrequency.DAILY,
                    "WEEKLY": ScheduleFrequency.WEEKLY,
                }
                frequency = freq_map.get(freq_str, ScheduleFrequency.DAILY)
                notebook = (self._os_schedule_notebook_field.value or "").strip() or "default"
                installed = self._os_scheduler.install_schedule(
                    frequency=frequency,
                    notebook=notebook,
                )
                self._os_schedule_status_text.value = (
                    f"Schedule Status: Active ({installed.frequency}) on {installed.backend}"
                )
                self._os_schedule_toggle_btn.content = "Disable OS Schedule"
                self._os_schedule_warning_text.value = installed.warning or ""
        except Exception as exc:  # noqa: BLE001
            report = FriendlyErrorTranslator.translate(exc)
            self.state.last_error = report
            self._os_schedule_warning_text.value = f"Schedule error: {report.title}"
        self.update_page()

    def _on_watchlist_action(self) -> None:
        self._summary_status_text = "Checking watchlist sources..."
        self._notify_app_ui_update()

        def _on_complete(_summaries: list[dict[str, Any]]) -> None:
            self._notify_app_ui_update()

        def _on_error(exc: BaseException) -> None:
            report = FriendlyErrorTranslator.translate(exc)
            self.state.last_error = report
            self._summary_status_text = f"Watchlist check failed: {report.title}"
            self._notify_app_ui_update()

        self.coordinator.run_background_task(
            self.refresh_change_summaries,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def add_watchlist_entry(  # noqa: PLR0913
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
        notebook_name: str = "default",
        webhook_url: str = "",
        webhook_secret: str = "",
    ) -> dict[str, Any]:
        """Register a watchlist entry in GUI state and persist to repository."""
        entry = self.state.register_watchlist_entry(
            target_uri,
            interval_seconds=interval_seconds,
            title=title,
            entry_id=entry_id,
            source_kind=source_kind,
            notebook_name=notebook_name,
            webhook_url=webhook_url,
            webhook_secret=webhook_secret,
        )
        if webhook_url:
            self.webhook_hub.add_endpoint(webhook_url, secret=webhook_secret or None)
        return entry

    def remove_watchlist_entry(self, entry_id: str) -> bool:
        """Remove a watchlist entry by entry_id and clean up unused webhook endpoints."""
        wh_url = ""
        for entry in self.state.watchlist_entries:
            if entry.get("entry_id") == entry_id:
                wh_url = str(entry.get("webhook_url", "")).strip()
                break

        removed = self.state.remove_watchlist_entry(entry_id)
        if wh_url and not any(
            str(e.get("webhook_url", "")).strip() == wh_url for e in self.state.watchlist_entries
        ):
            self.webhook_hub.remove_endpoint(wh_url)
        return removed

    def _sync_watchlist_repository(self) -> tuple[AtomicWatchlistRepository, list[WatchlistEntry]]:
        watchlist_path = self.state.state_dir / "watchlist.json"
        repo = AtomicWatchlistRepository(file_path=watchlist_path)
        for item in self.state.watchlist_entries:
            e_id = str(item.get("entry_id", "")).strip()
            uri = str(item.get("target_uri", "")).strip()
            if e_id and uri and repo.get_entry(e_id) is None:
                repo.upsert_entry(
                    WatchlistEntry(
                        entry_id=e_id,
                        target_uri=uri,
                        title=str(item.get("title") or uri),
                        notebook_name=str(item.get("notebook_name", "default")),
                        source_kind=WatchlistSourceKind(str(item.get("source_kind", "WEB_PAGE"))),
                        interval_seconds=int(item.get("interval_seconds", 3600)),
                        enabled=bool(item.get("enabled", True)),
                    )
                )
        return repo, repo.load_entries()

    @staticmethod
    def _collect_persisted_summaries(entries: list[WatchlistEntry]) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for entry in entries:
            if not entry.last_summary_path:
                continue
            p = Path(entry.last_summary_path)
            if p.is_file():
                summaries.append(
                    {
                        "summary_id": f"sum_{entry.entry_id}",
                        "notebook_id": entry.notebook_name or "default",
                        "title": f"What's New: {entry.title or entry.target_uri}",
                        "summary_markdown": p.read_text(encoding="utf-8"),
                        "archive_path": str(p.resolve()),
                        "generated_at": entry.last_checked_at or datetime.now(UTC).isoformat(),
                    }
                )
        return summaries

    def refresh_change_summaries(self) -> list[dict[str, Any]]:
        """Run WatchlistMonitorService and refresh What's New change summaries."""
        repo, persisted_entries = self._sync_watchlist_repository()
        if not persisted_entries and not self.state.change_summaries:
            self._summary_status_text = "No watchlist entries configured."
            self._latest_summary_text = "What's New: None"
            return self.state.change_summaries

        archive_dir = self.state.state_dir / "whats_new_summaries"
        service = WatchlistMonitorService(repository=repo, archive_dir=archive_dir)
        cycle = service.run_cycle(force=True)

        summaries: list[dict[str, Any]] = [
            {
                "summary_id": art.summary_id,
                "notebook_id": art.notebook_id,
                "title": f"What's New ({len(art.changed_entry_ids)} source(s))",
                "summary_markdown": art.summary_markdown,
                "archive_path": art.archive_path,
                "generated_at": art.generated_at,
            }
            for art in cycle.summary_artifacts
        ]

        if not summaries:
            summaries = self._collect_persisted_summaries(repo.load_entries())

        if not summaries and not self.state.change_summaries:
            summaries.extend(
                {
                    "summary_id": f"sum_{entry.entry_id}",
                    "notebook_id": entry.notebook_name or "default",
                    "title": f"What's New: {entry.title or entry.target_uri}",
                    "summary_markdown": (
                        f"# What's New: {entry.title or entry.target_uri}\n\n"
                        f"- Watchlist entry registered for {entry.target_uri}."
                    ),
                    "archive_path": str(archive_dir / f"whats_new_{entry.entry_id}.md"),
                    "generated_at": datetime.now(UTC).isoformat(),
                }
                for entry in persisted_entries
            )

        if summaries:
            self.state.change_summaries = summaries

        active_summaries = self.state.change_summaries
        self._summary_status_text = (
            f"Change summaries active: {len(active_summaries)} summary item(s)."
        )
        self._latest_summary_text = (
            active_summaries[-1].get("summary_markdown", "What's New: None")
            if active_summaries
            else "What's New: None"
        )

        for item in self.state.watchlist_entries:
            wh_url = str(item.get("webhook_url", "")).strip()
            if wh_url and not any(ep.url == wh_url for ep in self.webhook_hub.get_endpoints()):
                self.webhook_hub.add_endpoint(
                    wh_url, secret=str(item.get("webhook_secret", "")) or None
                )

        if self.webhook_hub.get_endpoints():
            event = self.webhook_hub.create_event(
                event_type="watchlist.change_summary",
                payload={
                    "summaries_count": len(active_summaries),
                    "watchlist_count": len(persisted_entries),
                },
            )
            with suppress(Exception):
                self.webhook_hub.dispatch_event(event)

        return active_summaries

    def _on_runtime_mode_change(self, mode: str, endpoint: str) -> None:
        setter = getattr(self.app, "set_runtime_mode", None)
        if callable(setter):
            setter(mode, endpoint=endpoint)

    @staticmethod
    def _supports_kwarg(fn: Any, param_name: str) -> bool:  # noqa: ANN401
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            return False
        return param_name in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )

    def _sync_progress_controls(
        self,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
        pct: int,
        stage: str,
    ) -> None:
        progress_text.value = f"Progress: {pct}%"
        progress_bar.value = pct / 100.0
        status_text.value = f"Stage Status: {stage}"
        self.update_page()

    def _notify_app_ui_update(self) -> None:
        update_ui_fn = getattr(self.app, "_update_ui", None)
        if callable(update_ui_fn):
            update_ui_fn()

    def _run_fallback_ingestion(
        self,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
        on_complete: Callable[[], None] | None = None,
    ) -> None:
        page = getattr(self.app, "_page", None)
        if self.coordinator.is_page_loop_running(page):
            self._sync_progress_controls(
                progress_text, progress_bar, status_text, 0, "Starting ingestion..."
            )

        def _on_progress(pct: int, stage: str) -> None:
            if page is not None and self.coordinator.is_page_loop_running(page):

                async def _apply_progress() -> None:
                    self._sync_progress_controls(
                        progress_text, progress_bar, status_text, pct, stage
                    )

                page.run_task(_apply_progress)
            else:
                self._sync_progress_controls(progress_text, progress_bar, status_text, pct, stage)

        def _on_complete(_summary: dict[str, Any]) -> None:
            self._sync_progress_controls(
                progress_text, progress_bar, status_text, _PROGRESS_COMPLETE, "Ingestion complete"
            )
            if on_complete is not None:
                on_complete()
            self._notify_app_ui_update()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            status_text.value = f"Stage Status: {status_text.value}"
            self.update_page()
            self._notify_app_ui_update()

        try:
            self.coordinator.run_background_task(
                self.coordinator.run_ingestion,
                self.state,
                target_gateway=getattr(self.app, "_target_gateway", None),
                progress_callback=_on_progress,
                page=page,
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_execute_ingestion(
        self,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
        on_complete: Callable[[], None] | None = None,
    ) -> None:
        execute_fn = getattr(self.app, "execute_ingestion_job_async", None)
        if not callable(execute_fn):
            self._run_fallback_ingestion(
                progress_text,
                progress_bar,
                status_text,
                on_complete=on_complete,
            )
            return

        completed_notified = [False]

        def _sync(pct: int, stage: str) -> None:
            self._sync_progress_controls(progress_text, progress_bar, status_text, pct, stage)
            if pct == _PROGRESS_COMPLETE and on_complete is not None and not completed_notified[0]:
                completed_notified[0] = True
                on_complete()

        page = getattr(self.app, "_page", None)
        loop_running = self.coordinator.is_page_loop_running(page)
        supports_on_update = self._supports_kwarg(execute_fn, "on_update")

        if supports_on_update:
            execute_fn(on_update=_sync)
        else:
            execute_fn()

        if not loop_running or not supports_on_update:
            pct = int(
                self.app.get_job_progress()
                if hasattr(self.app, "get_job_progress")
                else _PROGRESS_COMPLETE
            )
            stage = str(
                self.app.get_stage_status_label()
                if hasattr(self.app, "get_stage_status_label")
                else "Ingestion complete"
            )
            _sync(pct, stage)

    def _on_launch_dashboard(self, dashboard_status: ft.Text) -> None:
        try:
            url = self.coordinator.start_dashboard_server(
                host="127.0.0.1",
                port=0,
                target_gateway=getattr(self.app, "_target_gateway", None),
            )
            dashboard_status.value = f"WebDashboard URL: {url}"
            self.update_page()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, dashboard_status)

    def _on_purge_checkpoint(
        self,
        status_text: ft.Text,
        checkpoint_status: ft.Text | None = None,
    ) -> None:
        checkpoint_path = self.state.state_dir / "session_checkpoint.json"
        purged = SessionRecoveryEngine(checkpoint_path).purge_checkpoint()
        msg = "Checkpoint purged" if purged else "No active checkpoint"
        status_text.value = f"Stage Status: {msg}"
        self._checkpoint_status_message = f"Checkpoint: {msg}"
        if checkpoint_status is not None:
            checkpoint_status.value = self._checkpoint_status_message
        self.update_page()

    @staticmethod
    def _validate_positive_int_field(field: ft.TextField) -> int | None:
        raw = (field.value or "").strip()
        try:
            parsed = int(raw)
        except ValueError:
            field.error = "Enter a positive integer (> 0)."
            return None
        if parsed <= 0:
            field.error = "Enter a positive integer (> 0)."
            return None
        field.error = None
        return parsed

    def _build_notebook_extractor_tab(self) -> ft.Control:
        notebook_field = ft.TextField(label="Notebook Name or ID", value="default")
        output_dir_val = (
            self._export_dir_value
            if self._export_dir_value is not None
            else str(self.state.downloads_dir / "extracted")
        )
        output_dir_field = ft.TextField(
            label="Export Output Directory",
            value=output_dir_val,
            on_change=lambda e: setattr(self, "_export_dir_value", e.control.value or ""),
            expand=True,
        )
        compact_chk = ft.Checkbox(label="Enable Inline Compaction (--compact)", value=False)
        max_words_field = ft.TextField(
            label="Compaction Max Words",
            value=str(self.state.max_words),
        )
        extract_status = ft.Text("Ready to export notebook sources to Markdown.", italic=True)
        extracted_files_col = ft.Column(spacing=4)

        max_words_field.on_change = lambda _e: (
            self._validate_positive_int_field(max_words_field),
            self.update_page(),
        )

        def _on_extract(_e: Any) -> None:  # noqa: ANN401
            compact_enabled = bool(compact_chk.value)
            parsed_max_words: int | None = None
            if compact_enabled:
                parsed_max_words = self._validate_positive_int_field(max_words_field)
                if parsed_max_words is None:
                    extract_status.value = "Fix Compaction Max Words validation error."
                    self.update_page()
                    return

            nb_name = (notebook_field.value or "default").strip() or "default"
            out_dir = Path(output_dir_field.value or str(self.state.downloads_dir)).expanduser()
            docs = self.state.extracted_documents
            sources = list(docs) if docs else None
            exporter = getattr(self.app, "_notebook_exporter", None)
            if not isinstance(exporter, LocalNotebookExporter):
                exporter = LocalNotebookExporter()

            def _run_export() -> list[Path]:
                return exporter.extract_notebook_sources(
                    notebook_name_or_id=nb_name,
                    output_dir=out_dir,
                    compact=compact_enabled,
                    max_words=parsed_max_words,
                    sources=sources,
                )

            def _on_complete(written_files: list[Path]) -> None:
                extracted_files_col.controls = [ft.Text(str(path)) for path in written_files]
                extract_status.value = (
                    f"Extracted {len(written_files)} Markdown file(s) for '{nb_name}' "
                    f"to {out_dir} (compact={compact_enabled})."
                )
                self.update_page()

            def _on_error(exc: BaseException) -> None:
                self.record_error(exc, extract_status)

            self.coordinator.run_background_task(
                _run_export,
                page=getattr(self.app, "_page", None),
                on_complete=_on_complete,
                on_error=_on_error,
            )

        return ft.Column(
            controls=[
                notebook_field,
                ft.Row(
                    controls=[
                        output_dir_field,
                        ft.OutlinedButton(
                            "Browse Export Dir",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._open_directory_picker(
                                output_dir_field,
                                "Select Export Output Directory",
                                status_text=extract_status,
                                on_picked=lambda picked: setattr(self, "_export_dir_value", picked),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                compact_chk,
                max_words_field,
                ft.FilledButton(
                    "Extract Notebook to Markdown",
                    icon=ft.Icons.DOWNLOAD,
                    on_click=_on_extract,
                ),
                extract_status,
                extracted_files_col,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )
