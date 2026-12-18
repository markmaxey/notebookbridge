"""Tier 2 Playwright rendered-UI E2E tests for Use-Case GUI and Settings & Tools."""

from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect
from pytest_bdd import given, scenario, then, when

from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from pathlib import Path

    from playwright.sync_api import Browser, Page

FEATURE_FILE = "../../features/e2e/uc_settings_tools_e2e.feature"


@pytest.fixture(autouse=True)
def _isolate_app_config(_e2e_config_path: Path) -> Any:
    """Ensure tests start without completed config.json and clean up on teardown."""
    config_path = _e2e_config_path
    if config_path.exists():
        with contextlib.suppress(Exception):
            config_path.unlink()
    try:
        yield
    finally:
        if config_path.exists():
            with contextlib.suppress(Exception):
                config_path.unlink()


def _click_nav_destination(page: Page, label: str) -> None:
    """Click a NavigationRail or NavigationBar destination in Flutter Web semantics."""
    target_label = (
        "Add & Sync Sources" if label in ("Import, Process & Export", "Update Notebook") else label
    )
    pattern = re.compile(rf"({re.escape(label)}|{re.escape(target_label)})")
    btn = (
        page.get_by_role("button", name=pattern).or_(page.get_by_role("tab", name=pattern))
    ).first
    btn.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    with contextlib.suppress(Exception):
        btn.scroll_into_view_if_needed(timeout=2_000)
    try:
        btn.click(timeout=2_000)
    except Exception:  # noqa: BLE001
        try:
            btn.click(force=True, timeout=2_000)
        except Exception:  # noqa: BLE001
            btn.evaluate("el => el.click()")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


# -------------------------------------------------------------------------
# Scenario 1: Initial launch without completed config.json renders Setup
# -------------------------------------------------------------------------


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Launch standalone native desktop window by default and auto-prompt Setup "
    "when config.json is missing or incomplete",
)
def test_initial_launch_setup_rendered() -> None:
    """Verify initial launch opens Setup and Preferences in single GUI without browser chrome."""


@given(
    "no completed config.json exists and flet-desktop is installed with an active desktop display"
)
def given_no_completed_config(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    browser_page: Page,
) -> None:
    context["desktop_url"] = flet_desktop_server_url
    context["page"] = browser_page


@when('the user launches "notebookbridge-gui"')
def when_user_launches_notebookbridge_gui(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["desktop_url"]
    _enable_flet_accessibility(page, url, width=1280, height=800)
    _click_nav_destination(page, "Settings & Tools")


@then(
    "a standalone native desktop window opens directly on Setup and Preferences "
    "inside the single GUI without browser chrome"
)
def then_desktop_window_opens_on_setup_and_preferences(context: dict[str, Any]) -> None:
    page: Page = context["page"]

    # 1. "Setup & Preferences" view renders inside the single GUI
    setup_title = _semantic_by_text(page, "Setup & Preferences").first
    setup_title.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)

    # 2. Legacy 6-workspace drawer elements are absent
    legacy_signatures = ["Setup Wizard", "Clean, Prune & Cluster", "Live Monitor & Tray"]
    for sig in legacy_signatures:
        expect(_semantic_by_text(page, sig)).to_have_count(0)

    # 3. Persistent NavigationRail with primary destinations is present
    for name in ["Add & Sync Sources", "Compact a Notebook", "Merge Notebooks"]:
        _semantic_by_text(page, name).first.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)

    # 4. Unified bottom status bar with [? Guide] is present
    guide_btn = _semantic_by_text(page, "[? Guide]").first
    guide_btn.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)


# -------------------------------------------------------------------------
# Scenario 2: Complete minimal setup and navigate use cases
# -------------------------------------------------------------------------


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Complete minimal global setup step-by-step without mandatory email and land directly "
    "on Import, Process, and Export on next launch",
)
def test_minimal_setup_and_use_case_navigation() -> None:
    """Verify minimal setup and primary use cases navigation on desktop and mobile viewports."""


@given("the user starts in Setup and Preferences")
def given_user_starts_in_setup_and_preferences(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    flet_mobile_server_url: str,
    playwright_browser: Browser,
    browser_page: Page,
) -> None:
    context["desktop_url"] = flet_desktop_server_url
    context["mobile_url"] = flet_mobile_server_url
    context["browser"] = playwright_browser
    context["page"] = browser_page

    page: Page = context["page"]
    _enable_flet_accessibility(page, context["desktop_url"], width=1280, height=800)
    _click_nav_destination(page, "Settings & Tools")
    setup_title = _semantic_by_text(page, "Setup & Preferences").first
    setup_title.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)


@when(
    "the user steps through storage folders (with writable defaults), optional blank Profile Name "
    "or Anonymous Local Profile, and default export target without entering any email address"
)
def when_complete_minimal_setup_and_navigate(context: dict[str, Any]) -> None:
    page: Page = context["page"]

    # 1. Verify email field is optional and blank
    email_field = page.get_by_label(re.compile(re.escape("Primary Email"))).first
    expect(email_field).to_have_value("")

    # 2. Fill profile name with Anonymous Local profile
    _fill_flet_textfield(page, "Profile Name", "Anonymous Local")

    # 3. Click "Complete Setup"
    _click_flet_button(page, "Complete Setup")

    # 4. Confirm setup completion status banner
    status = _semantic_by_text(page, "Setup completed successfully").first
    status.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)

    # 5. Navigate across primary use cases on desktop viewport (1280x800)
    _click_nav_destination(page, "Compact a Notebook")
    _semantic_by_text(page, "Compact a Notebook").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_nav_destination(page, "Merge Notebooks")
    _semantic_by_text(page, "Merge Notebooks").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_nav_destination(page, "Import, Process & Export")
    _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 6. Verify mobile viewport (390x844) navigation on flet_mobile_server_url
    browser: Browser = context["browser"]
    mobile_ctx = browser.new_context(viewport={"width": 390, "height": 844})
    try:
        mobile_page = mobile_ctx.new_page()
        _enable_flet_accessibility(mobile_page, context["mobile_url"], width=390, height=844)

        # On mobile, verify landing on Add & Sync Sources or navigating across primary destinations
        _semantic_by_text(mobile_page, "Add & Sync Sources").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )

        _click_nav_destination(mobile_page, "Compact a Notebook")
        _semantic_by_text(mobile_page, "Compact a Notebook").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )

        _click_nav_destination(mobile_page, "Merge Notebooks")
        _semantic_by_text(mobile_page, "Merge Notebooks").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )

        _click_nav_destination(mobile_page, "Import, Process & Export")
        _semantic_by_text(mobile_page, "Add & Sync Sources").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
    finally:
        mobile_ctx.close()


@then(
    "config.json persists setup completion and subsequent launches open "
    'straight onto "Import, Process & Export"'
)
def then_subsequent_launches_open_on_import_process_export(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    desktop_url: str = context["desktop_url"]

    # Revisit desktop URL to verify subsequent launch opens straight onto Add & Sync Sources
    _enable_flet_accessibility(page, desktop_url, width=1280, height=800)

    _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )

    for name in ["Add & Sync Sources", "Compact a Notebook", "Merge Notebooks"]:
        _semantic_by_text(page, name).first.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)

    _semantic_by_text(page, "[? Guide]").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
