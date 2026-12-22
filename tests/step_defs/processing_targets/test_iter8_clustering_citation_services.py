"""Iteration 8 BDD tests for clustering, citation, metadata audit, and consolidation fixes."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.audio_studio import TranscriptSegment
from notebookbridge.domain.exceptions import (
    CompactionIntegrityError,
    ConsolidationError,
    ValidationError,
)
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.services.citation_service import CitationVerificationService
from notebookbridge.services.consolidation import (
    ConsolidationMode,
    ConsolidationService,
    LosslessBundleCodec,
)
from notebookbridge.services.metadata_audit import (
    MetadataAuditReport,
    MetadataAuditService,
    MetadataIssue,
)
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    validate_merge_destination_name,
)
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncMappingLedger

FEATURE = "../../features/processing_targets/iter8_clustering_citation_services.feature"


def _doc(doc_id: str, title: str, content: str) -> SourceDocument:
    return SourceDocument(
        id=doc_id,
        title=title,
        content=content,
        content_hash=ContentHash.from_payload(content),
    )


# --- Scenario 1: SemanticClusteringEngine ---


@scenario(
    FEATURE,
    "SemanticClusteringEngine rejects invalid similarity_threshold in constructor and override",
)
def test_clustering_threshold_validation() -> None:
    pass


@given("a SemanticClusteringEngine with default settings", target_fixture="ctx")
def given_clustering_engine() -> dict[str, Any]:
    return {
        "engine": SemanticClusteringEngine(),
        "docs": [_doc("d1", "Alpha", "python testing code"), _doc("d2", "Beta", "python testing")],
        "invalid_values": [
            -0.01,
            1.01,
            math.nan,
            math.inf,
            -math.inf,
            True,
            False,
            "0.5",
        ],
    }


@when("clustering documents or initializing with invalid similarity thresholds")
def when_invalid_clustering_thresholds(ctx: dict[str, Any]) -> None:
    engine: SemanticClusteringEngine = ctx["engine"]
    docs: list[SourceDocument] = ctx["docs"]
    errors: list[str] = []

    for bad in ctx["invalid_values"]:
        try:
            SemanticClusteringEngine(similarity_threshold=bad)
        except ValidationError:
            pass
        else:
            errors.append(f"__init__ accepted {bad!r}")

        try:
            engine.cluster_documents(docs, similarity_threshold=bad)
        except ValidationError:
            pass
        else:
            errors.append(f"cluster_documents(docs) accepted {bad!r}")

        try:
            engine.cluster_documents([], similarity_threshold=bad)
        except ValidationError:
            pass
        else:
            errors.append(f"cluster_documents([]) accepted {bad!r}")

    ctx["errors"] = errors


@then("each invalid threshold raises ValidationError including on empty documents")
def then_clustering_thresholds_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == [], f"Unexpected accepted thresholds: {ctx['errors']}"


# --- Scenario 2: CitationVerificationService ---


@scenario(
    FEATURE,
    "CitationVerificationService rejects duplicate source_id nodes and invalid min_confidence",
)
def test_citation_duplicate_and_threshold() -> None:
    pass


@given("a CitationVerificationService instance", target_fixture="ctx")
def given_citation_service() -> dict[str, Any]:
    return {"service": CitationVerificationService()}


@when("building a lineage graph with duplicate source_id documents or invalid min_confidence")
def when_citation_invalid_inputs(ctx: dict[str, Any]) -> None:
    service: CitationVerificationService = ctx["service"]
    seg = TranscriptSegment(
        speaker="Host",
        start_time_seconds=0.0,
        end_time_seconds=1.0,
        text="alpha beta gamma",
    )
    dup_sources = [
        _doc("dup-1", "First", "alpha beta gamma"),
        _doc("dup-1", "Second", "delta epsilon zeta"),
    ]
    ctx["dup_raised"] = False
    try:
        service.build_lineage_graph([seg], dup_sources)
    except ValidationError:
        ctx["dup_raised"] = True

    single = [_doc("s1", "One", "alpha beta gamma")]
    bad_conf_errors: list[str] = []
    for bad in (-0.1, 1.1, math.nan, math.inf, -math.inf, True, False, "0.2"):
        try:
            service.build_lineage_graph([seg], single, min_confidence=cast("Any", bad))
        except ValidationError:
            pass
        else:
            bad_conf_errors.append(f"min_confidence accepted {bad!r}")
    ctx["bad_conf_errors"] = bad_conf_errors


@then("ValidationError is raised instead of silently overwriting nodes or ignoring thresholds")
def then_citation_errors_raised(ctx: dict[str, Any]) -> None:
    assert ctx["dup_raised"] is True
    assert ctx["bad_conf_errors"] == []


# --- Scenario 3: MetadataAuditService null/empty source_id ---


@scenario(
    FEATURE,
    "MetadataAuditService avoids literal None source_id and empty-id ledger collisions",
)
def test_metadata_audit_null_and_empty_source_id() -> None:
    pass


@given(
    "a document with null frontmatter source_id and a document with empty source_id",
    target_fixture="ctx",
)
def given_null_empty_docs() -> dict[str, Any]:
    null_doc_content = "---\nsource_id: null\ntitle: Null Doc\n---\nBody A\n"
    empty_doc_content = "---\ntitle: Empty ID Doc\n---\nBody B\n"
    null_doc = SourceDocument(
        id="",
        title="Null Doc",
        content=null_doc_content,
        content_hash=ContentHash.from_payload("Body A\n"),
    )
    empty_doc = SourceDocument(
        id="",
        title="Empty ID Doc",
        content=empty_doc_content,
        content_hash=ContentHash.from_payload("Body B\n"),
    )
    return {"docs": [null_doc, empty_doc]}


@given("a sync ledger containing entries for literal none and empty source_id")
def given_ledger_with_none_and_empty(ctx: dict[str, Any]) -> None:
    ledger = SyncMappingLedger()
    ledger.entries["k1"] = SyncLedgerEntry(
        source_id="none",
        part_index=0,
        title="None Entry",
        logical_hash="old-hash-1",
        content_hash="old-hash-1",
        bundle_id="b1",
        target_type="notebooklm",
        target_destination_id="nb-1",
        notebook_slug="nb-1",
    )
    ledger.entries["k2"] = SyncLedgerEntry(
        source_id="",
        part_index=0,
        title="Empty Entry",
        logical_hash="old-hash-2",
        content_hash="old-hash-2",
        bundle_id="b2",
        target_type="notebooklm",
        target_destination_id="nb-1",
        notebook_slug="nb-1",
    )
    ctx["ledger"] = ledger


@when("auditing metadata against the ledger")
def when_audit_metadata(ctx: dict[str, Any]) -> None:
    service = MetadataAuditService()
    ctx["report"] = service.audit(ctx["docs"], ctx["ledger"], "notebooklm", "nb-1")


@then("no spurious ledger content_hash issue is emitted for literal none or empty source_id")
def then_no_spurious_ledger_issues(ctx: dict[str, Any]) -> None:
    report: MetadataAuditReport = ctx["report"]
    ledger_hash_issues = [i for i in report.issues if i.field_name == "ledger.content_hash"]
    assert ledger_hash_issues == []


# --- Scenario 4: MetadataAuditService repair preserves fm fields & normalized IDs ---


@scenario(
    FEATURE,
    "MetadataAuditService preserves frontmatter location and content_type "
    "and matches normalized IDs on repair",
)
def test_metadata_audit_repair_preservation() -> None:
    pass


@given(
    "a document with frontmatter resource_location and content_type but missing timestamp",
    target_fixture="ctx",
)
def given_doc_with_fm_fields() -> dict[str, Any]:
    body = "Important content body."
    content = (
        "---\n"
        "title: FM Doc\n"
        "resource_location: https://example.com/resource\n"
        "content_type: text/plain\n"
        "---\n"
        f"{body}"
    )
    doc = SourceDocument(
        id="docs/alpha.md",
        title="FM Doc",
        content=content,
        content_hash=ContentHash.from_payload(body),
    )
    return {"doc": doc}


@when("auditing and applying approved fixes with a backslash-normalized issue source_id")
def when_apply_fixes_with_normalized_id(ctx: dict[str, Any]) -> None:
    service = MetadataAuditService()
    report = MetadataAuditReport(
        passed=False,
        issues=[
            MetadataIssue(
                source_id="docs\\alpha.md",
                field_name="original_timestamp",
                expected_value="ISO-8601 timestamp",
                actual_value="",
                severity="error",
                can_auto_fix=True,
            )
        ],
        auto_fixable_count=1,
        blocking_count=1,
    )
    repaired = service.apply_audit_fixes([ctx["doc"]], report, fix_approved=True)
    ctx["repaired"] = repaired[0]


@then("repaired document preserves resource_location and content_type and repairs timestamps")
def then_repaired_preserves_fm_fields(ctx: dict[str, Any]) -> None:
    repaired: SourceDocument = ctx["repaired"]
    assert repaired.metadata is not None
    assert repaired.metadata.resource_location == "https://example.com/resource"
    assert repaired.metadata.content_type == "text/plain"
    assert repaired.metadata.creation_date != ""


# --- Scenario 5: ConsolidationService bounds ---


@scenario(
    FEATURE,
    "ConsolidationService rejects boolean and non-integer bounds",
)
def test_consolidation_rejects_bool_and_float_bounds() -> None:
    pass


@given("sample documents for consolidation", target_fixture="ctx")
def given_consolidation_docs() -> dict[str, Any]:
    return {"docs": [_doc("c1", "Doc 1", "one two three four")]}


def _expect_consolidation_error(fn: Any, label: str, errors: list[str]) -> None:
    try:
        fn()
    except ConsolidationError:
        pass
    else:
        errors.append(label)


@when("passing bool or float values for max_words, default_max_words, or target_capacity")
def when_invalid_consolidation_bounds(ctx: dict[str, Any]) -> None:
    errors: list[str] = []
    docs = ctx["docs"]
    service = ConsolidationService()

    for bad in (True, False, 0, -1, 1.5, math.nan, math.inf):
        val = cast("Any", bad)
        _expect_consolidation_error(
            lambda v=val: ConsolidationService(default_max_words=v),
            f"ConsolidationService accepted {bad!r}",
            errors,
        )
        _expect_consolidation_error(
            lambda v=val: service.consolidate(docs, max_words=v),
            f"consolidate(max_words) accepted {bad!r}",
            errors,
        )
        _expect_consolidation_error(
            lambda v=val: LosslessBundleCodec.split_preserving_text("hello world", v),
            f"split_preserving_text accepted {bad!r}",
            errors,
        )

    for bad_cap in (True, False, -1, 1.5, math.nan):
        cap = cast("Any", bad_cap)
        _expect_consolidation_error(
            lambda c=cap: service.consolidate(
                docs,
                mode=ConsolidationMode.FILL_CAPACITY,
                target_capacity=c,
            ),
            f"target_capacity accepted {bad_cap!r}",
            errors,
        )

    ctx["errors"] = errors


@then("ConsolidationError is raised in every case")
def then_consolidation_bounds_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == [], f"Unexpected accepted bounds: {ctx['errors']}"


# --- Scenario 6: ConsolidationService uncompact corruption ---


@scenario(
    FEATURE,
    "ConsolidationService uncompact rejects non-dict frontmatter, invalid integer fields, "
    "and inconsistent total_parts",
)
def test_uncompact_malformed_frontmatter() -> None:
    pass


@given(
    "corrupted lossless bundles with list frontmatter, bad integer fields, "
    "bad breadcrumbs, and mismatched total_parts",
    target_fixture="ctx",
)
def given_corrupted_bundles() -> dict[str, Any]:
    body = "hello"
    sha = ContentHash.from_payload(body).hash_value
    list_fm = (
        f'<!-- nb-source:start id="x" part="1" total="1" sha256="{sha}" -->\n'
        "---\n- a\n- b\n---\n\n"
        f"{body}\n"
        '<!-- nb-source:end id="x" part="1" -->'
    )
    bad_part_idx = (
        f'<!-- nb-source:start id="x" part="1" total="1" sha256="{sha}" -->\n'
        f"---\npart_index: not_an_int\ntotal_parts: 1\ncontent_hash: {sha}\n---\n\n"
        f"{body}\n"
        '<!-- nb-source:end id="x" part="1" -->'
    )
    bad_file_size = (
        f'<!-- nb-source:start id="x" part="1" total="1" sha256="{sha}" -->\n'
        f"---\npart_index: 0\ntotal_parts: 1\nfile_size: bad\ncontent_hash: {sha}\n---\n\n"
        f"{body}\n"
        '<!-- nb-source:end id="x" part="1" -->'
    )
    mismatched_total = (
        f'<!-- nb-source:start id="x" part="1" total="2" sha256="{sha}" -->\n'
        f"---\npart_index: 0\ntotal_parts: 2\ncontent_hash: {sha}\n---\n\n"
        "hel\n"
        '<!-- nb-source:end id="x" part="1" -->\n'
        f'<!-- nb-source:start id="x" part="2" total="3" sha256="{sha}" -->\n'
        f"---\npart_index: 1\ntotal_parts: 3\ncontent_hash: {sha}\n---\n\n"
        "lo\n"
        '<!-- nb-source:end id="x" part="2" -->'
    )
    bad_breadcrumbs = (
        f'<!-- nb-source:start id="x" part="1" total="1" sha256="{sha}" -->\n'
        f"---\npart_index: 0\ntotal_parts: 1\nbreadcrumbs: 123\ncontent_hash: {sha}\n---\n\n"
        f"{body}\n"
        '<!-- nb-source:end id="x" part="1" -->'
    )
    return {
        "corrupt": [list_fm, bad_part_idx, bad_file_size, mismatched_total],
        "bad_breadcrumbs": bad_breadcrumbs,
    }


@when("uncompacting each bundle")
def when_uncompact_each(ctx: dict[str, Any]) -> None:
    service = ConsolidationService()
    raised_flags: list[bool] = []
    for bundle in ctx["corrupt"]:
        with pytest.raises(CompactionIntegrityError):
            service.uncompact(bundle)
        raised_flags.append(True)
    ctx["raised_flags"] = raised_flags
    restored = service.uncompact(ctx["bad_breadcrumbs"])
    ctx["restored_breadcrumbs"] = restored[0].metadata.breadcrumbs if restored[0].metadata else None


@then(
    "CompactionIntegrityError is raised for structural corruption "
    "and non-list breadcrumbs degrade cleanly"
)
def then_uncompact_results(ctx: dict[str, Any]) -> None:
    assert all(ctx["raised_flags"])
    assert len(ctx["raised_flags"]) == 4
    assert ctx["restored_breadcrumbs"] == ()


# --- Scenario 7: MultiNotebookConsolidationEngine ---


@scenario(
    FEATURE,
    "MultiNotebookConsolidationEngine guards non-sequence dict docs, None object attrs, "
    "and NFC destination collisions",
)
def test_notebook_consolidation_guards() -> None:
    pass


@given("a MultiNotebookConsolidationEngine instance", target_fixture="ctx")
def given_nb_consolidation_engine() -> dict[str, Any]:
    return {"engine": MultiNotebookConsolidationEngine()}


@when(
    "extracting malformed dict documents, converting objects with None attributes, "
    "and checking NFC/NFD collisions"
)
def when_nb_consolidation_edge_cases(ctx: dict[str, Any]) -> None:
    engine: MultiNotebookConsolidationEngine = ctx["engine"]
    docs_int, _ = engine._extract_from_item({"documents": 123})  # noqa: SLF001
    docs_str, _ = engine._extract_from_item({"documents": "hello"})  # noqa: SLF001
    ctx["docs_int"] = docs_int
    ctx["docs_str"] = docs_str

    obj = SimpleNamespace(id=None, source_id=None, title=None, content=None, url=None)
    ctx["converted"] = engine._to_source_document(obj)  # noqa: SLF001

    is_valid, suggested = validate_merge_destination_name(
        dest_name="Cafe\u0301",
        selected_source_titles=["Caf\u00e9"],
        existing_titles=[],
        allow_overwrite=False,
    )
    ctx["collision_valid"] = is_valid
    ctx["collision_suggested"] = suggested


@then(
    "non-sequence documents are ignored safely, None attributes do not become literal None, "
    "and Unicode collisions are caught"
)
def then_nb_consolidation_edge_cases(ctx: dict[str, Any]) -> None:
    assert ctx["docs_int"] == []
    assert ctx["docs_str"] == []
    converted: SourceDocument = ctx["converted"]
    assert converted.id == "doc"
    assert converted.title == "Untitled"
    assert converted.content == ""
    assert ctx["collision_valid"] is False
    assert "(Merged " in ctx["collision_suggested"]
