# Implementation Plan: Feature 28.2 — Deterministic Flet Web Session Isolation & Wait Hardening

**Branch / Worktree:** `fix/cap28-e2e-determinism`
**Parent Spec:** [docs/superpowers/specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md](../specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md)
**Target Gherkin File:** `tests/features/91_gui_session_determinism.feature`

## Owned Files (100% Disjoint)
- [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (Modify)
- [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) (Modify)
- [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) (Modify)
- [tests/e2e/gui/test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py) (Modify)
- [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py) (Modify)
- [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) (Modify)
- `tests/features/91_gui_session_determinism.feature` (Create)
- `tests/step_defs/test_91_gui_session_determinism.py` (Create)

## Stories & Verification Steps

### Story 28.2.1: Per-Session Flet Web Entrypoint Isolation
1. In [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), add `build_web_session_entrypoint(form_factor: str) -> Callable[[ft.Page], None]` creating a fresh `NotebookBridgeUniversalApp(form_factor=form_factor)` inside `_session_main(page)` and calling `session_app.main(page)`.
2. Refactor `run_universal_app()`: when `web=True`, do **not** instantiate an outer `app` singleton; pass `build_web_session_entrypoint(form_factor)` to `ft_app.run(...)`, and in `finally:` only call `app._shutdown_session()` if `app is not None`.
3. Add `tests/features/91_gui_session_determinism.feature` + `tests/step_defs/test_91_gui_session_determinism.py` verifying sequential web connections get isolated apps and active `PipelineCoordinator`s.

### Story 28.2.2: Harden Playwright E2E Navigation & Condition Waits
1. In [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py), replace retry `time.sleep(0.5)` with bounded helper retry loop and ensure clean per-test context isolation.
2. In [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) and [tests/e2e/gui/test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py), replace fixed `page.wait_for_timeout(...)` with Playwright `expect(...)` / `page.wait_for_function(...)` condition waits, and ensure `_navigate_workspace` explicitly activates the intended tab (`_click_flet_tab(page, "Clean, Prune & Cluster")`).

### Story 28.2.3: Eliminate Test `time.sleep` & Fix `test_74a` `.resolve()`
1. In [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py), signal a `threading.Event` from `callback()` and replace `time.sleep(0.15)` with `event.wait(timeout=2.0)`.
2. In [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py), normalize `context["dir2"] = (tmp_path / "state2").resolve()` and replace `time.sleep(0.05)` at line 617 with condition-based polling confirming `coord.dashboard_url is None` and socket refusal.
3. Verify: `uv run pytest -p randomly --count=5 tests/e2e/gui/test_80_gui_playwright_browser_e2e.py tests/e2e/gui/test_82_gui_full_matrix_e2e.py tests/step_defs/test_24_tray_scheduler.py tests/step_defs/test_74a_gui_state_pipeline.py tests/step_defs/test_91_gui_session_determinism.py -q --tb=short --no-cov`, plus `uv run ty check src && uv run ruff check . && uv run ruff format --check .`.
