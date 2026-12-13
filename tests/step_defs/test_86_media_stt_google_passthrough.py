"""BDD step definitions for Feature 26.6: Local faster-whisper STT & NotebookLM Passthrough."""

from __future__ import annotations

import importlib
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    FasterWhisperSTTEngine,
    MediaExtractionError,
    STTEngineProtocol,
)

if TYPE_CHECKING:
    from notebookbridge.services.audio_downloader import AudioFallbackResult

_FEATURE_FILE = "../features/86_media_stt_google_passthrough.feature"
_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@scenario(
    _FEATURE_FILE,
    "Transcribing audio without native captions via local faster-whisper fallback at zero API cost",
)
def test_transcribing_audio_via_local_faster_whisper_fallback() -> None:
    """Scenario 1: Local faster-whisper transcription fallback at zero API cost."""


@given(
    "an audio file lacking native captions and a FasterWhisperSTTEngine adapter "
    "using local transcription"
)
def given_audio_and_faster_whisper_engine(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    downloads_dir = tmp_path / "downloads"
    recorded_calls: list[dict[str, Any]] = []

    class _FakeWhisperModel:
        def __init__(self, model_size: str, device: str, compute_type: str) -> None:
            recorded_calls.append(
                {
                    "init": {
                        "model_size": model_size,
                        "device": device,
                        "compute_type": compute_type,
                    }
                }
            )

        def transcribe(self, audio_path: str) -> tuple[list[SimpleNamespace], SimpleNamespace]:
            recorded_calls.append({"transcribe_audio_path": audio_path})
            segments = [
                SimpleNamespace(text=" Local zero-cost transcription "),
                SimpleNamespace(text="powered by faster-whisper segments. "),
            ]
            return segments, SimpleNamespace(language="en")

    def _model_factory(model_size: str, *, device: str, compute_type: str) -> _FakeWhisperModel:
        return _FakeWhisperModel(model_size, device=device, compute_type=compute_type)

    engine = FasterWhisperSTTEngine(
        model_size="base",
        device="cpu",
        compute_type="int8",
        model_factory=_model_factory,
    )
    assert isinstance(engine, STTEngineProtocol)
    assert engine.is_available() is True

    # Verify lazy import availability check returns False cleanly when faster_whisper is missing.
    real_import_module = importlib.import_module

    def _missing_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            msg = "No module named 'faster_whisper'"
            raise ImportError(msg)
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _missing_faster_whisper)
    unavailable_engine = FasterWhisperSTTEngine()
    assert unavailable_engine.is_available() is False

    # Verify lazy import availability check returns True when faster_whisper module is importable.
    fake_module = SimpleNamespace(WhisperModel=_FakeWhisperModel)

    def _present_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            return fake_module
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _present_faster_whisper)
    importable_engine = FasterWhisperSTTEngine()
    assert importable_engine.is_available() is True

    def _fake_downloader(_url: str, target_path: Path) -> None:
        target_path.write_bytes(b"ID3-LOCAL-WHISPER-TEST-AUDIO")

    pipeline = AudioSTTFallbackPipeline(stt_engine=engine, downloader=_fake_downloader)
    context["pipeline"] = pipeline
    context["auto_pipeline"] = AudioSTTFallbackPipeline(downloader=_fake_downloader)
    context["downloads_dir"] = downloads_dir
    context["auto_downloads_dir"] = tmp_path / "auto_downloads"
    context["media_url"] = "https://example.com/media/lecture_01.mp3"
    context["recorded_calls"] = recorded_calls
    context["importable_engine"] = importable_engine


@when("processing the media URL through AudioSTTFallbackPipeline")
def when_processing_media_through_pipeline(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    result: AudioFallbackResult = pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["downloads_dir"],
    )
    context["result"] = result


@then(
    "it should transcribe the audio locally at zero API cost without returning "
    "bracketed placeholder text"
)
def then_verify_local_faster_whisper_transcription(context: dict[str, Any]) -> None:
    result: AudioFallbackResult = context["result"]
    expected_transcript = "Local zero-cost transcription powered by faster-whisper segments."

    assert result.cached is False
    assert result.status == "success"
    assert result.transcript == expected_transcript
    assert not result.transcript.startswith("[Local STT transcript for")
    assert not result.transcript.startswith("[STT Transcript for")

    transcript_path = Path(result.transcript_path)
    assert transcript_path.exists()
    assert transcript_path.read_text(encoding="utf-8") == expected_transcript
    assert Path(result.audio_path).exists()

    recorded_calls: list[dict[str, Any]] = context["recorded_calls"]
    assert any(
        call.get("init") == {"model_size": "base", "device": "cpu", "compute_type": "int8"}
        for call in recorded_calls
    )
    assert any(call.get("transcribe_audio_path") == result.audio_path for call in recorded_calls)

    # Verify auto-selection of FasterWhisperSTTEngine when stt_engine=None and module is importable.
    importable_engine: FasterWhisperSTTEngine = context["importable_engine"]
    auto_transcript = importable_engine.transcribe(result.audio_path)
    assert auto_transcript == expected_transcript

    auto_pipeline: AudioSTTFallbackPipeline = context["auto_pipeline"]
    auto_result = auto_pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["auto_downloads_dir"],
    )
    assert auto_result.transcript == expected_transcript
    assert Path(auto_result.transcript_path).read_text(encoding="utf-8") == expected_transcript

    # Verify _transcribe never falls back to a bracketed placeholder string when engine is None.
    with pytest.raises(MediaExtractionError):
        auto_pipeline._transcribe(Path(result.audio_path), None)  # noqa: SLF001

    # Verify pyproject.toml declares optional [project.optional-dependencies] stt group only.
    pyproject_data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    base_deps = pyproject_data["project"]["dependencies"]
    assert not any(dep.startswith("faster-whisper") for dep in base_deps)
    optional_deps = pyproject_data["project"].get("optional-dependencies", {})
    assert "stt" in optional_deps
    assert "faster-whisper>=1.1.0" in optional_deps["stt"]
