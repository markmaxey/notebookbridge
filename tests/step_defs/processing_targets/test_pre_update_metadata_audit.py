"""pytest-bdd step definitions for Feature 36.3 Pre-Update Metadata Audit Gate."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import main as cli_main
from notebookbridge.domain.exceptions import MetadataAuditError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    Notebook,
    SourceDocument,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.services.metadata_audit import (
    MetadataAuditReport,
    MetadataAuditService,
)
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    MultiNotebookConsolidationResult,
)
from notebookbridge.services.notebook_sync_coordinator import (
    ExportTargetRequest,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
)

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/processing_targets/pre_update_metadata_audit.feature"


class FakeAuditTargetProvider(TargetProvider):
    """Mock target provider for audit gate tests."""

    def __init__(self) -> None:
        self.ensured_notebooks: list[str] = []
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []

    def ensure_notebook_exists(self, notebook_name: str) -> str:
        self.ensured_notebooks.append(notebook_name)
        return f"nb_{notebook_name}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        return f"remote_{document.id}"


@scenario(
    FEATURE_FILE,
    "Pre-update audit detects stale hashes or target mismatches and offers interactive repair",
)
def test_pre_update_metadata_audit() -> None:
    """Scenario: Pre-update audit detects stale hashes and offers interactive repair."""


@scenario(
    FEATURE_FILE,
    "CLI consolidate and merge reject blocking metadata audit errors",
)
def test_cli_consolidate_and_merge_enforce_blocking_audit_gate() -> None:
    """Scenario: CLI consolidate and merge fail cleanly when blocking audit errors remain."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(
    "candidate SourceDocuments where one document has a stale content_hash and missing metadata",
    target_fixture="context",
)
def given_candidate_source_documents_with_stale_hash_and_missing_metadata(
    tmp_path: Path,
) -> dict[str, Any]:
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = ws_dir / "sync_ledger.json"

    # Document 1: fully compliant
    doc_clean_content = (
        "# Clean Document\n\nFully compliant document payload with verified hash and metadata."
    )
    doc_clean = SourceDocument(
        id="doc_clean",
        title="Clean Document",
        content=doc_clean_content,
        metadata=ContextMetadata(
            source_url="https://example.com/clean.md",
            content_type="text/markdown",
            created_at="2026-12-18T10:00:00+00:00",
            scraped_at="2026-12-18T10:00:00+00:00",
            resource_location="https://example.com/clean.md",
        ),
    )

    # Document 2: stale content_hash and missing/corrupt metadata frontmatter
    doc_stale_raw_content = (
        "---\n"
        "original_timestamp: invalid-iso-timestamp\n"
        "original_source_location: ''\n"
        "original_content_type: ''\n"
        "processed_timestamp: ''\n"
        "---\n"
        "# Stale Document\n\n"
        "Candidate document whose content does not match the provided content_hash."
    )
    doc_stale = SourceDocument(
        id="doc_stale",
        title="Stale Document",
        content=doc_stale_raw_content,
        content_hash=ContentHash.from_payload("totally obsolete content payload"),
    )

    docs = [doc_clean, doc_stale]

    # Pre-populate sync_ledger with an entry having a stale hash vs doc_stale
    ledger_service = SyncLedgerService(ledger_path)
    initial_ledger = SyncMappingLedger()
    initial_ledger.entries["notebooklm::test_nb::doc_stale::0"] = SyncLedgerEntry(
        source_id="doc_stale",
        part_index=0,
        title="Stale Document",
        content_hash="old_ledger_hash_12345",
        logical_hash="old_ledger_hash_12345",
        target_type="notebooklm",
        notebook_slug="test_nb",
        bundle_id="bundle_stale_1",
        remote_source_id="remote_src_1",
        target_destination_id="test_nb",
    )
    initial_ledger.bundles["notebooklm::test_nb::bundle_stale_1"] = BundleManifest(
        bundle_id="bundle_stale_1",
        generation=1,
        remote_source_id="remote_src_1",
        member_source_ids=["doc_stale"],
        member_content_hashes={"doc_stale": "old_ledger_hash_12345"},
        word_count=20,
    )
    # Add an orphaned bundle without valid members
    initial_ledger.bundles["notebooklm::test_nb::bundle_orphan"] = BundleManifest(
        bundle_id="bundle_orphan",
        generation=1,
        remote_source_id="remote_orphan_999",
        member_source_ids=["nonexistent_doc"],
        member_content_hashes={"nonexistent_doc": "deadbeef"},
        word_count=10,
    )
    ledger_service.save_ledger(initial_ledger)

    library_service = SourceLibraryService()
    coordinator = NotebookSyncCoordinator(
        library_service=library_service,
        ledger_service=ledger_service,
    )
    provider = FakeAuditTargetProvider()

    return {
        "docs": docs,
        "doc_clean": doc_clean,
        "doc_stale": doc_stale,
        "ledger_service": ledger_service,
        "library_service": library_service,
        "coordinator": coordinator,
        "provider": provider,
        "ws_dir": ws_dir,
        "target_type": "notebooklm",
        "target_destination_id": "test_nb",
    }


