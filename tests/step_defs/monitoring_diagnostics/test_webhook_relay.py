"""pytest-bdd step definitions and unit tests for webhook_relay.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.adapters.webhook_relay import (
    RetryPolicy,
    WebhookDispatchResult,
    WebhookEndpoint,
    WebhookEvent,
    WebhookRelayHub,
    verify_signature,
)

FEATURE_FILE = "../../features/monitoring_diagnostics/webhook_relay.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given(parsers.parse('a WebhookRelayHub with secret "{secret}"'))
def given_hub_with_secret(context: dict[str, Any], secret: str) -> None:
    """Instantiate a WebhookRelayHub with a specific secret."""
    hub = WebhookRelayHub(secret=secret)
    context["hub"] = hub
    context["secret"] = secret


@when(
    parsers.parse('an event "{event_type}" is created with payload key "{key}" and value "{val}"')
)
def when_event_created(context: dict[str, Any], event_type: str, key: str, val: str) -> None:
    """Create a structured webhook event."""
    hub: WebhookRelayHub = context["hub"]
    event = hub.create_event(event_type=event_type, payload={key: val})
    context["event"] = event


@then(parsers.parse('the event should contain event_type "{event_type}"'))
def then_check_event_type(context: dict[str, Any], event_type: str) -> None:
    """Assert event_type matches expected value."""
    event: WebhookEvent = context["event"]
    assert event.event_type == event_type


@then("the event should contain a valid timestamp and event_id")
def then_check_timestamp_and_id(context: dict[str, Any]) -> None:
    """Assert timestamp and event_id are present."""
    event: WebhookEvent = context["event"]
    assert event.timestamp != ""
    assert event.event_id != ""


@then(parsers.parse('the event signature should verify against secret "{secret}"'))
def then_verify_event_signature(context: dict[str, Any], secret: str) -> None:
    """Verify signature of event dictionary."""
    event: WebhookEvent = context["event"]
    assert verify_signature(event.to_dict(), secret) is True


@given("a WebhookRelayHub instance")
def given_generic_hub(context: dict[str, Any]) -> None:
    """Instantiate a default WebhookRelayHub."""
    hub = WebhookRelayHub()
    context["hub"] = hub


@when(parsers.parse('endpoints "{url1}" and "{url2}" are added'))
def when_endpoints_added(context: dict[str, Any], url1: str, url2: str) -> None:
    """Add two endpoint URLs to hub."""
    hub: WebhookRelayHub = context["hub"]
    hub.add_endpoint(url1)
    hub.add_endpoint(url2)


@then(parsers.parse("the relay hub should list {count:d} registered endpoints"))
@then(parsers.parse("the relay hub should list {count:d} registered endpoint"))
def then_check_endpoint_count(context: dict[str, Any], count: int) -> None:
    """Assert endpoint count matches expected value."""
    hub: WebhookRelayHub = context["hub"]
    endpoints = hub.get_endpoints()
    assert len(endpoints) == count


@when(parsers.parse('endpoint "{url}" is removed'))
def when_endpoint_removed(context: dict[str, Any], url: str) -> None:
    """Remove endpoint URL from hub."""
    hub: WebhookRelayHub = context["hub"]
    removed = hub.remove_endpoint(url)
    assert removed is True


@given("a WebhookRelayHub with mock endpoints receiving responses 200")
def given_hub_with_mock_200(context: dict[str, Any]) -> None:
    """Instantiate a hub with mock HTTP transport returning 200 OK."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    hub = WebhookRelayHub(
        endpoints=["https://api.target1.org/webhook", "https://api.target2.org/webhook"],
        secret="hubsecret",  # nosec B106 # noqa: S106 # pragma: allowlist secret
        http_client=client,
    )
    context["hub"] = hub


@when(parsers.parse('an event "{event_type}" is dispatched'))
def when_event_dispatched(context: dict[str, Any], event_type: str) -> None:
    """Dispatch event synchronously."""
    hub: WebhookRelayHub = context["hub"]
    results = hub.dispatch_event((event_type, {"status": "complete"}))
    context["results"] = results


@then("all endpoints should receive the event with status code 200")
def then_all_endpoints_200(context: dict[str, Any]) -> None:
    """Assert status_code 200 for all dispatch results."""
    results: list[WebhookDispatchResult] = context["results"]
    assert len(results) == 2
    for res in results:
        assert res.status_code == 200
        assert res.success is True


