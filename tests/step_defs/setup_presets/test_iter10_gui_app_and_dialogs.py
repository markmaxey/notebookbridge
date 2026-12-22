"""BDD step definitions for iteration 10 GUI app, dialog, and pipeline fixes."""
# ruff: noqa: SLF001

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import SourceLibraryEntry

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/setup_presets/iter10_gui_app_and_dialogs.feature"


@scenario(
    FEATURE_FILE,
    "Registering a page service calls ServiceRegistry.register_service without duplicates",
)
def test_register_page_service_registry_dedup() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Registering a page service falls back to page._services when page.services is absent",
)
def test_register_page_service_internal_registry() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Registering a page service appends to a list-backed services container without duplicates",
)
def test_register_page_service_list_dedup() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Remove dialog handles empty target_notebooks without zero-count wording",
)
def test_remove_dialog_empty_targets() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Remove dialog handles single and multiple linked notebooks cleanly",
)
def test_remove_dialog_single_and_multiple_targets() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Repeated ledger read failures during table rendering aggregate into one status update",
)
def test_render_table_rows_aggregates_ledger_errors() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Forwarded remote events do not treat boolean progress values as integers",
)
def test_forward_remote_events_ignores_bool_progress() -> None:
    pass


class _FakeServiceRegistry:
    def __init__(self) -> None:
        self._services: list[Any] = []
        self.register_calls: list[Any] = []

    def register_service(self, service: Any) -> None:
        self.register_calls.append(service)
        self._services.append(service)


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _make_app() -> NotebookBridgeUniversalApp:
    return NotebookBridgeUniversalApp(
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
    )


@given("a universal app attached to a page with a ServiceRegistry on services")
def given_app_with_service_registry(ctx: dict[str, Any]) -> None:
    registry = _FakeServiceRegistry()
    app = _make_app()
    app._page = SimpleNamespace(services=registry)  # type: ignore[assignment]
    ctx["app"] = app
    ctx["registry"] = registry


@given("a universal app attached to a page with a ServiceRegistry only on _services")
def given_app_with_internal_registry(ctx: dict[str, Any]) -> None:
    registry = _FakeServiceRegistry()
    app = _make_app()
    app._page = SimpleNamespace(_services=registry)  # type: ignore[assignment]
    ctx["app"] = app
    ctx["registry"] = registry


@given("a universal app attached to a page with a list services container")
def given_app_with_list_services(ctx: dict[str, Any]) -> None:
    services: list[Any] = []
    app = _make_app()
    app._page = SimpleNamespace(services=services)  # type: ignore[assignment]
    ctx["app"] = app
    ctx["services"] = services


@when("a clipboard service is registered twice on the page")
def when_register_twice(ctx: dict[str, Any]) -> None:
    svc = ft.Clipboard()
    ctx["service"] = svc
    ctx["app"]._register_page_service(svc)
    ctx["app"]._register_page_service(svc)


@when("a clipboard service is registered on the page")
def when_register_once(ctx: dict[str, Any]) -> None:
    svc = ft.Clipboard()
    ctx["service"] = svc
    ctx["app"]._register_page_service(svc)


@then("the ServiceRegistry receives the service exactly once via register_service")
def then_registry_has_one(ctx: dict[str, Any]) -> None:
    registry: _FakeServiceRegistry = ctx["registry"]
    assert registry.register_calls == [ctx["service"]]
    assert registry._services == [ctx["service"]]


@then("the internal ServiceRegistry receives the service via register_service")
def then_internal_registry_has_service(ctx: dict[str, Any]) -> None:
    registry: _FakeServiceRegistry = ctx["registry"]
    assert registry.register_calls == [ctx["service"]]


@then("the list services container holds the service exactly once")
def then_list_has_one(ctx: dict[str, Any]) -> None:
    assert ctx["services"] == [ctx["service"]]


def _make_entry(idx: int, tmp_path: Path) -> SourceLibraryEntry:
    return SourceLibraryEntry(
        source_id=f"src-{idx}",
        title=f"Source {idx}",
        path=tmp_path / f"src_{idx}.md",
        content_hash=f"hash-{idx}",
        logical_hash=f"logical-{idx}",
        original_timestamp="2026-12-21T00:00:00Z",
        processed_timestamp="2026-12-21T00:00:00Z",
        original_source_location=f"file:///src_{idx}.md",
        original_content_type="text/markdown",
        author="tester",
        tags=(),
        linked_notebooks=("cached-nb",),
        word_count=10 * idx,
    )


