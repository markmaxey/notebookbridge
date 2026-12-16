"""Settings & Tools view module for NotebookBridge desktop GUI.

Implements:
- ST-1: Setup & Preferences (minimal setup, warnings, tooltips, Delete & Recreate, Advanced)
- ST-2: Activity Log & Metrics (system metrics, activity log stream, WebDashboard controls)
- ST-3: Diagnostics & Bug Report (preflight health check, PII-scrubbed ZIP, 1-click Bug Reporter)
"""

from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path
from typing import Any, Self

import flet as ft

from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.services.metrics_service import SystemMetrics, SystemMetricsCollector
from notebookbridge.services.validation import PreflightValidator, ValidationResult

BugReporter = GitHubBugReporter

__all__ = [
    "BugReporter",
    "IncompleteWarningResult",
    "SettingsToolsView",
    "build_settings_tools_view",
    "create_bug_report",
]


def _is_directory_writable(path_str: str) -> bool:
    """Return True if path_str exists/can be created and is writable."""
    if not path_str:
        return False
    p = Path(path_str).expanduser()
    try:
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
        return os.access(p, os.W_OK)
    except OSError:
        return False


class IncompleteWarningResult(tuple[bool, str]):
    """Result tuple (is_incomplete, message) supporting custom truthiness and string casting."""

    __slots__ = ()

    def __new__(cls, is_incomplete: bool, message: str) -> Self:  # noqa: FBT001
        """Create new immutable IncompleteWarningResult instance."""
        return super().__new__(cls, (is_incomplete, message))

    @property
    def is_incomplete(self) -> bool:
        """Return whether setup is incomplete or invalid."""
        return self[0]

    @property
    def message(self) -> str:
        """Return impact warning message string."""
        return self[1]

    def __bool__(self) -> bool:
        """Evaluate truthiness based on whether warning is present (is_incomplete)."""
        return bool(self[0])

    def __str__(self) -> str:
        """Return impact warning message string."""
        return self[1]


