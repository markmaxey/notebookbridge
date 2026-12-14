# Capability 23: Full Cross-Platform Non-Technical Desktop GUI Application Matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a full cross-platform Desktop GUI application ([src/notebookbridge/gui/desktop_app.py](../../src/notebookbridge/gui/desktop_app.py)) for Windows and macOS covering all CLI features with progress bars, native file pickers, and auto-launch execution.

**Architecture:** CustomTkinter/Tkinter window wrapper (`DesktopAppController` / `NotebookBridgeApp`) dispatching CLI commands (`test-health`, `consolidate`, `sync-state`, `extract-notebook`, `bug-report`) in background worker threads while updating real-time 0–100% progress bars and status labels. The CLI main dispatcher ([src/notebookbridge/cli/__init__.py](../../src/notebookbridge/cli/__init__.py)) auto-launches the Desktop GUI when invoked without arguments.

**Tech Stack:** Python 3.11+, CustomTkinter / Tkinter, PyInstaller, `pytest-bdd`, `uv`.

**Spec:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../adr/0009-wsjf-feature-prioritization-matrix.md) (Capability 23)

## Global Constraints

- Must maintain Python 3.11+ type hints compatible with strict `ty check` and `ruff`.
- Must execute long-running CLI operations asynchronously in background threads without blocking the GUI main loop.
- Must provide native OS file and folder selection dialogs (`filedialog.askopenfilename`, `filedialog.askdirectory`) for all path inputs.
- Must translate technical exception stack traces into user-friendly non-technical guidance while keeping raw logs accessible in a collapsible panel.
- All tests must be authored using executable BDD Gherkin `.feature` files and `pytest-bdd` step definitions.
- All code changes must pass `./scripts/validate_all.sh` (`pytest`, `ty check`, `ruff check . && ruff format --check .`).

## Review Focus

1. **Non-blocking GUI Main Loop**: Verify that running long-running consolidation or extraction operations does not freeze or un-respond the Tkinter window.
2. **Double-Click Auto-Launch Behavior**: Verify that invoking `notebookbridge` or `notebooklm` with empty `sys.argv[1:]` opens the windowed GUI instead of closing the command prompt.
3. **OS File Path Handling**: Verify that file dialog selection handles Windows backslashes and POSIX slashes cleanly without path truncation.
4. **Friendly Error Translation**: Verify that network or validation errors display clear human-readable advice rather than raw Python stack traces.
5. **Headless & Virtual Frame Safety**: Verify that GUI unit/step tests run headlessly (or mock Tk root instantiation) in CI environments without failing on missing `DISPLAY` or X11 servers.

---

### Task 1: Native Desktop GUI Window, Auto-Launch Dispatcher & Multi-Tab Navigation (Feature 23.1)

**Files:**
- Create: `src/notebookbridge/gui/desktop_app.py`
- Modify: `src/notebookbridge/cli/__init__.py`
- Test: `tests/features/67_desktop_gui_window.feature`
- Test: `tests/step_defs/test_67_desktop_gui_window.py`

**Interfaces:**
- Consumes: Existing GUI view models (`SourceInspectorDashboard`, `SetupWizardController`, `HelpLinker`) and CLI command handlers.
- Produces: `NotebookBridgeApp` and `launch_desktop_gui(args: list[str] | None = None) -> int` mainloop dispatcher.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/67_desktop_gui_window.feature`:
```gherkin
Feature: 23.1 Native Desktop GUI Window, Auto-Launch Dispatcher & Multi-Tab Navigation

  Scenario: Launching desktop app with no CLI args opens native window with all navigation tabs
    Given the CLI dispatcher is invoked with no arguments
    Then it should launch the NotebookBridgeApp Desktop GUI
    And the GUI window should contain navigation tabs for "Setup Wizard", "Consolidate", "Extract Notebook", "Source Inspector", "Health & Diagnostics", and "Web Dashboard"

  Scenario: Navigating between Setup Wizard, Consolidator, Extractor, State Inspector, and Health tabs
    Given a NotebookBridgeApp GUI instance
    When the user selects the "Consolidate" navigation tab
    Then the active tab view should display the Document Consolidator controls
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_67_desktop_gui_window.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.desktop_app import NotebookBridgeApp, launch_desktop_gui

scenarios("../features/67_desktop_gui_window.feature")


@given("the CLI dispatcher is invoked with no arguments")
def given_cli_no_args(context: dict[str, Any]) -> None:
    context["args"] = []


@then("it should launch the NotebookBridgeApp Desktop GUI")
def then_launch_app(context: dict[str, Any]) -> None:
    app = NotebookBridgeApp(headless=True)
    assert app is not None
    context["app"] = app


@then(
    parsers.parse(
        'the GUI window should contain navigation tabs for "{t1}", "{t2}", "{t3}", "{t4}", "{t5}", and "{t6}"'
    )
)
def then_check_tabs(
    context: dict[str, Any], t1: str, t2: str, t3: str, t4: str, t5: str, t6: str
) -> None:
    app: NotebookBridgeApp = context["app"]
    tab_names = app.get_tab_names()
    for expected in [t1, t2, t3, t4, t5, t6]:
        assert expected in tab_names


