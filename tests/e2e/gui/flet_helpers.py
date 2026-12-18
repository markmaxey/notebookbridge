"""Shared Playwright Flet Web semantics helpers for GUI E2E tests."""

from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

from playwright.sync_api import expect

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

_SAMPLE_SOURCES_DIR = str(Path(__file__).resolve().parents[2] / "fixtures" / "sample_sources")

_WORKSPACE_SIGNATURES: dict[str, str] = {
    "Import, Process & Export": "Add & Sync Sources",
    "Compact a Notebook": "Compact a Notebook",
    "Merge Notebooks": "Merge Notebooks",
    "Settings & Tools": "Setup & Preferences",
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
    btn.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    box = btn.bounding_box()
    if box is None or box["y"] < 0 or box["y"] > viewport["height"] - 50:
        page.mouse.move(viewport["width"] / 2, viewport["height"] / 2)
        for _ in range(10):
            box = btn.bounding_box()
            if box is not None and 50 <= box["y"] <= viewport["height"] - 50:
                break
            delta = -200 if (box is not None and box["y"] < 50) else 200
            page.mouse.wheel(0, delta)
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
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
