"""BDD step definitions for Iteration 9 WS-5 GUI views hardening."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ContentLossBlockedError, StateError
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views import add_sync_wizard as wizard_mod
from notebookbridge.gui.views import compact_notebook as compact_mod
from notebookbridge.gui.views import merge_notebooks as merge_mod
from notebookbridge.gui.views import settings_tools as settings_mod
from notebookbridge.gui.views import source_library as library_mod
from notebookbridge.services.auth_sessions import ProviderKind
from notebookbridge.services.source_library import SourceLibraryEntry

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.gui.config import AppConfig

# ruff: noqa: SLF001, EM101, TRY003, FBT003

_FEATURE_FILE = "../../features/setup_presets/iter9_gui_views_hardening.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _make_entry(
    tmp_path: Path,
    source_id: str = "src1",
    title: str = "Doc 1",
) -> SourceLibraryEntry:
    p = tmp_path / f"{source_id}.md"
    p.write_text("# Doc 1\n\nHello world.", encoding="utf-8")
    return SourceLibraryEntry(
        source_id=source_id,
        title=title,
        path=p,
        content_hash="hash1",
        logical_hash="lhash1",
        original_timestamp="2026-01-01",
        processed_timestamp="2026-01-02",
        original_source_location="https://example.com",
        original_content_type="markdown",
        author="",
        tags=(),
        linked_notebooks=("nb1",),
        word_count=2,
    )


class _FailingConfigStore(AppConfigStore):
    def load(self) -> AppConfig:
        raise StateError("corrupt config.json")

    def save(self, config: AppConfig) -> Path:
        _ = config
        raise StateError("read-only config.json")


def _make_failing_config_store(tmp_path: Path | None = None) -> AppConfigStore:
    cfg_path = (tmp_path / "config.json") if tmp_path is not None else None
    return _FailingConfigStore(cfg_path)


def _make_inline_coordinator() -> Any:
    coord = MagicMock()

    def _run(fn: Any, *args: Any, on_complete: Any = None, on_error: Any = None, **_kw: Any) -> Any:
        try:
            res = fn(*args)
        except Exception as exc:  # noqa: BLE001
            if on_error is not None:
                on_error(exc)
            return None
        if on_complete is not None:
            on_complete(res)
        return res

    coord.run_background_task.side_effect = _run
    return coord


# --- Scenario 1: SourceLibraryView refresh ---


@scenario(_FEATURE_FILE, "SourceLibraryView refresh recovers when config load fails")
def test_sl_refresh_config_error() -> None:
    """Refresh resets _is_refreshing and progress bar when config_store.load fails."""


@given("a SourceLibraryView whose config_store load raises StateError")
def given_sl_failing_config(ctx: dict[str, Any]) -> None:
    app = SimpleNamespace(
        config_store=_make_failing_config_store(),
        coordinator=_make_inline_coordinator(),
        workspace_state=GuiWorkspaceState(),
        _page=None,
    )
    ctx["view"] = library_mod.SourceLibraryView(app)


@when("the user triggers refresh in SourceLibraryView")
def when_sl_refresh(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_refresh_clicked()


@then("SourceLibraryView is no longer refreshing and progress bar is reset to 0.0")
def then_sl_refresh_reset(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_refreshing is False
    assert view._progress_bar.value == 0.0
    assert view._progress_bar.visible is False


@then("SourceLibraryView records a user-facing error message")
def then_sl_records_error(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._status_text.value
    assert view.app.workspace_state.last_error is not None


# --- Scenario 2: SourceLibraryView reconcile ---


@scenario(_FEATURE_FILE, "SourceLibraryView reconcile recovers when config load fails")
def test_sl_reconcile_config_error() -> None:
    """Reconcile clears mutation lock when config_store.load fails."""


@when("the user triggers reconcile in SourceLibraryView")
def when_sl_reconcile(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_reconcile_clicked()


@then("SourceLibraryView mutation lock is cleared and buttons are synced")
def then_sl_reconcile_reset(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_mutating is False
    assert view._progress_bar.value == 0.0
    assert view._progress_bar.visible is False
    assert view._reconcile_btn.disabled is False


# --- Scenario 3: SourceLibraryView local deletion config error ---


@scenario(_FEATURE_FILE, "SourceLibraryView local deletion recovers when config load fails")
def test_sl_local_delete_config_error() -> None:
    """Local deletion clears mutation lock when config_store.load fails."""


@given("a SourceLibraryView with one selected entry and failing config_store")
def given_sl_selected_failing_cfg(ctx: dict[str, Any], tmp_path: Path) -> None:
    entry = _make_entry(tmp_path)
    app = SimpleNamespace(
        config_store=_make_failing_config_store(),
        coordinator=_make_inline_coordinator(),
        workspace_state=GuiWorkspaceState(),
        _page=None,
    )
    view = library_mod.SourceLibraryView(app)
    view.set_entries([entry])
    view.set_selected_entries([entry])
    ctx["view"] = view
    ctx["entry"] = entry


@when("the user executes local deletion in SourceLibraryView")
def when_sl_execute_local_delete(ctx: dict[str, Any]) -> None:
    ctx["view"]._execute_local_deletion([ctx["entry"]], False)


@then("SourceLibraryView mutation lock is cleared and progress bar is reset to 0.0")
def then_sl_mutation_reset(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_mutating is False
    assert view._progress_bar.value == 0.0
    assert view._progress_bar.visible is False


# --- Scenario 4: SourceLibraryView batch removal resolver failure ---


@scenario(
    _FEATURE_FILE,
    "SourceLibraryView batch removal recovers when coordinator resolver fails",
)
def test_sl_batch_removal_resolver_error() -> None:
    """Batch removal clears mutation lock when coordinator resolver raises."""


@given("a SourceLibraryView with a failing sync coordinator resolver")
def given_sl_failing_resolver(ctx: dict[str, Any], tmp_path: Path) -> None:
    entry = _make_entry(tmp_path)
    app = SimpleNamespace(
        config_store=None,
        coordinator=_make_inline_coordinator(),
        workspace_state=GuiWorkspaceState(),
        _page=None,
    )
    view = library_mod.SourceLibraryView(app)
    view.set_entries([entry])
    view.set_selected_entries([entry])

    def _boom(st_dir: Path) -> Any:
        _ = st_dir
        raise RuntimeError("resolver boom")

    view._resolve_sync_coordinator = _boom  # type: ignore[method-assign]
    ctx["view"] = view
    ctx["entry"] = entry
    ctx["ws_dir"] = tmp_path / "ws"
    ctx["st_dir"] = tmp_path / "st"


@when("the user executes batch notebook removal in SourceLibraryView")
def when_sl_batch_removal(ctx: dict[str, Any]) -> None:
    ctx["view"]._execute_batch_notebook_removal(
        {"nb1": [ctx["entry"]]}, ctx["ws_dir"], ctx["st_dir"]
    )


# --- Scenario 5: SourceLibraryView None result and string failed_paths ---


@scenario(
    _FEATURE_FILE,
    "SourceLibraryView local deletion handles None result and string failed_paths keys",
)
def test_sl_delete_none_and_str_failed_paths() -> None:
    """_on_done tolerates None result and string keys in failed_paths."""


@given("a SourceLibraryView whose delete_local_sources returns None or string keys")
def given_sl_none_and_str_delete(ctx: dict[str, Any], tmp_path: Path) -> None:
    entry = _make_entry(tmp_path)
    sync_coord = MagicMock()
    sync_coord.delete_local_sources.side_effect = [
        None,
        SimpleNamespace(deleted_paths=[], failed_paths={"bad/file.md": "locked"}),
    ]
    app = SimpleNamespace(
        config_store=None,
        coordinator=_make_inline_coordinator(),
        sync_coordinator=sync_coord,
        workspace_state=GuiWorkspaceState(),
        _page=None,
    )
    view = library_mod.SourceLibraryView(app)
    view.set_entries([entry])
    view.set_selected_entries([entry])
    ctx["view"] = view
    ctx["entry"] = entry
    ctx["results"] = []


@then("SourceLibraryView clears mutation lock and reports deletion status without crashing")
def then_sl_delete_none_and_str_ok(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_mutating is False
    # Run second call with string key in failed_paths
    view._execute_local_deletion([ctx["entry"]], False)
    assert view._is_mutating is False
    assert "bad/file.md" in (
        view.app.workspace_state.last_error.technical_summary
        if view.app.workspace_state.last_error
        else ""
    )


# --- Scenario 6: CompactNotebookView auth + malformed data ---


@scenario(
    _FEATURE_FILE,
    "CompactNotebookView handles auth status failure and malformed provider responses",
)
def test_cn_auth_and_malformed_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """_is_notebooklm_authenticated, inventory sync, and list_sources handle bad data."""
    _ = monkeypatch


@given("a CompactNotebookView with failing auth status and malformed notebook inventory")
def given_cn_bad_auth_and_data(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _BrokenAuth:
        def __init__(self, **_kw: Any) -> None:
            pass

        def get_status(self, _provider: str) -> Any:
            raise StateError("auth state corrupt")

    monkeypatch.setattr(compact_mod, "AuthSessionManager", _BrokenAuth)

    bad_provider = SimpleNamespace(
        list_sources=lambda _nb: [None, "junk", {"title": "OK", "content": "hi"}],
    )
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "dl")
    app = SimpleNamespace(
        workspace_state=state,
        config_store=AppConfigStore(tmp_path / "config.json"),
        _page=None,
    )
    view = compact_mod.CompactNotebookView(app)
    ctx["view"] = view
    ctx["provider"] = bad_provider


@when("CompactNotebookView syncs auth prompt, inventory, and resolves sources")
def when_cn_syncs(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    view.state.live_notebooks = []
    ctx["is_authed"] = view._is_notebooklm_authenticated()
    bad_nbs: list[Any] = [None, "bad", {"id": "nb1", "title": "Good"}]
    view.state.live_notebooks = bad_nbs
    view._sync_inventory_from_state()
    view.target_provider = ctx["provider"]
    ctx["unext"] = view.get_unextractable_sources("Good")
    ctx["resolved"] = view.resolve_notebook_sources("Good")


@then("CompactNotebookView treats NotebookLM as unauthenticated and skips malformed entries")
def then_cn_safe(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert ctx["is_authed"] is False
    assert len(view.notebook_browser_column.controls) == 1
    assert ctx["unext"] == []
    assert len(ctx["resolved"][0]) == 1


# --- Scenario 7: CompactNotebookView content loss None fields ---


@scenario(
    _FEATURE_FILE,
    "CompactNotebookView content loss handler handles None audit results and entities",
)
def test_cn_content_loss_none_fields() -> None:
    """_handle_content_loss_blocked handles None results and None unique_entities."""


@given("a CompactNotebookView instance")
def given_cn_instance(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "dl")
    app = SimpleNamespace(
        workspace_state=state,
        config_store=AppConfigStore(tmp_path / "config.json"),
        _page=None,
    )
    ctx["view"] = compact_mod.CompactNotebookView(app)


@when("CompactNotebookView handles a ContentLossBlockedError with None results and entities")
def when_cn_handles_content_loss(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    exc1 = ContentLossBlockedError("blocked1")
    exc1.audit_report = SimpleNamespace(results=None)  # type: ignore[attr-defined]
    view._handle_content_loss_blocked(exc1)

    exc2 = ContentLossBlockedError("blocked2")
    exc2.audit_report = SimpleNamespace(  # type: ignore[attr-defined]
        results=[SimpleNamespace(is_blocked=True, unique_entities=None)]
    )
    view._handle_content_loss_blocked(exc2)


@then("CompactNotebookView shows the guardrail banner without crashing")
def then_cn_guardrail_visible(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view.guardrail_blocked is True
    assert view.content_loss_banner.visible is True
    assert view.entities_at_risk


# --- Scenario 8: SettingsToolsView health check malformed probes ---


@scenario(
    _FEATURE_FILE,
    "SettingsToolsView health check re-enables button on malformed report probes",
)
def test_st_health_check_malformed_probes() -> None:
    """_on_health_check_complete re-enables button even with None probes/latency_ms."""


@given("a SettingsToolsView with health check in progress")
def given_st_health_in_progress(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = SimpleNamespace(
        config_store=AppConfigStore(tmp_path / "config.json"),
        coordinator=_make_inline_coordinator(),
        _page=None,
    )
    view = settings_mod.SettingsToolsView(app)
    view._is_checking_health = True
    view.health_check_button.disabled = True
    ctx["view"] = view


@when("health check completes with None probes or None latency_ms")
def when_st_health_completes_bad(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    probe = SimpleNamespace(status="PASS", name="Disk", message="ok", latency_ms=None)
    report1 = SimpleNamespace(probes=[probe], passed=True, overall_status="PASS")
    view._on_health_check_complete(report1)
    view._is_checking_health = True
    view.health_check_button.disabled = True
    report2 = SimpleNamespace(probes=None, passed=False, overall_status="FAIL")
    view._on_health_check_complete(report2)


@then("SettingsToolsView re-enables the health check button and clears checking flag")
def then_st_health_reenabled(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_checking_health is False
    assert view.health_check_button.disabled is False


# --- Scenario 9: SettingsToolsView disconnect error ---


@scenario(
    _FEATURE_FILE,
    "SettingsToolsView disconnect surfaces warning when provider disconnect raises",
)
def test_st_disconnect_error() -> None:
    """_on_provider_disconnect_clicked surfaces warning on exception."""


@given("a SettingsToolsView whose auth_manager disconnect_provider raises RuntimeError")
def given_st_disconnect_fails(ctx: dict[str, Any], tmp_path: Path) -> None:
    auth_mgr = MagicMock()
    auth_mgr.disconnect_provider.side_effect = RuntimeError("keyring locked")
    app = SimpleNamespace(
        config_store=AppConfigStore(tmp_path / "config.json"),
        auth_manager=auth_mgr,
        coordinator=_make_inline_coordinator(),
        _page=None,
    )
    ctx["view"] = settings_mod.SettingsToolsView(app)


@when("the user disconnects a provider in SettingsToolsView")
def when_st_disconnects(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_provider_disconnect_clicked(ProviderKind.NOTEBOOKLM)


@then("SettingsToolsView displays a disconnect failure warning")
def then_st_disconnect_warning(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view.warning_container.visible is True
    assert "keyring locked" in view.warning_text.value


# --- Scenario 10: SettingsToolsView bug report whitespace & export error ---


@scenario(
    _FEATURE_FILE,
    "SettingsToolsView bug report handles whitespace error and unwritable downloads dir",
)
def test_st_bug_report_export_error() -> None:
    """create_bug_report_action handles export failure gracefully."""


@given("a SettingsToolsView with whitespace-only error input and failing diagnostic export")
def given_st_bug_report_fails(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = SimpleNamespace(
        config_store=AppConfigStore(tmp_path / "config.json"),
        coordinator=_make_inline_coordinator(),
        workspace_state=GuiWorkspaceState(),
        _page=None,
    )
    view = settings_mod.SettingsToolsView(app)
    view.bug_error_field.value = "   "

    def _boom(*_args: Any, **_kwargs: Any) -> Path:
        raise PermissionError("downloads read-only")

    view.export_diagnostic_bundle = _boom  # type: ignore[method-assign]
    ctx["view"] = view


@when("the user creates a bug report in SettingsToolsView")
def when_st_create_bug_report(ctx: dict[str, Any]) -> None:
    ctx["result"] = ctx["view"].create_bug_report_action()


@then("SettingsToolsView records the error and returns empty markdown and URL")
def then_st_bug_report_empty(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert ctx["result"] == ("", "")
    assert view.warning_container.visible is True
    assert "read-only" in view.warning_text.value


# --- Scenario 11: SettingsToolsView register_service ---


@scenario(
    _FEATURE_FILE,
    "SettingsToolsView uses Flet 1.1.4 register_service for page services",
)
def test_st_register_service() -> None:
    """_register_page_service uses Flet 1.1.4 register_service API."""


@given("a SettingsToolsView with a Flet 1.1.4 ServiceRegistry mock")
def given_st_registry_mock(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = SimpleNamespace(
        config_store=AppConfigStore(tmp_path / "config.json"),
        coordinator=_make_inline_coordinator(),
        _page=None,
    )
    view = settings_mod.SettingsToolsView(app)

    @dataclass
    class _Registry:
        registered: list[Any]

        def register_service(self, svc: Any) -> None:
            self.registered.append(svc)

    registry = _Registry(registered=[])
    ctx["view"] = view
    ctx["pg"] = SimpleNamespace(services=registry)
    ctx["registry"] = registry
    ctx["svc"] = object()


@when("SettingsToolsView registers a page service")
def when_st_registers_service(ctx: dict[str, Any]) -> None:
    ctx["view"]._register_page_service(ctx["pg"], ctx["svc"])


@then("register_service is called instead of legacy register")
def then_st_registered(ctx: dict[str, Any]) -> None:
    assert ctx["registry"].registered == [ctx["svc"]]


# --- Scenario 12: SettingsToolsView gh CLI error feedback ---


@scenario(
    _FEATURE_FILE,
    "SettingsToolsView gh CLI error callback updates export_status_text",
)
def test_st_gh_cli_error_feedback() -> None:
    """_build_gh_submit_button _on_err updates export_status_text and warns."""


@given("a SettingsToolsView with gh CLI submit button")
def given_st_gh_button(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = SimpleNamespace(
        config_store=AppConfigStore(tmp_path / "config.json"),
        coordinator=_make_inline_coordinator(),
        _page=None,
    )
    view = settings_mod.SettingsToolsView(app)
    dlg = ft.AlertDialog(title=ft.Text("Test"))
    btn = view._build_gh_submit_button(dlg, tmp_path / "diag.zip", "report")
    ctx["view"] = view
    ctx["btn"] = btn


@when("gh CLI submission raises RuntimeError")
def when_st_gh_fails(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("gh executable missing")

    monkeypatch.setattr(settings_mod.subprocess, "run", _boom)
    ctx["btn"].on_click(None)


@then("SettingsToolsView updates export_status_text and shows a warning")
def then_st_gh_warning(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert "gh executable missing" in view.export_status_text.value
    assert view.warning_container.visible is True


# --- Scenario 13: MergeNotebooksView hardening ---


@scenario(
    _FEATURE_FILE,
    "MergeNotebooksView handles auth failure and malformed inventory and sources",
)
def test_mn_auth_and_malformed_data() -> None:
    """MergeNotebooksView handles corrupt auth state and malformed lists safely."""


@given("a MergeNotebooksView with failing auth check and malformed inventory and sources")
def given_mn_bad_data(ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class _BrokenAuth:
        def __init__(self, **_kw: Any) -> None:
            pass

        def get_status(self, _provider: str) -> Any:
            raise StateError("auth corrupt")

    monkeypatch.setattr(merge_mod, "AuthSessionManager", _BrokenAuth)
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "dl")
    app = SimpleNamespace(
        workspace_state=state,
        config_store=AppConfigStore(tmp_path / "config.json"),
        _page=None,
    )
    view = merge_mod.MergeNotebooksView(app)
    view.target_provider = SimpleNamespace(list_sources=lambda _id: None)
    ctx["view"] = view


@when("MergeNotebooksView checks auth, renders checklist, refreshes warnings, and resolves sources")
def when_mn_exercises(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    view.target_provider = None
    view.live_notebooks = []
    view.state.live_notebooks = []
    ctx["is_authed"] = view._is_notebooklm_authenticated()
    view.target_provider = SimpleNamespace(list_sources=lambda _id: None)
    bad_nbs: list[Any] = [
        None,
        "junk",
        {"id": "nb1", "title": "Alpha", "source_count": "1"},
    ]
    view.live_notebooks = bad_nbs
    view._render_source_checklist()
    view.refresh_unextractable_warnings()
    ctx["group"] = view._resolve_from_target_provider("Alpha", view.target_provider)


@then("MergeNotebooksView recovers cleanly without crashing")
def then_mn_clean(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert ctx["is_authed"] is False
    assert len(view._source_checklist_column.controls) == 1
    assert ctx["group"] is not None
    assert ctx["group"]["documents"] == []


# --- Scenario 14: AddSyncWizardView Flet 1.1.4 SnackBar ---


@scenario(
    _FEATURE_FILE,
    "AddSyncWizardView clear undo snackbar uses Flet 1.1.4 show_dialog API",
)
def test_asw_snackbar_flet_114() -> None:
    """_show_clear_undo_snack_bar uses show_dialog instead of page.snack_bar."""


@given("an AddSyncWizardView attached to a Flet 1.1.4 page with show_dialog")
def given_asw_flet114_page(ctx: dict[str, Any], tmp_path: Path) -> None:
    shown: list[Any] = []

    class _FakePage:
        def show_dialog(self, dlg: Any) -> None:
            shown.append(dlg)

        def update(self) -> None:
            pass

    page = _FakePage()
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "dl")
    app = SimpleNamespace(
        workspace_state=state,
        config_store=AppConfigStore(tmp_path / "config.json"),
        coordinator=_make_inline_coordinator(),
        _page=page,
    )
    view = wizard_mod.AddSyncWizardView(app)
    ctx["view"] = view
    ctx["shown"] = shown
    ctx["page"] = page


@when("the user clears staged candidates in AddSyncWizardView")
def when_asw_clears(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_clear_candidates_clicked()


@then("the page show_dialog method is called with a SnackBar instead of setting page.snack_bar")
def then_asw_show_dialog_called(ctx: dict[str, Any]) -> None:
    assert len(ctx["shown"]) == 1
    assert isinstance(ctx["shown"][0], ft.SnackBar)
    assert not hasattr(ctx["page"], "snack_bar")


# --- Scenario 15: AddSyncWizardView recovery paths ---


@scenario(
    _FEATURE_FILE,
    "AddSyncWizardView recovers from update_page, media, discover, IMAP, and export errors",
)
def test_asw_error_recovery() -> None:
    """AddSyncWizardView handles sync banner, media, discover, IMAP, and export failures."""


@given("an AddSyncWizardView with failing error banner, constructors, dispatcher, and config_store")
def given_asw_failing_deps(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _broken_banner() -> None:
        raise RuntimeError("banner detached")

    def _broken_waterfall() -> Any:
        raise RuntimeError("waterfall init failed")

    coord = MagicMock()
    coord.run_background_task.side_effect = RuntimeError("loop closed")

    monkeypatch.setattr(wizard_mod, "MediaTranscriptionWaterfall", _broken_waterfall)
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "dl")
    state.candidate_sources.append(
        {
            "id": "c1",
            "title": "Sample",
            "file_type": "text",
            "path_or_url": "sample.md",
            "content": "hello world",
            "selected": True,
        }
    )
    app = SimpleNamespace(
        workspace_state=state,
        config_store=_make_failing_config_store(tmp_path),
        coordinator=coord,
        _sync_error_banner=_broken_banner,
        _page=None,
    )
    view = wizard_mod.AddSyncWizardView(app)
    ctx["view"] = view


@when("the user runs update_page, media extraction, discover, IMAP save, process, and export")
def when_asw_runs_failing_actions(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    view.update_page()
    view._media_url_field.value = "https://example.com/video"
    view._on_extract_media_clicked()
    view._topic_field.value = "AI"
    view._on_discover_resources_clicked()
    view._imap_user_field.value = "user@example.com"
    view._on_save_imap_clicked()
    ctx["processed"] = view.process_to_local_disk()
    ctx["exported"] = view.execute_export()


@then("AddSyncWizardView clears active locks and records user-facing errors without crashing")
def then_asw_recovered(ctx: dict[str, Any]) -> None:
    view = ctx["view"]
    assert view._is_extracting_media is False
    assert view._is_discovering is False
    assert ctx["processed"] == []
    assert ctx["exported"] == []
    assert view.state.last_error is not None
