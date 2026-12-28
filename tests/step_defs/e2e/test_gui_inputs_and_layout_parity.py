"""BDD step definitions for 38.2 Wrapped Multi-Select, Non-Collapsed Inputs & FilePicker."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService

FEATURE_FILE = "../../features/e2e/gui_inputs_and_layout_parity.feature"

_SCROLL_MODES = (ft.ScrollMode.AUTO, ft.ScrollMode.ALWAYS, ft.ScrollMode.ADAPTIVE)
_PROHIBITED_EXPAND_TYPES = (
    ft.TextField,
    ft.Dropdown,
    ft.Container,
    ft.Column,
    ft.DataTable,
    ft.ListView,
)
_FILTER_INPUT_LABELS = frozenset(
    {
        "Filter staged sources",
        "Search Sources",
        "Start Date (YYYY-MM-DD)",
        "End Date (YYYY-MM-DD)",
        "Date Filter By",
        "Location Prefix",
        "Content Type",
        "Linked Notebook",
        "Sort By",
    }
)
_COMPACT_INPUT_LABELS = frozenset(
    {
        "Max Depth",
        "Max Pages",
        "Max Items",
        "Port",
        "Folder",
        "Max Results",
        "Min Relevance (0-1)",
        "Max words per bundle",
        "Consolidation Mode",
        "Schedule Frequency",
    }
)


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session(width: float = 1280, height: float = 800) -> tuple[Session, ft.Page]:
    conn = _InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    page.width = width
    page.height = height
    return sess, page


def _collect_all_text(root: Any) -> list[str]:
    texts: list[str] = []
    stack: list[Any] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        for attr in ("value", "label", "tooltip", "semantics_label", "hint_text"):
            val = getattr(node, attr, None)
            if isinstance(val, str) and val.strip():
                texts.append(val)
        content = getattr(node, "content", None)
        if isinstance(content, str) and content.strip():
            texts.append(content)
        for attr in ("controls", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title", "label", "leading", "trailing"):
            child = getattr(node, attr, None)
            if isinstance(child, ft.Control):
                stack.append(child)
    return texts


def _push_child_nodes(
    stack: list[tuple[Any, bool, bool]],
    node: Any,
    next_in_scroll: bool,  # noqa: FBT001
    next_in_wrap: bool,  # noqa: FBT001
) -> None:
    for attr in ("controls", "actions", "destinations"):
        children = getattr(node, attr, None)
        if isinstance(children, list):
            stack.extend((child, next_in_scroll, next_in_wrap) for child in reversed(children))
    for attr in ("content", "title", "label", "leading", "trailing"):
        child = getattr(node, attr, None)
        if isinstance(child, ft.Control):
            stack.append((child, next_in_scroll, next_in_wrap))


def _audit_layout_tree(root: Any, label: str) -> dict[str, Any]:
    """Walk rendered Flet tree checking expand=True constraints and explicit input widths."""
    violations: list[str] = []
    missing_widths: list[str] = []
    input_widths: list[tuple[str, float]] = []
    wrapped_rows: list[ft.Row] = []

    stack: list[tuple[Any, bool, bool]] = [(root, False, False)]
    seen: set[int] = set()

    while stack:
        node, in_scroll_col, in_wrap_row = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))

        if isinstance(node, ft.Row) and bool(getattr(node, "wrap", False)):
            wrapped_rows.append(node)

        if (
            isinstance(node, _PROHIBITED_EXPAND_TYPES)
            and getattr(node, "expand", False) is True
            and (in_scroll_col or in_wrap_row)
        ):
            violations.append(
                f"{label}: {type(node).__name__} has expand=True inside "
                f"{'scrollable Column' if in_scroll_col else 'Row(wrap=True)'}"
            )

        if isinstance(node, ft.TextField | ft.Dropdown):
            ctrl_label = str(getattr(node, "label", "") or type(node).__name__)
            w = getattr(node, "width", None)
            if not isinstance(w, int | float) or w <= 0:
                missing_widths.append(f"{label}: {type(node).__name__}({ctrl_label}) width={w!r}")
            else:
                input_widths.append((ctrl_label, float(w)))

        has_explicit_bound = isinstance(node, ft.Container) and (
            isinstance(getattr(node, "height", None), int | float)
            or isinstance(getattr(node, "width", None), int | float)
        )
        is_non_wrap_row = isinstance(node, ft.Row) and not bool(getattr(node, "wrap", False))
        next_in_scroll = (
            False
            if (has_explicit_bound or is_non_wrap_row)
            else (
                in_scroll_col
                or (isinstance(node, ft.Column) and getattr(node, "scroll", None) in _SCROLL_MODES)
            )
        )
        next_in_wrap = in_wrap_row or (
            isinstance(node, ft.Row) and bool(getattr(node, "wrap", False))
        )
        _push_child_nodes(stack, node, next_in_scroll, next_in_wrap)

    return {
        "violations": violations,
        "missing_widths": missing_widths,
        "input_widths": input_widths,
        "wrapped_rows": wrapped_rows,
    }


def _find_buttons_by_text(root: Any, text: str) -> list[ft.Control]:
    matches: list[ft.Control] = []
    stack: list[Any] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, ft.FilledButton | ft.OutlinedButton | ft.TextButton | ft.IconButton):
            content = getattr(node, "content", None)
            tooltip = getattr(node, "tooltip", None)
            if text in (content, tooltip):
                matches.append(node)
        for attr in ("controls", "actions"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title"):
            child = getattr(node, attr, None)
            if isinstance(child, ft.Control):
                stack.append(child)
    return matches


def _seed_workspace_and_ledger(tmp_path: Path) -> tuple[AppConfigStore, Path]:
    cfg_file = tmp_path / "config.json"
    store = AppConfigStore(cfg_file)
    cfg = store.load()
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)
    cfg.workspace_dir = str(ws_dir)
    cfg.state_dir = str(st_dir)
    cfg.downloads_dir = str(dl_dir)
    store.save(cfg)

    research_dir = ws_dir / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    sample_md = research_dir / "architecture_notes.md"
    sample_md.write_text(
        "---\n"
        "source_id: src_arch_001\n"
        "title: Architecture Notes\n"
        "author: Ada Lovelace\n"
        "original_source_location: https://example.org/arch\n"
        "original_content_type: text/markdown\n"
        "original_timestamp: '2026-06-01T10:00:00Z'\n"
        "processed_timestamp: '2026-06-02T12:00:00Z'\n"
        "word_count: 14\n"
        "---\n\n"
        "# System Architecture\n\n"
        "Body details for full reader inspection across multiple synced targets.\n",
        encoding="utf-8",
    )

    ledger_svc = SyncLedgerService(st_dir)
    ledger_svc.commit_export_mapping(
        "research-notebook",
        "NotebookLM",
        [
            SyncLedgerEntry(
                source_id="src_arch_001",
                part_index=0,
                title="Architecture Notes",
                content_hash="hash_arch_1",
                logical_hash="lhash_arch_1",
                target_type="NotebookLM",
                notebook_slug="research-notebook",
                bundle_id="bundle-1",
                target_destination_id="nb-123",
                target_destination_name="Research Notebook",
            )
        ],
    )
    ledger_svc.commit_export_mapping(
        "work-vault",
        "Obsidian",
        [
            SyncLedgerEntry(
                source_id="src_arch_001",
                part_index=0,
                title="Architecture Notes",
                content_hash="hash_arch_1",
                logical_hash="lhash_arch_1",
                target_type="Obsidian",
                notebook_slug="work-vault",
                bundle_id="bundle-2",
                target_destination_id="WorkVault/Research",
                target_destination_name="WorkVault/Research",
            )
        ],
    )
    return store, sample_md


def _exercise_wizard_views(
    d_app: NotebookBridgeUniversalApp,
    m_app: NotebookBridgeUniversalApp,
) -> dict[str, Any]:
    d_wizard = AddSyncWizardView(d_app)
    for stype in (
        "Local Files & Folders",
        "Web URLs & Crawls",
        "Browser Bookmarks",
        "Cloud Drives",
        "YouTube & Podcasts",
        "IMAP Email",
        "Discover Similar",
        "From Connected Apps",
    ):
        d_wizard.select_source_type(stype)

    d_wizard._web_url_field.value = "https://docs.python.org/3/"  # noqa: SLF001
    d_wizard._media_url_field.value = "https://www.youtube.com/watch?v=abc123"  # noqa: SLF001
    d_wizard._imap_host_field.value = "imap.fastmail.com"  # noqa: SLF001
    d_wizard._imap_user_field.value = "researcher@example.com"  # noqa: SLF001
    d_wizard._imap_pass_field.value = "app-secret-123"  # noqa: SLF001
    d_wizard._imap_subject_field.value = "Quarterly Digest"  # noqa: SLF001

    m_wizard = AddSyncWizardView(m_app)
    for stype in ("Local Files & Folders", "Web URLs & Crawls", "YouTube & Podcasts", "IMAP Email"):
        m_wizard.select_source_type(stype)

    return {
        "d_wizard": d_wizard,
        "m_wizard": m_wizard,
        "d_s1": d_wizard._build_screen1(),  # noqa: SLF001
        "d_s2": d_wizard._build_screen2(),  # noqa: SLF001
        "d_s3": d_wizard._build_screen3(),  # noqa: SLF001
        "m_s1": m_wizard._build_screen1(),  # noqa: SLF001
        "m_s2": m_wizard._build_screen2(),  # noqa: SLF001
        "m_s3": m_wizard._build_screen3(),  # noqa: SLF001
    }


def _exercise_source_library(
    d_app: NotebookBridgeUniversalApp,
    m_app: NotebookBridgeUniversalApp,
    d_page: ft.Page,
) -> dict[str, Any]:
    d_src_lib = SourceLibraryView(d_app)
    d_src_lib._on_refresh_clicked()  # noqa: SLF001
    d_src_lib._search_field.value = "Architecture"  # noqa: SLF001
    d_src_lib._location_field.value = "research"  # noqa: SLF001
    d_src_lib.apply_filters()
    d_src_tree = d_src_lib.build()

    m_src_lib = SourceLibraryView(m_app)
    m_src_lib._on_refresh_clicked()  # noqa: SLF001
    m_src_tree = m_src_lib.build()

    entries = d_src_lib._filtered_entries  # noqa: SLF001
    assert len(entries) == 1
    read_btns = _find_buttons_by_text(d_src_tree, "Read Full Content")
    assert read_btns, "Expected rendered 'Read Full Content' button in Source Library"
    assert callable(getattr(read_btns[0], "on_click", None))
    read_btns[0].on_click(None)
    dialogs = getattr(getattr(d_page, "_dialogs", None), "controls", None) or d_page.overlay
    assert dialogs
    assert isinstance(dialogs[-1], ft.AlertDialog)
    reader_dlg = dialogs[-1]
    assert reader_dlg.open is True

    dlg_add_btns = _find_buttons_by_text(reader_dlg, "Stage Selected Sources")
    assert dlg_add_btns, "Expected rendered 'Stage Selected Sources' button in reader dialog"
    assert callable(getattr(dlg_add_btns[0], "on_click", None))
    dlg_add_btns[0].on_click(None)
    assert reader_dlg.open is False

    return {
        "d_src_lib": d_src_lib,
        "m_src_lib": m_src_lib,
        "d_src_tree": d_src_tree,
        "m_src_tree": m_src_tree,
        "reader_dlg": reader_dlg,
    }


def _exercise_picker_cancellation(
    d_app: NotebookBridgeUniversalApp,
    central_picker: ft.FilePicker,
    loop: asyncio.AbstractEventLoop,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    cancel_dir_entered = threading.Event()
    cancel_dir_task_holder: list[asyncio.Task[Any]] = []
    cancel_dir_done = threading.Event()

    async def _cancellable_dir_picker(**_kwargs: Any) -> str | None:
        task = asyncio.current_task()
        assert task is not None
        cancel_dir_task_holder.append(task)
        task.add_done_callback(lambda _t: cancel_dir_done.set())
        cancel_dir_entered.set()
        await asyncio.sleep(10)
        return None

    monkeypatch.setattr(central_picker, "get_directory_path", _cancellable_dir_picker)
    dir_cancel_accepted = d_app.pick_directory("Cancelled Dir", lambda _c: None)
    assert cancel_dir_entered.wait(timeout=2.0)
    loop.call_soon_threadsafe(cancel_dir_task_holder[0].cancel)
    assert cancel_dir_done.wait(timeout=2.0)
    in_flight_after_dir_cancel = bool(d_app._picker_in_flight)  # noqa: SLF001

    cancel_file_entered = threading.Event()
    cancel_file_task_holder: list[asyncio.Task[Any]] = []
    cancel_file_done = threading.Event()

    async def _cancellable_file_picker(**_kwargs: Any) -> list[Any]:
        task = asyncio.current_task()
        assert task is not None
        cancel_file_task_holder.append(task)
        task.add_done_callback(lambda _t: cancel_file_done.set())
        cancel_file_entered.set()
        await asyncio.sleep(10)
        return []

    monkeypatch.setattr(central_picker, "pick_files", _cancellable_file_picker)
    file_cancel_accepted = d_app.pick_files("Cancelled Files", lambda _p: None)
    assert cancel_file_entered.wait(timeout=2.0)
    loop.call_soon_threadsafe(cancel_file_task_holder[0].cancel)
    assert cancel_file_done.wait(timeout=2.0)
    in_flight_after_file_cancel = bool(d_app._picker_in_flight)  # noqa: SLF001

    return {
        "dir_cancel_accepted": dir_cancel_accepted,
        "in_flight_after_dir_cancel": in_flight_after_dir_cancel,
        "file_cancel_accepted": file_cancel_accepted,
        "in_flight_after_file_cancel": in_flight_after_file_cancel,
    }


def _exercise_centralized_pickers(
    context: dict[str, Any],
    d_wizard: AddSyncWizardView,
    d_settings: SettingsToolsView,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    d_app: NotebookBridgeUniversalApp = context["desktop_app"]
    d_page: ft.Page = context["desktop_page"]
    tmp_path: Path = context["tmp_path"]

    mock_overlay_page = SimpleNamespace(overlay=[], update=lambda: None)
    fallback_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        config_store=context["store"],
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
    )
    fallback_app._page = mock_overlay_page  # noqa: SLF001
    overlay_picker = fallback_app.ensure_file_picker()

    picked_scan_dir = tmp_path / "picked_scan"
    picked_ws_dir = tmp_path / "picked_ws"
    picked_scan_dir.mkdir(exist_ok=True)
    picked_ws_dir.mkdir(exist_ok=True)

    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()
    conn = context["desktop_sess"].connection

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)

    concurrent_rejected: bool | None = None
    first_pick_accepted: bool | None = None
    second_pick_accepted: bool | None = None
    in_flight_during_wait: bool | None = None
    dir_cancel_accepted: bool | None = None
    in_flight_after_dir_cancel: bool | None = None
    file_cancel_accepted: bool | None = None
    in_flight_after_file_cancel: bool | None = None
    post_cancel_files_accepted: bool | None = None
    picked_file_results: list[str] = []

    try:
        central_picker = d_app.ensure_file_picker()
        assert central_picker is not None
        entered_gate = threading.Event()
        release_event_holder: list[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = []
        done_first = threading.Event()
        done_second = threading.Event()

        async def _gated_dir_picker(**_kwargs: Any) -> str | None:
            async_ev = asyncio.Event()
            release_event_holder.append((asyncio.get_running_loop(), async_ev))
            entered_gate.set()
            await async_ev.wait()
            return str(picked_scan_dir)

        monkeypatch.setattr(central_picker, "get_directory_path", _gated_dir_picker)

        def _on_first_dir(chosen: str | None) -> None:
            d_wizard._file_path_field.value = chosen or ""  # noqa: SLF001
            done_first.set()

        first_pick_accepted = d_app.pick_directory("Select Directory", _on_first_dir)
        assert entered_gate.wait(timeout=2.0)
        in_flight_during_wait = bool(d_app._picker_in_flight)  # noqa: SLF001
        concurrent_rejected = d_app.pick_directory("Concurrent Pick", lambda _c: None)
        ev_loop, async_ev = release_event_holder[0]
        ev_loop.call_soon_threadsafe(async_ev.set)
        assert done_first.wait(timeout=2.0)

        cancel_data = _exercise_picker_cancellation(
            d_app, central_picker, loop_holder[0], monkeypatch
        )
        dir_cancel_accepted = cancel_data["dir_cancel_accepted"]
        in_flight_after_dir_cancel = cancel_data["in_flight_after_dir_cancel"]
        file_cancel_accepted = cancel_data["file_cancel_accepted"]
        in_flight_after_file_cancel = cancel_data["in_flight_after_file_cancel"]

        sample_file = tmp_path / "picked_note.md"
        sample_file.write_text("# Sample\n", encoding="utf-8")
        done_files = threading.Event()

        async def _fast_file_picker(**_kwargs: Any) -> list[Any]:
            return [SimpleNamespace(path=str(sample_file))]

        monkeypatch.setattr(central_picker, "pick_files", _fast_file_picker)

        def _on_picked_files(paths: list[str]) -> None:
            picked_file_results.extend(paths)
            done_files.set()

        post_cancel_files_accepted = d_app.pick_files("Pick Files", _on_picked_files)
        assert done_files.wait(timeout=2.0)

        async def _fast_dir_picker(**_kwargs: Any) -> str | None:
            return str(picked_ws_dir)

        monkeypatch.setattr(central_picker, "get_directory_path", _fast_dir_picker)
        d_settings.set_section("setup")
        setup_tree = d_settings.build()
        browse_btns = _find_buttons_by_text(setup_tree, "Browse for Workspace Folder")
        assert browse_btns
        assert callable(getattr(browse_btns[0], "on_click", None))

        orig_pick = d_app.pick_directory

        def _tracked_pick(title: str, on_result: Any, **kwargs: Any) -> bool:
            def _wrapped_cb(val: str | None) -> None:
                on_result(val)
                done_second.set()

            return orig_pick(title, _wrapped_cb, **kwargs)

        monkeypatch.setattr(d_app, "pick_directory", _tracked_pick)
        browse_btns[0].on_click(None)
        second_pick_accepted = done_second.wait(timeout=2.0)
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)
        conn.loop = None
        _ = d_page

    return {
        "overlay_picker": overlay_picker,
        "mock_overlay_page": mock_overlay_page,
        "first_pick_accepted": first_pick_accepted,
        "in_flight_during_wait": in_flight_during_wait,
        "concurrent_rejected": concurrent_rejected,
        "dir_cancel_accepted": dir_cancel_accepted,
        "in_flight_after_dir_cancel": in_flight_after_dir_cancel,
        "file_cancel_accepted": file_cancel_accepted,
        "in_flight_after_file_cancel": in_flight_after_file_cancel,
        "post_cancel_files_accepted": post_cancel_files_accepted,
        "picked_file_results": picked_file_results,
        "sample_file": sample_file,
        "second_pick_accepted": second_pick_accepted,
        "picked_scan_dir": picked_scan_dir,
        "picked_ws_dir": picked_ws_dir,
    }


@scenario(
    FEATURE_FILE,
    "Type into Web, Media, IMAP & Source Library fields and pick folders across views",
)
def test_gui_inputs_and_layout_parity() -> None:
    """Scenario: Type into Web, Media, IMAP & Source Library fields and pick folders."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("the NotebookBridge universal GUI rendered at desktop and mobile viewports")
