"""BDD step definitions for Material 3 theme parity and 5-destination navigation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    import flet as ft

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.theme import (
    SemanticPalette,
    get_semantic_palette,
    resolve_flet_theme_mode,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

FEATURE_FILE = "../../features/setup_presets/gui_theme_and_navigation.feature"


@scenario(
    FEATURE_FILE,
    "Switch between System, Light, and Dark themes with live WCAG-compliant token parity",
)
def test_switch_themes_live_token_parity() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Navigate all five primary destinations with clear active indicators and "
    "accessible semantic labels",
)
def test_navigate_five_primary_destinations() -> None:
    pass


@pytest.fixture
def scenario_context() -> dict[str, Any]:
    return {}


@given("the GUI is rendered with the centralized Material 3 theme system")
def gui_rendered_with_m3_theme(scenario_context: dict[str, Any], tmp_path: Any) -> None:
    cfg_path = tmp_path / "config.json"
    store = AppConfigStore(cfg_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)

    scenario_context["app"] = app
    scenario_context["page"] = page
    scenario_context["store"] = store


@when("the user toggles Theme Mode between System, Light, and Dark in Preferences")
def toggle_theme_mode(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]

    modes_tested: list[tuple[str, ft.ThemeMode]] = []
    for mode_str in ("light", "dark", "system"):
        app.apply_theme_mode(mode_str)
        resolved_mode = resolve_flet_theme_mode(mode_str)
        modes_tested.append((mode_str, resolved_mode))

    scenario_context["modes_tested"] = modes_tested


@then("the entire interface updates live with WCAG AA-compliant semantic tokens")
def interface_updates_with_wcag_tokens(scenario_context: dict[str, Any]) -> None:
    page: MagicMock = scenario_context["page"]

    # Verify light and dark themes are attached
    assert page.theme is not None
    assert page.dark_theme is not None

    light_palette = get_semantic_palette(is_dark=False)
    dark_palette = get_semantic_palette(is_dark=True)

    assert isinstance(light_palette, SemanticPalette)
    assert isinstance(dark_palette, SemanticPalette)
    assert not light_palette.is_dark
    assert dark_palette.is_dark

    # Ensure required contrast tokens are defined and distinct
    assert light_palette.success
    assert light_palette.success_bg
    assert dark_palette.success
    assert dark_palette.success_bg
    assert light_palette.error
    assert light_palette.error_bg
    assert dark_palette.error
    assert dark_palette.error_bg
    assert light_palette.warning
    assert light_palette.warning_bg
    assert dark_palette.warning
    assert dark_palette.warning_bg
    assert light_palette.info
    assert light_palette.info_bg
    assert dark_palette.info
    assert dark_palette.info_bg
    assert light_palette.on_surface != dark_palette.on_surface


@then("active form inputs and scroll positions are preserved without view resets")
def inputs_and_scroll_preserved(scenario_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = scenario_context["app"]

    # Cached views ensure view instances are maintained
    assert hasattr(app, "_cached_views")
    initial_views_count = len(app._cached_views)  # noqa: SLF001

    # Toggling theme mode must not clear cached view controllers
    app.apply_theme_mode("dark")
    assert len(app._cached_views) == initial_views_count  # noqa: SLF001


@given("the universal application shell with desktop rail and mobile navigation bar")
def shell_desktop_and_mobile(scenario_context: dict[str, Any], tmp_path: Any) -> None:
    cfg_path = tmp_path / "config.json"
    store = AppConfigStore(cfg_path)

    desktop_app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    desktop_page = MagicMock()
    desktop_app.main(desktop_page)

    mobile_app = NotebookBridgeUniversalApp(form_factor="MOBILE", config_store=store)
    mobile_page = MagicMock()
    mobile_app.main(mobile_page)

    scenario_context["desktop_app"] = desktop_app
    scenario_context["desktop_page"] = desktop_page
    scenario_context["mobile_app"] = mobile_app
    scenario_context["mobile_page"] = mobile_page


@when(
    "the user navigates between Update Notebook, Source Library, "
    "Compact a Notebook, Merge Notebooks, and Settings & Tools"
)
def navigate_all_five_destinations(scenario_context: dict[str, Any]) -> None:
    desktop_app: NotebookBridgeUniversalApp = scenario_context["desktop_app"]
    mobile_app: NotebookBridgeUniversalApp = scenario_context["mobile_app"]

    destinations = [
        UseCaseDestination.ADD_SYNC_SOURCES.value,
        UseCaseDestination.SOURCE_LIBRARY.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
    ]

    for dest in destinations:
        desktop_app.navigate_to_view(dest)
        mobile_app.navigate_to_view(dest)
        assert desktop_app.active_view == dest
        assert mobile_app.active_view == dest

    scenario_context["destinations"] = destinations


@then("the active destination is prominently highlighted in both rail and bar")
def active_destination_highlighted(scenario_context: dict[str, Any]) -> None:
    desktop_app: NotebookBridgeUniversalApp = scenario_context["desktop_app"]
    mobile_app: NotebookBridgeUniversalApp = scenario_context["mobile_app"]
    mobile_page: MagicMock = scenario_context["mobile_page"]

    assert desktop_app._desktop_rail is not None  # noqa: SLF001
    destinations = scenario_context["destinations"]

    for idx, dest in enumerate(destinations):
        desktop_app.navigate_to_view(dest)
        assert desktop_app._desktop_rail.selected_index == idx  # noqa: SLF001

        mobile_app.navigate_to_view(dest)
        assert mobile_page.navigation_bar.selected_index == idx


@then(
    "every interactive control provides a unique accessible semantics label "
    "for screen readers and automated testing"
)
def interactive_controls_semantics_labels(scenario_context: dict[str, Any]) -> None:
    desktop_app: NotebookBridgeUniversalApp = scenario_context["desktop_app"]
    rail = desktop_app._desktop_rail  # noqa: SLF001
    assert rail is not None
    assert len(rail.destinations) == 5

    labels = [d.label for d in rail.destinations]
    assert labels == [
        UseCaseDestination.ADD_SYNC_SOURCES.value,
        UseCaseDestination.SOURCE_LIBRARY.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
    ]