@when("MetadataAuditService runs prior to updating a destination target")
def when_metadata_audit_service_runs(context: dict[str, Any]) -> None:
    audit_service = MetadataAuditService()
    ledger = context["ledger_service"].load_ledger()
    report = audit_service.audit(
        docs=context["docs"],
        ledger=ledger,
        target_type=context["target_type"],
        target_destination_id=context["target_destination_id"],
    )
    context["audit_service"] = audit_service
    context["report"] = report


@then("MetadataAuditReport surfaces exact field discrepancies, severity, and auto-fixable counts")
def then_audit_report_surfaces_discrepancies(context: dict[str, Any]) -> None:
    report: MetadataAuditReport = context["report"]
    assert not report.passed
    assert report.blocking_count > 0
    assert report.auto_fixable_count > 0

    issues = report.issues
    assert len(issues) >= 3

    # Check for content_hash discrepancy on doc_stale
    hash_issue = next(
        (i for i in issues if i.source_id == "doc_stale" and i.field_name == "content_hash"), None
    )
    assert hash_issue is not None
    assert hash_issue.severity == "error"
    assert hash_issue.can_auto_fix is True
    assert (
        hash_issue.actual_value == "totally obsolete content payload"
        or len(hash_issue.actual_value) == 64
    )

    # Check for original_timestamp discrepancy
    ts_issue = next(
        (i for i in issues if i.source_id == "doc_stale" and i.field_name == "original_timestamp"),
        None,
    )
    assert ts_issue is not None
    assert ts_issue.can_auto_fix is True

    # Check for original_source_location discrepancy
    loc_issue = next(
        (
            i
            for i in issues
            if i.source_id == "doc_stale" and i.field_name == "original_source_location"
        ),
        None,
    )
    assert loc_issue is not None
    assert loc_issue.can_auto_fix is True

    # Check for stale ledger hash discrepancy
    ledger_hash_issue = next(
        (i for i in issues if i.source_id == "doc_stale" and i.field_name == "ledger.content_hash"),
        None,
    )
    assert ledger_hash_issue is not None
    assert ledger_hash_issue.can_auto_fix is True

    # Check orphaned remote_source_id detection
    orphan_issue = next((i for i in issues if i.field_name == "ledger.remote_source_id"), None)
    assert orphan_issue is not None

    # Invariants on counts
    assert report.auto_fixable_count == sum(1 for i in issues if i.can_auto_fix)
    assert report.blocking_count == sum(1 for i in issues if i.severity == "error")


