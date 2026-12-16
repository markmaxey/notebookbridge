# 1. Project Overview

## Table of Contents

- [What is NotebookBridge?](#what-is-notebookbridge)
- [Core Purpose](#core-purpose)
- [Technology Stack](#technology-stack)
- [Project Structure ([src/notebookbridge/](../../src/notebookbridge/))](#project-structure-srcnotebookbridgesrcnotebookbridge)
- [Architecture Views Navigation (C4 + 4+1)](#architecture-views-navigation-c4--41)

## What is NotebookBridge?

**NotebookBridge** (formerly NotebookLM Ingestion Software Factory) is a modular Python application and Desktop suite designed to extract, clean, consolidate, and synchronize external content (Bible research, bookmark collections, text dumps, emails, media transcripts, cloud storage) into [Google NotebookLM](https://notebooklm.google.com) and alternative AI knowledge tools automatically and idempotently.

## Core Purpose

- **Multi-Target Ingestion & Delta Sync:** Track document content hashes (`SHA-256`) in an atomic state store (`state.json`) to upload added or modified content to Google NotebookLM or alternative `TargetProvider` backends (e.g. [AnythingLLM](https://anythingllm.com), local vector stores).
- **Consolidation Modes & Capacity Management:** Support `full_sync`, `consolidate_only`, and `fill_capacity` to bundle documents staying within NotebookLM capacity limits (~500,000 words max).
- **Non-Technical Desktop Accessibility:** Desktop installers (`.msi`, `.dmg`), Start Menu shortcuts, and visual setup wizards guiding bookmark and credential procurement.
- **Unmocked Zero-PII Acceptance Testing:** Live acceptance tests backed by automated config helpers ([scripts/setup_test_config.py](../../scripts/setup_test_config.py)), strictly guaranteeing zero PII or credentials committed to Git.
- **Packaging & Matrix Distribution:** [PyInstaller](https://pyinstaller.org) spec compilation, transitive [uv.lock](../../uv.lock) [SPDX](https://spdx.dev) 2.3 SBOM generation ([packaging/sbom.py](../../src/notebookbridge/packaging/sbom.py)), [Docker](https://www.docker.com) containers, native DEB/RPM Linux specs, NPM wrapper installers, and automated package validation.
- **Presets & Viral Share Engine:** Pre-configured workflow presets (`academic_research`, `tech_doc_digest`, `finance_earnings`, `podcast_prep`, `legal_discovery`), JSON export/import, URL-encoded preset sharing (`ViralityShareEngine.decode_share_link` GUI import), and markdown/HTML badge generator ("Powered by NotebookBridge").
- **Privacy, Ethical Compliance & Zero-API-Cost Media:** Enforce `robots.txt` rate delays, scrub PII from diagnostic reports, provide 1-click GitHub bug reporting ([cli/bug_reporter.py](../../src/notebookbridge/cli/bug_reporter.py)), and transcribe uncaptioned media via `$0.00` local `faster-whisper` or NotebookLM native media passthrough.

## Technology Stack

- **Language:** Python 3.11+
- **Toolchain & Package Management:** `uv` (`uv_build`, [pyproject.toml](../../pyproject.toml))
- **Static Type Checking:** `ty` (`uv run ty check`)
- **Linting & Formatting:** `ruff` (`uv run ruff check .`, `uv run ruff format --check .`)
- **Testing & Coverage:** `pytest`, `pytest-cov` (>= 80% coverage requirement)
- **Key External Runtime Libraries:** `flet` + `flet-web` + `flet-desktop` *(Cap 32.1 `[Planned]`)* (Standalone Desktop & Web Universal GUI), `fastapi` + `uvicorn` (Live WebDashboard), `playwright` (Web automation & `@pytest.mark.gui_e2e` browser E2E), `tenacity` (Retries), `trafilatura` (Boilerplate removal), `pdfplumber` / `python-docx` / `python-pptx` / `openpyxl` (Parsers), `pytesseract` / `pillow` (OCR engine).

## Project Structure ([src/notebookbridge/](../../src/notebookbridge/))

```text
src/notebookbridge/
├── __init__.py
├── cli/                       # Entrypoint Dispatcher & Bug Reporter
│   ├── __init__.py            # 9 Subcommands: test-health, consolidate, sync-state, bug-report, extract-notebook, gui, web-dashboard, auth, watch
│   │                          # (Cap 32.4 adds setup, recommend, merge, backup)
│   ├── __main__.py
│   └── bug_reporter.py        # 1-Click PII-Scrubbed GitHub Bug Reporter
├── packaging/                 # Package Distribution & Transitive SBOM Generation
│   ├── sbom.py                # Transitive uv.lock SPDX 2.3 JSON SBOM Generator
│   └── distribution.py        # Distribution Matrix Inspector & Spec Generator
├── presets/                   # Workflow Presets, Team Vault & Viral Share Engine
│   ├── library.py             # Preset Library & Built-in Workflows
│   ├── encrypted_vault.py     # Encrypted Team Vault & RBAC
│   └── virality.py            # URL-encoded Preset Share Engine & Badge Snippets
├── domain/                    # Pure Domain Layer (Zero third-party imports)
│   ├── models.py              # Core entities & VOs
│   ├── protocols.py           # NotebookLMGateway, AudioDownloadGatewayProtocol & SummarizationGatewayProtocol
│   ├── state.py               # IngestionState & StateRepository Protocol
│   ├── target.py              # TargetProvider Protocol
│   ├── audio_studio.py        # PodcastHostProfile, AudioOverviewRequest, Artifacts
│   ├── citation_lineage.py    # SourceLineageGraph
│   ├── watchlist.py           # WatchlistEntry, ContentDelta, ChangeSummaryArtifact
│   └── exceptions.py          # Domain Exceptions
├── services/                  # Business Logic & Core Domain Services
│   ├── consolidation.py       # ConsolidationService
│   ├── deduplication_service.py # DeduplicationService & SourceChangeStatus
│   ├── diff_analyzer.py       # ContentDiffAnalyzer & Delta Digest Packaging
│   ├── watchlist_monitor.py   # WatchlistMonitorService (ETag polling & alerts)
│   ├── validation.py          # PreflightValidator (environment + check_session_health)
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
│   ├── universal_app.py       # Canonical Flet 1.1.4 Shell (Migrating to 3-Use-Case Sidebar [Planned - Cap 32.2])
│   ├── config.py              # [Planned - Cap 32.3] AppConfig & Atomic AppConfigStore (config.json)
│   ├── views/                 # [Planned - Cap 32.2] Use-Case Views (import_export, compact_notebook, merge_notebooks, settings_tools)
│   ├── state.py               # GuiWorkspaceState, UseCaseDestination [Planned], NotebookWorkspaceSession [Planned], FriendlyErrorTranslator
│   ├── pipeline.py            # PipelineCoordinator (LOCAL_ENGINE & REMOTE_SERVER) & Audio Factories
│   ├── targets.py             # Shared ObsidianTargetProvider & build_target_provider
│   ├── workspaces/            # Legacy 6 Modular Workspace Builders (AudioStudio retired from GUI in Cap 32.1 [Planned])
│   ├── web_dashboard.py       # FastAPI + uvicorn Live WebDashboard UI (/api/v1/jobs/ingest)
│   ├── wizard.py              # First-Run Setup Wizard Controller (Minimal + JIT [Planned - Cap 32.3])
│   ├── bookmark_wizard.py     # Visual Setup Wizard & Folder/Item Bookmark Checklist [Planned - Cap 32.3]
│   ├── dashboard.py           # Source Inspector & Sync History Dashboard
│   └── help_linker.py         # Multi-Document Help Linker (USER_GUIDE & USE_CASES_GUI [Planned - Cap 32.5])
└── utils/                     # Diagnostic & Packaging Utilities
    ├── diagnostics.py         # Diagnostic Bundle Exporter & PII Sanitizer
    ├── metadata.py            # ContextMetadata Extractor
    └── packaging.py           # PyInstaller Specification Generator
```

## Architecture Views Navigation (C4 + 4+1)

- **C4 Context, Container & Component Views:** [2_Architecture_Overview.md](2_Architecture_Overview.md)
- **End-to-End Workflows & Pipelines:** [3_Workflow_Overview.md](3_Workflow_Overview.md)
- **Logical View (Domain, Services, Adapters & ER Schema):** [4_Logical_View.md](4_Logical_View.md)
- **Process View (State Transitions, Atomic Persistence & Event Loop):** [5_Process_View.md](5_Process_View.md)
- **Development View (Package Layers, Dependency Rules & Quality Gate):** [6_Development_View.md](6_Development_View.md)
- **Physical View (Deployment Topology & Network Security):** [7_Physical_View.md](7_Physical_View.md)
- **+1 Scenarios View & 6-Affinity Capability→Feature Atlas:** [8_Scenarios_View.md](8_Scenarios_View.md)
