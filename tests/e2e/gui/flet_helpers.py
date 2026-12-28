"""Shared Playwright Flet Web semantics helpers for GUI E2E tests."""

from __future__ import annotations

import contextlib
import getpass
import os
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator, Page

_SAMPLE_SOURCES_DIR = str(Path(__file__).resolve().parents[2] / "fixtures" / "sample_sources")

_WORKSPACE_SIGNATURES: dict[str, str] = {
    "Add & Sync Sources": "Add & Sync Sources",
    "Source Library": "Source Library",
    "Compact a Notebook": "Compact a Notebook",
    "Merge Notebooks": "Merge Notebooks",
    "Settings & Tools": "Setup & Preferences",
}

_FLET_BOOT_TIMEOUT_MS = 60_000
_UI_ACTION_TIMEOUT_MS = 30_000


def _get_e2e_screenshot_dir() -> Path:
    """Return and create the screenshot capture directory under /tmp/opencode-$USER."""
    raw = os.environ.get("E2E_SCREENSHOT_DIR")
    out = (
        Path(raw)
        if raw
        else Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "e2e-screenshots"
    )
    out.mkdir(parents=True, exist_ok=True)
    return out


def _capture_viewport_screenshot(page: Page, filename: str) -> Path:
    """Wait for rendering frames to settle and capture a full-page Playwright screenshot."""
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    out_path = _get_e2e_screenshot_dir() / filename
    out_path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out_path), full_page=True)
    assert out_path.is_file(), f"Screenshot capture failed: {out_path}"
    assert out_path.stat().st_size > 0, f"Screenshot capture empty: {out_path}"
    return out_path


