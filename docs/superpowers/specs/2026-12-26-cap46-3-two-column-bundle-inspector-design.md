# EGM Design Specification: Capability 46, Feature 46.3 — Two-Column Master-Detail Bundle Inspector

**Date:** 2026-12-26
**Status:** Stage C Draft (Docs-Only Review PR on `docs/add-sync-library-inspector-review`)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Related Baseline:** [2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md](2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md)
**Planned Gherkin Spec:** [cap46_two_column_bundle_inspector.feature](../../../tests/features/e2e/cap46_two_column_bundle_inspector.feature)

## Table of Contents

- [Capability & Feature Definition](#capability--feature-definition)
- [User Stories](#user-stories)
- [Reuse Boundary & Entry Points](#reuse-boundary--entry-points)
- [Architecture & Data Flow](#architecture--data-flow)
- [ASCII Wireframes](#ascii-wireframes)
- [Component Contract & State Model](#component-contract--state-model)
- [UX, Accessibility & Recovery Guardrails](#ux-accessibility--recovery-guardrails)
- [Gherkin Traceability Matrix](#gherkin-traceability-matrix)
- [Automated Verification & Snapshot Parity](#automated-verification--snapshot-parity)

## Capability & Feature Definition

- **Capability 46:** *Unified Add/Sync Preview & Local Library Re-Sync Experience*
- **Feature 46.3:** *Graphical, Non-Technical Two-Column Master-Detail Bundle Inspector*
- **Feature AC:** *A single, self-contained [Flet](https://flet.dev) `1.1.4` two-column master-detail Bundle Inspector component (`src/notebookbridge/gui/components/bundle_inspector.py`, `[Planned]`) is reused identically in both Screen 3 (Preview & Sync) of **Add New Sources** and **Browse Local Library** mode (Feature 46.2). Clicking a bundle card or itemized file updates the right-hand **Details** and **File Content** tabs without toggling selection checkboxes. The **Details** tab presents plain-English visual cards, pill chips, and a collapsed-by-default **Technical details** expander. The **File Content** tab renders rich formatted documents via `ft.Markdown` with a tucked-away **Show plain text** toggle and plain-English low-yield/empty banners. A dedicated **Expand** button opens a full-screen overlay for compact windows (`960x640`) with zero horizontal overflow, and **Collapse** or `Escape` restores the embedded split pane while preserving all selection, tab, and scroll state.*

## User Stories

- **US-46.3.1 (Decoupled Master-Detail Inspection):** As a desktop user reviewing bundles before syncing, I want to click a bundle card or itemized file to inspect its details and content without accidentally toggling its selection checkbox.
- **US-46.3.2 (Plain-English Details Tab):** As a non-technical user, I want the **Details** tab to display readable metadata cards (title, created date, added-to-library date, reading time / word count, topic/tag pill chips, source origin icon + label, synced-to status pills) while keeping SHA-256 hashes, slugs, MIME types, and internal file paths hidden inside a collapsed **Technical details** expander.
- **US-46.3.3 (Rich Rendered File Content):** As a user verifying document quality, I want the **File Content** tab to render headings, lists, links, and tables cleanly via `ft.Markdown` so I never need to read raw Markdown syntax, with an optional tucked-away **Show plain text** toggle when I want raw text.
- **US-46.3.4 (Compact-Window Full-Screen Expand):** As a user on a smaller window (`960x640`), I want an **Expand** button that opens the Bundle Inspector in a full-screen overlay with zero horizontal overflow, and **Collapse** / `Escape` to return with my active bundle, file, tab, checkbox state, and scroll context intact.
- **US-46.3.5 (Single Reusable Component):** As a user moving between **Add New Sources** (Screen 3 Preview & Sync) and **Browse Local Library** (Feature 46.2 re-sync), I want the exact same Bundle Inspector layout, interactions, and tabs in both places.
- **US-46.3.6 (Plain-English Warnings & Zero CLI Leakage):** As a desktop user encountering a low-yield scanned PDF or unreadable file, I want a clear plain-English warning banner with zero raw tracebacks and zero CLI command hints.

## Reuse Boundary & Entry Points

The `[Planned]` shared component lives at `src/notebookbridge/gui/components/bundle_inspector.py` (new package directory `src/notebookbridge/gui/components/` to be created in Stage D) and consumes existing theme and accessibility helpers from [theme.py](../../../src/notebookbridge/gui/theme.py):

- `SemanticPalette`, `get_semantic_palette(is_dark)`, and `resolve_is_dark(page, config)` for WCAG AA light and dark surface/status tokens.
- `with_semantics(label, control)` and explicit `semantics_label` properties for [Playwright](https://playwright.dev) E2E selectors and screen-reader parity.
- Existing spacing constants: `SPACING_XS`, `SPACING_S`, `SPACING_M`, `SPACING_L`, `SPACING_XL`.

**Two Identical Host Surfaces:**

1. **Add New Sources — Screen 3 (Preview & Sync)** in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py): embeds `BundleInspector` to preview newly built bundles before confirming destination sync targets.
2. **Browse Local Library Mode (Feature 46.2)** in [source_library.py](../../../src/notebookbridge/gui/views/source_library.py): embeds the exact same `BundleInspector` instance pattern to browse and select previously imported bundles for re-sync or inspection.

Neither host view duplicates card rendering, tab switching, Markdown rendering, or expand/collapse overlay logic.

## Architecture & Data Flow

The [Mermaid](https://mermaid.js.org) diagram below illustrates how both host views share `BundleInspector` (`[Planned]`) while keeping checkbox selection state strictly decoupled from active inspection state.

```mermaid
flowchart LR
    subgraph Hosts["Host Views"]
        AddWiz["Add New Sources Screen 3 (add_sync_wizard.py)"]
        LibView["Browse Local Library (source_library.py)"]
    end

    subgraph Inspector["BundleInspector [Planned] (bundle_inspector.py)"]
        direction TB
        State["BundleInspectorState (selected_ids, active_bundle_id, active_file_id, active_tab, show_plain_text, is_expanded)"]
        Master["Left Column: Master Pane"]
        Cards["Selectable Bundle Cards (checkbox != click-to-inspect)"]
        Files["Itemized File List (icon + filename + warning badge)"]
        Detail["Right Column: Detail Pane"]
        DetailsTab["Details Tab (visual cards, pills, collapsed Technical details)"]
        ContentTab["File Content Tab (ft.Markdown + plain-text toggle + warning banner)"]
        ExpandOverlay["Full-Screen Expand Overlay (Escape / Collapse restores state)"]
    end

    AddWiz -->|passes newly built BundleSummary list| State
    LibView -->|passes imported BundleSummary list| State
    State --> Master
    State --> Detail
    Master --> Cards
    Master --> Files
    Detail --> DetailsTab
    Detail --> ContentTab
    State -->|is_expanded=True| ExpandOverlay
    Cards -->|checkbox toggle updates selected_ids only| State
    Cards -->|card click updates active_bundle_id only| State
    Files -->|row click updates active_file_id only| State
```

## ASCII Wireframes

### 1280x720 Embedded Split Pane

```text
+--------------------------------------------------------------------------------+
| Bundle Inspector                                      [Expand]   [2 selected]  |
+------------------------------+-------------------------------------------------+
| BUNDLES (click to inspect)   |  [ Details ]  [ File Content ]                  |
|                              +-------------------------------------------------+
| +--------------------------+ |  +-------------------------------------------+  |
| | [x] Research Notes Q4  * | |  | Research Notes Q4                         |  |
| |     4 files | 3,420 wds  | |  | Created: Dec 12, 2026 | Added: Dec 26     |  |
| |     [Local] [NotebookLM] | |  | ~17 min read (3,420 words)                |  |
| +--------------------------+ |  +-------------------------------------------+  |
| +--------------------------+ |                                                 |
| | [ ] Scanned Archive      | |  Source Origin:  [PDF Icon] Uploaded PDFs       |
| |     2 files | 180 wds  ! | |  Topics / Tags:  [research] [q4] [summary]      |
| |     [Local] [AnythingLLM]| |  Synced To:      [Local Library] [NotebookLM]   |
| +--------------------------+ |                                                 |
|                              |  +-------------------------------------------+  |
| FILES IN "Research Notes Q4" |  | > Technical details (collapsed)           |  |
| > [MD]  overview.md          |  +-------------------------------------------+  |
|   [PDF] appendix_scan.pdf !  |                                                 |
|   [TXT] meeting_notes.txt    |  (Switching to [File Content] renders rich      |
|   [MD]  citations.md         |   ft.Markdown with tucked-away plain-text toggle)|
+------------------------------+-------------------------------------------------+
```

### 960x640 Expanded Full-Screen Overlay

```text
+------------------------------------------------------------------+
| Bundle Inspector — Full Screen          [Collapse]  [Esc: Close] |
+-----------------------+------------------------------------------+
| BUNDLES               |  [ Details ]  [ File Content ]           |
| [x] Research Notes *  +------------------------------------------+
|   4 files | 3,420 wds |  [!] Plain-English Warning Banner:       |
|   [Local][NotebookLM] |  This scanned PDF contains very little   |
|                       |  readable text. You can still sync it    |
| [ ] Scanned Archive   |  or replace it with a clearer copy.      |
|   2 files | 180 wds ! +------------------------------------------+
|                       |  # Appendix Scan                         |
| FILES                 |  Rendered rich document via ft.Markdown  |
|   [MD] overview.md    |  * Bullet points, links, and tables      |
| > [PDF] appendix.pdf! |    render cleanly without raw syntax.    |
|   [TXT] notes.txt     |                                          |
|                       |              [ ] Show plain text         |
+-----------------------+------------------------------------------+
```

**Responsive Rules:**

- At `1280x720`, the master column uses ~`36%` width (`min_width=320`) and the detail column uses `expand=True` with independent vertical scrolling (`ft.ScrollMode.AUTO`) on each pane.
- At `960x640`, both embedded and expanded modes enforce `wrap=True` on pill rows, `expand=True` on text containers, and `overflow=False` so no horizontal scrollbar or clipped pill occurs.
- Expanding moves the live `BundleInspector` body (or swaps into a full-screen `ft.AlertDialog` / page overlay container) backed by the exact same `BundleInspectorState` object so no widget state is lost.

## Component Contract & State Model

### Proposed Module: `src/notebookbridge/gui/components/bundle_inspector.py` (`[Planned]`)

| Dataclass / Class | Fields / Signature | Responsibility |
| :--- | :--- | :--- |
| `BundleFileEntry` | `file_id: str`, `filename: str`, `content_type: str`, `word_count: int`, `markdown_content: str`, `plain_text: str`, `warning_message: str \| None`, `is_low_yield: bool`, `is_unreadable: bool`, `sha256: str`, `mime_type: str`, `internal_path: str` | Immutable view model for a single itemized file inside a bundle. |
| `BundleSummary` | `bundle_id: str`, `title: str`, `created_date: str`, `added_date: str`, `word_count: int`, `tags: tuple[str, ...]`, `source_origin_label: str`, `source_origin_icon: str`, `synced_targets: tuple[str, ...]`, `slug: str`, `files: tuple[BundleFileEntry, ...]` | Immutable view model shared by both **Add New Sources** (newly built) and **Browse Local Library** (imported). |
| `BundleInspectorState` | `selected_bundle_ids: set[str]`, `active_bundle_id: str \| None`, `active_file_id: str \| None`, `active_tab: Literal["details", "content"]`, `show_plain_text: bool`, `is_expanded: bool`, `master_scroll_offset: float`, `detail_scroll_offset: float` | Holds decoupled selection vs. inspection state; preserved identically across Expand / Collapse transitions. |
| `BundleInspector` | `BundleInspector(bundles: Sequence[BundleSummary], *, page: ft.Page, palette: SemanticPalette, on_selection_change: Callable[[set[str]], None] \| None = None, mode_label: str = "preview")` | Self-contained [Flet](https://flet.dev) `1.1.4` component exposing `build() -> ft.Control`, `update_bundles(...)`, `expand()`, and `collapse()`. |

### Left Column (Master) Rules

1. **Selectable Bundle Cards:**
   - Checkbox (`ft.Checkbox`) mutates **only** `state.selected_bundle_ids` and notifies `on_selection_change`.
   - Clicking the card surface, title, summary metrics, or pill area mutates **only** `state.active_bundle_id` (and defaults `state.active_file_id` to the first file in that bundle) without toggling the checkbox.
   - Each card displays: bundle title, file count, word count, and target sync status pills (for example: `Local Library`, [Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com)).
2. **Itemized Clickable File List:**
   - Renders every `BundleFileEntry` for `state.active_bundle_id`.
   - Shows a content-type icon (Markdown, PDF, text, web/article, audio transcript), filename, and an optional warning indicator icon when `is_low_yield` or `is_unreadable` is `True`.
   - Clicking a file row updates `state.active_file_id` and refreshes the right-hand tabs without altering any checkbox state.

### Right Column (Detail) Rules

1. **Details Tab (Plain-English, Non-Technical):**
   - Renders visual cards and pill chips for: **Title**, **Created date**, **Added to library date**, **Reading time / word count** (computed at ~200 words/min, minimum `< 1 min read`), **Topics/Tags** pill chips, **Source origin** icon + plain-English label, and **Synced to** status pills.
   - Renders a **Technical details** `ft.ExpansionTile` with `expanded=False` by default, hiding `SHA-256` hashes, bundle slugs, MIME types, and internal filesystem paths from non-technical users until explicitly opened.
2. **File Content Tab (Rendered Rich Document):**
   - Renders `markdown_content` using `ft.Markdown` with selectable text, proper headings, bullet lists, clickable links, and formatted tables so users never need to understand Markdown syntax.
   - Places a tucked-away **Show plain text** switch (`ft.Switch`, `value=False` by default) in the footer/secondary bar to toggle raw `plain_text` inspection on demand.
   - When `is_low_yield` or `is_unreadable` is `True`, displays a plain-English warning banner styled with `palette.warning_bg` / `palette.warning` explaining the issue and next steps (no raw tracebacks, no CLI hints).

## UX, Accessibility & Recovery Guardrails

### Stable [Playwright](https://playwright.dev) E2E Selector Contract

All interactive controls wrap or expose deterministic `semantics_label` values via `with_semantics(...)`:

| Control | Stable `semantics_label` Pattern |
| :--- | :--- |
| Inspector root container | `Bundle Inspector` |
| Bundle card checkbox | `Select bundle {title}` |
| Bundle card click target | `Inspect bundle {title}` |
| Itemized file row | `Inspect file {filename}` |
| Low-yield / unreadable badge | `Warning for file {filename}` |
| Details tab button | `Bundle Inspector Details tab` |
| File Content tab button | `Bundle Inspector File Content tab` |
| Technical details expander | `Technical details` |
| Show plain text toggle | `Show plain text` |
| Expand button | `Expand Bundle Inspector` |
| Collapse button | `Collapse Bundle Inspector` |

### Plain-English & Recovery Rules

- **Zero CLI hints:** No inspector label, tooltip, empty state, or warning banner may reference terminal commands, flags, `uv`, `python`, or `notebookbridge` CLI subcommands.
- **No raw exceptions:** Unreadable or empty files render a friendly plain-English banner (for example, *"This file could not be read or appears empty. You can skip it or add a clearer copy."*) and never expose Python tracebacks or internal stack traces.
- **Keyboard parity:** Pressing `Escape` while expanded collapses the overlay cleanly and returns focus to the **Expand** button.
- **Theme & contrast parity:** All pill chips, warning banners, active-card borders, and muted metadata labels use `SemanticPalette` tokens from [theme.py](../../../src/notebookbridge/gui/theme.py) for WCAG AA contrast in both light and dark modes.
- **State safety:** Toggling checkboxes, switching tabs, or expanding/collapsing never reads from disk synchronously on the UI thread; host views supply immutable `BundleSummary` view models.

## Gherkin Traceability Matrix

| User Story | Planned Scenario in [cap46_two_column_bundle_inspector.feature](../../../tests/features/e2e/cap46_two_column_bundle_inspector.feature) |
| :--- | :--- |
| **US-46.3.1** | *Clicking a bundle card or itemized file updates Details and File Content tabs without toggling checkboxes* |
| **US-46.3.2** | *Details tab displays plain-English cards, reading time, tag chips, source icon, synced-to pills, and collapsed Technical details* |
| **US-46.3.3** | *File Content tab renders rich formatted document via ft.Markdown with tucked-away plain-text toggle* |
| **US-46.3.4** | *Expand button opens full-screen inspector for smaller windows and Collapse preserves selection state* |
| **US-46.3.5** | *Reuse identical Bundle Inspector component in both newly built bundle preview and Browse Local Library re-sync mode* |
| **US-46.3.6** | *Inspector displays low-yield or unreadable warnings in plain English with zero CLI hints and zero layout overflow* |

## Automated Verification & Snapshot Parity

During Stage D implementation (after this Stage C Docs-Only Review PR is approved and merged):

- Pair [cap46_two_column_bundle_inspector.feature](../../../tests/features/e2e/cap46_two_column_bundle_inspector.feature) 1:1 with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` step definitions (zero standalone `def test_*` functions).
- Run Vision Goldfish snapshot parity checks across:
  - `1280x720` light theme (`overflow=False`)
  - `1280x720` dark theme (`overflow=False`)
  - `960x640` light theme (`overflow=False`)
  - `960x640` dark theme (`overflow=False`)
- Verify test stability with `uv run pytest -p randomly --count=5` on the new test module and full `./scripts/validate_all.sh` before commit.
- Note that `src/notebookbridge/gui/` and [Playwright](https://playwright.dev) E2E suites run against `ubuntu-latest` and `windows-latest` blocking CI gates once Stage D lands.
