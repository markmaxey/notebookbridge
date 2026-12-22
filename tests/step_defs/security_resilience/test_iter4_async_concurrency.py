"""BDD step definitions for iteration 4 async cancellation, timeout, and concurrency checks."""

from __future__ import annotations

import asyncio
import faulthandler
import gc
import json
import sys
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from pathlib import Path

from notebookbridge.gui.web_dashboard import RemoteIngestRequest, _run_ingest_job
from notebookbridge.services.event_hub import EventHub, PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.parallel_extractor import ParallelExtractor
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService

FEATURE_FILE = "../../features/security_resilience/iter4_async_concurrency.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "EventHub publish closes remaining coroutines when cancelled mid-dispatch",
)
def test_event_hub_closes_unawaited_coroutines_on_cancel() -> None:
    """Scenario: EventHub closes unawaited coroutines when publish is cancelled."""


@scenario(
    FEATURE_FILE,
    "HardenedEventHub prunes failing subscribers even when publish is cancelled",
)
def test_hardened_event_hub_prunes_on_cancel() -> None:
    """Scenario: HardenedEventHub prunes failing subscribers even on cancellation."""


@scenario(
    FEATURE_FILE,
    "HardenedEventHub publish handles cross-loop queue subscribers via call_soon_threadsafe",
)
def test_hardened_event_hub_cross_loop_publish() -> None:
    """Scenario: HardenedEventHub publish routes cross-loop queue puts safely."""


@scenario(
    FEATURE_FILE,
    "HardenedEventHub cross-loop delivery to a full queue prunes without loop exception",
)
def test_hardened_event_hub_cross_loop_full_queue() -> None:
    """Scenario: Cross-loop full bounded queue is pruned without unhandled loop exception."""


@scenario(
    FEATURE_FILE,
    "PayloadCache stays free of TOCTOU errors under concurrent thread stress",
)
def test_payload_cache_concurrent_thread_stress() -> None:
    """Scenario: PayloadCache has no TOCTOU KeyError under concurrent stress."""


@scenario(
    FEATURE_FILE,
    "ParallelExtractor fetch_urls_async closes owned HTTP client on cancellation",
)
def test_parallel_extractor_closes_client_on_cancel() -> None:
    """Scenario: fetch_urls_async closes owned AsyncClient on cancellation."""


@scenario(
    FEATURE_FILE,
    "ParallelExtractor fetch_urls_async handles zero and negative crawl delays",
)
def test_parallel_extractor_zero_negative_crawl_delays() -> None:
    """Scenario: fetch_urls_async handles zero and negative crawl delays."""


@scenario(
    FEATURE_FILE,
    "WebDashboard ingest job propagates CancelledError without emitting pipeline_error",
)
def test_web_dashboard_ingest_propagates_cancel() -> None:
    """Scenario: _run_ingest_job propagates CancelledError without pipeline_error."""


@scenario(
    FEATURE_FILE,
    "WebDashboard ingest job does not block the event loop during executor execution",
)
def test_web_dashboard_ingest_non_blocking() -> None:
    """Scenario: _run_ingest_job runs executor off the event loop thread."""


@scenario(
    FEATURE_FILE,
    "SyncLedgerService preserves all entries under concurrent multi-threaded commits",
)
def test_sync_ledger_concurrent_commits() -> None:
    """Scenario: SyncLedgerService preserves all concurrent commits and audit lines."""


# --- Scenario 1: EventHub coroutine leak on cancel ---


@given("an EventHub with two async subscribers where the first blocks until cancelled")
def given_event_hub_two_async_subs(context: dict[str, Any]) -> None:
    hub = EventHub()
    context["hub"] = hub
    context["second_ran"] = False


