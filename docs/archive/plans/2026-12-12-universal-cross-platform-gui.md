# Capability 24: Universal Cross-Device GUI Application Matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a universal multi-platform GUI application ([src/notebookbridge/gui/universal_app.py](../../src/notebookbridge/gui/universal_app.py)) powered by Flet/Flutter running across iOS (iPhone), Android, Windows, and macOS with adaptive navigation, source discovery checklist with filter chips and select-all controls, visual settings manager for default parameter overrides, and dual-mode local/remote execution.

**Architecture:** Flet view model (`UniversalAppController` / `NotebookBridgeUniversalApp`) rendering responsive adaptive navigation layouts (side drawer on desktop, bottom navigation bar on mobile). Binds directly to `notebookbridge` domain services, exposing interactive source discovery checklists, visual settings override forms, progress bars (0-100%), and remote FastAPI/WebSocket server connection modes without displaying CLI terminals or test suites.

**Tech Stack:** Python 3.11+, Flet, FastAPI, WebSockets, `pytest-bdd`, `uv`.

**Spec:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../adr/0009-wsjf-feature-prioritization-matrix.md) (Capability 24)

## Global Constraints

- Must maintain Python 3.11+ type hints compatible with strict `ty check` and `ruff`.
- Must adapt navigation shell dynamically between desktop side navigation drawer and mobile bottom navigation bar based on screen form factor.
- Must provide an interactive source checklist with search query filtering, category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), individual item checkboxes, and "Select All / Deselect All" controls.
- Must provide a visual configuration editor allowing users to view and override all system default parameters with 1-click reset to defaults.
- Must execute operations asynchronously, streaming 0–100% progress bar updates and stage notifications.
- Must support dual-mode execution: local embedded engine mode and remote FastAPI/WebSocket server connection mode.
- Must exclude terminal commands and test execution from the GUI interface.
- All code changes must pass `./scripts/validate_all.sh` (`pytest`, `ty check`, `ruff check . && ruff format --check .`).

## Review Focus

1. **Adaptive Navigation Shell**: Verify that layout dynamically shifts between desktop side drawer and mobile bottom navigation bar based on screen dimensions.
2. **Granular Source Checklist State**: Verify that selecting, deselecting, and filtering candidate sources updates the ingestion target list accurately without dropping metadata.
3. **Configuration Override Persistence**: Verify that user settings overrides persist to `config.json` and properly override system default parameters across pipeline runs.
4. **Dual-Mode Network Fallback**: Verify that switching between local engine mode and remote server connection mode switches event subscription sources seamlessly.
5. **Headless Testing Safety**: Verify that Flet view components instantiate and pass BDD test steps headlessly in CI environments without requiring physical mobile or desktop display servers.

---

### Task 1: Flet Universal Cross-Platform App & Adaptive Navigation Shell (Feature 24.1)

**Files:**
- Create: `src/notebookbridge/gui/universal_app.py`
- Modify: `pyproject.toml`
- Test: `tests/features/70_universal_cross_platform_gui.feature`
- Test: `tests/step_defs/test_70_universal_cross_platform_gui.py`

**Interfaces:**
- Consumes: Flet UI engine and `notebookbridge.gui` view models.
- Produces: `NotebookBridgeUniversalApp` and `run_universal_app(desktop: bool = True) -> None` dispatcher.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/70_universal_cross_platform_gui.feature`:
```gherkin
Feature: 24.1 Flet Universal Cross-Platform App & Adaptive Navigation Shell

  Scenario: Launching universal GUI renders adaptive navigation layout based on screen form factor
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    Then the navigation shell style should be "SIDE_DRAWER"
    And the available views should include "Source Checklist", "Progress Monitor", "Notebook Extractor", "State Inspector", "Settings & Overrides", and "Diagnostics"

  Scenario: Navigating between Source Checklist, Progress Monitor, Extractor, State Inspector, and Settings views
    Given a NotebookBridgeUniversalApp instance initialized for form factor "MOBILE"
    When the user navigates to "Settings & Overrides"
    Then the navigation shell style should be "BOTTOM_NAV_BAR"
    And the active view title should be "Settings & Overrides"
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_70_universal_cross_platform_gui.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../features/70_universal_cross_platform_gui.feature")


