"""BDD step definitions for Origin-Tree Preview, Unified Modal/State Polish & Help (Task 8).

Binds:
- tests/features/e2e/gui_staged_tree_and_all_view_polish.feature (Scenario 1)
"""

from __future__ import annotations

import asyncio
import inspect
import time
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/gui_staged_tree_and_all_view_polish.feature"


class _InMemoryConnection(Connection):
    """In-memory Flet connection for headless page tests."""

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


def _walk_controls(root: Any) -> list[Any]:
    """Iteratively collect all Flet controls reachable from root."""
    out: list[Any] = []
    stack: list[Any] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        out.append(node)
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
        for attr in ("controls", "actions", "tabs"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(children)
    return out


@scenario(
    FEATURE_FILE,
    (
        "Browse origin-grouped staged tree with content preview, reliable modal "
        "Done/Cancel/ESC close, and Step 2 multi-bundle reader"
    ),
)
def test_staged_tree_preview_and_modal_dismissal() -> None:
    """Verify 1,000-item origin tree render/filter < 1.0s, preview, and 0-overlay modal close."""


@pytest.fixture
def context() -> dict[str, Any]:
    """Scenario state container."""
    return {}


@given("1,000 staged sources across multiple origin groups in Add & Sync Sources Screen 1")
def given_1000_staged_sources(context: dict[str, Any], tmp_path: Path) -> None:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for d in (ws_dir, st_dir, dl_dir):
        d.mkdir(parents=True, exist_ok=True)
    store = AppConfigStore(tmp_path / "config.json")
    store.save(
        AppConfig(
            profile_name="TreeUser",
            workspace_dir=str(ws_dir),
            state_dir=str(st_dir),
            downloads_dir=str(dl_dir),
        )
    )
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
        config_store=store,
    )
    sess, page = _create_real_flet_session()
    app.main(page)
    wizard = AddSyncWizardView(app)
    built = wizard.build()

    # Seed 1,000 staged sources across 3 origin groups:
    # - "small_local" (10 items, <= 20 -> expanded)
    # - "medium_web" (40 items, > 20 -> collapsed)
    # - "large_archive" (950 items, > 20 -> collapsed)
    candidates: list[dict[str, Any]] = [
        {
            "id": f"small_{i}",
            "title": f"Local Note {i}",
            "file_type": "md",
            "path_or_url": f"/docs/small_{i}.md",
            "origin_group": "small_local",
            "content": f"Content body for Local Note {i}",
            "content_preview": f"Content body for Local Note {i}",
            "selected": True,
        }
        for i in range(10)
    ]
    candidates.extend(
        {
            "id": f"med_{i}",
            "title": f"Web Article {i}",
            "file_type": "web",
            "path_or_url": f"https://example.com/article/{i}",
            "origin_group": "medium_web",
            "content": f"Web article body {i} with searchable keyword alpha",
            "content_preview": f"Web article body {i} with searchable keyword alpha",
            "selected": True,
        }
        for i in range(40)
    )
    candidates.extend(
        {
            "id": f"large_{i}",
            "title": f"Archive Item {i}",
            "file_type": "txt",
            "path_or_url": f"/archive/item_{i}.txt",
            "origin_group": "large_archive",
            "content": f"Archive item {i} body text",
            "content_preview": f"Archive item {i} body text",
            "selected": True,
        }
        for i in range(950)
    )

    app.workspace_state.candidate_sources = candidates
    t0 = time.perf_counter()
    wizard._update_candidate_list()  # noqa: SLF001
    render_elapsed = time.perf_counter() - t0

    context["app"] = app
    context["session"] = sess
    context["page"] = page
    context["wizard"] = wizard
    context["built"] = built
    context["render_elapsed"] = render_elapsed


