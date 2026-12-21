"""BDD step definitions for Iteration 6 round-trip, hashing, and idempotency invariants."""

from __future__ import annotations

from typing import Any

import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.services.citation_service import CitationVerificationService
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer
from notebookbridge.services.metadata_audit import (
    MetadataAuditService,
    _is_valid_iso_timestamp,
)
from notebookbridge.services.notebook_compaction import (
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.streaming_compactor import StreamingCompactor
from notebookbridge.services.sync_ledger import SyncMappingLedger

FEATURE = "../../features/core_domain/iter6_roundtrip_hashing_idempotency.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "Lossless bundle round-trip preserves unicode, YAML-special titles, "
    "HTML-special IDs, and edge whitespace",
)
def test_lossless_roundtrip_special_chars() -> None:
    pass


@scenario(
    FEATURE,
    "Lossless multi-part round-trip restores oversized CRLF and unicode documents byte-for-byte",
)
def test_lossless_multipart_crlf_unicode() -> None:
    pass


@scenario(
    FEATURE,
    "LocalNotebookExporter frontmatter preserves origin metadata, tags, and YAML scalar types",
)
def test_exporter_frontmatter_metadata_and_types() -> None:
    pass


@scenario(
    FEATURE,
    "MetadataAuditService repair handles YAML null values without dropping metadata fields",
)
def test_metadata_audit_null_yaml_and_preserve() -> None:
    pass


@scenario(
    FEATURE,
    "MetadataAuditService rejects internal Z characters in ISO timestamps "
    "while accepting trailing Z",
)
def test_metadata_audit_iso_z_validation() -> None:
    pass


@scenario(
    FEATURE,
    "Logical content hashing is invariant across line endings and Unicode NFC/NFD forms",
)
def test_logical_hash_normalization() -> None:
    pass


@scenario(
    FEATURE,
    "CitationVerificationService matches equivalent Unicode NFC and NFD text identically",
)
def test_citation_nfc_nfd_similarity() -> None:
    pass


@scenario(
    FEATURE,
    "DeduplicationService classifies NFC/NFD and CRLF/LF variants as unchanged "
    "for the same source ID",
)
def test_dedup_nfc_nfd_crlf_unchanged() -> None:
    pass


@scenario(
    FEATURE,
    "StreamingCompactor splits CRLF and CR paragraphs properly without dropping valid content",
)
def test_streaming_compactor_crlf_paragraphs() -> None:
    pass


@scenario(
    FEATURE,
    "StreamingCompactor is idempotent across repeated invocations",
)
def test_streaming_compactor_idempotent() -> None:
    pass


@scenario(
    FEATURE,
    "SingleNotebookCompactionEngine counts removed duplicate paragraphs on CRLF documents",
)
def test_compaction_crlf_duplicate_count() -> None:
    pass


@scenario(
    FEATURE,
    "SourcePruningEngine pruning pipeline is idempotent and clamps relevance scores within bounds",
)
def test_pruning_idempotent_and_score_bounds() -> None:
    pass


@scenario(
    FEATURE,
    "SourcePruningEngine domain blacklist matches URLs with explicit port numbers",
)
def test_pruning_domain_blacklist_ports() -> None:
    pass


@scenario(
    FEATURE,
    "SemanticClusteringEngine produces deterministic cluster titles regardless of document order",
)
def test_clustering_deterministic_titles() -> None:
    pass


@scenario(
    FEATURE,
    "ContentDiffAnalyzer satisfies identity, symmetry, and preserves colliding numbered headings",
)
def test_diff_analyzer_symmetry_and_headings() -> None:
    pass


@scenario(
    FEATURE,
    "ConsolidationService slugify produces deterministic hashes for equivalent titles",
)
def test_consolidation_slugify_deterministic() -> None:
    pass


@scenario(
    FEATURE,
    "Empty inputs across services produce clean empty results",
)
def test_empty_inputs_clean() -> None:
    pass


# --- Scenario 1 ---
@given(
    "diverse source documents with unicode, special IDs, empty content, CRLF, and leading newlines"
)
def given_diverse_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="empty-1", title="", content=""),
        SourceDocument(
            id='id"&<>1',
            title="true",
            content="caf\u00e9 \U0001f680\n---\nbody line\n\n",
            metadata=ContextMetadata(
                author="Alice",
                tags=("alpha", "beta"),
                origin_provider="github",
                origin_uri="https://github.com/org/repo",
            ),
        ),
        SourceDocument(id="crlf-1", title="2026-01-01", content="line1\r\n\r\nline2\r\n"),
        SourceDocument(id="lead-1", title="null", content="\n\nleading newlines\n"),
    ]


