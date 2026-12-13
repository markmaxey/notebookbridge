# Changelog

All notable changes to **NotebookBridge** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [3.3.0] - 2026-12-13

### Added
- **Full-Capability Universal GUI Parity & Automated E2E Verification Suite (Capability 25)**:
  - Unified 6-workspace Flet `1.1.4` Universal GUI (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) with shared `GuiWorkspaceState`, `FriendlyErrorTranslator`, and `PipelineCoordinator` offloading blocking/Playwright tasks off the UI loop.
  - Upgraded `WebDashboard` (`src/notebookbridge/gui/web_dashboard.py`) with dynamic `__version__`, live JS WebSocket telemetry (`/ws/status`, `/ws/metrics`), localhost-safe CORS, and `notebookbridge web-dashboard` / `notebookbridge gui --web` CLI flags.
  - Cleaned up PyInstaller packaging (`packaging/notebookbridge.spec`, `utils/packaging.py`) removing superseded `desktop_app` and adding `flet_web` data files and `uvicorn` hiddenimports.
  - Wired 100% of end-user capabilities across all 6 workspaces: `VisualSetupWizard`, `BookmarkImporter`, `PresetLibrary`, `ViralityShareEngine`, `EncryptedVault`, `CloudSyncGateway`, multi-format/OCR/web/IMAP/cloud/media+STT/recommender discovery, `BoilerplateFilter`, `SourcePruningEngine` + `ContentLossGuardrail`, `SemanticClusteringEngine`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `TargetProvider` (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), `WebhookRelayHub`, `AudioStudioService` + `AudioDownloaderService` + `CitationVerificationService`, `SessionRecoveryEngine`, `TrayScheduler`, `LocalNotebookExporter`, `SourceInspectorDashboard` + `AtomicJsonStateRepository`, PII-scrubbed config portability, `PreflightValidator.check_session_health`, `DiagnosticExporter`, `GitHubBugReporter` (`markmaxey/notebookbridge`), and `HelpLinker`.
  - Added two-tier unmocked GUI verification: Tier 1 Flet control-tree BDD matrix (`tests/features/74_*.feature`–`79_*.feature`) and Tier 2 Playwright rendered-UI Chromium E2E suite (`@pytest.mark.gui_e2e` in `tests/e2e/gui/`).

## [3.2.0] - 2026-12-12

### Added
- **Universal Cross-Device GUI Application Matrix (Capability 24)**:
  - Flet/Flutter universal application (`src/notebookbridge/gui/universal_app.py`) for iOS (iPhone), Android, Windows, and macOS.
  - Adaptive UI shell: Multi-column side drawer on Desktop (Windows/macOS) and touch-optimized bottom navigation bar on Mobile (iOS/Android).
  - Interactive Source Discovery & Checklist Matrix with category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search query bar, individual checkboxes, Select All / Deselect All controls, and content preview modals.
  - Settings & Parameter Overrides Manager with form fields for default settings overrides and 1-click **Reset to Defaults**.
  - Dual-Mode execution runtime (`LOCAL_ENGINE` vs `REMOTE_SERVER` connection) and real-time 0–100% progress notifications.

## [3.1.0] - 2026-12-12

### Added
- **Full Cross-Platform Non-Technical Desktop GUI Matrix (Capability 23)**:
  - CustomTkinter/Tkinter Desktop GUI application (`src/notebookbridge/gui/desktop_app.py`).
  - Auto-launch dispatcher in CLI `main()` opening GUI window on double-click or execution without arguments.
  - Asynchronous background thread worker engine driving visual progress bars (0-100%) and friendly non-technical error translator.
  - Windowed PyInstaller spec packaging (`packaging/notebookbridge.spec`) and 1-click embedded FastAPI Web Dashboard launcher.

## [3.0.0] - 2026-12-12

### Added
- **Ethical Performance Acceleration Engine & CVE Audit Gate (Capability 21 & 22)**:
  - Parallel extraction worker pool, payload cache indexing, and streaming compaction pipeline.
  - Automated dependency CVE auditing (`pip-audit`), AST security scanner (`bandit` & `ruff` S-rules), and CI vulnerability gate.

## [2.9.0] - 2026-12-11

### Added
- **Advanced Reliability, Content Loss Safety & Anti-Fragility (Capability 20)**:
  - Content loss pruning guardrails, playlist/podcast item selection, and local Markdown notebook source extractor.

## [2.8.0] - 2026-12-11

### Added
- **Production Operational Risk Mitigation Suite (Capability 19)**:
  - High-capacity offline synthetic batch scale tests, multi-target mock contract suites, fast preflight session health checking, and live canary probes.

## [2.7.0] - 2026-12-11

### Added
- **Desktop GUI Non-Technical Wizard & System Tray Live Monitor (v2.7.0 / Capability 18)**:
  - Interactive setup wizard for non-technical users with step-by-step onboarding and visual configuration generation.
  - Zero-PII config generator UI for 1-click configuration creation.
  - Live system tray status monitor with real-time status icon updates.

## [1.0.0] - 2026-12-09

### Added

#### Core Domain & State Architecture
- **Domain Data Models**: Created immutable `SourceDocument`, `ConsolidatedSource`, `IngestionConfig`, `IMAPConfig`, `GatedAuthConfig`, `CleanedContent`, and `SourceType` entities in `notebooklm.domain.models`.
- **Atomic State Management**: Added `JSONStateManager` (`notebooklm.domain.state` / `notebooklm.adapters.json_state`) for atomic state persistence (`state.json`), enabling idempotent execution, crash recovery, and task resume.
- **Domain Exceptions**: Implemented structured exception hierarchy in `notebooklm.domain.exceptions` including `NotebookLMError`, `OCREngineUnavailableError`, `IMAPAuthenticationError`, `GatedSiteAuthError`, and `RateLimitExceededError`.
- **Abstract Protocols**: Defined core extension interfaces in `notebooklm.domain.protocols` for extractors, scrapers, state managers, exporters, and diagnostic utilities.

