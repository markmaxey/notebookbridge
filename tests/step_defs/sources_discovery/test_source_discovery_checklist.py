from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../../features/sources_discovery/source_discovery_checklist.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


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
