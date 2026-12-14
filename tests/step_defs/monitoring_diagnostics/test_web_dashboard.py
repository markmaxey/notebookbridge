"""pytest-bdd step definitions for 34_web_dashboard.feature."""

from __future__ import annotations

from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge import __version__
from notebookbridge.gui import create_dashboard_server as exported_create_dashboard_server
from notebookbridge.gui import serve_web_dashboard
from notebookbridge.gui.web_dashboard import WebDashboard, create_app, create_dashboard_server
from notebookbridge.services.event_hub import EventHub, PipelineEvent

scenarios("../../features/monitoring_diagnostics/web_dashboard.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given("a fresh EventHub instance")
def given_fresh_event_hub(context: dict[str, Any]) -> None:
    """Instantiate a fresh EventHub."""
    event_hub = EventHub()
    context["event_hub"] = event_hub
    context["received_events"] = []


@when("a subscriber listener is registered with EventHub")
def when_subscriber_registered(context: dict[str, Any]) -> None:
    """Register callback listener with EventHub."""
    event_hub: EventHub = context["event_hub"]
    received_events: list[PipelineEvent] = context["received_events"]

    def callback(event: PipelineEvent) -> None:
        received_events.append(event)

    event_hub.subscribe(callback)
    context["callback"] = callback


@when(parsers.parse('an event "{event_type}" with payload key "{key}" value "{val}" is published'))
def when_event_published(context: dict[str, Any], event_type: str, key: str, val: str) -> None:
    """Publish event synchronously to EventHub."""
    event_hub: EventHub = context["event_hub"]
    event_hub.publish_event_sync(event_type, {key: val})


@then(parsers.parse('the subscriber should receive the event with type "{expected_type}"'))
def then_subscriber_receives_event(context: dict[str, Any], expected_type: str) -> None:
    """Verify subscriber received published event."""
    received_events: list[PipelineEvent] = context["received_events"]
    assert len(received_events) >= 1
    assert received_events[-1].event_type == expected_type


@then(parsers.parse("get_recent_events should contain {count:d} event"))
@then(parsers.parse("get_recent_events should contain {count:d} events"))
def then_recent_events_count(context: dict[str, Any], count: int) -> None:
    """Verify recent events buffer length."""
    event_hub: EventHub = context["event_hub"]
    events = event_hub.get_recent_events()
    assert len(events) == count


@given("a WebDashboard application with an EventHub")
def given_web_dashboard_app(context: dict[str, Any]) -> None:
    """Instantiate WebDashboard and TestClient."""
    event_hub = EventHub()
    dashboard = WebDashboard(event_hub=event_hub)
    client = TestClient(dashboard.app)
    context["event_hub"] = event_hub
    context["dashboard"] = dashboard
    context["client"] = client


@when(parsers.parse('requesting "{method}" "{path}"'))
def when_requesting_endpoint(context: dict[str, Any], method: str, path: str) -> None:
    """Send REST request to TestClient."""
    client: TestClient = context["client"]
    response = client.request(method, path)
    context["response"] = response


@then(parsers.parse("the REST response status code should be {status_code:d}"))
def then_rest_response_status(context: dict[str, Any], status_code: int) -> None:
    """Verify response HTTP status code."""
    response = context["response"]
    assert response.status_code == status_code


@then(parsers.parse('the response JSON should contain status "{status}" and version "{version}"'))
def then_response_json_status_version(context: dict[str, Any], status: str, version: str) -> None:
    """Verify response JSON status and version fields."""
    response = context["response"]
    data = response.json()
    assert data.get("status") == status
    assert data.get("version") == version


@when(
    parsers.parse(
        'emitting an event "{event_type}" with payload key "{key}" '
        'value "{val}" via "{method}" "{path}"'
    )
)
def when_emitting_event_via_rest(
    context: dict[str, Any],
    event_type: str,
    key: str,
    val: str,
    method: str,
    path: str,
) -> None:
    """Emit event through POST endpoint."""
    client: TestClient = context["client"]
    response = client.request(method, path, json={"event_type": event_type, "payload": {key: val}})
    context["response"] = response


@then(parsers.parse('the events list should contain an event with type "{expected_type}"'))
def then_events_list_contains_event(context: dict[str, Any], expected_type: str) -> None:
    """Verify event list from GET /api/v1/events."""
    response = context["response"]
    events = response.json()
    assert isinstance(events, list)
    types = [e["event_type"] for e in events]
    assert expected_type in types


@given(parsers.parse('a WebDashboard TestClient connected to WebSocket endpoint "{ws_path}"'))
def given_websocket_connected(context: dict[str, Any], ws_path: str) -> None:
    """Connect WebSocket client to test server."""
    event_hub = EventHub()
    dashboard = WebDashboard(event_hub=event_hub)
    client = TestClient(dashboard.app)
    ws_context = client.websocket_connect(ws_path)
    websocket = ws_context.__enter__()
    context["event_hub"] = event_hub
    context["dashboard"] = dashboard
    context["client"] = client
    context["websocket"] = websocket
    context["ws_context"] = ws_context


@then(parsers.parse('the WebSocket client should receive a JSON event with type "{expected_type}"'))
def then_websocket_receives_event(context: dict[str, Any], expected_type: str) -> None:
    """Assert WebSocket client receives JSON event frame."""
    websocket = context["websocket"]
    ws_context = context["ws_context"]
    try:
        data = websocket.receive_json()
        assert data["event_type"] == expected_type
    finally:
        ws_context.__exit__(None, None, None)


@then(parsers.parse('the response content should contain "{expected_text}"'))
def then_response_content_contains(context: dict[str, Any], expected_text: str) -> None:
    """Verify string content in response body."""
    response = context["response"]
    assert expected_text in response.text


@then("the response content should contain the live package version")
def then_response_content_contains_live_version(context: dict[str, Any]) -> None:
    """Verify response body includes the live package version."""
    response = context["response"]
    assert f"v{__version__}" in response.text


@given("a WebDashboard application with default CORS configuration")
def given_web_dashboard_default_cors(context: dict[str, Any]) -> None:
    """Instantiate FastAPI app with default localhost-safe CORS configuration."""
    app = create_app()
    context["client"] = TestClient(app)


@given("a WebDashboard application with wildcard CORS origins")
def given_web_dashboard_wildcard_cors(context: dict[str, Any]) -> None:
    """Instantiate FastAPI app with explicit wildcard CORS origins."""
    app = create_app(allow_origins=["*"])
    context["client"] = TestClient(app)


@when(
    parsers.parse(
        'requesting "{method}" "{path}" with Origin "{origin}" '
        'and Access-Control-Request-Method "{req_method}"'
    )
)
def when_requesting_preflight_with_origin(
    context: dict[str, Any],
    method: str,
    path: str,
    origin: str,
    req_method: str,
) -> None:
    """Send CORS preflight request with Origin header."""
    client: TestClient = context["client"]
    response = client.request(
        method,
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": req_method,
        },
    )
    context["response"] = response


