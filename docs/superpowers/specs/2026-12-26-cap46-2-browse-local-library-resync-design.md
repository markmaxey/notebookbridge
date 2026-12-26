# EGM Design Specification: Capability 46 / Feature 46.2 — Browse Local Library Re-Sync Mode & Metadata Filter Chips

**Date:** 2026-12-26
**Status:** Stage C Draft (Docs-Only Review PR on `docs/add-sync-library-inspector-review`)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Prior Capability Baseline:** [2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md](2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & User Stories](#features--user-stories)
- [Reuse Boundary & Existing Foundations](#reuse-boundary--existing-foundations)
- [Architecture & Data Flow](#architecture--data-flow)
- [Module Boundaries & Implementation Contracts](#module-boundaries--implementation-contracts)
- [Mode-Switch State Hygiene & Compatibility Decisions](#mode-switch-state-hygiene--compatibility-decisions)
- [Test Fidelity Policy & Fixture Strategy](#test-fidelity-policy--fixture-strategy)
- [Gherkin Traceability Matrix](#gherkin-traceability-matrix)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 46:** *Add & Sync Library Inspector & Re-Sync Workflow*
- **Feature 46.2:** *Browse Local Library Re-Sync Mode & Metadata Filter Chips*
- **Feature AC:** *At the top of **Add & Sync Sources** in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py), users can toggle between **Add New Sources** (the default Screen 1–3 import workflow) and **Browse Local Library** (a direct re-sync mode built with [Flet](https://flet.dev) `1.1.4` controls). In **Browse Local Library** mode, previously imported Source Library bundles are filtered via interactive metadata filter chips (original date range, processed date range, source origin/location, and content type) using AND across facets and OR within multi-select facets, inspected and checked inside the shared two-column Bundle Inspector (Feature 46.3), and synced directly to destinations such as [Google NotebookLM](https://notebooklm.google.com) or [AnythingLLM](https://anythingllm.com) without re-importing or duplicating local Markdown files. Expired NotebookLM authentication triggers an inline graphical **Sign in to NotebookLM** recovery card with auto-resume/retry and zero CLI command hints.*

## Features & User Stories

| Rank | Feature | Feature AC | Gherkin Feature File(s) | Status |
| :---: | :--- | :--- | :--- | :--- |
| 2 | **46.2** Browse Local Library Re-Sync Mode & Metadata Filter Chips | Two-mode switcher in **Add & Sync Sources** (**Add New Sources** vs **Browse Local Library**), multi-facet metadata filter chips with live result count and **Clear filters**, plain-English empty states, read-only local storage confirmation (no `Source Library Only` checkbox), shared Bundle Inspector reuse (Feature 46.3), direct **Sync Selected Bundles** routing, and graphical NotebookLM auth recovery. | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | Planned |

### User Stories

- **US-46.2.1 (Mode Switching Without Losing Work):** As a knowledge worker staging new files in **Add New Sources**, I want to switch to **Browse Local Library** and back without losing my staged import items or corrupting either mode's selections.
- **US-46.2.2 (Date Range Filtering):** As a researcher curating a topic notebook, I want to filter previously imported bundles by **Original date range** (document creation/authoring date) and **Processed date range** (date added/normalized to the local Source Library) so I can quickly locate bundles from a specific time window.
- **US-46.2.3 (Origin & Content Type Facets):** As a user managing a mixed corpus, I want multi-select filter chips for **Source origin / location** (Local Folder, Web, Email, Cloud Drive, Media, plus folder/path filter) and **Content type** (PDF, Markdown, Office docs, Web/HTML, Audio/Transcripts, Mixed Bundle) with AND logic across facets and OR logic within a facet.
- **US-46.2.4 (Clear Filters & Plain-English Empty States):** As a desktop user browsing the library, I want a live result count badge, a one-click **Clear filters** action, and distinct plain-English empty states for an empty Source Library (CTA: **Add New Sources**) versus zero matches for active filters (CTA: **Clear filters**).
- **US-46.2.5 (Direct Re-Sync & Graphical Auth Recovery):** As a user syncing existing local bundles to a new or additional destination, I want to check bundles in the shared Bundle Inspector and click **Sync Selected Bundles** without re-importing local Markdown files, and if Google NotebookLM sign-in has expired I want an inline **Sign in to NotebookLM** recovery card with auto-resume/retry rather than CLI instructions.

## Reuse Boundary & Existing Foundations

Feature 46.2 reuses existing repository contracts rather than duplicating indexing, filtering, or sync logic:

- **Source Library Indexing & Filtering:** Extends `SourceFilterCriteria` and `SourceLibraryService.filter_and_sort` in [source_library.py](../../../src/notebookbridge/services/source_library.py). Today `SourceFilterCriteria` supports single-string `location_prefix`, single-string `content_type`, `original_start`/`original_end`, `processed_start`/`processed_end`, `query`, and `linked_notebook`, backed by the cached metadata in `scan_cache.json`. Feature 46.2 adds optional multi-select origin and content-type tuple fields while preserving existing single-string parameters for backward compatibility.
- **Wizard Entry Point:** Builds at the top of `AddSyncWizardView` in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py), leaving the default **Add New Sources** Screen 1–3 workflow intact and hiding the misleading `Source Library Only (Local Markdown)` checkbox in **Browse Local Library** mode.
- **Shared Bundle Inspector (Feature 46.3):** Embeds the planned two-column **Bundle Inspector** component to display filtered bundles, preview normalized Markdown and metadata, and manage batch re-sync checkboxes. Feature 46.2 owns the mode switcher, filter chips, empty states, destination picker note, and **Sync Selected Bundles** trigger; Feature 46.3 owns the inspector layout and preview behavior.
- **Target Sync Coordinator & Auth Recovery:** Reuses the existing target sync coordinator for exporting checked bundles by local `source_id` / bundle path (skipping extraction and Markdown write steps) and reuses the graphical auth recovery flow so no CLI command text is ever shown.

## Architecture & Data Flow

The [Mermaid](https://mermaid.js.org) flowchart below illustrates how **Add & Sync Sources** switches between **Add New Sources** and **Browse Local Library**, applies multi-facet filter criteria, embeds the shared Bundle Inspector, and routes checked bundles through direct sync with graphical auth recovery.

```mermaid
flowchart LR
    subgraph Wizard["Add & Sync Sources (add_sync_wizard.py)"]
        Switcher["Mode Switcher: Add New Sources | Browse Local Library"]
        NewMode["Add New Sources (Screen 1-3 Import)"]
        BrowseMode["Browse Local Library (Re-Sync Mode)"]
        Chips["Metadata Filter Chips + Clear Filters + Count Badge"]
        EmptyLib["Empty Library State (CTA: Add New Sources)"]
        EmptyMatch["Zero Matches State (CTA: Clear filters)"]
        Inspector["Shared Bundle Inspector (Feature 46.3)"]
        DestNote["Read-Only Note + Destination Picker"]
        SyncBtn["Sync Selected Bundles"]
        AuthCard["Inline Sign in to NotebookLM Card (Auto-Resume)"]
    end

    subgraph Services["Service Layer Contracts"]
        LibSvc["SourceLibraryService.filter_and_sort"]
        Coordinator["Target Sync Coordinator (Re-Sync Path)"]
    end

    subgraph Disk["Local Storage"]
        Cache["scan_cache.json & Normalized Markdown"]
    end

    Switcher -->|default| NewMode
    Switcher -->|re-sync| BrowseMode
    BrowseMode --> Chips
    Chips -->|SourceFilterCriteria| LibSvc
    Cache -->|indexed entries| LibSvc
    LibSvc -->|0 total bundles| EmptyLib
    LibSvc -->|0 filtered matches| EmptyMatch
    LibSvc -->|matching bundles| Inspector
    EmptyLib -->|switch mode| NewMode
    EmptyMatch -->|reset facets| Chips
    Inspector -->|checked bundle IDs| DestNote
    DestNote --> SyncBtn
    SyncBtn -->|skip re-import| Coordinator
    Coordinator -->|auth expired| AuthCard
    AuthCard -->|sign in & retry| Coordinator
```

## Module Boundaries & Implementation Contracts

### 1. Mode Switcher & Layout (`add_sync_wizard.py`)

Target module: [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py).

- Render a segmented two-mode switcher at the top of `AddSyncWizardView`:
  - **Add New Sources** (default active mode on mount; renders existing Screen 1–3 import workflow).
  - **Browse Local Library** (renders the filter chip bar, result count badge, read-only local storage note, shared Bundle Inspector, destination selector, and **Sync Selected Bundles** action).
- Separate state containers strictly:
  - `add_sources_state`: staged import candidates, Screen 1–3 step index, import destination flags (including `Source Library Only (Local Markdown)`).
  - `library_resync_state`: active filter facets, selected bundle IDs for re-sync, destination targets for re-sync, and inline auth recovery status.
- Switching modes never mutates or clears the other mode's staged items (`add_sources_state` stays intact when inspecting local bundles).

### 2. Multi-Facet Filter Criteria (`source_library.py`)

Target module: [src/notebookbridge/services/source_library.py](../../../src/notebookbridge/services/source_library.py).

- Extend `SourceFilterCriteria` with optional multi-select fields (preserving backward compatibility with existing callers):
  - `origins: tuple[str, ...] = ()` — canonical origin categories: `local_folder`, `web`, `email`, `cloud_drive`, `media`.
  - `content_types: tuple[str, ...] = ()` — canonical content-type buckets: `pdf`, `markdown`, `office`, `web_html`, `audio_transcript`, `mixed_bundle`.
  - Existing `original_start` / `original_end` (document creation/authoring date), `processed_start` / `processed_end` (date added/normalized to the local Source Library), `location_prefix` (folder/path filter), and `query` remain supported.
- **Boolean Semantics:**
  - Across distinct facets: logical **AND** (a bundle must satisfy every active facet).
  - Within a multi-select facet (`origins` or `content_types`): logical **OR** (a bundle matches if it belongs to any selected chip in that facet).
- **Date Range Validation:** Reuses `_validate_date_ranges` so inverted ranges fail cleanly with plain-English inline validation copy rather than crashing or returning silently wrong results.

### 3. Filter Chip Bar, Count Badge & Empty States

- **Original date range** control (start/end date pickers or quick range chips: e.g., Last 7 days, Last 30 days, Custom range).
- **Processed date range** control (date normalized/imported into the local Source Library).
- **Source origin / location** multi-select chips (`Local Folder`, `Web`, `Email`, `Cloud Drive`, `Media`) plus an optional folder/path filter input mapped to `location_prefix`.
- **Content type** multi-select chips (`PDF`, `Markdown`, `Office docs`, `Web/HTML`, `Audio/Transcripts`, `Mixed Bundle`).
- **Live result count badge:** Updates immediately as chips change (for example, `Showing 4 of 12 bundles`).
- **One-click Clear filters:** Resets all active date ranges, origin chips, folder/path filter, and content-type chips back to defaults while preserving any valid checked bundles or updating the badge cleanly.
- **Plain-English Empty States:**
  - **Empty Source Library (0 total bundles):** Shows plain-English copy explaining no local bundles have been imported yet, with a primary CTA button **Add New Sources** that switches directly to **Add New Sources** mode.
  - **Zero Matches for Active Filters (>0 total bundles, 0 matching):** Shows plain-English copy explaining no bundles match the current filters, with a primary CTA button **Clear filters** that resets all active facets.

### 4. Direct Re-Sync Destination Flow & Graphical Auth Recovery

- **Read-Only Local Storage Note (Q3 Compatibility):** Displays a concise read-only notice stating that normalized Markdown is already saved in the local Source Library. The `Source Library Only (Local Markdown)` checkbox is omitted in **Browse Local Library** mode so users cannot select a misleading no-op destination.
- **Direct Coordinator Routing:** Clicking **Sync Selected Bundles** sends the selected bundle IDs and chosen external destinations (such as Google NotebookLM or AnythingLLM) to the target sync coordinator with `skip_import=True` (no re-extraction, no duplicate local Markdown writes, no redundant `scan_cache.json` regeneration).
- **Inline Graphical Auth Recovery:** If Google NotebookLM authentication is missing or expired when syncing selected bundles, render an inline **Sign in to NotebookLM** recovery card inside the re-sync view with a graphical **Sign in to NotebookLM** button and **Resume Sync** / auto-resume behavior upon successful login. Do **not** render CLI command hints such as `Run 'notebookbridge auth'`.

## Mode-Switch State Hygiene & Compatibility Decisions

| Decision Ref | Design Contract |
| :--- | :--- |
| **Q3** (No redundant local-only checkbox) | **Browse Local Library** replaces `Source Library Only (Local Markdown)` with a read-only note confirming normalized Markdown already resides in the local Source Library. |
| **Q4** (Two-mode switcher) | **Add New Sources** remains the default active mode; **Browse Local Library** sits alongside it as a peer mode inside **Add & Sync Sources** without opening a separate disconnected page. |
| **Q7 / Q10 / 12/19** (Graphical auth & plain English) | Auth expiry surfaces an inline **Sign in to NotebookLM** recovery card with auto-resume/retry and zero CLI command text. Empty states use plain-English copy and actionable CTAs. |
| **12/15** (Reuse Bundle Inspector) | Checked bundle selection and inspection delegate to the shared two-column Bundle Inspector (Feature 46.3) with zero duplicated preview code. |
| **12/16** (Metadata filter chips) | All four facets (original date range, processed date range, source origin/location, content type) support AND-across / OR-within combination, live count badge, and **Clear filters**. |
| **Mode-switch hygiene** | Switching modes preserves `add_sources_state` staged import items verbatim and scopes filter state exclusively to `library_resync_state`. |

## Test Fidelity Policy & Fixture Strategy

| Policy ID | Status | Application in Feature 46.2 |
| :---: | :---: | :--- |
| **#1** | **Adopted** | Real UI entry points via stable semantic selectors: [Playwright](https://playwright.dev) E2E tests click the mode switcher, filter chips, **Clear filters**, Bundle Inspector checkboxes, **Sync Selected Bundles**, and the **Sign in to NotebookLM** recovery button. |
| **#2** | **Adopted** | Deterministic local library fixture corpus containing bundles with varied `original_timestamp`, `processed_timestamp`, origins (`local_folder`, `web`, `email`, `cloud_drive`, `media`), folder prefixes, and content types (`pdf`, `markdown`, `office`, `web_html`, `audio_transcript`, `mixed_bundle`). |
| **#3** | **Adopted** | Exhaustive AND/OR facet combination and date-boundary checks run in fast service-level BDD tests; GUI/E2E tests focus on core user journeys including empty states and auth recovery. |
| **#8** | **Adopted** | Red-before-green: Stage D writes failing `.feature` step definitions first and confirms red before editing `src/`. |
| **#5** | **Skipped** | Live network NotebookLM canary / HAR replay (auth expiry is simulated deterministically via injected coordinator/auth state). |
| **#6** | **Skipped** | Screenshot pixel diffs (existing visual snapshot suite remains separate). |

## Gherkin Traceability Matrix

| Feature | Gherkin File | Scenario Title |
| :--- | :--- | :--- |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Switch between Add New Sources and Browse Local Library modes without losing staged import items` |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Filter previously imported bundles by original date range and processed date range chips` |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Filter previously imported bundles by source origin location and content type chips` |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Clear active filter chips and handle empty library vs zero-match empty states` |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Select previously imported bundles and re-sync directly to a new destination without re-importing` |
| **46.2** | [cap46_browse_local_library_resync.feature](../../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | `Recover graphically when NotebookLM authentication expires during re-sync with zero CLI hints` |

## Automated Verification & Testing Mandate

- **No `src/` modifications in this Stage C PR:** Only this design specification and the planned `.feature` file are authored here.
- **100% Gherkin BDD:** Stage D step definitions must pair 1:1 with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` decorators (zero standalone `def test_*` functions).
- **Determinism & Tooling:** Run all checks with [uv](https://docs.astral.sh/uv/) (`uv run pytest -p randomly --count=5 <touched_tests>` using [pytest](https://docs.pytest.org)), type-check with [ty](https://docs.astral.sh/ty/) (`uv run ty check`), and lint/format with [Ruff](https://docs.astral.sh/ruff/) (`uv run ruff check . && uv run ruff format --check .`).
- **Docs Gate:** Validate links, anchors, and Mermaid blocks with [verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py).
