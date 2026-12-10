"""pytest-bdd step definitions for 43_system_metrics.feature."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.gui.web_dashboard import WebDashboard
from notebooklm.services.metrics_service import SystemMetricsCollector

scenarios("../features/43_system_metrics.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given("a fresh SystemMetricsCollector instance")
def given_fresh_metrics_collector(context: dict[str, Any]) -> None:
    """Instantiate a fresh SystemMetricsCollector."""
    collector = SystemMetricsCollector()
    context["collector"] = collector


@given("a WebDashboard application with a SystemMetricsCollector")
def given_web_dashboard_with_metrics(context: dict[str, Any]) -> None:
    """Instantiate WebDashboard with SystemMetricsCollector and TestClient."""
    collector = SystemMetricsCollector()
    dashboard = WebDashboard(metrics_collector=collector)
    client = TestClient(dashboard.app)
    context["collector"] = collector
    context["dashboard"] = dashboard
    context["client"] = client


@when(parsers.parse("search latency is recorded as {latency:f} milliseconds"))
@given(parsers.parse("search latency is recorded as {latency:f} milliseconds"))
def when_record_search_latency(context: dict[str, Any], latency: float) -> None:
    """Record search latency measurement."""
    collector: SystemMetricsCollector = context["collector"]
    collector.record_search_latency(latency)


@when(parsers.parse("vector count is set to {count:d}"))
@given(parsers.parse("vector count is set to {count:d}"))
def when_set_vector_count(context: dict[str, Any], count: int) -> None:
    """Set manual vector count."""
    collector: SystemMetricsCollector = context["collector"]
    collector.set_vector_count(count)


@when(parsers.parse("CPU percent is set to {cpu:f}"))
def when_set_cpu_percent(context: dict[str, Any], cpu: float) -> None:
    """Set manual CPU percent."""
    collector: SystemMetricsCollector = context["collector"]
    collector.set_cpu_percent(cpu)


@when(parsers.parse("RAM usage MB is set to {ram:f}"))
def when_set_ram_usage_mb(context: dict[str, Any], ram: float) -> None:
    """Set manual RAM usage in MB."""
    collector: SystemMetricsCollector = context["collector"]
    collector.set_ram_usage_mb(ram)


@then(
    parsers.parse(
        "the collected metrics should reflect CPU {cpu:f}, RAM {ram:f}, "
        "vector count {count:d}, and latency {latency:f}"
    )
)
def then_verify_collected_metrics(
    context: dict[str, Any], cpu: float, ram: float, count: int, latency: float
) -> None:
    """Assert collected metrics fields match expected values."""
    collector: SystemMetricsCollector = context["collector"]
    metrics = collector.collect_metrics()
    assert metrics.cpu_percent == cpu
    assert metrics.ram_usage_mb == ram
    assert metrics.vector_count == count
    assert metrics.search_latency_ms == latency


@when(parsers.parse('requesting "{method}" "{path}"'))
def when_requesting_endpoint(context: dict[str, Any], method: str, path: str) -> None:
    """Send HTTP REST request."""
    client: TestClient = context["client"]
    response = client.request(method, path)
    context["response"] = response


@then(parsers.parse("the REST response status code should be {status_code:d}"))
def then_rest_response_status(context: dict[str, Any], status_code: int) -> None:
    """Verify HTTP response status code."""
    response = context["response"]
    assert response.status_code == status_code


@then(
    parsers.parse(
        "the response metrics JSON should contain vector count {count:d} "
        "and search latency {latency:f}"
    )
)
def then_verify_metrics_json(context: dict[str, Any], count: int, latency: float) -> None:
    """Verify JSON metrics response payload."""
    response = context["response"]
    data = response.json()
    assert data["vector_count"] == count
    assert data["search_latency_ms"] == latency
    assert "cpu_percent" in data
    assert "ram_usage_mb" in data
    assert "timestamp" in data


@when(
    parsers.parse('a WebDashboard TestClient connected to metrics WebSocket endpoint "{ws_path}"')
)
def when_ws_metrics_connected(context: dict[str, Any], ws_path: str) -> None:
    """Connect WebSocket client to metrics endpoint."""
    collector: SystemMetricsCollector = context["collector"]
    dashboard = WebDashboard(metrics_collector=collector)
    client = TestClient(dashboard.app)
    ws_context = client.websocket_connect(ws_path)
    websocket = ws_context.__enter__()
    context["dashboard"] = dashboard
    context["client"] = client
    context["websocket"] = websocket
    context["ws_context"] = ws_context


@then(
    parsers.parse(
        "the WebSocket client should receive a metrics JSON payload with vector count {count:d}"
    )
)
def then_websocket_receives_metrics(context: dict[str, Any], count: int) -> None:
    """Assert WebSocket client receives metrics payload matching vector count."""
    websocket = context["websocket"]
    ws_context = context["ws_context"]
    try:
        data = websocket.receive_json()
        assert data["vector_count"] == count
        assert "cpu_percent" in data
        assert "ram_usage_mb" in data
        assert "search_latency_ms" in data
    finally:
        ws_context.__exit__(None, None, None)
