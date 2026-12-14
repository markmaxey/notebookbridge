# Capability 18: Desktop GUI Non-Technical Wizard & System Tray Live Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide non-technical desktop users with a visual setup wizard with 1-click zero-PII configuration generation and real-time progress bars, alongside a live system tray applet status monitor with status icons, tooltips, and desktop notification popups.

**Architecture:** Extend `SetupWizardController` in [src/notebookbridge/gui/wizard.py](../../src/notebookbridge/gui/wizard.py) with zero-PII config generator UI actions and progress bar state hooks, while extending `SystemTrayAdapter` and `TrayScheduler` in [src/notebookbridge/adapters/tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py) with dynamic status icon states (`IDLE`, `SYNCING`, `PAUSED`, `ERROR`) and live tooltip metrics. Executable BDD scenarios test both features in `tests/features/52_gui_live_monitor.feature`.

**Tech Stack:** Python 3.11+, `pytest`, `pytest-bdd`, `ty`, `ruff`, `modern-python` toolchain with `uv`.

**Spec:** [docs/superpowers/specs/2026-12-11-layer18-desktop-gui-live-monitor-spec.md](../specs/2026-12-11-layer18-desktop-gui-live-monitor-spec.md)

## Global Constraints

- Python 3.11+ strict typing compatible with `ty check`.
- Code formatting and linting clean via `ruff check . && ruff format --check .`.
- Exclusively BDD executable Gherkin feature testing via `pytest-bdd`.
- Zero-PII leak safety in generated configuration profiles.
- Headless execution fallback for desktop UI controllers in CI pipelines.

## Review Focus

- Invalid primary email string passed to wizard without triggering validation error -> Handled via `ValidationError` / `_validate_credentials`.
- Headless execution environment without GUI display server -> Supported via decoupled state controllers and optional notification handlers.
- Concurrent scheduler triggers causing status icon race conditions -> Protected by `TrayScheduler._exec_lock` and thread-safe property reads.
- Non-writable target state or download directory -> Prevented by `_ensure_writable_directory` pre-check in wizard controller.
- Background sync callback throwing unhandled exception -> Caught in scheduler run loop, setting status icon to `ERROR` and logging diagnostic message.

---

### Task 1: Feature 18.1 — Visual Setup Wizard Progress Hooks & 1-Click Zero-PII Config Generator

**Files:**
- Modify: [src/notebookbridge/gui/wizard.py](../../src/notebookbridge/gui/wizard.py)
- Create: `tests/features/52_gui_live_monitor.feature`
- Create: `tests/step_defs/test_52_gui_live_monitor.py`

**Interfaces:**
- Consumes: `SetupWizardController` and `GatedRegistrationProfile`
- Produces: `SetupWizardController.generate_zero_pii_config(target_dir: Path | str | None = None) -> WizardConfiguration` and `on_progress` progress reporting callback

- [ ] **Step 1: Write the failing Gherkin feature file and step definition for Feature 18.1**

Create `tests/features/52_gui_live_monitor.feature`:
```gherkin
Feature: 18 Desktop GUI Non-Technical Wizard & System Tray Live Monitor

  Scenario: Non-technical visual setup wizard configures test environments
    Given a SetupWizardController initialized with default settings
    When the user updates configuration with primary email "user@example.com" and state directory "state_test"
    And the user triggers the 1-click zero-PII config generator action
    Then a zero-PII configuration profile is created with valid paths
    And the setup wizard reports progress bar completion at 100 percent
```

Create `tests/step_defs/test_52_gui_live_monitor.py` with initial step definitions.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_52_gui_live_monitor.py`
Expected: FAIL due to missing `generate_zero_pii_config` or step resolution.

- [ ] **Step 3: Implement `generate_zero_pii_config` and `on_progress` in `src/notebookbridge/gui/wizard.py`**

Add `progress_percent: float = 0.0` and `on_progress` callback handling to `SetupWizardController`. Implement `generate_zero_pii_config` to automatically populate default zero-PII profile settings and advance progress to 100.0%.

- [ ] **Step 4: Run quality gates to verify pass**

Run: `uv run pytest tests/step_defs/test_52_gui_live_monitor.py`
Run: `uv run ty check`
Run: `uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit Task 1**

```bash
git add src/notebookbridge/gui/wizard.py tests/features/52_gui_live_monitor.feature tests/step_defs/test_52_gui_live_monitor.py
git commit -m "feat(gui): implement visual setup wizard progress hooks and 1-click zero-PII config generator"
```

---

### Task 2: Feature 18.2 — System Tray Applet Live Status Icons & Tooltips

**Files:**
- Modify: [src/notebookbridge/adapters/tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py)
- Modify: `tests/features/52_gui_live_monitor.feature`
- Modify: `tests/step_defs/test_52_gui_live_monitor.py`

**Interfaces:**
- Consumes: `TrayScheduler` and `SystemTrayAdapter`
- Produces: `TrayStatusIcon` enum, `SystemTrayAdapter.current_status_icon` property, and `SystemTrayAdapter.get_tooltip_text()`

- [ ] **Step 1: Append Feature 18.2 Scenario and step definition**

Append `Scenario: System tray applet displays live ingestion status` to `tests/features/52_gui_live_monitor.feature`:
```gherkin
  Scenario: System tray applet displays live ingestion status
    Given a TrayScheduler and SystemTrayAdapter with a registered sync callback
    When the background scheduler transitions state to RUNNING and executes a sync operation
    Then the system tray adapter updates its tray status icon to "SYNCING"
    And upon completion the tray status icon transitions to "IDLE" with an updated sync counter
```

Implement step definitions in `tests/step_defs/test_52_gui_live_monitor.py`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_52_gui_live_monitor.py -k "System tray applet"`
Expected: FAIL due to missing `current_status_icon` or `TrayStatusIcon`.

- [ ] **Step 3: Implement `TrayStatusIcon` and status tracking in `src/notebookbridge/adapters/tray_scheduler.py`**

Define `TrayStatusIcon(StrEnum)` (`IDLE`, `SYNCING`, `PAUSED`, `ERROR`). Update `TrayScheduler` and `SystemTrayAdapter` to track execution lifecycle and update status icon and tooltips dynamically during sync operations.

- [ ] **Step 4: Run full test suite and quality gates**

Run: `uv run pytest`
Run: `uv run ty check`
Run: `uv run ruff check . && uv run ruff format --check .`

- [ ] **Step 5: Commit Task 2**

```bash
git add src/notebookbridge/adapters/tray_scheduler.py tests/features/52_gui_live_monitor.feature tests/step_defs/test_52_gui_live_monitor.py
git commit -m "feat(tray): implement live system tray status icons, tooltips, and sync counter tracking"
```
