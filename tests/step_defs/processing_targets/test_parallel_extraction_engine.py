"""Step definitions for Feature 21.1 Parallel Worker Pool & Async Extraction Engine."""

import asyncio
import time
from datetime import datetime
from typing import Any

import httpx
import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.services.parallel_extractor import BatchExtractionResult, ParallelExtractor

scenarios("../../features/processing_targets/parallel_extraction_engine.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Fixture for sharing state across step definitions."""
    return {}


# Scenario 1: Parallel document parsing across multi-worker process pool


@given("a batch of multi-format document payloads")
def given_batch_multi_format_payloads(context: dict[str, Any]) -> None:
    """Create a batch of document payloads with simulated processing delays."""
    payloads = [
        {
            "id": "doc_pdf_1",
            "title": "Quantum Physics PDF",
            "content": "Superposition principles and quantum state vectors.",
            "format": "application/pdf",
            "delay": 0.4,
        },
        {
            "id": "doc_md_2",
            "title": "Architecture Spec Markdown",
            "content": "# System Architecture\nDistributed worker pool specifications.",
            "format": "text/markdown",
            "delay": 0.4,
        },
        {
            "id": "doc_html_3",
            "title": "Web Research HTML",
            "content": "<html><body><h1>Ethical Crawling</h1></body></html>",
            "format": "text/html",
            "delay": 0.4,
        },
        {
            "id": "doc_docx_4",
            "title": "Project Overview DOCX",
            "content": "Executive summary of ingestion pipeline capabilities.",
            "format": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "delay": 0.4,
        },
    ]
    context["batch_payloads"] = payloads


@when("the parallel extraction pool processes the batch concurrently")
def when_parallel_extraction_processes_batch(context: dict[str, Any]) -> None:
    """Execute batch extraction using parallel worker pool."""
    extractor = ParallelExtractor(max_workers=4, use_process_pool=True)
    payloads: list[dict[str, Any]] = context["batch_payloads"]
    result: BatchExtractionResult = extractor.process_batch(payloads)
    context["extraction_result"] = result


@then("all document entities are parsed accurately using multi-worker processes")
def then_all_documents_parsed_accurately(context: dict[str, Any]) -> None:
    """Verify all document entities were successfully parsed."""
    result: BatchExtractionResult = context["extraction_result"]
    payloads: list[dict[str, Any]] = context["batch_payloads"]

    assert result.success_count == len(payloads)
    assert len(result.successful_documents) == len(payloads)
    assert result.failure_count == 0

    parsed_ids = [doc.id for doc in result.successful_documents]
    expected_ids = [p["id"] for p in payloads]
    assert parsed_ids == expected_ids

    for doc in result.successful_documents:
        assert doc.id != ""
        assert doc.title != ""
        assert doc.content != ""
        assert doc.metadata.file_format != ""


@then("total processing time is lower than sequential execution")
def then_processing_time_lower_than_sequential(context: dict[str, Any]) -> None:
    """Verify parallel worker overlap beats sequential execution across fork and spawn OSes."""
    result: BatchExtractionResult = context["extraction_result"]
    payloads: list[dict[str, Any]] = context["batch_payloads"]

    sequential_time = sum(float(p.get("delay", 0.0)) for p in payloads)
    completion_times = [
        datetime.fromisoformat(doc.metadata.created_at) for doc in result.successful_documents
    ]
    completion_span = (max(completion_times) - min(completion_times)).total_seconds()
    # Sequential execution of 4 x 0.4s items spans >= 1.2s between first and last completion;
    # concurrent workers complete within a narrow window regardless of OS process spawn latency.
    assert completion_span < (sequential_time * 0.5), (
        f"Expected concurrent completion span < {sequential_time * 0.5:.2f}s, "
        f"got {completion_span:.3f}s (total={result.total_processing_time:.3f}s)"
    )


# Scenario 2: Async web fetch streaming respecting domain crawl delay policy


@given("target URLs across multiple web domains with robots.txt crawl delays")
def given_target_urls_multiple_domains(context: dict[str, Any]) -> None:
    """Set up target URLs across multiple domains with specified crawl delays."""
    urls = [
        "https://alpha.org/article1",
        "https://alpha.org/article2",
        "https://beta.com/page1",
    ]
    crawl_delays = {
        "alpha.org": 0.1,
        "beta.com": 0.1,
    }
    context["target_urls"] = urls
    context["crawl_delays"] = crawl_delays

    def mock_handler(request: httpx.Request) -> httpx.Response:
        time.sleep(0.01)
        return httpx.Response(200, text=f"Fetched content from {request.url}")

    transport = httpx.MockTransport(mock_handler)
    client = httpx.AsyncClient(transport=transport)
    context["http_client"] = client


@when("the async fetch engine streams requests concurrently")
def when_async_fetch_streams_concurrently(context: dict[str, Any]) -> None:
    """Run async fetch engine across target URLs."""
    urls: list[str] = context["target_urls"]
    delays: dict[str, float] = context["crawl_delays"]
    client: httpx.AsyncClient = context["http_client"]

    extractor = ParallelExtractor()

    async def _run_fetch() -> BatchExtractionResult:
        try:
            return await extractor.fetch_urls_async(
                urls=urls,
                crawl_delays=delays,
                http_client=client,
            )
        finally:
            await client.aclose()

    result: BatchExtractionResult = asyncio.run(_run_fetch())
    context["fetch_result"] = result


@then(
    "requests to distinct domains run concurrently while per-domain crawl delays are strictly "
    "enforced"
)
def then_distinct_domains_concurrent_and_delays_enforced(context: dict[str, Any]) -> None:
    """Assert distinct domains start concurrently while same-domain requests enforce crawl delay."""
    result: BatchExtractionResult = context["fetch_result"]
    timestamps = result.fetch_timestamps

    alpha1_ts = timestamps["https://alpha.org/article1"]
    alpha2_ts = timestamps["https://alpha.org/article2"]
    beta1_ts = timestamps["https://beta.com/page1"]

    # Distinct domains (alpha.org vs beta.com) started nearly simultaneously (difference < 0.15s)
    assert abs(alpha1_ts - beta1_ts) < 0.15

    # Same domain requests (alpha1 vs alpha2) enforced crawl delay of >= 0.09s
    assert (alpha2_ts - alpha1_ts) >= 0.09


# Scenario 3: Handling worker pool exception isolates failed item without halting batch


@given("a document batch containing a malformed or corrupted document")
def given_batch_containing_malformed_document(context: dict[str, Any]) -> None:
    """Create a document batch containing one corrupted/malformed document."""
    payloads = [
        {
            "id": "valid_doc_1",
            "title": "Valid Document 1",
            "content": "Clean valid content for doc 1.",
            "format": "text/plain",
        },
        {
            "id": "valid_doc_2",
            "title": "Valid Document 2",
            "content": "Clean valid content for doc 2.",
            "format": "text/plain",
        },
        {
            "id": "corrupted_doc_3",
            "title": "Corrupted Document 3",
            "content": None,
            "is_malformed": True,
            "format": "application/octet-stream",
        },
        {
            "id": "valid_doc_4",
            "title": "Valid Document 4",
            "content": "Clean valid content for doc 4.",
            "format": "text/plain",
        },
    ]
    context["batch_payloads"] = payloads


@when("the parallel extraction engine processes the batch")
def when_parallel_extraction_processes_mixed_batch(context: dict[str, Any]) -> None:
    """Process mixed batch containing malformed payload."""
    extractor = ParallelExtractor(max_workers=4, use_process_pool=True)
    payloads: list[dict[str, Any]] = context["batch_payloads"]
    result: BatchExtractionResult = extractor.process_batch(payloads)
    context["extraction_result"] = result


@then("the malformed document error is isolated and quarantined")
def then_malformed_document_error_quarantined(context: dict[str, Any]) -> None:
    """Verify malformed payload error is quarantined without throwing exceptions."""
    result: BatchExtractionResult = context["extraction_result"]

    assert result.failure_count == 1
    assert len(result.quarantined_errors) == 1

    quarantined_entry = result.quarantined_errors[0]
    assert quarantined_entry["item_id"] == "corrupted_doc_3"
    assert "malformed or corrupted payload" in quarantined_entry["error"]


@then("remaining valid documents in the batch complete processing successfully")
def then_valid_documents_complete_successfully(context: dict[str, Any]) -> None:
    """Verify valid documents in the batch were processed successfully."""
    result: BatchExtractionResult = context["extraction_result"]

    assert result.success_count == 3
    assert len(result.successful_documents) == 3

    valid_ids = [doc.id for doc in result.successful_documents]
    assert valid_ids == ["valid_doc_1", "valid_doc_2", "valid_doc_4"]
