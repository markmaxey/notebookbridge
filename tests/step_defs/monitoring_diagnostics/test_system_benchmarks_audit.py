"""pytest-bdd step definitions for 38_e2e_benchmarks.feature."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.benchmarks import BenchmarkResult, SystemBenchmarkRunner
from notebookbridge.services.event_hub import EventHub

scenarios("../../features/monitoring_diagnostics/system_benchmarks_audit.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given(parsers.parse("a running FastAPI test client with {count:d} event emission requests"))
def given_fastapi_client(context: dict[str, Any], count: int) -> None:
    """Initialize WebDashboard and TestClient for event emission benchmarking."""
    event_hub = EventHub(max_history=500)
    dashboard = WebDashboard(event_hub=event_hub)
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
        {},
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
            metadata={"test": "events"},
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
