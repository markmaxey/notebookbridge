# 8. +1 Scenarios View

The +1 Scenarios View binds together the Logical, Process, Development, and Physical views through end-to-end user journeys, the 6-affinity Capability→Feature atlas matching [`WorkspaceName`](../../src/notebookbridge/gui/state.py), executable BDD feature specifications detailed in [tests/features/README.md](../../tests/features/README.md), execution traces, and audit metrics.

## Table of Contents

- [1. Capability→Feature Affinity Atlas (Cap 0–31)](#1-capabilityfeature-affinity-atlas-cap-031)
  - [1.1 Capability 32 Planned Use-Case Architecture Mapping (Cap 32 Planned)](#11-use-case-architecture-mapping)
- [2. Comprehensive System Use-Case Model](#2-comprehensive-system-use-case-model)
- [3. End-to-End Execution Trace: Scenario 1 — Pre-flight Health Check & Authentication](#3-end-to-end-execution-trace-scenario-1--pre-flight-health-check--authentication)
- [4. End-to-End Execution Trace: Scenario 2 — Extraction, Consolidation & `REMOTE_SERVER` Sync](#4-end-to-end-execution-trace-scenario-2--extraction-consolidation--remote_server-sync)
- [5. End-to-End Execution Trace: Scenario 3 — Delta State Tracking, Source Inspection & Diagnostics](#5-end-to-end-execution-trace-scenario-3--delta-state-tracking-source-inspection--diagnostics)
- [6. End-to-End Execution Trace: Scenario 4 — Security Scan & Transitive SBOM Verification](#6-end-to-end-execution-trace-scenario-4--security-scan--transitive-sbom-verification)
- [7. System Verification Targets & Quality Metrics](#7-system-verification-targets--quality-metrics)

## 1. Capability→Feature Affinity Atlas (Cap 0–31)

Every Capability and Feature in [ADR 0009](../adr/0009-wsjf-feature-prioritization-matrix.md) maps to NotebookBridge's six canonical functional affinities (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`):

```mermaid
flowchart TB
    subgraph AffinitySetup ["1. Setup & Presets"]
        F02["0.2 Pre-Flight & PII"]
        F23["2.3 / 18.1 Setup Wizard"]
        F35["3.5 Multi-Account & Cloud Sync"]
        F114["11.4 Desktop UX & Bookmarks"]
        F118["11.8 Presets & Virality"]
        F124["12.4 Encrypted RBAC Vault"]
        F151["15.1 State & Download Dirs"]
        F252["25.2 Setup Workspace"]
        F261A["26.1 auth CLI/GUI & Share Import"]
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
        F312["31.2 CLI-GUI Parity & Quick Ingest"]
        F313["31.3 User-First Docs & LLOC"]
    end

    AffinitySetup --> AffinitySources
    AffinitySources --> AffinityProcess
    AffinityProcess --> AffinityStudio
    AffinityProcess --> AffinityMonitor
    AffinityDiagnostics -.-> AffinitySetup
    AffinityDiagnostics -.-> AffinitySources
    AffinityDiagnostics -.-> AffinityProcess
```

### 1.1 Use-Case Architecture Mapping

```mermaid
flowchart TB
    subgraph UseCases ["4 Primary Use Cases (Cap 32)"]
        UC1["Import, Process & Export"]
        UC2["Compact a Notebook"]
        UC3["Merge Notebooks"]
        ST["Settings & Tools"]
    end
    UC1 --> UC2
    UC2 --> UC3
    ST -.-> UC1
```


Per [ADR 0016](../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md) (Capability 32), GUI navigation consolidates from the legacy 6-workspace layout into **3 Primary Use Cases** (`UC-1 Import, Process & Export`, `UC-2 Compact a Notebook`, `UC-3 Merge Notebooks`) plus **`Settings & Tools`** (`ST-1`–`ST-3`), retiring GUI `Audio Studio` while keeping media ingestion inside `UC-1`. See [USE_CASE_TRACEABILITY.md](../USE_CASE_TRACEABILITY.md) and [tests/features/README.md](../../tests/features/README.md) for the complete Cap `0`–`32` mapping, dedicated GUI/CLI use-case guides, and Tier 1 E2E `.feature` contracts.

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
        UC55("Package Section Diffs & What's New Bundles")
        UC56("Summarize Changes in NotebookLM & Dispatch Alerts")
    end

    subgraph Cap28Cases ["Capability 28 Use Cases (Implemented)"]
        UC51("Verify MacBook Pro arm64 and Intel x86_64 Nightly CI")
        UC52("Isolate Per-Session Flet Web Apps & Condition Waits")
        UC53("Simulate Spawn, Symlinks, Mocked OS & Viewports on Linux")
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

    Admin --> UC44
    Admin --> UC47
    Admin --> UC48
    Admin --> UC49
    Admin --> UC51
    Admin --> UC53

    UC7 --> TargetWeb
    UC11 --> TargetWeb
    UC50 --> TargetWeb
    UC54 --> TargetWeb
    UC56 --> TargetWeb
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
| **Capability -> Feature -> Gherkin Traceability** | 100% Cap 0–32 mapping verified in `tests/features/README.md` | `scripts/verify_docs_integrity.py` (Cap 29.3 / Cap 32 `Planned`) |
