"""BDD step definitions for 38.1 3-Screen Add & Sync Sources Wizard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination, WizardState
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

FEATURE_FILE = "../../features/e2e/wizard_navigation_and_scroll.feature"


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page]:
    conn = _InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page


def _walk_controls(root: Any) -> list[ft.Control]:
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
        for attr in ("controls", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title", "label", "leading", "trailing"):
            child = getattr(node, attr, None)
            if isinstance(child, ft.Control):
                stack.append(child)
    return visited


def _collect_all_text(root: Any) -> list[str]:
    texts: list[str] = []
    for ctrl in _walk_controls(root):
        for attr in ("value", "label", "tooltip", "semantics_label", "hint_text"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str) and val.strip():
                texts.append(val)
        content = getattr(ctrl, "content", None)
        if isinstance(content, str) and content.strip():
            texts.append(content)
    return texts


@scenario(
    FEATURE_FILE,
    "Navigate 3-screen Add & Sync Sources wizard with Back/Next and visible scrollbars",
)
def test_navigate_3screen_wizard_and_scroll() -> None:
    """Scenario: Navigate 3-screen Add & Sync Sources wizard with Back/Next."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("the NotebookBridge universal GUI launches onto Add & Sync Sources")
def launch_onto_add_sync_sources(context: dict[str, Any], tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    store = AppConfigStore(cfg_file)
    cfg = store.load()
    cfg.workspace_dir = str(tmp_path / "workspace")
    cfg.state_dir = str(tmp_path / "state")
    cfg.downloads_dir = str(tmp_path / "downloads")
    Path(cfg.workspace_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.state_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.downloads_dir).mkdir(parents=True, exist_ok=True)
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store, headless=True)
    sess, page = _create_real_flet_session()
    app.main(page)

    assert app.active_view == UseCaseDestination.ADD_SYNC_SOURCES.value
    assert app.workspace_state.active_notebook == ""

    ctrl = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)  # noqa: SLF001
    assert isinstance(ctrl, AddSyncWizardView)

    context["app"] = app
    context["page"] = page
    context["sess"] = sess
    context["view"] = ctrl
    context["tmp_path"] = tmp_path


