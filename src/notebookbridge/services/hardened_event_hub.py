"""Hardened event hub service with subscriber protection, lock concurrency, and auto-pruning."""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
from contextlib import suppress
from typing import TYPE_CHECKING, Any

from notebookbridge.services.event_hub import EventHub, PipelineEvent

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9_\-\.~+/=]{4,}"), "Bearer [REDACTED]"),
    (re.compile(r"(https?://)[^/@\s]+:[^/@\s]+@"), r"\1[REDACTED_CRED]@"),
    (
        re.compile(
            r"(?i)\b([A-Za-z0-9_-]*(?:api[_-]?key|token|secret|password|auth[_-]?header))\b"
            r"(\s*[:=]\s*)(['\"]?)[^'\"\s&;]{4,}\3"
        ),
        r"\1\2[REDACTED]",
    ),
)


def _scrub_secrets(text: str) -> str:
    """Redact credentials, Bearer tokens, and secret key-value pairs from log messages."""
    scrubbed = text
    for pattern, replacement in _SECRET_PATTERNS:
        scrubbed = pattern.sub(replacement, scrubbed)
    return scrubbed


class HardenedEventHub(EventHub):
    """EventHub with concurrency lock protection and automatic failing subscriber pruning."""

    def __init__(self, max_history: int = 100) -> None:
        super().__init__(max_history=max_history)
        self._lock = asyncio.Lock()
        self._queue_loops: dict[asyncio.Queue[PipelineEvent], asyncio.AbstractEventLoop] = {}

    def _record_queue_loop(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Record the active event loop for an asyncio.Queue subscriber if available."""
        if isinstance(listener, asyncio.Queue):
            with suppress(RuntimeError):
                self._queue_loops[listener] = asyncio.get_running_loop()

    def subscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Register a subscriber listener (async queue or sync/async callback)."""
        with self._sync_lock:
            self._subscribers.add(listener)
            self._record_queue_loop(listener)

    def unsubscribe(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Unregister a subscriber listener."""
        with self._sync_lock:
            self._subscribers.discard(listener)
            if isinstance(listener, asyncio.Queue):
                self._queue_loops.pop(listener, None)

    async def subscribe_async(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Register a subscriber listener under async lock."""
        async with self._lock:
            with self._sync_lock:
                self._subscribers.add(listener)
                self._record_queue_loop(listener)

    async def unsubscribe_async(
        self, listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
    ) -> None:
        """Unregister a subscriber listener under async lock."""
        async with self._lock:
            with self._sync_lock:
                self._subscribers.discard(listener)
                if isinstance(listener, asyncio.Queue):
                    self._queue_loops.pop(listener, None)

    @property
    def subscriber_count(self) -> int:
        """Return total number of active subscribers."""
        with self._sync_lock:
            return len(self._subscribers)

    def get_stats(self) -> dict[str, Any]:
        """Return metrics and active subscriber statistics."""
        with self._sync_lock:
            return {
                "subscriber_count": len(self._subscribers),
                "history_count": len(self._recent_events),
                "max_history": self.max_history,
            }

    def _prune_subscribers(
        self,
        failing_subscribers: list[Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]],
    ) -> None:
        """Remove failing subscribers and their loop bindings under sync lock."""
        if not failing_subscribers:
            return
        with self._sync_lock:
            for failing in failing_subscribers:
                self._subscribers.discard(failing)
                if isinstance(failing, asyncio.Queue):
                    self._queue_loops.pop(failing, None)

    async def publish(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent asynchronously to all active subscribers with error isolation."""
        async with self._lock:
            self._record_event(event)
            with self._sync_lock:
                subscribers = list(self._subscribers)

        failing_subscribers: list[
            Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
        ] = []

        try:
            current_loop: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        try:
            for listener in subscribers:
                try:
                    if isinstance(listener, asyncio.Queue):
                        self._enqueue_sync_event(listener, event, current_loop)
                    elif inspect.iscoroutinefunction(listener):
                        await listener(event)
                    elif callable(listener):
                        res = listener(event)
                        if inspect.isawaitable(res):
                            await res
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Subscriber execution failed (%s); pruning subscriber.",
                        _scrub_secrets(str(exc)),
                    )
                    failing_subscribers.append(listener)
        finally:
            self._prune_subscribers(failing_subscribers)

    def _safe_cross_loop_put(
        self,
        listener: asyncio.Queue[PipelineEvent],
        event: PipelineEvent,
    ) -> None:
        """Put an event on a target-loop queue, pruning it if full."""
        try:
            listener.put_nowait(event)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Cross-loop subscriber queue failed (%s); pruning subscriber.",
                _scrub_secrets(str(exc)),
            )
            self._prune_subscribers([listener])

    def _enqueue_sync_event(
        self,
        listener: asyncio.Queue[PipelineEvent],
        event: PipelineEvent,
        current_loop: asyncio.AbstractEventLoop | None,
    ) -> None:
        with self._sync_lock:
            if listener not in self._subscribers:
                return
            target_loop = self._queue_loops.get(listener)
        if target_loop is not None and target_loop.is_running() and target_loop is not current_loop:
            if listener.maxsize > 0:
                target_loop.call_soon_threadsafe(self._safe_cross_loop_put, listener, event)
            else:
                target_loop.call_soon_threadsafe(listener.put_nowait, event)
        else:
            listener.put_nowait(event)

    def publish_sync(self, event: PipelineEvent) -> None:
        """Publish a PipelineEvent synchronously to all subscribers with error isolation."""
        self._record_event(event)
        with self._sync_lock:
            subscribers = list(self._subscribers)
        failing_subscribers: list[
            Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]
        ] = []

        try:
            current_loop: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        for listener in subscribers:
            try:
                if isinstance(listener, asyncio.Queue):
                    self._enqueue_sync_event(listener, event, current_loop)
                elif inspect.iscoroutinefunction(listener):
                    continue
                elif callable(listener):
                    listener(event)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Subscriber sync execution failed (%s); pruning subscriber.",
                    _scrub_secrets(str(exc)),
                )
                failing_subscribers.append(listener)

        if failing_subscribers:
            with self._sync_lock:
                for failing in failing_subscribers:
                    self._subscribers.discard(failing)
                    if isinstance(failing, asyncio.Queue):
                        self._queue_loops.pop(failing, None)
