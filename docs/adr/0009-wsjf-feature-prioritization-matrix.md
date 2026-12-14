# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Context and Problem Statement
To execute development cleanly during EGM architecture and SuperPowers TDD, system capabilities and features must be prioritized strictly by **Prerequisite Dependency Capabilities** (so foundational components are built before dependent features), and then ranked by **Weighted Shortest Job First (WSJF)** within each capability.

## Requirements Hierarchy Alignment
Following [~/.config/opencode/AGENTS.md](../../AGENTS.md), work is structured in a strict three-tier hierarchy:
- **Capability (Top-Level Phase):** Major functional outcome defining explicit **Capability Acceptance Criteria (AC)**.
- **Feature (Work Toward a Capability):** Cohesive deliverable with explicit **Feature AC**, Gherkin Feature file mapping, and executable **Gherkin Scenarios**.
- **User Story (Story):** Atomic TDD slice verifying the parent Feature's Gherkin scenarios.

### Two-Tier WSJF & Gherkin Verification Schema
1. **Compact WSJF Roadmap Table**: High-level WSJF prioritization metrics, Feature AC, and target Gherkin `.feature` file paths.
2. **Gherkin Traceability Matrix**: Detailed bulleted scenario verification lists following each Capability table.
## Dependency-First WSJF Formula
$$\text{WSJF} = \frac{\text{Cost of Delay}}{\text{Job Size (Implementation Complexity)}}$$
Where:
- $\text{Cost of Delay} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction / Opportunity Enablement}$
- **Gemini API Token Cost**: **$0.00** (Local execution + web automation; zero token charges on user Google account).

---

## Dependency-First Prioritized Roadmap

## Completed Capabilities Archive (0–26)

Full Feature tables, Git tags, commit SHAs, and Gherkin Traceability Matrices for completed Capabilities 0–26 are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

| Capabilities | Release | Outcome | Archive Reference |
| :---: | :---: | :--- | :--- |
| **0–3** | `v1.0.0` | Core Domain Models, Playwright Gateway, Multi-Format Parsers, OCR, IMAP, Tray & CI | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-0-core-domain-models--validation-v100-completed) |
| **4–10** | `v1.1.0`–`v1.4.0` | FastAPI WebDashboard, Hardened Event Hub, Atomic State, Boilerplate/Dedup/Bundle & RAG Purge | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-5-asynchronous-fastapi-web-dashboard--real-time-event-hub-v110-completed) |
| **11–17** | `v2.0.0`–`v2.6.0` | Multi-Target Providers, Cloud Scrapers, Clustering, Vault, Audio Studio, Compaction & Smoke Suite | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-11-notebookbridge-multi-target-engine-non-tech-desktop-ux--package-matrix-v200-completed) |
| **18–25** | `v2.7.0`–`v3.3.0` | Live Monitor, Risk Suite, Selector Guard, Acceleration, CVE/AST Gates & 6-Workspace Flet GUI + E2E | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-18-desktop-gui-non-technical-wizard--system-tray-live-monitor-v270-completed) |
| **26** | `v3.4.0` | Production GUI Parity (`auth`, `REMOTE_SERVER`, UX), 100% BDD + 3-OS CI, Security Gates, Transitive SBOM, Affinity Docs & `$0.00` STT/Passthrough | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-26-production-gui-parity-full-bddsecurity-hardening-transitive-sbom--affinity-documentation-v340-completed) |

---

### Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Planned)
*Depends on Capability 1 Playwright gateway, Capability 3 `TrayScheduler`, Capability 9–13 deduplication/hash state, and Capability 26 production GUI gateway wiring.*
- **Capability AC:** *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via Playwright with Tray and Webhook notifications.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **27.1** | **Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))** | Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI. | `tests/features/87_source_watchlist_change_detection.feature` | 38 | 2 | **19.00** | Planned |
| **27.2** | **Content Diff Analyzer & Delta Digest Packaging** | Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused "What's New" delta `ConsolidatedSource` bundles for NotebookLM and local Obsidian archives. | `tests/features/88_content_diff_delta_packaging.feature` | 36 | 2 | **18.00** | Planned |
| **27.3** | **NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Extends `NotebookLMGateway` and `PlaywrightNotebookLMGateway` with `summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown "What's New" summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI. | `tests/features/89_notebooklm_change_summarization.feature` | 36 | 3 | **12.00** | Planned |

#### Gherkin Traceability Matrix
- **Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))**
  - **File:** `tests/features/87_source_watchlist_change_detection.feature` (`Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine`)
    - `Scenario: Registering monitored sources with polling schedule in persistent watchlist`
    - `Scenario: Detecting modified content at an existing URL instead of skipping as duplicate`
    - `Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks`
    - `Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources`
- **Feature 27.2: Content Diff Analyzer & Delta Digest Packaging**
  - **File:** `tests/features/88_content_diff_delta_packaging.feature` (`Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging`)
    - `Scenario: Computing structured added, modified, and removed section diffs for updated sources`
    - `Scenario: Packaging detected changes into a focused What's New delta bundle`
    - `Scenario: Reporting zero changes when monitored sources match prior baseline`
- **Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** `tests/features/89_notebooklm_change_summarization.feature` (`Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts`)
    - `Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway`
    - `Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail`
    - `Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications`
    - `Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI`

## Status
Accepted (Updated for Capabilities 0 through 27 alignment with Domain Taxonomy, ADR 14, and Requirements Hierarchy).
