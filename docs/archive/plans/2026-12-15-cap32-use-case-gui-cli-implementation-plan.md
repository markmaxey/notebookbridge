# Capability 32 Implementation Plan: Use-Case-Driven Standalone Desktop GUI, Just-In-Time Setup & Full CLI Parity

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task across Waves 1–3. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a standalone native desktop window (`flet-desktop` default), a persistent 3-Use-Case GUI (`UC-1`–`UC-3` + `Settings & Tools`, retiring GUI `Audio Studio`), strict per-notebook disk/state isolation, minimal `config.json` + Just-In-Time (JIT) setup, full CLI parity, separate [Mermaid](https://mermaid.js.org)-diagrammed use-case docs, and Tier 1 E2E BDD coverage.

**Architecture:** Wave 1 builds pure domain path sanitization, `flet-desktop` bundling, minimal `config.json`, backward-compatible isolated exporters, and CLI parity while keeping legacy 6-workspace GUI tests green. Wave 2 partitions `GuiWorkspaceState` into per-notebook `NotebookWorkspaceSession` objects behind `@property` shims and introduces the modular `src/notebookbridge/gui/views/` shell (`UC-1`–`UC-3`, `ST-1`–`ST-3`) with async `PipelineCoordinator.run_background_task` scans. Wave 3 binds the 4 Tier 1 E2E feature suites, migrates paired legacy 6-workspace tests and `HelpLinker` multi-doc routing, slims [README.md](../../../README.md), and retires `audio_studio.py`.

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Flet](https://flet.dev) (`flet` + `flet-desktop>=1.1.4` + `flet-web`), [PyInstaller](https://pyinstaller.org), [FastAPI](https://fastapi.tiangolo.com), [Playwright](https://playwright.dev), [pytest-bdd](https://pytest-bdd.readthedocs.io), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/).

**Spec:** [docs/superpowers/specs/2026-12-15-cap32-use-case-gui-cli-design-spec.md](../specs/2026-12-15-cap32-use-case-gui-cli-design-spec.md) (Approved via Goldfish Round 2 Convergence; hardened per [Pre-Mortem Audit](../specs/2026-12-15-cap32-pre-mortem-audit.md)).

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Wave 1 — Foundation, Packaging, Isolation & Minimal Config (`32.1`, `32.3` core, `32.4`)](#wave-1--foundation-packaging-isolation--minimal-config-321-323-core-324)
- [Wave 2 — 3-Use-Case Desktop GUI Shell & `Settings & Tools` (`32.1` GUI removal, `32.2`, `32.3` UI)](#wave-2--3-use-case-desktop-gui-shell--settings--tools-321-gui-removal-322-323-ui)
- [Wave 3 — Tier 1 Full-Flow E2E, Legacy GUI Test Migration & Slim `README.md` (`32.5`, `32.6`)](#wave-3--tier-1-full-flow-e2e-legacy-gui-test-migration--slim-readmemd-325-326)

---

## Global Constraints

- Manage packages exclusively via `uv` (`uv add`, `uv sync --all-groups`, `uv run`); never invoke bare `python`, `pip`, `poetry`, or create `requirements.txt`.
- Maintain 100% Gherkin BDD AST compliance: zero standalone `def test_*` functions without `@scenario` bindings under [tests/](../../../tests/).
- Keep `src/notebookbridge/domain/` free of third-party imports (`stdlib` only).
- Emit **ASCII-only** stdout/stderr strings in `src/` and `scripts/` (`[OK]`, `[ERROR]`, `->`) for Windows `cp1252` parity.
- Replace fixed `time.sleep` / `wait_for_timeout` in tests with condition-based polling and run `uv run pytest -p randomly --count=5 <touched_tests>` after every Story.
- Every Wave milestone must pass `uv run pytest -q --tb=short --no-cov`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`, and `./scripts/validate_all.sh`.

## Review Focus

1. **Windows reserved device names & path traversal in notebook titles:** Names like `CON`, `NUL`, `COM1`, `../escape`, colons, or trailing dots must sanitize safely to non-traversing paths under `notebooks/<slug>/` on both POSIX and Windows NTFS (`Task 1.2`).
2. **Anonymous `config.json` without email triggering `ValidationError`:** Minimal onboarding with blank `profile_name` (`""`) and empty `primary_email` must never invoke `GatedRegistrationProfile` email validation until a gated scraper is explicitly run JIT (`Task 1.3`).
3. **Cross-notebook state/disk leakage before delayed export:** Staging Notebook A locally and switching to Notebook B before exporting must isolate `notebooks/<slug>/`, `<vault>/<slug>/`, `state.json`, and `NotebookWorkspaceSession` cleanly without leaking entries (`Task 1.4`, `Task 2.1`).
4. **Silent source loss during compaction or merge:** `UC-2` new-notebook compaction must warn explicitly about every `skipped_unextractable` source remaining only in the original notebook, and `UC-3` must block colliding destination overwrites unless confirmed (`Task 1.4`, `Task 2.2`).
5. **UI-thread freezes & headless/WSL fallback:** Large folder scans and bookmark imports must execute via `PipelineCoordinator.run_background_task`, and missing displays or `--web` flags must fall back cleanly to web mode while native displays launch `ft.AppView.FLET_APP` (`Task 1.1`, `Task 2.3`).

## Parallel Execution & Isolation Matrix

| Wave | Task / Story | Execution Classification | Exclusive File Scope | Coordinator Serialization Rule |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **1.1** `flet-desktop` Packaging, `--desktop-smoke-timeout` & CI | **Sequential first** (updates `pyproject.toml` + `uv.lock`) | [pyproject.toml](../../../pyproject.toml), [uv.lock](../../../uv.lock), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), `universal_app.py` launch fn | Must land before parallel Wave 1 tasks run `uv sync`/`uv run` |
| **1** | **1.2** Cross-OS Slug Sanitizer & `NotebookPathLayout` | **Parallel within worktree** (disjoint files) | [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py), `test_standalone_flet_desktop_launch.py` | Coordinator commits after 1.1; 1.3–1.5 consume `sanitize_notebook_slug` |
| **1** | **1.3** Minimal `AppConfigStore`, Decoupled Profile & Bookmark Checklist | **Parallel within worktree** (disjoint files) | `src/notebookbridge/gui/config.py`, [wizard.py](../../../src/notebookbridge/gui/wizard.py), [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), `test_jit_setup_wizard_and_bookmarks.py` | Coordinator commits independently of 1.2/1.4 once 1.1 finishes |
| **1** | **1.4** Isolated Exporters & Compaction Target Modes | **Sequential after 1.2** | [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py), [notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py), [obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) | Consumes `sanitize_notebook_slug` & `resolve_notebook_dir` from Task 1.2 |
| **1** | **1.5** CLI Parity (`setup`, `recommend`, `merge`, `backup`, chained `consolidate`) & Wave 1 Docs Guard | **Sequential after 1.2, 1.3, 1.4** | [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py), `test_cli_use_case_parity.py` | Keeps `test_affinity_docs_semver_mermaid.py` green (`9` -> `13` subcommands) |
| **2** | **2.1** `UseCaseDestination`, `NotebookWorkspaceSession` Shims & Legacy `state.json` Seed | **Sequential first in Wave 2** | [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) | Views in 2.2 depend on `UseCaseDestination` & `NotebookWorkspaceSession` |
| **2** | **2.2** Modular Views Package (`import_export`, `compact_notebook`, `merge_notebooks`, `settings_tools`) | **Parallel across worktrees or disjoint files** (after 2.1) | `src/notebookbridge/gui/views/__init__.py`, `import_export.py`, `compact_notebook.py`, `merge_notebooks.py`, `settings_tools.py` | Each view file may be authored in parallel once 2.1 locks interfaces |
| **2** | **2.3** Shell Integration (`universal_app.py`), Audio Studio Nav Removal & Shell BDD Bindings | **Sequential after 2.2** | [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), `test_use_case_gui_shell_layout.py`, `test_jit_setup_wizard_and_bookmarks.py`, `test_standalone_flet_desktop_launch.py` | Wires all 4 views + unified bottom bar + `run_background_task` |
| **3** | **3.1** Tier 1 Full-Flow Per-Use-Case E2E Suites + Playwright GUI Checks | **Parallel within worktree** (disjoint E2E test modules after Wave 2) | `tests/step_defs/e2e/test_uc_*_e2e.py`, [tests/e2e/gui/](../../../tests/e2e/gui/README.md) | 1 file per Use Case; Coordinator serializes commits & README updates |
| **3** | **3.2** Paired Legacy 6-Workspace Feature/Test Migration & `audio_studio.py` Retirement | **Sequential after 3.1** | Legacy 6-workspace `.feature` & `test_*.py`, [workspaces/__init__.py](../../../src/notebookbridge/gui/workspaces/__init__.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) | Retires `audio_studio.py` & updates `WorkspaceName` references cleanly |
| **3** | **3.3** Slim `README.md`, `HelpLinker` Multi-Doc Routing, `smart-docs` Refresh & `TD-005` Closeout | **Sequential final Wave 3 gate** | [README.md](../../../README.md), [USER_GUIDE.md](../../USER_GUIDE.md), [QUICKSTART_GUI.md](../../QUICKSTART_GUI.md), [QUICKSTART_CLI.md](../../QUICKSTART_CLI.md), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py), `test_use_case_docs_and_diagrams.py`, [docs/architecture/](../../architecture/README.md), [tech-debt-register.md](../../backlog/tech-debt-register.md) | Final full-suite `./scripts/validate_all.sh` verification |

---

## Wave 1 — Foundation, Packaging, Isolation & Minimal Config (`32.1`, `32.3` core, `32.4`)

### Task 1.1: `flet-desktop` Dependency, PyInstaller Bundling & `--desktop-smoke-timeout` CI Gate

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml), [uv.lock](../../../uv.lock)
- Modify: [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)
- Modify: [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`run_universal_app`, lines 1456–1518)
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (`build_parser` gui subparser + `handle_gui`, lines 215–247, 427–450)
- Test: `tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py` (binding Scenarios 1, 2, 4 of [standalone_flet_desktop_launch.feature](../../../tests/features/packaging_ci/standalone_flet_desktop_launch.feature))

**Interfaces:**
- Produces: `run_universal_app(desktop: bool = True, *, web: bool = False, host: str = "127.0.0.1", port: int = 8550, open_browser: bool = True, force_desktop: bool = False, desktop_smoke_timeout: float | None = None) -> None`
- Produces CLI flag: `notebookbridge gui --desktop-smoke-timeout <float>`

- [ ] **Step 1: Add `flet-desktop>=1.1.4` via `uv`**
  Run: `uv add "flet-desktop>=1.1.4" && uv sync --all-groups`
  Expected: [pyproject.toml](../../../pyproject.toml) and [uv.lock](../../../uv.lock) include `flet-desktop>=1.1.4`.

- [ ] **Step 2: Write failing BDD tests for Scenarios 1, 2, and 4 of `standalone_flet_desktop_launch.feature`**
  Create `tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py` using `@scenario` decorators asserting:
  - `run_universal_app()` dispatches `ft.AppView.FLET_APP` when `flet_desktop` is importable and display is active (no browser open).
  - `run_universal_app(desktop_smoke_timeout=0.1)` registers a bounded auto-close timer/callback and exits cleanly.
  - Headless display or `web=True` falls back to web mode and logs the fallback reason.
  - [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) calls `collect_all("flet_desktop")` with `binaries=flet_desktop_binaries` and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) runs `xvfb-run -a ./dist/notebookbridge gui --desktop-smoke-timeout 2.0` and `./dist/notebookbridge.exe gui --desktop-smoke-timeout 2.0`.

- [ ] **Step 3: Run tests to verify failure (Red)**
  Run: `uv run pytest tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -q --tb=short --no-cov`
  Expected: FAIL (`desktop_smoke_timeout` unsupported, `collect_all("flet_desktop")` missing).

- [ ] **Step 4: Implement `flet_desktop` PyInstaller hooks, `--desktop-smoke-timeout`, and CI smoke checks**
  - Update [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) using `collect_all("flet_desktop")` (`flet_desktop_datas, flet_desktop_binaries, flet_desktop_hidden`), set `binaries=flet_desktop_binaries`, append `flet_desktop_datas` to `datas`, and register `"flet_desktop"`, `"notebookbridge.gui.config"`, and `"notebookbridge.gui.views.*"` in `hiddenimports` (keep `audio_studio` until Wave 3).
  - Update `run_universal_app(..., desktop_smoke_timeout: float | None = None)` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) so when `desktop_smoke_timeout` is set in native mode, `app.main(page)` schedules clean window/page close after `desktop_smoke_timeout` seconds.
  - Add `--desktop-smoke-timeout` (`type=float, default=None`) to `gui` subparser and wire in `handle_gui` in [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py).
  - Update [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) `package-smoke` jobs (`ubuntu-latest` with `xvfb-run -a` and `windows-latest`).

- [ ] **Step 5: Run tests, 5x random repeat, `ty`, and `ruff` (Green)**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS (0 failures, 0 type/lint errors).

- [ ] **Step 6: Commit**
  ```bash
  git add pyproject.toml uv.lock packaging/notebookbridge.spec .github/workflows/ci.yml src/notebookbridge/gui/universal_app.py src/notebookbridge/cli/__init__.py tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py
  git commit -m "feat(cap32): bundle flet-desktop and add bounded native desktop CI smoke"
  ```

---

### Task 1.2: Cross-OS Notebook Slug Sanitizer & `NotebookPathLayout`

**Files:**
- Modify: [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py)
- Test: `tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py` (Scenario 3: `Sanitize notebooks/<slug>/ paths across Windows and POSIX`)

**Interfaces:**
- Produces in [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py):
  - `sanitize_notebook_slug(name: str) -> str`
  - `resolve_notebook_dir(root_dir: Path | str, notebook_name: str) -> Path`
  - `@dataclass(frozen=True) class NotebookPathLayout`: `notebook_slug: str`, `workspace_dir: Path`, `notebook_dir: Path`, `state_file: Path`, `vault_dir: Path | None = None`, plus `@classmethod def from_workspace(cls, notebook_name: str, workspace_dir: Path | str, state_dir: Path | str | None = None, vault_root: Path | str | None = None) -> NotebookPathLayout`

- [ ] **Step 1: Add failing `@scenario` test for Scenario 3 in `test_standalone_flet_desktop_launch.py`**
  Test inputs: `"Distributed Systems: Notes"`, `"CON"`, `"nul"`, `"my.notebook. "`, `"../../escape"`, `""` — asserting lowercase ASCII slugs, `"nb_con"` / `"nb_nul"` Windows device-name prefixes, `"default_notebook"` empty fallback, `resolve_notebook_dir` containment under `<root>/notebooks/<slug>/`, and `ValidationError` on traversal.

- [ ] **Step 2: Run test to verify failure (Red)**
  Run: `uv run pytest tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -k "Sanitize" -q --no-cov`
  Expected: FAIL (`ImportError: cannot import name 'sanitize_notebook_slug'`).

- [ ] **Step 3: Implement `sanitize_notebook_slug`, `resolve_notebook_dir`, and `NotebookPathLayout` in [models.py](../../../src/notebookbridge/domain/models.py)**
  Normalize Unicode via `unicodedata.normalize("NFKD", ...)` -> ASCII, lowercase, replace `[\\/:*?"<>|\s]+` with `_`, collapse repeats, strip leading/trailing `.` and `_`, prefix `nb_` for Windows reserved names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`), verify `resolved.is_relative_to(root_path.resolve())`.

- [ ] **Step 4: Run tests, 5x random repeat, `ty`, and `ruff` (Green)**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add src/notebookbridge/domain/models.py tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py
  git commit -m "feat(cap32): add cross-OS sanitize_notebook_slug and NotebookPathLayout"
  ```

---

### Task 1.3: Minimal `AppConfigStore` (`config.json`), Decoupled Anonymous Profile & Bookmark Checklist

**Files:**
- Create: `src/notebookbridge/gui/config.py`
- Modify: [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py)
- Modify: [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)
- Create: `tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py` (binding Scenarios 1, 3, 4 of [jit_setup_wizard_and_bookmarks.feature](../../../tests/features/setup_presets/jit_setup_wizard_and_bookmarks.feature))

**Interfaces:**
- Produces in `src/notebookbridge/gui/config.py`:
  - `@dataclass class AppConfig` (`schema_version: int = 1`, `setup_completed: bool = False`, `profile_name: str = ""`, `workspace_dir: str`, `state_dir: str`, `downloads_dir: str`, `default_export_target: str = "disk_only"`, `obsidian_vault_dir: str = ""`, `cloud_backup_dir: str = ""`, `target_endpoint: str = ""`, `primary_email: str = ""`)
  - `class AppConfigStore`: `load() -> AppConfig`, `save(config: AppConfig) -> Path` (atomic write via `.tmp.<uuid>` + `os.fsync` + retry `replace`), `is_setup_complete_and_writable() -> bool`, `reset_non_destructive() -> AppConfig` (resets `config.json` without touching `state.json` or `notebooks/`).
- Produces in [wizard.py](../../../src/notebookbridge/gui/wizard.py):
  - `WizardConfiguration.profile: GatedRegistrationProfile | None = None`
  - `SetupWizardController` with `name: str = ""` default and email validation skipped when `primary_email == ""`.
- Produces in [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py):
  - `@dataclass class BookmarkSelectionItem(id: str, url: str, title: str, folder: str, selected: bool = True)`
  - `load_bookmark_checklist`, `select_all_bookmarks`, `deselect_all_bookmarks`, `toggle_folder`, `toggle_bookmark`, `get_selected_bookmarks`.

- [ ] **Step 1: Write failing BDD tests for minimal `config.json`, anonymous setup, non-destructive reset, and bookmark checklist**
  Bind scenarios in `tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py` (marking UI-layout Scenario 2 & 5 as Wave 2 stubs only if needed, or covering controller-level impact checks & labels here and adding view assertions in Wave 2). Keep 100% `@scenario` bindings!

- [ ] **Step 2: Run tests to verify failure (Red)**
  Run: `uv run pytest tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py -q --no-cov`
  Expected: FAIL (`ModuleNotFoundError: No module named 'notebookbridge.gui.config'`).

- [ ] **Step 3: Implement `AppConfigStore`, decouple `SetupWizardController` / `WizardConfiguration`, and add `BookmarkSelectionItem` helpers**
  Ensure existing tests in [tests/step_defs/setup_presets/test_gui_wizard.py](../../../tests/step_defs/setup_presets/test_gui_wizard.py) and [test_bookmark_wizard.py](../../../tests/step_defs/setup_presets/test_bookmark_wizard.py) remain green (when `primary_email` *is* supplied, `WizardConfiguration.profile` still builds `GatedRegistrationProfile`; when omitted, `profile=None`).

- [ ] **Step 4: Run touched + existing wizard tests (5x random), `ty`, and `ruff` (Green)**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py tests/step_defs/setup_presets/test_gui_wizard.py tests/step_defs/setup_presets/test_bookmark_wizard.py -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add src/notebookbridge/gui/config.py src/notebookbridge/gui/wizard.py src/notebookbridge/gui/bookmark_wizard.py tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py
  git commit -m "feat(cap32): add AppConfigStore, zero-email wizard mode, and bookmark checklist"
  ```

---

### Task 1.4: Backward-Compatible Isolated Exporters & Explicit Compaction Modes

**Files:**
- Modify: [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`LocalNotebookExporter`, `SingleNotebookCompactionEngine`)
- Modify: [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py) (`MultiNotebookConsolidationEngine`)
- Modify: [src/notebookbridge/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) (`ObsidianExporter.export_vault`)
- Test: Existing regression suites ([test_obsidian_exporter.py](../../../tests/step_defs/processing_targets/test_obsidian_exporter.py), [test_local_notebook_source_extractor.py](../../../tests/step_defs/processing_targets/test_local_notebook_source_extractor.py), [test_notebook_compaction.py](../../../tests/step_defs/processing_targets/test_notebook_compaction.py), [test_multi_notebook_consolidation.py](../../../tests/step_defs/processing_targets/test_multi_notebook_consolidation.py))

**Interfaces:**
- Produces:
  - `class CompactionTargetMode(StrEnum)`: `REPLACE_IN_PLACE = "replace_in_place"`, `CREATE_NEW_NOTEBOOK = "create_new_notebook"`
  - `LocalNotebookExporter.extract_notebook_sources(..., isolate_notebook_dir: bool = False)` (writes to `resolve_notebook_dir(output_dir, notebook_name)` when `True`, flat `output_dir` when `False`)
  - `ObsidianExporter.export_vault(..., notebook_name: str | None = None)` (writes to `vault_dir / sanitize_notebook_slug(notebook_name)` when provided, flat `vault_dir` when `None`)
  - `SingleNotebookCompactionEngine.compact_notebook(..., target_mode: CompactionTargetMode = CompactionTargetMode.CREATE_NEW_NOTEBOOK, confirm_replace: bool = False, new_notebook_name: str | None = None)` returning `unextractable_warnings: list[str]` and raising `ValidationError` if `REPLACE_IN_PLACE` is invoked with `confirm_replace=False`.

- [ ] **Step 1: Add backward-compatible parameters and `CompactionTargetMode` / `unextractable_warnings` contracts**
  Implement isolation opt-in flags using `sanitize_notebook_slug` / `resolve_notebook_dir` from Task 1.2, preserving default behaviors for existing callers.

- [ ] **Step 2: Verify existing processing_targets suites pass 5x random + `ty` + `ruff`**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_obsidian_exporter.py tests/step_defs/processing_targets/test_local_notebook_source_extractor.py tests/step_defs/processing_targets/test_notebook_compaction.py tests/step_defs/processing_targets/test_multi_notebook_consolidation.py -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS.

- [ ] **Step 3: Commit**
  ```bash
  git add src/notebookbridge/services/notebook_compaction.py src/notebookbridge/services/notebook_consolidation.py src/notebookbridge/extractors/obsidian.py
  git commit -m "feat(cap32): add per-notebook isolation flags and CompactionTargetMode guardrails"
  ```

---

### Task 1.5: CLI Use-Case Parity (`setup`, `recommend`, `merge`, `backup`, chained `consolidate`) & Wave 1 Docs Guard

**Files:**
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)
- Modify: [README.md](../../../README.md) & [docs/USER_GUIDE.md](../../USER_GUIDE.md) (document 4 new CLI commands so `test_affinity_docs_semver_mermaid.py` passes in Wave 1 before `README.md` is slimmed in Wave 3)
- Modify: [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) (update `assert len(subcommands) == 9` -> `13`)
- Create: `tests/step_defs/core_domain/test_cli_use_case_parity.py` (binding [cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature))

**Interfaces:**
- Produces CLI subcommands in `COMMAND_HANDLERS`: `setup`, `recommend`, `merge`, `backup`, plus chained `consolidate` flags (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`, `--replace-in-place`, `--new-notebook`, `--confirm`).
- `TD-005` missing `--source-file` / `--bookmarks` path exits `1` with ASCII stderr message (`[ERROR] ...`).

- [ ] **Step 1: Write failing BDD tests in `tests/step_defs/core_domain/test_cli_use_case_parity.py`**
  Bind both scenarios of `cli_use_case_parity.feature` exercising `setup --zero-pii --show --workspace-dir --default-target --reset`, chained `consolidate --bookmarks --to-disk --to-obsidian --backup-dir`, `recommend`, `merge`, `backup`, and non-zero exit codes on missing files.

- [ ] **Step 2: Run test to verify failure (Red)**
  Run: `uv run pytest tests/step_defs/core_domain/test_cli_use_case_parity.py -q --no-cov`
  Expected: FAIL (`invalid choice: 'setup'`).

- [ ] **Step 3: Implement `handle_setup`, `handle_recommend`, `handle_merge`, `handle_backup`, and chained `handle_consolidate` with ASCII-only output; update Wave 1 CLI docs & `len(subcommands) == 13`**
  Ensure every `notebooks/<slug>/` write uses `resolve_notebook_dir` and `AppConfigStore`, and update `README.md` + `docs/USER_GUIDE.md` + `test_affinity_docs_semver_mermaid.py` (`13` subcommands).

- [ ] **Step 4: Run full Wave 1 verification gate**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cli_use_case_parity.py tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py -q --no-cov && ./scripts/validate_all.sh`
  Expected: PASS (full suite + `ty` + `ruff` + `verify_docs_integrity.py` + `validate-mermaid`).

- [ ] **Step 5: Commit Wave 1**
  ```bash
  git add src/notebookbridge/cli/__init__.py README.md docs/USER_GUIDE.md tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py tests/step_defs/core_domain/test_cli_use_case_parity.py
  git commit -m "feat(cap32): add setup/recommend/merge/backup CLI parity and chained consolidate"
  ```

---

## Wave 2 — 3-Use-Case Desktop GUI Shell & `Settings & Tools` (`32.1` GUI removal, `32.2`, `32.3` UI)

### Task 2.1: `UseCaseDestination`, `NotebookWorkspaceSession` Shims & Legacy `state.json` Seeding

**Files:**
- Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py)
- Test: Existing [tests/step_defs/setup_presets/test_gui_state_pipeline.py](../../../tests/step_defs/setup_presets/test_gui_state_pipeline.py)

**Interfaces:**
- Produces in [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py):
  - `class UseCaseDestination(StrEnum)`: `IMPORT_PROCESS_EXPORT = "Import, Process & Export"`, `COMPACT_NOTEBOOK = "Compact a Notebook"`, `MERGE_NOTEBOOKS = "Merge Notebooks"`, `SETTINGS_TOOLS = "Settings & Tools"`
  - `@dataclass class NotebookWorkspaceSession`: `notebook_slug: str`, `candidate_sources: list[dict[str, Any]]`, `extracted_documents: list[SourceDocument]`, `consolidated_bundles: list[ConsolidatedSource]`, `ingestion_state: IngestionState`, `last_compaction_result: Any = None`
  - `GuiWorkspaceState.sessions: dict[str, NotebookWorkspaceSession]`, `active_session` property, backward-compatible `@property` getters/setters (`candidate_sources`, `extracted_documents`, `consolidated_bundles`, `ingestion_state`), and `switch_notebook(notebook_name: str) -> NotebookWorkspaceSession` (non-destructively seeding `<state_dir>/notebooks/<slug>/state.json` from legacy `<state_dir>/state.json` if absent).
  - Preserves `WorkspaceName` intact as deprecated enum until Wave 3.

- [ ] **Step 1: Add `UseCaseDestination`, `NotebookWorkspaceSession`, property shims, and legacy `state.json` fallback seeding in [state.py](../../../src/notebookbridge/gui/state.py)**

- [ ] **Step 2: Run existing GUI state & pipeline tests (5x random) + `ty` + `ruff`**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/setup_presets/test_gui_state_pipeline.py -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS (0 regressions across existing `WorkspaceName` and attribute callers).

- [ ] **Step 3: Commit**
  ```bash
  git add src/notebookbridge/gui/state.py
  git commit -m "feat(cap32): partition GuiWorkspaceState into per-notebook NotebookWorkspaceSession"
  ```

---

### Task 2.2: Modular Use-Case Views Package (`src/notebookbridge/gui/views/`)

**Files:**
- Create: `src/notebookbridge/gui/views/__init__.py`
- Create: `src/notebookbridge/gui/views/import_export.py` (`UC-1` 3-step progressive cards + bookmark checklist + JIT prompts + async `PipelineCoordinator.run_background_task` scans + OS schedule)
- Create: `src/notebookbridge/gui/views/compact_notebook.py` (`UC-2` dry-run preview + confirmed replace-in-place vs. new-notebook with unextractable warnings)
- Create: `src/notebookbridge/gui/views/merge_notebooks.py` (`UC-3` 2+ notebook selection + unextractable warning + overwrite collision guard)
- Create: `src/notebookbridge/gui/views/settings_tools.py` (`ST-1` minimal setup + incomplete-exit impact warning + Delete & Recreate + `?` tooltips + collapsed `Advanced` Team Vault/RBAC, `ST-2` Activity Log + `WebDashboard`, `ST-3` Diagnostics + Bug Report)

**Interfaces:**
- Produces view builder classes/factories accepting `(app: NotebookBridgeUniversalApp)` and returning `ft.Control` containers cleanly typed for strict `ty check`.

- [ ] **Step 1: Create `src/notebookbridge/gui/views/__init__.py` and all 4 modular view modules**
  Ensure all directory/bookmark scans dispatch via `app.coordinator.run_background_task(...)` and update the unified bottom Status & Activity Bar.

- [ ] **Step 2: Run `ty check` and `ruff` across `src/notebookbridge/gui/views/`**
  Run: `uv run ty check && uv run ruff check src/notebookbridge/gui/views/`
  Expected: PASS (0 errors).

- [ ] **Step 3: Commit**
  ```bash
  git add src/notebookbridge/gui/views/
  git commit -m "feat(cap32): add UC-1..UC-3 and Settings & Tools Flet view modules"
  ```

---

### Task 2.3: Shell Integration (`universal_app.py`), GUI `Audio Studio` Nav Removal & Shell BDD Bindings

**Files:**
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
- Create: `tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py` (binding [use_case_gui_shell_layout.feature](../../../tests/features/setup_presets/use_case_gui_shell_layout.feature))
- Modify: `tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py` (complete UI Scenarios 2 & 5)
- Modify: `tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py` (bind Scenario 5: GUI `Audio Studio` removal while keeping media ingestion in `UC-1`)

- [ ] **Step 1: Write failing BDD assertions for `UseCaseDestination` sidebar, `Settings & Tools`, unified status bar, setup warnings, and `Audio Studio` removal**

- [ ] **Step 2: Run tests to verify failure (Red)**
  Run: `uv run pytest tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -q --no-cov`
  Expected: FAIL.

- [ ] **Step 3: Wire persistent 3-Use-Case `NavigationRail`, footer active-profile badge, `Settings & Tools` menu, conditional first-run setup routing, unified bottom bar with `[? Guide]`, async scans, and omit `Audio Studio` from sidebar in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py)**
  Keep `src/notebookbridge/gui/workspaces/audio_studio.py` importable until Wave 3 finishes migrating legacy 6-workspace tests.

- [ ] **Step 4: Run Wave 2 verification gate**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py -q --no-cov && ./scripts/validate_all.sh`
  Expected: PASS.

- [ ] **Step 5: Commit Wave 2**
  ```bash
  git add src/notebookbridge/gui/universal_app.py tests/step_defs/setup_presets/test_use_case_gui_shell_layout.py tests/step_defs/setup_presets/test_jit_setup_wizard_and_bookmarks.py tests/step_defs/packaging_ci/test_standalone_flet_desktop_launch.py
  git commit -m "feat(cap32): wire 3-Use-Case desktop GUI shell, unified status bar, and JIT setup"
  ```

---

## Wave 3 — Tier 1 Full-Flow E2E, Legacy GUI Test Migration & Slim `README.md` (`32.5`, `32.6`)

### Task 3.1: Tier 1 Full-Flow Per-Use-Case E2E Suites + Playwright GUI Checks

**Files:**
- Create: `tests/step_defs/e2e/test_uc_import_process_export_e2e.py` (9 scenarios from [uc_import_process_export_e2e.feature](../../../tests/features/e2e/uc_import_process_export_e2e.feature))
- Create: `tests/step_defs/e2e/test_uc_compact_notebook_e2e.py` (4 scenarios from [uc_compact_notebook_e2e.feature](../../../tests/features/e2e/uc_compact_notebook_e2e.feature))
- Create: `tests/step_defs/e2e/test_uc_merge_notebooks_e2e.py` (3 scenarios from [uc_merge_notebooks_e2e.feature](../../../tests/features/e2e/uc_merge_notebooks_e2e.feature))
- Create: `tests/step_defs/e2e/test_uc_settings_tools_e2e.py` (6 scenarios from [uc_settings_tools_e2e.feature](../../../tests/features/e2e/uc_settings_tools_e2e.feature))
- Modify: [tests/e2e/gui/](../../../tests/e2e/gui/README.md) ([Playwright](https://playwright.dev) rendered E2E checks using condition-based waiting, zero `wait_for_timeout`)

- [ ] **Step 1: Implement all 4 Tier 1 E2E step-definition modules + rendered Playwright E2E checks**
- [ ] **Step 2: Run 5x random verification + `-m gui_e2e`**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_uc_*.py -q --no-cov && uv run pytest -m gui_e2e -q --no-cov`
  Expected: PASS (22/22 Tier 1 E2E scenarios green).
- [ ] **Step 3: Commit**
  ```bash
  git add tests/step_defs/e2e/test_uc_*.py tests/e2e/gui/
  git commit -m "test(cap32): bind all 22 Tier 1 per-use-case E2E scenarios and Playwright checks"
  ```

---

### Task 3.2: Paired Legacy 6-Workspace Feature/Test Migration & `AudioStudioWorkspace` Retirement

**Files:**
- Modify/Migrate paired `.feature` & `test_*.py` pairs: `gui_6workspace_web_dashboard`, `gui_state_pipeline`, `gui_control_tree_e2e_matrix`, `gui_production_parity_ux`, `gui_studio_monitor_diagnostics`, `gui_playwright_browser_e2e`, `bdd_compliance_cross_platform_gui_e2e`, `test_gui_full_matrix_e2e.py`, `test_gui_viewport_sweep_e2e.py`, `flet_helpers.py`
- Modify: [src/notebookbridge/gui/workspaces/__init__.py](../../../src/notebookbridge/gui/workspaces/__init__.py) & [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) (retire `audio_studio.py` from GUI package & PyInstaller `hiddenimports`)

- [ ] **Step 1: Migrate paired legacy 6-workspace `.feature` and `test_*.py` assertions to `UseCaseDestination` (`UC-1`–`UC-3`, `Settings & Tools`)**
- [ ] **Step 2: Retire `AudioStudioWorkspace` from [workspaces/__init__.py](../../../src/notebookbridge/gui/workspaces/__init__.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)**
- [ ] **Step 3: Run full test suite + AST 100% BDD compliance check**
  Run: `uv run pytest -q --no-cov && uv run ty check && uv run ruff check .`
  Expected: PASS (0 standalone `def test_*`, 0 legacy 6-workspace failures).
- [ ] **Step 4: Commit**
  ```bash
  git add src/notebookbridge/gui/workspaces/ packaging/notebookbridge.spec tests/
  git commit -m "refactor(cap32): migrate legacy 6-workspace BDD suites and retire GUI Audio Studio"
  ```

---

### Task 3.3: Slim `README.md`, `HelpLinker` Multi-Doc Routing, `smart-docs` Refresh & `TD-005` Closeout

**Files:**
- Modify: [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/QUICKSTART_GUI.md](../../QUICKSTART_GUI.md), [docs/QUICKSTART_CLI.md](../../QUICKSTART_CLI.md), [docs/ACCEPTANCE_TESTING.md](../../ACCEPTANCE_TESTING.md)
- Modify: [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) (`HelpTopic` + multi-doc `TOPIC_TARGETS` routing to `USE_CASES_GUI.md` / `USER_GUIDE.md`)
- Modify: [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) (migrate workspace assertions to `UseCaseDestination` and verify `HelpLinker` multi-doc targets)
- Create: `tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py` (binding [use_case_docs_and_diagrams.feature](../../../tests/features/packaging_ci/use_case_docs_and_diagrams.feature))
- Modify: [docs/architecture/](../../architecture/README.md) (`smart-docs` post-implementation refresh removing `[Planned]` tags), [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md) (`TD-005` closed), folder `README.md` indexes

- [ ] **Step 1: Update `HelpLinker` multi-document routing (`UC1_IMPORT_EXPORT`, `UC2_COMPACT`, `UC3_MERGE`, `SETTINGS_TOOLS` -> `USE_CASES_GUI.md`)**
- [ ] **Step 2: Slim root [README.md](../../../README.md) into a concise overview linking to [USE_CASES_GUI.md](../../USE_CASES_GUI.md), [USE_CASES_CLI.md](../../USE_CASES_CLI.md), [QUICKSTART_GUI.md](../../QUICKSTART_GUI.md), and [QUICKSTART_CLI.md](../../QUICKSTART_CLI.md); update [USER_GUIDE.md](../../USER_GUIDE.md) and [ACCEPTANCE_TESTING.md](../../ACCEPTANCE_TESTING.md)**
- [ ] **Step 3: Bind `tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py` and migrate `test_affinity_docs_semver_mermaid.py` to `UseCaseDestination`**
- [ ] **Step 4: Refresh `docs/architecture/*.md` via `smart-docs` (removing `[Planned]` tags), close `TD-005`, and run full validation**
  Run: `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_use_case_docs_and_diagrams.py tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py -q --no-cov && ./scripts/validate_all.sh`
  Expected: PASS (100% tests, coverage >= 80%, `ty`, `ruff`, `validate-mermaid`, `verify_docs_integrity.py`, security gate).
- [ ] **Step 5: Commit Wave 3**
  ```bash
  git add README.md docs/ src/notebookbridge/gui/help_linker.py tests/
  git commit -m "docs(cap32): slim README, add HelpLinker multi-doc routing, and refresh architecture views"
  ```
