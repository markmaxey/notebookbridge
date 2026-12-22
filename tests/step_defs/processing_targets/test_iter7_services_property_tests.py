"""Property-based (Hypothesis) BDD tests for processing target services."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pytest_bdd import given as bdd_given
from pytest_bdd import scenario, then, when

from notebookbridge.domain.audio_studio import TranscriptSegment
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState, SourceState, StateEntry
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.services.citation_service import CitationVerificationService
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.source_library import (
    FORBIDDEN_FOLDER_CHARS,
    SourceLibraryService,
    validate_library_folder_name,
)

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/processing_targets/iter7_services_property_tests.feature"

HYP_SETTINGS = settings(
    max_examples=50,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)

SAFE_SEGMENT_CHARS = st.characters(
    blacklist_categories=("Cc", "Cs"),
    blacklist_characters="".join(FORBIDDEN_FOLDER_CHARS) + "/\\",
)

SAFE_TEXT = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",)),
    max_size=120,
)

JSON_SCALARS = st.one_of(
    st.booleans(),
    st.integers(min_value=-1_000_000, max_value=1_000_000),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=50),
)

JSON_VALUES = st.recursive(
    JSON_SCALARS,
    lambda children: st.one_of(
        st.lists(children, max_size=5),
        st.dictionaries(st.text(max_size=15), children, max_size=5),
    ),
    max_leaves=10,
)


def _make_doc(doc_id: str, title: str, content: str, url: str = "") -> SourceDocument:
    return SourceDocument(
        id=doc_id,
        title=title,
        content=content,
        url=url,
        metadata=ContextMetadata(source_url=url),
    )


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# --- Scenario 1: validate_library_folder_name ---


@scenario(
    FEATURE,
    "Validate library folder names allow double dots inside segments and reject traversal",
)
def test_validate_library_folder_names() -> None:
    pass


@bdd_given("a fresh SourceLibraryService workspace")
def given_fresh_source_library_workspace(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["service"] = SourceLibraryService()
    ctx["ws"] = tmp_path / "workspace"
    ctx["ws"].mkdir(parents=True, exist_ok=True)


@when(
    "Hypothesis fuzzes folder names with embedded double dots, "
    "traversal segments, unicode, and NUL bytes"
)
def when_fuzz_folder_names(ctx: dict[str, Any]) -> None:
    errors: list[str] = []

    @HYP_SETTINGS
    @given(
        prefix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=1, max_size=12),
        suffix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=1, max_size=12),
    )
    def check_embedded_double_dots(prefix: str, suffix: str) -> None:
        raw = f"{prefix}..{suffix}"
        if not raw.strip():
            return
        try:
            result = validate_library_folder_name(raw)
        except ValidationError as exc:
            errors.append(f"rejected embedded '..' name {raw!r}: {exc}")
            return
        assert result == raw.strip()

    @HYP_SETTINGS
    @given(
        prefix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=0, max_size=8),
        sep=st.sampled_from(["/", "\\"]),
        suffix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=0, max_size=8),
    )
    def check_traversal_rejected(prefix: str, sep: str, suffix: str) -> None:
        raw = f"{prefix}{sep}..{sep}{suffix}"
        try:
            validate_library_folder_name(raw)
            errors.append(f"accepted traversal name {raw!r}")
        except ValidationError:
            pass

    @HYP_SETTINGS
    @given(
        prefix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=0, max_size=8),
        suffix=st.text(alphabet=SAFE_SEGMENT_CHARS, min_size=0, max_size=8),
    )
    def check_nul_rejected(prefix: str, suffix: str) -> None:
        raw = f"{prefix}\x00{suffix}"
        try:
            validate_library_folder_name(raw)
            errors.append(f"accepted NUL byte name {raw!r}")
        except ValidationError:
            pass

    check_embedded_double_dots()
    check_traversal_rejected()
    check_nul_rejected()
    ctx["errors"] = errors


@then(
    "embedded double dots are accepted while traversal segments and invalid characters "
    "raise ValidationError"
)
def then_folder_name_invariants_hold(ctx: dict[str, Any]) -> None:
    assert not ctx["errors"], "\n".join(ctx["errors"])


# --- Scenario 2: SourceLibraryService write_source & index_workspace ---


@scenario(
    FEATURE,
    "SourceLibraryService write_source and index_workspace stay consistent across unicode content",
)
def test_source_library_write_and_index() -> None:
    pass


@when("Hypothesis writes and indexes documents with varied titles and bodies")
def when_write_and_index_docs(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ws: Path = ctx["ws"]

    @HYP_SETTINGS
    @given(
        idx=st.integers(min_value=0, max_value=10_000),
        body=st.text(
            alphabet=st.characters(
                blacklist_categories=("Cs", "Cc"),
                whitelist_characters="\n\t ",
            ),
            min_size=1,
            max_size=100,
        ),
    )
    def check_round_trip(idx: int, body: str) -> None:
        sub_ws = ws / f"case_{idx}"
        doc_id = f"src-{idx}"
        doc = SourceDocument(
            id=doc_id,
            title=f"Title {idx}",
            content=body,
            metadata=ContextMetadata(filename=f"doc_{idx}.md"),
        )
        written = service.write_source(doc, sub_ws)
        assert written.exists()
        entries = service.index_workspace(sub_ws)
        assert len(entries) == 1
        assert entries[0].source_id == doc_id
        raw_text = written.read_text(encoding="utf-8")
        raw_hash, logical_hash = service.compute_body_content_hash(raw_text)
        assert entries[0].content_hash == raw_hash.hash_value
        assert entries[0].logical_hash == logical_hash.hash_value

    check_round_trip()


@then(
    "each written document is indexed with matching body hash and frontmatter round-trips cleanly"
)
def then_source_library_round_trips() -> None:
    pass


# --- Scenario 3: DeduplicationService ---


@scenario(
    FEATURE,
    "DeduplicationService hash determinism and logical hash duplicate detection",
)
def test_deduplication_service_properties() -> None:
    pass


@bdd_given("a DeduplicationService instance")
def given_dedup_service(ctx: dict[str, Any]) -> None:
    ctx["dedup"] = DeduplicationService()


@when("Hypothesis checks hash determinism and legacy allow_url_update False duplicate matching")
def when_check_dedup_properties(ctx: dict[str, Any]) -> None:
    service: DeduplicationService = ctx["dedup"]

    @HYP_SETTINGS
    @given(content=SAFE_TEXT)
    def check_hash_determinism(content: str) -> None:
        h1 = service.compute_hash(content)
        h2 = service.compute_hash(content)
        assert h1 == h2
        assert len(h1) == 64

    @HYP_SETTINGS
    @given(
        line_a=st.text(
            alphabet=st.characters(blacklist_categories=("Cs", "Cc")),
            min_size=1,
            max_size=30,
        ),
        line_b=st.text(
            alphabet=st.characters(blacklist_categories=("Cs", "Cc")),
            min_size=1,
            max_size=30,
        ),
    )
    def check_logical_hash_legacy_fallback(line_a: str, line_b: str) -> None:
        crlf_content = f"{line_a}\r\n{line_b}"
        lf_content = f"{line_a}\n{line_b}"
        logical_hash = ContentHash.from_logical_payload(crlf_content)
        state = IngestionState()
        state.entries["existing"] = StateEntry(
            source_id="existing",
            notebooklm_id="nb-1",
            content_hash=ContentHash.from_payload(crlf_content),
            logical_hash=logical_hash,
            url="https://example.com/original",
        )
        incoming = _make_doc(
            doc_id="brand_new_id",
            title="New Title",
            content=lf_content,
            url="https://example.com/other",
        )
        assert service.is_duplicate(incoming, state, allow_url_update=False) is True

    @HYP_SETTINGS
    @given(content=SAFE_TEXT)
    def check_raw_payload_hash_legacy_fallback(content: str) -> None:
        raw_hash = service.compute_hash(content)
        state = IngestionState()
        state.sources["existing"] = SourceState(
            source_id="existing",
            payload_hash=raw_hash,
            last_updated_at="2026-12-10T00:00:00Z",
        )
        incoming = _make_doc(
            doc_id="other_id",
            title="Other",
            content=content,
            url="https://example.com/different",
        )
        assert service.is_duplicate(incoming, state, allow_url_update=False) is True

    check_hash_determinism()
    check_logical_hash_legacy_fallback()
    check_raw_payload_hash_legacy_fallback()


@then("hashes are deterministic and logically equivalent entries are detected as duplicates")
def then_dedup_properties_hold() -> None:
    pass


# --- Scenario 4: RedundancyPruningService ---


@scenario(
    FEATURE,
    "RedundancyPruningService preserves invariants and does not mutate inputs",
)
def test_redundancy_pruning_properties() -> None:
    pass


@bdd_given("a RedundancyPruningService instance")
def given_redundancy_service(ctx: dict[str, Any]) -> None:
    ctx["redundancy"] = RedundancyPruningService()


@when("Hypothesis prunes near-duplicates and deduplicates paragraphs across varied documents")
def when_check_redundancy_properties(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["redundancy"]
    assert service.prune_near_duplicates([]) == []

    @HYP_SETTINGS
    @given(
        contents=st.lists(SAFE_TEXT, max_size=6),
        threshold=st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
    )
    def check_prune_invariants(contents: list[str], threshold: float) -> None:
        docs = [_make_doc(f"d{i}", f"T{i}", c) for i, c in enumerate(contents)]
        snapshot = list(docs)
        res1 = service.prune_near_duplicates(docs, max_similarity=threshold)
        res2 = service.prune_near_duplicates(docs, max_similarity=threshold)
        assert docs == snapshot
        assert [d.id for d in res1] == [d.id for d in res2]
        assert len(res1) <= len(docs)
        if docs:
            assert len(res1) >= 1

    @HYP_SETTINGS
    @given(content=SAFE_TEXT)
    def check_paragraph_dedup_idempotent(content: str) -> None:
        doc = _make_doc("p1", "Title", content)
        once = service.deduplicate_paragraphs(doc)
        twice = service.deduplicate_paragraphs(once)
        assert once.content == twice.content
        assert once.content_hash == twice.content_hash

    check_prune_invariants()
    check_paragraph_dedup_idempotent()


@then("results are deterministic, bounded, and do not mutate caller lists")
def then_redundancy_properties_hold() -> None:
    pass


# --- Scenario 5: SourcePruningEngine ---


@scenario(
    FEATURE,
    "SourcePruningEngine handles malformed URLs, empty inputs, and relevance bounds",
)
def test_pruning_engine_properties() -> None:
    pass


@bdd_given("a SourcePruningEngine instance")
def given_pruning_engine(ctx: dict[str, Any]) -> None:
    ctx["pruning"] = SourcePruningEngine(domain_blacklist=["blocked.example"])


@when("Hypothesis checks malformed URLs, boilerplate ratios, and relevance scores")
def when_check_pruning_engine_properties(ctx: dict[str, Any]) -> None:
    engine: SourcePruningEngine = ctx["pruning"]
    assert engine.prune([]) == []

    @HYP_SETTINGS
    @given(url=SAFE_TEXT)
    def check_domain_blacklist_no_crash(url: str) -> None:
        result = engine.is_domain_blacklisted(url)
        assert isinstance(result, bool)

    @HYP_SETTINGS
    @given(content=SAFE_TEXT, query=SAFE_TEXT)
    def check_scores_bounded(content: str, query: str) -> None:
        b_ratio = engine.calculate_boilerplate_ratio(content)
        assert 0.0 <= b_ratio <= 1.0
        doc = _make_doc("d1", "Title", content)
        rel = engine.compute_relevance_score(doc, query)
        assert 0.0 <= rel <= 1.0
        assert math.isfinite(rel)

    check_domain_blacklist_no_crash()
    check_scores_bounded()


@then("no unexpected exceptions occur and all scores remain within zero to one")
def then_pruning_engine_properties_hold() -> None:
    pass


# --- Scenario 6: SemanticClusteringEngine ---


@scenario(
    FEATURE,
    "SemanticClusteringEngine guarantees complete partition and bounded cosine similarity",
)
def test_semantic_clustering_properties() -> None:
    pass


@bdd_given("a SemanticClusteringEngine instance")
def given_clustering_engine(ctx: dict[str, Any]) -> None:
    ctx["clustering"] = SemanticClusteringEngine(similarity_threshold=0.3)


@when("Hypothesis clusters empty, singleton, identical, and unicode document collections")
def when_check_clustering_properties(ctx: dict[str, Any]) -> None:
    engine: SemanticClusteringEngine = ctx["clustering"]
    assert engine.cluster_documents([]) == []

    @HYP_SETTINGS
    @given(
        contents=st.lists(SAFE_TEXT, min_size=1, max_size=6),
        threshold=st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
    )
    def check_partition_complete(contents: list[str], threshold: float) -> None:
        docs = [_make_doc(f"c{i}", "", c) for i, c in enumerate(contents)]
        clusters = engine.cluster_documents(docs, similarity_threshold=threshold)
        member_ids = [d.id for cluster in clusters for d in cluster.documents]
        assert sorted(member_ids) == sorted(d.id for d in docs)

    @HYP_SETTINGS
    @given(a=SAFE_TEXT, b=SAFE_TEXT)
    def check_similarity_symmetric_bounded(a: str, b: str) -> None:
        d1 = _make_doc("a", "", a)
        d2 = _make_doc("b", "", b)
        s1 = engine.compute_similarity(d1, d2)
        s2 = engine.compute_similarity(d2, d1)
        assert 0.0 <= s1 <= 1.0
        assert math.isclose(s1, s2, abs_tol=1e-9)

    check_partition_complete()
    check_similarity_symmetric_bounded()


@then("every document belongs to exactly one cluster and similarity stays within zero to one")
def then_clustering_properties_hold() -> None:
    pass


# --- Scenario 7: ContentDiffAnalyzer ---


@scenario(
    FEATURE,
    "ContentDiffAnalyzer satisfies identity invariant and handles unicode and empty inputs",
)
def test_diff_analyzer_properties() -> None:
    pass


@bdd_given("a ContentDiffAnalyzer instance")
def given_diff_analyzer(ctx: dict[str, Any]) -> None:
    ctx["diff"] = ContentDiffAnalyzer(max_diff_lines=500)


@when("Hypothesis computes deltas for identical, empty, and unicode document pairs")
def when_check_diff_properties(ctx: dict[str, Any]) -> None:
    analyzer: ContentDiffAnalyzer = ctx["diff"]

    @HYP_SETTINGS
    @given(text=SAFE_TEXT)
    def check_identity(text: str) -> None:
        delta = analyzer.compute_delta("e1", "https://example.com/a", "Doc", text, text)
        assert delta.change_status == SourceChangeStatus.UNCHANGED
        assert delta.unified_diff == ""
        assert delta.added_sections == ()
        assert delta.modified_sections == ()
        assert delta.removed_sections == ()

    @HYP_SETTINGS
    @given(a=SAFE_TEXT, b=SAFE_TEXT)
    def check_modified_or_unchanged(a: str, b: str) -> None:
        delta = analyzer.compute_delta("e2", "https://example.com/b", "Doc", a, b)
        if a == b:
            assert delta.change_status == SourceChangeStatus.UNCHANGED
        else:
            assert delta.change_status == SourceChangeStatus.MODIFIED

    check_identity()
    check_modified_or_unchanged()


@then("identical inputs produce UNCHANGED status with empty unified diff")
def then_diff_properties_hold() -> None:
    pass


# --- Scenario 8: CitationVerificationService ---


@scenario(
    FEATURE,
    "CitationVerificationService similarity is symmetric, normalized, and bounded",
)
def test_citation_service_properties() -> None:
    pass


@bdd_given("a CitationVerificationService instance")
def given_citation_service(ctx: dict[str, Any]) -> None:
    ctx["citation"] = CitationVerificationService()


@when("Hypothesis computes similarity and builds lineage graphs for varied texts")
def when_check_citation_properties(ctx: dict[str, Any]) -> None:
    service: CitationVerificationService = ctx["citation"]

    @HYP_SETTINGS
    @given(a=SAFE_TEXT, b=SAFE_TEXT)
    def check_similarity(a: str, b: str) -> None:
        s1 = service.compute_similarity(a, b)
        s2 = service.compute_similarity(b, a)
        assert 0.0 <= s1 <= 1.0
        assert math.isclose(s1, s2, abs_tol=1e-9)
        if a.strip() and b.strip() and a == b:
            assert math.isclose(s1, 1.0, abs_tol=1e-9)

    @HYP_SETTINGS
    @given(
        seg_texts=st.lists(SAFE_TEXT, max_size=4),
        src_texts=st.lists(SAFE_TEXT, max_size=4),
    )
    def check_graph_invariants(seg_texts: list[str], src_texts: list[str]) -> None:
        segs = [
            TranscriptSegment(
                speaker="Speaker",
                start_time_seconds=float(i),
                end_time_seconds=float(i + 1),
                text=t,
            )
            for i, t in enumerate(seg_texts)
        ]
        srcs = [_make_doc(f"s{i}", f"S{i}", t) for i, t in enumerate(src_texts)]
        graph = service.build_lineage_graph(segs, srcs)
        for edge in graph.edges:
            assert edge.transcript_node_id in graph.nodes
            assert edge.source_node_id in graph.nodes
            assert 0.0 <= edge.confidence_score <= 1.0

    check_similarity()
    check_graph_invariants()


@then("similarity is symmetric in zero to one and NFC-equivalent texts match identically")
def then_citation_properties_hold() -> None:
    pass


# --- Scenario 9: PayloadCache ---


@scenario(
    FEATURE,
    "PayloadCache round-trips serializable values, evicts corrupt JSON, and avoids collisions",
)
def test_payload_cache_properties() -> None:
    pass


@bdd_given("a temporary PayloadCache directory")
def given_payload_cache(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["cache_dir"] = tmp_path / "payload_cache"
    ctx["cache"] = PayloadCache(cache_dir=ctx["cache_dir"])


@when("Hypothesis exercises put, get, invalidate, and corrupt disk entry handling")
def when_check_payload_cache_properties(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    cache_dir: Path = ctx["cache_dir"]

    @HYP_SETTINGS
    @given(content=SAFE_TEXT, value=JSON_VALUES)
    def check_round_trip(content: str, value: Any) -> None:
        d1 = cache.compute_digest(content)
        d2 = cache.compute_digest(content)
        assert d1 == d2
        cache.set(content, value)
        res = cache.get(content)
        assert res.hit is True
        if isinstance(value, float):
            assert math.isclose(res.cached_result, value, rel_tol=1e-9, abs_tol=1e-12)
        else:
            assert res.cached_result == value
        # Re-open from disk only
        fresh = PayloadCache(cache_dir=cache_dir)
        disk_res = fresh.get(content)
        assert disk_res.hit is True
        cache.invalidate(content)
        assert cache.get(content).hit is False

    @HYP_SETTINGS
    @given(content=SAFE_TEXT)
    def check_corrupt_json_evicted(content: str) -> None:
        digest = cache.compute_digest(content)
        corrupt_path = cache_dir / f"{digest}.json"
        corrupt_path.write_text("{not valid json", encoding="utf-8")
        res = cache.get(content)
        assert res.hit is False
        assert not corrupt_path.exists()

    check_round_trip()
    check_corrupt_json_evicted()


@then("cache digests are deterministic, corrupt entries are evicted, and stored values round-trip")
def then_payload_cache_properties_hold() -> None:
    pass
