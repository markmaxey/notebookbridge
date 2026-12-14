"""BDD step definitions for media transcript extractor feature."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.extractors.media import MediaTranscriptExtractor

scenarios("../../features/audio_studio/media_transcripts.feature")


@given(parsers.parse('a YouTube video URL "{url}"'), target_fixture="context")
def given_youtube_url(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "video_id": None,
        "transcript": None,
        "extractor": MediaTranscriptExtractor(),
    }


@given(parsers.parse('an invalid YouTube video URL "{url}"'), target_fixture="context")
def given_invalid_youtube_url(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "video_id": None,
        "transcript": None,
        "extractor": MediaTranscriptExtractor(),
    }


@when("extracting the YouTube video ID")
def when_extracting_youtube_id(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["video_id"] = extractor.extract_youtube_id(context["url"])


@then(parsers.parse('the video ID should be "{expected_id}"'))
def then_check_video_id(context: dict[str, Any], expected_id: str) -> None:
    assert context["video_id"] == expected_id


@when("extracting the YouTube transcript")
def when_extracting_youtube_transcript(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["transcript"] = extractor.extract_youtube_transcript(context["url"])


@then("the result should indicate transcript unavailable")
def then_check_transcript_unavailable(context: dict[str, Any]) -> None:
    transcript = context["transcript"]
    assert "Transcript unavailable" in transcript


@given(
    "a podcast RSS XML feed content with episode details and transcripts",
    target_fixture="context",
)
def given_podcast_rss_feed() -> dict[str, Any]:
    rss_content = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
        "  <channel>\n"
        "    <title>Tech Talks</title>\n"
        "    <item>\n"
        "      <title>Episode 1: AI Future</title>\n"
        '      <enclosure url="https://example.com/podcasts/ep1.mp3" length="1048576"'
        ' type="audio/mpeg" />\n'
        "      <description>Introduction to AI future trends and models.</description>\n"
        "    </item>\n"
        "    <item>\n"
        "      <title>Episode 2: Deep Dive</title>\n"
        '      <enclosure url="https://example.com/podcasts/ep2.mp3" length="2097152"'
        ' type="audio/mpeg" />\n'
        "      <content:encoded><![CDATA[<p>Full transcript text for episode 2"
        " discussing deep architecture.</p>]]></content:encoded>\n"
        "    </item>\n"
        "  </channel>\n"
        "</rss>"
    )
    return {"rss_content": rss_content, "items": [], "extractor": MediaTranscriptExtractor()}


@when("extracting transcripts from the podcast RSS feed")
def when_extracting_podcast_transcripts(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["items"] = extractor.extract_podcast_rss_transcript(context["rss_content"])


@then(
    "it should return a list of episode items containing title, enclosure URL, and transcript text"
)
def then_check_podcast_items(context: dict[str, Any]) -> None:
    items = context["items"]
    assert len(items) == 2
    assert items[0]["title"] == "Episode 1: AI Future"
    assert items[0]["enclosure_url"] == "https://example.com/podcasts/ep1.mp3"
    assert "AI future trends" in items[0]["transcript"]

    assert items[1]["title"] == "Episode 2: Deep Dive"
    assert items[1]["enclosure_url"] == "https://example.com/podcasts/ep2.mp3"
    assert "deep architecture" in items[1]["transcript"]
