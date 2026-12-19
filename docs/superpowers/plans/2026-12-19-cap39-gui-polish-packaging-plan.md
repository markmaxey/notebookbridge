# Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver `v3.11.0` `--onedir` desktop packages with lazy CLI/GUI imports and system-browser JIT auth, single-select Screen 1 source gathering (OneDrive placeholders, auto-OCR PDFs, unselected nested Depth-0 bookmarks, background `URL` crawls), zero-key media browse + 4-tier Google-preferred `MediaTranscriptionWaterfall`, origin-grouped virtualized staged tree + unified modals + all-5-view polish + `Help`, and full [Playwright](https://playwright.dev)/CLI/AST/clean-room QA gates.

**Architecture:** Domain models/exceptions (`src/notebookbridge/domain/`) remain pure stdlib with typed `ContextMetadata` provenance fields and `BrowserRuntimeMissingError`/`NetworkError`. Headless services (`browser_runtime.py`, `media_discovery.py`, `transcription_waterfall.py`, `cloud_placeholders.py`) keep all I/O and waterfall logic decoupled from CLI and Flet `1.1.4` passive views, while `NotebookBridgeUniversalApp` centralizes `open_dialog`/`close_dialog` (`ESC`/overlay cleanup), `FilePicker`, and `PipelineCoordinator.run_background_task` locks.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4` (`flet-desktop`, `flet-web`), `playwright`, `pyinstaller` (`--onedir`), `platformdirs`, `pdfplumber`, `pytesseract`, `faster-whisper` (optional `[stt]`), `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-19-cap39-gui-polish-packaging-spec.md](../specs/2026-12-19-cap39-gui-polish-packaging-spec.md)

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Task 1 (Story 39.0): Domain Models, Exceptions, AppConfig & Secret Redaction](#task-1-story-390-domain-models-exceptions-appconfig--secret-redaction)
- [Task 2 (Story 39.1a): BrowserRuntimeResolver, Auth/Gateway/Cloud Wiring & Lazy Imports](#task-2-story-391a-browserruntimeresolver-authgatewaycloud-wiring--lazy-imports)
- [Task 3 (Story 39.1b): --onedir PyInstaller Bundle, DesktopInstaller Rebrand & CI/Release Workflows](#task-3-story-391b---onedir-pyinstaller-bundle-desktopinstaller-rebrand--cirelease-workflows)
- [Task 4 (Story 39.2a): OneDrive Cloud Placeholders & PDF Auto-OCR Fallback](#task-4-story-392a-onedrive-cloud-placeholders--pdf-auto-ocr-fallback)
- [Task 5 (Story 39.2b): Background URL CrawlReport & Nested Unselected Depth-0 Bookmarks](#task-5-story-392b-background-url-crawlreport--nested-unselected-depth-0-bookmarks)
- [Task 6 (Story 39.3a): Zero-Key MediaDiscoveryService, Playlist Expansion & YouTube Caption Parsing](#task-6-story-393a-zero-key-mediadiscoveryservice-playlist-expansion--youtube-caption-parsing)
- [Task 7 (Story 39.3b): 4-Tier Google-Preferred MediaTranscriptionWaterfall & JIT Fallback Notices](#task-7-story-393b-4-tier-google-preferred-mediatranscriptionwaterfall--jit-fallback-notices)
- [Task 8 (Story 39.4a): Centralized Dialogs, Scrollbar Normalization & Origin-Grouped Virtualized Screen 1](#task-8-story-394a-centralized-dialogs-scrollbar-normalization--origin-grouped-virtualized-screen-1)
- [Task 9 (Story 39.4b): Step 2 Multi-Bundle 1..N Reader, Step 3 Guards, All-View Polish & HelpLinker](#task-9-story-394b-step-2-multi-bundle-1n-reader-step-3-guards-all-view-polish--helplinker)
- [Task 10 (Story 39.5a): Static UX/Flet/Import AST Gate & Existing BDD Test Synchronization](#task-10-story-395a-static-uxfletimport-ast-gate--existing-bdd-test-synchronization)
- [Task 11 (Story 39.5b): Cold-Start Playwright E2E, 8-Boundary Fault Matrix, CLI Parity & Clean-Room Smoke](#task-11-story-395b-cold-start-playwright-e2e-8-boundary-fault-matrix-cli-parity--clean-room-smoke)

---

## Global Constraints

- Use `uv` exclusively (`uv run pytest`, `uv run ty check src`, `uv run ruff check .`, `uv run ruff format --check .`); Python `3.11+`; ASCII-only stdout in `src/` and `scripts/` (`cp1252` parity).
- 100% Gherkin BDD: every test binds via `@scenario` / `scenarios` in `tests/step_defs/<domain>/test_<topic>.py` (or `tests/e2e/`) to `tests/features/<domain>/*.feature`; zero standalone `def test_*` functions.
- Determinism & [Flet](https://flet.dev) `1.1.4`: zero `time.sleep(...)` or `wait_for_timeout(...)`; run `uv run pytest -p randomly --count=5 <touched_tests>`; zero `expand=True` inside scrollable `Column` or `Row(wrap=True)`; `scroll=ft.ScrollMode.ALWAYS` on scrollable panes (`ListView`/`Column`); `ProgressBar(value=0.0, visible=False)` on idle/error/completion.
- Run `./scripts/validate_all.sh` and `uv run python scripts/verify_docs_integrity.py` before committing.

## Review Focus

- **Corrupted / empty `config.json` or legacy `~/.notebookbridge` values for `whisper_model_size`:** `AppConfig.from_dict()` must normalize invalid sizes (`"huge"`, `None`) to `"base"` without crashing, and `DiagnosticExporter` must scrub `gemini_api_key` from bug reports (pinned in Task 1).
- **Double `ESC` / scrim dismissal race on stacked or confirmation modals:** `NotebookBridgeUniversalApp.close_dialog()` must guard against re-entrancy (`_closing_dialogs`) so `page.pop_dialog()` never pops an unrelated underlying dialog and leaves `0` overlays (pinned in Task 8).
- **Windows vs POSIX `--onedir` executable paths and non-ASCII `cp1252` stdout:** `package-smoke` and `BrowserRuntimeResolver` must resolve `./dist/notebookbridge/notebookbridge` vs `dist\notebookbridge\notebookbridge.exe` and handle missing Edge/Chrome without `_MEIPASS` exceptions (pinned in Tasks 2 & 3).
- **Mixed scanned + text PDFs and partially hydrated OneDrive folders:** `PDFParser` must fall back to OCR only when extracted text is empty and preserve `ContextMetadata` fields via `dataclasses.replace`; folder scans must stage hydrated files while listing un-hydrated placeholders cleanly without staging 0-byte payloads (pinned in Task 4).
- **Non-TTY CLI invocations (`notebookbridge consolidate` / `pull` in CI/cron) lacking NotebookLM auth:** CLI must fail fast with exit code `1` and `[ERROR]` + `[NEXT STEP] Run 'notebookbridge auth' ...` instead of blocking on `input()` (pinned in Task 2).

---

## Parallel Execution & Isolation Matrix

| Unit / Story | Feature(s) | Execution Mode | Disjoint File Scope / Dependencies |
| :--- | :--- | :--- | :--- |
| **Task 1 (Story 39.0)** | Foundation | **Sequential (Wave 1)** | `domain/models.py`, `domain/exceptions.py`, `gui/config.py`, `utils/diagnostics.py` — foundation imported by Waves 2–4 |
| **Task 2 (Story 39.1a)** | 39.1 | **Parallel across worktrees (Wave 2)** | `services/browser_runtime.py`, `auth_sessions.py`, `playwright_gateway.py`, `cloud_storage.py`, `cli/__init__.py` |
| **Task 3 (Story 39.1b)** | 39.1 | **Parallel within worktree / disjoint (Wave 2)** | `packaging/notebookbridge.spec`, `gui/desktop_installer.py`, `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
| **Task 4 (Story 39.2a)** | 39.2 | **Parallel across worktrees (Wave 2)** | `utils/cloud_placeholders.py`, `extractors/parsers.py` |
| **Task 5 (Story 39.2b)** | 39.2 | **Parallel across worktrees (Wave 2)** | `extractors/recursive_url_crawler.py`, `gui/bookmark_wizard.py` |
| **Task 6 (Story 39.3a)** | 39.3 | **Parallel across worktrees (Wave 2)** | `services/media_discovery.py`, `extractors/media.py` |
| **Task 7 (Story 39.3b)** | 39.3 | **Sequential after Tasks 1, 2, 6 (Wave 3)** | `services/transcription_waterfall.py`, `gui/state.py` (`FriendlyErrorTranslator`) |
| **Task 8 (Story 39.4a)** | 39.4 | **Sequential after Tasks 1–7 (Wave 3)** | `gui/universal_app.py`, `gui/views/add_sync_wizard.py` (Screen 1, dialogs, origin tree, preview) |
| **Task 9 (Story 39.4b)** | 39.4 | **Sequential after Task 8 (Wave 4)** | `gui/views/add_sync_wizard.py` (Steps 2–3), `source_library.py`, `compact_notebook.py`, `merge_notebooks.py`, `settings_tools.py`, `import_export.py`, `help_linker.py` |
| **Task 10 (Story 39.5a)** | 39.5 | **Sequential after Task 9 (Wave 5)** | `scripts/audit_ux_patterns.py`, `scripts/validate_all.sh`, impacted `tests/step_defs/` |
| **Task 11 (Story 39.5b)** | 39.5 | **Sequential after Task 10 (Wave 5)** | `tests/e2e/gui/flet_helpers.py`, `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py`, impacted `tests/e2e/gui/`, `1280x720` visual QA |

---

### Task 1 (Story 39.0): Domain Models, Exceptions, AppConfig & Secret Redaction

**Files:**
- Modify: `src/notebookbridge/domain/models.py` (`ContextMetadata`)
- Modify: `src/notebookbridge/domain/exceptions.py` (`BrowserRuntimeMissingError`, `NetworkError`)
- Modify: `src/notebookbridge/gui/config.py` (`AppConfig`)
- Modify: `src/notebookbridge/utils/diagnostics.py` (`sanitize_pii` / `DiagnosticExporter`)
- Test: `tests/step_defs/core_domain/test_domain_models.py`, `tests/step_defs/setup_presets/test_gui_storage_config.py`

**Interfaces:**
- Produces:
  - `ContextMetadata`: `origin_group: str = ""`, `ocr_applied: bool = False`, `transcription_tier: str = ""`, `jit_fallback_notice: str = ""`
  - `BrowserRuntimeMissingError(DomainError)` with `browsers_dir: Path`
  - `NetworkError(DomainError)`
  - `AppConfig`: `gemini_api_key: str = ""`, `whisper_model_size: Literal["base", "small", "medium"] = "base"`

- [ ] **Step 1: Add failing `@scenario` tests for `ContextMetadata` defaults, `BrowserRuntimeMissingError`, `NetworkError`, `AppConfig.from_dict` whisper/gemini normalization, and `gemini_api_key` redaction**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/core_domain/test_domain_models.py tests/step_defs/setup_presets/test_gui_storage_config.py -v` -> verify FAIL**
- [ ] **Step 3: Implement typed fields on `ContextMetadata`, `BrowserRuntimeMissingError`/`NetworkError` in `exceptions.py`, `AppConfig` validation (`"base"` fallback), and `sanitize_pii` redaction for `gemini_api_key`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_domain_models.py tests/step_defs/setup_presets/test_gui_storage_config.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit foundation changes**

---

### Task 2 (Story 39.1a): BrowserRuntimeResolver, Auth/Gateway/Cloud Wiring & Lazy Imports

**Files:**
- Create: `src/notebookbridge/services/browser_runtime.py`
- Modify: `src/notebookbridge/services/auth_sessions.py`
- Modify: `src/notebookbridge/adapters/playwright_gateway.py`
- Modify: `src/notebookbridge/adapters/cloud_storage.py`
- Modify: `src/notebookbridge/cli/__init__.py`
- Create: `tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py` (bound to `tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature`)

**Interfaces:**
- Consumes: `BrowserRuntimeMissingError` (Task 1)
- Produces:
  - `@dataclass(frozen=True) class BrowserChannelCandidate(channel: str | None, executable_path: Path | None, source: Literal["system_edge", "system_chrome", "playwright_cache"])`
  - `BrowserRuntimeResolver.resolve_browsers_dir() -> Path`
  - `BrowserRuntimeResolver.detect_available_runtime() -> BrowserChannelCandidate | None`
  - `BrowserRuntimeResolver.install_playwright_chromium(self, progress_callback: Callable[[str], None] | None = None) -> Path`
  - `BrowserRuntimeResolver.launch_persistent_context(self, playwright_obj: Any, user_data_dir: Path, *, headless: bool, timeout_ms: int = 30_000, args: list[str] | None = None) -> BrowserContext`
  - CLI `--ingestion-mode` (`full_sync`, `incremental`, `dry_run`), lazy subcommand imports, TTY JIT prompt + non-TTY fail-fast

- [ ] **Step 1: Create `test_fast_installer_and_system_browser_auth.py` `@scenario` bindings for Scenario 2 (`BrowserRuntimeResolver` Edge/Chrome channel order, `platformdirs` fallback, non-`_MEIPASS` path, cancel notice) + CLI lazy-import/TTY fail-fast steps**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py -v` -> verify FAIL**
- [ ] **Step 3: Implement `browser_runtime.py`, wire `BrowserRuntimeResolver` into `auth_sessions.py`, `playwright_gateway.py`, and `cloud_storage.py`, defer heavy top-level imports in `cli/__init__.py`, and add `--ingestion-mode` + TTY/non-TTY auth guard**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py tests/step_defs/core_domain/test_cli_dispatcher.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 2**

---

### Task 3 (Story 39.1b): --onedir PyInstaller Bundle, DesktopInstaller Rebrand & CI/Release Workflows

**Files:**
- Modify: `packaging/notebookbridge.spec`
- Modify: `src/notebookbridge/gui/desktop_installer.py`
- Modify: `.github/workflows/ci.yml`
- Modify: `.github/workflows/release.yml`
- Modify: `tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py`, `tests/step_defs/packaging_ci/test_desktop_installer.py`, `tests/step_defs/packaging_ci/test_ci_pyinstaller.py`

**Interfaces:**
- Produces: `--onedir` `COLLECT(name="notebookbridge")` bundling `("docs/*.md", "docs")` + dotted `hiddenimports`, rebranded `DmgConfig`/`DesktopInstallerGenerator` (`"NotebookBridge Desktop"`, `"NotebookBridge.app"`, `"notebookbridge-gui.exe"`, WiX `<ComponentGroup>`), clean-room `package-smoke` (`./dist/notebookbridge/notebookbridge` / `dist\notebookbridge\notebookbridge.exe`), and optional `WINDOWS_SIGNING_CERT_B64` / `APPLE_DEVELOPER_ID` hooks

- [ ] **Step 1: Add Scenario 1 (`--onedir` spec assertions, `--help < 1.5s`, `gui --smoke-check < 3.0s`, `HelpLinker` bundled `docs/`, rebranded installer outputs) in `test_fast_installer_and_system_browser_auth.py` and update `test_desktop_installer.py`**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py tests/step_defs/packaging_ci/test_desktop_installer.py -v` -> verify FAIL**
- [ ] **Step 3: Update `packaging/notebookbridge.spec`, `desktop_installer.py`, `.github/workflows/ci.yml`, and `.github/workflows/release.yml`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_fast_installer_and_system_browser_auth.py tests/step_defs/packaging_ci/test_desktop_installer.py tests/step_defs/packaging_ci/test_ci_pyinstaller.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 3**

---

### Task 4 (Story 39.2a): OneDrive Cloud Placeholders & PDF Auto-OCR Fallback

**Files:**
- Create: `src/notebookbridge/utils/cloud_placeholders.py`
- Modify: `src/notebookbridge/extractors/parsers.py` (`PDFParser.__init__`, `PDFParser.parse`)
- Create: `tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py` (Scenario 1 steps)

**Interfaces:**
- Consumes: `ContextMetadata` (Task 1), `OCREngineAdapter.extract_text(image: bytes | Path)`
- Produces:
  - `is_cloud_only_placeholder(path: Path) -> bool`
  - `hydrate_cloud_placeholder(path: Path, timeout_seconds: float = 15.0) -> bool`
  - `@dataclass(frozen=True) class FolderScanResult(candidates: list[dict[str, Any]], skipped_placeholders: list[Path])`
  - `PDFParser.__init__(self, ocr_adapter: OCREngineAdapter | None = None, enable_ocr_fallback: bool = True)` using `dataclasses.replace` and PNG `io.BytesIO` bytes -> `ocr_adapter.extract_text(image_bytes)`

- [ ] **Step 1: Create `test_wizard_source_gathering_and_crawls.py` `@scenario` binding for Scenario 1 (0-text scanned PDF OCR fallback + `ocr_applied=True` + OneDrive placeholder skip warning & hydration retry)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py -v` -> verify FAIL**
- [ ] **Step 3: Implement `cloud_placeholders.py` and `PDFParser` OCR fallback + `dataclasses.replace` metadata preservation**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py tests/step_defs/sources_discovery/test_composite_pdf_parsers.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 4**

---

### Task 5 (Story 39.2b): Background URL CrawlReport & Nested Unselected Depth-0 Bookmarks

**Files:**
- Modify: `src/notebookbridge/extractors/recursive_url_crawler.py`
- Modify: `src/notebookbridge/gui/bookmark_wizard.py`
- Modify: `src/notebookbridge/cli/__init__.py` (`_load_selected_bookmarks` passing `default_selected=True`)
- Modify: `tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py` (Scenarios 2 & 3)

**Interfaces:**
- Consumes: `NetworkError`, `ValidationError` (Task 1)
- Produces:
  - `SupportsIsSet` `Protocol`, `@dataclass(frozen=True) class CrawlErrorRecord(url: str, status_code: int | None, reason: Literal["dns", "http_status", "robots_disallowed", "timeout", "transport"], message: str)`, `CrawlOutcome(documents, failures, cancelled)`
  - `RecursiveUrlCrawler.crawl_with_report(..., cancel_event: SupportsIsSet | None = None, progress_callback: Callable[[int, str], None] | None = None, raise_on_empty_failure: bool = False) -> CrawlOutcome` (preserving `crawl()` for existing callers)
  - `load_bookmark_checklist(source, *, default_selected: bool = False)` + slash-delimited nested `folder_path` + recursive `toggle_folder()`

- [ ] **Step 1: Add Scenarios 2 & 3 steps in `test_wizard_source_gathering_and_crawls.py` (DNS/`403`/`404`/`429`/`500`/`robots.txt` errors, `Cancel` event, unselected nested HTML/JSON bookmarks, recursive `toggle_folder`, CLI `default_selected=True` parity)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py -v` -> verify FAIL**
- [ ] **Step 3: Implement `crawl_with_report`/`CrawlOutcome` and nested unselected bookmarks + `cli/__init__.py:_load_selected_bookmarks` `default_selected=True`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_wizard_source_gathering_and_crawls.py tests/step_defs/sources_discovery/test_recursive_url_crawler.py tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 5**

---

### Task 6 (Story 39.3a): Zero-Key MediaDiscoveryService, Playlist Expansion & YouTube Caption Parsing

**Files:**
- Create: `src/notebookbridge/services/media_discovery.py`
- Modify: `src/notebookbridge/extractors/media.py` (`extract_youtube_transcript` `"captionTracks"` JSON / timedtext XML/VTT)
- Create: `tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py` (Scenario 1)

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class MediaDiscoveryItem(item_id: str, title: str, url: str, source_type: Literal["youtube", "vimeo", "podcast"], duration_label: str, published_at: str, description: str, thumbnail_url: str = "", enclosure_url: str = "")`
  - `MediaDiscoveryService.search_public_media(query: str, *, platform: Literal["all", "youtube", "vimeo", "podcast"] = "all", max_results: int = 10, fetcher: Callable[[str], str] | None = None) -> list[MediaDiscoveryItem]`
  - `MediaDiscoveryService.expand_playlist_or_feed(url: str, *, max_items: int | None = None, fetcher: Callable[[str], str] | None = None) -> list[MediaDiscoveryItem]`

- [ ] **Step 1: Bind Scenario 1 in `test_media_browse_and_transcription_waterfall.py` (zero-key YouTube/Vimeo/iTunes/RSS search, playlist expansion 1:1 per video, real YouTube `"captionTracks"` parsing)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py -v` -> verify FAIL**
- [ ] **Step 3: Implement `media_discovery.py` and YouTube `"captionTracks"` parsing in `extractors/media.py`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py tests/step_defs/sources_discovery/test_multi_platform_media_scraper.py tests/step_defs/audio_studio/test_media_transcripts.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 6**

---

### Task 7 (Story 39.3b): 4-Tier Google-Preferred MediaTranscriptionWaterfall & JIT Fallback Notices

**Files:**
- Create: `src/notebookbridge/services/transcription_waterfall.py`
- Modify: `src/notebookbridge/gui/state.py` (`FriendlyErrorTranslator` entries for `NetworkError`, `BrowserRuntimeMissingError`, `MediaExtractionError`)
- Modify: `tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py` (Scenario 2)

**Interfaces:**
- Consumes: `AppConfig` (Task 1), `AuthSessionManager` (Task 2), `MediaTranscriptExtractor` (Task 6), `FasterWhisperSTTEngine`, `MediaExtractionError` (`audio_downloader.py`)
- Produces:
  - `TranscriptionTier(StrEnum)` (`NATIVE_CAPTIONS`, `GEMINI_API`, `JIT_NOTEBOOKLM`, `LOCAL_FASTER_WHISPER`, `UNAVAILABLE`)
  - `TranscriptionWaterfallResult(title, description, transcript, tier_used, jit_fallback_notice, markdown_body)`
  - `MediaTranscriptionWaterfall.transcribe(self, url: str, *, title: str = "", description: str = "", allow_jit_auth: bool = True, fetcher: Callable[[str], str] | None = None) -> TranscriptionWaterfallResult`

- [ ] **Step 1: Bind Scenario 2 in `test_media_browse_and_transcription_waterfall.py` (4-tier waterfall ordering, `## Description` + `## Transcript` formatting, `jit_fallback_notice` when Tier 3 skipped, `MediaExtractionError` when `stt` absent)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py -v` -> verify FAIL**
- [ ] **Step 3: Implement `transcription_waterfall.py` and `FriendlyErrorTranslator` catalog additions in `gui/state.py`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/audio_studio/test_media_browse_and_transcription_waterfall.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 7**

---

### Task 8 (Story 39.4a): Centralized Dialogs, Scrollbar Normalization & Origin-Grouped Virtualized Screen 1

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py` (lazy imports, `open_dialog`/`close_dialog` with chained `on_dismiss` & re-entrancy guard, `Help` rename, `(i)` icons)
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py` (single-select wrapped source pills, remove `Scan Path` / `Respect robots.txt` / `_media_stt_chk`, auto-scan + OneDrive retry banner, background `URL` crawl progress + `Cancel`, hierarchical Depth-0 bookmarks, zero-key media search/waterfall, `Discover Similar` preview checklist, collapsible `origin_group` tree + `ft.ListView(height=360, scroll=ft.ScrollMode.ALWAYS)` + Content Preview + `Next: Clean & Inspect` empty guard)
- Create: `tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py` (Scenario 1 Screen 1 + modal checks)

**Interfaces:**
- Consumes: Tasks 1–7 services
- Produces: `NotebookBridgeUniversalApp.open_dialog(dlg, *, modal: bool = False, on_dismiss: ...)` / `close_dialog(dlg)`, `AddSyncWizardView` single-select Screen 1 & `1,000`-item `< 1.0s` origin tree

- [ ] **Step 1: Create `test_gui_staged_tree_and_all_view_polish.py` Scenario 1 steps (1,000-item render/filter `< 1.0s`, collapsed groups `> 20`, Content Preview click, `Done`/`Cancel`/`ESC` `0` overlays)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py -v` -> verify FAIL**
- [ ] **Step 3: Implement centralized `open_dialog`/`close_dialog`, lazy `universal_app.py` imports, and Screen 1 single-select + waterfall + origin tree in `add_sync_wizard.py`**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 8**

---

### Task 9 (Story 39.4b): Step 2 Multi-Bundle 1..N Reader, Step 3 Guards, All-View Polish & HelpLinker

**Files:**
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py` (remove `_source_lib_always_chk` & `_sync_mode_dropdown` from Step 2; collapsible `Verification & Bundle Metrics`; `Bundle 1..N` reader; Step 2 `>50` amber advisory; Step 3 `Ingestion Mode` + NotebookLM `>50` inline warning & confirm; JIT sign-in prompt)
- Modify: `src/notebookbridge/gui/views/source_library.py` (`Stage Selected Sources`, plain-English bundle delete wording, `ListView`/virtualized list, `open_dialog`/`close_dialog`, `ScrollMode.ALWAYS`, in-flight locks, `FriendlyErrorTranslator`)
- Modify: `src/notebookbridge/gui/views/compact_notebook.py` (`ScrollMode.ALWAYS`, in-flight locks, `open_dialog`/`close_dialog`, JIT prompt, `FriendlyErrorTranslator`)
- Modify: `src/notebookbridge/gui/views/merge_notebooks.py` (`"Preview Merge Plan (No Changes Saved)"`, `ScrollMode.ALWAYS`, in-flight locks, `open_dialog`/`close_dialog`, `FriendlyErrorTranslator`)
- Modify: `src/notebookbridge/gui/views/settings_tools.py` (`Whisper Model Size`, optional `Google AI Studio API Key`, route `_open_file_picker` through `app.pick_directory()`, `open_dialog`/`close_dialog`, zero bare `except Exception: pass`)
- Modify: `src/notebookbridge/gui/views/import_export.py` (re-export canonical `WIZARD_SOURCE_TYPES`)
- Modify: `src/notebookbridge/gui/help_linker.py` (primary targets -> `HELP_GUI.md`, `NamedTemporaryFile` per TD-033, `(i)` icon topics)
- Modify: `src/notebookbridge/services/auth_sessions.py` (background dispatch compatibility for `_execute_signin_flow`)
- Modify: `tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py` (Scenario 2)

- [ ] **Step 1: Add Scenario 2 steps in `test_gui_staged_tree_and_all_view_polish.py` (empty/in-flight button guards, JIT notebook picker, `FriendlyErrorTranslator` across all 5 views, `Help`/`(i)` resolving `docs/HELP_GUI.md`)**
- [ ] **Step 2: Run `uv run pytest tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py -v` -> verify FAIL**
- [ ] **Step 3: Implement Step 2/3 cleanup, 5-view polish, `HelpLinker` updates, and `import_export.py` alignment**
- [ ] **Step 4: Run `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py` + `uv run ty check src` -> verify PASS**
- [ ] **Step 5: Commit Task 9**

---

### Task 10 (Story 39.5a): Static UX/Flet/Import AST Gate & Existing BDD Test Synchronization

**Files:**
- Create: `scripts/audit_ux_patterns.py`
- Modify: `scripts/validate_all.sh`
- Modify: impacted `tests/step_defs/` & `tests/features/` files identified in Goldfish `EXISTING_TEST_IMPACT`:
  - `tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py` (`default_selected=True` / GUI `default_selected=False`)
  - `tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py` (`Consolidation Mode` -> `Ingestion Mode`, `Add to Wizard` -> `Stage Selected Sources`)
  - `tests/step_defs/setup_presets/test_gui_state_pipeline.py`, `tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py`, `tests/step_defs/sources_discovery/test_gui_sources_discovery_media.py`, `tests/step_defs/audio_studio/test_media_stt_google_passthrough.py`, `tests/step_defs/e2e/test_wizard_navigation_and_scroll.py`
  - `tests/step_defs/sources_discovery/test_multi_platform_media_scraper.py`, `tests/step_defs/audio_studio/test_media_transcripts.py`, `tests/step_defs/e2e/test_uc_import_process_export_e2e.py`, `tests/fixtures/workspaces_compat/sources_discovery.py`, `tests/fixtures/workspaces_compat/process_targets.py`
  - `tests/step_defs/packaging_ci/test_docs_guides_and_real_e2e.py`, `tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py`, `tests/features/packaging_ci/use_case_docs_and_diagrams.feature` (`Help` + `HELP_GUI.md` + `ADR 0009` status)

- [ ] **Step 1: Implement `scripts/audit_ux_patterns.py` enforcing all 6 AST/regex rules (no bare `except Exception: pass`, no `overlay.append`/`show_dialog` outside `universal_app.py`, no unvirtualized item `Column`s or `expand=True` in scrollable/wrapped containers, zero banned legacy UI strings, zero heavy top-level imports in `cli/__init__.py` & `universal_app.py`, zero `time.sleep`/`wait_for_timeout` in `tests/e2e/gui/`) and wire into `scripts/validate_all.sh`**
- [ ] **Step 2: Synchronize impacted `tests/step_defs/` and `tests/fixtures/` assertions with Capability 39 UI labels, `HelpLinker` primary `HELP_GUI.md` targets, and real YouTube caption extraction**
- [ ] **Step 3: Run `uv run python scripts/audit_ux_patterns.py` + `uv run pytest -q --tb=short --no-cov` -> verify 100% PASS**
- [ ] **Step 4: Commit Task 10**

---

### Task 11 (Story 39.5b): Cold-Start Playwright E2E, 8-Boundary Fault Matrix, CLI Parity & Clean-Room Smoke

**Files:**
- Modify: `tests/e2e/gui/flet_helpers.py` (retire `"Import, Process & Export"` / `"Scan Path"` assumptions)
- Modify: `tests/e2e/gui/test_uc_gui_playwright_e2e.py`, `tests/e2e/gui/test_gui_playwright_browser_e2e.py`, `tests/e2e/gui/test_gui_full_matrix_e2e.py`
- Create: `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py` (bound via `@scenario` to `tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature`)
- Update: `docs/adr/0009-wsjf-feature-prioritization-matrix.md` & `tests/features/README.md` (mark Features `39.1`–`39.5` Implemented once verified)

- [ ] **Step 1: Update `flet_helpers.py` and existing `tests/e2e/gui/` suites; create `test_gui_cold_start_and_faults_e2e.py` bound via `@scenario` covering zero-`config.json` cold-start across Views 1–5, all 8 external-boundary faults, `0` leaked overlays on `Done`/`Cancel`/`ESC`, `1,000`-item `< 1.0s` budget, CLI parity + `--help < 1.5s` / `gui --smoke-check < 3.0s`, and `1280x720` Light & Dark screenshots**
- [ ] **Step 2: Run `uv run pytest -p randomly --count=5 tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py -m gui_e2e` and inspect captured `1280x720` Light/Dark screenshots (`read` on image paths)**
- [ ] **Step 3: Run full validation gate `./scripts/validate_all.sh` + `uv run pytest -p randomly --count=5 <all touched step_defs>`**
- [ ] **Step 4: Commit Task 11, verify `git status` clean, and proceed to CI verify & branch completion**
