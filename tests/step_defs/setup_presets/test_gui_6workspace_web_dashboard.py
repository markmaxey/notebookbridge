"""BDD step definitions for Feature 25.1 Universal GUI Use-Case Shell and Live WebDashboard."""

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
from pytest_bdd import given, parsers, scenario, then, when

import notebookbridge.cli as cli_module
from notebookbridge import __version__
from notebookbridge.cli import COMMAND_HANDLERS, build_parser
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.event_hub import EventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.utils.packaging import DEFAULT_SPEC_CONTENT, generate_pyinstaller_spec

if TYPE_CHECKING:
    from collections.abc import Callable

FEATURE_FILE = "../../features/setup_presets/gui_6workspace_web_dashboard.feature"

EXPECTED_PRIMARY_DESTINATIONS = [
    UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
    UseCaseDestination.COMPACT_NOTEBOOK.value,
    UseCaseDestination.MERGE_NOTEBOOKS.value,
]

REQUIRED_LIVE_HIDDENIMPORTS = [
    "notebookbridge.gui.state",
    "notebookbridge.gui.pipeline",
    "notebookbridge.gui.workspaces",
    "notebookbridge.gui.workspaces.setup_presets",
    "notebookbridge.gui.workspaces.sources_discovery",
    "notebookbridge.gui.workspaces.process_targets",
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
        for attr in ("controls", "tabs", "actions", "destinations", "items"):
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


@scenario(
    FEATURE_FILE,
    "Rendering use-case adaptive navigation shell on desktop and mobile form factors",
)
def test_rendering_use_case_adaptive_navigation_shell() -> None:
    """Scenario: Rendering use-case adaptive navigation shell on desktop and mobile form factors."""


def _seeded_config_store(tmp_path: Path) -> AppConfigStore:
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for folder in (ws_dir, state_dir, dl_dir):
        folder.mkdir(parents=True, exist_ok=True)
    store = AppConfigStore(config_path=tmp_path / "config.json")
    store.save(
        AppConfig(
            profile_name="Test Profile",
            default_export_target="disk_only",
            workspace_dir=str(ws_dir),
            state_dir=str(state_dir),
            downloads_dir=str(dl_dir),
            setup_completed=True,
        )
    )
    return store


@given(
    parsers.parse(
        'a NotebookBridgeUniversalApp instance configured for "{form_factor}" form factor'
    )
)
def given_app_for_form_factor(context: dict[str, Any], form_factor: str, tmp_path: Path) -> None:
    context["app"] = NotebookBridgeUniversalApp(
        form_factor=form_factor, config_store=_seeded_config_store(tmp_path)
    )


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
    parsers.parse(
        'the navigation shell should expose "{shell_style}" with 3 primary use cases and '
        "Settings & Tools menu"
    )
)
def then_verify_navigation_shell(context: dict[str, Any], shell_style: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    assert app.get_navigation_style() == shell_style
    assert app.get_view_names() == EXPECTED_PRIMARY_DESTINATIONS

    controls = _walk_controls(page)
    if shell_style == "SIDE_DRAWER":
        rails = [c for c in controls if isinstance(c, ft.NavigationRail)]
        assert len(rails) == 1, "Desktop layout missing ft.NavigationRail"
        rail = rails[0]
        labels = [getattr(dest, "label", "") for dest in rail.destinations]
        assert labels == EXPECTED_PRIMARY_DESTINATIONS

        menus = [
            c
            for c in controls
            if isinstance(c, ft.PopupMenuButton) and c.tooltip == "Settings & Tools"
        ]
        assert len(menus) >= 1, "Desktop layout missing Settings & Tools ft.PopupMenuButton"
    else:
        assert isinstance(page.navigation_bar, ft.NavigationBar)
        labels = [dest.label for dest in page.navigation_bar.destinations]
        assert labels == EXPECTED_PRIMARY_DESTINATIONS
        assert isinstance(page.appbar, ft.AppBar)
        menus = [
            c
            for c in (page.appbar.actions or [])
            if isinstance(c, ft.PopupMenuButton) and c.tooltip == "Settings & Tools"
        ]
        assert len(menus) == 1, "Mobile layout missing Settings & Tools ft.PopupMenuButton"


@when(parsers.parse('the form factor is configured as "{form_factor}" and mounted'))
def when_configure_and_mount_form_factor(
    context: dict[str, Any], form_factor: str, tmp_path: Path
) -> None:
    app = NotebookBridgeUniversalApp(
        form_factor=form_factor, config_store=_seeded_config_store(tmp_path)
    )
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    patch = sess.get_page_patch()
    assert patch is not None
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


# --- Scenario 2 ---


@scenario(
    FEATURE_FILE,
    "Navigating across primary use-case destinations and Settings & Tools views",
)
def test_navigating_across_primary_use_case_destinations() -> None:
    """Scenario: Navigating across primary use-case destinations and Settings & Tools views."""


@given("a mounted NotebookBridgeUniversalApp instance with real Flet control trees")
def given_mounted_universal_app(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP", config_store=_seeded_config_store(tmp_path)
    )
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.target_backend = "Obsidian"
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when(parsers.parse('the user navigates sequentially across "{v1}", "{v2}", "{v3}", and "{v4}"'))
def when_navigate_across_use_case_views(
    context: dict[str, Any],
    v1: str,
    v2: str,
    v3: str,
    v4: str,
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    sess: Session = context["sess"]
    page: ft.Page = context["page"]
    visited_controls: dict[str, list[ft.Control]] = {}
    for view_name in (v1, v2, v3, v4):
        section = "setup" if view_name == UseCaseDestination.SETTINGS_TOOLS.value else None
        app.navigate_to_view(view_name, section)
        assert app.get_active_view_title() == view_name
        assert sess.get_page_patch() is not None
        visited_controls[view_name] = _walk_controls(page)
    context["visited_controls"] = visited_controls


@then('each view should render interactive controls and zero placeholder "View:" stubs')
def then_verify_no_stubs_and_interactive_controls(context: dict[str, Any]) -> None:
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
        assert any(isinstance(c, interactive_types) for c in controls), (
            f"{view_name} missing interactive controls"
        )
        for ctrl in controls:
            for attr in ("value", "label", "content"):
                val = getattr(ctrl, attr, None)
                if isinstance(val, str):
                    assert "View:" not in val, f"{view_name} contains stub text: {val}"


@then(parsers.parse('navigating to retired "{retired_view}" should raise ValueError'))
def then_verify_navigating_to_retired_view_raises(
    context: dict[str, Any], retired_view: str
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    with pytest.raises(ValueError, match="no longer available in the GUI"):
        app.navigate_to_view(retired_view)


# --- Scenario 3 ---


@scenario(
    FEATURE_FILE,
    "Launching WebDashboard via CLI subcommand and Settings & Tools view",
)
def test_launching_webdashboard_via_cli_and_settings_tools() -> None:
    """Scenario: Launching WebDashboard via CLI subcommand and Settings & Tools view."""


@given("the NotebookBridge CLI parser and mounted Settings & Tools view")
def given_cli_parser_and_settings_tools_view(context: dict[str, Any], tmp_path: Path) -> None:
    parser = build_parser()
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP", config_store=_seeded_config_store(tmp_path)
    )
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, "activity")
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

    assert COMMAND_HANDLERS["web-dashboard"](wd_default) == 0
    threading.Event().wait(0.35)
    assert opened_urls == []

    wait_for_browser["enabled"] = True
    opened_event.clear()
    assert COMMAND_HANDLERS["web-dashboard"](wd_default) == 0
    assert opened_urls == ["http://127.0.0.1:8000"]
    assert served_calls[-1] == ("127.0.0.1", 8000)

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
    "clicking the WebDashboard launcher button in Settings & Tools should start or report "
    "the active dashboard URL"
)
def then_click_launch_webdashboard_button(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)
    launch_btn = next(
        c for c in controls if isinstance(c, ft.FilledButton) and c.content == "Start Web Dashboard"
    )
    assert callable(launch_btn.on_click)
    click_handler = cast("Callable[[ft.Event[ft.FilledButton]], Any]", launch_btn.on_click)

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