def given_gui_rendered_desktop_and_mobile(context: dict[str, Any], tmp_path: Path) -> None:
    store, sample_md = _seed_workspace_and_ledger(tmp_path)

    desktop_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        config_store=store,
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
    )
    desktop_sess, desktop_page = _create_real_flet_session(width=1280, height=800)
    desktop_app.main(desktop_page)

    mobile_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        config_store=store,
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
    )
    mobile_sess, mobile_page = _create_real_flet_session(width=375, height=667)
    mobile_app.main(mobile_page)

    context["tmp_path"] = tmp_path
    context["store"] = store
    context["sample_md"] = sample_md
    context["desktop_app"] = desktop_app
    context["desktop_sess"] = desktop_sess
    context["desktop_page"] = desktop_page
    context["mobile_app"] = mobile_app
    context["mobile_sess"] = mobile_sess
    context["mobile_page"] = mobile_page


@when(
    "the user enables multiple source panels, types into Web, Media, IMAP, and Source Library "
    "fields, and triggers folder pickers"
)
def when_user_interacts_across_views_and_pickers(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    d_app: NotebookBridgeUniversalApp = context["desktop_app"]
    d_page: ft.Page = context["desktop_page"]
    m_app: NotebookBridgeUniversalApp = context["mobile_app"]

    wiz_data = _exercise_wizard_views(d_app, m_app)
    src_data = _exercise_source_library(d_app, m_app, d_page)

    d_settings = SettingsToolsView(d_app, active_section="setup")
    d_settings_trees = {}
    for sec in ("setup", "connections", "activity", "diagnostics"):
        d_settings.set_section(sec)
        d_settings_trees[sec] = d_settings.build()
    d_settings._open_imap_test_dialog()  # noqa: SLF001
    imap_dlg = (
        d_page.overlay[-1]
        if d_page.overlay and isinstance(d_page.overlay[-1], ft.AlertDialog)
        else None
    )
    if imap_dlg is not None:
        d_settings._close_dialog(imap_dlg)  # noqa: SLF001

    m_settings = SettingsToolsView(m_app, active_section="setup")
    m_settings_tree = m_settings.build()

    picker_data = _exercise_centralized_pickers(
        context, wiz_data["d_wizard"], d_settings, monkeypatch
    )

    # Ensure all 3 views are cached on d_app and verify _on_page_resized -> on_form_factor_changed
    cached_wizard = d_app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)  # noqa: SLF001
    cached_src_lib = d_app._get_or_create_view_controller(UseCaseDestination.SOURCE_LIBRARY.value)  # noqa: SLF001
    cached_settings = d_app._get_or_create_view_controller(UseCaseDestination.SETTINGS_TOOLS.value)  # noqa: SLF001
    for ctrl in (cached_wizard, cached_src_lib, cached_settings):
        if getattr(ctrl, "built_control", None) is None:
            ctrl.built_control = ctrl.build()

    d_page.width = 375
    d_app._on_page_resized()  # noqa: SLF001
    resize_mobile_state = {
        "form_factor": d_app.form_factor,
        "wizard_url_w": cached_wizard._web_url_field.width,  # noqa: SLF001
        "wizard_imap_w": cached_wizard._imap_host_field.width,  # noqa: SLF001
        "wizard_filter_w": cached_wizard._candidate_filter_field.width,  # noqa: SLF001
        "src_search_w": cached_src_lib._search_field.width,  # noqa: SLF001
        "settings_ws_w": cached_settings.workspace_dir_field.width,
    }

    d_page.width = 1280
    d_app._on_page_resized()  # noqa: SLF001
    resize_desktop_state = {
        "form_factor": d_app.form_factor,
        "wizard_url_w": cached_wizard._web_url_field.width,  # noqa: SLF001
        "wizard_imap_w": cached_wizard._imap_host_field.width,  # noqa: SLF001
        "wizard_filter_w": cached_wizard._candidate_filter_field.width,  # noqa: SLF001
        "src_search_w": cached_src_lib._search_field.width,  # noqa: SLF001
        "settings_ws_w": cached_settings.workspace_dir_field.width,
    }

    context.update(wiz_data)
    context.update(src_data)
    context.update(picker_data)
    context.update(
        {
            "d_settings": d_settings,
            "m_settings": m_settings,
            "d_settings_trees": d_settings_trees,
            "m_settings_tree": m_settings_tree,
            "imap_dlg": imap_dlg,
            "resize_mobile_state": resize_mobile_state,
            "resize_desktop_state": resize_desktop_state,
        }
    )


