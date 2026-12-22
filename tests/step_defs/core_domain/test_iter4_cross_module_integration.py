"""BDD step definitions for Iteration 4 WS-3 cross-module integration suite."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import ConsolidationError, StateError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine
from notebookbridge.services.notebook_sync_coordinator import (
    ExportTargetRequest,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/core_domain/iter4_cross_module_integration.feature"


class FakeTargetProvider:
    """In-memory fake TargetProvider with optional fault injection."""

    def __init__(
        self,
        name: str = "notebooklm",
        *,
        fail_on_upload_call: int | None = None,
        fail_on_delete: bool = False,
    ) -> None:
        self._name = name
        self.fail_on_upload_call = fail_on_upload_call
        self.fail_on_delete = fail_on_delete
        self.notebooks: dict[str, str] = {}
        self.sources: dict[str, dict[str, SourceDocument]] = {}
        self.upload_calls: int = 0
        self.delete_calls: list[tuple[str, str]] = []
        self._next_nb = 1
        self._next_src = 1

    def target_name(self) -> str:
        """Return target backend identifier."""
        return self._name

    def ensure_notebook_exists(self, title: str) -> str:
        """Return existing notebook ID or create a new in-memory notebook."""
        for nb_id, existing_title in self.notebooks.items():
            if existing_title == title:
                return nb_id
        nb_id = f"nb_{self._next_nb}"
        self._next_nb += 1
        self.notebooks[nb_id] = title
        self.sources[nb_id] = {}
        return nb_id

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Store uploaded document in memory or inject a failure."""
        self.upload_calls += 1
        if self.fail_on_upload_call is not None and self.upload_calls >= self.fail_on_upload_call:
            msg = f"Injected upload failure on call {self.upload_calls}"
            raise RuntimeError(msg)
        src_id = f"rem_{self._next_src}"
        self._next_src += 1
        self.sources.setdefault(notebook_id, {})[src_id] = document
        return src_id

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List stored sources for a notebook."""
        return [
            {"id": sid, "title": doc.title}
            for sid, doc in self.sources.get(notebook_id, {}).items()
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a stored source or inject a phase-2 failure."""
        self.delete_calls.append((notebook_id, remote_source_id))
        if self.fail_on_delete:
            msg = f"Injected delete failure for {remote_source_id}"
            raise RuntimeError(msg)
        bucket = self.sources.get(notebook_id, {})
        if remote_source_id in bucket:
            del bucket[remote_source_id]
            return True
        return False


def _make_coordinator(state_dir: Path) -> tuple[NotebookSyncCoordinator, SyncLedgerService]:
    library = SourceLibraryService()
    ledger = SyncLedgerService(state_dir)
    return NotebookSyncCoordinator(library_service=library, ledger_service=ledger), ledger


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Per-scenario mutable context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "PipelineCoordinator run_ingestion persists state.json and reloads cleanly after restart",
)
def test_pipeline_run_ingestion_persists_and_reloads() -> None:
    """Verify PipelineCoordinator run_ingestion persists state.json and survives restart."""


@scenario(
    FEATURE_FILE,
    "Repeated PipelineCoordinator run_ingestion runs are idempotent on persisted state",
)
def test_pipeline_run_ingestion_idempotent() -> None:
    """Verify repeated run_ingestion calls do not duplicate entries in state.json."""


@scenario(
    FEATURE_FILE,
    "PipelineCoordinator run_ingestion does not leave partial state in memory or on disk "
    "when upload fails mid-batch",
)
def test_pipeline_run_ingestion_partial_failure_rollback() -> None:
    """Verify mid-batch upload failure leaves neither disk nor in-memory partial state."""


@scenario(
    FEATURE_FILE,
    "NotebookSyncCoordinator execute_export persists library blobs and ledger across restart",
)
def test_sync_coordinator_export_and_restart() -> None:
    """Verify execute_export persists CAS blobs and ledger entries across restart."""


