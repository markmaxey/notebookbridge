# Pre-Mortem Audit: Capabilities 33 & 34 (Shared Source Library, Streamlined Workflows & Diagnostics)

**Scope:** Touched and dependent modules for Capabilities `33` & `34`: [src/notebookbridge/domain/state.py](../../../src/notebookbridge/domain/state.py), [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py), [src/notebookbridge/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py), [src/notebookbridge/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py), [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py), [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py), [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py), [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py), [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py), [src/notebookbridge/utils/metadata.py](../../../src/notebookbridge/utils/metadata.py), and [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py).
**Date:** 2026-12-16

## Table of Contents

- [Summary](#summary)
- [Active Bugs Discovered During Audit](#active-bugs-discovered-during-audit)
- [Post-Mortems](#post-mortems)
  - [1. Split-Brain `state.json` and Single-Target Keying Corrupting Multi-Notebook Sync Ledger](#1-split-brain-statejson-and-single-target-keying-corrupting-multi-notebook-sync-ledger)
  - [2. Partial Session Context Wiping Sibling Sources During Composite Bundle Re-Packing](#2-partial-session-context-wiping-sibling-sources-during-composite-bundle-re-packing)
  - [3. Residual `setup_completed` Gate and `platformdirs` Migration Stranding Existing Profiles](#3-residual-setup_completed-gate-and-platformdirs-migration-stranding-existing-profiles)
  - [4. Rebrand Breaking Legacy Navigation Aliases and Contextual Help Anchor Resolution](#4-rebrand-breaking-legacy-navigation-aliases-and-contextual-help-anchor-resolution)
  - [5. Synchronous Health Probes, Flet Clipboard Async Mismatch, and Browser URL Length Truncation](#5-synchronous-health-probes-flet-clipboard-async-mismatch-and-browser-url-length-truncation)
  - [6. Container Expand Nesting Breaking Vertical Scroll and Rebuild Loops Wiping View State](#6-container-expand-nesting-breaking-vertical-scroll-and-rebuild-loops-wiping-view-state)
  - [7. Mutable YAML Frontmatter Invalidating Content Hashes in Uncompacted Source Library](#7-mutable-yaml-frontmatter-invalidating-content-hashes-in-uncompacted-source-library)
  - [8. Inline Destination Creation Skipping Name Validation and Selector Refresh](#8-inline-destination-creation-skipping-name-validation-and-selector-refresh)
  - [9. OS-Specific Font and Binary Builder Assumptions Flaking Cross-Platform Corpus Tests](#9-os-specific-font-and-binary-builder-assumptions-flaking-cross-platform-corpus-tests)
- [Themes and Recommendations](#themes-and-recommendations)

## Summary

This pre-mortem analyzes **9** fragility scenarios across Capabilities `33` and `34` (**2 Critical**, **4 High**, **3 Medium**). Two dominant architectural themes emerged:

1. **Single-notebook / single-target assumptions embedded in state and compaction:** `state.json` is currently written to two different paths (`<state_dir>/state.json` by `PipelineCoordinator` vs. `<state_dir>/notebooks/<slug>/state.json` by `GuiWorkspaceState`) and keyed solely by `source_id` with one `notebooklm_id`. Adding Cap `33` multi-notebook sync and composite bundle re-packing without introducing a true bipartite ledger and bundle-level provenance will silently skip uploads or delete remote sources across sibling notebooks.
2. **Legacy GUI lifecycle coupling (`setup_completed`, `UC-*` strings, synchronous UI calls, and full view rebuilds):** Removing the startup gate, rebranding workflows, expanding health probes, and fixing scroll/progress behavior in [Flet](https://flet.dev) `1.1.4` all touch implicit state shared across `NotebookBridgeUniversalApp`, `ImportExportView`, `SettingsToolsView`, and `HelpLinker`.

Critical and High findings (Post-Mortems 1–6, plus Cap 33/34 hardening in 7–9) must be explicitly hardened in the Stage C EGM specification. Adjacent non-blocking items (`TD-027`–`TD-030`) have been logged in [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md).

## Active Bugs Discovered During Audit

These **current** bugs exist in the baseline codebase (`v3.8.0`) and are tracked separately from future-edit post-mortems:

1. **Broken Help URL scheme & CWD-relative docs path (`34.4`):** [HelpLinker.get_documentation_url](../../../src/notebookbridge/gui/help_linker.py) returns `"docs/USE_CASES_GUI.md#uc1-import-export"` (bare relative path without `file://` scheme), and `HelpLinker.__init__` defaults to relative `Path("docs")`, failing whenever `cwd != repo_root` or inside packaged binaries.
2. **Infinite indeterminate progress bar on `Switch Notebook` and status updates (`34.4`):** [ImportExportView._set_status](../../../src/notebookbridge/gui/views/import_export.py) defaults `progress=None`, and [NotebookBridgeUniversalApp.set_status_bar](../../../src/notebookbridge/gui/universal_app.py) assigns `self._bottom_progress_bar.value = progress` unconditionally, leaving the [Flet](https://flet.dev) `ProgressBar` spinning indefinitely (`value=None`).
3. **State path split-brain (`PipelineCoordinator` vs. `GuiWorkspaceState`):** [PipelineCoordinator.run_ingestion](../../../src/notebookbridge/gui/pipeline.py) and `run_target_compaction` read/write `<state_dir>/state.json`, whereas `GuiWorkspaceState.save_active_session_state` reads/writes `<state_dir>/notebooks/<slug>/state.json`.
4. **Premature local disk compaction (`33.2`):** `ImportExportView.process_to_local_disk` passes `compact=self.state.auto_compaction` (default `True`), compacting local disk files prematurely, and `LocalNotebookExporter.extract_notebook_sources` drops `metadata` when constructing `SourceDocument` from `ConsolidatedSource`.
5. **Legacy package name & Playwright profile defaults:** [DiagnosticExporter.collect_system_info](../../../src/notebookbridge/utils/diagnostics.py) hardcodes `"package": "notebooklm"`, and [PreflightValidator.check_session_health](../../../src/notebookbridge/services/validation.py) defaults to `~/.config/notebooklm/playwright` instead of `resolve_default_playwright_profile_dir()`.

## Post-Mortems

### 1. Split-Brain `state.json` and Single-Target Keying Corrupting Multi-Notebook Sync Ledger

**Severity:** Critical
**Component:** [src/notebookbridge/domain/state.py](../../../src/notebookbridge/domain/state.py) (`StateEntry`, `IngestionState`), [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`GuiWorkspaceState._load_or_seed_state`, `upsert_state_entry`), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`PipelineCoordinator.run_ingestion`, `run_target_compaction`), [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`SingleNotebookCompactionEngine._reconcile_mutations`, `_persist_mutation_state`)
**Fragility type:** Semantic coupling through shared mutable state + implicit single-tenant keying

**What happened:**
During Capability `33` rollout, users syncing the same local file (`research/paper.pdf`) to two [Google NotebookLM](https://notebooklm.google.com) notebooks (`Notebook Alpha` and `Notebook Beta`) discovered that syncing `Notebook Beta` silently skipped uploading `paper.pdf` as `UNCHANGED`, and subsequently removing `paper.pdf` from `Notebook Alpha` deleted the remote source inside `Notebook Beta`.

**Root cause:**
The Capability `33` implementer introduced a `SyncMappingLedger` in the Source Library layer while leaving `PipelineCoordinator.run_target_compaction` reading `<state_dir>/state.json` and `SingleNotebookCompactionEngine._reconcile_mutations` consulting `DeduplicationService.classify_change_detailed(doc, state)`. Because `IngestionState.entries` is keyed solely by `normalize_source_id_key(source_id)` and stores only one `notebooklm_id`, `GuiWorkspaceState._load_or_seed_state` seeded `Notebook Beta` from the root `state.json` written by `Notebook Alpha`, and `_reconcile_mutations` pushed `base_entry.notebooklm_id` into `obsolete_ids` across notebook boundaries.

**Hardening:**
- Introduce an explicit bipartite `SyncMappingLedger` keyed by `(normalized_source_id, target_type, notebook_slug)` storing `(remote_source_id, bundle_id, content_hash, logical_hash, packed_source_ids)` with atomic JSON persistence and one-way v1 `state.json` migration.
- Eliminate the root `<state_dir>/state.json` vs. per-notebook `<state_dir>/notebooks/<slug>/state.json` split-brain; never seed a new notebook's remote ledger from another notebook's entries.
- Scope `DeduplicationService` and `_reconcile_mutations` strictly to ledger entries matching `target_notebook_slug`.

---

### 2. Partial Session Context Wiping Sibling Sources During Composite Bundle Re-Packing

**Severity:** Critical
**Component:** [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`apply_source_mutations`, `_prune_remote_sources`), [src/notebookbridge/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py) (`ConsolidationService.consolidate`), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`run_target_compaction`)
**Fragility type:** Implicit ordering / completeness assumption on caller-supplied `existing_sources`

**What happened:**
A user with 20 sources packed into 2 composite bundles (`bundle_1` with 15 sources, `bundle_2` with 5 sources) opened a fresh session, selected 1 source from `bundle_1` in the Source Library, and clicked *Remove from Notebook*. The operation succeeded remotely, but the remaining 14 sources in `bundle_1` disappeared from the [Google NotebookLM](https://notebooklm.google.com) notebook.

**Root cause:**
`PipelineCoordinator.run_target_compaction` passed `existing_sources=workspace_state.extracted_documents` (which is empty on a fresh session unless every file in the notebook was re-staged!) into `SingleNotebookCompactionEngine.apply_source_mutations`. `_reconcile_mutations` deleted the target item from an incomplete `working_sources` dict, `ConsolidationService.consolidate` packed only the in-memory subset, Phase 1 uploaded a tiny replacement bundle, and Phase 2 (`_prune_remote_sources`) deleted the original 15-source `bundle_1` remote ID. Additionally, re-running `ConsolidationService.consolidate` across all bundles renumbered `_bundle_1` / `_bundle_2` deterministically even for untouched bundles.

**Hardening:**
- Persist per-notebook pack manifests (`bundle_id -> member source_ids + remote_source_id`) inside `SyncMappingLedger`.
- During selective removal (`33.3`), compute only the **affected bundles** whose members intersect `removed_source_ids`, resolve **all remaining sibling members** from the uncompacted Source Library on disk before proceeding (aborting with an explicit warning if a sibling local file is missing), re-pack only affected bundles, upload replacements first (Phase 1), and only delete the exact replaced `remote_source_id`(s) (Phase 2) once all uploads succeed.

---

### 3. Residual `setup_completed` Gate and `platformdirs` Migration Stranding Existing Profiles

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`__init__`, `navigate_to_view`, `_show_leave_setup_warning`, `refresh_profile_badge`), [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py) (`_default_workspace_dir`, `AppConfig`, `AppConfigStore`), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (`attempt_leave_setup`), [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (`_apply_setup_updates`)
**Fragility type:** Implicit ordering / hidden cross-module dependency on legacy `setup_completed` and `default_export_target` fields

**What happened:**
After switching default paths to `platformdirs` and landing directly on `Update Notebook` (`34.2`), two regressions occurred: (1) upgrading v3.8.0 users lost visibility of their existing notebooks stored under `~/.notebookbridge/`, and (2) users who opened `Settings & Tools` and clicked back to `Update Notebook` were trapped by the modal `"Incomplete Setup — Leaving setup without completing it may cause application instability or data loss"`.

**Root cause:**
`NotebookBridgeUniversalApp.navigate_to_view` still enforces `not self.config_store.is_setup_complete_and_writable()` whenever leaving `Settings & Tools` (`section == "setup"`), which returns `False` when `config.json` has not been explicitly saved with `setup_completed=True`. Meanwhile, replacing `_default_workspace_dir()` unconditionally with `platformdirs.user_data_dir` ignored existing `~/.notebookbridge/` directories and broke `AppConfig.default_export_target` callers in `refresh_profile_badge` and `cli/__init__.py`.

**Hardening:**
- Auto-initialize `platformdirs` workspace/state/downloads directories on first run (preserving `~/.notebookbridge/` automatically when legacy data exists and respecting `NOTEBOOKBRIDGE_CONFIG_PATH` for test isolation).
- Remove the `Incomplete Setup` navigation blocker in `navigate_to_view` and `attempt_leave_setup` (surface non-blocking inline path validation errors only if a user edits a path to an unwritable directory).
- Keep `AppConfig.from_dict` backward-compatible for `default_export_target` and `setup_completed` while removing the obsolete GUI controls and sidebar badge coupling.

---

### 4. Rebrand Breaking Legacy Navigation Aliases and Contextual Help Anchor Resolution

**Severity:** High
**Component:** [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`UseCaseDestination`, `VIEW_ALIASES`), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`PRIMARY_USE_CASE_DESTINATIONS`, `_resolve_legacy_view_target`, `open_contextual_guide`), [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) (`HelpTopic`, `HelpLinker.TOPIC_TARGETS`, `get_documentation_url`), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md)
**Fragility type:** Cross-layer string constant coupling (`UC-*` enum values vs. Markdown anchors)

**What happened:**
After purging `UC-1`, `UC-2`, `UC-3`, and `ST-1`–`ST-3` from the UI and documentation (`34.1`), clicking **Help / User Guide** on `Update Notebook` opened a broken URL or fell back to `"No detailed documentation section found"`, while legacy workspace aliases in `_resolve_legacy_view_target` raised `ValueError: Unknown view name`.

**Root cause:**
`HelpLinker.TOPIC_TARGETS` hardcodes `("USE_CASES_GUI.md", "uc1-import-export")` and `"Import, Process & Export"`, `NotebookBridgeUniversalApp.open_contextual_guide` maps views to `HelpTopic.UC1_IMPORT_EXPORT`, and `get_documentation_url` returns a bare relative string instead of a resolved `file://` URI (and fails inside [PyInstaller](https://pyinstaller.org) frozen bundles where `Path("docs")` is not in `cwd`).

**Hardening:**
- Update `UseCaseDestination` / navigation constants and `_resolve_legacy_view_target` atomically alongside `HelpTopic` and `HelpLinker.TOPIC_TARGETS`.
- Resolve `HelpLinker.docs_dir` across repo root and `sys._MEIPASS`, emit `file://` URIs via `resolved_path.as_uri() + f"#{anchor}"` (with GitHub HTTPS docs fallback if local docs are absent), and add a CI/unit integrity test verifying every `HelpLinker.TOPIC_TARGETS` `(file, anchor)` pair resolves to a real heading/anchor in `docs/`.

---

### 5. Synchronous Health Probes, Flet Clipboard Async Mismatch, and Browser URL Length Truncation

**Severity:** High
**Component:** [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (`run_preflight_check`, `create_bug_report_action`), [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) (`build_github_issue_url`, `generate_report_markdown`), [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py) (`check_session_health`), [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) (`sanitize_pii`, `DiagnosticExporter`)
**Fragility type:** UI-thread blocking I/O + platform URL limit + Flet 1.1.4 async API mismatch

**What happened:**
When users clicked **Run System Health Check** or **Create a GitHub Bug Report** (`34.3`) on Windows without `gh` CLI installed: (1) the GUI froze during `httpx` / [Playwright](https://playwright.dev) / [Tesseract](https://github.com/tesseract-ocr/tesseract) checks; (2) clicking **Create a GitHub Bug Report** failed silently to copy the report on [Flet](https://flet.dev) `1.1.4` and opened a truncated/erroring browser URL because the URL-encoded traceback exceeded Windows `ShellExecute` limits (~2,000 chars); and (3) `LOCALAPPDATA` paths leaked in `diagnostics.zip` payloads.

**Root cause:**
`SettingsToolsView.run_preflight_check` runs synchronously on the UI thread; Flet 1.1.4 `Clipboard` / `page` clipboard APIs require async task dispatch (like `FilePicker` in `universal_app.py`); `GitHubBugReporter.build_github_issue_url` encodes unbounded `body` length; and `sanitize_pii` in `utils/diagnostics.py` only scrubs `/home`, `/Users`, and `C:\Users`, missing Windows `LOCALAPPDATA` / `TEMP` paths and reporting `"package": "notebooklm"`.

**Hardening:**
- Dispatch **System Health Check** via `PipelineCoordinator.run_background_task` with strict per-probe timeouts (`<= 1.0s` network, guarded subprocess probe) and per-check pass/warn/fail badges.
- Wrap Flet 1.1.4 clipboard copy behind an async-safe helper (`page.run_task`) with a fallback confirmation card (*Open Diagnostics Folder* + *Copy Report*).
- Enforce `MAX_ISSUE_URL_CHARS = 1800` in `build_github_issue_url`, truncating query `body` cleanly to a summary + `"Full details copied to clipboard — paste below"` while always placing the unabridged scrubbed Markdown on the clipboard and creating `diagnostics-<timestamp>.zip`.
- Update `DiagnosticExporter.collect_system_info` (`"package": "notebookbridge"`), align `PreflightValidator.check_session_health` with `resolve_default_playwright_profile_dir()`, and scrub `HOME` / `USERPROFILE` / `LOCALAPPDATA` / `APPDATA` env paths in `sanitize_pii`.

---

### 6. Container Expand Nesting Breaking Vertical Scroll and Rebuild Loops Wiping View State

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`main`, `_update_ui`, `set_status_bar`), [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (`build`, `_set_status`), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (`build`)
**Fragility type:** Flet layout constraint mismatch + destructive view reconstruction

**What happened:**
Users on standard laptop viewports (`1280x720`) could not scroll down to Step 3 in `Update Notebook` (`34.4`), and switching active notebooks or updating config reset any active Source Library metadata filters or inline `+ Create New...` text inputs.

**Root cause:**
Even though `ImportExportView.build()` sets `scroll=ft.ScrollMode.AUTO` on its inner `ft.Column`, `NotebookBridgeUniversalApp._update_ui()` (`universal_app.py:1769`) calls `_build_active_view_content()` which instantiates a **brand-new** `ImportExportView(self)` / `SettingsToolsView(self)` on every navigation or state update, discarding local widget state, while nested `Container(expand=True)` + `Column(expand=True)` bounds can fail to constrain scroll viewports cleanly unless the host container enforces bounded vertical expansion and consistent `ScrollMode.AUTO`. Furthermore, any `_set_status(msg)` omitting `progress` passes `None` into `ProgressBar.value`, triggering an infinite indeterminate loop.

**Hardening:**
- Cache view controllers per `NotebookBridgeUniversalApp` instance (or store all filter/sort/inline-creation state in `GuiWorkspaceState`) so `_update_ui()` preserves user inputs.
- Default `NotebookBridgeUniversalApp.set_status_bar(..., progress: float = 0.0)` so terminal calls (`switch_notebook`, completion, errors) always reset `_bottom_progress_bar.value = 0` unless `indeterminate=True` is explicitly passed.
- Verify main-pane scrollability (`scrollHeight > clientHeight` and scrollable mouse/wheel offset) via [Playwright](https://playwright.dev) E2E in `tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature`.

---

### 7. Mutable YAML Frontmatter Invalidating Content Hashes in Uncompacted Source Library

**Severity:** Medium
**Component:** [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`LocalNotebookExporter.format_yaml_frontmatter`, `extract_notebook_sources`), [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (`_load_sources_from_notebook_dir`, `process_to_local_disk`), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`load_candidate_sources_from_path`)
**Fragility type:** Hash scope confusion + naive string-formatted YAML

**What happened:**
Updating a source's `tags` or `linked_notebooks` in the Source Library (`33.1`) modified its YAML frontmatter on disk, causing `_load_sources_from_notebook_dir` to recompute a different `ContentHash.from_payload(text)` over the entire file (frontmatter + body) and trigger redundant re-uploads across all linked notebooks. Separately, titles containing quotes/colons produced invalid YAML under `format_yaml_frontmatter`.

**Hardening:**
- Serialize and parse YAML frontmatter exclusively via `PyYAML` (`yaml.safe_dump` / `yaml.safe_load`).
- Compute `ContentHash` and `logical_hash` strictly over the **body text** (excluding YAML frontmatter), and treat `SyncMappingLedger` as the canonical source of truth for `linked_notebooks` (rather than rewriting every local `.md` file during remote sync).
- Support recursive directory traversal in Source Library ingestion so folder organization (`33.1`) is preserved.

---

### 8. Inline Destination Creation Skipping Name Validation and Selector Refresh

**Severity:** Medium
**Component:** [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) (`ObsidianTargetProvider.ensure_notebook_exists`), [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (`NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`select_notebook`)
**Fragility type:** Implicit adapter contract divergence on `ensure_notebook_exists`

**What happened:**
Using inline `+ Create New...` (`33.4`) with whitespace/punctuation names or non-writable folders silently created `"notebook_vault"` in [Obsidian](https://obsidian.md) or hashed a fake `nb_*` ID without refreshing the UI dropdown or saving the new folder path to `AppConfig`.

**Hardening:**
- Enforce explicit non-empty/valid name and writable-directory validation before calling `ensure_notebook_exists` across all destination adapters (`NotebookLM`, `Obsidian`, `AnythingLLM`, `LocalRAG`, `Cloud Storage`).
- Immediately append and pre-select the newly created destination in Step 3's selector and persist newly configured vault/cloud paths to `AppConfigStore`.

---

### 9. OS-Specific Font and Binary Builder Assumptions Flaking Cross-Platform Corpus Tests

**Severity:** Medium
**Component:** [pyproject.toml](../../../pyproject.toml), [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [src/notebookbridge/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)
**Fragility type:** Cross-OS test fixture portability (`ubuntu-latest` vs. `windows-latest`)

**What happened:**
Synthesizing binary fixtures (`34.5`) in `tests/fixtures/corpus/builders.py` using hardcoded Linux font paths (`/usr/share/fonts/...`), low-resolution default bitmap fonts, or static PDF `xref` byte offsets caused [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR extraction and PDF parsing tests to fail on `windows-latest` CI runners.

**Hardening:**
- Generate PDFs with dynamically calculated `xref` offsets; generate scanned OCR image-PDFs using [Pillow](https://python-pillow.org) `ImageFont.load_default(size=32)` at 300 DPI high-contrast black-on-white; and generate `WAV` fixtures via stdlib `wave` (`16kHz`, mono, 16-bit PCM) without OS font or external binary assumptions.

## Themes and Recommendations

1. **Unify State & Ledger Boundaries Before Writing UI (`33.1`–`33.3`):** Build the bipartite `SyncMappingLedger` and recursive `SourceLibraryService` as pure domain/service modules first, eliminating the `<state_dir>/state.json` vs. `<state_dir>/notebooks/<slug>/state.json` split-brain and ensuring `ConsolidationService` only re-packs affected bundles with full sibling resolution.
2. **Keep View Controllers Stateful & Background Tasks Non-Blocking (`34.1`–`34.4`):** Cache mounted view state in `GuiWorkspaceState`, route all I/O probes (`System Health Check`, file scans, remote sync) through `PipelineCoordinator.run_background_task`, and treat `progress=0` as the mandatory default in `set_status_bar`.
3. **Verify Every Cross-OS & Doc Contract Automatically (`34.4`–`34.5`):** Test `HelpLinker` anchors against actual `docs/` headings, enforce URL length caps in `GitHubBugReporter`, and generate binary test fixtures via deterministic cross-platform Python builders validated with `uv run pytest -p randomly --count=5`.
