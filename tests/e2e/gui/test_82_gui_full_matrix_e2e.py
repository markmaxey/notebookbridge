"""Tier 2 Playwright rendered-UI E2E tests covering all 6 workspaces and error/dialog flows."""

from __future__ import annotations

import asyncio
import re
import threading
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from playwright.sync_api import expect
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from tests.e2e.gui.test_80_gui_playwright_browser_e2e import (
    _FLET_BOOT_TIMEOUT_MS,
    _SAMPLE_SOURCES_DIR,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _click_flet_tab,
    _click_open_navigation,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _semantic_by_text,
    _wait_for_drawer_closed,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from playwright.sync_api import Page

    from notebookbridge.gui.workspaces.audio_studio import AudioStudioWorkspace
    from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace

FEATURE_FILE = "../../features/82_bdd_compliance_cross_platform_gui_e2e.feature"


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


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


# --- Scenario 2: Full 6-Workspace Playwright Matrix (Workspaces 3-6) ---


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Driving Process & Targets, Audio Studio, Checkpoint, Tray, Extractor, "
    "and Diagnostics in Playwright browser E2E",
)
def test_full_6_workspace_playwright_browser_e2e() -> None:
    """Scenario 2: Drive Workspaces 3-6 in headless Chromium."""


@given("a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port")
def given_flet_desktop_server_for_matrix(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    browser_page: Page,
    tmp_path: Path,
) -> None:
    context["url"] = flet_desktop_server_url
    context["page"] = browser_page
    context["tmp_path"] = tmp_path


