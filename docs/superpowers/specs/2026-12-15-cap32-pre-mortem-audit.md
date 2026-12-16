# Capability 32 Stage B Pre-Mortem Fragility Audit

**Capability:** Capability 32 — Use-Case-Driven Standalone Desktop GUI, Just-In-Time Setup & Full CLI Parity ([ADR 16](../../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md))
**Scope:** Pre-feature fragility gate across touched and dependent modules in [src/notebookbridge/](../../../src/notebookbridge/), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), [pyproject.toml](../../../pyproject.toml), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), and [tests/](../../../tests/README.md).
**Date:** 2026-12-15

## Table of Contents

- [Audited Target & Dependent Modules](#audited-target--dependent-modules)
- [Critical & High Fragility Findings (Hardened in EGM Spec)](#critical--high-fragility-findings-hardened-in-egm-spec)
- [Medium & Low Findings (Deferred to Tech Debt Register)](#medium--low-findings-deferred-to-tech-debt-register)

## Audited Target & Dependent Modules

- [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
- [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py)
- [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py)
- [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)
- [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py)
- [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)
- [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)
- [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)
- [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)
- [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py)
- [src/notebookbridge/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py)
- [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py)
- [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)
- [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)
- [pyproject.toml](../../../pyproject.toml)
- [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)

## Critical & High Fragility Findings (Hardened in EGM Spec)

### 1. [CRITICAL] Missing `flet-desktop` Dependency, PyInstaller Assets, and Native Window CI Verification
- **Observed Code State:** [pyproject.toml](../../../pyproject.toml) declares `flet>=1.1.4` and `flet-web>=1.1.4` without `flet-desktop==1.1.4`. [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) falls back to `web = True` when `importlib.util.find_spec("flet_desktop") is None`. [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) collects data files only for `flet` and `flet_web`, omits `flet_desktop` binaries/data, and still lists `notebookbridge.gui.workspaces.audio_studio` in `hiddenimports`. [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) `package-smoke` runs only `gui --smoke-check` (never launching `ft.AppView.FLET_APP` or headless `--web` fallback).
- **Failure Mode:** Packaged executables and `notebookbridge-gui` silently open a browser tab or fail at runtime with missing Flutter client assets.
- **Required Spec Hardening:** Add `flet-desktop==1.1.4` in [pyproject.toml](../../../pyproject.toml) + [uv.lock](../../../uv.lock); update [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) via [PyInstaller](https://pyinstaller.org) `collect_all("flet_desktop")` / `collect_data_files("flet_desktop")` + `collect_dynamic_libs("flet_desktop")` and drop `audio_studio` from `hiddenimports`; add native window startup/teardown smoke on Windows and `xvfb-run` Linux + `--web` headless fallback checks in [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (`32.1`).

### 2. [CRITICAL] Cross-Notebook Disk, [Obsidian](https://obsidian.md) Vault, `state.json`, and GUI Memory Leakage
- **Observed Code State:** `LocalNotebookExporter.extract_notebook_sources` in [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) writes directly to `output_dir / "<doc>.md"` without a `notebooks/<notebook_slug>/` subfolder. `ObsidianExporter.export_vault` in [obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) writes `_Vault_Index.md` and notes flat into `vault_dir` when invoked directly. `GuiWorkspaceState` in [state.py](../../../src/notebookbridge/gui/state.py) stores a single shared `candidate_sources`, `extracted_documents`, `consolidated_bundles`, and `state_dir / "state.json"`, so switching `active_notebook` leaks Notebook A's documents/state into Notebook B exports.
- **Failure Mode:** Processing two notebooks locally before exporting later co-mingles extracted files, overwrites `_Vault_Index.md`, and uploads Notebook B sources into Notebook A. Windows reserved filenames (`CON`, `NUL`, `COM1`) or trailing dots/spaces in notebook titles also crash NTFS path creation.
- **Required Spec Hardening:** Define canonical `sanitize_notebook_slug(name: str) -> str` (POSIX + Windows reserved-name/traversal safe); partition `GuiWorkspaceState` by notebook slug (`NotebookWorkspaceSession`); isolate disk artifacts under `<workspace>/notebooks/<notebook_slug>/`, `<vault>/<notebook_slug>/`, and `<state_dir>/notebooks/<notebook_slug>/state.json` (`32.2`).

### 3. [CRITICAL] Hard Mandatory Email Gate & Missing Persistent `config.json` Lifecycle
- **Observed Code State:** `SetupWizardController` in [wizard.py](../../../src/notebookbridge/gui/wizard.py) defaults `name = "User"` and hard-blocks in `_validate_credentials()` when `primary_email` is empty. `GatedRegistrationProfile` in [models.py](../../../src/notebookbridge/domain/models.py) validates `EMAIL_REGEX` unconditionally on construction. [setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) has no persistent `config.json`, no conditional launch prompt, no incomplete-setup/exit impact warnings, and no non-destructive Delete & Recreate action.
- **Failure Mode:** Non-technical local/Obsidian/cookie-auth users are blocked at onboarding unless they enter or fabricate an email address, and closing the app loses folder/target choices.
- **Required Spec Hardening:** Introduce `AppConfig` persisted atomically to `~/.notebookbridge/config.json` (overridable via `NOTEBOOKBRIDGE_CONFIG_PATH`) decoupled from `GatedRegistrationProfile` (email remains optional / JIT); default `profile_name = ""` (rendering as anonymous local profile); prompt setup on launch only when `setup_completed` is false or configured folders are non-writable; add explicit impact warnings on incomplete `Complete Setup` or premature exit; provide non-destructive `Delete & Recreate Setup` preserving `state.json` and `notebooks/` (`32.3`).

### 4. [HIGH] Silent In-Place Mutation & Unextractable Source Loss in Compaction & Merge
- **Observed Code State:** `SingleNotebookCompactionEngine.compact_live_notebook` in [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) unconditionally targets the original `notebook_id` and deletes `obsolete_ids` in-place without a user mode choice (`REPLACE_IN_PLACE` vs. `CREATE_NEW_NOTEBOOK`) or confirmation dialog. Neither `compact_live_notebook` nor `MultiNotebookConsolidationEngine` in [notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py) surfaces a prominent GUI/CLI warning listing `skipped_unextractable` items when creating a new notebook.
- **Failure Mode:** Users running compaction or merge can unexpectedly overwrite original remote sources or assume unextractable sources (audio overviews, locked PDFs, YouTube imports) were copied into the new compacted notebook.
- **Required Spec Hardening:** Add explicit `CompactionTargetMode` (`REPLACE_IN_PLACE` vs. `CREATE_NEW_NOTEBOOK`), require confirmation + local backup before `REPLACE_IN_PLACE`, and always render a clear warning listing every unextractable item remaining only in the source notebook(s) (`32.2`, `32.4`).

### 5. [HIGH] Legacy 6-Workspace Coupling, `AudioStudioWorkspace` Removal & Docs/HelpLinker Breakage
- **Observed Code State:** `WorkspaceName` in [state.py](../../../src/notebookbridge/gui/state.py), `NotebookBridgeUniversalApp` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py), [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py), and 10+ GUI test modules assert the 6-workspace layout including `Audio Studio`. [help_linker.py](../../../src/notebookbridge/gui/help_linker.py) resolves anchors against [docs/USER_GUIDE.md](../../USER_GUIDE.md).
- **Failure Mode:** Removing `AudioStudioWorkspace` from the GUI navigation and slimming root [README.md](../../../README.md) breaks existing test assertions and `HelpLinker` anchors if not migrated atomically alongside the new shell.
- **Required Spec Hardening:** Keep domain/service audio modules (`AudioStudioService`, `AudioDownloaderService`, `CitationVerificationService`) intact for existing backend tests while retiring `AudioStudioWorkspace` from GUI navigation; migrate all legacy 6-workspace GUI tests (`test_gui_6workspace_*`, `test_gui_state_pipeline.py`, `test_gui_control_tree_e2e_matrix.py`, `test_gui_playwright_browser_e2e.py`, `test_gui_full_matrix_e2e.py`, `test_gui_viewport_sweep_e2e.py`, `test_affinity_docs_semver_mermaid.py`) and [help_linker.py](../../../src/notebookbridge/gui/help_linker.py) anchors in Wave 3 (`32.1`, `32.5`, `32.6`).

### 6. [HIGH] Missing Folder/Item Bookmark Checklist, Non-Recursive Blocking Scans & CLI Gaps
- **Observed Code State:** `BookmarkImporter` in [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py) returns flat dicts with heuristic folder detection and no tree/checkbox selection state (`Select All`, `Deselect All`, per-item toggle). `load_candidate_sources_from_path` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) iterates a single directory level synchronously. [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) lacks `setup`, `recommend`, `merge`, and `backup` verbs plus `--bookmarks`, `--to-disk`, `--to-obsidian`, and `--backup-dir` chaining on `consolidate`, and silently skips missing `--source-file` (`TD-005`).
- **Failure Mode:** Users cannot selectively import bookmark folders, large folder imports freeze the [Flet](https://flet.dev) UI thread, and CLI users lack parity with GUI workflows.
- **Required Spec Hardening:** Add structured `BookmarkSelectionItem` + folder-grouped checklist state with `Select All` / `Deselect All` / item toggles (`32.3`); run scans inside `PipelineCoordinator.run_background_task` (`32.2`); implement CLI `setup`, `recommend`, `merge`, `backup`, and chained `consolidate` flags returning explicit non-zero errors on missing input files (`32.4`).

## Medium & Low Findings (Deferred to Tech Debt Register)

The following non-blocking Medium/Low items were logged to [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md):

- **TD-023 (P2 / Medium):** `_replace_with_retry` in [atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py) uses blocking `time.sleep(delay)` instead of condition-based `threading.Event.wait`.
- **TD-024 (P2 / Medium):** `load_candidate_sources_from_path` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) is non-recursive (`path.iterdir()`) and re-instantiates `CompositeDocumentParser()` per call.
- **TD-025 (P3 / Low):** `ObsidianExporter.convert_wikilinks` in [obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) uses a broad `"See ..."` regex that can bracket unintended capitalized prose.
- **TD-026 (P3 / Low):** `GuiWorkspaceState.register_watchlist_entry` in [state.py](../../../src/notebookbridge/gui/state.py) stores `webhook_url` and `webhook_secret` only in memory, dropping them across `sync_state_dir` reloads.
