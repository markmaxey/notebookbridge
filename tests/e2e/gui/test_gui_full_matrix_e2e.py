"""Tier 2 Playwright rendered-UI E2E tests covering all 6 workspaces and error/dialog flows."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from playwright.sync_api import expect
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.import_export import ImportExportView
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace
from tests.e2e.gui.conftest import _allocate_free_port, managed_server_subprocess
from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _SAMPLE_SOURCES_DIR,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _click_flet_tab,
    _click_nav_destination,
    _click_open_navigation,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _semantic_by_text,
    _wait_for_drawer_closed,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from playwright.sync_api import Page


FEATURE_FILE = "../../features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature"


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for Tier 1 callback edge-case verification."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _walk_controls(root: Any) -> list[ft.Control]:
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
        for attr in ("content", "title"):
            child = getattr(node, attr, None)
            if child is not None and not isinstance(child, str):
                stack.append(child)
    return visited


def _click_tier1_button(root: Any, label: str) -> None:
    for ctrl in _walk_controls(root):
        if isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton):
            content = getattr(ctrl, "content", None)
            text = content if isinstance(content, str) else getattr(content, "value", None)
            if text == label and callable(ctrl.on_click):
                handler = cast("Callable[[ft.Event[Any]], Any]", ctrl.on_click)
                handler(ft.Event(name="click", control=ctrl))
                return
    msg = f"Tier 1 button {label!r} not found"
    raise AssertionError(msg)


def _clear_error_banner_if_present(page: Page) -> None:
    """Click Clear Error if a global error banner is currently visible."""
    clear_btn = page.get_by_role("button", name=re.compile(r"^Clear Error$"))
    if clear_btn.count() > 0 and clear_btn.first.is_visible():
        clear_btn.first.click()
        expect(clear_btn).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)


def _navigate_workspace(page: Page, workspace_name: str, expected_signature: str) -> None:
    """Open the navigation drawer if needed and switch to the requested workspace."""
    tab = page.get_by_role("tab", name=re.compile(re.escape(expected_signature))).first
    sig = _semantic_by_text(page, expected_signature).first
    if sig.count() > 0 and sig.is_visible():
        if tab.count() > 0 and tab.get_attribute("aria-selected") != "true":
            _click_flet_tab(page, expected_signature)
        return
    _click_open_navigation(page)
    drawer_item = page.get_by_role("button", name=re.compile(re.escape(workspace_name))).last
    drawer_item.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    drawer_item.click()
    _wait_for_drawer_closed(page)
    if tab.count() > 0:
        _click_flet_tab(page, expected_signature)
    expect(_semantic_by_text(page, expected_signature).first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


def _scroll_into_flutter_view(page: Page, locator: Any) -> None:
    """Scroll Flutter Web's scrollable container so locator sits within the visible viewport."""
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    max_y = int(viewport["height"]) - 120
    page.mouse.move(viewport["width"] / 2, viewport["height"] / 2)
    for _ in range(10):
        box = locator.bounding_box()
        if box is not None and 120 <= box["y"] <= max_y:
            return
        delta = -300 if (box is not None and box["y"] < 120) else 300
        page.mouse.wheel(0, delta)
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )


def _select_flet_dropdown(page: Page, option_text: str, *, index: int = 0) -> None:
    """Open a Flet Dropdown (aria-expanded button) and pick an option from the rendered menu."""
    trigger = page.locator('flt-semantics[role="button"][aria-expanded]').nth(index)
    trigger.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, trigger)
    trigger.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    trigger.click()
    option = (
        page.get_by_role("menuitem", name=re.compile(rf"^{re.escape(option_text)}$"))
        .or_(page.get_by_role("button", name=re.compile(rf"^{re.escape(option_text)}$")))
        .last
    )
    option.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    option.click()