@given(
    parsers.parse(
        'a NotebookBridgeUniversalApp instance initialized for form factor "{form_factor}"'
    )
)
def given_universal_app(context: dict[str, Any], form_factor: str) -> None:
    app = NotebookBridgeUniversalApp(form_factor=form_factor, headless=True)
    context["app"] = app


@then(parsers.parse('the navigation shell style should be "{expected_style}"'))
def then_check_nav_style(context: dict[str, Any], expected_style: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_navigation_style() == expected_style


@then(
    parsers.parse(
        'the available views should include "{v1}", "{v2}", "{v3}", "{v4}", "{v5}", and "{v6}"'
    )
)
def then_check_views(
    context: dict[str, Any], v1: str, v2: str, v3: str, v4: str, v5: str, v6: str
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    view_names = app.get_view_names()
    for expected in [v1, v2, v3, v4, v5, v6]:
        assert expected in view_names


@when(parsers.parse('the user navigates to "{view_name}"'))
def when_navigate_to(context: dict[str, Any], view_name: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.navigate_to_view(view_name)


@then(parsers.parse('the active view title should be "{expected_title}"'))
def then_check_active_title(context: dict[str, Any], expected_title: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_active_view_title() == expected_title
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_70_universal_cross_platform_gui.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'notebookbridge.gui.universal_app'"

- [ ] **Step 4: Implement `NotebookBridgeUniversalApp` in `src/notebookbridge/gui/universal_app.py`**

Implement Flet/Flutter-compatible application controller supporting `DESKTOP` (side drawer) and `MOBILE` (bottom nav bar) responsive form factors and multi-view navigation shell.

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_70_universal_cross_platform_gui.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebookbridge/gui/universal_app.py tests/features/70_universal_cross_platform_gui.feature tests/step_defs/test_70_universal_cross_platform_gui.py
git commit -m "feat(gui): add universal cross-platform Flet application shell and adaptive navigation"
```

---

### Task 2: Interactive Source Discovery, Filter Chips & Checklist Selection Matrix (Feature 24.2)

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py`
- Test: `tests/features/71_source_discovery_checklist.feature`
- Test: `tests/step_defs/test_71_source_discovery_checklist.py`

**Interfaces:**
- Consumes: `SourceDocument` and candidate source discovery results.
- Produces: Interactive source checklist matrix with filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search query filter, select/deselect toggles, and source content preview modals.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/71_source_discovery_checklist.feature`:
```gherkin
Feature: 24.2 Interactive Source Discovery, Filter Chips & Checklist Selection Matrix

  Scenario: Scanning candidate sources displays item checklist with word estimates
    Given a NotebookBridgeUniversalApp instance
    When the user scans candidate sources from path "tests/fixtures/sample_sources"
    Then the candidate checklist should contain 3 items
    And all candidate items should be selected by default

  Scenario: Toggling individual source selections and Select All / Deselect All controls
    Given a NotebookBridgeUniversalApp instance with 3 loaded candidate sources
    When the user clicks "Deselect All"
    Then 0 candidate items should be selected
    When the user toggles selection for candidate "doc_1"
    Then 1 candidate item should be selected

  Scenario: Filtering candidate sources with search query and category filter chips
    Given a NotebookBridgeUniversalApp instance loaded with PDF, Web, and Email candidate sources
    When the user selects the category filter chip "PDF"
    Then only PDF candidate sources should be visible in the checklist view
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_71_source_discovery_checklist.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../features/71_source_discovery_checklist.feature")


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeUniversalApp(headless=True)


@when(parsers.parse('the user scans candidate sources from path "{source_path}"'))
def when_scan_sources(context: dict[str, Any], source_path: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.load_candidate_sources_from_path(source_path)


@then(parsers.parse("the candidate checklist should contain {count:d} items"))
def then_check_candidate_count(context: dict[str, Any], count: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert len(app.get_candidate_sources()) == count


@then("all candidate items should be selected by default")
def then_all_selected(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_selected_candidate_count() == len(app.get_candidate_sources())


@given(
    parsers.parse("a NotebookBridgeUniversalApp instance with {count:d} loaded candidate sources")
)
def given_app_with_sources(context: dict[str, Any], count: int) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.populate_mock_candidate_sources(count)
    context["app"] = app


@when('the user clicks "Deselect All"')
def when_deselect_all(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.deselect_all_candidates()


@then(parsers.parse("{count:d} candidate items should be selected"))
@then(parsers.parse("{count:d} candidate item should be selected"))
def then_check_selected_count(context: dict[str, Any], count: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_selected_candidate_count() == count


@when(parsers.parse('the user toggles selection for candidate "{candidate_id}"'))
def when_toggle_candidate(context: dict[str, Any], candidate_id: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.toggle_candidate_selection(candidate_id)


@given("a NotebookBridgeUniversalApp instance loaded with PDF, Web, and Email candidate sources")
def given_app_mixed_sources(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.populate_typed_candidate_sources()
    context["app"] = app


@when(parsers.parse('the user selects the category filter chip "{category}"'))
def when_select_filter_chip(context: dict[str, Any], category: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.apply_category_filter(category)


@then("only PDF candidate sources should be visible in the checklist view")
def then_check_pdf_visible(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    visible = app.get_visible_candidate_sources()
    assert len(visible) > 0
    for item in visible:
        assert item.get("file_type") == "pdf"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_71_source_discovery_checklist.py -v`
Expected: FAIL with "AttributeError: 'NotebookBridgeUniversalApp' object has no attribute 'load_candidate_sources_from_path'"

- [ ] **Step 4: Implement source discovery checklist and filter chip logic in `src/notebookbridge/gui/universal_app.py`**

Add candidate source loading, select/deselect all, individual toggles, search query filtering, and category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`).

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_71_source_discovery_checklist.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebookbridge/gui/universal_app.py tests/features/71_source_discovery_checklist.feature tests/step_defs/test_71_source_discovery_checklist.py
git commit -m "feat(gui): implement interactive source discovery checklist and category filter chips"
```

---

### Task 3: Universal Configuration Manager & Default Overrides Editor (Feature 24.3)

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py`
- Test: `tests/features/72_config_overrides_manager.feature`
- Test: `tests/step_defs/test_72_config_overrides_manager.py`

**Interfaces:**
- Consumes: Configuration models and settings persistence repository.
- Produces: Visual settings editor form with custom parameter overrides and 1-click reset to defaults.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/72_config_overrides_manager.feature`:
```gherkin
Feature: 24.3 Universal Configuration Manager & Default Overrides Editor

  Scenario: Updating user settings overrides pipeline default parameters
    Given a NotebookBridgeUniversalApp instance
    When the user overrides the "max_words" setting to 250000
    And the user overrides the "state_dir" setting to "/custom/state/path"
    Then the active configuration should return "max_words" as 250000
    And the active configuration should return "state_dir" as "/custom/state/path"

  Scenario: Resetting configuration settings restores default parameters
    Given a NotebookBridgeUniversalApp instance with custom settings overrides
    When the user clicks "Reset to Defaults"
    Then the active configuration should match system default parameters
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_72_config_overrides_manager.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../features/72_config_overrides_manager.feature")


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeUniversalApp(headless=True)


@when(parsers.parse('the user overrides the "{setting_key}" setting to {setting_value:d}'))
def when_override_int(context: dict[str, Any], setting_key: str, setting_value: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.update_config_override(setting_key, setting_value)


@when(parsers.parse('the user overrides the "{setting_key}" setting to "{setting_value}"'))
def when_override_str(context: dict[str, Any], setting_key: str, setting_value: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.update_config_override(setting_key, setting_value)


@then(parsers.parse('the active configuration should return "{setting_key}" as {expected_val:d}'))
def then_check_int_val(context: dict[str, Any], setting_key: str, expected_val: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value(setting_key) == expected_val


@then(parsers.parse('the active configuration should return "{setting_key}" as "{expected_val}"'))
def then_check_str_val(context: dict[str, Any], setting_key: str, expected_val: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value(setting_key) == expected_val


@given("a NotebookBridgeUniversalApp instance with custom settings overrides")
def given_app_custom_overrides(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.update_config_override("max_words", 100000)
    context["app"] = app


@when('the user clicks "Reset to Defaults"')
def when_reset_defaults(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.reset_config_to_defaults()


@then("the active configuration should match system default parameters")
def then_check_defaults_restored(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value("max_words") == 500000
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_72_config_overrides_manager.py -v`
Expected: FAIL with "AttributeError: 'NotebookBridgeUniversalApp' object has no attribute 'update_config_override'"

- [ ] **Step 4: Implement configuration overrides manager in `src/notebookbridge/gui/universal_app.py`**

Add `update_config_override`, `get_config_value`, and `reset_config_to_defaults` methods bound to settings form controls.

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_72_config_overrides_manager.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebookbridge/gui/universal_app.py tests/features/72_config_overrides_manager.feature tests/step_defs/test_72_config_overrides_manager.py
git commit -m "feat(gui): add visual configuration manager and default overrides editor"
```

---

### Task 4: Dual-Mode Local/Remote Runtime & Live Progress Notifications (Feature 24.4)

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py`
- Test: `tests/features/73_dual_mode_runtime_progress.feature`
- Test: `tests/step_defs/test_73_dual_mode_runtime_progress.py`

**Interfaces:**
- Consumes: Local background engine and remote FastAPI/WebSocket EventHub service.
- Produces: Dual-mode runtime switcher (local engine / remote server) with real-time 0–100% progress streaming and notifications.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/73_dual_mode_runtime_progress.feature`:
```gherkin
Feature: 24.4 Dual-Mode Local/Remote Runtime & Live Progress Notifications

  Scenario: Executing ingestion job streams real-time progress updates and completion notifications
    Given a NotebookBridgeUniversalApp instance
    When an ingestion task is executed with 3 selected candidate sources
    Then the job progress should reach 100 percent
    And the stage status label should display "Ingestion complete"

  Scenario: Switching runtime execution mode between local embedded engine and remote server
    Given a NotebookBridgeUniversalApp instance in "LOCAL_ENGINE" mode
    When the user switches runtime mode to "REMOTE_SERVER" with endpoint "http://192.168.1.50:8000"
    Then the active runtime mode should be "REMOTE_SERVER"
    And the active server endpoint should be "http://192.168.1.50:8000"
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_73_dual_mode_runtime_progress.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../features/73_dual_mode_runtime_progress.feature")


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.populate_mock_candidate_sources(3)
    context["app"] = app


@when(parsers.parse("an ingestion task is executed with {count:d} selected candidate sources"))
def when_execute_ingestion(context: dict[str, Any], count: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.execute_ingestion_job_async()


@then("the job progress should reach 100 percent")
def then_check_progress_100(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_job_progress() == 100


@then(parsers.parse('the stage status label should display "{expected_status}"'))
def then_check_stage_label(context: dict[str, Any], expected_status: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_stage_status_label() == expected_status


@given(parsers.parse('a NotebookBridgeUniversalApp instance in "{mode}" mode'))
def given_app_mode(context: dict[str, Any], mode: str) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.set_runtime_mode(mode)
    context["app"] = app


@when(parsers.parse('the user switches runtime mode to "{mode}" with endpoint "{endpoint}"'))
def when_switch_mode(context: dict[str, Any], mode: str, endpoint: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.set_runtime_mode(mode, endpoint=endpoint)


@then(parsers.parse('the active runtime mode should be "{expected_mode}"'))
def then_check_active_mode(context: dict[str, Any], expected_mode: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_runtime_mode() == expected_mode


@then(parsers.parse('the active server endpoint should be "{expected_endpoint}"'))
def then_check_active_endpoint(context: dict[str, Any], expected_endpoint: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_server_endpoint() == expected_endpoint
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_73_dual_mode_runtime_progress.py -v`
Expected: FAIL with "AttributeError: 'NotebookBridgeUniversalApp' object has no attribute 'execute_ingestion_job_async'"

- [ ] **Step 4: Implement dual-mode runtime and progress notification engine in `src/notebookbridge/gui/universal_app.py`**

Add `execute_ingestion_job_async`, `set_runtime_mode`, `get_runtime_mode`, `get_server_endpoint`, `get_job_progress`, and `get_stage_status_label`.

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_73_dual_mode_runtime_progress.py -v`
Expected: PASS

- [ ] **Step 6: Run full verification suite**

Run: `./scripts/validate_all.sh`
Expected: PASS (All tests, linter, type checks, and pre-commit security gates green).

- [ ] **Step 7: Commit**

```bash
git add src/notebookbridge/gui/universal_app.py tests/features/73_dual_mode_runtime_progress.feature tests/step_defs/test_73_dual_mode_runtime_progress.py
git commit -m "feat(gui): add dual-mode local/remote server runtime switcher and live progress notifications"
```
