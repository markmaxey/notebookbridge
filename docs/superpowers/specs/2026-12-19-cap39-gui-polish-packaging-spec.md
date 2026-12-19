# Technical Design Specification: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA (Capability 39)

**Author:** Mark Maxey & OpenCode Agent
**Date:** 2026-12-19
**Branch:** `docs/cap39-review`
**Target Release:** `v3.11.0`
**Related ADRs:** [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 17](../../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md)
**Use Cases:** [.scratch/use-cases-cap39-gui-polish-packaging.md](../../../.scratch/use-cases-cap39-gui-polish-packaging.md)
**Pre-Mortem Audit:** [2026-12-19-cap39-pre-mortem-audit.md](2026-12-19-cap39-pre-mortem-audit.md)

---

## Table of Contents

- [1. Overview, Problem Statement & Non-Goals](#1-overview-problem-statement--non-goals)
  - [Problem Statement](#problem-statement)
  - [Goals](#goals)
  - [Non-Goals](#non-goals)
  - [Pre-Mortem Hardening Traceability](#pre-mortem-hardening-traceability)
  - [Global Toolchain & Architectural Constraints](#global-toolchain--architectural-constraints)
- [2. Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA](#2-capability-39-fast-installer-packaging-non-technical-wizard-ux-jit-transcription-waterfall--behavioral-gui-qa)
  - [Feature 39.1: Fast --onedir Installers, Lazy Imports & System-Browser JIT Auth](#feature-391-fast---onedir-installers-lazy-imports--system-browser-jit-auth)
  - [Feature 39.2: Single-Select Source Gathering, OneDrive/OCR Parsing, Bookmarks & Background URL Crawls](#feature-392-single-select-source-gathering-onedriveocr-parsing-bookmarks--background-url-crawls)
  - [Feature 39.3: Zero-Key Media Browse, Playlist Expansion & Google-Preferred Transcription Waterfall](#feature-393-zero-key-media-browse-playlist-expansion--google-preferred-transcription-waterfall)
  - [Feature 39.4: Origin-Tree Preview, Unified Modal/State Polish, Step 2/All-View UX & Help](#feature-394-origin-tree-preview-unified-modalstate-polish-step-2all-view-ux--help)
  - [Feature 39.5: Click-Every-Action GUI/CLI Parity, Frozen-Binary Probe & AI Visual QA Gate](#feature-395-click-every-action-guicli-parity-frozen-binary-probe--ai-visual-qa-gate)
- [3. Alternatives Considered](#3-alternatives-considered)
- [4. Module, Documentation & Test Matrix](#4-module-documentation--test-matrix)

---

## 1. Overview, Problem Statement & Non-Goals

### Problem Statement

End-to-end UX, packaging, and behavioral inspection of `v3.10.0` (Capabilities `36`–`38`) revealed five structural gaps preventing effortless non-technical desktop adoption and reliable regression prevention:

1. **Slow `--onefile` Packaging & Missing System-Browser JIT Auth:** [PyInstaller](https://pyinstaller.org) `--onefile` unpacks the entire runtime into `_MEI*` temp folders on every launch, fails to bundle `docs/`, and attempts to launch Playwright's unbundled Chromium binary without checking installed Microsoft Edge / Google Chrome or a persistent `platformdirs` cache outside `_MEIPASS`. Meanwhile, eager top-level imports in [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) and [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) inflate cold-start latency.
2. **Cluttered Multi-Panel Source Gathering & Silent Boundary Fallbacks:** Screen 1 stacks multi-select source panels simultaneously, exposes a redundant `Scan Path` button alongside `Select Folder`, pre-selects all imported bookmarks flatly, omits OneDrive cloud-only placeholder detection and 0-text scanned PDF OCR fallback, and emits `[OK] ... (0 candidate(s) added)` on dead URLs or `robots.txt` blocks.
3. **Stubbed Media Transcription & Missing Zero-Key Discovery:** `_on_extract_media_clicked` swallows exceptions and returns `"Transcript extracted from {url}"`, `extract_youtube_transcript` skips `"captionTracks"` parsing, playlists are not expanded per-video with unified `## Description` + `## Transcript`, and local STT/OCR runs without any **JIT Fallback Notice**.
4. **Modal Overlay Leaks, Scale Lag & Residual Jargon Across 5 Views:** Views duplicate `_open_dialog`/`_close_dialog` with both `show_dialog` and `overlay.append`, lack `on_dismiss` `ESC` cleanup, render flat unvirtualized staged checklists without origin grouping or content preview, keep Step 2 cluttered with disabled `Source Library` and `Consolidation Mode` controls, leave `[? Guide]` / `Add to Wizard` / `dry_run=True` jargon, and retain legacy `UC-*` / `ST-*` codes in [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) and [docs/USER_GUIDE.md](../../USER_GUIDE.md).
5. **Shallow E2E & CI Packaging Probes:** Existing [Playwright](https://playwright.dev) E2E scenarios pre-configure Settings before visiting Screen 1, omit click-every-CTA and external fault-injection coverage, do not assert CLI↔GUI parity or startup/scale budgets, and `ci.yml` `package-smoke` only checks `--help` inside the source checkout rather than clean-room functional extraction.

### Goals

- Ship fast `--onedir` desktop installers/archives with lazy CLI/GUI imports (`--help < 1.5s`, `gui --smoke-check < 3.0s`), bundled `docs/`, optional CI signing hooks, OS SmartScreen/Gatekeeper unblock guides, and system-browser (`msedge`/`chrome`) + persistent `platformdirs` Chromium JIT auth.
- Deliver a single-select Screen 1 source switcher (`Local Files & Folders`, `URL`, `Browser Bookmarks`, `Cloud Drives`, `YouTube & Podcasts`, `IMAP Email`, `Discover Similar`, `Import from NotebookLM, Obsidian & Connected Apps`) with auto-scan, OneDrive placeholder detection, auto-OCR on scanned PDFs, hierarchical unselected Depth-0 bookmarks, non-blocking background `URL` crawls, and explicit plain-English network errors.
- Implement zero-key YouTube/Vimeo/Podcast discovery, 1-source-per-video playlist expansion, unified `## Description` + `## Transcript`, 4-tier Google-preferred **Transcription Waterfall** with **JIT Fallback Notice**, and preview-before-stage `Discover Similar`.
- Polish all 5 views (`Add & Sync Sources`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`) with collapsible origin-grouped staged tree + Content Preview (`1,000` items `< 1.0s`), centralized `show_dialog`/`pop_dialog`/`ESC` modals (`0` leftover overlays), Step 2 cleanup + multi-bundle `1..N` reader + `>50` NotebookLM warning, empty/in-flight button locks, `FriendlyErrorTranslator` everywhere, `(i)` contextual tips, and `Help` -> [docs/HELP_GUI.md](../../HELP_GUI.md).
- Enforce comprehensive behavioral QA: cold-start non-technical Playwright E2E, external-boundary fault matrix, CLI↔GUI parity & TTY JIT prompt, static UX/Flet AST anti-pattern gate in [scripts/validate_all.sh](../../../scripts/validate_all.sh), clean-room `package-smoke`, and `1280x720` Light/Dark screenshot checks.

### Non-Goals

- Purchasing EV/OV Windows Authenticode certificates or Apple Developer ID accounts in this Capability (optional CI secret hooks and unblock documentation are provided).
- Requiring paid cloud transcription/OCR keys (`$0.00` native captions, optional free Gemini key, JIT Google auth, or local `faster-whisper` / [Tesseract](https://github.com/tesseract-ocr/tesseract) remain the complete waterfall).
- Re-introducing `UC-*` / `ST-*` codes or global `"Active Notebook"` defaults.

### Pre-Mortem Hardening Traceability

Every Critical/High/Medium finding from [2026-12-19-cap39-pre-mortem-audit.md](2026-12-19-cap39-pre-mortem-audit.md) is hardened directly in Capability 39:

| Audit ID | Hardening Mechanism | Owning Feature |
| :--- | :--- | :--- |
| **PM-39-01** | `--onedir` `COLLECT` spec + bundled `docs/` + `desktop_installer.py` rebrand + clean-room `package-smoke` & `release.yml` archives | 39.1 & 39.5 |
| **PM-39-02** | `BrowserRuntimeResolver` (`platformdirs` cache outside `_MEIPASS`, `channel="msedge"`/`"chrome"`, JIT Playwright Chromium download) | 39.1 |
| **PM-39-03** | Lazy CLI subcommand & GUI view/extractor imports + `< 1.5s` `--help` / `< 3.0s` GUI smoke CI timing & AST import gates | 39.1 & 39.5 |
| **PM-39-04** | Centralized `NotebookBridgeUniversalApp.open_dialog`/`close_dialog` (`show_dialog`/`pop_dialog` + `on_dismiss` `ESC` cleanup, zero `overlay.append`) | 39.4 & 39.5 |
| **PM-39-05** | `PipelineCoordinator.run_background_task` + in-flight button locks + collapsible origin tree + windowed/virtualized `ListView` (`1,000` items `< 1.0s`) | 39.4 & 39.5 |
| **PM-39-06** | `load_bookmark_checklist(..., default_selected=False)` with CLI `--bookmarks` passing `default_selected=True` + recursive slash-delimited `folder_path` | 39.2 |
| **PM-39-07** | `HelpLinker` primary targets -> `HELP_GUI.md` / scrubbed `USE_CASES_GUI.md` + `NamedTemporaryFile` viewer + BDD section-resolution test | 39.4 |
| **PM-39-08** | Remove media stub; structured `CrawlOutcome`/error raises; `PDFParser` OCR fallback; OneDrive placeholder detector; 4-tier Transcription Waterfall + JIT notices | 39.2 & 39.3 |
| **PM-39-09** | Synchronize `flet_helpers.py` + Tier 2 E2E suites + cold-start zero-`config.json` persona + fault-injection matrix | 39.5 |

### Global Toolchain & Architectural Constraints

- **Python (`modern-python`):** Python `3.11+`, `uv` exclusively (`uv run pytest`, `uv run ty check src`, `uv run ruff check .`, `uv run ruff format --check .`), zero `requirements.txt`/`setup.py`, ASCII-only stdout in `src/` and `scripts/` (`cp1252` parity).
- **100% Gherkin BDD Parity:** Every test binds via `@scenario` / `scenarios` in `tests/step_defs/<domain>/test_<topic>.py` (or `tests/e2e/`) to a `.feature` file under `tests/features/<domain>/`; zero standalone `def test_*` functions.
- **Determinism & [Flet](https://flet.dev) `1.1.4`:** Zero `time.sleep(...)` or `wait_for_timeout(...)`; run `uv run pytest -p randomly --count=5 <touched_tests>`; zero `expand=True` inside scrollable `Column` or `Row(wrap=True)`; `scroll=ft.ScrollMode.ALWAYS` on scrollable panes (`ListView` / `Column`); `ProgressBar(value=0.0, visible=False)` on idle/error/completion; centralized `FilePicker` and `open_dialog`/`close_dialog` on `NotebookBridgeUniversalApp`.
- **Documentation & Link Gate:** Every touched Markdown file passes [scripts/verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py) (`UTF-8` and `cp1252`) and `validate-mermaid`.

---

## 2. Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA

**Capability AC:** *Non-technical users launch the standalone app in ~2–3s without missing-browser errors, gather/preview local, OneDrive, bookmark, URL, media, and connected-app sources through single-select JIT flows with transparent fallback notices, operate all 5 views without stuck modals or jargon, and verify every workflow via click-every-action GUI/CLI parity and visual QA gates.*

```mermaid
flowchart LR
    U[Non-Technical User / CLI] --> PKG["--onedir Installer + Lazy Imports<br/>(Feature 39.1)"]
    PKG --> AUTH["BrowserRuntimeResolver + AuthSessionManager<br/>(msedge / chrome / platformdirs Chromium)"]
    U --> W1["Screen 1: Single-Select Sources<br/>(Feature 39.2 & 39.3)"]
    W1 --> PARSE["Parsers + Auto-OCR + OneDrive Placeholders<br/>+ Background URL Crawl + Depth-0 Bookmarks"]
    W1 --> MEDIA["MediaDiscoveryService + Transcription Waterfall<br/>(Captions -> Gemini -> JIT Google -> faster-whisper)"]
    PARSE & MEDIA --> TREE["Origin-Grouped Staged Tree + Preview<br/>+ Step 2/3 & 5-View Polish (Feature 39.4)"]
    TREE --> QA["Playwright Click-Every-CTA, Fault Matrix,<br/>CLI Parity, AST Gate & Visual QA (Feature 39.5)"]
```

---

### Feature 39.1: Fast `--onedir` Installers, Lazy Imports & System-Browser JIT Auth

- **Feature AC:** Desktop users install and launch a `--onedir` package in ~2–3s via lazy CLI/GUI imports with bundled `docs/`, optional CI signing hooks, OS unblock guidance, and JIT auth using system Edge/Chrome (`channel=`) or persistent `platformdirs` Chromium outside `_MEIPASS`.
- **Planned Gherkin Feature File:** `tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature`

#### Design & Module Contracts

1. **`--onedir` PyInstaller Bundle ([packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)):**
   - Switch from `--onefile` to `--onedir` (`EXE(..., exclude_binaries=True)` + `COLLECT(..., name="notebookbridge")`) eliminating runtime temp extraction.
   - Collect `docs/*.md` into `datas` (`("docs/*.md", "docs")`) and include full dotted paths (`"notebookbridge.gui.views.add_sync_wizard"`, `"notebookbridge.services.browser_runtime"`, `"notebookbridge.services.media_discovery"`, `"notebookbridge.services.transcription_waterfall"`, `"notebookbridge.utils.cloud_placeholders"`) in `hiddenimports` so `HelpLinker` works offline via `Path(sys._MEIPASS) / "docs"`.
   - Preserve `console=True` for `notebookbridge` CLI parity while exposing `notebookbridge-gui` desktop launcher metadata in [desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py) (rebranding legacy `"NotebookLM Desktop"`, `"NotebookLM.app"`, `"notebooklm.icns"`, and `"notebooklm-gui.exe"` defaults across `DmgConfig`, `generate_desktop_shortcut`, `generate_wix_msi_spec`, and `generate_dmg_spec` to `"NotebookBridge Desktop"` / `"NotebookBridge.app"` / `"notebookbridge-gui.exe"`, and emitting `--onedir` WiX `<ComponentGroup>` / `_internal/` directory layout, macOS `.app`/`.dmg`, and Linux `.desktop` entries).

2. **Lazy Imports & Startup Budgets ([cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Move top-level heavy imports (`httpx`, `bs4`/`ObsidianExporter`, `ConsolidationService`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `NotebookSyncCoordinator`, `SourceLibraryService`, `DiagnosticExporter`, `OCREngineAdapter`, `CompositeDocumentParser`, `PlaywrightNotebookLMGateway`, and non-initial `views.*`) inside subcommand handlers / lazy helper accessors so `notebookbridge --help` runs in `< 1.5s` and `notebookbridge gui --smoke-check` runs in `< 3.0s`.
   - Add `--ingestion-mode` (`full_sync`, `incremental`, `dry_run`, accepting hyphenated aliases where applicable) as a shared flag/alias for `--sync-mode` on CLI `consolidate` (and `sync` when present), where `--ingestion-mode dry_run` sets `dry_run=True`. Emit standardized `[ERROR] <cause>\n[NEXT STEP] <action>` stderr output. When remote NotebookLM commands lack a saved session, prompt interactively via JIT sign-in when `sys.stdin.isatty()`, and fail fast when `not sys.stdin.isatty()` with `[ERROR] Google NotebookLM session not authenticated.\n[NEXT STEP] Run 'notebookbridge auth' to sign in.`

3. **System-Browser & Persistent Cache Resolver (`src/notebookbridge/services/browser_runtime.py` `[Planned]`, [exceptions.py](../../../src/notebookbridge/domain/exceptions.py)):**
   - `@dataclass(frozen=True) class BrowserChannelCandidate`: `channel: str | None`, `executable_path: Path | None`, `source: Literal["system_edge", "system_chrome", "playwright_cache"]`.
   - `class BrowserRuntimeMissingError(DomainError)`: carries `browsers_dir: Path` and `message: str`, mapped in `FriendlyErrorTranslator` to a 1-click JIT install action.
   - `class BrowserRuntimeResolver`:
     - `resolve_browsers_dir() -> Path`: Returns `Path(platformdirs.user_cache_dir("NotebookBridge")) / "ms-playwright"` (never inside `_MEIPASS`), setting `os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(cache_dir))` when not already pinned by CI/user.
     - `detect_available_runtime() -> BrowserChannelCandidate | None`: Probes installed system browsers in OS-native order (`win32`: `msedge` -> `chrome`; `darwin`/`linux`: `chrome` -> `msedge`), then checks `resolve_browsers_dir()` for cached Playwright Chromium (`chromium-*`).
     - `install_playwright_chromium(self, progress_callback: Callable[[str], None] | None = None) -> Path`: Runs `playwright install chromium` into `resolve_browsers_dir()` and returns the installed browser directory.
     - `launch_persistent_context(self, playwright_obj: Any, user_data_dir: Path, *, headless: bool, timeout_ms: int = 30_000, args: list[str] | None = None) -> BrowserContext` (sync Playwright API): Tries detected system `channel=` first, falling back to cached Chromium; if none are present, raises `BrowserRuntimeMissingError(browsers_dir=...)`.
   - Wired into [auth_sessions.py](../../../src/notebookbridge/services/auth_sessions.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), and [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py) (`PM-39-02`).

4. **CI / Release Workflows ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml)):**
   - Update `release.yml` to package `--onedir` `.zip` / `.tar.gz` archives plus `.msi` / `.dmg` / `.deb` / `.rpm` installers, adding optional non-blocking signing hooks gated on `secrets.WINDOWS_SIGNING_CERT_B64` and `secrets.APPLE_DEVELOPER_ID` (zero failure when secrets are absent).
   - Document SmartScreen ("More info -> Run anyway") and macOS Gatekeeper ("System Settings -> Privacy & Security -> Open Anyway") steps in [docs/USER_GUIDE.md](../../USER_GUIDE.md) and [docs/HELP_GUI.md](../../HELP_GUI.md).

#### Planned Gherkin Scenarios (Feature 39.1)

```gherkin
Feature: Fast --onedir Installers, Lazy Imports & System-Browser JIT Auth

  Scenario: Launch standalone desktop installer package via lazy imports without single-file extraction
    Given a built --onedir NotebookBridge bundle with bundled docs and deferred heavy imports
    When the user invokes "notebookbridge --help" and "notebookbridge gui --smoke-check" from a clean directory
    Then the CLI help exits in under 1.5 seconds and GUI smoke exits in under 3.0 seconds
    And HelpLinker resolves local documentation inside the bundled docs directory without _MEI single-file extraction

  Scenario: Authenticate Google and cloud providers JIT using system Edge or Chrome with persistent Chromium cache fallback
    Given a fresh environment without pre-installed Playwright browsers inside _MEIPASS
    When BrowserRuntimeResolver detects an installed system Edge or Chrome channel or downloads Playwright Chromium to platformdirs cache
    Then AuthSessionManager launches a headed persistent context outside temporary extraction folders
    And canceling or closing the login window retains staged inputs and surfaces a JIT fallback notice
```

---

### Feature 39.2: Single-Select Source Gathering, OneDrive/OCR Parsing, Bookmarks & Background URL Crawls

- **Feature AC:** Screen 1 uses a single-select source switcher keeping staged sources additive while expanding only the active panel, auto-scans `Select Files`/`Select Folder` with OneDrive placeholder awareness and scanned-PDF OCR, enforces `robots.txt` on background `URL` crawls with plain-English errors, and imports unselected hierarchical bookmarks crawled at Depth 0.
- **Planned Gherkin Feature File:** `tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature`

#### Design & Module Contracts

1. **Single-Select Wrapped Source Switcher ([add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)):**
   - Replace multi-select `toggle_source_type` chip stacking with single-select wrapped pill bar (`selected_source_type` active; only 1 source panel expanded at a time) while keeping all staged `candidate_sources` additive across switches.
   - Canonical Screen 1 labels: `Local Files & Folders`, `URL`, `Browser Bookmarks`, `Cloud Drives`, `YouTube & Podcasts`, `IMAP Email`, `Discover Similar`, `Import from NotebookLM, Obsidian & Connected Apps` (retaining legacy alias normalization for programmatic backward compatibility).

2. **`Local Files & Folders` Auto-Scan, Centralized Picker & OneDrive Placeholders:**
   - Remove the standalone `Scan Path` button (`PM-39-09`); provide `Select Files` (multi-file via centralized `app.pick_files`) and `Select Folder` (auto-scans immediately via `app.pick_directory`), plus the optional path `TextField` supporting typing + `Enter` (`on_submit`).
   - Show live determinate/indeterminate `ft.ProgressBar` + `"Scanning X / Y files..."` counter while `coordinator.run_background_task` runs.
   - **OneDrive Cloud Placeholder Detector (`src/notebookbridge/utils/cloud_placeholders.py` `[Planned]`):**
     - `is_cloud_only_placeholder(path: Path) -> bool`: Inspects Windows reparse/file attributes (`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000`, `FILE_ATTRIBUTE_OFFLINE = 0x00001000`, `FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000`) via `stat().st_file_attributes` when available, macOS dataless `UF_DATALESS` flags, or cross-OS `.onedrive_placeholder` / explicit attribute-stub metadata in test fixtures.
     - `hydrate_cloud_placeholder(path: Path, timeout_seconds: float = 15.0) -> bool`: Attempts bounded non-blocking hydration read; if still cloud-only, reports skipped placeholder filenames via `@dataclass(frozen=True) class FolderScanResult(candidates: list[dict[str, Any]], skipped_placeholders: list[Path])` so the GUI renders an inline warning card with a **`Download & Retry`** button rather than staging 0-byte garbage (`PM-39-08`).

3. **Auto-OCR Fallback on Scanned PDFs & Typed Metadata ([parsers.py](../../../src/notebookbridge/extractors/parsers.py), [models.py](../../../src/notebookbridge/domain/models.py)):**
   - Extend `ContextMetadata` (`models.py`) with typed optional fields: `origin_group: str = ""`, `ocr_applied: bool = False`, `transcription_tier: str = ""`, and `jit_fallback_notice: str = ""` (and update `PDFParser.parse()` to use `dataclasses.replace(metadata, ...)` rather than manual 5-field reconstruction).
   - Extend `PDFParser.__init__(self, ocr_adapter: OCREngineAdapter | None = None, enable_ocr_fallback: bool = True)`: when `pdfplumber` yields 0 extracted characters across pages (scanned PDF), render each page image via `page.to_image(resolution=150).original`, encode the `PIL.Image` to PNG `bytes` via `io.BytesIO`, and call `ocr_adapter.extract_text(image_bytes)` (matching `OCREngineAdapter.extract_text(image: bytes | Path, ...)`).
   - Set `ocr_applied=True` and `jit_fallback_notice="OCR ran locally via Tesseract."` on `ContextMetadata` (and mirror them on candidate dicts) so users see transparent OCR provenance.

4. **Background `URL` Crawls & Enforced Policy ([recursive_url_crawler.py](../../../src/notebookbridge/extractors/recursive_url_crawler.py), [exceptions.py](../../../src/notebookbridge/domain/exceptions.py), `add_sync_wizard.py`):**
   - Rename `Web URLs & Crawls` / `Seed Web URL` -> `URL`; remove the `Respect robots.txt` checkbox from UI (`EthicalCrawlingPolicy(respect_robotstxt=True)` is always on).
   - Define `class SupportsIsSet(Protocol): def is_set(self) -> bool: ...`, `@dataclass(frozen=True) class CrawlErrorRecord(url: str, status_code: int | None, reason: Literal["dns", "http_status", "robots_disallowed", "timeout", "transport"], message: str)`, `@dataclass(frozen=True) class CrawlOutcome(documents: list[SourceDocument], failures: list[CrawlErrorRecord], cancelled: bool)`, and `class NetworkError(DomainError)` in `exceptions.py` (mapped in `FriendlyErrorTranslator`).
   - Preserve `RecursiveUrlCrawler.crawl(seed_url: str | list[str]) -> list[SourceDocument]` for existing callers, and add `crawl_with_report(self, seed_url: str | list[str], *, cancel_event: SupportsIsSet | None = None, progress_callback: Callable[[int, str], None] | None = None, raise_on_empty_failure: bool = False) -> CrawlOutcome` (`PM-39-08`).
   - When `0` pages are fetched and `not outcome.cancelled` (with `raise_on_empty_failure=True` or in GUI/CLI wrappers), raise `NetworkError` (DNS/HTTP/timeout) or `ValidationError` (`robots.txt` disallow) translated by `FriendlyErrorTranslator` (`"Could not reach site..."` / `"Blocked by site's robots.txt policy"`), never `[OK] ... (0 candidate(s) added)`.
   - GUI displays live `"X pages fetched..."` progress and a `Cancel` button while crawling in background.

5. **Hierarchical Unselected Bookmarks & Depth-0 Crawl ([bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), `add_sync_wizard.py`):**
   - Preserve nested slash-delimited `folder_path` (e.g., `"Work/Engineering/AI"`) across both Netscape HTML `<DL>/<H3>` nesting and Chrome JSON `roots`/`children`.
   - Add `default_selected: bool = False` to `load_bookmark_checklist(...)` (`BookmarkSelectionItem.selected` defaults to `False` in GUI; `cli/__init__.py:_load_selected_bookmarks` passes `default_selected=True` per `PM-39-06`).
   - Update `toggle_folder()` to toggle all descendant folders recursively (`item.folder == folder or item.folder.startswith(f"{folder}/")`).
   - When staging checked bookmarks in GUI, crawl each checked URL at **Depth 0** (`max_depth=0`) by default (or `max_depth=1` when an explicit optional `"Follow links on bookmarked pages"` toggle is checked).

#### Planned Gherkin Scenarios (Feature 39.2)

```gherkin
Feature: Single-Select Source Gathering, OneDrive/OCR Parsing, Bookmarks & Background URL Crawls

  Scenario: Switch single-select source panels while staging local files, OneDrive placeholders, and OCR PDFs with progress
    Given the Add & Sync Sources Screen 1 wizard is mounted with zero staged items
    When the user switches between single-select source pills and stages local files including a 0-text scanned PDF and an un-hydrated OneDrive placeholder
    Then only one source panel is expanded at a time while staged items accumulate additively
    And scanned PDFs extract text via automatic OCR fallback while cloud-only placeholders display a clear skip warning and Download & Retry option

  Scenario: Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners
    Given the user selects the URL panel without any robots.txt override toggle
    When the user crawls an unreachable domain, HTTP 403/404/429/500 endpoint, or robots-disallowed URL in the background
    Then the UI shows live fetched page progress and a Cancel button while in flight
    And failed crawls never display an OK banner and instead render a plain-English error with cause and next step

  Scenario: Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0
    Given a nested Netscape HTML or Chrome JSON bookmark export file
    When the user imports bookmarks in the GUI and toggles a parent folder checkbox
    Then all bookmarks start unselected by default and recursive folder toggling updates child folders cleanly
    And staging selected bookmarks crawls only those bookmarked URLs at Depth 0 unless link-following is enabled
```

---

### Feature 39.3: Zero-Key Media Browse, Playlist Expansion & Google-Preferred Transcription Waterfall

- **Feature AC:** Users search public YouTube/Vimeo/Podcast feeds without API keys, expand playlists into 1 `SourceDocument` per video unifying `## Description` + `## Transcript`, run the 4-tier Google-preferred **Transcription Waterfall** (`captions -> Gemini API -> JIT NotebookLM -> local faster-whisper`) with explicit **JIT Fallback Notice**, and preview `Discover Similar` items before staging.
- **Planned Gherkin Feature File:** `tests/features/audio_studio/media_browse_and_transcription_waterfall.feature`

#### Design & Module Contracts

1. **Zero-Key Media Discovery & Playlist Expansion (`src/notebookbridge/services/media_discovery.py` `[Planned]`, [media.py](../../../src/notebookbridge/extractors/media.py)):**
   - `MediaDiscoveryItem(item_id, title, url, source_type: Literal["youtube", "vimeo", "podcast"], duration_label, published_at, description, thumbnail_url="", enclosure_url="")`
   - `MediaDiscoveryService`:
     - `search_public_media(query: str, *, platform: Literal["all", "youtube", "vimeo", "podcast"] = "all", max_results: int = 10, fetcher=None) -> list[MediaDiscoveryItem]`: Queries zero-API-key public endpoints (YouTube public search HTML / `ytInitialData` parser, Vimeo public channel/search JSON/HTML, Apple Podcasts public iTunes Search JSON `https://itunes.apple.com/search?media=podcast`, and RSS `<item>` feeds) with clean injectable `fetcher` for offline tests.
     - `expand_playlist_or_feed(url: str, *, max_items: int | None = None, fetcher=None) -> list[MediaDiscoveryItem]`: Expands YouTube playlists/channels, Vimeo showcases, and Podcast RSS feeds into discrete per-video/per-episode items (`1 Staged Source per video/episode`) instead of hardcoded synthetic `vid1_...` stubs when a real/mock feed payload is present.
   - Parse real YouTube `"captionTracks"` JSON / timedtext XML/VTT in `MediaTranscriptExtractor.extract_youtube_transcript()` when present (`PM-39-08`).

2. **4-Tier Google-Preferred Transcription Waterfall (`src/notebookbridge/services/transcription_waterfall.py` `[Planned]`, [config.py](../../../src/notebookbridge/gui/config.py)):**
   - Extend `AppConfig` (`config.py`) with `gemini_api_key: str = ""` and `whisper_model_size: Literal["base", "small", "medium"] = "base"` (persisted in `to_dict()` / validated in `from_dict()`, and redacted from diagnostic exports & bug reports in [diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py)).
   - `TranscriptionTier(StrEnum)`: `NATIVE_CAPTIONS`, `GEMINI_API`, `JIT_NOTEBOOKLM`, `LOCAL_FASTER_WHISPER`, `UNAVAILABLE`.
   - `@dataclass(frozen=True) class TranscriptionWaterfallResult`: `title: str`, `description: str`, `transcript: str`, `tier_used: TranscriptionTier`, `jit_fallback_notice: str = ""`, `markdown_body: str = ""`.
   - `class MediaTranscriptionWaterfall`:
     - `__init__(self, config: AppConfig | None = None, auth_manager: AuthSessionManager | None = None, stt_engine: FasterWhisperSTTEngine | None = None, transcript_extractor: MediaTranscriptExtractor | None = None, gemini_client: Callable[[str, str], str] | None = None)`
     - `transcribe(self, url: str, *, title: str = "", description: str = "", allow_jit_auth: bool = True, fetcher: Callable[[str], str] | None = None) -> TranscriptionWaterfallResult`:
       1. **Tier 1 (`NATIVE_CAPTIONS`):** YouTube caption tracks / Vimeo WebVTT / Podcast RSS `<content:encoded>` or transcript tag.
       2. **Tier 2 (`GEMINI_API`):** Optional free Google AI Studio key (`AppConfig.gemini_api_key` / `GEMINI_API_KEY`) when configured by user (never required).
       3. **Tier 3 (`JIT_NOTEBOOKLM`):** If user is signed into NotebookLM (or completes 1-click JIT Google sign-in when `allow_jit_auth=True`), run NotebookLM media passthrough transcription.
       4. **Tier 4 (`LOCAL_FASTER_WHISPER`):** Local `$0.00` `FasterWhisperSTTEngine(model_size=cfg.whisper_model_size)` (`base` / `small` / `medium`, exposed in **Settings & Tools**). Whenever Tier 4 runs because Tier 3 JIT Google auth was skipped/unauthenticated, populate `jit_fallback_notice = "Using local faster-whisper (base) because Google sign-in was skipped; accuracy may be lower than Google transcription."`.
       5. **Tier 5 (`UNAVAILABLE`):** When captions fail, Google auth is skipped, and `faster-whisper` (`stt` extra) is not installed, raise `MediaExtractionError` (from `notebookbridge.services.audio_downloader`, mapped in `FriendlyErrorTranslator`) instructing the user to either click `Sign in to Google` or run `uv sync --extra stt` — completely deleting the `_on_extract_media_clicked` fake `"Transcript extracted from {url}"` stub (`PM-39-08`).
   - Format every staged media `SourceDocument.content` uniformly as:
     ```markdown
     ## Description

     <video or episode description>

     ## Transcript

     <extracted transcript text>
     ```
     with `transcription_tier` and `jit_fallback_notice` recorded on `ContextMetadata` (and mirrored into library YAML frontmatter).

3. **GUI `YouTube & Podcasts` & `Discover Similar` Preview-Before-Stage ([add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)):**
   - Remove `Enable STT Fallback` checkbox (`_media_stt_chk`); run the automatic waterfall instead.
   - Add keyword search input + `Search` button alongside URL paste, displaying searchable/expandable results checklist (`Stage Selected`).
   - In `Discover Similar`, render discovered links in an interactive preview checklist (with relevance score, snippet, and `Stage Selected`) instead of auto-staging every hit immediately.

#### Planned Gherkin Scenarios (Feature 39.3)

```gherkin
Feature: Zero-Key Media Browse, Playlist Expansion & Google-Preferred Transcription Waterfall

  Scenario: Search public YouTube, Vimeo, and Podcast feeds without API keys and expand playlists per video
    Given a user on the YouTube & Podcasts panel without any paid API keys configured
    When the user searches by keyword or pastes a multi-video playlist or podcast RSS feed URL
    Then matching public results render in a selectable checklist without requiring API keys
    And expanding a playlist stages 1 discrete Staged Source per selected video or episode

  Scenario: Unify media description and transcript via Google-preferred waterfall with explicit JIT fallback notice
    Given a captionless media item where the user skips JIT Google sign-in
    When the Transcription Waterfall resolves via local faster-whisper or finds the stt extra absent
    Then the resulting SourceDocument unifies "## Description" and "## Transcript" sections with the active tier recorded
    And the UI displays an explicit JIT Fallback Notice explaining accuracy trade-offs or actionable recovery when stt is missing
```

---

### Feature 39.4: Origin-Tree Preview, Unified Modal/State Polish, Step 2/All-View UX & Help

- **Feature AC:** Users browse 1,000+ staged items in a collapsible origin-grouped hierarchy (`< 1.0s` render/filter) with full Content Preview, dismiss every modal cleanly (`Done`/`Cancel`/`ESC` -> `0` overlays), see a clean Step 2 with multi-bundle `1..N` inspection and `>50` NotebookLM warning, experience locked in-flight CTAs, empty-state guards, JIT destination pickers, and `FriendlyErrorTranslator` across all 5 views, and access `(i)` tips + plain-English `Help` docs.
- **Planned Gherkin Feature File:** `tests/features/e2e/gui_staged_tree_and_all_view_polish.feature`

#### Design & Module Contracts

1. **Origin-Grouped Collapsible Staged Tree + Content Preview & Scale Virtualization ([add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)):**
   - Group `candidate_sources` by `origin_group` (`"Local Folder: <dir>"`, `"Web Crawl: <seed>"`, `"Bookmarks: <folder>"`, `"Playlist: <title>"`, `"Cloud Drive: <provider>"`, `"Connected App: <name>"`).
   - Render each group as an `ft.ExpansionTile` with group select-all checkbox + item count badge (`expanded=False` by default whenever total staged items `> 20`).
   - For lists `> 100` items (up to `1,000+`), render rows via windowed slicing / explicit-height `ft.ListView(height=360, item_extent=..., scroll=ft.ScrollMode.ALWAYS)` (or `expand=True` strictly inside a non-scrolling fixed-height `ft.Container(height=360)`, never `expand=True` inside a scrollable `ft.Column` and never `Container(scroll=...)` which does not exist in [Flet](https://flet.dev) `1.1.4`) so initial render and search filtering stay `< 1.0s` (`PM-39-05`). Align existing `ft.ScrollMode.AUTO` panes in `compact_notebook.py`, `merge_notebooks.py`, and `source_library.py` to `ft.ScrollMode.ALWAYS`.
   - Clicking any staged item opens/updates an inline **Content Preview** pane showing full extracted Markdown, metadata badges (`word_count`, `origin_group`, `transcription_tier` / `ocr_applied`), and hover tooltips.

2. **Centralized Modal Lifecycle (`open_dialog` / `close_dialog` on [universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Replace per-view `_open_dialog` / `_close_dialog` copies and direct `overlay.append` calls across `add_sync_wizard.py`, `settings_tools.py` (including `_open_file_picker` at `settings_tools.py:271` via `app.pick_directory()`), `source_library.py` (`source_library.py:632, 973, 1210`), `compact_notebook.py`, `merge_notebooks.py`, and internal `universal_app.py` callers (`PM-39-04`).
   - `NotebookBridgeUniversalApp.open_dialog(dlg: ft.AlertDialog, *, modal: bool = False, on_dismiss: Callable[[], None] | None = None)`:
     - Sets `dlg.modal = modal` (keeping `modal=True` for destructive confirmation prompts while defaulting to `False` for dismissible modals), chains any pre-existing `dlg.on_dismiss` with view-local cleanup callbacks (`_active_review_dialog = None`), tracks active dialogs in `_active_dialogs`, and calls `page.show_dialog(dlg)` **without** duplicate `page.overlay.append(dlg)`.
   - `NotebookBridgeUniversalApp.close_dialog(dlg: ft.AlertDialog | None = None)`:
     - Uses a re-entrancy guard + `_active_dialogs` membership check before calling `page.pop_dialog()`, sets `dlg.open = False`, prunes any stray `AlertDialog` entries from `page.overlay`, invokes registered `on_dismiss`, and updates the page.

3. **Step 2 Cleanup, Multi-Bundle `1..N` Reader & `>50` NotebookLM Advisory ([add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)):**
   - **Remove** disabled `Source Library (Always Saved Uncompacted)` checkbox (`_source_lib_always_chk`) and misplaced `Consolidation Mode` dropdown (`_sync_mode_dropdown`) from Step 2.
   - Move sync mode to Step 3 labeled **Ingestion Mode** (`Full Sync`, `Incremental`, `Dry Run Only`), keeping internal `sync_mode` attribute compatible.
   - Wrap verification metrics/diff summaries in a collapsible `ft.ExpansionTile("Verification & Bundle Metrics", expanded=False)` so the **Multi-Bundle Markdown Reader** (`Bundle 1`, `Bundle 2`, ..., `Bundle N` selector + full Markdown preview + member provenance list) takes primary visual focus.
   - Display a non-blocking amber advisory when `len(compacted_bundles) > 50` on Step 2; on Step 3, when `Google NotebookLM` is selected and `len(compacted_bundles) > 50`, render an inline warning banner and require explicit confirmation inside a `Preview & Confirm` / re-compact prompt before executing `Sync to Targets`.

4. **All-View Polish, Universal JIT Prompts, `(i)` Help & Doc Scrub (`universal_app.py`, `views/*.py`, `auth_sessions.py`, `help_linker.py`, `docs/`):**
   - **Empty-state & in-flight guards:** Disable `Next: Clean & Inspect` when `0` staged sources are checked; disable `Stage Selected` in Cloud/Discover/Media modals until `>= 1` box is checked; disable async action buttons across all 5 views (`SourceLibraryView`, `CompactNotebookView`, `MergeNotebooksView`, `SettingsToolsView`, `AddSyncWizardView`) and GUI-invoked `auth_sessions._execute_signin_flow` while workers execute via `PipelineCoordinator.run_background_task` and reset `ProgressBar(value=0.0, visible=False)` on completion/error.
   - **Universal JIT Setup:** Whenever a user picks `Google NotebookLM`, `Google Drive`, `OneDrive`, `Dropbox`, or `AnythingLLM` without an active session/config, surface an inline 1-click **JIT Setup / Sign-In** card inside that workflow and automatically refresh live notebooks/folders upon login. If skipped, display a transparent **JIT Fallback Notice**.
   - **Plain-English Copy & Zero Silent Errors:**
     - `SourceLibraryView`: Rename `Add to Wizard` -> `Stage Selected Sources`; replace `"Missing Sibling Sources — Delete Entire Bundle Instead?"` with `"If sibling sources are missing, delete the full bundle instead"`; virtualize long source lists; wrap all actions in `FriendlyErrorTranslator`.
     - `MergeNotebooksView`: Replace `dry_run=True` copy with `"Preview Merge Plan (No Changes Saved)"`; translate exceptions via `FriendlyErrorTranslator`.
     - `SettingsToolsView`: Add `Whisper Model Size` (`base` / `small` / `medium`) and optional free `Google AI Studio API Key` in Preferences/Connections; remove any bare `except Exception: pass` blocks in `gui/`.
     - `ImportExportView` (`import_export.py`): Align `SOURCE_TYPES` labels with `AddSyncWizardView` canonical labels and remove legacy docstring drift.
   - **Help Guide & `(i)` Tooltips:** Rename `[? Guide]` -> `Help`, wire `(i)` `ft.IconButton(ft.Icons.INFO_OUTLINE)` contextual icons across all 5 views to [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), switch `HelpLinker` primary targets to plain-English [docs/HELP_GUI.md](../../HELP_GUI.md) and scrubbed [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) / [docs/USER_GUIDE.md](../../USER_GUIDE.md) (`UC-*`, `ST-*`, `Consolidation Mode` purged; `tempfile.NamedTemporaryFile` HTML viewer per TD-033).

#### Planned Gherkin Scenarios (Feature 39.4)

```gherkin
Feature: Origin-Tree Preview, Unified Modal/State Polish, Step 2/All-View UX & Help

  Scenario: Browse origin-grouped staged tree with content preview, reliable modal Done/Cancel/ESC close, and Step 2 multi-bundle reader
    Given 1,000 staged sources across multiple origin groups in Add & Sync Sources Screen 1
    When the user filters the origin-grouped tree, clicks an item to preview content, opens and dismisses modals via Done, Cancel, and ESC, and inspects Step 2 bundles
    Then the staged tree renders and filters in under 1.0 second with groups collapsed above 20 items and visible vertical scrollbars
    And all modals leave zero remaining overlay layers while Step 2 omits Consolidation Mode and previews Bundles 1..N with a 50-bundle NotebookLM warning

  Scenario: Enforce empty/in-flight button guards, JIT notebook picker, plain-English error recovery, and Help/(i) guidance across all 5 views
    Given a user navigating all 5 primary views in NotebookBridgeUniversalApp
    When the user checks empty selections, triggers in-flight remote actions, selects unauthenticated connected apps, and clicks Help or (i) contextual icons
    Then empty and in-flight buttons remain disabled until ready, errors render plain-English recovery guidance, and Help opens docs/HELP_GUI.md sections
```

---

### Feature 39.5: Click-Every-Action GUI/CLI Parity, Frozen-Binary Probe & AI Visual QA Gate

- **Feature AC:** Automated CI and pre-PR gates verify a cold-start non-technical Playwright journey (zero `config.json`), every CTA across all 5 views, external-boundary fault injection, CLI↔GUI parity + TTY JIT prompt, static UX/Flet AST anti-patterns, timing/scale budgets, clean-room `package-smoke`, and `1280x720` Light/Dark screenshot audits.
- **Planned Gherkin Feature File:** `tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature`

#### Design & Module Contracts

1. **Cold-Start Non-Technical Persona Playwright E2E (`tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py` `[Planned]`):**
   - Bound via `@scenario` / `scenarios` to `tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature` (zero standalone `def test_*` functions).
   - Starts with zero `config.json` and zero Settings pre-setup; lands directly in GUI and executes Screen 1 -> Screen 2 -> Screen 3 + Views 2–5 using real clicks, keyboard typing, `bounding_box()` containment checks, visible scrollbar assertions, `0` overlay assertions after `Done`/`Cancel`/`ESC`, and `1280x720` Light & Dark screenshot captures (`flet_helpers.py` and impacted `tests/step_defs/` / `tests/e2e/gui/` suites updated to match Capability 39 labels, retiring `Scan Path` / `Import, Process & Export` assumptions per `PM-39-09`).
   - Also tests `1,000`-item staged source render/filter `< 1.0s` performance budget deterministically.

2. **External-Boundary Fault-Injection E2E Matrix:**
   - Deterministic offline fault fixtures covering all 8 external boundaries:
     1. DNS resolution failure (`https://foo.bar/`) -> plain-English error banner (no `[OK] ... (0 candidate(s) added)`).
     2. HTTP `403`, `404`, `429`, `500` responses -> plain-English cause & retry guidance.
     3. `robots.txt` disallow -> explicit policy explanation.
     4. `0`-text scanned PDF -> auto-OCR extraction + fallback notice.
     5. Un-hydrated OneDrive placeholder -> explicit skip badge + `Download & Retry`.
     6. Captionless media + skipped JIT auth + missing `stt` extra -> actionable recovery guidance (never fake stub).
     7. `0`-notebook Google account -> clean empty-state with `+ Create New Notebook` CTA.
     8. Missing Playwright Chromium & no system browser -> clear JIT download prompt without `_MEI*` crash.

3. **Static UX & Flet Anti-Pattern AST Gate (`scripts/audit_ux_patterns.py` `[Planned]`, wired into [scripts/validate_all.sh](../../../scripts/validate_all.sh)):**
   - AST + regex check enforcing across `src/notebookbridge/gui/`, `src/notebookbridge/cli/`, and `tests/e2e/gui/`:
     - Zero bare `except Exception: pass` / `except BaseException: pass` inside `src/notebookbridge/gui/`.
     - Zero direct `overlay.append(...)` or `show_dialog(...)` outside `src/notebookbridge/gui/universal_app.py`.
     - Zero unvirtualized dynamic `ft.Column` item lists in `add_sync_wizard.py` / `source_library.py`, and zero `expand=True` inside scrollable `ft.Column` or `ft.Row(wrap=True)`.
     - Zero legacy UI strings (`"UC-1"`, `"UC-2"`, `"UC-3"`, `"ST-1"`, `"ST-2"`, `"ST-3"`, `"Consolidation Mode"`, `"Seed Web URL"`, `"[? Guide]"`, `"STT"`, `"Enable STT Fallback"`, `"Scan Path"`, `"Add to Wizard"`, `"Import, Process & Export"`, `"dry_run=True"`) in active UI labels/docs (outside explicit legacy alias maps/compatibility modules).
     - Zero banned heavy top-level imports in `src/notebookbridge/cli/__init__.py` (`flet`, `httpx`, `yaml`, `bs4`, `trafilatura`, `pdfplumber`, `pytesseract`, `playwright`, `faster_whisper`, `ObsidianExporter`, `ConsolidationService`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `NotebookSyncCoordinator`, `SourceLibraryService`, `DiagnosticExporter`) and `src/notebookbridge/gui/universal_app.py` (`PIL`, `pdfplumber`, `python-docx`, `python-pptx`, `openpyxl`, `PlaywrightNotebookLMGateway`, `CompositeDocumentParser`, `OCREngineAdapter`, `views.*`).
     - Zero `time.sleep` or `wait_for_timeout` calls in `tests/e2e/gui/`.

4. **CLI Parity, Startup Timing & Clean-Room `package-smoke`:**
   - CLI parity BDD tests assert identical `SourceDocument` structure (`## Description` + `## Transcript`), `--ingestion-mode`, `[ERROR]` + `[NEXT STEP]` stderr guidance, interactive TTY JIT sign-in prompt + non-TTY fail-fast, and subprocess timing budgets (`--help < 1.5s`, `gui --smoke-check < 3.0s`).
   - `.github/workflows/ci.yml` `package-smoke` extracts the built `--onedir` bundle/installer into a clean temp directory (`--no-repo-pythonpath`) and executes `./dist/notebookbridge/notebookbridge` (Linux/macOS) or `dist\notebookbridge\notebookbridge.exe` (Windows) CLI fixture ingestion + Playwright browser discovery probe.

#### Planned Gherkin Scenarios (Feature 39.5)

```gherkin
Feature: Click-Every-Action GUI/CLI Parity, Frozen-Binary Probe & AI Visual QA Gate

  Scenario: Verify click-every-CTA GUI journeys, GUI-CLI parity, frozen-binary functional probe, and desktop screenshot layout
    Given a clean cold-start environment with zero config.json and deterministic offline fault fixtures
    When the behavioral Playwright suite exercises every primary CTA, external-boundary fault, CLI parity command, static AST UX gate, and clean-room --onedir probe
    Then all cold-start and fault journeys pass with zero leaked modal overlays, valid 1280x720 Light and Dark screenshots, and CLI-GUI output parity
    And static UX/import AST gates and startup/scale timing budgets pass across CI targets
```

---

## 3. Alternatives Considered

1. **Keep `--onefile` PyInstaller with Lazy Imports Only:** Rejected because Windows Defender / OS extraction of ~150 MB single-file archives into `_MEI*` still adds 8–15s on first/antivirus-scanned launches and encourages broken relative browser paths. `--onedir` installers + archives launch in ~2–3s.
2. **Always Require Playwright Chromium Download (`300 MB`) at Install Time:** Rejected because non-technical users on Windows and macOS already have Microsoft Edge or Google Chrome installed; `channel="msedge"` / `"chrome"` avoids a 300 MB download for ~95% of users while keeping persistent `platformdirs` Chromium download as a 1-click JIT fallback.
3. **Full Declarative `@ft.component` Rewrite Across All 5 Views:** Rejected (`flet-desktop-ui` guidance) to avoid breaking existing controller accessors and synchronous unit test hooks; targeted controller updates + centralized `open_dialog`/`close_dialog` + `ListView` virtualization achieve full responsiveness safely.

---

## 4. Module, Documentation & Test Matrix

| Category | Target Path | Action |
| :--- | :--- | :--- |
| **Domain & Config** | [models.py](../../../src/notebookbridge/domain/models.py), [exceptions.py](../../../src/notebookbridge/domain/exceptions.py), [config.py](../../../src/notebookbridge/gui/config.py), [diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) | Typed `ContextMetadata` provenance fields, `BrowserRuntimeMissingError`/`NetworkError`, `AppConfig` (`gemini_api_key`, `whisper_model_size`) & secret scrubbing |
| **Packaging & CI** | [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), [src/notebookbridge/gui/desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml) | `--onedir` `COLLECT`, bundled `docs/`, clean-room `package-smoke`, optional signing hooks |
| **Runtime & Discovery Services** | `src/notebookbridge/services/browser_runtime.py` `[Planned]`, `src/notebookbridge/services/media_discovery.py` `[Planned]`, `src/notebookbridge/services/transcription_waterfall.py` `[Planned]`, `src/notebookbridge/utils/cloud_placeholders.py` `[Planned]` | System browser/cache resolver, zero-key media browse, 4-tier `MediaTranscriptionWaterfall`, OneDrive placeholder detection |
| **Core Adapters & Extractors** | [auth_sessions.py](../../../src/notebookbridge/services/auth_sessions.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py), [parsers.py](../../../src/notebookbridge/extractors/parsers.py), [recursive_url_crawler.py](../../../src/notebookbridge/extractors/recursive_url_crawler.py), [media.py](../../../src/notebookbridge/extractors/media.py) | `BrowserRuntimeResolver`, auto-OCR PDF fallback (`extract_text(png_bytes)`), `crawl_with_report`/`CrawlOutcome`, YouTube `captionTracks` |
| **CLI & GUI Views** | [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py), [source_library.py](../../../src/notebookbridge/gui/views/source_library.py), [compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py), [settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), [import_export.py](../../../src/notebookbridge/gui/views/import_export.py) | Lazy imports, centralized dialogs (`open_dialog`/`close_dialog`), single-select Screen 1, origin-grouped virtualized tree, Step 2/5-view polish, `(i)`/`Help` |
| **QA, Static Gates & Impacted Suites** | `scripts/audit_ux_patterns.py` `[Planned]`, [scripts/validate_all.sh](../../../scripts/validate_all.sh), [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py), `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py` `[Planned]`, impacted `tests/step_defs/` & `tests/e2e/gui/` suites | AST anti-pattern gate, timing/scale checks, cold-start + fault-injection Playwright E2E, synchronized legacy label assertions |
| **Docs & Gherkin** | [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/HELP_GUI.md](../../HELP_GUI.md), [docs/architecture/](../../architecture/README.md), `tests/features/` (`39.1`–`39.5`) | Scrub `UC-*`/`ST-*`/`Consolidation Mode`, create plain-English GUI Help guide, update C4+4+1 views & Planned `.feature` files |