class SettingsToolsView:
    """View managing Setup & Preferences, Activity & Metrics, and Diagnostics & Bug Reporting."""

    def __init__(self, app: Any, active_section: str | None = "setup") -> None:  # noqa: ANN401
        """Initialize SettingsToolsView with application reference and active section."""
        self.app: Any = app
        self.active_section: str = (active_section or "setup").strip().lower()

        # Resolve config store and config
        if app is not None and hasattr(app, "config_store") and app.config_store is not None:
            self.config_store: AppConfigStore = app.config_store
        else:
            self.config_store = AppConfigStore()

        self.config: AppConfig = self.config_store.load()

        # Resolve coordinator and metrics collector
        self.coordinator: Any = getattr(app, "coordinator", None) if app is not None else None
        if self.coordinator is not None and hasattr(self.coordinator, "metrics_collector"):
            self.metrics_collector: SystemMetricsCollector = self.coordinator.metrics_collector
        else:
            self.metrics_collector = SystemMetricsCollector()

        # Validators and reporter
        self.validator: PreflightValidator = PreflightValidator()
        self.bug_reporter: GitHubBugReporter = GitHubBugReporter()

        # Runtime telemetry state
        self.last_warning: str | None = None
        self.current_cpu: float = 0.0
        self.current_ram: float = 0.0
        self.last_metrics_time: str = "Never"
        self.dashboard_url: str | None = getattr(self.coordinator, "dashboard_url", None)

        # UI Controls Initialization
        self._init_controls()

    def _make_field_row(self, control: ft.Control, tooltip_text: str | None = None) -> ft.Row:
        """Wrap control with a companion '?' IconButton carrying tooltip guidance."""
        text = (
            tooltip_text if tooltip_text is not None else str(getattr(control, "tooltip", "") or "")
        )
        help_btn = ft.IconButton(
            icon=ft.Icons.HELP_OUTLINE,
            tooltip=text,
            icon_size=18,
        )
        return ft.Row(
            controls=[ft.Container(content=control, expand=True), help_btn],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _init_controls(self) -> None:
        """Initialize all Flet controls for the three functional sections."""
        # ST-1 Setup & Preferences Form Controls
        self.profile_name_field = ft.TextField(
            label="Profile Name",
            value=self.config.profile_name or "",
            hint_text="Anonymous Local",
            helper="Defaults to Anonymous Local when blank",
            tooltip="Your local profile name. Leave blank for Anonymous Local use.",
        )
        setattr(  # noqa: B010
            self.profile_name_field,
            "helper_text",
            "Defaults to Anonymous Local when blank",
        )

        self.primary_email_field = ft.TextField(
            label="Primary Email (Optional)",
            value=self.config.primary_email or "",
            hint_text="user@example.com",
            helper="Optional: Omitted from required setup for zero-PII local use",
            tooltip=(
                "Optional primary email. Omitted from required setup and can be left "
                "blank for zero-PII local use."
            ),
        )
        setattr(  # noqa: B010
            self.primary_email_field,
            "helper_text",
            "Optional: Omitted from required setup for zero-PII local use",
        )

        self.workspace_dir_field = ft.TextField(
            label="Workspace Folder",
            value=self.config.workspace_dir,
            tooltip="Directory where NotebookBridge workspace data and notebooks are stored.",
        )

        self.state_dir_field = ft.TextField(
            label="State Folder",
            value=self.config.state_dir,
            tooltip="Directory where state.json and runtime session files are stored.",
        )

        self.downloads_dir_field = ft.TextField(
            label="Downloads Folder",
            value=self.config.downloads_dir,
            tooltip="Directory where downloaded audio, transcripts, and export files are saved.",
        )

        self.export_target_dropdown = ft.Dropdown(
            label="Default Export Target",
            value=self.config.default_export_target or "disk_only",
            options=[
                ft.dropdown.Option("disk_only", text="Disk Only"),
                ft.dropdown.Option("NotebookLM", text="Google NotebookLM"),
                ft.dropdown.Option("Obsidian", text="Obsidian Local Vault"),
                ft.dropdown.Option("AnythingLLM", text="AnythingLLM Workspace"),
                ft.dropdown.Option("LocalRAG", text="Local RAG Vector Store"),
            ],
            tooltip=(
                "Primary destination for exported notebooks (Disk only, NotebookLM, "
                "Obsidian, AnythingLLM, or LocalRAG)."
            ),
        )

        # Collapsed Advanced Section for Team Vault, RBAC, and Preset Sharing
        self.vault_key_field = ft.TextField(
            label="Team Encrypted Vault Key",
            password=True,
            can_reveal_password=True,
            tooltip="Passphrase used to decrypt shared team vaults.",
        )
        self.rbac_role_dropdown = ft.Dropdown(
            label="Team RBAC Role",
            value="Admin",
            options=[
                ft.dropdown.Option("Admin", text="Administrator"),
                ft.dropdown.Option("Member", text="Team Member"),
                ft.dropdown.Option("Viewer", text="Read-only Viewer"),
            ],
            tooltip="Role-based access control level for shared enterprise workspaces.",
        )
        self.preset_share_field = ft.TextField(
            label="Preset Virality Sharing URL",
            hint_text="https://notebookbridge.example.com/presets/share",
            tooltip="Remote endpoint for sharing ingestion presets with team members.",
        )
        self.advanced_tile = ft.ExpansionTile(
            title=ft.Text("Advanced: Team Vault, RBAC & Preset Sharing"),
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            self._make_field_row(self.vault_key_field),
                            self._make_field_row(self.rbac_role_dropdown),
                            self._make_field_row(self.preset_share_field),
                        ],
                        spacing=10,
                    ),
                    padding=ft.Padding.only(top=8, bottom=8, left=16, right=16),
                )
            ],
        )
        setattr(self.advanced_tile, "initially_expanded", False)  # noqa: B010

        # Warning & Status Banners
        self.warning_text = ft.Text("", color=ft.Colors.RED_800, weight=ft.FontWeight.W_500)
        self.warning_container = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=ft.Colors.RED_800),
                    ft.Container(content=self.warning_text, expand=True),
                    ft.OutlinedButton(
                        "Acknowledge & Proceed",
                        icon=ft.Icons.ARROW_FORWARD,
                        on_click=lambda _: self.attempt_leave_setup(force=True),
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            visible=False,
            bgcolor=ft.Colors.RED_50,
            border=ft.Border.all(1, ft.Colors.RED_300),
            border_radius=6,
            padding=10,
            margin=ft.Margin.only(bottom=10),
        )

        self.status_text = ft.Text("", color=ft.Colors.GREEN_800, weight=ft.FontWeight.W_500)
        self.status_container = ft.Container(
            content=self.status_text,
            visible=False,
            bgcolor=ft.Colors.GREEN_50,
            border=ft.Border.all(1, ft.Colors.GREEN_300),
            border_radius=6,
            padding=10,
            margin=ft.Margin.only(bottom=10),
        )

        # Action Buttons for ST-1
        self.complete_setup_button = ft.FilledButton(
            "Complete Setup",
            icon=ft.Icons.CHECK_CIRCLE,
            tooltip="Save configuration and complete first-run setup.",
            on_click=lambda _: self.complete_setup(),
        )
        self.reset_setup_button = ft.OutlinedButton(
            "Delete & Recreate Setup",
            icon=ft.Icons.DELETE_FOREVER,
            tooltip=(
                "Reset config.json (setup_completed=False) without deleting state.json "
                "or notebooks."
            ),
            on_click=lambda _: self.delete_and_recreate_setup(),
        )

        # ST-2 Activity Log & Metrics Controls
        self.cpu_metric_text = ft.Text("CPU Usage: --%", size=14, weight=ft.FontWeight.W_500)
        self.ram_metric_text = ft.Text("RAM Usage: -- MB", size=14, weight=ft.FontWeight.W_500)
        self.metrics_timestamp_text = ft.Text("Last Sample: Never", size=12, italic=True)

        self.dashboard_status_text = ft.Text(
            "Web Dashboard: Stopped",
            color=ft.Colors.GREY_700,
            weight=ft.FontWeight.W_500,
        )
        self.dashboard_url_text = ft.Text(
            "", selectable=True, visible=False, color=ft.Colors.BLUE_700
        )

        self.activity_log_list = ft.ListView(
            expand=True,
            spacing=4,
            auto_scroll=True,
        )
        self.activity_log_list.controls.append(
            ft.Text(f"[{time.strftime('%H:%M:%S')}] Activity monitor ready.")
        )

        # ST-3 Diagnostics & Bug Report Controls
        self.health_status_text = ft.Text("Environment Health: Not checked yet", size=14)
        self.export_status_text = ft.Text("", size=13)

        self.bug_error_field = ft.TextField(
            label="Error Message",
            hint_text="Describe the error or paste the error summary",
            tooltip="Sanitized error description for the issue.",
        )
        self.bug_traceback_field = ft.TextField(
            label="Traceback (Optional)",
            multiline=True,
            min_lines=3,
            max_lines=8,
            hint_text="Paste traceback here if available",
            tooltip="Traceback will be automatically scrubbed of PII.",
        )
        self.bug_report_url_text = ft.Text(
            "", selectable=True, visible=False, color=ft.Colors.BLUE_700
        )

        # Navigation Header Bar
        self.section_nav_row = ft.Row(
            controls=[
                ft.OutlinedButton(
                    "Setup & Preferences",
                    icon=ft.Icons.SETTINGS,
                    tooltip="Configure storage paths and defaults.",
                    on_click=lambda _: self.set_section("setup"),
                ),
                ft.OutlinedButton(
                    "Activity Log & Metrics",
                    icon=ft.Icons.QUERY_STATS,
                    tooltip="View real-time CPU/RAM usage and background activity.",
                    on_click=lambda _: self.set_section("activity"),
                ),
                ft.OutlinedButton(
                    "Diagnostics & Bug Report",
                    icon=ft.Icons.BUG_REPORT,
                    tooltip="Run preflight checks and package sanitized diagnostics.",
                    on_click=lambda _: self.set_section("diagnostics"),
                ),
            ],
            spacing=10,
        )

        self.content_area = ft.Container(
            content=self._render_section(self.active_section),
            expand=True,
        )

    def set_section(self, section: str) -> None:
        """Switch active section and refresh content area."""
        normalized = section.strip().lower()
        if normalized not in ("setup", "activity", "diagnostics"):
            normalized = "setup"
        self.active_section = normalized
        self.content_area.content = self._render_section(self.active_section)
        self.update_page()

    def update_page(self) -> None:
        """Safely trigger Flet page update if page is attached."""
        page = None
        if self.app is not None:
            page = getattr(self.app, "_page", None) or getattr(self.app, "page", None)
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def show_warning(self, message: str) -> None:
        """Display an impact warning banner."""
        self.last_warning = message
        self.warning_text.value = message
        self.warning_container.visible = True
        self.clear_status()
        self.update_page()

    def clear_warning(self) -> None:
        """Hide the impact warning banner."""
        self.warning_container.visible = False
        self.warning_text.value = ""
        self.update_page()

    def show_status(self, message: str) -> None:
        """Display a success/info status banner."""
        self.status_text.value = message
        self.status_container.visible = True
        self.clear_warning()
        self.update_page()

    def clear_status(self) -> None:
        """Hide the status banner."""
        self.status_container.visible = False
        self.status_text.value = ""
        self.update_page()

    def check_incomplete_warning(self) -> IncompleteWarningResult:
        """Check if required storage folders are missing or invalid.

        Returns an IncompleteWarningResult tuple (is_incomplete, warning_message).
        """
        ws = (self.workspace_dir_field.value or "").strip()
        st = (self.state_dir_field.value or "").strip()
        dl = (self.downloads_dir_field.value or "").strip()

        missing: list[str] = []
        if not ws:
            missing.append("Workspace Folder is missing or empty")
        elif not _is_directory_writable(ws):
            missing.append(f"Workspace Folder is not writable ({ws})")

        if not st:
            missing.append("State Folder is missing or empty")
        elif not _is_directory_writable(st):
            missing.append(f"State Folder is not writable ({st})")

        if not dl:
            missing.append("Downloads Folder is missing or empty")
        elif not _is_directory_writable(dl):
            missing.append(f"Downloads Folder is not writable ({dl})")

        if missing:
            warning_msg = (
                "Required storage paths are missing or invalid: "
                + "; ".join(missing)
                + ". Functional Impact: Incomplete setup will prevent saving session state, "
                "notebook manifests, and downloaded documents to disk. Workflows cannot proceed."
            )
            return IncompleteWarningResult(is_incomplete=True, message=warning_msg)

        return IncompleteWarningResult(is_incomplete=False, message="")

    def attempt_leave_setup(self, force: bool = False) -> bool:  # noqa: FBT001, FBT002
        """Attempt to navigate away from setup.

        Surfaces confirmation warning explaining exact functional impact if setup
        is incomplete or storage paths are invalid before allowing user to proceed.
        """
        if force:
            self.clear_warning()
            return True

        warning = self.check_incomplete_warning()
        if warning.is_incomplete:
            self.show_warning(warning.message)
            return False

        self.clear_warning()
        return True

    def complete_setup(self) -> bool:
        """Validate and complete setup, saving configuration to config.json."""
        warning = self.check_incomplete_warning()
        if warning.is_incomplete:
            self.show_warning(warning.message)
            return False

        self.config.profile_name = (self.profile_name_field.value or "").strip()
        self.config.primary_email = (self.primary_email_field.value or "").strip()
        self.config.workspace_dir = (self.workspace_dir_field.value or "").strip()
        self.config.state_dir = (self.state_dir_field.value or "").strip()
        self.config.downloads_dir = (self.downloads_dir_field.value or "").strip()
        self.config.default_export_target = (
            self.export_target_dropdown.value or "disk_only"
        ).strip()
        self.config.setup_completed = True

        self.config_store.save(self.config)

        if self.app is not None and callable(getattr(self.app, "refresh_profile_badge", None)):
            self.app.refresh_profile_badge()

        self.show_status("Setup completed successfully. Configuration saved.")
        return True

    def delete_and_recreate_setup(self) -> AppConfig:
        """Reset config.json (setup_completed=False) while preserving state.json and notebooks/."""
        reset_cfg = self.config_store.reset_non_destructive()
        self.config = reset_cfg

        self.profile_name_field.value = ""
        self.primary_email_field.value = ""
        self.export_target_dropdown.value = "disk_only"
        self.workspace_dir_field.value = reset_cfg.workspace_dir
        self.state_dir_field.value = reset_cfg.state_dir
        self.downloads_dir_field.value = reset_cfg.downloads_dir

        msg = (
            "Setup has been reset (setup_completed=False). "
            "Existing state.json and notebooks/ on disk have been preserved."
        )
        if self.app is not None and callable(getattr(self.app, "refresh_profile_badge", None)):
            self.app.refresh_profile_badge()

        self.show_status(msg)
        self.append_log("Setup deleted and recreated (non-destructive reset).")
        return reset_cfg

    def refresh_metrics(self) -> SystemMetrics:
        """Sample current CPU and RAM metrics and update UI."""
        metrics = self.metrics_collector.collect_metrics()
        self.current_cpu = metrics.cpu_percent
        self.current_ram = metrics.ram_usage_mb
        self.last_metrics_time = time.strftime("%H:%M:%S")

        self.cpu_metric_text.value = f"CPU Usage: {self.current_cpu:.1f}%"
        self.ram_metric_text.value = f"RAM Usage: {self.current_ram:.1f} MB"
        self.metrics_timestamp_text.value = f"Last Sample: {self.last_metrics_time}"

        self.append_log(
            f"Metrics sampled - CPU: {self.current_cpu:.1f}%, RAM: {self.current_ram:.1f} MB"
        )
        self.update_page()
        return metrics

    def start_dashboard(self) -> str:
        """Start the in-process WebDashboard server via coordinator."""
        if self.coordinator is not None and hasattr(self.coordinator, "start_dashboard_server"):
            try:
                url = self.coordinator.start_dashboard_server(host="127.0.0.1", port=0)
            except Exception as exc:  # noqa: BLE001
                err_msg = f"Failed to start Web Dashboard: {exc}"
                self.show_warning(err_msg)
                return ""
            else:
                self.dashboard_url = url
                self.dashboard_status_text.value = f"Web Dashboard: Running at {url}"
                self.dashboard_status_text.color = ft.Colors.GREEN_700
                self.dashboard_url_text.value = url
                self.dashboard_url_text.visible = True
                self.append_log(f"Web Dashboard started at {url}")
                self.update_page()
                return url
        self.show_warning("Coordinator is not available to start Web Dashboard.")
        return ""

    def stop_dashboard(self) -> None:
        """Stop the in-process WebDashboard server via coordinator."""
        if self.coordinator is not None and hasattr(self.coordinator, "stop_dashboard_server"):
            try:
                self.coordinator.stop_dashboard_server()
            except Exception as exc:  # noqa: BLE001
                self.show_warning(f"Error stopping Web Dashboard: {exc}")
            else:
                self.dashboard_url = None
                self.dashboard_status_text.value = "Web Dashboard: Stopped"
                self.dashboard_status_text.color = ft.Colors.GREY_700
                self.dashboard_url_text.visible = False
                self.append_log("Web Dashboard stopped.")
                self.update_page()

    def run_preflight_check(self) -> ValidationResult:
        """Run preflight environment health checks."""
        ws_dir = (self.workspace_dir_field.value or self.config.workspace_dir or ".").strip()
        result = self.validator.check_environment_health(path=ws_dir)
        if result.is_valid:
            free_gb = result.metrics.get("free_disk_gb", "N/A")
            msg = f"Environment Healthy: {free_gb} GB free disk space. All checks passed."
            self.health_status_text.value = msg
            self.health_status_text.color = ft.Colors.GREEN_700
            self.append_log(msg)
        else:
            errs = "; ".join(result.errors)
            msg = f"Environment Issues: {errs}"
            self.health_status_text.value = msg
            self.health_status_text.color = ft.Colors.RED_700
            self.append_log(msg)
        self.update_page()
        return result

    def export_diagnostic_bundle(self) -> Path:
        """Export PII-scrubbed diagnostic bundle ZIP to downloads directory."""
        dl_dir_str = (self.downloads_dir_field.value or self.config.downloads_dir or ".").strip()
        dl_dir = Path(dl_dir_str).expanduser()
        dl_dir.mkdir(parents=True, exist_ok=True)
        zip_path = export_diagnostics_gui_action(destination_dir=dl_dir)
        msg = f"PII-scrubbed diagnostic bundle exported to: {zip_path}"
        self.export_status_text.value = msg
        self.export_status_text.color = ft.Colors.GREEN_700
        self.append_log(msg)
        self.update_page()
        return zip_path

    def create_bug_report_action(
        self,
        error_message: str | None = None,
        traceback_str: str | None = None,
    ) -> tuple[str, str]:
        """Generate sanitized bug report markdown and GitHub issue URL."""
        err_msg = error_message or (self.bug_error_field.value or "Unexpected GUI Error").strip()
        tb = traceback_str or (self.bug_traceback_field.value or "").strip()
        md_body = self.bug_reporter.generate_report_markdown(err_msg, tb)
        title = f"Bug: {err_msg[:60]}"
        url = self.bug_reporter.build_github_issue_url(title=title, body=md_body)

        self.bug_report_url_text.value = f"GitHub Issue URL:\n{url}"
        self.bug_report_url_text.visible = True
        self.append_log(f"GitHub Bug Report prepared: {title}")

        page = None
        if self.app is not None:
            page = getattr(self.app, "_page", None) or getattr(self.app, "page", None)
        if page is not None and hasattr(page, "launch_url"):
            with contextlib.suppress(Exception):
                page.launch_url(url)

        self.update_page()
        return md_body, url

    def append_log(self, msg: str) -> None:
        """Append an entry to the live activity log stream."""
        timestamp = time.strftime("%H:%M:%S")
        entry_text = f"[{timestamp}] {msg}"
        self.activity_log_list.controls.append(ft.Text(entry_text, size=13))
        self.update_page()

    def clear_activity_log(self) -> None:
        """Clear the activity log stream."""
        self.activity_log_list.controls.clear()
        self.activity_log_list.controls.append(
            ft.Text(f"[{time.strftime('%H:%M:%S')}] Activity log cleared.", italic=True, size=12)
        )
        self.update_page()

    def _render_section(self, section: str) -> ft.Control:
        """Render the specific content panel for the active section."""
        if section == "activity":
            return self._build_activity_section()
        if section == "diagnostics":
            return self._build_diagnostics_section()
        return self._build_setup_section()

    def _build_setup_section(self) -> ft.Control:
        """Build ST-1 Setup & Preferences panel."""
        return ft.Column(
            controls=[
                ft.Text("Setup & Preferences", size=18, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Configure local storage folders and primary export targets.",
                    italic=True,
                ),
                self._make_field_row(self.profile_name_field),
                self._make_field_row(self.primary_email_field),
                self._make_field_row(self.workspace_dir_field),
                self._make_field_row(self.state_dir_field),
                self._make_field_row(self.downloads_dir_field),
                self._make_field_row(self.export_target_dropdown),
                ft.Divider(height=15),
                self.advanced_tile,
                ft.Divider(height=15),
                ft.Row(
                    controls=[self.complete_setup_button, self.reset_setup_button],
                    spacing=12,
                ),
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

    def _build_activity_section(self) -> ft.Control:
        """Build ST-2 Activity Log & Metrics panel."""
        metrics_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("System Resource Telemetry", size=15, weight=ft.FontWeight.W_600),
                        ft.Row(
                            controls=[
                                self.cpu_metric_text,
                                self.ram_metric_text,
                                self.metrics_timestamp_text,
                            ],
                            spacing=20,
                        ),
                        ft.FilledButton(
                            "Refresh Metrics",
                            icon=ft.Icons.REFRESH,
                            tooltip="Sample real-time CPU and memory usage snapshot.",
                            on_click=lambda _: self.refresh_metrics(),
                        ),
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

        dashboard_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "Local Web Dashboard Server",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.dashboard_status_text,
                        self.dashboard_url_text,
                        ft.Row(
                            controls=[
                                ft.FilledButton(
                                    "Start Web Dashboard",
                                    icon=ft.Icons.PLAY_ARROW,
                                    tooltip=(
                                        "Start in-process FastAPI/Uvicorn server for "
                                        "remote monitoring."
                                    ),
                                    on_click=lambda _: self.start_dashboard(),
                                ),
                                ft.OutlinedButton(
                                    "Stop Web Dashboard",
                                    icon=ft.Icons.STOP,
                                    tooltip="Stop in-process Web Dashboard server.",
                                    on_click=lambda _: self.stop_dashboard(),
                                ),
                            ],
                            spacing=12,
                        ),
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

        activity_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    "Live Activity Stream",
                                    size=15,
                                    weight=ft.FontWeight.W_600,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CLEAR_ALL,
                                    tooltip="Clear activity log stream.",
                                    on_click=lambda _: self.clear_activity_log(),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Container(
                            content=self.activity_log_list,
                            height=180,
                            border=ft.Border.all(1, ft.Colors.GREY_300),
                            border_radius=4,
                            padding=8,
                        ),
                    ],
                    spacing=8,
                ),
                padding=12,
            ),
            expand=True,
        )

        return ft.Column(
            controls=[
                ft.Text("Activity Log & System Metrics", size=18, weight=ft.FontWeight.BOLD),
                metrics_card,
                dashboard_card,
                activity_card,
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

    def _build_diagnostics_section(self) -> ft.Control:
        """Build ST-3 Diagnostics & Bug Report panel."""
        preflight_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "Preflight Environment Health",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.health_status_text,
                        ft.FilledButton(
                            "Run Preflight Health Check",
                            icon=ft.Icons.HEALTH_AND_SAFETY,
                            tooltip="Check disk space and filesystem readiness.",
                            on_click=lambda _: self.run_preflight_check(),
                        ),
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

        bundle_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "PII-Scrubbed Diagnostic Archive",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            "Export an anonymized ZIP archive containing system environment logs, "
                            "scrubbed config, and sanitized tracebacks for troubleshooting.",
                            size=13,
                        ),
                        self.export_status_text,
                        ft.FilledButton(
                            "Export Diagnostic Bundle (.zip)",
                            icon=ft.Icons.FILE_DOWNLOAD,
                            tooltip="Export PII-scrubbed diagnostic archive.",
                            on_click=lambda _: self.export_diagnostic_bundle(),
                        ),
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

        bug_report_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "1-Click GitHub Bug Reporter",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.bug_error_field,
                        self.bug_traceback_field,
                        self.bug_report_url_text,
                        ft.FilledButton(
                            "Create GitHub Bug Report",
                            icon=ft.Icons.BUG_REPORT,
                            tooltip="Generate sanitized bug report markdown and open GitHub issue.",
                            on_click=lambda _: self.create_bug_report_action(),
                        ),
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

        return ft.Column(
            controls=[
                ft.Text("Diagnostics & Bug Report", size=18, weight=ft.FontWeight.BOLD),
                preflight_card,
                bundle_card,
                bug_report_card,
            ],
            spacing=12,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

    def build(self) -> ft.Control:
        """Build and return the root Flet UI container for Settings & Tools."""
        return ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Settings & Tools", size=22, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Configure storage paths, monitor activity & metrics, and run "
                        "system diagnostics.",
                        italic=True,
                    ),
                    ft.Divider(height=10),
                    self.section_nav_row,
                    ft.Divider(height=10),
                    self.warning_container,
                    self.status_container,
                    self.content_area,
                ],
                spacing=10,
                expand=True,
            ),
            padding=15,
            expand=True,
        )


def build_settings_tools_view(app: Any, section: str = "setup") -> ft.Control:  # noqa: ANN401
    """Factory creating and building a SettingsToolsView control container."""
    return SettingsToolsView(app, active_section=section).build()
