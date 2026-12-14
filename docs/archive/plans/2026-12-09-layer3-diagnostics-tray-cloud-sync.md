# Layer 3: Diagnostics, System Tray Scheduler & Cloud Sync Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Layer 3 background operations, observability (PII-free diagnostic support bundle exporter), system tray adapter with background scheduler, and opt-in cloud sync/multi-account profile gateway.

**Architecture:** Build clean, modular utilities and adapters ([src/notebooklm/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py), [src/notebooklm/gui/diagnostics.py](../../../src/notebookbridge/gui/diagnostics.py), [src/notebooklm/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py), [src/notebooklm/adapters/cloud_sync.py](../../../src/notebookbridge/adapters/cloud_sync.py)) adhering to domain-driven layer isolation, Python 3.11+ type safety (`ty check`), and Ruff linting standards.

**Tech Stack:** Python 3.11+, `zipfile`, `logging`, `threading`, `pathlib`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md)

## Global Constraints

- Python Toolchain: `uv run pytest`, `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`
- Modern Python Standards: `src/` layout, Python 3.11+ typing (`list[str]`, `dict[str, Any]`, `pathlib.Path`), zero untyped interfaces.
- BDD Requirement: ALL tests written as executable Gherkin `.feature` files in `tests/features/*.feature` with step definitions in `tests/step_defs/test_*.py`.
- Security & Privacy: Zero PII, auth tokens, passwords, or raw document content allowed in diagnostic log bundles.
- Cloud Sync Default: Opt-in only; disabled by default unless explicitly configured per profile.

## Review Focus

1. Diagnostic PII scrubber must remove email addresses, bearer/auth tokens, passwords, and local home directory absolute paths from exported logs.
2. Diagnostic bundle generation must handle missing log files gracefully without crashing.
3. System tray scheduler thread must support thread-safe start, pause, resume, stop, and manual execution triggers without locking main thread.
4. Tray scheduler must fall back gracefully when OS desktop notification/tray GUI dependencies are headless or unavailable.
5. Cloud sync gateway must isolate state and directories across multiple account profiles and prevent unauthorized path traversal.

---

### Task 1: Epic 3.1 - PII-Free Diagnostic Support Exporter

**Files:**
- Create: [src/notebooklm/utils/__init__.py](../../../src/notebookbridge/utils/__init__.py)
- Create: [src/notebooklm/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py)
- Create: [src/notebooklm/gui/diagnostics.py](../../../src/notebookbridge/gui/diagnostics.py)
- Test Feature: [tests/features/23_diagnostics.feature](../../../tests/features/23_diagnostics.feature)
- Test Step Defs: [tests/step_defs/test_23_diagnostics.py](../../../tests/step_defs/test_23_diagnostics.py)

**Interfaces:**
- `sanitize_pii(text: str) -> str`: Scrubs emails (`[\w\.-]+@[\w\.-]+`), auth tokens (`Bearer [A-Za-z0-9_-]+`), secret keys (`key-[A-Za-z0-9]+`), and home path prefixes (`/home/...` or `C:\Users\...`).
- `DiagnosticExporter`:
  - `collect_system_info() -> dict[str, Any]`: Returns Python version, OS platform, package name/version, scrubbed configuration settings.
  - `export_bundle(output_zip_path: pathlib.Path, log_file_path: pathlib.Path | None = None) -> pathlib.Path`: Generates a zip archive containing `system_info.json` and sanitized `errors.log`.
- `export_diagnostics_gui_action(destination_dir: pathlib.Path) -> pathlib.Path`: GUI helper that executes export and returns output file path.

- [ ] **Step 1: Write the failing Gherkin feature and step definitions**

Create [tests/features/23_diagnostics.feature](../../../tests/features/23_diagnostics.feature):
```gherkin
Feature: PII-Free Diagnostic Support Exporter
  Scenario: Exporting diagnostic bundle scrubs sensitive PII and creates zip archive
    Given a log file containing sensitive emails "user@example.com" and token "Bearer secret123"
    When I export a diagnostic support bundle
    Then the output zip archive should exist
    And system_info.json inside the archive should contain valid system metadata
    And errors.log inside the archive should have "user@example.com" replaced with "[REDACTED_EMAIL]"
    And errors.log inside the archive should have "Bearer secret123" replaced with "[REDACTED_TOKEN]"
```

Create [tests/step_defs/test_23_diagnostics.py](../../../tests/step_defs/test_23_diagnostics.py) mapping Gherkin steps to `notebooklm.utils.diagnostics`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_23_diagnostics.py`
Expected: FAIL (Module `notebooklm.utils.diagnostics` not found)

- [ ] **Step 3: Implement [src/notebooklm/utils/diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) and [src/notebooklm/gui/diagnostics.py](../../../src/notebookbridge/gui/diagnostics.py)**

Implement PII sanitization regexes, system metadata collector, zip builder, and GUI helper function.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_23_diagnostics.py`
Expected: PASS

- [ ] **Step 5: Run quality gate checks**

Run: `uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/utils/ tests/features/23_diagnostics.feature tests/step_defs/test_23_diagnostics.py src/notebooklm/gui/diagnostics.py
git commit -m "feat(diagnostics): add PII-free diagnostic support bundle exporter (Epic 3.1)"
```

---

### Task 2: Epic 3.2 - System Tray Adapter & Background Scheduler

**Files:**
- Create: [src/notebooklm/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)
- Test Feature: [tests/features/24_tray_scheduler.feature](../../../tests/features/24_tray_scheduler.feature)
- Test Step Defs: [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py)

