"""State, Settings & Diagnostics workspace builder."""

from __future__ import annotations

from typing import Any

import flet as ft

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.validation import PreflightValidator


class StateDiagnosticsWorkspace(BaseWorkspace):
    """Workspace 6: State Inspector, Settings & Overrides, and Preflight & Diagnostics."""

    workspace_name = WorkspaceName.STATE_SETTINGS_DIAGNOSTICS

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for State, Settings & Diagnostics."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("State Inspector", self._build_state_inspector_tab()),
                        ("Settings & Overrides", self._build_settings_overrides_tab()),
                        ("Preflight & Diagnostics", self._build_preflight_diagnostics_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _build_state_inspector_tab(self) -> ft.Control:
        inspector = SourceInspectorDashboard(state=self.state.ingestion_state)
        stats = inspector.get_stats()
        summary_text = ft.Text(
            f"Total: {stats.total_sources} | Synced: {stats.synced_sources} | "
            f"Pending: {stats.pending_sources}",
            weight=ft.FontWeight.BOLD,
        )
        filter_dropdown = ft.Dropdown(
            label="Sync Status Filter",
            value="ALL",
            options=[
                ft.dropdown.Option("ALL"),
                ft.dropdown.Option("SYNCED"),
                ft.dropdown.Option("PENDING"),
                ft.dropdown.Option("FAILED"),
            ],
        )
        inspector_status = ft.Text("State repository synchronized.", italic=True)

        def _on_retry_failed(_e: Any) -> None:  # noqa: ANN401
            retried = inspector.batch_retry_failed()
            updated = inspector.get_stats()
            summary_text.value = (
                f"Total: {updated.total_sources} | Synced: {updated.synced_sources} | "
                f"Pending: {updated.pending_sources}"
            )
            inspector_status.value = f"Retried {retried} pending/failed state entry(ies)."
            self.update_page()

        return ft.Column(
            controls=[
                summary_text,
                filter_dropdown,
                ft.FilledButton(
                    "Retry Failed Entries",
                    icon=ft.Icons.REFRESH,
                    on_click=_on_retry_failed,
                ),
                inspector_status,
            ],
            spacing=12,
            expand=True,
        )

    def _build_settings_overrides_tab(self) -> ft.Control:
        legacy_builder = getattr(self.app, "_build_settings_overrides_view", None)
        if callable(legacy_builder):
            ctrl = legacy_builder()
            if isinstance(ctrl, ft.Control):
                return ctrl

        max_words_val = str(
            self.app.get_config_value("max_words")
            if hasattr(self.app, "get_config_value")
            else self.state.max_words
        )
        state_dir_val = str(
            self.app.get_config_value("state_dir")
            if hasattr(self.app, "get_config_value")
            else self.state.state_dir
        )
        log_level_val = str(
            self.app.get_config_value("log_level")
            if hasattr(self.app, "get_config_value")
            else self.state.log_level
        )

        max_words_field = ft.TextField(label="Maximum Words Cap (max_words)", value=max_words_val)

        def _on_max_words_change(e: Any) -> None:  # noqa: ANN401
            raw = (e.control.value or "").strip()
            try:
                parsed = int(raw)
            except ValueError:
                max_words_field.error = "Enter a positive integer (> 0)."
                self.update_page()
                return

            if parsed <= 0:
                max_words_field.error = "Enter a positive integer (> 0)."
                self.update_page()
                return

            max_words_field.error = None
            self.state.max_words = parsed
            if hasattr(self.app, "update_config_override"):
                self.app.update_config_override("max_words", parsed)
            self.update_page()

        max_words_field.on_change = _on_max_words_change

        state_dir_field = ft.TextField(
            label="State Directory (state_dir)",
            value=state_dir_val,
            on_change=lambda e: self._on_state_dir_change(e.control.value or ""),
        )
        log_level_dropdown = ft.Dropdown(
            label="Log Level",
            value=log_level_val,
            options=[
                ft.dropdown.Option("DEBUG"),
                ft.dropdown.Option("INFO"),
                ft.dropdown.Option("WARNING"),
                ft.dropdown.Option("ERROR"),
            ],
            on_select=lambda e: self._on_log_level_change(
                getattr(e, "data", None) or e.control.value or "INFO"
            ),
        )
        return ft.Column(
            controls=[
                max_words_field,
                state_dir_field,
                log_level_dropdown,
                ft.FilledButton(
                    "Reset to Defaults",
                    icon=ft.Icons.RESTORE,
                    on_click=lambda _e: self._on_reset_defaults(),
                ),
            ],
            spacing=12,
            expand=True,
        )

    def _on_state_dir_change(self, val: str) -> None:
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("state_dir", val)

    def _on_log_level_change(self, level: str) -> None:
        self.state.log_level = level
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("log_level", level)

    def _on_reset_defaults(self) -> None:
        if hasattr(self.app, "reset_config_to_defaults"):
            self.app.reset_config_to_defaults()

    def _build_preflight_diagnostics_tab(self) -> ft.Control:
        diag_status = ft.Text(
            self.state.last_error.title if self.state.last_error else "Diagnostics ready.",
            italic=True,
        )
        topic_dropdown = ft.Dropdown(
            label="Help Topic",
            value=HelpTopic.PREFLIGHT_HEALTH.name,
            options=[ft.dropdown.Option(topic.name) for topic in HelpTopic],
        )

        def _on_preflight(_e: Any) -> None:  # noqa: ANN401
            try:
                res = PreflightValidator().check_environment_health(
                    path=self.state.state_dir,
                    min_disk_gb=0.001,
                )
                diag_status.value = (
                    f"Preflight OK (free={res.metrics.get('free_disk_gb')} GB)"
                    if res.is_valid
                    else f"Preflight Errors: {'; '.join(res.errors)}"
                )
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, diag_status)

        def _on_export_diag(_e: Any) -> None:  # noqa: ANN401
            try:
                out_zip = export_diagnostics_gui_action(self.state.downloads_dir)
                diag_status.value = f"Exported diagnostics bundle: {out_zip}"
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, diag_status)

        def _on_bug_report(_e: Any) -> None:  # noqa: ANN401
            reporter = GitHubBugReporter()
            err = self.state.last_error
            msg = err.technical_summary if err else "Manual bug report from GUI"
            tb = err.traceback_text if err else ""
            body = reporter.generate_report_markdown(msg, tb)
            url = reporter.build_github_issue_url(
                title=err.title if err else "NotebookBridge GUI Issue",
                body=body,
                repo="markmaxey/notebookbridge",
            )
            diag_status.value = f"GitHub Issue URL ready: {url[:80]}..."
            self.update_page()

        def _on_show_help(_e: Any) -> None:  # noqa: ANN401
            linker = HelpLinker()
            topic_name = topic_dropdown.value or HelpTopic.PREFLIGHT_HEALTH.name
            help_md = linker.get_help_markdown(topic_name)
            page = getattr(self.app, "_page", None)
            if page is not None:
                dlg = ft.AlertDialog(
                    title=ft.Text(f"Help: {topic_name}"),
                    content=ft.Text(help_md[:800]),
                    actions=[
                        ft.TextButton("Close", on_click=lambda _ev: page.pop_dialog()),
                    ],
                )
                page.show_dialog(dlg)
            else:
                diag_status.value = help_md[:120]
                self.update_page()

        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Run Preflight Check",
                            icon=ft.Icons.HEALTH_AND_SAFETY,
                            on_click=_on_preflight,
                        ),
                        ft.OutlinedButton(
                            "Export Diagnostics Bundle",
                            icon=ft.Icons.ARCHIVE,
                            on_click=_on_export_diag,
                        ),
                        ft.OutlinedButton(
                            "Report Bug on GitHub",
                            icon=ft.Icons.BUG_REPORT,
                            on_click=_on_bug_report,
                        ),
                    ],
                    spacing=10,
                ),
                ft.Divider(),
                topic_dropdown,
                ft.TextButton("View Help", icon=ft.Icons.HELP_OUTLINE, on_click=_on_show_help),
                diag_status,
            ],
            spacing=12,
            expand=True,
        )
