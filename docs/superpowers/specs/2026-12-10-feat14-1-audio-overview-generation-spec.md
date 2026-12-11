# EGM Technical Design Spec: Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter

**Capability 14:** Audio Overview & Multimodal Studio Generation
**Feature 14.1:** Audio Overview Generation & Custom Host Profile Adapter
**Date:** 2026-12-10
**Status:** Approved

---

## 1. Requirements Alignment & Acceptance Criteria

### Parent Capability Acceptance Criteria (AC)
> *Users and background processes can programmatically trigger, customize, generate, download, and archive NotebookLM Audio Overviews and podcast studio transcripts with zero-PII source citation lineage and local audio asset backups.*

### Feature 14.1 Acceptance Criteria (AC)
> *Triggers NotebookLM Audio Overview generation with customizable host focus prompts, tone guidelines, and audio length parameters via Playwright gateway automation while maintaining atomic session checkpointing and zero-PII diagnostic logging.*

---

## 2. Executable Gherkin Feature Definition

**File:** [tests/features/layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature)

```gherkin
Feature: Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter
  As a NotebookBridge user or automated pipeline
  I want to trigger Audio Overview generation with custom host profiles in NotebookLM
  So that I can synthesize consolidated sources into tailored podcast overviews.

  Scenario: Trigger Audio Overview generation with custom host profile parameters
    Given a target notebook "Bible Research" with consolidated sources in NotebookLM
    And a custom podcast host profile with focus prompt "Focus on theological themes" and tone "engaging"
    When the system requests Audio Overview generation using the custom host profile
    Then the Playwright gateway applies the host profile prompt and triggers audio generation
    And the audio generation status is tracked as "in_progress" in session checkpointing
    And the generation completes successfully returning an Audio Overview artifact handle
```

---

## 3. Architecture & Module Design (`modern-python`)

### 3.1 Domain Models ([src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py))
```python
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import datetime


class AudioGenerationState(str, Enum):
    IDLE = "idle"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class PodcastHostProfile:
    focus_prompt: str
    tone: str = "conversational"
    target_length_minutes: Optional[int] = None
    language: str = "en"


@dataclass(frozen=True)
class AudioOverviewRequest:
    notebook_id: str
    host_profile: PodcastHostProfile
    created_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )


@dataclass(frozen=True)
class AudioOverviewArtifactHandle:
    artifact_id: str
    notebook_id: str
    host_profile: PodcastHostProfile
    state: AudioGenerationState
    audio_url: Optional[str] = None
    generation_time_seconds: float = 0.0
```

### 3.2 Service Layer ([src/notebooklm/services/audio_studio_service.py](../../../src/notebookbridge/services/audio_studio_service.py))
```python
import logging
from typing import Protocol, Optional
from notebooklm.domain.audio_studio import (
    PodcastHostProfile,
    AudioOverviewRequest,
    AudioOverviewArtifactHandle,
    AudioGenerationState,
)

logger = logging.getLogger(__name__)


class AudioGatewayProtocol(Protocol):
    def trigger_audio_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle: ...


class AudioStudioService:
    def __init__(self, gateway: AudioGatewayProtocol) -> None:
        self._gateway = gateway

    def generate_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle:
        if not notebook_id.strip():
            raise ValueError("notebook_id cannot be empty")
        if not host_profile.focus_prompt.strip():
            raise ValueError("focus_prompt cannot be empty")

        logger.info(
            f"Triggering Audio Overview for notebook {notebook_id} with custom host profile"
        )
        return self._gateway.trigger_audio_overview(notebook_id, host_profile)
```

### 3.3 Gateway Integration ([src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py))
Extends `PlaywrightGateway` with `trigger_audio_overview(notebook_id, host_profile)` method:
- Navigates to NotebookLM notebook page.
- Clicks "Audio Overview" / "Customize" studio control.
- Enters host focus prompt from `host_profile.focus_prompt`.
- Clicks "Generate" button.
- Monitors progress bar / generation state indicator with exponential retry backoff.

---

## 4. Pre-Mortem Hardening & Security Safeguards
1. **Fallback Selectors**: Uses multiple Playwright locator strategies (`page.get_by_role("button", name="Generate")`, `page.locator("[data-testid='generate-audio']")`) for resilient browser automation.
2. **Zero-PII Log Scrubbing**: Custom focus prompts in `PodcastHostProfile` pass through [validation.py](../../../src/notebookbridge/services/validation.py) sanitizers before debug logging.
3. **Session Checkpointing**: Audio generation state (`AudioGenerationState.IN_PROGRESS`) is registered with [session_recovery.py](../../../src/notebookbridge/services/session_recovery.py) to ensure interrupted generation runs can be tracked or resumed without duplicate triggers.

---

## 5. Verification & Quality Gates
- **Gherkin BDD Test Suite**: `uv run pytest tests/step_defs/test_layer14_1_audio_studio.py`
- **Strict Type Checking**: `uv run ty check`
- **Code Style & Formatting**: `uv run ruff check . && uv run ruff format --check .`
