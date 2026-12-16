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

The Container diagram depicts the high-level boundary containers and execution environments within the software factory, including the 5-destination [Flet](https://flet.dev) GUI shell (`Update Notebook`, `Source Library [Planned]`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`), headless orchestration (`NotebookSyncCoordinator [Planned]`, `SourceLibraryService [Planned]`, `SyncLedgerService [Planned]`), live `WebDashboard` server (`REMOTE_SERVER` dispatch), `notebookbridge auth`, transitive `uv.lock` SBOM, `pip-audit`/`bandit` security scanning, and `$0.00` local `faster-whisper` STT / NotebookLM native media passthrough.

```mermaid
graph TB
    subgraph ClientEnv ["Client Environment (Desktop / Mobile / Localhost)"]
        CLI["NotebookBridge CLI Dispatcher<br/>(cli/__init__.py + auth + setup/library/health/bug-report)"]
        FletGUI["Flet 1.1.4 Standalone Desktop GUI<br/>(5 Destinations, theme.py [Planned], SourceLibraryView [Planned])"]
        WebDash["Live WebDashboard ASGI Server<br/>(gui/web_dashboard.py + /api/v1/jobs/ingest)"]
        DomainCore["Core Ingestion, Compaction & Orchestration Services<br/>(NotebookSyncCoordinator [Planned], SourceLibraryService [Planned])"]
        StateStore["SyncLedgerService & CAS Storage [Planned]<br/>(sync_ledger.json + audit.jsonl + .library/blobs)"]
        Diagnostics["Diagnostic Exporter, Bug Reporter & Security/SBOM<br/>(diagnostics.py, ci_security_gate.py, sbom.py)"]
    end

    subgraph AdaptersLayer ["Adapters & Extractor Layer"]
        Scraper["Dynamic & Recursive Web Scrapers<br/>(dynamic_scraper.py / recursive_url_crawler.py)"]
        Parsers["Multi-Format & Media Extractors<br/>(extractors/parsers.py & media.py)"]
        OCR["Tesseract OCR & Pillow Engine<br/>(adapters/ocr_engine.py)"]
        Gateway["TargetProvider & Playwright Gateways<br/>(targets.py / playwright_gateway.py)"]
        IMAP["Universal IMAP & Gmail Adapters<br/>(imap_adapter.py / gmail_scraper.py)"]
        CloudStorage["Cloud Storage Scrapers<br/>(adapters/cloud_storage.py)"]
        Scheduler["System Tray Scheduler<br/>(adapters/tray_scheduler.py)"]
        CloudSync["Multi-Account & Cloud Sync<br/>(adapters/cloud_sync.py)"]
    end

    CLI --> FletGUI
    CLI --> WebDash
    CLI --> DomainCore
    FletGUI --> DomainCore
    FletGUI -->|In-process Server & REMOTE_SERVER HTTP/WS| WebDash
    FletGUI --> Diagnostics
    DomainCore --> StateStore
    DomainCore --> Parsers
    DomainCore --> Scraper
    DomainCore --> Gateway
    Scheduler --> DomainCore
    CloudSync --> StateStore
```

---

## Component Architecture (C4 Level 3)

The Component diagram breaks down the module relationships within [src/notebookbridge/](../../src/notebookbridge/), highlighting Capabilities 33–35 headless services (`SourceLibraryService [Planned]`, `SyncLedgerService [Planned]`, `NotebookSyncCoordinator [Planned]`), Material 3 theme subsystem (`theme.py [Planned]`), view controllers (`SourceLibraryView [Planned]`), and retired legacy modules.

```mermaid
graph TB
    subgraph DomainLayer ["Domain Layer (Zero External Runtime Imports)"]
        Models["models.py<br/>(Notebook, SourceDocument, ContextMetadata)"]
        State["state.py<br/>(IngestionState, StateRepository Protocol)"]
        Protocols["protocols.py<br/>(NotebookLMGateway, AudioDownloadGatewayProtocol)"]
    end

    subgraph ServiceLayer ["Service Layer"]
        SourceLibSvc["source_library.py [Planned]<br/>(SourceLibraryService & CAS Blobs)"]
        SyncLedgerSvc["sync_ledger.py [Planned]<br/>(SyncLedgerService & Bipartite Ledger)"]
        SyncCoord["notebook_sync_coordinator.py [Planned]<br/>(NotebookSyncCoordinator Orchestration)"]
        SingleComp["notebook_compaction.py<br/>(SingleNotebookCompactionEngine)"]
        Validation["validation.py<br/>(PreflightValidator 6-Probe Health)"]
        Policy["policy.py<br/>(EthicalCrawlingPolicy)"]
        Checkpoint["checkpoint.py & session_recovery.py"]
        AudioSTT["audio_downloader.py<br/>(FasterWhisperSTTEngine & AudioSTTFallbackPipeline)"]
        SecGate["ci_security_gate.py<br/>(CISecurityGate + pip-audit/bandit)"]
    end

    subgraph AdapterGuiLayer ["Infrastructure Adapters, Packaging & GUI Layer"]
        JsonState["atomic_json_state.py<br/>(AtomicJsonStateRepository)"]
        PWGateway["playwright_gateway.py<br/>(PlaywrightNotebookLMGateway + Audio & Media)"]
        DynScraper["dynamic_scraper.py & html_cleaner.py"]
        IMAPAdapter["imap_adapter.py & gmail_scraper.py"]
        CloudStorage["cloud_storage.py"]
        ThemeMod["gui/theme.py [Planned]<br/>(Material 3 SemanticPalette & Themes)"]
        GuiShell["gui/universal_app.py, targets.py & views/ + config.py<br/>(5-Destination Shell, SourceLibraryView [Planned])"]
        WebDashComp["gui/web_dashboard.py<br/>(POST /api/v1/jobs/ingest)"]
        HelpLinker["gui/help_linker.py<br/>(Multi-Doc Help Linker & Local HTML Viewer)"]
        SBOMGenerator["packaging/sbom.py<br/>(uv.lock Transitive SPDXSBOMGenerator)"]
        DistMatrix["packaging/distribution.py"]
        PresetsLib["presets/library.py<br/>(encrypted_vault.py & virality.py retired in Cap 34)"]
    end

    SyncCoord --> SourceLibSvc
    SyncCoord --> SyncLedgerSvc
    SyncCoord --> SingleComp
    SyncCoord --> PWGateway
    SourceLibSvc --> Models
    SyncLedgerSvc --> JsonState
    JsonState -.->|implements| State
    PWGateway -.->|implements| Protocols
    Validation --> Models
    Checkpoint --> JsonState
    PWGateway --> Models
    DynScraper --> Policy
    DynScraper --> Models
    AudioSTT --> PWGateway
    GuiShell --> ThemeMod
    GuiShell --> SyncCoord
    GuiShell --> PWGateway
    GuiShell --> WebDashComp
    GuiShell --> PresetsLib
    GuiShell --> HelpLinker
```

---

## Key Design Decisions & ADR Traceability

1. **Layered DDD Architecture ([ADR 0001](../adr/0001-notebooklm-ingestion-architecture.md) & [ADR 0013](../adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md)):** Domain logic in [src/notebookbridge/domain/](../../src/notebookbridge/domain/) has zero third-party dependencies, making state tracking and document consolidation unit-testable in isolation.
2. **Dependency-First WSJF Roadmap ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md)):** Capabilities 0–32 are implemented and verified; Capabilities 33–35 establish the Shared Source Library, Streamlined Workflows, Diagnostics, and Material 3 Ergonomic GUI (see the scenario atlas in [8_Scenarios_View.md](8_Scenarios_View.md)).
3. **Modern Python Toolchain Standard (`modern-python`):** Enforces `uv`, Python 3.11+, strict `uv run ty check` typing, `ruff` formatting/linting, `pytest-bdd` (>=80% coverage), and `Pillow` image preprocessing (`PIL`).
4. **Unified Flet GUI & Two-Tier E2E ([ADR 0014](../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)):** Adaptive views share synchronized `GuiWorkspaceState`, event-loop-safe `PipelineCoordinator`, and decoupled [src/notebookbridge/gui/targets.py](../../src/notebookbridge/gui/targets.py) target factories.
5. **Standalone Desktop & Use-Case Architecture ([ADR 0016](../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)):** Transitions to native `flet-desktop` (`ft.AppView.FLET_APP`), retiring GUI `Audio Studio` while keeping media ingestion inside unified flows, with minimal `config.json` + JIT prompts.
6. **Shared Source Library, Streamlined Workflows & Material 3 Ergonomics ([ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), Capabilities 33–35):** Headless services (`SourceLibraryService [Planned]`, `SyncLedgerService [Planned]`, `NotebookSyncCoordinator [Planned]`) decouple state and CAS blob storage from UI. Material 3 visual system (`theme.py [Planned]`) ensures WCAG AA contrast, and zero-blocker `platformdirs` storage defaults allow immediate launch into the 5-destination shell while retiring legacy workspaces (`gui/workspaces/`), encrypted vaults, and unused preset sharing.
