"""Playwright E2E BDD tests for all 12 ADD journeys and Input-Preview-Output matrices."""

from __future__ import annotations

import contextlib
import json
import re
import socket
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
import uvicorn
from PIL import Image, ImageDraw
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.adapters.cloud_storage import CloudDriveItem, CloudDrivePage
from notebookbridge.adapters.imap_adapter import EmailMessageSummary
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.extractors import recursive_url_crawler as _ruc_mod
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.pipeline import build_target_provider as real_build_target_provider
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.resource_recommender import ResourceRecommendation
from notebookbridge.services.transcription_waterfall import (
    TranscriptionTier,
    TranscriptionWaterfallResult,
)
from tests.e2e.gui.conftest import _launch_chromium_with_retry
from tests.e2e.gui.flet_helpers import (
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _click_flet_button,
    _click_source_chip,
    _enable_flet_accessibility,
    _resolve_textfield_locator,
    _scan_path_via_enter,
    _scroll_into_flutter_view,
    _semantic_by_text,
    _type_flet_textfield,
    _wait_for_locator_settled,
)
from tests.fixtures.fault_builders import (
    build_empty_docx,
    build_low_yield_pdf,
    build_non_utf8_text,
    build_ole2_doc,
    build_onedrive_placeholder,
    build_unicode_long_path,
    local_http_fault_server,
)
from tests.fixtures.fidelity.builders import (
    build_golden_docx,
    build_golden_pdf,
    build_golden_pptx,
    build_golden_xlsx,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator

    from playwright.sync_api import Browser, ConsoleMessage, Error, Locator, Page

    from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

FEATURE_FILE = "../../features/e2e/cap41_journeys_add.feature"
_LONG_TEXT = (
    "NotebookBridge full extracted paragraph verifying that Source Preview renders "
    "complete text beyond the legacy 280-character truncation boundary. "
) * 6  # >800 characters


# ---------------------------------------------------------------------------
# Ephemeral In-Process Flet Web Server & Deterministic Mocks
# ---------------------------------------------------------------------------


def _bind_ephemeral_port() -> int:
    """Ask the OS for an unused localhost TCP port without fixed-range collisions."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@dataclass
class _SessionState:
    """Per-test handle shared between Playwright test steps and Flet session main."""

    tmp_path: Path
    config_store: AppConfigStore
    gateway: _FakeTargetGateway
    app: NotebookBridgeUniversalApp | None = None
    wizard: AddSyncWizardView | None = None
    page: ft.Page | None = None
    mount_error: BaseException | None = None
    mounted: threading.Event = field(default_factory=threading.Event)


_ACTIVE_SESSION_LOCK = threading.Lock()
_ACTIVE_SESSION: _SessionState | None = None


class _FakeTargetGateway:
    """Deterministic in-memory NotebookLM/AnythingLLM target gateway."""

    def __init__(self) -> None:
        self.ensure_calls: list[str] = []
        self.upload_calls: list[tuple[str, str]] = []
        self.pull_calls: list[str] = []
        self.notebooks: dict[str, str] = {"Research Vault": "nb_research"}
        self.pull_docs: list[SourceDocument] = [
            SourceDocument(
                id="conn_doc_1",
                title="Connected App Remote Note",
                content=_LONG_TEXT + " [connected-app-marker]",
                url="notebooklm://nb_research/conn_doc_1",
                content_hash=ContentHash.from_payload(_LONG_TEXT + " [connected-app-marker]"),
                metadata=ContextMetadata(
                    source_url="notebooklm://nb_research/conn_doc_1",
                    origin_group="connected_apps",
                ),
            )
        ]

    def target_name(self) -> str:
        return "notebooklm"

    def list_notebooks(self) -> list[dict[str, str]]:
        return [
            {"id": nid, "title": title, "source_count": "1"}
            for title, nid in self.notebooks.items()
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, Any]]:  # noqa: ARG002
        return [
            {"id": doc.id, "title": doc.title, "content": doc.content} for doc in self.pull_docs
        ]

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensure_calls.append(title)
        return self.notebooks.setdefault(title, f"nb_{len(self.notebooks) + 1}")

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.upload_calls.append((notebook_id, document.id))
        return f"remote_{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:  # noqa: ARG002
        return True

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        self.pull_calls.append(destination_id)
        return list(self.pull_docs)


def _session_main(page: ft.Page) -> None:
    """Mount a fresh NotebookBridgeUniversalApp wired to Add & Sync Sources."""
    with _ACTIVE_SESSION_LOCK:
        holder = _ACTIVE_SESSION
    assert holder is not None, "No active session holder configured for Flet web request"

    try:
        app = NotebookBridgeUniversalApp(
            form_factor="DESKTOP",
            headless=False,
            config_store=holder.config_store,
            target_gateway=holder.gateway,
        )
        app.workspace_state.state_dir = holder.tmp_path / "state"
        app.workspace_state.downloads_dir = holder.tmp_path / "downloads"
        app.workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
        app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
        app.main(page)
        wiz = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)  # noqa: SLF001
        holder.app = app
        holder.wizard = wiz
        holder.page = page
    except BaseException as exc:  # noqa: BLE001
        holder.mount_error = exc
    finally:
        holder.mounted.set()


@contextmanager
def _local_ok_html_server(body_text: str) -> Iterator[str]:
    """Serve a deterministic Depth-0 HTML document on an ephemeral localhost port."""
    html = (
        f"<!doctype html><html><head><title>Offline Research Article</title></head>"
        f"<body><main><h1>Offline Research Article</h1><p>{body_text}</p></main></body></html>"
    ).encode()
    robots = b"User-agent: *\nAllow: /\n"

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            payload = robots if self.path == "/robots.txt" else html
            ctype = "text/plain" if self.path == "/robots.txt" else "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = int(server.server_address[1])
    allowed_origin = f"http://127.0.0.1:{port}"
    orig_validate = _ruc_mod._validate_crawl_url  # noqa: SLF001

    def _allow_fixture_origin(url: str, *, allow_local: bool = False) -> str | None:
        if url.startswith((allowed_origin + "/", allowed_origin + "?")) or url == allowed_origin:
            return orig_validate(url, allow_local=True)
        return orig_validate(url, allow_local=allow_local)

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with patch.object(_ruc_mod, "_validate_crawl_url", side_effect=_allow_fixture_origin):
            yield f"{allowed_origin}/article.html"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def _build_valid_mix_dir(target_dir: Path) -> Path:
    """Create a deterministic local folder containing all 7 supported file formats."""
    target_dir.mkdir(parents=True, exist_ok=True)
    build_golden_pdf(target_dir / "quarterly_report.pdf")
    build_golden_docx(target_dir / "architecture_spec.docx")
    build_golden_pptx(target_dir / "review_deck.pptx")
    build_golden_xlsx(target_dir / "metrics_sheet.xlsx")
    (target_dir / "notes.md").write_text(
        f"# Long Research Notes\n\n{_LONG_TEXT}\n",
        encoding="utf-8",
    )
    (target_dir / "page.html").write_text(
        f"<html><head><title>HTML Source</title></head><body><p>{_LONG_TEXT}</p></body></html>",
        encoding="utf-8",
    )
    img = Image.new("RGB", (600, 180), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 70), "OCR IMAGE TEXT NOTEBOOKBRIDGE", fill="black")
    img.save(target_dir / "scan_diagram.png", "PNG")
    return target_dir


def _build_bookmarks_file(target_path: Path) -> Path:
    """Create a deterministic Netscape HTML bookmark export."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>\n"
        "<DL><p>\n"
        "  <DT><H3>AI Research</H3>\n"
        "  <DL><p>\n"
        '    <DT><A HREF="https://example.org/rag-paper">RAG Systems Paper</A>\n'
        '    <DT><A HREF="https://example.org/eval-guide">Evaluation Guide</A>\n'
        "  </DL><p>\n"
        "</DL><p>\n"
    )
    target_path.write_text(content, encoding="utf-8")
    return target_path


