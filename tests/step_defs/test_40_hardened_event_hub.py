"""pytest-bdd step definitions and unit tests for 40_hardened_event_hub.feature."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub

scenarios("../features/40_hardened_event_hub.feature")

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


# --- Additional Unit Tests for HardenedEventHub ---


def test_hardened_event_hub_async_publish_and_auto_prune() -> None:
    """Test async publish prunes failing coroutine and queue subscribers."""

    async def run_test() -> None:
        hub = HardenedEventHub()
        received: list[PipelineEvent] = []

        async def healthy_async_sub(event: PipelineEvent) -> None:
            received.append(event)

        async def failing_async_sub(_event: PipelineEvent) -> None:
            raise RuntimeError(FAIL_MSG)

        queue: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=1)
        # Fill queue so next put_nowait raises QueueFull
        queue.put_nowait(PipelineEvent(event_type="dummy"))

        await hub.subscribe_async(healthy_async_sub)
        await hub.subscribe_async(failing_async_sub)
        await hub.subscribe_async(queue)

        assert hub.subscriber_count == 3

        event = PipelineEvent(event_type="test_async")
        await hub.publish(event)

        assert len(received) == 1
        assert received[0].event_type == "test_async"
        assert hub.subscriber_count == 1
        assert healthy_async_sub in hub._subscribers  # noqa: SLF001
        assert failing_async_sub not in hub._subscribers  # noqa: SLF001
        assert queue not in hub._subscribers  # noqa: SLF001

    asyncio.run(run_test())


def test_hardened_event_hub_async_subscribe_unsubscribe() -> None:
    """Test subscribe_async and unsubscribe_async concurrency methods."""

    async def run_test() -> None:
        hub = HardenedEventHub()

        def dummy_sub(_event: PipelineEvent) -> None:
            pass

        await hub.subscribe_async(dummy_sub)
        assert hub.subscriber_count == 1
        assert dummy_sub in hub._subscribers  # noqa: SLF001

        await hub.unsubscribe_async(dummy_sub)
        assert hub.subscriber_count == 0
        assert dummy_sub not in hub._subscribers  # noqa: SLF001

    asyncio.run(run_test())


def test_hardened_event_hub_stats_and_metrics() -> None:
    """Test get_stats returns correct active subscriber and event history counts."""
    hub = HardenedEventHub(max_history=50)

    def sub(_event: PipelineEvent) -> None:
        pass

    hub.subscribe(sub)
    hub.publish_event_sync(event_type="test_stats", payload={"key": "val"})

    stats = hub.get_stats()
    assert stats["subscriber_count"] == 1
    assert stats["history_count"] == 1
    assert stats["max_history"] == 50
