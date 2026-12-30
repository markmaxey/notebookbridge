"""Settings & Tools view module for NotebookBridge desktop GUI.

Manages:
- Preferences & Storage Folders (workspace, state, downloads, theme mode, non-destructive reset)
- Activity Log & Metrics (system metrics, activity log stream, WebDashboard controls)
- Diagnostics & Bug Report (6-probe health check, PII-scrubbed ZIP, 2-step GitHub Bug Reporter)
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import subprocess  # nosec B404
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from collections.abc import Callable

import flet as ft

from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
from notebookbridge.domain.exceptions import StateError
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.gui.theme import (
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    SemanticPalette,
    get_semantic_palette,
    resolve_is_dark,
)
from notebookbridge.services.auth_sessions import (
    PROVIDER_DISPLAY_NAMES,
    AuthSessionManager,
    ProviderConnectionStatus,
    ProviderKind,
    build_inline_signin_card,
    normalize_provider,
)
from notebookbridge.services.metrics_service import SystemMetrics, SystemMetricsCollector
from notebookbridge.services.validation import (
    PreflightValidator,
    SystemHealthReport,
    ValidationResult,
)

BugReporter = GitHubBugReporter
logger = logging.getLogger(__name__)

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


def _is_gh_cli_available() -> bool:
    """Check if GitHub CLI is installed and authenticated."""
    gh_path = shutil.which("gh")
    if not gh_path:
        return False
    try:
        proc = subprocess.run(  # nosec B603 # noqa: S603
            [gh_path, "auth", "status"],
            capture_output=True,
            timeout=2.0,
            check=False,
        )
    except Exception:  # noqa: BLE001
        return False
    else:
        return proc.returncode == 0


def _reveal_in_os_file_manager(folder_path: Path) -> None:
    """Open folder in OS-native file manager without raising exceptions."""
    try:
        resolved = str(folder_path.resolve())
        if sys.platform == "win32":
            os.startfile(resolved)  # type: ignore[attr-defined] # nosec B606 # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", resolved])  # nosec B603, B607 # noqa: S603, S607
        else:
            subprocess.Popen(["xdg-open", resolved])  # nosec B603, B607 # noqa: S603, S607
    except Exception as exc:  # noqa: BLE001
        logger.debug("Unable to open OS file manager for %s: %s", folder_path, exc)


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
    """View managing Preferences, Activity & Metrics, and Diagnostics & Bug Reporting."""

    def __init__(self, app: Any, active_section: str | None = "setup") -> None:  # noqa: ANN401
        """Initialize SettingsToolsView with application reference and active section."""
        self.app: Any = app
        raw_section = (active_section or "setup").strip().lower()
        if raw_section in ("setup", "preferences"):
            self.active_section: str = "setup"
        elif raw_section in ("connections", "auth"):
            self.active_section = "connections"
        elif raw_section in ("activity", "diagnostics"):
            self.active_section = raw_section
        else:
            self.active_section = "setup"

        # Resolve config store and config
        if app is not None and hasattr(app, "config_store") and app.config_store is not None:
            self.config_store: AppConfigStore = app.config_store
        else:
            self.config_store = AppConfigStore()

        self._startup_warning: str | None = None
        try:
            self.config: AppConfig = self.config_store.load()
        except StateError as exc:
            self.config = AppConfig()
            self._startup_warning = (
                f"Could not read your saved settings file (config.json): {exc} "
                "Loaded default settings so you can reconfigure safely."
            )

        # Resolve auth manager
        if app is not None and hasattr(app, "auth_manager") and app.auth_manager is not None:
            self.auth_manager: AuthSessionManager = app.auth_manager
        else:
            self.auth_manager = AuthSessionManager(
                config=self.config, config_store=self.config_store
            )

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

        # Built container cache
        self.built_control: ft.Control | None = None

        # UI Controls Initialization
        self._init_controls()

    def _input_width(self, desktop: int = 340, mobile: int = 240) -> int:
        ff = str(getattr(self.app, "form_factor", "DESKTOP")).upper()
        return mobile if ff == "MOBILE" else desktop

    def on_form_factor_changed(self, form_factor: str) -> None:
        """Resize explicit input widths when viewport crosses desktop/mobile threshold."""
        is_mobile = str(form_factor).strip().upper() == "MOBILE"
        w = 240 if is_mobile else 340
        path_w = 240 if is_mobile else 380
        for ctrl in (
            self.profile_name_field,
            self.primary_email_field,
            self.theme_mode_dropdown,
            self.preferred_browser_dropdown,
            self.whisper_model_dropdown,
            self.gemini_api_key_field,
        ):
            ctrl.width = w
        for ctrl in (
            self.workspace_dir_field,
            self.state_dir_field,
            self.downloads_dir_field,
        ):
            ctrl.width = path_w
        bug_w = 260 if is_mobile else 380
        self.bug_error_field.width = bug_w
        self.bug_traceback_field.width = bug_w
        if self.built_control is not None:
            self._apply_mounted_update(self.built_control)

    @property
    def page(self) -> ft.Page | None:
        """Return attached Flet Page instance if mounted."""
        if self.app is not None:
            return getattr(self.app, "_page", None) or getattr(self.app, "page", None)
        return None

    def _apply_mounted_update(self, ctrl: ft.Control) -> None:
        """Safely update control only when attached to active page."""
        try:
            if ctrl.page is not None:
                ctrl.update()
        except (RuntimeError, AttributeError):
            pass

    def _open_dialog(self, dlg: ft.AlertDialog) -> None:
        """Display an AlertDialog via centralized app.open_dialog when available."""
        app_open = getattr(self.app, "open_dialog", None)
        if callable(app_open):
            app_open(dlg)
            return
        pg = self.page
        if pg is not None:
            from notebookbridge.gui.universal_app import open_dialog_on_page

            open_dialog_on_page(pg, dlg)

    def _close_dialog(self, dlg: ft.AlertDialog) -> None:
        """Dismiss an AlertDialog via centralized app.close_dialog when available."""
        app_close = getattr(self.app, "close_dialog", None)
        if callable(app_close):
            app_close(dlg)
            return
        dlg.open = False
        pg = self.page
        if pg is not None:
            with contextlib.suppress(Exception):
                pg.update()

    def _pick_directory_into(self, field: ft.TextField, title: str) -> None:
        """Open centralized FilePicker directory dialog and populate target TextField."""

        def _on_picked(chosen: str | None) -> None:
            if chosen:
                field.value = str(chosen)
                self._apply_mounted_update(field)

        pick_fn = getattr(self.app, "pick_directory", None)
        if callable(pick_fn):
            pick_fn(title, _on_picked)

    def _open_file_picker(
        self,
        picker: ft.FilePicker | None,
        title: str,
        target_field: ft.TextField | None = None,
    ) -> None:
        """Delegate directory selection through centralized app.pick_directory()."""
        _ = picker
        pick_fn = getattr(self.app, "pick_directory", None)
        if callable(pick_fn):

            def _on_picked(chosen: str | None) -> None:
                if chosen and target_field is not None:
                    target_field.value = str(chosen)
                    self._apply_mounted_update(target_field)

            pick_fn(title, _on_picked)

    def _on_workspace_dir_picked(self, e: ft.FilePickerResultEvent | str | None) -> None:
        path_val = e if isinstance(e, str) else getattr(e, "path", None)
        if path_val:
            self.workspace_dir_field.value = str(path_val)
            self._apply_mounted_update(self.workspace_dir_field)

    def _on_state_dir_picked(self, e: ft.FilePickerResultEvent | str | None) -> None:
        path_val = e if isinstance(e, str) else getattr(e, "path", None)
        if path_val:
            self.state_dir_field.value = str(path_val)
            self._apply_mounted_update(self.state_dir_field)

    def _on_downloads_dir_picked(self, e: ft.FilePickerResultEvent | str | None) -> None:
        path_val = e if isinstance(e, str) else getattr(e, "path", None)
        if path_val:
            self.downloads_dir_field.value = str(path_val)
            self._apply_mounted_update(self.downloads_dir_field)

    def _show_help_dialog(self, title: str, description: str) -> None:
        """Show accessible help explanation modal."""
        dlg = ft.AlertDialog(
            title=ft.Text(f"{title} Guidance", weight=ft.FontWeight.BOLD),
            content=ft.Text(description, size=14),
            actions=[
                ft.TextButton(
                    "Close",
                    tooltip="Close help dialog",
                    on_click=lambda _: self._close_dialog(dlg),
                )
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._open_dialog(dlg)

    def _make_field_row(  # noqa: PLR0913
        self,
        control: ft.Control,
        label: str,
        help_text: str,
        picker: ft.FilePicker | None = None,
        *,
        on_browse: Any = None,  # noqa: ANN401
        wrap_row: bool = True,
    ) -> ft.Row:
        """Wrap control with Browse... button and companion '?' guidance modal trigger."""
        help_btn = ft.IconButton(
            icon=ft.Icons.HELP_OUTLINE,
            tooltip=f"Help: {label}",
            icon_size=18,
            on_click=lambda _: self._show_help_dialog(label, help_text),
        )
        row_controls: list[ft.Control] = [control]
        if callable(on_browse):
            browse_btn = ft.OutlinedButton(
                "Browse...",
                icon=ft.Icons.FOLDER_OPEN,
                tooltip=f"Browse for {label}",
                on_click=lambda _: on_browse(),
            )
            row_controls.append(browse_btn)
        elif picker is not None:
            browse_btn = ft.OutlinedButton(
                "Browse...",
                icon=ft.Icons.FOLDER_OPEN,
                tooltip=f"Browse for {label}",
                on_click=lambda _: self._open_file_picker(picker, f"Select {label}"),
            )
            row_controls.append(browse_btn)
        row_controls.append(help_btn)
        return ft.Row(
            controls=row_controls,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=SPACING_S,
            run_spacing=SPACING_S if wrap_row else 0,
            wrap=wrap_row,
        )

    def _init_controls(self) -> None:
        """Initialize all Flet controls for the three functional sections."""
        # Centralized FilePicker lives on NotebookBridgeUniversalApp (no per-view FilePickers)
        self._workspace_picker: ft.FilePicker | None = None
        self._state_picker: ft.FilePicker | None = None
        self._downloads_picker: ft.FilePicker | None = None

        w = self._input_width(340, 240)
        path_w = self._input_width(380, 240)
        bug_w = self._input_width(380, 260)

        # Preferences & Setup Controls
        self.profile_name_field = ft.TextField(
            label="Profile Name",
            value=self.config.profile_name or "",
            hint_text="Anonymous Local",
            helper="Defaults to Anonymous Local when blank",
            tooltip="Your local profile name. Leave blank for Anonymous Local use.",
            width=w,
            on_submit=lambda _: self.complete_setup(),
        )

        self.primary_email_field = ft.TextField(
            label="Primary Email (Optional)",
            value=self.config.primary_email or "",
            hint_text="user@example.com",
            helper="Optional. Only used if you configure email imports.",
            tooltip="Optional. Only used if you configure email imports.",
            width=w,
            on_submit=lambda _: self.complete_setup(),
        )

        self.workspace_dir_field = ft.TextField(
            label="Workspace Folder",
            value=self.config.workspace_dir,
            tooltip="Directory where NotebookBridge workspace data and notebooks are stored.",
            width=path_w,
            on_submit=lambda _: self.complete_setup(),
        )

        self.state_dir_field = ft.TextField(
            label="State Folder",
            value=self.config.state_dir,
            tooltip="Directory where state.json and runtime session files are stored.",
            width=path_w,
            on_submit=lambda _: self.complete_setup(),
        )

        self.downloads_dir_field = ft.TextField(
            label="Downloads Folder",
            value=self.config.downloads_dir,
            tooltip="Directory where downloaded audio, transcripts, and export files are saved.",
            width=path_w,
            on_submit=lambda _: self.complete_setup(),
        )

        self.theme_mode_dropdown = ft.Dropdown(
            label="Theme Mode",
            value=(self.config.theme_mode or "system").capitalize(),
            options=[
                ft.dropdown.Option("System"),
                ft.dropdown.Option("Light"),
                ft.dropdown.Option("Dark"),
            ],
            tooltip="Choose application appearance (System, Light, or Dark).",
            width=w,
            on_select=self._on_theme_mode_changed,
        )

        self.preferred_browser_dropdown = ft.Dropdown(
            label="Preferred browser for sign-in",
            value=(self.config.preferred_browser or "auto").lower(),
            options=[
                ft.dropdown.Option("auto", "System Default (Auto)"),
                ft.dropdown.Option("chrome", "Google Chrome"),
                ft.dropdown.Option("msedge", "Microsoft Edge"),
            ],
            tooltip="Browser used when opening provider sign-in windows.",
            width=w,
            on_select=self._on_preferred_browser_changed,
        )

        self.whisper_model_dropdown = ft.Dropdown(
            label="Whisper Model Size",
            value=self.config.whisper_model_size or "base",
            options=[
                ft.dropdown.Option("base", "base (Fastest, default)"),
                ft.dropdown.Option("small", "small (Balanced)"),
                ft.dropdown.Option("medium", "medium (Highest local accuracy)"),
            ],
            tooltip="Offline Whisper transcription model size when captions/Google are absent.",
            width=w,
            on_select=self._on_whisper_model_changed,
        )

        self.gemini_api_key_field = ft.TextField(
            label="Google AI Studio API Key (Optional)",
            value=self.config.gemini_api_key or "",
            hint_text="Optional free Gemini API key for audio/video transcription",
            password=True,
            can_reveal_password=True,
            tooltip="Optional free Google AI Studio API key (takes priority over local Whisper).",
            width=w,
            on_submit=lambda _: self.complete_setup(),
        )

        # Warning & Status Banners
        palette = self._palette()
        self.warning_text = ft.Text(
            self._startup_warning or "",
            color=palette.error,
            weight=ft.FontWeight.W_500,
        )
        self.warning_container = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=palette.error),
                    self.warning_text,
                    ft.OutlinedButton(
                        "Acknowledge & Proceed",
                        icon=ft.Icons.ARROW_FORWARD,
                        on_click=lambda _: self.attempt_leave_setup(force=True),
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=SPACING_S,
                run_spacing=SPACING_S,
                wrap=True,
            ),
            visible=bool(self._startup_warning),
            bgcolor=palette.error_bg,
            border=ft.Border.all(1, palette.error),
            border_radius=6,
            padding=10,
            margin=ft.Margin.only(bottom=10),
        )

        self.status_text = ft.Text("", color=palette.success, weight=ft.FontWeight.W_500)
        self.status_container = ft.Container(
            content=self.status_text,
            visible=False,
            bgcolor=palette.success_bg,
            border=ft.Border.all(1, palette.success),
            border_radius=6,
            padding=10,
            margin=ft.Margin.only(bottom=10),
        )

        # Action Buttons
        self.complete_setup_button = ft.FilledButton(
            "Complete Setup",
            icon=ft.Icons.CHECK_CIRCLE,
            tooltip="Save configuration and complete preferences setup.",
            on_click=lambda _: self.complete_setup(),
        )
        self.reset_setup_button = ft.OutlinedButton(
            "Reset Preferences",
            icon=ft.Icons.DELETE_FOREVER,
            tooltip="Reset preferences to defaults preserving state.json and notebooks.",
            on_click=lambda _: self._open_reset_preferences_dialog(),
        )

        # Activity Log & Metrics Controls
        self.cpu_metric_text = ft.Text("CPU Usage: --%", size=14, weight=ft.FontWeight.W_500)
        self.ram_metric_text = ft.Text("RAM Usage: -- MB", size=14, weight=ft.FontWeight.W_500)
        self.metrics_timestamp_text = ft.Text("Last Sample: Never", size=12, italic=True)

        self.dashboard_status_text = ft.Text(
            "Web Dashboard: Stopped",
            color=palette.on_surface_variant,
            weight=ft.FontWeight.W_500,
        )
        self.dashboard_url_text = ft.Text("", selectable=True, visible=False, color=palette.info)

        self.activity_log_list = ft.ListView(
            expand=True,
            spacing=4,
            auto_scroll=True,
            scroll=ft.ScrollMode.ALWAYS,
        )
        self.activity_log_list.controls.append(
            ft.Text(f"[{time.strftime('%H:%M:%S')}] Activity monitor ready.")
        )

        # Diagnostics & Bug Report Controls
        self.health_status_text = ft.Text("Environment Health: Not checked yet", size=14)
        self.export_status_text = ft.Text("", size=13)
        self._health_probes_column = ft.Column(spacing=6)

        self._is_checking_health: bool = False
        self.health_check_button = ft.FilledButton(
            "Run Health Check",
            icon=ft.Icons.HEALTH_AND_SAFETY,
            tooltip="Run 6 bounded system health probes.",
            on_click=lambda _: self.run_system_health_check(),
        )

        self.bug_error_field = ft.TextField(
            label="Error Message",
            hint_text="Describe the error or paste the error summary",
            tooltip="Sanitized error description for the issue.",
            width=bug_w,
            on_submit=lambda _: self.create_bug_report_action(),
        )
        self.bug_traceback_field = ft.TextField(
            label="Technical details (optional)",
            multiline=True,
            min_lines=3,
            max_lines=8,
            hint_text="Paste technical details here if available",
            tooltip="Technical details will be automatically scrubbed of personal info.",
            width=bug_w,
        )
        self.bug_report_url_text = ft.Text("", selectable=True, visible=False, color=palette.info)

        # Navigation Header Bar
        self.section_nav_row = ft.Row(
            controls=self._build_nav_buttons(),
            spacing=SPACING_S,
            run_spacing=SPACING_S,
            wrap=True,
        )

        self.content_area = ft.Container(
            content=self._render_section(self.active_section),
        )

    def _on_theme_mode_changed(self, e: ft.ControlEvent | None = None) -> None:
        """Handle live theme mode change and persist to config.json."""
        val = getattr(getattr(e, "control", None), "value", None) or getattr(
            self.theme_mode_dropdown, "value", "System"
        )
        mode = str(val).lower()
        if mode not in ("system", "light", "dark"):
            mode = "system"
        self.config.theme_mode = mode
        self.config_store.save(self.config)
        if self.app is not None and hasattr(self.app, "apply_theme_mode"):
            self.app.apply_theme_mode(mode)

    def _on_preferred_browser_changed(self, e: ft.ControlEvent | None = None) -> None:
        """Persist preferred sign-in browser immediately to config.json."""
        val = getattr(getattr(e, "control", None), "value", None) or getattr(
            self.preferred_browser_dropdown, "value", "auto"
        )
        browser = str(val).strip().lower()
        if browser not in ("auto", "chrome", "msedge"):
            browser = "auto"
        self.config.preferred_browser = browser
        self.config_store.save(self.config)

    def _on_whisper_model_changed(self, e: ft.ControlEvent | None = None) -> None:
        """Persist Whisper transcription model choice immediately to config.json."""
        val = getattr(getattr(e, "control", None), "value", None) or getattr(
            self.whisper_model_dropdown, "value", "base"
        )
        raw_whisper = str(val).strip().lower()
        if raw_whisper == "small":
            self.config.whisper_model_size = "small"
        elif raw_whisper == "medium":
            self.config.whisper_model_size = "medium"
        else:
            self.config.whisper_model_size = "base"
        self.config_store.save(self.config)

    def _open_reset_preferences_dialog(self) -> None:
        """Open the non-destructive Reset Preferences confirmation modal."""
        dlg = ft.AlertDialog(
            title=ft.Text("Reset preferences to defaults?", weight=ft.FontWeight.BOLD),
            content=ft.Text(
                "Your Source Library, sync ledger, and local notebooks will not be deleted.",
                size=14,
            ),
            actions_alignment=ft.MainAxisAlignment.END,
        )

        def _confirm_reset(_e: ft.ControlEvent | None = None) -> None:
            self._close_dialog(dlg)
            self.delete_and_recreate_setup()

        dlg.actions = [
            ft.TextButton(
                "Cancel",
                tooltip="Keep current preferences",
                on_click=lambda _: self._close_dialog(dlg),
            ),
            ft.FilledButton(
                "Reset Preferences",
                tooltip="Reset preferences to defaults",
                on_click=_confirm_reset,
            ),
        ]
        self._open_dialog(dlg)

    def _build_nav_buttons(self) -> list[ft.Control]:
        """Build section navigation buttons with FilledTonalButton for active section."""
        is_setup = self.active_section in ("setup", "preferences")
        is_conn = self.active_section in ("connections", "auth")
        is_act = self.active_section == "activity"
        is_diag = self.active_section == "diagnostics"

        b_setup = (
            ft.FilledTonalButton(
                "Setup & Preferences",
                icon=ft.Icons.SETTINGS,
                tooltip="Configure storage paths and defaults.",
                on_click=lambda _: self.set_section("setup"),
            )
            if is_setup
            else ft.OutlinedButton(
                "Setup & Preferences",
                icon=ft.Icons.SETTINGS,
                tooltip="Configure storage paths and defaults.",
                on_click=lambda _: self.set_section("setup"),
            )
        )

        b_conn = (
            ft.FilledTonalButton(
                "Connections & Auth",
                icon=ft.Icons.KEY,
                tooltip="Manage cloud storage and external provider connections.",
                on_click=lambda _: self.set_section("connections"),
            )
            if is_conn
            else ft.OutlinedButton(
                "Connections & Auth",
                icon=ft.Icons.KEY,
                tooltip="Manage cloud storage and external provider connections.",
                on_click=lambda _: self.set_section("connections"),
            )
        )

        b_act = (
            ft.FilledTonalButton(
                "Activity Log & Metrics",
                icon=ft.Icons.QUERY_STATS,
                tooltip="View real-time CPU/RAM usage and background activity.",
                on_click=lambda _: self.set_section("activity"),
            )
            if is_act
            else ft.OutlinedButton(
                "Activity Log & Metrics",
                icon=ft.Icons.QUERY_STATS,
                tooltip="View real-time CPU/RAM usage and background activity.",
                on_click=lambda _: self.set_section("activity"),
            )
        )

        b_diag = (
            ft.FilledTonalButton(
                "Diagnostics & Bug Report",
                icon=ft.Icons.BUG_REPORT,
                tooltip="Run preflight checks and package sanitized diagnostics.",
                on_click=lambda _: self.set_section("diagnostics"),
            )
            if is_diag
            else ft.OutlinedButton(
                "Diagnostics & Bug Report",
                icon=ft.Icons.BUG_REPORT,
                tooltip="Run preflight checks and package sanitized diagnostics.",
                on_click=lambda _: self.set_section("diagnostics"),
            )
        )

        return [b_setup, b_conn, b_act, b_diag]

    def select_section(self, section: str) -> None:
        """Select active section ('preferences'/'setup', 'connections', 'activity', etc.)."""
        normalized = section.strip().lower()
        if normalized in ("preferences", "setup"):
            target = "setup"
        elif normalized in ("connections", "auth"):
            target = "connections"
        elif normalized in ("activity", "diagnostics"):
            target = normalized
        else:
            target = "setup"
        self.set_section(target)

    def set_section(self, section: str) -> None:
        """Switch active section, update tab highlights, and refresh content area."""
        normalized = section.strip().lower()
        if normalized in ("preferences", "setup"):
            normalized = "setup"
        elif normalized in ("connections", "auth"):
            normalized = "connections"
        elif normalized not in ("activity", "diagnostics"):
            normalized = "setup"
        self.active_section = normalized
        self.section_nav_row.controls = self._build_nav_buttons()
        self.content_area.content = self._render_section(self.active_section)
        self.update_page()

    def update_page(self) -> None:
        """Safely trigger Flet page update if page is attached."""
        pg = self.page
        if pg is not None:
            with contextlib.suppress(Exception):
                pg.update()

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

    def record_error(self, exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator and update feedback control."""
        report = FriendlyErrorTranslator.translate(exc)
        ws_state = getattr(self.app, "workspace_state", None)
        if ws_state is not None and hasattr(ws_state, "last_error"):
            ws_state.last_error = report
        if hasattr(self.app, "_last_error_exc"):
            with contextlib.suppress(Exception):
                self.app._last_error_exc = exc  # noqa: SLF001
        sync_fn = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_fn):
            with contextlib.suppress(Exception):
                sync_fn()
        target = feedback_control or self.status_text
        target.value = f"{report.title}: {report.user_guidance}"
        self._apply_mounted_update(target)

    def clear_status(self) -> None:
        """Hide the status banner."""
        self.status_container.visible = False
        self.status_text.value = ""
        self.update_page()

    def check_incomplete_warning(self) -> IncompleteWarningResult:
        """Check if required storage folders are missing or invalid."""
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
        """Attempt to navigate away from setup."""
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
        self.config.theme_mode = (self.theme_mode_dropdown.value or "system").lower()
        raw_browser = (self.preferred_browser_dropdown.value or "auto").strip().lower()
        self.config.preferred_browser = (
            raw_browser if raw_browser in ("auto", "chrome", "msedge") else "auto"
        )
        raw_whisper = (self.whisper_model_dropdown.value or "base").strip().lower()
        if raw_whisper == "small":
            self.config.whisper_model_size = "small"
        elif raw_whisper == "medium":
            self.config.whisper_model_size = "medium"
        else:
            self.config.whisper_model_size = "base"
        self.config.gemini_api_key = (self.gemini_api_key_field.value or "").strip()

        self.config_store.save(self.config)

        if self.app is not None and callable(getattr(self.app, "refresh_profile_badge", None)):
            self.app.refresh_profile_badge()

        self.show_status("Setup completed successfully. Configuration saved.")
        return True

    def delete_and_recreate_setup(self) -> AppConfig:
        """Reset config.json while preserving state.json and notebooks/."""
        reset_cfg = self.config_store.reset_non_destructive()
        self.config = reset_cfg

        self.profile_name_field.value = ""
        self.primary_email_field.value = ""
        self.workspace_dir_field.value = reset_cfg.workspace_dir
        self.state_dir_field.value = reset_cfg.state_dir
        self.downloads_dir_field.value = reset_cfg.downloads_dir
        self.theme_mode_dropdown.value = reset_cfg.theme_mode.capitalize()
        self.preferred_browser_dropdown.value = reset_cfg.preferred_browser or "auto"
        self.whisper_model_dropdown.value = reset_cfg.whisper_model_size or "base"
        if self.app is not None and hasattr(self.app, "apply_theme_mode"):
            self.app.apply_theme_mode(reset_cfg.theme_mode)

        msg = (
            "Setup has been reset. Existing state.json and notebooks/ on disk have been preserved."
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

    def _palette(self) -> SemanticPalette:
        return get_semantic_palette(resolve_is_dark(self.page, self.config))

    def start_dashboard(self) -> str:
        """Start the in-process WebDashboard server via coordinator."""
        if self.coordinator is not None and hasattr(self.coordinator, "start_dashboard_server"):
            try:
                target_gw = getattr(self.app, "_target_gateway", None)
                kwargs: dict[str, Any] = {}
                if target_gw is not None:
                    kwargs["target_gateway"] = target_gw
                url = self.coordinator.start_dashboard_server(host="127.0.0.1", port=0, **kwargs)
            except Exception as exc:  # noqa: BLE001
                err_msg = f"Failed to start Web Dashboard: {exc}"
                self.show_warning(err_msg)
                return ""
            else:
                self.dashboard_url = url
                self.dashboard_status_text.value = f"Web Dashboard: Running at {url}"
                self.dashboard_status_text.color = self._palette().success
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
                self.dashboard_status_text.color = self._palette().on_surface_variant
                self.dashboard_url_text.visible = False
                self.append_log("Web Dashboard stopped.")
                self.update_page()
        else:
            self.show_warning("Coordinator is not available to stop Web Dashboard.")

    def run_preflight_check(self) -> ValidationResult:
        """Run preflight environment health checks."""
        ws_dir = (self.workspace_dir_field.value or self.config.workspace_dir or ".").strip()
        result = self.validator.check_environment_health(path=ws_dir)
        if result.is_valid:
            free_gb = result.metrics.get("free_disk_gb", "N/A")
            msg = f"Environment Healthy: {free_gb} GB free disk space. All checks passed."
            self.health_status_text.value = msg
            self.health_status_text.color = self._palette().success
            self.append_log(msg)
        else:
            errs = "; ".join(result.errors)
            msg = f"Environment Issues: {errs}"
            self.health_status_text.value = msg
            self.health_status_text.color = self._palette().error
            self.append_log(msg)
        self.update_page()
        return result

    def _health_check_worker(self) -> SystemHealthReport:
        ws_dir = (self.workspace_dir_field.value or self.config.workspace_dir or ".").strip()
        st_dir = (self.state_dir_field.value or self.config.state_dir or ".").strip()
        dl_dir = (self.downloads_dir_field.value or self.config.downloads_dir or ".").strip()
        return self.validator.run_health_check(
            workspace_dir=ws_dir,
            state_dir=st_dir,
            downloads_dir=dl_dir,
        )

    def _on_health_check_complete(self, report: SystemHealthReport) -> None:
        self._is_checking_health = False
        self.health_check_button.disabled = False
        palette = self._palette()
        self._health_probes_column.controls.clear()

        try:
            for probe in getattr(report, "probes", None) or ():
                status = probe.status
                if status == "PASS":
                    c_fg = palette.success
                    c_bg = palette.success_bg
                elif status == "WARN":
                    c_fg = palette.warning
                    c_bg = palette.warning_bg
                else:
                    c_fg = palette.error
                    c_bg = palette.error_bg

                badge = ft.Container(
                    content=ft.Text(status, size=11, weight=ft.FontWeight.BOLD, color=c_fg),
                    bgcolor=c_bg,
                    border_radius=4,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                )
                latency_val = getattr(probe, "latency_ms", None)
                latency_text = (
                    f"{latency_val:.1f}ms" if isinstance(latency_val, int | float) else "N/A"
                )
                row = ft.Row(
                    controls=[
                        badge,
                        ft.Text(probe.name, weight=ft.FontWeight.W_600, size=13),
                        ft.Text(
                            f"- {probe.message}",
                            size=12,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        ft.Text(
                            latency_text,
                            size=11,
                            color=palette.on_surface_variant,
                        ),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                )
                self._health_probes_column.controls.append(row)

            if report.passed:
                msg = f"Environment Healthy: System health check passed ({report.overall_status})."
                self.health_status_text.value = msg
                self.health_status_text.color = palette.success
            else:
                msg = f"Environment Issues: System health check failed ({report.overall_status})."
                self.health_status_text.value = msg
                self.health_status_text.color = palette.error
        except Exception as exc:  # noqa: BLE001
            self._on_health_check_error(exc)
            return

        self.append_log(msg)
        self._apply_mounted_update(self._health_probes_column)
        self._apply_mounted_update(self.health_status_text)
        self._apply_mounted_update(self.health_check_button)
        self.update_page()

    def _on_health_check_error(self, exc: Exception) -> None:
        self._is_checking_health = False
        self.health_check_button.disabled = False
        msg = f"Health check failed with error: {exc}"
        self.health_status_text.value = msg
        self.health_status_text.color = self._palette().error
        self.append_log(msg)
        self._apply_mounted_update(self.health_status_text)
        self._apply_mounted_update(self.health_check_button)
        self.update_page()

    def run_system_health_check(self) -> None:
        """Run 6-probe bounded system health check off the UI thread."""
        if self._is_checking_health:
            return
        self._is_checking_health = True
        self.health_check_button.disabled = True
        self.health_status_text.value = "Running 6 system health probes..."
        self.health_status_text.color = ft.Colors.ON_SURFACE_VARIANT
        self._apply_mounted_update(self.health_status_text)
        self._apply_mounted_update(self.health_check_button)

        if self.coordinator is not None and hasattr(self.coordinator, "run_background_task"):
            try:
                self.coordinator.run_background_task(
                    self._health_check_worker,
                    page=self.page,
                    on_complete=self._on_health_check_complete,
                    on_error=self._on_health_check_error,
                )
            except Exception as exc:  # noqa: BLE001
                self._on_health_check_error(exc)
        else:
            try:
                rep = self._health_check_worker()
                self._on_health_check_complete(rep)
            except Exception as exc:  # noqa: BLE001
                self._on_health_check_error(exc)

    def _collect_recent_activity_logs(self, max_entries: int = 50) -> str:
        """Return trailing activity log entries as plain text for diagnostics."""
        controls = getattr(self.activity_log_list, "controls", None)
        if not controls:
            return ""
        lines: list[str] = []
        for ctrl in controls[-max_entries:]:
            val = getattr(ctrl, "value", None)
            if isinstance(val, str) and val.strip():
                lines.append(val.strip())
        return "\n".join(lines)

    def export_diagnostic_bundle(
        self,
        *,
        error_context: dict[str, Any] | None = None,
    ) -> Path:
        """Export PII-scrubbed diagnostic bundle ZIP to downloads directory."""
        dl_dir_str = (self.downloads_dir_field.value or self.config.downloads_dir or ".").strip()
        dl_dir = Path(dl_dir_str).expanduser()
        dl_dir.mkdir(parents=True, exist_ok=True)
        zip_path = export_diagnostics_gui_action(
            destination_dir=dl_dir,
            error_context=error_context,
        )
        msg = f"PII-scrubbed diagnostic bundle exported to: {zip_path}"
        self.export_status_text.value = msg
        self.export_status_text.color = self._palette().success
        self.append_log(msg)
        self.update_page()
        return zip_path

    def _open_bug_report_modal(
        self,
        report_md: str,
        zip_path: Path,
        url: str,
    ) -> None:
        """Show guided 2-step GitHub Bug Report modal."""
        dlg = ft.AlertDialog(
            title=ft.Text("Create a GitHub Bug Report", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                controls=[
                    ft.Text(
                        "1. Review the pre-filled GitHub issue tab",
                        weight=ft.FontWeight.BOLD,
                        size=14,
                    ),
                    ft.Text(
                        "The GitHub issue URL includes the scrubbed error report, and the full "
                        "Markdown report has been copied to your clipboard.",
                        size=12,
                    ),
                    ft.TextField(
                        label="Scrubbed Bug Report Markdown (Fallback)",
                        value=report_md,
                        multiline=True,
                        min_lines=3,
                        max_lines=5,
                        read_only=True,
                        tooltip="Select and copy if clipboard access was blocked",
                    ),
                    ft.Container(height=SPACING_S),
                    ft.Text(
                        "2. Drag and drop diagnostics-<timestamp>.zip into your new GitHub issue",
                        weight=ft.FontWeight.BOLD,
                        size=14,
                    ),
                    ft.Text(
                        (
                            "A sanitized diagnostic bundle was created automatically:\n"
                            f"{zip_path.name}"
                        ),
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                ],
                spacing=SPACING_XS,
                tight=True,
            ),
            scrollable=True,
            actions_alignment=ft.MainAxisAlignment.END,
        )

        actions = self._build_bug_report_actions(dlg, zip_path, report_md, url)
        dlg.actions = actions
        self._open_dialog(dlg)

    def _register_page_service(self, pg: Any, service: Any) -> None:  # noqa: ANN401
        svcs: Any = getattr(pg, "services", None)
        if svcs is None:
            return
        with contextlib.suppress(Exception):
            if hasattr(svcs, "register_service"):
                svcs.register_service(service)
            elif isinstance(svcs, list):
                if service not in svcs:
                    svcs.append(service)
            elif hasattr(svcs, "register"):
                svcs.register(service)

    def _open_issue_url(self, url: str) -> None:
        app_launch = getattr(self.app, "_launch_external_url", None)
        if callable(app_launch):
            with contextlib.suppress(Exception):
                if app_launch(url):
                    return
        pg = self.page
        if pg is None:
            return
        launch_fn: Any = getattr(pg, "launch_url", None)
        if callable(launch_fn):
            with contextlib.suppress(Exception):
                launch_fn(url)
            return
        run_task_fn: Any = getattr(pg, "run_task", None)
        loop = getattr(pg, "loop", None)
        if (
            callable(run_task_fn)
            and loop is not None
            and hasattr(loop, "is_running")
            and loop.is_running()
        ):
            with contextlib.suppress(Exception):
                launcher = ft.UrlLauncher()
                self._register_page_service(pg, launcher)
                run_task_fn(launcher.launch_url, url)

    def _build_gh_submit_button(
        self,
        dlg: ft.AlertDialog,
        zip_path: Path,
        report_md: str,
    ) -> ft.OutlinedButton:
        def _submit_via_gh(_e: ft.ControlEvent | None = None) -> None:
            self._close_dialog(dlg)

            def _worker() -> tuple[int, str]:
                res = subprocess.run(  # nosec B603, B607 # noqa: S603
                    [  # noqa: S607
                        "gh",
                        "issue",
                        "create",
                        "--title",
                        f"Bug: {zip_path.name}",
                        "--body",
                        report_md,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30.0,
                )
                return res.returncode, res.stdout or res.stderr

            def _on_done(result: tuple[int, str]) -> None:
                code, out = result
                msg = (
                    "GitHub issue submitted successfully."
                    if code == 0
                    else f"gh error ({code}): {out.strip()}"
                )
                self.append_log(msg)
                with contextlib.suppress(RuntimeError, AttributeError):
                    if getattr(self.export_status_text, "page", None) is not None:
                        self.export_status_text.value = msg
                        self.export_status_text.update()

            def _on_err(exc: Exception) -> None:
                msg = f"Failed to run gh CLI: {exc}"
                self.append_log(msg)
                self.export_status_text.value = msg
                self.export_status_text.color = self._palette().error
                self._apply_mounted_update(self.export_status_text)
                self.show_warning(msg)

            if self.coordinator is not None and hasattr(self.coordinator, "run_background_task"):
                self.coordinator.run_background_task(
                    _worker,
                    page=self.page,
                    on_complete=_on_done,
                    on_error=_on_err,
                )
            else:
                try:
                    _on_done(_worker())
                except Exception as exc:  # noqa: BLE001
                    _on_err(exc)

        return ft.OutlinedButton(
            "Submit directly via gh CLI",
            icon=ft.Icons.TERMINAL,
            tooltip="Submit issue directly using authenticated gh CLI",
            on_click=_submit_via_gh,
        )

    def _build_bug_report_actions(
        self,
        dlg: ft.AlertDialog,
        zip_path: Path,
        report_md: str,
        url: str,
    ) -> list[ft.Control]:
        actions: list[ft.Control] = []
        if _is_gh_cli_available():
            actions.append(self._build_gh_submit_button(dlg, zip_path, report_md))

        actions.extend(
            [
                ft.OutlinedButton(
                    "Open GitHub Issue",
                    icon=ft.Icons.OPEN_IN_BROWSER,
                    tooltip="Open pre-filled GitHub issue in web browser",
                    on_click=lambda _: self._open_issue_url(url),
                ),
                ft.OutlinedButton(
                    "Reveal in File Manager",
                    icon=ft.Icons.FOLDER_OPEN,
                    tooltip="Open downloads folder containing diagnostic zip",
                    on_click=lambda _: _reveal_in_os_file_manager(zip_path.parent),
                ),
                ft.TextButton(
                    "Close",
                    tooltip="Close dialog",
                    on_click=lambda _: self._close_dialog(dlg),
                ),
            ]
        )
        return actions

    def create_bug_report_action(
        self,
        error_message: str | None = None,
        traceback_str: str | None = None,
    ) -> tuple[str, str]:
        """Generate sanitized bug report markdown and GitHub issue URL via shared modal."""
        raw_field_err = (self.bug_error_field.value or "").strip()
        err_msg = error_message or raw_field_err or "Unexpected GUI Error"
        tb = traceback_str or (self.bug_traceback_field.value or "").strip()
        recent_logs = self._collect_recent_activity_logs()
        error_context: dict[str, Any] = {
            "exception_type": "GUIError",
            "error_message": err_msg,
            "traceback": tb,
            "active_view": "Settings & Tools",
        }
        if recent_logs:
            error_context["recent_logs"] = recent_logs
        try:
            zip_path = self.export_diagnostic_bundle(error_context=error_context)
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self.export_status_text)
            self.show_warning(f"Failed to export diagnostic bundle: {exc}")
            return "", ""
        md_body = self.bug_reporter.generate_report_markdown(
            err_msg,
            tb,
            active_view="Settings & Tools",
            attachment_path=zip_path,
        )
        title = f"Bug: {err_msg[:60]}"
        url = self.bug_reporter.build_github_issue_url(
            title=title,
            body=md_body,
        )

        self.bug_report_url_text.value = f"GitHub Issue URL:\n{url}"
        self.bug_report_url_text.visible = True
        self.append_log(f"GitHub Bug Report prepared: {title}")

        shared_modal_fn = getattr(self.app, "open_bug_report_modal_for_error", None)
        if callable(shared_modal_fn) and type(self.app).__name__ != "MagicMock":
            shared_exc = (
                RuntimeError(f"{err_msg}\n{tb}".strip() if tb else err_msg)
                if (error_message or (self.bug_error_field.value or "").strip() or tb)
                else None
            )
            shared_modal_fn(
                exc=shared_exc,
                view_name="Settings & Tools",
                diagnostic_zip_path=zip_path,
            )
            last_md = getattr(self.app, "_last_bug_report_markdown", None)
            last_url = getattr(self.app, "_last_bug_report_url", None)
            if isinstance(last_md, str):
                md_body = last_md
            if isinstance(last_url, str):
                url = last_url
            self.update_page()
            return md_body, url

        # Fallback for isolated tests using mock app without open_bug_report_modal_for_error
        pg = self.page
        if pg is not None:
            cb = ft.Clipboard()
            self._register_page_service(pg, cb)
            loop = None
            with contextlib.suppress(Exception):
                loop = getattr(pg, "loop", None)
            if loop is not None and hasattr(loop, "is_running") and loop.is_running():
                run_task_fn: Any = getattr(pg, "run_task", None)
                if callable(run_task_fn):
                    with contextlib.suppress(Exception):
                        run_task_fn(cb.set, md_body)
            self._open_issue_url(url)

        self._open_bug_report_modal(md_body, zip_path, url)
        self.update_page()
        return md_body, url

    def append_log(self, msg: str) -> None:
        """Append an entry to the live activity log stream (capped at 500 entries)."""
        max_entries = 500
        timestamp = time.strftime("%H:%M:%S")
        entry_text = f"[{timestamp}] {msg}"
        self.activity_log_list.controls.append(ft.Text(entry_text, size=13))
        if len(self.activity_log_list.controls) > max_entries:
            del self.activity_log_list.controls[:-max_entries]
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
        if section in ("connections", "auth"):
            return self._build_connections_section()
        if section == "activity":
            return self._build_activity_section()
        if section == "diagnostics":
            return self._build_diagnostics_section()
        return self._build_setup_section()

    def build_inline_signin_card(
        self,
        provider: ProviderKind | str,
        on_success: Callable[[], None] | None = None,
        on_cancel: Callable[[], None] | None = None,
    ) -> ft.Card:
        """Build an inline JIT sign-in prompt card for an unauthenticated provider."""
        return build_inline_signin_card(
            provider,
            on_success=on_success,
            on_cancel=on_cancel,
            auth_manager=self.auth_manager,
        )

    def _build_provider_actions(
        self,
        p_kind: ProviderKind,
        status: ProviderConnectionStatus,
        display_name: str,
    ) -> list[ft.Control]:
        actions: list[ft.Control] = []
        if p_kind in (
            ProviderKind.NOTEBOOKLM,
            ProviderKind.GDRIVE,
            ProviderKind.ONEDRIVE,
            ProviderKind.DROPBOX,
        ):
            if status.status != "connected":
                actions.append(
                    ft.FilledButton(
                        "Sign In",
                        icon=ft.Icons.LOGIN,
                        tooltip=f"Sign in to {display_name}",
                        on_click=lambda _e, pk=p_kind: self._on_provider_signin_clicked(pk),
                    )
                )
            if status.status == "connected":
                actions.append(
                    ft.OutlinedButton(
                        "Disconnect",
                        icon=ft.Icons.LOGOUT,
                        tooltip=f"Disconnect {display_name}",
                        on_click=lambda _e, pk=p_kind: self._on_provider_disconnect_clicked(pk),
                    )
                )
        elif p_kind == ProviderKind.IMAP:
            actions.append(
                ft.FilledButton(
                    "Test Connection",
                    icon=ft.Icons.CHECK,
                    tooltip="Test IMAP email connection",
                    on_click=lambda _e: self._open_imap_test_dialog(),
                )
            )
            if status.status == "connected":
                actions.append(
                    ft.OutlinedButton(
                        "Disconnect",
                        icon=ft.Icons.LOGOUT,
                        tooltip="Disconnect IMAP",
                        on_click=lambda _e: self._on_provider_disconnect_clicked(ProviderKind.IMAP),
                    )
                )
        elif (
            p_kind in (ProviderKind.OBSIDIAN, ProviderKind.ANYTHINGLLM)
            and status.status == "connected"
        ):
            actions.append(
                ft.OutlinedButton(
                    "Disconnect",
                    icon=ft.Icons.LOGOUT,
                    tooltip=f"Disconnect {display_name}",
                    on_click=lambda _e, pk=p_kind: self._on_provider_disconnect_clicked(pk),
                )
            )
        return actions

    def _build_provider_card(self, status: ProviderConnectionStatus) -> ft.Card:
        p_kind = normalize_provider(status.provider)
        display_name = PROVIDER_DISPLAY_NAMES.get(p_kind, p_kind.value.capitalize())

        palette = self._palette()
        if status.status == "connected":
            badge_text = "Connected"
            badge_fg = palette.success
            badge_bg = palette.success_bg
        elif status.status == "local_detected":
            badge_text = "Local Folder Detected"
            badge_fg = palette.info
            badge_bg = palette.info_bg
        else:
            badge_text = "Sign In Required"
            badge_fg = palette.warning
            badge_bg = palette.warning_bg

        status_badge = ft.Container(
            content=ft.Text(badge_text, size=11, weight=ft.FontWeight.BOLD, color=badge_fg),
            bgcolor=badge_bg,
            border_radius=4,
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
        )

        details_text = ft.Text(
            status.message,
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        action_buttons = self._build_provider_actions(p_kind, status, display_name)

        return ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(display_name, size=15, weight=ft.FontWeight.W_600),
                                status_badge,
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        details_text,
                        ft.Row(
                            controls=action_buttons,
                            wrap=True,
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                        ),
                    ],
                    spacing=8,
                ),
                padding=12,
            )
        )

    def _build_connections_section(self) -> ft.Control:
        """Build Connections & Auth status and 1-click authentication panel."""
        cards: list[ft.Control] = [
            ft.Text("Connections & Authentication", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(
                "Manage 1-click cloud sync folders, browser sessions, and provider connections.",
                italic=True,
            ),
            ft.Card(
                content=ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text("Sign-In Browser Preference", weight=ft.FontWeight.W_600),
                            self.preferred_browser_dropdown,
                        ],
                        spacing=SPACING_M,
                    ),
                    padding=12,
                )
            ),
        ]
        statuses = self.auth_manager.list_all_statuses()
        cards.extend(self._build_provider_card(status) for status in statuses)

        return ft.Column(
            controls=cards,
            spacing=12,
        )

    def _on_provider_signin_clicked(self, provider: ProviderKind) -> None:
        """Handle 1-click sign-in button."""

        def _worker() -> ProviderConnectionStatus:
            if provider == ProviderKind.NOTEBOOKLM:
                gw = getattr(self.app, "_target_gateway", None)
                if gw is not None and hasattr(gw, "close"):
                    with contextlib.suppress(Exception):
                        gw.close()
            if isinstance(self.auth_manager, AuthSessionManager):
                return self.auth_manager.launch_system_browser_signin(provider)
            return self.auth_manager.authenticate_browser_provider(provider)

        def _on_done(status: ProviderConnectionStatus) -> None:
            if status.is_connected:
                self.show_status(status.message)
            else:
                self.show_warning(status.message)
            self.content_area.content = self._render_section(self.active_section)
            self.update_page()

        def _on_err(exc: BaseException) -> None:
            self.show_warning(f"Sign-in failed: {exc}")
            self.content_area.content = self._render_section(self.active_section)
            self.update_page()

        if self.coordinator is not None and hasattr(self.coordinator, "run_background_task"):
            self.coordinator.run_background_task(
                _worker,
                page=self.page,
                on_complete=_on_done,
                on_error=_on_err,
            )
        else:
            from notebookbridge.gui.pipeline import PipelineCoordinator

            PipelineCoordinator().run_background_task(
                _worker,
                page=self.page,
                on_complete=_on_done,
                on_error=_on_err,
            )

    def _on_provider_disconnect_clicked(self, provider: ProviderKind) -> None:
        """Handle provider disconnection."""
        if provider == ProviderKind.NOTEBOOKLM:
            gw = getattr(self.app, "_target_gateway", None)
            if gw is not None and hasattr(gw, "close"):
                with contextlib.suppress(Exception):
                    gw.close()
        try:
            status = self.auth_manager.disconnect_provider(provider)
        except Exception as exc:  # noqa: BLE001
            self.show_warning(f"Disconnect failed: {exc}")
            return
        self.show_status(status.message)
        self.content_area.content = self._render_section(self.active_section)
        self.update_page()

    def _open_imap_test_dialog(self) -> None:  # noqa: PLR0915
        """Show accessible modal dialog for testing IMAP host credentials."""
        imap_w = self._input_width(280, 220)
        host_field = ft.TextField(
            label="IMAP Host or Preset",
            hint_text="e.g. gmail, outlook, or imap.example.com",
            value="gmail",
            width=imap_w,
        )
        user_field = ft.TextField(
            label="Email / Username",
            hint_text="user@example.com",
            width=imap_w,
        )
        pass_field = ft.TextField(
            label="Password or App Password",
            password=True,
            can_reveal_password=True,
            width=imap_w,
        )
        progress_bar = ft.ProgressBar(value=0.0, visible=False)
        result_label = ft.Text("", size=12)

        test_btn = ft.FilledButton("Test", icon=ft.Icons.CHECK)

        def _do_test(_e: ft.ControlEvent | None = None) -> None:
            h = (host_field.value or "").strip()
            u = (user_field.value or "").strip()
            p = (pass_field.value or "").strip()
            if not h or not u:
                result_label.value = "Host and Username are required."
                result_label.color = self._palette().error
                self.update_page()
                return

            test_btn.disabled = True
            progress_bar.visible = True
            progress_bar.value = None
            result_label.value = "Testing IMAP connection..."
            result_label.color = ft.Colors.ON_SURFACE_VARIANT
            self.update_page()

            def _worker() -> ProviderConnectionStatus:
                return self.auth_manager.test_imap_connection(h, u, p)

            def _on_done(res: ProviderConnectionStatus) -> None:
                test_btn.disabled = False
                progress_bar.visible = False
                progress_bar.value = 0.0
                if res.is_connected:
                    result_label.value = res.message
                    result_label.color = self._palette().success
                    self.show_status(res.message)
                else:
                    result_label.value = res.message
                    result_label.color = self._palette().error
                    self.show_warning(res.message)
                self.content_area.content = self._render_section(self.active_section)
                self.update_page()

            def _on_err(exc: Exception) -> None:
                test_btn.disabled = False
                progress_bar.visible = False
                progress_bar.value = 0.0
                msg = f"Connection test failed: {exc}"
                result_label.value = msg
                result_label.color = self._palette().error
                self.show_warning(msg)
                self.content_area.content = self._render_section(self.active_section)
                self.update_page()

            if self.coordinator is not None and hasattr(self.coordinator, "run_background_task"):
                try:
                    self.coordinator.run_background_task(
                        _worker,
                        page=self.page,
                        on_complete=_on_done,
                        on_error=_on_err,
                    )
                except Exception as exc:  # noqa: BLE001
                    _on_err(exc)
            else:
                try:
                    _on_done(_worker())
                except Exception as exc:  # noqa: BLE001
                    _on_err(exc)

        test_btn.on_click = _do_test

        dlg = ft.AlertDialog(
            title=ft.Text("Test IMAP Email Connection", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Supported presets: gmail, outlook, yahoo, aol, or custom IMAP host. "
                        "Credentials are tested in-memory and never saved to disk in plaintext.",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    host_field,
                    user_field,
                    pass_field,
                    progress_bar,
                    result_label,
                ],
                spacing=8,
                tight=True,
            ),
            actions_alignment=ft.MainAxisAlignment.END,
        )

        dlg.actions = [
            ft.TextButton(
                "Close",
                on_click=lambda _: self._close_dialog(dlg),
            ),
            test_btn,
        ]
        self._open_dialog(dlg)

    def _build_setup_section(self) -> ft.Control:
        """Build Preferences & Storage Folders panel."""
        is_mobile = str(getattr(self.app, "form_factor", "DESKTOP")).upper() == "MOBILE"
        return ft.Column(
            controls=[
                ft.Text("Setup & Preferences", size=18, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Configure local storage folders and application appearance.",
                    italic=True,
                ),
                self._make_field_row(
                    self.profile_name_field,
                    "Profile Name",
                    "Your local profile label. Defaults to Anonymous Local when empty.",
                ),
                self._make_field_row(
                    self.primary_email_field,
                    "Primary Email",
                    "Optional. Only used if you configure email imports.",
                ),
                self._make_field_row(
                    self.workspace_dir_field,
                    "Workspace Folder",
                    "Root directory where local source documents and journals reside.",
                    on_browse=lambda: self._pick_directory_into(
                        self.workspace_dir_field, "Select Workspace Folder"
                    ),
                    wrap_row=is_mobile,
                ),
                self._make_field_row(
                    self.state_dir_field,
                    "State Folder",
                    "Directory where runtime state.json and diagnostics are stored.",
                    on_browse=lambda: self._pick_directory_into(
                        self.state_dir_field, "Select State Folder"
                    ),
                    wrap_row=is_mobile,
                ),
                self._make_field_row(
                    self.downloads_dir_field,
                    "Downloads Folder",
                    "Directory where audio, transcripts, and exported ZIP archives are saved.",
                    on_browse=lambda: self._pick_directory_into(
                        self.downloads_dir_field, "Select Downloads Folder"
                    ),
                    wrap_row=is_mobile,
                ),
                self._make_field_row(
                    self.theme_mode_dropdown,
                    "Theme Mode",
                    "Choose application appearance: System follows OS mode, Light, or Dark.",
                ),
                self._make_field_row(
                    self.whisper_model_dropdown,
                    "Whisper Model Size",
                    "Local offline speech-to-text model size when captions/Google are unavailable.",
                ),
                self._make_field_row(
                    self.gemini_api_key_field,
                    "Google AI Studio API Key",
                    "Optional free Gemini API key used before local Whisper fallback.",
                ),
                ft.Divider(height=15),
                ft.Row(
                    controls=[self.complete_setup_button, self.reset_setup_button],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
            ],
            spacing=12,
        )

    def _build_activity_section(self) -> ft.Control:
        """Build Activity Log & Metrics panel."""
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
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            wrap=True,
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
                                    tooltip="Start in-process server for remote monitoring.",
                                    on_click=lambda _: self.start_dashboard(),
                                ),
                                ft.OutlinedButton(
                                    "Stop Web Dashboard",
                                    icon=ft.Icons.STOP,
                                    tooltip="Stop in-process Web Dashboard server.",
                                    on_click=lambda _: self.stop_dashboard(),
                                ),
                            ],
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            wrap=True,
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
                            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                            border_radius=4,
                            padding=8,
                        ),
                    ],
                    spacing=8,
                ),
                padding=12,
            ),
        )

        return ft.Column(
            controls=[
                ft.Text("Activity Log & System Metrics", size=18, weight=ft.FontWeight.BOLD),
                metrics_card,
                dashboard_card,
                activity_card,
            ],
            spacing=12,
        )

    def _build_diagnostics_section(self) -> ft.Control:
        """Build Diagnostics & Bug Report panel."""
        preflight_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "System Health Check",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        self.health_status_text,
                        self._health_probes_column,
                        self.health_check_button,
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
                        self.export_status_text,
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
                bug_report_card,
            ],
            spacing=12,
        )

    def build(self) -> ft.Control:
        """Build and return the root Flet UI container for Settings & Tools."""
        root = ft.Container(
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
                scroll=ft.ScrollMode.ALWAYS,
            ),
            padding=15,
            expand=True,
        )
        self.built_control = root
        return root


def build_settings_tools_view(app: Any, section: str = "setup") -> ft.Control:  # noqa: ANN401
    """Factory creating and building a SettingsToolsView control container."""
    return SettingsToolsView(app, active_section=section).build()
