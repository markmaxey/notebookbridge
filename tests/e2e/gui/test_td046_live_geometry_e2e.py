"""Tier 2 live Playwright bounding-box geometry E2E tests for TD-046 UI polish fixes."""

from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect
from pytest_bdd import given, scenario, then, when

from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _SAMPLE_SOURCES_DIR,
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _resolve_textfield_locator,
    _scan_path_via_enter,
    _semantic_by_text,
    _type_flet_textfield,
    _wait_for_locator_settled,
)

if TYPE_CHECKING:
    from pathlib import Path

    from playwright.sync_api import Locator, Page

FEATURE_FILE = "../../features/e2e/td046_live_geometry_e2e.feature"
_NONEXISTENT_ERROR_PATH = "/nonexistent/td046-error-probe-path"
_FOLDER_FIELD_LABELS = ("Workspace Folder", "State Folder", "Downloads Folder")


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Add and Sync Wizard renders a single compact error card inside 960x640 viewport",
)
def test_wizard_single_compact_error_card_960x640_e2e() -> None:
    """Verify single compact error card and accessible Technical Details at 960x640."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Add and Sync Wizard Step 1 and Step 3 bottom controls have scroll clearance at 960x640",
)
def test_wizard_step1_and_step3_scroll_clearance_960x640_e2e() -> None:
    """Verify bottom controls on Step 1 and Step 3 clear the sticky footer at 960x640."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Settings and Tools folder path fields remain wide and interactive at 1280x720 and 960x640",
)
def test_settings_folder_fields_geometry_e2e() -> None:
    """Verify folder path fields keep usable non-collapsed width and stay editable."""


@pytest.fixture(autouse=True)
def _isolate_app_config(_e2e_config_path: Path) -> Any:
    """Ensure tests start without stale config.json and clean up on teardown."""
    if _e2e_config_path.exists():
        with contextlib.suppress(Exception):
            _e2e_config_path.unlink()
    try:
        yield
    finally:
        if _e2e_config_path.exists():
            with contextlib.suppress(Exception):
                _e2e_config_path.unlink()


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


def _settle_frames(page: Page, count: int = 2) -> None:
    """Wait for Flutter Web animation frames to settle."""
    expr = "() => new Promise(r => requestAnimationFrame(r))"
    for _ in range(count):
        page.evaluate(expr)


def _scroll_locator_above_footer(
    page: Page,
    locator: Locator,
    footer_top_y: float,
    *,
    max_steps: int = 24,
) -> dict[str, float]:
    """Scroll inside the central pane with mouse wheel until locator clears footer_top_y."""
    viewport = page.viewport_size or {"width": 960, "height": 640}
    scroll_x = viewport["width"] * 0.6
    scroll_y = max(180.0, footer_top_y * 0.5)
    page.mouse.move(scroll_x, scroll_y)
    min_y = 64.0

    last_box: dict[str, float] | None = None
    for _ in range(max_steps):
        box = locator.bounding_box()
        if box is not None:
            last_box = dict(box)
            bottom_y = box["y"] + box["height"]
            if box["y"] >= min_y and bottom_y < footer_top_y:
                return last_box
            delta = -220 if box["y"] < min_y else 220
        else:
            delta = 220
        page.mouse.wheel(0, delta)
        _settle_frames(page, 2)

    box = locator.bounding_box()
    if box is not None:
        return dict(box)
    if last_box is not None:
        return last_box
    msg = "Unable to obtain bounding_box while scrolling locator above sticky footer"
    raise AssertionError(msg)


def _measure_folder_fields(
    page: Page,
    *,
    min_width: float,
    label_prefix: str,
) -> dict[str, dict[str, float]]:
    """Assert each Settings folder path field is visible, inside viewport, and >= min_width."""
    measurements: dict[str, dict[str, float]] = {}
    for label in _FOLDER_FIELD_LABELS:
        field = _resolve_textfield_locator(page, label)
        field.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
        _wait_for_locator_settled(field)
        box = _assert_bounding_box_in_viewport(
            page,
            field,
            label=f"{label_prefix} {label}",
        )
        assert box["width"] >= min_width, (
            f"{label_prefix} {label!r} width {box['width']:.1f}px is below minimum "
            f"{min_width:.1f}px (box={box})"
        )
        measurements[label] = box
    return measurements