@when("the documents are consolidated losslessly and uncompacted")
def when_consolidate_uncompact(ctx: dict[str, Any]) -> None:
    svc = ConsolidationService()
    bundles = svc.consolidate(ctx["docs"], lossless=True)
    ctx["restored"] = svc.uncompact(bundles)


@then("every restored document matches the original ID, title, content, and hash verbatim")
def then_restored_match(ctx: dict[str, Any]) -> None:
    orig_by_id = {d.id: d for d in ctx["docs"]}
    rest_by_id = {d.id: d for d in ctx["restored"]}
    assert set(orig_by_id.keys()) == set(rest_by_id.keys())
    for doc_id, orig in orig_by_id.items():
        rest = rest_by_id[doc_id]
        assert rest.id == orig.id
        assert rest.title == orig.title
        assert rest.content == orig.content
        assert rest.content_hash == ContentHash.from_payload(orig.content)


# --- Scenario 2 ---
@given("an oversized source document containing CRLF paragraph breaks and unicode text")
def given_oversized_crlf_doc(ctx: dict[str, Any]) -> None:
    part_a = ("caf\u00e9 " * 30).strip()
    part_b = ("na\u00efve " * 30).strip()
    ctx["big_doc"] = SourceDocument(
        id="big-crlf",
        title="Big CRLF Doc",
        content=f"{part_a}\r\n\r\n{part_b}\r\n",
    )


@when("the document is split losslessly into multiple bundles and uncompacted")
def when_split_and_uncompact(ctx: dict[str, Any]) -> None:
    svc = ConsolidationService()
    bundles = svc.consolidate([ctx["big_doc"]], max_words=20, lossless=True)
    ctx["bundles"] = bundles
    ctx["restored_big"] = svc.uncompact(bundles)


@then("the restored document content equals the original content byte-for-byte")
def then_big_doc_restored(ctx: dict[str, Any]) -> None:
    assert len(ctx["bundles"]) > 1
    assert len(ctx["restored_big"]) == 1
    assert ctx["restored_big"][0].content == ctx["big_doc"].content


# --- Scenario 3 ---
@given(
    "a source document with tags, origin_provider, origin_uri, "
    "and string-typed boolean and numeric fields"
)
def given_rich_export_doc(ctx: dict[str, Any]) -> None:
    ctx["export_doc"] = SourceDocument(
        id="exp-1",
        title="true",
        content="Export body",
        metadata=ContextMetadata(
            author="12345",
            tags=("tag1", "tag2"),
            origin_provider="github",
            origin_uri="https://github.com/org/repo",
            breadcrumbs=("root", "child"),
        ),
    )


@when("LocalNotebookExporter renders its YAML frontmatter")
def when_export_frontmatter(ctx: dict[str, Any]) -> None:
    exporter = LocalNotebookExporter()
    ctx["fm_text"] = exporter.format_yaml_frontmatter(ctx["export_doc"])


@then("parsing the frontmatter with safe_load preserves all fields and exact string types")
def then_verify_export_frontmatter(ctx: dict[str, Any]) -> None:
    parsed = yaml.safe_load(ctx["fm_text"].strip("-\n"))
    assert parsed["title"] == "true"
    assert isinstance(parsed["title"], str)
    assert parsed["author"] == "12345"
    assert isinstance(parsed["author"], str)
    assert parsed["tags"] == ["tag1", "tag2"]
    assert parsed["origin_provider"] == "github"
    assert parsed["origin_uri"] == "https://github.com/org/repo"
    assert parsed["breadcrumbs"] == ["root", "child"]


