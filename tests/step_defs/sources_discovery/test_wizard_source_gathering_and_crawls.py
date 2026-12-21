"""BDD step definitions for Feature 39.2: Source Gathering, OCR, Bookmarks & URL Crawls."""

from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import Any, Self

import httpx
import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

import notebookbridge.extractors.parsers as parsers_mod
from notebookbridge.cli import _load_selected_bookmarks
from notebookbridge.domain.exceptions import NetworkError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.parsers import PDFParser
from notebookbridge.extractors.recursive_url_crawler import (
    CrawlErrorRecord,
    CrawlOutcome,
    RecursiveUrlCrawler,
)
from notebookbridge.gui.bookmark_wizard import (
    BookmarkSelectionItem,
    get_selected_bookmarks,
    load_bookmark_checklist,
    toggle_folder,
)
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.utils.cloud_placeholders import (
    FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
    FolderScanResult,
    hydrate_cloud_placeholder,
    is_cloud_only_placeholder,
    scan_local_folder,
)

FEATURE_FILE = "../../features/sources_discovery/wizard_source_gathering_and_crawls.feature"


class _MockPageImage:
    """Mock pdfplumber PageImage exposing .original PIL Image."""

    def __init__(self, image: Image.Image) -> None:
        self.original = image


class _MockScannedPage:
    """Mock pdfplumber page that yields 0 extracted text and renders a PIL image."""

    def __init__(self, text: str = "") -> None:
        self._text = text

    def extract_text(self) -> str:
        return self._text

    def to_image(self, resolution: int = 150) -> _MockPageImage:
        _ = resolution
        return _MockPageImage(Image.new("RGB", (64, 64), color="white"))


class _MockScannedPDF:
    """Mock pdfplumber PDF context manager."""

    def __init__(
        self,
        pages: list[_MockScannedPage],
        metadata: dict[str, str] | None = None,
    ) -> None:
        self.pages = pages
        self.metadata = metadata or {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        pass


class _StubOCRAdapter:
    """Stub OCREngineAdapter verifying PNG bytes input."""

    def __init__(self, extracted_text: str) -> None:
        self.extracted_text = extracted_text
        self.received_payloads: list[bytes | Path] = []

    def extract_text(self, image: bytes | Path, options: object = None) -> str:  # noqa: ARG002
        self.received_payloads.append(image)
        return self.extracted_text


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Switch single-select source panels while staging local files, "
    "OneDrive placeholders, and OCR PDFs with progress",
)
def test_single_select_sources_onedrive_and_ocr_fallback() -> None:
    """Scenario 1: Single-select source switcher, OneDrive placeholder skip/retry, and PDF OCR."""


@scenario(
    FEATURE_FILE,
    "Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners",  # noqa: E501
)
def test_background_url_crawl_report_and_errors() -> None:
    """Background URL crawls enforce robots policy and report structured network/policy errors."""


@scenario(
    FEATURE_FILE,
    "Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0",
)
def test_nested_bookmarks_unselected_and_depth0_crawl() -> None:
    """Nested bookmarks start unselected, toggle recursively, and crawl at Depth 0 by default."""


# ---------------------------------------------------------------------------
# Scenario 1: Single-select source panels, OneDrive placeholders, OCR PDFs
# ---------------------------------------------------------------------------


@given(
    "the Add & Sync Sources Screen 1 wizard is mounted with zero staged items",
    target_fixture="wizard_ctx",
)
def given_screen1_mounted(tmp_path: Path) -> dict[str, Any]:
    return {
        "tmp_path": tmp_path,
        "selected_source_type": "Local Files & Folders",
        "expanded_panels": ["Local Files & Folders"],
        "staged_items": [],
        "warnings": [],
    }


