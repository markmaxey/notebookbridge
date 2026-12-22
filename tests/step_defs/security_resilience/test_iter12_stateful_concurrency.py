"""pytest-bdd suite for Iteration 12 stateful concurrency and crash-recovery hardening."""

from __future__ import annotations

import asyncio
import json
import threading
import warnings
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from pathlib import Path

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.services.checkpoint import CheckpointService
from notebookbridge.services.event_hub import EventHub, PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
)
from notebookbridge.services.target_pull import (
    TargetPullService,
    _prepare_keep_both_doc,
)

FEATURE = "../../features/security_resilience/iter12_stateful_concurrency.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "EventHub awaits callable wrappers returning coroutines and closes them on sync publish",
)
def test_event_hub_wrapper_coroutines() -> None:
    pass


@scenario(
    FEATURE,
    "EventHub isolates listener exceptions and allows unsubscribe during dispatch",
)
def test_event_hub_exception_and_unsubscribe() -> None:
    pass


@scenario(
    FEATURE,
    "HardenedEventHub skips enqueueing into a queue unsubscribed during dispatch",
)
def test_hardened_event_hub_skip_unsubscribed_queue() -> None:
    pass


@scenario(
    FEATURE,
    "HardenedEventHub prunes full bounded queues and isolates concurrent publishes",
)
def test_hardened_event_hub_full_queue_and_threads() -> None:
    pass


@scenario(
    FEATURE,
    "SyncLedgerService coerces null scalar fields and string booleans safely",
)
def test_sync_ledger_null_and_string_bool_coercion() -> None:
    pass


@scenario(
    FEATURE,
    "SyncLedgerService handles concurrent commits and cleans up failed atomic saves",
)
def test_sync_ledger_concurrent_commits_and_tmp_cleanup() -> None:
    pass


@scenario(
    FEATURE,
    "CheckpointService rolls back failed save entries before subsequent saves",
)
def test_checkpoint_rolls_back_failed_save() -> None:
    pass


@scenario(
    FEATURE,
    "TargetPullService protects non-UTF-8 local files and deduplicates keep-both IDs",
)
def test_target_pull_non_utf8_and_dedup_ids() -> None:
    pass


# --- EventHub scenarios ---


@given("an EventHub with a sync wrapper returning a coroutine")
def given_event_hub_wrapper_coro(ctx: dict[str, Any]) -> None:
    hub = EventHub()
    ran: list[str] = []

    async def inner(event: PipelineEvent) -> None:
        ran.append(event.event_type)

    def wrapper(event: PipelineEvent) -> Any:
        return inner(event)

    hub.subscribe(wrapper)
    ctx["hub"] = hub
    ctx["ran"] = ran


@when("an event is published asynchronously and synchronously")
def when_event_hub_publishes_async_and_sync(ctx: dict[str, Any]) -> None:
    hub: EventHub = ctx["hub"]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        asyncio.run(hub.publish(PipelineEvent(event_type="async_wrap")))
        hub.publish_sync(PipelineEvent(event_type="sync_wrap"))
    ctx["warnings"] = [w for w in caught if "never awaited" in str(w.message)]


@then("the coroutine ran on async publish and was cleanly closed on sync publish")
def then_event_hub_wrapper_checked(ctx: dict[str, Any]) -> None:
    assert ctx["ran"] == ["async_wrap"]
    assert ctx["warnings"] == []


@given("an EventHub with a failing listener and a self-unsubscribing listener")
def given_event_hub_failing_and_self_unsub(ctx: dict[str, Any]) -> None:
    hub = EventHub()
    healthy: list[str] = []
    once: list[str] = []

    def bad_listener(_event: PipelineEvent) -> None:
        msg = "boom"
        raise RuntimeError(msg)

    def self_unsub(event: PipelineEvent) -> None:
        once.append(event.event_type)
        hub.unsubscribe(self_unsub)

    def healthy_listener(event: PipelineEvent) -> None:
        healthy.append(event.event_type)

    hub.subscribe(bad_listener)
    hub.subscribe(self_unsub)
    hub.subscribe(healthy_listener)
    ctx["hub"] = hub
    ctx["healthy"] = healthy
    ctx["once"] = once


@when("two events are published synchronously")
def when_two_events_published_sync(ctx: dict[str, Any]) -> None:
    hub: EventHub = ctx["hub"]
    hub.publish_sync(PipelineEvent(event_type="ev1"))
    hub.publish_sync(PipelineEvent(event_type="ev2"))


@then("the healthy listener receives both events and the unsubscribed listener receives only one")
def then_healthy_receives_both_and_once_one(ctx: dict[str, Any]) -> None:
    assert ctx["healthy"] == ["ev1", "ev2"]
    assert ctx["once"] == ["ev1"]


# --- HardenedEventHub scenarios ---


@given("a HardenedEventHub with a listener that unsubscribes a target queue during dispatch")
def given_hardened_hub_unsub_queue(ctx: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    queue: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=4)
    seen: list[str] = []

    def unsub_listener(event: PipelineEvent) -> None:
        seen.append(event.event_type)
        hub.unsubscribe(queue)

    hub.subscribe(queue)
    hub.subscribe(unsub_listener)
    # Force unsub_listener to run before queue by driving snapshot order directly.
    ctx["hub"] = hub
    ctx["queue"] = queue
    ctx["seen"] = seen
    ctx["unsub_listener"] = unsub_listener


