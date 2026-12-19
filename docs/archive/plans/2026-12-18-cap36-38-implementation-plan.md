# Capabilities 36–38 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (with parallel worktree & disjoint-file overrides per `AGENTS.md`) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a target-agnostic local Source Library (`sync_ledger.json` v2), lossless compaction verification (`uncompact(compact(docs)) == docs`), Pre-Update Metadata Audit, real [Playwright](https://playwright.dev) [Google NotebookLM](https://notebooklm.google.com) DOM operations, 1-click multi-provider connections & interactive Cloud Drive browsing, bidirectional pull from all 4 targets, a 3-screen `Add & Sync Sources` wizard, live Preview & Confirm, 1-click error-to-GitHub-issue reporting, real-input Playwright E2E checks, and refreshed user/target documentation.

**Architecture:** Pure domain contracts in [src/notebookbridge/domain/](../../../src/notebookbridge/domain/README.md) remain free of runtime third-party imports; business logic and orchestration reside in headless services (`SourceLibraryService`, `SyncLedgerService`, `LosslessBundleCodec`, `MetadataAuditService`, `AuthSessionManager`, `TargetPullService`, `NotebookSyncCoordinator`); and [Flet](https://flet.dev) `1.1.4` GUI views stay thin passive adapters marshaling background work via `page.run_task` with bounded non-`expand=True` inputs inside scrollable/wrapped containers.

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Flet](https://flet.dev) `1.1.4`, [Playwright](https://playwright.dev), [pytest](https://docs.pytest.org) + [pytest-bdd](https://pytest-bdd.readthedocs.io), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/).

**Spec:** [2026-12-18-cap36-38-target-agnostic-library-and-wizard-gui-spec.md](../specs/2026-12-18-cap36-38-target-agnostic-library-and-wizard-gui-spec.md)

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Task 1: Target-Agnostic Library & Generalized Sync Ledger (Feature 36.1)](#task-1-target-agnostic-library--generalized-sync-ledger-feature-361)
- [Task 2: Lossless Compaction Framing & Round-Trip Verification (Feature 36.2)](#task-2-lossless-compaction-framing--round-trip-verification-feature-362)
- [Task 3: Pre-Update Metadata Audit Gate (Feature 36.3)](#task-3-pre-update-metadata-audit-gate-feature-363)
- [Task 4: Real Playwright NotebookLM Gateway & Protocol Parity (Feature 36.4)](#task-4-real-playwright-notebooklm-gateway--protocol-parity-feature-364)
- [Task 5: Easy Unified Connections & Auth (Feature 37.1)](#task-5-easy-unified-connections--auth-feature-371)
- [Task 6: Interactive Cloud Drive Browser (Feature 37.2)](#task-6-interactive-cloud-drive-browser-feature-372)
- [Task 7: Bidirectional Target Pull & CLI Pull Parity (Feature 37.3)](#task-7-bidirectional-target-pull--cli-pull-parity-feature-373)
- [Task 8: 3-Screen Wizard & Removal of Active Notebook Default (Feature 38.1)](#task-8-3-screen-wizard--removal-of-active-notebook-default-feature-381)
- [Task 9: Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars & Centralized FilePicker (Feature 38.2)](#task-9-wrapped-multi-select-non-collapsed-inputs-scrollbars--centralized-filepicker-feature-382)
- [Task 10: Live NotebookLM Browser, Preview & Confirm, Merge Cleanup & 1-Click GitHub Issue (Feature 38.3)](#task-10-live-notebooklm-browser-preview--confirm-merge-cleanup--1-click-github-issue-feature-383)
- [Task 11: Real-Input Playwright E2E Gates, HelpLinker & Documentation Refresh (Feature 38.4)](#task-11-real-input-playwright-e2e-gates-helplinker--documentation-refresh-feature-384)

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`); never invoke bare `python` or `pip`, never add `requirements.txt` or `setup.py`, and keep CLI/script stdout ASCII-only (`cp1252` safe).
- **100% Gherkin BDD Parity:** Every test must bind via `@scenario` / `scenarios` in `tests/step_defs/<domain>/test_<topic>.py` to a canonical `.feature` file; zero standalone `def test_*` functions are allowed.
- **Determinism:** Run `uv run pytest -p randomly --count=5 <touched_tests>` on every modified/created test file; zero fixed `time.sleep(...)` or `wait_for_timeout(...)`.
- **Flet `1.1.4` Layout & Thread Safety:** Zero `expand=True` on any child inside scrollable `Column`s or `Row(wrap=True)`; `page.width < 600` triggers mobile widths; centralized `ft.FilePicker` in `page.services` (with `page.overlay` fallback); terminal `ft.ProgressBar` reset (`value=0.0, visible=False`).
- **Backward Compatibility:** Preserve `ConsolidationService._format_doc_markdown()` starting with `---\\n`, keep `UseCaseDestination.UPDATE_NOTEBOOK = "Update Notebook"` as a legacy alias, and preserve `ImportExportView` compatibility accessors for existing controller tests.

## Review Focus

1. **Blocking metadata errors bypassed by `"Sync Anyway"`:** Ensure `MetadataAuditReport.blocking_count > 0` hides/disables `"Sync Anyway"` in both GUI and CLI so corrupted frontmatter/hashes never silently reach targets (pinned in Task 3).
2. **2-way pull collision falsely flagging clean remote updates or overwriting unpushed local edits:** Verify all 4 branches of the 3-way hash matrix (`remote_hash` vs `ledger_hash` vs `local_hash`), including non-framed remote source ingestion and unextractable audio warnings (pinned in Task 7).
3. **Zero-based `part_index` vs 1-based HTML `part` comment marker off-by-one:** Verify multi-part oversized documents (`> MAX_BUNDLE_WORD_LIMIT`) reassemble byte-for-byte in exact order without truncating indentation or code fences (pinned in Task 2).
4. **Interactive Chromium login window closed by user or stale `SingletonLock`:** Verify `TargetClosedError` / `TimeoutError` cleanup returns `status="cancelled"` without leaving stale profile locks or wiping staged wizard state (pinned in Task 5).
5. **Stale Screen 2 bundles after Screen 1 edits & HTTP 414 bug-report URLs:** Verify Screen 1 edits clear `compacted_bundles`, Screen 2 disables `Next` until verification passes, and 1-click error reporting copies full scrubbed Markdown to clipboard while keeping the `issues/new` URL concise (pinned in Tasks 8 & 10).

---

## Parallel Execution & Isolation Matrix

| Wave | Tasks | Execution Mode | File Scope / Isolation Notes |
| :--- | :--- | :--- | :--- |
| **Wave 1 (Core Domain & Foundation)** | Task 1 (36.1), Task 2 (36.2) | **Parallel across worktrees** (or parallel disjoint files + Coordinator-serialized commits on `models.py` / `exceptions.py`) | Task 1 owns `source_library.py`, `sync_ledger.py`, `gui/targets.py`; Task 2 owns `consolidation.py`, `notebook_compaction.py`. Coordinate `models.py` & `exceptions.py` edits in Task 1 first or merge Wave 1 sequentially on shared domain files. |
| **Wave 2 (Audit, Real Gateway & Connections)** | Task 3 (36.3), Task 4 (36.4), Task 5 (37.1) | **Parallel across worktrees** | Task 3 creates `metadata_audit.py` + wires `notebook_sync_coordinator.py`; Task 4 modifies `protocols.py`, `playwright_gateway.py`, `target_provider.py`; Task 5 creates `auth_sessions.py` + updates `settings_tools.py` Connections section. |
| **Wave 3 (Cloud Browser & Bidirectional Pull)** | Task 6 (37.2), Task 7 (37.3) | **Parallel across worktrees** (Task 7 depends on Task 2 & Task 3) | Task 6 extends `cloud_storage.py`; Task 7 modifies `domain/target.py`, `target_provider.py` (`pull_sources`), creates `target_pull.py`, and adds `notebookbridge pull` in `cli/__init__.py`. |
| **Wave 4 (Wizard Shell, Layout Fixes & Live Preview GUI)** | Task 8 (38.1) -> Task 9 (38.2) & Task 10 (38.3) | **Sequential Task 8, then Parallel Task 9 & Task 10 in separate worktrees** | Task 8 establishes `WizardState`, `AddSyncWizardView`, and shell cleanup in `universal_app.py`; Task 9 hardens `source_library.py`, centralized `FilePicker`, and layout widths; Task 10 updates `compact_notebook.py`, `merge_notebooks.py`, `bug_reporter.py`, and global error banner. |
| **Wave 5 (Playwright Real-Input E2E & Docs Refresh)** | Task 11 (38.4) | **Sequential (Final Wave)** | Updates `flet_helpers.py`, Tier 2 Playwright E2E suites, `help_linker.py`, `README.md`, `docs/USER_GUIDE.md`, `docs/USE_CASES_GUI.md`, `docs/TARGET_IMPORT_EXPORT_GUIDE.md`, `GLOSSARY.md`, and `docs/adr/0009-wsjf-feature-prioritization-matrix.md` statuses. |

---

## Task 1: Target-Agnostic Library & Generalized Sync Ledger (Feature 36.1)

**Files:**
- Modify: [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py) (`ContextMetadata`, `SourceDocument`, `SourceLibraryEntry`)
- Modify: [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py) (`CompactionIntegrityError`, `MetadataAuditError`)
- Modify: [src/notebookbridge/services/source_library.py](../../../src/notebookbridge/services/source_library.py)
- Modify: [src/notebookbridge/services/sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py)
- Modify: [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) (`ObsidianTargetProvider`)
- Test: `tests/step_defs/core_domain/test_target_agnostic_ledger.py` (bound to [target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature))

**Interfaces:**
- Consumes: `SourceDocument`, `ContentHash`, `AtomicJsonStateRepository`
- Produces:
  - `OriginProviderKind(StrEnum)` (`local`, `web`, `gdrive`, `onedrive`, `dropbox`, `imap`, `media`, `notebooklm`, `obsidian`, `anythingllm`, `local_rag`)
  - `SourceDocument.part_index: int = 0`, `ContextMetadata.origin_provider: str = ""`, `ContextMetadata.origin_uri: str = ""`, `SourceLibraryEntry.origin_provider: str = ""`, `SourceLibraryEntry.origin_uri: str = ""`
  - `validate_library_folder_name(name: str) -> str`, `SourceLibraryService.list_library_folders(workspace_dir: Path | str) -> list[str]`, `SourceLibraryService.migrate_legacy_notebook_dirs(workspace_dir: Path | str, ledger_service: SyncLedgerService) -> int`
  - `TargetLinkRecord(target_type, target_destination_id, target_destination_name, sync_direction, last_synced_at)` & `SyncLedgerService.get_linked_targets(source_id: str) -> tuple[TargetLinkRecord, ...]` (`SyncMappingLedger.schema_version = 2` with v1 load fallback)

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/core_domain/test_target_agnostic_ledger.py`**
  Bind all 3 scenarios from [target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature) using `@scenario` / `scenarios`: assert files save directly under `workspace / "research/ai"`, zero `notebooks/` folder creation, `ValidationError("Folder name contains unsupported characters")` on `../bad` or `bad:dir`, `schema_version == 2` round-trip with v1 fallback, `get_linked_targets()` returning all 4 targets, and `migrate_legacy_notebook_dirs()` moving `notebooks/bible-study/notes.md` to `imported/bible-study/notes.md` and returning `1`.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/core_domain/test_target_agnostic_ledger.py -v`
  Expected: FAIL (`ImportError` / missing methods).

- [ ] **Step 3: Implement domain models, `SourceLibraryService` folder validation/migration, `SyncLedgerService` v2, and `ObsidianTargetProvider` direct path**
  Update [models.py](../../../src/notebookbridge/domain/models.py), [exceptions.py](../../../src/notebookbridge/domain/exceptions.py), [source_library.py](../../../src/notebookbridge/services/source_library.py), [sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py), and [targets.py](../../../src/notebookbridge/gui/targets.py) so [Obsidian](https://obsidian.md) writes directly to `vault_dir / destination_folder` with no `notebooks/<slug>/` nesting.

- [ ] **Step 4: Run verification gate (Green + Determinism + BDD AST)**
  Run: `uv run pytest tests/step_defs/core_domain/test_target_agnostic_ledger.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`
  Confirm zero standalone `def test_*` functions without `@scenario`.

- [ ] **Step 5: Commit**
  Stage modified files and commit: `feat(core): add target-agnostic source library folders and sync ledger v2`

---

## Task 2: Lossless Compaction Framing & Round-Trip Verification (Feature 36.2)

**Files:**
- Modify: [src/notebookbridge/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py)
- Modify: [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)
- Modify: [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py)
- Modify: [src/notebookbridge/services/notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py) (pre-upload verification hook)
- Test: `tests/step_defs/processing_targets/test_lossless_roundtrip_compaction.py` (bound to [lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature))

**Interfaces:**
- Consumes: `SourceDocument`, `ConsolidatedSource`, `CompactionIntegrityError`
- Produces:
  - `LosslessBundleCodec.pack_document(doc: SourceDocument, *, part_index: int = 0, total_parts: int = 1) -> str` (using 1-based `part="<part_index + 1>"` HTML boundary comments)
  - `LosslessBundleCodec.split_preserving_text(text: str, max_words: int) -> list[str]`
  - `ConsolidationService.uncompact(self, bundles: Sequence[ConsolidatedSource | str] | str) -> list[SourceDocument]`
  - `LosslessVerificationReport`, `CompactionDiffSummary`, and `SingleNotebookCompactionEngine.verify_lossless_roundtrip(self, input_docs: Sequence[SourceDocument], bundles: Sequence[ConsolidatedSource]) -> LosslessVerificationReport`

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/processing_targets/test_lossless_roundtrip_compaction.py`**
  Bind both scenarios in [lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature): assert preserved fenced code blocks/indentation/YAML metadata, oversized multi-part split (`part_index` `0..n-1` with 1-based `part` comment markers) reassembling verbatim via `uncompact()`, and `CompactionIntegrityError` blocking remote upload when a bundle is truncated/corrupted.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/processing_targets/test_lossless_roundtrip_compaction.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `LosslessBundleCodec`, `ConsolidationService.uncompact()`, and `verify_lossless_roundtrip()`**
  Keep `ConsolidationService._format_doc_markdown()` returning `---\\n...` so existing [test_resource_metadata_retention.py](../../../tests/step_defs/processing_targets/test_resource_metadata_retention.py) passes untouched. Guard `isinstance(bundles, str)` inside `uncompact()` and wire `verify_lossless_roundtrip()` prior to any remote upload.

- [ ] **Step 4: Run verification gate (Green + Existing Metadata Regression)**
  Run: `uv run pytest tests/step_defs/processing_targets/test_lossless_roundtrip_compaction.py tests/step_defs/processing_targets/test_resource_metadata_retention.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(compaction): add lossless bundle framing and pre-upload round-trip verification`

---

## Task 3: Pre-Update Metadata Audit Gate (Feature 36.3)

**Files:**
- Create: `src/notebookbridge/services/metadata_audit.py`
- Modify: [src/notebookbridge/services/notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py) (wire pre-update audit gate + extract Obsidian/Cloud helpers out of GUI views per `TD-036`)
- Test: `tests/step_defs/processing_targets/test_pre_update_metadata_audit.py` (bound to [pre_update_metadata_audit.feature](../../../tests/features/processing_targets/pre_update_metadata_audit.feature))

**Interfaces:**
- Consumes: `SourceDocument`, `SyncMappingLedger`, `SyncLedgerService`, `MetadataAuditError`
- Produces:
  - `MetadataIssue(source_id, field_name, expected_value, actual_value, severity, can_auto_fix)`
  - `MetadataAuditReport(passed, issues, auto_fixable_count, blocking_count)`
  - `MetadataAuditService.audit(self, docs: Sequence[SourceDocument], ledger: SyncMappingLedger, target_type: str, target_destination_id: str) -> MetadataAuditReport`
  - `MetadataAuditService.apply_audit_fixes(self, docs: Sequence[SourceDocument], report: MetadataAuditReport, ledger_service: SyncLedgerService | None = None) -> list[SourceDocument]`

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/processing_targets/test_pre_update_metadata_audit.py`**
  Assert detection of stale `content_hash`, missing `original_timestamp` / `original_source_location`, ledger collisions, `blocking_count > 0` preventing `"Sync Anyway"` unless `fix_approved=True`, and `apply_audit_fixes` repairing both `SourceDocument`s and `sync_ledger.json`.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/processing_targets/test_pre_update_metadata_audit.py -v`
  Expected: FAIL (`ModuleNotFoundError: notebookbridge.services.metadata_audit`).

- [ ] **Step 3: Implement `MetadataAuditService` and wire into `NotebookSyncCoordinator`**
  Ensure `"Sync Anyway"` is strictly forbidden when `report.blocking_count > 0` and only allowed on warning-only audits (`blocking_count == 0`).

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/processing_targets/test_pre_update_metadata_audit.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(audit): add pre-update metadata audit service and coordinator gate`

---

## Task 4: Real Playwright NotebookLM Gateway & Protocol Parity (Feature 36.4)

**Files:**
- Modify: [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) (`create_notebook`, `fetch_source_content`)
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)
- Modify: [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
- Modify: [tests/step_defs/processing_targets/test_gateway_protocol.py](../../../tests/step_defs/processing_targets/test_gateway_protocol.py) (`DummyGateway`)
- Test: `tests/step_defs/processing_targets/test_notebooklm_real_gateway.py` (bound to [notebooklm_real_gateway.feature](../../../tests/features/processing_targets/notebooklm_real_gateway.feature))

**Interfaces:**
- Consumes: `NotebookLMGateway`, `InterfaceDriftError`, `SELECTOR_FALLBACKS`
- Produces: Real DOM `create_notebook`, `select_notebook`, `upload_source` (temp UTF-8 `.md` `set_input_files` + pasted-text modal fallback + post-upload `list_sources` verification), `delete_source` (`confirm_delete`), and `fetch_source_content` (returning `id`, `title`, `kind`, `extractable`, `content`, plus optional `source_url`, `author`, `remote_updated_at`).

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/processing_targets/test_notebooklm_real_gateway.py` and update `DummyGateway`**
  Assert stateful fake Playwright pages verify real `goto`/`locator`/`click`/`fill`/`set_input_files`/`wait_for` call sequences, zero `nb_<sha256>` stub IDs, `InterfaceDriftError` on missing selectors, and `DummyGateway` satisfies runtime `@runtime_checkable` `NotebookLMGateway`.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/processing_targets/test_notebooklm_real_gateway.py tests/step_defs/processing_targets/test_gateway_protocol.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement real Playwright DOM operations in `PlaywrightNotebookLMGateway` and `NotebookLMTargetProvider`**
  Add `"create_notebook"` and `"confirm_delete"` chains to `SELECTOR_FALLBACKS` and use condition-based waits (no fixed `sleep`).

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/processing_targets/test_notebooklm_real_gateway.py tests/step_defs/processing_targets/test_gateway_protocol.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(gateway): implement real Playwright NotebookLM DOM operations`

---

## Task 5: Easy Unified Connections & Auth (Feature 37.1)

**Files:**
- Create: `src/notebookbridge/services/auth_sessions.py`
- Modify: [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (Connections status & 1-click auth section)
- Test: `tests/step_defs/setup_presets/test_unified_connections_auth.py` (bound to [unified_connections_auth.feature](../../../tests/features/setup_presets/unified_connections_auth.feature))

**Interfaces:**
- Consumes: `validate_wsl_profile_path`, `platformdirs.user_data_dir`, `AppConfig`
- Produces:
  - `ProviderKind(StrEnum)` (`NOTEBOOKLM`, `GDRIVE`, `ONEDRIVE`, `DROPBOX`, `OBSIDIAN`, `ANYTHINGLLM`, `IMAP`)
  - `ProviderConnectionStatus(provider, status, message, profile_dir, local_folder)`
  - `AuthSessionManager`: `get_profile_dir`, `get_status`, `list_all_statuses`, `authenticate_browser_provider`, `detect_local_cloud_folders`, `test_imap_connection`, `disconnect_provider`

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/setup_presets/test_unified_connections_auth.py`**
  Test OS cloud folder detection (`Google Drive`, `OneDrive`, `Dropbox`), OS-isolated `platformdirs` profile dirs (`profiles/<provider>`), `TargetClosedError` / `TimeoutError` browser close returning `status="cancelled"` with `SingletonLock` cleaned up, IMAP preset testing without storing plaintext passwords, and Settings Connections rendering.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/setup_presets/test_unified_connections_auth.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `AuthSessionManager` and Connections panel in `SettingsToolsView`**
  Ensure headed `headless=False` interactive browser login and proper `finally:` cleanup.

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/setup_presets/test_unified_connections_auth.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(auth): add AuthSessionManager, local cloud detection, and Settings Connections`

---

## Task 6: Interactive Cloud Drive Browser (Feature 37.2)

**Files:**
- Modify: [src/notebookbridge/adapters/cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)
- Test: `tests/step_defs/sources_discovery/test_cloud_drive_browser.py` (bound to [cloud_drive_browser.feature](../../../tests/features/sources_discovery/cloud_drive_browser.feature))

**Interfaces:**
- Consumes: `AuthSessionManager.detect_local_cloud_folders()`, `AuthSessionManager.get_profile_dir()`, `SourceDocument`
- Produces:
  - `CloudDriveItem(item_id, name, item_type, path, size_bytes, modified_at, mime_type, download_url)`
  - `CloudDrivePage(folder_id, folder_path, items, next_cursor)`
  - `CloudDriveBrowserService`: `list_folder(provider, folder_id="root")`, `scan_folder_recursive(provider, folder_id, *, cancel_event=None, progress_callback=None)`, `download_items(provider, items, dest_dir)`

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/sources_discovery/test_cloud_drive_browser.py`**
  Test local OS sync folder precedence over network scraping, recursive folder scan across 500+ mock items with `progress_callback` and `cancel_event`, empty folder message `"No supported files found in '<folder>'"`, and share-link scraper fallback preservation.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/sources_discovery/test_cloud_drive_browser.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `CloudDriveBrowserService` in `cloud_storage.py`**

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/sources_discovery/test_cloud_drive_browser.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(cloud): add interactive CloudDriveBrowserService with recursive scan and local precedence`

---

## Task 7: Bidirectional Target Pull & CLI Pull Parity (Feature 37.3)

**Files:**
- Modify: [src/notebookbridge/domain/target.py](../../../src/notebookbridge/domain/target.py) (`pull_sources`)
- Modify: [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
- Modify: [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py)
- Create: `src/notebookbridge/services/target_pull.py`
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (`notebookbridge pull`, `--auto-fix-metadata`)
- Test: `tests/step_defs/sources_discovery/test_bidirectional_target_pull.py` (bound to [bidirectional_target_pull.feature](../../../tests/features/sources_discovery/bidirectional_target_pull.feature))

**Interfaces:**
- Consumes: `TargetProvider`, `ConsolidationService.uncompact`, `MetadataAuditService`, `SourceLibraryService.write_source`, `SyncLedgerService`
- Produces:
  - `PullConflictPolicy(StrEnum)` (`KEEP_BOTH`, `OVERWRITE_LOCAL`, `SKIP`)
  - `PullConflictItem`, `PullPreviewResult`, `PullExecutionResult`
  - `TargetPullService.preview_pull(...) -> PullPreviewResult`, `TargetPullService.execute_pull(...) -> PullExecutionResult`
  - CLI `notebookbridge pull --target <provider> --source <name> --folder <subdir> --conflict-policy <keep_both|overwrite|skip>`

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/sources_discovery/test_bidirectional_target_pull.py`**
  Test framed NotebookLM bundle uncompaction, non-framed extractable remote source metadata synthesis (mapping remote `id`, `title`, `kind`, `source_url`, `author`, `remote_updated_at` into `ContextMetadata`, YAML frontmatter, and `sync_ledger.json` v2), unextractable media warning, 3-way hash matrix (`identical`, `clean_fast_forward`, `local_ahead`, `concurrent_conflict` across `KEEP_BOTH` / `OVERWRITE_LOCAL` / `SKIP`), `sync_direction="pull"` persistence, full round-trip (`pull -> audit -> re-compact/push -> re-pull`) starting from both NotebookBridge-created and non-NotebookBridge-created NotebookLM sources, and CLI `notebookbridge pull`.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/sources_discovery/test_bidirectional_target_pull.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `TargetProvider.pull_sources`, `TargetPullService`, and CLI `pull` subcommand**

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/sources_discovery/test_bidirectional_target_pull.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(pull): add bidirectional TargetPullService with 3-way conflict resolution and CLI pull`

---

## Task 8: 3-Screen Wizard & Removal of Active Notebook Default (Feature 38.1)

**Files:**
- Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`WizardState`, `UseCaseDestination.ADD_SYNC_SOURCES`, remove `"NotebookBridge Sync"` default & per-notebook `state.json`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (remove `"Active Notebook"` bar & bottom-bar notebook label, track `page.on_resized`, map `ADD_SYNC_SOURCES` + legacy aliases)
- Create: `src/notebookbridge/gui/views/add_sync_wizard.py`
- Modify: [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) (proxy/subclass `AddSyncWizardView` preserving test accessors per `TD-035`)
- Modify: [tests/features/setup_presets/gui_streamlining_and_rebrand.feature](../../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature) & [tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py](../../../tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py) (update `"Update Notebook"` assertions where rebranded to `"Add & Sync Sources"` while keeping `UPDATE_NOTEBOOK` alias tests)
- Test: `tests/step_defs/e2e/test_wizard_navigation_and_scroll.py` (bound to [wizard_navigation_and_scroll.feature](../../../tests/features/e2e/wizard_navigation_and_scroll.feature))

**Interfaces:**
- Consumes: `SourceLibraryService`, `ConsolidationService`, `SingleNotebookCompactionEngine.verify_lossless_roundtrip`, `MetadataAuditService`, `CloudDriveBrowserService`, `TargetPullService`, `AuthSessionManager`
- Produces: `WizardState`, `AddSyncWizardView(app)` (3 screens, sticky Screen 1 action footer, Screen 2 lossless verify gate & full content viewer, Screen 3 Library Folder + multi-target + Metadata Audit modal, and Screen 1 mutation invalidating Screen 2 bundles).

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/e2e/test_wizard_navigation_and_scroll.py`**
  Assert absence of `"Active Notebook"` and `"NotebookBridge Sync"` across shell/views, 3-screen `Back`/`Next` transitions, sticky Screen 1 footer CTA, Screen 1 input retention, Screen 2 bundle invalidation on Screen 1 edits, and Screen 2 `"Next"` disabled until verification passes.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/e2e/test_wizard_navigation_and_scroll.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `WizardState`, shell cleanup, `AddSyncWizardView`, and `ImportExportView` compatibility proxy**

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/e2e/test_wizard_navigation_and_scroll.py tests/step_defs/e2e/test_uc_import_process_export_e2e.py tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(gui): add 3-screen Add & Sync Sources wizard and remove Active Notebook default`

---

## Task 9: Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars & Centralized FilePicker (Feature 38.2)

**Files:**
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`ensure_file_picker`, `pick_directory`, `pick_files`, `_picker_in_flight` guard)
- Modify: [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)
- Modify: [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py) (filter widths, `Read Full Content` dialog, multi-target links, `Add to Wizard`)
- Modify: [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (centralized `pick_directory()`, wrapped IMAP row)
- Test: `tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py` (bound to [gui_inputs_and_layout_parity.feature](../../../tests/features/e2e/gui_inputs_and_layout_parity.feature))

**Interfaces:**
- Consumes: `AddSyncWizardView`, `SyncLedgerService.get_linked_targets`
- Produces: `app.ensure_file_picker() -> ft.FilePicker | None`, `app.pick_directory(...) -> bool`, `app.pick_files(...) -> bool`, zero `expand=True` inside wrapped/scrollable containers, `wrap=True` on all chip/filter rows, and `SourceLibraryView` full Markdown reader dialog.

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py`**
  Walk rendered Flet control trees across desktop and mobile (`page.width < 600`) to assert zero `expand=True` controls inside scrollable `Column`s or `Row(wrap=True)`, verify `wrap=True` on chip rows, verify centralized `FilePicker` duplicate-trigger guard (`_picker_in_flight`), and verify `SourceLibraryView` full-content reader dialog.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement layout width constraints, wrapped rows, centralized `FilePicker`, and `SourceLibraryView` reader**

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `fix(gui): fix wrapped/scrollable input collapse, centralize FilePicker, and add Source Library reader`

---

## Task 10: Live NotebookLM Browser, Preview & Confirm, Merge Cleanup & 1-Click GitHub Issue (Feature 38.3)

**Files:**
- Modify: [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py)
- Modify: [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_sync_error_banner`, `open_bug_report_modal_for_error`)
- Modify: [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) (reuse shared modal)
- Modify: [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) (`active_view`, `build_concise_issue_url`)
- Test: `tests/step_defs/e2e/test_gui_notebooklm_preview_and_issues.py` (bound to [gui_notebooklm_preview_and_issues.feature](../../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature))

**Interfaces:**
- Consumes: `PlaywrightNotebookLMGateway.list_notebooks()`, `NotebookSyncCoordinator`, `AuthSessionManager`, `bug_reporter`
- Produces: Live NotebookLM browsers with explicit empty states (`0` notebooks in Compact, `< 2` notebooks in Merge), **Preview & Confirm** panels with destructive warning styling on `Replace in Place` / overwrite collision, terminal `ProgressBar` reset, and 1-click **"Create GitHub Issue"** on `_sync_error_banner`.

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/e2e/test_gui_notebooklm_preview_and_issues.py`**
  Verify Compact/Merge empty states, live picker population, Preview & Confirm gate before any remote mutation, destructive warning on `Replace in Place` / name collision, absence of `"UC-2"` / `"Dry-Run"` / `"Simultaneous Export Targets"` clutter, and `_sync_error_banner` **"Create GitHub Issue"** button copying scrubbed markdown + opening a concise (`< 1800` chars) issue URL + fallback textbox on clipboard failure.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/e2e/test_gui_notebooklm_preview_and_issues.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement Compact/Merge live browser + Preview & Confirm and 1-click Error-to-Issue banner**

- [ ] **Step 4: Run verification gate**
  Run: `uv run pytest tests/step_defs/e2e/test_gui_notebooklm_preview_and_issues.py tests/step_defs/e2e/test_uc_compact_notebook_e2e.py tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py -p randomly --count=5 -q --tb=short --no-cov && uv run ty check && uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit**
  Commit: `feat(gui): add live NotebookLM Preview & Confirm and 1-click error-to-GitHub-issue`

---

## Task 11: Real-Input Playwright E2E Gates, HelpLinker & Documentation Refresh (Feature 38.4)

**Files:**
- Modify: [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py) (real input/bounding-box/screenshot helpers; ban forced JS click bypasses)
- Modify: [tests/e2e/gui/test_gui_viewport_sweep_e2e.py](../../../tests/e2e/gui/test_gui_viewport_sweep_e2e.py) & [tests/e2e/gui/test_uc_gui_playwright_e2e.py](../../../tests/e2e/gui/test_uc_gui_playwright_e2e.py)
- Modify: [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)
- Modify: [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), [GLOSSARY.md](../../../GLOSSARY.md)
- Create: `docs/TARGET_IMPORT_EXPORT_GUIDE.md` (and link in [docs/README.md](../../README.md))
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) & [tests/features/README.md](../../../tests/features/README.md) (mark completed features)
- Test: `tests/step_defs/packaging_ci/test_docs_guides_and_real_e2e.py` (bound to [docs_guides_and_real_e2e.feature](../../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature))

- [ ] **Step 1: Write failing BDD step definitions in `tests/step_defs/packaging_ci/test_docs_guides_and_real_e2e.py`**
  Verify AST scan of `tests/e2e/gui/` bans `el.evaluate("el => el.click()")`, verify `HelpLinker` resolves `HelpTopic.ADD_SYNC_SOURCES` and target guide anchors cleanly, and verify `README.md`, `USER_GUIDE.md`, `USE_CASES_GUI.md`, and `TARGET_IMPORT_EXPORT_GUIDE.md` cover all 4 targets (`Google NotebookLM`, `Obsidian`, `AnythingLLM`, `Local RAG`) and 3-screen wizard workflows.

- [ ] **Step 2: Run failing tests (Red)**
  Run: `uv run pytest tests/step_defs/packaging_ci/test_docs_guides_and_real_e2e.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement Playwright real-input/screenshot assertions, `HelpLinker` updates, and documentation refresh**

- [ ] **Step 4: Run full validation gate (`./scripts/validate_all.sh` + live Tier 2 `gui_e2e`)**
  Run: `./scripts/validate_all.sh` and `uv run pytest -m gui_e2e -v --tb=short` (capturing `1280x800` & `375x667` screenshots under `/tmp/opencode-$USER/e2e-screenshots/` for visual inspection).

- [ ] **Step 5: Commit**
  Commit: `docs(e2e): add real-input Playwright checks, HelpLinker mappings, and target guides`
