"""pytest-bdd step definitions for Feature 36.3 Pre-Update Metadata Audit Gate."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import MetadataAuditError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.services.metadata_audit import (
    MetadataAuditReport,
    MetadataAuditService,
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
