# Feature 14.1 Implementation Plan: Audio Overview Generation & Custom Host Profile Adapter

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement domain models, service orchestration, and Playwright gateway extensions to programmatically trigger Google NotebookLM Audio Overview generation with customizable host profiles.

**Architecture:** Introduces `PodcastHostProfile`, `AudioOverviewRequest`, and `AudioOverviewArtifactHandle` domain dataclasses in [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py), an `AudioStudioService` orchestration layer in [src/notebooklm/services/audio_studio_service.py](../../../src/notebookbridge/services/audio_studio_service.py), and a Playwright UI trigger adapter method in [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py). Tested strictly via executable Gherkin BDD (`pytest-bdd`).

**Tech Stack:** Python 3.11+, `uv`, `pytest-bdd`, `tenacity`, `playwright`, `ty check`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-10-feat14-1-audio-overview-generation-spec.md](../specs/2026-12-10-feat14-1-audio-overview-generation-spec.md)

## Global Constraints
- **Global BDD & Gherkin Standard:** All test suites must use executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Python Toolchain:** Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- **Quality Gates:** Must pass `pytest`, `ty check`, and `ruff` checks without errors.

## Review Focus
1. **Empty/Whitespace Host Prompts**: Should raise `ValueError` before calling Playwright gateway.
2. **Dynamic Playwright Selector Drift**: Must use multi-locator fallback strategies.
3. **Log Scrubbing**: Focus prompts in debug logs must pass through PII sanitizers.

---

### Task 1: Domain Models for Audio Overview Studio ([src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py))

**Files:**
- Create: [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py)
- Create: [tests/features/layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature)
- Create: [tests/step_defs/test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py)

**Interfaces:**
- Produces: `PodcastHostProfile(focus_prompt: str, tone: str, target_length_minutes: Optional[int], language: str)`
- Produces: `AudioOverviewRequest(notebook_id: str, host_profile: PodcastHostProfile)`
- Produces: `AudioOverviewArtifactHandle(artifact_id: str, notebook_id: str, host_profile: PodcastHostProfile, state: AudioGenerationState)`

- [ ] **Step 1: Create the executable Gherkin feature file [tests/features/layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature)**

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

- [ ] **Step 2: Create the failing `pytest-bdd` step definition test [tests/step_defs/test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py)**

```python
from pytest_bdd import scenarios, given, when, then, parsers
import pytest

scenarios("../features/layer14_1_audio_studio.feature")


@given(
    parsers.parse('a target notebook "{notebook_id}" with consolidated sources in NotebookLM'),
    target_fixture="context",
)
def step_given_notebook(notebook_id: str):
    return {"notebook_id": notebook_id}


@given(
    parsers.parse('a custom podcast host profile with focus prompt "{prompt}" and tone "{tone}"')
)
def step_given_host_profile(context: dict, prompt: str, tone: str):
    from notebooklm.domain.audio_studio import PodcastHostProfile

    context["profile"] = PodcastHostProfile(focus_prompt=prompt, tone=tone)


@when("the system requests Audio Overview generation using the custom host profile")
def step_when_generate_overview(context: dict):
    from notebooklm.services.audio_studio_service import AudioStudioService

    class MockGateway:
        def trigger_audio_overview(self, notebook_id, host_profile):
            from notebooklm.domain.audio_studio import (
                AudioOverviewArtifactHandle,
                AudioGenerationState,
            )

            return AudioOverviewArtifactHandle(
                artifact_id="art-123",
                notebook_id=notebook_id,
                host_profile=host_profile,
                state=AudioGenerationState.IN_PROGRESS,
            )

    service = AudioStudioService(MockGateway())
    context["handle"] = service.generate_overview(context["notebook_id"], context["profile"])


@then("the Playwright gateway applies the host profile prompt and triggers audio generation")
def step_then_gateway_applied(context: dict):
    assert context["handle"].notebook_id == context["notebook_id"]


@then('the audio generation status is tracked as "in_progress" in session checkpointing')
def step_then_status_tracked(context: dict):
    from notebooklm.domain.audio_studio import AudioGenerationState

    assert context["handle"].state == AudioGenerationState.IN_PROGRESS


@then("the generation completes successfully returning an Audio Overview artifact handle")
def step_then_completed_handle(context: dict):
    assert context["handle"].artifact_id == "art-123"
```

- [ ] **Step 3: Run pytest to verify it fails**

Run: `uv run pytest tests/step_defs/test_layer14_1_audio_studio.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'notebooklm.domain.audio_studio'`

- [ ] **Step 4: Implement [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py)**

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

- [ ] **Step 5: Implement [src/notebooklm/services/audio_studio_service.py](../../../src/notebookbridge/services/audio_studio_service.py)**

```python
import logging
from typing import Protocol
from notebooklm.domain.audio_studio import (
    PodcastHostProfile,
    AudioOverviewArtifactHandle,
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
        if not notebook_id or not notebook_id.strip():
            raise ValueError("notebook_id cannot be empty")
        if not host_profile.focus_prompt or not host_profile.focus_prompt.strip():
            raise ValueError("focus_prompt cannot be empty")

        logger.info(
            f"Triggering Audio Overview for notebook {notebook_id} with custom host profile"
        )
        return self._gateway.trigger_audio_overview(notebook_id, host_profile)
```

- [ ] **Step 6: Run verification suite**

Run:
```bash
uv run pytest tests/step_defs/test_layer14_1_audio_studio.py -v
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: PASS all gates.

- [ ] **Step 7: Commit**

```bash
git add src/notebooklm/domain/audio_studio.py src/notebooklm/services/audio_studio_service.py tests/features/layer14_1_audio_studio.feature tests/step_defs/test_layer14_1_audio_studio.py
git commit -m "feat(audio_studio): add domain models, service, and BDD tests for Feature 14.1"
```

---

### Task 2: Playwright Gateway Extension for Audio Studio ([src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py))

**Files:**
- Modify: [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)
- Modify: [tests/step_defs/test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py)

**Interfaces:**
- Consumes: `PodcastHostProfile`, `AudioOverviewArtifactHandle`
- Produces: `PlaywrightGateway.trigger_audio_overview(notebook_id: str, host_profile: PodcastHostProfile) -> AudioOverviewArtifactHandle`

- [ ] **Step 1: Add unit/BDD test step in [tests/step_defs/test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py) to verify PlaywrightGateway method signature**

```python
def test_playwright_gateway_audio_overview_method_exists():
    from notebooklm.adapters.playwright_gateway import PlaywrightGateway

    assert hasattr(PlaywrightGateway, "trigger_audio_overview")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_layer14_1_audio_studio.py -k test_playwright_gateway_audio_overview_method_exists -v`
Expected: FAIL with `AssertionError: hasattr returned False`

- [ ] **Step 3: Implement `trigger_audio_overview` method on `PlaywrightGateway` in [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)**

Add `trigger_audio_overview` method with multi-selector locator fallback and state handle return.

- [ ] **Step 4: Run test suite to verify it passes**

Run:
```bash
uv run pytest tests/step_defs/test_layer14_1_audio_studio.py -v
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: PASS all gates.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/adapters/playwright_gateway.py tests/step_defs/test_layer14_1_audio_studio.py
git commit -m "feat(playwright): implement trigger_audio_overview gateway adapter method for Feature 14.1"
```