@scenario(
    FEATURE_FILE,
    "Repeated NotebookSyncCoordinator execute_export runs are idempotent on the ledger",
)
def test_sync_coordinator_export_idempotent() -> None:
    """Verify repeated execute_export calls do not duplicate ledger entries or bundles."""


@scenario(
    FEATURE_FILE,
    "Multi-target execute_export isolates partial target failure and skips committing "
    "the failed target",
)
def test_sync_coordinator_multi_target_partial_failure() -> None:
    """Verify partial target failure commits only the succeeding target."""


@scenario(
    FEATURE_FILE,
    "Two-phase remove_sources_from_notebook failure leaves pending_delete and recovers on restart",
)
def test_two_phase_pending_delete_restart_recovery() -> None:
    """Verify phase-2 delete failure leaves pending_delete and clears on restart reconciliation."""


@scenario(
    FEATURE_FILE,
    "Corrupt state.json and sync_ledger.json fail closed with StateError without clobbering files",
)
def test_corrupt_state_and_ledger_fail_closed() -> None:
    """Verify corrupt JSON raises StateError without overwriting corrupt files."""


@scenario(
    FEATURE_FILE,
    "NotebookSyncCoordinator execute_merge deduplicates across notebooks and dry_run leaves "
    "remote untouched",
)
def test_execute_merge_dedup_and_dry_run() -> None:
    """Verify dry_run leaves remote untouched and live merge uploads deduplicated bundles."""


@scenario(
    FEATURE_FILE,
    "delete_local_sources with remove_remote prunes linked remote sources and ledger entries",
)
def test_delete_local_sources_with_remote_prune() -> None:
    """Verify local deletion with remove_remote cleans local, remote, and ledger linkage."""


@scenario(
    FEATURE_FILE,
    "GuiWorkspaceState persists state and watchlist entries across restart and "
    "deduplicates candidates",
)
def test_gui_workspace_state_persistence_and_dedup() -> None:
    """Verify GuiWorkspaceState persistence round-trip and candidate deduplication."""


@scenario(
    FEATURE_FILE,
    "MultiNotebookConsolidationEngine rejects destination name collision without overwrite",
)
def test_consolidation_rejects_name_collision() -> None:
    """Verify destination collision raises ConsolidationError without mutating provider."""


# --- PipelineCoordinator scenarios ---


