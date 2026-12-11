# EGM Technical Design Spec: Capability 18 — Desktop GUI Non-Technical Wizard & System Tray Live Monitor

## 1. Executive Summary & Capability Overview

- **Capability:** Capability 18 (Desktop UX & System Tray Operations)
- **Capability AC:** *Provides a visual setup wizard for non-technical users with real-time progress bars, 1-click zero-PII config generator UI, and live system tray status icons.*
- **Version:** v2.7.0
- **Target Module Boundaries:** `src/notebookbridge/gui/` and [src/notebookbridge/adapters/tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py)
- **Target Test File:** `tests/features/52_gui_live_monitor.feature`

---

## 2. Feature Breakdown & Requirements Hierarchy

### Feature 18.1: Visual Setup Wizard & 1-Click Zero-PII Config Generator
- **Parent Capability:** Capability 18
- **Feature AC:** Provides non-technical users with a visual step-by-step setup wizard, real-time stage progress bars, and 1-click zero-PII configuration generation.
- **Target Gherkin File:** `tests/features/52_gui_live_monitor.feature`
- **WSJF Score:** 17.00 (CoD: 34, Job Size: 2)
- **Status:** Planned

### Feature 18.2: System Tray Applet & Live Ingestion Status Monitor
- **Parent Capability:** Capability 18
- **Feature AC:** Displays live ingestion status icons, tooltips, sync counters, and desktop notification popups in the system tray during background operations.
- **Target Gherkin File:** `tests/features/52_gui_live_monitor.feature`
- **WSJF Score:** 16.00 (CoD: 32, Job Size: 2)
- **Status:** Planned

---

## 3. Gherkin Scenarios Specification

### File: `tests/features/52_gui_live_monitor.feature`

```gherkin
Feature: 18 Desktop GUI Non-Technical Wizard & System Tray Live Monitor

  Scenario: Non-technical visual setup wizard configures test environments
    Given a SetupWizardController initialized with default settings
    When the user updates configuration with primary email "user@example.com" and state directory "state_test"
    And the user triggers the 1-click zero-PII config generator action
    Then a zero-PII configuration profile is created with valid paths
    And the setup wizard reports progress bar completion at 100 percent

  Scenario: System tray applet displays live ingestion status
    Given a TrayScheduler and SystemTrayAdapter with a registered sync callback
    When the background scheduler transitions state to RUNNING and executes a sync operation
    Then the system tray adapter updates its tray status icon to "SYNCING"
    And upon completion the tray status icon transitions to "IDLE" with an updated sync counter
```

---

## 4. Architecture & Technical Design (`modern-python`)

### 4.1 Module Extensions in `src/notebookbridge/gui/`

1. **`SetupWizardController` Enhancements ([src/notebookbridge/gui/wizard.py](../../src/notebookbridge/gui/wizard.py))**:
   - Add `generate_zero_pii_config(target_dir: Path | str | None = None) -> WizardConfiguration` method to automatically generate PII-scrubbed configurations without manual email entry.
   - Add `progress_percent: float` property and `on_progress: Callable[[float, str], None] | None` callback handler for real-time progress bar UI binding.

2. **`SystemTrayAdapter` Enhancements ([src/notebookbridge/adapters/tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py))**:
   - Define `TrayStatusIcon(StrEnum)` with values: `IDLE = "IDLE"`, `SYNCING = "SYNCING"`, `PAUSED = "PAUSED"`, `ERROR = "ERROR"`.
   - Add `current_status_icon: TrayStatusIcon` property to `SystemTrayAdapter`.
   - Add `get_tooltip_text() -> str` method returning formatted string: `"NotebookBridge: <Status> | Synced: <count> items"`.

### 4.2 Quality & Type Constraints
- Compatible with Python 3.11+ strict typing (`ty check`).
- Formatted and linted via `ruff`.
- Executable BDD tests via `pytest-bdd` in `tests/features/52_gui_live_monitor.feature` and `tests/step_defs/test_52_gui_live_monitor.py`.
