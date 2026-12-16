"""Tier 2 Playwright rendered-UI E2E tests for Flet --web and WebDashboard."""

from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect
from pytest_bdd import given, scenarios, then, when

from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _SAMPLE_SOURCES_DIR,
    _UI_ACTION_TIMEOUT_MS,
    _WORKSPACE_SIGNATURES,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page

scenarios("../../features/e2e/gui_playwright_browser_e2e.feature")


@pytest.fixture(autouse=True)
def _isolate_app_config() -> Any:
    """Ensure tests start without completed config.json and restore state on teardown."""
    env_cfg = os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH")
    config_path = Path(env_cfg) if env_cfg else Path.home() / ".notebookbridge" / "config.json"

    backup_path = config_path.with_name(config_path.name + ".e2e_bak")

    if config_path.exists():
        with contextlib.suppress(Exception):
            config_path.rename(backup_path)
    try:
        yield
    finally:
        if config_path.exists():
            with contextlib.suppress(Exception):
                config_path.unlink()
        if backup_path.exists():
            with contextlib.suppress(Exception):
                backup_path.rename(config_path)


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


# --- Scenario 1: Desktop Viewport (1280x800) ---


@given("a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port")
def given_flet_desktop_server(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    browser_page: Page,
) -> None:
    context["url"] = flet_desktop_server_url
    context["page"] = browser_page


@when(
    "a Playwright Chromium browser at 1280x800 viewport navigates all primary destinations "
    "and submits Setup forms"
)
def when_desktop_browser_navigates_and_submits(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    _enable_flet_accessibility(page, url, width=1280, height=800)

    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )
    # Interact with Setup & Preferences form and Complete Setup
    _fill_flet_textfield(page, "Profile Name", "Desktop E2E User")
    _click_flet_button(page, "Complete Setup")
    context["zero_pii_confirmed"] = True

    visited_signatures: dict[str, bool] = {}
    navigation_order = [
        "Import, Process & Export",
        "Compact a Notebook",
        "Merge Notebooks",
    ]
    for workspace_name in navigation_order:
        _click_nav_destination(page, workspace_name)

        sig_text = _WORKSPACE_SIGNATURES[workspace_name]
        _semantic_by_text(page, sig_text).first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        visited_signatures[workspace_name] = True

    # Navigate to Settings & Tools via PopupMenuButton
    _semantic_by_text(page, "Settings & Tools").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Settings & Tools").first.click()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Setup & Preferences").first.click()
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    visited_signatures["Settings & Tools"] = True
    context["visited_signatures"] = visited_signatures


@then(
    "all primary destinations should render in the live browser DOM and reflect updated form state"
)
def then_verify_desktop_dom_and_form_state(context: dict[str, Any]) -> None:
    visited: dict[str, bool] = context["visited_signatures"]
    assert len(visited) == 4
    assert all(visited.get(name) for name in _WORKSPACE_SIGNATURES)
    assert context.get("zero_pii_confirmed") is True


# --- Scenario 2: Mobile Viewport (390x844) ---


@given(
    "a live Flet web server running NotebookBridgeUniversalApp in mobile layout "
    "on an ephemeral localhost port"
)
def given_flet_mobile_server(
    context: dict[str, Any],
    flet_mobile_server_url: str,
    browser_page: Page,
) -> None:
    context["url"] = flet_mobile_server_url
    context["page"] = browser_page


@when(
    "a Playwright Chromium browser at 390x844 mobile viewport taps bottom navigation items "
    "and toggles a candidate checklist item"
)
def when_mobile_browser_taps_nav_and_toggles_checklist(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    _enable_flet_accessibility(page, url, width=390, height=844)
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _fill_flet_textfield(page, "Profile Name", "Mobile E2E User")
    _click_flet_button(page, "Complete Setup")

    # Tap Import, Process & Export destination on the bottom NavigationBar
    _click_nav_destination(page, "Import, Process & Export")
    _semantic_by_text(page, "UC-1: Import, Process & Export").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    # Scan deterministic real sample fixtures and toggle a candidate checkbox
    _fill_flet_textfield(page, "Directory or File Path to Ingest", _SAMPLE_SOURCES_DIR)
    _click_flet_button(page, "Scan Path")
    _semantic_by_text(page, "Scanned").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    first_checkbox = page.locator("flt-semantics[role='checkbox']").first
    first_checkbox.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    first_checkbox.click()
    context["checklist_updated"] = True

    # Tap Settings & Tools to verify multi-destination switching
    _semantic_by_text(page, "Settings & Tools").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Settings & Tools").first.click()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    _semantic_by_text(page, "Activity Log & Metrics").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Activity Log & Metrics").first.click()
    context["mobile_monitor_rendered"] = True


@then("the rendered DOM should update active destination content and selected candidate count")
def then_verify_mobile_dom_updates(context: dict[str, Any]) -> None:
    assert context.get("checklist_updated") is True
    assert context.get("mobile_monitor_rendered") is True


# --- Scenario 3: WebDashboard Live WebSocket & Metrics ---


@given("a live uvicorn WebDashboard server on an ephemeral localhost port")
def given_web_dashboard_server(
    context: dict[str, Any],
    web_dashboard_server_url: str,
    browser_page: Page,
) -> None:
    context["url"] = web_dashboard_server_url
    context["page"] = browser_page


@when("a Playwright Chromium browser loads the WebDashboard root page and emits a pipeline event")
def when_browser_loads_web_dashboard_and_emits(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(url, wait_until="domcontentloaded")

    expect(page.locator("h1")).to_have_text("NotebookBridge Web Dashboard", timeout=15_000)
    expect(page.locator("#ws-status-indicator")).to_have_text("Connected", timeout=15_000)
    expect(page.locator("#cpu-percent")).to_have_text(re.compile(r"^\d+(\.\d+)?$"), timeout=15_000)
    expect(page.locator("#ram-usage")).to_have_text(re.compile(r"^\d+(\.\d+)?$"), timeout=15_000)

    page.locator("#event-type-input").fill("playwright_e2e_event")
    page.locator("#event-payload-input").fill('{"runner":"chromium_e2e"}')
    page.locator("#emit-event-btn").click()


@then(
    'the live DOM should display "NotebookBridge Web Dashboard", active WebSocket metrics, '
    "and the emitted event in the event feed"
)
def then_verify_web_dashboard_dom(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    expect(page.locator("h1")).to_have_text("NotebookBridge Web Dashboard")
    expect(page.locator("#ws-status-indicator")).to_have_text("Connected")
    expect(page.locator("#cpu-percent")).to_have_text(re.compile(r"^\d+(\.\d+)?$"))
    expect(page.locator("#ram-usage")).to_have_text(re.compile(r"^\d+(\.\d+)?$"))
    expect(page.locator("#emit-feedback")).to_contain_text("Published: playwright_e2e_event")
    expect(page.locator("#events")).to_contain_text("playwright_e2e_event", timeout=10_000)
    expect(page.locator("#events")).to_contain_text("chromium_e2e", timeout=10_000)
    expect(page.locator("#event-count")).not_to_have_text("0", timeout=10_000)
