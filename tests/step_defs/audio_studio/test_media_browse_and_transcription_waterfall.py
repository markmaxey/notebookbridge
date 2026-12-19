"""BDD step definitions for zero-key media discovery and playlist expansion (Story 39.3a)."""

import json
from typing import Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.services.media_discovery import MediaDiscoveryItem, MediaDiscoveryService


@scenario(
    "../../features/audio_studio/media_browse_and_transcription_waterfall.feature",
    "Search public YouTube, Vimeo, and Podcast feeds without API keys "
    "and expand playlists per video",
)
def test_zero_key_media_search_and_playlist_expansion() -> None:
    """Scenario 1: Zero-key public media search, playlist expansion, and captionTracks parsing."""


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
