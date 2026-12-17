"""Step definitions for selective remote removal and safe local deletion."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import NotebookCapacityExceededError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.notebook_sync_coordinator import (
    ExportTargetRequest,
    LocalDeletionPlan,
    LocalDeletionResult,
    NotebookSyncCoordinator,
    SelectiveRemovalPreview,
    SelectiveRemovalResult,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerService,
    make_bundle_key,
)

scenarios("../../features/processing_targets/selective_source_pruning.feature")


class MockTargetProvider:
    """Mock target provider tracking remote calls and source store."""

    def __init__(self, sources_count: int = 10) -> None:
        self.call_log: list[tuple[str, ...]] = []
        self.sources: dict[str, dict[str, SourceDocument]] = {}
        self.deleted_sources: list[tuple[str, str]] = []
        self._sources_count = sources_count

    def target_name(self) -> str:
        return "mock_notebooklm"

    def ensure_notebook_exists(self, title: str) -> str:
        self.call_log.append(("ensure_notebook_exists", title))
        return f"remote_nb_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        doc_id = document.id or f"doc_{len(self.call_log)}"
        remote_id = f"remote_{doc_id}"
        self.call_log.append(("upload_document", notebook_id, remote_id, document.title))
        if notebook_id not in self.sources:
            self.sources[notebook_id] = {}
        self.sources[notebook_id][remote_id] = document
        return remote_id

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": k, "title": k} for k in self.sources]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        if notebook_id in self.sources:
            return [{"id": k, "title": v.title} for k, v in self.sources[notebook_id].items()]
        return [{"id": f"src_{i}", "title": f"Source {i}"} for i in range(self._sources_count)]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.call_log.append(("delete_source", notebook_id, remote_source_id))
        self.deleted_sources.append((notebook_id, remote_source_id))
        if notebook_id in self.sources and remote_source_id in self.sources[notebook_id]:
            del self.sources[notebook_id][remote_source_id]
        return True


@pytest.fixture
def pruning_context(tmp_path: Path) -> dict[str, Any]:
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    lib_service = SourceLibraryService()
    ledger_service = SyncLedgerService(state_dir)
    coordinator = NotebookSyncCoordinator(lib_service, ledger_service)
    provider = MockTargetProvider(sources_count=10)

    return {
        "tmp_path": tmp_path,
        "ws_dir": ws_dir,
        "state_dir": state_dir,
        "lib_service": lib_service,
        "ledger_service": ledger_service,
        "coordinator": coordinator,
        "provider": provider,
    }


# Scenario 1: Remove a source subset from one NotebookLM notebook and re-pack


@given(
    "a source belonging to a composite remote bundle in a specific NotebookLM notebook "
    "and also linked to another notebook"
)
def given_source_in_composite_bundle_and_linked_elsewhere(
    pruning_context: dict[str, Any],
) -> None:
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    provider: MockTargetProvider = pruning_context["provider"]

    doc_s1 = SourceDocument(
        id="s1_intro",
        title="Source 1 Introduction",
        content="This is introductory content for research.",
        metadata=ContextMetadata(filename="s1_intro.md"),
    )
    doc_s2 = SourceDocument(
        id="s2_analysis",
        title="Source 2 Analysis",
        content="This is deep analysis content for research.",
        metadata=ContextMetadata(filename="s2_analysis.md"),
    )
    doc_s3 = SourceDocument(
        id="s3_conclusion",
        title="Source 3 Conclusion",
        content="This is the final conclusion of the research.",
        metadata=ContextMetadata(filename="s3_conclusion.md"),
    )

    targets = [
        ExportTargetRequest(
            target_type="notebooklm",
            notebook_slug="nb_alpha",
            notebook_name="Notebook Alpha",
            provider=provider,
        ),
        ExportTargetRequest(
            target_type="notebooklm",
            notebook_slug="nb_beta",
            notebook_name="Notebook Beta",
            provider=provider,
        ),
    ]

    res = coordinator.execute_export(
        sources=[doc_s1, doc_s2, doc_s3],
        targets=targets,
        workspace_dir=ws_dir,
    )
    assert "nb_alpha" in res.succeeded_targets
    assert "nb_beta" in res.succeeded_targets

    pruning_context["doc_s1"] = doc_s1
    pruning_context["doc_s2"] = doc_s2
    pruning_context["doc_s3"] = doc_s3

    # Delete local s2 .md file from disk to verify CAS blob sidecar fallback!
    s2_file = ws_dir / "s2_analysis.md"
    assert s2_file.exists()
    s2_file.unlink()
    assert not s2_file.exists()


@when("the user triggers Remove from Notebook for that source in the target notebook")
def when_trigger_remove_from_notebook(pruning_context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    provider: MockTargetProvider = pruning_context["provider"]

    provider.call_log.clear()

    # Preview selective removal first
    preview = coordinator.preview_selective_removal(
        notebook_slug="nb_alpha",
        source_ids=["s1_intro"],
        workspace_dir=ws_dir,
    )
    assert isinstance(preview, SelectiveRemovalPreview)
    assert len(preview.affected_bundles) >= 1
    assert len(preview.missing_siblings) == 0

    # Execute selective removal
    result = coordinator.remove_sources_from_notebook(
        notebook_slug="nb_alpha",
        source_ids=["s1_intro"],
        workspace_dir=ws_dir,
        target_provider=provider,
    )
    pruning_context["remove_result"] = result


@then("surviving sibling sources are resolved from disk or blob metadata sidecars")
def then_surviving_siblings_resolved(pruning_context: dict[str, Any]) -> None:
    result: SelectiveRemovalResult = pruning_context["remove_result"]
    assert len(result.uploaded_bundle_ids) >= 1
    assert result.skipped_missing_siblings == []

    # Verify edge cases: missing siblings and quota ceiling
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    provider: MockTargetProvider = pruning_context["provider"]
    ledger_service: SyncLedgerService = pruning_context["ledger_service"]

    # 1. Missing sibling aborts unless delete_full_bundle=True
    ledger = ledger_service.load_ledger()
    fake_manifest = BundleManifest(
        bundle_id="b_broken_missing",
        generation=1,
        remote_source_id="remote_broken_001",
        member_source_ids=["to_remove", "missing_ghost_sibling"],
        member_content_hashes={
            "to_remove": "h_rem",
            "missing_ghost_sibling": "ghost_sha_not_in_cas_or_disk",
        },
        word_count=500,
        pending_delete=False,
    )
    bk = make_bundle_key("notebooklm", "nb_test_missing", "b_broken_missing")
    ledger.bundles[bk] = fake_manifest
    ledger_service.save_ledger(ledger)

    with pytest.raises(ValidationError, match="Missing sibling sources"):
        coordinator.remove_sources_from_notebook(
            notebook_slug="nb_test_missing",
            source_ids=["to_remove"],
            workspace_dir=ws_dir,
            target_provider=provider,
            delete_full_bundle=False,
        )

    # When delete_full_bundle=True, proceeds without raising error
    del_res = coordinator.remove_sources_from_notebook(
        notebook_slug="nb_test_missing",
        source_ids=["to_remove"],
        workspace_dir=ws_dir,
        target_provider=provider,
        delete_full_bundle=True,
    )
    assert "remote_broken_001" in del_res.deleted_remote_ids

    # 2. Quota ceiling (50 sources) raises NotebookCapacityExceededError
    # unless allow_quota_swap=True
    quota_provider = MockTargetProvider(sources_count=50)
    fake_quota_manifest = BundleManifest(
        bundle_id="b_quota_test",
        generation=1,
        remote_source_id="remote_quota_001",
        member_source_ids=["s_to_remove", "s3_conclusion"],
        member_content_hashes={
            "s_to_remove": "h_qr",
            "s3_conclusion": "h_s3",
        },
        word_count=500,
        pending_delete=False,
    )
    bk_q = make_bundle_key("notebooklm", "nb_quota", "b_quota_test")
    ledger = ledger_service.load_ledger()
    ledger.bundles[bk_q] = fake_quota_manifest
    ledger_service.save_ledger(ledger)

    with pytest.raises(NotebookCapacityExceededError, match="quota ceiling"):
        coordinator.remove_sources_from_notebook(
            notebook_slug="nb_quota",
            source_ids=["s_to_remove"],
            workspace_dir=ws_dir,
            target_provider=quota_provider,
            allow_quota_swap=False,
        )

    # With allow_quota_swap=True: executes quota swap
    quota_provider.call_log.clear()
    swap_res = coordinator.remove_sources_from_notebook(
        notebook_slug="nb_quota",
        source_ids=["s_to_remove"],
        workspace_dir=ws_dir,
        target_provider=quota_provider,
        allow_quota_swap=True,
    )
    assert len(swap_res.deleted_remote_ids) >= 1
    assert len(swap_res.uploaded_bundle_ids) >= 1

    # In quota swap, old bundle deletion happens before replacement upload
    del_calls = [i for i, c in enumerate(quota_provider.call_log) if c[0] == "delete_source"]
    up_calls = [i for i, c in enumerate(quota_provider.call_log) if c[0] == "upload_document"]
    assert del_calls[0] < up_calls[0]

    # 3. Interrupted Phase-2 pending_delete crash reconciliation
    team_manifest = BundleManifest(
        bundle_id="b_team_interrupted",
        generation=1,
        remote_source_id="remote_team_001",
        member_source_ids=["s_team"],
        member_content_hashes={"s_team": "h_team"},
        word_count=100,
        pending_delete=True,
    )
    bk_team = make_bundle_key("notebooklm", "team notes", "b_team_interrupted")
    ledger = ledger_service.load_ledger()
    ledger.bundles[bk_team] = team_manifest
    ledger_service.save_ledger(ledger)
    assert "team%20notes" in bk_team

    log_len_before = len(provider.call_log)
    rec_remaining = coordinator.reconcile_pending_deletes(ws_dir, target_provider=provider)
    assert rec_remaining == 0

    reconcile_calls = provider.call_log[log_len_before:]
    ensure_calls = [c[1] for c in reconcile_calls if c[0] == "ensure_notebook_exists"]
    assert "team notes" in ensure_calls
    assert "team%20notes" not in ensure_calls
    delete_calls = [c for c in reconcile_calls if c[0] == "delete_source"]
    assert ("delete_source", "remote_nb_team notes", "remote_team_001") in delete_calls

    ledger_after = ledger_service.load_ledger()
    assert bk_team not in ledger_after.bundles
    assert not any(b.pending_delete for b in ledger_after.bundles.values())


@then("a replacement bundle is uploaded before the obsolete bundle is deleted")
def then_replacement_uploaded_before_obsolete_deleted(
    pruning_context: dict[str, Any],
) -> None:
    provider: MockTargetProvider = pruning_context["provider"]
    upload_indices = [i for i, call in enumerate(provider.call_log) if call[0] == "upload_document"]
    delete_indices = [i for i, call in enumerate(provider.call_log) if call[0] == "delete_source"]
    assert len(upload_indices) >= 1
    assert len(delete_indices) >= 1
    # Phase 1: upload replacement B' before Phase 2: delete old B
    assert upload_indices[0] < delete_indices[0]


@then("untouched bundles and other linked notebooks remain unchanged")
def then_untouched_bundles_and_notebooks_unchanged(
    pruning_context: dict[str, Any],
) -> None:
    ledger_service: SyncLedgerService = pruning_context["ledger_service"]
    ledger = ledger_service.load_ledger()

    # nb_beta still links s1_intro
    beta_links = [
        e
        for e in ledger.entries.values()
        if e.notebook_slug == "nb_beta" and e.source_id == "s1_intro"
    ]
    assert len(beta_links) == 1
    assert beta_links[0].locally_deleted is False

    # nb_alpha no longer links s1_intro
    alpha_links = [
        e
        for e in ledger.entries.values()
        if e.notebook_slug == "nb_alpha" and e.source_id == "s1_intro"
    ]
    assert len(alpha_links) == 0


# Scenario 2: Delete local sources with warning and opt-in remote removal


@given("local source files linked to one or more remote notebooks in the sync ledger")
def given_local_sources_linked_to_remote_notebooks(
    pruning_context: dict[str, Any],
) -> None:
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    provider: MockTargetProvider = pruning_context["provider"]

    doc_x = SourceDocument(
        id="doc_x",
        title="Document X",
        content="Important unique data in Document X.",
        metadata=ContextMetadata(filename="doc_x.md"),
    )
    doc_y = SourceDocument(
        id="doc_y",
        title="Document Y",
        content="Important unique data in Document Y.",
        metadata=ContextMetadata(filename="doc_y.md"),
    )

    coordinator.execute_export(
        sources=[doc_x, doc_y],
        targets=[
            ExportTargetRequest(
                target_type="notebooklm",
                notebook_slug="nb_gamma",
                notebook_name="Notebook Gamma",
                provider=provider,
            )
        ],
        workspace_dir=ws_dir,
    )
    pruning_context["doc_x_path"] = ws_dir / "doc_x.md"
    pruning_context["doc_y_path"] = ws_dir / "doc_y.md"
    assert pruning_context["doc_x_path"].exists()
    assert pruning_context["doc_y_path"].exists()


@when("the user initiates Delete Locally from the Source Library")
def when_initiates_delete_locally(pruning_context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    doc_x_path: Path = pruning_context["doc_x_path"]

    # Plan local deletion
    plan = coordinator.plan_local_deletion([doc_x_path], workspace_dir=ws_dir)
    pruning_context["plan"] = plan


@then(
    "a confirmation dialog lists all linked notebooks with an opt-in remote "
    "removal checkbox unchecked by default"
)
def then_confirmation_dialog_lists_linked_notebooks(
    pruning_context: dict[str, Any],
) -> None:
    plan: LocalDeletionPlan = pruning_context["plan"]
    doc_x_path: Path = pruning_context["doc_x_path"]

    assert doc_x_path in plan.deleted_candidates
    assert str(doc_x_path) in plan.linked_notebooks
    assert "nb_gamma" in plan.linked_notebooks[str(doc_x_path)]


@then(
    "confirming local deletion removes local files while preserving "
    "content-addressed blobs until active bundle refcounts reach zero"
)
def then_confirming_local_deletion_preserves_blobs(
    pruning_context: dict[str, Any],
) -> None:
    coordinator: NotebookSyncCoordinator = pruning_context["coordinator"]
    ws_dir: Path = pruning_context["ws_dir"]
    doc_x_path: Path = pruning_context["doc_x_path"]
    lib_service: SourceLibraryService = pruning_context["lib_service"]
    ledger_service: SyncLedgerService = pruning_context["ledger_service"]

    # PermissionError capture test without crashing
    locked_path = ws_dir / "locked_file.md"
    locked_path.write_text("locked", encoding="utf-8")
    err_msg = "Access denied: file is locked by another process"

    def mock_unlink(self_path: Path) -> None:
        if self_path.name == "locked_file.md":
            raise PermissionError(err_msg)
        Path.unlink(self_path)

    with patch.object(Path, "unlink", mock_unlink):
        res_with_err = coordinator.delete_local_sources(
            [locked_path],
            workspace_dir=ws_dir,
            remove_remote=False,
        )
        assert locked_path in res_with_err.failed_paths
        assert "Access denied" in res_with_err.failed_paths[locked_path]

    # Delete local source without removing remote (remove_remote=False by default)
    res: LocalDeletionResult = coordinator.delete_local_sources(
        [doc_x_path],
        workspace_dir=ws_dir,
        remove_remote=False,
    )
    assert doc_x_path in res.deleted_paths
    assert not doc_x_path.exists()

    # Blob must still exist because nb_gamma bundle still references it!
    ledger = ledger_service.load_ledger()
    refcounts = lib_service.inspect_blob_refcounts(ws_dir, ledger)
    active_blobs = [r for r in refcounts if r.refcount > 0]
    assert len(active_blobs) >= 1
