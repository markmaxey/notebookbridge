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

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

scenarios("../../features/80_gui_playwright_browser_e2e.feature")

_SAMPLE_SOURCES_DIR = str(Path(__file__).resolve().parents[2] / "fixtures" / "sample_sources")

_WORKSPACE_SIGNATURES: dict[str, str] = {
    "Setup & Presets": "Setup Wizard",
    "Sources & Discovery": "Source Checklist",
    "Process & Targets": "Clean, Prune & Cluster",
    "Audio Studio": "Studio Generator",
    "Monitor & Extract": "Live Monitor & Tray",
    "State, Settings & Diagnostics": "State Inspector",
}

_FLET_BOOT_TIMEOUT_MS = 60_000
_UI_ACTION_TIMEOUT_MS = 30_000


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


def _wait_for_drawer_closed(page: Page) -> None:
    """Wait until the NavigationDrawer Dismiss scrim finishes closing."""
    dismiss = page.locator('flt-semantics[role="button"]', has_text=re.compile(r"^Dismiss$"))
    expect(dismiss).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)


def _click_open_navigation(page: Page) -> None:
    """Click the AppBar navigation drawer toggle button in Flutter Web."""
    _wait_for_drawer_closed(page)
    dismiss = page.locator('flt-semantics[role="button"]', has_text=re.compile(r"^Dismiss$"))
    named_btn = page.get_by_role("button", name=re.compile(r"Open Navigation"))
    if named_btn.count() > 0:
        named_btn.first.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
        named_btn.first.click()
        dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
        return

    buttons = page.locator('flt-semantics[role="button"]')
    button_count = buttons.count()
    for idx in range(button_count):
        btn = buttons.nth(idx)
        described_by = btn.get_attribute("aria-describedby") or ""
        for tooltip_id in described_by.split():
            tooltip_el = page.locator(f'[id="{tooltip_id}"]')
            if tooltip_el.count() > 0 and "Open Navigation" in (
                tooltip_el.first.inner_text() or ""
            ):
                btn.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
                btn.click()
                dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
                return

    for idx in range(button_count):
        btn = buttons.nth(idx)
        box = btn.bounding_box()
        if box is not None and box["y"] < 64 and box["x"] < 64 and box["width"] <= 64:
            btn.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
            btn.click()
            dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
            return

    buttons.first.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    buttons.first.click()
    dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)


def _click_flet_button(page: Page, label: str) -> None:
    """Click a Flet button control in the Flutter Web semantics tree."""
    btn = page.get_by_role("button", name=re.compile(re.escape(label))).first
    btn.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    btn.click()


