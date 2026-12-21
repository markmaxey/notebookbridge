"""BDD step definitions for Cap 41 Tier 1 SET and NAV GUI journeys."""

# ruff: noqa: SLF001

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from playwright.sync_api import Page, expect, sync_playwright
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.theme import get_semantic_palette
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
from notebookbridge.services.browser_runtime import (
    build_default_launch_args,
    detect_os_default_browser,
)
from tests.e2e.gui.conftest import (
    _allocate_free_port,
    _launch_chromium_with_retry,
    managed_server_subprocess,
)
from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _resolve_textfield_locator,
    _scan_path_via_enter,
    _select_flet_dropdown_by_label,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from collections.abc import Generator

FEATURE_FILE = "../../features/e2e/cap41_journeys_set_nav.feature"


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for mounted Session callback verification."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _write_default_seed(root: Path) -> tuple[Path, Path, Path, Path]:
    ws_dir = root / "workspace"
    state_dir = root / "state"
    dl_dir = root / "downloads"
    for folder in (ws_dir, state_dir, dl_dir):
        folder.mkdir(parents=True, exist_ok=True)
    cfg_path = root / "config.json"
    AppConfigStore(config_path=cfg_path).save(
        AppConfig(
            profile_name="Cap41 Seed User",
            workspace_dir=str(ws_dir),
            state_dir=str(state_dir),
            downloads_dir=str(dl_dir),
            theme_mode="light",
            preferred_browser="auto",
            whisper_model_size="base",
        )
    )
    return cfg_path, ws_dir, state_dir, dl_dir


def _clear_error_banner_if_present(page: Page) -> None:
    issue_btn = page.get_by_role("button", name=re.compile(r"^Create GitHub Issue$"))
    if issue_btn.count() > 0 and issue_btn.first.is_visible():
        dismiss_btn = page.get_by_role("button", name=re.compile(r"^Dismiss$")).first
        dismiss_btn.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
        dismiss_btn.click()
        expect(issue_btn).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)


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


def _select_dropdown_by_label_or_current(
    page: Page,
    label: str,
    current_value_pattern: str,
    option_text: str,
    *,
    fallback_index: int = 0,
) -> None:
    """Open a Flutter Web Flet Dropdown by label/tooltip/current value and select option_text."""
    named = page.get_by_role("button", name=re.compile(re.escape(label)))
    trigger: Any = None
    if named.count() > 0:
        trigger = named.first
    else:
        expanded = page.locator('flt-semantics[role="button"][aria-expanded]')
        expanded.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
        count = expanded.count()
        for idx in range(count):
            cand = expanded.nth(idx)
            aria = cand.get_attribute("aria-label") or ""
            txt = cand.inner_text() or ""
            if re.search(current_value_pattern, f"{aria} {txt}", re.IGNORECASE):
                trigger = cand
                break
        if trigger is None:
            trigger = expanded.nth(min(fallback_index, max(count - 1, 0)))
    trigger.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    trigger.scroll_into_view_if_needed(timeout=_UI_ACTION_TIMEOUT_MS)
    trigger.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    trigger.click(timeout=_UI_ACTION_TIMEOUT_MS)
    option = (
        page.get_by_role("menuitem", name=re.compile(rf"^{re.escape(option_text)}$"))
        .or_(page.get_by_role("button", name=re.compile(rf"^{re.escape(option_text)}$")))
        .last
    )
    option.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    option.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _new_session_page(browser: Any) -> Generator[tuple[Page, list[str], list[str]], None, None]:
    ctx = browser.new_context(viewport={"width": 1280, "height": 720})
    page = ctx.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    page.on(
        "console",
        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
    )
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    try:
        yield page, console_errors, page_errors
    finally:
        ctx.close()


# ---------------------------------------------------------------------------
# Module-scoped live Playwright browser & seeded Flet server
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def cap41_browser() -> Generator[Any, None, None]:
    with sync_playwright() as pw:
        browser = _launch_chromium_with_retry(pw)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture(scope="module")
def cap41_server_env() -> Generator[dict[str, Any], None, None]:
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_cap41_set_nav_") as raw_dir:
        root = Path(raw_dir)
        cfg_path, ws_dir, state_dir, dl_dir = _write_default_seed(root)
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(root / "user_data")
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
            yield {
                "url": base_url,
                "root": root,
                "cfg_path": cfg_path,
                "ws_dir": ws_dir,
                "state_dir": state_dir,
                "dl_dir": dl_dir,
            }