def _enable_flet_accessibility(page: Page, url: str, *, width: int, height: int) -> None:
    """Open a Flet web URL at the requested viewport and activate Flutter semantics DOM."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto(url, wait_until="domcontentloaded")
    placeholder = page.locator("flt-semantics-placeholder")
    placeholder.wait_for(state="attached", timeout=_FLET_BOOT_TIMEOUT_MS)
    placeholder.dispatch_event("click")
    page.locator("flt-semantics").first.wait_for(state="attached", timeout=_FLET_BOOT_TIMEOUT_MS)


def _semantic_by_text(page: Page, text: str) -> Locator:
    """Locate a Flutter Web semantic node matching aria-label or child text."""
    css_escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return page.locator(f'flt-semantics[aria-label*="{css_escaped}"]').or_(
        page.locator("flt-semantics", has_text=text)
    )


def _wait_for_drawer_closed(page: Page) -> None:
    """Wait until the NavigationDrawer Dismiss scrim finishes closing."""
    drawer_scrim = page.locator('flt-semantics[role="button"]', has_text=re.compile(r"^Dismiss$"))
    create_issue_btn = page.get_by_role("button", name=re.compile(r"^Create GitHub Issue$"))
    if create_issue_btn.count() == 0:
        expect(drawer_scrim).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)


def _scroll_into_flutter_view(page: Page, locator: Locator) -> None:
    """Scroll Flutter Web container away from sticky headers and footers."""
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    min_y = 160 if viewport["height"] >= 700 else 130
    max_bottom = int(viewport["height"]) - 150
    box = locator.bounding_box()
    if box is not None and min_y <= box["y"] and box["y"] + box["height"] <= max_bottom:
        return
    page.mouse.move(viewport["width"] / 2, viewport["height"] / 2)
    for _ in range(18):
        box = locator.bounding_box()
        if box is not None and min_y <= box["y"] and box["y"] + box["height"] <= max_bottom:
            break
        delta = -200 if (box is not None and box["y"] < min_y) else 200
        page.mouse.wheel(0, delta)
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )


def _assert_bounding_box_in_viewport(
    page: Page,
    locator: Locator,
    *,
    label: str = "",
) -> dict[str, float]:
    """Assert locator has a non-zero bounding box contained within the viewport."""
    locator.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    box = locator.bounding_box()
    if box is None or box["y"] < 0 or box["y"] + box["height"] > viewport["height"]:
        with contextlib.suppress(Exception):
            locator.scroll_into_view_if_needed(timeout=3_000)
        box = locator.bounding_box()
    target_desc = label or "locator"
    assert box is not None, f"Missing bounding_box for {target_desc}"
    assert box["width"] > 0, f"Collapsed zero-width bounding_box for {target_desc}: {box}"
    assert box["height"] > 0, f"Collapsed zero-height bounding_box for {target_desc}: {box}"
    assert box["x"] >= -1.0, f"Element {target_desc} clipped on left edge: {box}"
    assert box["x"] + box["width"] <= viewport["width"] + 1.0, (
        f"Element {target_desc} overflows viewport width {viewport['width']}: {box}"
    )
    assert box["y"] >= -1.0, f"Element {target_desc} clipped above top edge: {box}"
    assert box["y"] + box["height"] <= viewport["height"] + 1.0, (
        f"Element {target_desc} overflows viewport height {viewport['height']}: {box}"
    )
    return dict(box)


def _click_open_navigation(page: Page) -> None:
    """Click the AppBar navigation drawer toggle button in Flutter Web."""
    _wait_for_drawer_closed(page)
    dismiss = page.locator('flt-semantics[role="button"]', has_text=re.compile(r"^Dismiss$"))
    named_btn = page.get_by_role("button", name=re.compile(r"Open Navigation"))
    if named_btn.count() > 0:
        _assert_bounding_box_in_viewport(page, named_btn.first, label="Open Navigation")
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
                _assert_bounding_box_in_viewport(page, btn, label="Open Navigation tooltip")
                btn.click()
                dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
                return

    for idx in range(button_count):
        btn = buttons.nth(idx)
        box = btn.bounding_box()
        if box is not None and box["y"] < 64 and box["x"] < 64 and box["width"] <= 64:
            _assert_bounding_box_in_viewport(page, btn, label="Open Navigation top-left")
            btn.click()
            dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
            return

    _assert_bounding_box_in_viewport(page, buttons.first, label="Open Navigation fallback")
    buttons.first.click()
    dismiss.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)


def _click_flet_button(page: Page, label: str) -> None:
    """Click a Flet button control in the Flutter Web semantics tree via real Playwright click."""
    candidates = page.get_by_role("button", name=re.compile(re.escape(label)))
    candidates.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    exact = page.get_by_role("button", name=re.compile(rf"^\s*{re.escape(label)}\s*$"))
    btn = exact.first if exact.count() > 0 else candidates.last
    btn.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, btn)
    _assert_bounding_box_in_viewport(page, btn, label=label)
    _wait_for_locator_settled(btn)
    btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _click_flet_tab(page: Page, label: str) -> None:
    """Select a Flet TabBar tab in the Flutter Web semantics tree via real Playwright click."""
    tab = page.get_by_role("tab", name=re.compile(re.escape(label))).first
    tab.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, tab)
    _assert_bounding_box_in_viewport(page, tab, label=label)
    _wait_for_locator_settled(tab)
    tab.click(timeout=_UI_ACTION_TIMEOUT_MS)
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
    if expected.startswith(("http://", "https://")):
        return actual == expected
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


def _settle_and_clear_flet_textfield(
    page: Page,
    field: Locator,
    *,
    is_last_attempt: bool,
) -> bool:
    """Wait for Flutter Web text-channel attach, clear existing text, and verify empty."""
    # Let Flutter Web DomTextEditingStrategy attach and hydrate the focused input.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    page.wait_for_function("() => document.activeElement !== null")

    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.press("Backspace")
    if field.input_value():
        field.evaluate("el => el.select()")
        page.keyboard.press("Backspace")
    try:
        expect(field).to_have_value("", timeout=2_000)
    except AssertionError:
        if is_last_attempt:
            raise
        return False
    return True


def _focus_and_clear_flet_textfield(
    page: Page,
    field: Locator,
    *,
    is_last_attempt: bool,
) -> bool:
    """Focus a settled Flet TextField and clear its existing text."""
    _scroll_into_flutter_view(page, field)
    _wait_for_locator_settled(field)
    _assert_bounding_box_in_viewport(page, field, label="textfield")
    field.click()
    try:
        expect(field).to_be_focused(timeout=5_000)
    except AssertionError:
        field.focus()
        try:
            expect(field).to_be_focused(timeout=5_000)
        except AssertionError:
            if is_last_attempt:
                raise
            return False
    return _settle_and_clear_flet_textfield(page, field, is_last_attempt=is_last_attempt)


def _resolve_textfield_locator(page: Page, label: str) -> Locator:
    """Resolve a Flet TextField locator by label without colliding with checkbox chips."""
    textbox_matches = page.get_by_role("textbox", name=label)
    with contextlib.suppress(PlaywrightTimeoutError):
        textbox_matches.first.wait_for(state="attached", timeout=5_000)
        return textbox_matches.first
    matches = page.get_by_label(label)
    matches.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    count = matches.count()
    for idx in range(count):
        candidate = matches.nth(idx)
        is_text_input = bool(
            candidate.evaluate(
                "el => (el.tagName === 'INPUT' && el.type !== 'checkbox' && el.type !== 'radio') "
                "|| el.tagName === 'TEXTAREA'"
            )
        )
        if is_text_input:
            return candidate
    return matches.first


_KEYSTROKE_DELAY_MS = 15


def _type_resolved_flet_textfield(
    page: Page,
    field: Locator,
    label: str,
    value: str,
    *,
    use_keyboard_type: bool = True,
    focus_clear_fn: Callable[..., bool] | None = None,
) -> str:
    """Type into a pre-resolved Flet TextField with pacing, WS sync, and retry."""
    field.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, field)
    _assert_bounding_box_in_viewport(page, field, label=label)
    ws_sent: list[bytes] | None = getattr(page, "_flet_ws_sent_frames", None)
    focus_fn = _focus_and_clear_flet_textfield if focus_clear_fn is None else focus_clear_fn

    last_dom_value = ""
    last_ws_count = 0
    for attempt in range(3):
        if not focus_fn(page, field, is_last_attempt=attempt == 2):
            continue

        start_idx = len(ws_sent) if ws_sent is not None else 0
        if value:
            if use_keyboard_type:
                page.keyboard.type(value, delay=_KEYSTROKE_DELAY_MS)
            else:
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
                return last_dom_value

    last_tail = repr(ws_sent[-1][:160]) if ws_sent else "[]"
    msg = (
        f"Failed to sync Flet TextField {label!r} to {value!r} after 3 attempts; "
        f"last_dom_value={last_dom_value!r}, recent_ws_frames={last_ws_count}, "
        f"last_ws_tail={last_tail}"
    )
    raise AssertionError(msg)


def _type_flet_textfield(
    page: Page,
    label: str,
    value: str,
    *,
    use_keyboard_type: bool = True,
) -> str:
    """Type into a Flet TextField with real keyboard input and verify persisted value."""
    field = _resolve_textfield_locator(page, label)
    return _type_resolved_flet_textfield(
        page,
        field,
        label,
        value,
        use_keyboard_type=use_keyboard_type,
    )


def _fill_flet_textfield(page: Page, label: str, value: str) -> None:
    """Fill a Flet TextField via real Chromium keyboard typing and wait for Flet WebSocket sync."""
    _type_flet_textfield(page, label, value, use_keyboard_type=True)


def _click_nav_destination(page: Page, label: str) -> None:
    """Click a NavigationRail or NavigationBar destination in Flutter Web semantics."""
    tab_pattern = re.compile(rf"{re.escape(label)}\s+Tab\s+\d+\s+of\s+\d+")
    tab_loc = page.get_by_role("button", name=tab_pattern).or_(
        page.get_by_role("tab", name=tab_pattern)
    )
    exact_pattern = re.compile(rf"^\s*{re.escape(label)}\s*$")
    exact_loc = page.get_by_role("button", name=exact_pattern).or_(
        page.get_by_role("tab", name=exact_pattern)
    )
    pattern = re.compile(re.escape(label))
    fallback_loc = page.get_by_role("button", name=pattern).or_(
        page.get_by_role("tab", name=pattern)
    )
    last_err: PlaywrightTimeoutError | None = None
    for _attempt in range(3):
        fallback_loc.first.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
        if tab_loc.count() > 0:
            btn = tab_loc.first
        elif exact_loc.count() > 0:
            btn = exact_loc.last
        else:
            btn = fallback_loc.last
        try:
            btn.wait_for(state="visible", timeout=5_000)
            _scroll_into_flutter_view(page, btn)
            _assert_bounding_box_in_viewport(page, btn, label=label)
            _wait_for_locator_settled(btn)
            btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
        except PlaywrightTimeoutError as exc:
            last_err = exc
            # Dismiss transient hover tooltips that can rebuild Flutter semantics
            page.mouse.move(0, 0)
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
        else:
            return
    if last_err is not None:
        raise last_err


def _click_source_chip(page: Page, label: str) -> None:
    """Click a Step 1 source-type chip after scrolling and waiting for it to settle."""
    chip = _semantic_by_text(page, label).first
    chip.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, chip)
    _assert_bounding_box_in_viewport(page, chip, label=label)
    _wait_for_locator_settled(chip)
    chip.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _scan_path_via_enter(page: Page, target_path: str) -> None:
    """Type a directory or file path into the Step 1 path field and press Enter to scan."""
    _type_flet_textfield(page, "Directory or File Path to Ingest", target_path)
    page.keyboard.press("Enter")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _select_flet_dropdown_by_label(page: Page, label: str, option_text: str) -> None:
    """Open a Flet Dropdown matching label and pick an option from the rendered menu."""
    named = page.get_by_role("button", name=re.compile(re.escape(label)))
    if named.count() > 0:
        trigger = named.first
    elif label == "Theme Mode":
        expanded_btns = page.locator('flt-semantics[role="button"][aria-expanded]')
        theme_btns = expanded_btns.and_(
            page.get_by_role("button", name=re.compile(r"(System|Light|Dark)"))
        )
        trigger = theme_btns.first if theme_btns.count() > 0 else expanded_btns.first
    else:
        trigger = named.first
    trigger.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, trigger)
    _assert_bounding_box_in_viewport(page, trigger, label=label)
    _wait_for_locator_settled(trigger)
    trigger.click(timeout=_UI_ACTION_TIMEOUT_MS)
    option = (
        page.get_by_role("menuitem", name=re.compile(rf"^{re.escape(option_text)}$"))
        .or_(page.get_by_role("button", name=re.compile(rf"^{re.escape(option_text)}$")))
        .last
    )
    option.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    option.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
