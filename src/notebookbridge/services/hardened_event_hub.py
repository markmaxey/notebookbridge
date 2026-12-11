"""Hardened event hub service with subscriber protection, lock concurrency, and auto-pruning."""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import TYPE_CHECKING, Any

from notebookbridge.services.event_hub import EventHub, PipelineEvent

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class HardenedEventHub(EventHub):
    """EventHub with concurrency lock protection and automatic failing subscriber pruning."""

    def __init__(self, max_history: int = 100) -> None:
        super().__init__(max_history=max_history)
        self._lock = asyncio.Lock()

    def subscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Register a subscriber listener (async queue or sync/async callback)."""
        self._subscribers.add(listener)

    def unsubscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Unregister a subscriber listener."""
        self._subscribers.discard(listener)

    async def subscribe_async(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Register a subscriber listener under async lock."""
        async with self._lock:
            self._subscribers.add(listener)

    async def unsubscribe_async(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Unregister a subscriber listener under async lock."""
        async with self._lock:
            self._subscribers.discard(listener)

    @property
    def subscriber_count(self) -> int:
        """Return total number of active subscribers."""
        return len(self._subscribers)

    def get_stats(self) -> dict[str, Any]:
        """Return metrics and active subscriber statistics."""
        return {
            "subscriber_count": self.subscriber_count,
            "history_count": len(self._recent_events),
            "max_history": self.max_history,
        }

    async def publish(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent asynchronously to all active subscribers with error isolation."""
        async with self._lock:
            self._record_event(event)
            subscribers = list(self._subscribers)

        failing_subscribers: list[
            Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
        ] = []

        for listener in subscribers:
            try:
                if isinstance(listener, asyncio.Queue):
                    listener.put_nowait(event)
                elif inspect.iscoroutinefunction(listener):
                    await listener(event)
                elif callable(listener):
                    res = listener(event)
                    if inspect.isawaitable(res):
                        await res
            except Exception as exc:  # noqa: BLE001
                logger.warning("Subscriber execution failed (%s); pruning subscriber.", exc)
                failing_subscribers.append(listener)

        if failing_subscribers:
            async with self._lock:
                for failing in failing_subscribers:
                    self._subscribers.discard(failing)

    def publish_sync(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent synchronously to all subscribers with error isolation."""
        self._record_event(event)
        subscribers = list(self._subscribers)
        failing_subscribers: list[
            Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
        ] = []

        for listener in subscribers:
            try:
                if isinstance(listener, asyncio.Queue):
                    listener.put_nowait(event)
                elif inspect.iscoroutinefunction(listener) or callable(listener):
                    listener(event)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Subscriber sync execution failed (%s); pruning subscriber.", exc)
                failing_subscribers.append(listener)

        for failing in failing_subscribers:
            self._subscribers.discard(failing)
