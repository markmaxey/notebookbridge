"""Live Playwright E2E test for Issue #64: graceful OCR-unavailable skip in Add & Sync Sources."""

# ruff: noqa: SLF001

from __future__ import annotations

import contextlib
import re
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
import uvicorn
from PIL import Image
from playwright.sync_api import sync_playwright
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import OCREngineAdapter
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from tests.e2e.gui.conftest import _allocate_free_port, _launch_chromium_with_retry
from tests.e2e.gui.flet_helpers import (
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _enable_flet_accessibility,
    _scan_path_via_enter,
    _scroll_into_flutter_view,
    _semantic_by_text,
    _wait_for_locator_settled,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from playwright.sync_api import Browser, ConsoleMessage, Error, Page

FEATURE_FILE = "../../features/e2e/ocr_unavailable_live_e2e.feature"


@dataclass
class _SessionState:
    tmp_path: Path
    config_store: AppConfigStore
    app: NotebookBridgeUniversalApp | None = None
    wizard: Any = None
    mount_error: BaseException | None = None
    mounted: threading.Event = threading.Event()  # noqa: RUF009


_SESSION_LOCK = threading.Lock()
_ACTIVE_SESSION: _SessionState | None = None


def _session_main(page: ft.Page) -> None:
    with _SESSION_LOCK:
        holder = _ACTIVE_SESSION
    assert holder is not None
    try:
        app = NotebookBridgeUniversalApp(
            form_factor="DESKTOP",
            headless=False,
            config_store=holder.config_store,
        )
        app.workspace_state.state_dir = holder.tmp_path / "state"
        app.workspace_state.downloads_dir = holder.tmp_path / "downloads"
        app.workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
        app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
        app.main(page)
        wiz = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)
        holder.app = app
        holder.wizard = wiz
        holder.mounted.set()
    except BaseException as exc:  # noqa: BLE001
        holder.mount_error = exc
        holder.mounted.set()


def _wait_until(predicate: Any, *, timeout: float = 15.0, message: str = "") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        threading.Event().wait(0.05)
    raise AssertionError(message or f"Condition not met within {timeout:.1f}s")


@pytest.fixture(scope="module")
def ocr_flet_server_url() -> Generator[str, None, None]:
    """Run real Flet 1.1.4 ASGI app via uvicorn on an ephemeral port."""
    port = _allocate_free_port()
    asgi_app = ft.run(_session_main, export_asgi_app=True)
    config = uvicorn.Config(
        asgi_app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 30.0
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            msg = "In-process Flet uvicorn server exited before startup"
            raise RuntimeError(msg)
        threading.Event().wait(0.05)
    if not server.started:
        server.should_exit = True
        msg = "Timed out waiting for in-process Flet uvicorn server"
        raise TimeoutError(msg)

    try:
        yield f"http://127.0.0.1:{port}/"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


@pytest.fixture(scope="module")
def ocr_module_browser() -> Generator[Browser, None, None]:
    """Share one headless Chromium browser instance across this module."""
    with sync_playwright() as pw:
        browser = _launch_chromium_with_retry(pw)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def live_ctx(
    tmp_path: Path,
    ocr_flet_server_url: str,
    ocr_module_browser: Browser,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[dict[str, Any], None, None]:
    """Provide an isolated live Flet + Playwright session with OCR unavailable."""
    global _ACTIVE_SESSION  # noqa: PLW0603

    monkeypatch.setattr(OCREngineAdapter, "is_available", lambda _self: False)

    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg_store.save(
        AppConfig(
            setup_completed=True,
            workspace_dir=str(ws_dir),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "downloads"),
        )
    )
    holder = _SessionState(tmp_path=tmp_path, config_store=cfg_store, mounted=threading.Event())
    with _SESSION_LOCK:
        _ACTIVE_SESSION = holder

    context = ocr_module_browser.new_context(viewport={"width": 1280, "height": 720})
    page = context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error" and "favicon" not in msg.text.lower():
            console_errors.append(msg.text)

    def _on_pageerror(err: Error) -> None:
        page_errors.append(str(err))

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)

    try:
        _enable_flet_accessibility(page, ocr_flet_server_url, width=1280, height=720)
        assert holder.mounted.wait(timeout=20.0), "Flet session did not mount within 20s"
        if holder.mount_error is not None:
            raise holder.mount_error
        _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        yield {
            "tmp_path": tmp_path,
            "app": holder.app,
            "wiz": holder.wizard,
            "page": page,
            "console_errors": console_errors,
            "page_errors": page_errors,
        }
    finally:
        with contextlib.suppress(Exception):
            context.close()
        with _SESSION_LOCK:
            if _ACTIVE_SESSION is holder:
                _ACTIVE_SESSION = None


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Scanning a mixed folder with a PNG image when OCR is unavailable renders "
    "the skipped files card in Chromium",
)
def test_ocr_unavailable_graceful_skip_live_e2e() -> None:
    """Verify live Chromium rendering of graceful OCR skip in Add & Sync Sources."""


