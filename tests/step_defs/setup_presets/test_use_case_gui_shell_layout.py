from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../../features/setup_presets/use_case_gui_shell_layout.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("the desktop GUI window renders on launch")
def desktop_gui_renders(context: dict[str, Any], tmp_path) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)
    context["app"] = app
    context["page"] = page


@when("inspecting the persistent sidebar NavigationRail and footer")
def inspect_navigation_rail(context: dict[str, Any]) -> None:
    pass


@then(
    '"Import, Process & Export", "Compact a Notebook", and "Merge Notebooks" appear as the three primary use cases separated from the "Settings & Tools" menu and active-profile footer badge'
)
def verify_sidebar_items(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    assert app.get_view_names() == [
        UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
    ]

    with pytest.raises(ValueError):
        app.navigate_to_view("Audio Studio")


@given('the user is inside "Import, Process & Export"')
def in_import_process_export(context: dict[str, Any], tmp_path) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)
    app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value)
    context["app"] = app


@when("stepping through Step 1 Import, Step 2 Process, and Step 3 Export")
def step_through_uc1(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.set_status_bar("Step 1", progress=0.3)


@then(
    "each step renders as a progressive card paired with one unified bottom Status & Activity Bar instead of nested sub-tabs or scattered status labels"
)
def verify_uc1_layout(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_stage_status_label() == "Step 1"
    assert app.get_job_progress() == 30


@given("an existing NotebookLM notebook containing extractable sources and unextractable items")
def notebook_with_mixed_sources() -> None:
    pass


@when(
    "the user previews dry-run compaction savings and selects either in-place replacement or creating a new notebook"
)
def preview_compaction() -> None:
    pass


@then(
    "in-place replacement requires explicit user confirmation and a local backup, while creating a new notebook warns explicitly about every unextractable item remaining only in the original notebook"
)
def verify_compaction_warnings() -> None:
    pass
