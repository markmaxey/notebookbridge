# Capabilities 33, 34 & 35 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver an uncompacted YAML-indexed Source Library with content-addressed blobs and an atomic bipartite multi-notebook sync ledger (Capability 33), zero-blocker OS-standard storage defaults, streamlined plain-language workflows, 6-probe health checks, zero-`gh` bug reporting, and synthetic Python/Pillow test corpora (Capability 34), plus a 5-destination Material 3 Light/Dark desktop/web shell with thread-safe background execution and form ergonomics (Capability 35).

**Architecture:** Extract all business logic, source indexing, composite bundle packing, two-phase selective remote pruning, and multi-notebook compaction/merge orchestration into pure-Python headless services (`SourceLibraryService`, `SyncLedgerService`, `NotebookSyncCoordinator`) shared 1:1 between [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) and passive [Flet](https://flet.dev) `1.1.4` views. Replace split-brain `state.json` stores with a single atomic `sync_ledger.json` + `ledger_audit.jsonl`, replace the legacy 6-workspace shell ([src/notebookbridge/gui/workspaces/README.md](../../../src/notebookbridge/gui/workspaces/README.md)) with a 5-destination Material 3 shell backed by `platformdirs` defaults and pure-I/O worker marshaling in [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py).

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Flet](https://flet.dev) `1.1.4` (`flet-desktop`, `flet-web`), [Playwright](https://playwright.dev), `PyYAML`, `platformdirs>=4.3.0`, [Pillow](https://python-pillow.org), `python-docx`, `openpyxl`, `httpx`, [pytest](https://docs.pytest.org), [pytest-bdd](https://pytest-bdd.readthedocs.io), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/).

**Spec:** [docs/superpowers/specs/2026-12-16-cap33-35-source-library-ux-and-m3-design.md](../specs/2026-12-16-cap33-35-source-library-ux-and-m3-design.md) (`Status: Approved`) and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) (`Capabilities 33–35`).

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Wave 1 — Core Services, Ledger, Config v2 & Deterministic Corpus](#wave-1--core-services-ledger-config-v2--deterministic-corpus)
  - [Task 1.1: Config Schema v2, platformdirs Defaults & Retry Helper](#task-11-config-schema-v2-platformdirs-defaults--retry-helper)
  - [Task 1.2: Bipartite SyncLedgerService & One-Way State Migration](#task-12-bipartite-syncledgerservice--one-way-state-migration)
  - [Task 1.5: Git-Optimal Deterministic Multi-Format Corpus Builders](#task-15-git-optimal-deterministic-multi-format-corpus-builders)
  - [Task 1.3: Uncompacted SourceLibraryService, YAML Frontmatter & CAS Blobs](#task-13-uncompacted-sourcelibraryservice-yaml-frontmatter--cas-blobs)
  - [Task 1.4: Slot-Aware SingleNotebookCompactionEngine & NotebookSyncCoordinator](#task-14-slot-aware-singlenotebookcompactionengine--notebooksynccoordinator)
- [Wave 2 — Legacy Cleanup, Diagnostics, Help Linker & CLI/Adapter Validation](#wave-2--legacy-cleanup-diagnostics-help-linker--cliadapter-validation)
  - [Task 2.1: Atomic Removal of EncryptedVault, ViralityShareEngine & --default-target](#task-21-atomic-removal-of-encryptedvault-viralityshareengine----default-target)
  - [Task 2.2: 6-Probe Health Check, Extended PII Sanitizer, Zero-gh Bug Reporter & HelpLinker](#task-22-6-probe-health-check-extended-pii-sanitizer-zero-gh-bug-reporter--helplinker)
  - [Task 2.3: CLI Subcommands & Adapter Destination Validation](#task-23-cli-subcommands--adapter-destination-validation)
- [Wave 3 — Material 3 Theme, 5-Destination Shell Cutover, Ergonomic Views & Thread Safety](#wave-3--material-3-theme-5-destination-shell-cutover-ergonomic-views--thread-safety)
  - [Task 3.1: Material 3 Theme Module & Atomic 5-Destination Shell Cutover](#task-31-material-3-theme-module--atomic-5-destination-shell-cutover)
  - [Task 3.2: SourceLibraryView & Streamlined ImportExportView (Update Notebook)](#task-32-sourcelibraryview--streamlined-importexportview-update-notebook)
  - [Task 3.3: Headless Compaction/Merge Extraction, Ergonomics & Thread-Safe Views](#task-33-headless-compactionmerge-extraction-ergonomics--thread-safe-views)
  - [Task 3.4: SettingsToolsView, 2-Step Bug Report Modal & Playwright E2E Synchronization](#task-34-settingstoolsview-2-step-bug-report-modal--playwright-e2e-synchronization)
- [Final Wave Verification & Release Readiness Gate](#final-wave-verification--release-readiness-gate)

## Global Constraints

- **Toolchain (`modern-python`):** Use `uv` exclusively (`uv add`, `uv sync --all-groups`, `uv run`). Never create `requirements.txt` or `setup.py`. Maintain Python 3.11+ syntax (`from __future__ import annotations`, built-in generics, `pathlib`) in [src/notebookbridge/](../../../src/notebookbridge/).
- **100% Gherkin BDD AST Compliance:** Every test in [tests/](../../../tests/README.md) must live under the canonical 9-domain taxonomy (`tests/features/<domain>/<topic>.feature` + `tests/step_defs/<domain>/test_<topic>.py`) with zero standalone `def test_*` functions lacking `@scenario` (verified by [tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py](../../../tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py)).
- **Cross-OS & Determinism Rules:** Emit ASCII-only stdout/CLI output (`cp1252` parity), use `threading.Event().wait(delay)` instead of `time.sleep`, enforce `Path.resolve()` + OS-agnostic path assertions, and pass `uv run pytest -p randomly --count=5 <touched_tests>` on every Story.
- **Passive Flet 1.1.4 Views (`.opencode/skills/flet-desktop-ui/SKILL.md`):** Views under [src/notebookbridge/gui/views/](../../../src/notebookbridge/gui/views/README.md) perform zero direct disk/network orchestration; background tasks execute pure I/O via `PipelineCoordinator.run_background_task` returning plain DTOs; UI-loop callbacks guard `.update()` with `getattr(ctrl, "page", None) is not None`; idle/terminal/switch progress resets explicitly to `0.0`; all interactive controls expose distinct `semantics_label` / `tooltip` attributes.
- **Security & Privacy:** Parse/write YAML strictly via `yaml.safe_load` / `yaml.safe_dump`; filter Source Library queries via literal substring search (never raw user regex); scrub `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`, emails, tokens, IPs, and secrets in `sanitize_pii()`; cap `errors.log` in `diagnostics-<timestamp>.zip` at `2 MB` / `5,000` lines and GitHub `issues/new` URLs at `1,800` chars.
- **Per-Task Gate:** Every Story must pass `uv run pytest -q --tb=short --no-cov`, `uv run pytest -p randomly --count=5 <touched_tests>`, `uv run ty check`, and `uv run ruff check . && uv run ruff format --check .` before commit.

## Review Focus

1. **Colons, Windows separators, and quotes in Source Library metadata / ledger keys:** `source_id` values like `https://example.com:8443/docs` or `C:\docs\q&a:draft.md` and titles containing colons/quotes must serialize cleanly via `PyYAML` and `urllib.parse.quote(..., safe="")` `"::"` ledger keys without collisions or frontmatter corruption (pinned in Tasks 1.2 and 1.3).
2. **Crash recovery and missing sibling protection during two-phase selective removal:** Interrupted Phase-2 runs (`pending_delete=True`) must reconcile cleanly on startup/preflight (treating remote `404` as idempotent success), missing sibling payloads must abort before any remote mutation unless `delete_full_bundle=True`, and `50`-source quota ceilings must require `allow_quota_swap=True` (pinned in Task 1.4).
3. **Path traversal (`..`) and empty/punctuation-only destination names:** Inline `+ Create New...` creation and `AppConfig` destination inputs containing `..` segments, empty/punctuation-only titles, or non-writable directories must fail validation inline before any adapter/filesystem mutation (pinned in Tasks 2.3 and 3.2).
4. **Unmounted controls and concurrent trigger races during view switches:** Switching destinations mid-flight or double-clicking async actions must neither mutate controls from worker threads nor raise on detached widgets, and busy button locks must always release in both `on_complete` and `on_error` (pinned in Tasks 3.3 and 3.4).
5. **Windows `ShellExecuteW` limits on Help anchors & Bug Reporter URLs:** `HelpLinker` must resolve valid `file://` / GitHub HTTPS URIs while opening a local HTML anchor viewer without Windows fragment errors, and `GitHubBugReporter.build_github_issue_url()` must never exceed `1,800` characters even with massive tracebacks (pinned in Task 2.2).

## Parallel Execution & Isolation Matrix

Stage D executes across three waves matching [docs/superpowers/specs/2026-12-16-cap33-35-source-library-ux-and-m3-design.md](../specs/2026-12-16-cap33-35-source-library-ux-and-m3-design.md). Units marked **Parallel across worktrees** or **Parallel within worktree (disjoint files)** must use separate `general` subagents (`Flash` default) with Coordinator-serialized commits/merges.

| Wave | Task / Story | Feature(s) | Execution Mode | Dependencies | Disjoint File Scope / Serialization Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **1.1** Config v2 & `platformdirs` | `34.2`, `35.1` | **Parallel across worktrees** (with 1.2, 1.5) | None | `pyproject.toml`, `uv.lock`, `atomic_json_state.py`, `gui/config.py` |
| **1** | **1.2** `SyncLedgerService` | `33.2`, `33.3` | **Parallel across worktrees** (with 1.1, 1.5) | Uses `atomic_replace_with_retry` (merge 1.1 first or stub-free import after 1.1) | `services/sync_ledger.py` (Note: run/merge 1.1 before final integration of 1.2 if sharing `atomic_json_state.py`, or run 1.2 in parallel once 1.1 lands `atomic_replace_with_retry`) |
| **1** | **1.5** Synthetic Corpus Builders | `34.5` | **Parallel across worktrees** (with 1.1, 1.2, 1.3) | None | `tests/fixtures/corpus/builders.py`, `tests/fixtures/README.md`, `test_git_optimal_test_corpus.py` |
| **1** | **1.3** `SourceLibraryService` | `33.1`, `33.3` | **Sequential** (after 1.2) | 1.2 (`SyncMappingLedger`, `SyncLedgerService`) | `domain/models.py`, `services/source_library.py`, `test_source_library_metadata.py` |
| **1** | **1.4** Compaction & `NotebookSyncCoordinator` | `33.2`, `33.3` | **Sequential** (after 1.1, 1.2, 1.3) | 1.1, 1.2, 1.3 | `domain/exceptions.py`, `services/notebook_compaction.py`, `services/notebook_sync_coordinator.py`, `test_multi_notebook_sync_ledger.py`, `test_selective_source_pruning.py` |
| **2** | **2.1** Legacy Vault/Virality Removal | `34.1` | **Sequential** (Wave 2 gate) | Wave 1 merged | Deletes `encrypted_vault.py`, `virality.py`, `--default-target`, decouples `setup_presets.py`, updates/deletes retired tests |
| **2** | **2.2** Health Check, Diagnostics, Bug Reporter & HelpLinker | `34.3`, `34.4` | **Parallel within worktree** (with 2.3, after 2.1) | 2.1 | `services/validation.py`, `utils/diagnostics.py`, `cli/bug_reporter.py`, `gui/help_linker.py`, `test_consolidated_health_and_bug_report.py` |
| **2** | **2.3** CLI Subcommands & Adapter Validation | `33.1`–`33.4`, `34.2` | **Parallel within worktree** (with 2.2, after 2.1) | 2.1, Wave 1 | `cli/__init__.py`, `adapters/target_provider.py`, `gui/targets.py`, `test_jit_destination_creation.py` |
| **3** | **3.1** M3 Theme & Atomic 5-Dest Shell Cutover | `34.1`, `34.4`, `35.1` | **Sequential** (Wave 3 anchor) | Wave 2 merged | `gui/theme.py`, `gui/config.py` (drop shims), `gui/state.py`, `gui/universal_app.py`, deletes `gui/workspaces/`, updates Cap 32 shell/import tests & docs |
| **3** | **3.2** `SourceLibraryView` & `ImportExportView` | `33.1`–`33.4`, `34.2`, `35.2`, `35.3` | **Parallel within worktree** (with 3.3, after 3.1) | 3.1 | `gui/views/source_library.py`, `gui/views/import_export.py`, `gui/pipeline.py` (Coordinator-serialized if touched) |
| **3** | **3.3** `CompactNotebookView`, `MergeNotebooksView` & Coordinator Extraction | `35.2`, `35.3` | **Parallel within worktree** (with 3.2, after 3.1) | 3.1 | `services/notebook_sync_coordinator.py`, `gui/views/compact_notebook.py`, `gui/views/merge_notebooks.py`, `test_gui_ergonomics_and_copy.py`, `test_gui_async_and_service_boundaries.py` |
| **3** | **3.4** `SettingsToolsView` & Playwright E2E Sync | `34.3`, `34.4`, `35.1`–`35.3` | **Sequential** (after 3.2, 3.3) | 3.2, 3.3 | `gui/views/settings_tools.py`, `gui/diagnostics.py`, `tests/e2e/gui/*`, `test_gui_navigation_scroll_and_help_e2e.py` |

*Execution note:* Task **1.5** has zero code dependencies and runs immediately in parallel with **1.1** (`git worktree` / OpenCode worktree). Once **1.1** exports `atomic_replace_with_retry`, **1.2** can run in parallel with **1.5** if **1.5** is still running; **2.2** and **2.3** touch strictly disjoint files and run in parallel with Coordinator-serialized commits; **3.2** and **3.3** touch strictly disjoint view files (with any shared `gui/pipeline.py` or `services/notebook_sync_coordinator.py` interface clearly pinned in Task 3.1/3.2/3.3 Interfaces blocks) and run in parallel with Coordinator-serialized commits.

---

## Wave 1 — Core Services, Ledger, Config v2 & Deterministic Corpus

### Task 1.1: Config Schema v2, `platformdirs` Defaults & Retry Helper

**Files:**
- Modify: `pyproject.toml`, `uv.lock`
- Modify: `src/notebookbridge/adapters/atomic_json_state.py`
- Modify: `src/notebookbridge/gui/config.py`
- Modify: `tests/features/setup_presets/gui_storage_config.feature`, `tests/step_defs/setup_presets/test_gui_storage_config.py`
- Create: `tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py` (binding config/storage scenario of [tests/features/setup_presets/zero_blocker_jit_defaults.feature](../../../tests/features/setup_presets/zero_blocker_jit_defaults.feature); GUI launch scenario finalized in Task 3.2)

**Interfaces:**
- Consumes: `platformdirs.user_data_dir`, `platformdirs.user_downloads_dir`
- Produces:
  - `atomic_replace_with_retry(temp_path: Path, target_path: Path, backoff_delays: tuple[float, ...] = (0.02, 0.04, 0.08, 0.16, 0.20)) -> None` in [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py)
  - `resolve_default_storage_roots() -> tuple[Path, Path, Path]` returning `(workspace_dir, state_dir, downloads_dir)` in [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py)
  - `AppConfig` (`schema_version: int = 2`, `theme_mode: str = "system"`, `workspace_dir`, `state_dir`, `downloads_dir`, plus temporary Wave 1–2 compatibility attributes `setup_completed: bool = False`, `default_export_target: str = "disk_only"` removed in Task 3.1)
  - `AppConfigStore.are_configured_paths_writable(self) -> bool` (auto-initializes `workspace_dir`, `state_dir`, `downloads_dir` and returns writability; legacy `is_setup_complete_and_writable()` delegates during Waves 1–2)

- [ ] **Step 1: Add `platformdirs>=4.3.0` via `uv`**

Run: `uv add "platformdirs>=4.3.0" && uv sync --all-groups`
Expected: `pyproject.toml` and `uv.lock` updated cleanly with zero `requirements.txt` or `setup.py`.

- [ ] **Step 2: Write failing BDD step tests for Task 1.1**

In `tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py`, bind `@scenario` to `Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker` and `Prompt only for the specific missing credential or path at the moment an action needs it` (initial storage/config assertions in Task 1.1; GUI shell assertions extended in Task 3.2). Assert:
- Fresh environment (no `~/.notebookbridge/` and no `NOTEBOOKBRIDGE_CONFIG_PATH`) resolves `workspace_dir`, `state_dir` under `platformdirs.user_data_dir("NotebookBridge")` and `downloads_dir` under `platformdirs.user_downloads_dir()` and auto-creates them via `are_configured_paths_writable()`.
- Existing `~/.notebookbridge/` directory with `config.json`, `workspace/`, or `state/` is preserved automatically instead of switching to `platformdirs`.
- `AppConfig.from_dict({"theme_mode": "invalid"})` normalizes `theme_mode` to `"system"`, while `"dark"` / `"light"` are preserved; `schema_version` defaults to `2`.
- `atomic_replace_with_retry` retries `PermissionError` using `threading.Event().wait` (not `time.sleep`).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py -v --no-cov`
Expected: FAIL because `resolve_default_storage_roots`, `atomic_replace_with_retry`, `theme_mode`, and `are_configured_paths_writable` do not exist yet.

- [ ] **Step 4: Implement `atomic_replace_with_retry` and `AppConfig` v2 + `platformdirs`**

1. In [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py): replace `_replace_with_retry` with public `atomic_replace_with_retry` using `threading.Event().wait(delay)` (removing `import time`), keep `_replace_with_retry = atomic_replace_with_retry` alias if any internal caller references it.
2. In [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py):
   - Import `atomic_replace_with_retry` from `notebookbridge.adapters.atomic_json_state` and `platformdirs`.
   - Implement `resolve_default_storage_roots()`: if `(Path.home() / ".notebookbridge").exists()` and any of `config.json`, `workspace`, `state` exists there, use `Path.home() / ".notebookbridge" / ...`; otherwise use `Path(platformdirs.user_data_dir("NotebookBridge")) / "workspace"`, `.../state`, and `Path(platformdirs.user_downloads_dir()) / "NotebookBridge"`.
   - Add `theme_mode: str = "system"` to `AppConfig`, normalize against `{"system", "light", "dark"}` in `from_dict`, bump `schema_version: int = 2`, retain temporary `setup_completed: bool = False` and `default_export_target: str = "disk_only"` compatibility fields for Cap 32 tests until Task 3.1, and implement `AppConfigStore.are_configured_paths_writable()`.

- [ ] **Step 5: Verify Task 1.1 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py tests/step_defs/setup_presets/test_gui_storage_config.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass (zero bare `test_*` functions).
Commit: `git add pyproject.toml uv.lock src/notebookbridge/adapters/atomic_json_state.py src/notebookbridge/gui/config.py tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py tests/step_defs/setup_presets/test_gui_storage_config.py && git commit -m "feat(config): add schema v2, platformdirs defaults, and Event-based atomic replace"`

---

### Task 1.2: Bipartite `SyncLedgerService` & One-Way State Migration

**Files:**
- Create: `src/notebookbridge/services/sync_ledger.py`
- Create: `tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py` (ledger persistence & migration steps; full coordinator scenarios completed in Task 1.4)

**Interfaces:**
- Consumes: `atomic_replace_with_retry` from [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py), `AtomicJsonStateRepository`
- Produces in `src/notebookbridge/services/sync_ledger.py`:
  - `make_entry_key(normalized_source_id: str, part_index: int, target_type: str, notebook_slug: str) -> str` (joins `urllib.parse.quote(str(part), safe="")` with `"::"`)
  - `make_bundle_key(target_type: str, notebook_slug: str, bundle_id: str) -> str`
  - `SyncLedgerEntry`, `BundleManifest`, `LedgerAuditRecord`, `SyncMappingLedger(schema_version: int = 1, entries: dict[str, SyncLedgerEntry], bundles: dict[str, BundleManifest])` (exact fields per Spec Detailed Implementation Plan)
  - `SyncLedgerService(state_dir: Path | str)`:
    - `load_ledger() -> SyncMappingLedger` (auto-runs `migrate_from_legacy_state()` once if `sync_ledger.json` is absent)
    - `save_ledger(ledger: SyncMappingLedger) -> Path` (atomic via `atomic_replace_with_retry`)
    - `append_audit(record: LedgerAuditRecord) -> None` (appends JSON line to `ledger_audit.jsonl`)
    - `commit_export_mapping(notebook_slug: str, target_type: str, entries: Sequence[SyncLedgerEntry], bundles: Sequence[BundleManifest] = (), txn_id: str | None = None) -> SyncMappingLedger`
    - `get_linked_notebooks(source_id: str) -> tuple[str, ...]`
    - `mark_pending_delete(target_type: str, notebook_slug: str, bundle_id: str, replacement_bundle: BundleManifest | None = None) -> SyncMappingLedger`
    - `clear_pending_delete(target_type: str, notebook_slug: str, bundle_id: str) -> SyncMappingLedger`
    - `migrate_from_legacy_state(state_dir: Path | None = None) -> SyncMappingLedger`

- [ ] **Step 1: Write failing BDD tests for bipartite ledger keys, migration & audit log**

Bind `@scenario`s in `tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py` (using initial scenarios + placeholder/shared steps for Task 1.4). Pin Review Focus #1:
- URLs and Windows paths containing colons (`https://example.com:8443/doc`, `C:\docs\a:b.md`) encode into unambiguous `"::"` keys via `make_entry_key` without collisions.
- `migrate_from_legacy_state` imports `<state_dir>/notebooks/<slug>/state.json` under `<slug>` and `<state_dir>/state.json` under `"default"` with zero cross-contamination, synthesizing `BundleManifest(bundle_id=f"legacy_{entry.notebooklm_id or entry.source_id}", generation=1, remote_source_id=entry.notebooklm_id, member_source_ids=[entry.source_id], member_content_hashes={entry.source_id: str(entry.content_hash)}, word_count=0, pending_delete=False)`.
- `commit_export_mapping` persists `sync_ledger.json` (`schema_version: 1`) and appends `LedgerAuditRecord` lines to `ledger_audit.jsonl`.

- [ ] **Step 2: Run test to verify Red failure**

Run: `uv run pytest tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py -v --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'notebookbridge.services.sync_ledger'`.

- [ ] **Step 3: Implement `src/notebookbridge/services/sync_ledger.py`**

Implement all dataclasses, `urllib.parse.quote(..., safe="")` composite key builders, `load_ledger`, `save_ledger`, `append_audit`, `commit_export_mapping`, `get_linked_notebooks`, `mark_pending_delete`, `clear_pending_delete`, and one-way `migrate_from_legacy_state`.

- [ ] **Step 4: Verify Task 1.2 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py -p randomly --count=5 -q --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/services/sync_ledger.py tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py && git commit -m "feat(ledger): implement bipartite SyncLedgerService and legacy state migration"`

---

### Task 1.5: Git-Optimal Deterministic Multi-Format Corpus Builders

**Files:**
- Create: `tests/fixtures/corpus/__init__.py`
- Create: `tests/fixtures/corpus/builders.py`
- Create: `tests/fixtures/corpus/README.md`
- Modify: `tests/fixtures/README.md`
- Create: `tests/step_defs/packaging_ci/test_git_optimal_test_corpus.py` (binding [tests/features/packaging_ci/git_optimal_test_corpus.feature](../../../tests/features/packaging_ci/git_optimal_test_corpus.feature))
- Modify: `tests/conftest.py` (expose session-scoped `synthetic_corpus` fixture calling `build_all_corpus_artifacts(tmp_path_factory.getbasetemp() / "corpus")`)

**Interfaces:**
- Consumes: `PIL` ([Pillow](https://python-pillow.org)), `docx` (`python-docx`), `openpyxl`, stdlib `wave`, `struct`
- Produces in `tests/fixtures/corpus/builders.py`:
  - `CorpusArtifacts` dataclass (`root_dir: Path`, `pdf_path: Path`, `ocr_pdf_path: Path`, `docx_path: Path`, `xlsx_path: Path`, `wav_path: Path`)
  - `build_valid_pdf(output_path: Path, text: str = ...) -> Path` (dynamically computes exact byte `xref` offsets)
  - `build_scanned_ocr_pdf(output_path: Path, text: str = "NOTEBOOKBRIDGE OCR CORPUS") -> Path` (renders high-contrast black-on-white 300 DPI raster via `ImageFont.load_default(size=32)` and embeds into PDF — zero `/usr/share/fonts/` paths)
  - `build_docx(output_path: Path, ...) -> Path`
  - `build_xlsx(output_path: Path, ...) -> Path`
  - `build_wav(output_path: Path, duration_seconds: float = 0.25, sample_rate: int = 16000) -> Path` (16kHz mono 16-bit PCM)
  - `build_all_corpus_artifacts(output_dir: Path | None = None) -> CorpusArtifacts` (defaults to `Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "corpus"` outside pytest)

- [ ] **Step 1: Write failing BDD test in `tests/step_defs/packaging_ci/test_git_optimal_test_corpus.py`**

Bind `@scenario` to `"Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots"`. Verify:
- All 5 generated binary files exist under `tmp_path_factory.getbasetemp() / "corpus"` (not inside the Git working tree).
- `CompositeDocumentParser` / `pdfplumber` parses `pdf_path`, `docx_path`, `xlsx_path`; `wave.open` reads `16000` Hz mono PCM from `wav_path`; `ocr_pdf_path` yields valid PDF/raster bytes readable by `Pillow` / `OCREngineAdapter` (or `pdfplumber`).
- `tests/fixtures/sample_sources/` contains only lightweight UTF-8 text/HTML/JSON snapshots.

- [ ] **Step 2: Run test to verify Red failure**

Run: `uv run pytest tests/step_defs/packaging_ci/test_git_optimal_test_corpus.py -v --no-cov`
Expected: FAIL (`ModuleNotFoundError: No module named 'tests.fixtures.corpus'`).

- [ ] **Step 3: Implement `tests/fixtures/corpus/builders.py`, `tests/conftest.py` fixture, and `README.md` indexes**

Ensure `tests/fixtures/corpus/README.md` is linked from `tests/fixtures/README.md` (required by `scripts/verify_docs_integrity.py`) and zero hardcoded Linux font paths are used.

- [ ] **Step 4: Verify Task 1.5 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/packaging_ci/test_git_optimal_test_corpus.py -p randomly --count=5 -q --no-cov
uv run python scripts/verify_docs_integrity.py
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add tests/fixtures/ tests/conftest.py tests/step_defs/packaging_ci/test_git_optimal_test_corpus.py && git commit -m "test(corpus): add deterministic cross-OS Python/Pillow synthetic binary builders"`

---

### Task 1.3: Uncompacted `SourceLibraryService`, YAML Frontmatter & CAS Blobs

**Files:**
- Modify: `src/notebookbridge/domain/models.py` (add `SourceLibraryEntry`, `BlobMetadataRecord` per Logical View, or export from `domain/models.py` + `services/source_library.py`)
- Create: `src/notebookbridge/services/source_library.py`
- Create: `tests/step_defs/sources_discovery/test_source_library_metadata.py` (binding [tests/features/sources_discovery/source_library_metadata.feature](../../../tests/features/sources_discovery/source_library_metadata.feature))

**Interfaces:**
- Consumes: `SourceDocument`, `ContextMetadata`, `ContentHash` ([src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)), `SyncMappingLedger` (`src/notebookbridge/services/sync_ledger.py`)
- Produces in `src/notebookbridge/services/source_library.py`:
  - `SourceLibraryEntry`, `SourceFilterCriteria`, `BlobMetadataRecord`, `BlobRefcountRecord` (exact typed fields from Spec Detailed Implementation Plan)
  - `SourceLibraryService`:
    - `index_workspace(workspace_dir: Path, ledger: SyncMappingLedger | None = None) -> list[SourceLibraryEntry]` (recursively scans `.md`, skips dot-directories such as `.library/`, `.git/`, enriches `linked_notebooks` in-memory from `ledger`)
    - `write_source(doc: SourceDocument, workspace_dir: Path, *, tags: Sequence[str] = (), relative_subdir: str = "") -> Path` (writes `PyYAML` `yaml.safe_dump` frontmatter preserving `ContextMetadata` + `.library/blobs/<sha256>` + `.library/blobs/<sha256>.meta.json`)
    - `compute_body_content_hash(raw_markdown: str) -> tuple[ContentHash, ContentHash]` (hashes raw body bytes only, excluding YAML frontmatter)
    - `filter_and_sort(entries: Sequence[SourceLibraryEntry], criteria: SourceFilterCriteria) -> list[SourceLibraryEntry]` (`start > end` raises `ValidationError`; literal substring search only)
    - `resolve_blob_document(sha256: str, workspace_dir: Path) -> SourceDocument | None`
    - `inspect_blob_refcounts(workspace_dir: Path, active_ledger: SyncMappingLedger) -> list[BlobRefcountRecord]`
    - `tombstone_and_vacuum(source_ids: Sequence[str], active_ledger: SyncMappingLedger, workspace_dir: Path) -> list[Path]` (deletes `.library/blobs/<sha256>` + `.meta.json` only when active bundle refcount == `0`)

- [ ] **Step 1: Write failing BDD tests in `tests/step_defs/sources_discovery/test_source_library_metadata.py`**

Bind both scenarios of [tests/features/sources_discovery/source_library_metadata.feature](../../../tests/features/sources_discovery/source_library_metadata.feature). Pin Review Focus #1 & edge cases:
- Titles/URLs with colons and quotes round-trip via `PyYAML` without breaking frontmatter.
- `.library/blobs/<sha256>` files are never indexed as `.md` sources.
- Changing YAML `tags` or `title` does NOT alter `content_hash` or `logical_hash`; `linked_notebooks` is never written to `.md` frontmatter.
- Invalid date range (`original_start > original_end`) raises `ValidationError`; literal substring search (`"c++ [v1]"`) does not trigger regex syntax errors.
- `tombstone_and_vacuum` preserves tombstoned blobs while referenced in `active_ledger.bundles` and deletes blob + `.meta.json` when refcount reaches `0`.

- [ ] **Step 2: Run test to verify Red failure**

Run: `uv run pytest tests/step_defs/sources_discovery/test_source_library_metadata.py -v --no-cov`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `src/notebookbridge/services/source_library.py` & domain records**

Add `BlobMetadataRecord` / `SourceLibraryEntry` (as specified) and implement `SourceLibraryService` using `yaml.safe_load` / `yaml.safe_dump` exclusively.

- [ ] **Step 4: Verify Task 1.3 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/sources_discovery/test_source_library_metadata.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/domain/models.py src/notebookbridge/services/source_library.py tests/step_defs/sources_discovery/test_source_library_metadata.py && git commit -m "feat(library): implement SourceLibraryService with PyYAML frontmatter and CAS blobs"`

---

### Task 1.4: Slot-Aware `SingleNotebookCompactionEngine` & `NotebookSyncCoordinator`

**Files:**
- Modify: `src/notebookbridge/domain/exceptions.py` (add `NotebookCapacityExceededError(ValidationError)`)
- Modify: `src/notebookbridge/services/notebook_compaction.py`
- Create: `src/notebookbridge/services/notebook_sync_coordinator.py`
- Modify: `tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py` (complete both scenarios of [tests/features/processing_targets/multi_notebook_sync_ledger.feature](../../../tests/features/processing_targets/multi_notebook_sync_ledger.feature))
- Create: `tests/step_defs/processing_targets/test_selective_source_pruning.py` (bind both scenarios of [tests/features/processing_targets/selective_source_pruning.feature](../../../tests/features/processing_targets/selective_source_pruning.feature))

**Interfaces:**
- Consumes: `SourceLibraryService`, `SyncLedgerService`, `SingleNotebookCompactionEngine`, `ConsolidationService`, `TargetProvider`
- Produces:
  - `NotebookCapacityExceededError` in [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py)
  - `LocalNotebookExporter.format_yaml_frontmatter` using `yaml.safe_dump`, `SingleNotebookCompactionEngine.compute_slot_aware_max_words(existing_bundle_count: int, total_words: int, configured_max_words: int = 450_000) -> int` and `split_oversized_document(doc: SourceDocument, max_words: int = 450_000) -> list[SourceDocument]` in [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)
  - `NotebookSyncCoordinator(library_service, ledger_service, compaction_engine=None, consolidation_engine=None)` in `src/notebookbridge/services/notebook_sync_coordinator.py` with DTOs (`ExportTargetRequest`, `ExportBatchResult`, `SelectiveRemovalPreview`, `SelectiveRemovalResult`, `LocalDeletionPlan`, `LocalDeletionResult`) and methods (`execute_export`, `reconcile_pending_deletes`, `preview_selective_removal`, `remove_sources_from_notebook`, `plan_local_deletion`, `delete_local_sources`)

- [ ] **Step 1: Write failing BDD tests for multi-notebook sync & two-phase selective removal**

Complete `tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py` and create `tests/step_defs/processing_targets/test_selective_source_pruning.py`. Pin Review Focus #2:
- Local disk sources remain uncompacted (`compact=False`) with full `PyYAML` frontmatter and `.library/blobs/<sha256>` + `.meta.json`.
- NotebookLM packing obeys `available_slots = max(1, 45 - existing_bundle_count)` and splits documents `> 450_000` words into `part_index = 1..K`; raises `NotebookCapacityExceededError` when `existing_bundle_count >= 45` or `math.ceil(total_words / available_slots) > 450_000`.
- Multi-target `execute_export` commits ledger entries **per target**, isolating partial failures into `ExportBatchResult.failed_targets` (`retry_failed_only` eligible).
- `remove_sources_from_notebook` resolves surviving siblings from `.library/blobs/<sha256>` + `.meta.json` even after local `.md` deletion, uploads `B1'` (Phase 1) before deleting `B1` (Phase 2), leaves `B2` and `Notebook Beta` untouched, aborts before remote writes if any sibling is missing unless `delete_full_bundle=True`, handles `50`-source quota ceiling via `NotebookCapacityExceededError` unless `allow_quota_swap=True`, and `reconcile_pending_deletes()` cleans interrupted Phase-2 `pending_delete=True` bundles (treating `404` as clean).
- `delete_local_sources(..., remove_remote=False)` captures per-file `PermissionError` without crashing and keeps blobs until active bundle refcount reaches `0`.

- [ ] **Step 2: Run tests to verify Red failure**

Run: `uv run pytest tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py tests/step_defs/processing_targets/test_selective_source_pruning.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement compaction slot/YAML upgrades & `NotebookSyncCoordinator`**

Update `domain/exceptions.py`, `services/notebook_compaction.py`, and implement `services/notebook_sync_coordinator.py` cleanly keeping single-notebook packing in `SingleNotebookCompactionEngine` and cross-notebook orchestration in `NotebookSyncCoordinator`.

- [ ] **Step 4: Verify Task 1.4 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/processing_targets/test_multi_notebook_sync_ledger.py tests/step_defs/processing_targets/test_selective_source_pruning.py tests/step_defs/processing_targets/test_notebook_compaction.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/domain/exceptions.py src/notebookbridge/services/notebook_compaction.py src/notebookbridge/services/notebook_sync_coordinator.py tests/step_defs/processing_targets/ && git commit -m "feat(sync): add NotebookSyncCoordinator, slot-aware compaction, and two-phase selective pruning"`

---

## Wave 2 — Legacy Cleanup, Diagnostics, Help Linker & CLI/Adapter Validation

### Task 2.1: Atomic Removal of `EncryptedVault`, `ViralityShareEngine` & `--default-target`

**Files:**
- Delete: `src/notebookbridge/presets/encrypted_vault.py`, `src/notebookbridge/presets/virality.py`
- Modify: `src/notebookbridge/presets/__init__.py`, `src/notebookbridge/presets/README.md`
- Modify: `src/notebookbridge/gui/workspaces/setup_presets.py` (temporary stub/decouple until Task 3.1 removes `gui/workspaces/`)
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (remove `--default-target` and `ALLOWED_DEFAULT_TARGETS`)
- Delete: `tests/features/security_resilience/encrypted_vault.feature`, `tests/step_defs/security_resilience/test_encrypted_vault.py`, `tests/features/setup_presets/presets_virality.feature`, `tests/step_defs/setup_presets/test_presets_virality.py`, `tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature`, `tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py`
- Modify: `tests/features/README.md`, `tests/features/security_resilience/README.md`, `tests/features/setup_presets/README.md`, `tests/step_defs/README.md`, `tests/step_defs/security_resilience/README.md`, `tests/step_defs/setup_presets/README.md`
- Modify: `tests/features/e2e/gui_production_parity_ux.feature`, `tests/step_defs/e2e/test_gui_production_parity_ux.py`, `tests/features/setup_presets/gui_setup_presets_vault.feature`, `tests/step_defs/setup_presets/test_gui_setup_presets_vault.py`, `tests/features/core_domain/cli_use_case_parity.feature`, `tests/step_defs/core_domain/test_cli_use_case_parity.py`
- Modify: `docs/adr/0009-wsjf-feature-prioritization-matrix.md` or `docs/archive/wsjf/completed-capabilities.md` ONLY if traceability references deleted `.feature` files (check `verify_docs_integrity.py`!)

- [ ] **Step 1: Audit all imports/references to `encrypted_vault`, `virality`, and `--default-target`**

Run: `uv run python -c "import pathlib; ..."` or `grep` across `src/`, `tests/`, `docs/` for `encrypted_vault`, `virality`, `EncryptedVault`, `ViralityShareEngine`, `default-target`, `ALLOWED_DEFAULT_TARGETS`, `gui_cli_parity_and_quick_ingest`.

- [ ] **Step 2: Atomically remove retired modules, `--default-target`, and retired tests**

- Delete `encrypted_vault.py`, `virality.py`, and the 3 retired `.feature` / `test_*.py` pairs.
- Update `presets/__init__.py`, `presets/README.md`, `gui/workspaces/setup_presets.py` (replace vault/virality attributes with minimal non-breaking `None` / removed UI stubs until Task 3.1 deletes `gui/workspaces/`), `cli/__init__.py` (remove `--default-target`), and the 3 remaining `.feature`/`test_*.py` suites (`gui_production_parity_ux`, `gui_setup_presets_vault`, `cli_use_case_parity`), plus folder `README.md` indexes.

- [ ] **Step 3: Verify Task 2.1 gate and commit**

Run:
```bash
uv run python scripts/verify_docs_integrity.py
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: `verify_docs_integrity.py`, full `pytest`, `ty check`, and `ruff` pass Green.
Commit: `git add -A && git commit -m "refactor(presets): remove retired EncryptedVault, ViralityShareEngine, and --default-target"`

---

### Task 2.2: 6-Probe Health Check, Extended PII Sanitizer, Zero-`gh` Bug Reporter & `HelpLinker`

**Files:**
- Modify: [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)
- Modify: [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py)
- Modify: [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
- Modify: [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)
- Create: `tests/step_defs/monitoring_diagnostics/test_consolidated_health_and_bug_report.py` (binding [tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature](../../../tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature))
- Modify: `tests/step_defs/setup_presets/test_gui_help_linker.py`, `tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py`, [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/USE_CASES_GUI.md](../../../docs/USE_CASES_GUI.md)

**Interfaces:**
- Consumes: `resolve_default_playwright_profile_dir` ([src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)), `AppConfigStore`
- Produces:
  - `HealthCheckProbe`, `SystemHealthReport`, and synchronous `PreflightValidator.run_health_check(workspace_dir: Path | str | None = None, state_dir: Path | str | None = None, downloads_dir: Path | str | None = None, user_data_dir: Path | str | None = None, network_timeout: float = 1.0) -> SystemHealthReport` in [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)
  - `DiagnosticExporter.collect_system_info()` (`"package": "notebookbridge"`), `2 MB` / `5,000`-line `errors.log` cap, and `sanitize_pii()` tokenizing `<DATA_DIR>`, `<CONFIG_DIR>`, `<USER>`, `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA` in [src/notebookbridge/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py)
  - `GitHubBugReporter.MAX_ISSUE_URL_CHARS = 1800` in [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
  - `HelpTopic` expanded with `UPDATE_NOTEBOOK`, `SOURCE_LIBRARY`, `COMPACT_NOTEBOOK`, `MERGE_NOTEBOOKS`, `SETTINGS_TOOLS`, `HEALTH_CHECK`, `BUG_REPORT` (retaining non-UC aliases `PREFLIGHT_HEALTH`, `STATE_STORAGE`, `SYNC_ERRORS`, `OBSIDIAN_EXPORT`), `HelpLinker.get_documentation_url()` returning `file://` URI (or GitHub HTTPS fallback), and `HelpLinker.open_topic(topic: HelpTopic | str) -> bool` rendering a local HTML viewer with matching `id="<anchor>"` targets in [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py).

- [ ] **Step 1: Write failing BDD tests for 6-probe health, PII zip/URL caps & HelpLinker anchors**

Create `tests/step_defs/monitoring_diagnostics/test_consolidated_health_and_bug_report.py` and extend `tests/step_defs/setup_presets/test_gui_help_linker.py`. Pin Review Focus #5:
- `run_health_check()` runs 6 synchronous probes (`disk_space`, `writable_paths`, `playwright_profile`, `session_health`, `tesseract_ocr`, `network`), classifying missing [Tesseract](https://github.com/tesseract-ocr/tesseract) as `"WARN"` (not `"FAIL"`), respecting `<= 1.0s` network timeout, and defaulting session check to `resolve_default_playwright_profile_dir()`.
- `DiagnosticExporter.export_bundle()` outputs `"package": "notebookbridge"`, caps `errors.log` to trailing `2 MB` / `5,000` lines, and `sanitize_pii()` replaces `HOME` / `USERPROFILE` / `LOCALAPPDATA` / `APPDATA` / `<DATA_DIR>` / `<CONFIG_DIR>` / `<USER>`.
- `GitHubBugReporter.build_github_issue_url()` produces URL `<= 1800` chars even with a `50 KB` traceback body.
- `HelpLinker.get_documentation_url()` returns valid `file://` URI (or GitHub HTTPS fallback when `docs_dir` absent) with verified heading anchor; `open_topic()` writes/opens rendered HTML anchor viewer without passing `#fragment` directly to Windows `ShellExecuteW`.

- [ ] **Step 2: Run tests to verify Red failure**

Run: `uv run pytest tests/step_defs/monitoring_diagnostics/test_consolidated_health_and_bug_report.py tests/step_defs/setup_presets/test_gui_help_linker.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement Task 2.2 modules and sync Help headings**

Implement `validation.py`, `diagnostics.py`, `bug_reporter.py`, and `help_linker.py`. Ensure [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) and [docs/USE_CASES_GUI.md](../../../docs/USE_CASES_GUI.md) include the target anchors (keeping Cap 32 `UC1`–`UC3` anchors or updating `test_use_case_docs_and_diagrams.py` `file://` URI parsing cleanly until Task 3.1 completes the full 5-destination doc rebrand).

- [ ] **Step 4: Verify Task 2.2 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/monitoring_diagnostics/test_consolidated_health_and_bug_report.py tests/step_defs/setup_presets/test_gui_help_linker.py tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/services/validation.py src/notebookbridge/utils/diagnostics.py src/notebookbridge/cli/bug_reporter.py src/notebookbridge/gui/help_linker.py docs/USER_GUIDE.md docs/USE_CASES_GUI.md tests/step_defs/ -m "feat(diagnostics): add 6-probe health check, PII caps, zero-gh bug URL, and HelpLinker HTML anchor viewer"`

---

### Task 2.3: CLI Subcommands & Adapter Destination Validation

**Files:**
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)
- Modify: [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
- Modify: [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py)
- Create: `tests/step_defs/setup_presets/test_jit_destination_creation.py` (binding [tests/features/setup_presets/jit_destination_creation.feature](../../../tests/features/setup_presets/jit_destination_creation.feature) headless/adapter steps; GUI checklist assertions completed in Task 3.2)

**Interfaces:**
- Consumes: `SourceLibraryService`, `NotebookSyncCoordinator`, `PreflightValidator.run_health_check`, `GitHubBugReporter`
- Produces:
  - `validate_destination_name(title: str) -> str` and `validate_writable_destination_dir(path: Path | str) -> Path` in [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) (rejects empty, whitespace/punctuation-only names, `..` path traversal, and non-writable dirs)
  - Hardened `ensure_notebook_exists(title: str) -> str` across `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, and `ObsidianTargetProvider`
  - CLI subcommands in [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py):
    - `notebookbridge library list [--query ...] [--location ...] [--type ...] [--notebook ...]`
    - `notebookbridge library prune --notebook <slug> --source-id <id>... [--delete-full-bundle] [--allow-quota-swap]`
    - `notebookbridge library delete --source-id <id>... [--remove-remote]`
    - `notebookbridge library reconcile [--notebook <slug>]`
    - `notebookbridge health [--json]`
    - `notebookbridge bug-report --error <msg> [--traceback ...] [--output-zip ...]`

- [ ] **Step 1: Write failing BDD tests for adapter validation & new CLI subcommands**

Create `tests/step_defs/setup_presets/test_jit_destination_creation.py` and add CLI subcommand coverage in `tests/step_defs/core_domain/test_cli_use_case_parity.py`. Pin Review Focus #3:
- Empty strings, punctuation-only names (`"---"`), or `..` segments raise `ValidationError` before `ensure_notebook_exists` makes any HTTP/Playwright/filesystem call.
- `validate_writable_destination_dir` rejects `..` traversal and non-writable targets while creating valid directories cleanly.
- `notebookbridge library list|prune|delete|reconcile`, `notebookbridge health`, and `notebookbridge bug-report` emit ASCII-only output and return exit code `0` / `1` deterministically.

- [ ] **Step 2: Run tests to verify Red failure**

Run: `uv run pytest tests/step_defs/setup_presets/test_jit_destination_creation.py tests/step_defs/core_domain/test_cli_use_case_parity.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement adapter validation & CLI subcommands**

Update [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py), [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py), and [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (removing `config.setup_completed = True` coupling from `handle_setup` as well).

- [ ] **Step 4: Verify Task 2.3 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/setup_presets/test_jit_destination_creation.py tests/step_defs/core_domain/test_cli_use_case_parity.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/cli/__init__.py src/notebookbridge/adapters/target_provider.py src/notebookbridge/gui/targets.py tests/step_defs/setup_presets/test_jit_destination_creation.py tests/step_defs/core_domain/test_cli_use_case_parity.py && git commit -m "feat(cli,targets): add library/health/bug-report CLI commands and destination validation"`

---

## Wave 3 — Material 3 Theme, 5-Destination Shell Cutover, Ergonomic Views & Thread Safety

*Mandatory skill rule for all Wave 3 tasks:* Executors and reviewers MUST load `.opencode/skills/flet-desktop-ui/SKILL.md` (`flet-desktop-ui`), `ux-heuristics`, `refactoring-ui`, and `ux-writing`.

### Task 3.1: Material 3 Theme Module & Atomic 5-Destination Shell Cutover

**Files:**
- Create: `src/notebookbridge/gui/theme.py`
- Modify: [src/notebookbridge/gui/config.py](../../../src/notebookbridge/gui/config.py) (drop temporary `setup_completed` / `default_export_target` fields & `is_setup_complete_and_writable()`; silently ignore/strip legacy JSON keys in `from_dict`)
- Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (5-destination `UseCaseDestination`, remove `WorkspaceName` / `VIEW_ALIASES`, add `SourceLibraryFilterState`, `ClearStagedSnapshot`, plain-language `FriendlyErrorTranslator`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
- Delete: `src/notebookbridge/gui/workspaces/` (all modules + `README.md`)
- Modify: [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), `src/notebookbridge/gui/README.md`, `src/notebookbridge/README.md`
- Create: `src/notebookbridge/gui/views/source_library.py` (minimal shell-mountable view placeholder completed in Task 3.2 so Task 3.1 stays Green cleanly!)
- Create: `tests/step_defs/setup_presets/test_gui_theme_and_navigation.py`, `tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py`
- Modify (Cap 32 shell/import synchronization): `tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py`, `test_universal_cross_platform_gui.py`, `test_gui_6workspace_web_dashboard.py`, `test_gui_setup_presets_vault.py`, `test_jit_setup_wizard_and_bookmarks.py`, `tests/features/setup_presets/gui_state_pipeline.feature` & `test_gui_state_pipeline.py`, `tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py`, `test_use_case_docs_and_diagrams.py`, `test_affinity_docs_semver_mermaid.py`, `tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py`, `test_gui_production_parity_ux.py`, `test_gui_session_determinism.py`, `tests/e2e/test_system_flow.py`, [docs/USE_CASES_GUI.md](../../../docs/USE_CASES_GUI.md), [docs/USE_CASES_CLI.md](../../../docs/USE_CASES_CLI.md), [docs/USE_CASE_TRACEABILITY.md](../../../docs/USE_CASE_TRACEABILITY.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md)

**Interfaces:**
- Consumes: `AppConfigStore.are_configured_paths_writable()`
- Produces:
  - `src/notebookbridge/gui/theme.py`: `THEME_MODES = ("system", "light", "dark")`, `SPACING_XS = 4`, `SPACING_S = 8`, `SPACING_M = 16`, `SPACING_L = 24`, `SPACING_XL = 32`, `MAX_CONTENT_WIDTH = 960`, `SemanticPalette`, `build_light_theme() -> ft.Theme`, `build_dark_theme() -> ft.Theme`, `resolve_flet_theme_mode(mode: str) -> ft.ThemeMode`, `get_semantic_palette(is_dark: bool) -> SemanticPalette`
  - `UseCaseDestination` in [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py): `UPDATE_NOTEBOOK = "Update Notebook"`, `SOURCE_LIBRARY = "Source Library"`, `COMPACT_NOTEBOOK = "Compact a Notebook"`, `MERGE_NOTEBOOKS = "Merge Notebooks"`, `SETTINGS_TOOLS = "Settings & Tools"`
  - `NotebookBridgeUniversalApp`: 5-destination `NavigationRail` + `NavigationBar`, `NotebookBridge` brand header, cached `_cached_views`, `scroll=ft.ScrollMode.AUTO` inside `expand=True` bounded pane, `set_status_bar(..., progress: float = 0.0, indeterminate: bool = False)` (idle reset), zero `Quick Ingest` / `PopupMenuButton` / `Incomplete Setup` / `UC-*` strings, `apply_theme_mode(mode: str) -> None`, `open_source_library_selection_in_update(entries: Sequence[SourceLibraryEntry]) -> None`.

- [ ] **Step 1: Write failing BDD tests for M3 theme parity, 5-dest nav & legacy purge**

Create `tests/step_defs/setup_presets/test_gui_theme_and_navigation.py` (binding [tests/features/setup_presets/gui_theme_and_navigation.feature](../../../tests/features/setup_presets/gui_theme_and_navigation.feature)) and `tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py` (binding [tests/features/setup_presets/gui_streamlining_and_rebrand.feature](../../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature)).

- [ ] **Step 2: Run tests to verify Red failure**

Run: `uv run pytest tests/step_defs/setup_presets/test_gui_theme_and_navigation.py tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement `theme.py`, shell cutover, `gui/workspaces/` deletion & Cap 32 test/doc sync**

Execute the full atomic cutover:
1. Create `src/notebookbridge/gui/theme.py` and stub/shell `src/notebookbridge/gui/views/source_library.py`.
2. Update `gui/config.py`, `gui/state.py`, `gui/universal_app.py`, `utils/packaging.py`, `packaging/notebookbridge.spec`, and delete `src/notebookbridge/gui/workspaces/`.
3. Update all referencing Cap 32 shell/import `.feature` / `test_*.py` suites, `README.md` indexes, and `docs/USER_GUIDE.md` / `docs/USE_CASES_GUI.md` / `docs/USE_CASES_CLI.md` / `docs/USE_CASE_TRACEABILITY.md` to reflect the 5 destinations and verified `HelpLinker` anchors.

- [ ] **Step 4: Verify Task 3.1 gate and commit**

Run:
```bash
uv run python scripts/verify_docs_integrity.py
uv run pytest tests/step_defs/setup_presets/test_gui_theme_and_navigation.py tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add -A && git commit -m "feat(gui): implement M3 theme, 5-destination shell cutover, and retire gui/workspaces"`

---

### Task 3.2: `SourceLibraryView` & Streamlined `ImportExportView` (`Update Notebook`)

**Files:**
- Modify: `src/notebookbridge/gui/views/source_library.py` (complete implementation)
- Modify: [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py)
- Modify: [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (ensure pure-I/O worker DTO marshaling & remove legacy root `state.json` split-brain calls)
- Create: `tests/step_defs/sources_discovery/test_gui_source_library_view.py` *(only if mapped to existing domain `.feature`; otherwise bind GUI Source Library assertions directly inside `test_source_library_metadata.py` / `test_jit_destination_creation.py` / `test_zero_blocker_jit_defaults.py` to maintain strict 1:1 `.feature` parity!)*
- Modify: `tests/step_defs/setup_presets/test_jit_destination_creation.py`, `tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py`, `tests/step_defs/sources_discovery/test_source_library_metadata.py`, `tests/step_defs/sources_discovery/test_gui_sources_discovery_media.py`, `tests/step_defs/processing_targets/test_gui_processing_targets.py`, `tests/step_defs/e2e/test_uc_import_process_export_e2e.py`

**Interfaces:**
- Consumes: `SourceLibraryService`, `SyncLedgerService`, `NotebookSyncCoordinator`, `SemanticPalette` (`gui/theme.py`), `validate_destination_name` / `validate_writable_destination_dir` (`gui/targets.py`)
- Produces:
  - `SourceLibraryView` (`src/notebookbridge/gui/views/source_library.py`): metadata search (`on_submit`), ISO date filters (`start <= end` inline error), location/type/linked-notebook filters, column sort, zero-match `"No local sources match the selected metadata filters"` + `Reset Filters`, multi-select totals, *Add to Notebook(s)* (`app.open_source_library_selection_in_update`), *Remove from Notebook* (modal preview + `"Missing Sibling Sources — Delete Entire Bundle Instead?"` guard), and *Delete Locally* (`"Delete selected local sources?"` dialog with unchecked `[ ] Also remove from linked NotebookLM notebooks`).
  - `ImportExportView` ([src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py)): `Update Notebook` branding, automatic uncompacted Source Library persistence (`"Source Library (Always Saved Uncompacted)"`), Step 3 multi-notebook checklist + inline `+ Create New...` + JIT credential/path prompts, `on_submit` (`Enter`) handlers, bounded Step 1 checklist with text filter, 5-second `SnackBar` (`"Staged sources cleared"`, action `"Undo"`, invalidated on new staging, safe across view switches), `FriendlyErrorTranslator` cards with collapsed `"Technical Details"` `ExpansionTile`, pure I/O background workers with `getattr(ctrl, "page", None) is not None` guard.

- [ ] **Step 1: Extend BDD step tests for `SourceLibraryView` & `ImportExportView`**

Update `tests/step_defs/setup_presets/test_jit_destination_creation.py`, `tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py`, and `tests/step_defs/sources_discovery/test_source_library_metadata.py` (keeping 1:1 `.feature` parity). Pin Review Focus #3:
- Invalid `+ Create New...` name or `..` path highlights inline without invoking adapters.
- `Clear Staged` shows Undo `SnackBar`, restores staged items when clicked even after switching views, and invalidates snapshot if new items are staged.
- All background scanners dispatch via `PipelineCoordinator.run_background_task` without touching `ft.Control` in worker functions.

- [ ] **Step 2: Run targeted tests to verify Red failure**

Run: `uv run pytest tests/step_defs/setup_presets/test_jit_destination_creation.py tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement `SourceLibraryView`, `ImportExportView` & `PipelineCoordinator` updates**

Implement cleanly using `SemanticPalette` / M3 spacing (`4/8/16/24/32`), unique `semantics_label` / `tooltip` on every clickable element, and `scroll=ft.ScrollMode.AUTO` on root columns.

- [ ] **Step 4: Verify Task 3.2 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/setup_presets/test_jit_destination_creation.py tests/step_defs/setup_presets/test_zero_blocker_jit_defaults.py tests/step_defs/sources_discovery/test_source_library_metadata.py tests/step_defs/e2e/test_uc_import_process_export_e2e.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/gui/views/source_library.py src/notebookbridge/gui/views/import_export.py src/notebookbridge/gui/pipeline.py tests/step_defs/ -m "feat(gui): implement SourceLibraryView and Update Notebook JIT ergonomics"`

---

### Task 3.3: Headless Compaction/Merge Extraction, Ergonomics & Thread-Safe Views

**Files:**
- Modify: `src/notebookbridge/services/notebook_sync_coordinator.py` (add `preview_compaction`, `execute_compaction`, `execute_merge` delegated from views)
- Modify: [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py)
- Modify: [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py)
- Create: `tests/step_defs/setup_presets/test_gui_ergonomics_and_copy.py` (binding [tests/features/setup_presets/gui_ergonomics_and_copy.feature](../../../tests/features/setup_presets/gui_ergonomics_and_copy.feature))
- Create: `tests/step_defs/monitoring_diagnostics/test_gui_async_and_service_boundaries.py` (binding [tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature](../../../tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature))
- Modify (if needed for consolidated compaction button / copy): `tests/step_defs/e2e/test_uc_compact_notebook_e2e.py`, `tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py`, `tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py`

**Interfaces:**
- Consumes: `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `PipelineCoordinator.run_background_task`, `SemanticPalette`
- Produces:
  - `NotebookSyncCoordinator.preview_compaction(...)`, `execute_compaction(...)`, `execute_merge(...)` (gating `extracted_documents` fallbacks strictly on `sanitize_notebook_slug(notebook_name) == sanitize_notebook_slug(active_notebook)`, resolving `TD-028` & `TD-029`)
  - `CompactNotebookView`: single `Preview Compaction` (`OutlinedButton`) + `Compact Notebook` (`FilledButton`), resets `confirm_replace` and `force_prune` ONLY on successful non-dry-run completion, pure I/O `refresh_live_notebooks` & compaction workers.
  - `MergeNotebooksView`: inline JIT [Obsidian](https://obsidian.md)/Cloud path inputs + `Browse...` pickers, disables `Execute Merge` when `< 2` notebooks selected (`"Select at least 2 notebooks to merge"`) or collision exists (`"Destination notebook cannot match a selected source notebook"`), resets `allow_overwrite` on successful non-dry-run completion, pure I/O `refresh_notebooks` & merge workers.

- [ ] **Step 1: Write failing BDD tests for ergonomics, safeguards & thread-safe views**

Create `tests/step_defs/setup_presets/test_gui_ergonomics_and_copy.py` and `tests/step_defs/monitoring_diagnostics/test_gui_async_and_service_boundaries.py`. Pin Review Focus #4:
- Worker functions never touch `ft.Control` or call `page.update()`.
- Switching tabs mid-flight (detaching `ctrl.page`) does not raise in `on_complete` / `on_error`, and busy locks always release on error.
- `extracted_documents` fallback for Notebook `A` never leaks into Notebook `B`.

- [ ] **Step 2: Run tests to verify Red failure**

Run: `uv run pytest tests/step_defs/setup_presets/test_gui_ergonomics_and_copy.py tests/step_defs/monitoring_diagnostics/test_gui_async_and_service_boundaries.py -v --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement coordinator extraction and `CompactNotebookView` / `MergeNotebooksView` upgrades**

Update `services/notebook_sync_coordinator.py`, `gui/views/compact_notebook.py`, and `gui/views/merge_notebooks.py` (plus any matching step bindings in `test_uc_compact_notebook_e2e.py` / `test_uc_merge_notebooks_e2e.py`).

- [ ] **Step 4: Verify Task 3.3 gate and commit**

Run:
```bash
uv run pytest tests/step_defs/setup_presets/test_gui_ergonomics_and_copy.py tests/step_defs/monitoring_diagnostics/test_gui_async_and_service_boundaries.py tests/step_defs/e2e/test_uc_compact_notebook_e2e.py tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py -p randomly --count=5 -q --no-cov
uv run pytest -q --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/services/notebook_sync_coordinator.py src/notebookbridge/gui/views/compact_notebook.py src/notebookbridge/gui/views/merge_notebooks.py tests/step_defs/ -m "feat(gui): extract compaction/merge orchestration and harden async view boundaries"`

---

### Task 3.4: `SettingsToolsView`, 2-Step Bug Report Modal & Playwright E2E Synchronization

**Files:**
- Modify: [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py)
- Modify: [src/notebookbridge/gui/diagnostics.py](../../../src/notebookbridge/gui/diagnostics.py) (use `diagnostics-<timestamp>.zip` naming)
- Create: `tests/step_defs/e2e/test_gui_navigation_scroll_and_help_e2e.py` (binding [tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature](../../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature))
- Modify (Playwright / E2E sync): `tests/step_defs/e2e/test_uc_settings_tools_e2e.py`, `tests/step_defs/e2e/test_gui_e2e_harness_preflight.py`, `tests/step_defs/monitoring_diagnostics/test_gui_studio_monitor_diagnostics.py`, `tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py`, `tests/step_defs/audio_studio/test_media_stt_google_passthrough.py`, `tests/e2e/gui/flet_helpers.py`, `tests/e2e/gui/test_gui_full_matrix_e2e.py`, `tests/e2e/gui/test_gui_playwright_browser_e2e.py`, `tests/e2e/gui/test_uc_gui_playwright_e2e.py`

**Interfaces:**
- Consumes: `PreflightValidator.run_health_check`, `DiagnosticExporter`, `GitHubBugReporter`, `theme.py`, `AppConfigStore`
- Produces:
  - `SettingsToolsView.select_section(section: str) -> None` (highlights active tab via `FilledTonalButton` vs `OutlinedButton`)
  - Live `Theme Mode` (`System` / `Light` / `Dark`) selector calling `app.apply_theme_mode(mode)`
  - `Browse...` folder pickers + clickable/keyboard `?` help `AlertDialog` icons
  - `Reset Preferences` button opening `"Reset preferences to defaults?"` modal (`"Your Source Library, sync ledger, and local notebooks will not be deleted."`)
  - Off-thread 6-probe **System Health Check** + 2-step zero-`gh` **Create a GitHub Bug Report** modal (`ft.Clipboard` in `page.services` via `page.run_task(clipboard.set, report_md)` + copyable fallback + OS folder reveal + optional secondary `"Submit directly via gh CLI"` shortcut)
  - Flet `1.1.4` constructor props `helper` / `expanded` without legacy `setattr` shims (`TD-030`).

- [x] **Step 1: Write failing BDD & Playwright E2E tests for Settings & Tools, scroll, Help URI & Switch Notebook**

Create `tests/step_defs/e2e/test_gui_navigation_scroll_and_help_e2e.py` (binding [tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature](../../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature)) and update Playwright helpers/matrices for the 5 destinations and unique `flt-semantics` labels. Verify:
- Rendered browser check confirms `scrollHeight > clientHeight` on tall workflows, `Help / User Guide` resolves valid URI/anchor without errors, and `Switch Notebook` finishes with `progress=0.0`.
- `Theme Mode` switches Light/Dark cleanly without wiping cached view inputs.

- [x] **Step 2: Run targeted tests to verify Red failure**

Run: `uv run pytest tests/step_defs/e2e/test_gui_navigation_scroll_and_help_e2e.py tests/step_defs/e2e/test_uc_settings_tools_e2e.py -v --no-cov`
Expected: FAIL.

- [x] **Step 3: Implement `SettingsToolsView` upgrades & synchronize Playwright E2E suite**

Implement `SettingsToolsView` updates (`select_section`, `Theme Mode`, `Browse...`, `?` dialogs, `Reset Preferences` modal, 6-probe health check, 2-step Bug Report modal with `ft.Clipboard`, typed `helper`/`expanded` Flet `1.1.4` props), remove legacy `ST-*` / `Default Export Target` / `Incomplete Setup` modal, and update `tests/e2e/gui/` helpers & matrices.

- [x] **Step 4: Verify Task 3.4 gate (including live `gui_e2e` Playwright tests) and commit**

Run:
```bash
uv run pytest tests/step_defs/e2e/test_gui_navigation_scroll_and_help_e2e.py tests/step_defs/e2e/test_uc_settings_tools_e2e.py -p randomly --count=5 -q --no-cov
uv run pytest -m gui_e2e -v --tb=short --no-cov
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: All pass.
Commit: `git add src/notebookbridge/gui/views/settings_tools.py src/notebookbridge/gui/diagnostics.py tests/ -m "feat(gui): upgrade Settings & Tools view and synchronize Playwright E2E suite"`

---

## Final Wave Verification & Release Readiness Gate

Before updating [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) (`Planned` -> `Done`), marking `TD-023` and `TD-027`–`TD-030` resolved in [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md), refreshing `smart-docs` LLOC telemetry, and running the [PyInstaller](https://pyinstaller.org) smoke check:

- [x] **Step 1: Update ADR 0009 statuses, Tech Debt register & `smart-docs` LLOC**
- [x] **Step 2: Run full pre-commit validation & PyInstaller smoke**

Run:
```bash
./scripts/validate_all.sh
uv run pytest -m gui_e2e -v --tb=short --no-cov
uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean && ./dist/notebookbridge --help
```
Expected: 100% pass across `pytest` (`>= 80%` branch coverage, 100% BDD AST compliance), `ty check`, `ruff check`, `ruff format --check`, `verify_docs_integrity.py`, `CISecurityGate`, `gui_e2e`, and PyInstaller binary smoke.
