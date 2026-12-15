"""BDD step definitions for Feature 25.1 Universal GUI 6-Workspace Shell and Live WebDashboard."""

from __future__ import annotations

import importlib
import inspect
import ipaddress
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import httpx
import pytest
from fastapi.testclient import TestClient
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, parsers, scenarios, then, when

import notebookbridge.cli as cli_module
from notebookbridge import __version__
from notebookbridge.cli import COMMAND_HANDLERS, build_parser
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.event_hub import EventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.utils.packaging import DEFAULT_SPEC_CONTENT, generate_pyinstaller_spec

if TYPE_CHECKING:
    from collections.abc import Callable

scenarios("../../features/setup_presets/gui_6workspace_web_dashboard.feature")

EXPECTED_CANONICAL_WORKSPACES = [
    WorkspaceName.SETUP_PRESETS.value,
    WorkspaceName.SOURCES_DISCOVERY.value,
    WorkspaceName.PROCESS_TARGETS.value,
    WorkspaceName.AUDIO_STUDIO.value,
    WorkspaceName.MONITOR_EXTRACT.value,
    WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value,
]

REQUIRED_LIVE_HIDDENIMPORTS = [
    "notebookbridge.gui.state",
    "notebookbridge.gui.pipeline",
    "notebookbridge.gui.workspaces",
    "notebookbridge.gui.workspaces.setup_presets",
    "notebookbridge.gui.workspaces.sources_discovery",
    "notebookbridge.gui.workspaces.process_targets",
    "notebookbridge.gui.workspaces.audio_studio",
    "notebookbridge.gui.workspaces.monitor_extract",
    "notebookbridge.gui.workspaces.state_diagnostics",
    "notebookbridge.gui.universal_app",
    "notebookbridge.gui.web_dashboard",
    "notebookbridge.gui.bookmark_wizard",
    "notebookbridge.gui.desktop_installer",
    "notebookbridge.adapters.web",
    "notebookbridge.adapters.web.routers",
    "notebookbridge.adapters.web.routers.ws",
    "notebookbridge.adapters.web.routers.metrics",
    "notebookbridge.presets",
    "notebookbridge.packaging",
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "flet_web",
]


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a Flet control tree without mocks."""
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


@pytest.fixture(autouse=True)
def _isolate_playwright_user_data_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Isolate NOTEBOOKLM_USER_DATA_DIR to an empty temp directory in offline Tier 1 tests."""
    isolated_dir = tmp_path / "empty_playwright_profile"
    isolated_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(isolated_dir))


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# --- Scenario 1 ---


@given(
    parsers.parse(
        'a NotebookBridgeUniversalApp instance configured for "{form_factor}" form factor'
    )
)
def given_app_for_form_factor(context: dict[str, Any], form_factor: str) -> None:
    context["app"] = NotebookBridgeUniversalApp(form_factor=form_factor)


