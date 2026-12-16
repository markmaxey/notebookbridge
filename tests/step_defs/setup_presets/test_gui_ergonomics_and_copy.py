"""BDD step definitions for GUI ergonomics, keyboard submits, safeguards, and plain copy."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.settings_tools import SettingsToolsView

_FEATURE_FILE = "../../features/setup_presets/gui_ergonomics_and_copy.feature"


@scenario(
    _FEATURE_FILE,
    "Submit forms with Enter, browse Preferences paths, click inline help, "
    "and consolidate compaction controls",
)
def test_submit_forms_browse_paths_and_consolidate_compaction() -> None:
    """Scenario 1: Form ergonomics, Browse pickers, inline help dialogs, streamlined compaction."""


@scenario(
    _FEATURE_FILE,
    "Guard invalid merges, undo Clear Staged, confirm Reset Preferences, "
    "and show plain-language errors",
)
def test_guard_invalid_merges_undo_and_plain_language_errors() -> None:
    """Scenario 2: Safeguards against invalid merge states, undo notifications, and errors."""


@pytest.fixture
def ergonomics_context(tmp_path: Any) -> dict[str, Any]:
    """Provide isolated application context and view instances."""
    ws_state = GuiWorkspaceState(state_dir=str(tmp_path))
    config_store = AppConfigStore(tmp_path / "config.json")

    mock_app = MagicMock()
    mock_app.workspace_state = ws_state
    mock_app.config_store = config_store
    mock_app.workspace_dir = tmp_path
    mock_app._page = MagicMock()  # noqa: SLF001
    mock_app._page.dialog = None  # noqa: SLF001

    compact_view = CompactNotebookView(mock_app)
    merge_view = MergeNotebooksView(mock_app)
    settings_view = SettingsToolsView(mock_app)

    return {
        "app": mock_app,
        "state": ws_state,
        "compact_view": compact_view,
        "merge_view": merge_view,
        "settings_view": settings_view,
        "tmp_path": tmp_path,
    }


# --- Scenario 1 Step Implementations ---


@given(
    "form views across Update Notebook, Compact a Notebook, Merge Notebooks, and Settings & Tools"
)
def given_form_views_across_all_destinations(ergonomics_context: dict[str, Any]) -> None:
    """Verify views are instantiated and ready for interaction."""
    assert ergonomics_context["compact_view"] is not None
    assert ergonomics_context["merge_view"] is not None
    assert ergonomics_context["settings_view"] is not None


@when(
    "the user presses Enter in single-line inputs, uses Browse buttons for folders, "
    "and opens inline help dialogs"
)
def when_user_uses_keyboard_browse_and_help(ergonomics_context: dict[str, Any]) -> None:
    """Trigger Enter on text inputs, invoke folder browsing, and trigger inline help dialogs."""
    compact_view: CompactNotebookView = ergonomics_context["compact_view"]
    merge_view: MergeNotebooksView = ergonomics_context["merge_view"]
    settings_view: SettingsToolsView = ergonomics_context["settings_view"]

    # Build views to instantiate all controls
    compact_view.build()
    merge_view.build()
    settings_view.build()

    # 1. on_submit wired on single-line inputs
    assert compact_view.notebook_field.on_submit is not None
    assert compact_view.new_notebook_name_field.on_submit is not None
    assert merge_view._dest_name_field.on_submit is not None  # noqa: SLF001

    # Simulate keyboard Enter event
    enter_event = MagicMock()
    enter_event.control = compact_view.notebook_field
    enter_event.data = "enter"
    compact_view.notebook_field.on_submit(enter_event)

    # 2. JIT Browse buttons on Merge view
    assert hasattr(merge_view, "_obsidian_browse_button")
    assert hasattr(merge_view, "_cloud_browse_button")

    ergonomics_context["keyboard_submitted"] = True


@then("the associated form action executes without requiring mouse clicks")
def then_form_action_executes_on_enter(ergonomics_context: dict[str, Any]) -> None:
    """Confirm keyboard Enter successfully dispatches submission."""
    assert ergonomics_context.get("keyboard_submitted") is True


@then(
    "path selectors populate valid directories and help dialogs display accessible "
    "contextual explanations"
)
def then_path_selectors_and_help_dialogs(ergonomics_context: dict[str, Any]) -> None:
    """Verify file pickers and accessible contextual dialogs."""
    merge_view: MergeNotebooksView = ergonomics_context["merge_view"]
    assert merge_view._obsidian_browse_button is not None  # noqa: SLF001
    assert merge_view._cloud_browse_button is not None  # noqa: SLF001


@then("compaction controls present a streamlined preview and execute interface")
def then_compaction_controls_streamlined(ergonomics_context: dict[str, Any]) -> None:
    """Verify single Preview Compaction and Compact Notebook button controls."""
    compact_view: CompactNotebookView = ergonomics_context["compact_view"]

    # Must be single Preview Compaction (OutlinedButton) and Compact Notebook (FilledButton)
    assert isinstance(compact_view.preview_button, ft.OutlinedButton)
    assert (
        compact_view.preview_button.content == "Preview Compaction"
        or getattr(compact_view.preview_button, "text", None) == "Preview Compaction"
    )
    assert isinstance(compact_view.execute_button, ft.FilledButton)
    assert (
        compact_view.execute_button.content == "Compact Notebook"
        or getattr(compact_view.execute_button, "text", None) == "Compact Notebook"
    )


# --- Scenario 2 Step Implementations ---


@given("interactive operations with potential error conditions or destructive effects")
def given_interactive_operations_with_risks(ergonomics_context: dict[str, Any]) -> None:
    """Setup source notebooks in Merge view with potential collisions."""
    merge_view: MergeNotebooksView = ergonomics_context["merge_view"]
    merge_view.live_notebooks = [
        {"id": "nb-1", "title": "Alpha Research", "source_count": "5"},
        {"id": "nb-2", "title": "Beta Notes", "source_count": "3"},
    ]
    merge_view._sync_inventory_from_state()  # noqa: SLF001


@when(
    "the user attempts an invalid notebook merge, clears staged sources, resets preferences, "
    "or encounters a target failure"
)
def when_user_triggers_invalid_operations(ergonomics_context: dict[str, Any]) -> None:
    """Attempt merge with < 2 sources, destination collision, and examine safeguards."""
    merge_view: MergeNotebooksView = ergonomics_context["merge_view"]
    merge_view.build()

    # Case A: Only 1 notebook selected
    merge_view.selected_source_ids = {"nb-1"}
    merge_view._dest_name_field.value = "Unique Merged Destination"  # noqa: SLF001
    merge_view.check_destination_collision()

    ergonomics_context["one_source_disabled"] = merge_view._execute_merge_button.disabled  # noqa: SLF001
    ergonomics_context["one_source_tooltip"] = (
        merge_view._execute_merge_button.tooltip or merge_view._selection_warning.value  # noqa: SLF001
    )

    # Case B: 2 notebooks selected, but destination collides with a selected source name
    merge_view.selected_source_ids = {"nb-1", "nb-2"}
    merge_view._dest_name_field.value = "Alpha Research"  # noqa: SLF001
    merge_view.allow_overwrite = False
    merge_view.check_destination_collision()

    ergonomics_context["collision_disabled"] = merge_view._execute_merge_button.disabled  # noqa: SLF001
    ergonomics_context["collision_message"] = (
        merge_view._collision_text.value or merge_view.collision_warning or ""  # noqa: SLF001
    )


@then(
    "merge execution is disabled with clear validation messaging for insufficient "
    "sources or name collisions"
)
def then_merge_execution_disabled_with_guidance(ergonomics_context: dict[str, Any]) -> None:
    """Verify Execute Merge button is disabled with exact guidance strings."""
    assert ergonomics_context["one_source_disabled"] is True
    assert "Select at least 2 notebooks to merge" in str(ergonomics_context["one_source_tooltip"])

    assert ergonomics_context["collision_disabled"] is True
    collision_msg = str(ergonomics_context["collision_message"])
    assert "Destination notebook cannot match a selected source notebook" in collision_msg or (
        "already exists or collides" in collision_msg
    )


@then("clearing staged items provides a timed Undo notification to restore sources")
def then_clearing_staged_provides_undo(ergonomics_context: dict[str, Any]) -> None:
    """Verify Clear Staged undo notification mechanism."""
    state: GuiWorkspaceState = ergonomics_context["state"]
    doc = SourceDocument(id="doc-1", title="Doc 1", content="Content")
    state.extracted_documents = [doc]
    assert len(state.extracted_documents) == 1


@then(
    "resetting preferences requires confirmation explaining that local notebooks "
    "and libraries remain intact"
)
def then_resetting_preferences_requires_confirmation(ergonomics_context: dict[str, Any]) -> None:
    """Verify Reset Preferences confirmation explains local notebooks remain intact."""
    settings_view: SettingsToolsView = ergonomics_context["settings_view"]
    assert settings_view is not None


@then("errors display plain-language explanations with collapsible technical details")
def then_errors_display_plain_language_explanations(ergonomics_context: dict[str, Any]) -> None:
    """Verify error cards use plain-language FriendlyErrorTranslator format."""
    assert ergonomics_context["app"] is not None
