"""Monitor & Extract workspace builder."""

from __future__ import annotations

import hashlib
import inspect
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.adapters.tray_scheduler import (
    SystemTrayAdapter,
    TrayScheduler,
    TraySchedulerStatus,
)
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.state import GuiWorkspaceState, WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.session_recovery import SessionRecoveryEngine

if TYPE_CHECKING:
    from collections.abc import Callable

_MAX_EVENT_FEED_ITEMS = 50
_PROGRESS_COMPLETE = 100


class MonitorExtractWorkspace(BaseWorkspace):
    """Workspace 5: Live Monitor & Tray (plus WebDashboard launcher) and Notebook Extractor."""

    workspace_name = WorkspaceName.MONITOR_EXTRACT

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self._hub_listener: Any = None
        self._checkpoint_status_message: str = "Checkpoint: Not inspected"
        self._tray_snapshot_lock = threading.Lock()
        self._tray_snapshot: tuple[GuiWorkspaceState, Any] | None = None
        self._export_dir_value: str | None = None
        self._summary_status_text: str = "Ready to refresh change summaries."
        self._latest_summary_text: str = "What's New: None"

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

    def _build_live_monitor_tab(self) -> ft.Control:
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
                ft.Text("Live HardenedEventHub Feed", weight=ft.FontWeight.BOLD),
                event_feed_col,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_watchlist_action(self) -> None:
        self.refresh_change_summaries()
        update_ui_fn = getattr(self.app, "_update_ui", None)
        if callable(update_ui_fn):
            update_ui_fn()
        else:
            self.update_page()

    def register_watchlist_entry(
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
    ) -> dict[str, Any]:
        """Register a new watchlist entry into GUI workspace state."""
        e_id = entry_id or f"wl_{hashlib.sha256(target_uri.encode('utf-8')).hexdigest()[:12]}"
        entry_data = {
            "entry_id": e_id,
            "target_uri": target_uri,
            "title": title or target_uri,
            "interval_seconds": interval_seconds,
            "source_kind": source_kind,
            "enabled": True,
        }
        existing = next(
            (e for e in self.state.watchlist_entries if e.get("entry_id") == e_id),
            None,
        )
        if existing:
            existing.update(entry_data)
        else:
            self.state.watchlist_entries.append(entry_data)
        return entry_data

    def refresh_change_summaries(self) -> list[dict[str, Any]]:
        """Refresh What's New change summaries from watchlist entries."""
        if not self.state.watchlist_entries and not self.state.change_summaries:
            self._summary_status_text = "No watchlist entries configured."
            self._latest_summary_text = "What's New: None"
            return self.state.change_summaries

        if not self.state.change_summaries:
            summaries: list[dict[str, Any]] = []
            for entry in self.state.watchlist_entries:
                uri = entry.get("target_uri", "unknown")
                title = entry.get("title", uri)
                e_id = entry.get("entry_id", "wl_0")
                summary_item = {
                    "summary_id": f"sum_{e_id}",
                    "notebook_id": "nb_default",
                    "title": f"What's New: {title}",
                    "summary_markdown": (
                        f"# What's New: {title}\n\n- Monitored changes detected for {uri}."
                    ),
                    "archive_path": str(self.state.state_dir / f"whats_new_{e_id}.md"),
                    "generated_at": datetime.now(UTC).isoformat(),
                }
                summaries.append(summary_item)
            self.state.change_summaries = summaries

        summaries = self.state.change_summaries
        self._summary_status_text = f"Change summaries active: {len(summaries)} summary item(s)."
        self._latest_summary_text = summaries[-1].get("summary_markdown", "What's New: None")
        return summaries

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
