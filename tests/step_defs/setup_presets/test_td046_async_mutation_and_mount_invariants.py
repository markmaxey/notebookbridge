"""Step definitions for td046_async_mutation_and_mount_invariants.feature."""

# ruff: noqa: SLF001

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.compact_notebook import (
    CompactionTargetMode,
    CompactNotebookView,
)
from notebookbridge.gui.views.source_library import SourceLibraryView

scenarios("../../features/setup_presets/td046_async_mutation_and_mount_invariants.feature")


class _DeferredCoordinator(PipelineCoordinator):
    """Coordinator capturing background task callbacks so tests inspect in-flight UI state."""

    def __init__(self) -> None:
        super().__init__()
        self.pending: list[tuple[Any, Any, Any]] = []

    def run_background_task(  # type: ignore[override]
        self,
        fn: Any,
        *args: Any,
        page: Any = None,  # noqa: ARG002
        on_complete: Any = None,
        on_error: Any = None,
        **kwargs: Any,
    ) -> Any:
        self.pending.append((lambda: fn(*args, **kwargs), on_complete, on_error))
        return None


class _UnextractableCompactView(CompactNotebookView):
    """Subclass exposing canned unextractable sources without mocking filesystem/network."""

    def get_unextractable_sources(self, notebook_name: str) -> list[str]:
        if notebook_name == "Alpha Notebook":
            return ["scanned_legacy.pdf"]
        return []


def _make_app(
    tmp_path: Path,
    *,
    coordinator: Any,
    live_notebooks: list[dict[str, str]] | None = None,
    active_notebook: str = "",
) -> SimpleNamespace:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    cfg = SimpleNamespace(
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(tmp_path / "downloads"),
        default_notebook=active_notebook or "Default",
        target_backend="localrag",
        target_endpoint="http://localhost:8000",
        target_api_key="",
        obsidian_vault_dir="",
    )
    ws_state = GuiWorkspaceState(
        live_notebooks=live_notebooks or [],
        active_notebook=active_notebook,
    )
    return SimpleNamespace(
        workspace_state=ws_state,
        coordinator=coordinator,
        config_store=SimpleNamespace(load=lambda: cfg, save=lambda _c: None),
        _page=None,
        form_factor="DESKTOP",
    )


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("a CompactNotebookView with a deferred background coordinator")
def given_compact_deferred(ctx: dict[str, Any], tmp_path: Path) -> None:
    coord = _DeferredCoordinator()
    app = _make_app(
        tmp_path,
        coordinator=coord,
        live_notebooks=[{"title": "Research Notes", "source_count": "5"}],
    )
    ctx["coord"] = coord
    ctx["view"] = CompactNotebookView(app)


