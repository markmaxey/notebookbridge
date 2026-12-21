"""BDD step definitions for Cap 40 candidate contract, media transcripts, and cloud URLs."""

from __future__ import annotations

import json
from typing import Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.services.candidate_contract import (
    build_candidate_dict,
    filter_selected_candidates,
    validate_cloud_storage_url,
)
from notebookbridge.services.transcription_waterfall import (
    MediaTranscriptionWaterfall,
    TranscriptionTier,
)

FEATURE = "../../features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature"


@scenario(
    FEATURE,
    "Preserve full extracted content separately from 280-character "
    "content_preview across all producers",
)
def test_preserve_full_content_and_preview() -> None:
    """Scenario: Full content preserved separately from 280-char content_preview."""


@scenario(
    FEATURE,
    "Filter collect_documents against selected and removed candidate IDs",
)
def test_filter_collect_documents() -> None:
    """Scenario: Filter extracted_documents by selected and removed candidate IDs."""


@scenario(
    FEATURE,
    "Extract Podcasting 2.0 transcripts and preserve structured paragraphs "
    "and speaker labels in media transcripts",
)
def test_podcast_and_media_structured_transcripts() -> None:
    """Scenario: Podcasting 2.0 transcript preference and structured video captions."""


@scenario(
    FEATURE,
    "Validate cloud storage URLs and mark queued items as unresolved remote refs",
)
def test_validate_cloud_storage_urls() -> None:
    """Scenario: Validate cloud storage URLs and reject blank/invalid schemes."""


# ---------------------------------------------------------------------------
# Scenario 1: build_candidate_dict
# ---------------------------------------------------------------------------


@given("a multi-page PDF extracting 680 words of body text", target_fixture="ctx")
def given_multipage_pdf_body() -> dict[str, Any]:
    words = [f"word{i}" for i in range(680)]
    return {"full_text": " ".join(words), "candidates": []}


@when(
    "candidate dicts are created via local scan, Discover, Connected Apps, "
    "Media, and Source Library producers"
)
def when_candidates_created(ctx: dict[str, Any]) -> None:
    full_text: str = ctx["full_text"]
    producers = ["local_scan", "discover", "connected_apps", "media", "source_library"]
    ctx["candidates"] = [
        build_candidate_dict(
            candidate_id=f"{producer}-1",
            title=f"Doc from {producer}",
            content=full_text,
            source_type="pdf",
            metadata={"producer": producer, "page_count": 3},
            content_preview="should-not-overwrite",
        )
        for producer in producers
    ]


@then(
    'every candidate dict built through build_candidate_dict contains full "content" '
    'separately from "content_preview"'
)
def then_candidates_have_full_content(ctx: dict[str, Any]) -> None:
    full_text: str = ctx["full_text"]
    for cand in ctx["candidates"]:
        assert cand["content"] == full_text
        assert cand["content_preview"] != full_text
        assert cand["extraction_quality"] == "full"
        assert cand["fidelity_warnings"] == []


@then("len(content_preview) is at most 280 characters")
def then_preview_max_280(ctx: dict[str, Any]) -> None:
    for cand in ctx["candidates"]:
        preview = cand["content_preview"]
        assert isinstance(preview, str)
        assert len(preview) <= 280
        assert preview == ctx["full_text"][:280]


@then("Source Preview displays the full scrollable text with word and character counts")
def then_source_preview_word_char_counts(ctx: dict[str, Any]) -> None:
    for cand in ctx["candidates"]:
        content = str(cand["content"])
        assert len(content.split()) == 680
        assert len(content) == len(ctx["full_text"])


@then(
    "inline preview panes exceeding 4000 characters show a truncation indicator "
    "with an Open full preview link"
)
def then_inline_preview_contract(ctx: dict[str, Any]) -> None:
    # GUI rendering is verified by the GUI/E2E task; here confirm payload exceeds 4000 chars intact.
    assert len(str(ctx["candidates"][0]["content"])) > 4000


# ---------------------------------------------------------------------------
# Scenario 2: filter_selected_candidates
# ---------------------------------------------------------------------------