#### Extractor & Content Processing Engine
- **Multi-Format Document Extractor**: Built `DocumentParser` (`notebooklm.extractors.parsers`) supporting PDF (`pdfplumber`), DOCX (`python-docx`), PPTX (`python-pptx`), XLSX (`openpyxl`), HTML, and plain text formats with metadata extraction.
- **Boilerplate Cleaner**: Integrated `HTMLCleaner` (`notebooklm.extractors.html_cleaner`) powered by `trafilatura` and `beautifulsoup4` to strip cookie consent banners, sidebars, headers, footers, and advertising boilerplate.
- **Tabular Data Extractor**: Implemented `TableExtractor` (`notebooklm.extractors.tables`) for extracting tabular data structures into clean Markdown tables.
- **Media Transcript Extractor**: Implemented `MediaExtractor` (`notebooklm.extractors.media`) for fetching YouTube closed-caption transcripts and RSS podcast audio feed metadata/show notes.
- **Obsidian & Logseq Exporter**: Created `ObsidianExporter` (`notebooklm.extractors.obsidian`) to format extracted documents into an Obsidian-compatible Markdown vault with YAML front matter, sanitized filenames, `[[wikilinks]]`, and automated index generation.

#### Adapters & System Integrations
- **High-Fidelity OCR Engine**: Implemented `OCREngineAdapter` (`notebooklm.adapters.ocr_engine`) combining `pytesseract` (`tessdata_best`) with OpenCV pre-processing (grayscale conversion, adaptive thresholding, and deskew rotation).
- **Playwright Scraper Gateway**: Implemented `PlaywrightGateway` and `DynamicScraper` (`notebooklm.adapters.playwright_gateway`, `notebooklm.adapters.dynamic_scraper`) for zero-cost web scraping, dynamic JavaScript rendering, and blog RSS feed auto-detection.
- **Universal IMAP Email Adapter**: Implemented `IMAPAdapter` (`notebooklm.adapters.imap_adapter`) supporting Gmail (`imap.gmail.com`), AOL (`imap.aol.com`), Outlook (`outlook.office365.com`), and Yahoo (`imap.mail.yahoo.com`) for sent mail collection and gated verification link handling.
- **Web Clipper Endpoint**: Added `WebClipperAdapter` (`notebooklm.adapters.web_clipper`) operating a local HTTP server for browser extension bookmark and page clippings.
- **Cloud Sync Adapter**: Added `CloudSyncAdapter` (`notebooklm.adapters.cloud_sync`) for syncing Markdown vault archives to remote storage endpoints.
- **System Tray Scheduler**: Added `TrayScheduler` (`notebooklm.adapters.tray_scheduler`) providing background task scheduling and system tray status notifications.

#### Services & Governance Policy Engine
- **Content Consolidation Service**: Implemented `ConsolidationService` (`notebooklm.services.consolidation`) to aggregate multi-source documents into unified NotebookLM payload packages with token and word count estimation.
- **Governance & Policy Engine**: Built `PolicyEngine` (`notebooklm.services.policy`) enforcing `robots.txt` compliance, polite crawl delay (1.5s throttling), and automated PII scrubbing.
- **Resilience & Circuit Breakers**: Implemented `ResilienceService` (`notebooklm.services.resilience`) using `tenacity` exponential backoff retries and isolated `errors.log` quarantine for failed requests.
- **Validation & Checkpoint Services**: Implemented `ValidationService` (`notebooklm.services.validation`) and `CheckpointService` (`notebooklm.services.checkpoint`) for schema validation, pre-flight checks, and savepoint management.

#### Desktop GUI & Setup Wizard
- **Desktop GUI Dashboard**: Built Tkinter-based Desktop GUI (`notebooklm.gui.dashboard`) featuring Pre-Flight check indicators, Source Inspector with token preview, execution progress bar, log viewer, and System Tray controls.
- **First-Run Setup Wizard**: Created interactive Setup Wizard (`notebooklm.gui.wizard`) guiding users through path selection, email credentials, PII scrubbing, and NotebookLM profile setup.
- **Diagnostic Support Bundle Exporter**: Implemented `DiagnosticExporter` (`notebooklm.utils.diagnostics`, `notebooklm.gui.diagnostics`) for generating sanitized, PII-free `diagnostics.zip` support bundles.

#### Command-Line Interface (CLI)
- **CLI Entrypoint**: Implemented full-featured CLI (`notebooklm.cli`) with subcommands:
  - `sync`: Execute ingestion pipeline (`--config`, `--notebook`, `--dry-run`).
  - `test auth`: Verify Google authentication and Playwright browser initialization.
  - `test gated`: Test registration forms and email confirmation flow.
  - `test imap`: Test connection and login for IMAP email providers.
  - `export-diagnostics`: Generate anonymized `diagnostics.zip` bundle.
  - `wizard`: Launch interactive setup wizard.

#### Toolchain & Packaging
- **Modern Python Architecture**: Configured modern Python project using `uv`, Python 3.11+ type annotations, `ruff` for linting/formatting, `ty` for type checking, and `pytest-bdd` for executable specification testing.
- **PyInstaller Executables**: Added PyInstaller packaging helpers (`notebooklm.utils.packaging`) for standalone Windows (`.exe`), macOS (`.dmg`), and Linux executable distributions.
