"""pytest-bdd step definitions for 43_system_metrics.feature."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.metrics_service import SystemMetricsCollector

scenarios("../../features/monitoring_diagnostics/system_metrics.feature")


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


@when(parsers.parse("CPU percent is set to {cpu:f}"))
@given(parsers.parse("CPU percent is set to {cpu:f}"))
def when_set_cpu_percent(context: dict[str, Any], cpu: float) -> None:
    """Set manual CPU percent."""
    collector: SystemMetricsCollector = context["collector"]
    collector.set_cpu_percent(cpu)


@when(parsers.parse("RAM usage MB is set to {ram:f}"))
@given(parsers.parse("RAM usage MB is set to {ram:f}"))
def when_set_ram_usage_mb(context: dict[str, Any], ram: float) -> None:
    """Set manual RAM usage in MB."""
    collector: SystemMetricsCollector = context["collector"]
    collector.set_ram_usage_mb(ram)


@then(parsers.parse("the collected metrics should reflect CPU {cpu:f} and RAM {ram:f}"))
def then_verify_collected_metrics(context: dict[str, Any], cpu: float, ram: float) -> None:
    """Assert collected metrics fields match expected values."""
    collector: SystemMetricsCollector = context["collector"]
    metrics = collector.collect_metrics()
    assert metrics.cpu_percent == cpu
    assert metrics.ram_usage_mb == ram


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


@then(parsers.parse("the response metrics JSON should contain CPU {cpu:f} and RAM {ram:f}"))
def then_verify_metrics_json(context: dict[str, Any], cpu: float, ram: float) -> None:
    """Verify JSON metrics response payload."""
    response = context["response"]
    data = response.json()
    assert data["cpu_percent"] == cpu
    assert data["ram_usage_mb"] == ram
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
        "the WebSocket client should receive a metrics JSON payload "
        "with CPU {cpu:f} and RAM {ram:f}"
    )
)
def then_websocket_receives_metrics(context: dict[str, Any], cpu: float, ram: float) -> None:
    """Assert WebSocket client receives metrics payload matching CPU and RAM."""
    websocket = context["websocket"]
    ws_context = context["ws_context"]
    try:
        data = websocket.receive_json()
        assert data["cpu_percent"] == cpu
        assert data["ram_usage_mb"] == ram
    finally:
        ws_context.__exit__(None, None, None)