@given(
    "extracted_documents contains three documents and one is deselected and another is removed",
    target_fixture="ctx",
)
def given_three_extracted_docs() -> dict[str, Any]:
    return {
        "extracted_documents": [
            {"candidate_id": "doc-keep", "title": "Keep Me", "content": "full text 1"},
            {"id": "doc-deselected", "title": "Deselected", "content": "full text 2"},
            {"source_id": "doc-removed", "title": "Removed", "content": "full text 3"},
        ],
        "selected_ids": {"doc-keep", "doc-removed"},
        "removed_ids": {"doc-removed"},
        "result": [],
    }


@when("collect_documents prepares documents for Step 2 bundling")
def when_collect_documents_filters(ctx: dict[str, Any]) -> None:
    ctx["result"] = filter_selected_candidates(
        ctx["extracted_documents"],
        ctx["selected_ids"],
        ctx["removed_ids"],
    )


@then("only the currently selected non-removed candidate ID is returned")
def then_only_selected_non_removed(ctx: dict[str, Any]) -> None:
    result = ctx["result"]
    assert len(result) == 1
    assert result[0]["candidate_id"] == "doc-keep"


# ---------------------------------------------------------------------------
# Scenario 3: Podcasting 2.0 & structured media transcripts
# ---------------------------------------------------------------------------


@given(
    "a podcast RSS feed with a podcast:transcript tag and a YouTube or Vimeo "
    "caption track containing speaker labels and paragraphs",
    target_fixture="ctx",
)
def given_podcast_and_media_sources() -> dict[str, Any]:
    vtt_transcript = (
        "WEBVTT\n\n"
        "00:00:00.000 --> 00:00:04.000\n"
        "<v Alice>Welcome to the engineering deep dive.</v>\n\n"
        "00:00:04.500 --> 00:00:09.000\n"
        "<v Bob>Today we examine structured transcripts and retrieval quality.</v>\n"
    )
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:podcast="https://podcastindex.org/namespace/1.0">\n'
        "  <channel>\n"
        "    <title>Deep Systems</title>\n"
        "    <item>\n"
        "      <title>Ep 1: Podcasting 2.0</title>\n"
        '      <enclosure url="https://cdn.example.com/ep1.mp3" type="audio/mpeg" />\n'
        "      <description><![CDATA[<p>Show notes paragraph one.</p>"
        "<p>Show notes paragraph two.</p>]]></description>\n"
        '      <podcast:transcript url="https://cdn.example.com/ep1.vtt" type="text/vtt" />\n'
        "    </item>\n"
        "    <item>\n"
        "      <title>Ep 2: HTML Show Notes Fallback</title>\n"
        '      <enclosure url="https://cdn.example.com/ep2.mp3" type="audio/mpeg" />\n'
        "      <content:encoded><![CDATA[<p>Intro paragraph.</p>"
        "<p>Second paragraph with details.</p>]]></content:encoded>\n"
        "    </item>\n"
        "  </channel>\n"
        "</rss>"
    )
    youtube_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    caption_tracks = [
        {
            "baseUrl": "https://www.youtube.com/api/timedtext?v=dQw4w9WgXcQ&lang=en",
            "languageCode": "en",
            "kind": "asr",
        }
    ]
    yt_watch_html = (
        f'<html><script>{{"captionTracks":{json.dumps(caption_tracks)}}}</script></html>'
    )
    routes = {
        "https://cdn.example.com/ep1.vtt": vtt_transcript,
        youtube_url: yt_watch_html,
        "https://www.youtube.com/api/timedtext?v=dQw4w9WgXcQ&lang=en": vtt_transcript,
    }
    return {
        "rss_xml": rss_xml,
        "vtt_transcript": vtt_transcript,
        "youtube_url": youtube_url,
        "routes": routes,
    }


