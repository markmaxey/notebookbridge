"""BDD step definitions for Iteration 3 adapters, extractors, and utils bug fixes."""

from __future__ import annotations

import imaplib
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.gmail_scraper import (
    GmailAttachmentScraper,
    GmailAuthenticationError,
)
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.parsers import HTMLParserStrategy, TextParser
from notebookbridge.presets.library import PresetLibrary

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/sources_discovery/iter3_adapters_extractors_utils.feature"


@scenario(
    FEATURE,
    "DynamicWebScraper close releases browser and playwright when page close fails",
)
def test_dynamic_scraper_close_releases_all() -> None:
    pass


@scenario(
    FEATURE,
    "PlaywrightNotebookLMGateway rejects path traversal artifact IDs",
)
def test_playwright_gateway_rejects_traversal_artifact_id() -> None:
    pass


@scenario(
    FEATURE,
    "GmailAttachmentScraper disconnects newly created client on login failure",
)
def test_gmail_scraper_disconnects_on_login_failure() -> None:
    pass


@scenario(
    FEATURE,
    "GmailAttachmentScraper decodes non-UTF8 text attachments using declared charset",
)
def test_gmail_scraper_decodes_latin1_attachment() -> None:
    pass


@scenario(
    FEATURE,
    "MediaTranscriptExtractor rejects non-HTTP URL schemes in caption fetch",
)
def test_media_extractor_rejects_file_scheme() -> None:
    pass


@scenario(
    FEATURE,
    "TextParser and HTMLParserStrategy preserve ContextMetadata fields when updating title",
)
def test_parsers_preserve_metadata_fields() -> None:
    pass


@scenario(
    FEATURE,
    "PresetLibrary rejects non-object JSON when importing a preset",
)
def test_preset_library_rejects_non_object_json() -> None:
    pass


@given(
    "a DynamicWebScraper whose page close raises a runtime error",
    target_fixture="ctx",
)
def given_scraper_failing_page_close() -> dict[str, Any]:
    page = MagicMock()
    page.close.side_effect = RuntimeError("target already closed")
    browser = MagicMock()
    playwright = MagicMock()
    scraper = DynamicWebScraper()
    scraper._page = page  # noqa: SLF001
    scraper._browser = browser  # noqa: SLF001
    scraper._playwright = playwright  # noqa: SLF001
    return {"scraper": scraper, "browser": browser, "playwright": playwright}


@when("I close the DynamicWebScraper")
def when_close_scraper(ctx: dict[str, Any]) -> None:
    ctx["scraper"].close()


@then("the browser and playwright resources are still released and cleared")
def then_scraper_resources_cleared(ctx: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = ctx["scraper"]
    ctx["browser"].close.assert_called_once()
    ctx["playwright"].stop.assert_called_once()
    assert scraper._page is None  # noqa: SLF001
    assert scraper._browser is None  # noqa: SLF001
    assert scraper._playwright is None  # noqa: SLF001


@given(
    "a PlaywrightNotebookLMGateway with a traversal artifact ID",
    target_fixture="ctx",
)
def given_gateway_traversal_artifact(tmp_path: Path) -> dict[str, Any]:
    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "profile",
        page_factory=MagicMock,
    )
    handle = AudioOverviewArtifactHandle(
        artifact_id="../escape",
        notebook_id="nb_1",
        host_profile=PodcastHostProfile(focus_prompt="summary"),
        state=AudioGenerationState.COMPLETED,
    )
    return {"gateway": gateway, "handle": handle, "target_dir": tmp_path / "out"}


@when("I attempt to download audio and transcript for the artifact")
def when_download_traversal_artifact(ctx: dict[str, Any]) -> None:
    try:
        ctx["gateway"].download_audio_and_transcript(ctx["handle"], ctx["target_dir"])
        ctx["error"] = None
    except ValidationError as exc:
        ctx["error"] = exc


@then("a ValidationError is raised mentioning invalid artifact_id")
def then_validation_error_invalid_artifact_id(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError)
    assert "artifact_id" in str(ctx["error"])


@given(
    "a GmailAttachmentScraper whose IMAP server rejects login",
    target_fixture="ctx",
)
def given_gmail_failing_login() -> dict[str, Any]:
    fake_client = MagicMock()
    fake_client.login.side_effect = imaplib.IMAP4.error("bad credentials")
    scraper = GmailAttachmentScraper(
        username="user@example.com",
        password="synthetic-test-value",  # noqa: S106  # pragma: allowlist secret
    )
    return {"scraper": scraper, "fake_client": fake_client}


@when("I attempt to connect to the IMAP server")
def when_gmail_connect(ctx: dict[str, Any]) -> None:
    with patch(
        "notebookbridge.adapters.gmail_scraper.imaplib.IMAP4_SSL",
        return_value=ctx["fake_client"],
    ):
        try:
            ctx["scraper"].connect()
            ctx["error"] = None
        except GmailAuthenticationError as exc:
            ctx["error"] = exc