@given("the live Flet desktop web application is opened at 960x640")
def open_flet_app_960x640(browser_page: Page, flet_desktop_server_url: str) -> None:
    _enable_flet_accessibility(browser_page, flet_desktop_server_url, width=960, height=640)
    _semantic_by_text(browser_page, "Add & Sync Sources").first.wait_for(
        state="visible",
        timeout=_FLET_BOOT_TIMEOUT_MS,
    )


@given("the live Flet desktop web application is opened at 1280x720")
def open_flet_app_1280x720(browser_page: Page, flet_desktop_server_url: str) -> None:
    _enable_flet_accessibility(browser_page, flet_desktop_server_url, width=1280, height=720)
    _semantic_by_text(browser_page, "Add & Sync Sources").first.wait_for(
        state="visible",
        timeout=_FLET_BOOT_TIMEOUT_MS,
    )


@given("the user is on the Add and Sync Sources wizard Step 1")
def ensure_wizard_step_1(browser_page: Page) -> None:
    _semantic_by_text(browser_page, "Step 1 of 3: Choose Sources").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )
    _settle_frames(browser_page, 2)


@when("the user scans a nonexistent local source path to trigger an error state")
def scan_nonexistent_path(browser_page: Page) -> None:
    _scan_path_via_enter(browser_page, _NONEXISTENT_ERROR_PATH)
    _semantic_by_text(browser_page, "Technical Details").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )
    _settle_frames(browser_page, 2)


@then("a single error card with an accessible Technical Details expansion tile is rendered")
def assert_single_error_card(browser_page: Page) -> None:
    # Each compact error card renders one interactive "Technical Details" ExpansionTile button.
    # Avoid _semantic_by_text() for counting because Playwright has_text matches ancestor nodes.
    tech_details_tiles = browser_page.get_by_role("button", name=re.compile(r"Technical Details"))
    expect(tech_details_tiles).to_have_count(1, timeout=_UI_ACTION_TIMEOUT_MS)

    # Confirm the error card heading is rendered without duplicate "Validation Failed" headings.
    validation_headings = browser_page.locator(
        "flt-semantics",
        has_text=re.compile(r"^\s*Validation Failed\s*$"),
    )
    assert validation_headings.count() <= 1, (
        "Expected at most 1 standalone 'Validation Failed' heading, "
        f"found {validation_headings.count()}"
    )


@then("the error card and Technical Details tile have non-zero bounding boxes inside the viewport")
def assert_error_card_geometry(browser_page: Page) -> None:
    tech_details = browser_page.get_by_role("button", name=re.compile(r"Technical Details")).first
    _wait_for_locator_settled(tech_details)
    tile_box = _assert_bounding_box_in_viewport(
        browser_page,
        tech_details,
        label="Technical Details expansion tile",
    )
    assert tile_box["width"] >= 80.0, f"Technical Details tile too narrow: {tile_box}"
    assert tile_box["height"] >= 24.0, f"Technical Details tile too short: {tile_box}"

    guidance = browser_page.locator(
        "flt-semantics",
        has_text=re.compile(r"^\s*Validation Failed\s*$"),
    ).first
    if guidance.count() > 0:
        _assert_bounding_box_in_viewport(browser_page, guidance, label="Error card heading")
    else:
        _assert_bounding_box_in_viewport(
            browser_page,
            _semantic_by_text(browser_page, "Validation Failed").first,
            label="Error card heading",
        )


