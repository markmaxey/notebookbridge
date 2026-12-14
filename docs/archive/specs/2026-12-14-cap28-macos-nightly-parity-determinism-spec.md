# EGM Technical Design Spec: Capability 28 — Nightly MacBook Pro / macOS CI, Cross-Platform Linux Parity & Deterministic E2E Hardening

**Date:** 2026-12-14
**Capability:** Capability 28 (Features 28.1–28.3)
**Target Version:** `v3.4.1` (patch release synchronized at Capability 28 close via [scripts/sync_version.py](../../../scripts/sync_version.py); [pyproject.toml](../../../pyproject.toml) remains `3.4.0` during Feature execution)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)
**Pre-Mortem Audit:** [docs/superpowers/specs/2026-12-14-cap28-pre-mortem-audit.md](2026-12-14-cap28-pre-mortem-audit.md)

---

## 1. Executive Summary, Problem Statement & Capability Overview

- **Capability:** Capability 28: Nightly MacBook Pro / macOS CI Verification, Cross-Platform Linux Parity & Deterministic E2E Hardening
- **Capability AC:** *MacBook Pro (`macos-latest` Apple Silicon `arm64`) and Intel Mac (`macos-15-intel` `x86_64`) builds and full quality gates run automatically every night at 07:00 UTC without `continue-on-error` (triggering GitHub failure emails without impacting `master`'s CI badge); [release.yml](../../../.github/workflows/release.yml) produces accurately named `arm64` and `x86_64` macOS binaries; Playwright GUI E2E and BDD suites pass `-p randomly --count=5` deterministically via per-session `NotebookBridgeUniversalApp` isolation and condition-based waits; and Linux CI locally verifies `multiprocessing` `spawn`, symlinked `/private/var` `tmp_path` resolution, mocked `darwin`/`win32` branches, and multi-viewport Playwright sweeps.*

### The Problem
1. **MacBook Pro Verification Gap:** [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) runs `macos-ci` only on `workflow_dispatch` with `continue-on-error: true` to avoid `macos-latest` runner-capacity noise on PRs, which suppresses automatic GitHub failure alerts for MacBook Pro (`arm64`) regressions. Meanwhile, [.github/workflows/release.yml](../../../.github/workflows/release.yml) builds on `macos-latest` (`arm64`) but names the artifact `notebookbridge-macos-x86_64`.
2. **Playwright GUI E2E Session Flakiness:** Wave 1A (`uv run pytest -p randomly --count=3`) exposed 6 intermittent timeouts across [test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) and [test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py) caused by `run_universal_app()` sharing a single `NotebookBridgeUniversalApp` instance across multiple Flet web client connections and `page.on_disconnect` shutting down the shared coordinator.
3. **Cross-Platform Blind Spots on Linux:** Linux defaults to `fork` in `ProcessPoolExecutor` ([parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py)), 5 test files omit `.resolve()` on `tmp_path` assertions (breaking under macOS `/var` -> `/private/var` symlinks), unconditional `time.sleep` / `wait_for_timeout` calls remain in tests, and Playwright sweeps cover only `1280x800` and `390x844`.

### Goals & Non-Goals
- **Goals:**
  1. Add `.github/workflows/ci_macos_nightly.yml` (`0 7 * * *` UTC + `workflow_dispatch`, matrix `[macos-latest, macos-15-intel]`, `fail-fast: false`, zero `continue-on-error`) and align `.github/workflows/release.yml` macOS binary naming (`arm64` + `x86_64`).
  2. Eliminate shared-singleton session leakage in `run_universal_app(web=True)` and harden Playwright E2E + BDD tests to pass `-p randomly --count=5` cleanly with condition-based waits.
  3. Maximize Linux local parity for macOS/Windows behaviors (`spawn` context, `/private/var` symlink simulation, `.resolve()` normalization, mocked `darwin`/`win32` BDD tests, desktop + mobile viewport sweeps).
- **Non-Goals:**
  - Making `macos-latest` a blocking gate on PR/branch pushes in `.github/workflows/ci.yml` (per `AGENTS.md` capacity-starvation policy).
  - Implementing Capability 27 watchlist monitoring or change-diff features.

---

## 2. Feature Breakdown, WSJF Mapping & User Stories

### Feature 28.1: Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment
- **Parent Capability:** Capability 28
- **Feature AC:** Adds `.github/workflows/ci_macos_nightly.yml` running Ruff, `ty check`, `pytest`, `CISecurityGate`, and PyInstaller `--help` smoke on `[macos-latest, macos-15-intel]` (`0 7 * * *` UTC + `workflow_dispatch`, `fail-fast: false`, no `continue-on-error`), preserves `ci.yml`'s `macos-ci` contract, and updates `.github/workflows/release.yml` to build `notebookbridge-macos-arm64` (`macos-latest`) and `notebookbridge-macos-x86_64` (`macos-15-intel`).
- **Target Gherkin File:** `tests/features/90_macos_nightly_ci_workflow.feature`
- **WSJF Score:** 40.00 (CoD: 40, Job Size: 1)
- **Gherkin Scenarios:**
  1. `Scenario: Nightly macOS CI triggers at 07:00 UTC on Apple Silicon and Intel without continue-on-error`
     ```gherkin
     Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture

       Scenario: Nightly macOS CI triggers at 07:00 UTC on Apple Silicon and Intel without continue-on-error
         Given the nightly macOS workflow file ".github/workflows/ci_macos_nightly.yml"
         When inspecting the workflow schedule, runner matrix, and quality gate steps
         Then it should schedule cron "0 7 * * *" with workflow_dispatch
         And it should target both "macos-latest" and "macos-15-intel" with fail-fast false and no continue-on-error
         And it should execute ruff, ty check, pytest, security gate, and PyInstaller smoke checks
     ```
  2. `Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries`
     ```gherkin
       Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries
         Given the release workflow file ".github/workflows/release.yml"
         When inspecting the macOS executable build matrix
         Then it should emit "notebookbridge-macos-arm64" on "macos-latest" and "notebookbridge-macos-x86_64" on "macos-15-intel"
     ```
- **User Stories:**
  - **Story 28.1.1:** Author `.github/workflows/ci_macos_nightly.yml` (`schedule: cron '0 7 * * *'` + `workflow_dispatch`, `matrix.os: [macos-latest, macos-15-intel]`, `fail-fast: false`, no `continue-on-error`, diagnostics upload on failure, PyInstaller `--help` probe) and update `.github/workflows/release.yml` (`build-macos-executable` matrix for `[macos-latest, macos-15-intel]` emitting `notebookbridge-macos-arm64` and `notebookbridge-macos-x86_64`, using `name: binary-${{ matrix.os }}` in `actions/upload-artifact@v4` so the matrix jobs never collide and `publish-release`'s `pattern: binary-*` merges both assets cleanly).
  - **Story 28.1.2:** Add `tests/features/90_macos_nightly_ci_workflow.feature` + `tests/step_defs/test_90_macos_nightly_ci_workflow.py` validating YAML structure, triggers, runners, and artifact names.

### Feature 28.2: Deterministic Flet Web Session Isolation & Wait Hardening
- **Parent Capability:** Capability 28
- **Feature AC:** Isolates per-WebSocket-session `NotebookBridgeUniversalApp` instances in `run_universal_app(web=True)` so concurrent/sequential browser sessions never share `_active_view`, `workspace_state`, or a shut-down `PipelineCoordinator`; hardens `tests/e2e/gui/` navigation & session fixtures; fixes `.resolve()` in `test_74a_gui_state_pipeline.py`; and replaces unconditional `time.sleep`/`wait_for_timeout` calls with condition-based waits so `-p randomly --count=5` passes cleanly.
- **Target Gherkin File:** `tests/features/91_gui_session_determinism.feature`
- **WSJF Score:** 21.00 (CoD: 42, Job Size: 2)
- **Gherkin Scenarios:**
  1. `Scenario: Separate Flet web client connections receive isolated NotebookBridgeUniversalApp sessions`
     ```gherkin
     Feature: 28.2 Deterministic Flet Web Session Isolation and Wait Hardening

       Scenario: Separate Flet web client connections receive isolated NotebookBridgeUniversalApp sessions
         Given a Flet web session factory built for NotebookBridgeUniversalApp
         When two sequential client pages connect and the first page mutates active view and disconnects
         Then the second client page should initialize on Setup & Presets with an active PipelineCoordinator
     ```
  2. `Scenario: Background scheduler and dashboard shutdown verification use condition-based waits`
     ```gherkin
       Scenario: Background scheduler and dashboard shutdown verification use condition-based waits
         Given a TrayScheduler and PipelineCoordinator WebDashboard lifecycle
         When background execution completes and coordinator shutdown finishes
         Then condition-based synchronization confirms sync completion and closed server state without fixed sleeps
     ```
- **User Stories:**
  - **Story 28.2.1:** Refactor `run_universal_app()` in [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) via a testable `build_web_session_entrypoint(form_factor: str) -> Callable[[ft.Page], None]` helper so when `web=True`, `run_universal_app()` passes `build_web_session_entrypoint(form_factor)` directly to `ft_app.run(...)` without instantiating an outer `app` singleton (and `finally:` only calls `app._shutdown_session()` if `app is not None`, while per-session cleanup runs via `page.on_disconnect = session_app._shutdown_session` inside each session).
  - **Story 28.2.2:** Harden [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py), [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), and [tests/e2e/gui/test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py) (explicit active tab selection, condition-based `wait_for_function` / `expect` replacing fixed `wait_for_timeout` and retry `time.sleep`), and add `tests/features/91_gui_session_determinism.feature` + `tests/step_defs/test_91_gui_session_determinism.py`.
  - **Story 28.2.3:** Replace unconditional `time.sleep` in [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py) (`threading.Event`) and [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) (condition poll + `.resolve()` at line 271/336).

### Feature 28.3: Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps
- **Parent Capability:** Capability 28
- **Feature AC:** Adds `mp_start_method` (`spawn`) support to `ParallelExtractor`, normalizes `.resolve()` in `test_75`, `test_77`, `test_79`, `test_81`, adds `/private/var` symlink simulation and mocked `darwin`/`win32` BDD scenarios, and sweeps desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) Playwright viewports without horizontal overflow.
- **Target Gherkin File:** `tests/features/92_cross_platform_linux_parity.feature`
- **WSJF Score:** 19.00 (CoD: 38, Job Size: 2)
- **Gherkin Scenarios:**
  ```gherkin
  Feature: 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps

    Scenario: ParallelExtractor executes batch parsing cleanly under multiprocessing spawn context
      Given a ParallelExtractor configured with use_process_pool True and mp_start_method "spawn"
      When processing a mixed valid and malformed payload batch
      Then all valid payloads parse cleanly and malformed payloads are quarantined without pickling errors
      And configuring an unsupported mp_start_method raises ValidationError

    Scenario: Symlinked temporary directory paths simulate macOS /private/var resolution parity
      Given a symlinked temporary root simulating macOS /var to /private/var resolution
      When initializing GuiWorkspaceState, AtomicJsonStateRepository, and PlaywrightNotebookLMGateway across the symlink
      Then resolved state and profile paths match their canonical targets consistently

    Scenario: Mocked darwin and win32 platform branches produce valid diagnostics, regex, and installer outputs
      Given mocked sys.platform and os.name values for darwin and win32
      When generating desktop installer configs, platform regex matchers, and environment diagnostics
      Then each platform branch produces valid target artifacts without raising platform errors

    @gui_e2e
    Scenario: Playwright Chromium renders all desktop and mobile viewports without horizontal overflow
      Given a live Flet web server running NotebookBridgeUniversalApp for viewport sweeps
      When Playwright Chromium opens desktop viewports 1280x800 and 1440x900 and mobile viewports 375x667, 390x844, and 412x915
      Then each viewport renders Setup Wizard with visible navigation controls and zero horizontal overflow
  ```
- **User Stories:**
  - **Story 28.3.1:** Update `ParallelExtractor.__init__` in [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py) with keyword-only `*, use_process_pool: bool = True, mp_start_method: str | None = None`, validating non-None values against `multiprocessing.get_all_start_methods()` (raising `ValidationError` on invalid values) and passing `mp_context=multiprocessing.get_context(self.mp_start_method)` to `ProcessPoolExecutor` only when `use_process_pool=True` and `mp_start_method is not None`.
  - **Story 28.3.2:** Normalize `.resolve()` on `tmp_path` assertions in [test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py), [test_77_gui_processing_targets.py](../../../tests/step_defs/test_77_gui_processing_targets.py), [test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py), and [test_81_gui_production_parity_ux.py](../../../tests/step_defs/test_81_gui_production_parity_ux.py), and implement `tests/features/92_cross_platform_linux_parity.feature` + `tests/step_defs/test_92_cross_platform_linux_parity.py` (`spawn`, symlinked `/private/var` simulation, mocked `darwin`/`win32`).
  - **Story 28.3.3:** Add Playwright desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) viewport sweeps in `tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py` bound to Scenario 4 of `92_cross_platform_linux_parity.feature`. Each sweep uses an isolated browser context (`browser.new_context(viewport=...)`) and non-mutating root/navigation checks so Feature 28.3 tests pass independently on its worktree even prior to integrating Feature 28.2.