@when("the Flet page layout is mounted on a real control tree")
def when_mount_flet_layout(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    patch = sess.get_page_patch()
    assert patch is not None
    context["sess"] = sess
    context["page"] = page


@then(
    parsers.parse('the navigation shell should expose "{shell_style}" with 6 canonical workspaces')
)
def then_verify_navigation_shell(context: dict[str, Any], shell_style: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    assert app.get_navigation_style() == shell_style
    assert app.get_view_names() == EXPECTED_CANONICAL_WORKSPACES
    if shell_style == "SIDE_DRAWER":
        assert isinstance(page.drawer, ft.NavigationDrawer)
        labels = [
            getattr(dest, "label", "")
            for dest in page.drawer.controls
            if isinstance(dest, ft.NavigationDrawerDestination)
        ]
        assert labels == EXPECTED_CANONICAL_WORKSPACES
        assert isinstance(page.appbar, ft.AppBar)
        assert isinstance(page.appbar.leading, ft.IconButton)
        assert page.appbar.leading.icon == ft.Icons.MENU
        assert page.appbar.leading.tooltip == "Open Navigation"
        assert callable(page.appbar.leading.on_click)
    else:
        assert isinstance(page.navigation_bar, ft.NavigationBar)
        labels = [dest.label for dest in page.navigation_bar.destinations]
        assert labels == EXPECTED_CANONICAL_WORKSPACES


@when(parsers.parse('the form factor is configured as "{form_factor}" and mounted'))
def when_configure_and_mount_form_factor(context: dict[str, Any], form_factor: str) -> None:
    app = NotebookBridgeUniversalApp(form_factor=form_factor)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    patch = sess.get_page_patch()
    assert patch is not None
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


# --- Scenario 2 ---


@given("a mounted NotebookBridgeUniversalApp instance with real Flet control trees")
def given_mounted_universal_app(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.target_backend = "Obsidian"
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when(
    parsers.parse(
        'the user navigates sequentially across "{w1}", "{w2}", "{w3}", "{w4}", "{w5}", and "{w6}"'
    )
)
def when_navigate_across_all_workspaces(
    context: dict[str, Any],
    w1: str,
    w2: str,
    w3: str,
    w4: str,
    w5: str,
    w6: str,
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    sess: Session = context["sess"]
    page: ft.Page = context["page"]
    visited_controls: dict[str, list[ft.Control]] = {}
    for view_name in (w1, w2, w3, w4, w5, w6):
        app.navigate_to_view(view_name)
        assert app.get_active_view_title() == view_name
        assert sess.get_page_patch() is not None
        visited_controls[view_name] = _walk_controls(page)
    context["visited_controls"] = visited_controls


def _click_button_by_label(controls: list[ft.Control], label: str) -> bool:
    for ctrl in controls:
        if (
            isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
            and ctrl.content == label
            and callable(ctrl.on_click)
        ):
            handler = cast("Callable[[ft.Event[Any]], Any]", ctrl.on_click)
            handler(ft.Event(name="click", control=ctrl))
            return True
    return False


@then('each workspace should render interactive controls and zero placeholder "View:" stubs')
def then_verify_no_stubs_and_interactive_controls(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    visited_controls: dict[str, list[ft.Control]] = context["visited_controls"]
    interactive_types = (
        ft.FilledButton,
        ft.OutlinedButton,
        ft.TextButton,
        ft.IconButton,
        ft.TextField,
        ft.Dropdown,
        ft.Checkbox,
        ft.Switch,
    )
    for view_name, controls in visited_controls.items():
        assert any(isinstance(c, ft.Tabs) for c in controls), f"{view_name} missing ft.Tabs"
        assert any(isinstance(c, ft.TabBar) for c in controls), f"{view_name} missing ft.TabBar"
        assert any(isinstance(c, ft.TabBarView) for c in controls), (
            f"{view_name} missing ft.TabBarView"
        )
        assert any(isinstance(c, interactive_types) for c in controls), (
            f"{view_name} missing interactive controls"
        )
        for ctrl in controls:
            for attr in ("value", "label", "content"):
                val = getattr(ctrl, attr, None)
                if isinstance(val, str):
                    assert "View:" not in val, f"{view_name} contains stub text: {val}"

    # Verify interactive callbacks across all workspaces operate cleanly on real state
    assert _click_button_by_label(
        visited_controls[WorkspaceName.SETUP_PRESETS.value], "1-Click Zero-PII Config"
    )
    assert app.workspace_state.active_profile is not None
    assert _click_button_by_label(
        visited_controls[WorkspaceName.SETUP_PRESETS.value], "Activate Account Profile"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.PROCESS_TARGETS.value], "Preview Compaction"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.PROCESS_TARGETS.value], "Execute Sync Pipeline"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.AUDIO_STUDIO.value], "Generate Audio Overview"
    )
    assert app.workspace_state.last_error is not None
    assert _click_button_by_label(
        visited_controls[WorkspaceName.MONITOR_EXTRACT.value], "Execute Ingestion Job"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.MONITOR_EXTRACT.value], "Purge Checkpoint"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.MONITOR_EXTRACT.value], "Extract Notebook to Markdown"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value], "Retry Failed Entries"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value], "Run Preflight Check"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value], "Report Bug on GitHub"
    )
    assert _click_button_by_label(
        visited_controls[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value], "View Help"
    )
    page: ft.Page = context["page"]
    page.pop_dialog()


# --- Scenario 3 ---


