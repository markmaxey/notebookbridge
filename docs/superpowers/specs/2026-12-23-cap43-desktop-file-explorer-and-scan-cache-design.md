# EGM Design Specification: Capability 43 — Desktop File Explorer & Persisted Two-Tier Scan Cache

**Date:** 2026-12-23
**Status:** Stage C Draft (Docs-Only Review PR on `docs/cap43-44-review`)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Prior Capability Baseline:** [2026-12-20-cap42-core-reliability-performance-hygiene-design.md](2026-12-20-cap42-core-reliability-performance-hygiene-design.md)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & User Stories](#features--user-stories)
- [PR #29 Foundations & Reuse Boundary](#pr-29-foundations--reuse-boundary)
- [Architecture & Data Flow](#architecture--data-flow)
- [Module Boundaries & Implementation Contracts](#module-boundaries--implementation-contracts)
- [Test Fidelity Policy & Fixture Strategy](#test-fidelity-policy--fixture-strategy)
- [Gherkin Traceability Matrix](#gherkin-traceability-matrix)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 43:** *Desktop File Explorer & Persisted Two-Tier Scan Cache*
- **Capability AC:** *Restarting NotebookBridge reuses an atomically persisted two-tier scan cache keyed by normalized path (`mtime_ns`, `size`, `sha256`, `metadata`, `schema_version`) without re-hashing unchanged files, degrades cleanly on corrupt or version-mismatched caches, supports `force_rescan=True` to catch same-timestamp overwrites, and presents a [Flet](https://flet.dev) `1.1.4` Master-Detail Desktop File Explorer whose checkboxes are decoupled from click-to-preview and whose tabbed Content/Metadata inspector surfaces full extracted text, low-yield PDF warnings, and cache status.*

## Features & User Stories

| Rank | Feature | Feature AC | Gherkin Feature File(s) | Status |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **43.1** Persisted Two-Tier Scan Cache | Extend `SourceLibraryService` with an atomic persisted `scan_cache.json` keyed by normalized path storing `(mtime_ns, size, sha256, metadata, schema_version)`. Skip re-hashing/re-parsing when `mtime_ns` and `size` match; bypass fast-path when `force_rescan=True`; degrade cleanly on corrupt JSON or mismatched `schema_version`; prune deleted files and handle missing symlinks and Unicode filenames safely. | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | Planned |
| 2 | **43.2** Desktop File Explorer (Master-Detail Split Pane) | Deliver a Master-Detail Split Pane in [source_library.py](../../../src/notebookbridge/gui/views/source_library.py) using Flet `1.1.4` APIs and `SemanticPalette` tokens: scrollable file list with checkboxes decoupled from click-to-preview, a `Force Rescan` action wired to `force_rescan=True`, and a tabbed **Content** / **Metadata** inspector showing full extracted content (or preview + low-yield PDF warning) and file stats (`size`, `mtime`, stored `SHA-256`, cache hit/miss). | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | Planned |

### User Stories

- **US-43.1.1 (Fast Restart Rescan):** As a knowledge worker opening a large workspace, I want NotebookBridge to persist its scan cache across restarts so unchanged files reuse cached `SHA-256` hashes and parsed metadata instead of re-reading every file on disk.
- **US-43.1.2 (Same-Timestamp Overwrite Detection):** As a power user running batch scripts or editors that preserve `mtime_ns` and byte length, I want a `Force Rescan` option (`force_rescan=True`) that bypasses the fast-path and recomputes `SHA-256` and metadata.
- **US-43.1.3 (Resilient Cache Recovery):** As a desktop user upgrading NotebookBridge or recovering from an unexpected shutdown, I want corrupt JSON or outdated `schema_version` cache files to trigger a warning log and clean fresh scan without crashing startup or leaving partial temp files.
- **US-43.1.4 (Safe Corpus Traversal):** As a user with messy real-world folders containing Unicode filenames, spaces, deleted entries, and dangling symlinks, I want deleted entries pruned from the cache and broken symlinks skipped safely.
- **US-43.2.1 (Decoupled Preview & Selection):** As a desktop user browsing sources for batch operations, I want clicking a file row or filename to update the **Content** and **Metadata** inspector without toggling its selection checkbox, and toggling checkboxes to preserve my scroll position and active preview.
- **US-43.2.2 (Inspector Transparency):** As a user auditing extraction quality, I want to switch between **Content** (full extracted text and low-yield PDF warnings) and **Metadata** (`size`, `mtime`, stored `SHA-256`, cache hit/miss) and trigger `Force Rescan` directly from the Explorer UI.

## PR #29 Foundations & Reuse Boundary

Capability 43 builds directly on the UX and service foundations introduced by PR #29 (`fix/gui-audit-and-export-ux`, merged ahead of `docs/cap43-44-review`):

- **Silent Metadata Auto-Fix & Bundle Retention:** Extends [metadata_audit.py](../../../src/notebookbridge/services/metadata_audit.py) without duplicating MIME detection, silent metadata auto-fix, or bundle retention logic.
- **Unified Browse Menu:** Reuses the unified `Browse...` `PopupMenuButton` established in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) for workspace/source selection entry points.
- **Status-Bar Version Footer:** Preserves the `v{__version__}` status-bar footer in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py).
- **Shared Messy Corpus Fixtures:** PR #29 creates the `tests/fixtures/messy_corpus/` directory with initial fixtures (`dup_alpha.md`, `dup_beta.md`, `sample_no_mime.pdf`, `unicode cafe note.md`, and `README.md`). Capability 43 **extends** that existing directory in Stage D rather than recreating it (see [Test Fidelity Policy & Fixture Strategy](#test-fidelity-policy--fixture-strategy)).

## Architecture & Data Flow

The [Mermaid](https://mermaid.js.org) diagram below illustrates how the Master-Detail Desktop File Explorer interacts with `SourceLibraryService` and the persisted two-tier `scan_cache.json`.

```mermaid
flowchart LR
    subgraph UI["Desktop File Explorer (Flet 1.1.4)"]
        ListPane["Left Pane: Scrollable File List"]
        Checkbox["Selection Checkbox (batch state only)"]
        RowClick["Row / Filename Click (preview only)"]
        ForceBtn["Force Rescan Action"]
        Inspector["Right Pane: Tabbed Inspector"]
        ContentTab["Content Tab (full text + low-yield PDF warning)"]
        MetaTab["Metadata Tab (size, mtime, SHA-256, hit/miss)"]
    end

    subgraph Svc["SourceLibraryService"]
        Scan["index_workspace(workspace_dir, ledger, force_rescan)"]
        Tier1["Tier 1 Fast-Path: mtime_ns + size match"]
        Tier2["Tier 2 Deep Scan: SHA-256 + metadata parse"]
        Prune["Prune deleted paths & skip broken symlinks"]
        Recover["Validate schema_version & JSON (warn + fresh scan)"]
    end

    subgraph Disk["Workspace Storage"]
        Corpus["Workspace Files"]
        CacheFile["scan_cache.json (atomic os.replace)"]
    end

    RowClick -->|updates active item| Inspector
    Checkbox -->|updates selected_ids only| ListPane
    Inspector --> ContentTab
    Inspector --> MetaTab
    ForceBtn -->|force_rescan=True| Scan
    ListPane -->|refresh| Scan

    CacheFile -->|load on init/scan| Recover
    Recover --> Tier1
    Corpus -->|os.stat| Tier1
    Tier1 -->|hit & not force_rescan| Inspector
    Tier1 -->|miss or force_rescan=True| Tier2
    Tier2 -->|recompute hash & metadata| Prune
    Prune -->|atomic temp + replace| CacheFile
    Prune --> Inspector
```

## Module Boundaries & Implementation Contracts

### Feature 43.1 — `SourceLibraryService` Two-Tier Scan Cache

Target module: [src/notebookbridge/services/source_library.py](../../../src/notebookbridge/services/source_library.py).

Cap 42 introduced an in-memory `self._index_cache: dict[str, tuple[int, int, SourceLibraryEntry]]` guarded by `self._cache_lock` inside `SourceLibraryService`, with `index_workspace(workspace_dir, ledger=None)` and `_get_or_parse_entry(...)`. Cap 43 upgrades this to a persisted two-tier cache:

- **Persisted Schema (`scan_cache.json`):** Stored atomically inside the workspace metadata directory (e.g., `.library/scan_cache.json`) with top-level envelope `{ "schema_version": int, "entries": dict[str, CachedScanRecord] }`.
- **Cache Key & Entry Tuple:** Keyed by normalized absolute path string (`str(file_path.resolve())` normalized for cross-platform consistency). Each entry stores:
  - `mtime_ns: int`
  - `size: int`
  - `sha256: str` (64-char hex digest of file bytes)
  - `metadata: dict[str, object]` (serialized `SourceLibraryEntry` base fields, including `extraction_quality` and `fidelity_warnings`, excluding transient `linked_notebooks`)
  - `schema_version: int` (current version constant, e.g., `SCAN_CACHE_SCHEMA_VERSION = 1`)
- **Tier 1 Fast-Path:** When `force_rescan=False`, if a valid cached entry exists with matching `mtime_ns` and `size`, `SourceLibraryService` skips re-hashing and re-parsing and records `cache_status="hit"`. `linked_notebooks` is always recomputed freshly from the passed `ledger`.
- **Tier 2 Deep Scan (`force_rescan=True` or cache miss):** Recomputes file `SHA-256`, re-parses frontmatter/metadata, updates the entry, and records `cache_status="miss"` (or `"forced"`). This guarantees same-timestamp, same-size overwrites are detected whenever `force_rescan=True`.
- **Graceful Degradation:** On `json.JSONDecodeError`, unexpected non-dict payload, missing required keys, or mismatched `schema_version`, log a `WARNING` (ASCII-only message for Windows `cp1252` parity), discard the unusable cache in memory, and proceed with a clean fresh scan.
- **Atomic Persistence:** Write via the existing `_write_bytes_file_atomic` / `atomic_replace_with_retry` pattern (sibling `.tmp` file flushed then replaced via `os.replace`). On write failure, remove the `.tmp` file in a `finally` block so no partial temp files remain.
- **Deletion & Symlink Hygiene:** At the end of every walk, prune keys not present in `seen_keys`. Skip dangling/missing symlinks without raising `OSError`, and handle spaces and Unicode filenames safely via `pathlib.Path`.

### Feature 43.2 — Desktop File Explorer (Master-Detail Split Pane)

Target module: [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py).

- **Layout:** Master-Detail split pane built strictly with Flet `1.1.4` controls and existing `SemanticPalette` design tokens (no hard-coded hex colors).
- **Left Pane (File List & Actions):**
  - Scrollable list of discovered workspace files displaying filename, status/cache indicator, and selection checkbox.
  - **Decoupled Interaction:** Clicking a row/filename updates the active preview item in the right-hand inspector **without** toggling its checkbox. Toggling a checkbox updates the batch-selection set **without** resetting list scroll position or changing the active previewed file.
  - **Force Rescan Action:** Toolbar/header control wired directly to `index_workspace(..., force_rescan=True)` executed off the UI thread (mirroring Cap 42's coordinator/daemon-thread pattern in `_on_refresh_clicked`).
- **Right Pane (Tabbed Content / Metadata Inspector):**
  - **Content Tab:** Renders full extracted text (or preview when very large) and surfaces an explicit low-yield PDF warning banner/notice when `extraction_quality` / `fidelity_warnings` indicate low extraction yield.
  - **Metadata Tab:** Displays file stats including `size`, `mtime` (formatted timestamp), stored `SHA-256`, and cache status (`hit` / `miss` / `forced`).
- **E2E Selectors:** All interactive rows, checkboxes, tabs, `Force Rescan` action, and inspector panels expose stable accessible labels / semantic identifiers so [Playwright](https://playwright.dev) tests drive real UI entry points.

## Test Fidelity Policy & Fixture Strategy

Explicit adoption matrix for Capability 43:

| Policy ID | Status | Application in Capability 43 |
| :---: | :---: | :--- |
| **#1** | **Adopted** | Real UI entry points via stable selectors: Playwright E2E clicks actual Flet semantic controls (rows, checkboxes, tabs, `Force Rescan`) without bypassing UI handlers via internal method calls. |
| **#2** | **Adopted** | Tiny deterministic `messy_corpus` fixtures: Stage D **extends** PR #29's existing `tests/fixtures/messy_corpus/` (containing `dup_alpha.md`, `dup_beta.md`, `sample_no_mime.pdf`, `unicode cafe note.md`) by adding unchanged/modified `mtime_ns`, empty/corrupt, large-metadata, and symlink/missing-file fixtures. Do not recreate the directory. |
| **#3** | **Adopted** | Fast service failure matrix + focused E2E: Exhaustive cache hit/miss, same-timestamp overwrite, corrupt JSON, schema mismatch, symlink, Unicode, and atomic write checks run in fast service-level BDD tests; Playwright E2E focuses on key Master-Detail user journeys end-to-end. |
| **#8** | **Adopted** | Red-before-green: Every Stage D task writes its failing `.feature` + `@scenario` step definitions first and confirms red before implementing production code. |
| **#5** | **Skipped** | Live canary / HAR replay (not applicable to local scan cache and Explorer UI). |
| **#6** | **Skipped** | Screenshot pixel diffs (existing strict snapshot job remains separate; Cap 43 adds zero new pixel-diff assertions). |
| **#7** | **Skipped** | Broad `sys.platform` monkeypatching (rely on real OS/runner behavior in CI and injected adapters where needed). |

## Gherkin Traceability Matrix

| Feature | Gherkin File | Scenario Title |
| :--- | :--- | :--- |
| **43.1** | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | `Reuse persisted scan cache entry when mtime_ns and size are unchanged` |
| **43.1** | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | `Recompute SHA-256 and metadata when force_rescan bypasses same-timestamp overwrite` |
| **43.1** | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | `Degrade cleanly to fresh scan on corrupt JSON or mismatched cache schema version` |
| **43.1** | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | `Prune deleted files and handle missing symlinks and Unicode filenames safely` |
| **43.1** | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | `Persist scan cache atomically across restarts without leaving partial temp files` |
| **43.2** | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | `Clicking a file row updates Content and Metadata tabs without toggling selection checkbox` |
| **43.2** | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | `Toggling selection checkboxes preserves scroll position and active preview inspector` |
| **43.2** | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | `Force Rescan refreshes cache status and updates Metadata SHA-256 via UI action` |
| **43.2** | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | `Display low-yield PDF warning and full extracted content in the Content inspector tab` |

## Automated Verification & Testing Mandate

- **No `src/` modifications in this Stage C PR:** Only this design specification and the two `@planned` `.feature` files are created here.
- **100% Gherkin BDD:** Stage D step definitions under `tests/step_defs/sources_discovery/` and `tests/step_defs/e2e/` must pair 1:1 with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` decorators (zero standalone `def test_*` functions).
- **Determinism & Tooling:** Run all commands with [uv](https://docs.astral.sh/uv/) (`uv run pytest -p randomly --count=5 <touched_tests>` using [pytest](https://docs.pytest.org)), type-check with [ty](https://docs.astral.sh/ty/) (`uv run ty check`), and lint/format with [Ruff](https://docs.astral.sh/ruff/) (`uv run ruff check . && uv run ruff format --check .`).
- **Docs Gate:** Validate relative links and anchors with [verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py).
