"""Iteration 2 invariant and bug-reproducer BDD tests for processing target services."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pytest_bdd import given as bdd_given
from pytest_bdd import scenarios, then, when

from notebookbridge.domain.exceptions import ConsolidationError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import (
    ConsolidationMode,
    ConsolidationService,
    LosslessBundleCodec,
)
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer
from notebookbridge.services.notebook_compaction import (
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.pruning_service import ContentLossGuardrail, SourcePruningEngine
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine

if TYPE_CHECKING:
    from pathlib import Path

scenarios("../../features/processing_targets/services_iter2_invariants.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


@bdd_given("a NaN retention threshold")
def given_nan_retention(ctx: dict[str, Any]) -> None:
    ctx["threshold"] = float("nan")


@when("constructing ContentLossGuardrail with that threshold")
def when_construct_guardrail(ctx: dict[str, Any]) -> None:
    try:
        ContentLossGuardrail(min_retention_threshold=ctx["threshold"])
        ctx["error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a ValidationError should be raised")
def then_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError), f"Got {ctx['error']!r}"


@bdd_given("NaN relevance and boilerplate threshold parameters")
def given_nan_pruning_params(ctx: dict[str, Any]) -> None:
    ctx["params"] = [
        {"min_relevance_score": float("nan")},
        {"max_boilerplate_ratio": float("nan")},
    ]


@when("constructing SourcePruningEngine with those thresholds")
def when_construct_pruning_engine(ctx: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for kwargs in ctx["params"]:
        try:
            SourcePruningEngine(**kwargs)
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@then("a ValidationError should be raised for each parameter")
def then_validation_error_each(ctx: dict[str, Any]) -> None:
    for err in ctx["errors"]:
        assert isinstance(err, ValidationError), f"Expected ValidationError, got {err!r}"


@bdd_given("a list of 5 source documents for consolidation")
def given_five_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id=f"d{i}", title=f"Doc {i}", content=f"Sample content {i}.")
        for i in range(5)
    ]


@when("consolidating in FILL_CAPACITY mode with target capacity -1")
def when_consolidate_negative_capacity(ctx: dict[str, Any]) -> None:
    svc = ConsolidationService()
    try:
        svc.consolidate(
            ctx["docs"],
            mode=ConsolidationMode.FILL_CAPACITY,
            target_capacity=-1,
        )
        ctx["error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a ConsolidationError should be raised")
def then_consolidation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ConsolidationError), f"Got {ctx['error']!r}"


@bdd_given("a source document with an explicit id and an empty title")
def given_doc_empty_title(ctx: dict[str, Any]) -> None:
    ctx["doc"] = SourceDocument(id="empty-title-1", title="", content="Verbatim body text.")


@when("consolidating losslessly and uncompacting the resulting bundle")
def when_lossless_roundtrip(ctx: dict[str, Any]) -> None:
    svc = ConsolidationService()
    bundles = svc.consolidate([ctx["doc"]], notebook_name="nb", max_words=100, lossless=True)
    ctx["restored"] = svc.uncompact(bundles)


@then("the restored document title should remain empty and content should match verbatim")
def then_empty_title_preserved(ctx: dict[str, Any]) -> None:
    restored = ctx["restored"]
    assert len(restored) == 1
    assert restored[0].title == ""
    assert restored[0].content == ctx["doc"].content


@bdd_given("a source document with sample text")
def given_sample_doc(ctx: dict[str, Any]) -> None:
    ctx["doc"] = SourceDocument(id="s1", title="Sample", content="one two three four five")


@when("calling split_oversized_document with max_words 0 and -5")
def when_split_invalid_max_words(ctx: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for mw in (0, -5):
        try:
            SingleNotebookCompactionEngine.split_oversized_document(ctx["doc"], max_words=mw)
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@then("a ValidationError should be raised in both cases")
def then_validation_error_both(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == 2
    for err in ctx["errors"]:
        assert isinstance(err, ValidationError), f"Expected ValidationError, got {err!r}"


@bdd_given("invalid negative bundle counts, negative words, or non-positive configured max words")
def given_invalid_slot_inputs(ctx: dict[str, Any]) -> None:
    ctx["cases"] = [
        (-1, 100, 1000),
        (0, -10, 1000),
        (0, 0, 0),
        (0, 0, -50),
    ]


@when("calling compute_slot_aware_max_words with each invalid input")
def when_call_slot_aware_invalid(ctx: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for existing, total, configured in ctx["cases"]:
        try:
            SingleNotebookCompactionEngine.compute_slot_aware_max_words(
                existing_bundle_count=existing,
                total_words=total,
                configured_max_words=configured,
            )
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@then("a ValidationError should be raised in every case")
def then_validation_error_every_case(ctx: dict[str, Any]) -> None:
    for err in ctx["errors"]:
        assert isinstance(err, ValidationError), f"Expected ValidationError, got {err!r}"


@bdd_given("source documents with slash URL and parent-traversal identifiers")
def given_unsafe_doc_ids(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="https://example.com/page", title="URL", content="hello url"),
        SourceDocument(id="../escape/doc", title="Traversal", content="hello traversal"),
    ]


@when("creating a local backup directory")
def when_create_backup(ctx: dict[str, Any], tmp_path: Path) -> None:
    engine = SingleNotebookCompactionEngine()
    ctx["backup_dir"] = engine.create_local_backup("nb", ctx["docs"], tmp_path)


@then("all backup files are written safely inside the backup directory without errors")
def then_backup_files_safe(ctx: dict[str, Any]) -> None:
    backup_dir: Path = ctx["backup_dir"].resolve()
    files = list(backup_dir.rglob("*.md"))
    assert len(files) == 2
    for f in files:
        assert f.resolve().parent == backup_dir


@bdd_given("source documents whose ids collide after punctuation stripping or end with dot md")
def given_colliding_export_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="a/b", title="One", content="first content"),
        SourceDocument(id="ab", title="Two", content="second content"),
        SourceDocument(id="note.md", title="Note", content="third content"),
    ]


@when("extracting notebook sources with LocalNotebookExporter")
def when_extract_sources(ctx: dict[str, Any], tmp_path: Path) -> None:
    exporter = LocalNotebookExporter()
    ctx["paths"] = exporter.extract_notebook_sources("nb", tmp_path, sources=ctx["docs"])


@then("every document is written to a distinct markdown file preserving the md suffix cleanly")
def then_distinct_export_files(ctx: dict[str, Any]) -> None:
    paths: list[Path] = ctx["paths"]
    assert len(paths) == 3
    assert len({p.resolve() for p in paths}) == 3
    names = [p.name for p in paths]
    assert "note.md" in names
    assert "notemd.md" not in names


@bdd_given("markdown content containing tilde markers inside a backtick code fence")
def given_mixed_fence_markdown(ctx: dict[str, Any]) -> None:
    ctx["markdown"] = "# Top\n```md\n~~~\n# Not A Heading\n```\nBody after fence."


@when("computing a delta with ContentDiffAnalyzer")
def when_compute_delta_mixed_fence(ctx: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()
    ctx["delta"] = analyzer.compute_delta("e1", "uri://doc", "Title", None, ctx["markdown"])


@then("headings inside the fenced code block are not parsed as document sections")
def then_no_heading_inside_fence(ctx: dict[str, Any]) -> None:
    headings = [s.heading for s in ctx["delta"].added_sections]
    assert headings == ["Top"]


@bdd_given("invalid similarity threshold values including NaN, negative, and greater than one")
def given_invalid_thresholds(ctx: dict[str, Any]) -> None:
    ctx["thresholds"] = [float("nan"), float("inf"), float("-inf"), -0.1, 1.1]


@when("constructing SemanticClusteringEngine with each invalid threshold")
def when_construct_clustering_invalid(ctx: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for th in ctx["thresholds"]:
        try:
            SemanticClusteringEngine(similarity_threshold=th)
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@bdd_given("term vectors containing infinite weights")
def given_infinite_vectors(ctx: dict[str, Any]) -> None:
    ctx["vec1"] = {"alpha": float("inf")}
    ctx["vec2"] = {"alpha": float("inf")}


@when("computing cosine similarity with SemanticClusteringEngine")
def when_compute_cosine_inf(ctx: dict[str, Any]) -> None:
    engine = SemanticClusteringEngine()
    ctx["sim"] = engine.compute_cosine_similarity(ctx["vec1"], ctx["vec2"])


@then("the result should be finite and within zero to one")
def then_sim_finite_bounded(ctx: dict[str, Any]) -> None:
    sim = ctx["sim"]
    assert math.isfinite(sim)
    assert 0.0 <= sim <= 1.0


@bdd_given("a state entry and source metadata whose url fields are None")
def given_none_url_entry_and_source(ctx: dict[str, Any]) -> None:
    class _Entry:
        source_id = "entry-1"
        url = None
        content_hash = None
        logical_hash = None
        payload_hash = "abc"

    class _State:
        def __init__(self) -> None:
            self.entries = {"entry-1": _Entry()}

    meta = ContextMetadata(source_url=None)  # type: ignore[arg-type]
    ctx["source"] = SourceDocument(id="src-1", title="T", content="hello", metadata=meta)
    ctx["state"] = _State()


@when("classifying source changes with DeduplicationService")
def when_classify_none_url(ctx: dict[str, Any]) -> None:
    service = DeduplicationService()
    ctx["result"] = service.classify_change_detailed(ctx["source"], ctx["state"])


@then("classification completes cleanly without raising AttributeError")
def then_classification_succeeds(ctx: dict[str, Any]) -> None:
    assert ctx["result"] is not None


@bdd_given("Hypothesis-generated Unicode text and positive word caps")
def given_hypothesis_unicode(ctx: dict[str, Any]) -> None:
    ctx["strategy_text"] = st.text(max_size=300)
    ctx["strategy_cap"] = st.integers(min_value=1, max_value=25)


@when("splitting text with LosslessBundleCodec.split_preserving_text")
def when_run_hypothesis_split(ctx: dict[str, Any]) -> None:
    failures: list[str] = []

    @given(text=ctx["strategy_text"], max_words=ctx["strategy_cap"])
    @settings(max_examples=100, deadline=None)
    def _check(text: str, max_words: int) -> None:
        chunks = LosslessBundleCodec.split_preserving_text(text, max_words)
        if "".join(chunks) != text:
            failures.append(f"Round-trip mismatch for max_words={max_words}")
        failures.extend(
            f"Chunk exceeded {max_words} words"
            for chunk in chunks
            if len(chunk.split()) > max_words
        )

    _check()
    ctx["failures"] = failures


@then("concatenating the chunks reproduces the exact original text within word limits")
def then_hypothesis_split_ok(ctx: dict[str, Any]) -> None:
    assert ctx["failures"] == []
