"""BDD step definitions for Iteration 10 adapter edge cases."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper
from notebookbridge.adapters.ocr_engine import ImagePreprocessingOptions, OCREngineAdapter
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument

if TYPE_CHECKING:
    from pathlib import Path

scenarios("../../features/processing_targets/iter10_adapters_edge_cases.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


class _AllowAllPolicy:
    def __init__(self, delay: float = 0.0) -> None:
        self._delay = delay

    def can_fetch(self, url: str) -> bool:
        del url
        return True

    def get_crawl_delay(self, url: str) -> float:
        del url
        return self._delay


class _FakePage:
    def goto(self, url: str) -> None:
        del url

    def content(self) -> str:
        return "<html><head><title>OK</title></head><body><p>Hello</p></body></html>"

    def title(self) -> str:
        return "OK"

    def close(self) -> None:
        pass


class _FakeClock:
    def __init__(self) -> None:
        self.now = 10.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    def wait(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


# --- OCR engine steps ---


@given("palette and 1-bit PNG image bytes")
def given_palette_and_1bit_images(context: dict[str, Any]) -> None:
    buf_p = io.BytesIO()
    img_p = Image.new("P", (8, 8))
    img_p.save(buf_p, format="PNG")
    buf_1 = io.BytesIO()
    img_1 = Image.new("1", (8, 8))
    img_1.save(buf_1, format="PNG")
    context["raw_images"] = [buf_p.getvalue(), buf_1.getvalue()]


@when("OCR preprocessing runs with grayscale disabled and contrast enabled")
def when_ocr_preprocess_color_contrast(context: dict[str, Any]) -> None:
    adapter = OCREngineAdapter()
    opts = ImagePreprocessingOptions(grayscale=False, binarize=False, contrast_factor=1.5)
    context["preprocessed"] = [adapter.preprocess_image(b, opts) for b in context["raw_images"]]


@then("both preprocessed outputs are valid PNG bytes")
def then_valid_png_outputs(context: dict[str, Any]) -> None:
    outputs: list[bytes] = context["preprocessed"]
    assert len(outputs) == 2
    for data in outputs:
        with Image.open(io.BytesIO(data)) as img:
            assert img.format == "PNG"


@given("a temporary PNG file on disk")
def given_temp_png_file(tmp_path: Path, context: dict[str, Any]) -> None:
    img_path = tmp_path / "scan page.png"
    buf = io.BytesIO()
    Image.new("L", (4, 4), color=255).save(buf, format="PNG")
    img_path.write_bytes(buf.getvalue())
    context["img_path"] = img_path


@when("extract_to_source_document runs without metadata for the file path")
def when_extract_to_doc_path(context: dict[str, Any]) -> None:
    adapter = OCREngineAdapter()
    with patch.object(adapter, "extract_text", return_value="Hello OCR"):
        context["ocr_doc"] = adapter.extract_to_source_document(context["img_path"])


@then("the resulting source_url matches the resolved file as_uri value")
def then_source_url_matches_uri(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["ocr_doc"]
    expected = context["img_path"].resolve().as_uri()
    assert doc.metadata.source_url == expected


# --- Gmail scraper steps ---


@given("a raw email with a whitespace-only Message-ID header")
def given_raw_email_blank_msgid(context: dict[str, Any]) -> None:
    context["raw_email"] = (
        "From: alice@example.com\r\n"
        "Subject: Blank ID\r\n"
        "Message-ID:    \r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Body text\r\n"
    )


@when("the raw email is parsed by GmailAttachmentScraper")
def when_parse_blank_msgid_email(context: dict[str, Any]) -> None:
    scraper = GmailAttachmentScraper(
        username="u",
        password="p",  # noqa: S106  # pragma: allowlist secret
    )
    context["gmail_docs"] = scraper.parse_raw_email(context["raw_email"])


@then("the body document id uses the fallback msg identifier")
def then_gmail_doc_id_fallback(context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = context["gmail_docs"]
    assert len(docs) == 1
    assert docs[0].id == "gmail_msg_body"


# --- DynamicWebScraper steps ---


@given("a DynamicWebScraper with a fake page factory")
def given_scraper_fake_page(context: dict[str, Any]) -> None:
    context["scraper"] = DynamicWebScraper(
        policy=_AllowAllPolicy(),  # type: ignore[arg-type]
        page_factory=_FakePage,
    )


@when("scrape_url is called with a malformed IPv6 URL")
def when_scrape_malformed_ipv6(context: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc_info:
        context["scraper"].scrape_url("http://[::1/")
    context["error"] = exc_info.value


@then("a ValidationError is raised")
def then_validation_error_raised(context: dict[str, Any]) -> None:
    assert isinstance(context["error"], ValidationError)


@given("a DynamicWebScraper with a 5 second crawl delay and fake clock")
def given_scraper_with_delay(context: dict[str, Any]) -> None:
    clock = _FakeClock()
    context["clock"] = clock
    context["scraper"] = DynamicWebScraper(
        policy=_AllowAllPolicy(delay=5.0),  # type: ignore[arg-type]
        page_factory=_FakePage,
        clock=clock,
        waiter=clock.wait,
    )


@when("scraping example.com followed by explicit port 443 and trailing dot forms")
def when_scrape_equivalent_hosts(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    scraper.scrape_url("https://example.com/a")
    scraper.scrape_url("https://example.com:443/b")
    scraper.scrape_url("https://example.com./c")


@then("the waiter is invoked for both subsequent requests on the same host")
def then_waiter_invoked_twice(context: dict[str, Any]) -> None:
    clock: _FakeClock = context["clock"]
    assert len(clock.waits) == 2
    assert all(w == 5.0 for w in clock.waits)


@given("a DynamicWebScraper whose Playwright launch raises RuntimeError")
def given_scraper_launch_fails(context: dict[str, Any]) -> None:
    fake_pw = MagicMock()
    fake_pw.chromium.launch.side_effect = RuntimeError("launch boom")
    context["fake_pw"] = fake_pw
    context["scraper"] = DynamicWebScraper(policy=_AllowAllPolicy())  # type: ignore[arg-type]


@when("scrape_url is called")
def when_scrape_triggers_launch_failure(context: dict[str, Any]) -> None:
    fake_starter = MagicMock()
    fake_starter.start.return_value = context["fake_pw"]
    with (
        patch("notebookbridge.adapters.dynamic_scraper.sync_playwright", return_value=fake_starter),
        pytest.raises(ValidationError),
    ):
        context["scraper"].scrape_url("https://example.com/page")


@then("Playwright stop is invoked to prevent resource leaks")
def then_playwright_stopped(context: dict[str, Any]) -> None:
    context["fake_pw"].stop.assert_called_once()


# --- WebClipper steps ---


@given("a WebClipperEndpoint without authentication")
def given_clipper_no_auth(context: dict[str, Any]) -> None:
    context["clipper"] = WebClipperEndpoint()


@when("clip requests are sent with malformed IPv6 or empty-host URLs")
def when_clip_malformed_urls(context: dict[str, Any]) -> None:
    clipper: WebClipperEndpoint = context["clipper"]
    errors: list[Exception] = []
    for bad_url in ("http://[::1/", "http://:80/path"):
        try:
            clipper.handle_clip_request({"url": bad_url, "content": "hi"})
        except ValueError as exc:
            errors.append(exc)
    context["clip_errors"] = errors


@then("each request raises ValueError")
def then_each_raises_value_error(context: dict[str, Any]) -> None:
    assert len(context["clip_errors"]) == 2
    assert all(isinstance(err, ValueError) for err in context["clip_errors"])


@given("a WebClipperEndpoint configured with an auth token")
def given_clipper_with_auth(context: dict[str, Any]) -> None:
    context["clipper"] = WebClipperEndpoint(
        auth_token="expected-token-123"  # noqa: S106  # pragma: allowlist secret
    )


@when("a clip request supplies a non-ASCII auth token")
def when_clip_non_ascii_token(context: dict[str, Any]) -> None:
    with pytest.raises(PermissionError) as exc_info:
        context["clipper"].handle_clip_request(
            {"url": "https://example.com", "content": "hi", "auth_token": "caf\xe9"}
        )
    context["clip_perm_error"] = exc_info.value


@then("a PermissionError is raised instead of TypeError")
def then_permission_error_raised(context: dict[str, Any]) -> None:
    assert isinstance(context["clip_perm_error"], PermissionError)


# --- Target provider steps ---


class _FakeNLMGateway:
    def select_notebook(self, title: str) -> str:
        return title

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        del notebook_id
        return document.id

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        del notebook_id
        return [{"id": "s1", "title": "Remote Doc", "kind": "pdf", "extractable": "true"}]

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, Any]:
        del notebook_id, remote_source_id
        return {"content": "Should be skipped", "extractable": False}


@given("a NotebookLMTargetProvider whose fetch_source_content returns extractable False")
def given_nlm_provider_unextractable_fetch(context: dict[str, Any]) -> None:
    context["nlm_provider"] = NotebookLMTargetProvider(_FakeNLMGateway())  # type: ignore[arg-type]


@when("pull_sources runs for the notebook")
def when_nlm_pull_sources(context: dict[str, Any]) -> None:
    context["pulled_docs"] = context["nlm_provider"].pull_sources("nb1")


@then("the source is skipped with an unextractable warning")
def then_source_skipped_with_warning(context: dict[str, Any]) -> None:
    assert context["pulled_docs"] == []
    warnings: list[str] = context["nlm_provider"].last_pull_warnings
    assert len(warnings) == 1
    assert "unextractable" in warnings[0]


@given("an AnythingLLMProvider returning null documents and null slug fields")
def given_anythingllm_null_payload(context: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={"workspaces": [{"slug": None, "id": "ws-1", "name": None, "documents": None}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://localhost:3001")
    context["anything_provider"] = AnythingLLMProvider(client=client)


@when("list_notebooks is called")
def when_anythingllm_list_notebooks(context: dict[str, Any]) -> None:
    context["listed_notebooks"] = context["anything_provider"].list_notebooks()


@then("no TypeError occurs and None strings are not emitted")
def then_no_typeerror_no_none_str(context: dict[str, Any]) -> None:
    items: list[dict[str, str]] = context["listed_notebooks"]
    assert items == [{"id": "ws-1", "title": "", "source_count": "0"}]


@given("AnythingLLM and LocalRAG providers returning integer IDs and zero document counts")
def given_int_id_providers(context: dict[str, Any]) -> None:
    def anything_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/workspace/new":
            return httpx.Response(200, json={"workspace": {"id": 42}})
        if request.url.path.endswith("/upload"):
            return httpx.Response(200, json={"document": {"id": 99}})
        return httpx.Response(200, json={"workspaces": []})

    def rag_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/rag/collections" and request.method == "POST":
            return httpx.Response(200, json={"collection_id": 7})
        if request.url.path.endswith("/ingest"):
            return httpx.Response(200, json={"document_id": 123})
        return httpx.Response(
            200,
            json={
                "collections": [
                    {"id": 7, "title": None, "name": "Zero", "document_count": 0},
                ]
            },
        )

    context["anything_provider"] = AnythingLLMProvider(
        client=httpx.Client(
            transport=httpx.MockTransport(anything_handler), base_url="http://localhost:3001"
        )
    )
    context["rag_provider"] = LocalRAGProvider(
        client=httpx.Client(
            transport=httpx.MockTransport(rag_handler), base_url="http://localhost:8000"
        )
    )
    context["sample_doc"] = SourceDocument(
        id="d1",
        title="Doc",
        content="Body",
        metadata=ContextMetadata(source_url="https://example.com", title="Doc"),
    )


@when("workspaces collections and documents are created uploaded and listed")
def when_providers_roundtrip(context: dict[str, Any]) -> None:
    any_p: AnythingLLMProvider = context["anything_provider"]
    rag_p: LocalRAGProvider = context["rag_provider"]
    doc: SourceDocument = context["sample_doc"]
    context["any_ws_id"] = any_p.ensure_notebook_exists("Team Docs")
    context["any_doc_id"] = any_p.upload_document(context["any_ws_id"], doc)
    context["rag_col_id"] = rag_p.ensure_notebook_exists("Vector Docs")
    context["rag_doc_id"] = rag_p.upload_document(context["rag_col_id"], doc)
    context["rag_list"] = rag_p.list_notebooks()


@then("returned identifiers are strings and zero counts are preserved")
def then_ids_are_strings_and_zero_preserved(context: dict[str, Any]) -> None:
    assert context["any_ws_id"] == "42"
    assert context["any_doc_id"] == "99"
    assert context["rag_col_id"] == "7"
    assert context["rag_doc_id"] == "123"
    assert context["rag_list"] == [{"id": "7", "title": "Zero", "source_count": "0"}]
