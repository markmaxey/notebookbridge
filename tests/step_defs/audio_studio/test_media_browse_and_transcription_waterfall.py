"""BDD step definitions for zero-key media discovery and playlist expansion (Story 39.3a)."""

import json
from pathlib import Path
from typing import Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import BrowserRuntimeMissingError, NetworkError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.gui.config import AppConfig
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.services.audio_downloader import FasterWhisperSTTEngine, MediaExtractionError
from notebookbridge.services.media_discovery import MediaDiscoveryItem, MediaDiscoveryService
from notebookbridge.services.transcription_waterfall import (
    MediaTranscriptionWaterfall,
    TranscriptionTier,
    TranscriptionWaterfallResult,
)


@scenario(
    "../../features/audio_studio/media_browse_and_transcription_waterfall.feature",
    "Search public YouTube, Vimeo, and Podcast feeds without API keys "
    "and expand playlists per video",
)
def test_zero_key_media_search_and_playlist_expansion() -> None:
    """Scenario 1: Zero-key public media search, playlist expansion, and captionTracks parsing."""


@scenario(
    "../../features/audio_studio/media_browse_and_transcription_waterfall.feature",
    "Unify media description and transcript via Google-preferred waterfall "
    "with explicit JIT fallback notice",
)
def test_google_preferred_transcription_waterfall_and_jit_fallback() -> None:
    """Scenario 2: 4-tier transcription waterfall, Description+Transcript, and JIT fallback."""


