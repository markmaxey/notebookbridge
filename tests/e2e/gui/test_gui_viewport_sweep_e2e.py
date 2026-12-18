"""Tier 2 Playwright multi-viewport sweep E2E test for Feature 28.3 & 38.4."""

from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _capture_viewport_screenshot,
    _click_nav_destination,
    _enable_flet_accessibility,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from pathlib import Path

    from playwright.sync_api import Browser

VIEWPORTS: list[tuple[str, int, int]] = [
    ("desktop", 1280, 800),
    ("desktop", 1440, 900),
    ("mobile", 375, 667),
    ("mobile", 390, 844),
    ("mobile", 412, 915),
]


@pytest.mark.gui_e2e
@scenario(
    "../../features/e2e/cross_platform_linux_parity.feature",
    "Playwright Chromium renders all desktop and mobile viewports without horizontal overflow",
)
def test_viewport_sweep_e2e() -> None:
    """Scenario 4: Multi-viewport rendering sweep across desktop and mobile."""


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
            _click_nav_destination(page, "Settings & Tools")

            # Condition-based wait for Setup & Preferences headline or banner
            wizard_locator = _semantic_by_text(page, "Setup & Preferences").first
            wizard_locator.wait_for(state="visible", timeout=_FLET_BOOT_TIMEOUT_MS)

            # Verify navigation controls exist and have non-zero in-viewport bounding boxes
            buttons = page.locator('flt-semantics[role="button"]')
            buttons.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
            has_nav_controls = buttons.count() > 0
            profile_field = page.get_by_label(re.compile(re.escape("Profile Name"))).first
            profile_box = _assert_bounding_box_in_viewport(
                page, profile_field, label=f"Profile Name ({width}x{height})"
            )

            # Condition-based check for zero horizontal overflow
            page.wait_for_function(
                "() => document.documentElement.scrollWidth <= window.innerWidth",
                timeout=_UI_ACTION_TIMEOUT_MS,
            )
            no_overflow = bool(
                page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
            )

            screenshot_path: Path | None = None
            if (width, height) in ((1280, 800), (375, 667)):
                screenshot_path = _capture_viewport_screenshot(
                    page, f"viewport_sweep_{kind}_{width}x{height}.png"
                )

            results.append(
                {
                    "kind": kind,
                    "width": width,
                    "height": height,
                    "wizard_visible": wizard_locator.is_visible(),
                    "has_nav_controls": has_nav_controls,
                    "profile_box": profile_box,
                    "no_overflow": no_overflow,
                    "screenshot_path": screenshot_path,
                }
            )
        finally:
            with contextlib.suppress(Exception):
                page.close()
            with contextlib.suppress(Exception):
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
        assert item["profile_box"]["width"] > 0, f"Profile field collapsed at {w}x{h}"
        assert item["no_overflow"] is True, f"Horizontal overflow detected at {w}x{h}"
        if (w, h) in ((1280, 800), (375, 667)):
            shot: Path | None = item["screenshot_path"]
            assert shot is not None
            assert shot.is_file()
            assert shot.stat().st_size > 0