@given("a source library view with selected unlinked sources")
def given_source_library_view(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = SimpleNamespace(
        _page=None,
        config_store=None,
        workspace_state=SimpleNamespace(workspace_dir=tmp_path, state_dir=tmp_path),
    )
    view = SourceLibraryView(app)
    entry = _make_entry(1, tmp_path)
    ctx["view"] = view
    ctx["entry"] = entry
    ctx["tmp_path"] = tmp_path


@when("the remove dialog is created with an empty target_notebooks mapping")
def when_create_empty_remove_dialog(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    tmp_path: Path = ctx["tmp_path"]
    ctx["dialog"] = view.create_remove_dialog(
        {},
        selected=[ctx["entry"]],
        ws_dir=tmp_path,
        st_dir=tmp_path,
    )


@then('the dialog title avoids "0 Linked Notebooks" and disables Confirm Removal')
def then_empty_dialog_wording(ctx: dict[str, Any]) -> None:
    dlg: ft.AlertDialog = ctx["dialog"]
    assert isinstance(dlg.title, ft.Text)
    assert "0 Linked Notebooks" not in str(dlg.title.value)
    assert dlg.title.value == "No Linked Notebooks to Remove From"
    confirm_btn = next(a for a in (dlg.actions or []) if isinstance(a, ft.FilledButton))
    assert confirm_btn.disabled is True


@when("the remove dialog is created for 1 notebook and for 2 notebooks")
def when_create_single_and_plural_dialogs(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    tmp_path: Path = ctx["tmp_path"]
    entry: SourceLibraryEntry = ctx["entry"]
    ctx["single_dlg"] = view.create_remove_dialog(
        {"alpha": [entry]},
        selected=[entry],
        ws_dir=tmp_path,
        st_dir=tmp_path,
    )
    ctx["plural_dlg"] = view.create_remove_dialog(
        {"alpha": [entry], "beta": [entry]},
        selected=[entry],
        ws_dir=tmp_path,
        st_dir=tmp_path,
    )


@then("the singular dialog targets that notebook and the plural dialog lists both notebooks")
def then_single_and_plural_dialogs(ctx: dict[str, Any]) -> None:
    single: ft.AlertDialog = ctx["single_dlg"]
    plural: ft.AlertDialog = ctx["plural_dlg"]
    assert isinstance(single.title, ft.Text)
    assert single.title.value == "Remove from 'alpha'?"
    single_confirm = next(a for a in (single.actions or []) if isinstance(a, ft.FilledButton))
    assert not single_confirm.disabled
    assert isinstance(plural.title, ft.Text)
    assert plural.title.value == "Remove from 2 Linked Notebooks?"
    plural_confirm = next(a for a in (plural.actions or []) if isinstance(a, ft.FilledButton))
    assert not plural_confirm.disabled


@given("a source library view with 3 entries and a failing sync ledger reader")
def given_view_with_failing_ledger(ctx: dict[str, Any], tmp_path: Path) -> None:
    class _FailingCfgStore:
        def load(self) -> Any:
            return SimpleNamespace(workspace_dir=str(tmp_path), state_dir=str(tmp_path))

    app = SimpleNamespace(
        _page=None,
        config_store=_FailingCfgStore(),
        workspace_state=SimpleNamespace(workspace_dir=tmp_path, state_dir=tmp_path),
    )
    view = SourceLibraryView(app)
    entries = [_make_entry(i, tmp_path) for i in (1, 2, 3)]
    view._entries = entries
    view._filtered_entries = entries
    status_updates: list[str] = []

    def _capture_update(ctrl: Any) -> None:
        if ctrl is view._status_text:
            status_updates.append(str(view._status_text.value))

    view._apply_mounted_update = _capture_update  # type: ignore[method-assign]
    ctx["view"] = view
    ctx["status_updates"] = status_updates


@when("the table rows are rendered")
def when_render_table_rows(ctx: dict[str, Any]) -> None:
    with patch(
        "notebookbridge.gui.views.source_library.SyncLedgerService",
        side_effect=RuntimeError("corrupt ledger"),
    ):
        ctx["view"]._render_table_rows()


@then("the status text reports the aggregated failure for 3 sources in a single update")
def then_aggregated_ledger_warning(ctx: dict[str, Any]) -> None:
    updates: list[str] = ctx["status_updates"]
    assert len(updates) == 1
    assert "3 sources" in updates[0]
    assert "corrupt ledger" in updates[0]


@given("a pipeline coordinator forwarding remote events with a boolean progress payload")
def given_coordinator_with_bool_progress(ctx: dict[str, Any]) -> None:
    ctx["coordinator"] = PipelineCoordinator()


@when("remote events are fetched and forwarded")
def when_forward_remote_events(ctx: dict[str, Any]) -> None:
    fake_resp = SimpleNamespace(
        status_code=200,
        json=lambda: [
            {
                "event_type": "pipeline_progress",
                "timestamp": "2026-12-21T00:00:00Z",
                "payload": {"progress": True, "stage": "Boolean stage"},
            }
        ],
    )
    with patch("notebookbridge.gui.pipeline.httpx.get", return_value=fake_resp):
        ctx["coordinator"]._forward_remote_events("http://127.0.0.1:9999", min_progress=10)


@then("the event retains type pipeline_progress with its boolean progress intact")
def then_bool_progress_intact(ctx: dict[str, Any]) -> None:
    events = ctx["coordinator"].event_hub.get_recent_events(limit=10)
    assert len(events) == 1
    assert events[0].event_type == "pipeline_progress"
    assert events[0].payload["progress"] is True