@then("expanding Technical Details reveals the error detail text inside the viewport")
def expand_technical_details_and_assert_geometry(browser_page: Page) -> None:
    tech_details = browser_page.get_by_role("button", name=re.compile(r"Technical Details")).first
    _wait_for_locator_settled(tech_details)
    tech_details.click(timeout=_UI_ACTION_TIMEOUT_MS)

    detail_node = browser_page.locator(
        "flt-semantics",
        has_text=re.compile(re.escape(_NONEXISTENT_ERROR_PATH)),
    ).last
    detail_node.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    _wait_for_locator_settled(detail_node)
    detail_box = _assert_bounding_box_in_viewport(
        browser_page,
        detail_node,
        label="Technical Details error body",
    )
    assert detail_box["height"] > 0.0, f"Expanded error detail has zero height: {detail_box}"


@when("the user scans the sample sources directory on Step 1")
def scan_sample_sources(browser_page: Page) -> None:
    _scan_path_via_enter(browser_page, _SAMPLE_SOURCES_DIR)
    next_btn = browser_page.get_by_role("button", name=re.compile(r"Next:\s*Clean\s*&\s*Inspect"))
    expect(next_btn.first).to_be_enabled(timeout=_UI_ACTION_TIMEOUT_MS)
    _settle_frames(browser_page, 2)


@then(
    "scrolling Step 1 brings the bottom candidate controls into view "
    "with positive clearance above the sticky footer"
)
def assert_step1_scroll_clearance(browser_page: Page) -> None:
    viewport = browser_page.viewport_size or {"width": 960, "height": 640}
    footer_btn = browser_page.get_by_role(
        "button",
        name=re.compile(r"Next:\s*Clean\s*&\s*Inspect"),
    ).first
    footer_box = _assert_bounding_box_in_viewport(
        browser_page,
        footer_btn,
        label="Step 1 sticky footer button",
    )
    footer_top_y = footer_box["y"]

    # Bottom candidate list controls include the Clear button or candidate checkboxes.
    clear_btn = browser_page.get_by_role("button", name=re.compile(r"^Clear(\s+All)?$"))
    target = (
        clear_btn.last
        if clear_btn.count() > 0
        else browser_page.locator('flt-semantics[role="checkbox"]').last
    )
    target.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)

    target_box = _scroll_locator_above_footer(browser_page, target, footer_top_y)
    target_bottom_y = target_box["y"] + target_box["height"]
    footer_clearance = footer_top_y - target_bottom_y
    viewport_clearance = viewport["height"] - target_bottom_y

    assert target_box["width"] > 0.0, f"Step 1 bottom control has collapsed width: {target_box}"
    assert target_box["height"] > 0.0, f"Step 1 bottom control has collapsed height: {target_box}"
    assert footer_clearance > 0.0, (
        f"Step 1 bottom control lacks clearance above sticky footer: "
        f"control_bottom={target_bottom_y:.1f}, footer_top={footer_top_y:.1f}, "
        f"clearance={footer_clearance:.1f}"
    )
    assert viewport_clearance > 0.0, (
        f"Step 1 bottom control overflows viewport bottom: "
        f"control_bottom={target_bottom_y:.1f}, viewport_h={viewport['height']}"
    )


@when("the user verifies bundles on Step 2 and proceeds to Step 3")
def verify_step2_and_go_step3(browser_page: Page) -> None:
    _click_flet_button(browser_page, "Next: Clean & Inspect")
    _semantic_by_text(browser_page, "Step 2 of 3: Clean, Compact & Inspect").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )
    _click_flet_button(browser_page, "Build & Verify Bundles")

    next_step3_btn = browser_page.get_by_role(
        "button",
        name=re.compile(r"Next:\s*Choose\s*Destinations\s*&\s*Sync"),
    ).first
    expect(next_step3_btn).to_be_enabled(timeout=_UI_ACTION_TIMEOUT_MS)
    _click_flet_button(browser_page, "Next: Choose Destinations & Sync")
    _semantic_by_text(browser_page, "Step 3 of 3: Choose Destinations & Sync").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )
    _settle_frames(browser_page, 2)


