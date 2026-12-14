# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Requirements Hierarchy Alignment](#requirements-hierarchy-alignment)
- [Dependency-First WSJF Formula](#dependency-first-wsjf-formula)
- [Dependency-First Prioritized Roadmap](#dependency-first-prioritized-roadmap)
- [Completed Capabilities Archive (0–26)](#completed-capabilities-archive-026)
- [Status](#status)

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
| **0–3** | `v1.0.0` | Core Domain Models, [Playwright](https://playwright.dev) Gateway, Multi-Format Parsers, OCR, IMAP, Tray & CI | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-0-core-domain-models--validation-v100-completed) |
| **4–10** | `v1.1.0`–`v1.4.0` | [FastAPI](https://fastapi.tiangolo.com) WebDashboard, Hardened Event Hub, Atomic State, Boilerplate/Dedup/Bundle & RAG Purge | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-5-asynchronous-fastapi-web-dashboard--real-time-event-hub-v110-completed) |
| **11–17** | `v2.0.0`–`v2.6.0` | Multi-Target Providers, Cloud Scrapers, Clustering, Vault, Audio Studio, Compaction & Smoke Suite | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-11-notebookbridge-multi-target-engine-non-tech-desktop-ux--package-matrix-v200-completed) |
| **18–25** | `v2.7.0`–`v3.3.0` | Live Monitor, Risk Suite, Selector Guard, Acceleration, CVE/AST Gates & 6-Workspace [Flet](https://flet.dev) GUI + E2E | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-18-desktop-gui-non-technical-wizard--system-tray-live-monitor-v270-completed) |
| **26** | `v3.4.0` | Production GUI Parity (`auth`, `REMOTE_SERVER`, UX), 100% BDD + 3-OS CI, Security Gates, Transitive SBOM, Affinity Docs & `$0.00` STT/Passthrough | [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md#capability-26-production-gui-parity-full-bddsecurity-hardening-transitive-sbom--affinity-documentation-v340-completed) |

---

### Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Planned)
*Depends on Capability 1 Playwright gateway, Capability 3 `TrayScheduler`, Capability 9–13 deduplication/hash state, and Capability 26 production GUI gateway wiring.*
- **Capability AC:** *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via Playwright with Tray and Webhook notifications.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **27.1** | **Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))** | Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI. | `tests/features/sources_discovery/source_watchlist_change_detection.feature` | 38 | 2 | **19.00** | Planned |
| **27.2** | **Content Diff Analyzer & Delta Digest Packaging** | Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused "What's New" delta `ConsolidatedSource` bundles for NotebookLM and local [Obsidian](https://obsidian.md) archives. | `tests/features/processing_targets/content_diff_delta_packaging.feature` | 36 | 2 | **18.00** | Planned |
| **27.3** | **NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Extends `NotebookLMGateway` and `PlaywrightNotebookLMGateway` with `summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown "What's New" summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI. | `tests/features/processing_targets/notebooklm_change_summarization.feature` | 36 | 3 | **12.00** | Planned |

#### Gherkin Traceability Matrix
- **Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))**
  - **File:** `tests/features/sources_discovery/source_watchlist_change_detection.feature` (`Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine`)
    - `Scenario: Registering monitored sources with polling schedule in persistent watchlist`
    - `Scenario: Detecting modified content at an existing URL instead of skipping as duplicate`
    - `Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks`
    - `Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources`
- **Feature 27.2: Content Diff Analyzer & Delta Digest Packaging**
  - **File:** `tests/features/processing_targets/content_diff_delta_packaging.feature` (`Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging`)
    - `Scenario: Computing structured added, modified, and removed section diffs for updated sources`
    - `Scenario: Packaging detected changes into a focused What's New delta bundle`
    - `Scenario: Reporting zero changes when monitored sources match prior baseline`
- **Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** `tests/features/processing_targets/notebooklm_change_summarization.feature` (`Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts`)
    - `Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway`
    - `Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail`
    - `Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications`
    - `Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI`

### Capability 29: Repository Documentation Navigation, Gherkin Domain Organization & Pre-Implementation PR Review Gate (Planned)
*Depends on Capability 26 affinity documentation (`scripts/sync_version.py`, `validate-mermaid`, `docs/architecture/8_Scenarios_View.md`) and `.github/workflows/ci.yml`.*
- **Capability AC:** *Developers and AI agents can navigate every tracked functional directory via parent-linked `README.md` indexes and purposeful [Mermaid](https://mermaid.js.org) diagrams, jump inside any non-trivial active Markdown document (`>= 80` lines or `>= 4` headings) via a Table of Contents, reach official 3rd-party product homepages from first-mention hyperlinks, trace every Capability and Feature directly to domain-organized Gherkin `.feature` files and 1:1 `pytest-bdd` step definitions protected by CI guardrails, and review/approve all architecture, spec, plan, and Gherkin test design artifacts via a dedicated Docs-Only GitHub PR before Stage D implementation begins.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **29.1** | **Folder `README.md` Hierarchy, TOCs & Third-Party Product Hyperlinks (`scripts/verify_docs_integrity.py`)** | Generates parent-linked `README.md` indexes (with purposeful Mermaid diagrams on architectural hubs) across all tracked non-archive functional folders plus `docs/archive/README.md`, adds `## Table of Contents` to all active Markdown docs (`>= 80` lines or `>= 4` headings), and enforces first-mention homepage hyperlinks for registered 3rd-party products. | [docs_navigation_and_toc_gate.feature](../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature) | 34 | 2 | **17.00** | Planned |
| **29.2** | **Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails ([tests/features/](../../tests/features/), [tests/step_defs/](../../tests/step_defs/))** | Organizes all `110` `.feature` files and `tests/step_defs/` into 9 canonical domain subfolders using `<snake_case>.feature` and strict 1:1 `test_<snake_case>.py` parity (splitting 4 multi-feature step files, normalizing `tests/e2e/gui/` filenames, supporting `conftest.py` per domain), and enforces zero root-level test files plus `Planned`-aware binding checks in [validate_all.sh](../../scripts/validate_all.sh) and [ci.yml](../../.github/workflows/ci.yml). | [gherkin_domain_organization_guard.feature](../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) | 38 | 3 | **12.67** | Planned |
| **29.3** | **Capability-to-Feature-to-Gherkin Traceability Atlas & Verification ([8_Scenarios_View.md](../architecture/8_Scenarios_View.md))** | Links every Capability (0–29) and Feature AC directly to its domain `.feature` file(s), `Scenario:` titles, and `test_*.py` / E2E runners via [8_Scenarios_View.md](../architecture/8_Scenarios_View.md) and `tests/features/README.md` (+ per-domain `README.md` Mermaid diagrams), verified automatically in [validate_all.sh](../../scripts/validate_all.sh) and [ci.yml](../../.github/workflows/ci.yml). | [requirements_gherkin_traceability.feature](../../tests/features/packaging_ci/requirements_gherkin_traceability.feature) | 32 | 2 | **16.00** | Planned |
| **29.4** | **Pre-Implementation Docs-Only GitHub PR Review Gate ([AGENTS.md](../../AGENTS.md), [ci.yml](../../.github/workflows/ci.yml))** | Updates repo [AGENTS.md](../../AGENTS.md) (and global `~/.config/opencode/AGENTS.md` + workflow skills upon merge) to mandate a dedicated Docs-Only Review PR (`docs/<slug>-review` → `master`) at the end of Stage C containing specs, ADRs, C4+4+1 diagrams, planned `.feature` files, and plans, halting Stage D coding until manual GitHub PR approval and merge (exempting small `fix/<slug>` bugfixes). | [docs_pr_review_gate_workflow.feature](../../tests/features/packaging_ci/docs_pr_review_gate_workflow.feature) | 35 | 2 | **17.50** | Planned |

#### Gherkin Traceability Matrix
- **Feature 29.1: Folder `README.md` Hierarchy, TOCs & Third-Party Product Hyperlinks**
  - **File:** [tests/features/packaging_ci/docs_navigation_and_toc_gate.feature](../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature) (`Feature: 29.1 Folder README Hierarchy, Table of Contents & Third-Party Product Hyperlinks`)
    - `Scenario: Every tracked functional directory has a README.md linked from its parent README`
    - `Scenario: Every non-trivial active Markdown document includes a Table of Contents`
    - `Scenario: First mentions of registered third-party products hyperlink to official homepages`
    - `Scenario: Verification script fails cleanly when a folder README, TOC, or relative link is missing`
- **Feature 29.2: Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails**
  - **File:** [tests/features/packaging_ci/gherkin_domain_organization_guard.feature](../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) (`Feature: 29.2 Gherkin Domain Organization & Structural Drift Guardrails`)
    - `Scenario: All Gherkin feature files and step definitions reside in approved domain subfolders with canonical names`
    - `Scenario: Every non-E2E domain feature file has a strict 1-to-1 step definition module without cross-file test imports`
    - `Scenario: Adding or deleting a test file without updating traceability or placing files at root fails CI guardrails`
    - `Scenario: Planned WSJF feature files pass Docs-Only Review PR checks before step definitions exist`
- **Feature 29.3: Capability-to-Feature-to-Gherkin Traceability Atlas & Verification**
  - **File:** [tests/features/packaging_ci/requirements_gherkin_traceability.feature](../../tests/features/packaging_ci/requirements_gherkin_traceability.feature) (`Feature: 29.3 Capability, Feature & Gherkin Traceability Verification`)
    - `Scenario: Every Capability and Feature in active and archived WSJF ADRs maps to documented Gherkin feature files`
    - `Scenario: Traceability diagrams in Scenarios View and tests/features/README.md validate with validate-mermaid`
    - `Scenario: Removing or renaming a mapped feature file without updating traceability fails verification`
- **Feature 29.4: Pre-Implementation Docs-Only GitHub PR Review Gate**
  - **File:** [tests/features/packaging_ci/docs_pr_review_gate_workflow.feature](../../tests/features/packaging_ci/docs_pr_review_gate_workflow.feature) (`Feature: 29.4 Pre-Implementation Docs-Only GitHub PR Review Gate`)
    - `Scenario: Stage C workflow documentation mandates a Docs-Only Review PR before Stage D implementation`
    - `Scenario: Docs-Only Review PR artifact bundle passes offline CI doc, TOC, Mermaid, and Planned-feature checks`
    - `Scenario: Small fix branches without architecture or new feature additions are exempt from Docs-Only PR gating`

## Status
Accepted (Updated for Capabilities 0 through 29 alignment with Domain Taxonomy, ADR 14, ADR 15, and Requirements Hierarchy).
