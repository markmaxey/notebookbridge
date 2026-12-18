"""Step definitions for multi-notebook compaction and bipartite sync mapping ledger."""

from __future__ import annotations

import json
import urllib.parse
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import NotebookCapacityExceededError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import (
    IngestionState,
    StateEntry,
    normalize_source_id_key,
)
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.notebook_sync_coordinator import (
    ExportBatchResult,
    ExportTargetRequest,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    SyncLedgerService,
    make_bundle_key,
    make_entry_key,
)

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.services.sync_ledger import SyncMappingLedger

scenarios("../../features/processing_targets/multi_notebook_sync_ledger.feature")


class MockSyncTargetProvider:
    """Mock TargetProvider simulating remote uploads and failures."""

    def __init__(self, failing_slugs: tuple[str, ...] = ()) -> None:
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.failing_slugs = set(failing_slugs)

    def target_name(self) -> str:
        return "mock_sync_provider"

    def ensure_notebook_exists(self, title: str) -> str:
        if title in self.failing_slugs:
            msg = f"Network timeout connecting to target '{title}'"
            raise ConnectionError(msg)
        return f"remote_nb_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        return f"remote_doc_{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = (notebook_id, remote_source_id)
        return True


@pytest.fixture
def ledger_context(tmp_path: Path) -> dict[str, Any]:
    state_dir = tmp_path / "state"
    ws_dir = tmp_path / "workspace"
    state_dir.mkdir(parents=True, exist_ok=True)
    ws_dir.mkdir(parents=True, exist_ok=True)

    lib_service = SourceLibraryService()
    ledger_service = SyncLedgerService(state_dir)
    compaction_engine = SingleNotebookCompactionEngine()
    coordinator = NotebookSyncCoordinator(
        library_service=lib_service,
        ledger_service=ledger_service,
        compaction_engine=compaction_engine,
    )

    return {
        "tmp_path": tmp_path,
        "state_dir": state_dir,
        "ws_dir": ws_dir,
        "service": ledger_service,
        "lib_service": lib_service,
        "compaction_engine": compaction_engine,
        "coordinator": coordinator,
        "ledger": None,
        "exported_targets": [],
    }


# Scenario 1: Uncompacted disk sources and target bundles


@given(
    "uncompacted local sources in the workspace with content-addressed blobs and metadata sidecars"
)
def given_uncompacted_local_sources(ledger_context: dict[str, Any]) -> None:
    compaction_engine: SingleNotebookCompactionEngine = ledger_context["compaction_engine"]

    # 1. Verify URL and Windows path normalization in keys
    url_source = "https://example.com:8443/doc"
    win_source = r"C:\docs\a:b.md"
    norm_url = normalize_source_id_key(url_source)
    norm_win = normalize_source_id_key(win_source)

    key_url = make_entry_key(norm_url, 0, "notebooklm", "slug-alpha")
    key_win = make_entry_key(norm_win, 0, "notebooklm", "slug-alpha")

    assert "::" in key_url
    assert "::" in key_win
    assert key_url != key_win

    for part in key_url.split("::"):
        assert ":" not in part
    for part in key_win.split("::"):
        assert ":" not in part

    unquoted_url_parts = [urllib.parse.unquote(p) for p in key_url.split("::")]
    assert unquoted_url_parts[0] == norm_url
    assert unquoted_url_parts[1] == "0"
    assert unquoted_url_parts[2] == "notebooklm"
    assert unquoted_url_parts[3] == "slug-alpha"

    bundle_key = make_bundle_key("notebooklm", "slug-alpha", "b-001")
    assert bundle_key == "notebooklm::slug-alpha::b-001"

    # 2. Verify SingleNotebookCompactionEngine slot packing math and limits
    # existing_bundle_count >= 45 raises NotebookCapacityExceededError
    with pytest.raises(NotebookCapacityExceededError, match="bundle capacity reached"):
        compaction_engine.compute_slot_aware_max_words(
            existing_bundle_count=45,
            total_words=1000,
        )

    # total_words / available_slots > 450,000 raises NotebookCapacityExceededError
    with pytest.raises(NotebookCapacityExceededError, match="exceeds 450,000"):
        compaction_engine.compute_slot_aware_max_words(
            existing_bundle_count=0,
            total_words=25_000_000,  # 25M / 45 = 555,556 > 450,000
        )

    # Within capacity: available_slots = max(1, 45 - 40) = 5 slots.
    # 500,000 / 5 = 100,000 words. configured = 50,000 -> max(50k, 100k) = 100,000.
    eff = compaction_engine.compute_slot_aware_max_words(
        existing_bundle_count=40,
        total_words=500_000,
        configured_max_words=50_000,
    )
    assert eff == 100_000

    # 3. Verify split_oversized_document for docs > 450,000 words into parts 1..K
    long_words = ["word"] * 1000
    huge_doc = SourceDocument(
        id="huge_report",
        title="Huge Report",
        content=" ".join(long_words),
    )
    # Split with small max_words=400 to verify K=3 parts
    parts = compaction_engine.split_oversized_document(huge_doc, max_words=400)
    assert len(parts) == 3
    assert getattr(parts[0], "part_index", None) == 1
    assert getattr(parts[1], "part_index", None) == 2
    assert getattr(parts[2], "part_index", None) == 3
    assert parts[0].id == "huge_report__part_1"
    assert "Part 1/3" in parts[0].title

    # Setup uncompacted sources for the sync test
    doc_report = SourceDocument(
        id="sources/report.md",
        title="Annual Report",
        content="# Annual Report\n\nDetailed uncompacted report content with unique statistics.",
        metadata=ContextMetadata(
            filename="report.md",
            author="Analyst",
            source_url="https://example.com/reports/annual.md",
        ),
    )
    ledger_context["source_doc"] = doc_report


@when("the user initiates synchronization to a Google NotebookLM notebook target")
def when_sync_initiated(ledger_context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = ledger_context["coordinator"]
    ws_dir: Path = ledger_context["ws_dir"]
    doc: SourceDocument = ledger_context["source_doc"]
    provider = MockSyncTargetProvider()
    ledger_context["provider"] = provider

    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="slug-alpha",
        notebook_name="Notebook Alpha",
        provider=provider,
    )

    batch_result = coordinator.execute_export(
        sources=[doc],
        targets=[target],
        workspace_dir=ws_dir,
    )
    assert "slug-alpha" in batch_result.succeeded_targets
    ledger_context["batch_result"] = batch_result

    service: SyncLedgerService = ledger_context["service"]
    ledger_context["ledger"] = service.load_ledger()


@then("local disk files remain uncompacted with full YAML frontmatter")
def then_disk_files_uncompacted(ledger_context: dict[str, Any]) -> None:
    ws_dir: Path = ledger_context["ws_dir"]
    report_file = ws_dir / "report.md"
    assert report_file.exists()

    raw_text = report_file.read_text(encoding="utf-8")
    assert raw_text.startswith("---\n")
    assert 'title: "Annual Report"' in raw_text or "title: Annual Report" in raw_text
    assert 'author: "Analyst"' in raw_text or "author: Analyst" in raw_text
    assert "Detailed uncompacted report content with unique statistics." in raw_text

    # Verify CAS blob and metadata sidecar exist
    blobs_dir = ws_dir / ".library" / "blobs"
    assert blobs_dir.is_dir()
    blob_files = list(blobs_dir.glob("*.meta.json"))
    assert len(blob_files) >= 1

    service: SyncLedgerService = ledger_context["service"]
    linked = service.get_linked_notebooks("sources/report.md")
    assert "slug-alpha" in linked


@then(
    "target-specific composite bundles are dynamically packed respecting "
    "notebook slot limits and word count caps"
)
def then_bundles_packed_respecting_limits(ledger_context: dict[str, Any]) -> None:
    ledger: SyncMappingLedger = ledger_context["ledger"]
    alpha_bundles = [
        b for bk, b in ledger.bundles.items() if bk.startswith("notebooklm::slug-alpha::")
    ]
    assert len(alpha_bundles) >= 1
    manifest = alpha_bundles[0]
    assert manifest.word_count > 0
    assert "sources/report.md" in manifest.member_source_ids
    assert manifest.pending_delete is False


# Scenario 2: Multi-notebook update and bipartite ledger mappings


@given("a selected subset of local sources and multiple destination NotebookLM notebooks")
def given_subset_and_multiple_destinations(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]

    # Verify legacy v1 state migration
    root_repo = AtomicJsonStateRepository(state_dir / "state.json")
    root_repo.save(
        IngestionState(
            entries={
                "legacy_root.md": StateEntry(
                    source_id="legacy_root.md",
                    content_hash=ContentHash.from_payload("root_content"),
                    notebooklm_id="nb_root_111",
                )
            }
        )
    )

    nb_a_dir = state_dir / "notebooks" / "slug-a"
    nb_a_dir.mkdir(parents=True, exist_ok=True)
    nb_a_repo = AtomicJsonStateRepository(nb_a_dir / "state.json")
    nb_a_repo.save(
        IngestionState(
            entries={
                "doc_shared.md": StateEntry(
                    source_id="doc_shared.md",
                    content_hash=ContentHash.from_payload("shared_content"),
                    notebooklm_id="nb_a_222",
                )
            }
        )
    )

    nb_b_dir = state_dir / "notebooks" / "slug-b"
    nb_b_dir.mkdir(parents=True, exist_ok=True)
    nb_b_repo = AtomicJsonStateRepository(nb_b_dir / "state.json")
    nb_b_repo.save(
        IngestionState(
            entries={
                "doc_shared.md": StateEntry(
                    source_id="doc_shared.md",
                    content_hash=ContentHash.from_payload("shared_content"),
                    notebooklm_id="nb_b_333",
                ),
                "doc_unique_b.md": StateEntry(
                    source_id="doc_unique_b.md",
                    content_hash=ContentHash.from_payload("unique_b_content"),
                    notebooklm_id="nb_b_444",
                ),
            }
        )
    )


@when("export executes across the selected notebook targets")
def when_export_executes_across_targets(ledger_context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = ledger_context["coordinator"]
    ws_dir: Path = ledger_context["ws_dir"]

    # Setup targets with one failing target to test failure isolation
    provider = MockSyncTargetProvider(failing_slugs=("Notebook Fail",))

    doc1 = SourceDocument(
        id="shared_sync_doc",
        title="Shared Document",
        content="Shared multi-notebook sync data.",
        metadata=ContextMetadata(filename="shared_sync_doc.md"),
    )

    target_success_1 = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="slug-target-1",
        notebook_name="Notebook 1",
        provider=provider,
    )
    target_fail = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="slug-target-fail",
        notebook_name="Notebook Fail",
        provider=provider,
    )
    target_success_2 = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="slug-target-2",
        notebook_name="Notebook 2",
        provider=provider,
    )

    batch_res: ExportBatchResult = coordinator.execute_export(
        sources=[doc1],
        targets=[target_success_1, target_fail, target_success_2],
        workspace_dir=ws_dir,
    )
    ledger_context["multi_batch_result"] = batch_res

    service: SyncLedgerService = ledger_context["service"]
    ledger_context["ledger"] = service.load_ledger()


