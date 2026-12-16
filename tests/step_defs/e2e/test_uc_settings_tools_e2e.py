"""BDD step definitions for Settings and Tools E2E Lifecycle and Desktop Launch.

Binds:
- tests/features/e2e/uc_settings_tools_e2e.feature
"""

from __future__ import annotations

import argparse
import json
import zipfile
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from pathlib import Path

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import handle_gui
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import (
    PRIMARY_USE_CASE_DESTINATIONS,
    NotebookBridgeUniversalApp,
    run_universal_app,
)
from notebookbridge.gui.views.settings_tools import SettingsToolsView

FEATURE_FILE = "../../features/e2e/uc_settings_tools_e2e.feature"


# ---------------------------------------------------------------------------
# Real in-memory Flet Session / Connection helpers
# ---------------------------------------------------------------------------


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


class HeadlessPageWrapper:
    """Helper attaching a captured dialog list to headless page."""

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.dialog_history: list[ft.AlertDialog] = []
        self.page.show_dialog = self._show_dialog

    def _show_dialog(self, dialog: Any) -> None:
        if isinstance(dialog, ft.AlertDialog):
            self.dialog_history.append(dialog)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection, HeadlessPageWrapper]:
    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    wrapper = HeadlessPageWrapper(page)
    return sess, page, conn, wrapper


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    (
        "Launch standalone native desktop window by default and auto-prompt Setup "
        "when config.json is missing or incomplete"
    ),
)
def test_launch_standalone_native_desktop_window_by_default() -> None:
    """Launch standalone native desktop window by default and auto-prompt Setup."""


@scenario(
    FEATURE_FILE,
    (
        "Complete minimal global setup step-by-step without mandatory email and "
        "land directly on Import, Process, and Export on next launch"
    ),
)
def test_complete_minimal_global_setup_step_by_step() -> None:
    """Complete minimal global setup step-by-step without mandatory email."""


@scenario(
    FEATURE_FILE,
    "Warn user about impact before completing or leaving setup prematurely",
)
def test_warn_user_about_impact_before_leaving_setup() -> None:
    """Warn user about impact before completing or leaving setup prematurely."""


@scenario(
    FEATURE_FILE,
    (
        "Edit preferences, switch active profile via sidebar footer badge, or "
        "Delete and Recreate setup preserving state.json by default"
    ),
)
def test_edit_preferences_switch_profile_or_delete_recreate_setup() -> None:
    """Edit preferences, switch active profile via sidebar badge, or reset setup."""


@scenario(
    FEATURE_FILE,
    (
        "Inspect live activity log, launch WebDashboard, run preflight checks, and "
        "export scrubbed bug report from Settings and Tools"
    ),
)
def test_inspect_activity_log_metrics_diagnostics_and_bug_report() -> None:
    """Inspect activity log, launch WebDashboard, run checks, and export bug report."""


@scenario(
    FEATURE_FILE,
    "Fall back to web mode only on headless environments or explicit --web flag",
)
def test_fall_back_to_web_mode_on_headless_or_web_flag() -> None:
    """Fall back to web mode only on headless environments or explicit --web flag."""


@pytest.fixture
def context() -> dict[str, Any]:
    """Scenario execution state container."""
    return {}


# ---------------------------------------------------------------------------
# Scenario 1 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "no completed config.json exists and flet-desktop is installed with an active desktop display"
)
def given_no_completed_config_and_active_display(
    context: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path = tmp_path / "scenario_1" / "config.json"
    monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(config_path))
    context["config_path"] = config_path