@given("a fresh workspace and fake target provider for PipelineCoordinator")
def given_pipeline_workspace(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = GuiWorkspaceState(
        state_dir=tmp_path / "state",
        downloads_dir=tmp_path / "downloads",
        active_notebook="Integration NB",
    )
    docs = [
        SourceDocument(
            id="doc_1",
            title="Alpha Doc",
            content="Alpha knowledge payload for integration verification.",
            metadata=ContextMetadata(title="Alpha Doc", is_local=True),
        ),
        SourceDocument(
            id="doc_2",
            title="Beta Doc",
            content="Beta knowledge payload for integration verification.",
            metadata=ContextMetadata(title="Beta Doc", is_local=True),
        ),
    ]
    ctx["ws"] = ws
    ctx["docs"] = docs
    ctx["provider"] = FakeTargetProvider("notebooklm")
    ctx["coordinator"] = PipelineCoordinator()


@when("run_ingestion executes for two source documents")
def when_run_ingestion_once(ctx: dict[str, Any]) -> None:
    ctx["result"] = ctx["coordinator"].run_ingestion(
        ctx["ws"],
        target_provider=ctx["provider"],
        notebook_name="Integration NB",
        documents=ctx["docs"],
    )


@then(
    "state.json exists, the session checkpoint is purged, and a restarted "
    "GuiWorkspaceState loads the persisted bundle entries"
)
def then_pipeline_reloaded(ctx: dict[str, Any]) -> None:
    ws: GuiWorkspaceState = ctx["ws"]
    state_file = ws.state_dir / "state.json"
    checkpoint_file = ws.state_dir / "session_checkpoint.json"
    assert state_file.is_file()
    assert not checkpoint_file.exists()
    assert ctx["result"]["status"] == "completed"
    assert ctx["result"]["bundles_count"] >= 1

    restarted = GuiWorkspaceState(
        state_dir=ws.state_dir,
        downloads_dir=ws.downloads_dir,
        active_notebook="Integration NB",
    )
    restarted.sync_state_dir(ws.state_dir)
    assert len(restarted.ingestion_state.entries) == ctx["result"]["bundles_count"]


@when("run_ingestion executes twice for the same source documents")
def when_run_ingestion_twice(ctx: dict[str, Any]) -> None:
    ctx["first"] = ctx["coordinator"].run_ingestion(
        ctx["ws"],
        target_provider=ctx["provider"],
        notebook_name="Integration NB",
        documents=ctx["docs"],
    )
    ctx["second"] = ctx["coordinator"].run_ingestion(
        ctx["ws"],
        target_provider=ctx["provider"],
        notebook_name="Integration NB",
        documents=ctx["docs"],
    )


@then("persisted state.json contains no duplicate bundle entries")
def then_pipeline_state_no_duplicates(ctx: dict[str, Any]) -> None:
    ws: GuiWorkspaceState = ctx["ws"]
    loaded = AtomicJsonStateRepository(ws.state_dir / "state.json").load()
    assert len(loaded.entries) == ctx["first"]["bundles_count"]
    assert len(loaded.entries) == ctx["second"]["bundles_count"]


@given(
    "a fresh workspace with max_words set to force multiple bundles and a provider "
    "that fails on the second upload"
)
def given_pipeline_multi_bundle_failure(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = GuiWorkspaceState(
        state_dir=tmp_path / "state_fail",
        downloads_dir=tmp_path / "downloads_fail",
        active_notebook="Fail NB",
        max_words=10,
    )
    docs = [
        SourceDocument(
            id="part_a",
            title="Part A",
            content=" ".join(["alpha"] * 12),
            metadata=ContextMetadata(title="Part A", is_local=True),
        ),
        SourceDocument(
            id="part_b",
            title="Part B",
            content=" ".join(["beta"] * 12),
            metadata=ContextMetadata(title="Part B", is_local=True),
        ),
    ]
    ctx["ws"] = ws
    ctx["docs"] = docs
    ctx["provider"] = FakeTargetProvider("notebooklm", fail_on_upload_call=2)
    ctx["coordinator"] = PipelineCoordinator()


@when("run_ingestion attempts to upload the multi-bundle batch")
def when_run_ingestion_fails_mid_batch(ctx: dict[str, Any]) -> None:
    ctx["error"] = None
    try:
        ctx["coordinator"].run_ingestion(
            ctx["ws"],
            target_provider=ctx["provider"],
            notebook_name="Fail NB",
            documents=ctx["docs"],
        )
    except RuntimeError as exc:
        ctx["error"] = exc


@then(
    "run_ingestion raises a RuntimeError, state.json is not persisted, the checkpoint "
    "remains on disk, and in-memory ingestion_state has no partial entries"
)
def then_pipeline_partial_failure_clean(ctx: dict[str, Any]) -> None:
    ws: GuiWorkspaceState = ctx["ws"]
    assert isinstance(ctx["error"], RuntimeError)
    assert not (ws.state_dir / "state.json").exists()
    assert (ws.state_dir / "session_checkpoint.json").is_file()
    assert len(ws.ingestion_state.entries) == 0


# --- NotebookSyncCoordinator scenarios ---


@given("a fresh sync coordinator workspace with two source documents and a fake target provider")
def given_sync_workspace(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "ledger_state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    coord, ledger = _make_coordinator(state_dir)
    docs = [
        SourceDocument(id="src_1", title="Doc One", content="Unique content one for sync."),
        SourceDocument(id="src_2", title="Doc Two", content="Unique content two for sync."),
    ]
    ctx["ws_dir"] = ws_dir
    ctx["state_dir"] = state_dir
    ctx["coord"] = coord
    ctx["ledger"] = ledger
    ctx["docs"] = docs
    ctx["provider"] = FakeTargetProvider("notebooklm")


@when("execute_export commits the sources to the target notebook")
def when_execute_export_once(ctx: dict[str, Any]) -> None:
    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="alpha-nb",
        notebook_name="Alpha NB",
        provider=ctx["provider"],
    )
    ctx["batch"] = ctx["coord"].execute_export(
        sources=ctx["docs"],
        targets=[target],
        workspace_dir=ctx["ws_dir"],
    )


@then(
    "a restarted NotebookSyncCoordinator sees the committed ledger entries, "
    "bundle manifest, and linked notebook"
)
def then_restarted_coordinator_sees_ledger(ctx: dict[str, Any]) -> None:
    assert ctx["batch"].succeeded_targets == ["alpha-nb"]
    assert ctx["batch"].failed_targets == {}
    assert len(ctx["batch"].library_paths) == 2

    restarted_coord, restarted_ledger = _make_coordinator(ctx["state_dir"])
    loaded = restarted_ledger.load_ledger()
    assert len(loaded.entries) == 2
    assert len(loaded.bundles) >= 1
    assert restarted_coord.ledger_service.get_linked_notebooks("src_1") == ("alpha-nb",)
    assert restarted_coord.ledger_service.get_linked_notebooks("src_2") == ("alpha-nb",)


@when("execute_export runs twice for the same sources and target notebook")
def when_execute_export_twice(ctx: dict[str, Any]) -> None:
    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="alpha-nb",
        notebook_name="Alpha NB",
        provider=ctx["provider"],
    )
    ctx["first_batch"] = ctx["coord"].execute_export(
        sources=ctx["docs"],
        targets=[target],
        workspace_dir=ctx["ws_dir"],
    )
    ctx["first_ledger"] = ctx["ledger"].load_ledger()
    ctx["second_batch"] = ctx["coord"].execute_export(
        sources=ctx["docs"],
        targets=[target],
        workspace_dir=ctx["ws_dir"],
    )
    ctx["second_ledger"] = ctx["ledger"].load_ledger()


@then("sync_ledger.json contains no duplicate entries or bundle manifests")
def then_ledger_no_duplicates(ctx: dict[str, Any]) -> None:
    assert len(ctx["second_ledger"].entries) == len(ctx["first_ledger"].entries)
    assert len(ctx["second_ledger"].bundles) == len(ctx["first_ledger"].bundles)


@given("a fresh sync coordinator workspace with a succeeding target and a failing target")
def given_multi_target_workspace(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws_dir = tmp_path / "mt_ws"
    state_dir = tmp_path / "mt_state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    coord, ledger = _make_coordinator(state_dir)
    ctx["ws_dir"] = ws_dir
    ctx["state_dir"] = state_dir
    ctx["coord"] = coord
    ctx["ledger"] = ledger
    ctx["docs"] = [
        SourceDocument(id="mt_1", title="MT One", content="Multi target content one."),
    ]
    ctx["ok_provider"] = FakeTargetProvider("notebooklm")
    ctx["fail_provider"] = FakeTargetProvider("notebooklm", fail_on_upload_call=1)


@when("execute_export runs across both targets")
def when_execute_export_multi_target(ctx: dict[str, Any]) -> None:
    targets = [
        ExportTargetRequest(
            target_type="notebooklm",
            notebook_slug="nb-ok",
            notebook_name="NB OK",
            provider=ctx["ok_provider"],
        ),
        ExportTargetRequest(
            target_type="notebooklm",
            notebook_slug="nb-fail",
            notebook_name="NB Fail",
            provider=ctx["fail_provider"],
        ),
    ]
    ctx["batch"] = ctx["coord"].execute_export(
        sources=ctx["docs"],
        targets=targets,
        workspace_dir=ctx["ws_dir"],
    )


@then(
    "only the succeeding target is committed to the ledger and the failing target "
    "is reported in failed_targets"
)
def then_multi_target_isolated(ctx: dict[str, Any]) -> None:
    batch = ctx["batch"]
    assert batch.succeeded_targets == ["nb-ok"]
    assert "nb-fail" in batch.failed_targets
    loaded = ctx["ledger"].load_ledger()
    slugs = {e.notebook_slug for e in loaded.entries.values()}
    assert slugs == {"nb-ok"}


@given("a composite bundle exported with two local sibling sources")
def given_composite_bundle_exported(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws_dir = tmp_path / "comp_ws"
    state_dir = tmp_path / "comp_state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    (ws_dir / "sib_a.md").write_text("Sibling A body text.", encoding="utf-8")
    (ws_dir / "sib_b.md").write_text("Sibling B body text.", encoding="utf-8")
    coord, ledger = _make_coordinator(state_dir)
    provider = FakeTargetProvider("notebooklm")
    docs = [
        SourceDocument(id="sib_a", title="sib_a", content="Sibling A body text."),
        SourceDocument(id="sib_b", title="sib_b", content="Sibling B body text."),
    ]
    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="comp-nb",
        notebook_name="comp-nb",
        provider=provider,
    )
    coord.execute_export(sources=docs, targets=[target], workspace_dir=ws_dir)
    ctx["ws_dir"] = ws_dir
    ctx["state_dir"] = state_dir
    ctx["coord"] = coord
    ctx["ledger"] = ledger
    ctx["provider"] = provider


@when("remove_sources_from_notebook fails during remote phase 2 delete_source")
def when_remove_fails_phase2(ctx: dict[str, Any]) -> None:
    provider: FakeTargetProvider = ctx["provider"]
    provider.fail_on_delete = True
    ctx["error"] = None
    try:
        ctx["coord"].remove_sources_from_notebook(
            notebook_slug="comp-nb",
            source_ids=["sib_a"],
            workspace_dir=ctx["ws_dir"],
            target_provider=provider,
        )
    except RuntimeError as exc:
        ctx["error"] = exc


@then(
    "the obsolete bundle stays marked pending_delete and a restarted coordinator "
    "reconciles and clears it"
)
def then_pending_delete_reconciled(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], RuntimeError)
    ledger_before = ctx["ledger"].load_ledger()
    pending_before = [b for b in ledger_before.bundles.values() if b.pending_delete]
    assert len(pending_before) == 1

    provider: FakeTargetProvider = ctx["provider"]
    provider.fail_on_delete = False
    restarted_coord, restarted_ledger = _make_coordinator(ctx["state_dir"])
    remaining = restarted_coord.reconcile_pending_deletes(ctx["ws_dir"], provider)
    assert remaining == 0
    ledger_after = restarted_ledger.load_ledger()
    assert not any(b.pending_delete for b in ledger_after.bundles.values())


@given("a workspace with malformed JSON in both state.json and sync_ledger.json")
def given_corrupt_files(tmp_path: Path, ctx: dict[str, Any]) -> None:
    state_dir = tmp_path / "corrupt"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "state.json"
    ledger_file = state_dir / "sync_ledger.json"
    state_file.write_text("{bad json", encoding="utf-8")
    ledger_file.write_text("{also bad json", encoding="utf-8")
    ctx["state_dir"] = state_dir
    ctx["state_file"] = state_file
    ctx["ledger_file"] = ledger_file


@when("GuiWorkspaceState sync_state_dir and SyncLedgerService load_ledger are called")
def when_load_corrupt_files(ctx: dict[str, Any]) -> None:
    ctx["state_err"] = None
    ctx["ledger_err"] = None
    try:
        ws = GuiWorkspaceState(state_dir=ctx["state_dir"], downloads_dir=ctx["state_dir"])
        ws.sync_state_dir(ctx["state_dir"])
    except StateError as exc:
        ctx["state_err"] = exc
    try:
        SyncLedgerService(ctx["state_dir"]).load_ledger()
    except StateError as exc:
        ctx["ledger_err"] = exc


@then("both raise StateError and leave the original corrupt files intact")
def then_corrupt_files_intact(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["state_err"], StateError)
    assert isinstance(ctx["ledger_err"], StateError)
    assert ctx["state_file"].read_text(encoding="utf-8") == "{bad json"
    assert ctx["ledger_file"].read_text(encoding="utf-8") == "{also bad json"


@given("two notebooks sharing a duplicate paragraph and a fake target provider")
def given_two_notebooks_for_merge(tmp_path: Path, ctx: dict[str, Any]) -> None:
    coord, _ = _make_coordinator(tmp_path / "merge_state")
    shared = "Shared paragraph with enough identical words to trigger paragraph deduplication."
    ctx["coord"] = coord
    ctx["provider"] = FakeTargetProvider("notebooklm")
    ctx["notebooks"] = [
        {
            "title": "NB One",
            "documents": [
                {
                    "id": "m1",
                    "title": "Doc M1",
                    "content": f"{shared}\n\nUnique detail from notebook one.",
                }
            ],
        },
        {
            "title": "NB Two",
            "documents": [
                {
                    "id": "m2",
                    "title": "Doc M2",
                    "content": f"{shared}\n\nUnique detail from notebook two.",
                }
            ],
        },
    ]


@when("execute_merge runs first as dry_run and then live")
def when_execute_merge_dry_and_live(ctx: dict[str, Any]) -> None:
    ctx["dry_res"] = ctx["coord"].execute_merge(
        source_notebooks=ctx["notebooks"],
        target_notebook_name="Merged Knowledge",
        target_provider=ctx["provider"],
        dry_run=True,
    )
    ctx["dry_uploads"] = ctx["provider"].upload_calls
    ctx["live_res"] = ctx["coord"].execute_merge(
        source_notebooks=ctx["notebooks"],
        target_notebook_name="Merged Knowledge",
        target_provider=ctx["provider"],
        dry_run=False,
    )


@then("dry_run performs no remote mutations while live merge uploads deduplicated bundles")
def then_merge_dry_and_live_verified(ctx: dict[str, Any]) -> None:
    assert ctx["dry_res"].dry_run is True
    assert ctx["dry_uploads"] == 0
    assert ctx["dry_res"].word_count_savings > 0
    assert ctx["live_res"].dry_run is False
    assert len(ctx["live_res"].uploaded_doc_ids) >= 1
    assert ctx["live_res"].target_notebook_id is not None


@given("a local markdown source file exported through NotebookSyncCoordinator")
def given_exported_local_markdown(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws_dir = tmp_path / "del_ws"
    state_dir = tmp_path / "del_state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    md_path = ws_dir / "note_alpha.md"
    content = "Markdown content scheduled for local and remote removal."
    md_path.write_text(content, encoding="utf-8")
    coord, ledger = _make_coordinator(state_dir)
    provider = FakeTargetProvider("notebooklm")
    doc = SourceDocument(id="note_alpha", title="note_alpha", content=content)
    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="del-nb",
        notebook_name="del-nb",
        provider=provider,
    )
    coord.execute_export(sources=[doc], targets=[target], workspace_dir=ws_dir)
    ctx["ws_dir"] = ws_dir
    ctx["state_dir"] = state_dir
    ctx["md_path"] = md_path
    ctx["coord"] = coord
    ctx["ledger"] = ledger
    ctx["provider"] = provider


@when("delete_local_sources executes with remove_remote enabled")
def when_delete_local_with_remote(ctx: dict[str, Any]) -> None:
    ctx["del_res"] = ctx["coord"].delete_local_sources(
        paths=[ctx["md_path"]],
        workspace_dir=ctx["ws_dir"],
        remove_remote=True,
        target_provider=ctx["provider"],
    )


@then(
    "the local file is removed, the remote source is deleted, and a restarted "
    "coordinator reports no linked notebooks"
)
def then_deleted_local_and_remote(ctx: dict[str, Any]) -> None:
    assert not ctx["md_path"].exists()
    assert ctx["del_res"].failed_paths == {}
    assert len(ctx["provider"].delete_calls) >= 1
    restarted_coord, _ = _make_coordinator(ctx["state_dir"])
    assert restarted_coord.ledger_service.get_linked_notebooks("note_alpha") == ()


@given("a fresh GuiWorkspaceState directory")
def given_fresh_gui_state(tmp_path: Path, ctx: dict[str, Any]) -> None:
    state_dir = tmp_path / "gui_state"
    downloads_dir = tmp_path / "gui_downloads"
    ctx["state_dir"] = state_dir
    ctx["downloads_dir"] = downloads_dir
    ctx["ws"] = GuiWorkspaceState(state_dir=state_dir, downloads_dir=downloads_dir)


@when("state entries, watchlist entries, and duplicate candidate items are recorded")
def when_record_gui_state_items(ctx: dict[str, Any]) -> None:
    ws: GuiWorkspaceState = ctx["ws"]
    ws.upsert_state_entry(
        source_id="gs_1",
        content_hash="a" * 64,
        notebooklm_id="rem_gs_1",
        url="https://example.com/a",
    )
    saved_wl = ws.register_watchlist_entry(
        target_uri="https://example.com/feed",
        title="Example Feed",
        interval_seconds=1800,
    )
    ctx["wl_id"] = saved_wl["entry_id"]
    first_added = ws.merge_candidates(
        [{"id": "c1", "title": "Cand 1", "path_or_url": "https://example.com/1"}]
    )
    second_added = ws.merge_candidates(
        [{"id": "c1", "title": "Cand 1", "path_or_url": "https://example.com/1"}]
    )
    ctx["first_added"] = first_added
    ctx["second_added"] = second_added


@then(
    "a fresh GuiWorkspaceState reloading the directory recovers identical entries "
    "and removing a watchlist entry deletes it from disk"
)
def then_gui_state_round_trip(ctx: dict[str, Any]) -> None:
    assert ctx["first_added"] == 1
    assert ctx["second_added"] == 0

    reloaded = GuiWorkspaceState(state_dir=ctx["state_dir"], downloads_dir=ctx["downloads_dir"])
    reloaded.sync_state_dir(ctx["state_dir"])
    assert "gs_1" in reloaded.ingestion_state.entries
    assert any(e["entry_id"] == ctx["wl_id"] for e in reloaded.watchlist_entries)

    assert reloaded.remove_watchlist_entry(ctx["wl_id"]) is True
    after_remove = GuiWorkspaceState(state_dir=ctx["state_dir"], downloads_dir=ctx["downloads_dir"])
    after_remove.sync_state_dir(ctx["state_dir"])
    assert all(e["entry_id"] != ctx["wl_id"] for e in after_remove.watchlist_entries)


@given("a source notebook named Research and a fake target provider")
def given_collision_source(ctx: dict[str, Any]) -> None:
    ctx["provider"] = FakeTargetProvider("notebooklm")
    ctx["source_notebooks"] = [
        {
            "title": "Research",
            "documents": [{"id": "r1", "title": "R1", "content": "Research content."}],
        }
    ]


@when("consolidate_multi_notebooks targets the existing notebook name without allow_overwrite")
def when_consolidate_collides(ctx: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    ctx["error"] = None
    try:
        engine.consolidate_multi_notebooks(
            source_notebooks=ctx["source_notebooks"],
            target_notebook_name="Research",
            target_provider=ctx["provider"],
            allow_overwrite=False,
        )
    except ConsolidationError as exc:
        ctx["error"] = exc


@then("ConsolidationError is raised and no remote notebook or document is created")
def then_collision_blocked(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ConsolidationError)
    assert ctx["provider"].notebooks == {}
    assert ctx["provider"].upload_calls == 0
