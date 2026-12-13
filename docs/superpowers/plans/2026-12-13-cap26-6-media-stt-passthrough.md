# Feature 26.6: Real `$0.00` Audio/Video STT Fallback & NotebookLM Native Media Passthrough Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminate the placeholder string returned when `stt_engine=None` in `AudioSTTFallbackPipeline`, replacing it with a real `$0.00` local `faster-whisper` transcription adapter plus an optional `$0.00` NotebookLM native media passthrough path via `PlaywrightNotebookLMGateway.upload_media_source()`, raising an actionable `MediaExtractionError` when neither is available.

**Architecture:** Declare optional `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]` in `pyproject.toml` (synced to `uv.lock`); implement `STTEngineProtocol` and `FasterWhisperSTTEngine` in `audio_downloader.py` via `importlib.import_module("faster_whisper")` lazy loading with an injectable `model_factory`; add `upload_media_source()` with `"upload_media"` fallback selectors on `PlaywrightNotebookLMGateway`; branch `AudioSTTFallbackPipeline.process_audio_fallback()` to try cached transcript -> local STT -> pre-download `passthrough_gateway` (without writing `transcript_path`) -> strict `MediaExtractionError`; and wire `"NotebookLM Native Media Passthrough"` in `SourcesDiscoveryWorkspace`.

**Tech Stack:** Python 3.11+, `uv`, `faster-whisper` (optional), `playwright`, `flet>=1.1.4`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)

## Global Constraints

- Exclusive `uv` usage (`uv sync --all-groups`, `uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- Zero paid cloud APIs (`$0.00` Gemini/OpenAI API cost).
- Keep native captions (YouTube captions, Vimeo VTT, Apple Podcast RSS transcript tags) as Tier 1 for multi-target portability (`AnythingLLM`, `LocalRAG`, `Obsidian`).
- Use `importlib.import_module("faster_whisper")` inside `FasterWhisperSTTEngine` so `uv run ty check` and base `uv sync --all-groups` installs succeed without requiring `--extra stt` or bundling Whisper model weights into PyInstaller.
- 100% Gherkin BDD: all new tests live in `tests/features/86_media_stt_google_passthrough.feature` and `tests/step_defs/test_86_media_stt_google_passthrough.py`.

## Review Focus

- `AudioSTTFallbackPipeline.process_audio_fallback()` with `stt_engine=None`, `faster-whisper` unavailable, and `passthrough_gateway=None` must raise `MediaExtractionError` and never return `"[Local STT transcript for ...]"` -> pinned in Task 2.
- `AudioSTTFallbackPipeline.process_audio_fallback()` with `passthrough_gateway` must delegate **before** `_download_audio()` and must NOT write a placeholder string into `transcript_path` on disk -> pinned in Task 2.
- `FasterWhisperSTTEngine.is_available()` when `faster_whisper` is not installed must return `False` cleanly without raising `ImportError` -> pinned in Task 1.
- Existing Scenario 3 in [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) (`when_attempting_audio_download_fallback`) must still pass on environments without `faster-whisper` installed by injecting `MockSTTEngine()` -> pinned in Task 1.
- `PlaywrightNotebookLMGateway.upload_media_source()` with missing selectors must raise `InterfaceDriftError` with `"upload_media"` and scrubbed DOM snapshot -> pinned in Task 2.

---

### Task 1: Story 26.6.1 — Optional `stt` Group & `$0.00` `FasterWhisperSTTEngine` Local Transcription Fallback

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml) & [uv.lock](../../../uv.lock) (add `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]`)
- Modify: [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) (`STTEngineProtocol`, `FasterWhisperSTTEngine`, `_resolve_stt_engine`, strict `_transcribe`)
- Modify: [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) (Scenario 3 pass `stt_engine=MockSTTEngine()`)
- Create: `tests/features/86_media_stt_google_passthrough.feature` (Scenario 1)
- Create: `tests/step_defs/test_86_media_stt_google_passthrough.py` (Scenario 1 bindings)

**Interfaces:**
- Consumes: `AudioSTTFallbackPipeline._download_audio`, `MediaExtractionError`.
- Produces:
  - `STTEngineProtocol` (`def transcribe(self, audio_path: str) -> str | dict[str, Any]: ...`)
  - `FasterWhisperSTTEngine(model_size: str = "base", device: str = "cpu", compute_type: str = "int8", model_factory: Callable[..., Any] | None = None)` with `is_available() -> bool` and `transcribe(self, audio_path: str) -> str`

- [ ] **Step 1: Write failing Scenario 1 in `tests/features/86_media_stt_google_passthrough.feature` and `tests/step_defs/test_86_media_stt_google_passthrough.py`**

Verify:
  - `FasterWhisperSTTEngine(model_factory=...)` transcribes audio segments locally via `AudioSTTFallbackPipeline` without returning bracketed placeholder text and writes the real transcript to `transcript_path`.
  - `FasterWhisperSTTEngine.is_available()` returns `False` cleanly when `faster_whisper` import fails and `True` when `model_factory` is provided or module is importable.
  - `pyproject.toml` declares `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_86_media_stt_google_passthrough.py -k "faster-whisper" -v`
Expected: FAIL (`ImportError: cannot import name 'FasterWhisperSTTEngine'`).

- [ ] **Step 3: Add `[project.optional-dependencies] stt`, implement `FasterWhisperSTTEngine`, and update `test_46_audio_stt_fallback.py`**

1. Add `[project.optional-dependencies]` (`stt = ["faster-whisper>=1.1.0"]`) to [pyproject.toml](../../../pyproject.toml) and run `uv sync --all-groups` so [uv.lock](../../../uv.lock) updates.
2. In [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py):
   - Add `STTEngineProtocol` and `FasterWhisperSTTEngine`: uses `importlib.import_module("faster_whisper")` lazily when `model_factory is None`; `transcribe(audio_path)` iterates `(seg.text for seg in segments)` and returns `" ".join(...).strip()`.
   - Remove the placeholder string fallback `"[Local STT transcript for ...]"` in `_transcribe()`, raising `MediaExtractionError` when no usable engine is provided.
3. Update `when_attempting_audio_download_fallback` in [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) to pass `stt_engine=MockSTTEngine()`.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_86_media_stt_google_passthrough.py tests/step_defs/test_46_audio_stt_fallback.py -v && uv run ty check && uv run ruff check pyproject.toml src/notebookbridge/services/audio_downloader.py tests/step_defs/test_46_audio_stt_fallback.py tests/step_defs/test_86_media_stt_google_passthrough.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock src/notebookbridge/services/audio_downloader.py tests/step_defs/test_46_audio_stt_fallback.py tests/features/86_media_stt_google_passthrough.feature tests/step_defs/test_86_media_stt_google_passthrough.py
git commit -m "feat(cap26.6): add optional stt dependency group and FasterWhisperSTTEngine local fallback"
```