@then('blocking errors disable "Sync Anyway" until the user confirms "Fix & Continue" or cancels')
def then_blocking_errors_disable_sync_anyway(context: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = context["coordinator"]
    provider = context["provider"]
    ws_dir = context["ws_dir"]
    report: MetadataAuditReport = context["report"]

    assert report.blocking_count > 0

    # Invariant EC-36-04: Whenever blocking_count > 0, "Sync Anyway" MUST be strictly forbidden
    target = ExportTargetRequest(
        target_type="notebooklm",
        notebook_slug="test_nb",
        notebook_name="Test NB",
        provider=provider,
    )

    with pytest.raises(MetadataAuditError) as exc_info:
        coordinator.execute_export(
            sources=context["docs"],
            targets=[target],
            workspace_dir=ws_dir,
            sync_anyway=True,  # Disallowed when blocking_count > 0!
        )
    assert "blocking" in str(exc_info.value).lower() or "audit" in str(exc_info.value).lower()


@then(
    "apply_audit_fixes updates repairable document metadata and sync_ledger.json only after"
    " confirmation"
)
def then_apply_audit_fixes_updates_metadata_and_ledger(context: dict[str, Any]) -> None:
    audit_service: MetadataAuditService = context["audit_service"]
    ledger_service: SyncLedgerService = context["ledger_service"]
    report: MetadataAuditReport = context["report"]
    docs = context["docs"]

    # Invariant: Without explicit confirmation (fix_approved=False), apply_audit_fixes must refuse
    with pytest.raises(MetadataAuditError):
        audit_service.apply_audit_fixes(
            docs=docs,
            report=report,
            ledger_service=ledger_service,
            fix_approved=False,
        )

    # With explicit confirmation (fix_approved=True)
    fixed_docs = audit_service.apply_audit_fixes(
        docs=docs,
        report=report,
        ledger_service=ledger_service,
        fix_approved=True,
    )
    assert len(fixed_docs) == len(docs)

    # doc_stale must now be repaired
    fixed_doc_stale = next(d for d in fixed_docs if d.id == "doc_stale")
    assert fixed_doc_stale.content_hash is not None

    # Check updated ledger
    updated_ledger = ledger_service.load_ledger()
    ledger_entry = updated_ledger.entries.get("notebooklm::test_nb::doc_stale::0")
    assert ledger_entry is not None
    assert ledger_entry.content_hash == fixed_doc_stale.content_hash.hash_value

    # Re-audit of fixed documents against updated ledger (excluding orphaned ledger entry)
    post_report = audit_service.audit(
        docs=fixed_docs,
        ledger=updated_ledger,
        target_type=context["target_type"],
        target_destination_id=context["target_destination_id"],
    )
    # The doc-level blocking errors (stale hash on doc_stale) are resolved
    doc_stale_issues = [
        i for i in post_report.issues if i.source_id == "doc_stale" and i.severity == "error"
    ]
    assert len(doc_stale_issues) == 0

    # Missing/whitespace title repair: flagged can_auto_fix=True, repaired, passes re-audit
    doc_no_title_sid = SourceDocument(
        id="doc_untitled_sid",
        title="   ",
        content="Body content for untitled document falling back to sid.",
        metadata=ContextMetadata(
            source_url="https://example.com/untitled.md",
            content_type="text/markdown",
            created_at="2026-12-18T10:00:00+00:00",
            scraped_at="2026-12-18T10:00:00+00:00",
            resource_location="https://example.com/untitled.md",
        ),
    )
    doc_no_title_file = SourceDocument(
        id="doc_untitled_file",
        title="",
        content="---\noriginal_timestamp: 2026-12-18T10:00:00+00:00\n---\nBody content.",
        metadata=ContextMetadata(
            filename="guides/architecture_overview.md",
            source_url="https://example.com/arch.md",
            content_type="text/markdown",
            created_at="2026-12-18T10:00:00+00:00",
            scraped_at="2026-12-18T10:00:00+00:00",
            resource_location="https://example.com/arch.md",
        ),
    )
    empty_ledger = SyncMappingLedger()
    title_report = audit_service.audit(
        docs=[doc_no_title_sid, doc_no_title_file],
        ledger=empty_ledger,
        target_type=context["target_type"],
        target_destination_id=context["target_destination_id"],
    )
    title_issues = [i for i in title_report.issues if i.field_name == "title"]
    assert len(title_issues) == 2
    assert all(i.can_auto_fix for i in title_issues)

    repaired_title_docs = audit_service.apply_audit_fixes(
        docs=[doc_no_title_sid, doc_no_title_file],
        report=title_report,
        fix_approved=True,
    )
    assert repaired_title_docs[0].title == "doc_untitled_sid"
    assert repaired_title_docs[0].metadata.title == "doc_untitled_sid"
    assert repaired_title_docs[1].title == "architecture_overview"
    assert repaired_title_docs[1].metadata.title == "architecture_overview"

    re_audit_title_report = audit_service.audit(
        docs=repaired_title_docs,
        ledger=empty_ledger,
        target_type=context["target_type"],
        target_destination_id=context["target_destination_id"],
    )
    assert re_audit_title_report.passed is True
    assert re_audit_title_report.issues == []

    # execute_merge(..., auto_fix_metadata=True) propagates repaired docs into consolidation
    merge_doc_dict = SourceDocument(
        id="merge_doc_1",
        title="",
        content="Merge document one body content for consolidation.",
        content_hash=ContentHash.from_payload("stale merge hash 1"),
    )
    merge_doc_nb = SourceDocument(
        id="merge_doc_2",
        title="Merge Doc Two",
        content=(
            "---\n"
            "original_timestamp: not-iso\n"
            "original_source_location: ''\n"
            "original_content_type: ''\n"
            "---\n"
            "Merge document two body content for consolidation."
        ),
        content_hash=ContentHash.from_payload("stale merge hash 2"),
    )
    merge_doc_seq = SourceDocument(
        id="merge_doc_3",
        title="   ",
        content="Merge document three body content for consolidation.",
        content_hash=ContentHash.from_payload("stale merge hash 3"),
    )

    captured_notebooks: list[object] = []

    class SpyConsolidationEngine(MultiNotebookConsolidationEngine):
        def consolidate_multi_notebooks(
            self,
            source_notebooks: Any,
            target_notebook_name: str,
            target_provider: Any = None,
            dry_run: bool = False,  # noqa: FBT001, FBT002
            *,
            allow_overwrite: bool | None = None,
            existing_destination_titles: Any = None,
            skipped_unextractable: Any = None,
            lossless: bool = True,
        ) -> MultiNotebookConsolidationResult:
            captured_notebooks.extend(source_notebooks)
            return super().consolidate_multi_notebooks(
                source_notebooks=source_notebooks,
                target_notebook_name=target_notebook_name,
                target_provider=target_provider,
                dry_run=dry_run,
                allow_overwrite=allow_overwrite,
                existing_destination_titles=existing_destination_titles,
                skipped_unextractable=skipped_unextractable,
                lossless=lossless,
            )

    merge_coordinator = NotebookSyncCoordinator(
        library_service=context["library_service"],
        ledger_service=ledger_service,
        multi_consolidation_engine=SpyConsolidationEngine(),
    )
    merge_result = merge_coordinator.execute_merge(
        source_notebooks=[
            {"title": "Source A", "documents": [merge_doc_dict]},
            Notebook(
                id="nb_b",
                name="Source B",
                sources=cast("Any", (merge_doc_nb,)),
            ),
            [merge_doc_seq],
        ],
        target_notebook_name="Merged Audited Destination",
        auto_fix_metadata=True,
    )

    assert len(captured_notebooks) == 3
    passed_dict_entry = cast("dict[str, Any]", captured_notebooks[0])
    passed_doc_1 = cast("SourceDocument", passed_dict_entry["documents"][0])
    passed_nb_entry = cast("Notebook", captured_notebooks[1])
    passed_doc_2 = cast("SourceDocument", passed_nb_entry.sources[0])
    passed_seq_entry = cast("list[SourceDocument]", captured_notebooks[2])
    passed_doc_3 = passed_seq_entry[0]

    assert passed_doc_1.title == "merge_doc_1"
    assert passed_doc_1.content_hash == ContentHash.from_payload(passed_doc_1.content)
    assert passed_doc_2.content_hash != merge_doc_nb.content_hash
    assert passed_doc_2.metadata.content_type == "text/markdown"
    assert passed_doc_2.metadata.resource_location != ""
    assert passed_doc_3.title == "merge_doc_3"
    assert [d.title for d in merge_result.original_documents] == [
        "merge_doc_1",
        "Merge Doc Two",
        "merge_doc_3",
    ]


@given(
    "CLI input documents containing unfixable or unrepaired blocking metadata audit errors",
    target_fixture="cli_audit_ctx",
)
def given_cli_docs_with_blocking_audit_errors(tmp_path: Path) -> dict[str, Any]:
    fixable_json = tmp_path / "fixable_consolidate.json"
    fixable_json.write_text(
        json.dumps(
            [
                {
                    "id": "cli_fix_1",
                    "title": "Fixable CLI Doc",
                    "content": (
                        "---\n"
                        "source_id: cli_fix_1\n"
                        "title: Fixable CLI Doc\n"
                        "original_timestamp: not-iso\n"
                        "---\n"
                        "Fixable body payload."
                    ),
                }
            ]
        ),
        encoding="utf-8",
    )

    unfixable_json = tmp_path / "unfixable_consolidate.json"
    unfixable_json.write_text(
        json.dumps(
            [
                {
                    "id": "",
                    "title": "Missing Source ID",
                    "content": "Document missing mandatory source_id.",
                }
            ]
        ),
        encoding="utf-8",
    )

    nb_dup_a = tmp_path / "nb_dup_a"
    nb_dup_b = tmp_path / "nb_dup_b"
    nb_dup_a.mkdir()
    nb_dup_b.mkdir()
    (nb_dup_a / "shared.md").write_text("First notebook copy.", encoding="utf-8")
    (nb_dup_b / "shared.md").write_text("Second notebook copy.", encoding="utf-8")

    nb_fix_a = tmp_path / "nb_fix_a"
    nb_fix_b = tmp_path / "nb_fix_b"
    nb_fix_a.mkdir()
    nb_fix_b.mkdir()
    (nb_fix_a / "doc_a.md").write_text(
        "---\nsource_id: doc_a\ntitle: Doc A\noriginal_timestamp: invalid-ts\n---\nBody A.",
        encoding="utf-8",
    )
    (nb_fix_b / "doc_b.md").write_text("Body B.", encoding="utf-8")

    ws_dir = tmp_path / "cli_ws"
    ws_dir.mkdir()
    return {
        "fixable_json": fixable_json,
        "unfixable_json": unfixable_json,
        "nb_dup_a": nb_dup_a,
        "nb_dup_b": nb_dup_b,
        "nb_fix_a": nb_fix_a,
        "nb_fix_b": nb_fix_b,
        "ws_dir": ws_dir,
    }


@when("notebookbridge consolidate or merge runs with and without --auto-fix-metadata")
def when_cli_consolidate_and_merge_run_with_audit_gate(
    cli_audit_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _run(argv: list[str]) -> tuple[int, str, str]:
        rc = cli_main(argv)
        cap = capsys.readouterr()
        return rc, cap.out, cap.err

    cli_audit_ctx["consolidate_no_fix"] = _run(
        [
            "consolidate",
            "--source-file",
            str(cli_audit_ctx["fixable_json"]),
            "--notebook-name",
            "CLI Audit NB",
            "--to-disk",
            "--workspace-dir",
            str(cli_audit_ctx["ws_dir"]),
        ]
    )
    cli_audit_ctx["consolidate_auto_fix"] = _run(
        [
            "consolidate",
            "--source-file",
            str(cli_audit_ctx["fixable_json"]),
            "--notebook-name",
            "CLI Audit NB",
            "--to-disk",
            "--workspace-dir",
            str(cli_audit_ctx["ws_dir"]),
            "--auto-fix-metadata",
        ]
    )
    cli_audit_ctx["consolidate_unfixable"] = _run(
        [
            "consolidate",
            "--source-file",
            str(cli_audit_ctx["unfixable_json"]),
            "--notebook-name",
            "CLI Audit NB",
            "--auto-fix-metadata",
        ]
    )
    cli_audit_ctx["merge_unfixable_dup"] = _run(
        [
            "merge",
            "--source",
            str(cli_audit_ctx["nb_dup_a"]),
            "--source",
            str(cli_audit_ctx["nb_dup_b"]),
            "--dest",
            "Merged Dup Fail",
            "--workspace-dir",
            str(cli_audit_ctx["ws_dir"]),
            "--auto-fix-metadata",
        ]
    )
    cli_audit_ctx["merge_no_fix"] = _run(
        [
            "merge",
            "--source",
            str(cli_audit_ctx["nb_fix_a"]),
            "--source",
            str(cli_audit_ctx["nb_fix_b"]),
            "--dest",
            "Merged Fixable Fail",
            "--workspace-dir",
            str(cli_audit_ctx["ws_dir"]),
        ]
    )
    cli_audit_ctx["merge_auto_fix"] = _run(
        [
            "merge",
            "--source",
            str(cli_audit_ctx["nb_fix_a"]),
            "--source",
            str(cli_audit_ctx["nb_fix_b"]),
            "--dest",
            "Merged Fixable OK",
            "--workspace-dir",
            str(cli_audit_ctx["ws_dir"]),
            "--auto-fix-metadata",
        ]
    )


@then(
    "unfixable or unrepaired blocking errors fail with an error message and exit code 1 "
    "while auto-fixed valid documents succeed"
)
def then_cli_audit_gate_enforced(cli_audit_ctx: dict[str, Any]) -> None:
    for key in (
        "consolidate_no_fix",
        "consolidate_unfixable",
        "merge_unfixable_dup",
        "merge_no_fix",
    ):
        rc, _out, err = cli_audit_ctx[key]
        assert rc == 1, f"Expected exit code 1 for {key}, got {rc}, err={err!r}"
        assert "[ERROR]" in err

    for key in ("consolidate_auto_fix", "merge_auto_fix"):
        rc, out, err = cli_audit_ctx[key]
        assert rc == 0, f"Expected exit code 0 for {key}, got {rc}, err={err!r}, out={out!r}"