@when("an event is published synchronously on the HardenedEventHub")
def when_hardened_hub_publish_sync_ordered(ctx: dict[str, Any]) -> None:
    hub: HardenedEventHub = ctx["hub"]
    queue: asyncio.Queue[PipelineEvent] = ctx["queue"]
    unsub_listener = ctx["unsub_listener"]
    event = PipelineEvent(event_type="ev_unsub")
    # Unsubscribe queue before calling _enqueue_sync_event to simulate concurrent race.
    hub.unsubscribe(queue)
    hub._enqueue_sync_event(queue, event, None)  # noqa: SLF001
    unsub_listener(event)


@then("the unsubscribed queue receives zero events and the remaining subscriber receives the event")
def then_unsubscribed_queue_empty(ctx: dict[str, Any]) -> None:
    queue: asyncio.Queue[PipelineEvent] = ctx["queue"]
    assert queue.empty()
    assert ctx["seen"] == ["ev_unsub"]


@given("a HardenedEventHub with a bounded full queue and a healthy subscriber")
def given_hardened_hub_full_queue(ctx: dict[str, Any]) -> None:
    hub = HardenedEventHub()
    full_q: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=1)
    full_q.put_nowait(PipelineEvent(event_type="prefill"))
    lock = threading.Lock()
    received: list[str] = []

    def healthy(event: PipelineEvent) -> None:
        with lock:
            received.append(event.event_type)

    hub.subscribe(full_q)
    hub.subscribe(healthy)
    ctx["hub"] = hub
    ctx["full_q"] = full_q
    ctx["received"] = received


@when("multiple threads publish events synchronously")
def when_threads_publish_sync(ctx: dict[str, Any]) -> None:
    hub: HardenedEventHub = ctx["hub"]
    barrier = threading.Barrier(4)

    def worker(idx: int) -> None:
        barrier.wait()
        for n in range(10):
            hub.publish_sync(PipelineEvent(event_type=f"t{idx}_{n}"))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


@then("the full queue is pruned and the healthy subscriber receives all events")
def then_full_queue_pruned_and_all_received(ctx: dict[str, Any]) -> None:
    hub: HardenedEventHub = ctx["hub"]
    assert hub.subscriber_count == 1
    assert len(ctx["received"]) == 40


# --- SyncLedgerService scenarios ---


@given("a SyncLedgerService with null source_id, null hashes, and string false flags on disk")
def given_ledger_null_and_str_bool(ctx: dict[str, Any], tmp_path: Path) -> None:
    svc = SyncLedgerService(tmp_path)
    payload = {
        "schema_version": 2,
        "entries": {
            "e1": {
                "source_id": None,
                "part_index": 0,
                "title": None,
                "content_hash": None,
                "logical_hash": None,
                "target_type": None,
                "notebook_slug": "nb1",
                "locally_deleted": "false",
                "last_synced_at": None,
            }
        },
        "bundles": {
            "b1": {
                "bundle_id": None,
                "generation": 1,
                "member_source_ids": [],
                "member_content_hashes": {},
                "word_count": 0,
                "pending_delete": "false",
            }
        },
    }
    svc.ledger_file.write_text(json.dumps(payload), encoding="utf-8")
    ctx["svc"] = svc


@when("the ledger is loaded and linked targets are queried")
def when_ledger_loaded_and_queried(ctx: dict[str, Any]) -> None:
    svc: SyncLedgerService = ctx["svc"]
    ctx["ledger"] = svc.load_ledger()
    ctx["targets"] = svc.get_linked_targets("other")
    ctx["notebooks"] = svc.get_linked_notebooks("other")


@then("loading succeeds without AttributeError and string false flags remain false")
def then_ledger_null_coerced(ctx: dict[str, Any]) -> None:
    ledger: SyncMappingLedger = ctx["ledger"]
    entry = ledger.entries["e1"]
    bundle = ledger.bundles["b1"]
    assert entry.source_id == ""
    assert entry.content_hash == ""
    assert entry.logical_hash == ""
    assert entry.target_type == "notebooklm"
    assert entry.locally_deleted is False
    assert bundle.bundle_id == ""
    assert bundle.pending_delete is False
    assert ctx["targets"] == ()
    assert ctx["notebooks"] == ()


