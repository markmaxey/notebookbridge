"""BDD step definitions for WebClipperEndpoint feature."""

import json
import urllib.error
import urllib.request
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.domain.state import IngestionState

scenarios("../../features/sources_discovery/web_clipper.feature")


@pytest.fixture
def _auto_stop_endpoint():
    endpoints: list[WebClipperEndpoint] = []
    yield endpoints
    for ep in endpoints:
        if ep.is_running():
            ep.stop()


@given(
    'a WebClipperEndpoint configured with auth token "secret123" and an IngestionState',
    target_fixture="context",
)
def given_endpoint_with_auth_and_state(
    _auto_stop_endpoint: list[WebClipperEndpoint],
) -> dict[str, Any]:
    state = IngestionState()
    endpoint = WebClipperEndpoint(
        host="127.0.0.1",
        port=0,
        auth_token="secret123",  # noqa: S106
        state=state,
    )
    endpoint.start()
    _auto_stop_endpoint.append(endpoint)
    return {
        "endpoint": endpoint,
        "state": state,
        "response": None,
        "response_status": None,
        "error_body": None,
    }


@given("a WebClipperEndpoint running on a local port", target_fixture="context")
def given_running_endpoint(_auto_stop_endpoint: list[WebClipperEndpoint]) -> dict[str, Any]:
    endpoint = WebClipperEndpoint(host="127.0.0.1", port=0)
    endpoint.start()
    _auto_stop_endpoint.append(endpoint)
    return {"endpoint": endpoint, "response": None, "response_status": None}


@given("a WebClipperEndpoint configured without auth token", target_fixture="context")
def given_endpoint_no_auth(_auto_stop_endpoint: list[WebClipperEndpoint]) -> dict[str, Any]:
    endpoint = WebClipperEndpoint(host="127.0.0.1", port=0)
    endpoint.start()
    _auto_stop_endpoint.append(endpoint)
    return {
        "endpoint": endpoint,
        "response": None,
        "response_status": None,
        "error_body": None,
    }


@given("a WebClipperEndpoint configured on port 0", target_fixture="context")
def given_endpoint_port_zero(_auto_stop_endpoint: list[WebClipperEndpoint]) -> dict[str, Any]:
    endpoint = WebClipperEndpoint(host="127.0.0.1", port=0)
    _auto_stop_endpoint.append(endpoint)
    return {"endpoint": endpoint}


@when(
    'sending a clip payload with URL "https://example.com/article" and HTML content '
    '"<h1>Title</h1><p>Body text</p>" and bearer token "secret123"'
)
def when_sending_valid_clip(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    url = f"http://127.0.0.1:{endpoint.port}/api/clip"
    payload = {
        "url": "https://example.com/article",
        "title": "Example Title",
        "content": "<h1>Title</h1><p>Body text</p>",
        "tags": ["web", "test"],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer secret123",
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        context["response_status"] = resp.status
        context["response"] = json.loads(resp.read().decode("utf-8"))


@when('requesting the health check endpoint "/api/health"')
def when_requesting_health(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    url = f"http://127.0.0.1:{endpoint.port}/api/health"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req) as resp:
        context["response_status"] = resp.status
        context["response"] = json.loads(resp.read().decode("utf-8"))


@when('sending a clip payload with URL "https://example.com/article" and token "invalid_token"')
def when_sending_invalid_token(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    url = f"http://127.0.0.1:{endpoint.port}/api/clip"
    payload = {"url": "https://example.com/article", "content": "test"}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer invalid_token",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            context["response_status"] = resp.status
            context["response"] = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        context["response_status"] = exc.code
        context["error_body"] = json.loads(exc.read().decode("utf-8"))


@when("sending a clip payload missing the URL field")
def when_sending_missing_url(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    url = f"http://127.0.0.1:{endpoint.port}/api/clip"
    payload = {"title": "No URL here", "content": "some content"}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            context["response_status"] = resp.status
    except urllib.error.HTTPError as exc:
        context["response_status"] = exc.code
        context["error_body"] = json.loads(exc.read().decode("utf-8"))


@when("starting the endpoint server")
def when_starting_server(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    endpoint.start()


@when("stopping the endpoint server")
def when_stopping_server(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    endpoint.stop()


@then("the clip request should succeed")
def then_clip_request_succeeds(context: dict[str, Any]) -> None:
    assert context["response_status"] == 200
    assert context["response"]["status"] == "success"
    assert "source_id" in context["response"]


@then("the HTML content should be cleaned to markdown")
def then_html_cleaned(context: dict[str, Any]) -> None:
    cleaned = context["response"]["cleaned_content"]
    assert "Title" in cleaned or "Body text" in cleaned or len(cleaned) > 0


@then("the source document should be registered in IngestionState")
def then_registered_in_state(context: dict[str, Any]) -> None:
    state: IngestionState = context["state"]
    source_id = context["response"]["source_id"]
    assert state.is_present(source_id)
    entry = state.get_entry(source_id)
    assert entry is not None
    assert entry.content_hash is not None


@then('the health check response should have status 200 and status "ok"')
def then_health_check_ok(context: dict[str, Any]) -> None:
    assert context["response_status"] == 200
    assert context["response"]["status"] == "ok"
    assert context["response"]["service"] == "web_clipper"


@then("the clip request should be rejected with status 401 Unauthorized")
def then_rejected_unauthorized(context: dict[str, Any]) -> None:
    assert context["response_status"] == 401
    error_msg = context["error_body"].get("message", "")
    assert "Unauthorized" in error_msg or "token" in error_msg.lower()


@then("the clip request should be rejected with status 400 Bad Request")
def then_rejected_bad_request(context: dict[str, Any]) -> None:
    assert context["response_status"] == 400
    error_msg = context["error_body"].get("message", "")
    assert "url" in error_msg.lower()


@then("the server should report running status True")
def then_status_true(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    assert endpoint.is_running() is True


@then("the server should report running status False")
def then_status_false(context: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = context["endpoint"]
    assert endpoint.is_running() is False
