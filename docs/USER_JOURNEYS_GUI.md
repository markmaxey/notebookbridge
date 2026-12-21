# NotebookBridge GUI Canonical User Journey Catalog

This document is the single source of truth for **exhaustive, traceable desktop GUI user journeys** across all five **Primary Workflows** defined in [GLOSSARY.md](../GLOSSARY.md) plus shared navigation and shell behavior (`NAV`). Every journey ID maps 1:1 to a `@journey:<ID>` [pytest-bdd](https://pytest-bdd.readthedocs.io) scenario and [Playwright](https://playwright.dev) assertion, and many-to-one onto distinct visual snapshot states verified by [capture_gui_snapshots.py](../scripts/capture_gui_snapshots.py).

For high-level walkthroughs, see [USE_CASES_GUI.md](USE_CASES_GUI.md) and [USE_CASES_CLI.md](USE_CASES_CLI.md). For historical capability-to-workflow mapping (with retired `UC-*` / `ST-*` aliases), see [USE_CASE_TRACEABILITY.md](USE_CASE_TRACEABILITY.md).

## Table of Contents

- [1. Journey ID Schema, Tiering & Test Policy](#1-journey-id-schema-tiering--test-policy)
- [2. Per-View Control & Handler Inventory](#2-per-view-control--handler-inventory)
- [3. Five-Dimension Edge & Exception Checklist](#3-five-dimension-edge--exception-checklist)
- [4. Canonical Journey Catalog](#4-canonical-journey-catalog)
  - [4.1 Add & Sync Sources (`ADD`)](#41-add--sync-sources-add)
  - [4.2 Source Library (`LIB`)](#42-source-library-lib)
  - [4.3 Compact a Notebook (`CMP`)](#43-compact-a-notebook-cmp)
  - [4.4 Merge Notebooks (`MRG`)](#44-merge-notebooks-mrg)
  - [4.5 Settings & Tools (`SET`)](#45-settings--tools-set)
  - [4.6 Navigation, Shell & Theme (`NAV`)](#46-navigation-shell--theme-nav)
- [5. Shared Fault-Injection Fixtures & CLI Parity Corpus](#5-shared-fault-injection-fixtures--cli-parity-corpus)
- [6. Mandatory Bug-to-Journey Regression Rule](#6-mandatory-bug-to-journey-regression-rule)
- [7. Visual Snapshot Mapping (Many-to-One)](#7-visual-snapshot-mapping-many-to-one)

---

## 1. Journey ID Schema, Tiering & Test Policy

Every journey carries a stable, machine-verifiable ID matching `^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$`:

- **`WORKFLOW`:** `ADD` (*Add & Sync Sources*), `LIB` (*Source Library*), `CMP` (*Compact a Notebook*), `MRG` (*Merge Notebooks*), `SET` (*Settings & Tools*), `NAV` (*Shell Navigation, Theme, Layout & Dialogs*).
- **`CLASS`:**
  - `H` — **Happy Path:** Core end-to-end user goal culminating in verified persisted state.
  - `E` — **Edge / Boundary:** Empty states, extreme sizes, Unicode/long paths, rapid navigation, state resets.
  - `X` — **Exception / Fault:** Hostile inputs, missing runtimes, expired auth, HTTP 429/500, read-only targets, cancellation.
  - `R` — **Regression:** Locked failing-before/passing-after test for a real bug issue (`@issue:<N>`).

```mermaid
flowchart LR
    Catalog["docs/USER_JOURNEYS_GUI.md<br/>(ADD, LIB, CMP, MRG, SET, NAV)"] --> Gate["scripts/verify_journey_coverage.py<br/>(Step 1.5 + cp1252)"]
    Catalog --> T1["Tier 1: Full Click-Through<br/>+ Persisted State (Offline)"]
    Catalog --> T2["Tier 2: Adapter Matrix,<br/>Faults & Hypothesis Fuzzing"]
    T1 --> Snap["capture_gui_snapshots.py --strict<br/>(Many-to-One Visual States)"]
    T2 --> Fuzz["gui_state_machine_invariants.feature<br/>(All R triggers folded in)"]
    T1 -.->|Opt-in only| Live["Live External Canaries<br/>(Auth / Google NotebookLM)"]
```

| Policy Dimension | Standard |
| :--- | :--- |
| **Tier 1 (`T1`)** | Full Playwright click-through across core Primary Workflows + persisted `config.json`, `sync_ledger.json`, or compacted Markdown assertions. |
| **Tier 2 (`T2`)** | Parameterized adapter matrix, fault-injection contracts, and stateful Hypothesis invariant fuzzing for secondary adapters and rare toggles. |
| **Fakes vs. Live** | All automated GUI runs use deterministic local HTTP fixtures and fault-injectable contract mocks. Live external auth/service checks ([Google NotebookLM](https://notebooklm.google.com), cloud drives) are strictly opt-in canaries. |
| **Local vs. CI** | Local verification runs targeted `@journey:*` + `@issue:*` tests. CI runs the full offline `T1` + `T2` suite, `verify_journey_coverage.py`, and path-filtered strict snapshots. |
| **Encoding & Paths** | `PYTHONIOENCODING=cp1252` is enforced on `verify_journey_coverage.py` and CLI smoke journeys. Fixtures include spaces, Unicode, and long Windows-style paths. |

---

## 2. Per-View Control & Handler Inventory

Baseline AST inventory of [src/notebookbridge/gui/views/](../src/notebookbridge/gui/views/) recorded before Capability 40/41 implementation (used to ensure no handler or action group is orphaned):

| View Module | Class(es) | Lines | Event Handlers (`on_*` / `_on_*`) | Primary Workflow Prefix |
| :--- | :--- | :---: | :---: | :---: |
| [add_sync_wizard.py](../src/notebookbridge/gui/views/add_sync_wizard.py) | `AddSyncWizardView` | 4,375 | 52 | `ADD` |
| [source_library.py](../src/notebookbridge/gui/views/source_library.py) | `SourceLibraryView` | 1,284 | 18 | `LIB` |
| [compact_notebook.py](../src/notebookbridge/gui/views/compact_notebook.py) | `CompactNotebookView` | 1,568 | 17 | `CMP` |
| [merge_notebooks.py](../src/notebookbridge/gui/views/merge_notebooks.py) | `MergeNotebooksView` | 1,368 | 14 | `MRG` |
| [settings_tools.py](../src/notebookbridge/gui/views/settings_tools.py) | `SettingsToolsView`, `IncompleteWarningResult` | 1,873 | 12 | `SET` |
| [import_export.py](../src/notebookbridge/gui/views/import_export.py) | `ImportExportView` (delegation shim) | 69 | 4 | `ADD` |
| **Total** | **6 view modules** | **10,537** | **117** | `ADD`, `LIB`, `CMP`, `MRG`, `SET`, `NAV` |

---

## 3. Five-Dimension Edge & Exception Checklist

Every Primary Workflow (`ADD`, `LIB`, `CMP`, `MRG`, `SET`) plus `NAV` MUST cover all five dimensions:

1. **Boundary / Empty:** Zero items, empty search/filter results, 1,000+ item lists, single-item inputs, 200+ char paths/filenames, `0`-byte files, and extreme word limits.
2. **State / Navigation:** Switching tabs or wizard steps mid-operation, changing target notebooks after enabling destructive checkboxes, upstream-change bundle invalidation, Back/Next stickiness, and modal `Escape` dismissal.
3. **Input / Data Faults:** Corrupted or legacy binary formats (`.doc` disguised as `.docx`, truncated ZIP/PDF), non-UTF8 text, invalid URLs, duplicate/case-colliding names, malformed `config.json` / `sync_ledger.json`, and out-of-range numeric fields.
4. **External / System Faults:** HTTP 429/500 responses, expired auth sessions, missing Edge/Chromium browser runtimes, read-only destination directories, OneDrive cloud-only placeholders, and disk/permission errors.
5. **Recovery / Observability:** Single contextual error banner (never duplicated), actionable plain-English recovery guidance, inline cancellation with clean subprocess/worker shutdown, `ProgressBar` reset to hidden `0.0` at idle, PII-scrubbed diagnostics, and journey-aware `Create GitHub Issue` context.

---

## 4. Canonical Journey Catalog

### 4.1 Add & Sync Sources (`ADD`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `ADD-H1` | Local folder scan, full preview, bundle build & disk sync | Happy | T1 | `consolidate --to-disk` (`sync_ledger.json`, Markdown bundles) | `fixtures/valid_mix/` | `add_step1_populated`, `add_step2_bundles`, `add_step3_ready` |
| `ADD-H2` | Multi-target sync (Source Library + [Obsidian](https://obsidian.md) + Local RAG) | Happy | T1 | `consolidate --to-disk --to-obsidian` | `fixtures/valid_mix/` | `add_step3_ready` |
| `ADD-H3` | Web URL crawl (Depth-0), Bookmarks checklist & Discover Similar | Happy | T2 | `consolidate --bookmarks`, `recommend` | `http_mock:ok_html` | `add_step1_populated` |
| `ADD-H4` | Connected Apps pull, YouTube/Podcast & IMAP import matrix | Happy | T2 | `pull --target notebooklm` | `contract_mock:adapters` | `add_step1_populated` |
| `ADD-E1` | Empty directory scan & Next disabled/empty guidance | 1 | T1 | `consolidate` exit/empty summary | `fixtures/empty_dir/` | `add_step1_empty` |
| `ADD-E2` | 1,000+ candidates, spaces/Unicode & long Windows-style paths | 1 | T2 | `consolidate` identical bundle hashes | `fixtures/unicode_long_path/` | `add_step1_populated` |
| `ADD-E3` | Upstream change invalidates Step 2 bundles & resets ProgressBar | 2 | T1 | Stateless pre-sync reset | `fixtures/valid_mix/` | `add_step2_bundles` |
| `ADD-X1` | Non-UTF8 text, 0-byte DOCX & malformed URL validation | 3 | T1 | Non-zero exit / skipped list | `fault:non_utf8`, `fault:zero_docx` | `add_error_banner` |
| `ADD-X2` | HTTP 429/500 crawl failure & mid-crawl Cancel cleanup | 4 | T2 | Clean abort, no partial ledger | `fault:http_429`, `fault:http_500` | `add_error_banner` |
| `ADD-X3` | Read-only destination dir & partial multi-target failure | 4–5 | T1 | Never reports green success | `fault:readonly_dest` | `add_error_banner` |
| `ADD-R1` | Legacy OLE2 `.doc` routing & OneDrive placeholder hydration (`#16`) | 3–5 | T1 | Actionable skip card + off-thread retry | `fault:ole2_doc`, `fault:onedrive_stub` | `add_error_banner` |
| `ADD-R2` | Full extracted `Source Preview` (>280 chars) & low-yield PDF raw toggle (`#18`) | 3–5 | T1 | Full `"content"` vs `[:280]` preview | `fault:scanned_low_yield_pdf` | `add_source_preview_modal` |

### 4.2 Source Library (`LIB`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `LIB-H1` | Search, filter by type/date/notebook & stage into Add & Sync Sources | Happy | T1 | `library list --query --type --notebook` | `fixtures/library_seed/` | `lib_populated` |
| `LIB-H2` | Safe local delete with CAS blob vacuuming & optional remote remove | Happy | T1 | `library delete --source-id` (`sync_ledger.json`) | `fixtures/library_seed/` | `lib_populated` |
| `LIB-E1` | Empty library state with `"Go to Add & Sync Sources"` CTA | 1 | T1 | `library list --json` (`[]`) | `fixtures/empty_dir/` | `lib_empty` |
| `LIB-E2` | Filter reset, pagination & focus-preserving search input | 2 | T1 | N/A (UI state) | `fixtures/library_seed/` | `lib_populated` |
| `LIB-X1` | Invalid ISO date filter inline validation & corrupt ledger warning | 3 | T1 | `library list` non-zero/warning | `fault:corrupt_ledger` | `lib_error_banner` |
| `LIB-X2` | Reconcile interrupted pending deletion & read-only blob dir | 4–5 | T2 | `library reconcile` | `fault:readonly_dest` | `lib_error_banner` |

### 4.3 Compact a Notebook (`CMP`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `CMP-H1` | Dry-Run Preview & create new compacted notebook | Happy | T1 | `consolidate --compact --new-notebook` | `fixtures/compact_seed/` | `cmp_preview` |
| `CMP-H2` | Confirmed in-place replace with timestamped local backup | Happy | T1 | `consolidate --compact --replace-in-place --confirm` | `fixtures/compact_seed/` | `cmp_preview` |
| `CMP-E1` | Target notebook switch resets destructive checkboxes & clears preview | 2 | T1 | N/A (safety reset) | `fixtures/compact_seed/` | `cmp_idle` |
| `CMP-E2` | Unextractable items warning & case-insensitive target name guard | 1–3 | T1 | Matches CLI warning list | `fixtures/compact_unextractable/` | `cmp_preview` |
| `CMP-X1` | Remote HTTP 500 during compaction & cancel rollback before mutation | 4–5 | T2 | Original notebook untouched | `fault:http_500` | `cmp_error_banner` |

### 4.4 Merge Notebooks (`MRG`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `MRG-H1` | Select 2+ notebooks, dedup, Preview & Confirm, export merged output | Happy | T1 | `merge --source A --source B --dest` | `fixtures/merge_seed/` | `mrg_preview` |
| `MRG-E1` | Case-insensitive destination collision guard & overwrite confirmation | 2–3 | T1 | `merge --allow-overwrite` parity | `fixtures/merge_seed/` | `mrg_collision` |
| `MRG-E2` | Fewer than 2 selected notebooks blocks merge with plain-English guidance | 1 | T1 | `merge` exits non-zero | `fixtures/merge_seed/` | `mrg_idle` |
| `MRG-X1` | Duplicate run guard, disabled Cancel during remote mutation & error banner | 4–5 | T2 | Backup intact, banner shown | `fault:http_500` | `mrg_error_banner` |

### 4.5 Settings & Tools (`SET`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `SET-H1` | Configure profile/directories, theme, whisper model & persist `config.json` | Happy | T1 | `setup --show` (`config.json`) | `fixtures/config_default/` | `set_preferences` |
| `SET-H2` | Non-destructive reset clears `config.json` while preserving `state.json` & library | Happy | T1 | `setup --reset` | `fixtures/config_default/` | `set_preferences` |
| `SET-H3` | System Health Check, Activity Log cap (500), WebDashboard & Diagnostics export | Happy | T2 | `health --json`, `diagnostics.zip` | `contract_mock:health` | `set_diagnostics` |
| `SET-E1` | Malformed `config.json` / bad `schema_version` cold-start recovery | 1–3 | T1 | Safe fallback to `AppConfig()` | `fault:malformed_config` | `set_preferences` |
| `SET-X1` | Expired auth session triggers single re-auth banner & recovery | 4–5 | T1 | Auth state cleared cleanly | `fault:expired_auth` | `set_connections_reauth` |
| `SET-X2` | Journey-aware `Create GitHub Issue` includes workflow, step, last action & redacted runtime | 5 | T1 | `bug-report` PII-free parity | `fault:generic_crash` | `set_bug_report_modal` |
| `SET-R1` | Windows `UserChoice` / Edge browser detection & non-automated sign-in (`#19`) | 3–5 | T1 | Strips Linux sandbox flags, clean cancel | `fault:missing_browser` | `set_connections` |

### 4.6 Navigation, Shell & Theme (`NAV`)

| Journey ID | Title | Dim | Tier | CLI Parity / Persisted Output | Fixture / Fault Ref | Snapshot State |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `NAV-H1` | All 5 sidebar destinations, sticky header/footer & Help modal | Happy | T1 | N/A (shell) | Default boot | `nav_all_views` |
| `NAV-E1` | Resize `1280x720` ↔ `960x640` ↔ `<600px` swaps rail/bar without state loss | 1–2 | T1 | N/A (responsive) | Default boot | `nav_compact_960x640` |
| `NAV-E2` | Light ↔ Dark toggle re-syncs banners, contrast & visible scrollbars | 2 | T1 | `config.json` `theme_mode` | Default boot | `nav_dark_mode` |
| `NAV-X1` | Modal `Escape` dismissal, ordered modal stack & idle `ProgressBar` invariant | 2–5 | T1 | N/A (invariants) | Default boot | `nav_all_views` |

---

## 5. Shared Fault-Injection Fixtures & CLI Parity Corpus

All automated tests across CLI, unit, and GUI E2E share a single deterministic fixture library (introduced in **Feature 41.2**):

- **Bad Inputs:** corrupted PDF, 0-byte DOCX, legacy OLE2 `.doc`, non-UTF8 text, scanned low-yield PDF, malformed `config.json`, corrupt `sync_ledger.json`.
- **Environment & Network Faults:** OneDrive cloud-only placeholder stub, expired auth session, missing Edge/Chromium runtime, read-only destination directory, HTTP 429 & HTTP 500 local test server responses.
- **Path & Encoding Stress:** spaces, Unicode characters, and long Windows-style paths.
- **Parity Assertions:** For every journey with CLI overlap (`ADD-H1`, `ADD-H2`, `ADD-E2`, `LIB-H1`, `LIB-H2`, `CMP-H1`, `CMP-H2`, `MRG-H1`, `MRG-E1`, `SET-H1`, `SET-H2`), tests assert identical persisted `config.json`, `sync_ledger.json`, and compacted Markdown outputs.

---

## 6. Mandatory Bug-to-Journey Regression Rule

Every bug fix affecting the GUI or shared ingestion/sync services MUST:

1. Add or update an `R` regression row in this catalog (`@journey:<ID>` + `@issue:<N>`).
2. Land a failing-before / passing-after Playwright or `pytest-bdd` test tagged with both `@journey:<ID>` and `@issue:<N>`.
3. Fold the regression trigger into the event pool of [gui_state_machine_invariants.feature](../tests/features/e2e/gui_state_machine_invariants.feature).

**Initial Backfill (Open Issues):** `ADD-R1` (`#16`), `ADD-R2` (`#18`), `SET-R1` (`#19`).

---

## 7. Visual Snapshot Mapping (Many-to-One)

Every Journey ID maps 1:1 to a functional + persistence test and **many-to-one** onto the distinct visual states captured by `uv run python scripts/capture_gui_snapshots.py --strict` at `1280x720` and `960x640` in both Light and Dark themes (verified in CI by the path-filtered snapshot job on `src/notebookbridge/gui/**` and `tests/e2e/gui/**`). The `Snapshot State` column in Section 4 defines the canonical mapping reviewed by the Vision Goldfish Gate.