@then("each dispatch result should be successful with 1 attempt")
def then_successful_1_attempt(context: dict[str, Any]) -> None:
    """Assert 1 attempt per result."""
    results: list[WebhookDispatchResult] = context["results"]
    for res in results:
        assert res.attempts == 1


@given(
    parsers.parse(
        "a WebhookRelayHub with a mock endpoint failing with status "
        "{status_code:d} and max_retries {max_retries:d}"
    )
)
def given_hub_with_failing_mock(
    context: dict[str, Any], status_code: int, max_retries: int
) -> None:
    """Instantiate hub with failing HTTP transport and small backoff factor for fast test."""
    attempts_counter = {"count": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts_counter["count"] += 1
        return httpx.Response(status_code, text="Service Unavailable")

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    retry_policy = RetryPolicy(max_retries=max_retries, backoff_factor=0.01)

    hub = WebhookRelayHub(
        endpoints=["https://failing.target.org/webhook"],
        secret="retrysecret",  # nosec B106 # noqa: S106 # pragma: allowlist secret
        retry_policy=retry_policy,
        http_client=client,
    )
    context["hub"] = hub
    context["attempts_counter"] = attempts_counter


@then("the dispatch result should reflect success False")
def then_result_reflects_failure(context: dict[str, Any]) -> None:
    """Assert dispatch result success is False."""
    results: list[WebhookDispatchResult] = context["results"]
    assert len(results) == 1
    assert results[0].success is False


@then(parsers.parse("the endpoint should have been attempted {attempts:d} times"))
def then_check_attempts(context: dict[str, Any], attempts: int) -> None:
    """Assert dispatch attempts count."""
    results: list[WebhookDispatchResult] = context["results"]
    assert results[0].attempts == attempts


@given(
    parsers.parse('a WebhookRelayHub with secret "{secret}" and mock endpoint returning status 200')
)
def given_hub_nonblocking(context: dict[str, Any], secret: str) -> None:
    """Instantiate hub for nonblocking dispatch test."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"received": True})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    hub = WebhookRelayHub(
        endpoints=["https://async.target.org/webhook"],
        secret=secret,
        http_client=client,
    )
    context["hub"] = hub


@when(parsers.parse('an event "{event_type}" is dispatched non-blocking'))
def when_event_dispatched_nonblocking(context: dict[str, Any], event_type: str) -> None:
    """Dispatch event non-blocking."""
    hub: WebhookRelayHub = context["hub"]
    future = hub.dispatch_event_nonblocking((event_type, {"async": True}))
    context["future"] = future


@then("the background task completes successfully with status 200")
def then_background_task_completes(context: dict[str, Any]) -> None:
    """Assert background task future result."""
    future = context["future"]
    results = future.result(timeout=2.0)
    assert len(results) == 1
    assert results[0].success is True
    assert results[0].status_code == 200


@when("an event is generated and tampered with")
def when_event_tampered(context: dict[str, Any]) -> None:
    """Generate valid event and create a tampered copy."""
    hub: WebhookRelayHub = context["hub"]
    event = hub.create_event("sensitive_op", {"amount": 100})
    context["untampered_dict"] = event.to_dict()

    tampered_dict = event.to_dict()
    tampered_dict["payload"] = {"amount": 999999}
    context["tampered_dict"] = tampered_dict


@then("signature verification should fail for the tampered event")
def then_tampered_verification_fails(context: dict[str, Any]) -> None:
    """Assert tampered dict signature verification returns False."""
    secret: str = context["secret"]
    tampered_dict = context["tampered_dict"]
    assert verify_signature(tampered_dict, secret) is False


@then("signature verification should succeed for the untampered event")
def then_untampered_verification_succeeds(context: dict[str, Any]) -> None:
    """Assert untampered dict signature verification returns True."""
    secret: str = context["secret"]
    untampered_dict = context["untampered_dict"]
    assert verify_signature(untampered_dict, secret) is True


# --- BDD scenarios for additional code paths in WebhookRelayHub ---


@scenario(
    FEATURE_FILE,
    "Dispatching to a disabled webhook endpoint returns immediate failure",
)
def test_webhook_relay_hub_disabled_endpoint() -> None:
    """Test dispatching to a disabled endpoint returns immediate failure result."""


@scenario(
    FEATURE_FILE,
    "Non-retryable 404 response halts retry attempts immediately",
)
def test_webhook_relay_hub_non_retryable_status() -> None:
    """Test 404 status breaks retry loop immediately."""


@scenario(
    FEATURE_FILE,
    "Asynchronous webhook dispatch delivers events cleanly via dispatch_event_async",
)
def test_webhook_relay_hub_async_dispatch() -> None:
    """Test dispatch_event_async coroutine method."""


@scenario(
    FEATURE_FILE,
    "Signature verification returns False when signature key is missing",
)
def test_verify_signature_missing_signature() -> None:
    """Test verify_signature returns False if signature key is missing."""


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub context manager handles secret overrides, removals, and transport errors",
)
def test_webhook_relay_hub_additional_branches() -> None:
    """Test additional edge cases to achieve 100% test coverage."""


@scenario(
    FEATURE_FILE,
    "Non-blocking webhook dispatch invokes completion callback on success",
)
def test_webhook_relay_hub_nonblocking_callback() -> None:
    """Test nonblocking dispatch callback execution."""


@scenario(
    FEATURE_FILE,
    "Non-blocking webhook dispatch handles callback exceptions gracefully",
)
def test_webhook_relay_hub_nonblocking_callback_exception() -> None:
    """Test nonblocking dispatch callback exception logging."""


@given("a WebhookRelayHub configured with a disabled endpoint")
def given_hub_with_disabled_endpoint(context: dict[str, Any]) -> None:
    endpoint = WebhookEndpoint(url="https://disabled.org/hook", enabled=False)
    context["hub"] = WebhookRelayHub(endpoints=[endpoint])


@when("dispatching a test event to the disabled endpoint")
def when_dispatching_to_disabled_endpoint(context: dict[str, Any]) -> None:
    hub: WebhookRelayHub = context["hub"]
    event = hub.create_event("test_event", {"foo": "bar"})
    context["results"] = hub.dispatch_event(event)


@then(parsers.parse('the dispatch result should fail with "{expected_err}"'))
def then_verify_disabled_dispatch_failure(context: dict[str, Any], expected_err: str) -> None:
    results = context["results"]
    assert len(results) == 1
    assert results[0].success is False
    assert results[0].error == expected_err


@given("a WebhookRelayHub targeting a mock endpoint returning HTTP 404 with max_retries 5")
def given_hub_with_404_endpoint(context: dict[str, Any]) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="Not Found")

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    policy = RetryPolicy(max_retries=5, backoff_factor=0.01)
    context["hub"] = WebhookRelayHub(
        endpoints=["https://notfound.org/hook"],
        retry_policy=policy,
        http_client=client,
    )


@when("dispatching an event that receives HTTP 404")
def when_dispatching_404_event(context: dict[str, Any]) -> None:
    context["results"] = context["hub"].dispatch_event(("test_404", {}))


@then("the dispatch should fail after 1 attempt with status_code 404")
def then_verify_404_non_retryable(context: dict[str, Any]) -> None:
    results = context["results"]
    assert len(results) == 1
    assert results[0].success is False
    assert results[0].attempts == 1
    assert results[0].status_code == 404


@given("a WebhookRelayHub with an async mock transport returning HTTP 200")
def given_hub_with_async_200(context: dict[str, Any]) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    context["hub"] = WebhookRelayHub(
        endpoints=["https://async-coro.org/hook"],
        http_client=client,
    )


@when("dispatching an event asynchronously via dispatch_event_async")
def when_dispatching_async(context: dict[str, Any]) -> None:
    hub: WebhookRelayHub = context["hub"]

    async def _run() -> list[WebhookDispatchResult]:
        return await hub.dispatch_event_async(("async_test", {"x": 1}))

    context["results"] = asyncio.run(_run())
    hub.close()


@then("the async dispatch result should succeed")
def then_verify_async_dispatch(context: dict[str, Any]) -> None:
    results = context["results"]
    assert len(results) == 1
    assert results[0].success is True


@given("an unsigned webhook payload dictionary missing the signature field")
def given_unsigned_payload(context: dict[str, Any]) -> None:
    context["unsigned_data"] = {"event_type": "foo", "payload": {}}


@when(parsers.parse('verifying the signature with secret "{secret}"'))
def when_verifying_missing_signature(context: dict[str, Any], secret: str) -> None:
    context["verified"] = verify_signature(context["unsigned_data"], secret)


@then("verify_signature should return False")
def then_verify_signature_false(context: dict[str, Any]) -> None:
    assert context["verified"] is False


@given(parsers.parse('a WebhookRelayHub used as a context manager with secret "{cm_secret}"'))
def given_hub_context_manager_secret(context: dict[str, Any], cm_secret: str) -> None:
    context["cm_secret"] = cm_secret


@when(
    "adding an endpoint with secret override, removing a missing URL, "
    "dispatching to mixed targets, and hitting a DNS error"
)
def when_exercising_additional_hub_branches(context: dict[str, Any]) -> None:
    with WebhookRelayHub(secret=context["cm_secret"]) as hub:
        ep = WebhookEndpoint(url="https://ep-obj.org/hook")
        hub.add_endpoint(ep, secret="override_secret")  # nosec B106 # noqa: S106 # pragma: allowlist secret
        context["ep_secret"] = ep.secret
        context["remove_missing"] = hub.remove_endpoint("https://nonexistent.org")
        context["mixed_results"] = hub.dispatch_event(
            ("evt", {}),
            target_urls=["https://ep-obj.org/hook", "https://unregistered.org/hook"],
        )

    hub_err = WebhookRelayHub(
        endpoints=["https://invalid-host-name-12345.org/hook"],
        retry_policy=RetryPolicy(max_retries=1, backoff_factor=0.0),
    )
    context["err_results"] = hub_err.dispatch_event(("err_evt", {}))
    hub_err.close()


@then(
    "endpoint secret overrides, removal booleans, mixed dispatch counts, "
    "and transport error capture should behave accurately"
)
def then_verify_additional_hub_branches(context: dict[str, Any]) -> None:
    assert context["ep_secret"] == "override_secret"  # noqa: S105 # pragma: allowlist secret
    assert context["remove_missing"] is False
    assert len(context["mixed_results"]) == 2
    res_err = context["err_results"]
    assert res_err[0].success is False
    assert res_err[0].error is not None


@given("a WebhookRelayHub with an HTTP 200 mock endpoint and a completion callback")
def given_hub_with_nonblocking_callback(context: dict[str, Any]) -> None:
    callback_called = {"flag": False}

    def _cb(_results: list[WebhookDispatchResult]) -> None:
        callback_called["flag"] = True

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    context["hub"] = WebhookRelayHub(endpoints=["https://cb.org/hook"], http_client=client)
    context["callback"] = _cb
    context["callback_called"] = callback_called


@when("dispatching an event non-blocking with the callback")
def when_dispatching_nonblocking_with_callback(context: dict[str, Any]) -> None:
    hub: WebhookRelayHub = context["hub"]
    future = hub.dispatch_event_nonblocking(("cb_evt", {}), callback=context["callback"])
    future.result(timeout=2.0)
    hub.close()


@then("the completion callback should execute once the future resolves")
def then_verify_nonblocking_callback_executed(context: dict[str, Any]) -> None:
    assert context["callback_called"]["flag"] is True


@given("a WebhookRelayHub with an HTTP 200 mock endpoint and a failing completion callback")
def given_hub_with_failing_nonblocking_callback(context: dict[str, Any]) -> None:
    def _failing_cb(_results: list[WebhookDispatchResult]) -> None:
        msg = "Callback failed"
        raise RuntimeError(msg)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    context["hub"] = WebhookRelayHub(endpoints=["https://cb.org/hook"], http_client=client)
    context["callback"] = _failing_cb


@when("dispatching an event non-blocking with the failing callback")
def when_dispatching_nonblocking_with_failing_callback(context: dict[str, Any]) -> None:
    hub: WebhookRelayHub = context["hub"]
    future = hub.dispatch_event_nonblocking(("cb_evt", {}), callback=context["callback"])
    context["future_result"] = future.result(timeout=2.0)
    hub.close()


@then("the future should resolve cleanly without crashing the caller")
def then_verify_nonblocking_failing_callback_resolved(context: dict[str, Any]) -> None:
    assert isinstance(context["future_result"], list)


scenarios(FEATURE_FILE)
