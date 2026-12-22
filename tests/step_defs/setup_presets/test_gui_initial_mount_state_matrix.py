"""Step definitions for gui_initial_mount_state_matrix.feature."""

# ruff: noqa: SLF001

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub.pubsub_hub import PubSubHub
from pytest_bdd import given, scenarios, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import SourceLibraryEntry

scenarios("../../features/setup_presets/gui_initial_mount_state_matrix.feature")


class _InMemoryConnection(Connection):
    """Minimal headless Flet connection for real Session/Page mounts."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


class _StubTargetProvider:
    """Minimal TargetProvider exposing canned sources including unextractables."""

    def __init__(self, sources_by_notebook: dict[str, list[dict[str, str]]]) -> None:
        self._sources_by_notebook = sources_by_notebook

    def list_sources(self, notebook_name: str) -> list[dict[str, str]]:
        return list(self._sources_by_notebook.get(notebook_name, []))


def _create_headless_session() -> tuple[Session, ft.Page, _InMemoryConnection]:
    conn = _InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _make_app(
    tmp_path: Path,
    page: ft.Page,
    *,
    config_store: AppConfigStore | None = None,
    live_notebooks: list[dict[str, str]] | None = None,
    active_notebook: str = "",
    target_provider: Any = None,
) -> SimpleNamespace:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    store = config_store or AppConfigStore(config_path=tmp_path / "config.json")
    ws_state = GuiWorkspaceState(
        live_notebooks=list(live_notebooks or []),
        active_notebook=active_notebook,
    )
    return SimpleNamespace(
        workspace_state=ws_state,
        coordinator=PipelineCoordinator(),
        config_store=store,
        _page=page,
        page=page,
        form_factor="DESKTOP",
        _target_provider=target_provider,
    )


def _assert_progress_idle(bar: ft.ProgressBar) -> None:
    assert bar.visible is False
    assert bar.value in (0, 0.0, None)
    assert bar.value is not None, "ProgressBar value should be idle 0.0, not indeterminate None"


def _sample_library_entries(tmp_path: Path) -> list[SourceLibraryEntry]:
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    entries: list[SourceLibraryEntry] = []
    for idx in range(1, 3):
        md_path = ws_dir / f"source_{idx}.md"
        md_path.write_text(f"# Source {idx}\n\nSample body {idx}.\n", encoding="utf-8")
        entries.append(
            SourceLibraryEntry(
                source_id=f"src-{idx}",
                title=f"Source {idx}",
                path=md_path,
                content_hash=f"hash-{idx}",
                logical_hash=f"lhash-{idx}",
                original_timestamp="2026-01-01T00:00:00Z",
                processed_timestamp="2026-01-02T00:00:00Z",
                original_source_location=str(md_path),
                original_content_type="text/markdown",
                author="Tester",
                tags=("test",),
                linked_notebooks=("Alpha Notebook",),
                word_count=10 * idx,
            )
        )
    return entries


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


# --- Given Steps ---


@given("a headless Flet session with cold empty workspace state")
def given_cold_empty(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    store = AppConfigStore(config_path=tmp_path / "config.json")
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["app"] = _make_app(tmp_path, page, config_store=store)


@given("a headless Flet session with restored active notebook and live inventory")
def given_restored_active_notebook(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    store = AppConfigStore(config_path=tmp_path / "config.json")
    live_nbs = [
        {"id": "nb-alpha", "title": "Alpha Notebook", "source_count": "3"},
        {"id": "nb-beta", "title": "Beta Notebook", "source_count": "2"},
    ]
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["app"] = _make_app(
        tmp_path,
        page,
        config_store=store,
        live_notebooks=live_nbs,
        active_notebook="Alpha Notebook",
    )


@given("a headless Flet session with restored active notebook and populated library sources")
def given_restored_with_library_sources(ctx: dict[str, Any], tmp_path: Path) -> None:
    given_restored_active_notebook(ctx, tmp_path)
    ctx["entries"] = _sample_library_entries(tmp_path)


@given(
    "a headless Flet session with restored active notebook and live notebooks "
    "including unextractable sources"
)
def given_restored_with_unextractables(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    store = AppConfigStore(config_path=tmp_path / "config.json")
    live_nbs = [
        {"id": "nb-alpha", "title": "Alpha Notebook", "source_count": "3"},
        {"id": "nb-beta", "title": "Beta Notebook", "source_count": "2"},
    ]
    provider = _StubTargetProvider(
        {
            "Alpha Notebook": [
                {"title": "clean_notes.md", "extractable": "true", "content": "Hello"},
                {"title": "scanned_legacy.pdf", "extractable": "false", "content": ""},
            ],
            "Beta Notebook": [
                {"title": "beta_doc.md", "extractable": "true", "content": "World"},
            ],
        }
    )
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["app"] = _make_app(
        tmp_path,
        page,
        config_store=store,
        live_notebooks=live_nbs,
        active_notebook="Alpha Notebook",
        target_provider=provider,
    )


@given("a headless Flet session with persisted custom configuration")
def given_persisted_config(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    ws_dir = tmp_path / "custom_workspace"
    st_dir = tmp_path / "custom_state"
    dl_dir = tmp_path / "custom_downloads"
    store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg = AppConfig(
        profile_name="Researcher",
        primary_email="researcher@example.com",
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(dl_dir),
    )
    store.save(cfg)
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["expected_config"] = cfg
    ctx["app"] = _make_app(tmp_path, page, config_store=store)


@given("a headless Flet session with a corrupted sync ledger and missing config file")
def given_corrupt_ledger_missing_config(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    st_dir = tmp_path / "state"
    st_dir.mkdir(parents=True, exist_ok=True)
    (st_dir / "sync_ledger.json").write_text("{corrupt-json!!!", encoding="utf-8")
    missing_cfg = tmp_path / "missing_config.json"
    assert not missing_cfg.exists()
    store = AppConfigStore(config_path=missing_cfg)
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["app"] = _make_app(tmp_path, page, config_store=store)


@given("a headless Flet session with a corrupted config file")
def given_corrupt_config(ctx: dict[str, Any], tmp_path: Path) -> None:
    sess, page, _conn = _create_headless_session()
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text("{not-valid-json", encoding="utf-8")
    store = AppConfigStore(config_path=cfg_path)
    ctx["sess"] = sess
    ctx["page"] = page
    ctx["tmp_path"] = tmp_path
    ctx["app"] = _make_app(tmp_path, page, config_store=store)


# --- When Steps ---


def _mount_view(ctx: dict[str, Any], view_cls: type[Any]) -> None:
    page: ft.Page = ctx["page"]
    app: SimpleNamespace = ctx["app"]
    try:
        view = view_cls(app)
        if isinstance(view, SourceLibraryView) and "entries" in ctx:
            view.set_entries(ctx["entries"])
        root = view.build()
        page.add(root)
        ctx["view"] = view
        ctx["root"] = root
        ctx["mount_error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["view"] = None
        ctx["root"] = None
        ctx["mount_error"] = exc


@when("AddSyncWizardView is mounted onto the page before any user click")
def when_mount_wizard(ctx: dict[str, Any]) -> None:
    _mount_view(ctx, AddSyncWizardView)


@when("SourceLibraryView is mounted onto the page before any user click")
def when_mount_library(ctx: dict[str, Any]) -> None:
    _mount_view(ctx, SourceLibraryView)


@when("CompactNotebookView is mounted onto the page before any user click")
def when_mount_compact(ctx: dict[str, Any]) -> None:
    _mount_view(ctx, CompactNotebookView)


@when("MergeNotebooksView is mounted onto the page before any user click")
def when_mount_merge(ctx: dict[str, Any]) -> None:
    _mount_view(ctx, MergeNotebooksView)


@when("SettingsToolsView is mounted onto the page before any user click")
def when_mount_settings(ctx: dict[str, Any]) -> None:
    _mount_view(ctx, SettingsToolsView)


# --- Then Steps: Cold / Empty ---


@then("AddSyncWizardView shows Step 1 with idle progress bars and hidden error card")
def then_wizard_cold(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: AddSyncWizardView = ctx["view"]
    assert view._step_indicator_text.value == "Step 1 of 3: Choose Sources"
    assert view._error_card_container.visible is False
    _assert_progress_idle(view._crawl_progress_bar)
    _assert_progress_idle(view._step2_progress)
    _assert_progress_idle(view._step3_progress)


@then(
    "SourceLibraryView shows empty-state guidance with hidden pagination, "
    "disabled batch actions, and idle progress bar"
)
def then_library_cold(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: SourceLibraryView = ctx["view"]
    assert view._pagination_row.visible is False
    assert view._add_to_notebooks_btn.disabled is True
    assert view._remove_from_notebook_btn.disabled is True
    assert view._delete_locally_btn.disabled is True
    _assert_progress_idle(view._progress_bar)
    assert view._zero_match_container.visible is True
    assert view._go_to_add_sync_btn.visible is True


@then(
    "CompactNotebookView shows empty-state CTA with no selection, "
    "disabled execute button, and idle progress bar"
)
def then_compact_cold(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: CompactNotebookView = ctx["view"]
    assert view.empty_state_container.visible is True
    assert view.notebook_browser_group.value is None
    assert view.execute_button.disabled is True
    _assert_progress_idle(view.progress_bar)


@then(
    "MergeNotebooksView shows minimum-notebooks empty state with disabled execute button "
    "and idle progress bar"
)
def then_merge_cold(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: MergeNotebooksView = ctx["view"]
    assert view._empty_notebooks_text.visible is True
    assert "Found: 0" in (view._empty_notebooks_text.value or "")
    assert view._execute_merge_button.disabled is True
    _assert_progress_idle(view._progress_bar)


@then("SettingsToolsView shows the setup section with hidden warning and status banners")
def then_settings_cold(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: SettingsToolsView = ctx["view"]
    assert view.active_section == "setup"
    assert view.warning_container.visible is False
    assert view.status_container.visible is False
    assert view.complete_setup_button.disabled is False
    assert view.reset_setup_button.disabled is False


# --- Then Steps: Pre-Populated / Restored ---


@then(
    "AddSyncWizardView preserves active notebook context with idle progress bars "
    "and hidden error card"
)
def then_wizard_restored(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: AddSyncWizardView = ctx["view"]
    assert view.state.active_notebook == "Alpha Notebook"
    assert view._error_card_container.visible is False
    _assert_progress_idle(view._crawl_progress_bar)
    _assert_progress_idle(view._step2_progress)
    _assert_progress_idle(view._step3_progress)


@then(
    "SourceLibraryView renders source rows with hidden empty-state, hidden pagination, "
    "disabled batch actions, and idle progress bar"
)
def then_library_populated(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: SourceLibraryView = ctx["view"]
    assert len(view._table_column.controls) == 2
    assert view._zero_match_container.visible is False
    assert view._pagination_row.visible is False
    assert view._add_to_notebooks_btn.disabled is True
    assert view._remove_from_notebook_btn.disabled is True
    assert view._delete_locally_btn.disabled is True
    _assert_progress_idle(view._progress_bar)


@then(
    "CompactNotebookView selects the active notebook, shows the unextractable warning banner, "
    "enables execute, and keeps progress idle"
)
def then_compact_restored(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: CompactNotebookView = ctx["view"]
    assert view.empty_state_container.visible is False
    assert view.notebook_browser_group.value == "Alpha Notebook"
    assert view.unextractable_warning_container.visible is True
    assert view.execute_button.disabled is False
    _assert_progress_idle(view.progress_bar)


@then(
    "MergeNotebooksView populates destination options and source checklist "
    "with hidden empty-state and idle progress bar"
)
def then_merge_restored(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: MergeNotebooksView = ctx["view"]
    assert view._empty_notebooks_text.visible is False
    assert len(view._source_checklist_column.controls) == 2
    option_keys = [opt.key for opt in (view._dest_dropdown.options or [])]
    assert "Alpha Notebook" in option_keys
    assert "Beta Notebook" in option_keys
    assert view._execute_merge_button.disabled is True
    _assert_progress_idle(view._progress_bar)


@then(
    "SettingsToolsView displays the persisted configuration values with hidden warning "
    "and status banners"
)
def then_settings_restored(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None
    view: SettingsToolsView = ctx["view"]
    expected: AppConfig = ctx["expected_config"]
    assert view.profile_name_field.value == expected.profile_name
    assert view.primary_email_field.value == expected.primary_email
    assert view.workspace_dir_field.value == expected.workspace_dir
    assert view.warning_container.visible is False
    assert view.status_container.visible is False


# --- Then Steps: Corrupted / Missing ---


@then(
    "AddSyncWizardView mounts without unhandled JSONDecodeError or AttributeError "
    "and keeps progress idle"
)
def then_wizard_corrupt(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"Unexpected mount error: {ctx['mount_error']!r}"
    view: AddSyncWizardView = ctx["view"]
    _assert_progress_idle(view._crawl_progress_bar)
    _assert_progress_idle(view._step2_progress)
    _assert_progress_idle(view._step3_progress)


@then(
    "SourceLibraryView mounts without unhandled JSONDecodeError or AttributeError "
    "and keeps progress idle"
)
def then_library_corrupt(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"Unexpected mount error: {ctx['mount_error']!r}"
    view: SourceLibraryView = ctx["view"]
    _assert_progress_idle(view._progress_bar)


@then(
    "CompactNotebookView mounts without unhandled JSONDecodeError or AttributeError "
    "and keeps progress idle"
)
def then_compact_corrupt(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"Unexpected mount error: {ctx['mount_error']!r}"
    view: CompactNotebookView = ctx["view"]
    _assert_progress_idle(view.progress_bar)


@then(
    "MergeNotebooksView mounts without unhandled JSONDecodeError or AttributeError "
    "and keeps progress idle"
)
def then_merge_corrupt(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"Unexpected mount error: {ctx['mount_error']!r}"
    view: MergeNotebooksView = ctx["view"]
    _assert_progress_idle(view._progress_bar)


@then(
    "SettingsToolsView mounts without unhandled JSONDecodeError or AttributeError "
    "and displays default setup fields"
)
def then_settings_corrupt_ledger(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"Unexpected mount error: {ctx['mount_error']!r}"
    view: SettingsToolsView = ctx["view"]
    assert view.active_section == "setup"
    assert view.warning_container.visible is False


@then("SettingsToolsView mounts without crashing and surfaces a plain-English configuration error")
def then_settings_corrupt_config(ctx: dict[str, Any]) -> None:
    assert ctx["mount_error"] is None, f"SettingsToolsView crashed on mount: {ctx['mount_error']!r}"
    view: SettingsToolsView = ctx["view"]
    assert view.warning_container.visible is True
    assert (view.warning_text.value or "").strip() != ""