@then("each target receives independently packed bundles and ledger entries commit per target")
def then_independent_packing_per_target(ledger_context: dict[str, Any]) -> None:
    batch_res: ExportBatchResult = ledger_context["multi_batch_result"]
    assert "slug-target-1" in batch_res.succeeded_targets
    assert "slug-target-2" in batch_res.succeeded_targets
    assert "slug-target-fail" in batch_res.failed_targets
    assert "Network timeout" in batch_res.failed_targets["slug-target-fail"]

    service: SyncLedgerService = ledger_context["service"]
    ledger: SyncMappingLedger = ledger_context["ledger"]

    # Verify legacy migrated entries exist in ledger
    root_key = make_entry_key("legacy_root.md", 0, "notebooklm", "default")
    assert root_key in ledger.entries
    assert ledger.entries[root_key].bundle_id == "legacy_nb_root_111"

    a_key = make_entry_key("doc_shared.md", 0, "notebooklm", "slug-a")
    assert a_key in ledger.entries
    assert ledger.entries[a_key].bundle_id == "legacy_nb_a_222"

    # Verify newly exported entries committed per target
    t1_key = make_entry_key("shared_sync_doc", 0, "notebooklm", "slug-target-1")
    t2_key = make_entry_key("shared_sync_doc", 0, "notebooklm", "slug-target-2")
    fail_key = make_entry_key("shared_sync_doc", 0, "notebooklm", "slug-target-fail")

    assert t1_key in ledger.entries
    assert t2_key in ledger.entries
    assert fail_key not in ledger.entries  # Failure was isolated, not committed!

    links = service.get_linked_notebooks("shared_sync_doc")
    assert set(links) == {"slug-target-1", "slug-target-2"}


