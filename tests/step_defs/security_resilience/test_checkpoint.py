"""BDD step definitions for CheckpointService feature."""

from pathlib import Path
from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.checkpoint import CheckpointService

scenarios("../../features/security_resilience/checkpoint.feature")

ERR_MSG_DOC2 = "Doc 2 upload failure"


@given(
    "a CheckpointService with a temporary JsonStateRepository",
    target_fixture="context",
)
def given_checkpoint_service(tmp_path: Path) -> dict[str, Any]:
    file_path = tmp_path / "state.json"
    repo = JsonStateRepository(file_path=file_path)
    service = CheckpointService(repo=repo)
    return {
        "repo": repo,
        "service": service,
        "results": None,
        "processed_ids": [],
    }


@given(
    "a CheckpointService with state containing document 1",
    target_fixture="context",
)
def given_service_with_existing_state(tmp_path: Path) -> dict[str, Any]:
    file_path = tmp_path / "state.json"
    repo = JsonStateRepository(file_path=file_path)
    state = repo.load()
    doc1 = SourceDocument(id="doc_1", title="Doc 1", content="Content 1")
    state.register_source(
        source_id=doc1.id,
        content_hash=doc1.content_hash or "",
        notebooklm_id="nlm_doc_1",
    )
    repo.save(state)

    service = CheckpointService(repo=repo)
    return {
        "repo": repo,
        "service": service,
        "doc1": doc1,
        "results": None,
        "processed_ids": [],
    }


@when("processing a batch of 3 documents where document 2 fails")
def when_processing_batch_with_failure(context: dict[str, Any]) -> None:
    service: CheckpointService = context["service"]
    docs = [
        SourceDocument(id="doc_1", title="Doc 1", content="Content 1"),
        SourceDocument(id="doc_2", title="Doc 2", content="Content 2"),
        SourceDocument(id="doc_3", title="Doc 3", content="Content 3"),
    ]

    def mock_sync(doc: SourceDocument) -> str:
        if doc.id == "doc_2":
            raise RuntimeError(ERR_MSG_DOC2)
        context["processed_ids"].append(doc.id)
        return f"nlm_{doc.id}"

    context["results"] = service.process_batch(docs, mock_sync)


@when("processing a batch containing document 1 and document 2")
def when_processing_batch_resuming(context: dict[str, Any]) -> None:
    service: CheckpointService = context["service"]
    doc1: SourceDocument = context["doc1"]
    doc2 = SourceDocument(id="doc_2", title="Doc 2", content="Content 2")
    docs = [doc1, doc2]

    def mock_sync(doc: SourceDocument) -> str:
        context["processed_ids"].append(doc.id)
        return f"nlm_{doc.id}"

    context["results"] = service.process_batch(docs, mock_sync)


@then("document 1 should be recorded in state as synced")
def then_doc1_synced(context: dict[str, Any]) -> None:
    repo: JsonStateRepository = context["repo"]
    state = repo.load()
    assert state.is_present("doc_1")


@then("document 3 should remain unsynced")
def then_doc3_unsynced(context: dict[str, Any]) -> None:
    repo: JsonStateRepository = context["repo"]
    state = repo.load()
    assert not state.is_present("doc_3")


@then("the batch results should record 1 success and 1 error")
def then_batch_results_counts(context: dict[str, Any]) -> None:
    results: dict[str, Any] = context["results"]
    assert results["success_count"] == 1
    assert results["error_count"] == 1


@then("document 1 should be skipped as already synced")
def then_doc1_skipped(context: dict[str, Any]) -> None:
    assert "doc_1" not in context["processed_ids"]
    results: dict[str, Any] = context["results"]
    assert results["skipped_count"] == 1


@then("document 2 should be processed and recorded in state")
def then_doc2_processed(context: dict[str, Any]) -> None:
    assert "doc_2" in context["processed_ids"]
    repo: JsonStateRepository = context["repo"]
    state = repo.load()
    assert state.is_present("doc_2")