def _click_flet_tab(page: Page, label: str) -> None:
    """Select a Flet TabBar tab in the Flutter Web semantics tree."""
    tab = page.get_by_role("tab", name=re.compile(re.escape(label))).first
    tab.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    box = tab.bounding_box()
    in_viewport = (
        box is not None
        and box["width"] > 0
        and box["height"] > 0
        and 0 <= box["x"] + box["width"] / 2 <= viewport["width"]
        and 0 <= box["y"] + box["height"] / 2 <= viewport["height"]
    )
    if in_viewport:
        tab.click()
    else:
        # Scrollable Flutter TabBar tabs outside the viewport cannot be scrolled via DOM
        # scrollIntoView; invoking click() on the flt-tappable semantics node activates the tab.
        tab.evaluate("el => el.click()")
    expect(tab).to_have_attribute("aria-selected", "true", timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _path_to_regex(val: str) -> re.Pattern[str]:
    parts = [p for p in re.split(r"[/\\]+", val) if p]
    escaped_parts = [re.escape(p) for p in parts]
    pattern_str = r"[/\\]+".join(escaped_parts)
    if val.startswith(("/", "\\")):
        pattern_str = r"[/\\]+" + pattern_str
    flags = re.IGNORECASE if os.name == "nt" else 0
    return re.compile(f"^{pattern_str}$", flags)


def _value_matches_expected(actual: str, expected: str) -> bool:
    if "/" in expected or "\\" in expected:
        return bool(_path_to_regex(expected).match(actual))
    return actual == expected


def _ws_frame_contains_value(frames: list[bytes], expected: str) -> bool:
    if not expected:
        return True
    candidates = {expected.encode("utf-8")}
    if "\\" in expected:
        candidates.add(expected.replace("\\", "/").encode("utf-8"))
    return any(needle in frame for frame in frames for needle in candidates)


def _wait_for_locator_settled(
    locator: Locator,
    *,
    timeout_ms: int = _UI_ACTION_TIMEOUT_MS,
) -> None:
    """Wait until a Flutter Web element's bounding box stops animating and is in-viewport."""
    locator.wait_for(state="visible", timeout=timeout_ms)
    with contextlib.suppress(Exception):
        locator.scroll_into_view_if_needed(timeout=timeout_ms)
    locator.evaluate(
        """(el, timeoutMs) => new Promise((resolve) => {
            const deadline = performance.now() + timeoutMs;
            let prev = null;
            let stableFrames = 0;
            function step() {
                const r = el.getBoundingClientRect();
                const inView = (
                    r.width > 0 && r.height > 0 &&
                    r.left >= 0 && r.right <= window.innerWidth &&
                    r.top >= 0 && r.bottom <= window.innerHeight
                );
                if (
                    inView && prev !== null &&
                    Math.abs(r.left - prev.left) < 0.5 &&
                    Math.abs(r.top - prev.top) < 0.5 &&
                    Math.abs(r.width - prev.width) < 0.5 &&
                    Math.abs(r.height - prev.height) < 0.5
                ) {
                    stableFrames += 1;
                    if (stableFrames >= 3) {
                        resolve(true);
                        return;
                    }
                } else {
                    stableFrames = 0;
                }
                prev = { left: r.left, top: r.top, width: r.width, height: r.height };
                if (performance.now() >= deadline) {
                    resolve(false);
                    return;
                }
                requestAnimationFrame(step);
            }
            requestAnimationFrame(step);
        })""",
        timeout_ms,
    )


def _focus_and_clear_flet_textfield(
    page: Page,
    field: Locator,
    *,
    is_last_attempt: bool,
) -> bool:
    """Focus a settled Flet TextField and clear its existing text."""
    _wait_for_locator_settled(field)
    field.click()
    try:
        expect(field).to_be_focused(timeout=5_000)
    except AssertionError:
        if is_last_attempt:
            raise
        return False
    # Let Flutter Web DomTextEditingStrategy attach and hydrate the focused input.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.wait_for_function("() => document.activeElement !== null")

    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.press("Backspace")
    if field.input_value():
        field.evaluate("el => el.select()")
        page.keyboard.press("Backspace")
    with contextlib.suppress(Exception):
        expect(field).to_have_value("", timeout=2000)
    return True


def _fill_flet_textfield(page: Page, label: str, value: str) -> None:
    """Fill a Flet TextField via real Chromium input and wait for Flet WebSocket sync."""
    field = page.get_by_label(re.compile(re.escape(label))).first
    field.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    ws_sent: list[bytes] | None = getattr(page, "_flet_ws_sent_frames", None)

    last_dom_value = ""
    last_ws_count = 0
    for attempt in range(3):
        if not _focus_and_clear_flet_textfield(page, field, is_last_attempt=attempt == 2):
            continue

        start_idx = len(ws_sent) if ws_sent is not None else 0
        if value:
            page.keyboard.insert_text(value)

        synced = False
        for _ in range(50):
            last_dom_value = field.input_value()
            dom_ok = _value_matches_expected(last_dom_value, value)
            if ws_sent is not None:
                recent = ws_sent[start_idx:]
                last_ws_count = len(recent)
                ws_ok = _ws_frame_contains_value(recent, value)
            else:
                ws_ok = True
            if dom_ok and ws_ok:
                synced = True
                break
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )

        if synced:
            # Verify Flutter did not snap the DOM input back to its prior value on re-render.
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
            last_dom_value = field.input_value()
            if _value_matches_expected(last_dom_value, value):
                return

    msg = (
        f"Failed to sync Flet TextField {label!r} to {value!r} after 3 attempts; "
        f"last_dom_value={last_dom_value!r}, recent_ws_frames={last_ws_count}"
    )
    raise AssertionError(msg)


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
