# Capabilities 33, 34 & 35: Shared Source Library, Streamlined Workflows, Diagnostics & Material 3 Ergonomic GUI

*   **Author:** Mark Maxey <markmaxey@verizon.net>
*   **Status:** Approved
*   **Date:** 2026-12-16

## Table of Contents

- [Overview](#overview)
- [The Problem](#the-problem)
- [Goals](#goals)
- [Non-Goals](#non-goals)
- [Capability, Feature & Gherkin Structure](#capability-feature--gherkin-structure)
- [Open Questions](#open-questions)
- [Critical User Journeys (CUJs)](#critical-user-journeys-cujs)
- [Technical Plan (Architecture)](#technical-plan-architecture)
- [Alternatives Considered](#alternatives-considered)
- [Non-Functional Requirements](#non-functional-requirements)
- [Additional Resources](#additional-resources)
- [Detailed Implementation Plan](#detailed-implementation-plan)

--------------------------------------------------------------------------------

## Overview

This specification defines the architecture, data models, headless services, CLI updates, and [Flet](https://flet.dev) `1.1.4` desktop/web GUI upgrades for **Capabilities `33`, `34`, and `35`** in NotebookBridge:

1. **Capability 33 — Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger (`33.1`–`33.4`):** Replaces pre-compacted per-notebook local folders and split-brain `state.json` files with an uncompacted, YAML-indexed local Source Library backed by a content-addressed blob store (`.library/blobs/<sha256>` + `.meta.json` sidecar), export-time per-target compaction tracked in a single atomic `sync_ledger.json` (`schema_version: 1`) + append-only `ledger_audit.jsonl`, lossless offline composite bundle re-packing with crash reconciliation upon selective removal, and just-in-time (JIT) destination creation (`+ Create New...`).
2. **Capability 34 — Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics (`34.1`–`34.5`):** Rebrands `UC-*` / `ST-*` jargon to plain workflows (`Update Notebook`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`), removes `Quick Ingest`, `Team Vault / RBAC`, `Preset Sharing`, [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md), and `Default Export Target` (`--default-target`), removes the startup `setup_completed` blocker via `platformdirs` defaults (preserving legacy `~/.notebookbridge/` profiles), fixes `Help / User Guide`, main-pane vertical scrolling, and `Switch Notebook` progress bar resets, expands the off-thread 6-probe **System Health Check**, implements a zero-`gh` 2-step GitHub Bug Reporter, and replaces large committed binary test fixtures with deterministic session-scoped Python/[Pillow](https://python-pillow.org) builders.
3. **Capability 35 — Material 3 Visual System, Form Ergonomics & Thread-Safe Views (`35.1`–`35.3`):** Introduces a semantic Material 3 theme module (`System` / `Light` / `Dark` persisted in `AppConfig.theme_mode`), promotes `Settings & Tools` into a 5-destination navigation rail/bar with active indicators and unique semantic labels, adds keyboard `Enter` submission, `Browse...` folder pickers, clickable `?` help dialogs, consolidated compaction buttons with post-run safety checkbox resets, Undo `SnackBar` for `Clear Staged`, confirmation dialog for `Reset Preferences`, plain-language error banners, thread-safe UI-loop marshaling across all background tasks, and headless compaction/merge view orchestration (`TD-028`–`TD-030`).

## The Problem

NotebookBridge `v3.8.0` has three structural and usability gaps that block everyday multi-notebook workflows and create maintenance friction:

1. **Pre-compaction and split-brain `state.json` prevent sharing or selective pruning:** [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (`ImportExportView.process_to_local_disk`) compacts local disk outputs upfront when `auto_compaction` is enabled and `LocalNotebookExporter.extract_notebook_sources` drops `ContextMetadata` fields when converting `ConsolidatedSource` items; `PipelineCoordinator` reads/writes `<state_dir>/state.json` while `GuiWorkspaceState` reads/writes `<state_dir>/notebooks/<slug>/state.json`; and `IngestionState` keys entries only by `source_id` with one `notebooklm_id`. Syncing the same local document to two [Google NotebookLM](https://notebooklm.google.com) notebooks can skip the second notebook as `UNCHANGED`, and deleting or selectively removing a source in a fresh session can wipe sibling sources inside shared composite bundles.
2. **Legacy UI clutter, startup blockers, and broken shell mechanics block new users:** The interface exposes internal labels (`UC-1`–`UC-3`, `ST-1`–`ST-3`), obsolete stubs (`Quick Ingest`, `Team Vault`, `RBAC`, `Preset Sharing`, `Default Export Target`, [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md)), an `Incomplete Setup` modal trap on `Settings & Tools` navigation, a broken relative `Help` link (`docs/USE_CASES_GUI.md#uc1-import-export`), non-scrolling compact laptop panes due to view reconstruction on `_update_ui()`, and a `Switch Notebook` status helper that leaves `ft.ProgressBar` spinning at `value=None`. Diagnostics still report `"package": "notebooklm"`, default [Playwright](https://playwright.dev) checks to `~/.config/notebooklm/playwright`, and rely on `gh` CLI for bug reporting.
3. **Hardcoded light colors, hidden navigation, unguarded forms, and worker-thread UI calls degrade reliability:** `Settings & Tools` sits in a bottom `PopupMenuButton` without an active rail highlight or dark-mode palette; `CompactNotebookView` duplicates `Dry-Run Preview` controls and retains checked `confirm_replace` / `force_prune` overrides across runs; `Clear Staged` and `Delete & Recreate Setup` lack Undo / plain-language confirmation safety; and `CompactNotebookView.refresh_live_notebooks` plus `ImportExportView` workers mutate UI controls or shared collections from `asyncio.to_thread` worker threads.

## Goals

*   **Uncompacted Shared Source Library (`33.1`):** Index local extracted Markdown sources recursively inside `workspace_dir` (explicitly skipping dot-directories such as `.library/`) with `PyYAML`-serialized frontmatter (`content_hash` over raw body bytes only, separate from `logical_hash` over normalized body text), supporting search, multi-field metadata filtering (`original_timestamp`, `processed_timestamp`, `original_source_location`, `original_content_type`, `author`, `tags`, ledger-derived `linked_notebooks`), sorting, and zero-ceremony batch handoff directly into *Update Notebook* export readiness.
*   **Bipartite Multi-Notebook Sync Ledger & Safe Re-Packing (`33.2`, `33.3`):** Replace per-notebook `state.json` split-brain paths with one atomic `sync_ledger.json` (`schema_version: 1`) + append-only `ledger_audit.jsonl` keyed by `(normalized_source_id, part_index, target_type, notebook_slug)` and backed by `.library/blobs/<sha256>` body blobs paired with `.library/blobs/<sha256>.meta.json` (`ContextMetadata` + title sidecar). Enforce export-time per-target compaction accounting for existing remote bundles (`available_slots = max(1, 45 - existing_bundle_count)` and `450,000`-word document splitting), Phase-1-upload-before-Phase-2-delete composite re-packing with automatic `pending_delete` crash reconciliation and 50-source quota preflight, linked-notebook warnings on local deletion (with unchecked remote removal by default), and one-way migration from legacy `state.json`.
*   **JIT Destination Selection & Inline Creation (`33.4`, `34.2`):** Auto-initialize OS-standard paths via `platformdirs` (preserving existing `~/.notebookbridge/` profiles and honoring `NOTEBOOKBRIDGE_CONFIG_PATH`), remove the upfront `setup_completed` gate, prompt missing credentials/paths only just-in-time, and support validated inline `+ Create New...` creation across `NotebookLM`, [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), `LocalRAG`, and validated cloud backup folders.
*   **Streamlined 5-Destination Shell, Fixes & Diagnostics (`34.1`, `34.3`, `34.4`, `34.5`):** Rebrand `UC-*`/`ST-*` labels, remove `Quick Ingest`, `Team Vault / RBAC`, `Preset Sharing`, [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md), and `--default-target` / `Default Export Target`, fix `Help` (`file://` URI + GitHub HTTPS fallback + local rendered HTML anchor launch on Windows + heading anchor verification), vertical scrolling (`scroll=ft.ScrollMode.AUTO` + cached view controllers), and `Switch Notebook` (`progress=0.0`), run synchronous 6-probe Health Checks off the UI thread (`<= 1.0s` network, `<= 500ms` disk), provide a zero-`gh` 2-step GitHub Bug Report flow (2 MB / 5,000-line capped `diagnostics-<timestamp>.zip`, `<= 1,800`-char URL, PII tokenization for `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`), and synthesize binary test inputs via session-scoped Python/Pillow builders.
*   **Material 3 Theme Parity, Ergonomic Forms & Thread-Safe Views (`35.1`–`35.3`):** Add `src/notebookbridge/gui/theme.py` for live `System` / `Light` / `Dark` switching (`AppConfig.theme_mode`) with WCAG AA contrast across all views, 5 primary destinations in `NavigationRail` / `NavigationBar` with unique semantic labels, `Enter` form submit, `Browse...` pickers, clickable `?` help dialogs, consolidated `Preview Compaction` + `Compact Notebook` buttons, auto-reset of destructive safety checkboxes on non-dry-run success, Undo `SnackBar` on `Clear Staged`, confirmation modal on `Reset Preferences`, plain-language error banners with collapsible `"Technical Details"`, pure I/O background workers returning DTOs whose UI-loop `on_complete` / `on_error` callbacks guard updates with `getattr(ctrl, "page", None) is not None`, in-flight button locking, and headless view services resolving `TD-028`–`TD-030`.

## Non-Goals

*   Multi-user cloud sync, server-side RBAC, or encrypted team preset sharing ([src/notebookbridge/presets/encrypted_vault.py](../../../src/notebookbridge/presets/encrypted_vault.py) and [src/notebookbridge/presets/virality.py](../../../src/notebookbridge/presets/virality.py) are removed rather than replaced).
*   Background filesystem watcher daemons indexing arbitrary OS folders outside the configured Source Library workspace.
*   Requiring `gh` CLI installation for desktop bug reporting (`gh` remains an optional secondary shortcut only when already authenticated).
*   Backward-compatibility retention for `Quick Ingest`, [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md), or `--default-target` CLI flags (only `config.json` JSON loading tolerates and strips legacy `default_export_target` and `setup_completed` keys cleanly).
*   Rewriting unaffected backend extractors/gateways from Capabilities `0`–`32`.

## Capability, Feature & Gherkin Structure

This specification encodes the exact hierarchy registered in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md):

### Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger
*   **Capability AC:** Users filter/sort uncompacted local sources by rich metadata, push subsets to multiple Google NotebookLM notebooks with export-time compaction, create missing destinations inline, and selectively remove remote sources or delete local files with full provenance mapping.
*   **Features & Gherkin Files:**
    *   **33.1 Source Library & Metadata Filtering/Sorting** (`tests/features/sources_discovery/source_library_metadata.feature`, `Feature: Source Library Metadata Filtering and Sorting`):
        *   **Feature AC:** List, filter, and sort local sources by timestamps, location, and type.
        *   `Scenario: Filter local sources by original timestamp range, processed timestamp range, location, and content type`
        *   `Scenario: Sort matching source subset by metadata columns and reuse items linked to other notebooks`
    *   **33.2 Multi-Notebook Compaction & Sync Ledger** (`tests/features/processing_targets/multi_notebook_sync_ledger.feature`, `Feature: Multi-Notebook Compaction and Sync Mapping Ledger`):
        *   **Feature AC:** Compact per NotebookLM target and record bipartite ledger.
        *   `Scenario: Keep local disk sources uncompacted while packing bundles per NotebookLM target on sync`
        *   `Scenario: Update multiple NotebookLM notebooks from one subset and record bipartite ledger mappings`
    *   **33.3 Selective Remote Pruning & Safe Local Deletion** (`tests/features/processing_targets/selective_source_pruning.feature`, `Feature: Selective Remote Removal and Safe Local Deletion`):
        *   **Feature AC:** Remove from NotebookLM (re-packing bundles) or delete locally safely.
        *   `Scenario: Remove a source subset from one NotebookLM notebook and immediately re-pack affected composite bundles`
        *   `Scenario: Delete local sources with linked-notebook warning and opt-in remote removal checkbox`
    *   **33.4 JIT Destination Picker & Inline Creation** (`tests/features/setup_presets/jit_destination_creation.feature`, `Feature: Just-In-Time Destination Selection and Inline Creation`):
        *   **Feature AC:** Prompt export destinations JIT and create missing targets inline.
        *   `Scenario: Create a missing NotebookLM notebook, local/Obsidian folder, workspace, or cloud folder inline during export`

### Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics
*   **Capability AC:** Users launch immediately with OS-standard defaults, jargon-free workflows, working vertical scroll/Help/Switch Notebook controls, expanded System Health Check, zero-`gh` GitHub Bug Reporting, and a Git-optimal static + builder test corpus.
*   **Features & Gherkin Files:**
    *   **34.1 Rebrand Update Notebook & Retire Legacy Clutter** (`tests/features/setup_presets/gui_streamlining_and_rebrand.feature`, `Feature: GUI Workflow Rebrand and Legacy Surface Removal`):
        *   **Feature AC:** Remove `UC`, Quick Ingest, Team Vault/RBAC, and Default Target.
        *   `Scenario: Rebrand Import Process and Export to Update Notebook and purge UC labels from GUI`
        *   `Scenario: Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI`
    *   **34.2 Zero-Blocker `platformdirs` Defaults & JIT Prompts** (`tests/features/setup_presets/zero_blocker_jit_defaults.feature`, `Feature: Zero-Blocker Default Directories and True JIT Prompts`):
        *   **Feature AC:** Auto-init storage paths and prompt missing values only JIT.
        *   `Scenario: Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker`
        *   `Scenario: Prompt only for the specific missing credential or path at the moment an action needs it`
    *   **34.3 System Health Check & Non-`gh` Bug Report** (`tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature`, `Feature: System Health Check and Non-gh GitHub Bug Reporting`):
        *   **Feature AC:** Full preflight health check + browser/clipboard/zip bug reporter.
        *   `Scenario: System Health Check validates disk, writable paths, Playwright, session, OCR, and network`
        *   `Scenario: Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, and opens browser without gh`
    *   **34.4 GUI Fixes: Help URI, Scrollbar & Switch Notebook** (`tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature`, `Feature: GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix`):
        *   **Feature AC:** Valid Help link, main-pane vertical scroll, and idle progress bar.
        *   `Scenario: Help button opens valid docs URI and anchor, main pane scrolls vertically, and Switch Notebook ends with idle progress`
    *   **34.5 Git-Optimal Static & Deterministic Binary Corpus** (`tests/features/packaging_ci/git_optimal_test_corpus.feature`, `Feature: Git-Optimal Multi-Format Test Corpus`):
        *   **Feature AC:** Commit small text/DOM fixtures; synthesize binary inputs in Python.
        *   `Scenario: Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots`

### Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views
*   **Capability AC:** Users navigate a 5-destination Material 3 Light/Dark shell with WCAG contrast, keyboard-friendly forms, plain-language feedback, Undo/confirmation safeguards, and thread-safe non-blocking updates.
*   **Features & Gherkin Files:**
    *   **35.1 M3 Theme Parity, Hierarchy & 5-Dest Nav** (`tests/features/setup_presets/gui_theme_and_navigation.feature`, `Feature: Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation`):
        *   **Feature AC:** Live System/Light/Dark theme, M3 scale, 5 primary nav items.
        *   `Scenario: Switch between System, Light, and Dark themes with live WCAG-compliant token parity`
        *   `Scenario: Navigate all five primary destinations with clear active indicators and accessible semantic labels`
    *   **35.2 Form Ergonomics, Plain Copy & Safeguards** (`tests/features/setup_presets/gui_ergonomics_and_copy.feature`, `Feature: Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards`):
        *   **Feature AC:** Keyboard submit, Undo/confirmations, plain-language copy.
        *   `Scenario: Submit forms with Enter, browse Preferences paths, click inline help, and consolidate compaction controls`
        *   `Scenario: Guard invalid merges, undo Clear Staged, confirm Reset Preferences, and show plain-language errors`
    *   **35.3 Thread-Safe Updates & Thin View Services** (`tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature`, `Feature: Thread-Safe Targeted Updates, Busy States, and Thin View Services`):
        *   **Feature AC:** UI-loop marshaling, busy locks, decoupled view services.
        *   `Scenario: Dispatch background refreshes, scans, compactions, and merges without worker-thread UI crashes or double-click races`
        *   `Scenario: Delegate compaction and merge orchestration from views to headless services with isolated notebook fallbacks`

## Open Questions

None. All design contradictions from Stage A (`use-case-modeling`, `deliver-edge-cases`, `grill-with-docs`), Stage B ([2026-12-16-cap33-34-pre-mortem-audit.md](2026-12-16-cap33-34-pre-mortem-audit.md), [2026-12-16-cap35-pre-mortem-delta.md](2026-12-16-cap35-pre-mortem-delta.md)), and `egm-brainstorm` ([.scratch/concepts_brief.md](../../../.scratch/concepts_brief.md)) are resolved and encoded in this specification.

## Critical User Journeys (CUJs)

### CUJ 1: Browse, Filter by Metadata & Manage Local Source Library (`33.1`, `UC-A`)
*   **Given:** The application has initialized its default workspace and one or more uncompacted local sources exist with YAML frontmatter and `sync_ledger.json` links (or zero sources for the empty state).
*   **When:** The user opens **Source Library**, enters a literal substring query, selects date ranges (`original_timestamp`, `processed_timestamp`), location, content type, or linked notebook filters, and sorts or selects a subset for *Add to Notebook(s)*, *Remove from Notebook*, or *Delete Locally*.
*   **Then:** Invalid date ranges (`start > end`) highlight inline without mutating data; over-restrictive filters matching zero items render `"No local sources match the selected metadata filters"` with a `Reset Filters` button and disabled batch action buttons; matching subsets update selection totals (`file_count`, `word_count`, `linked_notebooks`); *Add to Notebook(s)* pre-stages selected documents directly into *Update Notebook* export readiness without forcing a redundant Step 2 disk re-processing pass; and batch actions never touch unrelated notebooks.

### CUJ 2: Update Notebook with Export-Time Compaction & Inline JIT Destinations (`33.2`, `33.4`, `34.2`, `UC-B`)
*   **Given:** The user launches directly into **Update Notebook** with auto-initialized `platformdirs` directories (or preserved `~/.notebookbridge/` paths) without any blocking setup modal, and stages external files or Source Library items.
*   **When:** The user selects one or more destinations in Step 3 (`Source Library` persistence is automatic; user toggles `Google NotebookLM` with a multi-notebook checklist pre-checking `state.active_notebook`, `Obsidian`, `AnythingLLM / LocalRAG`, or `Cloud Backup Folder`, using inline `+ Create New...` if a destination is missing and answering any JIT credential/path prompt inline) and executes export. Invalid inline names (empty, whitespace/punctuation-only) or unwritable paths containing `..` traversal highlight inline before invoking any adapter.
*   **Then:** Local Source Library files remain uncompacted with `PyYAML` frontmatter and `.library/blobs/<sha256>` + `.meta.json` sidecar metadata; each Google NotebookLM target receives dynamically packed bundles bounded by remaining notebook slots (`available_slots = max(1, 45 - existing_bundle_count)`, `450k`-word split for oversized files, or `NotebookCapacityExceededError` preflight warning when full); `sync_ledger.json` records independent `(normalized_source_id, part_index, target_type, notebook_slug)` entries; partial target failures commit only healthy targets with *Retry Failed Only*; and terminal status resets the progress bar to `0.0`.

### CUJ 3: Selective Remote Removal & Safe Local Deletion (`33.3`, `UC-C`)
*   **Given:** A local source belongs to a 15-member composite remote bundle `B1` in `Notebook Alpha` alongside untouched bundle `B2` (`5` sources) and is also linked to `Notebook Beta`.
*   **When:** In a fresh session, the user selects that 1 source in **Source Library**, clicks *Remove from Notebook* for `Notebook Alpha`, confirms the re-pack preview, or alternatively clicks *Delete Locally* (opening `"Delete selected local sources?"` listing linked notebooks with `[ ] Also remove from linked NotebookLM notebooks` unchecked by default, confirmed via `"Delete Locally"` / `"Cancel"`).
*   **Then:** *Remove from Notebook* reconciles any prior `pending_delete` bundles first, resolves all 14 remaining siblings from disk or `.library/blobs/<sha256>` + `.meta.json` (preserving document titles and `ContextMetadata`; aborting before remote edits if any sibling payload is missing unless the user explicitly confirms `"Missing Sibling Sources — Delete Entire Bundle Instead?"` setting `delete_full_bundle=True`), uploads replacement `B1'` first (Phase 1, or executes confirmed quota-swap fallback if the notebook is at NotebookLM's `50`-source limit), deletes old `B1` (Phase 2), leaves `B2` and `Notebook Beta` untouched, and keeps local files intact. *Delete Locally* deletes unlocked local files cleanly on confirmation and tombstones blobs until active bundle refcount in `sync_ledger.json` reaches zero.

### CUJ 4: Compact or Merge Existing Notebooks Without Jargon or State Leakage (`34.1`, `35.2`, `35.3`, `UC-D`)
*   **Given:** One or more existing NotebookLM notebooks are populated and the user navigates across **Update Notebook**, **Compact a Notebook**, and **Merge Notebooks**.
*   **When:** The user inspects workflow titles/buttons, previews compaction via the single `Preview Compaction` (`OutlinedButton`) in **Compact a Notebook**, or toggles source notebooks in **Merge Notebooks** (entering inline JIT Obsidian/Cloud paths via `Browse...` if checked) and executes the operation via headless services.
*   **Then:** Legacy controls and strings (`UC-1`–`UC-3`, `ST-1`–`ST-3`, `Quick Ingest`, `Team Vault`, `RBAC`, `Preset Sharing`, `Default Export Target`) are completely absent from the GUI and CLI; selecting `< 2` source notebooks or a destination name colliding with a selected source disables `Execute Merge` with an explicit inline helper message (`"Select at least 2 notebooks to merge"` or `"Destination notebook cannot match a selected source notebook"`); missing session caches return empty lists or validation warnings (`TD-028`, `TD-029`) rather than leaking `self.state.extracted_documents`; non-dry-run completion resets `confirm_replace`, `force_prune`, and `allow_overwrite` back to `False`; background execution keeps action buttons locked until completion; and progress resets to `0.0`.

### CUJ 5: System Health Check, Valid Help URI & Zero-`gh` GitHub Bug Report (`34.3`, `34.4`, `UC-E`)
*   **Given:** A user on Windows, macOS, or Linux without `gh` CLI runs **System Health Check**, clicks **Help / User Guide**, or clicks **Create a GitHub Bug Report**.
*   **When:** Synchronous probes execute off the UI thread (`<= 1.0s` network, `<= 500ms` disk), `HelpLinker` resolves [docs/USER_GUIDE.md](../../USER_GUIDE.md) or [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), or the Bug Reporter builds the report and zip archive.
*   **Then:** Health Check displays pass/warn/fail badges across disk space, writable paths, Playwright, NotebookLM session (`resolve_default_playwright_profile_dir()`), [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR, and network; `Help / User Guide` resolves a valid `file://` URI (or GitHub HTTPS docs fallback) with a verified `#anchor` and opens reliably on Windows/macOS/Linux without `ShellExecuteW` `#anchor` path errors (via local rendered HTML anchor wrapper or HTTPS docs fallback); and Bug Report creates a 2 MB / 5,000-line capped PII-scrubbed `diagnostics-<timestamp>.zip`, copies the full scrubbed Markdown to the clipboard via `ft.Clipboard` (or shows a copyable card if clipboard fails), truncates the browser issue URL to `<= 1,800` chars, reveals the zip folder, and guides the user via a 2-step modal (`"1. Paste clipboard diagnostics into the opened GitHub issue tab"` -> `"2. Drag and drop diagnostics-<timestamp>.zip into your new GitHub issue"`).

### CUJ 6: Customize Material 3 Theme Mode & Navigate 5 Primary Destinations (`34.1`, `35.1`, `UC-F`)
*   **Given:** The desktop or web shell renders with the `NotebookBridge` brand header and 5 primary destinations (`Update Notebook`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`) in both `NavigationRail` and `NavigationBar`.
*   **When:** The user switches destinations, clicks the sidebar profile summary badge, or changes **Theme Mode** (`System`, `Light`, `Dark`) in `Settings & Tools -> Preferences`.
*   **Then:** No `Quick Ingest` drawer, sidebar gear `PopupMenuButton`, `Default Export Target` dropdown, `Team Vault`, `RBAC`, or `UC-*` navigation labels exist; clicking the sidebar profile summary badge activates `Settings & Tools` on the `"preferences"` section tab (`SettingsToolsView.select_section("preferences")`); the active destination and `Settings & Tools` section tab display unmistakable active highlights; every interactive control carries a distinct accessible `semantics_label` / `tooltip`; and `Theme Mode` persists to `config.json` (falling back to `"system"` on unrecognized values) and applies semantic M3 palette tokens live without discarding cached view inputs.

### CUJ 7: Ergonomic Keyboard Forms, Plain-Language Copy & Undo/Confirmation Safeguards (`35.2`, `UC-G`)
*   **Given:** Any workflow view is mounted on desktop (`1280x720` or `1440px`) or narrow mobile (`375px`) viewports.
*   **When:** The user presses `Enter` on single-line inputs, clicks `Browse...` or `?` help icons in Preferences, clears staged items via `Clear Staged`, triggers `Reset Preferences`, or encounters a target export error.
*   **Then:** Single-line inputs validate inline and trigger section actions on `Enter`; `?` opens an accessible dialog instead of relying on hover tooltips; `Clear Staged` shows a 5-second `SnackBar` (`"Staged sources cleared"`, action `"Undo"`, invalidated immediately on subsequent staging or safe if navigated across views); `Reset Preferences` prompts a non-destructive confirmation modal (`"Reset preferences to defaults?"` — `"Your Source Library, sync ledger, and local notebooks will not be deleted."` — `"Reset Preferences"` / `"Cancel"`); and error banners display plain-language copy with a collapsible `"Technical Details"` panel.

### CUJ 8: Non-Blocking Background Execution & Deterministic Test Corpus (`34.5`, `35.3`, `UC-H`)
*   **Given:** Long-running background tasks (`Scan Path`, `Crawl`, `Extract Transcript`, `Scan IMAP`, `Discover`, `Refresh Live Notebooks`, `Preview/Compact`, `Merge`, `Health Check`) execute via `PipelineCoordinator.run_background_task`, and automated tests run across Linux and Windows CI.
*   **When:** Users trigger actions or switch tabs mid-flight, or [pytest](https://docs.pytest.org) executes multi-format corpus suites (`PDF`, scanned `OCR` PDF, `DOCX`, `XLSX`, `WAV`).
*   **Then:** Background workers execute pure I/O and return plain DTOs without touching `ft.Control` or calling `page.update()`; `on_complete` / `on_error` run on the Flet UI loop and marshal updates via `getattr(ctrl, "page", None) is not None`; and session-scoped Python/Pillow corpus builders synthesize valid binary files under `tmp_path_factory.getbasetemp() / "corpus"` (or `tempfile.gettempdir()`) without OS font assumptions or large Git blobs.

--------------------------------------------------------------------------------

## Technical Plan (Architecture)

### 1. Headless Service & Data Boundary Architecture

All business state, ledger persistence, source indexing, compaction, selective removal, and multi-target orchestration move out of Flet views into pure-Python headless services shared 1:1 between [src/notebookbridge/cli/](../../../src/notebookbridge/cli/__init__.py) and [src/notebookbridge/gui/views/](../../../src/notebookbridge/gui/views/README.md) (see [Mermaid](https://mermaid.js.org) overview below):

```mermaid
flowchart TD
    CLI["CLI Commands (src/notebookbridge/cli/)"] --> Coord["NotebookSyncCoordinator"]
    GUI["Passive Flet Views (src/notebookbridge/gui/views/)"] --> Pipe["PipelineCoordinator (UI Loop Marshal)"]
    Pipe --> Coord
    Coord --> Lib["SourceLibraryService (YAML + .library/blobs)"]
    Coord --> Ledger["SyncLedgerService (sync_ledger.json + audit.jsonl)"]
    Coord --> Comp["SingleNotebookCompactionEngine / ConsolidationService"]
    Coord --> Targets["TargetProvider Adapters (NotebookLM, Obsidian, AnythingLLM, LocalRAG)"]
    GUI --> Theme["M3 Theme Module (src/notebookbridge/gui/theme.py)"]
    GUI --> Config["AppConfigStore (config.json v2 + platformdirs)"]
```

1.  **`SourceLibraryService` (to create: `src/notebookbridge/services/source_library.py`):**
    *   Recursively indexes uncompacted `.md` documents inside `workspace_dir`, **explicitly excluding dot-directories** (`.library/`, `.git/`, etc.) so internal CAS blobs are never scanned as Markdown sources.
    *   Parses and writes YAML frontmatter exclusively via `PyYAML` (`yaml.safe_load` / `yaml.safe_dump`), preserving all `ContextMetadata` fields ([src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py): `source_url`, `title`, `author`, `created_at`, `filename`, `content_type`, `resource_location`, `scraped_at`, `duration_seconds`, `file_format`, etc.) without quote/colon syntax corruption.
    *   Computes `content_hash` (`ContentHash.from_payload`) strictly over **raw document body bytes** (excluding frontmatter) and `logical_hash` (`ContentHash.from_logical_payload`) over normalized body text. Mutable YAML metadata (`tags`, `title`) never invalidates `content_hash`. `linked_notebooks` is **derived dynamically in-memory** from `SyncLedgerService` (never persisted into local `.md` frontmatter), preventing split-brain drift and preserving local file `mtime`.
    *   Maintains content-addressed body payloads under `<workspace_dir>/.library/blobs/<sha256>` paired with a JSON metadata sidecar `<workspace_dir>/.library/blobs/<sha256>.meta.json` (`BlobMetadataRecord`: `title`, `source_url`, `author`, `created_at`, `filename`, `content_type`, `resource_location`) so offline sibling re-packing restores full `SourceDocument` titles and `ContextMetadata` even after local `.md` deletion (`remove_remote=False`).
    *   Derives `tombstoned` (`not source_md_path.exists() and blob_path.exists()`) and `refcount` (active count of `BundleManifest` records in `SyncMappingLedger` referencing `sha256`), exposing `vacuum(active_ledger: SyncMappingLedger)` to delete orphaned `.library/blobs/<sha256>` + `.meta.json` pairs once active bundle refcount reaches `0`.
    *   Provides `filter_and_sort(entries, criteria)` supporting case-insensitive literal substring search (never raw regex), `original_timestamp` and `processed_timestamp` ISO date ranges (`start > end` raises `ValidationError`), `original_source_location` / folder prefix, `original_content_type`, ledger-derived `linked_notebook`, and deterministic column sorting (`title`, `original_timestamp`, `processed_timestamp`, `word_count`, `original_content_type`).
2.  **`SyncLedgerService` (to create: `src/notebookbridge/services/sync_ledger.py`):**
    *   Replaces the split-brain `<state_dir>/state.json` and `<state_dir>/notebooks/<slug>/state.json` stores with one atomic **`<state_dir>/sync_ledger.json`** (`schema_version: 1`) plus an append-only **`<state_dir>/ledger_audit.jsonl`** transaction log (`txn_id`, `action`, `notebook_slug`, `bundle_id`, `remote_source_id`, `status`, `timestamp`).
    *   Stores a bipartite graph with two normalized maps using canonical URL-encoded `"::"` string keys (`f"{quote(a, safe='')}::{quote(b, safe='')}::..."`) so URLs/paths containing colons never collide:
        *   `entries`: keyed by `(normalized_source_id, part_index, target_type, notebook_slug)` (`part_index: int = 0` for unsplit docs, `1..K` for `> 450,000`-word splits) storing `source_id`, `part_index`, `title`, `content_hash`, `logical_hash`, `target_type`, `notebook_slug`, `bundle_id: str | None`, `remote_source_id: str | None`, `last_synced_at`, and `locally_deleted: bool` (`bundle_id` and `remote_source_id` are `None` for non-NotebookLM targets such as Obsidian, AnythingLLM, LocalRAG, or Cloud Backup).
        *   `bundles`: keyed by `(target_type, notebook_slug, bundle_id)` storing `bundle_id`, `generation: int`, `remote_source_id`, `member_source_ids: list[str]`, `member_content_hashes: dict[str, str]`, `word_count: int`, and `pending_delete: bool`.
    *   **One-Way v1 Migration:** On first load when `sync_ledger.json` is absent, reads legacy `<state_dir>/notebooks/<slug>/state.json` under `<slug>` and root `<state_dir>/state.json` under fallback slug `"default"` (never cross-contaminating separate notebook slugs), synthesizing a standalone `BundleManifest(bundle_id=f"legacy_{entry.notebooklm_id or entry.source_id}", generation=1, remote_source_id=entry.notebooklm_id, member_source_ids=[entry.source_id], member_content_hashes={entry.source_id: str(entry.content_hash)}, word_count=0, pending_delete=False)` for every migrated NotebookLM `StateEntry` so migrated notebooks immediately support selective pruning. Persists atomically via `atomic_replace_with_retry()` (`threading.Event().wait(delay)`, resolving `TD-023` & `TD-027`).
3.  **`NotebookSyncCoordinator` & `SingleNotebookCompactionEngine` (`src/notebookbridge/services/notebook_sync_coordinator.py`, [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)):**
    *   **Clean Ownership Boundary:** `SingleNotebookCompactionEngine` owns single-notebook packing math (`available_slots = max(1, 45 - existing_bundle_count)` from `SyncMappingLedger`, `effective_words_per_bundle = min(450_000, max(configured_max_words, math.ceil(total_words / available_slots)))`, raising `NotebookCapacityExceededError` if `existing_bundle_count >= 45` or `math.ceil(total_words / available_slots) > 450_000`), `450,000`-word single-document splitting, composite Markdown packing via `ConsolidationService`, and ledger-scoped `apply_source_mutations`. `NotebookSyncCoordinator` owns cross-notebook orchestration (`execute_export`, `reconcile_pending_deletes`, `remove_sources_from_notebook`, `delete_local_sources`, `preview_compaction`, `execute_compaction`, `execute_merge`) and delegates single-notebook packing to `SingleNotebookCompactionEngine` without duplicating bundling logic.
    *   **Automatic Source Library Persistence & Multi-Target Export (`33.2`):** Processing or exporting staged external documents automatically writes uncompacted sources (`compact=False`) + `.library/blobs/<sha256>` + `.meta.json` into the Source Library (removing the contradictory optional `"Local Disk"` opt-out checkbox in Step 3 in favor of an always-on `"Source Library (Always Saved Uncompacted)"` baseline). `execute_export` fans out across selected NotebookLM notebooks and non-NotebookLM targets, committing ledger entries **per target** so partial failures isolate failed targets and expose `retry_failed_only`.
    *   **Two-Phase Selective Removal, Quota Preflight & Crash Reconciliation (`33.3`):** `reconcile_pending_deletes()` runs automatically prior to export/compaction/removal (and via `notebookbridge library reconcile`) to finish deleting any `pending_delete=True` bundles left by an interrupted Phase 2, treating `404` as idempotent cleanup and running `vacuum()`. During `remove_sources_from_notebook(..., delete_full_bundle: bool = False, allow_quota_swap: bool = False)`: computes affected bundles only; resolves surviving siblings from disk or `.library/blobs/<sha256>` + `.meta.json` (aborting before remote edits if any sibling payload is missing unless the user confirms `"Missing Sibling Sources — Delete Entire Bundle Instead?"` / `--delete-full-bundle` setting `delete_full_bundle=True`); checks NotebookLM `50`-source quota (raising `NotebookCapacityExceededError` unless `allow_quota_swap=True`, which deletes old `B` only after verifying replacement payload is staged locally, then uploads `B_prime`); uploads `B_prime` first (Phase 1) and deletes old `B` (Phase 2) under normal `< 50` slot capacity; and deletes standalone/emptied bundles directly.
    *   **Safe Local Deletion (`33.3`):** Computes linked notebooks from `SyncLedgerService` before deletion, defaults `remove_remote=False`, deletes unlocked `.md` files with per-file `PermissionError` capture, retains `.library/blobs/<sha256>` + `.meta.json` until active bundle refcount reaches `0`, and triggers selective remote pruning only when `remove_remote=True`.

### 2. Zero-Blocker Storage Defaults, Config Schema v2 & JIT Destination Creation

1.  **Dependency & Path Resolution ([src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py)):**
    *   Add `platformdirs>=4.3.0` to `[project.dependencies]` via [uv](https://docs.astral.sh/uv/) (`uv add platformdirs`; PEP 735 groups unchanged; zero `requirements.txt` or `setup.py`).
    *   Directory resolution priority: (a) explicit `NOTEBOOKBRIDGE_CONFIG_PATH` / CLI flags, (b) existing legacy `~/.notebookbridge/` directory if `config.json`, `workspace/`, or `state/` already exists on disk (preserving upgrading `v3.8.0` profiles), and (c) OS-standard `platformdirs.user_data_dir("NotebookBridge")` (`workspace/`, `state/`) and `platformdirs.user_downloads_dir()` (`downloads/`) auto-created on startup.
2.  **`AppConfig` (`schema_version: 2`):**
    *   Add `theme_mode: str = "system"` normalized in `from_dict` against `{"system", "light", "dark"}` (unknown/null values fall back to `"system"`).
    *   Introduce `AppConfigStore.are_configured_paths_writable()` to replace `is_setup_complete_and_writable()`. During Wave 1–2, keep thin backward-compatible compatibility defaults (`setup_completed: bool = True`, `default_export_target: str = "disk_only"`, and `is_setup_complete_and_writable` delegating to `are_configured_paths_writable()`) so existing Wave 1–2 tests remain green, then remove both legacy fields atomically in Wave 3 alongside the Cap 32 shell/test synchronization while `AppConfig.from_dict` silently strips legacy `"default_export_target"` and `"setup_completed"` keys from v1 `config.json`.
    *   Remove the `Incomplete Setup` modal block from `NotebookBridgeUniversalApp.navigate_to_view` and `SettingsToolsView.attempt_leave_setup`; auto-initialized directories allow immediate landing on `Update Notebook`.
    *   Add CLI subcommands (`library list|prune|delete|reconcile`, `health`, `bug-report`) and remove `--default-target` from `notebookbridge setup`.
3.  **JIT Prompts & Inline `+ Create New...` (`33.4`, `34.2`):**
    *   Missing target settings (Google NotebookLM session, Obsidian vault folder, Cloud backup folder, AnythingLLM / `LocalRAG` endpoint + key, IMAP credentials) prompt inline in Step 3 or `Merge Notebooks` **only** when that destination/connector is selected.
    *   Inline `+ Create New...` validates non-empty alphanumeric/space/hyphen/underscore names and writable local paths (rejecting `..` traversal) before calling `ensure_notebook_exists` across [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (`NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`) and [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) (`ObsidianTargetProvider`, plus `validate_writable_destination_dir` for local Cloud Backup folders), appends and pre-selects the created target in Step 3 immediately, and persists new vault/cloud folder paths to `AppConfigStore`.

### 3. Material 3 Visual System, 5-Destination Shell & Form Ergonomics (`34.1`, `34.4`, `35.1`–`35.3`)

1.  **Centralized M3 Theme (to create: `src/notebookbridge/gui/theme.py`):**
    *   Define light and dark `ft.Theme` palettes using Material 3 color-scheme tokens (`ft.Colors.SURFACE`, `SURFACE_CONTAINER_LOW`, `ON_SURFACE`, `ON_SURFACE_VARIANT`, `PRIMARY`, `PRIMARY_CONTAINER`, `ERROR`, `ERROR_CONTAINER`) and a typed `SemanticPalette` dataclass (`get_semantic_palette(is_dark: bool)`) guaranteeing WCAG AA contrast without hardcoded `GREY_700`, `AMBER_50`, `RED_50`, and `BLUE_700` literals across views.
    *   Enforce the `4 / 8 / 16 / 24 / 32` spacing scale, `max_width <= 960` content wrapper on wide viewports down to `375px`, and 3-tier button hierarchy (`ft.FilledButton` primary, `ft.OutlinedButton` secondary, `ft.TextButton` tertiary).
    *   Changing **Theme Mode** (`System` / `Light` / `Dark`) in `Settings & Tools -> Preferences` updates `page.theme_mode`, persists `AppConfig.theme_mode`, and refreshes mounted views without destroying active form inputs.
2.  **5-Destination Navigation & Shell Fixes ([src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py)):**
    *   Update `UseCaseDestination` and `PRIMARY_USE_CASE_DESTINATIONS` to 5 plain-language destinations:
        1. `Update Notebook` (`ft.Icons.UPLOAD_FILE`)
        2. `Source Library` (`ft.Icons.LIBRARY_BOOKS`)
        3. `Compact a Notebook` (`ft.Icons.COMPRESS`)
        4. `Merge Notebooks` (`ft.Icons.MERGE_TYPE`)
        5. `Settings & Tools` (`ft.Icons.SETTINGS`)
    *   Add `NotebookBridge` brand header above the desktop `NavigationRail`, render all 5 destinations identically in desktop `NavigationRail` and mobile `NavigationBar`, remove the redundant bottom-sidebar gear `PopupMenuButton`, keep the clickable profile summary badge (`_profile_subtitle_text` showing `f"Workspace: {Path(cfg.workspace_dir).name}"`) navigating to `Settings & Tools -> Preferences` via `SettingsToolsView.select_section("preferences")`, highlight active tabs in `SettingsToolsView` (`FilledTonalButton` vs `OutlinedButton`), and purge `Quick Ingest`, `Team Vault`, `RBAC`, `Preset Sharing`, [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md), and all `UC-*` / `ST-*` / `use case` UI strings.
    *   Cache view controllers (`_cached_views: dict[str, Any]`) per `NotebookBridgeUniversalApp` instance so `_update_ui()` preserves filter inputs, scroll offset, and inline creation state; host views inside an `expand=True` outer pane with `scroll=ft.ScrollMode.AUTO` on each view's primary `ft.Column`; default `set_status_bar(message: str, *, progress: float = 0.0, indeterminate: bool = False)` so `Switch Notebook` and terminal states reset `_bottom_progress_bar.value = 0.0`.
    *   Assign unique `semantics_label` / `tooltip` attributes to every interactive control, preventing Playwright `flt-semantics` collisions.
3.  **Form Ergonomics, Safeguards & Plain Copy (`35.2`):**
    *   Attach `on_submit` (`Enter`) handlers to all single-line inputs wired to the same inline validation + submission handler as their action button.
    *   Add `Browse...` native `FilePicker` buttons beside Preferences folder fields and JIT `Obsidian Vault` / `Cloud Storage Backup` path fields in `Merge Notebooks`; disable `Execute Merge` when `< 2` source notebooks are checked (`"Select at least 2 notebooks to merge"`) or destination collision exists (`"Destination notebook cannot match a selected source notebook"`).
    *   Replace hover-only `?` tooltips with clickable/keyboard-focusable `IconButton` dialogs displaying help text; bound Step 1 candidate/bookmark checklists in a fixed-height scrollable container with quick text filtering.
    *   Consolidate `Compact a Notebook` dry-run controls into one secondary `Preview Compaction` (`OutlinedButton`) and one primary `Compact Notebook` (`FilledButton`); reset `confirm_replace`, `force_prune`, and `allow_overwrite` **only** upon successful non-dry-run completion.
    *   Add a 5-second `SnackBar` (`"Staged sources cleared"`, action `"Undo"`) on `Clear Staged` (snapshot invalidated immediately if any new source is staged, and Undo safely updates `GuiWorkspaceState` even if the user navigated to another view); rename `Delete & Recreate Setup` to `Reset Preferences` behind a confirmation `AlertDialog` (`"Reset preferences to defaults?"`, `"Your Source Library, sync ledger, and local notebooks will not be deleted."`, `"Reset Preferences"` / `"Cancel"`).
    *   Remove `[OK]`/`[WARN]`/`(Deferred)` strings; render plain-language `FriendlyErrorTranslator` cards (`What failed`, `Why`, `What to do`) with a collapsed `"Technical Details"` `ExpansionTile` (using Flet `1.1.4` constructor properties `helper`, `expanded`, resolving `TD-030`).
4.  **Thread-Safe Background Tasks & Thin View Services (`35.3`):**
    *   Enforce pure background workers in `PipelineCoordinator.run_background_task`: worker `fn` runs inside `asyncio.to_thread` performing pure I/O and returning plain DTOs/results without touching `ft.Control`, calling `page.update()`, or mutating `state.extracted_documents`.
    *   `on_complete` and `on_error` execute on the Flet UI loop, update `GuiWorkspaceState`, re-enable trigger buttons, reset progress to `0.0`, and call `.update()` only when `getattr(ctrl, "page", None) is not None`.
    *   Route `CompactNotebookView.refresh_live_notebooks`, `MergeNotebooksView.refresh_notebooks`, `SettingsToolsView.run_preflight_check` / `export_diagnostic_bundle`, and all `ImportExportView` source scanners through this pattern with per-action in-flight busy locks.
    *   Delegate compaction and merge logic out of `CompactNotebookView` and `MergeNotebooksView` to `NotebookSyncCoordinator`, gating `extracted_documents` fallbacks strictly on matching `sanitize_notebook_slug(notebook_name) == sanitize_notebook_slug(state.active_notebook)` (`TD-028`, `TD-029`).

### 4. Help URI Resolution, 6-Probe Health Check, Zero-`gh` Bug Reporter & Corpus Builders

1.  **`HelpLinker` ([src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py), `34.4`):**
    *   Replace legacy `UC1_IMPORT_EXPORT` / `UC2_COMPACT` / `UC3_MERGE` topic targets with `UPDATE_NOTEBOOK`, `SOURCE_LIBRARY`, `COMPACT_NOTEBOOK`, `MERGE_NOTEBOOKS`, `SETTINGS_TOOLS`, `HEALTH_CHECK`, and `BUG_REPORT` mapped to updated headings in [docs/USER_GUIDE.md](../../USER_GUIDE.md) and [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) (while keeping non-UC topic aliases `PREFLIGHT_HEALTH`, `STATE_STORAGE`, `SYNC_ERRORS`, `OBSIDIAN_EXPORT` for backward compatibility).
    *   Resolve `docs_dir` across repo root and `sys._MEIPASS`. `get_documentation_url(topic)` returns `resolved_file.as_uri() + f"#{anchor}"` (`file://`) when local docs exist and `https://github.com/markmaxey/notebookbridge/blob/master/docs/{doc}#{anchor}` otherwise.
    *   To avoid Windows `ShellExecuteW` `FileNotFoundError` on `file://...#anchor` and ensure browsers jump to headings on all OSes, `HelpLinker.open_topic(topic)` renders the target Markdown section/anchors into an ephemeral local HTML viewer file (`notebookbridge_help_<slug>.html` in `tempfile.gettempdir()`) with matching `id="<anchor>"` heading targets and opens it cleanly (falling back to fragment-free `file://` or GitHub HTTPS docs URL if browser fragment launch fails).
2.  **6-Probe Async System Health Check & Zero-`gh` Bug Reporter (`34.3`):**
    *   `PreflightValidator.run_health_check()` is a **synchronous** pure-I/O method returning `SystemHealthReport` (dispatched via `PipelineCoordinator.run_background_task`) executing 6 bounded probes (`<= 500ms` disk, `<= 1.0s` network to `https://notebooklm.google.com`, guarded subprocess check for Tesseract classifying missing OCR binary as optional `WARN` rather than `FAIL`), aligning `check_session_health` default profile directory with `resolve_default_playwright_profile_dir()`.
    *   `DiagnosticExporter` updates `"package": "notebookbridge"`, caps `errors.log` inside `diagnostics-<timestamp>.zip` to trailing `2 MB` / `5,000` lines, and extends `sanitize_pii()` to tokenize `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`, `HOME`, `USERPROFILE`, `LOCALAPPDATA`, and `APPDATA` alongside emails, bearer tokens, IPs, and secret keys.
    *   `GitHubBugReporter.build_github_issue_url()` enforces `MAX_ISSUE_URL_CHARS = 1800`, truncating URL `body` safely to a concise summary + zip filename + `"Full details copied to clipboard — paste below"`.
    *   `SettingsToolsView` presents a guided 2-step Bug Report modal (`"1. Paste clipboard diagnostics into the opened GitHub issue tab"` -> `"2. Drag and drop diagnostics-<timestamp>.zip into your new GitHub issue"`), copies the unabridged scrubbed Markdown using Flet `1.1.4` `ft.Clipboard` registered in `page.services` via `page.run_task(clipboard.set, report_md)` (with an inline copyable fallback text box if clipboard fails), reveals the zip in the OS file manager, and shows `"Submit directly via gh CLI"` only as a secondary optional action if `gh auth status` succeeds.
3.  **Deterministic Cross-OS Corpus Builders (to create: `tests/fixtures/corpus/builders.py`, `34.5`):**
    *   Keep only small UTF-8 text/HTML/JSON snapshots in Git ([tests/fixtures/sample_sources/](../../../tests/fixtures/sample_sources/) indexed in [tests/fixtures/README.md](../../../tests/fixtures/README.md)); synthesize `PDF` (dynamically computed `xref` offsets), scanned `OCR` image-PDF (Pillow `ImageFont.load_default(size=32)` at 300 DPI black-on-white — zero `/usr/share/fonts/` paths), `DOCX` (`python-docx`, already in [pyproject.toml](../../../pyproject.toml)), `XLSX` (`openpyxl`, already in [pyproject.toml](../../../pyproject.toml)), and `WAV` (stdlib `wave` 16kHz mono PCM) once per pytest session (`scope="session"`) into `tmp_path_factory.getbasetemp() / "corpus"` (or `Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "corpus"` when invoked outside pytest).

### 5. Legacy Deletion & Cap 32 Test Synchronization Strategy

To prevent broken imports, [PyInstaller](https://pyinstaller.org) failures, or [scripts/verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py) errors while keeping **every atomic Story `1.1`–`3.4` Green on `pytest`, `ty check`, and `ruff check`**, removal and rebrand happen in two strict atomic stages:
1.  **Wave 2 Story 2.1 — Legacy Vault, Virality & `--default-target` Removal:** Remove `encrypted_vault` and `virality` from [src/notebookbridge/presets/__init__.py](../../../src/notebookbridge/presets/__init__.py), [src/notebookbridge/presets/README.md](../../../src/notebookbridge/presets/README.md), and [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) (replacing `self._virality`/`self._vault` with `None` stubs until Story 3.1 deletes `gui/workspaces/`); delete [src/notebookbridge/presets/encrypted_vault.py](../../../src/notebookbridge/presets/encrypted_vault.py) and [src/notebookbridge/presets/virality.py](../../../src/notebookbridge/presets/virality.py); remove `--default-target` from `notebookbridge setup`; and **atomically** delete/update all affected tests ([tests/features/security_resilience/encrypted_vault.feature](../../../tests/features/security_resilience/encrypted_vault.feature), [tests/features/setup_presets/presets_virality.feature](../../../tests/features/setup_presets/presets_virality.feature), [tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature), [tests/features/e2e/gui_production_parity_ux.feature](../../../tests/features/e2e/gui_production_parity_ux.feature), [tests/features/setup_presets/gui_setup_presets_vault.feature](../../../tests/features/setup_presets/gui_setup_presets_vault.feature), [tests/features/core_domain/cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature) and matching `test_*.py` suites).
2.  **Wave 3 Shell Cutover (Stories 3.1 & 3.4) — `gui/workspaces/`, `AppConfig` Shim Removal & Cap 32 Synchronization:** Remove `gui.workspaces.*` hiddenimports from [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), delete [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/README.md), remove the temporary `setup_completed` / `default_export_target` compatibility shims from `AppConfig`, switch `UseCaseDestination` to the 5 plain destinations, consolidate `CompactNotebookView` controls, and **atomically** update every referencing `.feature`, `test_*.py`, and Playwright E2E file listed in Item 22.

--------------------------------------------------------------------------------

## Alternatives Considered

### Alternative A: Per-Notebook Full Snapshot Copies in Pack Cache
*   **Pros:** Eliminates missing-file errors if a user deletes a local file before re-packing a shared remote bundle, with minimal schema changes to `GuiWorkspaceState`.
*   **Cons:** Multiplies local disk usage by $O(N \times M)$ across shared notebooks and creates silent divergence when a user edits a document in the Source Library while older snapshots remain in per-notebook pack caches.
*   **Reason for Rejection:** Rejected by author: content-addressed blobs under `.library/blobs/<sha256>` paired with `.meta.json` `ContextMetadata` sidecars keyed by body `content_hash` and active bundle refcount tombstones provide the same lossless offline re-pack guarantee with zero payload duplication.

### Alternative B: Keeping Legacy `state.json` Alongside `sync_ledger.json`
*   **Pros:** Avoids writing a one-way v1 migration helper and keeps legacy tests untouched during rollout.
*   **Cons:** Dual state files (`<state_dir>/state.json` vs. `<state_dir>/notebooks/<slug>/state.json` vs. `sync_ledger.json`) guarantee split-brain drift between CLI runs, GUI runs, and selective compaction pruning.
*   **Reason for Rejection:** Rejected by author: replacing both legacy paths with a single atomic `sync_ledger.json` (`schema_version: 1`) + `ledger_audit.jsonl` and a one-way v1 import eliminates split-brain state bugs permanently.

### Alternative C: Retaining `Default Export Target`, `setup_completed` Startup Gate, and Deprecated Modules
*   **Pros:** Avoids touching legacy Cap 32 tests, PyInstaller `hiddenimports`, and CLI `--default-target` flags.
*   **Cons:** Forces first-run users through an unnecessary blocking setup gate, exposes unused RBAC/Team Vault/Quick Ingest controls, and preserves 6-workspace legacy code that diverges from the 5-destination workflow model.
*   **Reason for Rejection:** Rejected by author: NotebookBridge has no external production users pinned to legacy presets, so full deletion and `config.json` schema v2 cleanup remove dead maintenance surface rather than hiding it.

### Alternative D: Committing Static Binary Fixtures (`PDF`, `DOCX`, `XLSX`, `WAV`, Scanned Images) in Git
*   **Pros:** Zero runtime fixture-generation step during `pytest` collection.
*   **Cons:** Bloats Git history with opaque binary blobs and makes small edge-case variations (e.g., corrupted xref vs. valid scanned 300 DPI text) harder to maintain.
*   **Reason for Rejection:** Rejected by author: deterministic session-scoped Python/Pillow builders (`tests/fixtures/corpus/builders.py`) keep Git lean while producing repeatable cross-OS binary inputs.

### Alternative E: Keeping `Settings & Tools` in a Sidebar Gear `PopupMenuButton` or Rewriting Views to `@ft.component`
*   **Pros:** Leaving `Settings & Tools` inside `PopupMenuButton` avoids updating Cap 32 navigation tests; independently, rewriting every view with `@ft.component` / `page.render` would remove imperative `.update()` calls.
*   **Cons:** Keeping a gear `PopupMenuButton` hides a primary utility destination without an active rail highlight or mobile bottom-bar parity; separately, rewriting all 4 existing multi-step views (`1,900+` lines in [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py)) to `@ft.component` mid-milestone introduces high regression risk across existing Flet control-tree tests.
*   **Reason for Rejection:** Rejected by author: promoting `Settings & Tools` as the 5th primary destination achieves Material 3 rail/bar parity, and keeping existing view classes with cached controllers, `getattr(ctrl, "page", None) is not None` targeted `.update()` guards, and pure I/O background workers solves thread safety without discarding Cap 32 test compatibility.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & Privacy:**
    *   `sanitize_pii()` in [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) must scrub `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`, emails, bearer tokens, IPs, and secret key/value pairs before writing `diagnostics-<timestamp>.zip`, copying to clipboard, or building GitHub URLs.
    *   Logs inside `diagnostics-<timestamp>.zip` are capped to the trailing `2 MB` or `5,000` lines; GitHub `issues/new` URLs are capped at `1,800` characters to stay within Windows `ShellExecute` limits.
    *   All YAML frontmatter parsing uses `yaml.safe_load` / `yaml.safe_dump` exclusively; Source Library text search uses literal substring matching (never unescaped user regex compilation).
    *   Inline destination path creation rejects `..` traversal and non-writable directories prior to adapter invocation.
*   **Performance & Latency:**
    *   `PreflightValidator.run_health_check()` enforces `<= 1.0s` network probe timeout and `<= 500ms` disk probe limits, running synchronously inside `PipelineCoordinator.run_background_task` off the Flet UI thread.
    *   Deterministic binary corpus builders run once per `pytest` session (`scope="session"`) under `tmp_path_factory.getbasetemp() / "corpus"` to minimize test suite overhead.
    *   Dynamic compaction accounts for `existing_bundle_count` and clamps bundle sizes to `<= 450,000` words to stay within NotebookLM's 50-source and 500k-word limits.
*   **Rollout, Backward Compatibility & Rollback:**
    *   `AppConfig.from_dict` reads legacy v1 `config.json` files cleanly, normalizing unrecognized `theme_mode` values to `"system"` and stripping removed keys (`default_export_target`, `setup_completed`) on next save (`schema_version: 2`).
    *   Existing `~/.notebookbridge/` profiles are preserved automatically when present on disk; `platformdirs` defaults initialize only fresh installs (unless `NOTEBOOKBRIDGE_CONFIG_PATH` is set).
    *   `SyncLedgerService` performs a non-destructive one-way import from legacy `state.json` files (root under `"default"`, per-notebook under `<slug>`, with synthetic `BundleManifest` records) when `sync_ledger.json` does not yet exist.
    *   In-place selective removal executes Phase 1 (upload replacement bundle) before Phase 2 (delete replaced remote ID) and records `txn_id` + `pending_delete` in `ledger_audit.jsonl`, with automatic `reconcile_pending_deletes()` recovery on startup/preflight and confirmed quota-swap handling at the 50-source ceiling.
    *   All implementation changes remain gated behind the Stage C Docs-Only GitHub PR review (`docs/cap33-35-review`) prior to Stage D execution.

--------------------------------------------------------------------------------

## Additional Resources

*   Use Case Contracts & UI/CLI Traceability: [.scratch/use-cases-notebookbridge-ux-and-library.md](../../../.scratch/use-cases-notebookbridge-ux-and-library.md)
*   Edge Cases Catalogs: [.scratch/edge-cases-cap33-34.md](../../../.scratch/edge-cases-cap33-34.md) and [.scratch/edge-cases-cap35.md](../../../.scratch/edge-cases-cap35.md)
*   Stage B Pre-Mortem Audits: [2026-12-16-cap33-34-pre-mortem-audit.md](2026-12-16-cap33-34-pre-mortem-audit.md) and [2026-12-16-cap35-pre-mortem-delta.md](2026-12-16-cap35-pre-mortem-delta.md)
*   WSJF Prioritization Matrix: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Domain Data Contracts & Service Schemas

To enable independent TDD subagents across Waves 1–3 without interface drift or `ty check` ambiguity, the new modules enforce these exact typed dataclasses (`from __future__ import annotations`):

*   **`SourceLibraryEntry`** (`src/notebookbridge/services/source_library.py`):
    `source_id: str`, `title: str`, `path: Path`, `content_hash: str`, `logical_hash: str`, `original_timestamp: str`, `processed_timestamp: str`, `original_source_location: str`, `original_content_type: str`, `author: str`, `tags: tuple[str, ...]`, `linked_notebooks: tuple[str, ...]`, `word_count: int`.
*   **`SourceFilterCriteria`** (`src/notebookbridge/services/source_library.py`):
    `query: str = ""`, `original_start: str | None = None`, `original_end: str | None = None`, `processed_start: str | None = None`, `processed_end: str | None = None`, `location_prefix: str = ""`, `content_type: str = ""`, `linked_notebook: str = ""`, `sort_by: Literal["title", "original_timestamp", "processed_timestamp", "word_count", "original_content_type"] = "processed_timestamp"`, `descending: bool = True`.
*   **`BlobMetadataRecord` & `BlobRefcountRecord`** (`src/notebookbridge/services/source_library.py`):
    `BlobMetadataRecord(sha256: str, title: str, metadata: dict[str, Any])`; `BlobRefcountRecord(sha256: str, refcount: int, tombstoned: bool, blob_path: Path, meta_path: Path)`.
*   **`SyncLedgerEntry`, `BundleManifest`, `LedgerAuditRecord`, `SyncMappingLedger`** (`src/notebookbridge/services/sync_ledger.py`):
    - `SyncLedgerEntry(source_id: str, part_index: int, title: str, content_hash: str, logical_hash: str, target_type: str, notebook_slug: str, bundle_id: str | None = None, remote_source_id: str | None = None, last_synced_at: str = "", locally_deleted: bool = False)` — JSON map key: `make_entry_key(normalized_source_id, part_index, target_type, notebook_slug)` joining `urllib.parse.quote(part, safe="")` with `"::"`.
    - `BundleManifest(bundle_id: str, generation: int, remote_source_id: str | None, member_source_ids: list[str], member_content_hashes: dict[str, str], word_count: int, pending_delete: bool = False)` — JSON map key: `make_bundle_key(target_type, notebook_slug, bundle_id)`.
    - `LedgerAuditRecord(txn_id: str, action: str, notebook_slug: str, bundle_id: str, remote_source_id: str, status: str, timestamp: str)`.
    - `SyncMappingLedger(schema_version: int = 1, entries: dict[str, SyncLedgerEntry] = field(default_factory=dict), bundles: dict[str, BundleManifest] = field(default_factory=dict))`.
*   **`NotebookSyncCoordinator` DTOs** (`src/notebookbridge/services/notebook_sync_coordinator.py`):
    - `ExportTargetRequest(target_type: str, notebook_slug: str, notebook_name: str, provider: TargetProvider | None = None, destination_dir: Path | None = None)`
    - `ExportBatchResult(succeeded_targets: list[str], failed_targets: dict[str, str], library_paths: list[Path])`
    - `SelectiveRemovalPreview(notebook_slug: str, standalone_remote_ids: list[str], affected_bundles: list[BundleManifest], missing_siblings: list[str])`
    - `SelectiveRemovalResult(deleted_remote_ids: list[str], uploaded_bundle_ids: list[str], skipped_missing_siblings: list[str], pending_deletes_remaining: int)`
    - `LocalDeletionPlan(deleted_candidates: list[Path], linked_notebooks: dict[str, list[str]])`
    - `LocalDeletionResult(deleted_paths: list[Path], failed_paths: dict[Path, str], tombstoned_blobs: list[str], remote_result: SelectiveRemovalResult | None = None)`
*   **`HealthCheckProbe` & `SystemHealthReport`** ([src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)):
    `HealthCheckProbe(probe_id: str, name: str, status: Literal["PASS", "WARN", "FAIL"], message: str, latency_ms: float)`; `SystemHealthReport(probes: list[HealthCheckProbe], overall_status: Literal["PASS", "WARN", "FAIL"], passed: bool, timestamp: str)`.
*   **`SemanticPalette`** (`src/notebookbridge/gui/theme.py`):
    `SemanticPalette(is_dark: bool, success: str, success_bg: str, warning: str, warning_bg: str, error: str, error_bg: str, info: str, info_bg: str, surface_container: str, on_surface: str, on_surface_variant: str)`.

### Target Files to Create, Modify, or Delete

#### 1. [pyproject.toml](../../../pyproject.toml) and [uv.lock](../../../uv.lock) (Modify)
*   **Type / Scope:** Package & Dependency Configuration (`modern-python`)
*   **Proposed Changes:** Add `platformdirs>=4.3.0` via `uv add platformdirs` and refresh [uv.lock](../../../uv.lock) via `uv sync --all-groups`. Retain PEP 735 `[dependency-groups]` (`dev`, `audit`, `lint`, `test`) and strict [Ruff](https://docs.astral.sh/ruff/) / [ty](https://docs.astral.sh/ty/) / `pytest` settings without introducing `requirements.txt` or `setup.py`.

#### 2. [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py) (Modify)
*   **Type / Scope:** Persistence Adapter Utility
*   **Proposed Changes:** Extract and export a shared `atomic_replace_with_retry(temp_path: Path, target_path: Path, backoff_delays: tuple[float, ...] = ...)` helper using `threading.Event().wait(delay)` instead of `time.sleep(delay)` (resolving `TD-023` and `TD-027`) for reuse by `AppConfigStore` and `SyncLedgerService`.

#### 3. `src/notebookbridge/services/source_library.py` (Create)
*   **Type / Scope:** Headless Domain Service (`33.1`, `33.3`)
*   **Proposed Changes:** Implement `SourceLibraryEntry`, `SourceFilterCriteria`, `BlobMetadataRecord`, `BlobRefcountRecord`, and `SourceLibraryService`:
    *   `index_workspace(workspace_dir: Path) -> list[SourceLibraryEntry]`: recursively scans `.md` files while skipping dot-directories (`.library/`) and enriches `linked_notebooks` dynamically from `SyncLedgerService`.
    *   `write_source(doc: SourceDocument, workspace_dir: Path, *, tags: Sequence[str] = (), relative_subdir: str = "") -> Path`: serializes full `ContextMetadata` ([src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)) via `yaml.safe_dump` into YAML frontmatter and persists body bytes + `.meta.json` sidecar under `.library/blobs/<sha256>`.
    *   `compute_body_content_hash(raw_markdown: str) -> tuple[ContentHash, ContentHash]`: computes hashes strictly over body text excluding YAML frontmatter.
    *   `filter_and_sort(entries: Sequence[SourceLibraryEntry], criteria: SourceFilterCriteria) -> list[SourceLibraryEntry]`: enforces ISO date range validation (`start <= end`), literal case-insensitive substring matching, and column sorting.
    *   `resolve_blob_document(sha256: str, workspace_dir: Path) -> SourceDocument | None` and `tombstone_and_vacuum(source_ids: Sequence[str], active_ledger: SyncMappingLedger, workspace_dir: Path) -> list[Path]`.

#### 4. `src/notebookbridge/services/sync_ledger.py` (Create)
*   **Type / Scope:** Headless Ledger Persistence Service (`33.2`, `33.3`)
*   **Proposed Changes:** Implement `SyncLedgerEntry`, `BundleManifest`, `LedgerAuditRecord`, `SyncMappingLedger` (`schema_version: int = 1`), and `SyncLedgerService` using canonical URL-encoded `"::"` composite keys (`(normalized_source_id, part_index, target_type, notebook_slug)` and `(target_type, notebook_slug, bundle_id)`), atomic persistence via `atomic_replace_with_retry`, append-only `<state_dir>/ledger_audit.jsonl`, and `migrate_from_legacy_state(state_dir: Path) -> SyncMappingLedger` importing root `state.json` under `"default"` and `notebooks/<slug>/state.json` under `<slug>` with synthesized standalone `BundleManifest` records.

#### 5. `src/notebookbridge/services/notebook_sync_coordinator.py` (Create)
*   **Type / Scope:** Headless Multi-Target Sync, Re-Packing & Compaction/Merge Orchestrator (`33.2`–`33.4`, `35.3`)
*   **Proposed Changes:** Implement `NotebookSyncCoordinator` delegating single-notebook packing to `SingleNotebookCompactionEngine`:
    *   `execute_export(docs: Sequence[SourceDocument], targets: Sequence[ExportTargetRequest], ...) -> ExportBatchResult`
    *   `reconcile_pending_deletes(notebook_slug: str | None, target_provider: TargetProvider) -> int`
    *   `preview_selective_removal(notebook_slug: str, source_ids: Sequence[str]) -> SelectiveRemovalPreview`
    *   `remove_sources_from_notebook(notebook_slug: str, source_ids: Sequence[str], target_provider: TargetProvider, *, delete_full_bundle: bool = False, allow_quota_swap: bool = False) -> SelectiveRemovalResult`
    *   `plan_local_deletion(source_ids: Sequence[str]) -> LocalDeletionPlan` and `delete_local_sources(source_ids: Sequence[str], *, remove_remote: bool = False, target_providers: dict[str, TargetProvider] | None = None) -> LocalDeletionResult`
    *   `preview_compaction(...)`, `execute_compaction(...)`, and `execute_merge(...)` extracted from `CompactNotebookView` and `MergeNotebooksView` during Wave 3 Story 3.3.

#### 6. [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (Modify)
*   **Type / Scope:** Single-Notebook Compaction Engine Hardening (`33.2`, `33.3`)
*   **Proposed Changes:** Update `LocalNotebookExporter.format_yaml_frontmatter` and `extract_notebook_sources` to serialize/parse via `PyYAML` (`yaml.safe_dump` / `yaml.safe_load`) preserving all `ContextMetadata` fields ([src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)). Implement slot-aware dynamic bundle sizing (`available_slots = max(1, 45 - existing_bundle_count)`, `min(450_000, ...)`, `NotebookCapacityExceededError`) and `450,000`-word splitting in `SingleNotebookCompactionEngine`, scoping mutation checks strictly to `target_notebook_slug` ledger entries.

#### 7. [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py) (Modify)
*   **Type / Scope:** Synchronous 6-Probe Health Check & Session Path Alignment (`34.3`)
*   **Proposed Changes:** Add `HealthCheckProbe`, `SystemHealthReport`, and **synchronous** pure-I/O `PreflightValidator.run_health_check(...) -> SystemHealthReport` (running 6 probes: disk space, writable dirs, Playwright, session cookies via `resolve_default_playwright_profile_dir()`, Tesseract OCR as optional `WARN`, and `<= 1.0s` network probe). Align `check_session_health` with `resolve_default_playwright_profile_dir()`.

#### 8. [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) and [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) (Modify)
*   **Type / Scope:** PII Sanitizer, Diagnostics Bundle & Zero-`gh` Bug Reporter (`34.3`)
*   **Proposed Changes:** Update `DiagnosticExporter.collect_system_info()` to `"package": "notebookbridge"`, cap `errors.log` in `diagnostics-<timestamp>.zip` to trailing `2 MB` / `5,000` lines, extend `sanitize_pii()` for `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`, and enforce `MAX_ISSUE_URL_CHARS = 1800` in `GitHubBugReporter.build_github_issue_url()`.

#### 9. [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (Modify)
*   **Type / Scope:** CLI Parity Entrypoints (`33.1`–`33.3`, `34.1`–`34.3`)
*   **Proposed Changes:** Remove `--default-target` and `config.setup_completed = True` coupling from `setup` (Wave 2 Story 2.1); add `library` (`list`, `prune [--delete-full-bundle] [--allow-quota-swap]`, `delete [--remove-remote]`, `reconcile`), `health`, and `bug-report` subcommands wired directly to `SourceLibraryService`, `NotebookSyncCoordinator`, `PreflightValidator`, and `GitHubBugReporter`.

#### 10. [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py) (Modify)
*   **Type / Scope:** Config Schema v2 & `platformdirs` Defaults (`34.2`, `35.1`)
*   **Proposed Changes:** Resolve directories via `NOTEBOOKBRIDGE_CONFIG_PATH` -> existing `~/.notebookbridge/` -> `platformdirs` (`user_data_dir("NotebookBridge")`, `user_downloads_dir()`), auto-creating directories on startup. Upgrade `AppConfig` to `schema_version: int = 2` with `theme_mode: str = "system"`. Introduce `AppConfigStore.are_configured_paths_writable()` to replace `is_setup_complete_and_writable()` and reuse `atomic_replace_with_retry`. Retain temporary compatibility defaults during Waves 1–2 (`setup_completed: bool = False`, `default_export_target: str = "disk_only"`, and `is_setup_complete_and_writable()` checking `self.load().setup_completed` before delegating to `are_configured_paths_writable()`) so existing Cap 32 setup-gating tests stay Green, then remove both legacy fields and `is_setup_complete_and_writable()` atomically in Wave 3 Story 3.1 alongside shell/test updates while `from_dict` strips legacy keys cleanly.

#### 11. `src/notebookbridge/gui/theme.py` (Create)
*   **Type / Scope:** Material 3 Theme & Token Module (`35.1`)
*   **Proposed Changes:** Provide `THEME_MODES = ("system", "light", "dark")`, `SPACING_XS = 4`, `SPACING_S = 8`, `SPACING_M = 16`, `SPACING_L = 24`, `SPACING_XL = 32`, `MAX_CONTENT_WIDTH = 960`, `SemanticPalette`, `build_light_theme() -> ft.Theme`, `build_dark_theme() -> ft.Theme`, `resolve_flet_theme_mode(mode: str) -> ft.ThemeMode`, and `get_semantic_palette(is_dark: bool) -> SemanticPalette`.

#### 12. [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (Modify)
*   **Type / Scope:** Shared GUI State & Plain-Language Errors (`33.1`, `34.1`, `35.1`, `35.2`)
*   **Proposed Changes:** In Wave 3, update `UseCaseDestination` to 5 destinations (`UPDATE_NOTEBOOK`, `SOURCE_LIBRARY`, `COMPACT_NOTEBOOK`, `MERGE_NOTEBOOKS`, `SETTINGS_TOOLS`), retire `WorkspaceName` / `VIEW_ALIASES` legacy workspace enums, add `SourceLibraryFilterState` and `ClearStagedSnapshot`, route ledger synchronization via `SyncLedgerService`, and update `FriendlyErrorTranslator` to emit plain-language `title`, `user_guidance`, and `technical_summary` without `[OK]`/`[WARN]` tags.

#### 13. [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) (Modify)
*   **Type / Scope:** Documentation URI & Anchor Resolver (`34.4`)
*   **Proposed Changes:** Add `UPDATE_NOTEBOOK`, `SOURCE_LIBRARY`, `COMPACT_NOTEBOOK`, `MERGE_NOTEBOOKS`, `SETTINGS_TOOLS`, `HEALTH_CHECK`, `BUG_REPORT` mapped to [docs/USER_GUIDE.md](../../USER_GUIDE.md) and [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) (retaining non-UC aliases `PREFLIGHT_HEALTH`, `STATE_STORAGE`, `SYNC_ERRORS`, `OBSIDIAN_EXPORT`); resolve `docs_dir` across repo root and `sys._MEIPASS`; return `resolved_file.as_uri() + f"#{anchor}"` (`file://`) or GitHub HTTPS fallback from `get_documentation_url()`; and open a lightweight rendered local HTML anchor viewer (with fragment-safe / HTTPS fallback on Windows `ShellExecuteW`) inside `open_topic()`.

#### 14. [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py), and [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (Modify)
*   **Type / Scope:** Coordinator Marshaling & Adapter Creation Validation (`33.4`, `34.2`, `35.3`)
*   **Proposed Changes:** Ensure `PipelineCoordinator.run_background_task` isolates pure I/O workers and dispatches `on_complete` / `on_error` cleanly on the active UI loop; remove legacy `state.json` split-brain calls; enforce non-empty/valid name and writable path checks (rejecting `..` traversal) inside `ensure_notebook_exists` across `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider` (`target_provider.py`), and `ObsidianTargetProvider` (`gui/targets.py`), plus `validate_writable_destination_dir` for Cloud Backup Folders.

#### 15. [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (Modify)
*   **Type / Scope:** 5-Destination Adaptive Shell (`34.1`, `34.2`, `34.4`, `35.1`, `35.3`)
*   **Proposed Changes:** Add `NotebookBridge` brand header above desktop `NavigationRail`, render 5 destinations identically in `NavigationRail` and `NavigationBar`, remove `_build_quick_ingest_drawer`, `_build_settings_menu`, `_workspaces`, and `_show_leave_setup_warning`. Keep clickable profile badge (`_profile_subtitle_text = f"Workspace: {Path(cfg.workspace_dir).name}"`) calling `navigate_to_view(UseCaseDestination.SETTINGS_TOOLS)` + `SettingsToolsView.select_section("preferences")`. Cache mounted view controllers (`_cached_views`), apply live `page.theme_mode` via `src/notebookbridge/gui/theme.py`, wrap active view pane in `expand=True` bounded container, default `set_status_bar(..., progress: float = 0.0, indeterminate: bool = False)`, and provide `open_source_library_selection_in_update(entries: Sequence[SourceLibraryEntry]) -> None`.

#### 16. `src/notebookbridge/gui/views/source_library.py` (Create)
*   **Type / Scope:** Passive View for Source Library (`33.1`, `33.3`, `35.1`)
*   **Proposed Changes:** Build `SourceLibraryView` using M3 spacing/theme tokens and `scroll=ft.ScrollMode.AUTO`: search input (`on_submit`), date-range fields (`original_timestamp`, `processed_timestamp` with inline `start <= end` validation), location/type/linked-notebook filters, column sort controls, empty/zero-match cards (`"No local sources match the selected metadata filters"`, `Reset Filters`, `Import Sources in Update Notebook`), multi-select checkboxes with totals, *Add to Notebook(s)*, *Remove from Notebook* (modal showing re-pack preview + `"Missing Sibling Sources — Delete Entire Bundle Instead?"` guard for `delete_full_bundle`), and *Delete Locally* (`"Delete selected local sources?"` dialog with unchecked `[ ] Also remove from linked NotebookLM notebooks`).

#### 17. [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (Modify)
*   **Type / Scope:** Passive View for `Update Notebook` (`33.2`, `33.4`, `34.1`, `34.4`, `35.2`, `35.3`)
*   **Proposed Changes:** Rebrand to `Update Notebook` (purging `UC-1`), automatically persist uncompacted Source Library entries (`compact=False`), streamline Step 2 when items are pre-staged from Source Library, support Step 3 multi-notebook NotebookLM checklist (pre-selecting `active_notebook` + inline `+ Create New...` + JIT prompts), add `on_submit` (`Enter`) on single-line inputs, bound/filter Step 1 checklists, add 5-second `SnackBar` (`"Staged sources cleared"`, action `"Undo"`, safe across view switches and invalidated on new staging), render plain-language errors with collapsible `"Technical Details"`, make background workers pure I/O returning DTOs, lock buttons while in-flight, and marshal updates on the UI loop via `getattr(ctrl, "page", None) is not None`.

#### 18. [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py) and [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) (Modify)
*   **Type / Scope:** Passive Views for `Compact a Notebook` & `Merge Notebooks` (`34.1`, `35.1`–`35.3`)
*   **Proposed Changes:** Rebrand without `UC-2`/`UC-3`; replace duplicate compaction preview controls with single `Preview Compaction` (`OutlinedButton`) and `Compact Notebook` (`FilledButton`); add inline JIT Obsidian/Cloud path inputs + `Browse...` pickers in `MergeNotebooksView` and disable `Execute Merge` when `< 2` notebooks selected (`"Select at least 2 notebooks to merge"`) or collision exists (`"Destination notebook cannot match a selected source notebook"`); auto-reset `confirm_replace`, `force_prune`, and `allow_overwrite` **only** on successful non-dry-run completion; move orchestration into `NotebookSyncCoordinator`; convert `refresh_live_notebooks` and `refresh_notebooks` to pure `run_background_task` workers with UI-loop marshaling; gate `extracted_documents` fallbacks on matching active slug (`TD-028`, `TD-029`).

#### 19. [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (Modify)
*   **Type / Scope:** Passive View for `Settings & Tools` (`34.1`–`34.3`, `35.1`–`35.3`)
*   **Proposed Changes:** Remove `ST-1`/`ST-2`/`ST-3` codes, `Team Vault / RBAC / Preset Sharing`, `Default Export Target`, `Incomplete Setup` modal, and standalone `PII-Scrubbed Diagnostic Archive` button. Add `select_section(section: str)` hook + active-tab highlight (`FilledTonalButton` vs `OutlinedButton`), **Theme Mode** (`System` / `Light` / `Dark`) selector, `Browse...` folder pickers, clickable/keyboard `?` help dialogs, `Reset Preferences` confirmation modal (`"Reset preferences to defaults?"`), off-thread 6-probe **System Health Check** with pass/warn/fail badges, 2-step zero-`gh` **Create a GitHub Bug Report** modal (using Flet `1.1.4` `ft.Clipboard` in `page.services` via `page.run_task` + copyable fallback + OS folder reveal + optional secondary `gh` shortcut), and typed Flet `1.1.4` `helper`/`expanded` constructor parameters (`TD-030`).

#### 20. Retired Modules & Packaging Metadata ([src/notebookbridge/presets/README.md](../../../src/notebookbridge/presets/README.md), [src/notebookbridge/gui/workspaces/README.md](../../../src/notebookbridge/gui/workspaces/README.md), [packaging/README.md](../../../packaging/README.md)) (Modify / Delete)
*   **Type / Scope:** Dead-Code Removal & PyInstaller Manifest (`34.1`)
*   **Proposed Changes:**
    *   In Wave 2 Story 2.1: remove `EncryptedVault` and `ViralityShareEngine` imports/exports from [src/notebookbridge/presets/__init__.py](../../../src/notebookbridge/presets/__init__.py), [src/notebookbridge/presets/README.md](../../../src/notebookbridge/presets/README.md), and [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) (`None` stubs until Story 3.1); delete [src/notebookbridge/presets/encrypted_vault.py](../../../src/notebookbridge/presets/encrypted_vault.py) and [src/notebookbridge/presets/virality.py](../../../src/notebookbridge/presets/virality.py) atomically with their retired tests.
    *   In Wave 3 Story 3.1: remove `gui.workspaces.*` hiddenimports from [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec); delete [src/notebookbridge/gui/workspaces/README.md](../../../src/notebookbridge/gui/workspaces/README.md) and the entire `src/notebookbridge/gui/workspaces/` package atomically with shell cutover and Cap 32 test updates; update [src/notebookbridge/gui/README.md](../../../src/notebookbridge/gui/README.md) and [src/notebookbridge/README.md](../../../src/notebookbridge/README.md).

#### 21. Documentation & Architecture Sync ([docs/README.md](../../README.md)) (Modify)
*   **Type / Scope:** C4 + 4+1 Architecture Views, User Guides & Traceability (`34.1`, `34.4`, `smart-docs`)
*   **Proposed Changes:** Immediately post-approval, run `smart-docs` across [docs/architecture/README.md](../../architecture/README.md) ([1_Project_Overview.md](../../architecture/1_Project_Overview.md), [2_Architecture_Overview.md](../../architecture/2_Architecture_Overview.md), [3_Workflow_Overview.md](../../architecture/3_Workflow_Overview.md), [4_Logical_View.md](../../architecture/4_Logical_View.md), [5_Process_View.md](../../architecture/5_Process_View.md), [6_Development_View.md](../../architecture/6_Development_View.md), [7_Physical_View.md](../../architecture/7_Physical_View.md), [8_Scenarios_View.md](../../architecture/8_Scenarios_View.md), running `validate-mermaid` on every edited file); update [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), [docs/USE_CASES_CLI.md](../../USE_CASES_CLI.md), and [docs/USE_CASE_TRACEABILITY.md](../../USE_CASE_TRACEABILITY.md) to match the 5 destinations and verified `HelpLinker` anchors; mark `TD-023` and `TD-027`–`TD-030` resolved in [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md) once implemented.

#### 22. Test Corpus Builders, New Capability 33–35 BDD Suites & Cap 32 Synchronization ([tests/README.md](../../../tests/README.md)) (Create / Modify / Delete)
*   **Type / Scope:** Deterministic Corpus & Gherkin BDD Verification (`33.1`–`35.3`)
*   **Proposed Changes:**
    *   **Create `tests/fixtures/corpus/builders.py` + update [tests/fixtures/README.md](../../../tests/fixtures/README.md):** Session-scoped pure-Python/Pillow builders synthesizing `PDF` (dynamic `xref`), 300 DPI scanned `OCR` PDF (`ImageFont.load_default(size=32)`), `DOCX`, `XLSX`, and `WAV` (`wave` 16kHz mono PCM) in `tmp_path_factory.getbasetemp() / "corpus"` (or `tempfile.gettempdir()` fallback).
    *   **Create 12 Planned `.feature` + 12 `test_<topic>.py` pairs** matching the exact titles and scenarios in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) across `sources_discovery/`, `processing_targets/`, `setup_presets/`, `monitoring_diagnostics/`, `e2e/`, and `packaging_ci/`, plus folder `README.md` updates.
    *   **Wave 2 Story 2.1 Retired Test Deletions & `--default-target` Updates:** Delete [tests/features/security_resilience/encrypted_vault.feature](../../../tests/features/security_resilience/encrypted_vault.feature) / [tests/step_defs/security_resilience/test_encrypted_vault.py](../../../tests/step_defs/security_resilience/test_encrypted_vault.py), [tests/features/setup_presets/presets_virality.feature](../../../tests/features/setup_presets/presets_virality.feature) / [tests/step_defs/setup_presets/test_presets_virality.py](../../../tests/step_defs/setup_presets/test_presets_virality.py), [tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature) / [tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py](../../../tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py); update [tests/features/e2e/gui_production_parity_ux.feature](../../../tests/features/e2e/gui_production_parity_ux.feature) / [tests/step_defs/e2e/test_gui_production_parity_ux.py](../../../tests/step_defs/e2e/test_gui_production_parity_ux.py), [tests/features/setup_presets/gui_setup_presets_vault.feature](../../../tests/features/setup_presets/gui_setup_presets_vault.feature) / [tests/step_defs/setup_presets/test_gui_setup_presets_vault.py](../../../tests/step_defs/setup_presets/test_gui_setup_presets_vault.py), and [tests/features/core_domain/cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature) / [tests/step_defs/core_domain/test_cli_use_case_parity.py](../../../tests/step_defs/core_domain/test_cli_use_case_parity.py); update [tests/features/README.md](../../../tests/features/README.md) and [tests/step_defs/README.md](../../../tests/step_defs/README.md).
    *   **Wave 3 Shell Cutover & Cap 32 Synchronization (by domain):**
        *   `setup_presets/`: [tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py](../../../tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py), [tests/step_defs/setup_presets/test_universal_cross_platform_gui.py](../../../tests/step_defs/setup_presets/test_universal_cross_platform_gui.py), [tests/step_defs/setup_presets/test_gui_6workspace_web_dashboard.py](../../../tests/step_defs/setup_presets/test_gui_6workspace_web_dashboard.py), [tests/step_defs/setup_presets/test_gui_setup_presets_vault.py](../../../tests/step_defs/setup_presets/test_gui_setup_presets_vault.py), [tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py](../../../tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py), [tests/features/setup_presets/gui_state_pipeline.feature](../../../tests/features/setup_presets/gui_state_pipeline.feature) & [tests/step_defs/setup_presets/test_gui_state_pipeline.py](../../../tests/step_defs/setup_presets/test_gui_state_pipeline.py).
        *   `processing_targets/` & `monitoring_diagnostics/` & `sources_discovery/` & `audio_studio/`: [tests/step_defs/processing_targets/test_gui_processing_targets.py](../../../tests/step_defs/processing_targets/test_gui_processing_targets.py), [tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py](../../../tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py), [tests/step_defs/processing_targets/test_notebooklm_change_summarization.py](../../../tests/step_defs/processing_targets/test_notebooklm_change_summarization.py), [tests/step_defs/monitoring_diagnostics/test_gui_studio_monitor_diagnostics.py](../../../tests/step_defs/monitoring_diagnostics/test_gui_studio_monitor_diagnostics.py), [tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py](../../../tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py), [tests/step_defs/sources_discovery/test_gui_sources_discovery_media.py](../../../tests/step_defs/sources_discovery/test_gui_sources_discovery_media.py), [tests/step_defs/audio_studio/test_media_stt_google_passthrough.py](../../../tests/step_defs/audio_studio/test_media_stt_google_passthrough.py).
        *   `packaging_ci/` & `e2e/`: [tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py](../../../tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py), [tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py](../../../tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py), [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py), [tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py), [tests/step_defs/e2e/test_gui_production_parity_ux.py](../../../tests/step_defs/e2e/test_gui_production_parity_ux.py), [tests/step_defs/e2e/test_uc_settings_tools_e2e.py](../../../tests/step_defs/e2e/test_uc_settings_tools_e2e.py), [tests/step_defs/e2e/test_gui_session_determinism.py](../../../tests/step_defs/e2e/test_gui_session_determinism.py), [tests/step_defs/e2e/test_uc_import_process_export_e2e.py](../../../tests/step_defs/e2e/test_uc_import_process_export_e2e.py), [tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py](../../../tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py), [tests/step_defs/e2e/test_gui_e2e_harness_preflight.py](../../../tests/step_defs/e2e/test_gui_e2e_harness_preflight.py), [tests/e2e/test_system_flow.py](../../../tests/e2e/test_system_flow.py), [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py), [tests/e2e/gui/test_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_gui_full_matrix_e2e.py), [tests/e2e/gui/test_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_gui_playwright_browser_e2e.py), and [tests/e2e/gui/test_uc_gui_playwright_e2e.py](../../../tests/e2e/gui/test_uc_gui_playwright_e2e.py).

### Atomic User Story Breakdown & Story-to-Gherkin Mapping (Stage D Execution Order)

Every User Story below passes `uv run pytest`, `uv run ty check`, and `uv run ruff check . && uv run ruff format --check .` independently on completion:

*   **Wave 1 — Core Services, Ledger, Config v2 & Corpus (`33.1`, `33.2`, `33.3`, `34.2`, `34.5`):**
    *   **Story 1.1:** `platformdirs` dependency, `atomic_replace_with_retry` (`TD-023`/`TD-027`), `AppConfig` schema v2 (`theme_mode`, `~/.notebookbridge/` fallback, `are_configured_paths_writable()`, retaining temporary `setup_completed: bool = False` / `default_export_target` compatibility defaults until Story 3.1) -> verifies `tests/features/setup_presets/zero_blocker_jit_defaults.feature` (config/storage scenarios).
    *   **Story 1.2:** `SyncLedgerService` (`sync_ledger.json` schema v1 with `SyncMappingLedger`, `part_index`, and URL-encoded `"::"` keys, `ledger_audit.jsonl`, one-way `state.json` migration with `"default"` slug + synthetic `BundleManifest`) -> verifies ledger persistence & migration subset of `tests/features/processing_targets/multi_notebook_sync_ledger.feature`.
    *   **Story 1.3:** `SourceLibraryService` (`PyYAML` frontmatter preserving `ContextMetadata`, body-only `content_hash`, dot-directory exclusion, `.library/blobs/<sha256>` + `.meta.json` CAS, recursive filter/sort enriched from `SyncLedgerService`, `tombstone_and_vacuum(..., workspace_dir)`) -> verifies `tests/features/sources_discovery/source_library_metadata.feature`.
    *   **Story 1.4:** `SingleNotebookCompactionEngine` slot-aware `45`-bundle / `450k`-word packing + `NotebookSyncCoordinator` (`execute_export`, `reconcile_pending_deletes()`, Phase-1-before-Phase-2 selective remote removal, `50`-source quota swap, `.meta.json` sibling recovery, `delete_full_bundle` guard, safe local deletion) -> verifies `tests/features/processing_targets/multi_notebook_sync_ledger.feature` and `tests/features/processing_targets/selective_source_pruning.feature`.
    *   **Story 1.5:** `tests/fixtures/corpus/builders.py` deterministic binary corpus (`tmp_path_factory.getbasetemp() / "corpus"`) -> verifies `tests/features/packaging_ci/git_optimal_test_corpus.feature`.
*   **Wave 2 — Legacy Vault/CLI Cleanup, Diagnostics, Help Linker & Adapter Validation (`33.4`, `34.1`, `34.3`, `34.4`):**
    *   **Story 2.1:** Atomic deletion of `encrypted_vault.py`, `virality.py`, `--default-target`, decoupling `setup_presets.py` imports, and updating/deleting retired tests (`encrypted_vault.feature`, `presets_virality.feature`, `gui_cli_parity_and_quick_ingest.feature`, `gui_production_parity_ux.feature`, `gui_setup_presets_vault.feature`, `cli_use_case_parity.feature` + `test_*.py`).
    *   **Story 2.2:** `HelpLinker` (`file://` URI + GitHub HTTPS fallback + local HTML anchor viewer + doc anchor verification test), synchronous `PreflightValidator.run_health_check()` 6-probe check, `DiagnosticExporter` 2 MB cap + PII scrubbing, and `GitHubBugReporter` `1,800`-char URL cap -> verifies `tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature`.
    *   **Story 2.3:** CLI subcommands (`library`, `health`, `bug-report`) and `ensure_notebook_exists` / `validate_writable_destination_dir` validation across destination adapters -> verifies `tests/features/setup_presets/jit_destination_creation.feature` (headless/adapter scenarios).
*   **Wave 3 — Material 3 Theme, 5-Destination Shell Cutover, Ergonomic Views & Thread Safety (`35.1`–`35.3`, GUI Integration):**
    *   **Story 3.1 (Atomic Shell Cutover):** Create `src/notebookbridge/gui/theme.py`; switch `UseCaseDestination` to 5 destinations (`Update Notebook`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`); delete `src/notebookbridge/gui/workspaces/` + `AppConfig` temporary compatibility shims + `gui.workspaces.*` PyInstaller hiddenimports; implement brand header, `NavigationRail`/`NavigationBar` parity, cached view controllers, `scroll=ft.ScrollMode.AUTO`, `progress=0.0` reset, and atomically update all affected Cap 32 `.feature`/`test_*.py` shell/import tests -> verifies `tests/features/setup_presets/gui_theme_and_navigation.feature`, `tests/features/setup_presets/gui_streamlining_and_rebrand.feature`, and `tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature`.
    *   **Story 3.2:** `SourceLibraryView` + `ImportExportView` (`Update Notebook`, JIT `+ Create New...`, `Enter` submit, bounded Step 1 checklist, `Clear Staged` Undo `SnackBar`, plain-language errors, pure I/O background workers) -> verifies `tests/features/setup_presets/jit_destination_creation.feature` (GUI scenarios) & `tests/features/setup_presets/zero_blocker_jit_defaults.feature` (GUI launch).
    *   **Story 3.3:** Extract `preview_compaction`, `execute_compaction`, and `execute_merge` into `NotebookSyncCoordinator`; update `CompactNotebookView` & `MergeNotebooksView` (consolidated controls, `"Select at least 2 notebooks to merge"` / collision guards, safety checkbox non-dry-run reset, pure I/O background workers, `TD-028`, `TD-029`) -> verifies `tests/features/setup_presets/gui_ergonomics_and_copy.feature` & `tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature`.
    *   **Story 3.4:** `SettingsToolsView` (`select_section`, `Theme Mode`, `Browse...`, clickable `?` dialogs, `Reset Preferences` modal, async 6-probe Health Check, 2-step zero-`gh` Bug Report modal using `ft.Clipboard`, typed Flet properties `TD-030`) + remaining Playwright E2E synchronization (`test_gui_full_matrix_e2e.py`, `test_gui_playwright_browser_e2e.py`, `test_uc_gui_playwright_e2e.py`) -> verifies full `gui_e2e` suite.

### Verification Plan

*   **Unit & BDD Suites (100% Gherkin AST Parity):**
    *   `uv run pytest -q --tb=short` (full suite + `>= 80%` branch coverage via [pyproject.toml](../../../pyproject.toml))
    *   `uv run pytest -p randomly --count=5 <created_or_modified_tests>` (determinism verification across all new/updated tests)
*   **Rendered UI / Playwright E2E:**
    *   `uv run pytest -m gui_e2e -v --tb=short` (verifying 5-destination nav, light/dark themes, vertical scrolling `scrollHeight > clientHeight`, `Help` URI, `Switch Notebook` idle progress, and unique `flt-semantics` labels)
*   **Static Analysis, Linting & Packaging:**
    *   `uv run ty check`
    *   `uv run ruff check . && uv run ruff format --check .`
    *   `uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean && ./dist/notebookbridge --help`
*   **Documentation & Full Pre-Commit Gate:**
    *   `uv run python scripts/verify_docs_integrity.py`
    *   [scripts/validate_all.sh](../../../scripts/validate_all.sh) (`./scripts/validate_all.sh`, must pass before any commit or push)

--------------------------------------------------------------------------------

*Drafted with EGM*
