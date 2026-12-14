"""BDD step definitions for Feature 15.4: Audio Downloading and Local STT Fallback."""

import pathlib
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    MediaExtractionError,
    process_audio_fallback,
)

scenarios("../../features/audio_studio/audio_stt_fallback.feature")


class MockSTTEngine:
    """Mock Speech-to-Text engine for testing local transcription fallback."""

    def __init__(self) -> None:
        self.call_count = 0

    def transcribe(self, audio_path: str) -> str:
        self.call_count += 1
        filename = pathlib.Path(audio_path).name
        return f"Local STT transcript for {filename}"


def mock_downloader(media_url: str, target_path: pathlib.Path) -> None:
    """Mock downloader for testing audio file download handling."""
    if "unaccessible" in media_url or "invalid" in media_url:
        msg = f"Failed to access media at {media_url}"
        raise OSError(msg)
    target_path.write_bytes(b"MOCK_AUDIO_DATA_FOR_FALLBACK")


@given(
    "a podcast episode URL without a pre-existing native transcript",
    target_fixture="context",
)
def given_podcast_url_without_native_transcript(
    tmp_path: pathlib.Path,
) -> dict[str, Any]:
    downloads_dir = tmp_path / "downloads"
    stt_engine = MockSTTEngine()
    pipeline = AudioSTTFallbackPipeline(stt_engine=stt_engine, downloader=mock_downloader)
    return {
        "media_url": "https://example.com/podcasts/episode1.mp3",
        "downloads_dir": downloads_dir,
        "stt_engine": stt_engine,
        "pipeline": pipeline,
        "result": None,
        "error": None,
    }


@when("processing the media item through the audio fallback pipeline")
def when_processing_media_fallback(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    result = pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["downloads_dir"],
    )
    context["result"] = result


@then(
    "it should download the audio file to downloads directory and generate a text transcript "
    "via local STT"
)
def then_verify_download_and_stt_transcript(context: dict[str, Any]) -> None:
    result = context["result"]
    assert result is not None
    assert pathlib.Path(result.audio_path).exists()
    assert pathlib.Path(result.transcript_path).exists()
    assert "Local STT transcript" in result.transcript
    assert result.cached is False
    assert context["stt_engine"].call_count == 1


@given(
    "a previously downloaded and transcribed audio file in downloads directory",
    target_fixture="context",
)
def given_cached_audio_and_transcript(tmp_path: pathlib.Path) -> dict[str, Any]:
    downloads_dir = tmp_path / "downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)

    audio_file = downloads_dir / "episode1.mp3"
    audio_file.write_bytes(b"PREVIOUS_AUDIO_DATA")

    transcript_file = downloads_dir / "episode1_transcript.txt"
    cached_content = "Cached transcript text from previous transcription."
    transcript_file.write_text(cached_content, encoding="utf-8")

    download_count = {"count": 0}

    def spy_downloader(_url: str, path: pathlib.Path) -> None:
        download_count["count"] += 1
        path.write_bytes(b"NEW_AUDIO_DATA")

    stt_engine = MockSTTEngine()
    pipeline = AudioSTTFallbackPipeline(stt_engine=stt_engine, downloader=spy_downloader)

    return {
        "media_url": "https://example.com/podcasts/episode1.mp3",
        "downloads_dir": downloads_dir,
        "stt_engine": stt_engine,
        "pipeline": pipeline,
        "download_count": download_count,
        "cached_content": cached_content,
        "result": None,
    }


@when("processing the media item again")
def when_processing_media_again(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    result = pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["downloads_dir"],
    )
    context["result"] = result


@then("it should reuse the cached transcript without re-downloading or re-transcribing audio")
def then_verify_cached_transcript_reused(context: dict[str, Any]) -> None:
    result = context["result"]
    assert result is not None
    assert result.cached is True
    assert result.transcript == context["cached_content"]
    assert context["stt_engine"].call_count == 0
    assert context["download_count"]["count"] == 0


@given("an unaccessible audio media URL", target_fixture="context")
def given_unaccessible_media_url(tmp_path: pathlib.Path) -> dict[str, Any]:
    downloads_dir = tmp_path / "downloads"
    return {
        "media_url": "https://unaccessible-media.invalid/podcast/broken.mp3",
        "downloads_dir": downloads_dir,
        "error": None,
    }


@when("attempting audio download and transcription fallback")
def when_attempting_audio_download_fallback(context: dict[str, Any]) -> None:
    try:
        process_audio_fallback(
            media_url=context["media_url"],
            downloads_dir=context["downloads_dir"],
            stt_engine=MockSTTEngine(),
            downloader=mock_downloader,
        )
    except MediaExtractionError as exc:
        context["error"] = exc


@then("it should report an extraction error and log failure details")
def then_report_extraction_error(context: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    error = context["error"]
    assert error is not None
    assert isinstance(error, MediaExtractionError)
    assert "unaccessible" in str(error).lower() or "failed" in str(error).lower()
    assert "Audio download failed" in caplog.text


@given(
    "a localhost podcast episode URL on ephemeral port 34043",
    target_fixture="context",
)
def given_localhost_url_with_404_port(tmp_path: pathlib.Path) -> dict[str, Any]:
    downloads_dir = tmp_path / "downloads"
    stt_engine = MockSTTEngine()
    pipeline = AudioSTTFallbackPipeline(stt_engine=stt_engine, downloader=mock_downloader)
    return {
        "media_url": "http://127.0.0.1:34043/audio/ep_stt.mp3",
        "downloads_dir": downloads_dir,
        "stt_engine": stt_engine,
        "pipeline": pipeline,
        "result": None,
        "error": None,
    }