@when(
    "the user switches between single-select source pills and stages local files "
    "including a 0-text scanned PDF and an un-hydrated OneDrive placeholder"
)
def when_switch_pills_and_stage_files(
    wizard_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = wizard_ctx["tmp_path"]

    # Switch single-select source pills: only one panel expanded at a time
    for pill in ("URL", "Browser Bookmarks", "Local Files & Folders"):
        wizard_ctx["selected_source_type"] = pill
        wizard_ctx["expanded_panels"] = [pill]

    # Create local folder with a normal file, a scanned PDF, and an un-hydrated OneDrive placeholder
    scan_dir = tmp_path / "local_sources"
    scan_dir.mkdir()

    notes_file = scan_dir / "notes.txt"
    notes_file.write_text("Regular local notes.", encoding="utf-8")

    scanned_pdf = scan_dir / "scanned_invoice.pdf"
    scanned_pdf.write_bytes(b"%PDF-1.4 scanned image only")

    placeholder_file = scan_dir / "cloud_report.docx.onedrive_placeholder"
    placeholder_file.write_bytes(b"")

    # Also test Windows attribute-based detection via stat stub
    attr_placeholder = scan_dir / "onedrive_attr.pdf"
    attr_placeholder.write_bytes(b"")
    orig_stat = Path.stat

    class _FakeStat:
        def __init__(self, real_stat: Any, attrs: int) -> None:
            self._real = real_stat
            self.st_file_attributes = attrs

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

    def fake_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        real = orig_stat(self, *args, **kwargs)
        if self == attr_placeholder:
            return _FakeStat(real, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
        return real

    monkeypatch.setattr(Path, "stat", fake_stat)

    # Scan folder: un-hydrated placeholders must be skipped without staging 0-byte payloads
    scan_result: FolderScanResult = scan_local_folder(scan_dir)
    wizard_ctx["scan_result"] = scan_result
    wizard_ctx["attr_placeholder_detected"] = is_cloud_only_placeholder(attr_placeholder)

    # Stage hydrated candidates additively
    for cand in scan_result.candidates:
        wizard_ctx["staged_items"].append(cand)

    if scan_result.skipped_placeholders:
        count = len(scan_result.skipped_placeholders)
        wizard_ctx["warnings"].append(
            f"Skipped {count} cloud-only placeholder(s). Download & Retry."
        )
        wizard_ctx["download_and_retry_available"] = True

    # Test hydration retry (un-hydrated remains False; hydrated becomes True)
    wizard_ctx["hydration_failed_result"] = hydrate_cloud_placeholder(
        placeholder_file, timeout_seconds=0.2
    )

    # Parse scanned 0-text PDF via PDFParser with OCR fallback + ContextMetadata preservation
    mock_pdf = _MockScannedPDF([_MockScannedPage(text="")], metadata={"Title": "Scanned Invoice"})
    monkeypatch.setattr(parsers_mod.pdfplumber, "open", lambda _stream: mock_pdf)

    ocr_stub = _StubOCRAdapter("Extracted OCR text from scanned invoice.")
    pdf_parser = PDFParser(ocr_adapter=ocr_stub, enable_ocr_fallback=True)
    initial_meta = ContextMetadata(
        source_url="file:///scanned_invoice.pdf",
        author="Scanner",
        origin_group="local",
        tags=("finance",),
    )
    ocr_doc = pdf_parser.parse(scanned_pdf, metadata=initial_meta)
    wizard_ctx["ocr_doc"] = ocr_doc
    wizard_ctx["ocr_stub"] = ocr_stub
    wizard_ctx["staged_items"].append(
        {
            "path": str(scanned_pdf),
            "title": ocr_doc.title,
            "content": ocr_doc.content,
            "ocr_applied": ocr_doc.metadata.ocr_applied,
        }
    )


@then("only one source panel is expanded at a time while staged items accumulate additively")
def then_single_panel_and_additive_staging(wizard_ctx: dict[str, Any]) -> None:
    assert len(wizard_ctx["expanded_panels"]) == 1
    assert wizard_ctx["selected_source_type"] == "Local Files & Folders"
    # Staged items accumulated from folder scan + parsed OCR document, excluding 0-byte placeholders
    staged_paths = {item["path"] for item in wizard_ctx["staged_items"]}
    assert any(p.endswith("notes.txt") for p in staged_paths)
    assert any(p.endswith("scanned_invoice.pdf") for p in staged_paths)
    assert not any(p.endswith(".onedrive_placeholder") for p in staged_paths)
    assert not any(p.endswith("onedrive_attr.pdf") for p in staged_paths)


@then(
    "scanned PDFs extract text via automatic OCR fallback while cloud-only placeholders "
    "display a clear skip warning and Download & Retry option"
)
def then_ocr_fallback_and_placeholder_warning(wizard_ctx: dict[str, Any]) -> None:
    ocr_doc = wizard_ctx["ocr_doc"]
    ocr_stub: _StubOCRAdapter = wizard_ctx["ocr_stub"]

    # OCR fallback produced text and received PNG bytes
    assert "Extracted OCR text from scanned invoice." in ocr_doc.content
    assert len(ocr_stub.received_payloads) == 1
    payload = ocr_stub.received_payloads[0]
    assert isinstance(payload, bytes)
    # Verify valid PNG header in bytes sent to ocr_adapter.extract_text
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(payload)) as img:
        assert img.format == "PNG"

    # ContextMetadata fields preserved via dataclasses.replace + ocr_applied=True
    assert ocr_doc.metadata.ocr_applied is True
    assert ocr_doc.metadata.jit_fallback_notice == "OCR ran locally via Tesseract."
    assert ocr_doc.metadata.author == "Scanner"
    assert ocr_doc.metadata.origin_group == "local"
    assert ocr_doc.metadata.tags == ("finance",)
    assert ocr_doc.metadata.source_url == "file:///scanned_invoice.pdf"

    # OneDrive placeholder detection, skip warning & Download & Retry
    assert wizard_ctx["attr_placeholder_detected"] is True
    scan_result: FolderScanResult = wizard_ctx["scan_result"]
    assert len(scan_result.skipped_placeholders) == 2
    assert wizard_ctx["download_and_retry_available"] is True
    assert any("Download & Retry" in w for w in wizard_ctx["warnings"])
    assert wizard_ctx["hydration_failed_result"] is False


# ---------------------------------------------------------------------------
# Scenario 2: Background URL crawls with enforced robots policy & errors
# ---------------------------------------------------------------------------


@given("the user selects the URL panel without any robots.txt override toggle")
def given_url_panel_enforced_robots(context: dict[str, Any]) -> None:
    policy = EthicalCrawlingPolicy(default_delay_seconds=0.0, respect_robotstxt=True)
    assert policy.respect_robotstxt is True
    context["policy"] = policy


def _mock_httpx_get(url: str, **_kwargs: Any) -> httpx.Response:
    req = httpx.Request("GET", url)
    if "unreachable.invalid" in url:
        dns_msg = "Name or service not known"
        raise httpx.ConnectError(dns_msg, request=req)
    if "timeout.example.com" in url:
        timeout_msg = "timed out"
        raise httpx.ReadTimeout(timeout_msg, request=req)
    for code in (403, 404, 429, 500):
        if f"/{code}" in url:
            return httpx.Response(code, request=req, text=f"Error {code}")
    return httpx.Response(200, request=req, text="<html><title>OK</title></html>")


@when(
    "the user crawls an unreachable domain, HTTP 403/404/429/500 endpoint, or robots-disallowed URL in the background"  # noqa: E501
)
def when_crawl_failures_and_cancellation(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    monkeypatch.setattr(httpx, "get", _mock_httpx_get)

    crawler = RecursiveUrlCrawler(max_pages_per_domain=10, max_depth=0, policy=policy)

    # Unreachable DNS failure with raise_on_empty_failure=True -> NetworkError
    with pytest.raises(NetworkError) as dns_exc_info:
        crawler.crawl_with_report("https://unreachable.invalid/page", raise_on_empty_failure=True)
    context["dns_report"] = FriendlyErrorTranslator.translate(dns_exc_info.value)
    context["dns_outcome"] = crawler.crawl_with_report("https://unreachable.invalid/page")

    # HTTP 403/404/429/500 failures
    http_outcomes: dict[int, CrawlOutcome] = {}
    http_reports: dict[int, Any] = {}
    for code in (403, 404, 429, 500):
        http_outcomes[code] = crawler.crawl_with_report(f"https://example.com/{code}")
        with pytest.raises(NetworkError) as http_exc_info:
            crawler.crawl_with_report(f"https://example.com/{code}", raise_on_empty_failure=True)
        http_reports[code] = FriendlyErrorTranslator.translate(http_exc_info.value)
    context["http_outcomes"] = http_outcomes
    context["http_reports"] = http_reports

    # Robots-disallowed URL -> CrawlErrorRecord(reason="robots_disallowed") & ValidationError
    class _DisallowPolicy(EthicalCrawlingPolicy):
        def can_fetch(self, url: str, _user_agent: str | None = None) -> bool:
            return "blocked" not in url

    robots_crawler = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=0,
        policy=_DisallowPolicy(default_delay_seconds=0.0, respect_robotstxt=True),
    )
    robots_outcome = robots_crawler.crawl_with_report("https://example.com/blocked")
    context["robots_outcome"] = robots_outcome
    with pytest.raises(ValidationError) as robots_exc_info:
        robots_crawler.crawl_with_report(
            "https://example.com/blocked",
            raise_on_empty_failure=True,
        )
    context["robots_report"] = FriendlyErrorTranslator.translate(robots_exc_info.value)

    # Progress callback + Cancel event mid-crawl
    cancel_event = threading.Event()
    progress_events: list[tuple[int, str]] = []

    def _on_progress(count: int, url: str) -> None:
        progress_events.append((count, url))
        if count >= 1:
            cancel_event.set()

    def _multi_page_fetcher(url: str) -> SourceDocument:
        return SourceDocument(
            url=url,
            title=url,
            content=(
                '<html><body><a href="https://example.com/p2">P2</a>'
                '<a href="https://example.com/p3">P3</a></body></html>'
            ),
            metadata=ContextMetadata(source_url=url, title=url),
        )

    progress_crawler = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=1,
        fetcher=_multi_page_fetcher,
        policy=policy,
    )
    cancelled_outcome = progress_crawler.crawl_with_report(
        "https://example.com/p1",
        cancel_event=cancel_event,
        progress_callback=_on_progress,
    )
    context["progress_events"] = progress_events
    context["cancelled_outcome"] = cancelled_outcome


