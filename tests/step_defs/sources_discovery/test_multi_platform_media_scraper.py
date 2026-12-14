"""BDD step definitions for multi-platform media scraper feature."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.extractors.media import MediaTranscriptExtractor

scenarios("../../features/sources_discovery/multi_platform_media_scraper.feature")


@given(
    parsers.parse('an Apple Podcast episode URL "{url}"'),
    target_fixture="context",
)
def given_apple_podcast_url(url: str) -> dict[str, Any]:
    rss_sample = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
        "  <channel>\n"
        "    <title>Tech Insights Podcast</title>\n"
        "    <item>\n"
        "      <title>Example Episode</title>\n"
        '      <enclosure url="https://media.podcasts.com/example-episode.mp3"'
        ' type="audio/mpeg" />\n'
        "      <content:encoded><![CDATA[Full native transcript text for example"
        " podcast episode.]]></content:encoded>\n"
        "    </item>\n"
        "  </channel>\n"
        "</rss>"
    )
    return {
        "url": url,
        "rss_content": rss_sample,
        "extractor": MediaTranscriptExtractor(),
        "result": None,
    }


@when("extracting episode details and native transcript")
def when_extracting_apple_podcast_details(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["result"] = extractor.extract_apple_podcast(
        url=context["url"], rss_content=context.get("rss_content")
    )


@then("it should return episode title, show name, media URL, and transcript text")
def then_check_apple_podcast_result(context: dict[str, Any]) -> None:
    result = context["result"]
    assert isinstance(result, dict)
    assert result.get("title") == "Example Episode"
    assert result.get("show_name") == "Tech Insights Podcast"
    assert result.get("media_url") == "https://media.podcasts.com/example-episode.mp3"
    assert "Full native transcript text" in result.get("transcript", "")


@given(
    parsers.parse('a Vimeo video URL "{url}" with WebVTT caption track'),
    target_fixture="context",
)
def given_vimeo_video_url(url: str) -> dict[str, Any]:
    vtt_sample = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "Welcome to this Vimeo video presentation.\n\n"
        "00:00:04.500 --> 00:00:08.000\n"
        "This is the extracted WebVTT transcript text."
    )
    return {
        "url": url,
        "vtt_data": vtt_sample,
        "extractor": MediaTranscriptExtractor(),
        "transcript": None,
    }


@when("extracting captions from Vimeo media provider")
def when_extracting_vimeo_captions(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["transcript"] = extractor.extract_vimeo_captions(
        url=context["url"], vtt_data=context.get("vtt_data")
    )


@then("it should return the extracted WebVTT transcript text without downloading audio")
def then_check_vimeo_transcript(context: dict[str, Any]) -> None:
    transcript = context["transcript"]
    assert isinstance(transcript, str)
    assert "Welcome to this Vimeo video presentation." in transcript
    assert "This is the extracted WebVTT transcript text." in transcript
    assert "WEBVTT" not in transcript
    assert "-->" not in transcript


@given(
    parsers.parse('a Vimeo showcase URL "{url}" containing video items'),
    target_fixture="context",
)
def given_vimeo_showcase_url(url: str) -> dict[str, Any]:
    vtt_map = {
        "vid_1": "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nShowcase video 1 transcript content.",
        "vid_2": "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nShowcase video 2 transcript content.",
    }
    return {
        "url": url,
        "vtt_map": vtt_map,
        "extractor": MediaTranscriptExtractor(),
        "transcripts": None,
    }


@when("extracting captions across the showcase videos")
def when_extracting_vimeo_showcase_captions(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["transcripts"] = extractor.extract_vimeo_showcase(
        url=context["url"], vtt_map=context.get("vtt_map")
    )


@then("it should return transcripts for all videos with available WebVTT tracks")
def then_check_vimeo_showcase_transcripts(context: dict[str, Any]) -> None:
    transcripts = context["transcripts"]
    assert isinstance(transcripts, dict)
    assert len(transcripts) >= 2
    for text in transcripts.values():
        assert text
        assert isinstance(text, str)
        assert "WEBVTT" not in text


@given(
    parsers.parse('a YouTube video URL "{url}" with uploaded captions'),
    target_fixture="context",
)
def given_youtube_video_with_captions(url: str) -> dict[str, Any]:
    caption_data = {
        "dQw4w9WgXcQ": "Never gonna give you up, never gonna let you down.",
    }
    return {
        "url": url,
        "caption_data": caption_data,
        "extractor": MediaTranscriptExtractor(),
        "transcript": None,
    }


@when("extracting YouTube video transcript")
def when_extracting_youtube_transcript_with_captions(context: dict[str, Any]) -> None:
    extractor: MediaTranscriptExtractor = context["extractor"]
    context["transcript"] = extractor.extract_youtube_transcript(
        url=context["url"], caption_data=context.get("caption_data")
    )


@then("it should return the YouTube video caption transcript directly")
def then_check_youtube_caption_transcript(context: dict[str, Any]) -> None:
    transcript = context["transcript"]
    assert transcript == "Never gonna give you up, never gonna let you down."
