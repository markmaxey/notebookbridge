"""BDD step definitions for Layer 13 Web Discovery & Redundancy Pruning."""

from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.web_discovery import (
    WebCandidateResource,
    WebResourceDiscoveryService,
)

scenarios("../../features/sources_discovery/web_discovery_pruning.feature")


# Scenario 1: Discover candidate web resources and filter by similarity threshold


@given(
    'a list of processed source documents on topic "Machine Learning"',
    target_fixture="ml_documents",
)
def ml_documents_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc1",
            title="Introduction to Machine Learning",
            content="Machine learning algorithms build models based on sample data.",
            url="https://example.com/ml1",
        ),
        SourceDocument(
            id="doc2",
            title="Deep Learning and Neural Networks",
            content=(
                "Machine learning and deep learning use artificial neural networks to process data."
            ),
            url="https://example.com/ml2",
        ),
    ]


@when(
    "candidate web resources are discovered with auto-approval threshold 0.80",
    target_fixture="discovered_candidates",
)
def discover_web_candidates(
    ml_documents: list[SourceDocument],
) -> list[WebCandidateResource]:
    def mock_search_adapter(_query: str) -> list[dict[str, Any]]:
        return [
            {
                "url": "https://ml-hub.org/guide",
                "title": "Machine Learning Algorithms Guide",
                "snippet": "Comprehensive guide on machine learning algorithms and deep learning.",
                "relevance_score": 0.90,
            },
            {
                "url": "https://general-tech.com/cooking",
                "title": "General Tech and Cooking",
                "snippet": "Casual blog mentioning machine learning once along with recipes.",
                "relevance_score": 0.65,
            },
        ]

    service = WebResourceDiscoveryService(search_adapter=mock_search_adapter)
    return service.discover_candidates(
        ml_documents,
        auto_approve_threshold=0.80,
        min_relevance=0.60,
    )


@then("candidates above 0.80 similarity should be auto-approved")
def verify_auto_approved(
    discovered_candidates: list[WebCandidateResource],
) -> None:
    high_sim = [c for c in discovered_candidates if c.relevance_score >= 0.80]
    assert len(high_sim) > 0
    for cand in high_sim:
        assert cand.auto_approved is True


@then("lower similarity candidates should be marked for manual checklist approval")
def verify_manual_approval(
    discovered_candidates: list[WebCandidateResource],
) -> None:
    low_sim = [c for c in discovered_candidates if c.relevance_score < 0.80]
    assert len(low_sim) > 0
    for cand in low_sim:
        assert cand.auto_approved is False


# Scenario 2: Prune near-duplicate documents


@given(
    "a collection of documents containing two near-identical articles",
    target_fixture="duplicate_doc_collection",
)
def duplicate_doc_collection_fixture() -> list[SourceDocument]:
    content_base = (
        "Machine learning models require clean training datasets and validation steps "
        "to generalize well to unseen data."
    )
    return [
        SourceDocument(
            id="doc_orig",
            title="Original ML Data Guide",
            content=f"{content_base} Section A covers data preprocessing.",
            url="https://example.com/ml-guide-v1",
        ),
        SourceDocument(
            id="doc_dupe",
            title="Slightly Modified ML Data Guide",
            content=f"{content_base} Section A covers data preprocessing and preparation.",
            url="https://example.com/ml-guide-v2",
        ),
        SourceDocument(
            id="doc_distinct",
            title="Quantum Computing Primer",
            content="Quantum computing leverages qubits to perform quantum state logic.",
            url="https://example.com/quantum",
        ),
    ]


@when(
    "near-duplicate pruning is executed with max similarity threshold 0.85",
    target_fixture="pruned_documents",
)
def prune_near_duplicates_step(
    duplicate_doc_collection: list[SourceDocument],
) -> list[SourceDocument]:
    service = RedundancyPruningService(max_doc_similarity=0.85)
    return service.prune_near_duplicates(duplicate_doc_collection)


@then("the redundant duplicate document should be pruned")
def verify_redundant_pruned(pruned_documents: list[SourceDocument]) -> None:
    doc_ids = [doc.id for doc in pruned_documents]
    assert "doc_orig" in doc_ids
    assert "doc_distinct" in doc_ids
    assert "doc_dupe" not in doc_ids
    assert len(pruned_documents) == 2


# Scenario 3: Deduplicate repeated paragraphs across documents


@given(
    "a document containing repeated copyright notices and identical paragraphs",
    target_fixture="repetitive_document",
)
def repetitive_document_fixture() -> SourceDocument:
    paragraph1 = "NotebookBridge provides automated ingestion and consolidation services."
    paragraph2 = "Copyright 2026 NotebookBridge Organization. All rights reserved."
    paragraph3 = "NotebookBridge provides automated ingestion and consolidation services."
    paragraph4 = "Deep learning pipelines process high-dimensional vector representations."
    paragraph5 = "Copyright 2026 NotebookBridge Organization. All rights reserved."

    full_text = f"{paragraph1}\n\n{paragraph2}\n\n{paragraph3}\n\n{paragraph4}\n\n{paragraph5}"
    return SourceDocument(
        id="doc_rep",
        title="Repetitive Doc",
        content=full_text,
        url="https://example.com/rep",
    )


@when(
    "paragraph deduplication is applied",
    target_fixture="deduplicated_doc",
)
def apply_paragraph_deduplication(
    repetitive_document: SourceDocument,
) -> SourceDocument:
    service = RedundancyPruningService()
    return service.deduplicate_paragraphs(repetitive_document)


@then("duplicate paragraphs should be stripped while preserving unique body text")
def verify_paragraphs_deduplicated(deduplicated_doc: SourceDocument) -> None:
    paragraphs = [p.strip() for p in deduplicated_doc.content.split("\n\n") if p.strip()]
    assert len(paragraphs) == 3
    assert "NotebookBridge provides automated ingestion and consolidation services." in paragraphs
    assert "Copyright 2026 NotebookBridge Organization. All rights reserved." in paragraphs
    assert "Deep learning pipelines process high-dimensional vector representations." in paragraphs
