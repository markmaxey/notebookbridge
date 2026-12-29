"""BDD tests for Step 3 silent metadata audit & blocking-only banner (#89)."""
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


def _walk_controls(root: Any) -> list[Any]:
    out: list[Any] = []
    if root is None:
        return out
    out.append(root)
    content = getattr(root, "content", None)
    if content is not None and not isinstance(content, str | bytes):
        out.extend(_walk_controls(content))
    for attr in ("controls", "actions"):
        children = getattr(root, attr, None)
        if isinstance(children, list | tuple):
            for child in children:
                out.extend(_walk_controls(child))
    return out


@scenario(
    FEATURE_FILE,
    "Step 3 omits Pre-Update Metadata Audit ExpansionTile and hides banner when clean",
)
def test_step3_omits_audit_expansion_tile_when_clean() -> None:
    """Issue #89: Step 3 removes the Pre-Update Metadata Audit ExpansionTile."""


@scenario(
    FEATURE_FILE,
    "Blocking metadata audit error surfaces plain-English banner and disables sync",
)
def test_blocking_audit_error_shows_banner() -> None:
    """Issue #89: Blocking audit errors display a plain-English banner and disable sync."""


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
        can_auto_fix=False,
    )
    report = MetadataAuditReport(
        passed=False,
        issues=[issue],
        auto_fixable_count=0,
        blocking_count=1,
    )
    wizard.wizard_state.audit_report = report
    wizard._render_audit_report(report)


@then("Step 3 does not render a Pre-Update Metadata Audit ExpansionTile")
def then_no_audit_expansion_tile(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    screen3 = wizard._build_screen3()
    for ctrl in _walk_controls(screen3):
        if isinstance(ctrl, ft.ExpansionTile):
            title = getattr(ctrl, "title", None)
            title_val = str(getattr(title, "value", title) or "")
            assert "Pre-Update Metadata Audit" not in title_val


@then("the blocking audit banner is hidden and sync remains enabled")
def then_banner_hidden_sync_enabled(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    banner = getattr(wizard, "_audit_blocking_banner", None)
    assert banner is not None
    assert banner.visible is False
    assert wizard._sync_to_targets_btn.disabled is False


@then("the blocking audit banner is visible with a plain-English error message")
def then_banner_visible_plain_english(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    banner = getattr(wizard, "_audit_blocking_banner", None)
    assert banner is not None
    assert banner.visible is True
    msg = str(wizard._audit_blocking_text.value or "").lower()
    assert "cannot sync" in msg or "metadata" in msg


@then("the sync button is disabled until the blocking error is resolved")
def then_sync_disabled(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard._sync_to_targets_btn.disabled is True