@scenario(
    FEATURE_FILE,
    "WebDashboard HTML page renders live WebSocket status, metrics, and NotebookBridge version",
)
def test_webdashboard_html_page_renders_status_metrics_and_version() -> None:
    """Scenario: WebDashboard HTML page renders live status, metrics, and version."""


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


@scenario(
    FEATURE_FILE,
    "PyInstaller packaging hiddenimports exclude superseded desktop_app module and "
    "retired audio_studio",
)
def test_pyinstaller_packaging_hiddenimports_exclude_superseded_desktop_app_and_audio_studio() -> (
    None
):
    """Scenario: PyInstaller packaging hiddenimports exclude desktop_app and audio_studio."""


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


@then(
    'hiddenimports should exclude "notebookbridge.gui.desktop_app" and '
    '"notebookbridge.gui.workspaces.audio_studio"'
)
def then_verify_desktop_app_and_audio_studio_excluded(context: dict[str, Any]) -> None:
    for label, spec_text in (
        ("generated_spec", context["generated_spec"]),
        ("default_spec", context["default_spec"]),
        ("repo_spec", context["repo_spec"]),
    ):
        assert "notebookbridge.gui.desktop_app" not in spec_text, (
            f"{label} still contains dead desktop_app hiddenimport"
        )
        assert "notebookbridge.gui.workspaces.audio_studio" not in spec_text, (
            f"{label} still contains retired audio_studio hiddenimport"
        )
        assert "notebooklm" not in spec_text, (
            f"{label} still contains legacy notebooklm path or executable name"
        )
        assert 'name="notebookbridge"' in spec_text, f"{label} missing name='notebookbridge'"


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
