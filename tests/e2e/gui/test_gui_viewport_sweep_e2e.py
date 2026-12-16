"""Tier 2 Playwright multi-viewport sweep E2E test for Feature 28.3."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Locator, Page

_FLET_BOOT_TIMEOUT_MS = 60_000
_UI_ACTION_TIMEOUT_MS = 30_000

VIEWPORTS: list[tuple[str, int, int]] = [
    ("desktop", 1280, 800),
    ("desktop", 1440, 900),
    ("mobile", 375, 667),
    ("mobile", 390, 844),
    ("mobile", 412, 915),
]


def _enable_flet_accessibility(page: Page, url: str, *, width: int, height: int) -> None:
    """Open a Flet web URL at the requested viewport and activate Flutter semantics DOM."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto(url, wait_until="domcontentloaded")
    placeholder = page.locator("flt-semantics-placeholder")
    placeholder.wait_for(state="attached", timeout=_FLET_BOOT_TIMEOUT_MS)
    placeholder.evaluate("el => el.click()")
    page.locator("flt-semantics").first.wait_for(state="attached", timeout=_FLET_BOOT_TIMEOUT_MS)


def _semantic_by_text(page: Page, text: str) -> Locator:
    """Locate a Flutter Web semantic node matching aria-label or child text."""
    css_escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return page.locator(f'flt-semantics[aria-label*="{css_escaped}"]').or_(
        page.locator("flt-semantics", has_text=text)
    )


@pytest.mark.gui_e2e
@scenario(
    "../../features/e2e/cross_platform_linux_parity.feature",
    "Playwright Chromium renders all desktop and mobile viewports without horizontal overflow",
)
def test_viewport_sweep_e2e() -> None:
    """Scenario 4: Multi-viewport rendering sweep across desktop and mobile."""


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
    return {}


@given("a live Flet web server running NotebookBridgeUniversalApp for viewport sweeps")
def given_live_flet_server(
    flet_desktop_server_url: str,
    playwright_browser: Browser,
    context: dict[str, Any],
) -> None:
    context["server_url"] = flet_desktop_server_url
    context["browser"] = playwright_browser


@when(
    "Playwright Chromium opens desktop viewports 1280x800 and 1440x900 "
    "and mobile viewports 375x667, 390x844, and 412x915"
)
def when_chromium_opens_viewports(context: dict[str, Any]) -> None:
    browser: Browser = context["browser"]
    server_url: str = context["server_url"]
    results: list[dict[str, Any]] = []

    for kind, width, height in VIEWPORTS:
        ctx = browser.new_context(viewport={"width": width, "height": height})
        try:
            page = ctx.new_page()
            _enable_flet_accessibility(page, server_url, width=width, height=height)

            # Condition-based wait for Setup & Preferences headline or banner
            wizard_locator = _semantic_by_text(page, "Setup & Preferences").first
            wizard_locator.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)

            # Verify navigation controls exist (buttons, tabs, or drawer triggers)
            buttons = page.locator('flt-semantics[role="button"]')
            buttons.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
            has_nav_controls = buttons.count() > 0

            # Condition-based check for zero horizontal overflow
            page.wait_for_function(
                "() => document.documentElement.scrollWidth <= window.innerWidth",
                timeout=_UI_ACTION_TIMEOUT_MS,
            )
            no_overflow = bool(
                page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
            )

            results.append(
                {
                    "kind": kind,
                    "width": width,
                    "height": height,
                    "wizard_visible": wizard_locator.is_visible(),
                    "has_nav_controls": has_nav_controls,
                    "no_overflow": no_overflow,
                }
            )
        finally:
            ctx.close()

    context["viewport_results"] = results


@then(
    "each viewport renders Setup & Preferences with visible navigation "
    "controls and zero horizontal overflow"
)
def then_each_viewport_renders_cleanly(context: dict[str, Any]) -> None:
    results: list[dict[str, Any]] = context["viewport_results"]
    assert len(results) == len(VIEWPORTS)

    for item in results:
        w, h = item["width"], item["height"]
        assert item["wizard_visible"] is True, f"Setup & Preferences not visible at {w}x{h}"
        assert item["has_nav_controls"] is True, f"Navigation controls missing at {w}x{h}"
        assert item["no_overflow"] is True, f"Horizontal overflow detected at {w}x{h}"