@then(
    "scrolling Step 3 brings the Auto-Update Background Schedule button into view "
    "with positive clearance above the sticky footer"
)
def assert_step3_scroll_clearance(browser_page: Page) -> None:
    viewport = browser_page.viewport_size or {"width": 960, "height": 640}
    footer_btn = browser_page.get_by_role(
        "button",
        name=re.compile(r"Back:\s*Clean\s*&\s*Inspect"),
    ).first
    footer_box = _assert_bounding_box_in_viewport(
        browser_page,
        footer_btn,
        label="Step 3 sticky footer button",
    )
    footer_top_y = footer_box["y"]

    schedule_btn = browser_page.get_by_role(
        "button",
        name=re.compile(r"Register\s+Auto-Update\s+Schedule"),
    ).first
    schedule_btn.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)

    btn_box = _scroll_locator_above_footer(browser_page, schedule_btn, footer_top_y)
    btn_bottom_y = btn_box["y"] + btn_box["height"]
    footer_clearance = footer_top_y - btn_bottom_y
    viewport_clearance = viewport["height"] - btn_bottom_y

    assert btn_box["width"] > 0.0, f"Step 3 schedule button has collapsed width: {btn_box}"
    assert btn_box["height"] > 0.0, f"Step 3 schedule button has collapsed height: {btn_box}"
    assert footer_clearance > 0.0, (
        f"Step 3 schedule button lacks clearance above sticky footer: "
        f"btn_bottom={btn_bottom_y:.1f}, footer_top={footer_top_y:.1f}, "
        f"clearance={footer_clearance:.1f}"
    )
    assert viewport_clearance > 0.0, (
        f"Step 3 schedule button overflows viewport bottom: "
        f"btn_bottom={btn_bottom_y:.1f}, viewport_h={viewport['height']}"
    )


@when("the user navigates to Settings and Tools")
def navigate_to_settings(browser_page: Page) -> None:
    _click_nav_destination(browser_page, "Settings & Tools")
    _semantic_by_text(browser_page, "Setup & Preferences").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )
    _settle_frames(browser_page, 2)


@then("all three folder path fields render inside the viewport with desktop width at least 300px")
def assert_desktop_folder_field_widths(browser_page: Page, context: dict[str, Any]) -> None:
    context["desktop_folder_boxes"] = _measure_folder_fields(
        browser_page,
        min_width=300.0,
        label_prefix="1280x720",
    )


@when("the viewport is resized to 960x640")
def resize_viewport_to_960x640(browser_page: Page) -> None:
    browser_page.set_viewport_size({"width": 960, "height": 640})
    _settle_frames(browser_page, 4)


@then("all three folder path fields render inside the viewport with width at least 200px")
def assert_compact_folder_field_widths(browser_page: Page, context: dict[str, Any]) -> None:
    compact_boxes = _measure_folder_fields(
        browser_page,
        min_width=200.0,
        label_prefix="960x640",
    )
    desktop_boxes: dict[str, dict[str, float]] = context.get("desktop_folder_boxes", {})
    for label in _FOLDER_FIELD_LABELS:
        if label in desktop_boxes:
            assert desktop_boxes[label]["width"] >= compact_boxes[label]["width"], (
                f"Expected desktop width for {label!r} ({desktop_boxes[label]['width']:.1f}px) "
                f">= compact width ({compact_boxes[label]['width']:.1f}px)"
            )


@then("the Workspace Folder field remains editable via real keyboard input")
def assert_workspace_folder_editable(browser_page: Page, tmp_path: Path) -> None:
    field = _resolve_textfield_locator(browser_page, "Workspace Folder")
    original_value = field.input_value()
    probe_value = str(tmp_path / "td046-workspace-probe")
    _type_flet_textfield(browser_page, "Workspace Folder", probe_value)
    assert field.input_value() == probe_value, (
        f"Expected Workspace Folder to accept typed value {probe_value!r}, "
        f"got {field.input_value()!r}"
    )
    if original_value and original_value != probe_value:
        _type_flet_textfield(browser_page, "Workspace Folder", original_value)