@when("publish is cancelled while awaiting the first subscriber")
def when_event_hub_publish_cancelled(context: dict[str, Any]) -> None:
    hub: EventHub = context["hub"]
    unawaited_warnings: list[warnings.WarningMessage] = []

    async def _run() -> None:
        started = asyncio.Event()
        never_set = asyncio.Event()

        async def _blocking_sub(_event: PipelineEvent) -> None:
            started.set()
            await never_set.wait()

        async def _second_sub(_event: PipelineEvent) -> None:
            context["second_ran"] = True

        hub.subscribe(_blocking_sub)
        hub.subscribe(_second_sub)

        coro1 = _blocking_sub(PipelineEvent(event_type="cancel_test"))
        coro2 = _second_sub(PipelineEvent(event_type="cancel_test"))
        context["coro2"] = coro2

        with patch.object(
            hub,
            "_dispatch_to_subscribers",
            return_value=[coro1, coro2],
        ):
            task = asyncio.create_task(hub.publish(PipelineEvent(event_type="cancel_test")))
            await started.wait()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                context["cancelled"] = True

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        asyncio.run(_run())
        gc.collect()
        unawaited_warnings = [w for w in caught if "was never awaited" in str(w.message)]

    context["unawaited_warnings"] = unawaited_warnings


@then("CancelledError is propagated to the caller")
def then_cancelled_propagated(context: dict[str, Any]) -> None:
    assert context.get("cancelled") is True


@then("the unawaited second subscriber coroutine is closed without RuntimeWarning")
def then_second_coro_closed(context: dict[str, Any]) -> None:
    coro2 = context["coro2"]
    assert coro2.cr_frame is None, "Second subscriber coroutine was left unclosed"
    assert context["unawaited_warnings"] == []


# --- Scenario 2: HardenedEventHub pruning on cancel ---


