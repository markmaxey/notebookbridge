# Feature 25.7: Playwright Rendered-UI E2E Verification Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the Tier 2 Playwright rendered-browser E2E verification suite (`@pytest.mark.gui_e2e`) in [tests/e2e/gui/](../../../tests/e2e/gui/) driving real `Flet --web` (`NotebookBridgeUniversalApp` in desktop and mobile layouts) and `WebDashboard` subprocesses over ephemeral localhost ports, backed by Tier 1 BDD preflight and subprocess lifecycle tests in [tests/features/80a_gui_e2e_harness_preflight.feature](../../../tests/features/80a_gui_e2e_harness_preflight.feature).

**Architecture:** Implement ephemeral port allocation (`_allocate_free_port`), HTTP readiness polling (`_wait_for_http_ready`), guaranteed `try/finally` subprocess teardown (`_terminate_subprocess`), context-managed process lifecycle (`managed_server_subprocess`), and ADR 0014 Decision 4 Chromium preflight policy (`check_chromium_e2e_readiness`) in [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py). Drive all three `@gui_e2e` scenarios in [tests/features/80_gui_playwright_browser_e2e.feature](../../../tests/features/80_gui_playwright_browser_e2e.feature) via [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), and verify preflight fail-fast / local-skip behavior, live CLI web subprocess startup/shutdown, and desktop drawer auto-close unconditionally in Tier 1 [tests/step_defs/test_80a_gui_e2e_harness_preflight.py](../../../tests/step_defs/test_80a_gui_e2e_harness_preflight.py).

