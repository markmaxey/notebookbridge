from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.exceptions import ConsolidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService

scenarios("../../features/core_domain/consolidation.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1: Bundling multiple source documents
@given(
    parsers.re(
        r'a list of (?P<count>\d+) source document(?:s)? for notebook "(?P<notebook_name>[^"]+)"'
    )
)
def given_multiple_documents(context: dict[str, Any], count: str, notebook_name: str) -> None:
    doc_count = int(count)
    docs: list[SourceDocument] = []
    context["notebook_name"] = notebook_name
    for i in range(1, doc_count + 1):
        doc = SourceDocument(
            id=f"doc_{i}",
            title=f"Book {i}",
            content=f"Content for book {i} with some sample words.",
            metadata=ContextMetadata(title=f"Book {i}"),
        )
        docs.append(doc)
    context["documents"] = docs


@when(parsers.parse("ConsolidationService processes the documents with max word cap {cap:d}"))
def when_process_documents_with_cap(context: dict[str, Any], cap: int) -> None:
    service = ConsolidationService()
    docs = context["documents"]
    notebook_name = context.get("notebook_name", "Bible")
    try:
        context["bundles"] = service.consolidate(
            documents=docs,
            notebook_name=notebook_name,
            max_words=cap,
        )
    except ConsolidationError as exc:
        context["exception"] = exc


@then("a single ConsolidatedSource bundle should be created")
def then_single_bundle_created(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    assert len(bundles) == 1


@then("the bundle content should contain headers for both documents")
def then_bundle_contains_headers(context: dict[str, Any]) -> None:
    bundle = context["bundles"][0]
    docs = context["documents"]
    for doc in docs:
        assert f"# {doc.title}" in bundle.content


@then("the bundle composite hash should be non-empty")
def then_bundle_hash_non_empty(context: dict[str, Any]) -> None:
    bundle = context["bundles"][0]
    assert bundle.composite_hash is not None
    assert len(bundle.composite_hash.hash_value) == 64


# Scenario 2: Splitting document exceeding max words
@given(parsers.parse("a source document exceeding {word_cap:d} words"))
def given_oversized_document(context: dict[str, Any], word_cap: int) -> None:
    total_words = word_cap + 10
    # Generate content with total_words
    content = " ".join(["word"] * total_words)
    doc = SourceDocument(
        id="big_doc",
        title="Oversized Document",
        content=content,
        metadata=ContextMetadata(title="Oversized Document"),
    )
    context["documents"] = [doc]
    context["word_cap"] = word_cap
    context["notebook_name"] = "LargeNotebook"


@when("ConsolidationService processes the document")
def when_process_single_document(context: dict[str, Any]) -> None:
    service = ConsolidationService()
    docs = context["documents"]
    cap = context.get("word_cap", 500000)
    notebook_name = context.get("notebook_name", "Bible")
    context["bundles"] = service.consolidate(
        documents=docs,
        notebook_name=notebook_name,
        max_words=cap,
    )


@then("multiple ConsolidatedSource bundles should be produced")
def then_multiple_bundles_produced(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    assert len(bundles) > 1


# Scenario 3: Empty document list
@given("an empty list of source documents")
def given_empty_documents(context: dict[str, Any]) -> None:
    context["documents"] = []
    context["notebook_name"] = "EmptyNotebook"


@when("ConsolidationService processes the documents")
def when_process_empty_documents(context: dict[str, Any]) -> None:
    service = ConsolidationService()
    context["bundles"] = service.consolidate(
        documents=context["documents"],
        notebook_name=context["notebook_name"],
    )


@then("no ConsolidatedSource bundles should be produced")
def then_no_bundles_produced(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    assert len(bundles) == 0


# Scenario 4: Validating max word cap bounds
@when(
    parsers.parse("ConsolidationService processes the documents with invalid max word cap {cap:d}")
)
def when_process_invalid_cap(context: dict[str, Any], cap: int) -> None:
    service = ConsolidationService()
    docs = context["documents"]
    notebook_name = context.get("notebook_name", "Test")
    try:
        context["bundles"] = service.consolidate(
            documents=docs,
            notebook_name=notebook_name,
            max_words=cap,
        )
    except ConsolidationError as exc:
        context["exception"] = exc


@then("a ConsolidationError should be raised")
def then_consolidation_error(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], ConsolidationError)


# Scenario 5: Validating default max word cap constructor bounds
@given(
    parsers.parse(
        "an attempt to instantiate ConsolidationService with invalid default max words {cap:d}"
    )
)
def given_invalid_constructor_cap(context: dict[str, Any], cap: int) -> None:
    try:
        context["service"] = ConsolidationService(default_max_words=cap)
    except ConsolidationError as exc:
        context["exception"] = exc


@given(parsers.parse('a source document with {words:d} words and title "{title}"'))
def given_doc_with_words_and_title(context: dict[str, Any], words: int, title: str) -> None:
    content = " ".join(["word"] * words)
    doc = SourceDocument(
        id="strict_cap_doc",
        title=title,
        content=content,
        metadata=ContextMetadata(title=title),
    )
    context["documents"] = [doc]
    context["notebook_name"] = "StrictNotebook"


@then(
    parsers.parse(
        "every produced ConsolidatedSource bundle "
        "should have word count less than or equal to {max_cap:d}"
    )
)
def then_every_bundle_within_cap(context: dict[str, Any], max_cap: int) -> None:
    bundles = context["bundles"]
    assert len(bundles) > 0
    for bundle in bundles:
        assert bundle.word_count <= max_cap, (
            f"Bundle {bundle.id} word count {bundle.word_count} exceeded cap {max_cap}"
        )


@given(parsers.parse('two notebooks titled "{title1}" and "{title2}"'))
def given_two_notebooks_with_similar_titles(
    context: dict[str, Any], title1: str, title2: str
) -> None:
    context["title1"] = title1
    context["title2"] = title2
    context["doc1"] = SourceDocument(id="doc_a", title="Doc A", content="Sample content A")
    context["doc2"] = SourceDocument(id="doc_b", title="Doc B", content="Sample content B")


@when("ConsolidationService processes documents for both notebooks")
def when_process_both_notebooks(context: dict[str, Any]) -> None:
    service = ConsolidationService()
    bundles1 = service.consolidate([context["doc1"]], notebook_name=context["title1"])
    bundles2 = service.consolidate([context["doc2"]], notebook_name=context["title2"])
    context["bundles1"] = bundles1
    context["bundles2"] = bundles2


@then("the generated bundle IDs should be distinct")
def then_bundle_ids_distinct(context: dict[str, Any]) -> None:
    ids1 = {b.id for b in context["bundles1"]}
    ids2 = {b.id for b in context["bundles2"]}
    assert ids1.isdisjoint(ids2), f"Bundle IDs collided: {ids1 & ids2}"