@when(
    "the user inspects the shell header and steps through Screen 1, Screen 2, and Screen 3 "
    "using Back and Next"
)
def inspect_and_step_through_wizard(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    view: AddSyncWizardView = context["view"]
    tmp_path: Path = context["tmp_path"]

    # Capture shell texts before mutating
    shell_texts: list[str] = []
    for ctrl in page.controls:
        shell_texts.extend(_collect_all_text(ctrl))
    context["shell_texts"] = shell_texts
    context["has_context_bar"] = (
        hasattr(app, "_context_bar_container")
        and getattr(app, "_context_bar_container", None) is not None
    )
    context["has_active_nb_field"] = (
        hasattr(app, "_active_notebook_field")
        and getattr(app, "_active_notebook_field", None) is not None
    )

    # Screen 1 layout & scroll inspection
    assert isinstance(view.wizard_state, WizardState)
    assert view.wizard_state.current_step == 1
    s1_tree = view.build()
    context["s1_visible"] = view._screen1_container.visible  # noqa: SLF001
    context["s1_controls"] = _walk_controls(s1_tree)
    context["s1_texts"] = _collect_all_text(s1_tree)
    context["s1_scroll_columns"] = [
        c
        for c in context["s1_controls"]
        if isinstance(c, ft.Column)
        and c.scroll in (ft.ScrollMode.ALWAYS, ft.ScrollMode.AUTO, ft.ScrollMode.ADAPTIVE)
    ]

    # Retain typed input across Back/Next
    view.toggle_source_type("Web URLs & Crawls", enabled=True)
    view._web_url_field.value = "https://example.com/retained-url"  # noqa: SLF001

    # Stage a local source on Screen 1
    sample_doc = tmp_path / "wizard_note.md"
    sample_doc.write_text("# Wizard Note\nLossless verification test content.", encoding="utf-8")
    view._file_path_field.value = str(sample_doc)  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001
    context["staged_footer_after_add"] = view._footer_staged_text.value  # noqa: SLF001

    # Open Review Staged dialog and verify isolated control instance
    view._review_staged_btn.on_click(None)  # noqa: SLF001
    dialogs = getattr(getattr(page, "_dialogs", None), "controls", None) or page.overlay
    review_dlg = view._active_review_dialog or dialogs[-1]  # noqa: SLF001
    assert isinstance(review_dlg, ft.AlertDialog)
    context["review_dialog_content_is_distinct"] = (
        review_dlg.content is not view._candidate_container  # noqa: SLF001
    )
    inline_ids = {id(c) for c in _walk_controls(view._candidate_container)}  # noqa: SLF001
    dialog_ids = {id(c) for c in _walk_controls(review_dlg.content)}
    context["review_dialog_disjoint_controls"] = inline_ids.isdisjoint(dialog_ids)
    view._close_review_staged_dialog()  # noqa: SLF001

    # Step to Screen 2 via Next CTA
    view._next_to_step2_btn.on_click(None)  # noqa: SLF001
    context["step_after_next1"] = view.wizard_state.current_step
    context["s2_visible"] = view._screen2_container.visible  # noqa: SLF001
    context["s2_next_disabled_before_verify"] = bool(view._next_to_step3_btn.disabled)  # noqa: SLF001

    # Build & Verify Bundles on Screen 2
    view.build_and_verify_bundles()
    context["s2_next_disabled_after_verify"] = bool(view._next_to_step3_btn.disabled)  # noqa: SLF001
    context["s2_verification_report"] = view.wizard_state.verification_report
    context["s2_bundles"] = list(view.wizard_state.compacted_bundles)

    # Open Inspect Compacted Content
    view.open_bundle_inspector()
    context["s2_inspected_text"] = view.get_inspected_bundle_markdown()

    # Step to Screen 3 via Next CTA
    view._next_to_step3_btn.on_click(None)  # noqa: SLF001
    context["step_after_next2"] = view.wizard_state.current_step
    context["s3_visible"] = view._screen3_container.visible  # noqa: SLF001
    context["s3_audit_report"] = view.wizard_state.audit_report
    context["s3_texts"] = _collect_all_text(view._screen3_container)  # noqa: SLF001

    # Verify Metadata Audit modal can be opened from Screen 3
    audit_dlg = view._open_metadata_audit_modal()  # noqa: SLF001
    audit_dialogs = getattr(getattr(page, "_dialogs", None), "controls", None) or page.overlay
    context["audit_modal_opened"] = (
        isinstance(audit_dlg, ft.AlertDialog) and audit_dlg in audit_dialogs
    )
    view._close_dialog(audit_dlg)  # noqa: SLF001

    # Verify sync_to_targets guards exceptions and resets progress bar
    class _SimulatedWriteError(OSError):
        """Simulated filesystem write failure."""

    class _FailingSourceLib:
        def write_source(self, *_args: Any, **_kwargs: Any) -> Path:
            raise _SimulatedWriteError

    prev_svc = getattr(app, "source_library_service", None)
    app.source_library_service = _FailingSourceLib()  # type: ignore[assignment]
    try:
        failed_sync_res = view.sync_to_targets()
        context["failed_sync_result"] = failed_sync_res
        context["failed_sync_error_recorded"] = view.state.last_error is not None
        context["failed_sync_feedback"] = str(view._export_feedback_text.value or "")  # noqa: SLF001
        context["failed_sync_progress_visible"] = bool(view._step3_progress.visible)  # noqa: SLF001
    finally:
        app.source_library_service = prev_svc  # type: ignore[assignment]
        view.state.last_error = None
        view._error_card_container.visible = False  # noqa: SLF001
        view._error_card_container.content = None  # noqa: SLF001
        view._export_feedback_text.value = ""  # noqa: SLF001

    # Step Back to Screen 2, then Back to Screen 1
    view._back_to_step2_btn.on_click(None)  # noqa: SLF001
    context["step_after_back1"] = view.wizard_state.current_step
    view._back_to_step1_btn.on_click(None)  # noqa: SLF001
    context["step_after_back2"] = view.wizard_state.current_step
    context["retained_web_url"] = view._web_url_field.value  # noqa: SLF001

    # Mutate Screen 1 staged sources and confirm Screen 2 bundle invalidation
    extra_doc = tmp_path / "wizard_note_2.md"
    extra_doc.write_text("# Second Note\nInvalidates old bundles.", encoding="utf-8")
    view._file_path_field.value = str(extra_doc)  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001
    context["bundles_after_s1_mutation"] = list(view.wizard_state.compacted_bundles)
    context["report_after_s1_mutation"] = view.wizard_state.verification_report
    context["s2_next_disabled_after_mutation"] = bool(view._next_to_step3_btn.disabled)  # noqa: SLF001


@then('no "Active Notebook" top bar or "NotebookBridge Sync" default appears anywhere in the shell')
def assert_no_active_notebook_or_default(context: dict[str, Any]) -> None:
    assert context["has_context_bar"] is False
    assert context["has_active_nb_field"] is False
    joined = "\n".join(context["shell_texts"] + context["s1_texts"])
    assert "Active Notebook" not in joined
    assert "NotebookBridge Sync" not in joined


@then(
    "Screen 1 displays wrapped source-type chips and a sticky bottom footer with live staged "
    'count and "Next: Clean & Inspect"'
)
def assert_screen1_wrapped_chips_and_sticky_footer(context: dict[str, Any]) -> None:
    view: AddSyncWizardView = context["view"]
    assert context["s1_visible"] is True
    assert context["review_dialog_content_is_distinct"] is True
    assert context["review_dialog_disjoint_controls"] is True
    assert view._source_chips_row.wrap is True  # noqa: SLF001
    assert len(view._source_chips_row.controls) >= 8  # noqa: SLF001
    assert context["s1_scroll_columns"], "Screen 1 must include a scrollable Column"
    assert any(c.scroll == ft.ScrollMode.ALWAYS for c in context["s1_scroll_columns"])
    assert "1" in context["staged_footer_after_add"]
    assert "staged" in context["staged_footer_after_add"].lower()
    assert view._next_to_step2_btn.content == "Next: Clean & Inspect" or (  # noqa: SLF001
        getattr(view._next_to_step2_btn, "text", None) == "Next: Clean & Inspect"  # noqa: SLF001
    )


@then(
    'Screen 2 gates "Next: Choose Destinations & Sync" behind lossless round-trip verification '
    "and displays full inspectable bundle content"
)
def assert_screen2_verify_gate_and_inspector(context: dict[str, Any]) -> None:
    assert context["step_after_next1"] == 2
    assert context["s2_visible"] is True
    assert context["s2_next_disabled_before_verify"] is True
    assert context["s2_next_disabled_after_verify"] is False
    assert context["s2_verification_report"] is not None
    assert context["s2_verification_report"].passed is True
    assert len(context["s2_bundles"]) >= 1
    assert "Lossless verification test content." in context["s2_inspected_text"]
    assert context["step_after_next2"] == 3
    assert context["s3_visible"] is True
    assert context["s3_audit_report"] is not None
    assert context["audit_modal_opened"] is True
    assert "Pre-Update Metadata Audit" in "\n".join(context["s3_texts"])
    assert "Review Audit Details" in "\n".join(context["s3_texts"])
    assert context["failed_sync_result"] == []
    assert context["failed_sync_error_recorded"] is True
    assert "Unexpected Operation Error" in context["failed_sync_feedback"]
    assert context["failed_sync_progress_visible"] is False


@then(
    "mutating Screen 1 staged sources invalidates Screen 2 bundles while preserving typed "
    "Screen 1 inputs across Back/Next"
)
def assert_screen1_mutation_invalidates_and_preserves_inputs(context: dict[str, Any]) -> None:
    assert context["step_after_back1"] == 2
    assert context["step_after_back2"] == 1
    assert context["retained_web_url"] == "https://example.com/retained-url"
    assert context["bundles_after_s1_mutation"] == []
    assert context["report_after_s1_mutation"] is None
    assert context["s2_next_disabled_after_mutation"] is True
