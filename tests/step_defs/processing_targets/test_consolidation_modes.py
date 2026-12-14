"""BDD step definitions for Multi-Mode Consolidation Engine feature."""

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService

scenarios("../../features/processing_targets/consolidation_modes.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(
    "a list of documents containing 2 local documents and 2 remote HTTP documents",
    target_fixture="context",
)
def given_mixed_documents() -> dict[str, Any]:
    doc1 = SourceDocument(
        id="local_1",
        title="Local Doc 1",
        content="Content of local doc 1",
        url="file:///tmp/doc1.txt",
        metadata=ContextMetadata(is_local=True),
    )
    doc2 = SourceDocument(
        id="local_2",
        title="Local Doc 2",
        content="Content of local doc 2",
        url="",
        metadata=ContextMetadata(is_cached=True),
    )
    doc3 = SourceDocument(
        id="remote_1",
        title="Remote Doc 1",
        content="Content of remote doc 1",
        url="https://example.com/doc1",
        metadata=ContextMetadata(source_url="https://example.com/doc1"),
    )
    doc4 = SourceDocument(
        id="remote_2",
        title="Remote Doc 2",
        content="Content of remote doc 2",
        url="http://example.com/doc2",
        metadata=ContextMetadata(source_url="http://example.com/doc2"),
    )
    return {"documents": [doc1, doc2, doc3, doc4]}


@when("ConsolidationService processes the documents in CONSOLIDATE_ONLY mode")
def when_process_consolidate_only(context: dict[str, Any]) -> None:
    service = ConsolidationService()
    context["bundles"] = service.consolidate(
        documents=context["documents"],
        notebook_name="TestNotebook",
        mode=ConsolidationMode.CONSOLIDATE_ONLY,
    )


@then("only local documents should be consolidated into the output bundles")
def then_only_local_consolidated(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    assert len(bundles) > 0
    all_source_ids = []
    for b in bundles:
        all_source_ids.extend(b.source_ids)
    assert set(all_source_ids) == {"local_1", "local_2"}


@given(
    parsers.re(r"a list of (?P<count>\d+) source document(?:s)?"),
    target_fixture="context",
)
def given_count_documents(count: str) -> dict[str, Any]:
    doc_count = int(count)
    docs = [
        SourceDocument(
            id=f"doc_{i}",
            title=f"Doc {i}",
            content=f"Content for doc {i}",
            metadata=ContextMetadata(title=f"Doc {i}"),
        )
        for i in range(1, doc_count + 1)
    ]
    return {"documents": docs}


@when(
    parsers.parse(
        "ConsolidationService processes the documents in FILL_CAPACITY mode "
        "with target capacity {capacity:d}"
    )
)
def when_process_fill_capacity(context: dict[str, Any], capacity: int) -> None:
    service = ConsolidationService()
    context["bundles"] = service.consolidate(
        documents=context["documents"],
        notebook_name="CapNotebook",
        mode=ConsolidationMode.FILL_CAPACITY,
        target_capacity=capacity,
    )


@then(
    parsers.parse(
        "the resulting output bundles should contain at most {capacity:d} source documents total"
    )
)
def then_bundles_at_most_capacity(context: dict[str, Any], capacity: int) -> None:
    bundles = context["bundles"]
    all_source_ids = []
    for b in bundles:
        all_source_ids.extend(b.source_ids)
    assert len(all_source_ids) <= capacity
    assert set(all_source_ids) == {f"doc_{i}" for i in range(1, capacity + 1)}


@when("ConsolidationService processes the documents in FULL_SYNC mode")
def when_process_full_sync(context: dict[str, Any]) -> None:
    service = ConsolidationService()
    context["bundles"] = service.consolidate(
        documents=context["documents"],
        notebook_name="FullSyncNotebook",
        mode=ConsolidationMode.FULL_SYNC,
    )


@then("all 4 source documents should be processed into the output bundles")
def then_all_documents_processed(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    all_source_ids = []
    for b in bundles:
        all_source_ids.extend(b.source_ids)
    assert set(all_source_ids) == {"local_1", "local_2", "remote_1", "remote_2"}
