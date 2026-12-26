# EGM Design Specification: Capability 46 -- Feature 46.1 Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons

**Date:** 2026-12-26
**Status:** Stage C Draft (Docs-Only Review PR on `docs/add-sync-library-inspector-review`)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Prior Capability Baseline:** [2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md](2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & User Stories](#features--user-stories)
- [Current Baseline & Reuse Boundary](#current-baseline--reuse-boundary)
- [Architecture & Data Flow](#architecture--data-flow)
- [Dialog Layout & Interaction Contract](#dialog-layout--interaction-contract)
- [Per-File Skip Reasons & Zero-CLI-Hint Guardrails](#per-file-skip-reasons--zero-cli-hint-guardrails)
- [Hostile Inputs, Concurrency & OS Parity](#hostile-inputs-concurrency--os-parity)
- [Module Boundaries & Implementation Contracts](#module-boundaries--implementation-contracts)
- [Gherkin Traceability Matrix](#gherkin-traceability-matrix)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 46:** *Unified In-App Ingestion Browser & Recovery Transparency*
- **Feature 46.1:** *Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons*
- **Feature 46.1 AC:** *Desktop users click a single `Browse...` control on Screen 1 of the Add & Sync Wizard to open a custom in-app [Flet](https://flet.dev) `1.1.4` `AlertDialog` that supports simultaneous multi-select of individual files and whole folders across directories and drives, quick shortcuts (Home, Desktop, Documents, Downloads), a drive/root switcher, an editable path bar with plain-English inline errors, live filename filtering, a Show hidden files toggle (off by default), asynchronous cancellable recursive folder counting with `500+` caps, a two-tier selection summary, an Include subfolders toggle, and an expandable Preview included files list. When scanning finishes, Screen 1's expandable amber warning banner displays the exact plain-English skip reason beside every skipped or unreadable file without raw tracebacks, 80-character truncation, or CLI command hints, while valid sibling files continue to import into [Google NotebookLM](https://notebooklm.google.com) or other configured targets.*

## Features & User Stories

| Rank | Feature | Feature AC | Gherkin Feature File(s) | Status |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **46.1** Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons | Replace the separate OS `FilePicker` dropdown items in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) with an in-app `ft.AlertDialog` supporting mixed file + folder checkboxes preserved across navigation, quick shortcuts, drive/root switcher, editable path bar, live filter, hidden-file toggle, async recursive folder count badges (`500+` cap), two-tier bottom summary, Include subfolders toggle, Preview included files list, and plain-English per-file skip reasons with zero CLI hints. | [cap46_mixed_file_folder_browser.feature](../../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) | Planned |

### User Stories

- **US-46.1.1 (Mixed Selection Across Navigation):** As a knowledge worker assembling notes from scattered project directories, I want to check individual files and whole folders together in one dialog and keep those selections intact as I navigate across folders and drives so I do not have to run multiple separate browse passes.
- **US-46.1.2 (Fast Local Navigation):** As a desktop user on Windows, macOS, or Linux, I want Home, Desktop, Documents, and Downloads quick shortcuts, a drive/root switcher (`C:\`, `D:\`, or `/`), and an editable path bar so I can jump directly to any local corpus and see a plain-English inline error if a typed path does not exist or cannot be read.
- **US-46.1.3 (Noise Filtering):** As a user inspecting crowded directories, I want a live case-insensitive filename filter and a **Show hidden files** toggle (off by default) so I can quickly locate target documents without clutter from dotfiles or OS metadata entries.
- **US-46.1.4 (Non-Blocking Recursive Counting):** As a user selecting large folders, I want each checked folder to compute its supported-file and subfolder counts asynchronously in the background (with a `500+` cap and cancellation on uncheck or close) and update a two-tier bottom summary so the UI stays responsive and never displays stale counts.
- **US-46.1.5 (Scope Control & Preview):** As a user preparing an import, I want an **Include subfolders** toggle that recomputes counts and an expandable **Preview included files** list inside the dialog so I can verify exactly which files will be added before confirming.
- **US-46.1.6 (Actionable Per-File Skip Reasons):** As a user whose scan encounters unreadable, locked, cloud-only, or unsupported files, I want Screen 1's expandable amber warning banner to show the exact plain-English reason next to each skipped filename (never truncated to 80 characters, never a traceback, and never a CLI command hint) while all valid sibling files still import cleanly.

## Current Baseline & Reuse Boundary

Feature 46.1 builds directly on the existing wizard and scanning modules without rewriting backend extractors or target adapters:

- **Screen 1 Browse Entry Point:** [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) currently renders `browse_menu` as an `ft.PopupMenuButton` with separate `Select Files...` and `Select Folder...` actions wired to the OS `ft.FilePicker`. Feature 46.1 replaces that dual-action dropdown on Screen 1 with a single `Browse...` button that opens the custom in-app mixed browser dialog. The centralized `ensure_file_picker()` helper in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) remains available for unrelated settings directory fields (`SettingsToolsView`).
- **Skipped Files Banner:** `_sync_onedrive_placeholder_banner()` in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) already mounts `self._skipped_files_tile` (`ft.ExpansionTile`) inside `self._onedrive_placeholder_banner` using `palette.warning` and `palette.warning_bg`, but currently prints only `ft.Text(p.name, ...)`. Feature 46.1 enriches each row with a structured per-file plain-English reason while preserving the existing retry control for cloud-only placeholders.
- **Folder Scan Result Contract:** [cloud_placeholders.py](../../../src/notebookbridge/utils/cloud_placeholders.py) defines `FolderScanResult` (`candidates`, `skipped_placeholders`) and `is_cloud_only_placeholder()`. Feature 46.1 extends `FolderScanResult` with an additive `skipped_reasons` mapping/list of structured skip records while keeping `skipped_placeholders` backwards-compatible for existing callers.
- **Legacy CLI Hint Strings:** [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) contains strings such as `Run 'notebookbridge auth'`. Feature 46.1 enforces a GUI boundary contract ensuring no CLI command string leaks into Screen 1 warning or error banners.

## Architecture & Data Flow

The [Mermaid](https://mermaid.js.org) diagram below shows how the in-app mixed browser dialog, background folder counter, and Screen 1 amber warning banner interact.

```mermaid
flowchart LR
    subgraph Wizard["Screen 1: AddSyncWizardView"]
        BrowseBtn["Browse... Button"]
        Banner["Amber Warning Banner (ft.ExpansionTile)"]
    end

    subgraph Dialog["MixedFilesystemBrowserDialog (ft.AlertDialog)"]
        Nav["Shortcuts, Drive Switcher, Path Bar"]
        Filters["Filename Filter & Show Hidden Toggle"]
        Entries["Entry List (File + Folder Checkboxes)"]
        Options["Include Subfolders Toggle"]
        Preview["Expandable Preview Included Files"]
        Summary["Two-Tier Bottom Summary Counter"]
    end

    subgraph Bg["Async Background Counter"]
        Token["Cancellation Token per Folder"]
        Walker["Bounded Recursive Walker (500+ Cap)"]
    end

    subgraph Scan["Folder Scan & Skip Classifier"]
        Result["FolderScanResult + SkippedFileEntry"]
        Guard["Plain-English Reason Formatter (No CLI Hints)"]
    end

    BrowseBtn -->|opens modal| Dialog
    Nav -->|loads directory| Entries
    Filters -->|filters visible rows| Entries
    Entries -->|checked folder| Token
    Token --> Walker
    Walker -->|inline badge and total| Summary
    Options -->|recomputes counts| Token
    Summary -->|confirm selection| Result
    Result --> Guard
    Guard -->|per-file rows| Banner
    Walker -->|preview entries| Preview
```

## Dialog Layout & Interaction Contract

The browser is implemented as a dedicated Flet `1.1.4` `ft.AlertDialog` wrapper (`MixedFilesystemBrowserDialog`) styled with `SemanticPalette` tokens:

1. **Top Navigation Bar:**
   - **Quick shortcuts:** `Home`, `Desktop`, `Documents`, `Downloads` buttons resolved via `Path.home()` and OS-safe directory lookup (gracefully disabling or showing inline feedback if a standard folder does not exist).
   - **Drive/root switcher:** Dropdown listing mounted Windows drive letters (`C:\`, `D:\`, etc., probed without blocking on empty removable drives) on Windows, or `/` (and mounted roots when relevant) on Linux/macOS.
   - **Editable path bar:** `ft.TextField` submitting on Enter (and a compact `Go` icon button). Nonexistent, non-directory, or unreadable paths display a plain-English inline error directly below the bar (e.g., `Folder does not exist: /missing/path` or `Permission denied: cannot open this folder`) without clearing prior selections, crashing, or printing CLI commands.
2. **Filter & Visibility Row:**
   - **Filename filter:** Live case-insensitive substring `ft.TextField` applied to entries in the current directory without altering selection state of hidden/filtered-out items.
   - **Show hidden files toggle:** `ft.Switch` defaulting to `False`. When `False`, entries beginning with `.` (and Windows `FILE_ATTRIBUTE_HIDDEN` entries) are hidden. Toggling `True` immediately reveals them in the current view.
3. **Mixed File & Folder List:**
   - Scrollable `ft.ListView` displaying folders first (sorted case-insensitively), then files (sorted case-insensitively).
   - Every row has an independent selection `ft.Checkbox` bound to persistent sets (`selected_files: set[Path]`, `selected_folders: set[Path]`) keyed by normalized absolute path.
   - Clicking a folder name or folder icon navigates into that folder; clicking its checkbox toggles folder selection without losing checked items in other folders or drives.
   - Each checked folder displays an inline count badge once its background count resolves, such as `42 supported files - 3 subfolders` (or `Counting...` while in flight, and `500+ supported files` when the cap is reached).
4. **Scope, Preview & Bottom Summary:**
   - **Include subfolders** toggle (`ft.Switch`, defaulting to `True`). Changing it cancels any in-flight folder counts and triggers fresh asynchronous counts across all checked folders.
   - **Preview included files** expandable section (`ft.ExpansionTile`, collapsed by default) listing resolved candidate file paths that will be handed to Screen 1's scan (bounded preview window with a clear count if truncated for responsiveness, plus explicit notation when `500+` cap is active).
   - **Two-tier bottom summary counter:** Always visible above the dialog action buttons, showing both direct selection counts and resolved total file count, for example: `3 files, 1 folder selected -- 45 total files to import` (showing `500+` when any folder hit the cap).
   - **Actions:** `Cancel` (cancels all in-flight worker tasks and discards unconfirmed changes) and `Add Selected` (enabled when at least one file or folder is checked; hands the confirmed mixed selection to Screen 1).

## Per-File Skip Reasons & Zero-CLI-Hint Guardrails

When Screen 1 scans the confirmed selection, every skipped or unreadable file produces a structured `SkippedFileEntry(path: Path, category: str, reason: str, retryable_placeholder: bool = False)` alongside existing `skipped_placeholders` compatibility.

- **Exact Plain-English Reason Per File:** Inside `self._skipped_files_tile` (`ft.ExpansionTile` inside `self._onedrive_placeholder_banner`), each row displays both the filename and its full plain-English reason -- for example:
  - `quarterly_scan.pdf -- Could not read file: permission denied. Check file permissions and try again.`
  - `budget_legacy.doc -- Unsupported legacy Word format (.doc). Save as .docx to include it.`
  - `roadmap.onedrive_placeholder -- Cloud-only OneDrive placeholder is not downloaded locally. Download it or click Retry OneDrive downloads.`
  - `notes_empty.md -- File is empty (0 bytes) and contains no extractable text.`
  - `broken_link.md -- Broken symbolic link points to a missing target.`
- **Formatting Constraints (UX Guardrails):**
  - Never display only bare filenames without a reason.
  - Never render raw Python tracebacks, exception class names, or errno codes in GUI banners.
  - Never truncate reasons to 80 characters; wrap cleanly (`soft_wrap=True`) inside the expandable tile so users read the complete explanation.
  - **Zero CLI hints:** GUI-facing warning and error banners must never instruct users to run terminal commands (such as `Run 'notebookbridge auth'`, `uv run`, or shell flags). A shared assertion helper validates rendered banner text in unit and [Playwright](https://playwright.dev) E2E tests.
- **Partial-Success Recovery:** Unreadable or unsupported files never abort import of valid sibling files. Valid files appear as ready candidates in Screen 1 and import normally while skipped files remain visible in the collapsed amber warning banner with their per-file reasons.

## Hostile Inputs, Concurrency & OS Parity

| Case | Expected Behavior |
| :--- | :--- |
| **Windows long paths (`>260` chars)** | Normalize paths cleanly without raising `OSError` during stat, display, or selection persistence; surface a plain-English skip reason if the OS rejects open. |
| **Windows drive switching** | Switch cleanly between `C:\`, `D:\`, and other accessible drives while keeping previously checked files/folders from prior drives in `selected_files` / `selected_folders`. Skip inaccessible removable drives without freezing. |
| **Permission-denied folders** | Show a plain-English inline error (`Permission denied: cannot open this folder`) when navigating into an unreadable folder; during recursive counting, increment an unreadable count or skip silently without crashing the walker. |
| **Broken symlinks** | Display broken symlinks safely without crashing `os.scandir` or `stat()`; exclude them from supported counts and report `Broken symbolic link points to a missing target.` if explicitly selected for scan. |
| **Unicode filenames & spaces** | Preserve full UTF-8 names (e.g., `unicode cafe note.md`, CJK, accented characters) across filtering, sorting, checkbox keying, and preview display. |
| **Zero-byte & unsupported extensions** | Exclude unsupported extensions from supported file counts in folder badges; report explicit plain-English skip reasons if explicitly selected by the user. |
| **`500+` directory cap** | Stop recursive counting once `500` supported files are discovered for a folder, mark the badge `500+ supported files`, and show `500+` in the bottom summary counter so multi-gigabyte trees stay responsive. |
| **Cancel mid-count (stale UI guard)** | Each count request carries a monotonically increasing generation ID and `threading.Event` cancel flag. Unchecking a folder, toggling **Include subfolders**, or closing the dialog cancels the token; late-arriving worker results with a stale generation ID are discarded so no stale badge or summary update ever overwrites current state. |

## Module Boundaries & Implementation Contracts

Stage D implementation is scoped to minimal, testable modules aligned with existing boundaries:

- **New browser dialog module:** `src/notebookbridge/gui/views/mixed_file_browser.py` (new in Stage D) hosting:
  - `BrowserSelectionState` (holds `selected_files`, `selected_folders`, `include_subfolders`, `show_hidden`, `filter_text`, `current_dir`).
  - `FolderCountResult` (dataclass: `supported_count`, `subfolder_count`, `capped`, `preview_files`, `generation`).
  - `count_folder_async(...)` bounded recursive counter using `os.scandir`, `threading.Event` cancellation, `MAX_COUNT_CAP = 500`, and supported-extension filtering.
  - `MixedFilesystemBrowserDialog` (`ft.AlertDialog` wrapper exposing deterministic hooks and stable semantics labels for Playwright E2E selectors).
- **Wizard integration:** [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) replaces the `PopupMenuButton` browse dropdown in `_build_files_panel()` with a single `Browse...` button launching `MixedFilesystemBrowserDialog`, and updates `_sync_onedrive_placeholder_banner()` to render `SkippedFileEntry` plain-English reasons with wrapping and zero CLI hints.
- **Scan & skip reason contract:** [cloud_placeholders.py](../../../src/notebookbridge/utils/cloud_placeholders.py) adds `SkippedFileEntry` and optional `skipped_reasons: tuple[SkippedFileEntry, ...] = ()` on `FolderScanResult` so callers receive exact plain-English skip reasons without breaking existing `skipped_placeholders` consumers.
- **Planned tests:** Unit/integration BDD steps will pair 1:1 with [cap46_mixed_file_folder_browser.feature](../../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) under [pytest-bdd](https://pytest-bdd.readthedocs.io) in Stage D.

## Gherkin Traceability Matrix

All scenarios for Feature 46.1 are declared in [cap46_mixed_file_folder_browser.feature](../../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) (`@cap46 @feature_46_1 @planned`):

| Scenario | Covered Stories / Guardrails |
| :--- | :--- |
| `Multi-select mixed files and folders across navigation preserving selection` | US-46.1.1 |
| `Navigate via quick shortcuts, drive switcher, and editable path bar` | US-46.1.2, OS parity |
| `Filter entries by filename and toggle Show hidden files` | US-46.1.3 |
| `Compute asynchronous recursive folder count badge with 500+ cap and two-tier summary` | US-46.1.4, cancel/stale guard, `500+` cap |
| `Toggle Include subfolders and expand Preview included files list` | US-46.1.5 |
| `Surface plain-English per-file skip reasons in Screen 1 expandable amber warning banner without CLI hints` | US-46.1.6, #16, 12/19 UX & recovery E2E guardrail |
| `Handle unreadable folders, broken symlinks, and missing typed paths gracefully` | Hostile inputs, permission denied, broken symlinks, recovery |

## Automated Verification & Testing Mandate

Before merging Stage D implementation for Feature 46.1:

- **100% Gherkin BDD Parity:** Every scenario in [cap46_mixed_file_folder_browser.feature](../../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) must be bound 1:1 via `@scenario` in a `pytest-bdd` test module and executed with `uv run pytest -p randomly --count=5`.
- **Zero-CLI-Hint & Recovery Assertions:** Test assertions must verify that GUI-facing warning/error banners contain no CLI command strings (`notebookbridge auth`, `uv run`, etc.), never render raw tracebacks, never truncate reasons to 80 characters, and still import valid sibling files when a skipped file is present.
- **Full Validation Gate:** Run `scripts/validate_all.sh` (`uv run pytest`, `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`, security gate, and [verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py)).
- **OS Parity Disclosure:** Because the browser exercises drive switching, hidden file attributes, symlinks, and long paths, Stage D PRs must disclose local Linux vs. `windows-latest` CI coverage prior to push.
