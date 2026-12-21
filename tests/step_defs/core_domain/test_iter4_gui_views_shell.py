"""Step definitions for Iteration 4 GUI shell and views bug fixes."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from pathlib import Path

import flet as ft
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.settings_tools import SettingsToolsView

FEATURE_FILE = "../../features/core_domain/iter4_gui_views_shell.feature"


@scenario(
    FEATURE_FILE,
    'Dashboard retry handler returning None does not mark source as synced with literal "None"',
)
def test_dashboard_retry_none_not_synced() -> None:
    """Verify None returned by retry handler records failure instead of notebooklm_id='None'."""


@scenario(
    FEATURE_FILE,
    "CompactNotebookView preserves cached live notebooks when refresh fails",
)
def test_compact_notebook_preserves_inventory_on_refresh_error() -> None:
    """Verify refresh failure does not wipe cached live_notebooks."""


@scenario(
    FEATURE_FILE,
    "SettingsToolsView gh issue submit uses UTF-8 encoding with replacement and timeout",
)
def test_settings_gh_submit_uses_utf8_and_timeout() -> None:
    """Verify gh CLI subprocess call sets encoding='utf-8', errors='replace', and timeout."""


class _Ctx:
    def __init__(self) -> None:
        self.dashboard: SourceInspectorDashboard | None = None
        self.retry_result: bool | None = None
        self.compact_view: CompactNotebookView | None = None
        self.settings_view: SettingsToolsView | None = None
        self.subprocess_kwargs: dict[str, Any] = {}


def _make_stub_app(workspace_dir: Path) -> MagicMock:
    app = MagicMock()
    app.form_factor = "DESKTOP"
    app._page = None  # noqa: SLF001
    app._target_gateway = None  # noqa: SLF001
    app._target_provider = None  # noqa: SLF001
    app.workspace_state = GuiWorkspaceState(state_dir=workspace_dir / "state")
    cfg = MagicMock()
    cfg.workspace_dir = str(workspace_dir)
    cfg.state_dir = str(workspace_dir / "state")
    cfg.downloads_dir = str(workspace_dir / "downloads")
    cfg.theme_mode = "system"
    cfg.target_endpoint = ""
    cfg.obsidian_vault_dir = ""
    cfg.primary_email = ""
    cfg.secondary_email = ""
    cfg.profile_name = ""
    cfg.auto_export_obsidian = False
    cfg.cloud_backup_enabled = False
    cfg.max_words_per_bundle = 100000
    app.config_store = MagicMock()
    app.config_store.load.return_value = cfg
    app.coordinator = None
    return app


@given('a SourceInspectorDashboard with a pending source "src-alpha"', target_fixture="ctx")
def given_dashboard_with_pending() -> _Ctx:
    ctx = _Ctx()
    state = IngestionState()
    state.register_source(
        source_id="src-alpha",
        content_hash=ContentHash.from_payload("hello"),
        notebooklm_id="pending",
    )
    ctx.dashboard = SourceInspectorDashboard(state=state)
    return ctx


@given('a retry handler that returns None for "src-alpha"')
def given_retry_returns_none(ctx: _Ctx) -> None:
    assert ctx.dashboard is not None
    ctx.dashboard._retry_handler = lambda _sid: None  # type: ignore[assignment,return-value]  # noqa: SLF001


@when('I retry syncing "src-alpha"')
def when_retry_sync(ctx: _Ctx) -> None:
    assert ctx.dashboard is not None
    ctx.retry_result = ctx.dashboard.retry_sync_entry("src-alpha")


@then("the retry attempt reports failure")
def then_retry_failed(ctx: _Ctx) -> None:
    assert ctx.retry_result is False


@then('"src-alpha" remains unsynced with no remote ID')
def then_source_unsynced(ctx: _Ctx) -> None:
    assert ctx.dashboard is not None
    details = ctx.dashboard.get_source_details("src-alpha")
    assert details["is_synced"] is False
    assert details["notebooklm_source_id"] is None


@then('the latest sync history event for "src-alpha" has status "FAILED"')
def then_latest_history_failed(ctx: _Ctx) -> None:
    assert ctx.dashboard is not None
    events = [e for e in ctx.dashboard.get_sync_history() if e["source_id"] == "src-alpha"]
    assert events
    assert events[-1]["status"] == "FAILED"
    assert events[-1]["notebooklm_id"] is None


@given(
    'a CompactNotebookView with cached live notebooks "Research" and "Notes"',
    target_fixture="ctx",
)
def given_compact_view_cached(tmp_path: Path) -> _Ctx:
    ctx = _Ctx()
    app = _make_stub_app(tmp_path)
    app.workspace_state.live_notebooks = [
        {"id": "nb-1", "title": "Research", "source_count": "3"},
        {"id": "nb-2", "title": "Notes", "source_count": "2"},
    ]
    ctx.compact_view = CompactNotebookView(app)
    return ctx


@given('a target gateway whose list_notebooks raises "network timeout"')
def given_gateway_raises(ctx: _Ctx) -> None:
    assert ctx.compact_view is not None
    gw = MagicMock()
    gw.list_notebooks.side_effect = RuntimeError("network timeout")
    ctx.compact_view.app._target_gateway = gw  # noqa: SLF001


@when("I refresh live notebooks")
def when_refresh_live_notebooks(ctx: _Ctx) -> None:
    assert ctx.compact_view is not None
    ctx.compact_view.refresh_live_notebooks(update_ui=True)


@then('the cached live notebooks "Research" and "Notes" are preserved')
def then_cached_notebooks_preserved(ctx: _Ctx) -> None:
    assert ctx.compact_view is not None
    titles = [nb["title"] for nb in ctx.compact_view.state.live_notebooks]
    assert titles == ["Research", "Notes"]


@then("the status text reports the refresh error")
def then_status_reports_error(ctx: _Ctx) -> None:
    assert ctx.compact_view is not None
    assert "network timeout" in (ctx.compact_view.status_text.value or "").lower()


@given("a SettingsToolsView with a mocked subprocess runner", target_fixture="ctx")
def given_settings_view(tmp_path: Path) -> _Ctx:
    ctx = _Ctx()
    app = _make_stub_app(tmp_path)
    ctx.settings_view = SettingsToolsView(app)
    return ctx


@when("I submit a bug report via the gh CLI button with non-ASCII content")
def when_submit_gh_report(ctx: _Ctx, tmp_path: Path) -> None:
    assert ctx.settings_view is not None
    dlg = ft.AlertDialog(title=ft.Text("Bug"))
    zip_path = tmp_path / "diag.zip"
    btn = ctx.settings_view._build_gh_submit_button(dlg, zip_path, "Report with \u2014 dash")  # noqa: SLF001
    fake_proc = subprocess.CompletedProcess(args=["gh"], returncode=0, stdout="ok", stderr="")

    def _capture_run(*_args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        ctx.subprocess_kwargs = dict(kwargs)
        return fake_proc

    with patch("notebookbridge.gui.views.settings_tools.subprocess.run", side_effect=_capture_run):
        assert callable(btn.on_click)
        btn.on_click(None)  # type: ignore[arg-type]


@then("subprocess.run is called with UTF-8 encoding, replace errors, and a positive timeout")
def then_subprocess_utf8_and_timeout(ctx: _Ctx) -> None:
    assert ctx.subprocess_kwargs.get("encoding") == "utf-8"
    assert ctx.subprocess_kwargs.get("errors") == "replace"
    timeout = ctx.subprocess_kwargs.get("timeout")
    assert isinstance(timeout, int | float)
    assert timeout > 0