@then("the UI shows live fetched page progress and a Cancel button while in flight")
def then_progress_and_cancel_recorded(context: dict[str, Any]) -> None:
    progress_events: list[tuple[int, str]] = context["progress_events"]
    cancelled_outcome: CrawlOutcome = context["cancelled_outcome"]
    assert len(progress_events) >= 1
    assert progress_events[0] == (1, "https://example.com/p1")
    assert cancelled_outcome.cancelled is True
    assert len(cancelled_outcome.documents) == 1


@then(
    "failed crawls never display an OK banner and instead render a plain-English error with cause and next step"  # noqa: E501
)
def then_failed_crawls_structured_and_translated(context: dict[str, Any]) -> None:
    dns_outcome: CrawlOutcome = context["dns_outcome"]
    assert dns_outcome.documents == []
    assert dns_outcome.cancelled is False
    assert len(dns_outcome.failures) == 1
    assert isinstance(dns_outcome.failures[0], CrawlErrorRecord)
    assert dns_outcome.failures[0].reason == "dns"
    assert "[OK]" not in context["dns_report"].title
    assert context["dns_report"].user_guidance

    http_outcomes: dict[int, CrawlOutcome] = context["http_outcomes"]
    http_reports: dict[int, Any] = context["http_reports"]
    for code in (403, 404, 429, 500):
        outcome = http_outcomes[code]
        assert outcome.documents == []
        assert len(outcome.failures) == 1
        assert outcome.failures[0].reason == "http_status"
        assert outcome.failures[0].status_code == code
        assert "[OK]" not in http_reports[code].title
        assert http_reports[code].user_guidance

    robots_outcome: CrawlOutcome = context["robots_outcome"]
    assert robots_outcome.documents == []
    assert len(robots_outcome.failures) == 1
    assert robots_outcome.failures[0].reason == "robots_disallowed"
    assert "[OK]" not in context["robots_report"].title
    assert context["robots_report"].user_guidance