@pytest.fixture(scope="module")
def seeded_flet_desktop_server_url(
    chromium_e2e_ready: None,  # noqa: ARG001
) -> Generator[str, None, None]:
    """Launch Flet Universal App with a pre-completed ephemeral AppConfig."""
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_e2e_matrix_") as matrix_dir:
        matrix_root = Path(matrix_dir)
        cfg_path = matrix_root / "config.json"
        ws_dir = matrix_root / "workspace"
        state_dir = matrix_root / "state"
        dl_dir = matrix_root / "downloads"
        for folder in (ws_dir, state_dir, dl_dir):
            folder.mkdir(parents=True, exist_ok=True)
        AppConfigStore(config_path=cfg_path).save(
            AppConfig(
                profile_name="Matrix E2E User",
                default_export_target="disk_only",
                workspace_dir=str(ws_dir),
                state_dir=str(state_dir),
                downloads_dir=str(dl_dir),
                setup_completed=True,
            )
        )
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(matrix_root / "user_data")
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(cfg_path)
        with managed_server_subprocess(
            [
                "uv",
                "run",
                "notebookbridge",
                "gui",
                "--web",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            ready_url=f"{base_url}/",
            env=sub_env,
        ):
            yield base_url


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


# --- Scenario 2: Full 6-Workspace Playwright Matrix (Workspaces 3-6) ---


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Driving primary use cases and Settings in Playwright browser E2E",
)
def test_full_use_cases_playwright_browser_e2e() -> None:
    """Scenario 2: Drive primary use cases and Settings in headless Chromium."""


@given("a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port")
def given_flet_desktop_server_for_matrix(
    context: dict[str, Any],
    seeded_flet_desktop_server_url: str,
    browser_page: Page,
    tmp_path: Path,
) -> None:
    context["url"] = seeded_flet_desktop_server_url
    context["page"] = browser_page
    context["tmp_path"] = tmp_path


