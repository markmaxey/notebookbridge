# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
  - [Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger](#capability-33-shared-source-library-metadata-selection--multi-notebook-sync-ledger)
  - [Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics](#capability-34-streamlined-workflows-zero-blocker-defaults--consolidated-diagnostics)
  - [Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views](#capability-35-material-3-visual-system-form-ergonomics--thread-safe-views)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`32` (`v1.0.0`–`v3.8.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 16](0016-use-case-driven-desktop-gui-and-cli-parity.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

### Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger
**Capability AC:** Users filter/sort uncompacted local sources by rich metadata, push subsets to multiple [Google NotebookLM](https://notebooklm.google.com) notebooks with export-time compaction, create missing destinations inline, and selectively remove remote sources or delete local files with full provenance mapping.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **33.4** JIT Destination Picker & Inline Creation | Prompt export destinations JIT and create missing targets inline | `tests/features/setup_presets/jit_destination_creation.feature` | 21 | 2 | 10.5 | Planned |
| 2 | **33.2** Multi-Notebook Compaction & Sync Ledger | Compact per NotebookLM target and record bipartite ledger | `tests/features/processing_targets/multi_notebook_sync_ledger.feature` | 27 | 3 | 9.0 | Planned |
| 3 | **33.1** Source Library & Metadata Filtering/Sorting | List, filter, and sort local sources by timestamps, location, and type | `tests/features/sources_discovery/source_library_metadata.feature` | 24 | 3 | 8.0 | Planned |
| 4 | **33.3** Selective Remote Pruning & Safe Local Deletion | Remove from NotebookLM (re-packing bundles) or delete locally safely | `tests/features/processing_targets/selective_source_pruning.feature` | 24 | 3 | 8.0 | Planned |

#### Gherkin Traceability Matrix
- **33.1** `Source Library Metadata Filtering and Sorting` (`tests/features/sources_discovery/source_library_metadata.feature`):
  - `Scenario: Filter local sources by original timestamp range, processed timestamp range, location, and content type`
  - `Scenario: Sort matching source subset by metadata columns and reuse items linked to other notebooks`
- **33.2** `Multi-Notebook Compaction and Sync Mapping Ledger` (`tests/features/processing_targets/multi_notebook_sync_ledger.feature`):
  - `Scenario: Keep local disk sources uncompacted while packing bundles per NotebookLM target on sync`
  - `Scenario: Update multiple NotebookLM notebooks from one subset and record bipartite ledger mappings`
- **33.3** `Selective Remote Removal and Safe Local Deletion` (`tests/features/processing_targets/selective_source_pruning.feature`):
  - `Scenario: Remove a source subset from one NotebookLM notebook and immediately re-pack affected composite bundles`
  - `Scenario: Delete local sources with linked-notebook warning and opt-in remote removal checkbox`
- **33.4** `Just-In-Time Destination Selection and Inline Creation` (`tests/features/setup_presets/jit_destination_creation.feature`):
  - `Scenario: Create a missing NotebookLM notebook, local/Obsidian folder, workspace, or cloud folder inline during export`

### Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics
**Capability AC:** Users launch immediately with OS-standard defaults, jargon-free workflows, working vertical scroll/Help/Switch Notebook controls, expanded System Health Check, zero-`gh` GitHub Bug Reporting, and a Git-optimal static + builder test corpus.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **34.4** GUI Fixes: Help URI, Scrollbar & Switch Notebook | Valid Help link, main-pane vertical scroll, and idle progress bar | `tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature` | 24 | 1 | 24.0 | Planned |
| 2 | **34.1** Rebrand Update Notebook & Retire Legacy Clutter | Remove `UC`, Quick Ingest, Team Vault/RBAC, and Default Target | `tests/features/setup_presets/gui_streamlining_and_rebrand.feature` | 24 | 2 | 12.0 | Planned |
| 3 | **34.2** Zero-Blocker `platformdirs` Defaults & JIT Prompts | Auto-init storage paths and prompt missing values only JIT | `tests/features/setup_presets/zero_blocker_jit_defaults.feature` | 24 | 2 | 12.0 | Planned |
| 4 | **34.3** System Health Check & Non-`gh` Bug Report | Full preflight health check + browser/clipboard/zip bug reporter | `tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature` | 21 | 2 | 10.5 | Planned |
| 5 | **34.5** Git-Optimal Static & Deterministic Binary Corpus | Commit small text/DOM fixtures; synthesize binary inputs in Python | `tests/features/packaging_ci/git_optimal_test_corpus.feature` | 18 | 2 | 9.0 | Planned |

#### Gherkin Traceability Matrix
- **34.1** `GUI Workflow Rebrand and Legacy Surface Removal` (`tests/features/setup_presets/gui_streamlining_and_rebrand.feature`):
  - `Scenario: Rebrand Import Process and Export to Update Notebook and purge UC labels from GUI`
  - `Scenario: Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI`
- **34.2** `Zero-Blocker Default Directories and True JIT Prompts` (`tests/features/setup_presets/zero_blocker_jit_defaults.feature`):
  - `Scenario: Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker`
  - `Scenario: Prompt only for the specific missing credential or path at the moment an action needs it`
- **34.3** `System Health Check and Non-gh GitHub Bug Reporting` (`tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature`):
  - `Scenario: System Health Check validates disk, writable paths, Playwright, session, OCR, and network`
  - `Scenario: Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, and opens browser without gh`
- **34.4** `GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix` (`tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature`):
  - `Scenario: Help button opens valid docs URI and anchor, main pane scrolls vertically, and Switch Notebook ends with idle progress`
- **34.5** `Git-Optimal Multi-Format Test Corpus` (`tests/features/packaging_ci/git_optimal_test_corpus.feature`):
  - `Scenario: Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots`

### Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views
**Capability AC:** Users navigate a 5-destination Material 3 Light/Dark shell with WCAG contrast, keyboard-friendly forms, plain-language feedback, Undo/confirmation safeguards, and thread-safe non-blocking updates.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **35.1** M3 Theme Parity, Hierarchy & 5-Dest Nav | Live System/Light/Dark theme, M3 scale, 5 primary nav items | `tests/features/setup_presets/gui_theme_and_navigation.feature` | 21 | 2 | 10.5 | Planned |
| 2 | **35.2** Form Ergonomics, Plain Copy & Safeguards | Keyboard submit, Undo/confirmations, plain-language copy | `tests/features/setup_presets/gui_ergonomics_and_copy.feature` | 21 | 2 | 10.5 | Planned |
| 3 | **35.3** Thread-Safe Updates & Thin View Services | UI-loop marshaling, busy locks, decoupled view services | `tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature` | 24 | 3 | 8.0 | Planned |

#### Gherkin Traceability Matrix
- **35.1** `Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation` (`tests/features/setup_presets/gui_theme_and_navigation.feature`):
  - `Scenario: Switch between System, Light, and Dark themes with live WCAG-compliant token parity`
  - `Scenario: Navigate all five primary destinations with clear active indicators and accessible semantic labels`
- **35.2** `Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards` (`tests/features/setup_presets/gui_ergonomics_and_copy.feature`):
  - `Scenario: Submit forms with Enter, browse Preferences paths, click inline help, and consolidate compaction controls`
  - `Scenario: Guard invalid merges, undo Clear Staged, confirm Reset Preferences, and show plain-language errors`
- **35.3** `Thread-Safe Targeted Updates, Busy States, and Thin View Services` (`tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature`):
  - `Scenario: Dispatch background refreshes, scans, compactions, and merges without worker-thread UI crashes or double-click races`
  - `Scenario: Delegate compaction and merge orchestration from views to headless services with isolated notebook fallbacks`

## Status
Capabilities `0`–`32` **Done** (`v1.0.0`–`v3.8.0`). Capabilities `33`–`35` **Planned** (Stage A complete; Cap 33–34 Stage B done + Cap 35 Stage B delta ready).
