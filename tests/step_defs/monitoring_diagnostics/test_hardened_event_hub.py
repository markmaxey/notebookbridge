"""pytest-bdd step definitions and unit tests for 40_hardened_event_hub.feature."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub

FEATURE_FILE = "../../features/monitoring_diagnostics/hardened_event_hub.feature"

DISCONNECT_MSG = "WebSocket connection reset by peer"
FAIL_MSG = "Async subscriber failed"


@pytest.fixture
def context() -> Any:
    """Shared test context dictionary with cleanup hooks."""
    ctx: dict[str, Any] = {"_cleanup": []}
    try:
        yield ctx
    finally:
        for cleanup_fn in reversed(ctx["_cleanup"]):
            cleanup_fn()


@given("a HardenedEventHub instance with an active subscriber and a failing subscriber")
def given_hardened_event_hub(context: dict[str, Any]) -> None:
    """Instantiate a HardenedEventHub with functional and failing subscribers."""
    hub = HardenedEventHub()
    received_events: list[PipelineEvent] = []

    def functional_subscriber(event: PipelineEvent) -> None:
        received_events.append(event)

    def failing_subscriber(_event: PipelineEvent) -> None:
        raise ConnectionResetError(DISCONNECT_MSG)

    hub.subscribe(functional_subscriber)
    hub.subscribe(failing_subscriber)

    context["hub"] = hub
    context["functional_subscriber"] = functional_subscriber
    context["failing_subscriber"] = failing_subscriber
    context["received_events"] = received_events


@when("an event is broadcast to all subscribers")
def when_event_broadcast(context: dict[str, Any]) -> None:
    """Broadcast a pipeline event to all subscribers using publish_sync."""
    hub: HardenedEventHub = context["hub"]
    event = PipelineEvent(event_type="pipeline_heartbeat", payload={"status": "active"})
    context["event"] = event
    hub.publish_sync(event)


@then("the functional subscriber should receive the event")
def then_functional_subscriber_receives_event(context: dict[str, Any]) -> None:
    """Assert the functional subscriber received the broadcast event."""
    received_events: list[PipelineEvent] = context["received_events"]
    event: PipelineEvent = context["event"]
    assert len(received_events) == 1
    assert received_events[0].event_type == event.event_type
    assert received_events[0].payload == event.payload


@then("the failing subscriber should be automatically pruned without throwing uncaught exceptions")
def then_failing_subscriber_pruned(context: dict[str, Any]) -> None:
    """Assert the failing subscriber was automatically removed from hub subscribers."""
    hub: HardenedEventHub = context["hub"]
    failing_subscriber = context["failing_subscriber"]
    functional_subscriber = context["functional_subscriber"]

    assert failing_subscriber not in hub._subscribers  # noqa: SLF001
    assert functional_subscriber in hub._subscribers  # noqa: SLF001
    assert hub.subscriber_count == 1


@given("a HardenedEventHub with an async queue subscriber bound to a running event loop")
def given_hub_with_bound_async_queue(
    context: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Start an event loop on thread A and bind an asyncio.Queue subscriber to it."""
    hub = HardenedEventHub()
    loop = asyncio.new_event_loop()
    loop_ready = threading.Event()

    def run_loop() -> None:
        asyncio.set_event_loop(loop)
        loop.call_soon(loop_ready.set)
        loop.run_forever()

    loop_thread = threading.Thread(target=run_loop, daemon=True)
    loop_thread.start()
    assert loop_ready.wait(timeout=2.0)

    def cleanup() -> None:
        if loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        loop_thread.join(timeout=2.0)
        loop.close()

    context["_cleanup"].append(cleanup)

    async def create_and_subscribe() -> asyncio.Queue[PipelineEvent]:
        queue: asyncio.Queue[PipelineEvent] = asyncio.Queue()
        await hub.subscribe_async(queue)
        return queue

    queue = asyncio.run_coroutine_threadsafe(create_and_subscribe(), loop).result(timeout=2.0)
    consumer_future = asyncio.run_coroutine_threadsafe(
        asyncio.wait_for(queue.get(), timeout=2.0), loop
    )

    threadsafe_calls: list[tuple[Any, tuple[Any, ...]]] = []
    orig_call_soon_threadsafe = loop.call_soon_threadsafe

    def tracked_call_soon_threadsafe(callback: Any, *args: Any, **kwargs: Any) -> Any:
        threadsafe_calls.append((callback, args))
        return orig_call_soon_threadsafe(callback, *args, **kwargs)

    monkeypatch.setattr(loop, "call_soon_threadsafe", tracked_call_soon_threadsafe)

    context["hub"] = hub
    context["loop"] = loop
    context["queue"] = queue
    context["consumer_future"] = consumer_future
    context["threadsafe_calls"] = threadsafe_calls


@when(parsers.parse('a background worker thread calls publish_sync with event "{event_type}"'))
def when_worker_thread_publishes_sync(context: dict[str, Any], event_type: str) -> None:
    """Invoke publish_sync from a separate worker thread B."""
    hub: HardenedEventHub = context["hub"]
    event = PipelineEvent(event_type=event_type, payload={"source": "worker"})
    context["published_event"] = event

    def worker() -> None:
        hub.publish_sync(event)

    worker_thread = threading.Thread(target=worker, daemon=True)
    worker_thread.start()
    worker_thread.join(timeout=2.0)
    assert not worker_thread.is_alive()


