"""BDD step definitions for Feature 25.3 Sources, Discovery, Media & Recommender GUI Workspace."""

from __future__ import annotations

import email.mime.multipart
import email.mime.text
import functools
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import docx
import flet as ft
import httpx
import openpyxl
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from PIL import Image
from pptx import Presentation
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.cloud_storage import CloudStorageFactory, CloudStorageScraper
from notebookbridge.adapters.ocr_engine import OCREngineAdapter
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

scenarios("../../features/sources_discovery/gui_sources_discovery_media.feature")


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a Flet control tree without mocks."""
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


def _find_textfield(root: Any, label: str) -> ft.TextField:
    return next(c for c in _walk_controls(root) if isinstance(c, ft.TextField) and c.label == label)


def _set_textfield(root: Any, label: str, value: str) -> ft.TextField:
    field = _find_textfield(root, label)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _find_checkbox(root: Any, label: str) -> ft.Checkbox:
    return next(c for c in _walk_controls(root) if isinstance(c, ft.Checkbox) and c.label == label)


def _set_checkbox(root: Any, label: str, *, value: bool) -> ft.Checkbox:
    chk = _find_checkbox(root, label)
    chk.value = value
    if callable(chk.on_change):
        handler = cast("Callable[[ft.Event[ft.Checkbox]], Any]", chk.on_change)
        handler(ft.Event(name="change", control=chk, data=str(value).lower()))
    return chk


def _find_dropdown(root: Any, label: str) -> ft.Dropdown:
    return next(c for c in _walk_controls(root) if isinstance(c, ft.Dropdown) and c.label == label)


def _select_dropdown(root: Any, label: str, value: str) -> ft.Dropdown:
    dd = _find_dropdown(root, label)
    dd.value = value
    if callable(dd.on_select):
        handler = cast("Callable[[ft.Event[ft.Dropdown]], Any]", dd.on_select)
        handler(ft.Event(name="select", control=dd, data=value))
    return dd


def _click_button(root: Any, label: str) -> None:
    btn = next(
        c
        for c in _walk_controls(root)
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton) and c.content == label
    )
    assert callable(btn.on_click), f"Button '{label}' has no on_click handler"
    handler = cast("Callable[[ft.Event[Any]], Any]", btn.on_click)
    handler(ft.Event(name="click", control=btn))


def _build_minimal_pdf_bytes(text: str) -> bytes:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()
        + stream
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    pdf = b"%PDF-1.4\n"
    offsets: list[int] = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf += obj
    xref_pos = len(pdf)
    pdf += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return pdf


def _start_http_server(
    routes: dict[str, tuple[int, str, bytes]],
) -> tuple[ThreadingHTTPServer, str]:
    class _FixtureHandler(BaseHTTPRequestHandler):
        routes_map: dict[str, tuple[int, str, bytes]] = routes

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            _ = (format, args)

        def _handle_get(self) -> None:
            entry = self.routes_map.get(self.path)
            if entry is None:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Not Found")
                return
            status, content_type, body = entry
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    setattr(_FixtureHandler, "do_GET", _FixtureHandler._handle_get)  # noqa: B010, SLF001

    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


class _LocalHttpDynamicPage:
    """Minimal Playwright-Page-compatible adapter backed by real HTTP requests."""

    def __init__(self) -> None:
        self._html = ""
        self._title = ""

    def goto(self, url: str) -> None:
        resp = httpx.get(url, timeout=5.0, follow_redirects=True)
        resp.raise_for_status()
        self._html = resp.text
        if "<title>" in self._html.lower():
            start = self._html.lower().find("<title>") + 7
            end = self._html.lower().find("</title>", start)
            self._title = self._html[start:end].strip() if end > start else url
        else:
            self._title = url

    def content(self) -> str:
        return self._html

    def title(self) -> str:
        return self._title

    def close(self) -> None:
        pass


class _FakeIMAPClient:
    """Deterministic in-memory IMAP client returning real RFC822 MIME payloads."""

    def __init__(self, raw_messages: list[bytes]) -> None:
        self._messages = raw_messages
        self.logged_in = False
        self.selected_folder = ""
        self.search_queries: list[tuple[str, ...]] = []

    def login(self, _user: str, _password: str) -> tuple[str, list[bytes]]:
        self.logged_in = True
        return "OK", [b"Logged in"]

    def select(self, folder: str = "INBOX") -> tuple[str, list[bytes]]:
        self.selected_folder = folder
        return "OK", [str(len(self._messages)).encode()]

    def search(self, _charset: Any, *criteria: str) -> tuple[str, list[bytes]]:
        self.search_queries.append(criteria)
        ids = b" ".join(str(idx).encode() for idx in range(1, len(self._messages) + 1))
        return "OK", [ids]

    def fetch(self, msg_id: str, _parts: str) -> tuple[str, list[tuple[bytes, bytes]]]:
        idx = int(msg_id) - 1
        return "OK", [(b"1 (RFC822)", self._messages[idx])]

    def close(self) -> tuple[str, list[bytes]]:
        return "OK", []

    def logout(self) -> tuple[str, list[bytes]]:
        return "BYE", []


@pytest.fixture
def context() -> Iterator[dict[str, Any]]:
    ctx: dict[str, Any] = {"servers": [], "cloud_scrapers": []}
    yield ctx
    for scraper_cls in ctx.get("cloud_scrapers", []):
        if scraper_cls in CloudStorageFactory._scrapers:  # noqa: SLF001
            CloudStorageFactory._scrapers.remove(scraper_cls)  # noqa: SLF001
    for srv in ctx.get("servers", []):
        srv.shutdown()
        srv.server_close()


def _mount_app(
    ctx: dict[str, Any],
    tmp_path: Path,
    *,
    imap_factory: Any = None,
) -> tuple[NotebookBridgeUniversalApp, ft.Page]:
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        imap_factory=imap_factory,
    )
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.SOURCES_DISCOVERY.value)
    assert sess.get_page_patch() is not None
    ctx["app"] = app
    ctx["sess"] = sess
    ctx["page"] = page
    return app, page


# --- Scenario 1 ---


@given("a temporary folder containing real TXT, HTML, PDF, DOCX, XLSX, PPTX, and PNG image files")
def given_multiformat_folder(context: dict[str, Any], tmp_path: Path) -> None:
    src_dir = tmp_path / "multi_sources"
    src_dir.mkdir()

    (src_dir / "alpha.txt").write_text(
        "Plain text research overview on distributed consensus protocols.",
        encoding="utf-8",
    )
    (src_dir / "beta.html").write_text(
        "<!DOCTYPE html><html><head><title>Beta HTML Guide</title></head>"
        "<body><main><h1>Beta HTML Guide</h1>"
        "<p>Structured HTML knowledge content cleaned to markdown.</p></main></body></html>",
        encoding="utf-8",
    )
    (src_dir / "gamma.pdf").write_bytes(
        _build_minimal_pdf_bytes("Gamma PDF empirical benchmark report findings."),
    )

    word_doc = docx.Document()
    word_doc.add_heading("Delta DOCX Architecture", level=1)
    word_doc.add_paragraph("Modular ingestion design using CompositeDocumentParser.")
    word_doc.save(str(src_dir / "delta.docx"))

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "MetricsSheet"
    ws.append(["Metric", "Score"])
    ws.append(["Recall", "0.96"])
    wb.save(str(src_dir / "epsilon.xlsx"))

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    if slide.shapes.title is not None:
        slide.shapes.title.text = "Zeta PPTX Briefing"
    for ph in slide.placeholders:
        if ph.has_text_frame and ph != slide.shapes.title:
            ph.text = "Presentation takeaway on citation lineage."
    prs.save(str(src_dir / "zeta.pptx"))

    img = Image.new("RGB", (240, 80), color="white")
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    (src_dir / "eta_scan.png").write_bytes(img_buf.getvalue())

    context["scan_dir"] = src_dir
    _mount_app(context, tmp_path)


@when('the user scans that folder from the "Sources & Discovery" workspace')
def when_scan_multiformat_folder(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    scan_dir: Path = context["scan_dir"]
    _set_textfield(page, "Local Directory Path", str(scan_dir))

    if OCREngineAdapter().is_available():
        _click_button(page, "Scan Local Path")
    else:
        with (
            patch("notebookbridge.adapters.ocr_engine.PYTESSERACT_AVAILABLE", new=True),
            patch("pytesseract.get_tesseract_version", return_value="5.3.0"),
            patch(
                "pytesseract.image_to_string",
                return_value="Eta scanned OCR diagram text extracted cleanly.",
            ),
        ):
            _click_button(page, "Scan Local Path")


@then(
    "CompositeDocumentParser and OCREngineAdapter should extract real text and metadata "
    "into the candidate checklist"
)
def then_verify_multiformat_candidates(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    candidates = app.get_candidate_sources()
    docs = app.workspace_state.extracted_documents

    assert len(candidates) == 7
    assert len(docs) == 7
    assert all(item.get("is_mock") is False for item in candidates)

    joined_content = "\n".join(doc.content for doc in docs)
    assert "distributed consensus protocols" in joined_content
    assert "Structured HTML knowledge content" in joined_content
    assert "Gamma PDF empirical benchmark report findings" in joined_content
    assert "CompositeDocumentParser" in joined_content
    assert "MetricsSheet" in joined_content
    assert "Zeta PPTX Briefing" in joined_content
    assert "Eta scanned OCR diagram text extracted cleanly" in joined_content

    for doc in docs:
        assert doc.metadata.is_local is True
        assert doc.metadata.filename != ""
        assert doc.metadata.file_size > 0
        assert doc.metadata.file_format.startswith(".")

    checkbox_labels = [
        str(c.label) for c in _walk_controls(page) if isinstance(c, ft.Checkbox) and c.label
    ]
    assert any("gamma" in lbl and "[PDF]" in lbl for lbl in checkbox_labels)
    assert any("eta_scan.png" in lbl for lbl in checkbox_labels)

    # Editing an existing local file and re-scanning updates extracted_documents in place
    alpha_path: Path = context["scan_dir"] / "alpha.txt"
    alpha_path.write_text("Updated distributed consensus protocol findings.", encoding="utf-8")
    app.load_candidate_sources_from_path(str(alpha_path), update_ui=False)
    assert len(app.workspace_state.extracted_documents) == 7
    assert len(app.get_candidate_sources()) == 7
    assert any(
        "Updated distributed consensus protocol findings." in d.content
        for d in app.workspace_state.extracted_documents
    )


# --- Scenario 2 ---


@given("a local HTTP fixture server serving robots.txt and linked HTML pages")
def given_http_crawl_fixture(context: dict[str, Any], tmp_path: Path) -> None:
    routes = {
        "/robots.txt": (
            200,
            "text/plain; charset=utf-8",
            b"User-agent: *\nDisallow: /private/\n",
        ),
        "/index.html": (
            200,
            "text/html; charset=utf-8",
            (
                b"<html><head><title>Seed Knowledge Hub</title></head><body>"
                b"<a href='/allowed.html'>Allowed Page</a>"
                b"<a href='/private/secret.html'>Secret Page</a>"
                b"</body></html>"
            ),
        ),
        "/allowed.html": (
            200,
            "text/html; charset=utf-8",
            (
                b"<html><head><title>Allowed Knowledge Page</title></head>"
                b"<body><main><p>Publicly crawlable research article.</p></main></body></html>"
            ),
        ),
        "/private/secret.html": (
            200,
            "text/html; charset=utf-8",
            (
                b"<html><head><title>Private Disallowed Page</title></head>"
                b"<body><p>Confidential secret content.</p></body></html>"
            ),
        ),
        "/dynamic.html": (
            200,
            "text/html; charset=utf-8",
            (
                b"<html><head><title>Dynamic Rendered Article</title></head>"
                b"<body><main><p>Dynamic page rendered via scraper.</p></main></body></html>"
            ),
        ),
    }
    server, base_url = _start_http_server(routes)
    context["servers"].append(server)
    context["crawl_base_url"] = base_url

    app, _page = _mount_app(context, tmp_path)
    setattr(app, "_dynamic_page_factory", _LocalHttpDynamicPage)  # noqa: B010


@when('the user runs dynamic and recursive web crawling from the "Sources & Discovery" workspace')
def when_run_dynamic_and_recursive_crawl(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    base_url: str = context["crawl_base_url"]

    _set_textfield(page, "Seed Web URL", f"{base_url}/index.html")
    _set_textfield(page, "Max Crawl Depth", "2")
    _set_textfield(page, "Max Pages Per Domain", "10")
    _set_checkbox(page, "Enforce robots.txt Ethical Policy", value=True)
    _click_button(page, "Run Web Crawl")

    _set_textfield(page, "Seed Web URL", f"{base_url}/dynamic.html")
    _click_button(page, "Scrape Dynamic Page")

    _set_textfield(page, "Seed Web URL", f"{base_url}/private/secret.html")
    _click_button(page, "Scrape Dynamic Page")


@then(
    "EthicalCrawlingPolicy should skip disallowed paths and RecursiveUrlCrawler "
    "should add allowed pages to candidate sources"
)
def then_verify_robots_and_crawled_sources(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    base_url: str = context["crawl_base_url"]
    urls = {item.get("path_or_url") for item in app.get_candidate_sources()}

    assert f"{base_url}/index.html" in urls
    assert f"{base_url}/allowed.html" in urls
    assert f"{base_url}/dynamic.html" in urls
    assert f"{base_url}/private/secret.html" not in urls

    doc_titles = {doc.title for doc in app.workspace_state.extracted_documents}
    assert "Allowed Knowledge Page" in doc_titles
    assert "Dynamic Rendered Article" in doc_titles
    assert "Private Disallowed Page" not in doc_titles


# --- Scenario 3 ---


@given("a mock IMAP mailbox adapter with attachments and a local HTTP cloud storage fixture")
def given_imap_and_cloud_fixtures(context: dict[str, Any], tmp_path: Path) -> None:
    mime_msg = email.mime.multipart.MIMEMultipart()
    mime_msg["From"] = "researcher@example.com"
    mime_msg["Subject"] = "Quarterly Architecture Digest"
    mime_msg["Date"] = "Sun, 13 Dec 2026 10:00:00 +0000"
    mime_msg.attach(email.mime.text.MIMEText("Email body summary of quarterly findings.", "plain"))
    attachment = email.mime.text.MIMEText(
        "Attachment text: Benchmark latency decreased by 42 percent.",
        "plain",
    )
    attachment.add_header("Content-Disposition", "attachment", filename="benchmark_notes.txt")
    mime_msg.attach(attachment)
    raw_bytes = mime_msg.as_bytes()

    cloud_payload = json.dumps(
        {
            "is_folder": True,
            "title": "Shared Cloud Folder",
            "items": [
                {
                    "id": "cloud_item_1",
                    "title": "Cloud Roadmap Brief",
                    "content": "Cloud document detailing multi-target sync roadmap.",
                    "author": "Cloud Team",
                }
            ],
        }
    ).encode("utf-8")
    server, base_url = _start_http_server(
        {
            "/cloud/folder.json": (200, "application/json", cloud_payload),
        }
    )
    context["servers"].append(server)
    context["cloud_url"] = f"{base_url}/cloud/folder.json"

    class _LocalHttpCloudScraper(CloudStorageScraper):
        @classmethod
        def can_handle(cls, url: str) -> bool:
            return url.startswith(base_url)

        def extract_sources(self, url: str) -> list[SourceDocument]:
            raw = self.fetcher(url)
            data = json.loads(raw)
            return [
                SourceDocument(
                    id=str(item["id"]),
                    title=str(item["title"]),
                    content=str(item["content"]),
                    url=url,
                    metadata=ContextMetadata(
                        source_url=url,
                        title=str(item["title"]),
                        author=str(item.get("author", "")),
                    ),
                )
                for item in data.get("items", [])
            ]

    CloudStorageFactory.register_scraper(_LocalHttpCloudScraper)
    context["cloud_scrapers"].append(_LocalHttpCloudScraper)

    imap_clients: list[_FakeIMAPClient] = []
    context["imap_clients"] = imap_clients

    def _imap_factory(**_kwargs: Any) -> _FakeIMAPClient:
        client = _FakeIMAPClient([raw_bytes])
        imap_clients.append(client)
        return client

    _mount_app(context, tmp_path, imap_factory=_imap_factory)


@when(
    "the user triggers IMAP attachment ingestion and CloudStorageFactory URL ingestion "
    'in "Sources & Discovery"'
)
def when_ingest_imap_and_cloud(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    _set_textfield(page, "Cloud Storage / Web Clipper URL", context["cloud_url"])
    _click_button(page, "Queue Cloud URL")

    _select_dropdown(page, "IMAP Provider", "GMAIL")
    _set_textfield(page, "IMAP Username / Email", "researcher@example.com")
    _set_textfield(page, "IMAP Password / App Token", "app-secret-token")
    _set_textfield(page, "IMAP Folder", "INBOX")
    _set_textfield(page, "Subject Query (optional)", "Architecture")
    _set_checkbox(page, "Extract Email Attachments", value=True)
    _click_button(page, "Fetch IMAP Emails")

    _set_textfield(page, "Web Clipper Port", "0")
    _click_button(page, "Start Web Clipper")
    ws_discovery = app._workspaces[WorkspaceName.SOURCES_DISCOVERY.value]  # noqa: SLF001
    assert hasattr(ws_discovery, "_clipper_lock")
    clipper = getattr(ws_discovery, "_clipper_endpoint", None)
    assert clipper is not None
    assert clipper.is_running()
    try:
        clip_resp = httpx.post(
            f"http://127.0.0.1:{clipper.port}/api/clip",
            json={
                "url": "https://clipped.example.org/note",
                "title": "Clipped Architecture Note",
                "content": "<p>Clipped HTML body from browser extension.</p>",
            },
            timeout=3.0,
        )
        assert clip_resp.status_code == 200
        _click_button(page, "Drain Web Clipper")
    finally:
        assert callable(page.on_disconnect)
        on_disconnect = cast("Callable[[ft.Event[ft.Page]], Any]", page.on_disconnect)
        on_disconnect(ft.Event(name="disconnect", control=page))
        assert not clipper.is_running()


@then(
    "extracted email documents, attachments, and cloud documents should appear "
    "in the candidate checklist"
)
def then_verify_imap_and_cloud_candidates(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    imap_clients: list[_FakeIMAPClient] = context["imap_clients"]
    assert len(imap_clients) == 1
    assert imap_clients[0].search_queries == [('SUBJECT "Architecture"',)]

    titles = {item.get("title") for item in app.get_candidate_sources()}
    contents = "\n".join(doc.content for doc in app.workspace_state.extracted_documents)

    assert "Quarterly Architecture Digest" in titles
    assert "benchmark_notes.txt" in titles
    assert "Cloud Roadmap Brief" in titles
    assert "Clipped Architecture Note" in titles
    assert "Benchmark latency decreased by 42 percent." in contents
    assert "multi-target sync roadmap" in contents
    assert "Clipped HTML body from browser extension." in contents


# --- Scenario 4 ---


@given(
    "deterministic local media feed fixtures with captions and an audio-only episode "
    "lacking native captions"
)
def given_local_media_fixtures(context: dict[str, Any], tmp_path: Path) -> None:
    routes: dict[str, tuple[int, str, bytes]] = {
        "/audio/ep2.mp3": (200, "audio/mpeg", b"ID3-FAKE-AUDIO-STREAM"),
        "/podcast.xml": (200, "application/rss+xml; charset=utf-8", b""),
    }
    server, base_url = _start_http_server(routes)
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<rss version='2.0'><channel><title>Engineering Deep Dive</title>"
        "<item><title>AI Episode 1: Captions Ready</title>"
        f"<enclosure url='{base_url}/audio/ep1.mp3' type='audio/mpeg'/>"
        "<description>Native transcript covering agent orchestration patterns.</description>"
        "</item>"
        "<item><title>AI Episode 2: Audio Only</title>"
        f"<enclosure url='{base_url}/audio/ep2.mp3' type='audio/mpeg'/>"
        "<description></description>"
        "</item>"
        "<item><title>Off-Topic Gardening Special</title>"
        f"<enclosure url='{base_url}/audio/ep3.mp3' type='audio/mpeg'/>"
        "<description>Unrelated gardening notes.</description>"
        "</item>"
        "</channel></rss>"
    ).encode()
    routes["/podcast.xml"] = (
        200,
        "application/rss+xml; charset=utf-8",
        rss_xml,
    )
    context["servers"].append(server)
    context["media_feed_url"] = f"{base_url}/podcast.xml"

    app, _page = _mount_app(context, tmp_path)
    setattr(  # noqa: B010
        app,
        "_stt_engine",
        functools.partial(
            lambda audio_path: f"Local STT transcript for {audio_path}: spoken audio synthesis."
        ),
    )


@when(
    "the user expands the playlist with item selection rules and enables Audio STT fallback "
    'in "Sources & Discovery"'
)
def when_expand_media_with_stt(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    _set_textfield(page, "Media / Playlist URL", context["media_feed_url"])
    _select_dropdown(page, "Media Source Type", "rss")
    _set_textfield(page, "Max Media Items", "2")
    _set_textfield(page, "Title Filter Pattern (regex)", "AI Episode")
    _set_checkbox(page, "Enable Local Audio STT Fallback", value=True)
    _click_button(page, "Expand & Extract Media")

    # Also exercise YouTube playlist & Vimeo showcase expansion with deterministic caption fixtures
    setattr(  # noqa: B010
        app,
        "_youtube_playlist_items",
        [
            "https://www.youtube.com/watch?v=yt_vid_demo",
            "https://www.youtube.com/watch?v=yt_vid_two2",
        ],
    )
    setattr(  # noqa: B010
        app,
        "_youtube_caption_data",
        {"yt_vid_demo": "YouTube playlist caption transcript text."},
    )
    _set_textfield(page, "Media / Playlist URL", "https://www.youtube.com/playlist?list=PL123")
    _select_dropdown(page, "Media Source Type", "youtube")
    _set_textfield(page, "Max Media Items", "1")
    _set_textfield(page, "Title Filter Pattern (regex)", "")
    _set_checkbox(page, "Enable Local Audio STT Fallback", value=False)
    _click_button(page, "Expand & Extract Media")

    setattr(app, "_vimeo_showcase_items", ["https://vimeo.com/99887766"])  # noqa: B010
    setattr(  # noqa: B010
        app,
        "_vimeo_vtt_map",
        {"99887766": "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nVimeo showcase VTT caption text."},
    )
    _set_textfield(page, "Media / Playlist URL", "https://vimeo.com/showcase/54321")
    _select_dropdown(page, "Media Source Type", "vimeo")
    _set_textfield(page, "Max Media Items", "1")
    _click_button(page, "Expand & Extract Media")


@then(
    "MediaTranscriptExtractor should expand selected episodes and AudioSTTFallbackPipeline "
    "should produce a fallback transcript"
)
def then_verify_media_and_stt_fallback(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    titles = {item.get("title") for item in app.get_candidate_sources()}
    contents = "\n".join(doc.content for doc in app.workspace_state.extracted_documents)

    assert "AI Episode 1: Captions Ready" in titles
    assert "AI Episode 2: Audio Only" in titles
    assert "Off-Topic Gardening Special" not in titles
    assert "Native transcript covering agent orchestration patterns." in contents
    assert "spoken audio synthesis" in contents
    assert "YouTube playlist caption transcript text." in contents
    assert "Vimeo showcase VTT caption text." in contents
    assert (app.workspace_state.downloads_dir / "ep2.mp3").exists()
    assert (app.workspace_state.downloads_dir / "ep2_transcript.txt").exists()


# --- Scenario 5 ---


@given("existing source documents and a local web discovery search endpoint")
def given_docs_and_search_endpoint(context: dict[str, Any], tmp_path: Path) -> None:
    search_results = json.dumps(
        [
            {
                "url": "https://quantum-hub.org/error-correction",
                "title": "Surface Codes for Quantum Error Correction",
                "snippet": "Comprehensive overview of fault-tolerant quantum computing qubits.",
                "relevance_score": 0.93,
            },
            {
                "url": "https://quantum-research.edu/logical-qubits",
                "title": "Logical Qubit Benchmarking Primer",
                "snippet": "Evaluating logical qubit fidelity in superconducting hardware.",
                "relevance_score": 0.78,
            },
        ]
    ).encode("utf-8")
    server, base_url = _start_http_server(
        {
            "/search": (200, "application/json", search_results),
        }
    )
    context["servers"].append(server)

    app, _page = _mount_app(context, tmp_path)
    app.workspace_state.extracted_documents.append(
        SourceDocument(
            id="existing_quantum_1",
            title="Quantum Computing Notes",
            content="Notes on quantum computing qubits and fault tolerance.",
            metadata=ContextMetadata(title="Quantum Computing Notes", is_local=True),
        )
    )
    setattr(  # noqa: B010
        app,
        "_search_adapter",
        lambda _query: httpx.get(f"{base_url}/search", timeout=5.0).json(),
    )


@when(
    'the user enters a topic description and clicks "Recommend Resources" in "Sources & Discovery"'
)
def when_run_recommender(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    _set_textfield(page, "Recommender Topic Prompt", "quantum error correction qubits")
    _set_textfield(page, "Max Recommendations", "5")
    _set_textfield(page, "Min Relevance (0.0 - 1.0)", "0.65")
    _click_button(page, "Recommend Resources")


@then(
    "ResourceRecommendationEngine should populate ranked candidate items that can be "
    "filtered, toggled, and previewed"
)
def then_verify_recommender_checklist_interactions(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]

    candidates = app.get_candidate_sources()
    assert len(candidates) == 2
    assert candidates[0]["title"] == "Surface Codes for Quantum Error Correction"
    assert candidates[0]["selected"] is True
    assert candidates[1]["title"] == "Logical Qubit Benchmarking Primer"
    assert candidates[1]["selected"] is False

    # Filter by search query & category chip
    app.apply_category_filter("Web")
    app.set_search_filter("Surface Codes")
    visible = app.get_visible_candidate_sources()
    assert len(visible) == 1
    assert visible[0]["title"] == "Surface Codes for Quantum Error Correction"

    # Toggle selection and inspect preview dialog
    second_id = candidates[1]["id"]
    app.toggle_candidate_selection(second_id)
    assert app.get_selected_candidate_count() == 2

    app.set_search_filter("")
    preview_btn = next(
        c
        for c in _walk_controls(page)
        if isinstance(c, ft.IconButton) and c.tooltip == "Preview Source Content"
    )
    assert callable(preview_btn.on_click)
    cast("Callable[[ft.Event[ft.IconButton]], Any]", preview_btn.on_click)(
        ft.Event(name="click", control=preview_btn)
    )
    dlg = page.pop_dialog()
    assert isinstance(dlg, ft.AlertDialog)
    assert isinstance(dlg.title, ft.Text)
    assert "Surface Codes" in str(dlg.title.value)