# --- Scenario 4 ---
@given("a document whose YAML frontmatter contains null timestamps and rich ContextMetadata")
def given_null_yaml_doc(ctx: dict[str, Any]) -> None:
    ctx["audit_doc"] = SourceDocument(
        id="aud-1",
        title="Audit Doc",
        content=(
            "---\n"
            "source_id: aud-1\n"
            "title: Audit Doc\n"
            "original_timestamp: null\n"
            "processed_timestamp: null\n"
            "original_source_location: null\n"
            "original_content_type: null\n"
            "---\n"
            "Hello audit body"
        ),
        metadata=ContextMetadata(
            creation_date="2026-01-01T00:00:00+00:00",
            modification_date="2026-02-01T00:00:00+00:00",
            sender="alice@example.com",
            subject="Quarterly Update",
            date="2026-01-01",
            is_attachment=True,
            is_cached=True,
            is_local=True,
            duration_seconds=42,
            resource_location="https://example.com/doc",
            content_type="text/markdown",
        ),
    )


@when("MetadataAuditService applies audit fixes with approval")
def when_apply_audit_fixes(ctx: dict[str, Any]) -> None:
    svc = MetadataAuditService()
    ledger = SyncMappingLedger()
    report = svc.audit([ctx["audit_doc"]], ledger, "notebooklm", "nb-1")
    ctx["repaired"] = svc.apply_audit_fixes([ctx["audit_doc"]], report, fix_approved=True)


@then(
    "valid metadata timestamps, sender, subject, duration_seconds, and boolean flags are preserved"
)
def then_verify_repaired_metadata(ctx: dict[str, Any]) -> None:
    meta = ctx["repaired"][0].metadata
    assert meta is not None
    assert meta.creation_date == "2026-01-01T00:00:00+00:00"
    assert meta.modification_date == "2026-02-01T00:00:00+00:00"
    assert meta.sender == "alice@example.com"
    assert meta.subject == "Quarterly Update"
    assert meta.date == "2026-01-01"
    assert meta.is_attachment is True
    assert meta.is_cached is True
    assert meta.is_local is True
    assert meta.duration_seconds == 42


# --- Scenario 5 ---
@given("valid and malformed ISO-8601 timestamp strings with Z characters")
def given_iso_timestamps(ctx: dict[str, Any]) -> None:
    ctx["timestamps"] = {
        "2026-01-01T12:00:00Z": True,
        "2026-01-01T12:00:00z": True,
        "2026-01-01T12:00:00+00:00": True,
        "2026-01-01TZ12:00:00": False,
        "2026-01-01T12:00:00ZZ": False,
        "None": False,
    }


@when("MetadataAuditService validates each timestamp string")
def when_validate_iso_timestamps(ctx: dict[str, Any]) -> None:
    ctx["ts_results"] = {ts: _is_valid_iso_timestamp(ts) for ts in ctx["timestamps"]}


@then("trailing Z UTC timestamps pass and internal or repeated Z timestamps fail")
def then_verify_iso_timestamps(ctx: dict[str, Any]) -> None:
    assert ctx["ts_results"] == ctx["timestamps"]


# --- Scenario 6 ---
@given("text variants differing only in CRLF, CR, LF, and Unicode NFC versus NFD normalization")
def given_text_variants(ctx: dict[str, Any]) -> None:
    ctx["variants"] = [
        "caf\u00e9\nline two\n",
        "cafe\u0301\r\nline two\r\n",
        "caf\u00e9\rline two\r",
    ]
    ctx["distinct"] = "caf\u00e9\nline three\n"


@when("logical content hashes are computed for each variant and a distinct payload")
def when_compute_logical_hashes(ctx: dict[str, Any]) -> None:
    ctx["variant_hashes"] = [ContentHash.from_logical_payload(v) for v in ctx["variants"]]
    ctx["distinct_hash"] = ContentHash.from_logical_payload(ctx["distinct"])


@then(
    "all equivalent variants produce the same hash "
    "and the distinct payload produces a different hash"
)
def then_verify_logical_hashes(ctx: dict[str, Any]) -> None:
    assert len(set(ctx["variant_hashes"])) == 1
    assert ctx["distinct_hash"] not in ctx["variant_hashes"]


# --- Scenario 7 ---
@given("transcript and source text differing only in Unicode NFC versus NFD normalization")
def given_nfc_nfd_citation(ctx: dict[str, Any]) -> None:
    ctx["text_nfc"] = "caf\u00e9 latte"
    ctx["text_nfd"] = "cafe\u0301 latte"


@when("CitationVerificationService computes text similarity")
def when_compute_citation_similarity(ctx: dict[str, Any]) -> None:
    svc = CitationVerificationService()
    ctx["citation_sim"] = svc.compute_similarity(ctx["text_nfc"], ctx["text_nfd"])