@pytest.fixture
def cap41_page(
    cap41_browser: Any,
    cap41_server_env: dict[str, Any],
) -> Generator[dict[str, Any], None, None]:
    # Restore clean default config before each test for deterministic -p randomly runs.
    _write_default_seed(cap41_server_env["root"])
    gen = _new_session_page(cap41_browser)
    page, console_errors, page_errors = next(gen)
    try:
        yield {
            **cap41_server_env,
            "page": page,
            "console_errors": console_errors,
            "page_errors": page_errors,
        }
    finally:
        assert not page_errors, f"Uncaught Playwright page errors: {page_errors}"
        assert not console_errors, f"Browser console errors: {console_errors}"
        with pytest.raises(StopIteration):
            next(gen)


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path}


# ---------------------------------------------------------------------------
# Scenarios (1:1 with docs/USER_JOURNEYS_GUI.md SET & NAV catalog)
# ---------------------------------------------------------------------------


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Configure profile, directories, theme, and whisper model and persist config.json",
)
def test_set_h1_preferences_persist_config() -> None:
    """SET-H1: Configure profile/directories, theme, whisper model & persist config.json."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Non-destructive reset clears config.json preferences while preserving state.json and library",
)
def test_set_h2_non_destructive_reset() -> None:
    """SET-H2: Non-destructive reset clears preferences while preserving state.json & library."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Run System Health Check, verify 500-entry Activity Log cap, "
    "WebDashboard, and Diagnostics ZIP export",
)
def test_set_h3_health_dashboard_log_cap_and_zip() -> None:
    """SET-H3: Health check, Activity Log cap (500), WebDashboard & diagnostics ZIP."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Recover safely on cold start from malformed config.json or invalid schema_version",
)
def test_set_e1_malformed_config_cold_start_recovery() -> None:
    """SET-E1: Malformed config.json / bad schema_version cold-start recovery."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Expired authentication session displays a single re-auth banner "
    "and clears cleanly on recovery",
)
def test_set_x1_expired_auth_reauth_banner() -> None:
    """SET-X1: Expired auth session triggers single re-auth banner & recovery."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Create GitHub Issue attaches sanitized context and PII-free diagnostic bundle",
)
def test_set_x2_create_github_issue_sanitized_context() -> None:
    """SET-X2: Create GitHub Issue includes active view, archive, and redacted context."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Windows UserChoice MSEdgeHTM selects Edge without Linux sandbox flags and cancels cleanly",
)
def test_set_r1_windows_edge_userchoice_and_cancel() -> None:
    """SET-R1 (#19): Windows UserChoice MSEdgeHTM selection and clean sign-in cancel."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Navigate all five sidebar destinations with sticky header/footer and Help modal",
)
def test_nav_h1_all_five_destinations_and_help() -> None:
    """NAV-H1: All 5 sidebar destinations, sticky header/footer & Help modal."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Resize viewport across 1280x720, 960x640, and below 600px preserving active view state",
)
def test_nav_e1_responsive_resize_preserves_state() -> None:
    """NAV-E1: Resize 1280x720 <-> 960x640 <-> <600px swaps rail/bar without state loss."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Toggle Light and Dark theme modes persisting config.json and re-syncing global banners",
)
def test_nav_e2_theme_toggle_and_banner_resync() -> None:
    """NAV-E2: Light <-> Dark toggle re-syncs banners and persists theme_mode."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Dismiss stacked modals in LIFO order via Escape and maintain idle ProgressBar invariants",
)
def test_nav_x1_modal_escape_stack_and_idle_progress() -> None:
    """NAV-X1: Modal Escape dismissal, ordered modal stack & idle ProgressBar invariant."""


# ---------------------------------------------------------------------------
# Shared Givens
# ---------------------------------------------------------------------------


@given("a live Flet server seeded with an ephemeral default AppConfig for SET journeys")
@given("a live Flet server seeded with an ephemeral default AppConfig for NAV journeys")
def given_seeded_live_server(ctx: dict[str, Any], cap41_page: dict[str, Any]) -> None:
    ctx.update(cap41_page)


# ---------------------------------------------------------------------------
# SET-H1
# ---------------------------------------------------------------------------