@then(
    "sync_ledger.json records bipartite source-to-bundle and notebook mappings "
    "with ledger_audit.jsonl transactions"
)
def then_ledger_and_audit_recorded(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]

    ledger_file = state_dir / "sync_ledger.json"
    assert ledger_file.exists()
    data = json.loads(ledger_file.read_text(encoding="utf-8"))
    assert data["schema_version"] in (1, 2)
    assert len(data["entries"]) >= 4
    assert len(data["bundles"]) >= 4

    audit_file = state_dir / "ledger_audit.jsonl"
    assert audit_file.exists()
    lines = [
        json.loads(line)
        for line in audit_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) >= 2
    actions = {line["action"] for line in lines}
    assert "commit_export" in actions


@given("documents whose titles sanitize to the same cloud backup filename")
def given_colliding_cloud_backup_titles(ledger_context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "cloud_collision_state"
    ws_dir = tmp_path / "cloud_collision_ws"
    backup_dir = tmp_path / "cloud_backup_out"
    state_dir.mkdir(parents=True, exist_ok=True)
    ws_dir.mkdir(parents=True, exist_ok=True)

    ledger_context["cloud_coordinator"] = NotebookSyncCoordinator(
        library_service=SourceLibraryService(),
        ledger_service=SyncLedgerService(state_dir),
    )
    ledger_context["cloud_backup_root"] = backup_dir
    ledger_context["colliding_docs"] = [
        SourceDocument(id="doc_alpha", title="Weekly Summary", content="Body alpha unique"),
        SourceDocument(id="doc_beta", title="Weekly Summary!", content="Body beta unique"),
        SourceDocument(id="doc_alpha", title="Weekly Summary", content="Body gamma unique"),
    ]


@when("NotebookSyncCoordinator exports those documents to a cloud backup directory")
def when_export_colliding_docs_to_cloud_backup(ledger_context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = ledger_context["cloud_coordinator"]
    docs: list[SourceDocument] = ledger_context["colliding_docs"]
    backup_root: Path = ledger_context["cloud_backup_root"]
    ledger_context["cloud_target_dir"] = coordinator.export_to_cloud_backup(
        documents=docs,
        backup_dir=backup_root,
        notebook_name="Collision Test",
        timestamped=False,
    )


@then("every document is written to a distinct Markdown file without overwriting earlier documents")
def then_all_colliding_cloud_backup_files_preserved(ledger_context: dict[str, Any]) -> None:
    target_dir: Path = ledger_context["cloud_target_dir"]
    md_files = sorted(target_dir.glob("*.md"))
    assert len(md_files) == 3
    contents = [p.read_text(encoding="utf-8") for p in md_files]
    assert any("Body alpha unique" in c for c in contents)
    assert any("Body beta unique" in c for c in contents)
    assert any("Body gamma unique" in c for c in contents)