---

## 3. Architecture, Module Boundaries & File Ownership (Disjoint Wave 3 Matrix)

| Feature / Branch | Owned Production & Config Files | Owned Test & Feature Files |
| :--- | :--- | :--- |
| **28.1** (`feat/cap28-macos-nightly-ci`) | `.github/workflows/ci_macos_nightly.yml` (New), [.github/workflows/release.yml](../../../.github/workflows/release.yml) (Mod) | `tests/features/90_macos_nightly_ci_workflow.feature` (New), `tests/step_defs/test_90_macos_nightly_ci_workflow.py` (New) |
| **28.2** (`fix/cap28-e2e-determinism`) | [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (Mod) | [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py), [test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), [test_82_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_82_gui_full_matrix_e2e.py), [test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py), [test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py), `tests/features/91_gui_session_determinism.feature` (New), `tests/step_defs/test_91_gui_session_determinism.py` (New) |
| **28.3** (`feat/cap28-cross-platform-parity`) | [src/notebookbridge/services/parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py) (Mod) | [test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py), [test_77_gui_processing_targets.py](../../../tests/step_defs/test_77_gui_processing_targets.py), [test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py), [test_81_gui_production_parity_ux.py](../../../tests/step_defs/test_81_gui_production_parity_ux.py), `tests/features/92_cross_platform_linux_parity.feature` (New), `tests/step_defs/test_92_cross_platform_linux_parity.py` (New), `tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py` (New) |

All three Feature file sets are **100% disjoint** so Wave 3 can run concurrently across 3 isolated `git worktree` branches without merge conflicts.

---

## 4. Verification & Acceptance Gates

- **Toolchain (`modern-python`):** Exclusive `uv` usage; strict `uv run ty check src`, `uv run ruff check .`, `uv run ruff format --check .`.
- **Determinism:** `uv run pytest -p randomly --count=5` on every touched test file (including `tests/e2e/gui/`) with zero failures.
- **Workflow Lint:** `actionlint` / `zizmor` via `prek` or CI security gate on `.github/workflows/*.yml`.
- **Full Gate & Remote CI:** `./scripts/validate_all.sh` passes locally, followed by branch CI `gh run watch` (`ubuntu-latest`, `windows-latest`), and optional `workflow_dispatch` trigger on `ci_macos_nightly.yml` before/after merging to `master` and tagging `v3.4.1`.