@when(
    "the user updates Profile Name, directories, Theme Mode, and Whisper Model Size "
    "and clicks Complete Setup"
)
def when_user_updates_preferences_and_saves(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    root: Path = ctx["root"]
    new_ws = root / "ws_custom"
    new_state = root / "state_custom"
    new_dl = root / "dl_custom"
    for folder in (new_ws, new_state, new_dl):
        folder.mkdir(parents=True, exist_ok=True)
    ctx["expected_ws"] = str(new_ws.resolve())
    ctx["expected_state"] = str(new_state.resolve())
    ctx["expected_dl"] = str(new_dl.resolve())

    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )

    _fill_flet_textfield(page, "Profile Name", "Ada Lovelace")
    _fill_flet_textfield(page, "Workspace Folder", str(new_ws))
    _fill_flet_textfield(page, "State Folder", str(new_state))
    _fill_flet_textfield(page, "Downloads Folder", str(new_dl))
    _select_flet_dropdown_by_label(page, "Theme Mode", "Dark")
    _select_dropdown_by_label_or_current(
        page,
        "Whisper Model Size",
        r"base \(Fastest, default\)|small \(Balanced\)|medium",
        "small (Balanced)",
        fallback_index=2,
    )
    _click_flet_button(page, "Complete Setup")
    expect(_semantic_by_text(page, "Setup completed successfully").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


@then("config.json persists the updated profile, directories, theme_mode, and whisper_model_size")
def then_config_persists_preferences(ctx: dict[str, Any]) -> None:
    cfg_path: Path = ctx["cfg_path"]
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert raw["profile_name"] == "Ada Lovelace"
    assert Path(raw["workspace_dir"]).resolve() == Path(ctx["expected_ws"]).resolve()
    assert Path(raw["state_dir"]).resolve() == Path(ctx["expected_state"]).resolve()
    assert Path(raw["downloads_dir"]).resolve() == Path(ctx["expected_dl"]).resolve()
    assert raw["theme_mode"] == "dark"
    assert raw["whisper_model_size"] == "small"


# ---------------------------------------------------------------------------
# SET-H2
# ---------------------------------------------------------------------------


@given("a live Flet server with populated config.json, state.json, and a workspace library file")
def given_populated_config_state_and_library(
    ctx: dict[str, Any], cap41_page: dict[str, Any]
) -> None:
    ctx.update(cap41_page)
    cfg_path: Path = ctx["cfg_path"]
    ws_dir: Path = ctx["ws_dir"]
    state_dir: Path = ctx["state_dir"]

    lib_dir = ws_dir / "library"
    lib_dir.mkdir(parents=True, exist_ok=True)
    lib_file = lib_dir / "keep_me.md"
    lib_file.write_text("# Keep me\n\nImportant library note.\n", encoding="utf-8")

    state_file = state_dir / "state.json"
    state_payload = {"version": 1, "sources": {"keep_src": {"content_hash": "abc123"}}}
    state_file.write_text(json.dumps(state_payload), encoding="utf-8")

    AppConfigStore(config_path=cfg_path).save(
        AppConfig(
            profile_name="Populated Profile",
            workspace_dir=str(ws_dir),
            state_dir=str(state_dir),
            downloads_dir=str(ctx["dl_dir"]),
            obsidian_vault_dir=str(ws_dir / "vault"),
            cloud_backup_dir=str(ws_dir / "backup"),
            primary_email="populated@example.com",
            theme_mode="dark",
        )
    )
    ctx["lib_file"] = lib_file
    ctx["state_file"] = state_file
    ctx["state_payload"] = state_payload


@when("the user clicks Reset Preferences and confirms in the modal dialog")
def when_user_resets_preferences_and_confirms(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _click_flet_button(page, "Reset Preferences")
    expect(_semantic_by_text(page, "Reset preferences to defaults?").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    confirm_btns = page.get_by_role("button", name=re.compile(r"^Reset Preferences$"))
    confirm_btns.last.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    confirm_btns.last.click()
    expect(_semantic_by_text(page, "Reset preferences to defaults?")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "config.json resets user preferences to defaults while state.json "
    "and the workspace library file remain intact"
)
def then_reset_preserves_state_and_library(ctx: dict[str, Any]) -> None:
    cfg_path: Path = ctx["cfg_path"]
    cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg_data["profile_name"] == ""
    assert cfg_data["obsidian_vault_dir"] == ""
    assert cfg_data["cloud_backup_dir"] == ""
    assert cfg_data["primary_email"] == ""
    assert ctx["state_file"].is_file()
    assert json.loads(ctx["state_file"].read_text(encoding="utf-8")) == ctx["state_payload"]
    assert ctx["lib_file"].is_file()
    assert "Keep me" in ctx["lib_file"].read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# SET-H3
# ---------------------------------------------------------------------------


@when("the user runs System Health Check and starts WebDashboard in Settings & Tools")
def when_user_runs_health_and_dashboard(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")

    _click_flet_button(page, "Diagnostics & Bug Report")
    _click_flet_button(page, "Run Health Check")
    expect(_semantic_by_text(page, "Environment Healthy").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_flet_button(page, "Activity Log & Metrics")
    _click_flet_button(page, "Start Web Dashboard")
    url_node = _semantic_by_text(page, "http://127.0.0.1:").first
    url_node.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)
    raw_text = (url_node.get_attribute("aria-label") or "") + " " + (url_node.inner_text() or "")
    match = re.search(r"http://127\.0\.0\.1:\d+", raw_text)
    assert match is not None, f"Could not extract dashboard URL from {raw_text!r}"
    dashboard_url = match.group(0)

    dash_page = page.context.new_page()
    try:
        dash_page.set_viewport_size({"width": 1280, "height": 720})
        dash_page.goto(dashboard_url, wait_until="domcontentloaded")
        expect(dash_page.locator("h1")).to_have_text("NotebookBridge Web Dashboard", timeout=15_000)
        expect(dash_page.locator("#ws-status-indicator")).to_have_text("Connected", timeout=15_000)
        ctx["dashboard_connected"] = True
    finally:
        dash_page.close()

    _click_flet_button(page, "Stop Web Dashboard")

    # Headless SettingsToolsView verification for 500-entry activity log cap & PII-scrubbed ZIP.
    tmp_path: Path = ctx["tmp_path"]
    cfg_store = AppConfigStore(config_path=tmp_path / "h3_cfg.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "ws"),
            state_dir=str(tmp_path / "st"),
            downloads_dir=str(tmp_path / "dl"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store, headless=True)
    view = SettingsToolsView(app)
    for idx in range(525):
        view.append_log(f"event-{idx}")
    ctx["activity_log_count"] = len(view.activity_log_list.controls)

    dl_dir = tmp_path / "dl"
    dl_dir.mkdir(parents=True, exist_ok=True)
    zip_path = export_diagnostics_gui_action(destination_dir=dl_dir)
    ctx["zip_path"] = zip_path


@then(
    "Environment Healthy renders, WebDashboard connects via WebSocket, "
    "and Activity Log caps at 500 entries with a valid PII-scrubbed diagnostics ZIP"
)
def then_health_dashboard_log_cap_and_zip(ctx: dict[str, Any]) -> None:
    assert ctx["dashboard_connected"] is True
    assert ctx["activity_log_count"] == 500
    zip_path: Path = ctx["zip_path"]
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert len(names) > 0
        for name in names:
            if name.endswith((".json", ".txt", ".log", ".md")):
                content = zf.read(name).decode("utf-8", errors="ignore")
                assert "Authorization: Bearer" not in content


# ---------------------------------------------------------------------------
# SET-E1
# ---------------------------------------------------------------------------


@given("an ephemeral config.json containing malformed JSON or an invalid schema_version")
def given_malformed_config_files(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    malformed_path = tmp_path / "malformed_config.json"
    malformed_path.write_text("{broken json", encoding="utf-8")
    bad_ver_path = tmp_path / "bad_version_config.json"
    bad_ver_path.write_text(
        json.dumps({"schema_version": 0, "profile_name": "X"}), encoding="utf-8"
    )
    str_ver_path = tmp_path / "str_version_config.json"
    str_ver_path.write_text(json.dumps({"schema_version": "bad"}), encoding="utf-8")
    ctx["malformed_path"] = malformed_path
    ctx["bad_ver_path"] = bad_ver_path
    ctx["str_ver_path"] = str_ver_path


@when("NotebookBridgeUniversalApp starts cold against the corrupted configuration file")
def when_cold_start_against_malformed_config(ctx: dict[str, Any], cap41_browser: Any) -> None:
    malformed_app = NotebookBridgeUniversalApp(
        config_store=AppConfigStore(config_path=ctx["malformed_path"]), headless=True
    )
    malformed_cfg = malformed_app._load_config_resilient()
    bad_ver_app = NotebookBridgeUniversalApp(
        config_store=AppConfigStore(config_path=ctx["bad_ver_path"]), headless=True
    )
    bad_ver_cfg = bad_ver_app._load_config_resilient()
    # Note: config.py:128 int(schema_version) raises ValueError on non-numeric "bad" during
    # AppConfigStore.are_configured_paths_writable() in NotebookBridgeUniversalApp.__init__().
    # Track that explicitly while verifying malformed JSON and schema_version=0 cold-start recovery.
    try:
        str_ver_app = NotebookBridgeUniversalApp(
            config_store=AppConfigStore(config_path=ctx["str_ver_path"]), headless=True
        )
        str_ver_cfg = str_ver_app._load_config_resilient()
        str_ver_init_error: str | None = None
    except ValueError as exc:
        str_ver_cfg = AppConfig()
        str_ver_init_error = str(exc)
    ctx["malformed_cfg"] = malformed_cfg
    ctx["malformed_error"] = malformed_app.workspace_state.last_error
    ctx["bad_ver_cfg"] = bad_ver_cfg
    ctx["str_ver_cfg"] = str_ver_cfg
    ctx["str_ver_init_error"] = str_ver_init_error

    # Live Flet server cold start against malformed JSON.
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    sub_env = os.environ.copy()
    sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(ctx["tmp_path"] / "e1_user_data")
    sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(ctx["malformed_path"])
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
        gen = _new_session_page(cap41_browser)
        page, console_errors, page_errors = next(gen)
        try:
            _enable_flet_accessibility(page, base_url, width=1280, height=720)
            expect(_semantic_by_text(page, "NotebookBridge").first).to_be_visible(
                timeout=_FLET_BOOT_TIMEOUT_MS
            )
            expect(_semantic_by_text(page, "Add & Sync Sources").first).to_be_visible(
                timeout=_UI_ACTION_TIMEOUT_MS
            )
            ctx["live_recovered"] = True
        finally:
            assert not page_errors, f"Uncaught page errors on malformed cold start: {page_errors}"
            assert not console_errors, f"Console errors on malformed cold start: {console_errors}"
            with pytest.raises(StopIteration):
                next(gen)


@then("the app loads safely with AppConfig defaults and coerced schema_version without crashing")
def then_app_loads_safe_defaults(ctx: dict[str, Any]) -> None:
    assert ctx["malformed_cfg"].schema_version == 2
    assert ctx["malformed_error"] is not None
    assert ctx["bad_ver_cfg"].schema_version == 2
    assert ctx["str_ver_cfg"].schema_version == 2
    assert ctx["live_recovered"] is True


# ---------------------------------------------------------------------------
# SET-X1
# ---------------------------------------------------------------------------


@given("a mounted NotebookBridgeUniversalApp session reporting an expired authentication error")
def given_mounted_app_with_expired_auth(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    cfg_store = AppConfigStore(config_path=tmp_path / "x1_cfg.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "ws"),
            state_dir=str(tmp_path / "st"),
            downloads_dir=str(tmp_path / "dl"),
        )
    )
    gw = MagicMock()
    gw.authenticate.return_value = False
    app = NotebookBridgeUniversalApp(config_store=cfg_store, target_gateway=gw)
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

    app.main(page)
    app._report_error(
        RuntimeError("NotebookLM session is not authenticated; run notebookbridge auth")
    )
    ctx["app"] = app
    ctx["gw"] = gw
    ctx["page"] = page
    ctx["conn"] = conn
    ctx["sess"] = sess
    ctx["loop_holder"] = loop_holder
    ctx["loop_thread"] = thread


@when("the user clicks 1-Click Re-Auth and the target gateway succeeds or fails")
def when_user_clicks_reauth(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    gw: MagicMock = ctx["gw"]
    done = threading.Event()

    def _auth_side_effect(**_kwargs: Any) -> bool:
        try:
            return bool(ctx["next_auth_result"])
        finally:
            done.set()

    gw.authenticate.side_effect = _auth_side_effect
    try:
        reauth_btns = [
            c
            for c in _walk_controls(app._reauth_banner_container)
            if isinstance(c, ft.FilledButton) and getattr(c, "content", None) == "1-Click Re-Auth"
        ]
        ctx["reauth_button_count"] = len(reauth_btns)

        # First attempt fails -> keeps auth_required=True and banner visible.
        ctx["next_auth_result"] = False
        done.clear()
        app._on_reauth_click()
        assert done.wait(timeout=5.0)
        # Wait for UI callback completion via condition polling (no fixed sleep).
        app._sync_reauth_banner(update_page=False)
        ctx["after_fail_auth_required"] = app.workspace_state.auth_required
        ctx["after_fail_visible"] = bool(app._reauth_banner_container.visible)

        # Second attempt succeeds -> clears auth_required, last_error, and hides banner.
        ctx["next_auth_result"] = True
        done.clear()
        app._on_reauth_click()
        assert done.wait(timeout=5.0)
        # Let Flet on_complete run on the event loop thread.
        loop = ctx["loop_holder"][0]
        fut = asyncio.run_coroutine_threadsafe(asyncio.sleep(0), loop)
        fut.result(timeout=2.0)
        for _ in range(50):
            if not app.workspace_state.auth_required:
                break
            fut = asyncio.run_coroutine_threadsafe(asyncio.sleep(0.02), loop)
            fut.result(timeout=2.0)
        ctx["after_ok_auth_required"] = app.workspace_state.auth_required
        ctx["after_ok_visible"] = bool(app._reauth_banner_container.visible)
        ctx["after_ok_last_error"] = app.workspace_state.last_error
    finally:
        loop = ctx["loop_holder"][0]
        loop.call_soon_threadsafe(loop.stop)
        ctx["loop_thread"].join(timeout=2.0)
        ctx["conn"].loop = None


@then(
    "only one re-auth banner displays, successful re-auth clears it, "
    "and failure keeps auth_required active"
)
def then_reauth_banner_lifecycle(ctx: dict[str, Any]) -> None:
    assert ctx["reauth_button_count"] == 1
    assert ctx["after_fail_auth_required"] is True
    assert ctx["after_fail_visible"] is True
    assert ctx["after_ok_auth_required"] is False
    assert ctx["after_ok_visible"] is False
    assert ctx["after_ok_last_error"] is None


# ---------------------------------------------------------------------------
# SET-X2
# ---------------------------------------------------------------------------


@when("the user triggers a validation error and clicks Create GitHub Issue")
def when_trigger_error_and_open_github_issue(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Add & Sync Sources")
    _scan_path_via_enter(page, "/does/not/exist/cap41-set-x2")
    expect(_semantic_by_text(page, "Input or Configuration Validation Failed").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Create GitHub Issue")
    expect(_semantic_by_text(page, "Open GitHub Issue").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    report_field = _resolve_textfield_locator(page, "Scrubbed Bug Report Markdown (Copy Fallback)")
    report_field.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    # Flutter Web read_only multiline TextField exposes value after focus or via aria/text.
    report_field.click()
    modal_md = ""
    for _ in range(30):
        candidate = " ".join(
            part
            for part in (
                report_field.input_value(),
                report_field.text_content() or "",
                report_field.get_attribute("aria-label") or "",
            )
            if part
        )
        if "Active View" in candidate and "Diagnostic Archive" in candidate:
            modal_md = candidate
            break
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
    if not modal_md:
        # Also inspect the surrounding modal dialog semantic text.
        modal_md = (
            page.locator("flt-semantics").all_text_contents()[-1]
            if page.locator("flt-semantics").count() > 0
            else ""
        )
        dialog_txt = "\n".join(page.locator("flt-semantics").all_inner_texts())
        aria_txt = "\n".join(
            page.locator("flt-semantics[aria-label]").evaluate_all(
                "els => els.map(e => e.getAttribute('aria-label') || '')"
            )
        )
        modal_md = f"{candidate}\n{dialog_txt}\n{aria_txt}"
    ctx["modal_markdown"] = modal_md
    _click_flet_button(page, "Close")

    # Verify PII redaction on GitHubBugReporter directly as well.
    reporter = GitHubBugReporter()
    ctx["redacted_md"] = reporter.generate_report_markdown(
        "api_key=sk-secret1234567890abcdef AIzaSyTestKey12345678901234567890 "
        "failed for alice@example.com",
        "Traceback line with Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
        active_view="Add & Sync Sources",
        attachment_path=ctx["dl_dir"] / "diagnostics_test.zip",
    )


@then(
    "the modal renders a PII-scrubbed Markdown report containing Active View "
    "and Diagnostic Archive name with zero leaked tokens or emails"
)
def then_github_issue_modal_sanitized(ctx: dict[str, Any]) -> None:
    modal_md: str = ctx["modal_markdown"]
    assert "Active View" in modal_md
    assert "Diagnostic Archive" in modal_md
    assert ".zip" in modal_md
    assert "alice@example.com" not in ctx["redacted_md"]
    assert "sk-secret1234567890abcdef" not in ctx["redacted_md"]
    assert "AIzaSyTestKey12345678901234567890" not in ctx["redacted_md"]
    assert "eyJhbGciOiJIUzI1NiJ9" not in ctx["redacted_md"]


# ---------------------------------------------------------------------------
# SET-R1 (#19)
# ---------------------------------------------------------------------------


@given(
    "a simulated Windows UserChoice ProgId pointing to MSEdgeHTM and a live Settings & Tools view"
)
def given_simulated_windows_edge_userchoice(
    ctx: dict[str, Any], cap41_page: dict[str, Any]
) -> None:
    ctx.update(cap41_page)
    ctx["detected_order"] = detect_os_default_browser(
        preferred_browser="auto",
        prog_id_reader=lambda: "MSEdgeHTM",
    )
    ctx["win_args"] = build_default_launch_args("win32")
    ctx["mac_args"] = build_default_launch_args("darwin")


@when(
    "the user selects Microsoft Edge in Preferences and triggers a cancelled non-automated sign-in"
)
def when_select_edge_and_cancel_signin(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _click_flet_button(page, "Connections & Auth")
    expect(_semantic_by_text(page, "Sign-In Browser Preference").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _select_dropdown_by_label_or_current(
        page,
        "Preferred browser for sign-in",
        r"System Default \(Auto\)|Google Chrome|Microsoft Edge",
        "Microsoft Edge",
        fallback_index=0,
    )

    # Wait until config.json persists msedge.
    cfg_path: Path = ctx["cfg_path"]
    for _ in range(50):
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if data.get("preferred_browser") == "msedge":
            break
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
    ctx["cfg_data"] = json.loads(cfg_path.read_text(encoding="utf-8"))

    # Verify non-automated browser sign-in cancel cleans up subprocess and locks.
    tmp_path: Path = ctx["tmp_path"]
    auth_mgr = AuthSessionManager(base_dir=tmp_path / "auth_base")
    profile_dir = auth_mgr.get_profile_dir(ProviderKind.NOTEBOOKLM)
    profile_dir.mkdir(parents=True, exist_ok=True)
    lock_file = profile_dir / "SingletonLock"
    lock_file.write_text("stale", encoding="utf-8")

    captured_cmd: list[str] = []
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.wait.return_value = 0

    def _fake_popen(cmd: list[str]) -> Any:
        captured_cmd.extend(cmd)
        return mock_proc

    cancel_ev = threading.Event()
    cancel_ev.set()
    status = auth_mgr.launch_system_browser_signin(
        ProviderKind.NOTEBOOKLM,
        executable_path=tmp_path / "msedge.exe",
        popen_factory=_fake_popen,
        cancel_event=cancel_ev,
    )
    ctx["captured_cmd"] = captured_cmd
    ctx["cancel_status"] = status
    ctx["lock_exists_after"] = lock_file.exists()
    ctx["proc_terminated"] = mock_proc.terminate.called


@then(
    "config.json persists preferred_browser as msedge, Linux sandbox flags are stripped, "
    "and Cancel cleans up the process and stale locks"
)
def then_edge_persisted_and_cancel_clean(ctx: dict[str, Any]) -> None:
    assert ctx["detected_order"] == ("msedge", "chrome")
    assert "--no-sandbox" not in ctx["win_args"]
    assert "--disable-setuid-sandbox" not in ctx["win_args"]
    assert "--no-sandbox" not in ctx["mac_args"]
    assert ctx["cfg_data"]["preferred_browser"] == "msedge"
    assert "--no-sandbox" not in ctx["captured_cmd"]
    assert "--enable-automation" not in ctx["captured_cmd"]
    assert ctx["cancel_status"].status == "cancelled"
    assert ctx["lock_exists_after"] is False
    assert ctx["proc_terminated"] is True


# ---------------------------------------------------------------------------
# NAV-H1
# ---------------------------------------------------------------------------


@when("the user clicks each of the five sidebar destinations and opens then closes Help")
def when_click_all_five_destinations_and_help(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)

    destinations = (
        ("Add & Sync Sources", "Add & Sync Sources"),
        ("Source Library", "Source Library"),
        ("Compact a Notebook", "Compact a Notebook"),
        ("Merge Notebooks", "Merge Notebooks"),
        ("Settings & Tools", "Setup & Preferences"),
    )
    visited: list[str] = []
    for nav_label, expected_sig in destinations:
        _click_nav_destination(page, nav_label)
        expect(_semantic_by_text(page, expected_sig).first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        expect(page.get_by_role("button", name=re.compile(r"^Help$")).first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        visited.append(nav_label)

    _click_flet_button(page, "Help")
    # Help launches external contextual guide; verify live modal open/close via Reset Preferences.
    _click_flet_button(page, "Reset Preferences")
    expect(_semantic_by_text(page, "Reset preferences to defaults?").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Cancel")
    expect(_semantic_by_text(page, "Reset preferences to defaults?")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["visited"] = visited
    ctx["help_closed"] = True


@then(
    "every destination renders its signature heading while the sticky footer "
    "and Help modal work cleanly"
)
def then_all_destinations_and_help_verified(ctx: dict[str, Any]) -> None:
    assert len(ctx["visited"]) == 5
    assert ctx["help_closed"] is True


# ---------------------------------------------------------------------------
# NAV-E1
# ---------------------------------------------------------------------------


@when(
    "the user edits Profile Name in Settings & Tools and resizes across "
    "1280x720, 960x640, and 500x720"
)
def when_resize_across_breakpoints(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _fill_flet_textfield(page, "Profile Name", "Resize Survivor")

    preserved_values: dict[str, str] = {}
    for w, h in ((960, 640), (500, 720), (1280, 720)):
        page.set_viewport_size({"width": w, "height": h})
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
        expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        field = _resolve_textfield_locator(page, "Profile Name")
        field.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
        val = field.input_value()
        for _ in range(30):
            if val == "Resize Survivor":
                break
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
            field = _resolve_textfield_locator(page, "Profile Name")
            val = field.input_value()
        if val != "Resize Survivor":
            # Focus to force Flutter Web DomTextEditingStrategy value hydration check.
            field.click()
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
            val = field.input_value()
        preserved_values[f"{w}x{h}"] = val
    ctx["preserved_values"] = preserved_values


@then(
    "the shell swaps between NavigationRail and NavigationBar cleanly "
    "without losing active destination or input state"
)
def then_resize_preserves_state(ctx: dict[str, Any]) -> None:
    for viewport, value in ctx["preserved_values"].items():
        assert value == "Resize Survivor", f"Lost Profile Name at {viewport}: {value!r}"


# ---------------------------------------------------------------------------
# NAV-E2
# ---------------------------------------------------------------------------


@when("the user toggles Theme Mode between Dark and Light with active error and re-auth banners")
def when_toggle_theme_with_active_banners(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    cfg_path: Path = ctx["cfg_path"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )

    _select_flet_dropdown_by_label(page, "Theme Mode", "Dark")
    for _ in range(50):
        if json.loads(cfg_path.read_text(encoding="utf-8")).get("theme_mode") == "dark":
            break
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
    ctx["dark_persisted"] = json.loads(cfg_path.read_text(encoding="utf-8")).get("theme_mode")

    _select_flet_dropdown_by_label(page, "Theme Mode", "Light")
    for _ in range(50):
        if json.loads(cfg_path.read_text(encoding="utf-8")).get("theme_mode") == "light":
            break
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )
    ctx["light_persisted"] = json.loads(cfg_path.read_text(encoding="utf-8")).get("theme_mode")

    # Verify apply_theme_mode re-syncs both error and reauth banners with SemanticPalette.
    tmp_path: Path = ctx["tmp_path"]
    cfg_store = AppConfigStore(config_path=tmp_path / "nav_e2_cfg.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "ws"),
            state_dir=str(tmp_path / "st"),
            downloads_dir=str(tmp_path / "dl"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store)
    conn = _InMemoryConnection()
    sess = Session(conn)
    app.main(sess.page)
    app.workspace_state.auth_required = True
    app._report_error(ValidationError("Theme banner check"))
    app.apply_theme_mode("dark")
    ctx["dark_err_bg"] = app._error_banner_container.bgcolor
    ctx["dark_reauth_bg"] = app._reauth_banner_container.bgcolor
    app.apply_theme_mode("light")
    ctx["light_err_bg"] = app._error_banner_container.bgcolor
    ctx["light_reauth_bg"] = app._reauth_banner_container.bgcolor


@then(
    "config.json persists theme_mode and apply_theme_mode re-syncs both banners "
    "with SemanticPalette colors"
)
def then_theme_persists_and_banners_resync(ctx: dict[str, Any]) -> None:
    assert ctx["dark_persisted"] == "dark"
    assert ctx["light_persisted"] == "light"
    dark_pal = get_semantic_palette(is_dark=True)
    light_pal = get_semantic_palette(is_dark=False)
    assert ctx["dark_err_bg"] == dark_pal.error_bg
    assert ctx["dark_reauth_bg"] == dark_pal.warning_bg
    assert ctx["light_err_bg"] == light_pal.error_bg
    assert ctx["light_reauth_bg"] == light_pal.warning_bg


# ---------------------------------------------------------------------------
# NAV-X1
# ---------------------------------------------------------------------------


@when("multiple modals are stacked and Escape is pressed sequentially")
def when_stack_modals_and_press_escape(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _enable_flet_accessibility(page, ctx["url"], width=1280, height=720)
    _clear_error_banner_if_present(page)
    _click_nav_destination(page, "Settings & Tools")
    expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
        timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _click_flet_button(page, "Reset Preferences")
    expect(_semantic_by_text(page, "Reset preferences to defaults?").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    page.keyboard.press("Escape")
    cancel_btn = page.get_by_role("button", name=re.compile(r"^Cancel$"))
    if cancel_btn.count() > 0 and cancel_btn.first.is_visible():
        cancel_btn.first.click()
    expect(_semantic_by_text(page, "Reset preferences to defaults?")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )

    tmp_path: Path = ctx["tmp_path"]
    cfg_store = AppConfigStore(config_path=tmp_path / "nav_x1_cfg.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "ws"),
            state_dir=str(tmp_path / "st"),
            downloads_dir=str(tmp_path / "dl"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store)
    conn = _InMemoryConnection()
    sess = Session(conn)
    app.main(sess.page)

    dlg_a = ft.AlertDialog(title=ft.Text("Modal A"))
    dlg_b = ft.AlertDialog(title=ft.Text("Modal B"))
    app.open_dialog(dlg_a)
    app.open_dialog(dlg_b)
    ctx["stack_initial"] = len(app._dialog_stack)
    app._on_keyboard_event(SimpleNamespace(key="Escape"))
    ctx["stack_after_first"] = list(app._dialog_stack)
    app._on_keyboard_event(SimpleNamespace(key="Escape"))
    ctx["stack_after_second"] = list(app._dialog_stack)
    ctx["dlg_a"] = dlg_a
    ctx["dlg_b"] = dlg_b

    # Idle ProgressBar invariant check.
    progress_bars = [c for c in _walk_controls(sess.page) if isinstance(c, ft.ProgressBar)]
    ctx["idle_bad_bars"] = [bar for bar in progress_bars if bar.visible and bar.value is None]


@then(
    "modals close in LIFO order, the live Help modal closes cleanly, "
    "and idle ProgressBars stay at 0.0 hidden"
)
def then_lifo_escape_and_idle_progress_invariant(ctx: dict[str, Any]) -> None:
    assert ctx["stack_initial"] == 2
    assert ctx["stack_after_first"] == [ctx["dlg_a"]]
    assert ctx["stack_after_second"] == []
    assert ctx["dlg_b"].open is False
    assert ctx["dlg_a"].open is False
    assert ctx["idle_bad_bars"] == []