@when("confirm compaction is clicked while the task is still in flight")
def when_confirm_compact_in_flight(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_confirm_compact_clicked()


@then("execute, confirm, cancel preview, and refresh buttons should all be disabled")
def then_compact_buttons_locked(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    assert view.is_compacting is True
    assert view.execute_button.disabled is True
    assert view.confirm_compact_button.disabled is True
    assert view.cancel_preview_button.disabled is True
    assert view.refresh_button.disabled is True


@when("the in-flight compaction task completes with an error")
def when_compact_errors(ctx: dict[str, Any]) -> None:
    _fn, _on_complete, on_error = ctx["coord"].pending.pop()
    on_error(RuntimeError("Simulated remote failure"))


@then("execute, cancel preview, and refresh buttons should be unlocked again")
def then_compact_buttons_unlocked(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    assert view.is_compacting is False
    assert view.execute_button.disabled is False
    assert view.cancel_preview_button.disabled is False
    assert view.refresh_button.disabled is False


@given("a SourceLibraryView with a deferred background coordinator")
def given_library_deferred(ctx: dict[str, Any], tmp_path: Path) -> None:
    coord = _DeferredCoordinator()
    app = _make_app(tmp_path, coordinator=coord)
    view = SourceLibraryView(app)
    sync_coord = MagicMock()
    sync_coord.reconcile_pending_deletes.return_value = 0
    view._resolve_sync_coordinator = lambda st_dir: sync_coord  # noqa: ARG005  # type: ignore[method-assign]
    view._resolve_target_provider = MagicMock  # type: ignore[method-assign]
    ctx["coord"] = coord
    ctx["view"] = view


@when("Reconcile is clicked while the task is still in flight")
def when_reconcile_in_flight(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_reconcile_clicked()


@then("add, remove, delete, and reconcile buttons should all be disabled")
def then_library_buttons_locked(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._is_mutating is True
    assert view._add_to_notebooks_btn.disabled is True
    assert view._remove_from_notebook_btn.disabled is True
    assert view._delete_locally_btn.disabled is True
    assert view._reconcile_btn.disabled is True


@when("the in-flight reconcile task completes")
def when_reconcile_completes(ctx: dict[str, Any]) -> None:
    _fn, on_complete, _on_error = ctx["coord"].pending.pop()
    on_complete(0)


@then("reconcile should be enabled again")
def then_reconcile_unlocked(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._is_mutating is False
    assert view._reconcile_btn.disabled is False


@given(parsers.parse('a CompactNotebookView with live notebook "{title}"'))
def given_compact_live_nb(ctx: dict[str, Any], tmp_path: Path, title: str) -> None:
    app = _make_app(
        tmp_path,
        coordinator=_DeferredCoordinator(),
        live_notebooks=[{"title": title, "source_count": "3"}],
    )
    ctx["view"] = CompactNotebookView(app)


@when(parsers.parse('the user enters "{candidate}" in create-new mode'))
def when_enter_collision_name(ctx: dict[str, Any], candidate: str) -> None:
    view: CompactNotebookView = ctx["view"]
    view.target_mode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
    view.new_notebook_name_field.value = candidate
    view._sync_target_name_collision()


@then("the target name collision banner should be visible and confirm_compact_button disabled")
def then_collision_blocked(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    assert view.target_name_collision_banner.visible is True
    assert view.confirm_compact_button.disabled is True


@when("the target mode switches to replace in place")
def when_switch_replace_in_place(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    view.target_mode = CompactionTargetMode.REPLACE_IN_PLACE
    view.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
    view._sync_target_name_collision()


@then("the target name collision banner should be hidden and confirm_compact_button enabled")
def then_collision_cleared(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    assert view.target_name_collision_banner.visible is False
    assert view.confirm_compact_button.disabled is False


@given(
    parsers.parse(
        'a CompactNotebookView subclass whose unextractable map reports a PDF for "{title}"'
    )
)
def given_unextractable_subclass(ctx: dict[str, Any], title: str) -> None:
    ctx["nb_title"] = title


@when(parsers.parse('it mounts with live notebook "{title}" and no pre-set active_notebook'))
def when_mount_default_nb(ctx: dict[str, Any], tmp_path: Path, title: str) -> None:
    app = _make_app(
        tmp_path,
        coordinator=_DeferredCoordinator(),
        live_notebooks=[{"title": title, "source_count": "2"}],
        active_notebook="",
    )
    ctx["view"] = _UnextractableCompactView(app)


@when(
    parsers.parse(
        'it mounts with live notebook "{title}" and active_notebook already set to "{active}"'
    )
)
def when_mount_active_nb(ctx: dict[str, Any], tmp_path: Path, title: str, active: str) -> None:
    app = _make_app(
        tmp_path,
        coordinator=_DeferredCoordinator(),
        live_notebooks=[{"title": title, "source_count": "2"}],
        active_notebook=active,
    )
    ctx["view"] = _UnextractableCompactView(app)


@then("the unextractable warning banner should be visible immediately on mount")
def then_unextractable_visible(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    assert view.unextractable_warning_container.visible is True
    assert len(view.unextractable_warning_column.controls) >= 1