@given("a NotebookBridgeApp GUI instance")
def given_gui_instance(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeApp(headless=True)


@when(parsers.parse('the user selects the "{tab_name}" navigation tab'))
def when_select_tab(context: dict[str, Any], tab_name: str) -> None:
    app: NotebookBridgeApp = context["app"]
    app.select_tab(tab_name)


@then("the active tab view should display the Document Consolidator controls")
def then_check_consolidator_controls(context: dict[str, Any]) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_active_tab_name() == "Consolidate"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_67_desktop_gui_window.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'notebookbridge.gui.desktop_app'"

- [ ] **Step 4: Implement `NotebookBridgeApp` and `launch_desktop_gui` in `src/notebookbridge/gui/desktop_app.py`**

Implement `NotebookBridgeApp` with tab creation (`Setup Wizard`, `Consolidate`, `Extract Notebook`, `Source Inspector`, `Health & Diagnostics`, `Web Dashboard`) and headless testing support.

- [ ] **Step 5: Update CLI dispatcher in `src/notebookbridge/cli/__init__.py` to launch GUI on empty args**

Update `main()` in `src/notebookbridge/cli/__init__.py`:
```python
    if parsed.command is None:
        return launch_desktop_gui()
```

- [ ] **Step 6: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_67_desktop_gui_window.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add src/notebookbridge/gui/desktop_app.py src/notebookbridge/cli/__init__.py tests/features/67_desktop_gui_window.feature tests/step_defs/test_67_desktop_gui_window.py
git commit -m "feat(gui): implement desktop app controller, tab navigation, and CLI auto-launcher"
```

---

### Task 2: Non-Technical Asynchronous Progress Bar & Worker Engine (Feature 23.2)

**Files:**
- Modify: `src/notebookbridge/gui/desktop_app.py`
- Test: `tests/features/68_desktop_gui_progress.feature`
- Test: `tests/step_defs/test_68_desktop_gui_progress.py`

**Interfaces:**
- Consumes: Background `threading.Thread` worker engine and `PreflightValidator`, `ConsolidationService`, `LocalNotebookExporter`.
- Produces: Asynchronous task execution with real-time progress callbacks, native file dialog triggers, and friendly error translator.

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/68_desktop_gui_progress.feature`:
```gherkin
Feature: 23.2 Non-Technical Asynchronous Progress Bar & Worker Engine

  Scenario: Executing consolidation task asynchronously updates 0-100% progress bar and status labels
    Given a NotebookBridgeApp GUI instance
    When a background consolidation task is triggered with 10 source documents
    Then the progress bar value should advance from 0 to 100
    And the status label should display "Consolidation complete"

  Scenario: Picking source files and export directories via native OS file dialogs
    Given a NotebookBridgeApp GUI instance
    When the user triggers the source file picker with selected path "C:/docs/sources.json"
    Then the source file entry field should contain "C:/docs/sources.json"

  Scenario: Translating technical exception into friendly non-technical error guidance
    Given a NotebookBridgeApp GUI instance
    When a background operation raises a ValidationError "Invalid JSON format"
    Then the error panel should display friendly advice "Please verify your input file contains valid JSON formatted documents."
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_68_desktop_gui_progress.py`:
```python
from __future__ import annotations

from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.desktop_app import NotebookBridgeApp, FriendlyErrorTranslator

scenarios("../features/68_desktop_gui_progress.feature")


@given("a NotebookBridgeApp GUI instance")
def given_gui_instance(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeApp(headless=True)


@when(parsers.parse("a background consolidation task is triggered with {count:d} source documents"))
def when_trigger_consolidation(context: dict[str, Any], count: int) -> None:
    app: NotebookBridgeApp = context["app"]
    app.run_consolidation_async(num_docs=count)


@then("the progress bar value should advance from 0 to 100")
def then_check_progress(context: dict[str, Any]) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_progress_value() == 100


@then(parsers.parse('the status label should display "{expected_status}"'))
def then_check_status(context: dict[str, Any], expected_status: str) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_status_label() == expected_status


@when(parsers.parse('the user triggers the source file picker with selected path "{file_path}"'))
def when_file_picker(context: dict[str, Any], file_path: str) -> None:
    app: NotebookBridgeApp = context["app"]
    app.set_source_file_path(file_path)


@then(parsers.parse('the source file entry field should contain "{expected_path}"'))
def then_check_file_entry(context: dict[str, Any], expected_path: str) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_source_file_path() == expected_path


@when(parsers.parse('a background operation raises a ValidationError "{msg}"'))
def when_raise_error(context: dict[str, Any], msg: str) -> None:
    app: NotebookBridgeApp = context["app"]
    friendly = FriendlyErrorTranslator.translate_error(msg)
    app.set_error_display(friendly)


@then(parsers.parse('the error panel should display friendly advice "{expected_advice}"'))
def then_check_error_advice(context: dict[str, Any], expected_advice: str) -> None:
    app: NotebookBridgeApp = context["app"]
    assert expected_advice in app.get_error_display()
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_68_desktop_gui_progress.py -v`
Expected: FAIL with "AttributeError: 'NotebookBridgeApp' object has no attribute 'run_consolidation_async'"

- [ ] **Step 4: Implement background worker thread logic and `FriendlyErrorTranslator` in `src/notebookbridge/gui/desktop_app.py`**

Add thread worker dispatch (`run_consolidation_async`, `run_extraction_async`), progress bar management (0-100%), and friendly error translator mapping exceptions to non-technical guidance.

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_68_desktop_gui_progress.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebookbridge/gui/desktop_app.py tests/features/68_desktop_gui_progress.feature tests/step_defs/test_68_desktop_gui_progress.py
git commit -m "feat(gui): add non-technical progress bar updates, background threads, and friendly error translator"
```

---

### Task 3: PyInstaller Windowed Binary Distribution & Web Dashboard Launcher (Feature 23.3)

**Files:**
- Modify: `src/notebookbridge/gui/desktop_app.py`
- Modify: `packaging/notebooklm.spec`
- Test: `tests/features/69_desktop_gui_packaging.feature`
- Test: `tests/step_defs/test_69_desktop_gui_packaging.py`

**Interfaces:**
- Consumes: `WebDashboard` FastAPI application and PyInstaller build configuration.
- Produces: 1-click Web Dashboard launcher and windowed PyInstaller spec (`noconsole=True` for GUI executable).

- [ ] **Step 1: Write the failing Gherkin feature specification**

Create `tests/features/69_desktop_gui_packaging.feature`:
```gherkin
Feature: 23.3 Cross-Platform PyInstaller Windowed Binary Distribution & Web Dashboard Launcher

  Scenario: Launching Web Dashboard from GUI starts embedded server and opens browser
    Given a NotebookBridgeApp GUI instance
    When the user clicks the "Launch Web Dashboard" button
    Then the embedded WebDashboard server status should be "RUNNING"
    And the dashboard URL should be "http://127.0.0.1:8000"

  Scenario: PyInstaller spec configuration includes desktop_app module and windowed mode hooks
    Given the PyInstaller specification file "packaging/notebooklm.spec"
    Then it should specify hidden imports for "notebookbridge.gui.desktop_app"
```

- [ ] **Step 2: Write failing pytest-bdd step definitions**

Create `tests/step_defs/test_69_desktop_gui_packaging.py`:
```python
from __future__ import annotations

from pathlib import Path
from typing import Any
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.desktop_app import NotebookBridgeApp

scenarios("../features/69_desktop_gui_packaging.feature")


@given("a NotebookBridgeApp GUI instance")
def given_gui_instance(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeApp(headless=True)


@when('the user clicks the "Launch Web Dashboard" button')
def when_launch_web_dashboard(context: dict[str, Any]) -> None:
    app: NotebookBridgeApp = context["app"]
    app.start_web_dashboard(port=8000, auto_open=False)


@then(parsers.parse('the embedded WebDashboard server status should be "{expected_status}"'))
def then_check_server_status(context: dict[str, Any], expected_status: str) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_web_dashboard_status() == expected_status


@then(parsers.parse('the dashboard URL should be "{expected_url}"'))
def then_check_dashboard_url(context: dict[str, Any], expected_url: str) -> None:
    app: NotebookBridgeApp = context["app"]
    assert app.get_web_dashboard_url() == expected_url


@given(parsers.parse('the PyInstaller specification file "{spec_path}"'))
def given_spec_file(context: dict[str, Any], spec_path: str) -> None:
    context["spec_content"] = Path(spec_path).read_text(encoding="utf-8")


@then(parsers.parse('it should specify hidden imports for "{module_name}"'))
def then_check_hidden_import(context: dict[str, Any], module_name: str) -> None:
    spec_content: str = context["spec_content"]
    assert module_name in spec_content
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_69_desktop_gui_packaging.py -v`
Expected: FAIL with "AttributeError: 'NotebookBridgeApp' object has no attribute 'start_web_dashboard'"

- [ ] **Step 4: Implement Web Dashboard launcher in `src/notebookbridge/gui/desktop_app.py` and update `packaging/notebooklm.spec`**

Add `start_web_dashboard(port: int = 8000, auto_open: bool = True)` to `NotebookBridgeApp` and add `"notebookbridge.gui.desktop_app"` to `hiddenimports` in `packaging/notebooklm.spec`.

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/step_defs/test_69_desktop_gui_packaging.py -v`
Expected: PASS

- [ ] **Step 6: Run full verification suite**

Run: `./scripts/validate_all.sh`
Expected: PASS (All tests, linter, type checks, and pre-commit security gates green).

- [ ] **Step 7: Commit**

```bash
git add src/notebookbridge/gui/desktop_app.py packaging/notebooklm.spec tests/features/69_desktop_gui_packaging.feature tests/step_defs/test_69_desktop_gui_packaging.py
git commit -m "feat(gui): add web dashboard launcher and PyInstaller desktop app packaging hooks"
```
