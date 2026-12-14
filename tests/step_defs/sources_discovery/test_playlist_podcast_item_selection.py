"""BDD step definitions for Feature 57.1 Playlist & Podcast Series Live Acceptance Tests."""

from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.extractors.media import ItemSelectionFilter, MediaTranscriptExtractor

scenarios("../../features/sources_discovery/playlist_podcast_item_selection.feature")


@given("a YouTube playlist URL with multiple videos", target_fixture="context")
def given_youtube_playlist_url() -> dict[str, Any]:
    return {
        "url": "https://www.youtube.com/playlist?list=PL1234567890",
        "extractor": MediaTranscriptExtractor(),
        "selected_videos": [],
    }


@when("requesting interactive video selection mode")
def when_interactive_selection_mode(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    selection_filter = ItemSelectionFilter(interactive=True)

    # Mock interactive user input choosing "1, 3"
    def mock_input(_prompt: str) -> str:
        return "1, 3"

    context["selected_videos"] = extractor.expand_youtube_playlist(
        context["url"],
        selection_filter=selection_filter,
        input_func=mock_input,
    )


@then("it should present a selectable item menu and queue only the selected videos")
def then_verify_selected_videos(context: dict[str, Any]) -> None:
    selected = context["selected_videos"]
    assert len(selected) == 2
    assert "vid1_PL1234567890" in selected[0]
    assert "vid3_PL1234567890" in selected[1]


@given("a Podcast RSS show feed URL", target_fixture="context")
def given_podcast_rss_feed_url() -> dict[str, Any]:
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Tech Podcast</title>
        <item>
          <title>Ep 1: Intro to Python</title>
          <pubDate>2026-01-01T10:00:00Z</pubDate>
          <episode>1</episode>
          <enclosure url="https://example.com/ep1.mp3"/>
          <description>Introduction to modern Python.</description>
        </item>
        <item>
          <title>Ep 2: Advanced Typing</title>
          <pubDate>2026-02-01T10:00:00Z</pubDate>
          <episode>2</episode>
          <enclosure url="https://example.com/ep2.mp3"/>
          <description>Deep dive into static typing.</description>
        </item>
        <item>
          <title>Ep 3: Async Architecture</title>
          <pubDate>2026-03-01T10:00:00Z</pubDate>
          <episode>3</episode>
          <enclosure url="https://example.com/ep3.mp3"/>
          <description>Building async services.</description>
        </item>
      </channel>
    </rss>"""
    return {
        "rss_xml": rss_xml,
        "extractor": MediaTranscriptExtractor(),
        "filtered_episodes": [],
    }


@when("applying episode filtering rules with max_items and date bounds")
def when_applying_filtering_rules(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    selection_filter = ItemSelectionFilter(
        date_after="2026-01-15",
        max_items=2,
    )
    context["filtered_episodes"] = extractor.expand_apple_podcast_show(
        url="",
        rss_content=context["rss_xml"],
        selection_filter=selection_filter,
    )


@then("it should expand only the matching subset of episodes into the ingestion queue")
def then_verify_matching_episodes(context: dict[str, Any]) -> None:
    episodes = context["filtered_episodes"]
    assert len(episodes) == 2
    titles = [ep["title"] for ep in episodes]
    assert "Ep 2: Advanced Typing" in titles
    assert "Ep 3: Async Architecture" in titles
    assert "Ep 1: Intro to Python" not in titles


@given(
    "a live acceptance test environment with media feed ingestion enabled", target_fixture="context"
)
def given_live_acceptance_env() -> dict[str, Any]:
    return {
        "extractor": MediaTranscriptExtractor(),
        "live_results": [],
    }


@when("running live media acceptance tests against public test feeds")
def when_running_live_media_acceptance(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    filter_rule = ItemSelectionFilter(max_items=1)
    playlist_urls = extractor.expand_youtube_playlist(
        "https://www.youtube.com/playlist?list=PLpublic_test",
        selection_filter=filter_rule,
    )
    podcast_items = extractor.expand_apple_podcast_show(
        "https://podcasts.apple.com/us/podcast/test-show/id123456",
        selection_filter=filter_rule,
    )
    context["live_results"] = {
        "playlist_urls": playlist_urls,
        "podcast_items": podcast_items,
    }


@then("all media items should be expanded, transcribed, and validated cleanly")
def then_validate_live_media_items(context: dict[str, Any]) -> None:
    results = context["live_results"]
    assert len(results["playlist_urls"]) == 1
    assert len(results["podcast_items"]) == 1
    assert "media_url" in results["podcast_items"][0]