---

### Task 2: Story 26.6.2 — NotebookLM Native Media Passthrough & Actionable Error Reporting

**Files:**
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`"upload_media"` selectors + `upload_media_source`)
- Modify: [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) (`MediaPassthroughGatewayProtocol`, `process_audio_fallback(..., passthrough_gateway=None, notebook_id="default")`, pre-download passthrough ordering, `process_audio_fallback` wrapper)
- Modify: [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) (`_MediaParams.passthrough_enabled`, `_MediaForm.passthrough_enabled`, checkbox `"NotebookLM Native Media Passthrough"`, `_build_media_document`)
- Modify: `tests/features/86_media_stt_google_passthrough.feature` (Scenarios 2 & 3)
- Modify: `tests/step_defs/test_86_media_stt_google_passthrough.py` (Scenarios 2 & 3 bindings + `Review Focus` checks)

**Interfaces:**
- Consumes: `PlaywrightNotebookLMGateway._resolve_selector`, `PlaywrightNotebookLMGateway._get_page`.
- Produces:
  - `PlaywrightNotebookLMGateway.upload_media_source(self, notebook_id: str, media_url: str, *, title: str = "") -> str`
  - `AudioSTTFallbackPipeline.process_audio_fallback(self, media_url: str, downloads_dir: str | pathlib.Path, stt_engine: object | None = None, *, passthrough_gateway: MediaPassthroughGatewayProtocol | None = None, notebook_id: str = "default") -> AudioFallbackResult`

- [ ] **Step 1: Append Scenarios 2 & 3 to `tests/features/86_media_stt_google_passthrough.feature` and bindings in `tests/step_defs/test_86_media_stt_google_passthrough.py`**

Verify:
  - When `stt_engine=None`, `FasterWhisperSTTEngine.is_available()` is `False`, and `passthrough_gateway` is supplied, `process_audio_fallback()` delegates to `passthrough_gateway.upload_media_source(...)` **without** invoking `_download_audio()` and **without** writing a placeholder file at `transcript_path` (returning `status="passthrough_notebooklm"`).
  - `PlaywrightNotebookLMGateway.upload_media_source()` resolves `"upload_media"` fallback selectors or raises `InterfaceDriftError` when missing.
  - When both local STT and `passthrough_gateway` are unavailable, `process_audio_fallback()` raises `MediaExtractionError` naming `faster-whisper` and NotebookLM passthrough.
  - `SourcesDiscoveryWorkspace` renders `"NotebookLM Native Media Passthrough"` checkbox and passes `passthrough_gateway=getattr(self.app, "_target_gateway", None)` when checked.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_86_media_stt_google_passthrough.py -v`
Expected: FAIL (`upload_media_source` missing / placeholder string returned instead of `MediaExtractionError`).

- [ ] **Step 3: Implement `upload_media_source()`, pre-download passthrough ordering, strict `MediaExtractionError`, and GUI checkbox**

1. Add `"upload_media"` selectors and `upload_media_source(self, notebook_id: str, media_url: str, *, title: str = "") -> str` in [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py).
2. Update `AudioSTTFallbackPipeline.process_audio_fallback()` and top-level `process_audio_fallback()` in [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py):
   - 1) Return cached transcript if `transcript_path.exists()` and non-empty.
   - 2) Resolve local STT engine (`stt_engine` or `self.stt_engine`, or `FasterWhisperSTTEngine()` if `is_available()`). If present, download & transcribe.
   - 3) Else if `passthrough_gateway` has `upload_media_source`, call it **before** `_download_audio()`, returning `AudioFallbackResult(audio_path="", transcript_path="", transcript=f"[Delegated to NotebookLM native media transcription ({remote_id}): {media_url}]", cached=False, status="passthrough_notebooklm")`.
   - 4) Else raise `MediaExtractionError("No local STT engine (install 'faster-whisper') and no NotebookLM passthrough gateway configured.")`.
3. Add `"NotebookLM Native Media Passthrough"` checkbox & `_MediaParams.passthrough_enabled` wiring in [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py).

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_86_media_stt_google_passthrough.py tests/step_defs/test_46_audio_stt_fallback.py tests/step_defs/test_76_gui_sources_discovery_media.py -v && uv run ty check && uv run ruff check .`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/services/audio_downloader.py src/notebookbridge/gui/workspaces/sources_discovery.py tests/features/86_media_stt_google_passthrough.feature tests/step_defs/test_86_media_stt_google_passthrough.py
git commit -m "feat(cap26.6): add NotebookLM native media passthrough and actionable STT error reporting"
```
