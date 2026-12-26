"""pytest-bdd step definitions for GUI version, Browse menu, silent audit fix, and auth prompt."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge import __version__
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.metadata_audit import MetadataAuditService
from notebookbridge.services.sync_ledger import SyncLedgerService, SyncMappingLedger

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/setup_presets/gui_audit_and_export_ux.feature"


@scenario(FEATURE_FILE, "Desktop status bar displays the canonical package version")
def test_status_bar_displays_version() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Primary Browse menu supports both individual multi-select files and recursive folders",
)
def test_browse_menu_supports_files_and_folders() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Metadata auto-fix detects application/pdf for PDFs instead of defaulting to text/markdown",
)
def test_metadata_autofix_detects_pdf_mime() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Metadata audit auto-fixes safe issues silently and preserves bundles in place",
)
def test_metadata_audit_autofixes_and_preserves_bundles() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "NotebookLM export distinguishes auth errors from other failures and triggers auth prompt",
)
def test_notebooklm_export_auth_and_timeout_reasons() -> None:
    pass


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("a mounted NotebookBridgeUniversalApp desktop shell")
def given_desktop_shell(ctx: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    bar = app._build_unified_status_bar()  # noqa: SLF001
    ctx["app"] = app
    ctx["status_bar"] = bar


@then("the status bar displays the canonical version badge matching notebookbridge.__version__")
def then_status_bar_has_version(ctx: dict[str, Any]) -> None:
    row = ctx["status_bar"].content
    texts = [
        str(getattr(c, "value", "")) for c in getattr(row, "controls", []) if isinstance(c, ft.Text)
    ]
    assert f"v{__version__}" in texts


@given("an AddSyncWizardView on Screen 1")
def given_wizard_screen1(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state = state
    view = AddSyncWizardView(app=app)
    ctx["view"] = view


@when("the user inspects the Screen 1 Files & Folders Browse control")
def when_inspect_browse_control(ctx: dict[str, Any]) -> None:
    panel = ctx["view"]._build_files_panel()  # noqa: SLF001
    row = panel.controls[0]
    ctx["row_controls"] = list(row.controls)


@then("the Browse control is a menu exposing both Select Files and Select Folder actions")
def then_browse_is_menu(ctx: dict[str, Any]) -> None:
    menus = [c for c in ctx["row_controls"] if isinstance(c, ft.PopupMenuButton)]
    assert len(menus) == 1, f"Expected 1 PopupMenuButton Browse menu, got {len(menus)}"
    labels = [
        str(getattr(item, "content", "") or getattr(item, "text", "") or "")
        for item in menus[0].items
    ]
    assert any("Select Files" in label for label in labels)
    assert any("Select Folder" in label for label in labels)


@given("a staged PDF document with missing original_content_type")
def given_pdf_missing_mime(ctx: dict[str, Any], tmp_path: Path) -> None:
    pdf_path = str(tmp_path / "sample_no_mime.pdf")
    doc = SourceDocument(
        id="doc-pdf-1",
        source_id="doc-pdf-1",
        title="Sample Report",
        url=pdf_path,
        content="---\ntitle: Sample Report\n---\n\nReport body text.",
        metadata=ContextMetadata(
            title="Sample Report",
            filename="sample_no_mime.pdf",
            content_type="",
            resource_location=pdf_path,
        ),
    )
    ctx["pdf_doc"] = doc


@when("MetadataAuditService applies auto-fixes")
def when_audit_applies_fixes(ctx: dict[str, Any], tmp_path: Path) -> None:
    svc = MetadataAuditService()
    ledger_svc = SyncLedgerService(tmp_path)
    report = svc.audit(
        docs=[ctx["pdf_doc"]],
        ledger=SyncMappingLedger(),
        target_type="notebooklm",
        target_destination_id="test_nb",
    )
    repaired = svc.apply_audit_fixes(
        docs=[ctx["pdf_doc"]],
        report=report,
        ledger_service=ledger_svc,
        fix_approved=True,
    )
    ctx["repaired_pdf"] = repaired[0]


@then("the repaired PDF document has original_content_type equal to application/pdf")
def then_pdf_has_application_pdf(ctx: dict[str, Any]) -> None:
    repaired: SourceDocument = ctx["repaired_pdf"]
    assert repaired.metadata is not None
    assert repaired.metadata.content_type == "application/pdf"
    assert "original_content_type: application/pdf" in repaired.content


@given("an AddSyncWizardView with built Screen 2 bundles and auto-fixable metadata warnings")
def given_wizard_with_bundles_and_warnings(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state = state
    view = AddSyncWizardView(app=app)
    doc = SourceDocument(
        id="doc-pdf-2",
        source_id="doc-pdf-2",
        title="Report Two",
        url=str(tmp_path / "report.pdf"),
        content=(
            "---\ntitle: Report Two\n---\n\nImportant report content for lossless verification."
        ),
        metadata=ContextMetadata(
            title="Report Two",
            filename="report.pdf",
            content_type="",
        ),
    )
    state.extracted_documents = [doc]
    state.discovered_candidates = [
        {"id": "doc-pdf-2", "title": "Report Two", "content": doc.content, "selected": True}
    ]
    report = view.build_and_verify_bundles()
    assert report is not None
    assert report.passed
    assert len(view.wizard_state.compacted_bundles) >= 1
    ctx["view"] = view


@when("the user runs the metadata audit on Screen 3")
def when_user_runs_audit_screen3(ctx: dict[str, Any]) -> None:
    ctx["audit_report"] = ctx["view"].run_metadata_audit()


@then(
    "safe issues are auto-fixed silently and the summary reports Metadata OK with auto-fixed count"
)
def then_silent_autofix_summary(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    report = ctx["audit_report"]
    assert report.blocking_count == 0
    assert report.auto_fixable_count == 0
    assert "Metadata OK" in view._audit_summary_text.value  # noqa: SLF001
    assert "auto-fixed" in view._audit_summary_text.value.lower()  # noqa: SLF001
    assert view._auto_fix_audit_btn.visible is False  # noqa: SLF001


@then("compacted bundles remain valid without forcing a bounce back to Screen 2")
def then_bundles_remain_valid(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert len(view.wizard_state.compacted_bundles) >= 1
    assert view.can_proceed_from_step2() is True


@given("an AddSyncWizardView exporting to Disk Only and NotebookLM")
def given_wizard_exporting_disk_and_nlm(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state = state
    view = AddSyncWizardView(app=app)
    doc = SourceDocument(
        id="doc-1",
        source_id="doc-1",
        title="Doc 1",
        url="",
        content="Body content for export.",
        metadata=ContextMetadata(title="Doc 1", content_type="text/markdown"),
    )
    state.extracted_documents = [doc]
    state.discovered_candidates = [
        {"id": "doc-1", "title": "Doc 1", "content": doc.content, "selected": True}
    ]
    view.dest_disk_only = True
    view.dest_notebooklm = True
    view.dest_obsidian = False
    view.dest_cloud_backup = False
    view.dest_local_rag = False
    view.dest_anythingllm = False
    ctx["view"] = view


@when("NotebookLM raises an authentication error")
def when_nlm_raises_auth_error(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("Authentication required: session expired (401)")
    )
    view.app._target_gateway = MagicMock()  # noqa: SLF001
    ctx["auth_results"] = view.execute_export()


@then(
    "the export result identifies NotebookLM deferred for authentication required "
    "and sets auth_required"
)
def then_auth_error_prompted(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    results: list[str] = ctx["auth_results"]
    assert any("NotebookLM (Deferred:" in r and "authentication" in r.lower() for r in results)
    assert view.state.auth_required is True


@when("NotebookLM raises a network timeout error")
def when_nlm_raises_timeout(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view.state.auth_required = False
    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        side_effect=TimeoutError("Connection timed out after 30s")
    )
    ctx["timeout_results"] = view.execute_export()


@then("the export result identifies NotebookLM deferred with the timeout reason")
def then_timeout_reason_shown(ctx: dict[str, Any]) -> None:
    results: list[str] = ctx["timeout_results"]
    assert any("NotebookLM (Deferred:" in r and "timed out" in r.lower() for r in results)


@scenario(
    FEATURE_FILE,
    "Unauthenticated NotebookLM export error never leaks CLI commands, never truncates, "
    "and shows a prominent alert card",
)
def test_unauthenticated_nlm_export_alert_card_and_no_cli_hint() -> None:
    pass


@when("NotebookLM raises an unauthenticated session error containing a CLI hint")
def when_nlm_raises_unauthenticated_with_cli(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view.state.auth_required = False
    view.app.set_status_bar = MagicMock()
    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        side_effect=RuntimeError(
            "NotebookLM session is not authenticated. "
            "Run 'notebookbridge auth' or click 'Authenticate NotebookLM'."
        )
    )
    ctx["cli_hint_results"] = view.execute_export()


def _collect_control_texts(ctrl: Any) -> list[str]:
    texts: list[str] = []
    if ctrl is None:
        return texts
    for attr in ("value", "content", "tooltip", "label"):
        val = getattr(ctrl, attr, None)
        if isinstance(val, str) and val:
            texts.append(val)
        elif val is not None and attr == "content":
            texts.extend(_collect_control_texts(val))
    for child in getattr(ctrl, "controls", None) or ():
        texts.extend(_collect_control_texts(child))
    return texts


@then("the export alert card is visible with a Sign in to NotebookLM action and no CLI hint")
def then_alert_card_visible_with_signin(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    alert = view._export_alert_container  # noqa: SLF001
    assert alert.visible is True
    text_dump = " ".join(_collect_control_texts(alert.content))
    assert "Sign in to NotebookLM" in text_dump
    assert "notebookbridge auth" not in text_dump.lower()


@then("the export warning message is not truncated with ellipsis and sets auth_required")
def then_not_truncated_and_auth_required(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    results: list[str] = ctx["cli_hint_results"]
    assert view.state.auth_required is True
    assert any("authentication required" in r.lower() for r in results)
    assert all("..." not in r for r in results)


@then("the app status bar receives warning severity")
def then_status_bar_receives_warning(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view.app.set_status_bar.assert_called()
    _, kwargs = view.app.set_status_bar.call_args
    assert kwargs.get("severity") == "warning"
