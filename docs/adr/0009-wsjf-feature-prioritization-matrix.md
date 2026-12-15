# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
  - [Capability 30: Logical Idempotency, Version Replacement, Mutation Compaction, Cross-OS Resilience & Tech Debt Hardening](#capability-30-logical-idempotency-version-replacement-mutation-compaction-cross-os-resilience--tech-debt-hardening)
  - [Capability 31: Live NotebookLM Workspace Sync, GUI Parity, User-First Quick Start Docs & LLOC Telemetry](#capability-31-live-notebooklm-workspace-sync-gui-parity-user-first-quick-start-docs--lloc-telemetry)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities `0`–`29` (`v1.0.0`–`v3.5.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

## Active Capabilities Queue

### Capability 30: Logical Idempotency, Version Replacement, Mutation Compaction, Cross-OS Resilience & Tech Debt Hardening
*Target `v3.6.0`. Depends on Cap 0–29. Promotes `TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022` from [tech-debt-register.md](../backlog/tech-debt-register.md).*
- **Capability AC:** *Users avoid redundant uploads on whitespace-only edits via `Logical Content Hash` tracking, automatically replace older versions of non-periodic documents while preserving every annual/quarterly report, keep notebook sources compacted and bin-packed whenever any source is added, updated, or deleted, run reliably on Windows and WSL/headless Linux, and rely on hardened HTML/DOCX parsers, zero-PII wizards, condition-based `TrayScheduler` waits, and full `StateEntry.url` persistence.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **30.1** | **Logical Idempotency, Versioned Replacement & `StateEntry.url` Persistence (`TD-022`)** | Computes case-sensitive, code-fence-safe `logical_hash`, persists `logical_hash` and `url` in `state.json`, replaces older versions locally & remotely, and strictly exempts annual/quarterly/monthly/weekly/daily reports. | [logical_idempotency_and_versioning.feature](../../tests/features/core_domain/logical_idempotency_and_versioning.feature) | 40 | 3 | **13.33** | Planned |
| **30.2** | **Mutation-Triggered Source Compaction, Capacity Re-Packing & Metrics** | Compacts and re-packs under-capacity `ConsolidatedSource` bundles on every source add/update/delete, prunes obsolete remote bundles after verified upload, and reports before/after + per-source size & capacity metrics. | [mutation_triggered_compaction.feature](../../tests/features/processing_targets/mutation_triggered_compaction.feature) | 38 | 3 | **12.67** | Planned |
| **30.3** | **Cross-Platform, WSL & Windows Resilience Hardening** | Resolves OS-native Playwright profiles, falls back to `gui --web` on WSL/headless displays, kills Windows child process trees on timeout, auto-discovers Windows [Tesseract](https://github.com/tesseract-ocr/tesseract), and normalizes cross-OS `SourceID` paths. | [cross_os_wsl_hardening.feature](../../tests/features/security_resilience/cross_os_wsl_hardening.feature) | 39 | 3 | **13.00** | Planned |
| **30.4** | **Extractor, Zero-PII Wizard & `TrayScheduler` Hardening (`TD-001`, `TD-002`, `TD-003`, `TD-021`)** | Adds [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) fallback on empty HTML clean (`TD-001`), returns `(text, "")` for DOCX body text (`TD-002`), scrubs `secondary_email` (`TD-003`), and converts `TrayScheduler` polling to `Event.wait` (`TD-021`). | [tech_debt_extractor_wizard_tray_fixes.feature](../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature) | 34 | 2 | **17.00** | Planned |

#### Gherkin Traceability Matrix
- **Feature 30.1:** [logical_idempotency_and_versioning.feature](../../tests/features/core_domain/logical_idempotency_and_versioning.feature)
  - `Scenario: Skipping re-upload when only whitespace or line endings change`
  - `Scenario: Preserving semantic differences inside fenced code blocks and case changes`
  - `Scenario: Replacing an older versioned document locally and remotely when a newer version arrives`
  - `Scenario: Preserving annual, quarterly, monthly, weekly, and daily reports without cross-period version replacement`
  - `Scenario: Persisting StateEntry url and backfilling logical_hash across state.json round-trips`
- **Feature 30.2:** [mutation_triggered_compaction.feature](../../tests/features/processing_targets/mutation_triggered_compaction.feature)
  - `Scenario: Compacting and combining a newly added source into an existing under-capacity bundle`
  - `Scenario: Re-compacting and re-packing remaining sources after version replacement or deletion`
  - `Scenario: Preserving existing remote bundles if compacted replacement upload fails`
- **Feature 30.3:** [cross_os_wsl_hardening.feature](../../tests/features/security_resilience/cross_os_wsl_hardening.feature)
  - `Scenario: Selecting OS-native Playwright profile directories with legacy fallback`
  - `Scenario: Falling back to web GUI mode automatically on WSL or headless displays`
  - `Scenario: Terminating child process trees on Windows subprocess timeout`
  - `Scenario: Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths`
- **Feature 30.4:** [tech_debt_extractor_wizard_tray_fixes.feature](../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature)
  - `Scenario: HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty`
  - `Scenario: DOCX body paragraphs preceding headings do not populate first_heading metadata`
  - `Scenario: Zero-PII wizard config generation explicitly scrubs secondary_email`
  - `Scenario: TrayScheduler waits on condition Event with pause awareness instead of polling sleep`

### Capability 31: Live NotebookLM Workspace Sync, GUI Parity, User-First Quick Start Docs & LLOC Telemetry
*Target `v3.7.0`. Depends on Cap 30.*
- **Capability AC:** *Human users can browse all existing [Google NotebookLM](https://notebooklm.google.com) notebooks directly in the [Flet](https://flet.dev) GUI, target an individual notebook for updates/compaction or merge multiple notebooks into a new compacted notebook safely, access all CLI-equivalent workflows plus Quick Ingest and Diff Preview in the GUI, onboard effortlessly via a user-first [README.md](../../README.md) and platform GUI/CLI Quick Start guides, and track Python LLOC separately for source and tests.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **31.1** | **Live NotebookLM Discovery, Single-Target Update, Merge & Metrics** | Implements `list_notebooks()` and `list_sources()` in [Playwright](https://playwright.dev) gateway, supports single-notebook update/compaction (preserving unextractable media/PDFs), merges multiple notebooks collision-safely, and displays CLI/GUI before/after + per-source size/capacity metrics. | [live_notebooklm_sync_and_merge.feature](../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature) | 40 | 3 | **13.33** | Planned |
| **31.2** | **CLI-to-GUI Parity, Quick Ingest & Dry-Run Diff Preview** | Adds GUI controls for JSON `--source-file` consolidate, per-entry `watch` CRUD, `sync-state` upsert, `auth` timeout/headless options, shared active-notebook context, Quick Ingest banner, Diff Preview, and 1-click re-auth. | [gui_cli_parity_and_quick_ingest.feature](../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature) | 36 | 3 | **12.00** | Planned |
| **31.3** | **User-First `README.md`, GUI/CLI Quick Starts & LLOC Telemetry** | Rewrites [README.md](../../README.md) for new users with emphasized GUI Quick Start link (`docs/QUICKSTART_GUI.md`), separates CLI onboarding (`docs/QUICKSTART_CLI.md`), and adds `scripts/measure_lloc.py` updating [6_Development_View.md](../architecture/6_Development_View.md). | [quickstart_docs_and_lloc_telemetry.feature](../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature) | 32 | 2 | **16.00** | Planned |
| **31.4** | **Cross-Platform OS Background Scheduling & GUI Schedule Controls** | Installs/removes marker-scoped `crontab` (Linux), `launchd` plist (macOS), or `schtasks` (Windows) jobs via `watch` CLI and a non-technical GUI schedule toggle/frequency picker. | [os_scheduled_background_sync.feature](../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature) | 35 | 2 | **17.50** | Planned |

#### Gherkin Traceability Matrix
- **Feature 31.1:** [live_notebooklm_sync_and_merge.feature](../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature)
  - `Scenario: Refreshing and listing all existing NotebookLM notebooks in the GUI`
  - `Scenario: Targeting a single existing notebook for source additions and compaction with metrics feedback`
  - `Scenario: Merging multiple selected notebooks with compaction into a unique new notebook`
  - `Scenario: Preserving unextractable remote sources untouched during live compaction`
- **Feature 31.2:** [gui_cli_parity_and_quick_ingest.feature](../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature)
  - `Scenario: Importing JSON source-file payloads and upserting state entries directly in the GUI`
  - `Scenario: Managing individual watchlist entries and auth timeout settings in the GUI`
  - `Scenario: Running Quick Ingest with shared active-notebook context and dry-run diff preview`
- **Feature 31.3:** [quickstart_docs_and_lloc_telemetry.feature](../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature)
  - `Scenario: Measuring Python LLOC separately for source, tests, and scripts ignoring whitespace and docstrings`
  - `Scenario: Verifying user-first README, GUI Quick Start, CLI Quick Start, and LLOC metrics integrity`
- **Feature 31.4:** [os_scheduled_background_sync.feature](../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature)
  - `Scenario: Installing and uninstalling a non-destructive Linux crontab schedule via CLI`
  - `Scenario: Scheduling background sync from the GUI without manual crontab syntax`
  - `Scenario: Generating OS-native schedules on Windows schtasks, macOS launchd, and WSL`

## Status
Accepted Stage A Intake (Capabilities `30`–`31` registered; pending Stage B Pre-Mortem, Stage C EGM/Goldfish review, `smart-docs`, and Docs-Only PR `docs/cap30-cap31-review`).
