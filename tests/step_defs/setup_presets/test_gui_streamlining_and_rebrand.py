"""BDD step definitions for GUI workflow rebrand and legacy surface removal."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

FEATURE_FILE = "../../features/setup_presets/gui_streamlining_and_rebrand.feature"


@scenario(
    FEATURE_FILE,
    "Rebrand Update Notebook to Add & Sync Sources and purge UC labels from GUI",
)
def test_rebrand_import_process_and_export() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI",
)
def test_remove_legacy_controls() -> None:
    pass


@pytest.fixture
def scenario_context() -> dict[str, Any]:
    return {}


@given("the NotebookBridge universal application shell is launched")
def launch_universal_app_shell(scenario_context: dict[str, Any], tmp_path: Any) -> None:
    cfg_path = tmp_path / "config.json"
    store = AppConfigStore(cfg_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)

    scenario_context["app"] = app
    scenario_context["page"] = page


@when("inspecting navigation items, view headers, and button labels")
def inspect_navigation_and_headers(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]
    rail = app._desktop_rail  # noqa: SLF001
    assert rail is not None

    labels = [d.label for d in rail.destinations]
    scenario_context["labels"] = labels


@then("the primary ingestion workflow is titled Add & Sync Sources")
def primary_workflow_titled_add_sync_sources(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]
    labels: list[str] = scenario_context["labels"]
    assert "Add & Sync Sources" in labels
    assert "Update Notebook" not in labels
    assert "Import, Process & Export" not in labels
    assert hasattr(UseCaseDestination, "ADD_SYNC_SOURCES")
    assert UseCaseDestination.ADD_SYNC_SOURCES.value == "Add & Sync Sources"
    # Legacy UPDATE_NOTEBOOK alias remains preserved and mapped to ADD_SYNC_SOURCES
    assert hasattr(UseCaseDestination, "UPDATE_NOTEBOOK")
    assert UseCaseDestination.UPDATE_NOTEBOOK.value == "Update Notebook"
    app.navigate_to_view(UseCaseDestination.UPDATE_NOTEBOOK.value)
    assert app.active_view == UseCaseDestination.ADD_SYNC_SOURCES.value


@then("all UC and ST identifier labels and jargon prefixes are purged from the user interface")
def purge_uc_and_st_identifiers(scenario_context: dict[str, Any]) -> None:
    labels: list[str] = scenario_context["labels"]
    for label in labels:
        assert not label.startswith("UC-")
        assert not label.startswith("ST-")

    app: NotebookBridgeUniversalApp = scenario_context["app"]
    assert not hasattr(app, "pending_leave_warning")
    assert not hasattr(app, "_show_leave_setup_warning")


@given("the desktop and web user interface renders")
def desktop_and_web_ui_renders(scenario_context: dict[str, Any], tmp_path: Any) -> None:
    cfg_path = tmp_path / "config.json"
    store = AppConfigStore(cfg_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)

    scenario_context["app"] = app
    scenario_context["page"] = page


@when("browsing the navigation destinations, sidebar controls, and Preferences forms")
def browse_navigation_destinations(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]
    scenario_context["views"] = app._views  # noqa: SLF001


@then(
    "Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target "
    "controls are completely absent"
)
def verify_legacy_surfaces_absent(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]

    # Quick Ingest drawer and toggle must be removed
    assert not hasattr(app, "_quick_ingest_container")
    assert not hasattr(app, "_build_quick_ingest_drawer")
    assert not hasattr(app, "_toggle_quick_ingest")

    # Settings menu (popup menu) must be removed in favor of 5th destination
    assert not hasattr(app, "_build_settings_menu")


@then("only the five primary destinations and simplified preferences are accessible")
def verify_only_five_destinations_accessible(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]
    rail = app._desktop_rail  # noqa: SLF001
    assert rail is not None

    expected = [
        "Add & Sync Sources",
        "Source Library",
        "Compact a Notebook",
        "Merge Notebooks",
        "Settings & Tools",
    ]
    actual = [d.label for d in rail.destinations]
    assert actual == expected
    assert len(actual) == 5