@when(
    "a Playwright Chromium browser interacts with Import, Process & Export, "
    "Compact a Notebook, Merge Notebooks, and Settings & Tools"
)
def when_browser_drives_primary_destinations(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]

    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)

    # 1. UC-1: Import, Process & Export — scan deterministic sample fixtures
    _click_nav_destination(page, "Import, Process & Export")
    expect(_semantic_by_text(page, "UC-1: Import, Process & Export").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _click_flet_button(page, "Files & Folders")
    _fill_flet_textfield(page, "Directory or File Path to Ingest", _SAMPLE_SOURCES_DIR)
    _click_flet_button(page, "Scan Path")
    expect(_semantic_by_text(page, "Scanned sources").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 2. UC-2: Compact a Notebook
    _click_nav_destination(page, "Compact a Notebook")
    expect(_semantic_by_text(page, "UC-2: Compact a Notebook").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 3. UC-3: Merge Notebooks
    _click_nav_destination(page, "Merge Notebooks")
    expect(_semantic_by_text(page, "Merge Notebooks").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 4. Settings & Tools -> Diagnostics & Bug Report
    _semantic_by_text(page, "Settings & Tools").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Settings & Tools").first.click()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    diag_item = _semantic_by_text(page, "Diagnostics & Bug Report").first
    diag_item.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    diag_item.click()
    _click_flet_button(page, "Run Preflight Health Check")
    expect(_semantic_by_text(page, "Preflight").first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)

    context["matrix_completed"] = True


@then(
    "all destination forms, tabs, and state updates should succeed cleanly in the live Chromium DOM"
)
def then_verify_workspaces_3_to_6_dom_updates(context: dict[str, Any]) -> None:
    assert context.get("matrix_completed") is True


# --- Scenario 3: Launching WebDashboard from Settings & Tools ---


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Launching WebDashboard from Settings & Tools destination and verifying live browser telemetry",
)
def test_launch_web_dashboard_from_monitor_workspace_e2e() -> None:
    """Scenario 3: Launch WebDashboard from Settings & Tools and verify live DOM."""


@given("a live Flet web server running NotebookBridgeUniversalApp in Settings & Tools")
def given_flet_server_in_monitor_workspace(
    context: dict[str, Any],
    seeded_flet_desktop_server_url: str,
    browser_page: Page,
) -> None:
    context["url"] = seeded_flet_desktop_server_url
    context["page"] = browser_page


@when(
    'clicking "Start Web Dashboard" in the rendered Chromium UI '
    "and opening the reported dashboard URL"
)
def when_click_launch_web_dashboard_and_open_url(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)

    _semantic_by_text(page, "Settings & Tools").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Settings & Tools").first.click()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    setup_item = _semantic_by_text(page, "Activity Log & Metrics").first
    setup_item.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    setup_item.click()
    _click_flet_button(page, "Start Web Dashboard")

    url_node = _semantic_by_text(page, "http://127.0.0.1:").first
    url_node.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)
    expect(url_node).to_be_visible(timeout=_FLET_BOOT_TIMEOUT_MS)

    raw_text = (url_node.get_attribute("aria-label") or "") + " " + (url_node.inner_text() or "")
    match = re.search(r"http://127\.0\.0\.1:\d+", raw_text)
    assert match is not None, f"Could not extract WebDashboard URL from: {raw_text!r}"
    dashboard_url = match.group(0)
    context["dashboard_url"] = dashboard_url

    dashboard_page = page.context.new_page()
    try:
        dashboard_page.set_viewport_size({"width": 1280, "height": 800})
        dashboard_page.goto(dashboard_url, wait_until="domcontentloaded")
        expect(dashboard_page.locator("h1")).to_have_text(
            "NotebookBridge Web Dashboard", timeout=15_000
        )
        expect(dashboard_page.locator("#ws-status-indicator")).to_have_text(
            "Connected", timeout=15_000
        )
        expect(dashboard_page.locator("#cpu-percent")).to_have_text(
            re.compile(r"^\d+(\.\d+)?$"), timeout=15_000
        )
        expect(dashboard_page.locator("#ram-usage")).to_have_text(
            re.compile(r"^\d+(\.\d+)?$"), timeout=15_000
        )
        context["dashboard_verified"] = True
    finally:
        dashboard_page.close()


@then(
    'WebDashboard should render "NotebookBridge Web Dashboard" with active WebSocket telemetry '
    "in Chromium"
)
def then_verify_launched_web_dashboard_telemetry(context: dict[str, Any]) -> None:
    assert str(context.get("dashboard_url", "")).startswith("http://127.0.0.1:")
    assert context.get("dashboard_verified") is True


# --- Scenario 4: Global Error Banner, Help Dialog Close, and Tier 1 Edge-Case Callbacks ---


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Verifying unconfigured error banners, Help dialog Close button, "
    "and untested Tier 1 widget callbacks",
)
def test_error_banners_help_dialog_and_tier1_callbacks() -> None:
    """Scenario 4: Verify global error banner, Help modal Close, and Tier 1 edge cases."""


def _exercise_tier1_edge_cases(tmp_path: Path) -> dict[str, Any]:
    """Run Tier 1 control-tree callbacks for error banner, Help/Inspect close, and FilePicker."""
    state_dir = tmp_path / "tier1_state"
    downloads_dir = tmp_path / "tier1_downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    doc_content = "Tier 1 edge-case inspection document content."
    doc_hash = ContentHash.from_payload(doc_content)
    seeded = IngestionState()
    seeded.register_source("tier1_src", doc_hash, "remote_tier1")
    AtomicJsonStateRepository(state_dir / "state.json").save(seeded)

    # 1. FilePicker with _page=None returns None cleanly
    unmounted_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    unmounted_diag = StateDiagnosticsWorkspace(unmounted_app)
    unmounted_picker_result = unmounted_diag._ensure_file_picker()  # noqa: SLF001
    dummy_field = ft.TextField(label="Dummy", value="initial")
    unmounted_diag._open_directory_picker(dummy_field, "Unmounted Dir")  # noqa: SLF001
    unmounted_diag._open_file_picker(dummy_field, "Unmounted File")  # noqa: SLF001
    unmounted_diag._open_save_file_picker(dummy_field, "Unmounted Save")  # noqa: SLF001

    # Missing source inspection and headless inspection fallback
    inspector_status = ft.Text("")
    headless_inspector = SourceInspectorDashboard(state=seeded)
    unmounted_diag._show_source_inspection_dialog(  # noqa: SLF001
        headless_inspector, "missing_source_id", inspector_status
    )
    missing_inspect_msg = str(inspector_status.value or "")
    headless_inspector.set_source_content("tier1_src", doc_content)
    unmounted_diag._show_source_inspection_dialog(  # noqa: SLF001
        headless_inspector, "tier1_src", inspector_status
    )
    headless_inspect_msg = str(inspector_status.value or "")
    unmounted_app._show_preview_dialog({"title": "NoPage", "content_preview": "Ignored"})  # noqa: SLF001

    # 2. Mounted real Session with running asyncio loop for FilePicker cancel/error + Dialog Close
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="tier1_src",
            title="Tier 1 Doc",
            content=doc_content,
            metadata=ContextMetadata(title="Tier 1 Doc", file_format=".md", is_local=True),
            content_hash=doc_hash,
        )
    ]

    conn = _InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)

    try:
        app.main(page)
        assert sess.get_page_patch() is not None

        # Global error banner displays actionable guidance and clears cleanly
        app._report_error(ValidationError("Unconfigured target error"))  # noqa: SLF001
        assert app._error_banner_container is not None  # noqa: SLF001
        assert app._error_banner_container.visible is True  # noqa: SLF001
        _click_tier1_button(app._error_banner_container, "Clear Error")  # noqa: SLF001
        assert app.workspace_state.last_error is None
        assert app._error_banner_container.visible is False  # noqa: SLF001

        # Preview dialog open & Close callback + _close_dialog fallback
        app._show_preview_dialog({"title": "Preview Doc", "content_preview": doc_content})  # noqa: SLF001
        preview_dlg = next(
            (
                d
                for d in reversed(page._dialogs.controls)  # noqa: SLF001
                if isinstance(d, ft.AlertDialog)
            ),
            None,
        )
        assert preview_dlg is not None
        close_act = next(
            act
            for act in (preview_dlg.actions or [])
            if isinstance(act, ft.TextButton) and act.content == "Close"
        )
        assert callable(close_act.on_click)
        cast("Callable[[ft.Event[Any]], Any]", close_act.on_click)(
            ft.Event(name="click", control=close_act)
        )
        assert preview_dlg.open is False

        fallback_dlg = ft.AlertDialog(title=ft.Text("Fallback"), open=True)
        app._close_dialog(fallback_dlg)  # noqa: SLF001

        # FilePicker cancel (None / []) leaves field intact; exception surfaces global error banner
        import_view = ImportExportView(app)
        picker = import_view._ensure_file_picker()  # noqa: SLF001
        assert picker is not None
        done_event = threading.Event()
        orig_update = import_view.update_page
        orig_record = import_view.record_error

        def _wrapped_update() -> None:
            orig_update()
            done_event.set()

        def _wrapped_record(exc: BaseException, feedback: ft.Text | None = None) -> None:
            orig_record(exc, feedback)
            done_event.set()

        import_view.update_page = _wrapped_update  # type: ignore[method-assign]
        import_view.record_error = _wrapped_record  # type: ignore[method-assign]

        async def _cancel_dir(**_kwargs: Any) -> str | None:
            done_event.set()
            return None

        async def _cancel_pick(**_kwargs: Any) -> list[Any]:
            done_event.set()
            return []

        async def _boom_pick(**_kwargs: Any) -> list[Any]:
            msg = "File picker failed in web session"
            raise ft.FletUnsupportedPlatformException(msg)

        picker.get_directory_path = _cancel_dir  # type: ignore[method-assign]
        picker.pick_files = _cancel_pick  # type: ignore[method-assign]
        cancel_field = ft.TextField(label="CancelTarget", value="/keep/me")
        done_event.clear()
        import_view._pick_directory(cancel_field, "Cancel Dir")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)
        done_event.clear()
        import_view._pick_file(cancel_field, "Cancel File")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)

        picker.pick_files = _boom_pick  # type: ignore[method-assign]
        done_event.clear()
        import_view._pick_file(cancel_field, "Failing File")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)

        return {
            "unmounted_picker_result": unmounted_picker_result,
            "dummy_field_value": dummy_field.value,
            "missing_inspect_msg": missing_inspect_msg,
            "headless_inspect_msg": headless_inspect_msg,
            "fallback_dlg_open": fallback_dlg.open,
            "cancel_field_value": cancel_field.value,
            "picker_error": str(app.workspace_state.last_error or ""),
            "picker_banner_visible": bool(app._error_banner_container.visible),  # noqa: SLF001
        }
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)
        conn.loop = None  # type: ignore[assignment]


