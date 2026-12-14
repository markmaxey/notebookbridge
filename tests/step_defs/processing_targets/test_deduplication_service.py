from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.state import IngestionState, SourceState
from notebookbridge.services.deduplication_service import DeduplicationService

scenarios("../../features/processing_targets/deduplication_service.feature")


@given("an IngestionState with recorded payload hashes", target_fixture="state")
def state_fixture() -> IngestionState:
    service = DeduplicationService()
    target_hash = service.compute_hash("Same Content")
    state = IngestionState()
    state.sources["doc1"] = SourceState(
        source_id="doc1",
        payload_hash=target_hash,
        last_updated_at="2026-12-10T00:00:00Z",
    )
    return state


@given("a new SourceDocument with matching payload hash", target_fixture="doc")
def doc_fixture() -> SourceDocument:
    return SourceDocument(
        source_id="doc2_copy",
        title="Duplicate Doc",
        content="Same Content",
        url="https://example.com/doc1",
    )


@given("an IngestionState with recorded source URL", target_fixture="state")
def state_url_fixture() -> IngestionState:
    state = IngestionState()
    state.sources["doc1"] = SourceState(
        source_id="doc1",
        payload_hash="1111111111111111111111111111111111111111111111111111111111111111",
        url="https://example.com/canonical-doc",
        last_updated_at="2026-12-10T00:00:00Z",
    )
    return state


@given("a new SourceDocument with matching source URL", target_fixture="doc")
def doc_url_fixture() -> SourceDocument:
    return SourceDocument(
        source_id="doc3_url_dup",
        title="URL Duplicate Doc",
        content="Different Content Here",
        url="https://example.com/canonical-doc",
    )


@given("a new SourceDocument with unique payload hash and URL", target_fixture="doc")
def doc_unique_fixture() -> SourceDocument:
    return SourceDocument(
        source_id="doc4_unique",
        title="Unique Doc",
        content="Completely Unique Content Here",
        url="https://example.com/unique-doc",
    )


@when("the DeduplicationService checks the document", target_fixture="is_dup")
def check_document(doc: SourceDocument, state: IngestionState) -> bool:
    service = DeduplicationService()
    return service.is_duplicate(doc, state)


@then("the document should be identified as a duplicate")
def verify_duplicate(is_dup: bool) -> None:  # noqa: FBT001
    assert is_dup is True


@then("the document should not be identified as a duplicate")
def verify_not_duplicate(is_dup: bool) -> None:  # noqa: FBT001
    assert is_dup is False