@when(
    "a Playwright Chromium browser interacts with Process & Targets, Audio Studio, "
    "Monitor & Extract, and State, Settings & Diagnostics"
)
def when_browser_drives_workspaces_3_to_6(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    tmp_path = context["tmp_path"].resolve()

    state_dir = tmp_path / "e2e_state"
    downloads_dir = tmp_path / "e2e_downloads"
    obsidian_vault_dir = tmp_path / "e2e_obsidian_vault"
    extract_dir = tmp_path / "e2e_extracted"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)

    # 1. Setup & Presets: isolate state/downloads paths to tmp_path and scan sample fixtures
    _navigate_workspace(page, WorkspaceName.SETUP_PRESETS.value, "Setup Wizard")
    _fill_flet_textfield(page, "State Directory", str(state_dir))
    _fill_flet_textfield(page, "Downloads Directory", str(downloads_dir))
    _click_flet_button(page, "Apply Setup Paths")
    expect(_semantic_by_text(page, f"Synced workspace paths to {state_dir}").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _navigate_workspace(page, WorkspaceName.SOURCES_DISCOVERY.value, "Source Checklist")
    _click_flet_tab(page, "Local & Cloud")
    _fill_flet_textfield(page, "Local Directory Path", _SAMPLE_SOURCES_DIR)
    _click_flet_button(page, "Scan Local Path")
    expect(_semantic_by_text(page, "Scanned sources from").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 2. Workspace 3: Process & Targets (Scrub & Deduplicate, Consolidation Mode, Dry-Run, Obsidian)
    _navigate_workspace(page, WorkspaceName.PROCESS_TARGETS.value, "Clean, Prune & Cluster")
    _click_flet_button(page, "Scrub & Deduplicate")
    expect(_semantic_by_text(page, "Scrub & deduplicate complete:").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _select_flet_dropdown(page, "consolidate_only")
    expect(_semantic_by_text(page, "Consolidation Mode: consolidate_only").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_flet_tab(page, "Compact & Merge")
    _click_flet_button(page, "Preview Compaction")
    expect(_semantic_by_text(page, "(dry_run=True):").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_flet_tab(page, "Targets & Webhooks")
    _select_flet_dropdown(page, "Obsidian")
    expect(_semantic_by_text(page, "Active Target Backend: Obsidian").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _fill_flet_textfield(page, "Obsidian Vault Directory", str(obsidian_vault_dir))
    _click_flet_button(page, "Execute Sync Pipeline")
    expect(_semantic_by_text(page, "Sync completed (Obsidian):").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    context["obsidian_files"] = list(obsidian_vault_dir.rglob("*.md"))

    # 3. Workspace 4: Audio Studio (Target Length -1 validation + unauthenticated error banner)
    _navigate_workspace(page, WorkspaceName.AUDIO_STUDIO.value, "Studio Generator")
    _fill_flet_textfield(page, "Target Length (minutes)", "-1")
    expect(_semantic_by_text(page, "Enter a positive integer (> 0).").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _fill_flet_textfield(page, "Target Length (minutes)", "10")
    _click_flet_button(page, "Generate Audio Overview")
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "NotebookLM session is not authenticated").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(page.get_by_role("button", name=re.compile(r"^Clear Error$")).first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _clear_error_banner_if_present(page)

    # 4. Workspace 5: Monitor & Extract (Checkpoint, Start/Pause Tray, Notebook Extractor)
    _navigate_workspace(page, WorkspaceName.MONITOR_EXTRACT.value, "Live Monitor & Tray")
    _click_flet_button(page, "Inspect Checkpoint")
    expect(_semantic_by_text(page, "Checkpoint: None active").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_flet_button(page, "Start Tray")
    expect(_semantic_by_text(page, "tray_started").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Pause Tray")
    expect(_semantic_by_text(page, "NotebookBridge: PAUSED").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Stop Tray")

    _click_flet_tab(page, "Notebook Extractor")
    _fill_flet_textfield(page, "Export Output Directory", str(extract_dir))
    _click_flet_button(page, "Extract Notebook to Markdown")
    expect(_semantic_by_text(page, "Extracted ").first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    context["extracted_files"] = list(extract_dir.rglob("*.md"))

    # 5. Workspace 6: State, Settings & Diagnostics (Preflight Health Check & Bug Report)
    _navigate_workspace(page, WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value, "State Inspector")
    _click_flet_tab(page, "Preflight & Diagnostics")
    _click_flet_button(page, "Run Preflight Check")
    expect(_semantic_by_text(page, "Preflight OK").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Report Bug on GitHub")
    expect(_semantic_by_text(page, "GitHub Issue URL ready:").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    context["matrix_completed"] = True


@then(
    "all workspace forms, tabs, and state updates should succeed cleanly in the live Chromium DOM"
)
def then_verify_workspaces_3_to_6_dom_updates(context: dict[str, Any]) -> None:
    assert context.get("matrix_completed") is True
    assert len(context.get("obsidian_files", [])) >= 1
    assert len(context.get("extracted_files", [])) >= 1


# --- Scenario 3: Launching WebDashboard from Monitor & Extract ---


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Launching WebDashboard from Flet Monitor workspace and verifying live browser telemetry",
)
def test_launch_web_dashboard_from_monitor_workspace_e2e() -> None:
    """Scenario 3: Launch WebDashboard from Monitor & Extract and verify live DOM."""


@given("a live Flet web server running NotebookBridgeUniversalApp in Monitor & Extract")
def given_flet_server_in_monitor_workspace(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    browser_page: Page,
) -> None:
    context["url"] = flet_desktop_server_url
    context["page"] = browser_page


@when(
    'clicking "Launch WebDashboard" in the rendered Chromium UI '
    "and opening the reported dashboard URL"
)
def when_click_launch_web_dashboard_and_open_url(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)

    _navigate_workspace(page, WorkspaceName.MONITOR_EXTRACT.value, "Live Monitor & Tray")
    _click_flet_tab(page, "Live Monitor & Tray")
    _click_flet_button(page, "Launch WebDashboard")

    url_node = _semantic_by_text(page, "WebDashboard URL: http://127.0.0.1:").first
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
    unmounted_diag = cast(
        "StateDiagnosticsWorkspace",
        unmounted_app._workspaces[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value],  # noqa: SLF001
    )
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

    # 2. Mounted real Session with running asyncio loop for FilePicker cancel/error + Help Close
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

        # Unconfigured AudioGateway raises ValidationError and renders global error banner
        audio_ws = cast(
            "AudioStudioWorkspace",
            app._workspaces[WorkspaceName.AUDIO_STUDIO.value],  # noqa: SLF001
        )
        audio_err_event = threading.Event()
        orig_audio_record = audio_ws.record_error

        def _wrapped_audio_record(
            exc: BaseException, feedback_control: ft.Text | None = None
        ) -> None:
            orig_audio_record(exc, feedback_control)
            audio_err_event.set()

        audio_ws.record_error = _wrapped_audio_record  # type: ignore[method-assign]
        app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)
        _click_tier1_button(page, "Generate Audio Overview")
        assert audio_err_event.wait(timeout=2.0)
        unconfigured_err = app.workspace_state.last_error
        assert unconfigured_err is not None
        assert "Audio Studio gateway is not configured" in unconfigured_err.technical_summary
        assert app._error_banner_container is not None  # noqa: SLF001
        assert app._error_banner_container.visible is True  # noqa: SLF001
        _click_tier1_button(app._error_banner_container, "Clear Error")  # noqa: SLF001
        assert app.workspace_state.last_error is None
        assert app._error_banner_container.visible is False  # noqa: SLF001

        # Help modal open & Close callback + _close_dialog fallback
        app.navigate_to_view("Diagnostics")
        _click_tier1_button(page, "View Help")
        help_dlg = next(
            (
                d
                for d in reversed(page._dialogs.controls)  # noqa: SLF001
                if isinstance(d, ft.AlertDialog)
            ),
            None,
        )
        assert help_dlg is not None
        close_act = next(
            act
            for act in (help_dlg.actions or [])
            if isinstance(act, ft.TextButton) and act.content == "Close"
        )
        assert callable(close_act.on_click)
        cast("Callable[[ft.Event[Any]], Any]", close_act.on_click)(
            ft.Event(name="click", control=close_act)
        )
        assert help_dlg.open is False

        fallback_dlg = ft.AlertDialog(title=ft.Text("Fallback"), open=True)
        app._close_dialog(fallback_dlg)  # noqa: SLF001

        # FilePicker cancel (None / []) leaves field intact; exception surfaces global error banner
        diag_ws = cast(
            "StateDiagnosticsWorkspace",
            app._workspaces[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value],  # noqa: SLF001
        )
        picker = next(svc for svc in page.services if isinstance(svc, ft.FilePicker))
        done_event = threading.Event()
        orig_update = diag_ws.update_page
        orig_record = diag_ws.record_error

        def _wrapped_update() -> None:
            orig_update()
            done_event.set()

        def _wrapped_record(exc: BaseException, feedback_control: ft.Text | None = None) -> None:
            orig_record(exc, feedback_control)
            done_event.set()

        diag_ws.update_page = _wrapped_update  # type: ignore[method-assign]
        diag_ws.record_error = _wrapped_record  # type: ignore[method-assign]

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
        diag_ws._open_directory_picker(cancel_field, "Cancel Dir")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)
        done_event.clear()
        diag_ws._open_file_picker(cancel_field, "Cancel File")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)

        picker.pick_files = _boom_pick  # type: ignore[method-assign]
        done_event.clear()
        diag_ws._open_file_picker(cancel_field, "Failing File")  # noqa: SLF001
        assert done_event.wait(timeout=2.0)

        return {
            "unmounted_picker_result": unmounted_picker_result,
            "dummy_field_value": dummy_field.value,
            "missing_inspect_msg": missing_inspect_msg,
            "headless_inspect_msg": headless_inspect_msg,
            "fallback_dlg_open": fallback_dlg.open,
            "cancel_field_value": cancel_field.value,
            "picker_error": app.workspace_state.last_error,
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
    flet_desktop_server_url: str,
    browser_page: Page,
    tmp_path: Path,
) -> None:
    context["url"] = flet_desktop_server_url
    context["page"] = browser_page
    context["tmp_path"] = tmp_path


@when("triggering unconfigured validation errors and opening and closing the Help modal dialog")
def when_trigger_errors_and_help_dialog(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    tmp_path: Path = context["tmp_path"]

    _enable_flet_accessibility(page, url, width=1280, height=800)
    _clear_error_banner_if_present(page)

    # 1. Trigger unauthenticated/unconfigured validation error in Audio Studio
    _navigate_workspace(page, WorkspaceName.AUDIO_STUDIO.value, "Studio Generator")
    _click_flet_button(page, "Generate Audio Overview")
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "NotebookLM session is not authenticated").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 2. Verify global error banner remains visible after switching to Diagnostics, then Clear Error
    _navigate_workspace(page, WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value, "State Inspector")
    clear_btn = page.get_by_role("button", name=re.compile(r"^Clear Error$"))
    expect(clear_btn.first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    context["banner_visible_cross_workspace"] = True

    clear_btn.first.click()
    expect(clear_btn).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)
    context["banner_cleared"] = True

    # 3. Open Help modal via "View Help" and dismiss via "Close" button
    _click_flet_tab(page, "Preflight & Diagnostics")
    _click_flet_button(page, "View Help")
    help_title = _semantic_by_text(page, "Help: PREFLIGHT_HEALTH").first
    expect(help_title).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    close_btn = page.get_by_role("button", name=re.compile(r"^Close$")).first
    expect(close_btn).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    close_btn.click()
    expect(_semantic_by_text(page, "Help: PREFLIGHT_HEALTH")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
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
    assert "FletUnsupportedPlatformException" in tier1["picker_error"].technical_summary
    assert tier1["picker_banner_visible"] is True