def _validate_input_width(
    name: str,
    ctrl_label: str,
    w: float,
    is_mobile: bool,  # noqa: FBT001
) -> str | None:
    err: str | None = None
    if ctrl_label in _FILTER_INPUT_LABELS:
        if not (180 <= w <= 240):
            err = f"{name}: filter {ctrl_label} width={w} not in 180..240"
    elif ctrl_label in _COMPACT_INPUT_LABELS:
        if not (100 <= w <= 220):
            err = f"{name}: compact {ctrl_label} width={w} not in 100..220"
    elif is_mobile:
        if not (220 <= w <= 300):
            err = f"{name}: mobile {ctrl_label} width={w} not in 220..300"
    elif not (280 <= w <= 380):
        err = f"{name}: desktop {ctrl_label} width={w} not in 280..380"
    return err


@then(
    "zero TextFields or Dropdowns collapse to zero width inside wrapped rows or scrollable columns"
)
def then_zero_collapsed_inputs(context: dict[str, Any]) -> None:
    trees: list[tuple[str, Any, bool]] = [
        ("desktop_wizard_s1", context["d_s1"], False),
        ("desktop_wizard_s2", context["d_s2"], False),
        ("desktop_wizard_s3", context["d_s3"], False),
        ("mobile_wizard_s1", context["m_s1"], True),
        ("mobile_wizard_s2", context["m_s2"], True),
        ("mobile_wizard_s3", context["m_s3"], True),
        ("desktop_source_library", context["d_src_tree"], False),
        ("mobile_source_library", context["m_src_tree"], True),
        ("mobile_settings_setup", context["m_settings_tree"], True),
    ]
    for sec, tree in context["d_settings_trees"].items():
        trees.append((f"desktop_settings_{sec}", tree, False))
    if context["imap_dlg"] is not None:
        trees.append(("settings_imap_dialog", context["imap_dlg"], False))

    all_violations: list[str] = []
    all_missing_widths: list[str] = []
    width_range_errors: list[str] = []

    for name, tree, is_mobile in trees:
        audit = _audit_layout_tree(tree, name)
        all_violations.extend(audit["violations"])
        all_missing_widths.extend(audit["missing_widths"])
        for ctrl_label, w in audit["input_widths"]:
            err = _validate_input_width(name, ctrl_label, w, is_mobile)
            if err is not None:
                width_range_errors.append(err)

    assert not all_violations, "expand=True violations:\n" + "\n".join(all_violations)
    assert not all_missing_widths, "Missing explicit widths:\n" + "\n".join(all_missing_widths)
    assert not width_range_errors, "Input width range errors:\n" + "\n".join(width_range_errors)

    rm = context["resize_mobile_state"]
    assert rm["form_factor"] == "MOBILE"
    assert 220 <= rm["wizard_url_w"] <= 300
    assert 220 <= rm["wizard_imap_w"] <= 300
    assert 180 <= rm["wizard_filter_w"] <= 240
    assert 180 <= rm["src_search_w"] <= 240
    assert 220 <= rm["settings_ws_w"] <= 300

    rd = context["resize_desktop_state"]
    assert rd["form_factor"] == "DESKTOP"
    assert 280 <= rd["wizard_url_w"] <= 380
    assert 280 <= rd["wizard_imap_w"] <= 380
    assert 180 <= rd["wizard_filter_w"] <= 240
    assert 180 <= rd["src_search_w"] <= 240
    assert 280 <= rd["settings_ws_w"] <= 380

    d_wiz: AddSyncWizardView = context["d_wizard"]
    assert d_wiz._web_url_field.value == "https://docs.python.org/3/"  # noqa: SLF001
    assert d_wiz._media_url_field.value == "https://www.youtube.com/watch?v=abc123"  # noqa: SLF001
    assert d_wiz._imap_host_field.value == "imap.fastmail.com"  # noqa: SLF001
    assert d_wiz._imap_user_field.value == "researcher@example.com"  # noqa: SLF001
    assert d_wiz._imap_pass_field.value == "app-secret-123"  # noqa: SLF001
    assert d_wiz._imap_subject_field.value == "Quarterly Digest"  # noqa: SLF001
    assert context["d_src_lib"]._search_field.value == "Architecture"  # noqa: SLF001


