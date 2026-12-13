from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.state import VIEW_ALIASES, WorkspaceName
from notebookbridge.gui.universal_app import (
    NotebookBridgeUniversalApp,
    run_universal_app,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

scenarios("../features/70_universal_cross_platform_gui.feature")


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a Flet control tree without mocks."""
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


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
    assert view_names == [v1, v2, v3, v4, v5, v6]


@when(parsers.parse('the user navigates to "{view_name}"'))
def when_navigate_to(context: dict[str, Any], view_name: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.navigate_to_view(view_name)


@then(parsers.parse('the active view title should be "{expected_title}"'))
def then_check_active_title(context: dict[str, Any], expected_title: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_active_view_title() == expected_title


@then(parsers.parse('the active subtab index for "{workspace_title}" should be {expected_idx:d}'))
def then_check_active_subtab(
    context: dict[str, Any], workspace_title: str, expected_idx: int
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.workspace_state.active_subtabs.get(workspace_title) == expected_idx


# Unit tests for edge cases & full coverage of universal_app.py


def test_invalid_form_factor_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Invalid form factor 'TABLET'"):
        NotebookBridgeUniversalApp(form_factor="TABLET")


def test_invalid_view_name_raises_value_error() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    with pytest.raises(ValueError, match="Unknown view name 'NonExistentView'"):
        app.navigate_to_view("NonExistentView")


def test_all_legacy_view_aliases_route_cleanly() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", headless=True)
    for legacy_name, (canonical_workspace, expected_subtab) in VIEW_ALIASES.items():
        app.navigate_to_view(legacy_name)
        assert app.get_active_view_title() == canonical_workspace
        assert app.workspace_state.active_subtabs[canonical_workspace] == expected_subtab


def test_flet_ui_layout_desktop_and_callbacks() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None
    assert page.drawer is not None
    assert len(page.drawer.controls) == 6
    assert callable(page.on_disconnect)

    # Simulate drawer change event via public control callback with real ft.Event
    assert callable(page.drawer.on_change)
    on_drawer_change = cast("Callable[[ft.Event[ft.NavigationDrawer]], Any]", page.drawer.on_change)
    on_drawer_change(ft.Event(name="change", control=page.drawer, data="4"))
    assert app.get_active_view_title() == WorkspaceName.MONITOR_EXTRACT.value

    controls = _walk_controls(page)
    assert any(isinstance(c, ft.Tabs) for c in controls)
    for ctrl in controls:
        for attr in ("value", "label", "content"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str):
                assert "View:" not in val

    # Simulate invalid event data fallback to first workspace
    on_drawer_change(ft.Event(name="change", control=page.drawer, data="invalid"))
    assert app.get_active_view_title() == WorkspaceName.SETUP_PRESETS.value

    # Verify page.on_disconnect shuts down coordinator resources cleanly
    app.coordinator.start_dashboard_server(host="127.0.0.1", port=0)
    assert app.coordinator.dashboard_url is not None
    on_disconnect = cast("Callable[[ft.Event[ft.Page]], Any]", page.on_disconnect)
    on_disconnect(ft.Event(name="disconnect", control=page))
    assert app.coordinator.dashboard_url is None


def test_flet_ui_layout_mobile_and_callbacks() -> None:
    app = NotebookBridgeUniversalApp(form_factor="MOBILE")
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None
    assert isinstance(page.navigation_bar, ft.NavigationBar)
    assert len(page.navigation_bar.destinations) == 6

    # Simulate nav bar change event via public control callback with real ft.Event
    assert callable(page.navigation_bar.on_change)
    on_nav_change = cast(
        "Callable[[ft.Event[ft.NavigationBar]], Any]", page.navigation_bar.on_change
    )
    on_nav_change(ft.Event(name="change", control=page.navigation_bar, data="2"))
    assert app.get_active_view_title() == WorkspaceName.PROCESS_TARGETS.value

    # Simulate invalid event data fallback to first workspace
    on_nav_change(ft.Event(name="change", control=page.navigation_bar, data="invalid"))
    assert app.get_active_view_title() == WorkspaceName.SETUP_PRESETS.value


def test_preview_dialog_uses_show_and_pop_dialog() -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.populate_mock_candidate_sources(1)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.SOURCES_DISCOVERY.value)
    assert sess.get_page_patch() is not None

    preview_btn = next(
        c
        for c in _walk_controls(page)
        if isinstance(c, ft.IconButton) and c.tooltip == "Preview Source Content"
    )
    assert callable(preview_btn.on_click)
    on_preview_click = cast("Callable[[ft.Event[ft.IconButton]], Any]", preview_btn.on_click)

    # First click opens preview dialog via page.show_dialog()
    on_preview_click(ft.Event(name="click", control=preview_btn))
    first_dlg = page.pop_dialog()
    assert isinstance(first_dlg, ft.AlertDialog)
    assert first_dlg.open is False
    assert isinstance(first_dlg.title, ft.Text)
    assert first_dlg.title.value == "Candidate Source 1"

    # Second click opens a fresh dialog, and its Close action invokes page.pop_dialog()
    on_preview_click(ft.Event(name="click", control=preview_btn))
    close_btn = first_dlg.actions[0]
    assert isinstance(close_btn, ft.TextButton)
    assert callable(close_btn.on_click)
    on_close_click = cast("Callable[[ft.Event[ft.TextButton]], Any]", close_btn.on_click)
    on_close_click(ft.Event(name="click", control=close_btn))
    assert page.pop_dialog() is None


def test_run_universal_app_dispatcher() -> None:
    with patch("flet.app.run") as mock_flet_run:
        run_universal_app(desktop=True)
        assert mock_flet_run.call_count == 1
        assert mock_flet_run.call_args.kwargs.get("view") == ft.AppView.FLET_APP

        run_universal_app(desktop=False)
        assert mock_flet_run.call_count == 2
        assert mock_flet_run.call_args.kwargs.get("view") == ft.AppView.FLET_APP

        run_universal_app(web=True, host="127.0.0.2", port=8550, open_browser=True)
        assert mock_flet_run.call_count == 3
        assert mock_flet_run.call_args.kwargs["view"] == ft.AppView.WEB_BROWSER
        assert mock_flet_run.call_args.kwargs["host"] == "127.0.0.2"
        assert mock_flet_run.call_args.kwargs["port"] == 8550

        run_universal_app(web=True, host="127.0.0.1", port=9000, open_browser=False)
        assert mock_flet_run.call_count == 4
        assert mock_flet_run.call_args.kwargs["view"] == ft.AppView.FLET_APP_WEB
        assert mock_flet_run.call_args.kwargs["host"] == "127.0.0.1"
        assert mock_flet_run.call_args.kwargs["port"] == 9000


def test_real_non_mock_ingestion_delegates_to_coordinator(tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", headless=True)
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.target_backend = "Obsidian"

    src_file = tmp_path / "note.txt"
    src_file.write_text("Real non-mock document content.", encoding="utf-8")
    app.workspace_state.merge_candidates(
        [
            {
                "id": "real_1",
                "title": "Real Note",
                "file_type": "txt",
                "word_count": 4,
                "selected": True,
                "path_or_url": str(src_file),
            }
        ]
    )

    app.execute_ingestion_job_async()
    assert app.get_job_progress() == 100
    assert app.get_stage_status_label() == "Ingestion complete"
    assert (app.workspace_state.state_dir / "state.json").exists()
