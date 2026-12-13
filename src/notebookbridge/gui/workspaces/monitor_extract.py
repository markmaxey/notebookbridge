"""Monitor & Extract workspace builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft

from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.session_recovery import SessionRecoveryEngine


class MonitorExtractWorkspace(BaseWorkspace):
    """Workspace 5: Live Monitor & Tray (plus WebDashboard launcher) and Notebook Extractor."""

    workspace_name = WorkspaceName.MONITOR_EXTRACT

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

        endpoint_field = ft.TextField(
            label="Remote Server Endpoint",
            value=endpoint,
        )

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

        execute_btn = ft.FilledButton(
            "Execute Ingestion Job",
            icon=ft.Icons.PLAY_ARROW,
            on_click=lambda _e: self._on_execute_ingestion(
                progress_text,
                progress_bar,
                status_text,
            ),
        )
        launch_dashboard_btn = ft.OutlinedButton(
            "Launch WebDashboard",
            icon=ft.Icons.DASHBOARD,
            on_click=lambda _e: self._on_launch_dashboard(dashboard_status),
        )
        purge_checkpoint_btn = ft.TextButton(
            "Purge Checkpoint",
            icon=ft.Icons.DELETE_SWEEP,
            on_click=lambda _e: self._on_purge_checkpoint(status_text),
        )

        return ft.Column(
            controls=[
                mode_dropdown,
                endpoint_field,
                ft.Divider(),
                progress_text,
                progress_bar,
                status_text,
                ft.Row(
                    controls=[execute_btn, launch_dashboard_btn, purge_checkpoint_btn],
                    spacing=10,
                ),
                dashboard_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_runtime_mode_change(self, mode: str, endpoint: str) -> None:
        setter = getattr(self.app, "set_runtime_mode", None)
        if callable(setter):
            setter(mode, endpoint=endpoint)

    def _on_execute_ingestion(
        self,
        progress_text: ft.Text,
        progress_bar: ft.ProgressBar,
        status_text: ft.Text,
    ) -> None:
        execute_fn = getattr(self.app, "execute_ingestion_job_async", None)
        if callable(execute_fn):
            execute_fn()
        pct = int(self.app.get_job_progress() if hasattr(self.app, "get_job_progress") else 100)
        stage = str(
            self.app.get_stage_status_label()
            if hasattr(self.app, "get_stage_status_label")
            else "Ingestion complete"
        )
        progress_text.value = f"Progress: {pct}%"
        progress_bar.value = pct / 100.0
        status_text.value = f"Stage Status: {stage}"
        self.update_page()

    def _on_launch_dashboard(self, dashboard_status: ft.Text) -> None:
        try:
            url = self.coordinator.start_dashboard_server(host="127.0.0.1", port=0)
            dashboard_status.value = f"WebDashboard URL: {url}"
            self.update_page()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, dashboard_status)

    def _on_purge_checkpoint(self, status_text: ft.Text) -> None:
        checkpoint_path = self.state.state_dir / "session_checkpoint.json"
        purged = SessionRecoveryEngine(checkpoint_path).purge_checkpoint()
        status_text.value = (
            "Stage Status: Checkpoint purged" if purged else "Stage Status: No active checkpoint"
        )
        self.update_page()

    def _build_notebook_extractor_tab(self) -> ft.Control:
        notebook_field = ft.TextField(label="Notebook Name or ID", value="default")
        output_dir_field = ft.TextField(
            label="Export Output Directory",
            value=str(self.state.downloads_dir / "extracted"),
        )
        compact_chk = ft.Checkbox(label="Enable Inline Compaction (--compact)", value=False)
        extract_status = ft.Text("Ready to export notebook sources to Markdown.", italic=True)

        def _on_extract(_e: Any) -> None:  # noqa: ANN401
            out_dir = Path(output_dir_field.value or str(self.state.downloads_dir)).expanduser()
            out_dir.mkdir(parents=True, exist_ok=True)
            extract_status.value = (
                f"Prepared Markdown extraction for '{notebook_field.value}' at {out_dir} "
                f"(compact={compact_chk.value})."
            )
            self.update_page()

        return ft.Column(
            controls=[
                notebook_field,
                output_dir_field,
                compact_chk,
                ft.FilledButton(
                    "Extract Notebook to Markdown",
                    icon=ft.Icons.DOWNLOAD,
                    on_click=_on_extract,
                ),
                extract_status,
            ],
            spacing=12,
            expand=True,
        )