@then(
    "every multi-select chip row wraps cleanly within viewport bounds without horizontal clipping"
)
def then_multi_select_chips_wrap_cleanly(context: dict[str, Any]) -> None:
    d_wiz: AddSyncWizardView = context["d_wizard"]
    m_app: NotebookBridgeUniversalApp = context["mobile_app"]
    d_app: NotebookBridgeUniversalApp = context["desktop_app"]

    assert d_app.form_factor == "DESKTOP"
    assert m_app.form_factor == "MOBILE"

    chip_row = d_wiz._source_chips_row  # noqa: SLF001
    assert chip_row.wrap is True
    assert chip_row.spacing == 8
    assert chip_row.run_spacing == 8

    src_audit = _audit_layout_tree(context["d_src_tree"], "desktop_source_library")
    assert len(src_audit["wrapped_rows"]) >= 3
    for row in src_audit["wrapped_rows"]:
        assert row.wrap is True
        assert row.spacing == 8
        assert row.run_spacing in (8, 16)

    imap_panel = d_wiz._build_imap_panel()  # noqa: SLF001
    imap_audit = _audit_layout_tree(imap_panel, "wizard_imap_panel")
    assert len(imap_audit["wrapped_rows"]) >= 3
    for row in imap_audit["wrapped_rows"]:
        assert row.wrap is True
        assert row.spacing == 8
        assert row.run_spacing == 8

    setup_audit = _audit_layout_tree(context["d_settings_trees"]["setup"], "desktop_settings_setup")
    assert len(setup_audit["wrapped_rows"]) >= 4
    for row in setup_audit["wrapped_rows"]:
        assert row.wrap is True
        assert row.spacing == 8
        assert row.run_spacing == 8


