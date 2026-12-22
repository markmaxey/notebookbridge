"""Event Hub service for managing event publication and subscriber notifications."""

from __future__ import annotations

import asyncio
import inspect
import threading
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass
class PipelineEvent:
    """Dataclass representing a pipeline event."""

    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        """Convert PipelineEvent to a JSON-serializable dictionary."""
        return {
            "event_type": self.event_type,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }


class EventHub:
    """Central event hub service for managing subscribers and publishing pipeline events."""

    def __init__(self, max_history: int = 100) -> None:
        self.max_history = max_history
        self._subscribers: set[Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]] = (
            set()
        )
        self._recent_events: list[PipelineEvent] = []
        self._lock = asyncio.Lock()
        self._sync_lock = threading.RLock()

    @property
    def subscriber_count(self) -> int:
        """Return total number of active subscribers."""
        with self._sync_lock:
            return len(self._subscribers)

    def subscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Register a subscriber listener (async queue or sync/async callback)."""
        with self._sync_lock:
            self._subscribers.add(listener)

    def unsubscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Unregister a subscriber listener."""
        with self._sync_lock:
            self._subscribers.discard(listener)

    def _record_event(self, event: PipelineEvent) -> None:
        """Record event in history buffer."""
        with self._sync_lock:
            if self.max_history <= 0:
                self._recent_events.clear()
                return
            self._recent_events.append(event)
            if len(self._recent_events) > self.max_history:
                self._recent_events = self._recent_events[-self.max_history :]

    def _dispatch_to_subscribers(
        self, event: PipelineEvent, *, include_async: bool = True
    ) -> list[Any]:
        """Dispatch event to subscribers, returning awaitables for async callbacks."""
        awaitables: list[Any] = []
        with self._sync_lock:
            subscribers = list(self._subscribers)
        for listener in subscribers:
            with suppress(Exception):
                if isinstance(listener, asyncio.Queue):
                    listener.put_nowait(event)
                elif inspect.iscoroutinefunction(listener):
                    if include_async:
                        awaitables.append(listener(event))
                elif callable(listener):
                    res = listener(event)
                    if inspect.isawaitable(res):
                        if include_async:
                            awaitables.append(res)
                        elif inspect.iscoroutine(res):
                            res.close()
        return awaitables

    async def publish(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent asynchronously to all active subscribers."""
        async with self._lock:
            self._record_event(event)
        awaitables = self._dispatch_to_subscribers(event, include_async=True)
        next_index = 0
        try:
            for awaitable in awaitables:
                next_index += 1
                with suppress(Exception):
                    await awaitable
        finally:
            for remaining in awaitables[next_index:]:
                if inspect.iscoroutine(remaining):
                    remaining.close()

    def publish_sync(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent synchronously to all subscribers."""
        self._record_event(event)
        self._dispatch_to_subscribers(event, include_async=False)

    async def publish_event(
        self, event_type: str, payload: dict[str, Any] | None = None
    ) -> PipelineEvent:
        """Helper to construct and publish a PipelineEvent asynchronously."""
        event = PipelineEvent(event_type=event_type, payload=payload or {})
        await self.publish(event)
        return event

    def publish_event_sync(
        self, event_type: str, payload: dict[str, Any] | None = None
    ) -> PipelineEvent:
        """Helper to construct and publish a PipelineEvent synchronously."""
        event = PipelineEvent(event_type=event_type, payload=payload or {})
        self.publish_sync(event)
        return event

    def get_recent_events(self, limit: int = 50) -> list[PipelineEvent]:
        """Return up to limit recent events from history buffer in chronological order."""
        if limit <= 0:
            return []
        with self._sync_lock:
            return list(self._recent_events[-limit:])