@given(
    "a live Flet Add and Sync Sources session with OCR unavailable and a folder "
    "containing Markdown and PNG files"
)
def given_live_session_and_mixed_image_folder(live_ctx: dict[str, Any]) -> None:
    folder = live_ctx["tmp_path"] / "ocr_missing_mix"
    folder.mkdir(parents=True, exist_ok=True)
    md_path = folder / "notes.md"
    md_path.write_text("# Sibling Notes\n\nStill stages cleanly.\n", encoding="utf-8")
    png_path = folder / "diagram.png"
    Image.new("RGB", (48, 48), color=(235, 235, 235)).save(png_path, format="PNG")
    live_ctx["folder"] = folder
    live_ctx["md_path"] = md_path
    live_ctx["png_path"] = png_path


@when("the user scans the folder path in Chromium and expands the skipped files banner")
def when_scan_folder_and_expand_skipped_banner(live_ctx: dict[str, Any]) -> None:
    page: Page = live_ctx["page"]
    wiz = live_ctx["wiz"]

    _scan_path_via_enter(page, str(live_ctx["folder"]))
    _wait_until(
        lambda: len(wiz._skipped_placeholders) == 1,
        message="Expected 1 skipped image file after scanning folder with OCR unavailable",
    )
    _semantic_by_text(page, "Skipped files (1)").last.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    tile = page.get_by_role("button", name=re.compile(r"Skipped files \(1\)")).last
    tile.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, tile)
    _assert_bounding_box_in_viewport(page, tile, label="Skipped files (1)")
    _wait_for_locator_settled(tile)
    tile.click(timeout=_UI_ACTION_TIMEOUT_MS)


@then("the Markdown source is staged without any Unexpected Operation Error banner")
def then_markdown_staged_without_error_banner(live_ctx: dict[str, Any]) -> None:
    page: Page = live_ctx["page"]
    app: NotebookBridgeUniversalApp = live_ctx["app"]
    wiz = live_ctx["wiz"]

    assert app.workspace_state.last_error is None
    assert page.get_by_text("Unexpected Operation Error").count() == 0
    staged_paths = {str(c.get("path_or_url", "")) for c in wiz.state.candidate_sources}
    assert str(live_ctx["md_path"]) in staged_paths


@then(
    "the expanded skipped banner shows the plain-English OCR unavailable reason with retry disabled"
)
def then_expanded_banner_shows_ocr_reason(live_ctx: dict[str, Any]) -> None:
    page: Page = live_ctx["page"]
    reason_loc = _semantic_by_text(
        page, "diagram.png -- OCR unavailable (install Tesseract OCR to read text from images)."
    ).first
    reason_loc.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    _assert_bounding_box_in_viewport(page, reason_loc, label="OCR unavailable skip reason")

    retry_btn = page.get_by_role("button", name=re.compile(r"Retry OneDrive downloads"))
    assert retry_btn.count() == 0, (
        "Expected Retry OneDrive downloads button to be absent when 0 cloud placeholders exist"
    )
    assert not live_ctx["console_errors"], f"Console errors: {live_ctx['console_errors']}"
    assert not live_ctx["page_errors"], f"Page errors: {live_ctx['page_errors']}"
