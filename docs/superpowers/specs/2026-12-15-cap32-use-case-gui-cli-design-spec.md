# Capability 32 Technical Design Spec: Use-Case-Driven Standalone Desktop GUI, Just-In-Time Setup & Full CLI Parity

**Author:** NotebookBridge Maintainers
**Date:** 2026-12-15
**Status:** Approved (Goldfish Round 2 Convergence)
**Governing ADRs:** [ADR 16](../../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md), [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 15](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)
**Pre-Mortem Input:** [Stage B Pre-Mortem Fragility Audit](2026-12-15-cap32-pre-mortem-audit.md)

## Table of Contents

- [1. Overview, Goals & Non-Goals](#1-overview-goals--non-goals)
- [2. Capability & Feature Hierarchy (32.1–32.6)](#2-capability--feature-hierarchy-321326)
- [3. Technical Plan & Architecture](#3-technical-plan--architecture)
  - [3.1 Standalone `flet-desktop` Packaging & Cross-OS CI Checks (32.1)](#31-standalone-flet-desktop-packaging--cross-os-ci-checks-321)
  - [3.2 Use-Case Navigation Shell, Async Background Scans & GUI `Audio Studio` Removal (32.1, 32.2)](#32-use-case-navigation-shell-async-background-scans--gui-audio-studio-removal-321-322)
  - [3.3 Per-Notebook Disk, Obsidian, State Isolation & Migration (32.2)](#33-per-notebook-disk-obsidian-state-isolation--migration-322)
  - [3.4 Compaction Replacement vs. New Notebook & Unextractable Guardrails (32.2)](#34-compaction-replacement-vs-new-notebook--unextractable-guardrails-322)
  - [3.5 Minimal `config.json`, Just-In-Time Setup and Bookmark Checklist (32.3)](#35-minimal-configjson-just-in-time-setup-and-bookmark-checklist-323)
  - [3.6 Full CLI Parity (`setup`, `recommend`, `merge`, `backup`, `consolidate` Chaining) (32.4)](#36-full-cli-parity-setup-recommend-merge-backup-consolidate-chaining-324)
  - [3.7 Documentation Architecture, Separate Use-Case Guides, `HelpLinker` & `smart-docs` Updates (32.5)](#37-documentation-architecture-separate-use-case-guides-helplinker--smart-docs-updates-325)
- [4. Alternatives Considered](#4-alternatives-considered)
- [5. Detailed Implementation Plan](#5-detailed-implementation-plan)

---

## 1. Overview, Goals & Non-Goals

### The Problem
NotebookBridge's current [Flet](https://flet.dev) GUI (`v3.7.1`) suffers from five usability and architectural gaps identified in [ADR 16](../../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md) and verified in the [Stage B Pre-Mortem](2026-12-15-cap32-pre-mortem-audit.md):

1. **Silent browser fallback:** `flet-desktop` is omitted from [pyproject.toml](../../../pyproject.toml) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), forcing desktop launches into a web browser tab.
2. **Fragmented 6-workspace layout:** Users navigate a hidden `NavigationDrawer` across 6 technical workspaces and 17 sub-tabs—including `Audio Studio`, which proxies [Google NotebookLM](https://notebooklm.google.com)'s own audio generator rather than complementing it.
3. **Flat disk/state storage:** `LocalNotebookExporter`, `ObsidianExporter`, `GuiWorkspaceState`, and `state.json` write sources flat without per-notebook isolation, risking cross-notebook leakage and Windows filename collisions.
4. **Heavy upfront onboarding:** `SetupWizardController` defaults `Profile Name` to `"User"`, blocks without `Primary Email`, lacks persistent `config.json` completion tracking, omits folder/item bookmark selection checklists, and gives no impact warnings on incomplete exit or setup reset.
5. **CLI & documentation gaps:** Several GUI operations (`setup`, `recommend`, `merge`, `backup`, chained `consolidate` flags) lack CLI parity, and root [README.md](../../../README.md) mixes deep reference detail with top-level onboarding instead of delegating to dedicated GUI and CLI flow guides.

### Goals
- Launch a native standalone desktop window (`ft.AppView.FLET_APP`) by default via `flet-desktop` (`>=1.1.4`), retaining `--web` strictly for headless/WSL fallback, explicit CLI invocation, and [Playwright](https://playwright.dev) CI tests.
- Replace the 6-workspace drawer with a persistent `NavigationRail` presenting **3 Primary Use Cases** (`UC-1 Import, Process & Export`, `UC-2 Compact a Notebook`, `UC-3 Merge Notebooks`) + **1 `Settings & Tools` menu** (`ST-1`–`ST-3`) and an active-profile footer badge, retiring `AudioStudioWorkspace` from GUI navigation.
- Enforce strict per-notebook isolation on disk (`notebooks/<notebook_slug>/`), [Obsidian](https://obsidian.md) vaults (`<vault>/<notebook_slug>/`), `state.json`, and GUI session state while keeping backward-compatible APIs for existing backend callers.
- Persist minimal global configuration in `config.json` (writable paths, optional/blank `Profile Name`, default export target, zero mandatory upfront email) with Just-In-Time (JIT) specialized prompts, explicit impact warnings, non-destructive Delete & Recreate, plain-English labels + `?` tooltips, collapsed Advanced Team Vault/RBAC controls, and folder/item bookmark checklists.
- Provide full CLI parity, separate [Mermaid](https://mermaid.js.org)-diagrammed GUI & CLI guides, slimmed root [README.md](../../../README.md), and Tier 1 per-use-case E2E BDD verification across 3 sequential Stage D waves.

### Non-Goals
- Mobile (iOS/Android) native packaging or mobile-specific UI layouts beyond existing `--mobile` simulation flag compatibility.
- Removing backend/service audio modules (`AudioStudioService`, `AudioDownloaderService`, `FasterWhisperSTTEngine`, `CitationVerificationService`); only `AudioStudioWorkspace` is removed from the GUI, while media/podcast source ingestion remains inside `UC-1`.
- Adding paid cloud LLM APIs (`$0.00` token cost invariant remains mandatory).

---

## 2. Capability & Feature Hierarchy (32.1–32.6)

### Capability 32
- **Capability AC:** End users launch NotebookBridge as a standalone native desktop window (`flet-desktop`, outside any browser), navigate 3 plain-English **Primary Use Cases** (`UC-1 Import, Process & Export`, `UC-2 Compact a Notebook`, `UC-3 Merge Notebooks`) from a persistent sidebar (with `Audio Studio` removed and internal operations separated into `Settings & Tools`), complete minimal global `config.json` setup (no upfront email) + Just-In-Time prompts with warnings and bookmark checklists, and verify every variation via CLI parity, diagrammed docs, and Tier 1 full-flow E2E BDD suites across 3 Stage D waves.

### Feature 32.1: Standalone `flet-desktop` Window & GUI `Audio Studio` Removal
- **Feature AC:** `notebookbridge-gui` opens a native desktop window by default (`--web` fallback for headless/CI); `Audio Studio` is removed from GUI while media ingestion remains in `UC-1`.
- **Gherkin Feature File:** [tests/features/packaging_ci/standalone_flet_desktop_launch.feature](../../../tests/features/packaging_ci/standalone_flet_desktop_launch.feature)
- **Gherkin Scenarios:**
  1. `Launch standalone native desktop window when display is available and flet-desktop is installed`
     - *Given* `flet-desktop` is installed and a desktop display environment is active
     - *When* the user invokes `"notebookbridge gui"` or `"notebookbridge-gui"` without `"--web"`
     - *Then* the launcher starts Flet in native desktop window mode using `ft.AppView.FLET_APP` without opening a web browser
  2. `Bundle flet_desktop assets in PyInstaller and verify native window startup smoke on Windows and X11 Linux`
     - *Given* [pyproject.toml](../../../pyproject.toml), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), and the CI `package-smoke` workflow
     - *When* [PyInstaller](https://pyinstaller.org) builds the standalone executable and CI runs platform startup probes
     - *Then* `flet_desktop` assets and binaries are bundled cleanly, Windows and `xvfb-run` Linux native startup smoke checks pass, and macOS bundle smoke passes
  3. `Sanitize notebooks/<slug>/ paths across Windows and POSIX`
     - *Given* notebook names containing spaces, colons, slashes, trailing dots, or Windows reserved names such as `CON` or `NUL`
     - *When* `sanitize_notebook_slug` resolves per-notebook directory paths under `notebooks/<notebook_slug>/`
     - *Then* every generated path is valid, non-traversing, and consistent across Windows NTFS and POSIX filesystems
  4. `Fall back to web mode only on headless environments or explicit --web flag`
     - *Given* a headless Linux or WSL environment without a display or an explicit `"--web"` CLI flag
     - *When* the user invokes `"notebookbridge gui"`
     - *Then* the launcher falls back cleanly to Flet web mode and logs the fallback reason
  5. `Remove Audio Studio from GUI navigation while keeping media ingestion in Import, Process and Export`
     - *Given* the desktop GUI navigation shell is initialized
     - *When* inspecting all sidebar destinations, menus, and PyInstaller hidden imports
     - *Then* Audio Studio is absent from the GUI while YouTube and podcast media ingestion remains available in Import, Process and Export

### Feature 32.2: 3-Use-Case Sidebar, Per-Notebook Disk Isolation, Unified Status Bar & `Settings & Tools` Menu
- **Feature AC:** Persistent desktop sidebar exposes `UC-1`–`UC-3` + profile badge; `Settings & Tools` houses Setup, Activity/Metrics, and Diagnostics; `notebooks/<slug>/` + scoped `state.json` isolate notebooks; `UC-2` supports confirmed in-place vs. new-notebook compaction with unextractable warnings.
- **Gherkin Feature File:** [tests/features/setup_presets/use_case_gui_shell_layout.feature](../../../tests/features/setup_presets/use_case_gui_shell_layout.feature)
- **Gherkin Scenarios:**
  1. `Display three primary use cases in persistent sidebar separated from Settings and Tools menu`
     - *Given* the desktop GUI window renders on launch
     - *When* inspecting the persistent sidebar `NavigationRail` and footer
     - *Then* `"Import, Process & Export"`, `"Compact a Notebook"`, and `"Merge Notebooks"` appear as the three primary use cases separated from the `"Settings & Tools"` menu and active-profile footer badge
  2. `Replace nested tabs and scattered status text with progressive cards and unified status bar`
     - *Given* the user is inside `"Import, Process & Export"`
     - *When* stepping through Step 1 Import, Step 2 Process, and Step 3 Export
     - *Then* each step renders as a progressive card paired with one unified bottom Status & Activity Bar instead of nested sub-tabs or scattered status labels
  3. `Support confirmed in-place replacement or new-notebook compaction with unextractable warnings`
     - *Given* an existing NotebookLM notebook containing extractable sources and unextractable items
     - *When* the user previews dry-run compaction savings and selects either in-place replacement or creating a new notebook
     - *Then* in-place replacement requires explicit user confirmation and a local backup, while creating a new notebook warns explicitly about every unextractable item remaining only in the original notebook

### Feature 32.3: Minimal `config.json` + JIT Setup, Delete/Recreate, Incomplete Warnings, Tooltips & Bookmark Checklist
- **Feature AC:** First-run prompts minimal `config.json` setup (blank Profile Name, no mandatory email); specialized fields prompt JIT; incomplete exit warns; tooltips + bookmark Select All/item checklist added.
- **Gherkin Feature File:** [tests/features/setup_presets/jit_setup_wizard_and_bookmarks.feature](../../../tests/features/setup_presets/jit_setup_wizard_and_bookmarks.feature)
- **Gherkin Scenarios:**
  1. `Step through minimal config.json setup without mandatory email and blank default Profile Name`
     - *Given* no completed `config.json` file exists on startup
     - *When* the user steps through Setup & Preferences one step at a time
     - *Then* Profile Name defaults blank for anonymous local use, Primary Email is omitted from required setup, writable folder defaults and default export target are saved, and `config.json` records setup completion
  2. `Warn user about impact before completing or leaving setup prematurely`
     - *Given* required storage paths in Setup & Preferences are missing or invalid
     - *When* the user clicks Complete Setup or tries to navigate away before finishing setup
     - *Then* a confirmation warning explains the exact functional impact before allowing the user to proceed
  3. `Prompt specialized settings Just-In-Time and support non-destructive Delete and Recreate Setup`
     - *Given* minimal `config.json` setup is complete without IMAP, Obsidian vault, or [AnythingLLM](https://anythingllm.com) credentials
     - *When* the user chooses those specialized sources or targets in `UC-1` or triggers Delete and Recreate Setup in `Settings & Tools`
     - *Then* specialized fields prompt Just-In-Time in context, and Delete and Recreate Setup resets `config.json` while preserving `state.json` and `notebooks/` on disk
  4. `Import browser bookmarks with Select All, Deselect All, and per-item checklist preview`
     - *Given* a Netscape HTML or Chrome JSON bookmark export containing multiple folders and links
     - *When* the bookmark file is loaded in the bookmark checklist
     - *Then* the user can toggle Select All, Deselect All, entire folders, and individual bookmark items before staging them into Step 1 Import
  5. `Display plain-English labels, tooltips, and collapsed Advanced Team Sharing controls`
     - *Given* Setup & Preferences renders for a new user
     - *When* inspecting form labels, help icons, and secondary sections
     - *Then* controls display plain-English labels with `"?"` tooltip guidance and Team Vault, RBAC, and Preset Sharing stay collapsed under Advanced

### Feature 32.4: CLI Use-Case Parity (`setup`, `recommend`, `merge`, `backup`, `consolidate` chaining)
- **Feature AC:** Every use case works via standalone CLI verbs (`setup`, `recommend`, `merge`, `backup`) and chained `consolidate` flags (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`).
- **Gherkin Feature File:** [tests/features/core_domain/cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature)
- **Gherkin Scenarios:**
  1. `Initialize, inspect, reset, and configure zero-PII setup via notebookbridge setup`
     - *Given* the `notebookbridge` CLI entrypoint
     - *When* the user runs `"notebookbridge setup"` with `"--zero-pii"`, `"--show"`, `"--workspace-dir"`, `"--default-target"`, or `"--reset"`
     - *Then* `config.json` is initialized, displayed safely, updated with validated writable directories, or non-destructively reset while preserving `state.json`
  2. `Chain consolidate destination flags and run recommend, merge, and backup CLI commands`
     - *Given* local source documents, browser bookmarks, and existing notebook directories
     - *When* the user runs `"notebookbridge consolidate"` with `"--bookmarks"`, `"--to-disk"`, `"--to-obsidian"`, and `"--backup-dir"`, or runs `"recommend"`, `"merge"`, and `"backup"`
     - *Then* every command enforces per-notebook isolation under `notebooks/<notebook_slug>/`, executes the requested pipeline targets, and exits non-zero on missing inputs

### Feature 32.5: High-Level `README.md` + Separate GUI & CLI Use-Case Guides with Mermaid Diagrams
- **Feature AC:** Root `README.md` stays high-level linking to `docs/`; separate GUI ([docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md)) and CLI ([docs/USE_CASES_CLI.md](../../USE_CASES_CLI.md)) guides with [Mermaid](https://mermaid.js.org) diagrams cross-link with [USE_CASE_TRACEABILITY.md](../../USE_CASE_TRACEABILITY.md) and GUI `[? Guide]` buttons.
- **Gherkin Feature File:** [tests/features/packaging_ci/use_case_docs_and_diagrams.feature](../../../tests/features/packaging_ci/use_case_docs_and_diagrams.feature)
- **Gherkin Scenarios:**
  1. `Separate GUI and CLI use-case guides include Mermaid flow diagrams and parameter sequences`
     - *Given* root [README.md](../../../README.md), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), and [docs/USE_CASES_CLI.md](../../USE_CASES_CLI.md)
     - *When* running documentation integrity and Mermaid syntax validation
     - *Then* root `README.md` remains high-level linking into `docs/`, and both use-case guides render valid Mermaid flow/sequence diagrams, parameter tables, and links to Tier 1 E2E `.feature` specs
  2. `Traceability matrix and relationship diagram map every Capability to driving use cases`
     - *Given* [docs/USE_CASE_TRACEABILITY.md](../../USE_CASE_TRACEABILITY.md) and GUI `HelpLinker` topic mappings
     - *When* verifying Capability `0`–`32` traceability and GUI guide button anchors
     - *Then* every Capability maps cleanly to its driving use cases and every GUI `"[? Guide]"` anchor resolves to a valid documentation section

### Feature 32.6: Tier 1 Full-Flow Per-Use-Case E2E Suites & Legacy GUI Test Migration
- **Feature AC:** Single canonical E2E `.feature` per use case + `Settings & Tools` runs full start-to-finish journeys; legacy 6-workspace GUI tests migrate cleanly.
- **Gherkin Feature Files & Full Scenarios (22 Total):**
  - **[uc_import_process_export_e2e.feature](../../../tests/features/e2e/uc_import_process_export_e2e.feature) (9 Scenarios):**
    1. `End-to-end Import local files, folders, URLs, and crawls, Process on disk, and Export to NotebookLM` — *Given* minimal `config.json` + active NotebookLM auth; *When* importing local files/dirs/URLs/crawls, processing onto isolated disk, and choosing NotebookLM; *Then* 100% of items are accounted for under `notebooks/<notebook_slug>/`, uploaded, and confirmed in status bar.
    2. `End-to-end Import browser bookmarks via checklist, Process on disk, and Export keeping files on disk only` — *Given* minimal `config.json` + HTML/JSON bookmark export; *When* importing bookmarks with Select All/Deselect All/item toggles, processing, and choosing Keep on Disk Only; *Then* checked URLs persist under `notebooks/<notebook_slug>/` with zero remote uploads.
    3. `End-to-end Enforce strict per-notebook disk and state isolation when processing two notebooks before exporting later` — *Given* `Notebook A` and `Notebook B` processed to disk with zero remote targets; *When* later exporting `Notebook A` to NotebookLM and Obsidian; *Then* 100% of `Notebook A` exports from `notebooks/notebook_a/` with zero `Notebook B` files or state entries leaked.
    4. `End-to-end Import cloud folders, YouTube playlists, and podcast shows, Process transcripts, and Export to Obsidian` — *Given* minimal setup + [Google Drive](https://drive.google.com)/[Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)/[Dropbox](https://www.dropbox.com) folders and media/RSS URLs; *When* selecting items, processing transcripts/dedup, and exporting to Obsidian (with JIT vault prompt); *Then* outputs write cleanly to `notebooks/<notebook_slug>/` and `<vault>/<notebook_slug>/`.
    5. `End-to-end Discover Similar Resources, Process selections, and Export to multiple targets simultaneously` — *Given* minimal setup + active targets; *When* discovering similar resources, selecting via checklist, processing, and exporting to NotebookLM + Cloud Storage Backup (resolving JIT folder prompt); *Then* 100% process on disk, upload, and mirror to cloud backup.
    6. `End-to-end Import IMAP email with Just-In-Time credentials, Process attachments, and Export to AnythingLLM or LocalRAG` — *Given* unconfigured IMAP and target API; *When* entering IMAP JIT in Step 1, processing attachments in Step 2, and entering AnythingLLM/LocalRAG API JIT in Step 3; *Then* cleaned notes persist under `notebooks/<notebook_slug>/` and sync to target.
    7. `End-to-end Aggregate one or more existing NotebookLM notebooks with new files and links, Process on disk, and Export to a combined destination` — *Given* 1+ existing notebooks + external files/links; *When* selecting together in Step 1 (seeing unextractable warning), processing in Step 2, and exporting in Step 3; *Then* all extractable sources unify under isolated disk storage and export cleanly.
    8. `End-to-end Just-In-Time target authentication prompt during Step 3 Export after Import and Process` — *Given* unauthenticated remote target; *When* importing and processing locally then picking NotebookLM in Step 3; *Then* JIT auth prompts without losing any processed local files.
    9. `End-to-end Scheduled Auto-Update executes Import diff check, Process, and Export via OS Scheduler` — *Given* a registered Auto-Update Schedule in `UC-1`; *When* OS background schedule runs after upstream content change; *Then* changed sources re-import, re-process under `notebooks/<notebook_slug>/`, and re-export.
  - **[uc_compact_notebook_e2e.feature](../../../tests/features/e2e/uc_compact_notebook_e2e.feature) (4 Scenarios):**
    1. `End-to-end Dry-Run Compaction extracts existing notebook to disk and previews savings without mutating targets` — *Given* an existing remote notebook; *When* running Dry-Run Preview in `UC-2`; *Then* sources extract to disk, projected savings render, and remote/state remain unmutated.
    2. `End-to-end Compact an existing notebook by replacing original resources in-place with user confirmation and local backup` — *Given* an oversized notebook with extractable + unextractable sources; *When* confirming Replace Original Notebook Resources In-Place; *Then* timestamped backup writes first, extractable sources re-pack and replace, unextractable items stay untouched, and optional disk/cloud exports succeed.
    3. `End-to-end Compact an existing notebook into a brand-new NotebookLM notebook with unextractable-source warning` — *Given* extractable + unextractable sources; *When* choosing Create New Compacted Notebook and acknowledging unextractable warning; *Then* compacted bundles upload to the new notebook leaving the original untouched.
    4. `End-to-end Content Loss Guardrail blocks destructive compaction unless explicitly confirmed` — *Given* pruning rules dropping unique entities; *When* compacting without force-prune confirmation; *Then* guardrail blocks mutation and explains entities at risk.
  - **[uc_merge_notebooks_e2e.feature](../../../tests/features/e2e/uc_merge_notebooks_e2e.feature) (3 Scenarios):**
    1. `End-to-end Merge multiple existing source notebooks into a newly created destination notebook` — *Given* 2+ existing notebooks; *When* selecting, reviewing unextractable warning, naming new destination, and running Merge; *Then* extractable sources deduplicate on disk and upload leaving originals intact.
    2. `End-to-end Merge notebooks into an existing destination notebook requiring explicit overwrite confirmation` — *Given* 2 source notebooks + colliding destination; *When* confirming overwrite prompt; *Then* sources consolidate cleanly into the existing destination.
    3. `End-to-end Merge notebooks and export simultaneously to Obsidian Vault and Cloud Storage Backup` — *Given* 2 overlapping notebooks; *When* merging with Obsidian + Cloud Backup outputs; *Then* overlapping content deduplicates on disk, uploads, formats into Obsidian vault, and mirrors to cloud.
  - **[uc_settings_tools_e2e.feature](../../../tests/features/e2e/uc_settings_tools_e2e.feature) (6 Scenarios):**
    1. `Launch standalone native desktop window by default and auto-prompt Setup when config.json is missing or incomplete` — *Given* missing/incomplete `config.json` + `flet-desktop` + display; *When* launching `notebookbridge-gui`; *Then* native desktop window opens directly on Setup & Preferences without browser chrome.
    2. `Complete minimal global setup step-by-step without mandatory email and land directly on Import, Process, and Export on next launch` — *Given* Setup & Preferences; *When* configuring writable folders, optional blank Profile Name/Anonymous profile, and default export target without email; *Then* `config.json` persists completion and next launch opens directly on `UC-1`.
    3. `Warn user about impact before completing or leaving setup prematurely` — *Given* incomplete storage config; *When* clicking Complete Setup or navigating away early; *Then* confirmation dialog explains impact before proceeding.
    4. `Edit preferences, switch active profile via sidebar footer badge, or Delete and Recreate setup preserving state.json by default` — *Given* completed `config.json` + existing `state.json`; *When* switching profiles or confirming Delete & Recreate Setup; *Then* `config.json` resets and restarts setup while preserving `state.json` and `notebooks/`.
    5. `Inspect live activity log, launch WebDashboard, run preflight checks, and export scrubbed bug report from Settings and Tools` — *Given* `Settings & Tools` menu; *When* opening Activity Log & Metrics or Diagnostics & Bug Report; *Then* logs, `WebDashboard`, health checks, diagnostic ZIP, and bug reports execute outside primary sidebar.
    6. `Fall back to web mode only on headless environments or explicit --web flag` — *Given* headless display or `--web`; *When* launching `notebookbridge gui`; *Then* web fallback launches cleanly while desktop displays remain native windows.

---

## 3. Technical Plan & Architecture

All Python modules follow `modern-python` conventions ([uv](https://docs.astral.sh/uv/), Python 3.11+, strict [ty](https://docs.astral.sh/ty/) typing, [Ruff](https://docs.astral.sh/ruff/) lint/format, `src/notebookbridge/` layout, and 100% `@scenario` [pytest-bdd](https://pytest-bdd.readthedocs.io) compliance).

```mermaid
flowchart TB
    subgraph Entrypoints["Desktop & CLI Entrypoints"]
        CLI["notebookbridge CLI (cli/__init__.py)"]
        GUI["notebookbridge-gui (flet-desktop FLET_APP default)"]
    end

    subgraph GUIShell["Use-Case GUI Shell (gui/)"]
        Rail["Persistent NavigationRail: UC-1, UC-2, UC-3 + Profile Badge"]
        UC1Pipe["UC-1 Pipeline: Step 1 Import -> Step 2 Process -> Step 3 Export (+ JIT)"]
        Menu["Settings and Tools Menu: ST-1 Setup, ST-2 Activity, ST-3 Diagnostics"]
        ConfigMgr["AppConfigStore (config.json) + SetupWizardController"]
        Session["GuiWorkspaceState (Per-Notebook NotebookWorkspaceSession)"]
        StatusBar["Unified Bottom Status and Activity Bar + Guide Button"]
    end

    subgraph CoreServices["Shared Application & Domain Services"]
        PathSlug["sanitize_notebook_slug + NotebookPathLayout"]
        Ingest["PipelineCoordinator.run_background_task + BookmarkChecklist"]
        Compact["SingleNotebookCompactionEngine (Replace vs New + Unextractable Warn)"]
        Merge["MultiNotebookConsolidationEngine (2+ Notebooks + Collision Guard)"]
        Export["LocalNotebookExporter + ObsidianExporter + TargetProvider"]
        State["AtomicJsonStateRepository (notebooks/<slug>/state.json)"]
    end

    CLI --> CoreServices
    CLI --> ConfigMgr
    GUI --> Rail
    GUI --> Menu
    Rail --> UC1Pipe
    UC1Pipe --> Session
    Menu --> ConfigMgr
    Session --> PathSlug
    UC1Pipe --> Ingest
    Session --> Compact
    Session --> Merge
    Ingest --> Export
    Compact --> Export
    Merge --> Export
    Export --> State
    PathSlug --> State
```

### 3.1 Standalone `flet-desktop` Packaging & Cross-OS CI Checks (32.1)
1. **Dependencies ([pyproject.toml](../../../pyproject.toml) + [uv.lock](../../../uv.lock)):**
   - Run `uv add "flet-desktop>=1.1.4"` (matching `flet>=1.1.4` and `flet-web>=1.1.4` lower-bound style) and `uv sync --all-groups`.
2. **PyInstaller Spec ([packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)):**
   - Use `collect_all("flet_desktop")` alongside existing `flet` and `flet_web` hooks:
     ```python
     flet_desktop_datas, flet_desktop_binaries, flet_desktop_hidden = collect_all("flet_desktop")
     ```
     Pass `binaries=flet_desktop_binaries`, `datas=flet_datas + flet_web_datas + flet_desktop_datas`, and append `flet_desktop_hidden` + `"flet_desktop"`, `"notebookbridge.gui.config"`, `"notebookbridge.gui.views"`, `"notebookbridge.gui.views.import_export"`, `"notebookbridge.gui.views.compact_notebook"`, `"notebookbridge.gui.views.merge_notebooks"`, and `"notebookbridge.gui.views.settings_tools"` to `hiddenimports`.
   - Remove `notebookbridge.gui.workspaces.audio_studio` from `hiddenimports` in Wave 3 once legacy 6-workspace test migration retires `audio_studio.py`.
3. **Desktop Launch & Bounded Native Smoke Contract ([src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)):**
   - Keep `run_universal_app(desktop=True, web=False, desktop_smoke_timeout: float | None = None, ...)` dispatching `ft.AppView.FLET_APP` by default whenever a desktop display is available and `flet_desktop` is importable.
   - Add `--desktop-smoke-timeout <seconds: float>` to the `gui` subcommand: when provided, `run_universal_app` launches `ft.AppView.FLET_APP`, records successful page mount, schedules a daemon timer/async task to close the page/window after `<seconds>`, and exits cleanly with status `0` (or non-zero on window launch error).
   - Keep existing `--smoke-check` for fast offline icon/import verification, and require `--web` for headless/WSL fallback or [Playwright](https://playwright.dev) E2E testing.
4. **CI Desktop Verification ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml)):**
   - In `package-smoke`:
     - On `ubuntu-latest`: run `xvfb-run -a ./dist/notebookbridge gui --desktop-smoke-timeout 2.0` (native X11 `FLET_APP` startup/teardown) and `./dist/notebookbridge gui --web --smoke-check` (headless fallback check).
     - On `windows-latest`: run `./dist/notebookbridge.exe --help`, `./dist/notebookbridge.exe gui --desktop-smoke-timeout 2.0`, and `./dist/notebookbridge.exe gui --web --smoke-check`.
     - Keep `macos-ci` decoupled (`workflow_dispatch`, `continue-on-error: true`) exercising the updated macOS bundle smoke.

### 3.2 Use-Case Navigation Shell, Async Background Scans & GUI `Audio Studio` Removal (32.1, 32.2)
1. **Non-Breaking `UseCaseDestination` Enum & Legacy `WorkspaceName` Preservation:**
   - Preserve `WorkspaceName` intact in [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) as a deprecated enum during Wave 2 so existing Wave 1/Wave 2 tests (`test_gui_state_pipeline.py`, `test_affinity_docs_semver_mermaid.py`) continue passing until Wave 3 completes migration.
   - Introduce `UseCaseDestination(StrEnum)` with values `"Import, Process & Export"`, `"Compact a Notebook"`, `"Merge Notebooks"`, and `"Settings & Tools"`.
   - Update `NotebookBridgeUniversalApp.navigate_to_view(view_name: UseCaseDestination | WorkspaceName | str)` to accept both canonical use-case destinations and legacy workspace/alias names.
   - Retire `AudioStudioWorkspace` from the active sidebar in Wave 2 while keeping `src/notebookbridge/gui/workspaces/audio_studio.py` importable until Wave 3 finishes migrating legacy 6-workspace tests (retaining `AudioStudioService`, `AudioDownloaderService`, and `CitationVerificationService` permanently in `src/notebookbridge/services/`).
2. **Persistent Sidebar + Progressive Step Cards + Unified Status Bar:**
   - Desktop shell uses a persistent `ft.NavigationRail` displaying:
     - **Import, Process & Export** (`UC-1`)
     - **Compact a Notebook** (`UC-2`)
     - **Merge Notebooks** (`UC-3`)
   - Sidebar footer renders an **Active Profile Badge** (`"Anonymous Local"` when `profile_name` is blank, or configured `profile_name` + default target) and a **`Settings & Tools`** menu button opening `Setup & Preferences` (`ST-1`), `Activity Log & Metrics` (`ST-2`, including [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` launcher), and `Diagnostics & Bug Report` (`ST-3`).
   - **`UC-1` Progressive 3-Step Pipeline Card Layout:**
     - **Step 1 (Import):** Source tabs/chips (`Files & Folders`, `Web URLs & Crawls`, `Browser Bookmarks`, `Cloud Drives`, `YouTube & Podcasts`, `IMAP Email`, `Discover Similar`, `Existing Notebooks`) + bookmark checklist preview.
     - **Step 2 (Process):** Cleaning/dedup/bundle-word-cap options, dry-run diff preview, and `Process to Local Disk` persisting under `notebooks/<notebook_slug>/`.
     - **Step 3 (Export):** Multi-select destinations (`Keep on Disk Only`, `Google NotebookLM`, `Obsidian / Logseq Vault`, `AnythingLLM / LocalRAG`, `Cloud Storage Backup`) + `Auto-Update Schedule` (`OSSchedulerAdapter`) + JIT auth/API-key/folder prompts triggered only when selected targets lack configuration.
   - **Async Background Scans (`Pre-Mortem` Finding 6 Hardening):** Local directory scans (`load_candidate_sources_from_path`), bookmark file parsing, and web/cloud discoveries in `UC-1` MUST dispatch asynchronously via `PipelineCoordinator.run_background_task` with progress callbacks updating the **Unified Bottom Status & Activity Bar**, preventing Flet UI-thread freezes.
   - **Unified Bottom Status & Activity Bar:** One persistent bottom bar displaying active notebook slug, progress bar, stage status, PII-scrubbed error banner trigger, and contextual `[? Guide]` button.

### 3.3 Per-Notebook Disk, Obsidian, State Isolation & Migration (32.2)
1. **Cross-OS Path Sanitizer & `NotebookPathLayout` ([src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)):**
   - `sanitize_notebook_slug(name: str) -> str`: Pure helper returning an ASCII-normalized, lowercase, Windows/POSIX-safe slug (`_` replacing `[\\/:*?"<>|\s]+`, collapsed `_`, stripped leading/trailing `.`/`_`, `nb_` prefix for Windows reserved device names `CON`/`PRN`/`AUX`/`NUL`/`COM1`–`COM9`/`LPT1`–`LPT9`, fallback `"default_notebook"` if empty).
   - `resolve_notebook_dir(root_dir: Path | str, notebook_name: str) -> Path`: Resolves `<root_dir>/notebooks/<sanitize_notebook_slug(notebook_name)>/` and verifies `resolved.is_relative_to(root_path)`, raising `ValidationError` on traversal attempts.
   - `NotebookPathLayout` dataclass (`notebook_slug: str`, `workspace_dir: Path`, `notebook_dir: Path`, `state_file: Path`, `vault_dir: Path | None = None`) providing canonical paths shared by CLI and GUI.
2. **Backward-Compatible Isolated Exporters & State Migration:**
   - `LocalNotebookExporter.extract_notebook_sources(..., isolate_notebook_dir: bool = False)`: Preserves flat `output_dir` when `isolate_notebook_dir=False` (existing test compatibility), while workspace/GUI/CLI parity flows pass `isolate_notebook_dir=True` to write into `<output_dir>/notebooks/<notebook_slug>/`.
   - `ObsidianExporter.export_vault(..., notebook_name: str | None = None)`: Preserves flat `vault_dir` when `notebook_name is None` (existing test compatibility), and writes under `<vault_dir>/<sanitize_notebook_slug(notebook_name)>/` (including `_Vault_Index.md`) whenever `notebook_name` is supplied.
   - **Legacy `state.json` Upgrade/Fallback:** When resolving `<state_dir>/notebooks/<notebook_slug>/state.json` for the first time, if that file does not exist and legacy `<state_dir>/state.json` exists, non-destructively seed the per-notebook state file (leaving legacy `<state_dir>/state.json` untouched). Explicit CLI `--state-file` overrides continue reading/writing the exact specified file.
3. **Partitioned GUI Memory with Backward-Compatible Property Shims ([src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py)):**
   - Define `NotebookWorkspaceSession` dataclass (`notebook_slug: str`, `candidate_sources: list[dict[str, Any]]`, `extracted_documents: list[SourceDocument]`, `consolidated_bundles: list[ConsolidatedSource]`, `ingestion_state: IngestionState`, `last_compaction_result: Any = None`) stored in `GuiWorkspaceState.sessions: dict[str, NotebookWorkspaceSession]`.
   - Implement `@property` getters and setters on `GuiWorkspaceState` for `candidate_sources`, `extracted_documents`, `consolidated_bundles`, and `ingestion_state` delegating to `self.active_session` (`self.sessions[self.active_notebook_slug]`), guaranteeing zero `AttributeError` across existing callers while isolating notebooks completely.

### 3.4 Compaction Replacement vs. New Notebook & Unextractable Guardrails (32.2)
1. **Explicit `CompactionTargetMode`:**
   - `REPLACE_IN_PLACE`: Requires explicit confirmation (`confirm_replace=True`) in GUI/CLI; executes Phase 0 timestamped local backup under `<workspace_dir>/archives/<notebook_slug>_<timestamp>/`; uploads compacted bundles; deletes obsolete *extractable* remote IDs while leaving unextractable items untouched.
   - `CREATE_NEW_NOTEBOOK`: Generates or accepts `new_notebook_name` (default `<original_name> (Compacted YYYY-MM-DD)` via `validate_merge_destination_name`), leaves original notebook intact, and **always surfaces an explicit warning listing every `skipped_unextractable` source** remaining only in the original notebook.
2. **Merge Unextractable Warning (`UC-3`):**
   - `MultiNotebookConsolidationEngine` aggregates `skipped_unextractable` entries across all input notebooks, surfaces a warning before upload, and enforces destination collision checks (`allow_overwrite` confirmation) before overwriting an existing destination notebook.

### 3.5 Minimal `config.json`, Just-In-Time Setup and Bookmark Checklist (32.3)
1. **`AppConfig` Schema & Atomic Persistence (`src/notebookbridge/gui/config.py`):**
   - Path resolved via `NOTEBOOKBRIDGE_CONFIG_PATH` env var or `~/.notebookbridge/config.json`.
   - Fields: `schema_version: int = 1`, `setup_completed: bool = False`, `profile_name: str = ""` (blank -> anonymous local profile), `workspace_dir: str`, `state_dir: str`, `downloads_dir: str`, `default_export_target: str = "disk_only"`, `obsidian_vault_dir: str = ""` *(JIT)*, `cloud_backup_dir: str = ""` *(JIT)*, `target_endpoint: str = ""` *(JIT)*, `primary_email: str = ""` *(optional, never required upfront)*.
   - Atomic write via temp-file + `os.fsync` + retry replacement.
2. **Decoupled Anonymous Profile Handling (`wizard.py`, `state.py`):**
   - Update `SetupWizardController` so `self.name = ""` by default (no `"User"` coercion) and `_validate_credentials()` skips `EMAIL_REGEX` validation when `self.primary_email` is empty.
   - Update `WizardConfiguration.profile: GatedRegistrationProfile | None = None` so minimal/anonymous setup leaves `active_profile = None` (displaying `AppConfig.profile_name or "Anonymous Local"` in the sidebar badge) without violating `GatedRegistrationProfile`'s email invariant for gated scrapers.
3. **Startup Routing, Warnings, Non-Destructive Reset & Collapsed Advanced:**
   - Launch opens `UC-1` directly if `config.json` has `setup_completed=True` and writable storage folders; otherwise opens `Setup & Preferences` (`ST-1`).
   - Incomplete `Complete Setup` or premature exit displays a plain-English impact warning requiring confirmation before leaving.
   - `Delete & Recreate Setup` resets `config.json` (`setup_completed=False`) while preserving `state.json` and `notebooks/`.
   - Team Encrypted Vault, RBAC roles, and Preset Virality Sharing live inside a collapsed `ft.ExpansionTile(initially_expanded=False)` under `Advanced`, and all controls carry plain-English labels + `?` tooltips.
4. **Typed Folder & Item Bookmark Checklist ([src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)):**
   - Define:
     ```python
     @dataclass
     class BookmarkSelectionItem:
         id: str
         url: str
         title: str
         folder: str
         selected: bool = True
     ```
   - Add folder-grouped checklist helpers (`load_bookmark_checklist`, `select_all_bookmarks`, `deselect_all_bookmarks`, `toggle_folder`, `toggle_bookmark`, `get_selected_bookmarks`) dispatched cleanly via `PipelineCoordinator.run_background_task` for large files.

### 3.6 Full CLI Parity (`setup`, `recommend`, `merge`, `backup`, `consolidate` Chaining) (32.4)
All new CLI handlers in [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) MUST emit **ASCII-only** stdout/stderr messages (`[OK]`, `[ERROR]`, `->`) for Windows `cp1252` parity:
1. **`notebookbridge setup`:** `--show`, `--zero-pii`, `--profile-name`, `--workspace-dir`, `--state-dir`, `--downloads-dir`, `--default-target`, `--reset` (non-destructive: resets `config.json`, preserves `state.json` and `notebooks/`).
2. **`notebookbridge consolidate` Chaining & Missing-File Guard (`TD-005`):** Return exit code `1` with stderr error if `--source-file` or `--bookmarks` is missing on disk; add `--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`, and `--replace-in-place` / `--new-notebook` / `--confirm` with `--compact`.
3. **`notebookbridge recommend`:** `--topic`, `--source-file`, `--seed-url`, `--max-results`, `--json` invoking `ResourceRecommendationEngine` + `WebResourceDiscoveryService`.
4. **`notebookbridge merge`:** `--source` (2+ required), `--dest`, `--allow-overwrite`, `--to-disk`, `--to-obsidian`, `--dry-run` with unextractable warnings and collision guard.
5. **`notebookbridge backup`:** `--notebook`, `--source-dir` / `--source-file`, `--backup-dir`, `--to-obsidian` enforcing `notebooks/<notebook_slug>/` isolation.

### 3.7 Documentation Architecture, Separate Use-Case Guides, `HelpLinker` & `smart-docs` Updates (32.5)
1. **Separate Diagrammed Guides:** [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) and [docs/USE_CASES_CLI.md](../../USE_CASES_CLI.md) document `UC-1`–`UC-3` and `ST-1`–`ST-3` with [Mermaid](https://mermaid.js.org) flow/sequence diagrams, parameter tables, and Tier 1 E2E `.feature` links.
2. **Wave 1 vs. Wave 3 Documentation Parity (`test_affinity_docs_semver_mermaid.py` Guard):**
   - In **Wave 1** (when `setup`, `recommend`, `merge`, `backup` join `COMMAND_HANDLERS`): update [docs/USER_GUIDE.md](../../USER_GUIDE.md) and [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) subcommand assertion (`9` -> `13`) so Wave 1 passes `./scripts/validate_all.sh` immediately.
   - In **Wave 3**: slim root [README.md](../../../README.md) into a concise landing page linking into `docs/`, update [docs/QUICKSTART_GUI.md](../../QUICKSTART_GUI.md), [docs/QUICKSTART_CLI.md](../../QUICKSTART_CLI.md), and migrate `test_affinity_docs_semver_mermaid.py` workspace assertions to `UseCaseDestination`.
3. **`HelpLinker` Multi-Document Routing Contract ([src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)):**
   - Add `HelpTopic` members `UC1_IMPORT_EXPORT`, `UC2_COMPACT`, `UC3_MERGE`, `SETTINGS_TOOLS`.
   - Extend `HelpLinker.TOPIC_TARGETS` to map topics to `(document_filename, anchor_slug)` tuples (legacy topics -> `USER_GUIDE.md`; Cap 32 topics -> `USE_CASES_GUI.md`), keeping `get_documentation_url()` and `get_help_markdown()` backward compatible.
4. **Architecture Views (`smart-docs`):** Immediately upon Goldfish approval of this spec, update C4 (`1`–`3`) and 4+1 (`4`–`8`) views under [docs/architecture/](../../architecture/README.md) tagging unimplemented Cap 32 components `[Planned]`, and validate via `validate-mermaid` + `verify_docs_integrity.py`.

---

## 4. Alternatives Considered

1. **Keep the 6-workspace layout and rename tabs only:** *Rejected by author:* Forces users across 4 technical workspaces for one **Import → Process → Export** flow and mixes diagnostics with primary tasks.
2. **Store all notebooks in one flat `state.json` and `extracted_sources/` directory:** *Rejected by author:* Causes cross-notebook file leakage and `_Vault_Index.md` overwrites when staging multiple notebooks before exporting.
3. **Require email registration on first launch with `"User"` default profile:** *Rejected by author:* Blocks local, [Obsidian](https://obsidian.md), and cookie-auth users and encourages dummy PII entry.

---

## 5. Detailed Implementation Plan

### Wave 1 — Foundation, Packaging, Isolation & Minimal Config (`32.1`, `32.3` core, `32.4`)
- [pyproject.toml](../../../pyproject.toml) & [uv.lock](../../../uv.lock): Run `uv add "flet-desktop>=1.1.4"` and `uv sync --all-groups`.
- [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec): Add `collect_all("flet_desktop")` (`flet_desktop_datas`, `flet_desktop_binaries`, `flet_desktop_hidden`), set `binaries=flet_desktop_binaries`, append `flet_desktop_datas` to `datas`, and register `"flet_desktop"`, `"notebookbridge.gui.config"`, and `notebookbridge.gui.views.*` in `hiddenimports` (retaining `audio_studio` until Wave 3 legacy test cleanup).
- [.github/workflows/ci.yml](../../../.github/workflows/ci.yml): Update `package-smoke` to run `xvfb-run -a ./dist/notebookbridge gui --desktop-smoke-timeout 2.0` + `./dist/notebookbridge gui --web --smoke-check` on Linux and `./dist/notebookbridge.exe gui --desktop-smoke-timeout 2.0` + `./dist/notebookbridge.exe gui --web --smoke-check` on Windows.
- [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py): Add `sanitize_notebook_slug`, `resolve_notebook_dir`, and `NotebookPathLayout`.
- `src/notebookbridge/gui/config.py` *(new)*: Implement `AppConfig` and atomic `AppConfigStore` (`~/.notebookbridge/config.json`, `NOTEBOOKBRIDGE_CONFIG_PATH`).
- [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py) & [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py): Remove `"User"` default and mandatory email gate (`WizardConfiguration.profile: GatedRegistrationProfile | None = None`); add `BookmarkSelectionItem` + folder/item checklist helpers.
- [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py), [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py), [src/notebookbridge/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py): Add `isolate_notebook_dir: bool = False` on `LocalNotebookExporter`, `notebook_name: str | None = None` on `ObsidianExporter.export_vault`, `CompactionTargetMode`, confirmation enforcement, and explicit `skipped_unextractable` warnings.
- [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py): Implement `--desktop-smoke-timeout`, `setup`, `recommend`, `merge`, `backup`, chained `consolidate` flags, `TD-005` non-zero missing-input guard, and ASCII-only stdout.
- [docs/USER_GUIDE.md](../../USER_GUIDE.md) & [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py): Document the 4 new CLI commands and update the subcommand count check (`9` -> `13`) so Wave 1 passes `./scripts/validate_all.sh`.
- Bind `standalone_flet_desktop_launch.feature` and `cli_use_case_parity.feature` under [tests/step_defs/packaging_ci/](../../../tests/step_defs/packaging_ci/README.md) and [tests/step_defs/core_domain/](../../../tests/step_defs/core_domain/README.md).

### Wave 2 — 3-Use-Case Desktop GUI Shell & `Settings & Tools` (`32.1` GUI removal, `32.2`, `32.3` UI)
- [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py): Add `UseCaseDestination(StrEnum)` and `NotebookWorkspaceSession` with backward-compatible `@property` shims (`candidate_sources`, `extracted_documents`, `consolidated_bundles`, `ingestion_state`) and non-destructive legacy `state.json` fallback/seeding; retain deprecated `WorkspaceName` until Wave 3.
- `src/notebookbridge/gui/views/` *(new package)*:
  - `src/notebookbridge/gui/views/__init__.py`
  - `src/notebookbridge/gui/views/import_export.py` (`UC-1` 3-step pipeline + bookmark checklist + JIT prompts + async `PipelineCoordinator.run_background_task` scans + OS schedule)
  - `src/notebookbridge/gui/views/compact_notebook.py` (`UC-2` dry-run preview + confirmed replace-in-place vs. create-new with unextractable warnings)
  - `src/notebookbridge/gui/views/merge_notebooks.py` (`UC-3` 2+ notebook selection + unextractable warning + overwrite confirmation)
  - `src/notebookbridge/gui/views/settings_tools.py` (`ST-1` minimal setup + warnings + Delete & Recreate + collapsed Advanced, `ST-2` Activity Log + `WebDashboard`, `ST-3` Diagnostics + Bug Report)
- [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py): Wire persistent `NavigationRail` (`UC-1`–`UC-3`), `Settings & Tools` menu, active-profile footer badge, conditional first-run setup, unified bottom Status & Activity Bar with `[? Guide]`, async background scans, native `FLET_APP` default (`--web` fallback only when headless/explicit), and remove `AudioStudioWorkspace` from sidebar navigation (keeping `audio_studio.py` importable until Wave 3).
- Bind `use_case_gui_shell_layout.feature` and `jit_setup_wizard_and_bookmarks.feature` under [tests/step_defs/setup_presets/](../../../tests/step_defs/setup_presets/README.md).

### Wave 3 — Tier 1 Full-Flow E2E, Legacy GUI Test Migration & Slim `README.md` (`32.5`, `32.6`)
- Bind all 4 Tier 1 E2E `.feature` files (`uc_import_process_export_e2e.feature`, `uc_compact_notebook_e2e.feature`, `uc_merge_notebooks_e2e.feature`, `uc_settings_tools_e2e.feature`) under [tests/step_defs/e2e/](../../../tests/step_defs/e2e/README.md) plus rendered [Playwright](https://playwright.dev) checks in [tests/e2e/gui/](../../../tests/e2e/gui/README.md).
- Migrate paired legacy 6-workspace `.feature` and `test_*.py` suites (`gui_6workspace_web_dashboard`, `gui_state_pipeline`, `gui_control_tree_e2e_matrix`, `gui_production_parity_ux`, `gui_studio_monitor_diagnostics`, `gui_playwright_browser_e2e`, `bdd_compliance_cross_platform_gui_e2e`, `test_gui_full_matrix_e2e.py`, `test_gui_viewport_sweep_e2e.py`, `flet_helpers.py`), then retire `audio_studio.py` from [src/notebookbridge/gui/workspaces/__init__.py](../../../src/notebookbridge/gui/workspaces/__init__.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec).
- Slim [README.md](../../../README.md), update [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/QUICKSTART_GUI.md](../../QUICKSTART_GUI.md), [docs/QUICKSTART_CLI.md](../../QUICKSTART_CLI.md), extend [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) multi-doc routing, update [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py), and bind `use_case_docs_and_diagrams.feature`.
- Refresh C4 + 4+1 [docs/architecture/](../../architecture/README.md) post-implementation via `smart-docs` and resolve `TD-005` in [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md).
