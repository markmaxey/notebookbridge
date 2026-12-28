"""BDD tests for Step 3 Ingestion Mode wiring and explanatory tooltips (#75)."""
# ruff: noqa: SLF001

from __future__ import annotations

import hashlib
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/step3_ingestion_modes.feature"


def _make_doc(source_id: str, title: str, content: str) -> SourceDocument:
    return SourceDocument(
        id=source_id,
        title=title,
        content=content,
        url=f"file:///{source_id}.md",
    )


def _content_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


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
    "Ingestion mode dropdown provides tooltip and helper text for every mode",
)
def test_ingestion_mode_tooltips_and_helper_text() -> None:
    """Issue #75: Dropdown tooltip and mode helper text explain every mode."""


@scenario(
    FEATURE_FILE,
    "DRY_RUN mode previews bundle counts and performs zero uploads or ledger mutations",
)
def test_dry_run_mode_zero_mutations() -> None:
    """Issue #75: DRY_RUN previews plan with zero exports and zero ledger writes."""


@scenario(
    FEATURE_FILE,
    "INCREMENTAL mode skips unchanged sources whose content hash exists in the ledger",
)
def test_incremental_mode_skips_unchanged_hash() -> None:
    """Issue #75: INCREMENTAL skips sources whose SHA-256 hash matches the ledger."""


@scenario(
    FEATURE_FILE,
    "FULL_SYNC mode exports all staged sources even when previously synced",
)
def test_full_sync_mode_exports_all() -> None:
    """Issue #75: FULL_SYNC exports every staged source."""


@given("the Add & Sync wizard is initialized", target_fixture="ctx")
def given_wizard_init(tmp_path: Path) -> dict[str, Any]:
    return {"wizard": _make_wizard(tmp_path)}


@given(
    "the Add & Sync wizard has a staged bundle ready for Local RAG export",
    target_fixture="ctx",
)
def given_wizard_with_staged_bundle(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    doc = _make_doc("doc-1", "Doc One", "Hello dry run content.")
    wizard.state.extracted_documents = [doc]
    wizard.wizard_state.compacted_bundles = [
        SimpleNamespace(
            id="b1",
            title="Doc One",
            content=doc.content,
            source_ids=[doc.id],
            members=[doc.id],
            composite_hash=SimpleNamespace(hash_value=_content_sha256(doc.content)),
            url=doc.url,
        )
    ]
    wizard.dest_local_rag = True
    exported_calls: list[list[str]] = []
    wizard._export_to_local_rag = lambda docs, _cfg: (  # type: ignore[method-assign]
        exported_calls.append([d.id for d in docs]) or "Local RAG"
    )
    return {"wizard": wizard, "exported_calls": exported_calls}


@given(
    "the Add & Sync wizard has one unchanged source and one new source for Local RAG",
    target_fixture="ctx",
)
def given_wizard_unchanged_and_new(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    doc_old = _make_doc("doc-old", "Old Doc", "Already synced content.")
    doc_new = _make_doc("doc-new", "New Doc", "Fresh new content.")
    wizard.state.extracted_documents = [doc_old, doc_new]
    wizard.wizard_state.compacted_bundles = [
        SimpleNamespace(
            id="b-old",
            title=doc_old.title,
            content=doc_old.content,
            source_ids=[doc_old.id],
            members=[doc_old.id],
            composite_hash=SimpleNamespace(hash_value=_content_sha256(doc_old.content)),
            url=doc_old.url,
        ),
        SimpleNamespace(
            id="b-new",
            title=doc_new.title,
            content=doc_new.content,
            source_ids=[doc_new.id],
            members=[doc_new.id],
            composite_hash=SimpleNamespace(hash_value=_content_sha256(doc_new.content)),
            url=doc_new.url,
        ),
    ]
    ledger_svc = SyncLedgerService(wizard.state.state_dir)
    ledger = ledger_svc.load_ledger()
    ledger.entries["local_rag:testnotebook:doc-old:0"] = SyncLedgerEntry(
        source_id=doc_old.id,
        part_index=0,
        title=doc_old.title,
        content_hash=_content_sha256(doc_old.content),
        logical_hash=_content_sha256(doc_old.content),
        target_type="local_rag",
        notebook_slug="testnotebook",
    )
    ledger_svc.save_ledger(ledger)
    wizard.dest_local_rag = True
    exported_calls: list[list[str]] = []
    wizard._export_to_local_rag = lambda docs, _cfg: (  # type: ignore[method-assign]
        exported_calls.append([d.id for d in docs]) or "Local RAG"
    )
    return {"wizard": wizard, "exported_calls": exported_calls}


@then("the Ingestion Mode dropdown has explanatory tooltip text")
def then_dropdown_has_tooltip(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    tooltip = str(getattr(wizard._ingestion_mode_dropdown, "tooltip", "") or "")
    assert "Full Sync" in tooltip
    assert "Incremental" in tooltip
    assert "Dry Run" in tooltip


@then(
    "switching between Full Sync, Incremental, and Dry Run Only updates helper text "
    "explaining what each mode does and why to choose it"
)
def then_switching_modes_updates_helper(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    helper = getattr(wizard, "_ingestion_mode_helper_text", None)
    assert helper is not None, "Expected _ingestion_mode_helper_text control"
    seen: set[str] = set()
    for mode in ("FULL_SYNC", "INCREMENTAL", "DRY_RUN"):
        wizard._ingestion_mode_dropdown.value = mode
        wizard._on_ingestion_mode_changed()
        txt = str(helper.value or "")
        assert len(txt) > 20
        seen.add(txt)
    assert len(seen) == 3


@when('the user selects "DRY_RUN" mode and executes export')
def when_select_dry_run_export(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard.sync_mode = "DRY_RUN"
    ctx["results"] = wizard.execute_export()


@when('the user selects "INCREMENTAL" mode and executes export')
def when_select_incremental_export(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard.sync_mode = "INCREMENTAL"
    ctx["results"] = wizard.execute_export()


@when('the user selects "FULL_SYNC" mode and executes export')
def when_select_full_sync_export(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard.sync_mode = "FULL_SYNC"
    ctx["results"] = wizard.execute_export()


@then("the export summary reports a dry-run preview count")
def then_dry_run_summary(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    joined = " ".join(ctx["results"]).lower()
    assert "dry run" in joined
    assert "1" in (wizard._export_feedback_text.value or "")


@then("zero files are exported and no ledger entries are written")
def then_zero_exports_and_ledger(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert ctx["exported_calls"] == []
    ledger = SyncLedgerService(wizard.state.state_dir).load_ledger()
    assert not ledger.entries


@then("the export summary reports 1 unchanged source skipped")
def then_skipped_unchanged_reported(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    summary = (wizard._export_feedback_text.value or "").lower()
    assert "skipped" in summary
    assert "1" in summary


@then("only the new source is exported")
def then_only_new_exported(ctx: dict[str, Any]) -> None:
    assert ctx["exported_calls"] == [["doc-new"]]


@then("both sources are exported without skipping")
def then_both_exported(ctx: dict[str, Any]) -> None:
    assert ctx["exported_calls"] == [["doc-old", "doc-new"]]
