# Glossary & Domain Model

## Table of Contents

- [Bounded Context: NotebookBridge Content Ingestion & AI Knowledge Factory](#bounded-context-notebookbridge-content-ingestion--ai-knowledge-factory)
  - [Domain Taxonomy & Requirements Hierarchy](#domain-taxonomy--requirements-hierarchy)
  - [Core Domain Concepts](#core-domain-concepts)
- [Domain Architecture (DDD Contexts & Services)](#domain-architecture-ddd-contexts--services)
  - [1. Ingestion / Extractor Service (`Domain Service`)](#1-ingestion--extractor-service-domain-service)
  - [2. Consolidation & Packaging Domain Service (`Domain Service`)](#2-consolidation--packaging-domain-service-domain-service)
  - [3. NotebookLM Automation Gateway (`Infrastructure Adapter`)](#3-notebooklm-automation-gateway-infrastructure-adapter)
  - [4. Registration Automation Adapter (`Infrastructure Adapter`)](#4-registration-automation-adapter-infrastructure-adapter)

## Bounded Context: NotebookBridge Content Ingestion & AI Knowledge Factory

### Domain Taxonomy & Requirements Hierarchy

#### Capability (Top-Level Functional Area)

A major functional outcome of the system (e.g., Core Domain Models, Universal Extractors, Web Resource Discovery). Every Capability defines an explicit **Capability Acceptance Criteria (AC)** describing its concrete user benefit.

#### Feature (Cohesive Deliverable)

A cohesive deliverable contributing directly to a parent **Capability**. Every Feature defines a **Feature AC** describing user benefit and contribution to the parent Capability AC, along with executable **Gherkin Scenario Title(s)** (`Scenario: ...`) describing expected tool behaviors.

#### User Story / Story (Implementation Deliverable)

An atomic, vertical slice of implementation work toward a **Feature**, verified via TDD (`pytest` tests implementing the parent Feature's Gherkin scenarios).

### Core Domain Concepts

#### Notebook (Aggregate Root)

A target topic collection in [Google NotebookLM](https://notebooklm.google.com) (e.g., `Bible`, `Kingdom Investing`, `Me`). Manages a set of **Compacted Bundle**s packed from the **Source Library**, tracked in the **Sync Mapping Ledger**, and bounded by NotebookLM source-count (50) and size limits.

#### Source Document (Entity)

An individual uncompacted item extracted from an external provider (e.g., local file/folder, web article, email message, media transcript) stored in the **Source Library** as normalized Markdown with YAML metadata (`original_timestamp`, `processed_timestamp`, `original_source_location`, `original_content_type`, `author`, `tags`, `word_count`). Identified by a unique `SourceID`.

#### Source Library (Aggregate / Catalog)

The single shared, uncompacted local repository of **Source Document**s organized by user-chosen **Library Folder**s with queryable origin and target-usage metadata, enabling independent bidirectional sync across [Google NotebookLM](https://notebooklm.google.com) notebooks, [Obsidian](https://obsidian.md) vaults, [AnythingLLM](https://anythingllm.com) workspaces, and **Local RAG** collections.
_Avoid_: `Per-Notebook Blob Store`, `Local Disk Notebooks`, `Active Notebook`

#### Compacted Bundle (Entity / Target-Side Package)

A target-side bundled Markdown package combining one or more **Source Document**s specifically at export/sync time to respect a destination **Notebook**'s source-count (50) and size (~500,000 words / 200MB) limits, embedding lossless per-document boundary and YAML metadata markers for round-trip verification and uncompaction, cached per target destination and tracked via a composite **Content Hash**. Replaces direct pre-compaction of local disk archives (also represented by `ConsolidatedSource`).
_Avoid_: `Local Compacted Blob`

#### Sync Mapping Ledger (Aggregate / State Store)

The target-agnostic bipartite many-to-many provenance record (`local_source_path + ContentHash <-> target_type + destination_id / destination_name + remote_source_id / Compacted Bundle + sync_direction`) linking uncompacted local **Source Document**s and their **origin provenance** to remote destinations so shared sources can sync bidirectionally across NotebookLM, Obsidian, AnythingLLM, and Local RAG, pass pre-update metadata audits, or be selectively pruned.

#### Content Hash (Value Object)

An immutable SHA-256 hash calculated from the payload of a `Source Document` or `Consolidated Source`, used to determine whether content has changed and requires a sync.

#### Gated Registration Profile (Value Object)

An immutable value object containing credentials/contact info used by the automated registration service when encountering gated downloads. Supports primary (`Name`: Demo User, `Email`: user@example.com) and secondary (`Email`: user2@example.com) profile configurations.

#### Context Metadata (Value Object)

An immutable value object attached to every `Source Document` retaining contextual origin information including source URL, page title, breadcrumb navigation path, file format, author, creation/modification dates, and parent document hierarchy.

#### Document Parsing Strategy (Domain Service / Interface)

A polymorphic parsing interface implemented for extracting clean text and `Context Metadata` from various document formats (PDF, DOCX, PPTX, XLSX, HTML, TXT, and Markdown).

#### OCR Engine (Infrastructure Adapter)

An Optical Character Recognition component using [Tesseract](https://github.com/tesseract-ocr/tesseract) (PyTesseract) and **[Pillow](https://python-pillow.org) (`PIL`)** image pre-processing (grayscale, contrast enhancement, binarization) to extract text from standalone images (PNG, JPG, TIFF, BMP) and scanned documents.
_Avoid_: `OpenCV`, `cv2`

#### Binary Distribution (Infrastructure / Release)

A standalone cross-platform executable distribution (built using [PyInstaller](https://pyinstaller.org), bundling Tesseract OCR binaries, and published via [GitHub Actions](https://github.com/features/actions) CI/CD to https://github.com/markmaxey) enabling non-technical users on Windows (`.exe`), macOS, and Linux to run the tool with a desktop GUI launcher without installing Python, Tesseract, or dependencies manually.

#### Recursive URL Scanning Engine (Domain Service)

An automated link discovery and crawling component that extracts embedded URLs from processed documents, detects infinite loop cycles (via URL canonicalization, anchor filtering, and visited graph tracking), and enforces domain-level page caps (`max_pages_per_domain`).

#### Semantic Topic Clustering Engine (Domain Service)

A content analysis component that groups extracted documents into thematic sub-bundles based on semantic similarity before consolidation into target notebooks.

#### Bidirectional Sync & Webhook Relay Hub (Infrastructure Adapter)

An event-driven relay adapter sending update events, status notifications, and payload hashes to external webhook targets ([Obsidian](https://obsidian.md), Notion, GitHub) upon source consolidation.

#### Encrypted Team Vault & RBAC Engine (Deprecated / Retired from GUI)

A legacy Capability 12 cryptographic preset-sharing and role-based access control adapter (`encrypted_vault.py`, retired in Capability 34); removed from the codebase in favor of single-user local storage.

#### Content Pruning Engine (Domain Service)

A 3-tier document filtering component that evaluates extracted content against metadata rules (URL patterns, date ranges, word count/boilerplate ratios), pattern scrubbing rules, and semantic relevance scores to purge unwanted content prior to packaging.

#### Automatic Source Compaction Service (Domain Service)

A post-pruning consolidation process that re-packages remaining valid `SourceDocument` entities into size-optimized `ConsolidatedSource` bundles and updates composite `ContentHash` state tracking.

#### Resumable Session Checkpoint Engine (Domain Service / Fault Tolerance)

A session state recovery component ([session_recovery.py](src/notebookbridge/services/session_recovery.py)) that saves granular, atomic document processing checkpoints into `session_checkpoint.json` during ingestion runs, validates pipeline configuration hashes (`config_hash`), detects interrupted execution states (due to network drops, system restarts, or user pauses), auto-purges stale checkpoints after 24 hours or successful completion, and allows users to resume from the exact point of interruption without duplicate fetches.

#### Session Checkpoint State (Value Object / State)

An ephemeral value object containing run recovery metadata (`session_id`, `config_hash`, `started_at`, `current_step`, `completed_source_ids`, `in_flight_source_id`, `ttl_timestamp`) persisted in `session_checkpoint.json` during active processing.

#### Friendly Error Translator (GUI Component / Diagnostics)

A diagnostic component that translates raw system exceptions and network timeouts into plain-language actionable advice with 1-click PII-scrubbed bug reporting.

#### Ingestion State (Aggregate / State Store)

The persisted minimal domain state (stored in `state.json`) recording only the essential idempotency metadata (`source_id`, `payload_hash`, `notebooklm_source_id`, `last_updated_at`) required for delta syncs and crash recovery.

#### Configuration Profile (Value Object / Aggregate)

An externalized configuration file (`config.json`) auto-initialized with OS-standard storage directories via `platformdirs` (`workspace`, `state`, `downloads`), optional `Profile Name` and email, and optional overrides editable under **Settings & Tools**.

#### Just-In-Time (JIT) Setup (UX Policy)

A zero-blocker configuration pattern where the application starts with auto-initialized OS storage defaults and prompts **only** for the specific missing credential, sign-in session, email, target location, or destination creation input at the exact moment a workflow action requires it—and displays a **JIT Fallback Notice** whenever skipping authentication activates a lower-fidelity or local-only fallback.
_Avoid_: `Upfront Mandatory Setup Gate`, `Default Export Target`, `Settings-Only Auth`

#### Dynamic Web Scraper (Infrastructure Adapter)

A [Playwright](https://playwright.dev)-driven headless web crawler that executes JavaScript, processes CSS-rendered DOM layouts, handles dynamic Single Page Applications (SPAs), auto-detects embedded RSS/blog feed headers (`<link rel="alternate">`), and recursively crawls blog posts and page links.

#### Checkpoint & Recovery Service (Domain Service)

A fault-tolerance component that records atomic batch state checkpoints, handles per-file retry policies with exponential backoff, isolates unhandled extraction errors, and allows interrupted runs to resume seamlessly.

#### Boilerplate Cleaning Strategy (Domain Service)

An automated text normalization component (powered by `trafilatura` / `readability`) that strips web page noise (navigation menus, cookie consent banners, sidebar ads, footers) from extracted HTML content prior to document consolidation.

#### Example Pipeline Template (Value Object)

An anonymized configuration template (e.g. `bible_research.json.example`, `bookmark_ingest.json.example`) committed to version control containing zero PII (Personally Identifiable Information) that users can clone and customize.

#### Local Markdown Archive (Entity / Storage)

A local filesystem backup directory containing structured, metadata-enriched Markdown files and zip packages generated during ingestion, serving as an offline knowledge base.

#### Target Provider (Domain Service / Interface)

A polymorphic backend adapter interface (`NotebookLMProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, `ObsidianTargetProvider`) enabling document consolidation and upload to **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG** vector stores, and **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)** Markdown vaults.

#### NotebookBridge (Bounded Context / Brand)

The unified product brand and application suite (formerly `notebooklm-ingest`) bridging multi-source external content into NotebookLM and AI knowledge tools.

#### Ingestion Mode (Value Object)

An execution mode setting (`full_sync`, `consolidate_only`, `fill_capacity`) controlling on export/sync whether new remote content is fetched and how existing destination capacities are filled.
_Avoid_: `Consolidation Mode`

#### Cloud Storage Adapter (Infrastructure Adapter)

Extraction adapters (`GoogleDriveAdapter`, `OneDriveAdapter`, `DropboxAdapter`) designed to scan, parse, and ingest documents from cloud storage folders.

#### Zero-PII Test Config Automator (Infrastructure / Testing)

An automated helper tool ([scripts/setup_test_config.py](scripts/setup_test_config.py) / CLI setup wizard) and Gherkin BDD test runner that reads isolated local environment secrets (`.env` excluded from version control via `.gitignore`) to generate non-committed acceptance test configurations with zero PII or credentials in git.

#### Package Distribution Matrix (Infrastructure / Release)

A multi-platform distribution engine packaging [Docker](https://www.docker.com) images (`ghcr.io`), native Linux `.deb`/`.rpm` packages, `npm` binary installers, Windows `.msi` / macOS `.dmg` desktop launchers, and [SPDX](https://spdx.dev)/[CycloneDX](https://cyclonedx.org) JSON SBOM artifacts.

#### Preset Pipeline Library (Value Object / Preset)

A curated collection of zero-PII pipeline templates (*Bible Study Vault*, *Gmail Research Sync*, *Tech Docs Collector*) enabling 1-click configuration imports and viral community sharing.

#### One-Click Bug Reporter (GUI Component / Diagnostic)

A GUI action (`Create a GitHub Bug Report`) and CLI command (`notebookbridge bug-report`) that automatically builds a PII-scrubbed `diagnostics.zip`, copies the sanitized report to the clipboard, opens the pre-filled GitHub issue URL in the browser, and reveals the archive in the OS file manager (requiring zero `gh` CLI dependency, with `gh` offered only as an optional secondary shortcut if authenticated).
_Avoid_: `notebooklm bug-report`, `Standalone Diagnostic Archive Button`

#### Source Inspector Dashboard (GUI Component)

An interactive Desktop GUI view providing live text previews, word count statistics, token usage estimation, and metadata inspection for consolidated sources prior to NotebookLM synchronization.

#### Optional Cloud Sync Service (Infrastructure Adapter)

An optional backup service (disabled by default) that mirrors generated local Markdown archives (`~/NotebookLM_Archives/`) to a user-configured cloud storage path ([Google Drive](https://drive.google.com), OneDrive, or local backup directory).

#### Extension Queue Endpoint (Infrastructure Adapter)

A lightweight local HTTP server endpoint enabling optional browser extension/bookmarklet integration to push active tab URLs directly into the ingestion pipeline.

#### Media Transcript Provider (Domain Service / Extractor)

An extraction provider that retrieves text transcripts from YouTube videos and Podcast RSS feeds to package media content into consolidated Markdown sources.

#### System Tray Adapter (Infrastructure Adapter)

A background OS integration component (`pystray`) allowing the scheduler to run in the system tray / menu bar with native desktop notification popups.

#### Multi-Account Profile Gateway (Infrastructure Adapter)

A Playwright profile context manager that stores and switches between multiple Google account sessions (`personal`, `work`).

#### Table Extraction Strategy (Domain Service)

A specialized tabular parsing strategy (`tabulate` / `pdfplumber`) that converts structured HTML, PDF, and Excel data tables into clean Markdown table syntax for NotebookLM AI querying.

#### RSS Feed Provider (Domain Service / Extractor)

A zero-cost extraction provider (using `feedparser`) that monitors RSS and Atom feeds for new articles and automatically ingests them into specified notebooks during scheduled runs.

#### Obsidian Vault Adapter (Domain Service / Formatter)

A local archive formatter that structures Markdown files, YAML Front Matter, and internal wikilinks so local exports can be opened directly as Obsidian or Logseq knowledge vaults.

#### Diagnostic Bundle Generator (Infrastructure / Support)

A Desktop GUI utility that packages sanitised execution logs (`errors.log`, scrubbed system info, anonymized config) into a zip file with zero PII or document text, simplifying bug reporting on GitHub.

#### Universal IMAP Adapter (Infrastructure Adapter)

A polymorphic email gateway adapter supporting Gmail (`imap.gmail.com`:993 via App Passwords), AOL, Outlook/Office365, Yahoo, and custom IMAP servers for gated site email verification and text dump ingestion.

#### Ethical Crawling Policy (Domain Service / Compliance)

A compliance component that enforces `robots.txt` directive checking, polite request throttling (`crawl_delay_seconds`), transparent User-Agent headers, and Fair Use (17 U.S.C. § 107) personal research guardrails.

#### Help & Documentation Linker (GUI Component)

A Desktop GUI component (`Help` button and per-control contextual `(i)` help popovers/tooltips) that opens plain-language GUI user documentation ([docs/USER_GUIDE.md](docs/USER_GUIDE.md)) directly in the user's default web browser or inline without exposing internal use-case codes.
_Avoid_: `? Guide`, `UC-1`, `ST-1`

#### Permissive Open-Source License (Governance)

The MIT License governing the repository ([LICENSE](LICENSE), `https://github.com/markmaxey/notebookbridge`), allowing public use, modification, and distribution without liability.

#### Automated CI/CD Release Pipeline (Infrastructure / Release)

A GitHub Actions matrix workflow ([.github/workflows/ci.yml](.github/workflows/ci.yml) and [.github/workflows/release.yml](.github/workflows/release.yml)) executing multi-OS builds (Windows, macOS, Linux), running unit and behavioral GUI tests (`pytest`), packaging standalone desktop installers (`--onedir`) and OS packages, and publishing GitHub Release assets automatically on tag push.

#### macOS Support Tier (Release / Platform Policy)

The official support status for macOS builds—currently **best-effort (unsigned)**—signaling that Windows and Linux are blocking release gates while macOS releases remain non-blocking and may require clearing OS Gatekeeper quarantine before first launch.

#### Simulated Parity (Verification / Quality)

Automated verification of non-host OS code paths, path semantics, generated OS manifests, and case-insensitive filename constraints executed on Linux without requiring a native runner for the target OS.

#### Native Parity (Verification / Quality)

Verification performed on real hardware or a native runner for the target OS (such as Cocoa windowing, native packaging linkage, and OS quarantine/signing behavior).

#### Pre-Flight Validator (Domain Service / Diagnostics)

A system health checker that validates environment readiness (disk space, network connectivity, Playwright browser status, Tesseract OCR initialization, IMAP server connection, and user PII configuration format) prior to launching an ingestion job.

#### Sync History & Activity Log (Entity / Dashboard)

A persisted log of historical ingestion runs tracking execution dates, document counts, word counts, success rates, and upcoming scheduled sync times.

#### Configuration Exporter / Importer (Domain Service / Utility)

A portability utility that allows users to import and export pipeline configurations (`.json`), automatically scrubbing all PII during export.

#### Delta Sync (Domain Service / Operation)

The process of comparing current extracted content hashes against the `Ingestion State`, identifying added/modified/deleted content, and executing incremental updates against NotebookLM.

### Dry-Run Execution (Domain Service / Diagnostic Mode)

A non-destructive test mode that verifies external integrations (Google auth, Playwright selectors, gated registration form filling, AOL IMAP verification polling, and document consolidation) and outputs diagnostic logs and screenshots without uploading files to NotebookLM or mutating `state.json`.

#### Audio Overview Artifact (Entity / Asset)

A generated audio file (e.g. MP3/WAV) produced by NotebookLM synthesizing consolidated sources into a conversational podcast overview.

#### Podcast Host Profile (Value Object)

A value object defining host focus prompts, tone, target audio length, and language parameters for Audio Overview studio generation.

#### Studio Transcript Model (Entity / Text)

A structured, time-coded transcript accompanying an Audio Overview, mapping speaker turns and text segments.

#### Citation Lineage Graph (Domain Service / Lineage)

A traceability model connecting claims in synthesized Audio Overviews and transcripts back to original source document chunks and context metadata.

#### Configurable Storage Workspace (Domain Service / UX)

Configurable target directories (`state_dir` and `downloads_dir`) managed via the desktop setup wizard and GUI settings view, enabling users to choose custom locations for storing state data (`state.json`, session checkpoints) and downloaded audio/video media files and transcripts.

#### Multi-Platform Media Extractor (Domain Service / Extractor)

An extended media extraction service supporting Apple Podcasts (shows/episodes), YouTube videos, and Vimeo videos/showcases, prioritizing native captions (YouTube captions, Vimeo VTT, Apple Podcast transcript tags) to retrieve text directly.

#### Playlist & Series Batch Processor (Domain Service / Automation)

A batch queue manager that automatically resolves and expands YouTube playlists/channels, Apple Podcast show feeds, and Vimeo showcases into individual episode/video items for bulk ingestion into target notebooks.

#### Audio STT Fallback Engine (Domain Service / Transcriber)

An automated audio download and speech-to-text fallback service ([audio_downloader.py](src/notebookbridge/services/audio_downloader.py)) that downloads media audio files when native transcripts are missing and transcribes speech into text using a local `$0.00` STT engine (`faster-whisper`) or optional NotebookLM native media passthrough.

#### Enriched Resource Metadata (Value Object / Format)

Comprehensive resource origin attributes (`scraped_at` timestamp, `creation_date`, `modification_date`, `resource_location` URL or file path, `author`/`channel`, `duration_seconds`, `file_format`) captured in `ContextMetadata` and formatted as standardized YAML headers in ingested Markdown sources.

#### Multi-Notebook Consolidation Service (Domain Service)

A multi-notebook aggregation process that extracts existing `SourceDocument` entities across two or more source notebooks, cleans boilerplate noise, prunes paragraph-level redundancies across notebooks, re-compacts content into size-optimized `ConsolidatedSource` bundles, and uploads them to an existing or newly auto-created destination notebook via `TargetProvider`.

#### Contextual Resource Recommendation Engine (Domain Service)

A semantic discovery component that synthesizes topic vectors from an existing notebook's sources alongside a user-provided description, queries web search services (`web_discovery.py`), ranks candidate URLs by semantic relevance while filtering out blacklisted domains and non-compliant URLs (`robots.txt`), and outputs an interactive checklist for one-click ingestion.

#### Single-Notebook Resource Compaction Service (Domain Service)

A post-ingestion optimization process that extracts all sources from a target notebook, strips boilerplate layout clutter, purges duplicated paragraphs across documents, re-chunks remaining text to fit `bundle_optimizer` word limits, creates a local timestamped backup of original sources, and updates the remote notebook via `TargetProvider`.

#### Dry-Run Compaction Preview (Value Object / Diagnostic Mode)

A non-destructive diagnostic execution mode that calculates projected compaction statistics (word count savings, paragraph deduplication rates, bundle count reduction) for single-notebook or multi-notebook consolidation without mutating local archives, `state.json`, or remote target notebooks.

#### Visual Setup Wizard & Live Monitor (GUI Component / UX)

The step-by-step setup controllers (`SetupWizardController` in [wizard.py](src/notebookbridge/gui/wizard.py), `VisualSetupWizard` in [bookmark_wizard.py](src/notebookbridge/gui/bookmark_wizard.py)) and state inspection view-model (`SourceInspectorDashboard` in [dashboard.py](src/notebookbridge/gui/dashboard.py)) rendered inside the **Universal Cross-Device GUI Application** ([universal_app.py](src/notebookbridge/gui/universal_app.py)).
_Avoid_: `FirstRunSetupWizard`

#### Cross-Platform Non-Technical Desktop GUI Application (Superseded)

A previously planned `CustomTkinter` windowed desktop shell (`desktop_app.py`, Capability 23) that was superseded by the **Universal Cross-Device GUI Application** ([universal_app.py](src/notebookbridge/gui/universal_app.py)).
_Avoid_: `CustomTkinter Desktop App`, `desktop_app.py`, `Legacy Desktop GUI`

#### Universal Cross-Device GUI Application (GUI Component / UX)

The single canonical [Flet](https://flet.dev)-powered desktop GUI ([universal_app.py](src/notebookbridge/gui/universal_app.py)) launching by default as a standalone native desktop window via `flet-desktop` (`--web` fallback for headless/CI environments) with visible vertical scrolling, Material 3 **Theme Mode** parity (`System`, `Light`, `Dark`), and 1-click error bug reporting. Organizes user workflows around five primary navigation destinations — **Add & Sync Sources** (3-screen standalone wizard), **Source Library**, **Compact a Notebook**, **Merge Notebooks**, and **Settings & Tools** — without a persistent top-bar `Active Notebook` field.
_Avoid_: `CustomTkinter Desktop App`, `desktop_app.py`, `6-workspace technical tabs`, `Audio Studio`, `Quick Ingest`, `UC-1`, `UC-2`, `UC-3`, `ST-1`, `ST-2`, `ST-3`, `Active Notebook`

#### Primary Workflow (GUI / CLI Navigation Unit)

A top-level, user-goal destination exposed directly in the main GUI navigation rail and mobile bar (**Add & Sync Sources**, **Source Library**, **Compact a Notebook**, **Merge Notebooks**, **Settings & Tools**) without internal `"Use Case"` or `"UC-*"` labels.
_Avoid_: `Primary Use Case`, `UC-1`, `UC-2`, `UC-3`, `Import, Process & Export`, `Update Notebook`

#### Settings & Tools (GUI Navigation Unit)

The fifth primary GUI destination consolidating optional **Setup & Preferences**, **Connections & Auth**, **Activity Log & Metrics**, and **Diagnostics & Bug Report** (including the global error banner's `Dismiss`, `Technical Details`, and 1-click **`Create GitHub Issue`** actions) with active-tab orientation, never blocking application use on startup.
_Avoid_: `ST-1`, `ST-2`, `ST-3`, `Hidden Settings Popup Menu`, `Clear Error`

#### Add & Sync Sources (3-Screen Wizard)

The primary three-screen ingestion and sync wizard ([add_sync_wizard.py](src/notebookbridge/gui/views/add_sync_wizard.py)) replacing single-page stacked cards: Screen 1 (**Choose Sources** via wrapped multi-select source chips and interactive **Cloud Drive Browser**), Screen 2 (**Clean, Compact & Inspect** with lossless round-trip verification `uncompact(compact(docs)) == docs`), and Screen 3 (**Choose Destinations & Sync** into target-agnostic **Source Library** folders and 0, 1, or multiple external targets).

#### Preview & Confirm (Compaction & Merge Modal)

A pre-commit confirmation dialog surfaced by **Compact a Notebook** and **Merge Notebooks** before writing bundles or deleting/replacing destinations, presenting projected word counts, unextractable items warnings, and an explicit overwrite checkbox when a destination already exists.

#### Theme Mode (Value Object / UX Preference)

The user-selectable Material 3 visual appearance setting (`system`, `light`, or `dark`, defaulting to `system`) persisted in `config.json` and applied live across all semantic theme tokens without restarting the application.

#### JIT Destination Creation (UX / Target Provider Pattern)

An inline export-time action (`+ Create New...`) enabling users to provision a missing target destination ([Google NotebookLM](https://notebooklm.google.com) notebook, local folder, [Obsidian](https://obsidian.md) vault, [AnythingLLM](https://anythingllm.com) workspace, or connected cloud storage folder) directly inside the workflow that requires it.

#### System Health Check (Domain Service / Diagnostics)

An expanded preflight diagnostic check (`PreflightValidator`) verifying free disk space, writable storage directories, [Playwright](https://playwright.dev)/Chromium readiness, NotebookLM session validity, [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR availability, and network connectivity with per-check actionable feedback.
_Avoid_: `Disk-Only Preflight`

#### Web Monitoring Dashboard (GUI Component / Remote Server)

An optional [FastAPI](https://fastapi.tiangolo.com) + WebSocket remote monitoring UI and REST control gateway ([web_dashboard.py](src/notebookbridge/gui/web_dashboard.py)) rendering live pipeline status, real-time `EventHub` streams, and `SystemMetricsCollector` telemetry in a browser (`GET /`) and serving `REMOTE_SERVER` mode for the **Universal Cross-Device GUI Application**.
_Avoid_: `Primary Desktop GUI`

#### Live System Tray Status Monitor (Infrastructure Adapter / Observer)

An extended system tray component (`src/notebookbridge/adapters/tray_scheduler.py`) that observes pipeline execution states (`IDLE`, `SYNCING`, `PAUSED`, `ERROR`), dynamically updates OS tray status icons, and displays live tooltips and desktop notification popups.

#### Synthetic Batch Scale Test (Domain Service / Test Suite)

An offline integration test suite (`tests/e2e/test_batch_scale.py` / `@pytest.mark.batch_scale`) generating 50+ multi-format synthetic fixtures (PDF, Word, Excel, HTML, audio stubs) to validate pipeline throughput, memory management, and non-crashing error quarantining without network dependencies.

#### Synthetic Fidelity Corpus (Test Fixture Suite)

The deterministic, in-repo multi-format fixture suite under `tests/fixtures/fidelity/` (synthesized on demand with zero large committed binaries) used for offline regression testing of extraction fidelity and GUI–CLI parity.
_Avoid_: `External Golden Corpus`

#### External Golden Corpus (Test Fixture Suite)

A manifest-driven catalog of permissively licensed, real-world internet files (fetched on demand with SHA-256 verification and cached outside git) exercising nominal, edge, and exceptional extraction paths across all supported and legacy file formats to uncover real parser and ingestion bugs.
_Avoid_: `Synthetic Fidelity Corpus`

#### Multi-Backend Contract Test Suite (Domain Service / Test Suite)

Executable BDD Gherkin specifications (`tests/features/53_multi_backend_contracts.feature`) verifying REST/WebSocket API schema contracts and filesystem structures for AnythingLLM, Local RAG, and Obsidian vault exporters.

#### Preflight Session Health Checker (Domain Service / Diagnostics)

A fast HTTP diagnostic hook in `PreflightValidator` (<500ms) that inspects Google NotebookLM session cookie validity before batch ingestion, triggering desktop system tray re-authentication notifications when session expiry is detected.

#### Content Loss Guardrail (Domain Service / Safety Gate)

A verification mechanism within `PruningVerificationGuard` that computes named entity and topic retention scores before document deletion, quarantining documents if non-redundant information would be deleted without an explicit force-prune flag.

#### Local Notebook Source Extractor (Domain Service / Exporter)

A local archive exporter service (`LocalNotebookExporter`) that retrieves all source documents from a NotebookLM notebook (or target provider) and writes them to local disk as structured Markdown files with YAML frontmatter headers and optional inline bundle compaction.

#### Interface Drift Resilience Guard (Infrastructure Adapter / Anti-Fragility)

A selector resilience wrapper for `PlaywrightNotebookLMGateway` that provides dynamic fallback selector chains, pre-flight DOM validation, and diagnostic DOM snapshotting when external web interfaces undergo structural updates.

#### Ethical Performance Acceleration Engine (Domain Service)

An execution optimizer that accelerates multi-format document extraction, web fetching, and source compaction via parallel worker pools, async streaming, and content-addressed payload caching while strictly respecting ethical crawling rules (`robots.txt` compliance, rate limiting, and Fair Use limits).

#### Parallel Worker Pool (Infrastructure Adapter / Concurrency)

A high-throughput concurrency manager using `concurrent.futures` and `asyncio` task pools to process multi-format document parsing and network requests in parallel without exceeding system thread bounds or domain crawl delays.

#### Content-Addressed Payload Cache (Domain Service / Performance)

An in-memory and disk-backed cache using content SHA-256 digests to store extracted document artifacts, preventing redundant re-parsing and duplicate network requests during ingestion runs.

#### Zero-Copy Streaming Compactor (Domain Service / Performance)

A memory-efficient text compaction pipeline that streams large document bundles through paragraph deduplication and boilerplate scrubbing filters without loading entire large document trees into memory simultaneously.

#### Automated CVE Remediation Engine (Infrastructure / Build Automation)

A build-time security component (`pip-audit` + `uv lock`) that automatically scans Python project dependencies for known CVE vulnerabilities, bumps affected packages to non-vulnerable versions, and re-verifies quality gates (`pytest`, `ty check`, `ruff check`).

#### AST Security Analysis Guard (Infrastructure / Code Quality)

A static security checker (`bandit` + `ruff` security rules) integrated into local pre-commit hooks and CI pipelines that detects and auto-fixes AST-level code security flaws (e.g. unsafe temp files, shell injections, weak crypto algorithms).

#### CI Security Vulnerability Gate (Infrastructure / CI/CD)

A GitHub Actions workflow step ([.github/workflows/ci.yml](.github/workflows/ci.yml)) and local build gate ([scripts/build_packages.sh](scripts/build_packages.sh)) that halts build execution and generates diagnostic remediation logs whenever un-remediated high-severity security flaws or CVEs are introduced.

#### Transitive Dependency SBOM (Infrastructure / Release)

An SPDX 2.3 JSON inventory generated from [uv.lock](uv.lock) and installed package metadata containing the full transitive closure of Python runtime and test/audit dependencies, strictly excluding external SaaS web interfaces (`Google NotebookLM`, `AnythingLLM`, IMAP servers).

#### Source Watchlist (Aggregate / Monitoring)

A persisted collection of monitored external or local sources (web URLs, RSS/Atom feeds, media channels, local directories, cloud folders) paired with polling schedules and baseline content digests (`ETag`, `Last-Modified`, `ContentHash`).

#### Source Change Diff (Value Object / Monitoring)

A structured delta report (`added`, `modified`, `removed` sections) computed between a **Source Document**'s prior baseline snapshot and its newly extracted payload.

#### Change Digest Summary (Entity / Synthesis)

A Markdown "What's New" summary generated by NotebookLM from a **Source Change Diff** delta bundle and archived locally or dispatched via Tray and Webhook notifications.

#### Logical Content Hash (Value Object)

An immutable SHA-256 digest computed from a whitespace- and line-ending-normalized canonical representation of a **Source Document**'s text payload, enabling logically idempotent skip detection across formatting or newline-only edits while preserving semantic case and fenced code structure.

#### Document Version Family (Concept / Identity)

A normalized logical document identity derived from a **Source Document**'s title, filename, or origin URI stem after stripping recognized version, revision, or draft suffixes, used to detect when a strictly newer revision should replace a superseded older revision.

#### Periodic Report Exemption (Policy / Business Rule)

A domain rule excluding recurring time-period reports (annual, quarterly, fiscal-year, and periodic regulatory filings) from **Document Version Family** replacement so every reporting period remains preserved independently.

#### Mutation-Triggered Source Compaction (Policy / Domain Rule)

An invariant requiring that any source mutation within a **Notebook**—addition, version replacement, or deletion—triggers re-compaction and capacity-aware re-packing into under-capacity **Consolidated Source** bundles so notebook source slots remain consolidated.

#### Remote Notebook Inventory (Entity / Catalog)

The live catalog of existing target **Notebook**s and their contained remote sources discovered from a **Target Provider**, enabling human selection of a single update target or multiple merge sources.

#### Logical Lines of Code (LLOC) (Metric / Governance)

A style-independent count of executable Python logical statements measured separately across production source, test, and tooling directories while excluding blank lines, comments, whitespace, and docstrings.

#### Pre-Update Metadata Audit (Domain Service / Safety Gate)

An automated validation check executed before updating any external destination (**Google NotebookLM**, **Obsidian**, **AnythingLLM**, or **Local RAG**) that verifies each selected source's origin provenance, `Content Hash`, and target usage links, surfacing exact discrepancies and asking user confirmation to repair metadata prior to syncing.

#### Lossless Bundle Uncompaction (Domain Service / Invariant)

A deterministic reconstruction capability that parses embedded source boundary and YAML provenance markers inside a **Compacted Bundle** back into exact individual **Source Document** payloads and metadata, enabling round-trip equivalence verification (`uncompact(compact(docs)) == docs`) and clean bundle expansion when pulling from **Google NotebookLM**.

#### Connected Accounts (UX / Auth Registry)

A unified authentication and destination status registry supporting 1-click browser/OAuth sign-in, auto-detected local OS cloud folders ([Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)), NotebookLM sessions, and endpoint connection checks (**AnythingLLM**, **Local RAG**), surfaced both Just-In-Time and in **Settings & Tools**.

#### Target Pull / Reverse Sync (Workflow / Domain Service)

A non-destructive ingestion workflow that populates the local **Source Library** from existing external destinations (**Google NotebookLM** notebooks with automatic bundle uncompaction, **Obsidian** vault folders, **AnythingLLM** workspaces, and **Local RAG** collections), deduplicating by `Content Hash` and prompting on modified-content collisions.

#### Staged Source (Transient Entity / Wizard State)

An uncleaned, unpersisted input item held in **Add & Sync Sources** (grouped by ingestion origin—root folder, bookmark folder, seed URL, or media playlist) with hover metadata and content preview prior to cleaning, verification, and persistence as a **Source Document** in the **Source Library**.
_Avoid_: `Active Notebook Blob`, `Unverified Library Entry`

#### Transcription Waterfall (Domain Policy)

An automatic extraction precedence chain for scanned PDFs, images, and captionless audio/video—native text or creator captions first, then optional free Google AI Studio (Gemini) or **Google NotebookLM** browser transcription when authenticated via **Just-In-Time (JIT) Setup**, falling back to local Python OCR/STT (`Tesseract` / `faster-whisper`) with a visible attribution badge and **JIT Fallback Notice**.
_Avoid_: `Manual STT Toggle`, `Enable STT Fallback`

#### JIT Fallback Notice (UX Policy)

An explicit user-facing notification shown whenever skipping or canceling **Just-In-Time (JIT) Setup** causes NotebookBridge to switch to a lower-accuracy local fallback (such as local OCR/STT or local-only sync folders), explaining the quality trade-off and offering 1-click sign-in anytime.
_Avoid_: `Silent Fallback`

---

## Domain Architecture (DDD Contexts & Services)

### 1. Ingestion / Extractor Service (`Domain Service`)

Extracts raw content from specific data sources (Chrome Bookmarks, IMAP AOL Email, iPhone Exports, Web Pages, Bible API/HTML) and maps them into canonical `Source Document` domain entities.

### 2. Consolidation & Packaging Domain Service (`Domain Service`)

Aggregates `Source Document` entities into `Consolidated Source` files based on token/word count rules without splitting individual document boundaries.

### 3. NotebookLM Automation Gateway (`Infrastructure Adapter`)

A Playwright-backed adapter implementing the port to interact with NotebookLM web UI (authentication, notebook creation, source upload, source deletion).

### 4. Registration Automation Adapter (`Infrastructure Adapter`)

A Playwright + IMAP adapter that automates registration on gated websites using the `Gated Registration Profile` and verifies confirmation emails via AOL IMAP.