@then(
    "a single centralized FilePicker registered on NotebookBridgeUniversalApp handles "
    "concurrent triggers safely across views"
)
def then_centralized_file_picker_handles_concurrent_triggers(context: dict[str, Any]) -> None:
    d_app: NotebookBridgeUniversalApp = context["desktop_app"]
    d_page: ft.Page = context["desktop_page"]
    d_settings: SettingsToolsView = context["d_settings"]
    d_wizard: AddSyncWizardView = context["d_wizard"]

    assert hasattr(d_app, "ensure_file_picker")
    assert hasattr(d_app, "pick_directory")
    assert hasattr(d_app, "pick_files")
    assert hasattr(d_app, "_picker_in_flight")

    service_pickers = [s for s in d_page.services if isinstance(s, ft.FilePicker)]
    overlay_pickers = [o for o in d_page.overlay if isinstance(o, ft.FilePicker)]
    assert len(service_pickers) + len(overlay_pickers) == 1

    assert not isinstance(getattr(d_settings, "_workspace_picker", None), ft.FilePicker)
    assert not isinstance(getattr(d_settings, "_state_picker", None), ft.FilePicker)
    assert not isinstance(getattr(d_settings, "_downloads_picker", None), ft.FilePicker)

    assert isinstance(context["overlay_picker"], ft.FilePicker)
    assert context["overlay_picker"] in context["mock_overlay_page"].overlay

    assert context["first_pick_accepted"] is True
    assert context["in_flight_during_wait"] is True
    assert context["concurrent_rejected"] is False
    assert context["dir_cancel_accepted"] is True
    assert context["in_flight_after_dir_cancel"] is False
    assert context["file_cancel_accepted"] is True
    assert context["in_flight_after_file_cancel"] is False
    assert context["post_cancel_files_accepted"] is True
    assert [Path(p) for p in context["picked_file_results"]] == [context["sample_file"]]
    assert d_app._picker_in_flight is False  # noqa: SLF001
    assert Path(str(d_wizard._file_path_field.value)) == context["picked_scan_dir"]  # noqa: SLF001

    assert context["second_pick_accepted"] is True
    assert Path(str(d_settings.workspace_dir_field.value)) == context["picked_ws_dir"]