**Interfaces:**
- `TraySchedulerStatus` (Enum: `STOPPED`, `RUNNING`, `PAUSED`)
- `TrayScheduler`:
  - `__init__(interval_seconds: float, sync_callback: Callable[[], None] | None = None)`
  - `start() -> None`
  - `pause() -> None`
  - `resume() -> None`
  - `stop() -> None`
  - `trigger_now() -> bool`
  - `status: TraySchedulerStatus`
  - `sync_count: int`
- `SystemTrayAdapter`:
  - `__init__(scheduler: TrayScheduler, notification_handler: Callable[[str, str], None] | None = None)`
  - `notify(title: str, message: str) -> None`
  - `get_menu_actions() -> list[str]`

- [ ] **Step 1: Write the failing Gherkin feature and step definitions**

Create [tests/features/24_tray_scheduler.feature](../../../tests/features/24_tray_scheduler.feature):
```gherkin
Feature: System Tray Adapter and Background Scheduler
  Scenario: Scheduler executes background sync callback periodically
    Given a background tray scheduler configured with an interval of 0.1 seconds
    When I start the scheduler
    And I wait for background execution
    Then the sync callback count should be at least 1
    When I pause the scheduler
    Then the scheduler status should be "PAUSED"
    When I stop the scheduler
    Then the scheduler status should be "STOPPED"

  Scenario: System tray notification dispatching with headless fallback
    Given a system tray adapter with a notification handler
    When a notification is dispatched with title "Sync Complete" and message "Synced 5 files"
    Then the notification handler should receive title "Sync Complete" and message "Synced 5 files"
```

Create [tests/step_defs/test_24_tray_scheduler.py](../../../tests/step_defs/test_24_tray_scheduler.py) mapping Gherkin steps to `notebooklm.adapters.tray_scheduler`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_24_tray_scheduler.py`
Expected: FAIL (Module `notebooklm.adapters.tray_scheduler` not found)

- [ ] **Step 3: Implement [src/notebooklm/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)**

Implement thread-safe background scheduler with status lifecycle management, mutex locks, and system tray wrapper adapter.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_24_tray_scheduler.py`
Expected: PASS

- [ ] **Step 5: Run quality gate checks**

Run: `uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/tray_scheduler.py tests/features/24_tray_scheduler.feature tests/step_defs/test_24_tray_scheduler.py
git commit -m "feat(scheduler): add system tray adapter and background scheduler (Epic 3.2)"
```

---

### Task 3: Epic 3.5 - Optional Cloud Sync & Multi-Account Profile Gateway

**Files:**
- Create: [src/notebooklm/adapters/cloud_sync.py](../../../src/notebookbridge/adapters/cloud_sync.py)
- Test Feature: [tests/features/25_cloud_sync.feature](../../../tests/features/25_cloud_sync.feature)
- Test Step Defs: [tests/step_defs/test_25_cloud_sync.py](../../../tests/step_defs/test_25_cloud_sync.py)

**Interfaces:**
- `AccountProfile` (dataclass):
  - `account_id: str`
  - `display_name: str`
  - `archive_dir: pathlib.Path`
  - `cloud_target_dir: pathlib.Path | None`
  - `sync_enabled: bool`
- `CloudSyncResult` (dataclass):
  - `synced_files: list[str]`
  - `total_bytes: int`
  - `status: str`
  - `timestamp: str`
- `CloudSyncGateway`:
  - `register_profile(profile: AccountProfile) -> None`
  - `get_profile(account_id: str) -> AccountProfile`
  - `list_profiles() -> list[AccountProfile]`
  - `switch_active_profile(account_id: str) -> AccountProfile`
  - `active_profile: AccountProfile | None`
  - `sync_archive_to_cloud(account_id: str) -> CloudSyncResult`

- [ ] **Step 1: Write the failing Gherkin feature and step definitions**

Create [tests/features/25_cloud_sync.feature](../../../tests/features/25_cloud_sync.feature):
```gherkin
Feature: Optional Cloud Sync and Multi-Account Profile Gateway
  Scenario: Cloud sync is disabled by default
    Given an account profile "work_acc" with cloud sync disabled
    When I attempt to trigger cloud sync for "work_acc"
    Then the sync result status should be "DISABLED"
    And zero files should be copied

  Scenario: Enabling cloud sync copies local archive files to target directory
    Given an account profile "personal_acc" with cloud sync enabled and target folder set
    And local archive files exist for "personal_acc"
    When I trigger cloud sync for "personal_acc"
    Then the sync result status should be "SUCCESS"
    And the files should exist in the cloud target directory
```

Create [tests/step_defs/test_25_cloud_sync.py](../../../tests/step_defs/test_25_cloud_sync.py) mapping Gherkin steps to `notebooklm.adapters.cloud_sync`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_25_cloud_sync.py`
Expected: FAIL (Module `notebooklm.adapters.cloud_sync` not found)

- [ ] **Step 3: Implement [src/notebooklm/adapters/cloud_sync.py](../../../src/notebookbridge/adapters/cloud_sync.py)**

Implement multi-account profile registry, state isolation, and optional archive cloud sync copying gateway.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_25_cloud_sync.py`
Expected: PASS

- [ ] **Step 5: Run quality gate checks**

Run: `uv run pytest && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS (All pytest tests pass)

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/cloud_sync.py tests/features/25_cloud_sync.feature tests/step_defs/test_25_cloud_sync.py
git commit -m "feat(cloud): add optional cloud sync gateway and multi-account profile gateway (Epic 3.5)"
```
