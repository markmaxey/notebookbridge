# Implementation Plan: Feature 28.3 — Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps

**Branch / Worktree:** `feat/cap28-cross-platform-parity`
**Parent Spec:** [docs/superpowers/specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md](../specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md)
**Target Gherkin File:** `tests/features/92_cross_platform_linux_parity.feature`

## Owned Files (100% Disjoint)
- [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py) (Modify)
- [tests/step_defs/test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py) (Modify)
- [tests/step_defs/test_77_gui_processing_targets.py](../../../tests/step_defs/test_77_gui_processing_targets.py) (Modify)
- [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py) (Modify)
- [tests/step_defs/test_81_gui_production_parity_ux.py](../../../tests/step_defs/test_81_gui_production_parity_ux.py) (Modify)
- `tests/features/92_cross_platform_linux_parity.feature` (Create)
- `tests/step_defs/test_92_cross_platform_linux_parity.py` (Create)
- `tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py` (Create)

## Stories & Verification Steps

### Story 28.3.1: `mp_start_method` (`spawn`) Support in `ParallelExtractor`
1. In [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py), update `ParallelExtractor.__init__` signature to `*, use_process_pool: bool = True, mp_start_method: str | None = None`.
2. Validate non-None `mp_start_method` against `multiprocessing.get_all_start_methods()` (raising `ValidationError` on invalid methods).
3. When `use_process_pool=True` and `mp_start_method is not None`, instantiate `ProcessPoolExecutor(max_workers=self.max_workers, mp_context=multiprocessing.get_context(self.mp_start_method))`.

### Story 28.3.2: `.resolve()` Normalization, Symlink Simulation & Mocked `darwin`/`win32` BDD Suite
1. Normalize `.resolve()` on `tmp_path` equality assertions in `test_75`, `test_77`, `test_79`, and `test_81`.
2. Create `tests/features/92_cross_platform_linux_parity.feature` and `tests/step_defs/test_92_cross_platform_linux_parity.py` covering Scenarios 1–3 (`spawn` batch execution + invalid method error, `/private/var` symlink simulation, and mocked `darwin`/`win32` branches across `diagnostics.py`, `bug_reporter.py`, `desktop_installer.py`, and `_path_to_regex`).

### Story 28.3.3: Multi-Viewport Playwright Sweeps
1. Create `tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py` bound to Scenario 4 (`@gui_e2e`) sweeping desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) viewports using independent browser contexts (`browser.new_context(viewport=...)`) and non-mutating checks verifying `"Setup Wizard"`, visible navigation controls, and `document.documentElement.scrollWidth <= window.innerWidth`.
2. Verify: `uv run pytest -p randomly --count=5 tests/step_defs/test_75_gui_setup_presets_vault.py tests/step_defs/test_77_gui_processing_targets.py tests/step_defs/test_79_gui_control_tree_e2e_matrix.py tests/step_defs/test_81_gui_production_parity_ux.py tests/step_defs/test_92_cross_platform_linux_parity.py tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py -q --tb=short --no-cov`, plus `uv run ty check src && uv run ruff check . && uv run ruff format --check .`.