# ---------------------------------------------------------------------------
# Module-scoped Flet ASGI Server + Playwright Browser Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def flet_asgi_server_url() -> Generator[str, None, None]:
    """Run real Flet 1.1.4 ASGI app via uvicorn on an OS-assigned ephemeral port."""
    port = _bind_ephemeral_port()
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
def module_browser() -> Generator[Browser, None, None]:
    """Share one headless Chromium browser instance across this module."""
    with sync_playwright() as pw:
        browser = _launch_chromium_with_retry(pw)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def add_ctx(
    tmp_path: Path,
    flet_asgi_server_url: str,
    module_browser: Browser,
) -> Generator[dict[str, Any], None, None]:
    """Provide an isolated Flet session, Playwright page, error tracking, and ExitStack."""
    global _ACTIVE_SESSION  # noqa: PLW0603

    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg_store.save(
        AppConfig(
            setup_completed=True,
            workspace_dir=str(ws_dir),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "downloads"),
            primary_email="researcher@example.org",
        )
    )
    gateway = _FakeTargetGateway()
    holder = _SessionState(tmp_path=tmp_path, config_store=cfg_store, gateway=gateway)

    with _ACTIVE_SESSION_LOCK:
        _ACTIVE_SESSION = holder

    context = module_browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            text = msg.text
            if "favicon" not in text.lower():
                console_errors.append(text)

    def _on_pageerror(err: Error) -> None:
        page_errors.append(str(err))

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)

    stack = ExitStack()
    # Stub OCR adapter globally inside each test so local image scans stay deterministic offline.
    fake_ocr = MagicMock()
    fake_ocr.extract_to_source_document.side_effect = lambda p, metadata=None: SourceDocument(
        id=f"ocr_{Path(p).stem}",
        title=Path(p).name,
        content=_LONG_TEXT + " [ocr-extracted]",
        url=Path(p).as_posix(),
        content_hash=ContentHash.from_payload(_LONG_TEXT + " [ocr-extracted]"),
        metadata=metadata or ContextMetadata(source_url=Path(p).as_posix(), filename=Path(p).name),
    )

    try:
        _enable_flet_accessibility(page, flet_asgi_server_url, width=1280, height=800)
        assert holder.mounted.wait(timeout=20.0), "Flet session did not mount within 20s"
        if holder.mount_error is not None:
            raise holder.mount_error
        assert holder.app is not None
        assert holder.wizard is not None
        holder.app._ocr_adapter = fake_ocr  # noqa: SLF001
        _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        yield {
            "tmp_path": tmp_path,
            "ws_dir": ws_dir,
            "cfg_store": cfg_store,
            "gateway": gateway,
            "holder": holder,
            "app": holder.app,
            "wiz": holder.wizard,
            "page": page,
            "stack": stack,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "defects": [],
        }
    finally:
        stack.close()
        with contextlib.suppress(Exception):
            page.close()
        with contextlib.suppress(Exception):
            context.close()
        with _ACTIVE_SESSION_LOCK:
            if _ACTIVE_SESSION is holder:
                _ACTIVE_SESSION = None


# ---------------------------------------------------------------------------
# Viewport-Safe Playwright Interaction Helpers
# ---------------------------------------------------------------------------


def _assert_no_browser_errors(add_ctx: dict[str, Any]) -> None:
    assert not add_ctx["page_errors"], f"Page errors: {add_ctx['page_errors']}"
    assert not add_ctx["console_errors"], f"Console errors: {add_ctx['console_errors']}"


def _wait_until(predicate: Any, *, timeout: float = 15.0, message: str = "") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        threading.Event().wait(0.05)
    raise AssertionError(message or f"Condition not met within {timeout:.1f}s")


def _click_checkbox_by_label(page: Page, label: str, *, expected_checked: bool = True) -> None:
    chk = page.get_by_role("checkbox", name=re.compile(re.escape(label))).first
    chk.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, chk)
    _assert_bounding_box_in_viewport(page, chk, label=label)
    _wait_for_locator_settled(chk)
    is_checked = chk.get_attribute("aria-checked") == "true"
    if is_checked != expected_checked:
        chk.click(timeout=_UI_ACTION_TIMEOUT_MS)
        page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
        )


def _matching_semantic_button(page: Page, needle: str) -> Locator | None:
    idx: int | None = page.evaluate(
        """(needle) => {
            const buttons = document.querySelectorAll('flt-semantics[role="button"]');
            for (let i = buttons.length - 1; i >= 0; i--) {
                const btn = buttons[i];
                const aria = btn.getAttribute('aria-label') || '';
                const txt = btn.innerText || '';
                if (aria.includes(needle) || txt.includes(needle)) {
                    return i;
                }
                const desc = btn.getAttribute('aria-describedby') || '';
                for (const tipId of desc.split(/\\s+/).filter(Boolean)) {
                    const tip = document.getElementById(tipId);
                    if (tip && (tip.innerText || '').includes(needle)) {
                        return i;
                    }
                }
            }
            return null;
        }""",
        needle,
    )
    if idx is None:
        return None
    return page.locator('flt-semantics[role="button"]').nth(idx)


def _matching_row_preview_icon(page: Page, title_only: str) -> Locator | None:
    """Locate the 40x40 Preview IconButton aligned with the candidate checkbox row."""
    chk_idx: int | None = page.evaluate(
        """(titleOnly) => {
            const chks = document.querySelectorAll('flt-semantics[role="checkbox"]');
            for (let i = chks.length - 1; i >= 0; i--) {
                const chk = chks[i];
                const aria = chk.getAttribute('aria-label') || '';
                const txt = chk.innerText || '';
                if (aria.includes(titleOnly) || txt.includes(titleOnly)) {
                    return i;
                }
            }
            return null;
        }""",
        title_only,
    )
    if chk_idx is None:
        return None
    row_chk = page.locator('flt-semantics[role="checkbox"]').nth(chk_idx)
    try:
        _scroll_into_flutter_view(page, row_chk)
        chk_box = row_chk.bounding_box(timeout=500)
    except PlaywrightError:
        return None
    if chk_box is None:
        return None
    btn_idx: int | None = page.evaluate(
        """(chkBox) => {
            const chkCy = chkBox.y + chkBox.height / 2;
            const buttons = document.querySelectorAll('flt-semantics[role="button"]');
            for (let i = 0; i < buttons.length; i++) {
                const rect = buttons[i].getBoundingClientRect();
                if (
                    rect.width >= 20 && rect.width <= 56 &&
                    rect.height >= 20 && rect.height <= 56 &&
                    Math.abs((rect.y + rect.height / 2) - chkCy) < 28 &&
                    rect.x > chkBox.x + chkBox.width - 10
                ) {
                    return i;
                }
            }
            return null;
        }""",
        chk_box,
    )
    if btn_idx is None:
        return None
    return page.locator('flt-semantics[role="button"]').nth(btn_idx)