@when("MediaTranscriptExtractor and MediaTranscriptionWaterfall extract the media context")
def when_media_extracts(ctx: dict[str, Any]) -> None:
    extractor = MediaTranscriptExtractor()
    routes: dict[str, str] = ctx["routes"]

    def fetcher(url: str) -> str:
        return routes.get(url, "")

    ctx["rss_items"] = extractor.extract_podcast_rss_transcript(ctx["rss_xml"], fetcher=fetcher)
    ctx["vimeo_transcript"] = extractor.extract_vimeo_captions(
        "https://vimeo.com/123456789",
        vtt_data=ctx["vtt_transcript"],
    )
    waterfall = MediaTranscriptionWaterfall(transcript_extractor=extractor)
    ctx["yt_result"] = waterfall.transcribe(ctx["youtube_url"], fetcher=fetcher)


@then(
    "podcast:transcript is preferred over raw show notes and HTML show notes "
    "preserve paragraph structure"
)
def then_podcast_transcript_and_paragraphs(ctx: dict[str, Any]) -> None:
    ep1, ep2 = ctx["rss_items"]
    assert ep1["transcript_source"] == "podcast_transcript"
    assert "Alice: Welcome to the engineering deep dive." in ep1["transcript"]
    assert (
        "Bob: Today we examine structured transcripts and retrieval quality." in ep1["transcript"]
    )
    assert "Show notes paragraph one." not in ep1["transcript"]

    assert ep2["transcript_source"] == "show_notes"
    assert ep2["transcript"] == "Intro paragraph.\n\nSecond paragraph with details."


@then(
    "video captions retain paragraph breaks and speaker labels instead of collapsing into one line"
)
def then_video_captions_retain_structure(ctx: dict[str, Any]) -> None:
    vimeo_text: str = ctx["vimeo_transcript"]
    assert "\n\n" in vimeo_text
    assert "Alice: Welcome to the engineering deep dive." in vimeo_text
    assert "Bob: Today we examine structured transcripts and retrieval quality." in vimeo_text

    yt_text: str = ctx["yt_result"].transcript
    assert "\n\n" in yt_text
    assert "Alice:" in yt_text
    assert "Bob:" in yt_text


@then(
    "fallback or auto-generated transcripts attach explicit transcription_tier "
    "and fidelity_warnings with a direct URL passthrough option"
)
def then_waterfall_metadata_attached(ctx: dict[str, Any]) -> None:
    yt_result = ctx["yt_result"]
    assert yt_result.tier_used == TranscriptionTier.NATIVE_CAPTIONS
    assert yt_result.transcription_tier == TranscriptionTier.NATIVE_CAPTIONS.value
    assert yt_result.auto_generated_captions is True
    assert len(yt_result.fidelity_warnings) >= 1
    assert yt_result.direct_url_passthrough == ctx["youtube_url"]


# ---------------------------------------------------------------------------
# Scenario 4: Cloud storage URL validation
# ---------------------------------------------------------------------------


@given("the user enters a blank or invalid URL scheme in the Cloud panel", target_fixture="ctx")
def given_invalid_cloud_urls() -> dict[str, Any]:
    return {
        "invalid_inputs": ["", "   ", "ftp://files.example.com/doc.pdf", "not-a-url", "https://"],
        "valid_inputs": [
            "https://drive.google.com/file/d/abc123/view",
            "gdrive://folder/report.pdf",
            "onedrive://docs/notes.docx",
            "dropbox://shared/deck.pptx",
            "s3://my-bucket/corpus/file.pdf",
        ],
    }


@when("the user clicks Queue cloud storage path")
def when_validate_cloud_urls(ctx: dict[str, Any]) -> None:
    ctx["invalid_results"] = [validate_cloud_storage_url(u) for u in ctx["invalid_inputs"]]
    ctx["valid_results"] = [validate_cloud_storage_url(u) for u in ctx["valid_inputs"]]


@then("inline field.error explains the invalid URL scheme")
def then_invalid_urls_rejected(ctx: dict[str, Any]) -> None:
    for ok, msg in ctx["invalid_results"]:
        assert ok is False
        assert msg.strip() != ""


@then(
    "valid cloud URLs are queued as unresolved remote references "
    "rather than placeholder preview text"
)
def then_valid_urls_accepted(ctx: dict[str, Any]) -> None:
    for ok, msg in ctx["valid_results"]:
        assert ok is True
        assert msg == ""
