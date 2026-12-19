# 1. Project Overview

## Table of Contents

- [What is NotebookBridge?](#what-is-notebookbridge)
- [Core Purpose](#core-purpose)
- [Technology Stack](#technology-stack)
- [5-Destination Workflow & Capabilities 33–39 Summary](#5-destination-workflow--capabilities-3339-summary)
- [Project Structure ([src/notebookbridge/](../../src/notebookbridge/))](#project-structure-srcnotebookbridgesrcnotebookbridge)
- [Architecture Views Navigation (C4 + 4+1)](#architecture-views-navigation-c4--41)

## What is NotebookBridge?

**NotebookBridge** (formerly NotebookLM Ingestion Software Factory) is a modular Python application and Desktop suite designed to extract, clean, consolidate, and synchronize external content (Bible research, bookmark collections, text dumps, emails, media transcripts, cloud storage) into [Google NotebookLM](https://notebooklm.google.com) and alternative AI knowledge tools automatically and idempotently.

## Core Purpose

- **Multi-Target Ingestion & Delta Sync:** Track document content hashes (`SHA-256`) in an atomic state store (`state.json`, transitioning to `sync_ledger.json` in Capability 33) to upload added or modified content to Google NotebookLM or alternative `TargetProvider` backends (e.g. [AnythingLLM](https://anythingllm.com), local vector stores).
- **Consolidation Modes & Capacity Management:** Support `full_sync`, `consolidate_only`, and `fill_capacity` to bundle documents staying within NotebookLM capacity limits (~500,000 words max).
- **Non-Technical Desktop Accessibility:** Desktop installers (`.msi`, `.dmg`), Start Menu shortcuts, and visual setup wizards guiding bookmark and credential procurement.
- **Unmocked Zero-PII Acceptance Testing:** Live acceptance tests backed by automated config helpers ([scripts/setup_test_config.py](../../scripts/setup_test_config.py)), strictly guaranteeing zero PII or credentials committed to Git.
- **Packaging & Matrix Distribution:** [PyInstaller](https://pyinstaller.org) spec compilation, transitive [uv.lock](../../uv.lock) [SPDX](https://spdx.dev) 2.3 SBOM generation ([packaging/sbom.py](../../src/notebookbridge/packaging/sbom.py)), [Docker](https://www.docker.com) containers, native DEB/RPM Linux specs, NPM wrapper installers, and automated package validation.
- **Presets & Legacy Share Engine:** Pre-configured workflow presets (`academic_research`, `tech_doc_digest`, `finance_earnings`, `podcast_prep`, `legal_discovery`), JSON export/import (with legacy `encrypted_vault.py` and `virality.py` scheduled for complete removal in Capability 34).
- **Privacy, Ethical Compliance & Zero-API-Cost Media:** Enforce `robots.txt` rate delays, scrub PII from diagnostic reports, provide 1-click GitHub bug reporting ([cli/bug_reporter.py](../../src/notebookbridge/cli/bug_reporter.py)), and transcribe uncaptioned media via `$0.00` local `faster-whisper` or NotebookLM native media passthrough.

## Technology Stack

- **Language:** Python 3.11+
- **Toolchain & Package Management:** [uv](https://docs.astral.sh/uv/) (`uv_build`, [pyproject.toml](../../pyproject.toml))
- **Static Type Checking:** [ty](https://docs.astral.sh/ty/) (`uv run ty check`)
- **Linting & Formatting:** [Ruff](https://docs.astral.sh/ruff/) (`uv run ruff check .`, `uv run ruff format --check .`)
- **Testing & Coverage:** [pytest](https://docs.pytest.org), `pytest-cov` (>= 80% coverage requirement)
- **Key External Runtime Libraries:** [Flet](https://flet.dev) + `flet-web` + `flet-desktop` (Standalone Desktop & Web Universal GUI), [FastAPI](https://fastapi.tiangolo.com) + `uvicorn` (Live WebDashboard), [Playwright](https://playwright.dev) (Web automation & `@pytest.mark.gui_e2e` browser E2E), `tenacity` (Retries), `trafilatura` (Boilerplate removal), `pdfplumber` / `python-docx` / `python-pptx` / `openpyxl` (Parsers), [Tesseract](https://github.com/tesseract-ocr/tesseract) / [Pillow](https://python-pillow.org) (OCR engine), `platformdirs>=4.3.0` (OS-standard directory resolution for workspace, state, and downloads with legacy `~/.notebookbridge/` detection).

## 5-Destination Workflow & Capabilities 33–39 Summary

Under Capabilities 33–39, NotebookBridge transitions from the legacy per-notebook disk shell into a target-agnostic **5-Destination Material 3 Desktop Architecture** (`Add & Sync Sources` 3-screen wizard in Capability 38 replaces `Update Notebook` while preserving `UPDATE_NOTEBOOK` as a legacy alias):

1. **`Add & Sync Sources` (replaces legacy `Update Notebook`):** 3-screen wizard (`Choose Sources` -> `Clean, Compact & Inspect` -> `Choose Destinations & Sync`) with wrapped multi-select source intake, connected-app pull, lossless bundle preview, Pre-Update Metadata Audit, and user-chosen Library Folders.
2. **`Source Library`:** Rich metadata filtering, multi-column sorting, full-content markdown reader, offline content-addressed body recovery (`.library/blobs/<sha256>`), and selective remote/local pruning.
3. **`Compact a Notebook`:** Standalone single-notebook composite re-packing connected to live [Google NotebookLM](https://notebooklm.google.com) notebook browsing and **Preview & Confirm**.
4. **`Merge Notebooks`:** Cross-notebook synthesis connected to live NotebookLM multi-select browsing, destination creation, and **Preview & Confirm**.
5. **`Settings & Tools`:** Preferences (theme mode, directories, targets), unified **Connections & Auth** status & 1-click sign-in (`Google Drive`, `Dropbox`, `OneDrive`, `NotebookLM`, `AnythingLLM`, `Obsidian`, `IMAP`), 6-probe System Health Check, 1-click error-to-GitHub-issue reporter, and diagnostic bundle export.

### Capabilities 33–38 Strategic Summary
- **Capability 33 (`Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger`):** Implements `SourceLibraryService`, `SyncLedgerService`, and `NotebookSyncCoordinator` to preserve raw uncompacted sources on disk, pack composite bundles per NotebookLM target, maintain an atomic bipartite ledger (`sync_ledger.json` + `ledger_audit.jsonl`), and support two-phase selective remote pruning.
- **Capability 34 (`Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics`):** Replaces blocking setup screens with auto-initialized `platformdirs` defaults, purges legacy clutter (`gui/workspaces/`, `encrypted_vault.py`, `virality.py`, `Quick Ingest`, `Default Export Target`), resolves Help URIs to local HTML viewers with anchor jumping, expands the synchronous 6-probe System Health Check, and introduces deterministic synthetic cross-OS corpus builders (`tests/fixtures/corpus/builders.py`).
- **Capability 35 (`Material 3 Visual System, Form Ergonomics & Thread-Safe Views`):** Implements a centralized Material 3 theme module (`theme.py`) with WCAG AA token contrast, keyboard `on_submit` forms, 5-second `SnackBar` Undo for staging, plain-language error cards, and thread-safe background workers in `PipelineCoordinator.run_background_task` returning pure I/O DTOs marshaled to the UI loop.
- **Capability 36 (`Target-Agnostic Source Library, Lossless Compaction, Metadata Audit & Real NotebookLM Gateway`):** Retires `<workspace_dir>/notebooks/<slug>/` disk isolation in favor of user-chosen Library Folders + `sync_ledger.json` (`schema_version = 2`), adds `LosslessBundleCodec` (`uncompact(compact(docs)) == docs`), `MetadataAuditService` pre-update gate, and real [Playwright](https://playwright.dev) DOM execution in `PlaywrightNotebookLMGateway`.
- **Capability 37 (`Unified Connections, Interactive Cloud Drives & Bidirectional Target Pull`):** Adds `AuthSessionManager` (1-click isolated browser sessions + OS cloud mount detection), `CloudDriveBrowserService` (recursive browsing across [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), and [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)), and `TargetPullService` (3-way conflict resolution + bundle uncompaction from NotebookLM, [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), and Local RAG).
- **Capability 38 (`3-Screen Wizard GUI, Layout/Scroll Fixes, Error-to-Issue & Documentation Refresh`):** Replaces `ImportExportView` with `AddSyncWizardView`, removes `"Active Notebook"` / `"NotebookBridge Sync"`, bans unbounded `expand=True` inside wrapped/scrollable containers, centralizes `ft.FilePicker`, adds 1-click **"Create GitHub Issue"** on error banners, enforces real-input Playwright + screenshot E2E gates, and refreshes all user/target guides.
- **Capability 39 (`Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA` `[Planned]`):** Switches [PyInstaller](https://pyinstaller.org) to fast `--onedir` bundles with bundled `docs/`, lazy CLI/GUI imports (`--help < 1.5s`, `gui --smoke-check < 3.0s`), and `BrowserRuntimeResolver` (`msedge`/`chrome` + `platformdirs` Chromium); upgrades Screen 1 to a single-select source switcher with OneDrive placeholder detection, auto-OCR PDFs, background `URL` crawls, and unselected Depth-0 nested bookmarks; adds zero-key `MediaDiscoveryService` + 4-tier `MediaTranscriptionWaterfall` with JIT Fallback Notices; adds an origin-grouped virtualized staged tree (`1,000` items `< 1.0s`), centralized `open_dialog`/`close_dialog` (`ESC` cleanup), Step 2 multi-bundle `1..N` reader, and behavioral Playwright cold-start / fault-injection / AST UX gates.

## Project Structure ([src/notebookbridge/](../../src/notebookbridge/))

```text
src/notebookbridge/
├── __init__.py
├── cli/                       # Entrypoint Dispatcher & Bug Reporter
│   ├── __init__.py            # Subcommands (test-health, consolidate, sync-state, bug-report, extract-notebook, gui, web-dashboard, auth, watch, setup, recommend, merge, backup, library, health)
│   ├── __main__.py
│   └── bug_reporter.py        # 1-Click PII-Scrubbed GitHub Bug Reporter (Zero-gh browser/clipboard flow)
├── packaging/                 # Package Distribution & Transitive SBOM Generation
│   ├── sbom.py                # Transitive uv.lock SPDX 2.3 JSON SBOM Generator
│   └── distribution.py        # Distribution Matrix Inspector & Spec Generator
├── presets/                   # Workflow Presets & Built-in Templates (encrypted_vault.py & virality.py retired in Cap 34)
│   └── library.py             # Preset Library & Built-in Workflows
├── domain/                    # Pure Domain Layer (Zero third-party imports)
│   ├── models.py              # Core entities & VOs (SourceDocument, Notebook, ContextMetadata, SourceLibraryEntry)
│   ├── protocols.py           # NotebookLMGateway, AudioDownloadGatewayProtocol & SummarizationGatewayProtocol
│   ├── state.py               # IngestionState & StateRepository Protocol
│   ├── target.py              # TargetProvider Protocol
│   ├── audio_studio.py        # PodcastHostProfile, AudioOverviewRequest, Artifacts
│   ├── citation_lineage.py    # SourceLineageGraph
│   ├── watchlist.py           # WatchlistEntry, ContentDelta, ChangeSummaryArtifact
│   └── exceptions.py          # Domain Exceptions
├── services/                  # Business Logic & Core Domain Services
│   ├── source_library.py      # SourceLibraryService (YAML frontmatter + CAS blobs & metadata sidecars)
│   ├── sync_ledger.py         # SyncLedgerService (atomic sync_ledger.json v2 + ledger_audit.jsonl)
│   ├── notebook_sync_coordinator.py # NotebookSyncCoordinator (cross-target orchestration + audit gate)
│   ├── metadata_audit.py      # Pre-update metadata & ledger audit gate
│   ├── auth_sessions.py       # Multi-provider session & OS cloud mount manager
│   ├── target_pull.py         # Bidirectional target pull & 3-way conflict resolution
│   ├── consolidation.py       # ConsolidationService & LosslessBundleCodec
│   ├── deduplication_service.py # DeduplicationService & SourceChangeStatus
│   ├── diff_analyzer.py       # ContentDiffAnalyzer & Delta Digest Packaging
│   ├── watchlist_monitor.py   # WatchlistMonitorService (ETag polling & alerts)
│   ├── validation.py          # PreflightValidator (environment + 6-probe check_session_health)
│   ├── policy.py              # EthicalCrawlingPolicy
│   ├── resilience.py          # Tenacity Retry Policies
│   ├── checkpoint.py          # Checkpoint & Recovery
│   ├── session_recovery.py    # Resumable Session Checkpoints
│   ├── pruning_service.py     # SourcePruningEngine & ContentLossGuardrail
│   ├── semantic_clustering.py # SemanticClusteringEngine
│   ├── notebook_compaction.py # SingleNotebookCompactionEngine & LocalNotebookExporter
│   ├── notebook_consolidation.py # MultiNotebookConsolidationEngine
│   ├── resource_recommender.py   # ResourceRecommendationEngine
│   ├── audio_studio_service.py   # AudioStudioService
│   ├── audio_downloader.py       # AudioDownloaderService, FasterWhisperSTTEngine & AudioSTTFallbackPipeline
│   ├── browser_runtime.py        # [Planned - Cap 39] BrowserRuntimeResolver (system Edge/Chrome + platformdirs cache)
│   ├── media_discovery.py        # [Planned - Cap 39] Zero-key YouTube/Vimeo/Podcast discovery & playlist expansion
│   ├── transcription_waterfall.py# [Planned - Cap 39] 4-tier Google-preferred MediaTranscriptionWaterfall
│   ├── citation_service.py       # CitationVerificationService
│   ├── ci_security_gate.py       # CISecurityGate (pip-audit, AST, bandit)
│   ├── cve_audit_service.py      # CVEAuditService (pip-audit)
│   ├── ast_security_service.py   # ASTSecurityService (bandit & ruff S-rules)
│   ├── event_hub.py              # Pipeline Event Hub
│   └── hardened_event_hub.py     # Thread/Async HardenedEventHub (loop-aware call_soon_threadsafe)
├── extractors/                # Multi-Format Parsers & Vault Exporters
│   ├── parsers.py             # PDF, DOCX, PPTX, XLSX, HTML, TXT Parsers
│   ├── obsidian.py            # Obsidian Vault Markdown & Wikilink Exporter
│   ├── media.py               # MediaTranscriptExtractor (YouTube, Vimeo, Apple Podcasts)
│   ├── recursive_url_crawler.py # RecursiveUrlCrawler
│   ├── boilerplate_filter.py  # BoilerplateFilter
│   └── html_cleaner.py        # Trafilatura HTML & RSS cleaner
├── adapters/                  # Infrastructure & Automation Adapters
│   ├── atomic_json_state.py   # AtomicJsonStateRepository
│   ├── watchlist_store.py     # AtomicWatchlistRepository & Baseline Snapshots
│   ├── json_state.py          # JsonStateRepository
│   ├── target_provider.py     # NotebookLM, AnythingLLM, LocalRAG TargetProviders
│   ├── playwright_gateway.py  # Playwright NotebookLM Gateway
│   ├── dynamic_scraper.py     # Playwright Web Crawler
│   ├── imap_adapter.py        # Universal IMAP Adapter
│   ├── gmail_scraper.py       # Gmail Attachment Scraper
│   ├── cloud_storage.py       # Google Drive, OneDrive, Dropbox Scrapers
│   ├── ocr_engine.py          # Tesseract OCR & Image Preprocessor
│   ├── tray_scheduler.py      # System Tray Scheduler & Status Icon Monitor
│   ├── os_scheduler.py        # Cross-Platform OS Background Scheduler (crontab, launchd, schtasks)
│   ├── cloud_sync.py          # Multi-Account Profile Gateway & Cloud Sync
│   ├── webhook_relay.py       # HMAC-Signed Webhook Relay Hub
│   ├── web_clipper.py         # Lightweight Web Clipper Endpoint
│   └── web/routers/           # FastAPI WebSocket & Metrics Routers
├── gui/                       # Universal Flet GUI & Remote WebDashboard
│   ├── universal_app.py       # Canonical Flet 1.1.4 Shell (5-Destination NavRail/NavBar)
│   ├── theme.py               # Material 3 Theme Module (SemanticPalette, Light/Dark Modes)
│   ├── config.py              # AppConfig (v2 schema) & AppConfigStore (platformdirs defaults)
│   ├── views/                 # 5 Destination Views (legacy workspaces/ retired in Cap 35)
│   │   ├── add_sync_wizard.py # 3-screen Add & Sync Sources Wizard
│   │   ├── import_export.py   # Update Notebook View (delegates to AddSyncWizardView in Cap 38)
│   │   ├── source_library.py  # Source Library View (filtering, sorting, full reader, selective deletion)
│   │   ├── compact_notebook.py# Compact a Notebook View (live NotebookLM browser & Preview & Confirm)
│   │   ├── merge_notebooks.py # Merge Notebooks View (live NotebookLM browser & Preview & Confirm)
│   │   └── settings_tools.py  # Settings & Tools View (Connections, Preferences, Health Check, Bug Reporter)
│   ├── state.py               # GuiWorkspaceState, UseCaseDestination (5 destinations), Session State
│   ├── pipeline.py            # PipelineCoordinator (LOCAL_ENGINE & REMOTE_SERVER, thread-safe I/O DTOs)
│   ├── targets.py             # Shared ObsidianTargetProvider & build_target_provider
│   ├── web_dashboard.py       # FastAPI + uvicorn Live WebDashboard UI (/api/v1/jobs/ingest)
│   ├── wizard.py              # First-Run Setup Wizard Controller (Minimal + JIT)
│   ├── bookmark_wizard.py     # Visual Setup Wizard & Folder/Item Bookmark Checklist
│   ├── dashboard.py           # Source Inspector & Sync History Dashboard
│   └── help_linker.py         # Multi-Document Help Linker (Local HTML viewer + anchor jumping)
└── utils/                     # Diagnostic & Packaging Utilities
    ├── cloud_placeholders.py  # [Planned - Cap 39] OneDrive placeholder detection & bounded hydration
    ├── diagnostics.py         # Diagnostic Bundle Exporter & Extended PII Sanitizer (<DATA_DIR>, <USER>)
    ├── metadata.py            # ContextMetadata Extractor
    └── packaging.py           # PyInstaller Specification Generator
```

Synthetic test fixtures:
- [tests/fixtures/corpus/builders.py](../../tests/fixtures/corpus/builders.py) (Deterministic cross-OS synthetic corpus builders for PDF, OCR, DOCX, XLSX, and WAV inputs).

## Architecture Views Navigation (C4 + 4+1)

- **C4 Context, Container & Component Views:** [2_Architecture_Overview.md](2_Architecture_Overview.md)
- **End-to-End Workflows & Pipelines:** [3_Workflow_Overview.md](3_Workflow_Overview.md)
- **Logical View (Domain, Services, Adapters & ER Schema):** [4_Logical_View.md](4_Logical_View.md)
- **Process View (State Transitions, Atomic Persistence & Event Loop):** [5_Process_View.md](5_Process_View.md)
- **Development View (Package Layers, Dependency Rules & Quality Gate):** [6_Development_View.md](6_Development_View.md)
- **Physical View (Deployment Topology & Network Security):** [7_Physical_View.md](7_Physical_View.md)
- **+1 Scenarios View & 6-Affinity Capability→Feature Atlas:** [8_Scenarios_View.md](8_Scenarios_View.md)
