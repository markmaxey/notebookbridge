# 2. Architecture Overview

## Table of Contents

- [System Context Diagram (C4 Level 1)](#system-context-diagram-c4-level-1)
- [Container Architecture (C4 Level 2)](#container-architecture-c4-level-2)
- [Component Architecture (C4 Level 3)](#component-architecture-c4-level-3)
- [Key Design Decisions & ADR Traceability](#key-design-decisions--adr-traceability)

## System Context Diagram (C4 Level 1)

The System Context diagram illustrates how the [src/notebookbridge/](../../src/notebookbridge/) ingestion software factory interacts with desktop/mobile GUI users, CLI operators, target data sources, and external AI/cloud backends.

```mermaid
graph TB
    User["User / Research Team<br/>(Desktop, Mobile, Browser)"]
    System["NotebookBridge Universal Software Factory<br/>(5-Destination Flet GUI & CLI)"]
    NotebookLM["Google NotebookLM / AnythingLLM / LocalRAG<br/>(Target Backends)"]
    WebSources["External Web / Feeds / IMAP / Media / Cloud<br/>(HTTP / RSS / IMAPS)"]
    LocalVault["Local Source Library, CAS Blobs (.library/blobs),<br/>Obsidian Vault & sync_ledger.json"]

    User -->|Runs Standalone Flet Desktop GUI, WebDashboard, or CLI| System
    System -->|Uploads consolidated bundles & native media via TargetProvider| NotebookLM
    System -->|Crawls pages, feeds, email, & media| WebSources
    System -->|Saves uncompacted library sources, CAS blobs, & bipartite sync ledger| LocalVault
```

---

## Container Architecture (C4 Level 2)

The Container diagram depicts the high-level boundary containers and execution environments within the software factory, including the 5-destination [Flet](https://flet.dev) GUI shell (`Add & Sync Sources`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`), headless orchestration (`NotebookSyncCoordinator`, `SourceLibraryService`, `SyncLedgerService`, `MetadataAuditService`, `TargetPullService`, `AuthSessionManager`), live `WebDashboard` server (`REMOTE_SERVER` dispatch), `notebookbridge auth`, transitive `uv.lock` SBOM, `pip-audit`/`bandit` security scanning, and `$0.00` local `faster-whisper` STT / NotebookLM native media passthrough.

```mermaid
graph TB
    subgraph ClientEnv ["Client Environment (Desktop / Mobile / Localhost)"]
        CLI["NotebookBridge CLI Dispatcher<br/>(cli/__init__.py + auth + pull/setup/library/health/bug-report)"]
        FletGUI["Flet 1.1.4 Standalone Desktop GUI<br/>(5 Destinations, AddSyncWizardView, Centralized FilePicker)"]
        WebDash["Live WebDashboard ASGI Server<br/>(gui/web_dashboard.py + /api/v1/jobs/ingest)"]
        DomainCore["Core Ingestion, Compaction & Audit Services<br/>(NotebookSyncCoordinator, LosslessBundleCodec, MetadataAuditService)"]
        PullAuth["Connections & Bidirectional Pull<br/>(AuthSessionManager, TargetPullService)"]
        StateStore["SyncLedgerService & CAS Storage<br/>(sync_ledger.json v2 + audit.jsonl + .library/blobs)"]
        Diagnostics["Diagnostic Exporter, Bug Reporter & Security/SBOM<br/>(diagnostics.py, ci_security_gate.py, sbom.py)"]
    end

    subgraph AdaptersLayer ["Adapters & Extractor Layer"]
        Scraper["Dynamic & Recursive Web Scrapers<br/>(dynamic_scraper.py / recursive_url_crawler.py)"]
        Parsers["Multi-Format & Media Extractors<br/>(extractors/parsers.py & media.py)"]
        OCR["Tesseract OCR & Pillow Engine<br/>(adapters/ocr_engine.py)"]
        Gateway["TargetProvider & Playwright Gateways<br/>(targets.py / playwright_gateway.py)"]
        IMAP["Universal IMAP & Gmail Adapters<br/>(imap_adapter.py / gmail_scraper.py)"]
        CloudStorage["Cloud Drive Browser & Scrapers<br/>(adapters/cloud_storage.py)"]
        Scheduler["System Tray Scheduler<br/>(adapters/tray_scheduler.py)"]
        CloudSync["Multi-Account & Cloud Sync<br/>(adapters/cloud_sync.py)"]
    end

    CLI --> FletGUI
    CLI --> WebDash
    CLI --> DomainCore
    CLI --> PullAuth
    FletGUI --> DomainCore
    FletGUI --> PullAuth
    FletGUI -->|In-process Server & REMOTE_SERVER HTTP/WS| WebDash
    FletGUI --> Diagnostics
    DomainCore --> StateStore
    DomainCore --> Parsers
    DomainCore --> Scraper
    DomainCore --> Gateway
    PullAuth --> Gateway
    PullAuth --> CloudStorage
    PullAuth --> StateStore
    Scheduler --> DomainCore
    CloudSync --> StateStore
```

---

## Component Architecture (C4 Level 3)

The Component diagram breaks down the module relationships within [src/notebookbridge/](../../src/notebookbridge/), highlighting Capabilities 33–38 headless services (`SourceLibraryService`, `SyncLedgerService`, `NotebookSyncCoordinator`, `MetadataAuditService`, `LosslessBundleCodec`, `AuthSessionManager`, `TargetPullService`, `CloudDriveBrowserService`, and `AddSyncWizardView`).

```mermaid
graph TB
    subgraph DomainLayer ["Domain Layer (Zero External Runtime Imports)"]
        Models["models.py<br/>(Notebook, SourceDocument, ContextMetadata, OriginProviderKind)"]
        State["state.py<br/>(IngestionState, StateRepository Protocol)"]
        Protocols["protocols.py & target.py<br/>(NotebookLMGateway, TargetProvider)"]
    end

    subgraph ServiceLayer ["Service Layer"]
        SourceLibSvc["source_library.py<br/>(User Library Folders & CAS Blobs)"]
        SyncLedgerSvc["sync_ledger.py<br/>(SyncLedgerService v2 Ledger)"]
        SyncCoord["notebook_sync_coordinator.py<br/>(Orchestration & Audit Gate)"]
        MetaAudit["metadata_audit.py<br/>(MetadataAuditService)"]
        AuthMgr["auth_sessions.py<br/>(AuthSessionManager)"]
        PullSvc["target_pull.py<br/>(TargetPullService)"]
        SingleComp["consolidation.py & notebook_compaction.py<br/>(LosslessBundleCodec)"]
        Validation["validation.py<br/>(PreflightValidator 6-Probe Health)"]
        AudioSTT["audio_downloader.py<br/>(FasterWhisperSTTEngine)"]
        BrowserRT["browser_runtime.py [Planned]<br/>(BrowserRuntimeResolver)"]
        MediaWF["media_discovery.py & transcription_waterfall.py [Planned]<br/>(MediaDiscoveryService & MediaTranscriptionWaterfall)"]
    end

    subgraph AdapterGuiLayer ["Infrastructure Adapters, Packaging & GUI Layer"]
        JsonState["atomic_json_state.py<br/>(AtomicJsonStateRepository)"]
        PWGateway["playwright_gateway.py<br/>(Real DOM Operations)"]
        CloudStorage["cloud_storage.py<br/>(CloudDriveBrowserService)"]
        ThemeMod["gui/theme.py<br/>(Material 3 SemanticPalette)"]
        GuiShell["gui/universal_app.py & views/<br/>(AddSyncWizardView, Centralized FilePicker)"]
        WebDashComp["gui/web_dashboard.py<br/>(POST /api/v1/jobs/ingest)"]
        HelpLinker["gui/help_linker.py<br/>(Multi-Doc Help Linker)"]
        SBOMGenerator["packaging/sbom.py<br/>(SPDXSBOMGenerator)"]
    end

    SyncCoord --> SourceLibSvc
    SyncCoord --> SyncLedgerSvc
    SyncCoord --> MetaAudit
    SyncCoord --> SingleComp
    SyncCoord --> PWGateway
    PullSvc --> SyncLibSvc
    PullSvc --> SyncLedgerSvc
    PullSvc --> MetaAudit
    PullSvc --> SingleComp
    PullSvc --> PWGateway
    SourceLibSvc --> Models
    SyncLedgerSvc --> JsonState
    JsonState -.->|implements| State
    PWGateway -.->|implements| Protocols
    AuthMgr --> CloudStorage
    AuthMgr --> BrowserRT
    Validation --> Models
    PWGateway --> Models
    PWGateway --> BrowserRT
    CloudStorage --> BrowserRT
    AudioSTT --> PWGateway
    MediaWF --> AudioSTT
    MediaWF --> AuthMgr
    GuiShell --> ThemeMod
    GuiShell --> SyncCoord
    GuiShell --> PullSvc
    GuiShell --> AuthMgr
    GuiShell --> CloudStorage
    GuiShell --> WebDashComp
    GuiShell --> HelpLinker
```

---

## Key Design Decisions & ADR Traceability

1. **Layered DDD Architecture ([ADR 0001](../adr/0001-notebooklm-ingestion-architecture.md) & [ADR 0013](../adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md)):** Domain logic in [src/notebookbridge/domain/](../../src/notebookbridge/domain/) has zero third-party dependencies, making state tracking and document consolidation unit-testable in isolation.
2. **Dependency-First WSJF Roadmap ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md)):** Capabilities 0–38 are implemented and verified ([ADR 0017](../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md); see the scenario atlas in [8_Scenarios_View.md](8_Scenarios_View.md)).
3. **Modern Python Toolchain Standard (`modern-python`):** Enforces `uv`, Python 3.11+, strict `uv run ty check` typing, `ruff` formatting/linting, `pytest-bdd` (>=80% coverage), and `Pillow` image preprocessing (`PIL`).
4. **Unified Flet GUI & Two-Tier E2E ([ADR 0014](../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)):** Adaptive views share synchronized `GuiWorkspaceState`, event-loop-safe `PipelineCoordinator`, and decoupled [src/notebookbridge/gui/targets.py](../../src/notebookbridge/gui/targets.py) target factories.
5. **Standalone Desktop & Use-Case Architecture ([ADR 0016](../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)):** Transitions to native `flet-desktop` (`ft.AppView.FLET_APP`), retiring GUI `Audio Studio` while keeping media ingestion inside unified flows, with minimal `config.json` + JIT prompts.
6. **Shared Source Library, Streamlined Workflows & Material 3 Ergonomics ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), Capabilities 33–35):** Headless services (`SourceLibraryService`, `SyncLedgerService`, `NotebookSyncCoordinator`) decouple state and CAS blob storage from UI. Material 3 visual system (`theme.py`) ensures WCAG AA contrast, and zero-blocker `platformdirs` storage defaults allow immediate launch into the 5-destination shell.
7. **Target-Agnostic Library, Bidirectional Pull & 3-Screen Wizard ([ADR 0017](../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md), Capabilities 36–38):** Retires `<workspace_dir>/notebooks/<slug>/` disk coupling and `"Active Notebook"` / `"NotebookBridge Sync"` defaults, introduces `LosslessBundleCodec` + `MetadataAuditService` + real [Playwright](https://playwright.dev) DOM operations, adds `AuthSessionManager` + `CloudDriveBrowserService` + `TargetPullService`, and splits ingestion into a 3-screen `Add & Sync Sources` wizard with live NotebookLM Preview & Confirm and 1-click error-to-issue reporting.
8. **Fast `--onedir` Packaging, Single-Select Wizard, Waterfall & Behavioral QA ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), Capability 39 `[Planned]`):** Replaces `--onefile` extraction with `--onedir` bundles + lazy imports, introduces `BrowserRuntimeResolver` (system `msedge`/`chrome` + `platformdirs` cache), upgrades Screen 1 to single-select panels with OneDrive placeholder detection, auto-OCR PDFs, background `URL` crawls, and unselected Depth-0 bookmarks, adds `MediaDiscoveryService` + `MediaTranscriptionWaterfall`, centralizes `open_dialog`/`close_dialog` + `ListView` origin-tree virtualization, and adds AST UX/import gates + cold-start/fault Playwright E2E coverage.
9. **Add & Sync Redesign — Mixed File/Folder Browser, Browse Local Library & Bundle Inspector ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), Capability 46 `[Planned]`):** Replaces fragmented OS pickers on Screen 1 with a custom in-app Mixed Files & Folders Browser dialog supporting cross-navigation multi-select, async `500+`-capped folder counts, and an expandable plain-English per-file skip banner (`[Planned — Cap 46.1]`); adds a two-mode switcher (`Add New Sources | Browse Local Library`) with metadata filter chips and direct re-sync (`[Planned — Cap 46.2]`); and introduces a reusable two-column master-detail `BundleInspector` component with plain-English `Details` cards, `ft.Markdown` `File Content` rendering, and an Expand/Collapse full-screen overlay (`[Planned — Cap 46.3]`).
