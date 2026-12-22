"""BDD step definitions for Iteration 7 WS-1 GUI state, storage roots, and view isolation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.models import resolve_notebook_dir
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry, WatchlistSourceKind
from notebookbridge.gui import state as gui_state_module
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE_FILE = "../../features/setup_presets/iter7_gui_state_views.feature"
_SYNTHETIC_SECRET = "whsec_iter7_synthetic_test_only"  # noqa: S105 # pragma: allowlist secret


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# --- Scenario 1: Default storage roots ---


@scenario(
    _FEATURE_FILE,
    "Default state and downloads directories delegate to resolve_default_storage_roots",
)
def test_default_dirs_delegate_to_resolve_default_storage_roots() -> None:
    """Default state_dir and downloads_dir match resolve_default_storage_roots()."""


@given("platformdirs storage roots resolve to a custom sandbox directory")
def given_custom_storage_roots(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = (
        tmp_path / "ws",
        tmp_path / "state",
        tmp_path / "downloads",
    )
    monkeypatch.setattr(gui_state_module, "resolve_default_storage_roots", lambda: expected)
    ctx["expected_roots"] = expected


@when("a GuiWorkspaceState is instantiated without explicit directories")
def when_instantiate_default_gui_state(ctx: dict[str, Any]) -> None:
    ctx["state"] = GuiWorkspaceState()


@then("its state_dir and downloads_dir match resolve_default_storage_roots")
def then_dirs_match_expected_roots(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    _ws_dir, expected_state, expected_downloads = ctx["expected_roots"]
    assert ws_state.state_dir == expected_state
    assert ws_state.downloads_dir == expected_downloads


# --- Scenario 2: sync_state_dir prefers global state.json ---


@scenario(
    _FEATURE_FILE,
    "sync_state_dir prefers global state.json over legacy per-notebook state.json",
)
def test_sync_state_dir_prefers_global_state_json() -> None:
    """sync_state_dir() matches _load_or_seed_state() precedence."""


@given("a state directory containing both global state.json and legacy per-notebook state.json")
def given_both_global_and_legacy_state_files(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state_both"
    global_state = IngestionState()
    global_state.register_source("global_src", "hash_global", "nlm_global")
    AtomicJsonStateRepository(state_dir / "state.json").save(global_state)

    nb_file = resolve_notebook_dir(state_dir, "alpha") / "state.json"
    legacy_state = IngestionState()
    legacy_state.register_source("legacy_src", "hash_legacy", "nlm_legacy")
    AtomicJsonStateRepository(nb_file).save(legacy_state)

    ctx["target_dir"] = state_dir


@when('GuiWorkspaceState syncs to that state directory for notebook "alpha"')
def when_sync_for_alpha(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws_state = GuiWorkspaceState(
        state_dir=tmp_path / "initial_empty",
        downloads_dir=tmp_path / "downloads",
        active_notebook="alpha",
    )
    ws_state.sync_state_dir(ctx["target_dir"])
    ctx["state"] = ws_state


@then("the active ingestion_state matches global state.json")
def then_ingestion_state_matches_global(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    assert ws_state.ingestion_state.has_source("global_src")
    assert not ws_state.ingestion_state.has_source("legacy_src")


# --- Scenario 3: sync_state_dir fallback to legacy per-notebook state.json ---


@scenario(
    _FEATURE_FILE,
    "sync_state_dir falls back to legacy per-notebook state.json when global file is absent",
)
def test_sync_state_dir_falls_back_to_legacy_per_notebook() -> None:
    """sync_state_dir() loads legacy per-notebook state.json when global file is missing."""


@given('a state directory containing only legacy per-notebook state.json for notebook "alpha"')
def given_only_legacy_state_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state_legacy_only"
    nb_file = resolve_notebook_dir(state_dir, "alpha") / "state.json"
    legacy_state = IngestionState()
    legacy_state.register_source("legacy_only_src", "hash_legacy_only", "nlm_legacy_only")
    AtomicJsonStateRepository(nb_file).save(legacy_state)
    ctx["target_dir"] = state_dir


@then("the active ingestion_state matches legacy per-notebook state.json")
def then_ingestion_state_matches_legacy(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    assert ws_state.ingestion_state.has_source("legacy_only_src")


# --- Scenario 4: sync_state_dir evicts stale non-active sessions ---


@scenario(
    _FEATURE_FILE,
    "sync_state_dir evicts stale non-active cached sessions when changing directories",
)
def test_sync_state_dir_evicts_stale_sessions() -> None:
    """Changing state_dir evicts cached non-active sessions bound to old state_dir."""


@given('a GuiWorkspaceState with cached sessions for "alpha" and "beta" in dir_one')
def given_cached_sessions_in_dir_one(ctx: dict[str, Any], tmp_path: Path) -> None:
    dir_one = tmp_path / "dir_one"
    s1 = IngestionState()
    s1.register_source("src_dir_one", "hash_1", "nlm_1")
    AtomicJsonStateRepository(dir_one / "state.json").save(s1)

    dir_two = tmp_path / "dir_two"
    s2 = IngestionState()
    s2.register_source("src_dir_two", "hash_2", "nlm_2")
    AtomicJsonStateRepository(dir_two / "state.json").save(s2)

    ws_state = GuiWorkspaceState(
        state_dir=dir_one,
        downloads_dir=tmp_path / "downloads",
        active_notebook="alpha",
    )
    ws_state.switch_notebook("beta")
    ctx["state"] = ws_state
    ctx["dir_two"] = dir_two


@when('sync_state_dir switches to dir_two while "beta" is active')
def when_sync_to_dir_two(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    ws_state.sync_state_dir(ctx["dir_two"])


@then('switching back to "alpha" reloads state from dir_two instead of stale dir_one')
def then_switching_back_reloads_dir_two(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    alpha_session = ws_state.switch_notebook("alpha")
    assert alpha_session.ingestion_state.has_source("src_dir_two")
    assert not alpha_session.ingestion_state.has_source("src_dir_one")


# --- Scenario 5: webhook secret isolation across state_dir switches ---


@scenario(
    _FEATURE_FILE,
    "sync_state_dir isolates in-memory webhook secrets across different state directories",
)
def test_sync_state_dir_isolates_webhook_secrets() -> None:
    """In-memory webhook secrets persist on same-dir refresh and clear on dir change."""


@given("a GuiWorkspaceState with a watchlist entry holding an in-memory webhook secret in dir_one")
def given_watchlist_with_secret_in_dir_one(ctx: dict[str, Any], tmp_path: Path) -> None:
    dir_one = tmp_path / "wl_dir_one"
    dir_two = tmp_path / "wl_dir_two"
    ws_state = GuiWorkspaceState(
        state_dir=dir_one,
        downloads_dir=tmp_path / "downloads",
    )
    ws_state.register_watchlist_entry(
        "https://example.com/feed",
        entry_id="wl_shared_id",
        title="Feed One",
        webhook_url="https://hooks.example.com/one",
        webhook_secret=_SYNTHETIC_SECRET,
    )
    ctx["state"] = ws_state
    ctx["dir_one"] = dir_one
    ctx["dir_two"] = dir_two


@given("dir_two has a watchlist entry with the same entry_id")
def given_dir_two_same_entry_id(ctx: dict[str, Any]) -> None:
    dir_two: Path = ctx["dir_two"]
    repo = AtomicWatchlistRepository(dir_two / "watchlist.json")
    repo.upsert_entry(
        WatchlistEntry(
            entry_id="wl_shared_id",
            target_uri="https://example.org/other",
            title="Feed Two",
            notebook_name="default",
            source_kind=WatchlistSourceKind.WEB_PAGE,
            interval_seconds=3600,
            enabled=True,
            webhook_url="https://hooks.example.org/two",
            webhook_secret_ref="",
        )
    )


@when("sync_state_dir refreshes dir_one and then switches to dir_two")
def when_refresh_then_switch_dir(ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ctx["state"]
    ws_state.sync_state_dir(ctx["dir_one"])
    ctx["secret_after_refresh"] = ws_state.watchlist_entries[0]["webhook_secret"]
    ws_state.sync_state_dir(ctx["dir_two"])
    ctx["secret_after_switch"] = ws_state.watchlist_entries[0]["webhook_secret"]


@then("the secret is preserved on same-directory refresh and cleared on directory switch")
def then_secret_isolated(ctx: dict[str, Any]) -> None:
    assert ctx["secret_after_refresh"] == _SYNTHETIC_SECRET
    assert ctx["secret_after_switch"] == ""


# --- Scenario 6: cross-notebook undo_clear_staged isolation ---


@scenario(
    _FEATURE_FILE,
    "undo_clear_staged refuses cross-notebook restoration and preserves origin snapshot",
)
def test_undo_clear_staged_notebook_isolation() -> None:
    """undo_clear_staged() must not leak cleared staged sources across notebooks."""


@given('an AddSyncWizardView with staged candidate sources in notebook "alpha"')
def given_wizard_with_alpha_sources(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "state_undo")
    app.workspace_state.switch_notebook("alpha")
    app.workspace_state.candidate_sources = [
        {
            "id": "cand_alpha",
            "title": "Alpha Doc",
            "path_or_url": str(tmp_path / "alpha.md"),
            "selected": True,
        }
    ]
    view = AddSyncWizardView(app)
    ctx["app"] = app
    ctx["view"] = view


@when('the user clears staged sources in "alpha" and switches to notebook "beta"')
def when_clear_alpha_switch_beta(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    app: NotebookBridgeUniversalApp = ctx["app"]
    view._on_clear_candidates_clicked()  # noqa: SLF001
    assert app.workspace_state.candidate_sources == []
    app.workspace_state.switch_notebook("beta")


@then('calling undo_clear_staged does not restore "alpha" sources into "beta"')
def then_undo_blocked_in_beta(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    app: NotebookBridgeUniversalApp = ctx["app"]
    view.undo_clear_staged()
    assert app.workspace_state.candidate_sources == []


@then('switching back to "alpha" allows undo_clear_staged to restore them')
def then_undo_works_in_alpha(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.workspace_state.switch_notebook("alpha")
    view.undo_clear_staged()
    assert len(app.workspace_state.candidate_sources) == 1
    assert app.workspace_state.candidate_sources[0]["id"] == "cand_alpha"


# --- Scenario 7: navigate_to_view rejects invalid and retired views ---


@scenario(
    _FEATURE_FILE,
    "navigate_to_view rejects invalid and retired workspace names",
)
def test_navigate_to_view_rejects_invalid_and_retired() -> None:
    """Unknown view names and retired Audio Studio raise ValueError without mutating state."""


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(ctx: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    ctx["app"] = app
    ctx["initial_view"] = app.active_view


@when('navigating to an unknown view name or retired "Audio Studio"')
def when_navigate_invalid_views(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    errors: list[str] = []
    cases = [
        ("No Such Workspace", r"Unknown view name"),
        ("Audio Studio", r"Audio Studio is no longer available"),
    ]
    for bad_name, pattern in cases:
        with pytest.raises(ValueError, match=pattern) as exc_info:
            app.navigate_to_view(bad_name)
        errors.append(str(exc_info.value))
    ctx["errors"] = errors


@then("ValueError is raised and the active view remains unchanged")
def then_errors_raised_view_unchanged(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert len(ctx["errors"]) == 2
    assert "Unknown view name" in ctx["errors"][0]
    assert "Audio Studio is no longer available" in ctx["errors"][1]
    assert app.active_view == ctx["initial_view"]
