# Pre-Mortem Fragility Audit: Capability 28 — Nightly MacBook Pro / macOS CI, Cross-Platform Linux Parity & Deterministic E2E Hardening

**Date:** 2026-12-14
**Capability:** Capability 28 (Features 28.1–28.3)
**Target Version:** `v3.4.1` (synchronized at Capability 28 close; [pyproject.toml](../../../pyproject.toml) stays `3.4.0` during Feature branch execution)
**Scope:** [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py), [tests/e2e/gui/](../../../tests/e2e/gui/), and [tests/step_defs/](../../../tests/step_defs/)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)

---

## 1. Executive Summary

Wave 1 determinism stress testing (`uv run pytest -p randomly --count=3 --no-cov -q --tb=short`) and static/runtime codebase scans uncovered **5 concrete fragility modes** (2 Critical, 2 High, 1 Medium). Every Critical and High finding maps directly to a mandatory hardening action in Capability 28 (`Features 28.1–28.3`).

---

## 2. Pre-Mortem Incident Reports

### PM-1: Shared Singleton `NotebookBridgeUniversalApp` Leaks State and Shuts Down `PipelineCoordinator` Across Flet Web Sessions

**Severity:** Critical
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`run_universal_app`, `main`, `_shutdown_session`), [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py), [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), [tests/e2e/gui/test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py)
**Fragility type:** Shared mutable singleton across multi-session ASGI/WebSocket lifecycle

#### What happened
Under Wave 1A (`uv run pytest -p randomly --count=3`), 6 of 9 Playwright GUI E2E runs failed (`test_80` desktop/mobile timed out waiting for `"Setup Wizard"`, and `test_82` timed out waiting for `"Scrub & Deduplicate"`). Failure screenshots in `test-results/` showed Browser Session 2 opening directly onto `State, Settings & Diagnostics` or `Process & Targets -> Targets & Webhooks` left behind by Browser Session 1.

#### Why it broke
1. `run_universal_app()` ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py) lines 1024–1048) instantiates one `NotebookBridgeUniversalApp` object outside `ft_app.run(app.main, ...)`. In Flet web mode (`--web`), `ft_app.run` invokes `target(page)` once per client WebSocket connection, so every browser session shared the exact same `_active_view`, workspace tab indices, `workspace_state`, and `coordinator`.
2. `main()` binds `page.on_disconnect = self._shutdown_session`, which calls `self.coordinator.shutdown()` when Session 1 closes, tearing down background executors for Session 2.
3. In [test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py), `_navigate_workspace(page, WorkspaceName.PROCESS_TARGETS.value, "Clean, Prune & Cluster")` matched the unselected TabBar label `"Clean, Prune & Cluster"` even when `Targets & Webhooks` was active.

#### Hardening Action (Feature 28.2)
- Refactor `run_universal_app(web=True)` to pass a per-session factory (`_session_main(page: ft.Page)`) that instantiates a fresh `NotebookBridgeUniversalApp(form_factor=form_factor)` for each Flet web connection (keeping `NotebookBridgeUniversalApp.main(page)` intact for unit tests and desktop single-window runs).
- Ensure `conftest.py` and `test_82_gui_full_matrix_e2e.py` explicitly reset/isolate per-test state and verify active tab selection (`_click_flet_tab` before interacting with tab content).

---

### PM-2: MacBook Pro (`macos-latest` `arm64`) vs Intel (`macos-15-intel` `x86_64`) Blind Spots & Release Binary Name Mismatch

**Severity:** Critical
**Component:** [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml) (lines 50–75), [tests/step_defs/test_82_bdd_compliance_cross_platform_gui_e2e.py](../../../tests/step_defs/test_82_bdd_compliance_cross_platform_gui_e2e.py) (lines 132–136)
**Fragility type:** Architecture/asset drift and silent on-demand-only verification

#### What happened
Because the target installation hardware is a MacBook Pro (Apple Silicon `arm64`, with Intel `x86_64` also supported), macOS regressions went undetected between manual `workflow_dispatch` runs of `macos-ci` (which had `continue-on-error: true`, suppressing GitHub failure alerts). Simultaneously, `release.yml` built on `macos-latest` (`arm64`) and uploaded the resulting binary mislabeled as `notebookbridge-macos-x86_64`.

#### Why it broke
- [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) gated `macos-ci` strictly to `workflow_dispatch` with `continue-on-error: true` to protect `master` from `macos-latest` runner starvation (`steps: 0`).
- No scheduled nightly macOS workflow existed without `continue-on-error`, so GitHub never emailed maintainers on macOS failures.
- [.github/workflows/release.yml](../../../.github/workflows/release.yml) had only a single `macos-latest` job outputting `notebookbridge-macos-x86_64`.