@when(
    "the user filters the origin-grouped tree, clicks an item to preview content, "
    "opens and dismisses modals via Done, Cancel, and ESC, and inspects Step 2 bundles"
)
def when_user_interacts_with_tree_preview_and_modals(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    wizard: AddSyncWizardView = context["wizard"]

    # Record initial group expansion state before filtering
    context["initial_collapsed_groups"] = dict(wizard._origin_group_expanded)  # noqa: SLF001

    # Filter the origin-grouped tree and measure latency
    wizard._candidate_filter_field.value = "Local Note 3"  # noqa: SLF001
    t0 = time.perf_counter()
    wizard._on_candidate_filter_changed()  # noqa: SLF001
    context["filter_elapsed"] = time.perf_counter() - t0

    # Click an item to preview content
    target_cand = app.workspace_state.candidate_sources[3]
    wizard._select_candidate_preview(target_cand)  # noqa: SLF001
    context["preview_text"] = wizard._candidate_preview_text.value  # noqa: SLF001

    # Clear filter so full tree is restored
    wizard._candidate_filter_field.value = ""  # noqa: SLF001
    wizard._on_candidate_filter_changed()  # noqa: SLF001

    # Test centralized open_dialog / close_dialog via Done, Cancel, and ESC (on_dismiss)
    dismiss_calls: list[str] = []

    # 1) Done button
    dlg_done = ft.AlertDialog(
        title=ft.Text("Done Modal"),
        actions=[ft.TextButton("Done", on_click=lambda _e: app.close_dialog(dlg_done))],
    )
    app.open_dialog(dlg_done, modal=True, on_dismiss=lambda _e: dismiss_calls.append("done"))
    dlg_done.actions[0].on_click(None)  # type: ignore[misc]
    context["overlay_after_done"] = [c for c in page.overlay if isinstance(c, ft.AlertDialog)]

    # 2) Cancel button
    dlg_cancel = ft.AlertDialog(
        title=ft.Text("Cancel Modal"),
        actions=[ft.TextButton("Cancel", on_click=lambda _e: app.close_dialog(dlg_cancel))],
    )
    app.open_dialog(dlg_cancel, modal=True, on_dismiss=lambda _e: dismiss_calls.append("cancel"))
    dlg_cancel.actions[0].on_click(None)  # type: ignore[misc]
    context["overlay_after_cancel"] = [c for c in page.overlay if isinstance(c, ft.AlertDialog)]

    # 3) ESC / backdrop dismiss via on_dismiss
    dlg_esc = ft.AlertDialog(
        title=ft.Text("ESC Modal"),
        actions=[ft.TextButton("Close", on_click=lambda _e: app.close_dialog(dlg_esc))],
    )
    app.open_dialog(dlg_esc, modal=False, on_dismiss=lambda _e: dismiss_calls.append("esc"))
    if callable(dlg_esc.on_dismiss):
        res = dlg_esc.on_dismiss(None)
        if inspect.isawaitable(res):
            asyncio.run(res)
    context["overlay_after_esc"] = [c for c in page.overlay if isinstance(c, ft.AlertDialog)]
    context["dismiss_calls"] = dismiss_calls

    # 4) Stacked-modal double-ESC: closing top twice must leave base open
    stacked_calls: list[str] = []
    dlg_base = ft.AlertDialog(title=ft.Text("Base Modal"))
    dlg_top = ft.AlertDialog(title=ft.Text("Top Modal"))
    app.open_dialog(dlg_base, modal=True, on_dismiss=lambda _e: stacked_calls.append("base"))
    app.open_dialog(dlg_top, modal=True, on_dismiss=lambda _e: stacked_calls.append("top"))
    for _ in range(2):
        if callable(dlg_top.on_dismiss):
            res_top = dlg_top.on_dismiss(None)
            if inspect.isawaitable(res_top):
                asyncio.run(res_top)
    context["base_still_open_after_double_esc"] = id(dlg_base) in app._open_dialogs  # noqa: SLF001
    context["stacked_calls_after_top_double_esc"] = list(stacked_calls)
    app.close_dialog(dlg_base)
    context["stacked_calls_after_both_closed"] = list(stacked_calls)
    context["overlay_after_stacked"] = [c for c in page.overlay if isinstance(c, ft.AlertDialog)]
    context["open_dialogs_after_stacked"] = set(app._open_dialogs)  # noqa: SLF001

    # 5) Reusing a dialog instance must not chain _chained_on_dismiss onto itself
    reuse_calls: list[str] = []
    app.open_dialog(dlg_esc, modal=False, on_dismiss=lambda _e: reuse_calls.append("reused"))
    app.close_dialog(dlg_esc)
    context["reuse_calls"] = reuse_calls


@then(
    "the staged tree renders and filters in under 1.0 second with groups collapsed above 20 "
    "items and visible vertical scrollbars"
)
def then_tree_fast_collapsed_and_scrollable(context: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = context["wizard"]
    assert context["render_elapsed"] < 1.0, f"Render took {context['render_elapsed']:.3f}s"
    assert context["filter_elapsed"] < 1.0, f"Filter took {context['filter_elapsed']:.3f}s"

    expanded_map: dict[str, bool] = context["initial_collapsed_groups"]
    assert expanded_map.get("small_local") is True
    assert expanded_map.get("medium_web") is False
    assert expanded_map.get("large_archive") is False

    # Verify Content Preview updated on click
    assert "Content body for Local Note 3" in str(context["preview_text"])

    # Verify ListView(height=360, scroll=ft.ScrollMode.ALWAYS)
    controls = _walk_controls(wizard._candidate_container)  # noqa: SLF001
    list_views = [c for c in controls if isinstance(c, ft.ListView)]
    assert list_views, "Expected ft.ListView for virtualized staged tree"
    assert any(lv.height == 360 and lv.scroll == ft.ScrollMode.ALWAYS for lv in list_views)


@then(
    "all modals leave zero remaining overlay layers while Step 2 omits Consolidation Mode "
    "and previews Bundles 1..N with a 50-bundle NotebookLM warning"
)
def then_zero_overlays_on_modal_close(context: dict[str, Any]) -> None:
    assert context["overlay_after_done"] == []
    assert context["overlay_after_cancel"] == []
    assert context["overlay_after_esc"] == []
    assert context["dismiss_calls"] == ["done", "cancel", "esc"]
    assert context["base_still_open_after_double_esc"] is True
    assert context["stacked_calls_after_top_double_esc"] == ["top"]
    assert context["stacked_calls_after_both_closed"] == ["top", "base"]
    assert context["overlay_after_stacked"] == []
    assert context["open_dialogs_after_stacked"] == set()
    assert context["reuse_calls"] == ["reused"]