@then("the similarity score is 1.0")
def then_citation_sim_one(ctx: dict[str, Any]) -> None:
    assert ctx["citation_sim"] == pytest.approx(1.0)


# --- Scenario 8 ---
@given("an ingested state entry recorded with NFC LF content")
def given_ingested_nfc_state(ctx: dict[str, Any]) -> None:
    state = IngestionState()
    orig = "caf\u00e9\nline two"
    state.register_source(
        source_id="src-nfc",
        content_hash=ContentHash.from_payload(orig).hash_value,
        notebooklm_id="remote-1",
        logical_hash=ContentHash.from_logical_payload(orig).hash_value,
    )
    ctx["state"] = state


@when("DeduplicationService classifies an updated source with the same ID and NFD CRLF content")
def when_classify_nfd_crlf(ctx: dict[str, Any]) -> None:
    dedup = DeduplicationService()
    doc = SourceDocument(id="src-nfc", title="NFC", content="cafe\u0301\r\nline two")
    ctx["dedup_status"] = dedup.classify_source_change(doc, ctx["state"])


@then("the source change status is UNCHANGED")
def then_status_unchanged(ctx: dict[str, Any]) -> None:
    assert ctx["dedup_status"] == SourceChangeStatus.UNCHANGED


# --- Scenario 9 ---
@given(
    "a source document with CRLF paragraph breaks containing valid paragraphs "
    "and one boilerplate banner"
)
def given_crlf_stream_doc(ctx: dict[str, Any]) -> None:
    ctx["crlf_stream_doc"] = SourceDocument(
        id="stream-crlf",
        title="CRLF Stream",
        content=(
            "First unique paragraph.\r\n\r\nCookie policy banner.\r\n\r\nFirst unique paragraph."
        ),
    )


@when("StreamingCompactor processes the stream")
def when_streaming_compactor_runs(ctx: dict[str, Any]) -> None:
    compactor = StreamingCompactor()
    docs, report = compactor.process_stream([ctx["crlf_stream_doc"]])
    ctx["stream_out"] = docs
    ctx["stream_report"] = report


@then(
    "valid paragraphs are preserved, the boilerplate banner is scrubbed, and duplicates are removed"
)
def then_verify_crlf_stream(ctx: dict[str, Any]) -> None:
    content = ctx["stream_out"][0].content
    report = ctx["stream_report"]
    assert "First unique paragraph." in content
    assert "Cookie policy" not in content
    assert report.boilerplate_paragraphs_scrubbed == 1
    assert report.paragraphs_deduplicated == 1


# --- Scenario 10 ---
@given("a stream of documents with boilerplate and duplicate paragraphs")
def given_idempotent_stream(ctx: dict[str, Any]) -> None:
    ctx["idem_docs"] = [
        SourceDocument(
            id="s1",
            title="S1",
            content="Alpha content.\n\nAll rights reserved.\n\nAlpha content.",
        ),
        SourceDocument(
            id="s2",
            title="S2",
            content="Beta content.\n\nAlpha content.",
        ),
    ]


@when("StreamingCompactor processes the stream twice consecutively")
def when_stream_twice(ctx: dict[str, Any]) -> None:
    compactor = StreamingCompactor()
    pass1, _ = compactor.process_stream(ctx["idem_docs"])
    pass2, report2 = compactor.process_stream(pass1)
    ctx["pass1"] = pass1
    ctx["pass2"] = pass2
    ctx["report2"] = report2


@then("the second pass produces identical document contents and zero additional removals")
def then_stream_idempotent(ctx: dict[str, Any]) -> None:
    assert [d.content for d in ctx["pass1"]] == [d.content for d in ctx["pass2"]]
    assert ctx["report2"].paragraphs_deduplicated == 0
    assert ctx["report2"].boilerplate_paragraphs_scrubbed == 0


# --- Scenario 11 ---
@given("a source document with duplicate paragraphs separated by CRLF blank lines")
def given_compaction_crlf_doc(ctx: dict[str, Any]) -> None:
    ctx["comp_doc"] = SourceDocument(
        id="c1",
        title="Compaction CRLF",
        content="Para one unique.\r\n\r\nPara one unique.\r\n\r\nPara two unique.",
    )


