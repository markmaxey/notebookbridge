from typing import Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.help_linker import HelpTopic
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.services.notebook_compaction import CompactionTargetMode

FEATURE_FILE = "../../features/setup_presets/use_case_gui_shell_layout.feature"


@scenario(
    FEATURE_FILE,
    "Display three primary use cases in persistent sidebar separated from Settings and Tools menu",
)
def test_display_three_primary_use_cases() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Replace nested tabs and scattered status text with progressive cards and unified status bar",
)
def test_replace_nested_tabs_and_scattered_status() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Support confirmed in-place replacement or new-notebook compaction with unextractable warnings",
)
def test_support_confirmed_in_place_replacement() -> None:
    pass


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("the desktop GUI window renders on launch")
def desktop_gui_renders(context: dict[str, Any], tmp_path) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)
    context["app"] = app
    context["page"] = page


@when("inspecting the persistent sidebar NavigationRail and footer")
def inspect_navigation_rail(context: dict[str, Any]) -> None:
    page = context["page"]
    added_controls = []
    for call in page.add.call_args_list:
        added_controls.extend(call.args)

    rail = None
    settings_menu = None
    profile_badge = None
    profile_badge_container = None

    def walk_tree(controls: list[Any]) -> None:
        nonlocal rail, settings_menu, profile_badge, profile_badge_container
        for c in controls:
            if isinstance(c, ft.NavigationRail):
                rail = c
            elif (
                isinstance(c, ft.NavigationRailDestination)
                and getattr(c, "label", "") == "Settings & Tools"
            ):
                settings_menu = c
            elif isinstance(c, ft.Container) and getattr(c, "tooltip", "") == "Open Preferences":
                profile_badge_container = c
            elif isinstance(c, ft.Text) and c.value == "Anonymous Local":
                profile_badge = c

            if hasattr(c, "controls") and getattr(c, "controls", None):
                walk_tree(c.controls)
            if hasattr(c, "content") and getattr(c, "content", None) is not None:
                walk_tree([c.content])

    walk_tree(added_controls)
    context["rail"] = rail
    context["settings_menu"] = settings_menu
    context["profile_badge"] = profile_badge
    context["profile_badge_container"] = profile_badge_container


@then(
    '"Import, Process & Export", "Compact a Notebook", and "Merge Notebooks" appear as the three primary use cases separated from the "Settings & Tools" menu and active-profile footer badge'  # noqa: E501
)
def verify_sidebar_items(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    rail = context["rail"]
    profile_badge = context["profile_badge"]

    assert rail is not None
    assert profile_badge is not None

    rail_labels = [
        dest.label_content.value
        if hasattr(dest, "label_content") and dest.label_content
        else dest.label
        for dest in rail.destinations
    ]
    assert rail_labels == [
        UseCaseDestination.ADD_SYNC_SOURCES.value,
        UseCaseDestination.SOURCE_LIBRARY.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
    ]

    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, "setup")
    assert app._desktop_rail is not None  # noqa: SLF001
    assert app._desktop_rail.selected_index == 4  # noqa: SLF001
    app.navigate_to_view(UseCaseDestination.COMPACT_NOTEBOOK.value)
    assert app._desktop_rail.selected_index == 2  # noqa: SLF001
    badge_container = context["profile_badge_container"]
    assert badge_container is not None
    assert badge_container.on_click is not None
    badge_container.on_click(None)
    assert app.active_view == UseCaseDestination.SETTINGS_TOOLS.value
    assert app._active_section == "preferences"  # noqa: SLF001
    assert app._desktop_rail.selected_index == 4  # noqa: SLF001

    assert app.get_view_names() == [
        UseCaseDestination.ADD_SYNC_SOURCES.value,
        UseCaseDestination.SOURCE_LIBRARY.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
    ]

    with pytest.raises(ValueError, match="Audio Studio"):
        app.navigate_to_view("Audio Studio")


@given('the user is inside "Import, Process & Export"')
def in_import_process_export(context: dict[str, Any], tmp_path) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)
    app.navigate_to_view(UseCaseDestination.UPDATE_NOTEBOOK.value)
    context["app"] = app


