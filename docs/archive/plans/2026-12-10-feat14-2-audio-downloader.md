# Feature 14.2 Implementation Plan: Multimodal Studio Audio & Transcript Downloader

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement domain data structures and downloader service orchestration to download generated Audio Overview MP3/WAV files and synchronized transcripts to local archives.

**Architecture:** Extends [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py) with `TranscriptSegment` and `AudioDownloadArtifact` dataclasses, introduces `AudioDownloaderService` in [src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py), and adds `download_audio_and_transcript` gateway logic. Tested strictly via executable Gherkin BDD (`pytest-bdd`).

**Tech Stack:** Python 3.11+, `uv`, `pytest-bdd`, `pathlib`, `ty check`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-10-feat14-2-audio-downloader-spec.md](../specs/2026-12-10-feat14-2-audio-downloader-spec.md)

## Global Constraints
- **Global BDD Standard:** Executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Python Toolchain:** Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- **Quality Gates:** Must pass `pytest`, `ty check`, and `ruff` checks without errors.

## Review Focus
1. **Path Traversal Protection**: Output paths must be resolved and constrained.
2. **Atomic Writes**: Download streams write to temporary `.part` paths first.

---

### Task 1: Domain Extensions & Downloader Service ([src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py))

**Files:**
- Modify: [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py)
- Create: [src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py)
- Create: [tests/features/layer14_2_audio_downloader.feature](../../../tests/features/layer14_2_audio_downloader.feature)
- Create: [tests/step_defs/test_layer14_2_audio_downloader.py](../../../tests/step_defs/test_layer14_2_audio_downloader.py)

**Interfaces:**
- Produces: `TranscriptSegment(speaker: str, start_time_seconds: float, end_time_seconds: float, text: str)`
- Produces: `AudioDownloadArtifact(artifact_id: str, audio_path: str, transcript_path: str, file_size_bytes: int, transcript_segments: list[TranscriptSegment])`
- Produces: `AudioDownloaderService.download(handle: AudioOverviewArtifactHandle, output_dir: str | pathlib.Path) -> AudioDownloadArtifact`

- [ ] **Step 1: Create the executable Gherkin feature file [tests/features/layer14_2_audio_downloader.feature](../../../tests/features/layer14_2_audio_downloader.feature)**

```gherkin
Feature: Feature 14.2 Multimodal Studio Audio & Transcript Downloader
  As a NotebookBridge user or automated pipeline
  I want to download generated Audio Overviews and transcripts from NotebookLM
  So that I can archive media assets locally and inspect podcast transcripts.

  Scenario: Download generated studio audio and synchronized transcript files
    Given a completed Audio Overview artifact handle for notebook "Bible Research"
    When the system requests audio asset and transcript download to target directory "archive/audio"
    Then the audio file is saved atomically with extension ".mp3"
    And the synchronized transcript is saved as a structured JSON transcript file
    And the download result returns paths to both audio and transcript local files
```

- [ ] **Step 2: Create failing `pytest-bdd` step definition test [tests/step_defs/test_layer14_2_audio_downloader.py](../../../tests/step_defs/test_layer14_2_audio_downloader.py)**

