# Layer 2.3 & 2.4: Desktop GUI Setup Wizard, Source Inspector & Help Linker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the desktop GUI layer under `src/notebooklm/gui/` including the First-Run Setup Wizard ([wizard.py](../../../src/notebookbridge/gui/wizard.py)), Source Inspector & Sync History Dashboard view models ([dashboard.py](../../../src/notebookbridge/gui/dashboard.py)), and Documentation Help Linker ([help_linker.py](../../../src/notebookbridge/gui/help_linker.py)).

**Architecture:** The `gui` package provides headless-capable GUI controllers and view models decoupled from specific UI toolkits (allowing CustomTkinter / Tkinter instantiation or CLI/headless simulation). `SetupWizardController` validates user configuration (registration emails, state paths, browser flags) using `PreflightValidator`. `SourceInspectorDashboard` loads `IngestionState` to render sync statistics, filter source entries, and inspect metadata. `HelpLinker` maps UI topic codes to sections in [docs/USER_GUIDE.md](../../USER_GUIDE.md) or external documentation URLs.

**Tech Stack:** Python 3.11+, `PreflightValidator`, `IngestionState`, `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md) (Layer 2.3 & Layer 2.4)

## Global Constraints

- Manage dependencies strictly via `uv`.
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. GUI components in `src/notebooklm/gui/` interface with domain models and services.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Wizard Configuration Validation (Pre-Mortem 5):** Wizard setup must validate disk space (>1GB), email syntax, and state file directory permissions before accepting setup.
- **Dashboard State Inspection:** Source inspector must parse `IngestionState` without mutating state, calculate synced vs pending counts, and filter sources by keyword or state status.
- **Help Topic Resolution:** Help Linker must resolve valid help IDs (`"setup_gated_auth"`, `"sync_errors"`, `"obsidian_export"`) to markdown anchors in [docs/USER_GUIDE.md](../../USER_GUIDE.md) and provide fallback URLs.
- **Headless / Zero-Display Compatibility:** All controllers and view models must run and pass tests in headless CI environments without requiring a physical X11 display.

---

### Task 1: Implement First-Run Setup Wizard Controller ([src/notebooklm/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py))

**Files:**
- Create: [src/notebooklm/gui/__init__.py](../../../src/notebookbridge/gui/__init__.py)
- Create: [src/notebooklm/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py)
- Create: [tests/features/18_gui_wizard.feature](../../../tests/features/18_gui_wizard.feature)
- Create: [tests/step_defs/test_18_gui_wizard.py](../../../tests/step_defs/test_18_gui_wizard.py)

**Interfaces:**
- Produces: `WizardStep(Enum)`, `WizardConfiguration(dataclass)`, `SetupWizardController` with `next_step()`, `previous_step()`, `update_config(...)`, `validate_current_step() -> tuple[bool, str]`, `complete_setup() -> WizardConfiguration`

- [ ] **Step 1: Write failing BDD test feature for First-Run Setup Wizard**

Create [tests/features/18_gui_wizard.feature](../../../tests/features/18_gui_wizard.feature):
```gherkin
Feature: Desktop GUI First-Run Setup Wizard
  Scenario: Step-by-step wizard navigation and email configuration validation
    Given a new SetupWizardController instance
    When setting primary account "user@example.com" and secondary account "user2@example.com"
    Then the current step validation should succeed and allow advancing to state directory setup

  Scenario: Wizard rejects invalid email address in configuration
    Given a SetupWizardController instance at user registration step
    When setting primary account "invalid_email_format"
    Then validating current step should fail with an invalid email error message

  Scenario: Finalizing setup runs environment preflight checks and outputs WizardConfiguration
    Given a fully configured SetupWizardController with valid state path and credentials
    When setup is completed
    Then it should return a valid WizardConfiguration object and report setup finished
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_18_gui_wizard.py](../../../tests/step_defs/test_18_gui_wizard.py)**

Create [tests/step_defs/test_18_gui_wizard.py](../../../tests/step_defs/test_18_gui_wizard.py) testing step transitions, input validation, email syntax checking, and final configuration generation.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_18_gui_wizard.py`
Expected: FAIL (module `notebooklm.gui.wizard` missing)

- [ ] **Step 4: Implement `SetupWizardController` in [src/notebooklm/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py)**

```python
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Any

from notebooklm.domain.models import GatedRegistrationProfile
from notebooklm.services.validation import PreflightValidator


class WizardStep(Enum):
    WELCOME = auto()
    ACCOUNT_CREDENTIALS = auto()
    STATE_STORAGE = auto()
    HEALTH_PREFLIGHT = auto()
    COMPLETE = auto()