def _make_mock_fetcher() -> Any:
    yt_initial_data = {
        "contents": {
            "twoColumnSearchResultsRenderer": {
                "primaryContents": {
                    "sectionListRenderer": {
                        "contents": [
                            {
                                "itemSectionRenderer": {
                                    "contents": [
                                        {
                                            "videoRenderer": {
                                                "videoId": "dQw4w9WgXcQ",
                                                "title": {"runs": [{"text": "Intro to RAG"}]},
                                                "lengthText": {"simpleText": "12:34"},
                                                "publishedTimeText": {"simpleText": "2 weeks ago"},
                                                "detailedMetadataSnippets": [
                                                    {
                                                        "snippetText": {
                                                            "runs": [{"text": "Learn RAG basics."}]
                                                        }
                                                    }
                                                ],
                                                "thumbnail": {
                                                    "thumbnails": [
                                                        {
                                                            "url": (
                                                                "https://i.ytimg.com/vi/"
                                                                "dQw4w9WgXcQ/hqdefault.jpg"
                                                            )
                                                        }
                                                    ]
                                                },
                                            }
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                }
            }
        }
    }
    yt_search_html = (
        "<html><script>var ytInitialData = " + json.dumps(yt_initial_data) + ";</script></html>"
    )

    yt_playlist_data = {
        "contents": {
            "twoColumnBrowseResultsRenderer": {
                "tabs": [
                    {
                        "tabRenderer": {
                            "content": {
                                "sectionListRenderer": {
                                    "contents": [
                                        {
                                            "itemSectionRenderer": {
                                                "contents": [
                                                    {
                                                        "playlistVideoListRenderer": {
                                                            "contents": [
                                                                {
                                                                    "playlistVideoRenderer": {
                                                                        "videoId": "vidA1234567",
                                                                        "title": {
                                                                            "runs": [
                                                                                {
                                                                                    "text": (
                                                                                        "Playlist"
                                                                                        " Ep 1"
                                                                                    )
                                                                                }
                                                                            ]
                                                                        },
                                                                        "lengthText": {
                                                                            "simpleText": "05:10"
                                                                        },
                                                                    }
                                                                },
                                                                {
                                                                    "playlistVideoRenderer": {
                                                                        "videoId": "vidB1234567",
                                                                        "title": {
                                                                            "runs": [
                                                                                {
                                                                                    "text": (
                                                                                        "Playlist"
                                                                                        " Ep 2"
                                                                                    )
                                                                                }
                                                                            ]
                                                                        },
                                                                        "lengthText": {
                                                                            "simpleText": "08:20"
                                                                        },
                                                                    }
                                                                },
                                                            ]
                                                        }
                                                    }
                                                ]
                                            }
                                        }
                                    ]
                                }
                            }
                        }
                    }
                ]
            }
        }
    }
    yt_playlist_html = (
        "<html><script>var ytInitialData = " + json.dumps(yt_playlist_data) + ";</script></html>"
    )

    vimeo_search_html = (
        '<html><script type="application/ld+json">'
        + json.dumps(
            {
                "@type": "ItemList",
                "itemListElement": [
                    {
                        "name": "Vimeo RAG Talk",
                        "url": "https://vimeo.com/987654321",
                        "duration": "PT10M15S",
                        "uploadDate": "2026-01-15",
                        "description": "Deep dive on Vimeo.",
                        "thumbnailUrl": "https://i.vimeocdn.com/video/987654321.jpg",
                    }
                ],
            }
        )
        + "</script></html>"
    )

    itunes_json = json.dumps(
        {
            "resultCount": 1,
            "results": [
                {
                    "collectionId": 555123,
                    "collectionName": "RAG Engineering Podcast",
                    "feedUrl": "https://feeds.example.com/rag.xml",
                    "artworkUrl600": "https://example.com/art.jpg",
                    "releaseDate": "2026-02-01T00:00:00Z",
                    "primaryGenreName": "Technology",
                }
            ],
        }
    )

    podcast_rss = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">'
        "<channel><title>RAG Engineering Podcast</title>"
        "<item>"
        "<title>Episode 1: Embeddings</title>"
        "<link>https://feeds.example.com/ep1</link>"
        "<pubDate>Mon, 02 Feb 2026 10:00:00 GMT</pubDate>"
        "<itunes:duration>25:00</itunes:duration>"
        "<description>All about embeddings.</description>"
        '<enclosure url="https://cdn.example.com/ep1.mp3" type="audio/mpeg"/>'
        "</item>"
        "<item>"
        "<title>Episode 2: Chunking</title>"
        "<link>https://feeds.example.com/ep2</link>"
        "<pubDate>Mon, 09 Feb 2026 10:00:00 GMT</pubDate>"
        "<itunes:duration>30:00</itunes:duration>"
        "<description>All about chunking.</description>"
        '<enclosure url="https://cdn.example.com/ep2.mp3" type="audio/mpeg"/>'
        "</item>"
        "</channel></rss>"
    )

    caption_tracks_json = json.dumps(
        [
            {
                "baseUrl": "https://www.youtube.com/api/timedtext?v=dQw4w9WgXcQ&lang=en",
                "languageCode": "en",
            }
        ]
    )
    yt_watch_html = f'<html><script>{{"captionTracks":{caption_tracks_json}}}</script></html>'
    yt_timedtext_xml = (
        '<?xml version="1.0" encoding="utf-8" ?>'
        "<transcript>"
        '<text start="0.0" dur="2.0">Hello &amp; welcome</text>'
        '<text start="2.0" dur="3.0">to zero-key captions.</text>'
        "</transcript>"
    )

    routes = [
        ("youtube.com/results", yt_search_html),
        ("youtube.com/playlist", yt_playlist_html),
        ("vimeo.com/search", vimeo_search_html),
        ("itunes.apple.com/search", itunes_json),
        ("feeds.example.com/rag.xml", podcast_rss),
        ("youtube.com/watch", yt_watch_html),
        ("youtube.com/api/timedtext", yt_timedtext_xml),
    ]

    def _fetcher(url: str) -> str:
        for pattern, body in routes:
            if pattern in url:
                return body
        return ""

    return _fetcher


@given(
    "a user on the YouTube & Podcasts panel without any paid API keys configured",
    target_fixture="media_ctx",
)
def given_zero_key_media_panel() -> dict[str, Any]:
    return {
        "service": MediaDiscoveryService(),
        "extractor": MediaTranscriptExtractor(),
        "fetcher": _make_mock_fetcher(),
        "search_results": [],
        "playlist_items": [],
        "rss_items": [],
        "yt_transcript": "",
    }


@when("the user searches by keyword or pastes a multi-video playlist or podcast RSS feed URL")
def when_search_and_expand(media_ctx: dict[str, Any]) -> None:
    service: MediaDiscoveryService = media_ctx["service"]
    extractor: MediaTranscriptExtractor = media_ctx["extractor"]
    fetcher = media_ctx["fetcher"]

    media_ctx["search_results"] = service.search_public_media(
        "rag engineering",
        platform="all",
        max_results=10,
        fetcher=fetcher,
    )
    media_ctx["playlist_items"] = service.expand_playlist_or_feed(
        "https://www.youtube.com/playlist?list=PLtest123",
        fetcher=fetcher,
    )
    media_ctx["rss_items"] = service.expand_playlist_or_feed(
        "https://feeds.example.com/rag.xml",
        fetcher=fetcher,
    )
    media_ctx["yt_transcript"] = extractor.extract_youtube_transcript(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        fetcher=fetcher,
    )


@then("matching public results render in a selectable checklist without requiring API keys")
def then_verify_public_search_results(media_ctx: dict[str, Any]) -> None:
    results: list[MediaDiscoveryItem] = media_ctx["search_results"]
    assert len(results) == 3
    source_types = {item.source_type for item in results}
    assert source_types == {"youtube", "vimeo", "podcast"}
    yt_item = next(item for item in results if item.source_type == "youtube")
    assert yt_item.item_id == "dQw4w9WgXcQ"
    assert yt_item.title == "Intro to RAG"
    assert yt_item.duration_label == "12:34"
    assert media_ctx["yt_transcript"] == "Hello & welcome to zero-key captions."


@then("expanding a playlist stages 1 discrete Staged Source per selected video or episode")
def then_verify_playlist_expansion_one_to_one(media_ctx: dict[str, Any]) -> None:
    playlist_items: list[MediaDiscoveryItem] = media_ctx["playlist_items"]
    rss_items: list[MediaDiscoveryItem] = media_ctx["rss_items"]
    assert len(playlist_items) == 2
    assert [item.item_id for item in playlist_items] == ["vidA1234567", "vidB1234567"]
    assert all(item.source_type == "youtube" for item in playlist_items)

    assert len(rss_items) == 2
    assert [item.title for item in rss_items] == [
        "Episode 1: Embeddings",
        "Episode 2: Chunking",
    ]
    assert all(item.source_type == "podcast" for item in rss_items)
    assert rss_items[0].enclosure_url == "https://cdn.example.com/ep1.mp3"


class _FakeAuthManager:
    """Minimal AuthSessionManager stand-in for waterfall tests."""

    def __init__(self, *, connected: bool) -> None:
        self._connected = connected
        self.auth_attempted = False

    def get_status(self, _provider: Any) -> Any:
        status_str = "connected" if self._connected else "sign_in_required"
        return type("Status", (), {"status": status_str})()

    def authenticate_browser_provider(self, _provider: Any) -> Any:
        self.auth_attempted = True
        return type("Status", (), {"status": "connected" if self._connected else "cancelled"})()


class _FakeWhisperModel:
    def transcribe(self, audio_path: str) -> tuple[list[Any], dict[str, Any]]:
        return ([type("Seg", (), {"text": f"Local whisper transcript for {audio_path}."})()], {})


class _UnavailableSTTEngine(FasterWhisperSTTEngine):
    def is_available(self) -> bool:
        return False


@given(
    "a captionless media item where the user skips JIT Google sign-in",
    target_fixture="waterfall_ctx",
)
def given_captionless_media_item_skip_jit() -> dict[str, Any]:
    captionless_html = "<html><body>No captions here</body></html>"
    captioned_html = (
        '<html><script>{"captionTracks":[{"baseUrl":'
        '"https://www.youtube.com/api/timedtext?v=abc12345678&lang=en",'
        '"languageCode":"en"}]}</script></html>'
    )
    timedtext_xml = (
        '<?xml version="1.0" encoding="utf-8" ?>'
        "<transcript><text start='0' dur='2'>Native caption text.</text></transcript>"
    )

    def _captionless_fetcher(_url: str) -> str:
        return captionless_html

    def _captioned_fetcher(url: str) -> str:
        if "timedtext" in url:
            return timedtext_xml
        return captioned_html

    return {
        "url": "https://www.youtube.com/watch?v=abc12345678",
        "title": "Captionless Deep Dive",
        "description": "Episode overview covering local RAG pipelines.",
        "captionless_fetcher": _captionless_fetcher,
        "captioned_fetcher": _captioned_fetcher,
        "tier1_result": None,
        "tier2_result": None,
        "tier3_result": None,
        "tier4_result": None,
        "missing_stt_error": None,
        "source_doc": None,
    }


@when("the Transcription Waterfall resolves via local faster-whisper or finds the stt extra absent")
def when_transcription_waterfall_runs(waterfall_ctx: dict[str, Any]) -> None:
    url = waterfall_ctx["url"]
    title = waterfall_ctx["title"]
    description = waterfall_ctx["description"]
    captionless_fetcher = waterfall_ctx["captionless_fetcher"]
    captioned_fetcher = waterfall_ctx["captioned_fetcher"]

    # Tier 1: NATIVE_CAPTIONS
    wf_tier1 = MediaTranscriptionWaterfall(
        config=AppConfig(),
        auth_manager=_FakeAuthManager(connected=False),  # type: ignore[arg-type]
        stt_engine=FasterWhisperSTTEngine(model_factory=_FakeWhisperModel),
        gemini_client=lambda _u, _k: "Should not be called",
    )
    waterfall_ctx["tier1_result"] = wf_tier1.transcribe(
        url,
        title=title,
        description=description,
        allow_jit_auth=False,
        fetcher=captioned_fetcher,
    )

    # Tier 2: GEMINI_API
    wf_tier2 = MediaTranscriptionWaterfall(
        config=AppConfig(gemini_api_key="test-gemini-key"),
        auth_manager=_FakeAuthManager(connected=False),  # type: ignore[arg-type]
        stt_engine=FasterWhisperSTTEngine(model_factory=_FakeWhisperModel),
        gemini_client=lambda u, k: f"Gemini transcript for {u} with key {k}",
    )
    waterfall_ctx["tier2_result"] = wf_tier2.transcribe(
        url,
        title=title,
        description=description,
        allow_jit_auth=False,
        fetcher=captionless_fetcher,
    )

    # Tier 3: JIT_NOTEBOOKLM
    wf_tier3 = MediaTranscriptionWaterfall(
        config=AppConfig(),
        auth_manager=_FakeAuthManager(connected=True),  # type: ignore[arg-type]
        stt_engine=FasterWhisperSTTEngine(model_factory=_FakeWhisperModel),
        notebooklm_passthrough=lambda u: f"NotebookLM native transcript for {u}",
    )
    waterfall_ctx["tier3_result"] = wf_tier3.transcribe(
        url,
        title=title,
        description=description,
        allow_jit_auth=True,
        fetcher=captionless_fetcher,
    )

    # Tier 4: LOCAL_FASTER_WHISPER (JIT skipped; also verifies Tier 2 transient fallthrough)
    downloaded_paths: list[Path] = []

    def _fake_audio_downloader(_url: str, dest: Path) -> None:
        dest.write_bytes(b"FAKE_MP3")
        downloaded_paths.append(dest)

    def _failing_gemini(_url: str, _key: str) -> str:
        msg = "Transient Gemini 503"
        raise RuntimeError(msg)

    wf_tier4 = MediaTranscriptionWaterfall(
        config=AppConfig(gemini_api_key="temp-key", whisper_model_size="base"),
        auth_manager=_FakeAuthManager(connected=False),  # type: ignore[arg-type]
        stt_engine=FasterWhisperSTTEngine(model_factory=_FakeWhisperModel),
        gemini_client=_failing_gemini,
        audio_downloader=_fake_audio_downloader,
    )
    tier4_res: TranscriptionWaterfallResult = wf_tier4.transcribe(
        url,
        title=title,
        description=description,
        allow_jit_auth=False,
        fetcher=captionless_fetcher,
    )
    waterfall_ctx["tier4_result"] = tier4_res
    waterfall_ctx["downloaded_paths"] = downloaded_paths
    waterfall_ctx["source_doc"] = SourceDocument(
        id="media-abc12345678",
        title=tier4_res.title,
        content=tier4_res.markdown_body,
        url=url,
        metadata=ContextMetadata(
            source_url=url,
            title=tier4_res.title,
            transcription_tier=tier4_res.tier_used.value,
            jit_fallback_notice=tier4_res.jit_fallback_notice,
        ),
    )

    # Tier 5: UNAVAILABLE -> MediaExtractionError when stt extra absent
    wf_missing = MediaTranscriptionWaterfall(
        config=AppConfig(),
        auth_manager=_FakeAuthManager(connected=False),  # type: ignore[arg-type]
        stt_engine=_UnavailableSTTEngine(),
    )
    try:
        wf_missing.transcribe(
            url,
            title=title,
            description=description,
            allow_jit_auth=False,
            fetcher=captionless_fetcher,
        )
    except MediaExtractionError as exc:
        waterfall_ctx["missing_stt_error"] = exc


@then(
    'the resulting SourceDocument unifies "## Description" and "## Transcript" '
    "sections with the active tier recorded"
)
def then_verify_unified_source_document_and_tiers(waterfall_ctx: dict[str, Any]) -> None:
    tier1: TranscriptionWaterfallResult = waterfall_ctx["tier1_result"]
    tier2: TranscriptionWaterfallResult = waterfall_ctx["tier2_result"]
    tier3: TranscriptionWaterfallResult = waterfall_ctx["tier3_result"]
    tier4: TranscriptionWaterfallResult = waterfall_ctx["tier4_result"]
    doc: SourceDocument = waterfall_ctx["source_doc"]

    assert tier1.tier_used == TranscriptionTier.NATIVE_CAPTIONS
    assert tier1.transcript == "Native caption text."
    assert tier1.jit_fallback_notice == ""

    assert tier2.tier_used == TranscriptionTier.GEMINI_API
    assert "Gemini transcript" in tier2.transcript
    assert tier2.jit_fallback_notice == ""

    assert tier3.tier_used == TranscriptionTier.JIT_NOTEBOOKLM
    assert "NotebookLM native transcript" in tier3.transcript
    assert tier3.jit_fallback_notice == ""

    assert tier4.tier_used == TranscriptionTier.LOCAL_FASTER_WHISPER
    assert "## Description" in doc.content
    assert "Episode overview covering local RAG pipelines." in doc.content
    assert "## Transcript" in doc.content
    assert "Local whisper transcript" in doc.content
    downloaded_paths: list[Path] = waterfall_ctx["downloaded_paths"]
    assert len(downloaded_paths) == 1
    assert str(downloaded_paths[0]) in tier4.transcript
    assert not downloaded_paths[0].exists()
    assert doc.metadata.transcription_tier == TranscriptionTier.LOCAL_FASTER_WHISPER.value


@then(
    "the UI displays an explicit JIT Fallback Notice explaining accuracy trade-offs "
    "or actionable recovery when stt is missing"
)
def then_verify_jit_fallback_notice_and_error_translation(waterfall_ctx: dict[str, Any]) -> None:
    tier4: TranscriptionWaterfallResult = waterfall_ctx["tier4_result"]
    doc: SourceDocument = waterfall_ctx["source_doc"]
    missing_err: MediaExtractionError | None = waterfall_ctx["missing_stt_error"]

    assert "faster-whisper (base)" in tier4.jit_fallback_notice
    assert "Google sign-in was skipped" in tier4.jit_fallback_notice
    assert doc.metadata.jit_fallback_notice == tier4.jit_fallback_notice

    assert missing_err is not None
    err_text = str(missing_err)
    assert "Sign in to Google" in err_text
    assert "uv sync --extra stt" in err_text

    media_report = FriendlyErrorTranslator.translate(missing_err)
    assert "Media" in media_report.title
    assert "Sign in to Google" in media_report.user_guidance or "stt" in media_report.user_guidance

    net_report = FriendlyErrorTranslator.translate(NetworkError("Connection reset"))
    assert "Network" in net_report.title

    browser_report = FriendlyErrorTranslator.translate(
        BrowserRuntimeMissingError(Path.home() / ".notebookbridge" / "browsers")
    )
    assert "Browser" in browser_report.title