# ---------------------------------------------------------------------------
# Scenario 3: Nested unselected bookmarks & Depth-0 crawl
# ---------------------------------------------------------------------------


@given("a nested Netscape HTML or Chrome JSON bookmark export file")
def given_nested_bookmark_files(context: dict[str, Any], tmp_path: Path) -> None:
    html_content = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
    <DT><H3>Work</H3>
    <DL><p>
        <DT><A HREF="https://example.com/work-root">Work Root</A>
        <DT><H3>Engineering</H3>
        <DL><p>
            <DT><A HREF="https://example.com/eng-doc">Eng Doc</A>
            <DT><H3>AI</H3>
            <DL><p>
                <DT><A HREF="https://example.com/ai-paper">AI Paper</A>
            </DL><p>
        </DL><p>
    </DL><p>
    <DT><H3>Personal</H3>
    <DL><p>
        <DT><A HREF="https://example.com/personal">Personal</A>
    </DL><p>
</DL><p>
"""
    json_content = """{
  "roots": {
    "bookmark_bar": {
      "name": "Bookmarks Bar",
      "type": "folder",
      "children": [
        {
          "name": "Work",
          "type": "folder",
          "children": [
            {
              "name": "Engineering",
              "type": "folder",
              "children": [
                {"name": "AI Paper", "type": "url", "url": "https://example.com/ai-paper"}
              ]
            }
          ]
        },
        {"name": "Other", "type": "url", "url": "https://example.com/other"}
      ]
    }
  }
}"""
    html_file = tmp_path / "nested_bookmarks.html"
    html_file.write_text(html_content, encoding="utf-8")
    json_file = tmp_path / "nested_bookmarks.json"
    json_file.write_text(json_content, encoding="utf-8")
    context["html_file"] = html_file
    context["json_file"] = json_file


@when("the user imports bookmarks in the GUI and toggles a parent folder checkbox")
def when_import_nested_bookmarks_and_toggle_parent(context: dict[str, Any]) -> None:
    html_file: Path = context["html_file"]
    json_file: Path = context["json_file"]

    html_items = load_bookmark_checklist(html_file)
    json_items = load_bookmark_checklist(json_file)

    context["html_initial_selected"] = [i.selected for i in html_items]
    context["json_initial_selected"] = [i.selected for i in json_items]
    context["html_folders"] = [i.folder for i in html_items]
    context["json_folders"] = [i.folder for i in json_items]

    # Toggle parent folder "Work" -> recursively selects Work, Work/Engineering, Work/Engineering/AI
    toggle_folder(html_items, "Work")
    toggle_folder(json_items, "Bookmarks Bar/Work")

    context["html_items"] = html_items
    context["json_items"] = json_items
    context["cli_selected"] = _load_selected_bookmarks(html_file)


@then(
    "all bookmarks start unselected by default and recursive folder toggling updates child folders cleanly"  # noqa: E501
)
def then_bookmarks_unselected_and_recursive_toggle(context: dict[str, Any]) -> None:
    assert all(sel is False for sel in context["html_initial_selected"])
    assert all(sel is False for sel in context["json_initial_selected"])

    assert "Work/Engineering/AI" in context["html_folders"]
    assert "Bookmarks Bar/Work/Engineering" in context["json_folders"]

    html_items: list[BookmarkSelectionItem] = context["html_items"]
    selected_html = get_selected_bookmarks(html_items)
    assert {i.url for i in selected_html} == {
        "https://example.com/work-root",
        "https://example.com/eng-doc",
        "https://example.com/ai-paper",
    }
    personal = [i for i in html_items if i.folder == "Personal"]
    assert len(personal) == 1
    assert personal[0].selected is False

    json_items: list[BookmarkSelectionItem] = context["json_items"]
    selected_json = get_selected_bookmarks(json_items)
    assert [i.url for i in selected_json] == ["https://example.com/ai-paper"]

    # CLI parity: _load_selected_bookmarks passes default_selected=True
    cli_selected: list[BookmarkSelectionItem] = context["cli_selected"]
    assert len(cli_selected) == 4
    assert all(i.selected for i in cli_selected)


@then(
    "staging selected bookmarks crawls only those bookmarked URLs at Depth 0 unless link-following is enabled"  # noqa: E501
)
def then_staged_bookmarks_crawl_depth_zero(context: dict[str, Any]) -> None:
    html_items: list[BookmarkSelectionItem] = context["html_items"]
    urls = [i.url for i in get_selected_bookmarks(html_items)]

    pages = {
        "https://example.com/work-root": (
            '<html><body><a href="https://example.com/child-link">Child</a></body></html>'
        ),
        "https://example.com/eng-doc": "<html><body>Eng</body></html>",
        "https://example.com/ai-paper": "<html><body>AI</body></html>",
        "https://example.com/child-link": "<html><body>Should not crawl at depth 0</body></html>",
    }

    def _fetcher(url: str) -> SourceDocument | None:
        content = pages.get(url)
        if content is None:
            return None
        return SourceDocument(
            url=url,
            title=url,
            content=content,
            metadata=ContextMetadata(source_url=url, title=url),
        )

    policy = EthicalCrawlingPolicy(default_delay_seconds=0.0, respect_robotstxt=True)
    depth0_outcome = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=0,
        fetcher=_fetcher,
        policy=policy,
    ).crawl_with_report(urls)
    assert {doc.url for doc in depth0_outcome.documents} == set(urls)
    assert "https://example.com/child-link" not in {doc.url for doc in depth0_outcome.documents}

    depth1_outcome = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=1,
        fetcher=_fetcher,
        policy=policy,
    ).crawl_with_report(urls)
    assert "https://example.com/child-link" in {doc.url for doc in depth1_outcome.documents}