@then("clicking an entry in Source Library opens a readable full-content Markdown reader dialog")
def then_source_library_opens_reader_dialog(context: dict[str, Any]) -> None:
    d_app: NotebookBridgeUniversalApp = context["desktop_app"]
    src_texts = _collect_all_text(context["d_src_tree"])
    joined_src = "\n".join(src_texts)

    assert "NotebookLM" in joined_src
    assert "Research Notebook" in joined_src
    assert "Obsidian" in joined_src
    assert "WorkVault/Research" in joined_src

    reader_dlg: ft.AlertDialog | None = context["reader_dlg"]
    assert isinstance(reader_dlg, ft.AlertDialog)
    dlg_texts = _collect_all_text(reader_dlg)
    joined_dlg = "\n".join(dlg_texts)
    assert "Architecture Notes" in joined_dlg
    assert "Ada Lovelace" in joined_dlg
    assert "Body details for full reader inspection across multiple synced targets." in joined_dlg

    assert any(d.id == "src_arch_001" for d in d_app.workspace_state.extracted_documents)
    assert any(
        c.get("id") == "src_arch_001" and c.get("selected") is True
        for c in d_app.workspace_state.candidate_sources
    )
    assert d_app.active_view == UseCaseDestination.ADD_SYNC_SOURCES.value
    cached_wiz = d_app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
    assert cached_wiz._footer_staged_text.value == "1 sources staged"  # noqa: SLF001
    screen1_texts = "\n".join(_collect_all_text(cached_wiz.built_control))
    assert "1 sources staged" in screen1_texts