@when(parsers.parse('requesting "{method}" "{path}" with Origin "{origin}"'))
def when_requesting_with_origin(
    context: dict[str, Any],
    method: str,
    path: str,
    origin: str,
) -> None:
    """Send request with Origin header."""
    client: TestClient = context["client"]
    response = client.request(method, path, headers={"Origin": origin})
    context["response"] = response


@then(parsers.parse('the CORS response header "{header}" should equal "{expected}"'))
def then_cors_header_equals(context: dict[str, Any], header: str, expected: str) -> None:
    """Verify CORS response header matches expected value."""
    response = context["response"]
    assert response.headers.get(header) == expected


@then(parsers.parse('the CORS response should not include header "{header}"'))
def then_cors_header_absent(context: dict[str, Any], header: str) -> None:
    """Verify CORS response header is absent or not true."""
    response = context["response"]
    assert header not in response.headers


@when(
    parsers.parse(
        'creating a dashboard server on host "{host}" port {port:d} with install_signals False'
    )
)
def when_creating_dashboard_server(
    context: dict[str, Any],
    host: str,
    port: int,
) -> None:
    """Create a uvicorn.Server instance via create_dashboard_server."""
    dashboard: WebDashboard = context["dashboard"]
    server = create_dashboard_server(
        host=host,
        port=port,
        dashboard=dashboard,
        install_signals=False,
    )
    context["server"] = server


@then(
    parsers.parse(
        'the created server should be a uvicorn Server configured for "{host}" '
        "port {port:d} without signal capture"
    )
)
def then_verify_created_server(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    host: str,
    port: int,
) -> None:
    """Verify uvicorn.Server configuration and disabled signal capture."""
    server: uvicorn.Server = context["server"]
    assert isinstance(server, uvicorn.Server)
    assert server.config.host == host
    assert server.config.port == port

    def _fail_signal(*_args: Any, **_kwargs: Any) -> None:
        msg = "signal.signal should not be called when install_signals=False"
        raise AssertionError(msg)

    monkeypatch.setattr("signal.signal", _fail_signal)
    with server.capture_signals():
        pass


@when(
    parsers.parse(
        'invoking serve_web_dashboard from notebookbridge.gui on host "{host}" port {port:d}'
    )
)
def when_invoking_serve_web_dashboard(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    host: str,
    port: int,
) -> None:
    """Invoke serve_web_dashboard with uvicorn.Server.run stubbed."""
    assert exported_create_dashboard_server is create_dashboard_server
    dashboard: WebDashboard = context["dashboard"]
    captured: dict[str, Any] = {}

    def _fake_run(self: uvicorn.Server, sockets: Any = None) -> None:
        captured["server"] = self
        captured["sockets"] = sockets

    monkeypatch.setattr(uvicorn.Server, "run", _fake_run)
    serve_web_dashboard(host=host, port=port, dashboard=dashboard)
    context["captured_serve"] = captured


@then("the uvicorn server should be created with signal handling enabled and started via run")
def then_verify_serve_web_dashboard_started(context: dict[str, Any]) -> None:
    """Verify serve_web_dashboard creates standard uvicorn.Server and invokes run."""
    captured = context["captured_serve"]
    server = captured["server"]
    assert type(server) is uvicorn.Server
    assert server.config.host == "127.0.0.1"
    assert server.config.port == 8000
