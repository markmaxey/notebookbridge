"""BDD tests for collapsible Step 3 Pre-Update Metadata Audit card (#76)."""
# ruff: noqa: SLF001

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import flet as ft
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.metadata_audit import MetadataAuditReport, MetadataIssue

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/step3_collapsible_audit_card.feature"


def _make_wizard(tmp_path: Path) -> AddSyncWizardView:
    state = GuiWorkspaceState(
        state_dir=str(tmp_path / "state"),
        active_notebook="TestNotebook",
    )
    config_store = AppConfigStore(config_path=tmp_path / "state" / "config.json")
    cfg = config_store.load()
    cfg.workspace_dir = str(tmp_path / "workspace")
    config_store.save(cfg)
    coordinator = PipelineCoordinator()
    coordinator.workspace_state = state
    app = SimpleNamespace(
        _page=None,
        page=None,
        workspace_state=state,
        state=state,
        coordinator=coordinator,
        config_store=config_store,
        source_library_service=None,
        _target_gateway=None,
        form_factor="DESKTOP",
        palette=None,
    )
    return AddSyncWizardView(app)


@scenario(
    FEATURE_FILE,
    "Audit card collapses to a compact summary when audit passes cleanly",
)
def test_audit_card_collapses_when_clean() -> None:
    """Issue #76: Clean metadata audit renders collapsed."""


@scenario(
    FEATURE_FILE,
    "Audit card auto-expands when warnings or blocking errors exist",
)
def test_audit_card_expands_on_issues() -> None:
    """Issue #76: Warnings or blocking errors auto-expand the audit card."""


@given(
    "the Add & Sync wizard has initialized its Step 3 audit controls",
    target_fixture="ctx",
)
def given_wizard_audit_controls(tmp_path: Path) -> dict[str, Any]:
    return {"wizard": _make_wizard(tmp_path)}


@when("the metadata audit completes with zero warnings and zero blocking errors")
def when_audit_clean(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    report = MetadataAuditReport(
        passed=True,
        issues=[],
        auto_fixable_count=0,
        blocking_count=0,
    )
    wizard.wizard_state.audit_report = report
    wizard._render_audit_report(report)


@when("the metadata audit completes with a blocking error")
def when_audit_blocking_error(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    issue = MetadataIssue(
        source_id="doc-1",
        field_name="title",
        expected_value="Valid Title",
        actual_value="",
        severity="error",
        can_auto_fix=True,
    )
    report = MetadataAuditReport(
        passed=False,
        issues=[issue],
        auto_fixable_count=1,
        blocking_count=1,
    )
    wizard.wizard_state.audit_report = report
    wizard._render_audit_report(report)


@then("the audit card is collapsed by default")
def then_audit_collapsed(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    tile = getattr(wizard, "_audit_expansion_tile", None)
    assert isinstance(tile, ft.ExpansionTile)
    assert tile.expanded is False


@then("the compact summary text reflects a clean audit")
def then_summary_clean(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    summary = (wizard._audit_summary_text.value or "").lower()
    assert "zero issues" in summary or "metadata ok" in summary


@then("the audit card is expanded automatically")
def then_audit_expanded(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    tile = getattr(wizard, "_audit_expansion_tile", None)
    assert isinstance(tile, ft.ExpansionTile)
    assert tile.expanded is True


@then("the audit action buttons and issue list remain accessible")
def then_actions_accessible(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard._audit_issues_column.visible is True
    assert wizard._auto_fix_audit_btn.visible is True
    assert len(wizard._audit_issues_column.controls) == 1
