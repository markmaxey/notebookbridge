"""Step definitions for td046_post_transform_invariants.feature."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ConsolidatedSource, ContentHash, Notebook, SourceDocument
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService

scenarios("../../features/processing_targets/td046_post_transform_invariants.feature")

_SHARED_PARAGRAPH = (
    "Shared architecture overview explaining distributed ingestion pipelines and durable state "
    "synchronization across multiple target backends with strict verification guarantees."
)


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("overlapping source documents with a near-duplicate pair")
def given_near_dup_docs(ctx: dict[str, Any]) -> None:
    base = (
        "Distributed ingestion pipeline architecture handles local documents, remote web pages, "
        "and durable ledger verification with content-addressed storage blobs."
    )
    ctx["docs"] = [
        SourceDocument(id="doc_a", title="Doc A", content=base),
        SourceDocument(id="doc_b", title="Doc B", content=base + " Extra note."),
        SourceDocument(
            id="doc_c",
            title="Doc C",
            content="Completely unrelated botanical taxonomy guide covering maple and oak trees.",
        ),
    ]


@when("RedundancyPruningService prunes near-duplicates")
def when_prune_near_dups(ctx: dict[str, Any]) -> None:
    service = RedundancyPruningService(max_doc_similarity=0.80)
    ctx["result_docs"] = service.prune_near_duplicates(ctx["docs"])


@then("every retained document content_hash should equal ContentHash from_payload of its content")
def then_retained_hashes_valid(ctx: dict[str, Any]) -> None:
    result_docs: list[SourceDocument] = ctx["result_docs"]
    assert result_docs
    for doc in result_docs:
        expected = ContentHash.from_payload(doc.content)
        assert doc.content_hash == expected, (
            f"Document '{doc.id}' has stale content_hash {doc.content_hash} != {expected}"
        )


@given("a single source document containing repeated paragraphs")
def given_single_doc_with_dup_paragraphs(ctx: dict[str, Any]) -> None:
    content = (
        f"Intro paragraph explaining the project scope in detail.\n\n"
        f"{_SHARED_PARAGRAPH}\n\n"
        f"{_SHARED_PARAGRAPH}\n\n"
        "Closing summary paragraph describing final rollout verification steps."
    )
    ctx["doc"] = SourceDocument(id="single_doc", title="Single Doc", content=content)


@when("RedundancyPruningService deduplicates paragraphs within the document")
def when_dedup_single_doc(ctx: dict[str, Any]) -> None:
    service = RedundancyPruningService()
    ctx["result_doc"] = service.deduplicate_paragraphs(ctx["doc"])


@then("the resulting document content_hash should equal ContentHash from_payload of its content")
def then_single_doc_hash_valid(ctx: dict[str, Any]) -> None:
    doc: SourceDocument = ctx["result_doc"]
    expected = ContentHash.from_payload(doc.content)
    assert doc.content != ctx["doc"].content, "Expected duplicate paragraph to be removed"
    assert doc.content_hash == expected, (
        f"Document '{doc.id}' has stale content_hash {doc.content_hash} != {expected}"
    )


@given("overlapping source documents sharing an identical long paragraph")
def given_overlapping_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="overlap_1",
            title="Overlap 1",
            content=(
                f"Alpha unique introduction covering onboarding checklist items.\n\n"
                f"{_SHARED_PARAGRAPH}"
            ),
        ),
        SourceDocument(
            id="overlap_2",
            title="Overlap 2",
            content=(
                f"Beta unique introduction covering monitoring alert thresholds.\n\n"
                f"{_SHARED_PARAGRAPH}"
            ),
        ),
    ]


@when("RedundancyPruningService deduplicates paragraphs across documents")
def when_dedup_across_docs(ctx: dict[str, Any]) -> None:
    service = RedundancyPruningService()
    ctx["result_docs"] = service.deduplicate_paragraphs_across_documents(ctx["docs"])


@then("every resulting document content_hash should equal ContentHash from_payload of its content")
def then_across_docs_hashes_valid(ctx: dict[str, Any]) -> None:
    orig_docs: list[SourceDocument] = ctx["docs"]
    result_docs: list[SourceDocument] = ctx["result_docs"]
    assert any(r.content != o.content for o, r in zip(orig_docs, result_docs, strict=True))
    for doc in result_docs:
        expected = ContentHash.from_payload(doc.content)
        assert doc.content_hash == expected, (
            f"Document '{doc.id}' has stale content_hash {doc.content_hash} != {expected}"
        )


@given("two source notebooks containing overlapping paragraphs")
def given_two_overlapping_notebooks(ctx: dict[str, Any]) -> None:
    doc1 = SourceDocument(
        id="nb1_doc",
        title="NB1 Doc",
        content=f"Unique alpha notebook research notes on caching.\n\n{_SHARED_PARAGRAPH}",
    )
    doc2 = SourceDocument(
        id="nb2_doc",
        title="NB2 Doc",
        content=f"Unique beta notebook research notes on retries.\n\n{_SHARED_PARAGRAPH}",
    )
    bundle1 = ConsolidatedSource(
        id="bundle_nb1",
        title="NB1 Bundle",
        content=doc1.content,
        source_ids=(doc1.id,),
    )
    bundle2 = ConsolidatedSource(
        id="bundle_nb2",
        title="NB2 Bundle",
        content=doc2.content,
        source_ids=(doc2.id,),
    )
    ctx["notebooks"] = [
        Notebook(id="nb1", name="Notebook Alpha", sources=(bundle1,)),
        Notebook(id="nb2", name="Notebook Beta", sources=(bundle2,)),
    ]


@when("MultiNotebookConsolidationEngine consolidates them with dry_run enabled")
def when_consolidate_multi(ctx: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    result = engine.consolidate_multi_notebooks(
        source_notebooks=ctx["notebooks"],
        target_notebook_name="Merged Target",
        dry_run=True,
        lossless=False,
    )
    ctx["bundles"] = list(result.bundles)


@given("overlapping source documents for single-notebook compaction")
def given_single_compaction_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="c_doc_1",
            title="Compaction Doc 1",
            content=f"First unique section covering release gates.\n\n{_SHARED_PARAGRAPH}",
        ),
        SourceDocument(
            id="c_doc_2",
            title="Compaction Doc 2",
            content=f"Second unique section covering rollback steps.\n\n{_SHARED_PARAGRAPH}",
        ),
    ]


@when("SingleNotebookCompactionEngine compacts them with lossless disabled")
def when_compact_single(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    result = engine.compact_notebook(
        notebook_name="Compaction Test",
        sources=ctx["docs"],
        dry_run=True,
        lossless=False,
    )
    ctx["bundles"] = list(result.consolidated_sources)


@given("overlapping source documents with prunable boilerplate text")
def given_prunable_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="p_doc_1",
            title="Prune Doc 1",
            content=(
                "Kubernetes deployment architecture and pod autoscaling policy.\n\n"
                f"{_SHARED_PARAGRAPH}"
            ),
        ),
        SourceDocument(
            id="p_doc_2",
            title="Prune Doc 2",
            content=(
                "Unrelated cafeteria lunch menu listing soup and salad specials.\n\n"
                f"{_SHARED_PARAGRAPH}"
            ),
        ),
    ]


@when("SourcePruningEngine runs prune_and_compact")
def when_prune_and_compact(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine()
    bundles = engine.prune_and_compact(
        documents=ctx["docs"],
        query="kubernetes deployment architecture",
        notebook_name="Pruned Target",
    )
    ctx["bundles"] = list(bundles)


@then("every resulting bundle composite_hash should equal ContentHash from_payload of its content")
def then_bundle_hashes_valid(ctx: dict[str, Any]) -> None:
    bundles = ctx["bundles"]
    assert bundles
    for bundle in bundles:
        expected = ContentHash.from_payload(bundle.content)
        assert bundle.composite_hash == expected, (
            f"Bundle '{bundle.id}' has stale composite_hash {bundle.composite_hash} != {expected}"
        )
