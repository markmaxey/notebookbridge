"""Multi-threaded stress tests for state, watchlist, ledger, and source-library stores."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import (
    AtomicJsonStateRepository,
    atomic_replace_with_retry,
    get_path_lock,
)
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    LedgerAuditRecord,
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
    make_bundle_key,
)

FEATURE_FILE = "../../features/core_domain/store_concurrency_races.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "SyncLedgerService concurrent commit_export_mapping preserves all entries and bundles",
)
def test_sync_ledger_concurrent_commits() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService concurrent mark and clear pending delete preserve sibling bundles",
)
def test_sync_ledger_concurrent_pending_delete() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService cold-start load_ledger and commit_export_mapping do not lose commits",
)
def test_sync_ledger_cold_start_migration_race() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService concurrent append_audit writes complete valid JSONL records",
)
def test_sync_ledger_concurrent_audit_appends() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository concurrent writers and readers never see torn JSON",
)
def test_atomic_json_state_concurrent_rw() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "JsonStateRepository concurrent writers and readers never see torn JSON",
)
def test_json_state_concurrent_rw() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository concurrent upserts, removes, reads, and baselines are thread-safe",
)
def test_watchlist_concurrent_operations() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService concurrent index_workspace and cache eviction raise no errors",
)
def test_source_library_concurrent_index_eviction() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService concurrent write_source and resolve_blob_document "
    "never observe torn blobs",
)
def test_source_library_concurrent_write_and_resolve_blob() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService concurrent tombstone_and_vacuum tolerates already-deleted blobs",
)
def test_source_library_concurrent_vacuum() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "atomic_replace_with_retry holds path lock across backoff to prevent "
    "Windows PermissionError starvation",
)
def test_atomic_replace_holds_lock_across_backoff() -> None:
    pass


# --- Shared helpers ---


def _run_barrier_threads(targets: list[Any], timeout: float = 15.0) -> list[BaseException]:
    errors: list[BaseException] = []
    err_lock = threading.Lock()

    def _wrap(fn: Any) -> None:
        try:
            fn()
        except BaseException as exc:  # noqa: BLE001
            with err_lock:
                errors.append(exc)

    threads = [threading.Thread(target=_wrap, args=(t,), daemon=True) for t in targets]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=timeout)
        assert not t.is_alive(), "Worker thread timed out (possible deadlock)"
    return errors


# --- SyncLedgerService steps ---


@given("a fresh SyncLedgerService workspace")
def given_fresh_ledger(context: dict[str, Any], tmp_path: Path) -> None:
    ledger_dir = tmp_path / "ledger_state"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    context["ledger_dir"] = ledger_dir
    context["ledger_service"] = SyncLedgerService(ledger_dir)


@when("16 threads concurrently commit distinct export mappings behind a barrier")
def when_concurrent_commits(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    n_threads = 16
    barrier = threading.Barrier(n_threads, timeout=10.0)

    def _commit(idx: int) -> None:
        entry = SyncLedgerEntry(
            source_id=f"src_{idx}",
            part_index=0,
            title=f"Doc {idx}",
            content_hash=f"{idx:064x}",
            logical_hash=f"{idx:064x}",
            target_type="notebooklm",
            notebook_slug="nb-main",
            bundle_id=f"bundle_{idx}",
            remote_source_id=f"rem_{idx}",
        )
        bundle = BundleManifest(
            bundle_id=f"bundle_{idx}",
            generation=1,
            remote_source_id=f"rem_{idx}",
            member_source_ids=[f"src_{idx}"],
            member_content_hashes={f"src_{idx}": f"{idx:064x}"},
            word_count=100 + idx,
        )
        barrier.wait()
        service.commit_export_mapping(
            notebook_slug="nb-main",
            target_type="notebooklm",
            entries=[entry],
            bundles=[bundle],
        )

    errors = _run_barrier_threads([lambda i=i: _commit(i) for i in range(n_threads)])
    assert not errors, f"Unexpected errors during concurrent commits: {errors}"


@then("the persisted ledger contains all 16 entries and 16 bundles")
def then_ledger_has_all_16(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    loaded = service.load_ledger()
    assert len(loaded.entries) == 16, f"Lost entry updates: got {len(loaded.entries)}/16"
    assert len(loaded.bundles) == 16, f"Lost bundle updates: got {len(loaded.bundles)}/16"


@then("no residual temporary files remain in the ledger directory")
def then_no_ledger_tmp_files(context: dict[str, Any]) -> None:
    ledger_dir: Path = context["ledger_dir"]
    assert list(ledger_dir.glob("*.tmp.*")) == []


@given("a SyncLedgerService seeded with 12 bundles")
def given_seeded_ledger_12(context: dict[str, Any], tmp_path: Path) -> None:
    ledger_dir = tmp_path / "ledger_pending"
    service = SyncLedgerService(ledger_dir)
    bundles = [
        BundleManifest(
            bundle_id=f"b_{i}",
            generation=1,
            remote_source_id=f"r_{i}",
            member_source_ids=[f"s_{i}"],
            member_content_hashes={f"s_{i}": f"{i:064x}"},
            word_count=10,
        )
        for i in range(12)
    ]
    service.commit_export_mapping(
        notebook_slug="nb-ops",
        target_type="notebooklm",
        entries=[],
        bundles=bundles,
    )
    context["ledger_service"] = service


@when("6 threads mark bundles pending delete and 6 threads clear sibling bundles behind a barrier")
def when_concurrent_mark_clear(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    barrier = threading.Barrier(12, timeout=10.0)

    def _mark(idx: int) -> None:
        barrier.wait()
        service.mark_pending_delete("notebooklm", "nb-ops", f"b_{idx}")

    def _clear(idx: int) -> None:
        barrier.wait()
        service.clear_pending_delete("notebooklm", "nb-ops", f"b_{idx}")

    tasks = [lambda i=i: _mark(i) for i in range(6)] + [lambda i=i: _clear(i) for i in range(6, 12)]
    errors = _run_barrier_threads(tasks)
    assert not errors, f"Unexpected errors during mark/clear race: {errors}"


@then("all 6 marked bundles remain pending delete and all 6 cleared bundles are removed")
def then_mark_clear_exact(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    loaded = service.load_ledger()
    for i in range(6):
        bk = make_bundle_key("notebooklm", "nb-ops", f"b_{i}")
        assert bk in loaded.bundles, f"Missing marked bundle b_{i}"
        assert loaded.bundles[bk].pending_delete is True, f"Bundle b_{i} lost pending_delete flag"
    for i in range(6, 12):
        bk = make_bundle_key("notebooklm", "nb-ops", f"b_{i}")
        assert bk not in loaded.bundles, f"Cleared bundle b_{i} reappeared (lost update)"


@given("a fresh SyncLedgerService workspace with a legacy state.json file")
def given_ledger_with_legacy_state(context: dict[str, Any], tmp_path: Path) -> None:
    ledger_dir = tmp_path / "ledger_migrate"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    legacy_repo = AtomicJsonStateRepository(ledger_dir / "state.json")
    legacy_state = IngestionState()
    legacy_state.register_source(
        source_id="legacy_doc",
        content_hash="f" * 64,
        notebooklm_id="nlm_legacy",
    )
    legacy_repo.save(legacy_state)
    context["ledger_service"] = SyncLedgerService(ledger_dir)


@when("6 threads call load_ledger and 6 threads commit new export mappings behind a barrier")
def when_cold_start_load_and_commit(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    barrier = threading.Barrier(12, timeout=10.0)

    def _load() -> None:
        barrier.wait()
        service.load_ledger()

    def _commit(idx: int) -> None:
        entry = SyncLedgerEntry(
            source_id=f"new_doc_{idx}",
            part_index=0,
            title=f"New {idx}",
            content_hash=f"{idx + 1:064x}",
            logical_hash=f"{idx + 1:064x}",
            target_type="notebooklm",
            notebook_slug="default",
            bundle_id=f"new_bundle_{idx}",
        )
        barrier.wait()
        service.commit_export_mapping(
            notebook_slug="default",
            target_type="notebooklm",
            entries=[entry],
        )

    tasks = [_load for _ in range(6)] + [lambda i=i: _commit(i) for i in range(6)]
    errors = _run_barrier_threads(tasks)
    assert not errors, f"Unexpected errors during cold-start race: {errors}"


@then(
    "the persisted ledger retains both the migrated legacy entry and all 6 newly committed entries"
)
def then_cold_start_retained_all(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    loaded = service.load_ledger()
    source_ids = {e.source_id for e in loaded.entries.values()}
    assert "legacy_doc" in source_ids, f"Legacy entry lost: {source_ids}"
    for i in range(6):
        assert f"new_doc_{i}" in source_ids, f"New entry new_doc_{i} lost: {source_ids}"


@when("16 threads each append 20 audit records concurrently behind a barrier")
def when_concurrent_audit_appends(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    n_threads = 16
    per_thread = 20
    barrier = threading.Barrier(n_threads, timeout=10.0)

    def _append(tid: int) -> None:
        barrier.wait()
        for seq in range(per_thread):
            service.append_audit(
                LedgerAuditRecord(
                    txn_id=f"txn_{tid}_{seq}",
                    action="commit_export",
                    notebook_slug="nb-audit",
                    bundle_id=f"b_{tid}_{seq}",
                    remote_source_id=f"r_{tid}_{seq}",
                    status="COMMITTED",
                    timestamp="2026-01-01T00:00:00+00:00",
                )
            )

    errors = _run_barrier_threads([lambda i=i: _append(i) for i in range(n_threads)])
    assert not errors, f"Unexpected errors during concurrent audit appends: {errors}"


@then("the audit log contains 320 valid JSONL records with no corrupted lines")
def then_audit_log_has_320_valid(context: dict[str, Any]) -> None:
    service: SyncLedgerService = context["ledger_service"]
    lines = service.audit_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 320, f"Expected 320 audit lines, got {len(lines)}"
    txn_ids = set()
    for line in lines:
        parsed = json.loads(line)
        txn_ids.add(parsed["txn_id"])
    assert len(txn_ids) == 320, f"Expected 320 unique txn_ids, got {len(txn_ids)}"


# --- AtomicJsonStateRepository & JsonStateRepository steps ---


@given('an AtomicJsonStateRepository targeting "state.json"')
def given_atomic_state_repo(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "atomic_state" / "state.json"
    context["file_path"] = file_path
    context["state_repo"] = AtomicJsonStateRepository(file_path)


@given('a JsonStateRepository targeting "state.json"')
def given_json_state_repo(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "json_state" / "state.json"
    context["file_path"] = file_path
    context["state_repo"] = JsonStateRepository(file_path)


@when("8 writer threads and 8 reader threads hammer the repository behind a barrier")
def when_hammer_state_repo(context: dict[str, Any]) -> None:
    repo = context["state_repo"]
    n_writers = 8
    n_readers = 8
    iterations = 25
    barrier = threading.Barrier(n_writers + n_readers, timeout=10.0)
    done_event = threading.Event()
    writers_remaining = [n_writers]
    rem_lock = threading.Lock()

    def _writer(wid: int) -> None:
        barrier.wait()
        try:
            for seq in range(iterations):
                state = IngestionState()
                for k in range(5):
                    state.register_source(
                        source_id=f"w{wid}_s{seq}_k{k}",
                        content_hash=f"{wid * 1000 + seq * 10 + k:064x}",
                        notebooklm_id=f"nlm_{wid}_{seq}_{k}",
                    )
                repo.save(state)
        finally:
            with rem_lock:
                writers_remaining[0] -= 1
                if writers_remaining[0] == 0:
                    done_event.set()

    def _reader() -> None:
        barrier.wait()
        while not done_event.is_set():
            loaded = repo.load()
            assert isinstance(loaded, IngestionState)

    tasks = [lambda i=i: _writer(i) for i in range(n_writers)] + [_reader for _ in range(n_readers)]
    context["rw_errors"] = _run_barrier_threads(tasks)


@then("no reader observes torn JSON or unhandled exceptions")
def then_no_torn_json_errors(context: dict[str, Any]) -> None:
    errors: list[BaseException] = context["rw_errors"]
    assert not errors, f"Concurrent R/W raised errors: {errors}"


@then("no residual temporary files remain next to the state file")
def then_no_state_tmp_files(context: dict[str, Any]) -> None:
    file_path: Path = context["file_path"]
    assert list(file_path.parent.glob("*.tmp.*")) == []


# --- AtomicWatchlistRepository steps ---


@given('an AtomicWatchlistRepository targeting "watchlist.json"')
def given_watchlist_repo(context: dict[str, Any], tmp_path: Path) -> None:
    context["watchlist_repo"] = AtomicWatchlistRepository(tmp_path / "wl" / "watchlist.json")


@when("12 threads concurrently upsert, remove, read entries, and write baselines behind a barrier")
def when_watchlist_concurrent_ops(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    # Pre-seed 4 entries that will be removed concurrently
    for i in range(4):
        repo.upsert_entry(
            WatchlistEntry(
                entry_id=f"temp_{i}",
                target_uri=f"https://example.com/temp/{i}",
                title=f"Temp {i}",
            )
        )

    barrier = threading.Barrier(12, timeout=10.0)

    def _upsert(idx: int) -> None:
        barrier.wait()
        repo.upsert_entry(
            WatchlistEntry(
                entry_id=f"keep_{idx}",
                target_uri=f"https://example.com/keep/{idx}",
                title=f"Keep {idx}",
            )
        )

    def _remove(idx: int) -> None:
        barrier.wait()
        repo.remove_entry(f"temp_{idx}")

    def _baseline(idx: int) -> None:
        barrier.wait()
        for rev in range(10):
            payload = f"baseline-content-{idx}-{rev}"
            repo.save_baseline(f"keep_{idx}", payload)
            read_back = repo.load_baseline(f"keep_{idx}")
            assert read_back is None or read_back.startswith("baseline-content-")

    tasks = (
        [lambda i=i: _upsert(i) for i in range(4)]
        + [lambda i=i: _remove(i) for i in range(4)]
        + [lambda i=i: _baseline(i) for i in range(4)]
    )
    errors = _run_barrier_threads(tasks)
    assert not errors, f"Watchlist concurrent operations failed: {errors}"


@then("the watchlist completes without deadlock and retains all expected entries")
def then_watchlist_expected_entries(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    ids = {e.entry_id for e in repo.load_entries()}
    assert ids == {"keep_0", "keep_1", "keep_2", "keep_3"}, f"Unexpected entry set: {ids}"


@then("all persisted baseline snapshots match valid written content")
def then_watchlist_baselines_valid(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    for i in range(4):
        text = repo.load_baseline(f"keep_{i}")
        assert text is not None
        assert text == f"baseline-content-{i}-9"


# --- SourceLibraryService steps ---


@given("a SourceLibraryService workspace with 20 markdown documents")
def given_source_library_20_docs(context: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "sl_ws"
    ws.mkdir(parents=True, exist_ok=True)
    for i in range(20):
        (ws / f"doc_{i:02d}.md").write_text(
            f"---\nsource_id: doc_{i:02d}\ntitle: Doc {i}\n---\nBody content {i}\n",
            encoding="utf-8",
        )
    context["sl_ws"] = ws
    context["sl_service"] = SourceLibraryService()


@when(
    "12 threads concurrently call index_workspace while files are added and deleted "
    "behind a barrier"
)
def when_concurrent_index_workspace(context: dict[str, Any]) -> None:
    ws: Path = context["sl_ws"]
    service: SourceLibraryService = context["sl_service"]
    n_threads = 12
    barrier = threading.Barrier(n_threads, timeout=10.0)

    def _index_and_churn(tid: int) -> None:
        barrier.wait()
        for round_idx in range(15):
            churn_file = ws / f"churn_{tid}_{round_idx}.md"
            lock = get_path_lock(churn_file)
            with lock:
                churn_file.write_text(
                    f"---\nsource_id: churn_{tid}_{round_idx}\ntitle: Churn\n---\nHello\n",
                    encoding="utf-8",
                )
            service.index_workspace(ws)
            with lock:
                churn_file.unlink(missing_ok=True)
            service.index_workspace(ws)

    context["sl_errors"] = _run_barrier_threads(
        [lambda i=i: _index_and_churn(i) for i in range(n_threads)], timeout=20.0
    )


@then("no thread raises RuntimeError, KeyError, or any unhandled exception")
def then_no_sl_errors(context: dict[str, Any]) -> None:
    errors: list[BaseException] = context["sl_errors"]
    assert not errors, f"SourceLibraryService concurrent index raised: {errors}"


@given("a SourceLibraryService workspace")
def given_source_library_empty_ws(context: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "sl_blob_ws"
    ws.mkdir(parents=True, exist_ok=True)
    context["sl_ws"] = ws
    context["sl_service"] = SourceLibraryService()


@when(
    "8 writer threads repeatedly overwrite the same source while 8 reader threads resolve its blob"
)
def when_concurrent_write_and_resolve_blob(context: dict[str, Any]) -> None:
    ws: Path = context["sl_ws"]
    service: SourceLibraryService = context["sl_service"]
    body = "Shared body content for CAS blob stress test.\n" * 200
    initial_doc = SourceDocument(
        id="shared_doc",
        title="Initial",
        content=body,
        metadata=ContextMetadata(filename="shared.md", title="Initial", author="init"),
    )
    service.write_source(initial_doc, ws)
    sha256, _ = service.compute_body_content_hash(body)
    sha_str = sha256.hash_value

    n_writers = 8
    n_readers = 8
    barrier = threading.Barrier(n_writers + n_readers, timeout=10.0)
    done_event = threading.Event()
    writers_remaining = [n_writers]
    rem_lock = threading.Lock()
    missing_reads = [0]
    miss_lock = threading.Lock()

    def _writer(wid: int) -> None:
        barrier.wait()
        try:
            for seq in range(25):
                doc = SourceDocument(
                    id="shared_doc",
                    title=f"Title-{wid}-{seq}",
                    content=body,
                    metadata=ContextMetadata(
                        filename="shared.md",
                        title=f"Title-{wid}-{seq}",
                        author=f"Author-{wid}-{seq}",
                    ),
                )
                service.write_source(doc, ws)
        finally:
            with rem_lock:
                writers_remaining[0] -= 1
                if writers_remaining[0] == 0:
                    done_event.set()

    def _reader() -> None:
        barrier.wait()
        while not done_event.is_set():
            resolved = service.resolve_blob_document(sha_str, ws)
            if resolved is None:
                with miss_lock:
                    missing_reads[0] += 1
            else:
                assert resolved.content == body, "Observed truncated or torn blob body!"
                assert resolved.title.startswith("Title-") or resolved.title == "Initial"

    tasks = [lambda i=i: _writer(i) for i in range(n_writers)] + [_reader for _ in range(n_readers)]
    context["blob_errors"] = _run_barrier_threads(tasks, timeout=20.0)
    context["missing_reads"] = missing_reads[0]


@then("every resolved document matches a complete valid payload and no unhandled exception occurs")
def then_blob_reads_clean(context: dict[str, Any]) -> None:
    errors: list[BaseException] = context["blob_errors"]
    assert not errors, f"Concurrent write_source/resolve_blob_document failed: {errors}"
    assert context["missing_reads"] == 0, (
        f"Observed {context['missing_reads']} torn/unreadable CAS blob metadata reads"
    )


@given("a SourceLibraryService workspace containing a tombstoned CAS blob")
def given_tombstoned_blob(context: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "sl_vacuum_ws"
    ws.mkdir(parents=True, exist_ok=True)
    service = SourceLibraryService()
    doc = SourceDocument(
        id="tomb_doc",
        title="Tombstone Me",
        content="This body will become a tombstoned CAS blob.",
        metadata=ContextMetadata(filename="tomb.md", title="Tombstone Me"),
    )
    md_path = service.write_source(doc, ws)
    sha256, _ = service.compute_body_content_hash(doc.content)
    md_path.unlink()
    context["sl_ws"] = ws
    context["sl_service"] = service
    context["tomb_sha"] = sha256.hash_value


@when("8 threads concurrently call tombstone_and_vacuum behind a barrier")
def when_concurrent_vacuum(context: dict[str, Any]) -> None:
    ws: Path = context["sl_ws"]
    service: SourceLibraryService = context["sl_service"]
    n_threads = 8
    barrier = threading.Barrier(n_threads, timeout=10.0)
    empty_ledger = SyncMappingLedger()
    deleted_counts: list[int] = []
    count_lock = threading.Lock()

    def _vacuum() -> None:
        barrier.wait()
        removed = service.tombstone_and_vacuum(["tomb_doc"], empty_ledger, ws)
        with count_lock:
            deleted_counts.append(len(removed))

    context["vacuum_errors"] = _run_barrier_threads([_vacuum for _ in range(n_threads)])
    context["deleted_counts"] = deleted_counts


@then("no thread raises FileNotFoundError and the tombstoned blob is removed exactly once")
def then_vacuum_clean(context: dict[str, Any]) -> None:
    errors: list[BaseException] = context["vacuum_errors"]
    assert not errors, f"Concurrent tombstone_and_vacuum failed: {errors}"
    assert sum(context["deleted_counts"]) == 2, (
        f"Expected blob + sidecar deleted once (2 total), got {context['deleted_counts']}"
    )


# --- atomic_replace_with_retry lock-hold steps ---


@given("a target file protected by a simulated Windows scanner lock on replace")
def given_scanner_locked_target(context: dict[str, Any], tmp_path: Path) -> None:
    target = tmp_path / "scanner_state.json"
    target.write_text("initial", encoding="utf-8")
    context["scanner_target"] = target
    context["scanner_tmp_dir"] = tmp_path


@when("8 threads concurrently call atomic_replace_with_retry with short backoff delays")
def when_concurrent_replace_under_scanner(
    context: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    target: Path = context["scanner_target"]
    tmp_dir: Path = context["scanner_tmp_dir"]
    n_threads = 8
    barrier = threading.Barrier(n_threads, timeout=10.0)
    state_lock = threading.Lock()
    state: dict[str, float] = {"busy_until": 0.0}
    real_replace = Path.replace

    def _scanner_replace(self: Path, dst: str | Path) -> Path:
        if Path(dst) == target:
            now = time.monotonic()
            with state_lock:
                # Any attempt during the busy window simulates Defender/SearchIndexer
                # holding the handle open and extending the scan window if another
                # writer barges in before the retrying thread finishes backing off.
                if now < state["busy_until"]:
                    state["busy_until"] = now + 0.04
                    raise PermissionError(13, "Access is denied")
                # First call after quiet window triggers a brief transient lock.
                if state["busy_until"] == 0.0:
                    state["busy_until"] = now + 0.04
                    raise PermissionError(13, "Access is denied")
                state["busy_until"] = 0.0
        return real_replace(self, dst)

    monkeypatch.setattr(Path, "replace", _scanner_replace)

    def _worker(idx: int) -> None:
        src = tmp_dir / f"scanner_tmp_{idx}.tmp"
        src.write_text(f"payload-{idx}", encoding="utf-8")
        barrier.wait()
        atomic_replace_with_retry(src, target, backoff_delays=(0.06, 0.06))

    context["scanner_errors"] = _run_barrier_threads(
        [lambda i=i: _worker(i) for i in range(n_threads)]
    )


@then("all 8 threads succeed without raising PermissionError")
def then_scanner_replace_succeeds(context: dict[str, Any]) -> None:
    errors: list[BaseException] = context["scanner_errors"]
    assert not errors, f"Concurrent atomic_replace_with_retry starved under lock: {errors}"