@given("the NotebookBridge CLI parser and mounted Monitor & Extract workspace")
def given_cli_parser_and_monitor_workspace(context: dict[str, Any]) -> None:
    parser = build_parser()
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.MONITOR_EXTRACT.value)
    assert sess.get_page_patch() is not None
    context["parser"] = parser
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when('inspecting CLI subcommands for "web-dashboard" and "gui" web flags')
def when_inspect_cli_subcommands(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["web_dashboard_default_args"] = parser.parse_args(["web-dashboard"])
    context["web_dashboard_custom_args"] = parser.parse_args(
        ["web-dashboard", "--host", "127.0.0.2", "--port", "9001", "--no-browser"]
    )
    context["gui_default_args"] = parser.parse_args(["gui"])
    context["gui_web_args"] = parser.parse_args(
        ["gui", "--web", "--no-browser", "--host", "127.0.0.2", "--port", "8551"]
    )


@then('the CLI parser should accept "web-dashboard" with host and port options and "gui --web"')
def then_verify_cli_parser_flags(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    wd_default = context["web_dashboard_default_args"]
    assert wd_default.command == "web-dashboard"
    assert wd_default.host == "127.0.0.1"
    assert wd_default.port == 8000
    assert wd_default.no_browser is False

    wd_custom = context["web_dashboard_custom_args"]
    assert wd_custom.command == "web-dashboard"
    assert wd_custom.host == "127.0.0.2"
    assert wd_custom.port == 9001
    assert wd_custom.no_browser is True

    gui_default = context["gui_default_args"]
    assert gui_default.command == "gui"
    assert gui_default.mobile is False
    assert gui_default.web is False
    assert gui_default.no_browser is False
    assert gui_default.host == "127.0.0.1"
    assert gui_default.port == 8550

    gui_web = context["gui_web_args"]
    assert gui_web.command == "gui"
    assert gui_web.web is True
    assert gui_web.no_browser is True
    assert gui_web.host == "127.0.0.2"
    assert gui_web.port == 8551

    assert "web-dashboard" in COMMAND_HANDLERS
    assert "gui" in COMMAND_HANDLERS

    cli_source = inspect.getsource(cli_module)
    assert "from notebookbridge.gui" not in cli_source

    # Verify handler dispatch wiring and lazy imports without launching blocking servers
    opened_urls: list[str] = []
    served_calls: list[tuple[str, int]] = []
    universal_calls: list[dict[str, Any]] = []
    lazy_imports: list[str] = []
    opened_event = threading.Event()
    wait_for_browser = {"enabled": False}

    real_import_module = importlib.import_module

    def _spy_import_module(name: str, package: str | None = None) -> Any:
        lazy_imports.append(name)
        return real_import_module(name, package)

    def _fake_open(url: str) -> bool:
        opened_urls.append(url)
        opened_event.set()
        return True

    def _fake_serve(host: str = "127.0.0.1", port: int = 8000) -> None:
        served_calls.append((host, port))
        if wait_for_browser["enabled"]:
            assert opened_event.wait(timeout=2.0)

    monkeypatch.setattr(importlib, "import_module", _spy_import_module)
    monkeypatch.setattr("webbrowser.open", _fake_open)
    monkeypatch.setattr("notebookbridge.gui.web_dashboard.serve_web_dashboard", _fake_serve)
    monkeypatch.setattr(
        "notebookbridge.gui.universal_app.run_universal_app",
        lambda desktop=True, *, web=False, host="127.0.0.1", port=8550, open_browser=True: (
            universal_calls.append(
                {
                    "desktop": desktop,
                    "web": web,
                    "host": host,
                    "port": port,
                    "open_browser": open_browser,
                }
            )
        ),
    )

    assert COMMAND_HANDLERS["web-dashboard"](wd_custom) == 0
    assert opened_urls == []
    assert served_calls == [("127.0.0.2", 9001)]

    # Fast server exit cancels the 0.3s browser timer before firing
    assert COMMAND_HANDLERS["web-dashboard"](wd_default) == 0
    threading.Event().wait(0.35)
    assert opened_urls == []

    # Blocking server allows the daemon Timer to open the browser URL
    wait_for_browser["enabled"] = True
    opened_event.clear()
    assert COMMAND_HANDLERS["web-dashboard"](wd_default) == 0
    assert opened_urls == ["http://127.0.0.1:8000"]
    assert served_calls[-1] == ("127.0.0.1", 8000)

    # Wildcard 0.0.0.0 bind host maps to 127.0.0.1 in browser URL
    wildcard_host = str(ipaddress.IPv4Address(0))
    wd_wildcard = context["parser"].parse_args(
        ["web-dashboard", "--host", wildcard_host, "--port", "8123"]
    )
    opened_event.clear()
    assert COMMAND_HANDLERS["web-dashboard"](wd_wildcard) == 0
    assert opened_urls[-1] == "http://127.0.0.1:8123"
    assert served_calls[-1] == (wildcard_host, 8123)

    assert COMMAND_HANDLERS["gui"](gui_web) == 0
    assert universal_calls == [
        {
            "desktop": True,
            "web": True,
            "host": "127.0.0.2",
            "port": 8551,
            "open_browser": False,
        }
    ]
    assert "notebookbridge.gui.web_dashboard" in lazy_imports
    assert "notebookbridge.gui.universal_app" in lazy_imports


@then(
    "clicking the WebDashboard launcher button in Monitor & Extract should start or report "
    "the active dashboard URL"
)
def then_click_launch_webdashboard_button(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)
    launch_btn = next(
        c
        for c in controls
        if isinstance(c, ft.OutlinedButton) and c.content == "Launch WebDashboard"
    )
    assert callable(launch_btn.on_click)
    click_handler = cast("Callable[[ft.Event[ft.OutlinedButton]], Any]", launch_btn.on_click)

    try:
        click_handler(ft.Event(name="click", control=launch_btn))
        assert app.coordinator.dashboard_url is not None
        assert app.coordinator.dashboard_url.startswith("http://127.0.0.1:")
        assert not app.coordinator.dashboard_url.endswith(":0")

        resp = httpx.get(f"{app.coordinator.dashboard_url}/health", timeout=3.0)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

        updated_controls = _walk_controls(page)
        assert any(
            isinstance(c, ft.Text)
            and isinstance(c.value, str)
            and app.coordinator.dashboard_url in c.value
            for c in updated_controls
        )
    finally:
        app.coordinator.shutdown()

    assert app.coordinator.dashboard_url is None


# --- Scenario 4 ---


@given("a running WebDashboard ASGI application with EventHub and SystemMetricsCollector")
def given_running_web_dashboard(context: dict[str, Any]) -> None:
    hub = EventHub()
    collector = SystemMetricsCollector()
    dashboard = WebDashboard(event_hub=hub, metrics_collector=collector)
    context["client"] = TestClient(dashboard.app)


@when('requesting "GET" "/" and "GET" "/api/v1/status"')
def when_request_dashboard_html_and_status(context: dict[str, Any]) -> None:
    client: TestClient = context["client"]
    context["html_response"] = client.get("/")
    context["status_response"] = client.get("/api/v1/status")


@then(
    'the HTML response should contain "NotebookBridge Web Dashboard", the live package version, '
    'and WebSocket scripts for "/ws/status" and "/ws/metrics"'
)
def then_verify_dashboard_html_and_status(context: dict[str, Any]) -> None:
    html_resp = context["html_response"]
    status_resp = context["status_response"]
    assert html_resp.status_code == 200
    assert status_resp.status_code == 200

    status_json = status_resp.json()
    assert status_json["status"] == "ok"
    assert status_json["version"] == __version__

    body = html_resp.text
    assert "NotebookBridge Web Dashboard" in body
    assert f"v{__version__}" in body
    assert "/ws/status" in body
    assert "/ws/metrics" in body
    assert "/api/v1/events/emit" in body


# --- Scenario 5 ---


@given("the PyInstaller spec generator in packaging utilities and repository spec file")
def given_pyinstaller_spec_sources(context: dict[str, Any], tmp_path: Path) -> None:
    context["tmp_spec_path"] = tmp_path / "notebookbridge.spec"
    context["repo_spec_path"] = Path("packaging/notebookbridge.spec")


@when("generating the PyInstaller spec content")
def when_generate_pyinstaller_spec(context: dict[str, Any]) -> None:
    generated_spec = generate_pyinstaller_spec(output_path=str(context["tmp_spec_path"]))
    repo_spec = context["repo_spec_path"].read_text(encoding="utf-8")
    context["generated_spec"] = generated_spec
    context["default_spec"] = DEFAULT_SPEC_CONTENT
    context["repo_spec"] = repo_spec


@then('hiddenimports should exclude "notebookbridge.gui.desktop_app"')
def then_verify_desktop_app_excluded(context: dict[str, Any]) -> None:
    for label, spec_text in (
        ("generated_spec", context["generated_spec"]),
        ("default_spec", context["default_spec"]),
        ("repo_spec", context["repo_spec"]),
    ):
        assert "notebookbridge.gui.desktop_app" not in spec_text, (
            f"{label} still contains dead desktop_app hiddenimport"
        )
        assert "notebooklm" not in spec_text, (
            f"{label} still contains legacy notebooklm path or executable name"
        )
        assert 'name="notebookbridge"' in spec_text, f"{label} missing name='notebookbridge'"
        assert 'collect_data_files("flet")' in spec_text, (
            f"{label} missing collect_data_files('flet')"
        )
        assert 'collect_data_files("flet_web")' in spec_text, (
            f"{label} missing collect_data_files('flet_web')"
        )
        assert "datas=flet_datas + flet_web_datas" in spec_text, (
            f"{label} missing datas=flet_datas + flet_web_datas"
        )


@then(
    'hiddenimports should include "notebookbridge.gui.universal_app", '
    '"notebookbridge.gui.web_dashboard", "uvicorn", and "flet_web"'
)
def then_verify_live_hiddenimports_included(context: dict[str, Any]) -> None:
    for label, spec_text in (
        ("generated_spec", context["generated_spec"]),
        ("repo_spec", context["repo_spec"]),
    ):
        for module_name in REQUIRED_LIVE_HIDDENIMPORTS:
            assert f'"{module_name}"' in spec_text, f"{label} missing hiddenimport {module_name}"