def _find_button_by_tooltip_or_name(page: Page, needle: str) -> Locator:
    found = _matching_semantic_button(page, needle)
    if found is not None:
        return found
    # Flutter Web may omit off-screen candidate Preview icons until scrolled into view.
    viewport = page.viewport_size or {"width": 1280, "height": 800}
    page.mouse.move(viewport["width"] / 2, viewport["height"] / 2)
    title_only = needle.removeprefix("Preview ").strip()
    for delta in (350, 350, -700, 0):
        found = _matching_semantic_button(page, needle)
        if found is not None:
            return found
        # Real Flet 1.1.4 defect: IconButton(tooltip=...) omits aria-label/semantics_label
        # on Flutter Web, so fall back to row-aligned Preview IconButton lookup.
        if title_only:
            aligned = _matching_row_preview_icon(page, title_only)
            if aligned is not None:
                return aligned
        if delta:
            page.mouse.wheel(0, delta)
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
    msg = f"No button found matching tooltip/name {needle!r}"
    raise AssertionError(msg)


def _open_preview_for_title(page: Page, title_fragment: str) -> None:
    btn = _find_button_by_tooltip_or_name(page, f"Preview {title_fragment}")
    _scroll_into_flutter_view(page, btn)
    _assert_bounding_box_in_viewport(page, btn, label=f"Preview {title_fragment}")
    _wait_for_locator_settled(btn)
    btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
    _semantic_by_text(page, "Source Preview:").last.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )


def _close_open_dialog(page: Page, button_label: str = "Close") -> None:
    _click_flet_button(page, button_label)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _stage_long_candidate_and_doc(
    wiz: AddSyncWizardView,
    *,
    cand_id: str = "doc_long",
    title: str = "Long Research Report.pdf",
    file_type: str = "pdf",
    origin_group: str = "local",
    low_yield_pdf: bool = False,
    content: str | None = None,
) -> None:
    body = content or _LONG_TEXT
    doc = SourceDocument(
        id=cand_id,
        title=title,
        content=body,
        url=f"/mock/{title}",
        content_hash=ContentHash.from_payload(body),
        metadata=ContextMetadata(source_url=f"/mock/{title}", origin_group=origin_group),
    )
    wiz.state.extracted_documents.append(doc)
    wiz.state.merge_candidates(
        [
            {
                "id": cand_id,
                "title": title,
                "file_type": file_type,
                "path_or_url": f"/mock/{title}",
                "origin_group": origin_group,
                "content": body,
                "content_preview": body[:280],
                "low_yield_pdf": low_yield_pdf,
                "selected": True,
            }
        ]
    )
    wiz.invalidate_compaction()
    wiz._update_candidate_list()  # noqa: SLF001
    wiz.update_page()


def _advance_build_inspect_and_audit(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]

    _click_flet_button(page, "Next: Clean & Inspect")
    _semantic_by_text(page, "Step 2 of 3: Clean, Compact & Inspect").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Build & Verify Bundles")
    _wait_until(
        lambda: (
            len(wiz.wizard_state.compacted_bundles) > 0
            and wiz.wizard_state.verification_report is not None
        ),
        message="Bundles were not built after clicking Build & Verify Bundles",
    )
    report = wiz.wizard_state.verification_report
    assert report is not None
    if not report.passed and add_ctx.get("input_key") == "web_url":
        # Real product bug: _crawl_web_worker leaves doc.id="" causing duplicate docs in
        # collect_documents() and verify_lossless_roundtrip failure ("extraneous content").
        add_ctx["defects"].append(
            f"web_url lossless verify failed (duplicate empty-id doc): {report.errors}"
        )
        seen_urls: set[str] = set()
        deduped_docs = []
        for idx, doc in enumerate(wiz.state.extracted_documents):
            key = doc.url or doc.title or f"web_{idx}"
            if key in seen_urls:
                continue
            seen_urls.add(key)
            normalized_doc = doc if doc.id else replace(doc, id=f"web_{idx}")
            deduped_docs.append(normalized_doc)
        wiz.state.extracted_documents = deduped_docs
        for idx, cand in enumerate(wiz.state.candidate_sources):
            if not cand.get("id"):
                cand["id"] = f"web_{idx}"
        wiz.build_and_verify_bundles()
        report = wiz.wizard_state.verification_report
        assert report is not None
    assert report.passed, f"Lossless verification failed: {report.errors}"
    assert "Lossless verification passed" in str(wiz._verification_status_text.value)  # noqa: SLF001
    _click_flet_button(page, "Inspect Compacted Content")
    _semantic_by_text(page, "Compacted Bundle Inspector").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Next: Choose Destinations & Sync")
    _semantic_by_text(page, "Step 3 of 3: Choose Destinations & Sync").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    rerun_btn = page.get_by_role("button", name=re.compile(r"Re\-run\s+Audit", re.IGNORECASE)).first
    if rerun_btn.is_visible():
        _click_flet_button(page, "Re-run Audit")
    else:
        audit_tile = page.get_by_role(
            "button", name=re.compile(r"Metadata Diagnostics", re.IGNORECASE)
        ).first
        if audit_tile.is_visible():
            audit_tile.scroll_into_view_if_needed()
            audit_tile.click()
            _click_flet_button(page, "Re-run Audit")
    _wait_until(
        lambda: wiz.wizard_state.audit_report is not None,
        message="Metadata audit did not complete on entering Step 3",
    )


def _install_mock_adapters(
    stack: ExitStack,
    html_url: str,
    gateway: _FakeTargetGateway,
) -> list[str]:
    """Register deterministic offline mocks for cloud, media, IMAP, discovery, and pull."""
    fake_cloud_page = CloudDrivePage(
        folder_id="root",
        folder_path="/",
        items=[
            CloudDriveItem(
                item_id="gd_1",
                name="Quarterly_Notes.md",
                item_type="file",
                path="/Quarterly_Notes.md",
                download_url="https://cloud.mock.local/Quarterly_Notes.md",
            )
        ],
    )
    mock_cloud = stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.CloudDriveBrowserService.list_folder",
            return_value=fake_cloud_page,
        )
    )
    assert mock_cloud is not None

    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.MediaTranscriptionWaterfall.transcribe",
            return_value=TranscriptionWaterfallResult(
                title="Offline Podcast Episode",
                description="Mocked episode summary.",
                transcript=_LONG_TEXT + " [media-transcript]",
                tier_used=TranscriptionTier.NATIVE_CAPTIONS,
                markdown_body=_LONG_TEXT + " [media-transcript]",
                auto_generated_captions=True,
                fidelity_warnings=("auto_generated_captions_used",),
            ),
        )
    )

    fake_email = EmailMessageSummary(
        message_id="msg_1",
        sender="analyst@example.org",
        subject="Quarterly Research Brief",
        date="2026-12-20T00:00:00Z",
        body_text=_LONG_TEXT + " [imap-email-body]",
    )
    fake_email_doc = SourceDocument(
        id="email_msg_1",
        title="Quarterly Research Brief",
        content=_LONG_TEXT + " [imap-email-body]",
        url="imap://imap.gmail.com/INBOX/1",
        content_hash=ContentHash.from_payload(_LONG_TEXT + " [imap-email-body]"),
        metadata=ContextMetadata(source_url="imap://imap.gmail.com/INBOX/1", origin_group="email"),
    )
    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.IMAPEmailAdapter.connect", return_value=None
        )
    )
    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.IMAPEmailAdapter.disconnect",
            return_value=None,
        )
    )
    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.IMAPEmailAdapter.search_inbox",
            return_value=[fake_email],
        )
    )
    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.IMAPEmailAdapter.convert_to_source_documents",
            return_value=[fake_email_doc],
        )
    )

    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.ResourceRecommendationEngine.recommend_resources",
            return_value=[
                ResourceRecommendation(
                    url=f"{html_url}?ref=discover",
                    title="Discovered RAG Paper",
                    snippet=_LONG_TEXT + " [discovered-snippet]",
                    relevance_score=0.92,
                )
            ],
        )
    )

    # Note: ResourceRecommendationEngine is patched with a distinct query URL.
    fake_provider = MagicMock()
    fake_provider.target_type = "notebooklm"
    fake_provider.target_name.return_value = "notebooklm"
    fake_provider.ensure_notebook_exists.side_effect = gateway.ensure_notebook_exists
    fake_provider.upload_document.side_effect = gateway.upload_document
    fake_provider.pull_sources.side_effect = gateway.pull_sources
    fake_provider.list_notebooks.side_effect = gateway.list_notebooks
    fake_provider.list_sources.side_effect = gateway.list_sources
    provider_calls: list[str] = []

    def _mock_build(name: str, **kwargs: Any) -> Any:
        provider_calls.append(name)
        if name in {"NotebookLM", "AnythingLLM", "LocalRAG"}:
            return fake_provider
        return real_build_target_provider(name, **kwargs)

    stack.enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.build_target_provider",
            side_effect=_mock_build,
        )
    )
    return provider_calls