@dataclass
class WizardConfiguration:
    profile: GatedRegistrationProfile
    state_file_path: Path
    headless_browser: bool = True
    workspace_dir: Path = field(default_factory=Path.cwd)


class SetupWizardController:
    """Controller managing the first-run desktop setup wizard workflow."""

    def __init__(self, validator: PreflightValidator | None = None) -> None:
        self.current_step = WizardStep.WELCOME
        self.validator = validator or PreflightValidator()
        self.primary_email: str = ""
        self.secondary_email: str = ""
        self.state_file_path: Path = Path("state.json")
        self.headless_browser: bool = True

    def validate_current_step(self) -> tuple[bool, str]:
        """Validate state of current step before advancing."""
        ...

    def next_step(self) -> bool:
        """Advance to next wizard step if current step is valid."""
        ...

    def previous_step(self) -> bool:
        """Move back to previous wizard step."""
        ...

    def complete_setup(self) -> WizardConfiguration:
        """Finalize setup wizard and return configuration."""
        ...
```

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/gui/__init__.py src/notebooklm/gui/wizard.py tests/features/18_gui_wizard.feature tests/step_defs/test_18_gui_wizard.py
git commit -m "feat(gui): implement SetupWizardController for first-run desktop configuration"
```

---

### Task 2: Implement Source Inspector & Sync History Dashboard View Model ([src/notebooklm/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py))

**Files:**
- Create: [src/notebooklm/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py)
- Create: [tests/features/19_gui_dashboard.feature](../../../tests/features/19_gui_dashboard.feature)
- Create: [tests/step_defs/test_19_gui_dashboard.py](../../../tests/step_defs/test_19_gui_dashboard.py)

**Interfaces:**
- Produces: `SourceItemViewModel(dataclass)`, `DashboardStats(dataclass)`, `SourceInspectorDashboard` with `load_state(state: IngestionState)`, `get_sources(filter_status: str = "ALL", search_query: str = "") -> list[SourceItemViewModel]`, `get_stats() -> DashboardStats`, `get_source_details(source_id: str) -> dict[str, Any]`

- [ ] **Step 1: Write failing BDD test feature for Source Inspector Dashboard**

Create [tests/features/19_gui_dashboard.feature](../../../tests/features/19_gui_dashboard.feature):
```gherkin
Feature: Source Inspector and Sync History Dashboard
  Scenario: Loading IngestionState into dashboard calculates total, synced, and pending source stats
    Given an IngestionState containing 2 synced sources and 1 unsynced source
    When loaded into SourceInspectorDashboard
    Then get_stats should return 3 total sources, 2 synced, and 1 pending

  Scenario: Filtering sources by sync status and search query
    Given a SourceInspectorDashboard loaded with sources titled "Research Report 2026", "Bible Notes", and "Kingdom Finance"
    When filtering sources with status "SYNCED" and search query "Research"
    Then it should return only the matching "Research Report 2026" SourceItemViewModel

  Scenario: Inspecting source metadata details returns formatted dictionary
    Given a dashboard loaded with a source having remote NotebookLM ID "remote_doc_99"
    When inspecting source details for that source ID
    Then the details dictionary should include remote ID, content hash, and timestamp
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_19_gui_dashboard.py](../../../tests/step_defs/test_19_gui_dashboard.py)**

Create [tests/step_defs/test_19_gui_dashboard.py](../../../tests/step_defs/test_19_gui_dashboard.py) setting up sample `IngestionState` data, testing stats calculation, filtering, and source item detail inspection.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_19_gui_dashboard.py`
Expected: FAIL (module `notebooklm.gui.dashboard` missing)

- [ ] **Step 4: Implement `SourceInspectorDashboard` in [src/notebooklm/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py)**