@then("GmailAuthenticationError is raised and the client is disconnected")
def then_gmail_disconnected(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], GmailAuthenticationError)
    ctx["fake_client"].close.assert_called_once()
    ctx["fake_client"].logout.assert_called_once()
    assert ctx["scraper"]._client is None  # noqa: SLF001


@given(
    "a raw MIME email containing a latin-1 text attachment",
    target_fixture="ctx",
)
def given_latin1_mime_email() -> dict[str, Any]:
    msg = EmailMessage()
    msg["From"] = "sender@example.com"
    msg["Subject"] = "Charset Test"
    msg.set_content("Hello body")
    msg.add_attachment(
        "caf\xe9 notes".encode("latin-1"),
        maintype="text",
        subtype="plain",
        filename="notes.txt",
    )
    part = next(p for p in msg.walk() if p.get_filename() == "notes.txt")
    part.set_param("charset", "iso-8859-1")
    return {"raw_bytes": msg.as_bytes()}


@when("I parse the raw MIME email")
def when_parse_mime_email(ctx: dict[str, Any]) -> None:
    scraper = GmailAttachmentScraper(
        username="user@example.com",
        password="synthetic-test-value",  # noqa: S106  # pragma: allowlist secret
    )
    ctx["docs"] = scraper.parse_raw_email(ctx["raw_bytes"], message_id="m1")


@then("the decoded text attachment preserves the accented character")
def then_attachment_has_accent(ctx: dict[str, Any]) -> None:
    attachments = [d for d in ctx["docs"] if d.metadata and d.metadata.is_attachment]
    assert len(attachments) == 1
    assert "caf\xe9 notes" in attachments[0].content


@when(
    "I call MediaTranscriptExtractor fetch with a file scheme URL",
    target_fixture="ctx",
)
def when_fetch_file_scheme() -> dict[str, Any]:
    try:
        MediaTranscriptExtractor._fetch_url_text("file:///etc/passwd", None)  # noqa: SLF001
    except ValueError as exc:
        return {"error": exc}
    else:
        return {"error": None}


@then("a ValueError is raised rejecting the URL scheme")
def then_value_error_url_scheme(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValueError)
    assert "scheme" in str(ctx["error"]).lower()


@given(
    "a ContextMetadata instance with provenance fields and an empty title",
    target_fixture="ctx",
)
def given_rich_metadata() -> dict[str, Any]:
    meta = ContextMetadata(
        source_url="https://example.com/article",
        title="",
        author="Alice",
        filename="article.md",
        origin_provider="web",
        origin_uri="https://example.com/article",
        tags=("tag1", "tag2"),
    )
    return {"metadata": meta}


@when("I parse markdown and HTML content with that metadata")
def when_parse_md_and_html(ctx: dict[str, Any]) -> None:
    ctx["text_doc"] = TextParser().parse(
        "# Extracted MD Title\n\nBody text.", metadata=ctx["metadata"]
    )
    ctx["html_doc"] = HTMLParserStrategy().parse(
        "<html><head><title>Extracted HTML Title</title></head><body><p>Hi</p></body></html>",
        metadata=ctx["metadata"],
    )


@then("both parsed documents keep all provenance fields alongside their extracted titles")
def then_provenance_preserved(ctx: dict[str, Any]) -> None:
    text_doc = ctx["text_doc"]
    html_doc = ctx["html_doc"]
    assert text_doc.title == "Extracted MD Title"
    assert html_doc.title == "Extracted HTML Title"
    for doc in (text_doc, html_doc):
        assert doc.metadata is not None
        assert doc.metadata.author == "Alice"
        assert doc.metadata.filename == "article.md"
        assert doc.metadata.origin_provider == "web"
        assert doc.metadata.origin_uri == "https://example.com/article"
        assert doc.metadata.tags == ("tag1", "tag2")


@given(
    "a preset JSON file containing a JSON array",
    target_fixture="ctx",
)
def given_array_preset_file(tmp_path: Path) -> dict[str, Any]:
    bad_file = tmp_path / "bad_preset.json"
    bad_file.write_text('["not", "an", "object"]', encoding="utf-8")
    return {"path": bad_file, "library": PresetLibrary()}


@when("I import the preset JSON file")
def when_import_array_preset(ctx: dict[str, Any]) -> None:
    try:
        ctx["library"].import_preset_json(ctx["path"])
        ctx["error"] = None
    except ValueError as exc:
        ctx["error"] = exc


@then("a ValueError is raised indicating a JSON object is required")
def then_value_error_json_object(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValueError)
    assert "JSON object" in str(ctx["error"])
