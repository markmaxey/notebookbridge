# 2. Architecture Overview

## System Context Diagram (C4 Level 1)

The System Context diagram illustrates how the `notebooklm` ingestion pipeline interacts with users, target data sources, and external cloud services.

```mermaid
graph TB
    User["User / Research Team"]
    System["NotebookLM Ingestion Software Factory<br/>(src/notebooklm)"]
    NotebookLM["Google NotebookLM Web UI<br/>(External Service)"]
    WebSources["External Web / Feeds / Gated Sites<br/>(HTTP / RSS / IMAP)"]
    LocalVault["Local Markdown Archive / Obsidian Vault"]

    User -->|Configures jobs / launches GUI| System
    System -->|Automates source uploads via Playwright| NotebookLM
    System -->|Crawls pages & verifies gated registration| WebSources
    System -->|Exports consolidated Markdown & state.json| LocalVault
```

---

## Container Architecture (C4 Level 2)

The Container diagram depicts the high-level boundary containers and execution environments within the software factory.

```mermaid
graph TB
    subgraph Client Environment
        CLI["NotebookLM CLI / GUI Launcher<br/>(cli.py / gui/)"]
        DomainCore["Core Ingestion Engine<br/>(domain/ & services/)"]
        StateStore["JsonStateRepository<br/>(state.json)"]
        Diagnostics["Diagnostic Support Exporter<br/>(utils/diagnostics.py)"]
    end

    subgraph AdaptersLayer["Adapters & Extractor Layer"]
        Scraper["Dynamic Web Scraper<br/>(adapters/dynamic_scraper.py)"]
        Parsers["Multi-Format Extractor Engine<br/>(extractors/)"]
        OCR["Tesseract OCR & OpenCV Engine<br/>(adapters/ocr_engine.py)"]
        Gateway["Playwright Gateway Adapter<br/>(adapters/playwright_gateway.py)"]
        IMAP["Universal IMAP Adapter<br/>(adapters/imap_adapter.py)"]
        Gmail["Gmail Attachment Scraper<br/>(adapters/gmail_scraper.py)"]
        CloudStorage["Cloud Storage Scrapers<br/>(adapters/cloud_storage.py)"]
        Scheduler["System Tray Scheduler<br/>(adapters/tray_scheduler.py)"]
        CloudSync["Cloud Sync Gateway<br/>(adapters/cloud_sync.py)"]
    end

    CLI --> DomainCore
    CLI --> Diagnostics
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
2. **Dependency-First WSJF Roadmap (ADR 0009):** Layer 0 ([state.json](state.json) store, consolidation service, pre-flight validator, ethical crawler) is established as the foundational prerequisite before Layer 1–3 automation.
3. **Modern Python Toolchain Standard (`modern-python`):** Enforces `uv`, Python 3.11+, strict `ty check` typing, `ruff` formatting/linting, and `pytest` (>=80% coverage).
4. **Pre-Mortem Hardened Invariants:** Strict value object stringification (`ContentHash.__str__`), explicit `StateError` handling on corrupted JSON persistence, and SHA-256 slug prefixing in `ConsolidationService` to prevent bundle ID collisions.
