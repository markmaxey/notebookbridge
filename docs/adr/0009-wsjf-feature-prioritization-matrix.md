# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Planned)](#capability-27-periodic-source-monitoring-change-diff-engine--notebooklm-summarization-planned)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities `0`–`26`, `28`, and `29` (`v1.0.0`–`v3.4.1`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

---

### Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Planned)
*Depends on Capability 1 [Playwright](https://playwright.dev) gateway, Capability 3 `TrayScheduler`, Capability 9–13 deduplication/hash state, and Capability 26 production GUI gateway wiring.*
- **Capability AC:** *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via Playwright with Tray and Webhook notifications.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **27.1** | **Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))** | Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI. | [source_watchlist_change_detection.feature](../../tests/features/sources_discovery/source_watchlist_change_detection.feature) | 38 | 2 | **19.00** | Planned |
| **27.2** | **Content Diff Analyzer & Delta Digest Packaging** | Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused "What's New" delta `ConsolidatedSource` bundles for NotebookLM and local [Obsidian](https://obsidian.md) archives. | [content_diff_delta_packaging.feature](../../tests/features/processing_targets/content_diff_delta_packaging.feature) | 36 | 2 | **18.00** | Planned |
| **27.3** | **NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Extends `NotebookLMGateway` and `PlaywrightNotebookLMGateway` with `summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown "What's New" summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI. | [notebooklm_change_summarization.feature](../../tests/features/processing_targets/notebooklm_change_summarization.feature) | 36 | 3 | **12.00** | Planned |

#### Gherkin Traceability Matrix
- **Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))**
  - **File:** [tests/features/sources_discovery/source_watchlist_change_detection.feature](../../tests/features/sources_discovery/source_watchlist_change_detection.feature) (`Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine`)
    - `Scenario: Registering monitored sources with polling schedule in persistent watchlist`
    - `Scenario: Detecting modified content at an existing URL instead of skipping as duplicate`
    - `Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks`
    - `Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources`
- **Feature 27.2: Content Diff Analyzer & Delta Digest Packaging**
  - **File:** [tests/features/processing_targets/content_diff_delta_packaging.feature](../../tests/features/processing_targets/content_diff_delta_packaging.feature) (`Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging`)
    - `Scenario: Computing structured added, modified, and removed section diffs for updated sources`
    - `Scenario: Packaging detected changes into a focused What's New delta bundle`
    - `Scenario: Reporting zero changes when monitored sources match prior baseline`
- **Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** [tests/features/processing_targets/notebooklm_change_summarization.feature](../../tests/features/processing_targets/notebooklm_change_summarization.feature) (`Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts`)
    - `Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway`
    - `Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail`
    - `Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications`
    - `Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI`

## Status
Accepted (Updated for Capabilities 0 through 29 alignment with Domain Taxonomy, ADR 14, ADR 15, and Requirements Hierarchy).
