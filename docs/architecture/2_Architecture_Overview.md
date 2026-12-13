# 2. Architecture Overview

## System Context Diagram (C4 Level 1)

The System Context diagram illustrates how the [src/notebookbridge/](../../src/notebookbridge/) ingestion software factory interacts with desktop/mobile GUI users, CLI operators, target data sources, and external AI/cloud backends.

```mermaid
graph TB
    User["User / Research Team<br/>(Desktop, Mobile, Browser)"]
    System["NotebookBridge Universal Software Factory<br/>(src/notebookbridge)"]
    NotebookLM["Google NotebookLM / AnythingLLM / LocalRAG<br/>(Target Backends)"]
    WebSources["External Web / Feeds / IMAP / Media / Cloud<br/>(HTTP / RSS / IMAPS)"]
    LocalVault["Local Markdown Archive / Obsidian Vault<br/>& state.json"]

    User -->|Runs Flet 6-Workspace GUI, WebDashboard, or CLI| System
    System -->|Uploads consolidated bundles via TargetProvider| NotebookLM
    System -->|Crawls pages, feeds, email, & media| WebSources
    System -->|Exports Obsidian Markdown, audio, & state.json| LocalVault
```

---

## Container Architecture (C4 Level 2)

The Container diagram depicts the high-level boundary containers and execution environments within the software factory, including the Capability 25 `[Planned]` 6-workspace Flet GUI shell and live `WebDashboard` server.

```mermaid
graph TB
    subgraph ClientEnv["Client Environment (Desktop / Mobile / Localhost)"]
        CLI["NotebookBridge CLI Dispatcher<br/>(cli/__init__.py)"]
        FletGUI["Flet 1.1.4 6-Workspace Universal GUI<br/>(gui/universal_app.py + workspaces/ [Planned])"]
        WebDash["Live WebDashboard ASGI Server<br/>(gui/web_dashboard.py + uvicorn [Planned])"]
        DomainCore["Core Ingestion, Compaction & Studio Services<br/>(domain/ & services/)"]
        StateStore["AtomicJsonStateRepository<br/>(state.json)"]
        Diagnostics["Diagnostic Exporter & Bug Reporter<br/>(utils/diagnostics.py & cli/bug_reporter.py)"]
    end

    subgraph AdaptersLayer["Adapters & Extractor Layer"]
        Scraper["Dynamic & Recursive Web Scrapers<br/>(dynamic_scraper.py / recursive_url_crawler.py)"]
        Parsers["Multi-Format & Media Extractors<br/>(extractors/parsers.py & media.py)"]
        OCR["Tesseract OCR Engine<br/>(adapters/ocr_engine.py)"]
        Gateway["TargetProvider & Playwright Gateways<br/>(target_provider.py / playwright_gateway.py)"]
        IMAP["Universal IMAP & Gmail Adapters<br/>(imap_adapter.py / gmail_scraper.py)"]
        CloudStorage["Cloud Storage Scrapers<br/>(adapters/cloud_storage.py)"]
        Scheduler["System Tray Scheduler<br/>(adapters/tray_scheduler.py)"]
        CloudSync["Multi-Account & Cloud Sync<br/>(adapters/cloud_sync.py)"]
    end

    CLI --> FletGUI
    CLI --> WebDash
    CLI --> DomainCore
    FletGUI --> DomainCore
    FletGUI -->|In-process Server & Shared EventHub| WebDash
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

The Component diagram breaks down the module relationships within `src/notebooklm/`.

```mermaid
graph TB
    subgraph "Domain Layer (Zero External Runtime Imports)"
        Models["models.py<br/>(Notebook, SourceDocument, ConsolidatedSource)"]
        State["state.py<br/>(IngestionState, StateRepository Protocol)"]
    end

    subgraph "Service Layer"
        Consolidation["consolidation.py<br/>(ConsolidationService)"]
        Validation["validation.py<br/>(PreflightValidator)"]
        Policy["policy.py<br/>(EthicalCrawlingPolicy)"]
        Checkpoint["checkpoint.py<br/>(CheckpointService)"]
    end

    subgraph "Infrastructure Adapters & GUI Layer"
        JsonState["json_state.py<br/>(JsonStateRepository)"]
        PWGateway["playwright_gateway.py<br/>(PlaywrightNotebookLMGateway)"]
        DynScraper["dynamic_scraper.py<br/>(DynamicWebScraper)"]
        HTMLCleaner["extractors/html_cleaner.py<br/>(clean_html_to_markdown, discover_rss_feeds)"]
        IMAPAdapter["imap_adapter.py<br/>(UniversalImapAdapter)"]
        GmailScraper["gmail_scraper.py<br/>(GmailAttachmentScraper)"]
        CloudStorage["cloud_storage.py<br/>(CloudStorageFactory)"]
        BookmarkWizard["gui/bookmark_wizard.py<br/>(BookmarkImporter)"]
        DesktopInstaller["gui/desktop_installer.py<br/>(DesktopInstallerGenerator)"]
        BugReporter["cli/bug_reporter.py<br/>(GitHubBugReporter)"]
        SBOMGenerator["packaging/sbom.py<br/>(SPDXSBOMGenerator)"]
        DistMatrix["packaging/distribution.py<br/>(PackageDistributionMatrix)"]
        PresetsLib["presets/library.py<br/>(PresetLibrary)"]
        ViralityEngine["presets/virality.py<br/>(ViralityShareEngine)"]
    end

    Consolidation --> Models
    JsonState -.->|implements| State
    Validation --> Models
    Checkpoint --> JsonState
    PWGateway --> Models
    DynScraper --> Policy
    DynScraper --> HTMLCleaner
    DynScraper --> Models
```

---

## Key Design Decisions & ADR Traceability

1. **Layered DDD Architecture (ADR 0001 & EGM Spec):** Domain logic in `src/notebooklm/domain/` has zero third-party dependencies, making state tracking and document consolidation unit-testable in isolation.
2. **Dependency-First WSJF Roadmap (ADR 0009):** Layer 0 (`state.json` store, consolidation service, pre-flight validator, ethical crawler) is established as the foundational prerequisite before Layer 1–3 automation.
3. **Modern Python Toolchain Standard (`modern-python`):** Enforces `uv`, Python 3.11+, strict `ty check` typing, `ruff` formatting/linting, and `pytest` (>=80% coverage).
4. **Pre-Mortem Hardened Invariants:** Strict value object stringification (`ContentHash.__str__`), explicit `StateError` handling on corrupted JSON persistence, and SHA-256 slug prefixing in `ConsolidationService` to prevent bundle ID collisions.