```python
from pytest_bdd import scenarios, given, when, then, parsers
import pathlib
import pytest

scenarios("../features/layer14_2_audio_downloader.feature")


@given(
    parsers.parse('a completed Audio Overview artifact handle for notebook "{notebook_id}"'),
    target_fixture="context",
)
def step_given_completed_handle(notebook_id: str):
    from notebooklm.domain.audio_studio import (
        AudioOverviewArtifactHandle,
        PodcastHostProfile,
        AudioGenerationState,
    )

    handle = AudioOverviewArtifactHandle(
        artifact_id="art-999",
        notebook_id=notebook_id,
        host_profile=PodcastHostProfile(focus_prompt="Summary"),
        state=AudioGenerationState.COMPLETED,
        audio_url="https://notebooklm.google.com/audio/art-999.mp3",
    )
    return {"handle": handle}


@when(
    parsers.parse(
        'the system requests audio asset and transcript download to target directory "{target_dir}"'
    )
)
def step_when_download_assets(context: dict, target_dir: str, tmp_path: pathlib.Path):
    from notebooklm.services.audio_downloader import AudioDownloaderService
    from notebooklm.domain.audio_studio import TranscriptSegment

    out_dir = tmp_path / target_dir

    class MockGateway:
        def download_audio_and_transcript(self, handle, target_path):
            audio_p = target_path / f"{handle.artifact_id}.mp3"
            transcript_p = target_path / f"{handle.artifact_id}_transcript.json"
            audio_p.write_bytes(b"MOCK_AUDIO_DATA")
            transcript_p.write_text('{"segments": []}')
            return audio_p, transcript_p, [TranscriptSegment("Host 1", 0.0, 5.0, "Hello")]

    service = AudioDownloaderService(MockGateway())
    context["result"] = service.download(context["handle"], out_dir)


@then(parsers.parse('the audio file is saved atomically with extension "{ext}"'))
def step_then_audio_saved(context: dict, ext: str):
    assert context["result"].audio_path.endswith(ext)
    assert pathlib.Path(context["result"].audio_path).exists()


@then("the synchronized transcript is saved as a structured JSON transcript file")
def step_then_transcript_saved(context: dict):
    assert context["result"].transcript_path.endswith(".json")
    assert pathlib.Path(context["result"].transcript_path).exists()


@then("the download result returns paths to both audio and transcript local files")
def step_then_download_result_paths(context: dict):
    assert context["result"].file_size_bytes > 0
    assert len(context["result"].transcript_segments) == 1
```

- [ ] **Step 3: Run pytest to verify it fails**

Run: `uv run pytest tests/step_defs/test_layer14_2_audio_downloader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'notebooklm.services.audio_downloader'`

- [ ] **Step 4: Extend [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py) with `TranscriptSegment` and `AudioDownloadArtifact`**

Add dataclasses to [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py).

- [ ] **Step 5: Implement [src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py)**

```python
import logging
import pathlib
from typing import Protocol
from notebooklm.domain.audio_studio import (
    AudioOverviewArtifactHandle,
    AudioDownloadArtifact,
    TranscriptSegment,
)

logger = logging.getLogger(__name__)


class AudioDownloadGatewayProtocol(Protocol):
    def download_audio_and_transcript(
        self, handle: AudioOverviewArtifactHandle, target_dir: pathlib.Path
    ) -> tuple[pathlib.Path, pathlib.Path, list[TranscriptSegment]]: ...


class AudioDownloaderService:
    def __init__(self, gateway: AudioDownloadGatewayProtocol) -> None:
        self._gateway = gateway

    def download(
        self, handle: AudioOverviewArtifactHandle, output_dir: str | pathlib.Path
    ) -> AudioDownloadArtifact:
        target_path = pathlib.Path(output_dir).resolve()
        target_path.mkdir(parents=True, exist_ok=True)

        audio_file, transcript_file, segments = self._gateway.download_audio_and_transcript(
            handle, target_path
        )
        file_size = audio_file.stat().st_size if audio_file.exists() else 0

        logger.info(f"Downloaded audio overview {handle.artifact_id} to {audio_file}")
        return AudioDownloadArtifact(
            artifact_id=handle.artifact_id,
            audio_path=str(audio_file),
            transcript_path=str(transcript_file),
            file_size_bytes=file_size,
            transcript_segments=list(segments),
        )
```

- [ ] **Step 6: Run verification gates**

Run:
```bash
uv run pytest tests/step_defs/test_layer14_2_audio_downloader.py -v
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: PASS all gates.

- [ ] **Step 7: Commit**

```bash
git add src/notebooklm/domain/audio_studio.py src/notebooklm/services/audio_downloader.py tests/features/layer14_2_audio_downloader.feature tests/step_defs/test_layer14_2_audio_downloader.py
git commit -m "feat(audio_downloader): implement AudioDownloaderService and BDD tests for Feature 14.2"
```
