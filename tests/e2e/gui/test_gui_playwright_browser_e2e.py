"""Tier 2 Playwright rendered-UI E2E tests for Flet --web and WebDashboard."""

from __future__ import annotations

import re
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
    _click_flet_tab,
    _click_open_navigation,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _semantic_by_text,
    _wait_for_drawer_closed,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page

scenarios("../../features/e2e/gui_playwright_browser_e2e.feature")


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
    "a Playwright Chromium browser at 1280x800 viewport navigates all 6 workspaces "
    "and submits Setup and Settings forms"
)
def when_desktop_browser_navigates_and_submits(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["url"]
    _enable_flet_accessibility(page, url, width=1280, height=800)

    _semantic_by_text(page, "Setup Wizard").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )

    # Interact with Setup & Presets form and 1-Click Zero-PII Config action
    _fill_flet_textfield(page, "Profile Name", "Desktop E2E User")
    _click_flet_button(page, "1-Click Zero-PII Config")
    zero_pii_status = _semantic_by_text(page, "zero-pii-user@example.com").first
    zero_pii_status.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    context["zero_pii_confirmed"] = True

    visited_signatures: dict[str, bool] = {}
    navigation_order = [
        "Sources & Discovery",
        "Process & Targets",
        "Audio Studio",
        "Monitor & Extract",
        "State, Settings & Diagnostics",
        "Setup & Presets",
    ]
    for workspace_name in navigation_order:
        _click_open_navigation(page)
        drawer_item = page.get_by_role("button", name=re.compile(re.escape(workspace_name))).last
        drawer_item.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
        drawer_item.click()
        _wait_for_drawer_closed(page)

        sig_text = _WORKSPACE_SIGNATURES[workspace_name]
        _semantic_by_text(page, sig_text).first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        visited_signatures[workspace_name] = True

    # Navigate back to State, Settings & Diagnostics -> Settings & Overrides and submit form
    _click_open_navigation(page)
    settings_ws = page.get_by_role(
        "button", name=re.compile(re.escape("State, Settings & Diagnostics"))
    ).last
    settings_ws.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    settings_ws.click()
    _wait_for_drawer_closed(page)

    _click_flet_tab(page, "Settings & Overrides")
    _fill_flet_textfield(page, "Maximum Words Cap (max_words)", "250000")
    _click_flet_button(page, "Reset to Defaults")
    reset_status = _semantic_by_text(page, "Configuration reset to defaults.").first
    reset_status.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)

    context["visited_signatures"] = visited_signatures
    context["settings_reset_confirmed"] = True


@then("all 6 workspaces should render in the live browser DOM and reflect updated form state")
def then_verify_desktop_dom_and_form_state(context: dict[str, Any]) -> None:
    visited: dict[str, bool] = context["visited_signatures"]
    assert len(visited) == 6
    assert all(visited.get(name) for name in _WORKSPACE_SIGNATURES)
    assert context.get("zero_pii_confirmed") is True
    assert context.get("settings_reset_confirmed") is True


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

    _semantic_by_text(page, "Setup Wizard").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )

    # Tap Sources & Discovery destination on the bottom NavigationBar
    sources_nav = page.get_by_role("tab", name=re.compile(r"Sources & Discovery")).first
    sources_nav.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    sources_nav.click()

    # Scan deterministic real sample fixtures via Local & Cloud tab
    _click_flet_tab(page, "Local & Cloud")
    _fill_flet_textfield(page, "Local Directory Path", _SAMPLE_SOURCES_DIR)
    _click_flet_button(page, "Scan Local Path")
    _semantic_by_text(page, "Scanned sources from").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Return to Source Checklist tab and toggle a candidate checkbox
    _click_flet_tab(page, "Source Checklist")
    _semantic_by_text(page, "Selected: 3 / 3").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    first_checkbox = page.get_by_role("checkbox", name=re.compile(r"words\)")).first
    first_checkbox.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    first_checkbox.click()

    _semantic_by_text(page, "Selected: 2 / 3").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    context["checklist_updated"] = True

    # Tap Monitor & Extract on bottom NavigationBar to verify multi-destination switching
    monitor_nav = page.get_by_role("tab", name=re.compile(r"Monitor & Extract")).first
    monitor_nav.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    monitor_nav.click()
    _semantic_by_text(page, "Live Monitor & Tray").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    context["mobile_monitor_rendered"] = True


@then("the rendered DOM should update active workspace content and selected candidate count")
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