@given("a HardenedEventHub with a failing sync subscriber and a blocking async subscriber")
def given_hardened_hub_failing_and_blocking(context: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    context["hub"] = hub

    def _failing(_event: PipelineEvent) -> None:
        msg = "boom"
        raise RuntimeError(msg)

    context["failing_sub"] = _failing


@when("publish is cancelled while awaiting the blocking subscriber")
def when_hardened_publish_cancelled(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    failing_sub = context["failing_sub"]

    async def _run() -> None:
        started = asyncio.Event()
        never_set = asyncio.Event()

        async def _blocking(_event: PipelineEvent) -> None:
            started.set()
            await never_set.wait()

        # Put failing_sub before _blocking in deterministic snapshot order
        hub.subscribe(failing_sub)
        hub.subscribe(_blocking)

        orig_list = [failing_sub, _blocking]
        with patch.object(hub, "_subscribers", new=set(orig_list)):
            # Patch record + snapshot? Better: force ordering by subclassing publish snapshot
            pass

        # Use a real hub with _subscribers ordered via a thin list-like wrapper
        class _OrderedSet(set[Any]):
            def __init__(self, items: list[Any]) -> None:
                super().__init__(items)
                self._items = list(items)

            def __iter__(self) -> Any:
                return iter(self._items)

            def discard(self, element: Any) -> None:
                super().discard(element)
                if element in self._items:
                    self._items.remove(element)

        hub._subscribers = _OrderedSet([failing_sub, _blocking])  # noqa: SLF001
        task = asyncio.create_task(hub.publish(PipelineEvent(event_type="cancel_prune")))
        await started.wait()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            context["cancelled"] = True

    asyncio.run(_run())


@then("the failing subscriber has been pruned from the hub")
def then_failing_sub_pruned(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    failing_sub = context["failing_sub"]
    assert failing_sub not in hub._subscribers  # noqa: SLF001


# --- Scenario 3: HardenedEventHub cross-loop publish ---


@given("a HardenedEventHub with an asyncio Queue subscribed on a background event loop")
def given_hardened_hub_cross_loop_queue(context: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    ready = threading.Event()
    stop = threading.Event()
    loop_holder: dict[str, Any] = {}

    def _bg_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        queue: asyncio.Queue[PipelineEvent] = asyncio.Queue()
        loop_holder["loop"] = loop
        loop_holder["queue"] = queue
        loop_holder["exceptions"] = []

        def _handler(_loop: asyncio.AbstractEventLoop, ctx: dict[str, Any]) -> None:
            loop_holder["exceptions"].append(ctx)

        loop.set_exception_handler(_handler)

        async def _wait_stop() -> None:
            hub.subscribe(queue)
            ready.set()
            await asyncio.to_thread(stop.wait, 5.0)

        loop.run_until_complete(_wait_stop())
        loop.close()

    thread = threading.Thread(target=_bg_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=5.0)

    context["hub"] = hub
    context["bg_thread"] = thread
    context["bg_stop"] = stop
    context["bg_holder"] = loop_holder


@when("publish is called from a different event loop")
def when_publish_from_different_loop(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    holder = context["bg_holder"]
    queue: asyncio.Queue[PipelineEvent] = holder["queue"]
    bg_loop: asyncio.AbstractEventLoop = holder["loop"]

    async def _publish_other_loop() -> None:
        with patch.object(
            bg_loop, "call_soon_threadsafe", wraps=bg_loop.call_soon_threadsafe
        ) as spy:
            await hub.publish(PipelineEvent(event_type="cross_loop", payload={"k": "v"}))
            context["used_call_soon_threadsafe"] = spy.called

    asyncio.run(_publish_other_loop())

    fut = asyncio.run_coroutine_threadsafe(asyncio.wait_for(queue.get(), timeout=2.0), bg_loop)
    try:
        context["received"] = fut.result(timeout=3.0)
    finally:
        context["bg_stop"].set()
        context["bg_thread"].join(timeout=5.0)


@then("the event is delivered to the background queue via call_soon_threadsafe")
def then_event_delivered_cross_loop(context: dict[str, Any]) -> None:
    event: PipelineEvent = context["received"]
    assert context.get("used_call_soon_threadsafe") is True
    assert event.event_type == "cross_loop"
    assert event.payload == {"k": "v"}
    assert context["bg_holder"]["exceptions"] == []


# --- Scenario 4: HardenedEventHub cross-loop full queue ---


@given("a HardenedEventHub with a full bounded asyncio Queue on a background event loop")
def given_hardened_hub_full_bg_queue(context: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    ready = threading.Event()
    stop = threading.Event()
    loop_holder: dict[str, Any] = {"exceptions": []}

    def _bg_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        queue: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=1)
        queue.put_nowait(PipelineEvent(event_type="filler"))
        loop_holder["loop"] = loop
        loop_holder["queue"] = queue

        def _handler(_loop: asyncio.AbstractEventLoop, ctx: dict[str, Any]) -> None:
            loop_holder["exceptions"].append(ctx)

        loop.set_exception_handler(_handler)

        async def _wait_stop() -> None:
            hub.subscribe(queue)
            ready.set()
            await asyncio.to_thread(stop.wait, 5.0)

        loop.run_until_complete(_wait_stop())
        loop.close()

    thread = threading.Thread(target=_bg_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=5.0)

    context["hub"] = hub
    context["bg_thread"] = thread
    context["bg_stop"] = stop
    context["bg_holder"] = loop_holder


@when("publish_sync is called from the main thread")
def when_publish_sync_from_main_thread(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    bg_loop: asyncio.AbstractEventLoop = context["bg_holder"]["loop"]

    hub.publish_sync(PipelineEvent(event_type="overflow"))

    # Flush scheduled callbacks on bg_loop deterministically
    async def _noop() -> None:
        await asyncio.sleep(0)

    asyncio.run_coroutine_threadsafe(_noop(), bg_loop).result(timeout=3.0)
    context["bg_stop"].set()
    context["bg_thread"].join(timeout=5.0)


@then("the background loop records no unhandled QueueFull exception")
def then_no_unhandled_queue_full(context: dict[str, Any]) -> None:
    exceptions = context["bg_holder"]["exceptions"]
    assert exceptions == [], f"Unexpected loop exceptions: {exceptions}"


@then("the full queue subscriber is pruned from the hub")
def then_full_queue_pruned(context: dict[str, Any]) -> None:
    hub: HardenedEventHub = context["hub"]
    queue = context["bg_holder"]["queue"]
    assert queue not in hub._subscribers  # noqa: SLF001


# --- Scenario 5: PayloadCache concurrent stress ---


@given("a PayloadCache in a temporary directory")
def given_payload_cache(context: dict[str, Any], tmp_path: Path) -> None:
    context["cache"] = PayloadCache(cache_dir=tmp_path / "payload_cache")


@when("multiple threads concurrently set, get, invalidate, and clear entries")
def when_payload_cache_stress(context: dict[str, Any]) -> None:
    cache: PayloadCache = context["cache"]
    errors: list[BaseException] = []
    barrier = threading.Barrier(8)

    def _worker(worker_id: int) -> None:
        try:
            barrier.wait(timeout=5.0)
            for i in range(60):
                key_content = f"doc-content-{i % 4}"
                doc_id = f"doc-{i % 4}"
                cache.set(key_content, {"w": worker_id, "i": i}, doc_id=doc_id)
                cache.get(key_content)
                if i % 3 == 0:
                    cache.invalidate(key_content)
                if i % 7 == 0:
                    cache.invalidate_doc(doc_id)
                if i % 15 == 0:
                    cache.clear()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_worker, wid) for wid in range(8)]
        for f in futs:
            f.result(timeout=15.0)

    context["cache_errors"] = errors


@then("no KeyError or unexpected exception is raised")
def then_no_cache_errors(context: dict[str, Any]) -> None:
    assert context["cache_errors"] == [], f"Concurrent errors: {context['cache_errors']}"


@then("the cache remains usable after the concurrent burst")
def then_cache_usable(context: dict[str, Any]) -> None:
    cache: PayloadCache = context["cache"]
    cache.set("final-content", {"ok": True}, doc_id="final-doc")
    res = cache.get("final-content")
    assert res.hit is True
    assert res.cached_result == {"ok": True}


# --- Scenario 6: ParallelExtractor closes owned client on cancel ---


@given("a ParallelExtractor with a fake AsyncClient whose get blocks until cancelled")
def given_extractor_blocking_client(context: dict[str, Any]) -> None:
    context["extractor"] = ParallelExtractor(max_workers=2, use_process_pool=False)
    context["closed"] = False


@when("fetch_urls_async is cancelled while awaiting the request")
def when_extractor_cancelled(context: dict[str, Any]) -> None:
    extractor: ParallelExtractor = context["extractor"]

    async def _run() -> None:
        started = asyncio.Event()
        never_set = asyncio.Event()

        class _FakeClient:
            async def get(self, _url: str) -> Any:
                started.set()
                await never_set.wait()

            async def aclose(self) -> None:
                context["closed"] = True

        with patch("notebookbridge.services.parallel_extractor.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value = _FakeClient()
            task = asyncio.create_task(extractor.fetch_urls_async(["https://example.com/a"]))
            await started.wait()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                context["cancelled"] = True

    asyncio.run(_run())


@then("the owned AsyncClient aclose method was called")
def then_client_closed(context: dict[str, Any]) -> None:
    assert context["closed"] is True


# --- Scenario 7: ParallelExtractor zero and negative crawl delays ---


@given("a ParallelExtractor with a fake AsyncClient returning immediate responses")
def given_extractor_immediate_client(context: dict[str, Any]) -> None:
    context["extractor"] = ParallelExtractor(max_workers=2, use_process_pool=False)


@when("fetch_urls_async runs with zero and negative crawl delays")
def when_extractor_zero_neg_delays(context: dict[str, Any]) -> None:
    extractor: ParallelExtractor = context["extractor"]

    class _ImmediateTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=f"ok:{request.url.path}")

    async def _run() -> Any:
        async with httpx.AsyncClient(transport=_ImmediateTransport()) as client:
            return await extractor.fetch_urls_async(
                [
                    "https://zero.example/1",
                    "https://zero.example/2",
                    "https://neg.example/1",
                    "https://neg.example/2",
                ],
                crawl_delays={"zero.example": 0.0, "neg.example": -5.0},
                http_client=client,
            )

    context["extract_result"] = asyncio.run(_run())


@then("all URLs succeed without hanging or raising")
def then_all_urls_succeed(context: dict[str, Any]) -> None:
    res = context["extract_result"]
    assert res.success_count == 4
    assert res.failure_count == 0


# --- Scenario 8: WebDashboard _run_ingest_job cancellation ---


@given("a WebDashboard EventHub and a blocking ingest executor")
def given_dashboard_blocking_executor(context: dict[str, Any]) -> None:
    context["hub"] = EventHub()
    context["release"] = threading.Event()
    context["started"] = threading.Event()


@when("_run_ingest_job is cancelled while the executor is running")
def when_ingest_job_cancelled(context: dict[str, Any]) -> None:
    hub: EventHub = context["hub"]
    started: threading.Event = context["started"]
    release: threading.Event = context["release"]

    def _executor(_req: RemoteIngestRequest) -> dict[str, Any]:
        started.set()
        release.wait(timeout=5.0)
        return {"status": "completed", "bundles_count": 1}

    req = RemoteIngestRequest(target_backend="local_rag")

    async def _run() -> None:
        task = asyncio.create_task(_run_ingest_job(req, hub, _executor))
        await asyncio.to_thread(started.wait, 5.0)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            context["cancelled"] = True
        finally:
            release.set()

    asyncio.run(_run())


@then("no pipeline_error event is recorded in the EventHub")
def then_no_pipeline_error_event(context: dict[str, Any]) -> None:
    hub: EventHub = context["hub"]
    event_types = [e.event_type for e in hub.get_recent_events(limit=50)]
    assert "pipeline_error" not in event_types


# --- Scenario 9: WebDashboard _run_ingest_job non-blocking ---


@given("a WebDashboard EventHub and an executor that waits on a threading Event")
def given_dashboard_event_executor(context: dict[str, Any]) -> None:
    context["hub"] = EventHub()
    context["started"] = threading.Event()
    context["release"] = threading.Event()


@when("_run_ingest_job runs concurrently with an event loop heartbeat task")
def when_ingest_job_with_heartbeat(context: dict[str, Any]) -> None:
    hub: EventHub = context["hub"]
    started: threading.Event = context["started"]
    release: threading.Event = context["release"]

    def _executor(_req: RemoteIngestRequest) -> dict[str, Any]:
        started.set()
        release.wait(timeout=5.0)
        return {"status": "completed", "bundles_count": 1}

    req = RemoteIngestRequest(target_backend="local_rag")

    async def _run() -> None:
        ingest_task = asyncio.create_task(_run_ingest_job(req, hub, _executor))
        await asyncio.to_thread(started.wait, 5.0)
        context["heartbeat_saw_blocked"] = not ingest_task.done()
        release.set()
        context["ingest_result"] = await ingest_task

    asyncio.run(_run())


@then("the heartbeat task completes while the executor is still blocked")
def then_heartbeat_completed_while_blocked(context: dict[str, Any]) -> None:
    assert context["heartbeat_saw_blocked"] is True
    assert context["ingest_result"]["status"] == "completed"


# --- Scenario 10: SyncLedgerService concurrent commits ---


@given("a SyncLedgerService in a temporary directory")
def given_sync_ledger(context: dict[str, Any], tmp_path: Path) -> None:
    context["ledger_service"] = SyncLedgerService(tmp_path / "state")


@when("multiple threads concurrently call commit_export_mapping with distinct entries")
def when_sync_ledger_concurrent_commits(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    workers = 8
    total = 32
    barrier = threading.Barrier(workers)

    def _run_worker(worker_id: int) -> None:
        barrier.wait(timeout=15.0)
        for idx in range(worker_id, total, workers):
            entry = SyncLedgerEntry(
                source_id=f"src-{idx}",
                part_index=0,
                title=f"Doc {idx}",
                content_hash=f"hash-{idx}",
                logical_hash=f"hash-{idx}",
                target_type="notebooklm",
                notebook_slug="nb-stress",
                target_destination_id="nb-stress",
                target_destination_name="nb-stress",
            )
            service.commit_export_mapping(
                notebook_slug="nb-stress",
                target_type="notebooklm",
                entries=[entry],
                txn_id=f"txn-{idx}",
            )

    faulthandler.dump_traceback_later(20.0, repeat=False, file=sys.stderr)
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_run_worker, w) for w in range(workers)]
            for f in futs:
                f.result(timeout=180.0)
    finally:
        faulthandler.cancel_dump_traceback_later()

    context["expected_total"] = total


@then("all committed entries are present in the reloaded ledger")
def then_all_ledger_entries_present(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    reloaded = service.load_ledger()
    source_ids = {e.source_id for e in reloaded.entries.values()}
    expected = {f"src-{i}" for i in range(context["expected_total"])}
    assert source_ids == expected


@then("the audit log contains one valid JSON line per committed entry")
def then_audit_log_complete(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    lines = [
        line for line in service.audit_file.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    assert len(lines) == context["expected_total"]
    txn_ids = {json.loads(line)["txn_id"] for line in lines}
    assert txn_ids == {f"txn-{i}" for i in range(context["expected_total"])}