@then(parsers.parse('the async queue subscriber should receive "{event_type}" on its event loop'))
def then_async_queue_receives_event_on_loop(context: dict[str, Any], event_type: str) -> None:
    """Verify the event arrived on the subscriber's loop via call_soon_threadsafe."""
    queue: asyncio.Queue[PipelineEvent] = context["queue"]
    consumer_future = context["consumer_future"]
    published_event: PipelineEvent = context["published_event"]
    threadsafe_calls: list[tuple[Any, tuple[Any, ...]]] = context["threadsafe_calls"]

    assert any(
        cb == queue.put_nowait and args == (published_event,) for cb, args in threadsafe_calls
    )
    received = consumer_future.result(timeout=2.0)
    assert received.event_type == event_type
    assert received.payload == {"source": "worker"}


# --- Additional BDD Scenarios for HardenedEventHub ---


@scenario(
    FEATURE_FILE,
    "Async publish prunes failing coroutine and full queue subscribers",
)
def test_hardened_event_hub_async_publish_and_auto_prune() -> None:
    """Test async publish prunes failing coroutine and queue subscribers."""


@scenario(
    FEATURE_FILE,
    "Async subscribe and unsubscribe manage subscriber lifecycle cleanly",
)
def test_hardened_event_hub_async_subscribe_unsubscribe() -> None:
    """Test subscribe_async and unsubscribe_async concurrency methods."""


@scenario(
    FEATURE_FILE,
    "Hub statistics report active subscribers, event history count, and max history limit",
)
def test_hardened_event_hub_stats_and_metrics() -> None:
    """Test get_stats returns correct active subscriber and event history counts."""


@given("a HardenedEventHub with healthy async, failing async, and full queue subscribers")
def given_hub_with_async_and_queue_subscribers(context: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    received: list[PipelineEvent] = []

    async def healthy_async_sub(event: PipelineEvent) -> None:
        received.append(event)

    async def failing_async_sub(_event: PipelineEvent) -> None:
        raise RuntimeError(FAIL_MSG)

    queue: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=1)
    queue.put_nowait(PipelineEvent(event_type="dummy"))

    async def setup_subs() -> None:
        await hub.subscribe_async(healthy_async_sub)
        await hub.subscribe_async(failing_async_sub)
        await hub.subscribe_async(queue)

    asyncio.run(setup_subs())
    assert hub.subscriber_count == 3

    context["hub"] = hub
    context["received"] = received
    context["healthy_async_sub"] = healthy_async_sub
    context["failing_async_sub"] = failing_async_sub
    context["queue"] = queue


@when("publishing an async event through HardenedEventHub")
def when_publishing_async_event(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    event = PipelineEvent(event_type="test_async")
    asyncio.run(hub.publish(event))


@then("only the healthy async subscriber should receive the event and remain subscribed")
def then_verify_healthy_async_sub_remains(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    received: list[PipelineEvent] = context["received"]
    healthy_async_sub = context["healthy_async_sub"]
    failing_async_sub = context["failing_async_sub"]
    queue = context["queue"]

    assert len(received) == 1
    assert received[0].event_type == "test_async"
    assert hub.subscriber_count == 1
    assert healthy_async_sub in hub._subscribers  # noqa: SLF001
    assert failing_async_sub not in hub._subscribers  # noqa: SLF001
    assert queue not in hub._subscribers  # noqa: SLF001


@given("a fresh HardenedEventHub instance for async subscription lifecycle")
def given_fresh_hub_for_async_lifecycle(context: dict[str, Any]) -> None:
    context["hub"] = HardenedEventHub()


@when("subscribing and unsubscribing a callback asynchronously")
def when_subscribing_and_unsubscribing_async(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]

    def dummy_sub(_event: PipelineEvent) -> None:
        pass

    async def run_lifecycle() -> tuple[int, bool, int, bool]:
        await hub.subscribe_async(dummy_sub)
        count_after_sub = hub.subscriber_count
        present_after_sub = dummy_sub in hub._subscribers  # noqa: SLF001

        await hub.unsubscribe_async(dummy_sub)
        count_after_unsub = hub.subscriber_count
        present_after_unsub = dummy_sub in hub._subscribers  # noqa: SLF001
        return count_after_sub, present_after_sub, count_after_unsub, present_after_unsub

    context["lifecycle"] = asyncio.run(run_lifecycle())


@then("the subscriber count should update from 1 to 0")
def then_verify_subscriber_count_lifecycle(context: dict[str, Any]) -> None:
    count_sub, present_sub, count_unsub, present_unsub = context["lifecycle"]
    assert count_sub == 1
    assert present_sub is True
    assert count_unsub == 0
    assert present_unsub is False


@given("a HardenedEventHub initialized with max_history 50 and an active subscriber")
def given_hub_with_max_history_50(context: dict[str, Any]) -> None:
    hub = HardenedEventHub(max_history=50)

    def sub(_event: PipelineEvent) -> None:
        pass

    hub.subscribe(sub)
    context["hub"] = hub


@when("publishing a synchronous stats event and querying get_stats")
def when_publishing_stats_event(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    hub.publish_event_sync(event_type="test_stats", payload={"key": "val"})
    context["stats"] = hub.get_stats()


@then("get_stats should report subscriber_count 1, history_count 1, and max_history 50")
def then_verify_hub_stats(context: dict[str, Any]) -> None:
    stats = context["stats"]
    assert stats["subscriber_count"] == 1
    assert stats["history_count"] == 1
    assert stats["max_history"] == 50


scenarios(FEATURE_FILE)