@when('the user launches "notebookbridge-gui"')
def when_user_launches_notebookbridge_gui(context: dict[str, Any]) -> None:
    captured: dict[str, Any] = {}

    def fake_run(target: Any, *_args: Any, **kwargs: Any) -> None:
        captured["target"] = target
        captured["view"] = kwargs.get("view")
        captured["kwargs"] = kwargs

    with (
        patch("notebookbridge.gui.universal_app.should_fallback_to_web_gui", return_value=False),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        # Direct entrypoint for notebookbridge-gui
        run_universal_app(desktop=True, web=False)

    context["captured"] = captured

    # Instantiate real app with the uncompleted store to verify initial view routing
    store = AppConfigStore(context["config_path"])
    assert store.is_setup_complete_and_writable() is False

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, _wrapper = _create_real_flet_session()
    app.main(page)
    context["sess"] = sess
    context["app"] = app


@then(
    "a standalone native desktop window opens directly on Setup and Preferences "
    "inside the single GUI without browser chrome"
)
def then_standalone_desktop_window_opens_setup(context: dict[str, Any]) -> None:
    captured = context["captured"]
    assert captured.get("view") == ft.AppView.FLET_APP
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.active_view == UseCaseDestination.SETTINGS_TOOLS.value
    assert getattr(app, "_active_section", None) == "setup"


# ---------------------------------------------------------------------------
# Scenario 2 Step Definitions
# ---------------------------------------------------------------------------


@given("the user starts in Setup and Preferences")
def given_user_starts_in_setup_preferences(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "scenario_2" / "config.json"
    store = AppConfigStore(config_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, _wrapper = _create_real_flet_session()
    app.main(page)
    assert app.active_view == UseCaseDestination.SETTINGS_TOOLS.value
    assert getattr(app, "_active_section", None) == "setup"

    view = SettingsToolsView(app, active_section="setup")
    view.build()

    context["sess"] = sess
    context["store"] = store
    context["app"] = app
    context["view"] = view
    context["tmp_path"] = tmp_path


@when(
    "the user steps through storage folders (with writable defaults), optional blank "
    "Profile Name or Anonymous Local Profile, and default export target without "
    "entering any email address"
)
def when_user_steps_through_setup(context: dict[str, Any]) -> None:
    view: SettingsToolsView = context["view"]
    tmp_path: Path = context["tmp_path"]

    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    view.workspace_dir_field.value = str(ws_dir)
    view.state_dir_field.value = str(st_dir)
    view.downloads_dir_field.value = str(dl_dir)

    # Optional blank profile name (defaults to Anonymous Local)
    view.profile_name_field.value = ""
    # Zero-PII: email omitted and left blank
    view.primary_email_field.value = ""
    # Default export target
    view.export_target_dropdown.value = "disk_only"

    success = view.complete_setup()
    assert success is True


@then(
    'config.json persists setup completion and subsequent launches open straight onto "Import, '
    'Process & Export"'
)
def then_config_persists_setup_completion(context: dict[str, Any]) -> None:
    store: AppConfigStore = context["store"]
    saved_cfg = store.load()
    assert saved_cfg.setup_completed is True
    assert saved_cfg.primary_email == ""
    assert store.is_setup_complete_and_writable() is True

    # Subsequent launch opens straight onto Import, Process & Export
    subsequent_app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, _wrapper = _create_real_flet_session()
    subsequent_app.main(page)
    context["subsequent_sess"] = sess
    assert subsequent_app.active_view == UseCaseDestination.IMPORT_PROCESS_EXPORT.value


# ---------------------------------------------------------------------------
# Scenario 3 Step Definitions
# ---------------------------------------------------------------------------


@given("incomplete required storage folder configuration in Setup and Preferences")
def given_incomplete_storage_configuration(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "scenario_3" / "config.json"
    store = AppConfigStore(config_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, wrapper = _create_real_flet_session()
    app.main(page)

    view = SettingsToolsView(app, active_section="setup")
    view.build()
    # Incomplete storage path
    view.workspace_dir_field.value = ""

    context["sess"] = sess
    context["store"] = store
    context["app"] = app
    context["view"] = view
    context["wrapper"] = wrapper


@when('the user clicks "Complete Setup" or navigates to a primary use case early')
def when_user_clicks_complete_or_navigates_early(context: dict[str, Any]) -> None:
    view: SettingsToolsView = context["view"]
    app: NotebookBridgeUniversalApp = context["app"]

    # 1. User clicks "Complete Setup"
    complete_result = view.complete_setup()
    context["complete_result"] = complete_result

    # 2. User navigates to a primary use case early
    app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value)
    context["pending_leave_warning"] = app.pending_leave_warning


@then("a confirmation dialog explains the exact impact before proceeding")
def then_confirmation_dialog_explains_impact(context: dict[str, Any]) -> None:
    assert context["complete_result"] is False
    view: SettingsToolsView = context["view"]
    assert view.warning_container.visible is True
    assert "Functional Impact:" in view.warning_text.value
    assert "Incomplete setup will prevent saving session state" in view.warning_text.value
    assert context["pending_leave_warning"] is True

    wrapper: HeadlessPageWrapper = context["wrapper"]
    assert len(wrapper.dialog_history) > 0
    dialog = wrapper.dialog_history[-1]
    assert isinstance(dialog.title, ft.Text)
    assert dialog.title.value == "Incomplete Setup"
    assert isinstance(dialog.content, ft.Text)
    assert "Leaving setup without completing it" in dialog.content.value
    assert "instability or data loss" in dialog.content.value

    # Acknowledging and proceeding via force=True allows navigation
    app: NotebookBridgeUniversalApp = context["app"]
    app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value, force=True)
    assert app.active_view == UseCaseDestination.IMPORT_PROCESS_EXPORT.value


# ---------------------------------------------------------------------------
# Scenario 4 Step Definitions
# ---------------------------------------------------------------------------


@given("a completed config.json with multiple profiles and existing sync history in state.json")
def given_completed_config_with_profiles_and_sync_history(
    context: dict[str, Any], tmp_path: Path
) -> None:
    config_path = tmp_path / "scenario_4" / "config.json"
    ws_dir = tmp_path / "ws_multi"
    st_dir = tmp_path / "st_multi"
    dl_dir = tmp_path / "dl_multi"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    # Existing sync history in state.json
    state_file = st_dir / "state.json"
    sync_data = {
        "sync_runs": [{"run_id": "run-001", "records_synced": 42, "timestamp": 1700000000}],
        "state_version": 1,
    }
    state_file.write_text(json.dumps(sync_data, indent=2), encoding="utf-8")

    # Existing downloaded file
    download_file = dl_dir / "downloaded_audio_transcript.txt"
    download_file.write_text("Preserved downloaded audio transcript content", encoding="utf-8")

    store = AppConfigStore(config_path)
    cfg = AppConfig(
        schema_version=1,
        setup_completed=True,
        profile_name="Primary Team Profile",
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(dl_dir),
        default_export_target="NotebookLM",
    )
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, _wrapper = _create_real_flet_session()
    app.main(page)

    context["sess"] = sess
    context["store"] = store
    context["cfg"] = cfg
    context["state_file"] = state_file
    context["download_file"] = download_file
    context["app"] = app


@when(
    'the user switches profiles or confirms "Delete and Recreate Setup" '
    "without clearing sync history"
)
def when_user_switches_profile_or_deletes_setup(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    # 1. Complete Setup Refreshes Badge Automatically
    view = SettingsToolsView(app, active_section="setup")
    view.build()
    view.profile_name_field.value = "Secondary Research Profile"
    view.export_target_dropdown.value = "Obsidian"
    view.complete_setup()

    assert app._profile_title_text.value == "Secondary Research Profile"  # noqa: SLF001
    assert app._profile_subtitle_text.value == "Obsidian"  # noqa: SLF001

    # 2. Confirms "Delete and Recreate Setup"
    reset_cfg = view.delete_and_recreate_setup()

    # 3. Delete and Recreate Setup also Refreshes Badge
    assert app._profile_title_text.value == "Anonymous Local"  # noqa: SLF001
    assert app._profile_subtitle_text.value == "disk_only"  # noqa: SLF001

    context["view"] = view
    context["reset_cfg"] = reset_cfg


@then(
    "config.json resets and restarts the setup wizard while preserving "
    "existing state.json sync history and downloaded files"
)
def then_config_resets_preserving_history(context: dict[str, Any]) -> None:
    store: AppConfigStore = context["store"]
    state_file: Path = context["state_file"]
    download_file: Path = context["download_file"]
    reset_cfg: AppConfig = context["reset_cfg"]
    view: SettingsToolsView = context["view"]

    # config.json resets setup_completed to False
    loaded_cfg = store.load()
    assert loaded_cfg.setup_completed is False
    assert reset_cfg.setup_completed is False

    # state.json sync history preserved
    assert state_file.exists()
    state_content = json.loads(state_file.read_text(encoding="utf-8"))
    assert state_content["sync_runs"][0]["run_id"] == "run-001"

    # downloaded files preserved
    assert download_file.exists()
    assert download_file.read_text(encoding="utf-8") == (
        "Preserved downloaded audio transcript content"
    )

    # view status text confirms preservation
    assert (
        "Existing state.json and notebooks/ on disk have been preserved" in view.status_text.value
    )


# ---------------------------------------------------------------------------
# Scenario 5 Step Definitions
# ---------------------------------------------------------------------------


@given('the user opens the "Settings & Tools" menu')
def given_user_opens_settings_and_tools_menu(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "scenario_5" / "config.json"
    ws_dir = tmp_path / "ws_tools"
    st_dir = tmp_path / "st_tools"
    dl_dir = tmp_path / "dl_tools"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    store = AppConfigStore(config_path)
    cfg = AppConfig(
        schema_version=1,
        setup_completed=True,
        profile_name="Tools Test Profile",
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(dl_dir),
        default_export_target="disk_only",
    )
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn, _wrapper = _create_real_flet_session()
    app.main(page)

    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, "setup")
    assert app.active_view == UseCaseDestination.SETTINGS_TOOLS.value

    view = SettingsToolsView(app, active_section="setup")
    view.build()

    context["sess"] = sess
    context["app"] = app
    context["view"] = view
    context["store"] = store
    context["dl_dir"] = dl_dir
    context["ws_dir"] = ws_dir


@when("the user opens Activity Log & Metrics or Diagnostics & Bug Report")
def when_user_opens_activity_and_diagnostics(context: dict[str, Any]) -> None:
    view: SettingsToolsView = context["view"]
    app: NotebookBridgeUniversalApp = context["app"]

    # 1. Open Activity Log & Metrics section
    view.set_section("activity")
    assert view.active_section == "activity"

    metrics = view.refresh_metrics()
    context["metrics"] = metrics

    # Start and stop dashboard (mock coordinator server port binding for determinism)
    with patch.object(
        app.coordinator, "start_dashboard_server", return_value="http://127.0.0.1:8555"
    ) as mock_start:
        dash_url = view.start_dashboard()
        assert dash_url == "http://127.0.0.1:8555"
        assert mock_start.called
        assert "http://127.0.0.1:8555" in view.dashboard_status_text.value

    with patch.object(app.coordinator, "stop_dashboard_server") as mock_stop:
        view.stop_dashboard()
        assert mock_stop.called
        assert "Stopped" in view.dashboard_status_text.value

    # 2. Open Diagnostics & Bug Report section
    view.set_section("diagnostics")
    assert view.active_section == "diagnostics"

    health = view.run_preflight_check()
    context["health"] = health

    zip_path = view.export_diagnostic_bundle()
    context["zip_path"] = zip_path

    report_result = view.create_bug_report_action(
        error_message="Simulated user exception for testing",
        traceback_str=(
            "Traceback (most recent call last):\n"
            "  File 'test.py', line 10, in run\n"
            "ValueError: test"
        ),
    )
    context["report_result"] = report_result


@then(
    "live job history, WebDashboard metrics, health checks, sanitized diagnostic "
    "ZIP export, and scrubbed bug reports run cleanly outside the primary use-case sidebar"
)
def then_activity_diagnostics_run_cleanly_outside_sidebar(context: dict[str, Any]) -> None:
    view: SettingsToolsView = context["view"]
    app: NotebookBridgeUniversalApp = context["app"]
    metrics = context["metrics"]
    health = context["health"]
    zip_path: Path = context["zip_path"]
    report_result = context["report_result"]

    # Metrics
    assert metrics.cpu_percent >= 0.0
    assert metrics.ram_usage_mb >= 0.0
    assert "CPU Usage:" in view.cpu_metric_text.value
    assert "RAM Usage:" in view.ram_metric_text.value

    # Live activity log stream
    assert len(view.activity_log_list.controls) > 1

    # Health check
    assert health.is_valid is True
    assert "Environment Healthy:" in view.health_status_text.value

    # Sanitized diagnostic ZIP export
    assert zip_path.exists()
    assert zipfile.is_zipfile(zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()
        assert "system_info.json" in namelist
        info_bytes = zf.read("system_info.json")
        info_json = json.loads(info_bytes.decode("utf-8"))
        assert "platform" in info_json
        assert "version" in info_json

    # Scrubbed bug reports
    report_md, report_url = report_result
    assert "https://github.com/markmaxey/notebookbridge/issues/new" in report_url
    assert "Simulated user exception for testing" in report_md
    assert "Traceback" in report_md

    # Primary use-case sidebar isolation: Settings & Tools is outside primary use-case sidebar
    assert UseCaseDestination.SETTINGS_TOOLS.value not in app._views  # noqa: SLF001
    for primary in PRIMARY_USE_CASE_DESTINATIONS:
        assert primary in app._views  # noqa: SLF001


# ---------------------------------------------------------------------------
# Scenario 6 Step Definitions
# ---------------------------------------------------------------------------


@given('a headless display or explicit "--web" launch option')
def given_headless_display_or_web_option(context: dict[str, Any]) -> None:
    context["headless_checked"] = True


@when('the user starts "notebookbridge gui"')
def when_user_starts_notebookbridge_gui(context: dict[str, Any]) -> None:
    captured_runs: list[dict[str, Any]] = []

    def fake_run(target: Any, *_args: Any, **kwargs: Any) -> None:
        captured_runs.append(
            {
                "target": target,
                "view": kwargs.get("view"),
                "kwargs": kwargs,
            }
        )

    # Case 1: Headless display auto-fallback
    with (
        patch("notebookbridge.gui.universal_app.should_fallback_to_web_gui", return_value=True),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        run_universal_app(desktop=True, web=False, open_browser=True)

    # Case 2: Explicit --web option
    with (
        patch("notebookbridge.gui.universal_app.should_fallback_to_web_gui", return_value=False),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        run_universal_app(desktop=True, web=True, open_browser=False)

    # Case 3: CLI handle_gui with --web
    args = argparse.Namespace(
        mobile=False,
        web=True,
        host="127.0.0.1",
        port=8550,
        no_browser=True,
        smoke_check=False,
        desktop_smoke_timeout=None,
    )
    with (
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        code = handle_gui(args)
        assert code == 0

    # Case 4: Native desktop environment (non-headless, flet-desktop installed)
    with (
        patch("notebookbridge.gui.universal_app.should_fallback_to_web_gui", return_value=False),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        run_universal_app(desktop=True, web=False)

    context["captured_runs"] = captured_runs


@then("web fallback launches cleanly while desktop environments remain standalone native windows")
def then_web_fallback_launches_cleanly(context: dict[str, Any]) -> None:
    runs: list[dict[str, Any]] = context["captured_runs"]
    assert len(runs) >= 4

    # Run 0 (headless fallback): web browser view
    assert runs[0]["view"] == ft.AppView.WEB_BROWSER

    # Run 1 (explicit web, open_browser=False): flet app web view
    assert runs[1]["view"] == ft.AppView.FLET_APP_WEB

    # Run 2 (CLI handle_gui with --web and no_browser=True): flet app web view
    assert runs[2]["view"] == ft.AppView.FLET_APP_WEB

    # Run 3 (native desktop with active display and flet-desktop): standalone FLET_APP
    assert runs[3]["view"] == ft.AppView.FLET_APP