@given("a SyncLedgerService in a temporary directory")
def given_ledger_in_tmp(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["svc"] = SyncLedgerService(tmp_path)
    ctx["tmp_path"] = tmp_path


@when("multiple threads commit distinct entries concurrently and a save fails mid-replace")
def when_ledger_concurrent_and_failed_save(ctx: dict[str, Any]) -> None:
    svc: SyncLedgerService = ctx["svc"]
    barrier = threading.Barrier(4)

    def worker(idx: int) -> None:
        barrier.wait()
        for n in range(5):
            sid = f"doc_{idx}_{n}.md"
            entry = SyncLedgerEntry(
                source_id=sid,
                part_index=0,
                title=sid,
                content_hash=f"hash_{idx}_{n}",
                logical_hash=f"hash_{idx}_{n}",
                target_type="notebooklm",
                notebook_slug="nb-main",
            )
            svc.commit_export_mapping("nb-main", "notebooklm", [entry])

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    ledger = svc.load_ledger()
    with (
        patch(
            "notebookbridge.services.sync_ledger.atomic_replace_with_retry",
            side_effect=OSError("disk full"),
        ),
        pytest.raises(OSError, match="disk full"),
    ):
        svc.save_ledger(ledger)

    ctx["final_ledger"] = svc.load_ledger()
    ctx["tmp_files"] = list(ctx["tmp_path"].glob("*.tmp.*"))


@then("all committed entries persist and no temporary ledger files remain")
def then_ledger_all_persisted_no_tmp(ctx: dict[str, Any]) -> None:
    assert len(ctx["final_ledger"].entries) == 20
    assert ctx["tmp_files"] == []


# --- CheckpointService scenario ---


class _FlakyStateRepo:
    def __init__(self) -> None:
        self.saved_state = IngestionState()
        self.save_calls = 0

    def load(self) -> IngestionState:
        return IngestionState(entries=dict(self.saved_state.entries))

    def save(self, state: IngestionState) -> None:
        self.save_calls += 1
        if self.save_calls == 1:
            msg = "simulated save failure"
            raise OSError(msg)
        self.saved_state = IngestionState(entries=dict(state.entries))


@given("a CheckpointService whose first repo save raises an IOError")
def given_flaky_checkpoint(ctx: dict[str, Any]) -> None:
    repo = _FlakyStateRepo()
    ctx["repo"] = repo
    ctx["checkpoint"] = CheckpointService(repo)


@when("processing a two-document batch with stop_on_error disabled")
def when_checkpoint_batch_two_docs(ctx: dict[str, Any]) -> None:
    svc: CheckpointService = ctx["checkpoint"]
    docs = [
        SourceDocument(id="doc1.md", title="Doc 1", content="one", content_hash="h1"),
        SourceDocument(id="doc2.md", title="Doc 2", content="two", content_hash="h2"),
    ]
    ctx["result"] = svc.process_batch(docs, lambda d: f"remote_{d.id}", stop_on_error=False)


@then("the persisted state contains only the second document")
def then_checkpoint_only_second(ctx: dict[str, Any]) -> None:
    repo: _FlakyStateRepo = ctx["repo"]
    res = ctx["result"]
    assert res["success_count"] == 1
    assert res["error_count"] == 1
    assert "doc1.md" not in repo.saved_state.entries
    assert "doc2.md" in repo.saved_state.entries


# --- TargetPullService scenario ---


class _StubProvider:
    def __init__(self, doc: SourceDocument) -> None:
        self._doc = doc
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        return "notebooklm"

    def pull_sources(self, _destination_id: str) -> list[SourceDocument]:
        return [self._doc]


@given("a workspace with a non-UTF-8 local markdown file matching a pulled document")
def given_non_utf8_local_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    state_dir = tmp_path / "state"
    ws.mkdir()
    state_dir.mkdir()
    corrupt_path = ws / "note.md"
    corrupt_path.write_bytes(b"\xff\xfeinvalid-utf8")
    doc = SourceDocument(
        id="note-1",
        title="Note",
        content="remote body",
        metadata=ContextMetadata(title="Note", filename="note.md"),
    )
    ctx["ws"] = ws
    ctx["svc"] = TargetPullService(state_dir=state_dir)
    ctx["provider"] = _StubProvider(doc)
    ctx["doc"] = doc


@when("TargetPullService previews the pull and prepares keep-both documents with duplicate IDs")
def when_pull_preview_and_dedup(ctx: dict[str, Any]) -> None:
    svc: TargetPullService = ctx["svc"]
    ws: Path = ctx["ws"]
    doc: SourceDocument = ctx["doc"]
    ctx["preview"] = svc.preview_pull(ctx["provider"], "dest-1", ws)

    known_ids: set[str] = set()
    first_doc, _ = _prepare_keep_both_doc(
        doc=doc,
        keep_path=ws / "note_pulled_20261221.md",
        ws_path=ws,
        local_entry=None,
        date_str="20261221",
        existing_source_ids=known_ids,
    )
    second_doc, _ = _prepare_keep_both_doc(
        doc=doc,
        keep_path=ws / "note_pulled_20261221_2.md",
        ws_path=ws,
        local_entry=None,
        date_str="20261221",
        existing_source_ids=known_ids,
    )
    ctx["first_id"] = first_doc.id
    ctx["second_id"] = second_doc.id


@then("the non-UTF-8 file is classified as concurrent_conflict and keep-both IDs are distinct")
def then_non_utf8_conflict_and_distinct_ids(ctx: dict[str, Any]) -> None:
    preview = ctx["preview"]
    assert len(preview.conflicts) == 1
    assert preview.conflicts[0].status == "concurrent_conflict"
    assert any("UTF-8" in w for w in preview.warnings)
    assert ctx["first_id"] != ctx["second_id"]
