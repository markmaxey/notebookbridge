# 8. +1 Scenarios View

The +1 Scenarios View binds together the Logical, Process, Development, and Physical views through end-to-end user journeys, the 6-affinity Capability→Feature atlas matching [`WorkspaceName`](../../src/notebookbridge/gui/state.py), executable BDD feature specifications detailed in [tests/features/README.md](../../tests/features/README.md), execution traces, and audit metrics.

## Table of Contents

- [1. Capability→Feature Affinity Atlas (Cap 0–35)](#1-capabilityfeature-affinity-atlas-cap-035)
  - [1.1 5-Destination Shell Architecture Mapping (Cap 33-35)](#11-5-destination-shell-architecture-mapping-cap-33-35)
- [2. Comprehensive System Use-Case Model](#2-comprehensive-system-use-case-model)
- [3. End-to-End Execution Trace: Scenario 1 — Pre-flight Health Check & Authentication](#3-end-to-end-execution-trace-scenario-1--pre-flight-health-check--authentication)
- [4. End-to-End Execution Trace: Scenario 2 — Extraction, Consolidation & REMOTE_SERVER Sync](#4-end-to-end-execution-trace-scenario-2--extraction-consolidation--remote_server-sync)
- [5. End-to-End Execution Trace: Scenario 3 — Delta State Tracking, Source Inspection & Diagnostics](#5-end-to-end-execution-trace-scenario-3--delta-state-tracking-source-inspection--diagnostics)
- [6. End-to-End Execution Trace: Scenario 4 — Security Scan & Transitive SBOM Verification](#6-end-to-end-execution-trace-scenario-4--security-scan--transitive-sbom-verification)
- [7. System Verification Targets & Quality Metrics](#7-system-verification-targets--quality-metrics)
- [8. Active Capabilities 33-46 Gherkin Traceability Atlas](#8-active-capabilities-33-46-gherkin-traceability-atlas)
  - [8.1 Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger](#81-capability-33-shared-source-library-metadata-selection--multi-notebook-sync-ledger)
  - [8.2 Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics](#82-capability-34-streamlined-workflows-zero-blocker-defaults--consolidated-diagnostics)
  - [8.3 Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views](#83-capability-35-material-3-visual-system-form-ergonomics--thread-safe-views)
  - [8.4 Capabilities 36–38: Target-Agnostic Library, Bidirectional Sync & 3-Screen Wizard](#84-capabilities-3638-target-agnostic-library-bidirectional-sync--3-screen-wizard)
  - [8.5 Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA (Planned)](#85-capability-39-fast-installer-packaging-non-technical-wizard-ux-jit-transcription-waterfall--behavioral-gui-qa-planned)
  - [8.6 Capability 40: Windows App, Ingestion Fidelity & GUI Hardening (Planned)](#86-capability-40-windows-app-ingestion-fidelity--gui-hardening-planned)
  - [8.7 Capability 41: Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates (Planned)](#87-capability-41-exhaustive-journey-verification-fault-corpus--ci-evidence-gates-planned)
  - [8.8 Capability 42: Core Reliability & Performance Hygiene (Planned)](#88-capability-42-core-reliability--performance-hygiene-planned)
  - [8.9 Capability 46: Add & Sync Redesign — Mixed File/Folder Browser, Browse Local Library & Bundle Inspector (Planned)](#89-capability-46-add--sync-redesign--mixed-filefolder-browser-browse-local-library--bundle-inspector-planned)

## 1. Capability→Feature Affinity Atlas (Cap 0–35)

Every Capability and Feature in [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md) maps to NotebookBridge's six canonical functional affinities (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`):

```mermaid
flowchart TB
    subgraph AffinitySetup ["1. Setup & Presets"]
        F02["0.2 Pre-Flight & PII"]
        F23["2.3 / 18.1 Setup Wizard"]
        F35["3.5 Multi-Account & Cloud Sync"]
        F114["11.4 Desktop UX & Bookmarks"]
        F118["11.8 Presets (Retired in Cap 34)"]
        F124["12.4 Vault (Retired in Cap 34)"]
        F151["15.1 State & Download Dirs"]
        F252["25.2 Setup Workspace"]
        F261A["26.1 auth CLI/GUI & Share Import"]
        F334["33.4 JIT Destination Creation"]
        F341["34.1 Streamline & Rebrand"]
        F342["34.2 Zero-Blocker Defaults"]
        F351["35.1 M3 Theme & 5-Dest Nav"]
        F352["35.2 Form Ergonomics"]
    end

    subgraph AffinitySources ["2. Sources & Discovery"]
        F03["0.3 Ethical Policy"]
        F13["1.3 Dynamic Scraper"]
        F21["2.1 Multi-Format Parsers"]
        F25["2.5 IMAP & 11.3 Gmail"]
        F26["2.6 Tesseract + Pillow OCR"]
        F115["11.5 Cloud Storage Scrapers"]
        F121["12.1 Recursive Crawler"]
        F131["13.1 & 16.2 Recommender"]
        F152["15.2-15.5 Media & Metadata"]
        F211["21.1-21.2 Parallel Extract & Cache"]
        F253["25.3 Sources Workspace"]
        F266["26.6 faster-whisper & NLM Media"]
        F271["27.1 Watchlist & Change Detection"]
        F331["33.1 Source Library Metadata"]
    end

    subgraph AffinityProcess ["3. Process & Targets"]
        F01["0.1 Consolidation & State"]
        F12["1.2 Playwright Gateway"]
        F91["9.1-9.3 Boilerplate, Dedup & Bundle"]
        F111["11.1 TargetProvider & 11.3 Modes"]
        F122["12.2 Clustering & 12.3 Webhooks"]
        F125["12.5 Pruning & 20.1 Guardrail"]
        F132["13.2 Redundancy & 21.3 Streaming"]
        F161["16.1 Merge & 16.3 Compaction"]
        F205["20.5 Selector Insulation"]
        F254["25.4 Process Workspace"]
        F261B["26.1 Default Gateways & REMOTE_SERVER"]
        F272["27.2 Diff Analyzer & Delta Packaging"]
        F273["27.3 NLM Summarization & Alerts"]
        F301["30.1 Logical Hash, Versioning & url"]
        F302["30.2 Mutation Compaction"]
        F311["31.1 Live NotebookLM List & Merge"]
        F332["33.2 Multi-Notebook Sync Ledger"]
        F333["33.3 Selective Pruning"]
    end

    subgraph AffinityStudio ["4. Audio Studio"]
        F141["14.1 Audio Studio & 14.2 Downloader"]
        F143["14.3 Citation Lineage"]
        F255A["25.5 Audio Studio Workspace"]
        F261C["26.1 Wired Audio/Download Gateways"]
    end

    subgraph AffinityMonitor ["5. Monitor & Extract"]
        F11["1.1 Resilience & 12.6 Checkpoints"]
        F22["2.2 Obsidian & 20.3 Extractor"]
        F32["3.2 Tray & 18.2 Live Monitor"]
        F51["5.1-7.2 WebDashboard & Metrics"]
        F244["24.4 Dual-Mode Progress"]
        F251["25.1 & 25.5 Monitor Workspace"]
        F314["31.4 OS Background Scheduling"]
    end

    subgraph AffinityDiagnostics ["6. State, Settings & Diagnostics"]
        F24["2.4 HelpLinker & 3.4 Source Inspector"]
        F31["3.1 Diagnostics & 11.6 Bug Reporter"]
        F33["3.3 PyInstaller & 11.7 Matrix/SBOM"]
        F81["8.1-8.2 Atomic State & Guard"]
        F112["11.2, 17.1 & 19.1-20.4 QA Suites"]
        F221["22.1-22.3 CVE/AST Security Gate"]
        F243["24.3 Config Overrides & 25.5 State Workspace"]
        F256["25.6-25.7 Two-Tier GUI E2E"]
        F261D["26.1 Error Banner, FilePicker & Token Modal"]
        F262["26.2 100% BDD, E2E Matrix & 3-OS CI"]
        F263["26.3 Real pip-audit/bandit & Live Probes"]
        F264["26.4 Transitive uv.lock SBOM"]
        F265["26.5 Affinity Docs, SemVer & Atlas"]
        F281["28.1 Nightly MacBook Pro CI"]
        F282["28.2 Flet Web Session Determinism"]
        F283["28.3 Linux Cross-OS Parity & Viewports"]
        F291["29.1 Folder READMEs, TOCs & Links"]
        F292["29.2 9-Domain Gherkin & Drift Guard"]
        F293["29.3 Traceability Atlas"]
        F294["29.4 Docs-Only PR Review Gate"]
        F303["30.3 Cross-OS & WSL Hardening"]
        F304["30.4 TD-001/002/003/021 Fixes"]
        F312["31.2 CLI-GUI Parity (Quick Ingest Retired)"]
        F313["31.3 User-First Docs & LLOC"]
        F343["34.3 Health Check & Bug Report"]
        F344["34.4 Help Link & Scroll Fix"]
        F345["34.5 Synthetic Corpus Builders"]
        F353["35.3 Thread-Safe Views"]
    end

    AffinitySetup --> AffinitySources
    AffinitySources --> AffinityProcess
    AffinityProcess --> AffinityStudio
    AffinityProcess --> AffinityMonitor
    AffinityDiagnostics -.-> AffinitySetup
    AffinityDiagnostics -.-> AffinitySources
    AffinityDiagnostics -.-> AffinityProcess
```

### 1.1 5-Destination Shell Architecture Mapping (Cap 33-35)

```mermaid
flowchart TB
    subgraph UseCases ["5 Primary Destinations (Cap 33-38)"]
        DEST1["Add & Sync Sources (replaces Update Notebook)"]
        DEST2["Source Library"]
        DEST3["Compact a Notebook"]
        DEST4["Merge Notebooks"]
        DEST5["Settings & Tools"]
    end
    DEST1 --> DEST2
    DEST2 --> DEST3
    DEST3 --> DEST4
    DEST5 -.-> DEST1
```

Per Capabilities 33–38 and [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), GUI navigation consolidates from the legacy layout into **5 Primary Destinations** (`Add & Sync Sources`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, and `Settings & Tools`), retiring legacy `gui/workspaces/`, `encrypted_vault.py`, `virality.py`, `Quick Ingest`, and `Default Export Target`. See [tests/features/README.md](../../tests/features/README.md) for the complete Cap `0`–`35` mapping and Tier 1 E2E `.feature` contracts.

---

## 2. Comprehensive System Use-Case Model

```mermaid
flowchart LR
    User["Software Factory Operator"]
    Admin["System Administrator / CI"]
    TargetWeb["External Web / AI Backends"]

    subgraph Cap0to24Cases ["Capabilities 0-24 Core Use Cases"]
        UC1("Pre-Flight Health & PII Validation")
        UC3("Consolidate & Deduplicate Bundles")
        UC5("Inspect & Update Atomic state.json")
        UC7("Playwright NotebookLM & Multi-Target Upload")
        UC11("Multi-Format, OCR, IMAP, Cloud & Media Extraction")
        UC30("Audio Studio & Citation Lineage Verification")
    end

    subgraph Cap25Cases ["Capability 25 Use Cases (Completed)"]
        UC39("Navigate 6-Workspace Flet GUI on Desktop and Mobile")
        UC40("Execute All Workspaces via Real Backend Services")
        UC44("Run Two-Tier Control-Tree & Chromium Browser E2E")
    end

    subgraph Cap26Cases ["Capability 26 Use Cases (Completed)"]
        UC45("Authenticate via notebookbridge auth & Wired Gateways")
        UC46("Dispatch REMOTE_SERVER Jobs & Inspect Tokens / Error Banner")
        UC47("Enforce 100% Gherkin BDD & 3-OS CI PyInstaller Smoke")
        UC48("Run Real pip-audit/bandit Gates & Unmocked Live Probes")
        UC49("Generate Transitive uv.lock SPDX 2.3 SBOM")
        UC50("Transcribe via $0.00 faster-whisper or NLM Passthrough")
    end

    subgraph Cap27Cases ["Capability 27 Use Cases (Implemented)"]
        UC54("Monitor Watchlist via ETag & SHA-256")
        UC55("Package Section Diffs and Delta Bundles")
        UC56("Summarize Changes in NotebookLM & Dispatch Alerts")
    end

    subgraph Cap28Cases ["Capability 28 Use Cases (Implemented)"]
        UC51("Verify MacBook Pro arm64 and Intel x86_64 Nightly CI")
        UC52("Isolate Per-Session Flet Web Apps & Condition Waits")
        UC53("Simulate Spawn, Symlinks, Mocked OS & Viewports on Linux")
    end

    subgraph Cap33to35Cases ["Capabilities 33-35 Use Cases"]
        UC57("Filter, Sort & Reuse Source Library Documents")
        UC58("Multi-Notebook Compaction & Bipartite Sync Ledger")
        UC59("Two-Phase Selective Pruning & Safe Local Deletion")
        UC60("JIT Destination Picker & Inline Creation")
        UC61("Streamlined Workflows & Zero-Blocker Defaults")
        UC62("6-Probe Health Check & Zero-gh Bug Report")
        UC63("Material 3 Theme & 5-Destination Shell")
        UC64("Ergonomic Forms & Thread-Safe Background Tasks")
    end

    User --> UC1
    User --> UC3
    User --> UC5
    User --> UC7
    User --> UC11
    User --> UC30
    User --> UC39
    User --> UC40
    User --> UC45
    User --> UC46
    User --> UC50
    User --> UC52
    User --> UC54
    User --> UC55
    User --> UC56
    User --> UC57
    User --> UC58
    User --> UC59
    User --> UC60
    User --> UC61
    User --> UC62
    User --> UC63
    User --> UC64

    Admin --> UC44
    Admin --> UC47
    Admin --> UC48
    Admin --> UC49
    Admin --> UC51
    Admin --> UC53
    Admin --> UC62

    UC7 --> TargetWeb
    UC11 --> TargetWeb
    UC50 --> TargetWeb
    UC54 --> TargetWeb
    UC56 --> TargetWeb
    UC58 --> TargetWeb
    UC59 --> TargetWeb
    UC60 --> TargetWeb
```

---

## 3. End-to-End Execution Trace: Scenario 1 — Pre-flight Health Check & Authentication

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant GUI as Flet Universal GUI
    participant CLI as notebookbridge CLI
    participant Val as PreflightValidator
    participant PW as PlaywrightNotebookLMGateway

    alt CLI Execution Mode
        Operator->>CLI: notebookbridge test-health --path . --min-disk-gb 1.0
        CLI->>Val: check_environment_health(path=".", min_disk_gb=1.0)
        Val-->>CLI: ValidationResult(is_valid=True)
        Operator->>CLI: notebookbridge auth
        CLI->>PW: authenticate()
        PW-->>CLI: True (Session cookies persisted)
    else GUI Diagnostics Mode
        Operator->>GUI: Click Run Preflight / Check Session Health / Authenticate
        GUI->>Val: check_session_health(user_data_dir)
        Val-->>GUI: ValidationResult(status_code, latency_ms, redirected)
    end
```

---

## 4. End-to-End Execution Trace: Scenario 2 — Extraction, Consolidation & `REMOTE_SERVER` Sync

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant CLI as notebookbridge CLI / GUI
    participant Parser as CompositeDocumentParser
    participant CS as ConsolidationService
    participant Web as WebDashboard Jobs Endpoint
    participant Target as TargetProvider

    Operator->>CLI: notebookbridge consolidate / Execute Ingestion Job
    CLI->>Parser: parse(file_path)
    Parser-->>CLI: SourceDocument
    CLI->>CS: consolidate(documents, max_words=500000)
    CS-->>CLI: list[ConsolidatedSource]
    alt REMOTE_SERVER Mode
        CLI->>Web: POST /api/v1/jobs/ingest
        Web->>Target: ensure_notebook_exists & upload_document
        Target-->>Web: remote_doc_id
        Web-->>CLI: Summary & WebSocket events
    else LOCAL_ENGINE Mode
        CLI->>Target: ensure_notebook_exists & upload_document
        Target-->>CLI: remote_doc_id
    end
```

---

## 5. End-to-End Execution Trace: Scenario 3 — Delta State Tracking, Source Inspection & Diagnostics

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant GUI as StateDiagnosticsWorkspace
    participant CLI as notebookbridge CLI
    participant Repo as AtomicJsonStateRepository
    participant Dash as SourceInspectorDashboard

    Operator->>CLI: notebookbridge sync-state --state-file state.json --source-id doc_101
    CLI->>Repo: load() & register_source(...) & save()
    Repo-->>CLI: Saved atomically
    Operator->>GUI: Click Inspect on State Inspector row
    GUI->>Dash: get_detailed_source_inspection("doc_101")
    Dash-->>GUI: char_count, word_count, estimated_tokens, preview
    GUI-->>Operator: Render AlertDialog modal
```

---

## 6. End-to-End Execution Trace: Scenario 4 — Security Scan & Transitive SBOM Verification

```mermaid
sequenceDiagram
    autonumber
    actor Maintainer as Maintainer / CI Matrix
    participant Gate as scripts/validate_all.sh & CI
    participant Sec as CISecurityGate
    participant CVE as CVEAuditService pip-audit
    participant AST as ASTSecurityService bandit
    participant SBOM as SPDXSBOMGenerator

    Maintainer->>Gate: ./scripts/validate_all.sh
    Gate->>Sec: run_project_security_scan("src")
    Sec->>CVE: audit_dependencies(strict=...)
    Sec->>AST: run_remediation("src") & bandit -c pyproject.toml
    Sec-->>Gate: CISecurityReport(exit_code=0/1)
    Gate->>SBOM: export_sbom_json("dist/sbom.spdx.json")
    SBOM-->>Gate: Transitive SPDX 2.3 JSON from uv.lock (no SaaS nodes)
```

---

## 7. System Verification Targets & Quality Metrics

| Verification Gate / Metric | Target Threshold | Scope |
| :--- | :--- | :--- |
| **Gherkin BDD Compliance** | 100% `@scenario` functions (`0` plain `def test_*`) | All files under [tests/](../../tests/) |
| **Test Coverage** | >= 80% branch/line coverage (`pytest --cov=notebookbridge`) | [src/notebookbridge/](../../src/notebookbridge/) |
| **Static Type Safety (`ty check`)** | 0 errors | `uv run ty check` |
| **Code Formatting & Linting (`ruff`)** | 0 lint/format violations | `uv run ruff check . && uv run ruff format --check .` |
| **Security Vulnerability Gate** | 0 un-remediated high CVEs or AST flaws | `CISecurityGate.run_project_security_scan()` |
| **[Mermaid](https://mermaid.js.org) Diagram Syntax** | 0 parse errors | `validate-mermaid docs/architecture/*.md` |
| **Folder READMEs, TOCs & 3rd-Party Links** | 100% tracked folders indexed; active docs `>= 80` lines / `>= 4` headings have TOC | `scripts/verify_docs_integrity.py` (Cap 29.1) |
| **Gherkin 9-Domain Parity & Drift Guard** | 0 root `.feature` / `test_*.py` files; 1:1 domain parity (`Planned` exempted) | `scripts/verify_docs_integrity.py` (Cap 29.2) |
| **Capability -> Feature -> Gherkin Traceability** | 100% Cap 0–40 mapping verified in `tests/features/README.md` | `scripts/verify_docs_integrity.py` (Cap 29.3 / Cap 35 / Cap 38 / Cap 39 / Cap 40) |

---

## 8. Active Capabilities 33-46 Gherkin Traceability Atlas

All implemented feature specifications (`Cap 33–38`) are organized across the canonical domain structure in [tests/features/README.md](../../tests/features/README.md) matching [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md):

### 8.1 Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger
**Capability AC:** Users filter/sort uncompacted local sources by rich metadata, push subsets to multiple [Google NotebookLM](https://notebooklm.google.com) notebooks with export-time compaction, create missing destinations inline, and selectively remove remote sources or delete local files with full provenance mapping.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **33.4** JIT Destination Picker & Inline Creation | Prompt export destinations JIT and create missing targets inline | [jit_destination_creation.feature](../../tests/features/setup_presets/jit_destination_creation.feature) | 21 | 2 | 10.5 | Done |
| 2 | **33.2** Multi-Notebook Compaction & Sync Ledger | Compact per NotebookLM target and record bipartite ledger | [multi_notebook_sync_ledger.feature](../../tests/features/processing_targets/multi_notebook_sync_ledger.feature) | 27 | 3 | 9.0 | Done |
| 3 | **33.1** Source Library & Metadata Filtering/Sorting | List, filter, and sort local sources by timestamps, location, and type | [source_library_metadata.feature](../../tests/features/sources_discovery/source_library_metadata.feature) | 24 | 3 | 8.0 | Done |
| 4 | **33.3** Selective Remote Pruning & Safe Local Deletion | Remove from NotebookLM (re-packing bundles) or delete locally safely | [selective_source_pruning.feature](../../tests/features/processing_targets/selective_source_pruning.feature) | 24 | 3 | 8.0 | Done |

#### Capability 33 Gherkin Traceability
- **33.1** `Source Library Metadata Filtering and Sorting` ([source_library_metadata.feature](../../tests/features/sources_discovery/source_library_metadata.feature)):
  - `Scenario: Filter local sources by original timestamp range, processed timestamp range, location, and content type`
  - `Scenario: Sort matching source subset by metadata columns and reuse items linked to other notebooks`
- **33.2** `Multi-Notebook Compaction and Sync Mapping Ledger` ([multi_notebook_sync_ledger.feature](../../tests/features/processing_targets/multi_notebook_sync_ledger.feature)):
  - `Scenario: Keep local disk sources uncompacted while packing bundles per NotebookLM target on sync`
  - `Scenario: Update multiple NotebookLM notebooks from one subset and record bipartite ledger mappings`
- **33.3** `Selective Remote Removal and Safe Local Deletion` ([selective_source_pruning.feature](../../tests/features/processing_targets/selective_source_pruning.feature)):
  - `Scenario: Remove a source subset from one NotebookLM notebook and immediately re-pack affected composite bundles`
  - `Scenario: Delete local sources with linked-notebook warning and opt-in remote removal checkbox`
- **33.4** `Just-In-Time Destination Selection and Inline Creation` ([jit_destination_creation.feature](../../tests/features/setup_presets/jit_destination_creation.feature)):
  - `Scenario: Create a missing NotebookLM notebook, local/Obsidian folder, workspace, or cloud folder inline during export`

### 8.2 Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics
**Capability AC:** Users launch immediately with OS-standard defaults, jargon-free workflows, working vertical scroll/Help/Switch Notebook controls, expanded System Health Check, zero-`gh` GitHub Bug Reporting, and a Git-optimal static + builder test corpus.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **34.4** GUI Fixes: Help URI, Scrollbar & Switch Notebook | Valid Help link, main-pane vertical scroll, and idle progress bar | [gui_navigation_scroll_and_help_e2e.feature](../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature) | 24 | 1 | 24.0 | Done |
| 2 | **34.1** Rebrand Update Notebook & Retire Legacy Clutter | Remove `UC`, Quick Ingest, Team Vault/RBAC, and Default Target | [gui_streamlining_and_rebrand.feature](../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature) | 24 | 2 | 12.0 | Done |
| 3 | **34.2** Zero-Blocker `platformdirs` Defaults & JIT Prompts | Auto-init storage paths and prompt missing values only JIT | [zero_blocker_jit_defaults.feature](../../tests/features/setup_presets/zero_blocker_jit_defaults.feature) | 24 | 2 | 12.0 | Done |
| 4 | **34.3** System Health Check & Non-`gh` Bug Report | Full preflight health check + browser/clipboard/zip bug reporter | [consolidated_health_and_bug_report.feature](../../tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature) | 21 | 2 | 10.5 | Done |
| 5 | **34.5** Git-Optimal Static & Deterministic Binary Corpus | Commit small text/DOM fixtures; synthesize binary inputs in Python | [git_optimal_test_corpus.feature](../../tests/features/packaging_ci/git_optimal_test_corpus.feature) | 18 | 2 | 9.0 | Done |

#### Capability 34 Gherkin Traceability
- **34.1** `GUI Workflow Rebrand and Legacy Surface Removal` ([gui_streamlining_and_rebrand.feature](../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature)):
  - `Scenario: Rebrand Import Process and Export to Update Notebook and purge UC labels from GUI`
  - `Scenario: Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI`
- **34.2** `Zero-Blocker Default Directories and True JIT Prompts` ([zero_blocker_jit_defaults.feature](../../tests/features/setup_presets/zero_blocker_jit_defaults.feature)):
  - `Scenario: Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker`
  - `Scenario: Prompt only for the specific missing credential or path at the moment an action needs it`
- **34.3** `System Health Check and Non-gh GitHub Bug Reporting` ([consolidated_health_and_bug_report.feature](../../tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature)):
  - `Scenario: System Health Check validates disk, writable paths, Playwright, session, OCR, and network`
  - `Scenario: Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, and opens browser without gh`
- **34.4** `GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix` ([gui_navigation_scroll_and_help_e2e.feature](../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature)):
  - `Scenario: Help button opens valid docs URI and anchor, main pane scrolls vertically, and Switch Notebook ends with idle progress`
- **34.5** `Git-Optimal Multi-Format Test Corpus` ([git_optimal_test_corpus.feature](../../tests/features/packaging_ci/git_optimal_test_corpus.feature)):
  - `Scenario: Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots`

### 8.3 Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views
**Capability AC:** Users navigate a 5-destination Material 3 Light/Dark shell with WCAG contrast, keyboard-friendly forms, plain-language feedback, Undo/confirmation safeguards, and thread-safe non-blocking updates.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **35.1** M3 Theme Parity, Hierarchy & 5-Dest Nav | Live System/Light/Dark theme, M3 scale, 5 primary nav items | [gui_theme_and_navigation.feature](../../tests/features/setup_presets/gui_theme_and_navigation.feature) | 21 | 2 | 10.5 | Done |
| 2 | **35.2** Form Ergonomics, Plain Copy & Safeguards | Keyboard submit, Undo/confirmations, plain-language copy | [gui_ergonomics_and_copy.feature](../../tests/features/setup_presets/gui_ergonomics_and_copy.feature) | 21 | 2 | 10.5 | Done |
| 3 | **35.3** Thread-Safe Updates & Thin View Services | UI-loop marshaling, busy locks, decoupled view services | [gui_async_and_service_boundaries.feature](../../tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature) | 24 | 3 | 8.0 | Done |

#### Capability 35 Gherkin Traceability
- **35.1** `Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation` ([gui_theme_and_navigation.feature](../../tests/features/setup_presets/gui_theme_and_navigation.feature)):
  - `Scenario: Switch between System, Light, and Dark themes with live WCAG-compliant token parity`
  - `Scenario: Navigate all five primary destinations with clear active indicators and accessible semantic labels`
- **35.2** `Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards` ([gui_ergonomics_and_copy.feature](../../tests/features/setup_presets/gui_ergonomics_and_copy.feature)):
  - `Scenario: Submit forms with Enter, browse Preferences paths, click inline help, and consolidate compaction controls`
  - `Scenario: Guard invalid merges, undo Clear Staged, confirm Reset Preferences, and show plain-language errors`
- **35.3** `Thread-Safe Targeted Updates, Busy States, and Thin View Services` ([gui_async_and_service_boundaries.feature](../../tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature)):
  - `Scenario: Dispatch background refreshes, scans, compactions, and merges without worker-thread UI crashes or double-click races`
  - `Scenario: Delegate compaction and merge orchestration from views to headless services with isolated notebook fallbacks`

### 8.4 Capabilities 36–38: Target-Agnostic Library, Bidirectional Sync & 3-Screen Wizard
Per [ADR 0017](../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and the approved [Capabilities 36–38 Spec](../archive/specs/2026-12-18-cap36-38-target-agnostic-library-and-wizard-gui-spec.md), all 11 features below are implemented and verified in [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md):

| Feature | Summary | `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **36.1** Target-Agnostic Library & Ledger | Retire per-notebook disk dirs; track origin + destination metadata in `sync_ledger.json` | [target_agnostic_ledger.feature](../../tests/features/core_domain/target_agnostic_ledger.feature) | Implemented |
| **36.2** Lossless Compaction & Round-Trip Tests | Assert full content + metadata pre-upload and `uncompact(compact(docs)) == docs` | [lossless_roundtrip_compaction.feature](../../tests/features/processing_targets/lossless_roundtrip_compaction.feature) | Implemented |
| **36.3** Pre-Update Metadata Audit Gate | Audit metadata before syncing targets; show mismatches & prompt to fix | [pre_update_metadata_audit.feature](../../tests/features/processing_targets/pre_update_metadata_audit.feature) | Implemented |
| **36.4** Real [Playwright](https://playwright.dev) NotebookLM Gateway | Real browse, create, upload, delete & post-upload remote source verification | [notebooklm_real_gateway.feature](../../tests/features/processing_targets/notebooklm_real_gateway.feature) | Implemented |
| **37.1** Easy Unified Connections & Auth | 1-click sign-in, OS cloud folder detection & Connections status panel | [unified_connections_auth.feature](../../tests/features/setup_presets/unified_connections_auth.feature) | Implemented |
| **37.2** Interactive Cloud Drive Browser | Browse [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com) & [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) with recursive folder scan | [cloud_drive_browser.feature](../../tests/features/sources_discovery/cloud_drive_browser.feature) | Implemented |
| **37.3** Bidirectional Target Pull | Populate Source Library from NotebookLM, [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com) & Local RAG | [bidirectional_target_pull.feature](../../tests/features/sources_discovery/bidirectional_target_pull.feature) | Implemented |
| **38.1** 3-Screen Wizard & No Active Notebook | Remove Active Notebook default; 3 standalone Back/Next screens + scrollbars | [wizard_navigation_and_scroll.feature](../../tests/features/e2e/wizard_navigation_and_scroll.feature) | Implemented |
| **38.2** Wrapped Multi-Select & Input Fixes | Fix collapsed inputs, wrap multi-select sources, unify FilePicker & reader | [gui_inputs_and_layout_parity.feature](../../tests/features/e2e/gui_inputs_and_layout_parity.feature) | Implemented |
| **38.3** Live Browser, Preview & Error Issue | Live NotebookLM picker, Preview & Confirm, Merge cleanup & 1-click Bug Issue | [gui_notebooklm_preview_and_issues.feature](../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature) | Implemented |
| **38.4** Real Playwright E2E & User Guides | Real typing/screenshot Playwright gates + refreshed README, User & Target Guides | [docs_guides_and_real_e2e.feature](../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature) | Implemented |

### 8.5 Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA (Planned)
Per the Goldfish-reviewed [Capability 39 Spec](../superpowers/specs/2026-12-19-cap39-gui-polish-packaging-spec.md) and [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), all 5 features below are planned for `v3.11.0`:

| Feature | Summary | `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **39.1** Fast Installer & System-Browser JIT Auth | `--onedir` installers, lazy imports, system Edge/Chrome `channel=` + persistent Chromium cache & unblock docs | [fast_installer_and_system_browser_auth.feature](../../tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature) | Planned |
| **39.2** Single-Select Sources, OneDrive & Crawls | Single-select panel, `Select Files`/auto-scan, OneDrive/OCR, hierarchical Depth-0 bookmarks & background `URL` crawls | [wizard_source_gathering_and_crawls.feature](../../tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature) | Planned |
| **39.3** Media Search, Playlists & Transcription Waterfall | Zero-key YouTube/Vimeo/Podcast browse, 1 source/video, description+transcript, Google-preferred waterfall & JIT notices | [media_browse_and_transcription_waterfall.feature](../../tests/features/audio_studio/media_browse_and_transcription_waterfall.feature) | Planned |
| **39.4** Origin-Tree Preview, All-View Polish & Help | Collapsible origin tree + preview pane, unified modals, Step 2 cleanup, 5-view async locks, `(i)` tips & `Help` docs | [gui_staged_tree_and_all_view_polish.feature](../../tests/features/e2e/gui_staged_tree_and_all_view_polish.feature) | Planned |
| **39.5** Behavioral GUI/CLI Parity & Visual QA Gate | Click-every-CTA [Playwright](https://playwright.dev) journeys, negative/modal invariants, frozen-binary probe & `1280x720` AI visual audit | [gui_behavioral_parity_and_visual_qa.feature](../../tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature) | Planned |

### 8.6 Capability 40: Windows App, Ingestion Fidelity & GUI Hardening (Planned)
Per the UX-approved [Capability 40 UX Contract](../superpowers/specs/2026-12-20-cap40-ux-contract.md), Goldfish-reviewed [Capability 40 Spec](../superpowers/specs/2026-12-20-cap40-windows-ingestion-gui-hardening-design.md), and [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), all 5 features below are planned:

| Feature | Summary | `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **40.1** `.doc` Magic-Byte Routing & OneDrive Hydration | OLE2 vs ZIP magic-byte sniffing + cancellable off-thread OneDrive hydration (`#16`, `NF-01`) | [cap40_doc_and_onedrive_hydration.feature](../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature) | Planned |
| **40.2** Full Source Content, Extraction Fidelity & Low-Yield PDF Guard | Preserve full `"content"` vs `[:280]` preview; NotebookLM-parity extraction (PDF/DOCX/PPTX/XLSX/podcast/video); low-yield warning & raw-PDF/URL passthrough (`#18`) | [cap40_pdf_preview_and_low_yield_guard.feature](../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature) | Planned |
| **40.3** Windows `UserChoice` Browser & Non-Automated Auth | Detect Windows `UserChoice` `ProgId`, `preferred_browser`, strip Linux sandbox flags, real subprocess sign-in (`#19`) | [cap40_browser_runtime_selection.feature](../../tests/features/security_resilience/cap40_browser_runtime_selection.feature) | Planned |
| **40.4** [Flet](https://flet.dev) `1.1.4` API, Services & AST Gate Zero | Replace removed Flet APIs, `ft.Semantics`, clear all 10 `audit_ux_patterns.py` violations, harden `config.json` & modal stack | [cap40_flet_api_and_service_boundaries.feature](../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature) | Planned |
| **40.5** All-View Hardening, Dark Mode & Live E2E Parity | Migrate ~65+ light tokens to `SemanticPalette`, cross-notebook resets, fix `R8-04`, strict snapshots & Vision Goldfish | [cap40_gui_hardening_and_e2e_parity.feature](../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature) | Planned |

### 8.7 Capability 41: Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates (Planned)
Per the canonical [USER_JOURNEYS_GUI.md](../USER_JOURNEYS_GUI.md) catalog, [Capability 41 Spec](../superpowers/specs/2026-12-20-cap41-exhaustive-journey-verification-design.md), and [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), all 5 features below are planned (for joint `writing-plans` execution with Capability 40):

| Feature | Summary | `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **41.1** Canonical Catalog & Coverage Gate | Glossary-aligned catalog + `scripts/verify_journey_coverage.py` in Step 1.5 (`cp1252`) | [cap41_journey_coverage_gate.feature](../../tests/features/core_domain/cap41_journey_coverage_gate.feature) | Planned |
| **41.2** Fault & Fidelity Golden Corpus + Parity | Deterministic fault + NotebookLM-parity golden fixtures (PDF/DOCX/PPTX/XLSX/podcast/video) + GUI-CLI full-content & state parity | [cap41_fault_fixtures_and_parity_corpus.feature](../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature) | Planned |
| **41.3** Tier 1 `@journey:*` & Regression Backfill | 5-dimension offline Tier 1 click-through; backfill `#16`, `#18`, `#19` | [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | Planned |
| **41.4** Tier 2 Matrix, Fuzzing & Issue Context | Fold all `R` triggers into invariant fuzzing + journey-aware `Create GitHub Issue` body | [cap41_tier2_fuzzing_and_issue_context.feature](../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature) | Planned |
| **41.5** CI Evidence, Snapshots & `cp1252` Gate | Upload `trace.zip`/logs on failure, path-filtered strict snapshots, `cp1252` smoke checks | [cap41_ci_evidence_and_snapshot_gate.feature](../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature) | Planned |

### 8.8 Capability 42: Core Reliability & Performance Hygiene (Planned)
Per the [Capability 42 Spec](../superpowers/specs/2026-12-20-cap42-core-reliability-performance-hygiene-design.md) and [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md), all 5 features below promote core P2 reliability/performance tech debt (plus `TD-013`/`TD-031` P3 piggybacks):

| Feature | Summary | `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **42.1** Domain State Coverage & Probe Hygiene | Close `domain/state.py` line coverage gap (`78%` -> `80%+`, `TD-004`) & probe dir cleanup (`TD-033`) | [cap42_domain_state_coverage.feature](../../tests/features/core_domain/cap42_domain_state_coverage.feature) | Planned |
| **42.2** Bundle Capacity, Warnings & Lossless Wikilinks | Header/separator word overhead, oversize `WARNING` (`TD-009`, `TD-010`), lossless content packing, opt-in `"See ..."` wikilinks (`TD-025`) | [cap42_bundle_capacity_and_warnings.feature](../../tests/features/processing_targets/cap42_bundle_capacity_and_warnings.feature) | Planned |
| **42.3** Ethical Crawl Delay Throttling | Enforce per-domain `policy.get_crawl_delay(url)` via injectable clock/waiter (`TD-006`, `TD-013`) | [cap42_scraper_crawl_delay_throttling.feature](../../tests/features/sources_discovery/cap42_scraper_crawl_delay_throttling.feature) | Planned |
| **42.4** Incremental Index & Off-Thread GUI | `(st_mtime_ns, st_size)` cache, off-thread GUI refresh fallback, `datetime.fromisoformat` bounds (`TD-037`, `TD-031`) | [cap42_source_library_incremental_index.feature](../../tests/features/sources_discovery/cap42_source_library_incremental_index.feature) | Planned |
| **42.5** Dashboard Emit & Webhook Persistence | Wrap `#emit-event-form` fetch in `try...catch` (`TD-011`) & persist `webhook_url`/`webhook_secret_ref` (`TD-026`) | [cap42_dashboard_emit_error_handling.feature](../../tests/features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature) | Planned |

### 8.9 Capability 46: Add & Sync Redesign — Mixed File/Folder Browser, Browse Local Library & Bundle Inspector
Per [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md) and the Stage C design specs (`Cap 45` is reserved by Wave 0 for deferred Authenticode/Apple signing):

| Feature | Summary | Design Spec & `.feature` File | Status |
| :--- | :--- | :--- | :--- |
| **46.1** Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons | Cross-nav mixed multi-select, shortcuts/drive switcher/path bar, async `500+` recursive count badge, Include subfolders & preview, Screen 1 amber skip banner (`#16`) | [46.1 Spec](../superpowers/specs/2026-12-26-cap46-1-mixed-file-folder-browser-design.md) / [cap46_mixed_file_folder_browser.feature](../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) | Implemented |
| **46.2** Browse Local Library Re-Sync Mode & Metadata Filter Chips | Two-mode switcher (`Add New Sources \| Browse Local Library`), date/origin/location/type chips, empty states, direct re-sync & graphical auth recovery | [46.2 Spec](../superpowers/specs/2026-12-26-cap46-2-browse-local-library-resync-design.md) / [cap46_browse_local_library_resync.feature](../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | Implemented |
| **46.3** Graphical Two-Column Master-Detail Bundle Inspector | Decoupled click-to-inspect, plain-English Details cards + collapsed Technical details, `ft.Markdown` File Content tab, Expand/Collapse overlay, shared reuse (Steps 2 & 3) | [46.3 Spec](../superpowers/specs/2026-12-26-cap46-3-two-column-bundle-inspector-design.md) / [cap46_two_column_bundle_inspector.feature](../../tests/features/e2e/cap46_two_column_bundle_inspector.feature) | Implemented |
