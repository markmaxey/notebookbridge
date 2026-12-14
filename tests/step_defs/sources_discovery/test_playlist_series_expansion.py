"""BDD step definitions for playlist and series expansion feature."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.extractors.media import MediaTranscriptExtractor

scenarios("../../features/sources_discovery/playlist_series_expansion.feature")


@given(parsers.parse('a YouTube playlist URL "{url}"'), target_fixture="context")
def given_youtube_playlist_url(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "result": None,
        "extractor": MediaTranscriptExtractor(),
    }


@when("expanding the playlist into individual video URLs")
def when_expanding_playlist(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["result"] = extractor.expand_youtube_playlist(context["url"])


@then("it should return a queued list of video URLs contained in the playlist")
def then_check_youtube_playlist_result(context: dict[str, Any]) -> None:
    result = context["result"]
    assert isinstance(result, list)
    assert len(result) > 0
    assert all(isinstance(url, str) for url in result)


@given(parsers.parse('an Apple Podcast show URL "{url}"'), target_fixture="context")
def given_apple_podcast_show_url(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "result": None,
        "extractor": MediaTranscriptExtractor(),
    }


@when("expanding the podcast show feed into episode items")
def when_expanding_podcast_show(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["result"] = extractor.expand_apple_podcast_show(context["url"])


@then("it should return a list of episode items for all published show episodes")
def then_check_apple_podcast_result(context: dict[str, Any]) -> None:
    result = context["result"]
    assert isinstance(result, list)
    assert len(result) > 0
    assert all("title" in item and "media_url" in item for item in result)


@given(parsers.parse('a Vimeo showcase URL "{url}"'), target_fixture="context")
def given_vimeo_showcase_url(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "result": None,
        "extractor": MediaTranscriptExtractor(),
    }


@when("expanding the showcase into individual video items")
def when_expanding_showcase(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["result"] = extractor.expand_vimeo_showcase(context["url"])


@then("it should return a queued list of video URLs for all videos in the showcase")
def then_check_vimeo_showcase_result(context: dict[str, Any]) -> None:
    result = context["result"]
    assert isinstance(result, list)
    assert len(result) > 0
    assert all(isinstance(url, str) for url in result)


@given(
    parsers.parse(
        "a podcast show feed containing {total:d} episodes and max episode cap set to {max_cap:d}"
    ),
    target_fixture="context",
)
def given_feed_with_cap(total: int, max_cap: int) -> dict[str, Any]:
    items_xml = "".join(
        f"<item><title>Ep {i}</title><enclosure url='http://example.com/{i}.mp3'/></item>"
        for i in range(1, total + 1)
    )
    rss_content = f'<?xml version="1.0"?><rss version="2.0"><channel>{items_xml}</channel></rss>'
    return {
        "rss_content": rss_content,
        "max_cap": max_cap,
        "result": None,
        "extractor": MediaTranscriptExtractor(),
    }


@when("expanding the series feed with the max episode cap")
def when_expanding_with_cap(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["result"] = extractor.expand_apple_podcast_show(
        url="",
        max_episodes=context["max_cap"],
        rss_content=context["rss_content"],
    )


@then(parsers.parse("the resulting queue should contain exactly {expected:d} episodes"))
def then_check_capped_episodes(context: dict[str, Any], expected: int) -> None:
    result = context["result"]
    assert len(result) == expected
