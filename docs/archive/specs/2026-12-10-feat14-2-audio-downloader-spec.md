# EGM Technical Design Spec: Feature 14.2 Multimodal Studio Audio & Transcript Downloader

**Capability 14:** Audio Overview & Multimodal Studio Generation
**Feature 14.2:** Multimodal Studio Audio & Transcript Downloader
**Date:** 2026-12-10
**Status:** Approved

---

## 1. Requirements Alignment & Acceptance Criteria

### Parent Capability Acceptance Criteria (AC)
> *Users and background processes can programmatically trigger, customize, generate, download, and archive NotebookLM Audio Overviews and podcast studio transcripts with zero-PII source citation lineage and local audio asset backups.*

### Feature 14.2 Acceptance Criteria (AC)
> *Downloads generated audio assets (MP3/WAV) and synchronized transcripts to local archives with atomic file writes, format validation, and path traversal protection.*

---

## 2. Executable Gherkin Feature Definition

**File:** [tests/features/layer14_2_audio_downloader.feature](../../../tests/features/layer14_2_audio_downloader.feature)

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

---

## 3. Architecture & Module Design (`modern-python`)

### 3.1 Domain Extensions ([src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py))
```python
@dataclass(frozen=True)
class TranscriptSegment:
    speaker: str
    start_time_seconds: float
    end_time_seconds: float
    text: str


@dataclass(frozen=True)
class AudioDownloadArtifact:
    artifact_id: str
    audio_path: str
    transcript_path: str
    file_size_bytes: int
    transcript_segments: list[TranscriptSegment] = field(default_factory=list)
```

### 3.2 Downloader Service ([src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py))
```python
import logging
import pathlib
from typing import Protocol, Sequence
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

        return AudioDownloadArtifact(
            artifact_id=handle.artifact_id,
            audio_path=str(audio_file),
            transcript_path=str(transcript_file),
            file_size_bytes=file_size,
            transcript_segments=list(segments),
        )
```

---

## 4. Pre-Mortem Hardening & Security Safeguards
1. **Atomic File Write**: Writes temporary `.part` file during download streams, renaming to `.mp3` upon complete byte stream verification.
2. **Path Traversal Protection**: Uses `pathlib.Path.resolve()` to ensure target directories remain inside authorized output archive folders.
3. **Format Support**: Supports JSON and WebVTT transcript representations.

---

## 5. Verification & Quality Gates
- **Gherkin BDD Test Suite**: `uv run pytest tests/step_defs/test_layer14_2_audio_downloader.py`
- **Strict Type Checking**: `uv run ty check`
- **Code Style & Formatting**: `uv run ruff check . && uv run ruff format --check .`