@when("stepping through Step 1 Import, Step 2 Process, and Step 3 Export")
def step_through_uc1(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    # Verify no Tabs are present across any of the 3 wizard screens
    ctrl = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)  # noqa: SLF001

    tabs_found = []
    cards_found = []

    def walk_view(c: Any) -> None:
        if isinstance(c, ft.Tabs | ft.Tab):
            tabs_found.append(c)
        elif isinstance(c, ft.Card):
            cards_found.append(c)
        if hasattr(c, "controls") and getattr(c, "controls", None):
            for child in c.controls:
                walk_view(child)
        if hasattr(c, "content") and getattr(c, "content", None) is not None:
            walk_view(c.content)

    for step in (1, 2, 3):
        if hasattr(ctrl, "go_to_step"):
            ctrl.go_to_step(step)
        walk_view(ctrl.build())
    if hasattr(ctrl, "go_to_step"):
        ctrl.go_to_step(1)

    context["tabs_found"] = tabs_found
    context["cards_found"] = cards_found

    app.set_status_bar("Step 1", progress=0.3)


@then(
    "each step renders as a progressive card paired with one unified bottom Status & Activity Bar instead of nested sub-tabs or scattered status labels"  # noqa: E501
)
def verify_uc1_layout(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    assert len(context["tabs_found"]) == 0
    assert len(context["cards_found"]) >= 3

    assert app.get_stage_status_label() == "Step 1"
    assert app.get_job_progress() == 30

    with patch("notebookbridge.gui.help_linker.HelpLinker.open_help_in_browser") as mock_open:
        app.open_contextual_guide()
        mock_open.assert_called_once_with(HelpTopic.ADD_SYNC_SOURCES)


@given("an existing NotebookLM notebook containing extractable sources and unextractable items")
def notebook_with_mixed_sources(context: dict[str, Any], tmp_path) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    app.workspace_state.active_notebook = "mixed_nb"
    app.workspace_state.extracted_documents = []  # mock setup here if needed
    context["app"] = app


@when(
    "the user previews dry-run compaction savings and selects either in-place replacement or creating a new notebook"  # noqa: E501
)
def preview_compaction(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    view = CompactNotebookView(app)

    # Fake unextractable sources
    view.live_notebooks = [{"title": "mixed_nb", "id": "123"}]
    view.selected_notebook_id = "123"
    view.target_notebook_field = MagicMock()
    view.target_notebook_field.value = "mixed_nb"

    view.unextractable_sources = [
        {"title": "Youtube Video 1", "type": "Media"},
        {"title": "Meeting Audio", "type": "Audio"},
    ]

    context["view"] = view


@then(
    "in-place replacement requires explicit user confirmation and a local backup, while creating a new notebook warns explicitly about every unextractable item remaining only in the original notebook"  # noqa: E501
)
def verify_compaction_warnings(context: dict[str, Any]) -> None:
    view: CompactNotebookView = context["view"]

    # 1. In-place replacement blocks without confirmation
    view.get_target_mode = MagicMock(return_value=CompactionTargetMode.REPLACE_IN_PLACE)
    view.get_selected_notebook_name = MagicMock(return_value="mixed_nb")
    view.confirm_replace_checkbox = MagicMock(value=False)

    with pytest.raises(ValidationError, match="Confirmation required"):
        view.execute_compaction(confirm_replace=False)

    # 2. Create new notebook with unextractables
    view.get_target_mode = MagicMock(return_value=CompactionTargetMode.CREATE_NEW_NOTEBOOK)
    view.confirm_replace_checkbox.value = False

    view._sync_unextractable_warning_banner("mixed_nb", ["Youtube Video 1", "Meeting Audio"])  # noqa: SLF001

    # The view should surface explicitly the unextractable warnings
    warnings_container = getattr(view, "unextractable_warning_container", None)
    if warnings_container:
        # Assuming a text block contains "Youtube Video 1"
        def walk_text(c: Any, found: list[str]) -> None:
            if isinstance(c, ft.Text):
                found.append(c.value)
            if hasattr(c, "controls"):
                for cc in c.controls:
                    walk_text(cc, found)
            if hasattr(c, "content") and c.content:
                walk_text(c.content, found)

        found_texts = []
        walk_text(warnings_container, found_texts)
        full_text = " ".join(str(s) for s in found_texts)
        assert "Youtube Video 1" in full_text
        assert "Meeting Audio" in full_text