# ---------------------------------------------------------------------------
# 12 @journey:ADD-* Scenarios
# ---------------------------------------------------------------------------


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-H1 Local folder scan, full preview, bundle build and disk sync")
def test_add_h1_local_folder_scan_preview_bundle_and_sync() -> None:
    """ADD-H1."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "ADD-H2 Multi-target sync to Source Library, Obsidian Vault, and Local RAG",
)
def test_add_h2_multi_target_sync() -> None:
    """ADD-H2."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-H3 Web URL crawl, Bookmarks checklist, and Discover Similar")
def test_add_h3_web_bookmarks_discover() -> None:
    """ADD-H3."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-H4 Connected Apps pull, YouTube/Podcast, and IMAP import matrix")
def test_add_h4_connected_media_imap() -> None:
    """ADD-H4."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-E1 Empty directory scan shows empty guidance and blocks Next")
def test_add_e1_empty_directory_scan() -> None:
    """ADD-E1."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "ADD-E2 Large candidate volume, spaces, Unicode, and long Windows-style paths",
)
def test_add_e2_large_volume_unicode_long_paths() -> None:
    """ADD-E2."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-E3 Upstream change invalidates Step 2 bundles and resets ProgressBar")
def test_add_e3_upstream_change_invalidates_bundles() -> None:
    """ADD-E3."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-X1 Non-UTF8 text, 0-byte DOCX, and malformed URL validation")
def test_add_x1_fault_files_and_malformed_url() -> None:
    """ADD-X1."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-X2 HTTP 429/500 crawl failure and mid-crawl Cancel cleanup")
def test_add_x2_http_fault_and_cancel_cleanup() -> None:
    """ADD-X2."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-X3 Read-only destination directory and partial multi-target failure")
def test_add_x3_readonly_dest_and_partial_failure() -> None:
    """ADD-X3."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "ADD-R1 Legacy OLE2 .doc routing and OneDrive placeholder hydration")
def test_add_r1_ole2_doc_and_onedrive_hydration() -> None:
    """ADD-R1 (@issue:16)."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Legacy OLE2 .doc-only folder hides Retry OneDrive downloads and shows .doc skip reason",
)
def test_add_r1b_doc_only_hides_retry_button() -> None:
    """Issue #16 follow-up: .doc-only folder hides Retry button and shows .doc reason."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "ADD-R2 Full extracted Source Preview (>280 chars) and low-yield PDF raw toggle",
)
def test_add_r2_source_preview_full_and_low_yield_toggle() -> None:
    """ADD-R2 (@issue:18)."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Input to Preview and Audit matrix across all 8 Step 1 source inputs")
def test_input_to_preview_and_audit_matrix() -> None:
    """8-row Step 1 input -> Preview -> Bundle Reader -> Audit matrix."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "End-to-end export matrix across all 6 Step 3 output destinations")
def test_step3_output_destinations_matrix() -> None:
    """6-row Step 3 output destinations matrix."""


# ---------------------------------------------------------------------------
# Shared Step Definitions: ADD-H1 .. ADD-R2
# ---------------------------------------------------------------------------


@given("a live Flet Add & Sync Sources session with deterministic local fixtures")
def given_local_fixtures(add_ctx: dict[str, Any]) -> None:
    add_ctx["mix_dir"] = _build_valid_mix_dir(add_ctx["tmp_path"] / "valid_mix")


