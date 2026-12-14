"""pytest-bdd step definitions for 37_web_sockets_event_stream.feature."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.event_hub import EventHub

scenarios("../../features/monitoring_diagnostics/web_sockets_event_stream.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given(parsers.parse('a WebSocket connection established to "{ws_path}"'))
def given_single_websocket_connection(context: dict[str, Any], ws_path: str) -> None:
    """Establish a single WebSocket connection to the WebDashboard server."""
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


@given(parsers.parse('multiple WebSocket connections established to "{ws_path}"'))
def given_multiple_websocket_connections(context: dict[str, Any], ws_path: str) -> None:
    """Establish multiple WebSocket connections to the WebDashboard server."""
    event_hub = EventHub()
    dashboard = WebDashboard(event_hub=event_hub)
    client = TestClient(dashboard.app)

    ws_contexts = []
    websockets = []
    for _ in range(3):
        ctx = client.websocket_connect(ws_path)
        ws = ctx.__enter__()
        ws_contexts.append(ctx)
        websockets.append(ws)

    context["event_hub"] = event_hub
    context["dashboard"] = dashboard
    context["client"] = client
    context["websockets"] = websockets
    context["ws_contexts"] = ws_contexts


@when(parsers.parse('an ingestion event "{event_type}" is emitted by the pipeline'))
def when_ingestion_event_emitted(context: dict[str, Any], event_type: str) -> None:
    """Emit an ingestion event without payload."""
    event_hub: EventHub = context["event_hub"]
    event_hub.publish_event_sync(event_type)


@when(
    parsers.parse(
        'an ingestion event "{event_type}" with payload key "{key}" value "{val}" is emitted'
    )
)
def when_ingestion_event_with_payload_emitted(
    context: dict[str, Any], event_type: str, key: str, val: str
) -> None:
    """Emit an ingestion event with key-value payload."""
    event_hub: EventHub = context["event_hub"]
    event_hub.publish_event_sync(event_type, {key: val})


@when("the WebSocket client disconnects")
def when_websocket_client_disconnects(context: dict[str, Any]) -> None:
    """Disconnect the single WebSocket connection."""
    ws_context = context["ws_context"]
    ws_context.__exit__(None, None, None)


@then(
    "the WebSocket client should receive a JSON event payload containing event type and timestamp"
)
def then_websocket_receives_json_payload(context: dict[str, Any]) -> None:
    """Assert single WebSocket client receives valid event JSON with type and timestamp."""
    websocket = context["websocket"]
    ws_context = context["ws_context"]
    try:
        data = websocket.receive_json()
        assert "event_type" in data
        assert "timestamp" in data
        assert data["event_type"] == "ingestion_started"
    finally:
        ws_context.__exit__(None, None, None)


@then(
    parsers.parse(
        "all connected WebSocket clients should receive the event payload "
        'with key "{key}" value "{val}"'
    )
)
def then_all_websockets_receive_payload(context: dict[str, Any], key: str, val: str) -> None:
    """Assert all connected WebSocket clients receive event payload matching key-value."""
    websockets = context["websockets"]
    ws_contexts = context["ws_contexts"]
    try:
        for ws in websockets:
            data = ws.receive_json()
            assert data["event_type"] == "ingestion_completed"
            assert data.get("payload", {}).get(key) == val
    finally:
        for ctx in ws_contexts:
            ctx.__exit__(None, None, None)


@then(
    "the subscriber count in EventHub should decrease and no active subscriber "
    "should remain for that connection"
)
def then_subscriber_count_decreases(context: dict[str, Any]) -> None:
    """Assert EventHub subscriber count is 0 after client disconnect."""
    event_hub: EventHub = context["event_hub"]
    assert event_hub.subscriber_count == 0
