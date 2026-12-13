from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import (
    NotebookBridgeUniversalApp,
    run_universal_app,
)

scenarios("../features/70_universal_cross_platform_gui.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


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


# Unit tests for edge cases & full coverage of universal_app.py


def test_invalid_form_factor_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Invalid form factor 'TABLET'"):
        NotebookBridgeUniversalApp(form_factor="TABLET")


def test_invalid_view_name_raises_value_error() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    with pytest.raises(ValueError, match="Unknown view name 'NonExistentView'"):
        app.navigate_to_view("NonExistentView")


def test_flet_ui_layout_desktop_and_callbacks() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    page = MagicMock()
    app.main(page)
    assert page.drawer is not None

    # Simulate drawer change event via public control callback
    event = MagicMock()
    event.data = "1"
    page.drawer.on_change(event)
    assert app.get_active_view_title() == "Progress Monitor"

    # Simulate invalid event data fallback
    event_invalid = MagicMock()
    event_invalid.data = "invalid"
    page.drawer.on_change(event_invalid)
    assert app.get_active_view_title() == "Source Checklist"


def test_flet_ui_layout_mobile_and_callbacks() -> None:
    app = NotebookBridgeUniversalApp(form_factor="MOBILE")
    page = MagicMock()
    app.main(page)
    assert page.navigation_bar is not None

    # Simulate nav bar change event via public control callback
    event = MagicMock()
    event.data = "2"
    page.navigation_bar.on_change(event)
    assert app.get_active_view_title() == "Notebook Extractor"

    # Simulate invalid event data fallback
    event_invalid = MagicMock()
    event_invalid.data = "invalid"
    page.navigation_bar.on_change(event_invalid)
    assert app.get_active_view_title() == "Source Checklist"


def test_run_universal_app_dispatcher() -> None:
    with patch("flet.app.run") as mock_flet_run:
        run_universal_app(desktop=True)
        assert mock_flet_run.called

        run_universal_app(desktop=False)
        assert mock_flet_run.call_count == 2