@when("SingleNotebookCompactionEngine compacts the notebook in dry-run mode")
def when_compact_dry_run(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    ctx["comp_result"] = engine.compact_notebook("nb", sources=[ctx["comp_doc"]], dry_run=True)


@then("the diff summary reports a positive removed_duplicate_paragraphs count")
def then_verify_comp_diff_summary(ctx: dict[str, Any]) -> None:
    summaries = ctx["comp_result"].diff_summaries
    assert len(summaries) == 1
    assert summaries[0].removed_duplicate_paragraphs == 1


# --- Scenario 12 ---
@given("source documents with matching query terms and optional noise patterns")
def given_pruning_docs(ctx: dict[str, Any]) -> None:
    ctx["prune_docs"] = [
        SourceDocument(id="p1", title="P1", content="alpha beta gamma NOISE"),
        SourceDocument(id="p2", title="P2", content="delta epsilon zeta"),
    ]
    ctx["prune_query"] = "alpha beta gamma"


@when("SourcePruningEngine computes relevance scores and runs pruning twice")
def when_prune_twice(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine(noise_patterns=[r"NOISE"], min_relevance_score=0.1)
    ctx["rel_scores"] = [
        engine.compute_relevance_score(d, ctx["prune_query"]) for d in ctx["prune_docs"]
    ]
    first = engine.prune(ctx["prune_docs"], query=ctx["prune_query"])
    second = engine.prune(first, query=ctx["prune_query"])
    ctx["prune_first"] = first
    ctx["prune_second"] = second


@then("every relevance score stays within 0.0 to 1.0 and pruning twice yields identical output")
def then_verify_pruning_idempotent(ctx: dict[str, Any]) -> None:
    for score in ctx["rel_scores"]:
        assert 0.0 <= score <= 1.0
    assert [d.id for d in ctx["prune_first"]] == [d.id for d in ctx["prune_second"]]
    assert [d.content for d in ctx["prune_first"]] == [d.content for d in ctx["prune_second"]]


# --- Scenario 13 ---
@given("a SourcePruningEngine with a blacklisted domain")
def given_blacklisted_engine(ctx: dict[str, Any]) -> None:
    ctx["bl_engine"] = SourcePruningEngine(domain_blacklist=["evil.com"])


@when("checking URLs with standard ports, explicit ports, subdomains, and benign domains")
def when_check_urls(ctx: dict[str, Any]) -> None:
    eng: SourcePruningEngine = ctx["bl_engine"]
    ctx["bl_results"] = {
        "https://evil.com/page": eng.is_domain_blacklisted("https://evil.com/page"),
        "https://evil.com:8443/page": eng.is_domain_blacklisted("https://evil.com:8443/page"),
        "https://sub.evil.com:443/a": eng.is_domain_blacklisted("https://sub.evil.com:443/a"),
        "https://notevil.com/page": eng.is_domain_blacklisted("https://notevil.com/page"),
    }


@then("blacklisted hosts with or without explicit ports are rejected while benign hosts pass")
def then_verify_bl_results(ctx: dict[str, Any]) -> None:
    assert ctx["bl_results"] == {
        "https://evil.com/page": True,
        "https://evil.com:8443/page": True,
        "https://sub.evil.com:443/a": True,
        "https://notevil.com/page": False,
    }


# --- Scenario 14 ---
@given("two related documents with tied term weights")
def given_tied_cluster_docs(ctx: dict[str, Any]) -> None:
    ctx["cl_d1"] = SourceDocument(id="a", title="Alpha", content="alpha beta gamma")
    ctx["cl_d2"] = SourceDocument(id="b", title="Delta", content="alpha beta delta")


@when("SemanticClusteringEngine clusters the documents in both input orders")
def when_cluster_both_orders(ctx: dict[str, Any]) -> None:
    eng = SemanticClusteringEngine(similarity_threshold=0.1)
    ctx["cl_1"] = eng.cluster_documents([ctx["cl_d1"], ctx["cl_d2"]])
    ctx["cl_2"] = eng.cluster_documents([ctx["cl_d2"], ctx["cl_d1"]])


@then("the resulting cluster titles are identical")
def then_cluster_titles_equal(ctx: dict[str, Any]) -> None:
    assert [c.title for c in ctx["cl_1"]] == [c.title for c in ctx["cl_2"]]


# --- Scenario 15 ---
@given(
    "baseline and current Markdown documents including duplicate headings "
    "and a literal numbered heading"
)
def given_diff_docs(ctx: dict[str, Any]) -> None:
    ctx["diff_a"] = "# Intro\nfirst\n\n# Shared\nold text\n\n# Removed\ngone\n"
    ctx["diff_b"] = "# Intro\nfirst\n\n# Shared\nnew text\n\n# Added\nhello\n"
    ctx["colliding_md"] = "# Intro\nfirst\n\n# Intro\nsecond\n\n# Intro (2)\nthird\n"


@when("ContentDiffAnalyzer computes identity, forward, reverse diffs, and parses sections")
def when_run_diff_analyzer(ctx: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()
    ctx["diff_id"] = analyzer.compute_delta("e1", "u", "T", ctx["diff_a"], ctx["diff_a"])
    ctx["diff_fwd"] = analyzer.compute_delta("e1", "u", "T", ctx["diff_a"], ctx["diff_b"])
    ctx["diff_rev"] = analyzer.compute_delta("e1", "u", "T", ctx["diff_b"], ctx["diff_a"])
    ctx["parsed_sections"] = analyzer._parse_sections(ctx["colliding_md"])  # noqa: SLF001


@then(
    "identity diff is UNCHANGED, forward and reverse diffs are symmetric, "
    "and no heading is overwritten"
)
def then_verify_diff_properties(ctx: dict[str, Any]) -> None:
    assert ctx["diff_id"].change_status == SourceChangeStatus.UNCHANGED
    assert not ctx["diff_id"].unified_diff
    fwd = ctx["diff_fwd"]
    rev = ctx["diff_rev"]
    assert {s.heading: s.current_text for s in fwd.added_sections} == {
        s.heading: s.previous_text for s in rev.removed_sections
    }
    assert {s.heading: s.previous_text for s in fwd.removed_sections} == {
        s.heading: s.current_text for s in rev.added_sections
    }
    assert len(ctx["parsed_sections"]) == 3
    assert set(ctx["parsed_sections"].values()) == {"first", "second", "third"}


# --- Scenario 16 ---
@given("notebook names with unicode, punctuation, and mixed casing")
def given_slug_names(ctx: dict[str, Any]) -> None:
    ctx["slug_names"] = ["My Notebook! v1", "Caf\u00e9 Notes #2", "my notebook v1"]


@when("ConsolidationService generates slugs repeatedly")
def when_slugify(ctx: dict[str, Any]) -> None:
    ctx["slugs_1"] = [
        ConsolidationService._slugify(n)  # noqa: SLF001
        for n in ctx["slug_names"]
    ]
    ctx["slugs_2"] = [
        ConsolidationService._slugify(n)  # noqa: SLF001
        for n in ctx["slug_names"]
    ]


@then("identical inputs always yield identical slugs and distinct inputs do not collide")
def then_verify_slugs(ctx: dict[str, Any]) -> None:
    assert ctx["slugs_1"] == ctx["slugs_2"]
    assert len(set(ctx["slugs_1"])) == len(ctx["slug_names"])


# --- Scenario 17 ---
@given("empty document collections for compaction, clustering, pruning, citation, and diffing")
def given_empty_inputs(ctx: dict[str, Any]) -> None:
    ctx["empty_docs"] = []


@when("each service processes the empty input")
def when_process_empty(ctx: dict[str, Any]) -> None:
    docs: list[SourceDocument] = ctx["empty_docs"]
    ctx["empty_consolidated"] = ConsolidationService().consolidate(docs)
    ctx["empty_stream"], _ = StreamingCompactor().process_stream(docs)
    ctx["empty_clusters"] = SemanticClusteringEngine().cluster_documents(docs)
    ctx["empty_pruned"] = SourcePruningEngine().prune(docs)
    ctx["empty_lineage"] = CitationVerificationService().build_lineage_graph([], docs)
    ctx["empty_diff"] = ContentDiffAnalyzer().compute_delta("e", "u", "T", "", "")


@then("each service returns an empty or unchanged result without raising errors")
def then_verify_empty(ctx: dict[str, Any]) -> None:
    assert ctx["empty_consolidated"] == []
    assert ctx["empty_stream"] == []
    assert ctx["empty_clusters"] == []
    assert ctx["empty_pruned"] == []
    assert ctx["empty_lineage"].nodes == {} or len(ctx["empty_lineage"].nodes) == 0
    assert ctx["empty_diff"].change_status == SourceChangeStatus.UNCHANGED