**Tech Stack:** Python 3.11+, `uv`, `playwright>=1.65.3`, `flet>=1.1.4`, `flet-web>=1.1.4`, `uvicorn>=0.34.0`, `httpx>=0.29.0`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) (Feature 25.7, Sections 3.7 & 4.3), [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md) (PM-1, PM-10, PM-11), and [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md) (Decision 4 Tier 2).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, [scripts/validate_all.sh](../../../scripts/validate_all.sh)). Python 3.11+ idioms (`pathlib`, built-in generics, `X | Y`).
- **BDD Mandate:** ALL tests MUST use Gherkin `.feature` files and `pytest-bdd` step definitions.
- **Scope:** Feature 25.7 deliverables:
  - [docs/superpowers/plans/2026-12-13-cap25-7-playwright-browser-e2e.md](2026-12-13-cap25-7-playwright-browser-e2e.md) (this plan)
  - [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_on_drawer_change` auto-close via `page.run_task(page.close_drawer)`)
  - [tests/features/80_gui_playwright_browser_e2e.feature](../../../tests/features/80_gui_playwright_browser_e2e.feature)
  - [tests/e2e/gui/\_\_init\_\_.py](../../../tests/e2e/gui/__init__.py)
  - [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py)
  - [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py)
  - [tests/features/80a_gui_e2e_harness_preflight.feature](../../../tests/features/80a_gui_e2e_harness_preflight.feature)
  - [tests/step_defs/test_80a_gui_e2e_harness_preflight.py](../../../tests/step_defs/test_80a_gui_e2e_harness_preflight.py)
- **Preflight Policy:** `check_chromium_e2e_readiness(pytest_config)` probes Playwright Chromium launch cleanly. When `CI` is truthy or `-m gui_e2e` is explicitly requested (and not negated via `not gui_e2e`), launch failure MUST call `pytest.fail(...)` unconditionally. Only when running locally without `CI` and without explicit `-m gui_e2e`, it calls `pytest.skip(...)` with an explicit missing-`libatomic.so.1` / `uv run playwright install --with-deps chromium` diagnostic so Tier 1 `uv run pytest` passes locally.

## User Story & Scenario Mapping

- **Story 25.7.1** (*Shared Tier 2 E2E Infrastructure + Scenario 1: Desktop Browser Navigation & Forms*): Build [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) (`_allocate_free_port`, `_wait_for_http_ready`, `_terminate_subprocess`, `managed_server_subprocess`, `check_chromium_e2e_readiness`, `flet_desktop_server_url`, `flet_mobile_server_url`, `web_dashboard_server_url`, `playwright_browser`, `browser_page`) and implement Desktop (`1280x800`) 6-workspace drawer navigation + Setup/Settings form DOM verification against [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py).
- **Story 25.7.2** (*Scenario 2: Mobile Viewport Adaptive Navigation & Checklist*): Implement Mobile (`390x844`) `NavigationBar` workspace switching and `Sources & Discovery` checklist scanning/toggling DOM verification against `notebookbridge gui --mobile --web --no-browser` ([src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)).
- **Story 25.7.3** (*Scenario 3: Rendered `WebDashboard` Live WebSocket & Metrics Verification*): Implement `WebDashboard` ([src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)) Chromium DOM verification asserting `"NotebookBridge Web Dashboard"`, live `/ws/status` + `/ws/metrics` updates, and `#emit-event-form` submission appearing in `#events`.
- **Tier 1 Preflight & Harness Verification (`80a`):** Unconditionally verify `check_chromium_e2e_readiness` fail-fast vs local-skip policies, live `notebookbridge gui --web --no-browser` / `notebookbridge web-dashboard --no-browser` subprocess HTTP 200 readiness + clean teardown, and desktop `NavigationDrawer` auto-close on a running `Session` loop.

---

### Task 1: Tier 1 Harness Preflight & Subprocess BDD Feature (`80a`) — Red Phase

**Files:**
- Create: [tests/features/80a_gui_e2e_harness_preflight.feature](../../../tests/features/80a_gui_e2e_harness_preflight.feature)
- Create: [tests/step_defs/test_80a_gui_e2e_harness_preflight.py](../../../tests/step_defs/test_80a_gui_e2e_harness_preflight.py)

- [x] **Step 1: Write [tests/features/80a_gui_e2e_harness_preflight.feature](../../../tests/features/80a_gui_e2e_harness_preflight.feature) covering preflight fail-fast/skip policy, live subprocess HTTP 200 readiness + clean termination, and desktop `NavigationDrawer` auto-close.**
- [x] **Step 2: Write [tests/step_defs/test_80a_gui_e2e_harness_preflight.py](../../../tests/step_defs/test_80a_gui_e2e_harness_preflight.py) loading [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) via `importlib.util.spec_from_file_location`.**
- [x] **Step 3: Run `uv run pytest tests/step_defs/test_80a_gui_e2e_harness_preflight.py --no-cov -v` to confirm TDD red failure before creating [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py).**

---

### Task 2: Tier 2 E2E Infrastructure ([tests/e2e/gui/\_\_init\_\_.py](../../../tests/e2e/gui/__init__.py) & [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py)) — Green Phase for `80a`

**Files:**
- Create: [tests/e2e/gui/\_\_init\_\_.py](../../../tests/e2e/gui/__init__.py)
- Create: [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_on_drawer_change` calls `page.run_task(page.close_drawer)`)

**Interfaces:**
- `_allocate_free_port() -> int`
- `_wait_for_http_ready(url: str, *, process: subprocess.Popen[str] | None = None, timeout: float = 25.0) -> None`
- `_terminate_subprocess(process: subprocess.Popen[str], *, timeout: float = 5.0) -> None`
- `managed_server_subprocess(cmd: list[str], *, ready_url: str, timeout: float = 25.0) -> Generator[subprocess.Popen[str], None, None]`
- `check_chromium_e2e_readiness(pytest_config: pytest.Config, *, probe_fn: Callable[[], None] | None = None) -> None`
- Session/module/function fixtures: `chromium_e2e_ready`, `playwright_browser`, `browser_page`, `flet_desktop_server_url`, `flet_mobile_server_url`, `web_dashboard_server_url`.

- [x] **Step 1: Implement [tests/e2e/gui/\_\_init\_\_.py](../../../tests/e2e/gui/__init__.py) and [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py).**
  - Bind `127.0.0.1:0` in `_allocate_free_port()`.
  - Launch real CLI subprocesses (`uv run notebookbridge gui --web --no-browser --host 127.0.0.1 --port <free>`, `uv run notebookbridge gui --mobile --web --no-browser ...`, `uv run notebookbridge web-dashboard --no-browser ...`) inside `managed_server_subprocess` using `tempfile.TemporaryFile` logs (no pipe buffer deadlocks) and guaranteed `try/finally` `_terminate_subprocess` (`terminate` -> `wait` -> `kill`).
  - Implement `check_chromium_e2e_readiness(pytest_config)`: probe Playwright Chromium launch cleanly; raise `pytest.fail(...)` whenever `CI` is truthy or `-m gui_e2e` is explicitly requested (and not negated with `not gui_e2e`); otherwise call `pytest.skip(...)` with explicit `libatomic.so.1` and `uv run playwright install --with-deps chromium` remediation instructions.
- [x] **Step 2: Run `uv run pytest tests/step_defs/test_80a_gui_e2e_harness_preflight.py --no-cov -v` and verify all `80a` Tier 1 scenarios pass.**

---

### Task 3: Tier 2 Playwright Rendered-UI E2E Feature & Step Definitions (`80`)

**Files:**
- Create: [tests/features/80_gui_playwright_browser_e2e.feature](../../../tests/features/80_gui_playwright_browser_e2e.feature)
- Create: [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py)

- [x] **Step 1: Write [tests/features/80_gui_playwright_browser_e2e.feature](../../../tests/features/80_gui_playwright_browser_e2e.feature) with the 3 `@gui_e2e` scenarios from Cap 25 Spec Section 3.7.**
- [x] **Step 2: Implement [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) using `pytest-bdd` and Playwright `sync_api`:**
  - Enable Flutter Web accessibility tree (`flt-semantics-placeholder` click -> `flt-semantics` host ready) and match semantic nodes via both `aria-label` and `<span>` child text (`_semantic_by_text`).
  - **Scenario 1 (Desktop `1280x800`):** Click AppBar menu button via `_click_open_navigation` (`aria-label` / `aria-describedby` tooltip / leading fallback), navigate across all 6 workspaces (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) with auto-closing drawer, trigger `1-Click Zero-PII Config` in Setup & Presets, switch to `State, Settings & Diagnostics` -> `Settings & Overrides`, interact with `Maximum Words Cap (max_words)` / `Reset to Defaults`, and assert updated DOM state.
  - **Scenario 2 (Mobile `390x844`):** Tap `NavigationBar` destinations (`Sources & Discovery`, `Monitor & Extract`), scan [tests/fixtures/sample_sources](../../../tests/fixtures/sample_sources) (resolved via `Path(__file__).resolve().parents[2] / "fixtures" / "sample_sources"`) via `Local & Cloud` tab, switch to `Source Checklist`, toggle a candidate checkbox, and assert updated `Selected:` count in the live DOM.
  - **Scenario 3 (`WebDashboard`):** Load `web_dashboard_server_url`, assert `"NotebookBridge Web Dashboard"`, wait for `#ws-status-indicator` `"Connected"` and numeric `#cpu-percent` / `#ram-usage` WebSocket telemetry, submit `#emit-event-form`, and assert the emitted event renders in `#events`.
- [x] **Step 3: Verify `check_chromium_e2e_readiness` enforcement in local environments without `libatomic.so.1`:**
  - Run `uv run pytest tests/e2e/gui/test_80_gui_playwright_browser_e2e.py -m gui_e2e --no-cov -v` and confirm it **fails fast** with the explicit `libatomic.so.1` / `uv run playwright install --with-deps chromium` diagnostic.
  - Run `uv run pytest tests/e2e/gui/test_80_gui_playwright_browser_e2e.py --no-cov -v` (without `-m gui_e2e` and without `CI`) and confirm it **skips cleanly** with the diagnostic.

---

### Task 4: Full Verification Gate & Commit

- [x] **Step 1: Run `uv run ruff check .` and `uv run ruff format --check .`.**
- [x] **Step 2: Run `uv run ty check`.**
- [x] **Step 3: Run `uv run pytest tests/step_defs/test_80a_gui_e2e_harness_preflight.py --no-cov -v`.**
- [x] **Step 4: Run full [scripts/validate_all.sh](../../../scripts/validate_all.sh) and confirm all gates pass (with `test_80a` passing and `test_80` skipping cleanly locally without `libatomic.so.1`).**
- [x] **Step 5: Stage and commit all Feature 25.7 files cleanly on `feat/cap25-7-playwright-browser-e2e`.**
