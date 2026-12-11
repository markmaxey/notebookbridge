"""pytest-bdd step definitions and unit tests for 40_hardened_event_hub.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub

scenarios("../features/40_hardened_event_hub.feature")

DISCONNECT_MSG = "WebSocket connection reset by peer"
FAIL_MSG = "Async subscriber failed"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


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
