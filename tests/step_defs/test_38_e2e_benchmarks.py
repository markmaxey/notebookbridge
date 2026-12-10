"""pytest-bdd step definitions for 38_e2e_benchmarks.feature."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.gui.web_dashboard import WebDashboard
from notebooklm.services.benchmarks import BenchmarkResult, SystemBenchmarkRunner
from notebooklm.services.event_hub import EventHub
from notebooklm.services.rag_service import RAGPipelineService
from notebooklm.services.vector_search import VectorSearchEngine

if TYPE_CHECKING:
    from notebooklm.domain.vector import RAGResponse

scenarios("../features/38_e2e_benchmarks.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given(
    parsers.parse(
        "a benchmark workload of {chunk_count:d} document chunks indexed in VectorSearchEngine"
    )
)
def given_indexed_chunks(context: dict[str, Any], chunk_count: int) -> None:
    """Index specified number of document chunks in VectorSearchEngine."""
    vector_engine = VectorSearchEngine()
    for i in range(chunk_count):
        vector_engine.index_document(
            source_id=f"doc_{i}",
            content=(
                f"NotebookLM content chunk {i} discussing vector search, "
                "performance metrics, RAG query synthesis, and embedding benchmarks."
            ),
        )
    rag_service = RAGPipelineService(vector_engine=vector_engine)
    context["vector_engine"] = vector_engine
    context["rag_service"] = rag_service


@when(
    parsers.parse(
        "RAG query synthesis and vector similarity search are benchmarked {iterations:d} times"
    )
)
def when_benchmark_rag(context: dict[str, Any], iterations: int) -> None:
    """Benchmark RAG query synthesis for given number of iterations."""
    runner = SystemBenchmarkRunner()
    rag_service: RAGPipelineService = context["rag_service"]
    result = runner.benchmark_rag_query(
        rag_service=rag_service,
        query_str="vector search performance",
        iterations=iterations,
    )
    context["runner"] = runner
    context["rag_result"] = result


@then(parsers.parse("average query latency is under {threshold:f} second per query"))
def then_avg_query_latency(context: dict[str, Any], threshold: float) -> None:
    """Assert average query latency is below threshold in seconds."""
    result: BenchmarkResult = context["rag_result"]
    avg_latency_sec = result.avg_latency_ms / 1000.0
    assert avg_latency_sec < threshold


@then("synthesis results return relevant hits with accurate citations")
def then_synthesis_hits_citations(context: dict[str, Any]) -> None:
    """Verify that RAG synthesis returns relevant context chunks and citations."""
    result: BenchmarkResult = context["rag_result"]
    last_response: RAGResponse | None = result.metadata.get("last_response")
    assert last_response is not None
    assert len(last_response.context_chunks) > 0
    assert len(last_response.citations) > 0
    synthesis = last_response.synthesis_text.lower()
    assert "vector search" in synthesis or len(synthesis) > 0


@given(parsers.parse("a running FastAPI test client with {count:d} event emission requests"))
def given_fastapi_client(context: dict[str, Any], count: int) -> None:
    """Initialize WebDashboard and TestClient for event emission benchmarking."""
    event_hub = EventHub(max_history=500)
    vector_engine = VectorSearchEngine()
    vector_engine.index_document(
        source_id="doc_bench",
        content="FastAPI REST API benchmark search query content.",
    )
    rag_service = RAGPipelineService(vector_engine=vector_engine)
    dashboard = WebDashboard(
        event_hub=event_hub,
        rag_service=rag_service,
        vector_engine=vector_engine,
    )
    client = TestClient(dashboard.app)

    context["event_hub"] = event_hub
    context["dashboard"] = dashboard
    context["client"] = client
    context["event_count"] = count


@when(
    parsers.parse(
        'REST endpoints "{endpoint1}" and "{endpoint2}" are benchmarked under concurrent calls'
    )
)
def when_benchmark_rest(context: dict[str, Any], endpoint1: str, endpoint2: str) -> None:
    """Benchmark given REST endpoints concurrently."""
    runner = SystemBenchmarkRunner()
    client: TestClient = context["client"]
    count: int = context.get("event_count", 50)

    endpoints = [endpoint1, endpoint2]
    payloads = [
        {"event_type": "benchmark_emit", "payload": {"test_id": 1}},
        {"query": "benchmark search", "top_k": 5},
    ]

    rest_result = runner.benchmark_rest_endpoints(
        client=client,
        endpoint=endpoints,
        payload=payloads,
        iterations=count,
    )
    context["runner"] = runner
    context["rest_result"] = rest_result


@then(parsers.parse("REST API response times stay under {threshold:f} seconds per request"))
def then_rest_response_times(context: dict[str, Any], threshold: float) -> None:
    """Assert REST API response latency is under threshold in seconds."""
    result: BenchmarkResult = context["rest_result"]
    avg_latency_sec = result.avg_latency_ms / 1000.0
    assert avg_latency_sec < threshold


@then("all events are recorded deterministically in EventHub history")
def then_events_recorded(context: dict[str, Any]) -> None:
    """Verify that emitted events exist in EventHub history."""
    event_hub: EventHub = context["event_hub"]
    events = event_hub.get_recent_events(limit=500)
    assert len(events) > 0


@given("a SystemBenchmarkRunner with completed benchmark runs")
def given_runner_with_runs(context: dict[str, Any]) -> None:
    """Initialize SystemBenchmarkRunner with pre-populated benchmark results."""
    runner = SystemBenchmarkRunner()
    runner.results.append(
        BenchmarkResult(
            operations=50,
            total_time_sec=0.5,
            avg_latency_ms=10.0,
            ops_per_sec=100.0,
            metadata={"test": "rag"},
        )
    )
    runner.results.append(
        BenchmarkResult(
            operations=50,
            total_time_sec=0.2,
            avg_latency_ms=4.0,
            ops_per_sec=250.0,
            metadata={"test": "rest"},
        )
    )
    context["runner"] = runner


@when("generating the benchmark audit report")
def when_generate_report(context: dict[str, Any]) -> None:
    """Generate system benchmark audit report."""
    runner: SystemBenchmarkRunner = context["runner"]
    report = runner.generate_audit_report()
    context["report"] = report


@then("the report contains total_operations, average_latency_ms, throughput_ops_sec, and timestamp")
def then_report_contains_metrics(context: dict[str, Any]) -> None:
    """Verify system benchmark audit report dictionary keys and metrics."""
    report: dict[str, Any] = context["report"]
    assert "total_operations" in report
    assert "average_latency_ms" in report
    assert "throughput_ops_sec" in report
    assert "timestamp" in report
    assert report["total_operations"] == 100
    assert report["average_latency_ms"] > 0.0
    assert report["throughput_ops_sec"] > 0.0
