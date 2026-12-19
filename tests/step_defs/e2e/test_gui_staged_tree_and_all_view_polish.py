"""BDD step definitions for Origin-Tree Preview, Unified Modal/State Polish & Help (Tasks 8-9).

Binds:
- tests/features/e2e/gui_staged_tree_and_all_view_polish.feature (Scenarios 1 & 2)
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

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView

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

    # 6) Step 2: omit Consolidation Mode, collapsible Verification & Bundle Metrics,
    #    Bundle 1..N reader, and >50-bundle NotebookLM advisory
    step2_tree = wizard._build_screen2()  # noqa: SLF001
    step2_controls = _walk_controls(step2_tree)
    step2_labels = [
        str(getattr(c, "label", "") or "") for c in step2_controls if getattr(c, "label", None)
    ]
    context["step2_labels"] = step2_labels
    context["step2_has_expansion_tile"] = any(
        isinstance(c, ft.ExpansionTile) for c in step2_controls
    )

    # Build 51 small bundles by setting max_words=5 and >50 distinct sources
    wizard.max_words = 5
    wizard._max_words_field.value = "5"  # noqa: SLF001
    app.workspace_state.candidate_sources = [
        {
            "id": f"b_{i}",
            "title": f"Bundle Source {i}",
            "file_type": "md",
            "path_or_url": f"/docs/b_{i}.md",
            "origin_group": "small_local",
            "content": f"Distinct content words alpha beta gamma delta epsilon zeta {i} " * 3,
            "content_preview": f"Distinct content {i}",
            "selected": True,
        }
        for i in range(55)
    ]
    wizard.build_and_verify_bundles()
    wizard.open_bundle_inspector()
    context["step2_bundle_count"] = len(wizard.wizard_state.compacted_bundles)
    context["step2_over_50_advisory_visible"] = bool(
        getattr(wizard, "_step2_bundle_limit_advisory", None)
        and wizard._step2_bundle_limit_advisory.visible  # noqa: SLF001
    )
    bundle_dd = getattr(wizard, "_bundle_selector_dd", None)
    context["bundle_selector_options_count"] = len(bundle_dd.options) if bundle_dd else 0
    if bundle_dd is not None and len(bundle_dd.options) > 1:
        wizard._select_inspected_bundle(1)  # noqa: SLF001
        context["bundle_2_reader_text"] = wizard._bundle_reader_text.value  # noqa: SLF001
    else:
        context["bundle_2_reader_text"] = ""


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

    step2_labels: list[str] = context["step2_labels"]
    assert "Consolidation Mode" not in step2_labels
    assert "Source Library (Always Saved Uncompacted)" not in step2_labels
    assert context["step2_has_expansion_tile"] is True
    assert context["step2_bundle_count"] > 50
    assert context["step2_over_50_advisory_visible"] is True
    assert context["bundle_selector_options_count"] == context["step2_bundle_count"]
    assert "Bundle 2" in str(context["bundle_2_reader_text"])


@scenario(
    FEATURE_FILE,
    (
        "Enforce empty/in-flight button guards, JIT notebook picker, plain-English error "
        "recovery, and Help/(i) guidance across all 5 views"
    ),
)
def test_all_view_guards_jit_errors_and_help() -> None:
    """Verify empty/in-flight guards, JIT prompt, FriendlyErrorTranslator, and HelpLinker."""


@given("a user navigating all 5 primary views in NotebookBridgeUniversalApp")
def given_user_navigating_5_views(context: dict[str, Any], tmp_path: Path) -> None:
    ws_dir = tmp_path / "ws"
    st_dir = tmp_path / "st"
    dl_dir = tmp_path / "dl"
    for d in (ws_dir, st_dir, dl_dir):
        d.mkdir(parents=True, exist_ok=True)
    store = AppConfigStore(tmp_path / "config.json")
    store.save(
        AppConfig(
            profile_name="AllViewUser",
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
    context["app"] = app
    context["session"] = sess
    context["page"] = page


@when(
    "the user checks empty selections, triggers in-flight remote actions, selects "
    "unauthenticated connected apps, and clicks Help or (i) contextual icons"
)
def when_user_exercises_all_5_views(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    wizard = AddSyncWizardView(app)
    wizard.build()
    src_lib = SourceLibraryView(app)
    src_lib.build()
    compact = CompactNotebookView(app)
    compact.build()
    merge = MergeNotebooksView(app)
    merge.build()
    settings = SettingsToolsView(app)
    settings.build()

    # 1) Empty selection button guards
    context["src_lib_stage_label"] = src_lib._add_to_notebooks_btn.content  # noqa: SLF001
    context["src_lib_empty_disabled"] = {
        "stage": src_lib._add_to_notebooks_btn.disabled,  # noqa: SLF001
        "remove": src_lib._remove_from_notebook_btn.disabled,  # noqa: SLF001
        "delete": src_lib._delete_locally_btn.disabled,  # noqa: SLF001
    }
    context["merge_empty_disabled"] = merge._execute_merge_button.disabled  # noqa: SLF001
    context["merge_cta_label"] = merge._execute_merge_button.content  # noqa: SLF001
    context["compact_empty_disabled"] = compact.execute_button.disabled

    # 2) ScrollMode.ALWAYS across scrollable views
    context["compact_scroll"] = compact.build().scroll  # type: ignore[union-attr]
    context["merge_scroll"] = merge.build().scroll  # type: ignore[union-attr]
    context["src_lib_scroll"] = src_lib.build().content.scroll  # type: ignore[union-attr]

    # 3) Step 3 Ingestion Mode & JIT sign-in prompt when NotebookLM selected
    wizard.state.auth_required = True
    wizard.dest_notebooklm = True
    wizard._refresh_jit_panels()  # noqa: SLF001
    step3_controls = _walk_controls(wizard._build_screen3())  # noqa: SLF001
    step3_labels = [
        str(getattr(c, "label", "") or "") for c in step3_controls if getattr(c, "label", None)
    ]
    context["step3_has_ingestion_mode"] = "Ingestion Mode" in step3_labels
    context["wizard_jit_signin_visible"] = wizard._notebooklm_note_container.visible  # noqa: SLF001
    nlm_controls = _walk_controls(wizard._notebooklm_note_container)  # noqa: SLF001
    context["wizard_jit_has_signin_btn"] = any(
        isinstance(c, ft.FilledButton) and "Sign In" in str(getattr(c, "content", ""))
        for c in nlm_controls
    )

    # 4) FriendlyErrorTranslator across all 5 views
    sample_err = ValidationError("Check target settings")
    wizard.record_error(sample_err, wizard._process_feedback_text)  # noqa: SLF001
    src_lib.record_error(sample_err, src_lib._status_text)  # noqa: SLF001
    compact.record_error(sample_err, compact.status_text)
    merge._record_error(sample_err)  # noqa: SLF001
    settings.record_error(sample_err, settings.status_text)
    context["error_texts"] = [
        str(wizard._process_feedback_text.value),  # noqa: SLF001
        str(src_lib._status_text.value),  # noqa: SLF001
        str(compact.status_text.value),
        str(merge._status_text.value),  # noqa: SLF001
        str(settings.status_text.value),
    ]

    # 5) SettingsToolsView Whisper Model Size & Google AI Studio API Key
    settings_controls = _walk_controls(settings.build())
    settings_labels = [
        str(getattr(c, "label", "") or "") for c in settings_controls if getattr(c, "label", None)
    ]
    context["settings_labels"] = settings_labels

    # 6) HelpLinker primary targets -> docs/HELP_GUI.md
    opened_urls: list[str] = []
    linker = HelpLinker(browser_opener=lambda url: opened_urls.append(url) or True)
    primary_topics = [
        HelpTopic.ADD_SYNC_SOURCES,
        HelpTopic.SOURCE_LIBRARY,
        HelpTopic.COMPACT_NOTEBOOK,
        HelpTopic.MERGE_NOTEBOOKS,
        HelpTopic.SETTINGS_TOOLS,
    ]
    context["help_urls"] = [linker.get_documentation_url(t) for t in primary_topics]
    context["help_markdowns"] = [linker.get_help_markdown(t) for t in primary_topics]
    context["info_topic_md"] = linker.get_help_markdown("step-2-clean-compact-inspect")
    app._help_linker = linker  # noqa: SLF001
    app.navigate_to_view(UseCaseDestination.SOURCE_LIBRARY.value)
    app.open_contextual_guide()
    context["src_lib"] = src_lib
    context["compact"] = compact
    context["wizard"] = wizard
    context["opened_urls"] = opened_urls


@then(
    "empty and in-flight buttons remain disabled until ready, errors render plain-English "
    "recovery guidance, and Help opens docs/HELP_GUI.md sections"
)
def then_all_5_views_polished_and_help_linked(context: dict[str, Any]) -> None:
    assert str(context["src_lib_stage_label"]) == "Stage Selected Sources"
    assert context["src_lib_empty_disabled"] == {
        "stage": True,
        "remove": True,
        "delete": True,
    }
    assert context["merge_empty_disabled"] is True
    assert str(context["merge_cta_label"]) == "Preview Merge Plan (No Changes Saved)"
    assert context["compact_empty_disabled"] is True

    # In-flight disabled guards (_is_mutating & is_compacting)
    src_lib = context["src_lib"]
    src_lib._selected_entry_ids.add("dummy-id")  # noqa: SLF001
    src_lib._is_mutating = True  # noqa: SLF001
    src_lib._update_selection_totals()  # noqa: SLF001
    assert src_lib._add_to_notebooks_btn.disabled is True  # noqa: SLF001
    src_lib._is_mutating = False  # noqa: SLF001
    src_lib._selected_entry_ids.discard("dummy-id")  # noqa: SLF001
    src_lib._update_selection_totals()  # noqa: SLF001

    compact = context["compact"]
    compact.is_compacting = True
    compact.set_selected_notebook(compact.get_selected_notebook_name())
    assert compact.execute_button.disabled is True
    compact.is_compacting = False
    compact.set_selected_notebook(compact.get_selected_notebook_name())

    # Step 3 >50 NotebookLM bundle limit guard
    wizard = context["wizard"]
    prev_dest_nlm = wizard.dest_notebooklm
    prev_bundles = list(wizard.wizard_state.compacted_bundles)
    prev_chk = wizard._nlm_over_50_confirm_chk.value  # noqa: SLF001
    try:
        wizard.dest_notebooklm = True
        wizard.wizard_state.compacted_bundles = ["b"] * 51  # type: ignore[list-item]
        wizard._nlm_over_50_confirm_chk.value = False  # noqa: SLF001
        assert wizard._blocks_over_notebooklm_limit() is True  # noqa: SLF001
        wizard._nlm_over_50_confirm_chk.value = True  # noqa: SLF001
        assert wizard._blocks_over_notebooklm_limit() is False  # noqa: SLF001
    finally:
        wizard.dest_notebooklm = prev_dest_nlm
        wizard.wizard_state.compacted_bundles = prev_bundles
        wizard._nlm_over_50_confirm_chk.value = prev_chk  # noqa: SLF001

    assert context["compact_scroll"] == ft.ScrollMode.ALWAYS
    assert context["merge_scroll"] == ft.ScrollMode.ALWAYS
    assert context["src_lib_scroll"] == ft.ScrollMode.ALWAYS

    assert context["step3_has_ingestion_mode"] is True
    assert context["wizard_jit_signin_visible"] is True
    assert context["wizard_jit_has_signin_btn"] is True

    for msg in context["error_texts"]:
        assert "Validation Failed" in msg or "Check the highlighted settings" in msg
        assert "Traceback" not in msg

    settings_labels: list[str] = context["settings_labels"]
    assert "Whisper Model Size" in settings_labels
    assert any("Google AI Studio API Key" in lbl for lbl in settings_labels)

    for url in context["help_urls"]:
        assert "HELP_GUI.md#" in url
    for md in context["help_markdowns"]:
        assert len(md) > 40
        assert "No detailed documentation section found" not in md
    assert "Build & Verify Bundles" in str(context["info_topic_md"])
    assert context["opened_urls"]
    assert "HELP_GUI.md#source-library" in context["opened_urls"][0]
