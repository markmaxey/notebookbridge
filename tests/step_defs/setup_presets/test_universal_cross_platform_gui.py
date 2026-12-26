from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import (
    NotebookBridgeUniversalApp,
    run_universal_app,
)

LEGACY_VIEW_ALIASES: tuple[str, ...] = (
    "Source Checklist",
    "Progress Monitor",
    "Notebook Extractor",
    "State Inspector",
    "Settings & Overrides",
    "Diagnostics",
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

FEATURE_FILE = "../../features/setup_presets/universal_cross_platform_gui.feature"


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
        for attr in ("controls", "tabs", "actions", "destinations", "items"):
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


# --- Scenario 1 ---


@scenario(
    FEATURE_FILE,
    "Launching universal GUI renders adaptive navigation layout based on screen form factor",
)
def test_launching_universal_gui_renders_adaptive_navigation_layout() -> None:
    """Scenario: Launching universal GUI renders adaptive navigation layout."""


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


@then(parsers.parse('the available views should include "{v1}", "{v2}", and "{v3}"'))
def then_check_views(context: dict[str, Any], v1: str, v2: str, v3: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    view_names = app.get_view_names()
    assert any(name in view_names for name in (v1, UseCaseDestination.ADD_SYNC_SOURCES.value))
    assert v2 in view_names
    assert v3 in view_names


# --- Scenario 2 ---


@scenario(
    FEATURE_FILE,
    "Navigating between canonical views on mobile form factor",
)
def test_navigating_between_views_on_mobile_form_factor() -> None:
    """Scenario: Navigating between canonical views on mobile form factor."""


@when(parsers.parse('the user navigates to "{view_name}"'))
def when_navigate_to(context: dict[str, Any], view_name: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.navigate_to_view(view_name, force=True)


@then(parsers.parse('the active view title should be "{expected_title}"'))
def then_check_active_title(context: dict[str, Any], expected_title: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_active_view_title() == expected_title


# --- Scenario 3 ---


@scenario(
    FEATURE_FILE,
    "Legacy Capability 24 view names route via VIEW_ALIASES to canonical destination",
)
def test_legacy_view_names_route_via_view_aliases() -> None:
    """Scenario: Legacy Capability 24 view names route via VIEW_ALIASES."""


@then(parsers.parse('the active section should be "{expected_section}"'))
def then_check_active_section(context: dict[str, Any], expected_section: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert getattr(app, "_active_section", None) == expected_section


# --- Scenario 4 ---


@scenario(FEATURE_FILE, "Invalid form factor raises ValueError")
def test_invalid_form_factor_raises_value_error() -> None:
    """Scenario: Invalid form factor raises ValueError."""


@given(parsers.parse('an unsupported form factor "{form_factor}"'))
def given_unsupported_form_factor(context: dict[str, Any], form_factor: str) -> None:
    context["bad_form_factor"] = form_factor


@when("initializing NotebookBridgeUniversalApp with the unsupported form factor")
def when_init_unsupported_form_factor(context: dict[str, Any]) -> None:
    try:
        NotebookBridgeUniversalApp(form_factor=context["bad_form_factor"])
    except Exception as exc:  # noqa: BLE001
        context["error"] = exc


@then(parsers.parse('ValueError should be raised for invalid form factor "{form_factor}"'))
def then_verify_invalid_form_factor_error(context: dict[str, Any], form_factor: str) -> None:
    err = context.get("error")
    assert isinstance(err, ValueError)
    assert f"Invalid form factor '{form_factor}'" in str(err)


# --- Scenario 5 ---


@scenario(FEATURE_FILE, "Invalid view name raises ValueError")
def test_invalid_view_name_raises_value_error() -> None:
    """Scenario: Invalid view name raises ValueError."""


@when(parsers.parse('navigating to an unknown view name "{view_name}"'))
def when_navigating_to_unknown_view(context: dict[str, Any], view_name: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    try:
        app.navigate_to_view(view_name)
    except Exception as exc:  # noqa: BLE001
        context["error"] = exc


@then(parsers.parse('ValueError should be raised for unknown view name "{view_name}"'))
def then_verify_unknown_view_error(context: dict[str, Any], view_name: str) -> None:
    err = context.get("error")
    assert isinstance(err, ValueError)
    assert f"Unknown view name '{view_name}'" in str(err)


# --- Scenario 6 ---


@scenario(
    FEATURE_FILE,
    "All legacy view aliases route cleanly to canonical UseCaseDestination",
)
def test_all_legacy_view_aliases_route_cleanly() -> None:
    """Scenario: All VIEW_ALIASES route cleanly to canonical UseCaseDestination."""


@when("iterating through every entry in VIEW_ALIASES")
def when_iterating_view_aliases(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    results: list[tuple[str, str]] = []
    for legacy_name in LEGACY_VIEW_ALIASES:
        app.navigate_to_view(legacy_name, force=True)
        results.append((legacy_name, app.get_active_view_title()))
    context["alias_results"] = results


@then("every legacy view name should route to its canonical UseCaseDestination")
def then_verify_all_view_aliases(context: dict[str, Any]) -> None:
    valid_titles = {
        UseCaseDestination.ADD_SYNC_SOURCES.value,
        UseCaseDestination.SOURCE_LIBRARY.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
    }
    for legacy_name, actual_title in context["alias_results"]:
        assert actual_title in valid_titles, f"{legacy_name} routed to unknown view {actual_title}"


# --- Scenario 7 ---


@scenario(
    FEATURE_FILE,
    "Desktop Flet UI layout builds NavigationRail, Settings & Tools menu, and shutdown callbacks",
)
def test_flet_ui_layout_desktop_and_callbacks() -> None:
    """Scenario: Desktop Flet UI layout and callbacks."""


def _seeded_config_store(tmp_path: Path) -> AppConfigStore:
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for folder in (ws_dir, state_dir, dl_dir):
        folder.mkdir(parents=True, exist_ok=True)
    store = AppConfigStore(config_path=tmp_path / "config.json")
    store.save(
        AppConfig(
            profile_name="Test Profile",
            workspace_dir=str(ws_dir),
            state_dir=str(state_dir),
            downloads_dir=str(dl_dir),
        )
    )
    return store


@given("a DESKTOP NotebookBridgeUniversalApp mounted on a real Flet Session")
def given_desktop_app_mounted(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP", config_store=_seeded_config_store(tmp_path)
    )
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when("exercising desktop rail navigation callbacks and page disconnect cleanup")
def when_exercising_desktop_callbacks(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    sess: Session = context["sess"]
    page: ft.Page = context["page"]

    assert sess.get_page_patch() is not None
    controls = _walk_controls(page)
    rail = next(c for c in controls if isinstance(c, ft.NavigationRail))
    assert len(rail.destinations) == 5
    assert callable(rail.on_change)

    assert callable(page.on_disconnect)

    on_rail_change = cast("Callable[[ft.Event[Any]], Any]", rail.on_change)
    rail.selected_index = 2
    on_rail_change(ft.Event(name="change", control=rail, data="2"))
    context["title_after_idx1"] = app.get_active_view_title()

    context["controls"] = _walk_controls(page)

    on_rail_change(ft.Event(name="change", control=ft.Container(), data="invalid"))
    context["title_after_invalid"] = app.get_active_view_title()

    app.coordinator.start_dashboard_server(host="127.0.0.1", port=0)
    context["url_before_disconnect"] = app.coordinator.dashboard_url
    on_disconnect = cast("Callable[[ft.Event[ft.Page]], Any]", page.on_disconnect)
    on_disconnect(ft.Event(name="disconnect", control=page))
    context["url_after_disconnect"] = app.coordinator.dashboard_url


@then("the NavigationRail, Settings & Tools menu, and dashboard shutdown should behave accurately")
def then_verify_desktop_callbacks(context: dict[str, Any]) -> None:
    assert context["title_after_idx1"] == UseCaseDestination.COMPACT_NOTEBOOK.value
    controls = context["controls"]
    assert any(isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextField) for c in controls)
    for ctrl in controls:
        for attr in ("value", "label", "content"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str):
                assert "View:" not in val
    assert context["title_after_invalid"] == UseCaseDestination.ADD_SYNC_SOURCES.value
    assert context["url_before_disconnect"] is not None
    assert context["url_after_disconnect"] is None


# --- Scenario 8 ---


@scenario(
    FEATURE_FILE,
    "Mobile Flet UI layout builds navigation bar and routing callbacks",
)
def test_flet_ui_layout_mobile_and_callbacks() -> None:
    """Scenario: Mobile Flet UI layout and callbacks."""


@given("a MOBILE NotebookBridgeUniversalApp mounted on a real Flet Session")
def given_mobile_app_mounted(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(
        form_factor="MOBILE", config_store=_seeded_config_store(tmp_path)
    )
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when("exercising mobile navigation bar callbacks with valid and invalid indices")
def when_exercising_mobile_callbacks(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    sess: Session = context["sess"]
    page: ft.Page = context["page"]

    assert sess.get_page_patch() is not None
    assert isinstance(page.navigation_bar, ft.NavigationBar)
    context["dest_count"] = len(page.navigation_bar.destinations)

    assert callable(page.navigation_bar.on_change)
    on_nav_change = cast("Callable[[ft.Event[Any]], Any]", page.navigation_bar.on_change)
    page.navigation_bar.selected_index = 2
    on_nav_change(ft.Event(name="change", control=page.navigation_bar, data="2"))
    context["title_after_idx1"] = app.get_active_view_title()

    on_nav_change(ft.Event(name="change", control=ft.Container(), data="invalid"))
    context["title_after_invalid"] = app.get_active_view_title()


@then("the navigation bar should route between workspaces and fall back cleanly")
def then_verify_mobile_callbacks(context: dict[str, Any]) -> None:
    assert context["dest_count"] == 5
    assert context["title_after_idx1"] == UseCaseDestination.COMPACT_NOTEBOOK.value
    assert context["title_after_invalid"] == UseCaseDestination.ADD_SYNC_SOURCES.value


# --- Scenario 9 ---


@scenario(
    FEATURE_FILE,
    "Source preview dialog opens via show_dialog and dismisses via pop_dialog",
)
def test_preview_dialog_uses_show_and_pop_dialog() -> None:
    """Scenario: Preview dialog show_dialog and pop_dialog."""


@given(
    "a DESKTOP NotebookBridgeUniversalApp with a mock candidate source mounted on a real "
    "Flet Session"
)
def given_app_with_mock_candidate_mounted(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.populate_mock_candidate_sources(1)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(UseCaseDestination.UPDATE_NOTEBOOK.value, force=True)
    assert sess.get_page_patch() is not None
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when("clicking Preview Source Content and then clicking the dialog Close action")
def when_clicking_preview_and_close(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]

    app._show_preview_dialog({"title": "Candidate Source 1", "content_preview": "Sample content"})  # noqa: SLF001
    first_dlg = page.pop_dialog()
    context["first_dlg"] = first_dlg

    assert isinstance(first_dlg, ft.AlertDialog)
    app._show_preview_dialog({"title": "Candidate Source 1", "content_preview": "Sample content"})  # noqa: SLF001
    second_dlg = app._dialog_stack[-1]  # noqa: SLF001
    close_btn = second_dlg.actions[0]
    assert isinstance(close_btn, ft.TextButton)
    assert callable(close_btn.on_click)
    on_close_click = cast("Callable[[ft.Event[ft.TextButton]], Any]", close_btn.on_click)
    on_close_click(ft.Event(name="click", control=close_btn))
    context["popped_after_close"] = page.pop_dialog()


@then("AlertDialog should open with the source title and dismiss cleanly via pop_dialog")
def then_verify_preview_dialog_lifecycle(context: dict[str, Any]) -> None:
    first_dlg = context["first_dlg"]
    assert isinstance(first_dlg, ft.AlertDialog)
    assert isinstance(first_dlg.title, ft.Text)
    assert first_dlg.title.value == "Candidate Source 1"
    assert context["popped_after_close"] is None


# --- Scenario 10 ---


@scenario(
    FEATURE_FILE,
    "Active view transitions update mounted layout and preserve state",
)
def test_active_view_transitions_update_layout() -> None:
    """Scenario: Active view transitions update layout containers and titles."""


@when("navigating across use case views and Settings & Tools sections")
def when_navigating_view_transitions(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]

    transitions: list[tuple[str, str | None]] = []
    for view, sec in [
        (UseCaseDestination.UPDATE_NOTEBOOK.value, None),
        (UseCaseDestination.COMPACT_NOTEBOOK.value, None),
        (UseCaseDestination.MERGE_NOTEBOOKS.value, None),
        (UseCaseDestination.SETTINGS_TOOLS.value, "setup"),
        (UseCaseDestination.SETTINGS_TOOLS.value, "activity"),
        (UseCaseDestination.SETTINGS_TOOLS.value, "diagnostics"),
    ]:
        app.navigate_to_view(view, sec, force=True)
        transitions.append((app.get_active_view_title(), getattr(app, "_active_section", None)))

    context["transitions"] = transitions
    context["final_controls"] = _walk_controls(page)


@then("active view transitions should update layout containers and active view titles accurately")
def then_verify_view_transitions(context: dict[str, Any]) -> None:
    assert context["transitions"] == [
        ("Add & Sync Sources", None),
        ("Compact a Notebook", None),
        ("Merge Notebooks", None),
        ("Settings & Tools", "setup"),
        ("Settings & Tools", "activity"),
        ("Settings & Tools", "diagnostics"),
    ]
    controls = context["final_controls"]
    assert any(isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextField) for c in controls)


# --- Scenario 11 ---


@scenario(
    FEATURE_FILE,
    "run_universal_app dispatches desktop, browser, and web app views accurately",
)
def test_run_universal_app_dispatcher() -> None:
    """Scenario: run_universal_app view dispatcher."""


@given("a patched flet.app.run dispatcher and FLET_FORCE_WEB_SERVER environment control")
def given_patched_flet_dispatcher(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLET_FORCE_WEB_SERVER", "0")
    context["monkeypatch"] = monkeypatch
    context["observed_env"] = []


@when("invoking run_universal_app across desktop, web browser, and FLET_APP_WEB modes")
def when_invoking_run_universal_app_modes(context: dict[str, Any]) -> None:
    observed_env: list[str | None] = context["observed_env"]
    monkeypatch: pytest.MonkeyPatch = context["monkeypatch"]

    def _fake_flet_run(*_args: Any, **_kwargs: Any) -> None:
        observed_env.append(os.environ.get("FLET_FORCE_WEB_SERVER"))

    calls: list[dict[str, Any]] = []
    with patch("flet.app.run", side_effect=_fake_flet_run) as mock_flet_run:
        run_universal_app(desktop=True, force_desktop=True)
        calls.append(
            {"count": mock_flet_run.call_count, "kwargs": dict(mock_flet_run.call_args.kwargs)}
        )

        run_universal_app(desktop=False, force_desktop=True)
        calls.append(
            {"count": mock_flet_run.call_count, "kwargs": dict(mock_flet_run.call_args.kwargs)}
        )

        run_universal_app(web=True, host="127.0.0.2", port=8550, open_browser=True)
        calls.append(
            {"count": mock_flet_run.call_count, "kwargs": dict(mock_flet_run.call_args.kwargs)}
        )
        context["env_after_web_browser"] = observed_env[-1]

        run_universal_app(web=True, host="127.0.0.1", port=9000, open_browser=False)
        calls.append(
            {"count": mock_flet_run.call_count, "kwargs": dict(mock_flet_run.call_args.kwargs)}
        )
        context["env_after_web_app"] = observed_env[-1]
        context["restored_env_0"] = os.environ.get("FLET_FORCE_WEB_SERVER")

        monkeypatch.delenv("FLET_FORCE_WEB_SERVER", raising=False)
        run_universal_app(web=True, host="127.0.0.1", port=9001, open_browser=False)
        context["env_after_unset"] = observed_env[-1]
        context["env_still_absent"] = "FLET_FORCE_WEB_SERVER" not in os.environ

    context["calls"] = calls


@then("flet.app.run should receive matching AppView, host, port, and restore FLET_FORCE_WEB_SERVER")
def then_verify_run_universal_app_modes(context: dict[str, Any]) -> None:
    calls = context["calls"]
    assert calls[0]["count"] == 1
    assert calls[0]["kwargs"].get("view") == ft.AppView.FLET_APP
    assert calls[1]["count"] == 2
    assert calls[1]["kwargs"].get("view") == ft.AppView.FLET_APP
    assert calls[2]["count"] == 3
    assert calls[2]["kwargs"]["view"] == ft.AppView.WEB_BROWSER
    assert calls[2]["kwargs"]["host"] == "127.0.0.2"
    assert calls[2]["kwargs"]["port"] == 8550
    assert context["env_after_web_browser"] == "0"
    assert calls[3]["count"] == 4
    assert calls[3]["kwargs"]["view"] == ft.AppView.FLET_APP_WEB
    assert calls[3]["kwargs"]["host"] == "127.0.0.1"
    assert calls[3]["kwargs"]["port"] == 9000
    assert context["env_after_web_app"] == "1"
    assert context["restored_env_0"] == "0"
    assert context["env_after_unset"] == "1"
    assert context["env_still_absent"] is True


# --- Scenario 12 ---


@scenario(
    FEATURE_FILE,
    "load_candidate_sources_from_path respects update_ui flag and typed candidates are marked mock",
)
def test_load_candidate_sources_update_ui_false_and_typed_is_mock() -> None:
    """Scenario: load_candidate_sources_from_path update_ui and typed mock flag."""


@given("a mounted DESKTOP NotebookBridgeUniversalApp with a local text source directory")
def given_mounted_app_with_local_source_dir(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None

    sample_file = tmp_path / "notes.txt"
    sample_file.write_text("Real local source text content", encoding="utf-8")

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["tmp_path"] = tmp_path


@when(
    "loading candidate sources with update_ui False, missing paths, update_ui True, "
    "and populate_typed_candidate_sources"
)
def when_loading_candidate_sources_variants(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    tmp_path: Path = context["tmp_path"]

    ui_updates: list[str] = []
    with patch.object(app, "_update_ui", side_effect=lambda: ui_updates.append("updated")):
        app.load_candidate_sources_from_path(str(tmp_path), update_ui=False)
        context["ui_after_first"] = list(ui_updates)
        context["count_after_first"] = len(app.get_candidate_sources())
        context["first_is_mock"] = app.get_candidate_sources()[0]["is_mock"]

        app.load_candidate_sources_from_path(str(tmp_path / "missing_dir"), update_ui=False)
        context["ui_after_missing"] = list(ui_updates)
        context["count_after_missing"] = len(app.get_candidate_sources())
        context["all_non_mock_after_missing"] = all(
            item.get("is_mock") is False for item in app.get_candidate_sources()
        )
        context["last_error_after_missing"] = app.workspace_state.last_error

        app.load_candidate_sources_from_path(str(tmp_path), update_ui=True)
        context["ui_after_true"] = list(ui_updates)

    app.populate_typed_candidate_sources()
    context["typed_sources"] = app.get_candidate_sources()


@then(
    "non-mock sources, error state, UI update counts, and typed mock flags should match "
    "expectations"
)
def then_verify_candidate_sources_variants(context: dict[str, Any]) -> None:
    assert context["ui_after_first"] == []
    assert context["count_after_first"] == 1
    assert context["first_is_mock"] is False
    assert context["ui_after_missing"] == []
    assert context["count_after_missing"] == 1
    assert context["all_non_mock_after_missing"] is True
    assert context["last_error_after_missing"] is not None
    assert context["ui_after_true"] == ["updated"]
    typed_sources = context["typed_sources"]
    assert len(typed_sources) == 4
    assert all(item.get("is_mock") is True for item in typed_sources)


# --- Scenario 13 ---


@scenario(
    FEATURE_FILE,
    "Real non-mock ingestion delegates to PipelineCoordinator and persists state.json",
)
def test_real_non_mock_ingestion_delegates_to_coordinator() -> None:
    """Scenario: Real non-mock ingestion delegates to coordinator."""


@given(
    "a headless DESKTOP NotebookBridgeUniversalApp configured for Obsidian with a real "
    "selected file"
)
def given_headless_obsidian_app_with_file(context: dict[str, Any], tmp_path: Path) -> None:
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
    context["app"] = app


@when("executing execute_ingestion_job_async")
def when_executing_ingestion_job_async(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.execute_ingestion_job_async()


@then(
    'job progress should reach 100, status should be "Ingestion complete", and state.json '
    "should exist"
)
def then_verify_real_ingestion_state_persisted(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_job_progress() == 100
    assert app.get_stage_status_label() == "Ingestion complete"
    assert (app.workspace_state.state_dir / "state.json").exists()


# --- Scenario 14 (Refs #18) ---


@scenario(
    FEATURE_FILE,
    "Source preview dialog displays full extracted content over 280-char summary",
)
def test_universal_preview_dialog_displays_full_content() -> None:
    """Regression test for Issue #18: _show_preview_dialog renders full content, not [:280]."""


@given(
    "a DESKTOP NotebookBridgeUniversalApp with a multi-paragraph candidate source "
    "mounted on a real Flet Session"
)
def given_app_with_long_candidate_mounted(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None
    full_content = (
        "## Page 1\n\nCreate your own lament.\n\n"
        + ("Detailed paragraph content preserved after extraction. " * 20)
        + "\n\nTAIL_MARKER_PRESERVED"
    )
    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["full_content"] = full_content
    context["candidate"] = {
        "title": "HowToLament_Printable_FNL",
        "content": full_content,
        "content_preview": " ".join(full_content.split())[:280],
    }


@when("opening the universal source preview dialog for that candidate")
def when_opening_universal_preview_dialog(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    app._show_preview_dialog(context["candidate"])  # noqa: SLF001
    context["preview_dlg"] = page.pop_dialog()


@then(
    "the AlertDialog displays the full scrollable content rather than the 280-char content_preview"
)
def then_universal_preview_displays_full_content(context: dict[str, Any]) -> None:
    dlg = context["preview_dlg"]
    assert isinstance(dlg, ft.AlertDialog)

    texts: list[str] = []
    scrollable_found = False

    def _walk(ctrl: Any) -> None:
        nonlocal scrollable_found
        if isinstance(ctrl, ft.Column) and ctrl.scroll is not None:
            scrollable_found = True
        if isinstance(ctrl, ft.Text) and isinstance(ctrl.value, str):
            texts.append(ctrl.value)
        inner = getattr(ctrl, "content", None)
        if inner is not None and not isinstance(inner, str):
            _walk(inner)
        for child in getattr(ctrl, "controls", []) or []:
            _walk(child)

    _walk(dlg.content)
    combined = "\n".join(texts)
    assert "TAIL_MARKER_PRESERVED" in combined
    assert len(combined) > 280
    assert scrollable_found is True
