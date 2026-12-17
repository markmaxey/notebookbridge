# Pre-Mortem Delta: Capability 35 (Material 3 Visual System, Form Ergonomics & Thread-Safe Views)

**Scope:** Newly touched and dependent modules for Capability `35` not already audited in [2026-12-16-cap33-34-pre-mortem-audit.md](2026-12-16-cap33-34-pre-mortem-audit.md): [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py), [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), and affected shell/E2E tests under [tests/step_defs/setup_presets/](../../../tests/step_defs/setup_presets/) and [tests/e2e/gui/](../../../tests/e2e/gui/).
**Date:** 2026-12-16

## Table of Contents

- [Summary](#summary)
- [Post-Mortems](#post-mortems)
  - [1. Worker-Thread `page.update()` and Unsynchronized State Mutations Inside `asyncio.to_thread` Tasks](#1-worker-thread-pageupdate-and-unsynchronized-state-mutations-inside-asyncioto_thread-tasks)
  - [2. Promoting `Settings & Tools` and Consolidating Compaction Controls Breaking Cap 32 Test Suites](#2-promoting-settings--tools-and-consolidating-compaction-controls-breaking-cap-32-test-suites)
  - [3. Theme Switching, Hardcoded Light Colors, and Premature Safety Checkbox Resets](#3-theme-switching-hardcoded-light-colors-and-premature-safety-checkbox-resets)
  - [4. `Clear Staged` Undo Snapshot Races and Cross-Notebook `extracted_documents` Fallbacks](#4-clear-staged-undo-snapshot-races-and-cross-notebook-extracted_documents-fallbacks)
- [Themes and Recommendations](#themes-and-recommendations)

## Summary

This targeted Stage B delta audits **4** fragility scenarios introduced by Capability `35` (**1 Critical**, **2 High**, **1 Medium**). It complements [2026-12-16-cap33-34-pre-mortem-audit.md](2026-12-16-cap33-34-pre-mortem-audit.md) by covering [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py), theme parity, 5-destination navigation promotion, and existing Cap 32 test coupling. Additionally, previously deferred items `TD-028`, `TD-029`, and `TD-030` in [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md) are promoted into Capability `35` (`35.3`).

## Post-Mortems

### 1. Worker-Thread `page.update()` and Unsynchronized State Mutations Inside `asyncio.to_thread` Tasks

**Severity:** Critical
**Component:** [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`PipelineCoordinator.run_background_task`), [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py) (`refresh_live_notebooks`, `_on_refresh_clicked`), [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) (`refresh_notebooks`), [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (`_scan_files_worker`, `_crawl_web_worker`, `_on_extract_media_clicked`, `_on_scan_imap_clicked`, `_on_discover_resources_clicked`)
**Fragility type:** Cross-thread UI mutation & shared collection race condition

**What happened:**
When users clicked **Refresh Live Notebooks** or **Scan Path** while switching destinations in [Flet](https://flet.dev) `1.1.4`, intermittent session crashes or lost updates occurred because `PipelineCoordinator.run_background_task` executes `fn` inside `asyncio.to_thread(...)`, yet `CompactNotebookView.refresh_live_notebooks` mutated `notebook_dropdown.options`, `status_text.value`, and called `page.update()` from inside the worker thread while `ImportExportView` workers appended directly to `state.extracted_documents`.

**Hardening:**
- Require every background worker `fn` to perform pure I/O and return plain Python data/DTOs without touching any `ft.Control` or mutating live UI-bound lists.
- Perform all state merges, control updates, button re-enabling, and progress resets (`0.0`) strictly inside `on_complete` / `on_error` callbacks running on the Flet UI asyncio loop, guarded by `getattr(ctrl, "page", None) is not None`.
- Convert synchronous `MergeNotebooksView.refresh_notebooks()` and `SettingsToolsView.export_diagnostic_bundle()` triggers to use `PipelineCoordinator.run_background_task` with in-flight button locking.

---

### 2. Promoting `Settings & Tools` and Consolidating Compaction Controls Breaking Cap 32 Test Suites

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py](../../../tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py), [tests/step_defs/setup_presets/test_universal_cross_platform_gui.py](../../../tests/step_defs/setup_presets/test_universal_cross_platform_gui.py), [tests/step_defs/setup_presets/test_gui_6workspace_web_dashboard.py](../../../tests/step_defs/setup_presets/test_gui_6workspace_web_dashboard.py), [tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py), [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py)
**Fragility type:** Selector and layout contract coupling across existing BDD & [Playwright](https://playwright.dev) E2E tests

**What happened:**
Promoting `Settings & Tools` into the 5th primary `NavigationRail` / `NavigationBar` destination (removing the bottom-sidebar `PopupMenuButton`) and removing `Dry-Run Preview Only` / duplicate `Dry-Run Preview` buttons in `CompactNotebookView` caused existing Cap 32 BDD and Playwright tests asserting `selected_index is None`, `PopupMenuButton(tooltip="Settings & Tools")`, or `_set_checkbox(..., "Dry-Run Preview Only")` to fail.

**Hardening:**
- Enumerate all affected Cap 32 `.feature`, `test_*.py`, and `tests/e2e/gui/` selector assertions in the Stage C EGM spec and Stage D plan.
- Update shell navigation tests (`NavigationRail` 5-item parity, `Settings & Tools` active index) and compaction control-tree assertions atomically alongside `35.1` and `35.2`.

---

### 3. Theme Switching, Hardcoded Light Colors, and Premature Safety Checkbox Resets

**Severity:** High
**Component:** [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py) (`AppConfig.theme_mode`), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py)
**Fragility type:** Light-mode color assumptions & destructive state reset timing

**What happened:**
Switching `Theme Mode` to `Dark` left `GREY_700`, `AMBER_50`, `RED_50`, and `BLUE_700` controls unreadable or glaring; legacy/invalid `theme_mode` strings in `config.json` risked `ValueError` on startup; and resetting `confirm_replace`, `force_prune`, or `allow_overwrite` inside a `finally` block forced users to re-check confirmation boxes after recovering from transient network errors.

**Hardening:**
- Introduce a centralized Material 3 theme module defining light/dark `ft.Theme` palettes and semantic token helpers replacing all hardcoded light colors across every view.
- Normalize `AppConfig.theme_mode` against `{"system", "light", "dark"}` (default `"system"`) in `from_dict`, applying changes live via `page.theme_mode` without rebuilding active view controllers.
- Reset `confirm_replace`, `force_prune`, and `allow_overwrite` **only** upon successful non-dry-run completion (never on dry-run previews or failed runs).

---

### 4. `Clear Staged` Undo Snapshot Races and Cross-Notebook `extracted_documents` Fallbacks

**Severity:** Medium
**Component:** [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (`_on_clear_candidates_clicked`), [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) (`_resolve_single_title_group`), [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py) (`resolve_notebook_sources`), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py)
**Fragility type:** Stale snapshot overwrite & unscoped active-notebook fallback (`TD-028`, `TD-029`, `TD-030`)

**What happened:**
Users who clicked `Clear Staged`, imported a new source, and clicked a stale `Undo` SnackBar lost the newly imported item; meanwhile, `MergeNotebooksView` and `CompactNotebookView` silently fell back to `self.state.extracted_documents` when resolving an unrelated notebook name.

**Hardening:**
- Invalidate any pending `Clear Staged` undo snapshot whenever new candidates or extracted documents are staged.
- Gate `self.state.extracted_documents` fallback in `CompactNotebookView` and `MergeNotebooksView` strictly on matching active notebook slug (`TD-028`, `TD-029`), returning `[]` otherwise.
- Replace `setattr(..., "helper_text", ...)` / `setattr(..., "initially_expanded", ...)` in `SettingsToolsView` with typed Flet `1.1.4` constructor properties (`helper`, `expanded`) (`TD-030`).

## Themes and Recommendations

1. **Strict UI-Thread Separation:** Keep background workers pure and marshal all Flet mutations onto `on_complete`/`on_error` with mounted-control checks.
2. **Atomic Cap 32 Test Synchronization:** Treat the 5-destination navigation promotion and compaction button cleanup as an atomic UI + BDD/Playwright update.
3. **Resilient Defaults & Semantic Tokens:** Use normalized `theme_mode` persistence and semantic M3 tokens so light, dark, and system modes maintain WCAG AA contrast everywhere.