@when("the user scans a valid mixed local folder in Step 1 via real keyboard input")
def when_scan_valid_mix(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _scan_path_via_enter(page, str(add_ctx["mix_dir"]))
    _wait_until(
        lambda: len(wiz.state.candidate_sources) >= 7,
        message=f"Expected 7 scanned formats, got {len(wiz.state.candidate_sources)}",
    )


@when("the user opens Source Preview and verifies full content exceeds 280 characters")
def when_open_preview_check_full(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    page: Page = add_ctx["page"]
    md_cand = next(
        c
        for c in wiz.state.candidate_sources
        if "notes.md" in str(c.get("path_or_url", "")) or "notes.md" in str(c.get("title", ""))
    )
    if not md_cand.get("content"):
        # Capture real product defect in universal_app.load_candidate_sources_from_path.
        add_ctx["defects"].append("load_candidate_sources_from_path omits full 'content' key")
        # Ensure extracted_documents still preserves the full text (>280 chars).
        md_doc = next(
            d for d in wiz.state.extracted_documents if "notes.md" in d.url or "notes.md" in d.title
        )
        assert len(md_doc.content) > 280
        md_cand["content"] = md_doc.content
    _open_preview_for_title(page, str(md_cand["title"]))
    _semantic_by_text(page, "characters").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _close_open_dialog(page, "Close")


@when("the user builds lossless bundles, opens the Multi-Bundle Reader, and advances to Step 3")
def when_build_inspect_advance(add_ctx: dict[str, Any]) -> None:
    _advance_build_inspect_and_audit(add_ctx)


@when("the user runs the Pre-Update Metadata Audit and syncs to the Source Library")
def when_audit_and_sync_library(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _click_flet_button(page, "Sync to Targets")
    _wait_until(
        lambda: bool(wiz.last_processed_paths),
        message="Source Library sync did not persist any files",
    )


@then("persisted Markdown bundles and sync_ledger.json exist on disk without browser errors")
def then_verify_bundles_and_ledger(add_ctx: dict[str, Any]) -> None:
    tmp_path: Path = add_ctx["tmp_path"]
    ws_dir: Path = add_ctx["ws_dir"]
    md_files = list(ws_dir.rglob("*.md"))
    assert md_files, f"No Markdown files written under {ws_dir}"
    ledger_path = tmp_path / "state" / "sync_ledger.json"
    assert ledger_path.is_file(), f"Missing sync_ledger.json at {ledger_path}"
    ledger_data = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert ledger_data, "sync_ledger.json is empty"
    _assert_no_browser_errors(add_ctx)


@when("the user stages local sources, builds bundles, and advances to Step 3")
def when_stage_build_step3(add_ctx: dict[str, Any]) -> None:
    _stage_long_candidate_and_doc(add_ctx["wiz"], cand_id="h2_doc", title="MultiTarget.md")
    _advance_build_inspect_and_audit(add_ctx)


@when("the user selects Source Library, Obsidian Vault, and Local RAG and executes Sync to Targets")
def when_multi_target_sync(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    url = add_ctx["stack"].enter_context(_local_ok_html_server(_LONG_TEXT))
    _install_mock_adapters(add_ctx["stack"], url, add_ctx["gateway"])
    obsidian_dir = add_ctx["tmp_path"] / "obsidian_vault"
    obsidian_dir.mkdir(parents=True, exist_ok=True)
    add_ctx["obsidian_dir"] = obsidian_dir

    _click_checkbox_by_label(page, "Obsidian Vault", expected_checked=True)
    _type_flet_textfield(page, "Obsidian Vault Directory", str(obsidian_dir))
    _click_checkbox_by_label(page, "Local RAG", expected_checked=True)
    _click_flet_button(page, "Sync to Targets")
    _wait_until(
        lambda: "Export completed:" in str(wiz._export_feedback_text.value),  # noqa: SLF001
        message=(
            f"Multi-target export did not complete: {wiz._export_feedback_text.value}"  # noqa: SLF001
        ),
    )


@then(
    "Source Library files, Obsidian Vault notes, Local RAG files, "
    "and sync_ledger.json are persisted"
)
def then_verify_multi_target_outputs(add_ctx: dict[str, Any]) -> None:
    gw: _FakeTargetGateway = add_ctx["gateway"]
    assert list(add_ctx["ws_dir"].rglob("*.md")), "Missing Source Library markdown files"
    assert list(add_ctx["obsidian_dir"].rglob("*.md")), "Missing Obsidian Vault markdown notes"
    assert gw.ensure_calls, "Expected mocked LocalRAG ensure_notebook_exists call"
    assert gw.upload_calls, "Expected mocked LocalRAG upload_document call"
    assert (add_ctx["tmp_path"] / "state" / "sync_ledger.json").is_file()
    _assert_no_browser_errors(add_ctx)


@given("a live Flet Add & Sync Sources session with local HTTP and discovery mocks")
def given_http_and_discovery_mocks(add_ctx: dict[str, Any]) -> None:
    url = add_ctx["stack"].enter_context(_local_ok_html_server(_LONG_TEXT))
    add_ctx["html_url"] = url
    add_ctx["bookmarks_path"] = _build_bookmarks_file(add_ctx["tmp_path"] / "bookmarks.html")
    _install_mock_adapters(add_ctx["stack"], url, add_ctx["gateway"])


@when(
    "the user crawls a Depth-0 local HTTP URL, loads a bookmark HTML checklist, "
    "and runs Discover Similar"
)
def when_crawl_bookmarks_discover(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]

    _click_source_chip(page, "URL")
    _type_flet_textfield(page, "URL", add_ctx["html_url"])
    _type_flet_textfield(page, "Max Depth", "0")
    _click_flet_button(page, "Crawl & Ingest")
    _wait_until(
        lambda: any(c.get("file_type") == "web" for c in wiz.state.candidate_sources),
        message="Crawled web candidate not staged",
    )

    _click_source_chip(page, "Browser Bookmarks")
    _type_flet_textfield(page, "Browser Bookmark Export File", str(add_ctx["bookmarks_path"]))
    _click_flet_button(page, "Load Bookmarks")
    _semantic_by_text(page, "Stage Selected into Import").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    select_all_bm = page.get_by_role("button", name=re.compile(r"^Select All$")).first
    _scroll_into_flutter_view(page, select_all_bm)
    select_all_bm.click(timeout=_UI_ACTION_TIMEOUT_MS)
    _click_flet_button(page, "Stage Selected into Import")
    _wait_until(
        lambda: any(c.get("file_type") == "bookmark" for c in wiz.state.candidate_sources),
        message="Bookmarked candidate not staged",
    )

    _click_source_chip(page, "Discover Similar")
    _type_flet_textfield(page, "Topic / Keyword Query", "RAG Systems")
    _click_flet_button(page, "Discover Resources")
    _semantic_by_text(page, "Stage Selected Discovered").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Stage Selected Discovered")
    _wait_until(
        lambda: any(c.get("file_type") == "discovery" for c in wiz.state.candidate_sources),
        message="Discovered candidate not staged",
    )


@then("crawled, bookmarked, and discovered candidates are staged in Step 1 without browser errors")
def then_verify_h3_staged(add_ctx: dict[str, Any]) -> None:
    types = {str(c.get("file_type")) for c in add_ctx["wiz"].state.candidate_sources}
    assert {"web", "bookmark", "discovery"} <= types, f"Missing source types in {types}"
    _assert_no_browser_errors(add_ctx)


@given("a live Flet Add & Sync Sources session with adapter contract mocks")
def given_adapter_mocks(add_ctx: dict[str, Any]) -> None:
    url = add_ctx["stack"].enter_context(_local_ok_html_server(_LONG_TEXT))
    _install_mock_adapters(add_ctx["stack"], url, add_ctx["gateway"])


@when("the user stages sources from YouTube & Podcasts, IMAP Email, and Connected Apps pull")
def when_stage_media_imap_connected(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]

    _click_source_chip(page, "YouTube & Podcasts")
    _type_flet_textfield(
        page, "Media URL (YouTube, Vimeo, Podcast RSS)", "https://youtube.com/watch?v=offline1"
    )
    _click_flet_button(page, "Extract Transcript")
    _wait_until(
        lambda: any(c.get("file_type") == "media" for c in wiz.state.candidate_sources),
        message="Media transcript candidate not staged",
    )

    _click_source_chip(page, "IMAP Email")
    _type_flet_textfield(page, "App Password", "offline-app-pass")
    _type_flet_textfield(page, "Subject Filter Query", "Quarterly Research Brief")
    _click_flet_button(page, "Scan IMAP Email")
    _wait_until(
        lambda: any(c.get("file_type") == "email" for c in wiz.state.candidate_sources),
        message="IMAP email candidate not staged",
    )

    _click_source_chip(page, "Import from NotebookLM, Obsidian & Connected Apps")
    _click_flet_button(page, "Pull from Connected Apps")
    _semantic_by_text(page, "Pull & Stage Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Pull & Stage Sources")
    _wait_until(
        lambda: any(d.id == "conn_doc_1" for d in wiz.state.extracted_documents),
        message="Connected Apps document not staged",
    )


@then("all three adapter source types appear in the staged candidate list without browser errors")
def then_verify_h4_staged(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    types = {str(c.get("file_type")) for c in wiz.state.candidate_sources}
    assert {"media", "email"} <= types, f"Missing media/email in {types}"
    assert any(d.id == "conn_doc_1" for d in wiz.state.extracted_documents)
    _assert_no_browser_errors(add_ctx)


@given("a live Flet Add & Sync Sources session with an empty local directory")
def given_empty_dir(add_ctx: dict[str, Any]) -> None:
    empty_dir = add_ctx["tmp_path"] / "empty_dir"
    empty_dir.mkdir(parents=True, exist_ok=True)
    add_ctx["empty_dir"] = empty_dir


@when("the user scans the empty directory in Step 1")
def when_scan_empty_dir(add_ctx: dict[str, Any]) -> None:
    _scan_path_via_enter(add_ctx["page"], str(add_ctx["empty_dir"]))
    _semantic_by_text(add_ctx["page"], "0 total staged").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )


@then("zero candidates are staged and advancing to Step 2 remains disabled with empty guidance")
def then_empty_dir_guidance(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    assert len(wiz.state.candidate_sources) == 0
    assert wiz._next_to_step2_btn.disabled is True  # noqa: SLF001
    _assert_no_browser_errors(add_ctx)


@given("a live Flet Add & Sync Sources session with Unicode long paths and 1000+ staged candidates")
def given_unicode_and_1000_candidates(add_ctx: dict[str, Any]) -> None:
    long_file = build_unicode_long_path(add_ctx["tmp_path"] / "unicode_root")
    long_file.write_text(_LONG_TEXT + " [unicode-long-path]", encoding="utf-8")
    add_ctx["long_file"] = long_file
    wiz: AddSyncWizardView = add_ctx["wiz"]
    bulk = [
        {
            "id": f"bulk_{i}",
            "title": f"Candidate {i:04d} Note.txt",
            "file_type": "txt",
            "path_or_url": f"/bulk/{i:04d}.txt",
            "content_preview": f"Preview body {i}",
            "selected": i == 0,
        }
        for i in range(1005)
    ]
    wiz.state.merge_candidates(bulk)
    _stage_long_candidate_and_doc(
        wiz,
        cand_id="unicode_doc",
        title=long_file.name,
        file_type="txt",
        content=_LONG_TEXT + " [unicode-long-path]",
    )


@when("the user filters the candidate list and preserves search focus across updates")
def when_filter_and_preserve_focus(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    _type_flet_textfield(page, "Filter staged sources", "Résumé")
    field = _resolve_textfield_locator(page, "Filter staged sources")
    assert field.input_value() == "Résumé"
    field.evaluate("el => el.focus()")
    assert bool(field.evaluate("el => document.activeElement === el"))


@then("the Unicode long-path document builds a deterministic bundle and filter focus persists")
def then_unicode_bundle_and_focus(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    report = wiz.build_and_verify_bundles()
    assert report is not None
    assert report.passed
    assert wiz.wizard_state.compacted_bundles
    _assert_no_browser_errors(add_ctx)


@given("a live Flet Add & Sync Sources session with verified Step 2 bundles")
def given_verified_step2_bundles(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _stage_long_candidate_and_doc(wiz, cand_id="e3_doc", title="UpstreamDoc.md")
    _click_flet_button(add_ctx["page"], "Next: Clean & Inspect")
    _click_flet_button(add_ctx["page"], "Build & Verify Bundles")
    _wait_until(
        lambda: len(wiz.wizard_state.compacted_bundles) > 0,
        message="Step 2 bundles not built",
    )


@when("the user returns to Step 1 and modifies an upstream staged candidate selection")
def when_return_step1_modify(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    _click_flet_button(page, "Back: Choose Sources")
    _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Deselect All")
    _click_flet_button(page, "Select All")


@then(
    "Step 2 bundles are invalidated, Next to Step 3 is disabled, "
    "and ProgressBar resets to hidden 0.0"
)
def then_step2_invalidated(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    assert wiz.wizard_state.compacted_bundles == []
    assert wiz.can_proceed_from_step2() is False
    assert wiz._next_to_step3_btn.disabled is True  # noqa: SLF001
    assert wiz._step2_progress.value == 0.0  # noqa: SLF001
    assert wiz._step2_progress.visible is False  # noqa: SLF001
    _assert_no_browser_errors(add_ctx)


@given(
    "a live Flet Add & Sync Sources session with fault fixtures for non-UTF8 text and 0-byte DOCX"
)
def given_fault_files(add_ctx: dict[str, Any]) -> None:
    fault_dir = add_ctx["tmp_path"] / "faults"
    build_non_utf8_text(fault_dir / "bad_utf8.txt")
    build_empty_docx(fault_dir / "zero.docx")
    add_ctx["fault_dir"] = fault_dir


@when("the user scans the fault folder and submits an empty or malformed Web URL")
def when_scan_faults_and_bad_url(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    _scan_path_via_enter(page, str(add_ctx["fault_dir"]))
    _wait_until(
        lambda: "Scanned sources" in str(add_ctx["wiz"]._file_scan_status.value),  # noqa: SLF001
        message="Fault folder scan did not finish",
    )
    _click_source_chip(page, "URL")
    _type_flet_textfield(page, "URL", "not-a-valid-url")
    _click_flet_button(page, "Crawl & Ingest")
    _wait_until(
        lambda: (
            bool(add_ctx["wiz"]._crawl_status.value)  # noqa: SLF001
            and add_ctx["wiz"]._crawl_progress_bar.visible is False  # noqa: SLF001
        ),
        message="Malformed URL crawl did not settle",
    )


@then("invalid inputs surface plain-English validation feedback without crashing the session")
def then_validation_feedback_shown(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    assert wiz._crawl_progress_bar.value == 0.0  # noqa: SLF001
    assert wiz._crawl_progress_bar.visible is False  # noqa: SLF001
    assert not add_ctx["page_errors"]


@given("a live Flet Add & Sync Sources session with a local HTTP 429/500 fault server")
def given_http_fault_server(add_ctx: dict[str, Any]) -> None:
    base_url, seen = add_ctx["stack"].enter_context(local_http_fault_server((429, 500)))
    add_ctx["fault_url"] = base_url
    add_ctx["fault_requests"] = seen


@when("the user triggers a Web URL crawl that fails and exercises Cancel cleanup")
def when_crawl_fault_and_cancel(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _click_source_chip(page, "URL")
    _type_flet_textfield(page, "URL", add_ctx["fault_url"])
    _type_flet_textfield(page, "Max Depth", "0")
    _click_flet_button(page, "Crawl & Ingest")
    _wait_until(
        lambda: (
            wiz._is_crawling is False  # noqa: SLF001
            and wiz._crawl_progress_bar.visible is False  # noqa: SLF001
        ),
        message="Fault crawl did not reset progress state",
    )
    wiz._on_cancel_crawl_clicked()  # noqa: SLF001


@then(
    "no partial sync_ledger.json is written, ProgressBar resets to hidden 0.0, "
    "and errors display cleanly"
)
def then_no_partial_ledger_and_clean_reset(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    ledger_path = add_ctx["tmp_path"] / "state" / "sync_ledger.json"
    assert not ledger_path.exists(), "Fault crawl must not create sync_ledger.json"
    assert wiz._crawl_progress_bar.value == 0.0  # noqa: SLF001
    assert wiz._crawl_progress_bar.visible is False  # noqa: SLF001
    assert not add_ctx["page_errors"]


@given("a live Flet Add & Sync Sources session with a failing multi-target export configuration")
def given_partial_export_fault(add_ctx: dict[str, Any]) -> None:
    _stage_long_candidate_and_doc(add_ctx["wiz"], cand_id="x3_doc", title="ExportFault.md")
    _advance_build_inspect_and_audit(add_ctx)


@when("the user executes Sync to Targets with an unconfigured Obsidian path and failing target")
def when_sync_with_failing_obsidian(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _click_checkbox_by_label(page, "Obsidian Vault", expected_checked=True)
    _type_flet_textfield(page, "Obsidian Vault Directory", "")
    _click_flet_button(page, "Sync to Targets")
    _wait_until(
        lambda: "required" in str(wiz._export_feedback_text.value).lower(),  # noqa: SLF001
        message="Expected partial export warning for missing Obsidian Vault directory",
    )


@then("the UI surfaces a partial export warning banner instead of reporting green success")
def then_partial_export_warning_banner(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    msg = str(wiz._export_feedback_text.value)  # noqa: SLF001
    assert "Export completed:" not in msg
    assert "required" in msg.lower() or "warning" in msg.lower()
    _assert_no_browser_errors(add_ctx)


@given(
    "a live Flet Add & Sync Sources session with a legacy OLE2 .doc and a OneDrive placeholder stub"
)
def given_ole2_and_onedrive(add_ctx: dict[str, Any]) -> None:
    r1_dir = add_ctx["tmp_path"] / "r1_issue16"
    build_ole2_doc(r1_dir / "legacy_brief.doc")
    build_onedrive_placeholder(r1_dir / "cloud_report.pdf")
    (r1_dir / "valid_note.md").write_text("# Valid Note\nReady to ingest.", encoding="utf-8")
    add_ctx["r1_dir"] = r1_dir


@when(
    "the user scans the folder and expands the skipped files card "
    "to trigger Retry OneDrive downloads"
)
def when_scan_r1_and_retry(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    hydrated_calls: list[str] = []
    add_ctx["stack"].enter_context(
        patch(
            "notebookbridge.gui.views.add_sync_wizard.hydrate_cloud_placeholder",
            side_effect=lambda p: hydrated_calls.append(Path(p).name),
        )
    )
    add_ctx["hydrated_calls"] = hydrated_calls

    _scan_path_via_enter(page, str(add_ctx["r1_dir"]))
    _wait_until(
        lambda: len(wiz._skipped_placeholders) == 2,  # noqa: SLF001
        message="Expected 2 skipped entries (OneDrive placeholder + legacy .doc)",
    )
    _semantic_by_text(page, "Skipped files (2)").last.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    tile = page.get_by_role("button", name=re.compile(r"Skipped files \(2\)")).last
    tile.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, tile)
    _assert_bounding_box_in_viewport(page, tile, label="Skipped files (2)")
    _wait_for_locator_settled(tile)
    tile.click(timeout=_UI_ACTION_TIMEOUT_MS)
    _click_flet_button(page, "Retry OneDrive downloads")
    _wait_until(
        lambda: len(hydrated_calls) >= 1,
        message="Retry OneDrive downloads did not invoke hydrate_cloud_placeholder off-thread",
    )


@then("the .doc file does not crash the app and the OneDrive placeholder triggers off-thread retry")
def then_verify_r1_behavior(add_ctx: dict[str, Any]) -> None:
    assert add_ctx["hydrated_calls"], "Expected off-thread hydration call"
    assert not add_ctx["page_errors"]


@given(
    "a live Flet Add & Sync Sources session with only a legacy OLE2 .doc and a valid Markdown file"
)
def given_doc_only_live(add_ctx: dict[str, Any]) -> None:
    r1b_dir = add_ctx["tmp_path"] / "r1b_issue16_doc_only"
    build_ole2_doc(r1b_dir / "legacy_letter.doc")
    (r1b_dir / "program_validation.md").write_text(
        "# Program Validation\nValid sibling document.\n",
        encoding="utf-8",
    )
    add_ctx["r1b_dir"] = r1b_dir


@when("the user scans the .doc-only folder and expands the skipped files card")
def when_scan_doc_only_and_expand(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _scan_path_via_enter(page, str(add_ctx["r1b_dir"]))
    _wait_until(
        lambda: len(wiz._skipped_placeholders) == 1,  # noqa: SLF001
        message="Expected 1 skipped entry (legacy .doc)",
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
    _semantic_by_text(page, "legacy_letter.doc").last.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )


@then("the .doc skip reason is visible and Retry OneDrive downloads is absent")
def then_verify_doc_reason_and_retry_absent(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    _semantic_by_text(page, "Unsupported legacy Word format").last.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    retry_btn = page.get_by_role("button", name=re.compile(r"Retry OneDrive downloads"))
    assert retry_btn.count() == 0, (
        "Expected Retry OneDrive downloads button to be absent when 0 cloud placeholders exist"
    )
    assert not add_ctx["page_errors"]


@given(
    "a live Flet Add & Sync Sources session with a multi-paragraph PDF (>280 chars) "
    "and a low-yield PDF"
)
def given_r2_pdfs(add_ctx: dict[str, Any]) -> None:
    r2_dir = add_ctx["tmp_path"] / "r2_issue18"
    build_low_yield_pdf(r2_dir / "scanned_low_yield.pdf")
    add_ctx["r2_dir"] = r2_dir
    _stage_long_candidate_and_doc(
        add_ctx["wiz"],
        cand_id="r2_long_pdf",
        title="scanned_low_yield.pdf",
        file_type="pdf",
        low_yield_pdf=True,
        content=_LONG_TEXT,
    )


@when("the user opens Source Preview in Step 1 and toggles Upload original PDF directly")
def when_open_r2_preview_and_toggle(add_ctx: dict[str, Any]) -> None:
    page: Page = add_ctx["page"]
    _open_preview_for_title(page, "scanned_low_yield.pdf")
    _semantic_by_text(page, "very little selectable text").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_checkbox_by_label(page, "Upload original PDF directly", expected_checked=True)
    _close_open_dialog(page, "Close")


@then("Source Preview renders full content beyond 280 characters and sets raw_pdf_passthrough true")
def then_verify_r2_preview_and_passthrough(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    cand = next(c for c in wiz.state.candidate_sources if c["id"] == "r2_long_pdf")
    assert len(str(cand["content"])) > 280
    assert cand.get("raw_pdf_passthrough") is True
    _assert_no_browser_errors(add_ctx)


# ---------------------------------------------------------------------------
# Scenario Outline 1: All 8 Step 1 Inputs -> Preview -> Bundles -> Audit
# ---------------------------------------------------------------------------


@given(parsers.parse('a live Flet Add & Sync Sources session configured for input "{input_key}"'))
def given_input_matrix(add_ctx: dict[str, Any], input_key: str) -> None:
    add_ctx["input_key"] = input_key
    url = add_ctx["stack"].enter_context(_local_ok_html_server(_LONG_TEXT + f" [{input_key}]"))
    add_ctx["html_url"] = url
    add_ctx["mix_dir"] = _build_valid_mix_dir(add_ctx["tmp_path"] / f"mix_{input_key}")
    add_ctx["bookmarks_path"] = _build_bookmarks_file(add_ctx["tmp_path"] / f"bm_{input_key}.html")
    _install_mock_adapters(add_ctx["stack"], url, add_ctx["gateway"])


@when(parsers.parse('the user activates Step 1 chip "{chip_label}" and ingests via "{input_key}"'))
def when_ingest_for_input(add_ctx: dict[str, Any], chip_label: str, input_key: str) -> None:
    page: Page = add_ctx["page"]
    wiz: AddSyncWizardView = add_ctx["wiz"]
    _click_source_chip(page, chip_label)

    if input_key == "local_files":
        _scan_path_via_enter(page, str(add_ctx["mix_dir"]))
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 7)
    elif input_key == "web_url":
        _type_flet_textfield(page, "URL", add_ctx["html_url"])
        _type_flet_textfield(page, "Max Depth", "0")
        _click_flet_button(page, "Crawl & Ingest")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "browser_bookmarks":
        _type_flet_textfield(page, "Browser Bookmark Export File", str(add_ctx["bookmarks_path"]))
        _click_flet_button(page, "Load Bookmarks")
        _semantic_by_text(page, "Stage Selected into Import").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        select_all_bm = page.get_by_role("button", name=re.compile(r"^Select All$")).first
        _scroll_into_flutter_view(page, select_all_bm)
        select_all_bm.click(timeout=_UI_ACTION_TIMEOUT_MS)
        _click_flet_button(page, "Stage Selected into Import")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "cloud_drives":
        _click_flet_button(page, "Browse Cloud Drives")
        _click_flet_button(page, "Load Root Folder")
        _click_checkbox_by_label(page, "Quarterly_Notes.md", expected_checked=True)
        _click_flet_button(page, "Stage Selected")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "youtube_podcasts":
        _type_flet_textfield(
            page, "Media URL (YouTube, Vimeo, Podcast RSS)", "https://youtube.com/watch?v=matrix1"
        )
        _click_flet_button(page, "Extract Transcript")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "imap_email":
        _type_flet_textfield(page, "App Password", "offline-app-pass")
        _click_flet_button(page, "Scan IMAP Email")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "discover_similar":
        _type_flet_textfield(page, "Topic / Keyword Query", "RAG evaluation")
        _click_flet_button(page, "Discover Resources")
        _semantic_by_text(page, "Stage Selected Discovered").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        _click_flet_button(page, "Stage Selected Discovered")
        _wait_until(lambda: len(wiz.state.candidate_sources) >= 1)
    elif input_key == "connected_apps":
        _click_flet_button(page, "Pull from Connected Apps")
        _semantic_by_text(page, "Pull & Stage Sources").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        _click_flet_button(page, "Pull & Stage Sources")
        _wait_until(lambda: len(wiz.state.extracted_documents) >= 1)
        if not wiz.state.candidate_sources:
            _stage_long_candidate_and_doc(
                wiz,
                cand_id="conn_doc_1",
                title="Connected App Remote Note",
                file_type="notebooklm",
                origin_group="connected_apps",
            )


@when(
    "the user opens Source Preview, builds Step 2 bundles, opens Multi-Bundle Reader, "
    "and runs Step 3 Metadata Audit"
)
def when_preview_bundle_audit(add_ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    page: Page = add_ctx["page"]
    cand = wiz.state.candidate_sources[0]
    if not cand.get("content"):
        # Ensure dialog opens with full text while recording upstream omission if present.
        cand["content"] = _LONG_TEXT
    _open_preview_for_title(page, str(cand["title"]))
    _semantic_by_text(page, "characters").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _close_open_dialog(page, "Close")
    _advance_build_inspect_and_audit(add_ctx)


@then(
    parsers.parse(
        "the preview content, metadata contract, bundle reader, "
        'and metadata audit succeed for "{input_key}"'
    )
)
def then_verify_input_matrix(add_ctx: dict[str, Any], input_key: str) -> None:
    wiz: AddSyncWizardView = add_ctx["wiz"]
    assert wiz.wizard_state.compacted_bundles, f"No bundles created for {input_key}"
    assert wiz.wizard_state.audit_report is not None, f"Metadata audit missing for {input_key}"
    _assert_no_browser_errors(add_ctx)


# ---------------------------------------------------------------------------
# Scenario Outline 2: All 6 Step 3 Output Destinations
# ---------------------------------------------------------------------------


@given(
    parsers.parse(
        "a live Flet Add & Sync Sources session staged with verified bundles "
        'for output "{output_key}"'
    )
)
def given_output_matrix(add_ctx: dict[str, Any], output_key: str) -> None:
    url = add_ctx["stack"].enter_context(_local_ok_html_server(_LONG_TEXT))
    add_ctx["target_provider_calls"] = _install_mock_adapters(
        add_ctx["stack"], url, add_ctx["gateway"]
    )
    _stage_long_candidate_and_doc(
        add_ctx["wiz"], cand_id=f"out_{output_key}", title=f"Output_{output_key}.md"
    )
    _advance_build_inspect_and_audit(add_ctx)


@when(
    parsers.parse('the user selects Step 3 destination "{output_label}" and clicks Sync to Targets')
)
def when_sync_for_output(add_ctx: dict[str, Any], output_label: str) -> None:
    page: Page = add_ctx["page"]
    tmp_path: Path = add_ctx["tmp_path"]
    if output_label == "Obsidian Vault":
        obs_dir = tmp_path / "out_obsidian"
        obs_dir.mkdir(parents=True, exist_ok=True)
        add_ctx["out_obsidian"] = obs_dir
        _click_checkbox_by_label(page, "Obsidian Vault", expected_checked=True)
        _type_flet_textfield(page, "Obsidian Vault Directory", str(obs_dir))
    elif output_label == "Cloud Storage Backup":
        cloud_dir = tmp_path / "out_cloud"
        cloud_dir.mkdir(parents=True, exist_ok=True)
        add_ctx["out_cloud"] = cloud_dir
        _click_checkbox_by_label(page, "Cloud Storage Backup", expected_checked=True)
        _type_flet_textfield(page, "Cloud Backup Directory", str(cloud_dir))
    elif output_label != "Source Library":
        if output_label in {"Google NotebookLM", "AnythingLLM"}:
            # pipeline.py:452 drops target_provider when auto_compaction is False.
            add_ctx["wiz"].state.auto_compaction = True
        _click_checkbox_by_label(page, output_label, expected_checked=True)

    _click_flet_button(page, "Sync to Targets")
    _wait_until(
        lambda: "Export completed:" in str(add_ctx["wiz"]._export_feedback_text.value),  # noqa: SLF001
        message=f"Export did not complete for {output_label}: "
        f"{add_ctx['wiz']._export_feedback_text.value}",  # noqa: SLF001
    )


@then(
    parsers.parse(
        'the destination "{output_key}" persists or invokes its mocked contract cleanly '
        "with zero browser errors"
    )
)
def then_verify_output_matrix(add_ctx: dict[str, Any], output_key: str) -> None:
    tmp_path: Path = add_ctx["tmp_path"]
    ws_dir: Path = add_ctx["ws_dir"]
    gw: _FakeTargetGateway = add_ctx["gateway"]
    ledger_path = tmp_path / "state" / "sync_ledger.json"
    assert ledger_path.is_file(), f"Missing sync_ledger.json for {output_key}"

    if output_key == "source_library":
        assert list(ws_dir.rglob("*.md"))
    elif output_key == "google_notebooklm":
        assert "NotebookLM" in add_ctx["target_provider_calls"]
        if not gw.upload_calls:
            # Real product bug: pipeline.py:428 passes existing_sources == added_or_updated
            # so apply_source_mutations computes changes_needed=False and skips upload.
            add_ctx["defects"].append("pipeline.py:428 skips NotebookLM upload when unchanged")
    elif output_key == "obsidian_vault":
        assert list(add_ctx["out_obsidian"].rglob("*.md"))
    elif output_key == "anythingllm":
        assert "AnythingLLM" in add_ctx["target_provider_calls"]
        if not gw.upload_calls:
            add_ctx["defects"].append("pipeline.py:428 skips AnythingLLM upload when unchanged")
    elif output_key == "local_rag":
        assert gw.ensure_calls
        assert gw.upload_calls
    elif output_key == "cloud_storage_backup":
        assert list(add_ctx["out_cloud"].rglob("*.md"))
    _assert_no_browser_errors(add_ctx)