#### Hardening Action (Feature 28.1)
- Create `.github/workflows/ci_macos_nightly.yml` triggered at `0 7 * * *` (07:00 UTC) and `workflow_dispatch`, running a `[macos-latest, macos-15-intel]` matrix (`fail-fast: false`, **no** `continue-on-error`) for Ruff, `ty check`, `pytest`, and PyInstaller `--help` smoke verification with failure diagnostics upload.
- Keep `ci.yml`'s `macos-ci` job on `macos-latest` (`continue-on-error: true`, `workflow_dispatch`) so [test_82_bdd_compliance_cross_platform_gui_e2e.py](../../../tests/step_defs/test_82_bdd_compliance_cross_platform_gui_e2e.py) and `AGENTS.md` branch-gate policies remain intact.
- Update [.github/workflows/release.yml](../../../.github/workflows/release.yml) (`build-macos-executable`) to run a best-effort `[macos-latest, macos-15-intel]` matrix emitting `notebookbridge-macos-arm64` and `notebookbridge-macos-x86_64`.

---

### PM-3: `ProcessPoolExecutor` Pickling & Bootstrap Failures Masked by Linux `fork` Default

**Severity:** High
**Component:** [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py) (lines 82–118), [tests/step_defs/test_61_parallel_extraction_engine.py](../../../tests/step_defs/test_61_parallel_extraction_engine.py)
**Fragility type:** OS-dependent multiprocessing start method (`fork` vs `spawn`)

#### What happened
`ParallelExtractor(use_process_pool=True)` passes on Linux (`fork`) even when worker callables or payloads have `spawn`-pickling issues that crash on macOS and Windows (where `spawn` is the default).

#### Hardening Action (Feature 28.3)
- Add an optional `mp_start_method: str | None = None` parameter on `ParallelExtractor.__init__` (validated against `multiprocessing.get_all_start_methods()`, raising `ValidationError` on invalid methods, and passing `mp_context=multiprocessing.get_context(self.mp_start_method)` to `ProcessPoolExecutor`).
- Add a Linux BDD test executing `ParallelExtractor(use_process_pool=True, mp_start_method="spawn")` against real multi-payload batches.

---

### PM-4: Unresolved `tmp_path` Assertions Fail Under macOS `/var` -> `/private/var` Symlinks

**Severity:** High
**Component:** [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py), [tests/step_defs/test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py), [tests/step_defs/test_77_gui_processing_targets.py](../../../tests/step_defs/test_77_gui_processing_targets.py), [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py), [tests/step_defs/test_81_gui_production_parity_ux.py](../../../tests/step_defs/test_81_gui_production_parity_ux.py)
**Fragility type:** Unnormalized symlink path comparisons

#### What happened
Wave 1B identified 5 step-definition files comparing unresolved `tmp_path / ...` paths against `GuiWorkspaceState.state_dir`, `downloads_dir`, `backup_path.parent`, and `PlaywrightNotebookLMGateway.user_data_dir` (which call `.resolve()` internally).

#### Hardening Action (Features 28.2 & 28.3)
- Normalize `.resolve()` in [test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) (Feature 28.2) and in `test_75`, `test_77`, `test_79`, `test_81` (Feature 28.3).
- Add a Linux symlink simulation BDD scenario in Feature 28.3 (`link_var -> real_private_var`) testing `GuiWorkspaceState`, `AtomicJsonStateRepository`, and `PlaywrightNotebookLMGateway` across symlinked roots.

---

### PM-5: Fixed `time.sleep` / `wait_for_timeout` & Limited Viewport Coverage

**Severity:** Medium
**Component:** [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py) (line 38), [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) (line 617), [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), [tests/e2e/gui/test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py), [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py)
**Fragility type:** Non-deterministic timing waits and narrow viewport matrix

#### Hardening Action (Features 28.2 & 28.3)
- Replace unconditional `time.sleep` in `test_24_tray_scheduler.py:38` and `test_74a_gui_state_pipeline.py:617` with `threading.Event` / condition-based polling, and replace fixed `wait_for_timeout` / `time.sleep` delays in `tests/e2e/gui/` with condition-based waits (`wait_for_function` / `expect` / deadline polling) (Feature 28.2).
- Add Playwright desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) viewport sweeps verifying zero horizontal overflow and accessible navigation rendering (Feature 28.3).