```python
from dataclasses import dataclass
from typing import Any

from notebooklm.domain.state import IngestionState, StateEntry


@dataclass
class SourceItemViewModel:
    source_id: str
    content_hash: str
    notebooklm_source_id: str | None
    is_synced: bool
    last_updated_at: str


@dataclass
class DashboardStats:
    total_sources: int
    synced_sources: int
    pending_sources: int


class SourceInspectorDashboard:
    """Dashboard view model managing source inspection and sync history view."""

    def __init__(self, state: IngestionState | None = None) -> None:
        self.state: IngestionState = state or IngestionState()

    def load_state(self, state: IngestionState) -> None:
        """Replace active ingestion state."""
        self.state = state

    def get_stats(self) -> DashboardStats:
        """Compute sync statistics."""
        ...

    def get_sources(
        self,
        filter_status: str = "ALL",
        search_query: str = "",
    ) -> list[SourceItemViewModel]:
        """Return filtered source view models."""
        ...

    def get_source_details(self, source_id: str) -> dict[str, Any]:
        """Return formatted detail dictionary for specified source."""
        ...
```

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/gui/dashboard.py tests/features/19_gui_dashboard.feature tests/step_defs/test_19_gui_dashboard.py
git commit -m "feat(gui): implement SourceInspectorDashboard view model and stats summary"
```

---

### Task 3: Implement Documentation & Help Linker ([src/notebooklm/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py))

**Files:**
- Create: [src/notebooklm/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)
- Create: [tests/features/20_gui_help_linker.feature](../../../tests/features/20_gui_help_linker.feature)
- Create: [tests/step_defs/test_20_gui_help_linker.py](../../../tests/step_defs/test_20_gui_help_linker.py)

**Interfaces:**
- Produces: `HelpTopic(Enum)`, `HelpLinker` with `get_documentation_url(topic: HelpTopic | str) -> str`, `get_help_markdown(topic: HelpTopic | str) -> str`, `open_help_in_browser(topic: HelpTopic | str) -> bool`

- [ ] **Step 1: Write failing BDD test feature for GUI Help Linker**

Create [tests/features/20_gui_help_linker.feature](../../../tests/features/20_gui_help_linker.feature):
```gherkin
Feature: GUI Documentation & Help Linker
  Scenario: Resolving help topic codes to documentation URLs and Markdown sections
    Given a HelpLinker configured with docs root directory
    When querying documentation URL for topic "SETUP_GATED_AUTH"
    Then it should return a valid file path URL pointing to "docs/USER_GUIDE.md#gated-auth"

  Scenario: Extracting help Markdown content for embedded modal dialogs
    Given a HelpLinker pointing to an existing documentation file
    When reading help Markdown for topic "SYNC_ERRORS"
    Then it should return the section text explaining sync error troubleshooting

  Scenario: Opening help topic triggers system browser launcher function
    Given a HelpLinker with a mock browser opener callback
    When open_help_in_browser is called for topic "OBSIDIAN_EXPORT"
    Then the browser opener callback should be called with the target documentation URL
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_20_gui_help_linker.py](../../../tests/step_defs/test_20_gui_help_linker.py)**

Create [tests/step_defs/test_20_gui_help_linker.py](../../../tests/step_defs/test_20_gui_help_linker.py) testing URL resolution, section extraction from markdown, and browser launcher integration.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_20_gui_help_linker.py`
Expected: FAIL (module `notebooklm.gui.help_linker` missing)

- [ ] **Step 4: Implement `HelpLinker` in [src/notebooklm/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)**

```python
import webbrowser
from enum import Enum, auto
from pathlib import Path
from typing import Callable


class HelpTopic(Enum):
    SETUP_GATED_AUTH = auto()
    STATE_STORAGE = auto()
    SYNC_ERRORS = auto()
    OBSIDIAN_EXPORT = auto()
    PREFLIGHT_HEALTH = auto()


class HelpLinker:
    """Linker mapping GUI interface elements and help codes to documentation."""

    TOPIC_ANCHORS: dict[HelpTopic | str, str] = {
        HelpTopic.SETUP_GATED_AUTH: "gated-auth",
        HelpTopic.STATE_STORAGE: "state-storage",
        HelpTopic.SYNC_ERRORS: "troubleshooting-sync",
        HelpTopic.OBSIDIAN_EXPORT: "obsidian-vault-export",
        HelpTopic.PREFLIGHT_HEALTH: "preflight-health-checks",
    }

    def __init__(
        self,
        docs_dir: Path | str | None = None,
        browser_opener: Callable[[str], bool] | None = None,
    ) -> None:
        self.docs_dir = Path(docs_dir) if docs_dir else Path("docs")
        self.user_guide_path = self.docs_dir / "USER_GUIDE.md"
        self._browser_opener = browser_opener or webbrowser.open

    def get_documentation_url(self, topic: HelpTopic | str) -> str:
        """Return file URL with anchor tag for specified topic."""
        ...

    def get_help_markdown(self, topic: HelpTopic | str) -> str:
        """Extract markdown section text for help modal display."""
        ...

    def open_help_in_browser(self, topic: HelpTopic | str) -> bool:
        """Launch web browser pointing to help topic anchor."""
        ...
```

- Update [src/notebooklm/gui/__init__.py](../../../src/notebookbridge/gui/__init__.py) to export `SetupWizardController`, `SourceInspectorDashboard`, and `HelpLinker`.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/gui/help_linker.py src/notebooklm/gui/__init__.py tests/features/20_gui_help_linker.feature tests/step_defs/test_20_gui_help_linker.py
git commit -m "feat(gui): implement HelpLinker documentation and browser launcher integration"
```