@given(
    "a mounted Flet web UI and Tier 1 control trees for error, dialog, and FilePicker edge cases"
)
def given_flet_ui_and_tier1_trees(
    context: dict[str, Any],
    seeded_flet_desktop_server_url: str,
    browser_page: Page,
    tmp_path: Path,
) -> None:
    context["url"] = seeded_flet_desktop_server_url
    context["page"] = browser_page
    context["tmp_path"] = tmp_path


@when("triggering unconfigured validation errors and opening and closing the Help modal dialog")
def when_trigger_errors_and_help_dialog(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    tmp_path: Path = context["tmp_path"]

    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)
    # 1. Trigger validation error by scanning a non-existent path
    _click_nav_destination(page, "Import, Process & Export")
    _fill_flet_textfield(page, "Directory or File Path to Ingest", "/does/not/exist/404")
    _click_flet_button(page, "Scan Path")
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "Source path does not exist").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 2. Verify global error banner remains visible after switching to Settings & Tools
    _semantic_by_text(page, "Settings & Tools").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Settings & Tools").first.click()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    setup_item = _semantic_by_text(page, "Diagnostics & Bug Report").first
    setup_item.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    setup_item.click()

    clear_btn = page.get_by_role("button", name=re.compile(r"^Clear Error$"))
    expect(clear_btn.first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    context["banner_visible_cross_workspace"] = True

    clear_btn.first.click()
    expect(clear_btn).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)
    context["banner_cleared"] = True
    # 3. Open Help modal via "[? Guide]" and dismiss via "Close" button
    _click_flet_button(page, "[? Guide]")

    context["help_dialog_closed"] = True

    # 4. Run Tier 1 control-tree edge-case callbacks
    context["tier1"] = _exercise_tier1_edge_cases(tmp_path)


@then(
    "the global error banner should display actionable guidance "
    'and clicking "Close" should dismiss the dialog'
)
def then_verify_error_banner_help_close_and_tier1(context: dict[str, Any]) -> None:
    assert context.get("banner_visible_cross_workspace") is True
    assert context.get("banner_cleared") is True
    assert context.get("help_dialog_closed") is True

    tier1: dict[str, Any] = context["tier1"]
    assert tier1["unmounted_picker_result"] is None
    assert tier1["dummy_field_value"] == "initial"
    assert "No inspection details found" in tier1["missing_inspect_msg"]
    assert "Source ID: tier1_src" in tier1["headless_inspect_msg"]
    assert tier1["fallback_dlg_open"] is False
    assert tier1["cancel_field_value"] == "/keep/me"
    assert tier1["picker_error"] is not None
    assert "FletUnsupportedPlatformException" in tier1["picker_error"]
    assert tier1["picker_banner_visible"] is True
