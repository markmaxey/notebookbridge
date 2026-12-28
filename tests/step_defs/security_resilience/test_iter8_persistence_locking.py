"""Step definitions for Iteration 8 persistence decoding hardening and ledger locking."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState, StateEntry
from notebookbridge.domain.watchlist import WatchlistEntry
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
    _lock_fd_exclusive,
    _parse_ledger_int,
    _unlock_fd,
)

FEATURE = "../../features/security_resilience/iter8_persistence_locking.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "JsonStateRepository rejects deeply nested JSON without RecursionError")
def test_json_state_deep_nesting() -> None:
    """Verify JsonStateRepository converts RecursionError into StateError."""


@scenario(FEATURE, "AtomicJsonStateRepository rejects deeply nested JSON without RecursionError")
def test_atomic_json_state_deep_nesting() -> None:
    """Verify AtomicJsonStateRepository converts RecursionError into StateError."""


@scenario(FEATURE, "AtomicWatchlistRepository rejects deeply nested JSON without RecursionError")
def test_watchlist_deep_nesting() -> None:
    """Verify AtomicWatchlistRepository converts RecursionError into StateError."""


@scenario(FEATURE, "SyncLedgerService rejects deeply nested JSON without RecursionError")
def test_sync_ledger_deep_nesting() -> None:
    """Verify SyncLedgerService converts RecursionError into StateError."""


@scenario(FEATURE, "Persistence stores reject NaN and Infinity JSON tokens with StateError")
def test_stores_reject_nan_inf() -> None:
    """Verify all stores reject NaN, Infinity, and -Infinity tokens."""


@scenario(
    FEATURE,
    "AtomicWatchlistRepository load_baseline rejects non-UTF-8 bytes with StateError",
)
def test_watchlist_baseline_non_utf8() -> None:
    """Verify load_baseline wraps UnicodeDecodeError as StateError."""


@scenario(FEATURE, "SyncLedgerService rejects a directory at sync_ledger.json with StateError")
def test_sync_ledger_directory_path() -> None:
    """Verify a directory at sync_ledger.json raises StateError instead of returning empty."""


@scenario(FEATURE, "SyncLedgerService parse_ledger_int wraps OverflowError as StateError")
def test_parse_ledger_int_overflow() -> None:
    """Verify _parse_ledger_int catches OverflowError from float('inf')."""


@scenario(FEATURE, "SyncLedgerService preserves all commits across separate instances in threads")
def test_sync_ledger_cross_instance_threads() -> None:
    """Verify separate SyncLedgerService instances serialize commits in-process."""


@scenario(FEATURE, "SyncLedgerService preserves all commits across concurrent subprocesses")
def test_sync_ledger_cross_process() -> None:
    """Verify concurrent subprocesses serialize commits via advisory file locking."""


@scenario(FEATURE, "SyncLedgerService times out when the advisory file lock is held externally")
def test_sync_ledger_lock_timeout() -> None:
    """Verify lock contention raises TimeoutError after the requested timeout."""


@scenario(FEATURE, "Persistence saves leave no stray temp files when atomic replacement fails")
def test_no_stray_temp_files_on_error() -> None:
    """Verify temp files are cleaned up on atomic replace errors."""


@scenario(
    FEATURE,
    "Windows lock initialization tolerates concurrent EACCES on first byte write",
)
def test_windows_lock_init_eacces_tolerance() -> None:
    """Verify _lock_fd_exclusive ignores EACCES during Windows 1-byte lock init."""


def _deep_nested_json(depth: int = 2000) -> str:
    return ("[" * depth) + "0" + ("]" * depth)


# --- Deep nesting scenarios ---


@given("a temporary JsonStateRepository with deeply nested JSON")
def given_json_state_deep(context: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(_deep_nested_json(), encoding="utf-8")
    context["repo"] = JsonStateRepository(path)


@when("load is called on the JsonStateRepository")
def when_load_json_state(context: dict[str, Any]) -> None:
    try:
        context["repo"].load()
        context["exc"] = None
    except (StateError, RecursionError) as exc:
        context["exc"] = exc


@given("a temporary AtomicJsonStateRepository with deeply nested JSON")
def given_atomic_json_state_deep(context: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(_deep_nested_json(), encoding="utf-8")
    context["repo"] = AtomicJsonStateRepository(path)


@when("load is called on the AtomicJsonStateRepository")
def when_load_atomic_json_state(context: dict[str, Any]) -> None:
    try:
        context["repo"].load()
        context["exc"] = None
    except (StateError, RecursionError) as exc:
        context["exc"] = exc


@given("a temporary AtomicWatchlistRepository with deeply nested JSON")
def given_watchlist_deep(context: dict[str, Any], tmp_path: Path) -> None:
    path = tmp_path / "watchlist.json"
    path.write_text(_deep_nested_json(), encoding="utf-8")
    context["repo"] = AtomicWatchlistRepository(path)


@when("load_entries is called on the AtomicWatchlistRepository")
def when_load_watchlist(context: dict[str, Any]) -> None:
    try:
        context["repo"].load_entries()
        context["exc"] = None
    except (StateError, RecursionError) as exc:
        context["exc"] = exc


@given("a temporary SyncLedgerService with deeply nested JSON")
def given_sync_ledger_deep(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "sync_ledger.json").write_text(_deep_nested_json(), encoding="utf-8")
    context["service"] = SyncLedgerService(state_dir)


@when("load_ledger is called on the SyncLedgerService")
def when_load_sync_ledger(context: dict[str, Any]) -> None:
    try:
        context["service"].load_ledger()
        context["exc"] = None
    except (StateError, RecursionError) as exc:
        context["exc"] = exc


@then("a StateError is raised and no RecursionError leaks")
def then_state_error_no_recursion(context: dict[str, Any]) -> None:
    assert isinstance(context["exc"], StateError), f"Expected StateError, got {context['exc']!r}"


# --- NaN / Infinity tokens ---


@given("temporary persistence stores seeded with NaN, Infinity, and -Infinity tokens")
def given_stores_nan_inf(context: dict[str, Any], tmp_path: Path) -> None:
    context["base_dir"] = tmp_path
    context["tokens"] = ("NaN", "Infinity", "-Infinity")


@when("every store loads the non-standard JSON payload")
def when_stores_load_nan_inf(context: dict[str, Any]) -> None:
    base_dir: Path = context["base_dir"]
    results: list[tuple[str, str, str]] = []
    for token in context["tokens"]:
        payload = f'{{"entries": {{}}, "schema_version": {token}}}'
        tdir = base_dir / token.replace("-", "neg_")
        tdir.mkdir(parents=True, exist_ok=True)

        json_path = tdir / "json_state.json"
        json_path.write_text(payload, encoding="utf-8")
        atomic_path = tdir / "atomic_state.json"
        atomic_path.write_text(payload, encoding="utf-8")
        watch_path = tdir / "watchlist.json"
        watch_path.write_text(payload, encoding="utf-8")
        ledger_dir = tdir / "ledger"
        ledger_dir.mkdir(parents=True, exist_ok=True)
        (ledger_dir / "sync_ledger.json").write_text(payload, encoding="utf-8")

        checks = [
            ("JsonStateRepository", JsonStateRepository(json_path).load),
            ("AtomicJsonStateRepository", AtomicJsonStateRepository(atomic_path).load),
            ("AtomicWatchlistRepository", AtomicWatchlistRepository(watch_path).load_entries),
            ("SyncLedgerService", SyncLedgerService(ledger_dir).load_ledger),
        ]
        for store_name, fn in checks:
            try:
                fn()
                results.append((store_name, token, "NO_ERROR"))
            except StateError:
                results.append((store_name, token, "StateError"))
            except Exception as exc:  # noqa: BLE001
                results.append((store_name, token, f"UNHANDLED:{type(exc).__name__}"))

    context["results"] = results


@then("every store raises StateError for each non-standard constant")
def then_all_stores_raise_state_error(context: dict[str, Any]) -> None:
    bad = [item for item in context["results"] if item[2] != "StateError"]
    assert bad == [], f"Unexpected outcomes for non-standard JSON constants: {bad}"


# --- Watchlist non-UTF-8 baseline ---


@given("an AtomicWatchlistRepository with a non-UTF-8 baseline snapshot")
def given_watchlist_non_utf8_baseline(context: dict[str, Any], tmp_path: Path) -> None:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json", tmp_path / "snapshots")
    repo.snapshots_dir.mkdir(parents=True, exist_ok=True)
    snap_path = repo.snapshots_dir / repo._safe_entry_filename("doc-1")  # noqa: SLF001
    snap_path.write_bytes(b"\xff\xfe\x80\x81")
    context["repo"] = repo


@when("load_baseline is called for that entry")
def when_load_baseline(context: dict[str, Any]) -> None:
    try:
        context["repo"].load_baseline("doc-1")
        context["exc"] = None
    except (StateError, UnicodeDecodeError) as exc:
        context["exc"] = exc


@then("a StateError is raised and no UnicodeDecodeError leaks")
def then_state_error_no_unicode(context: dict[str, Any]) -> None:
    assert isinstance(context["exc"], StateError), f"Expected StateError, got {context['exc']!r}"


# --- SyncLedgerService directory path ---


@given("a SyncLedgerService where sync_ledger.json is a directory")
def given_sync_ledger_dir_as_file(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    (state_dir / "sync_ledger.json").mkdir(parents=True, exist_ok=True)
    context["service"] = SyncLedgerService(state_dir)


@then("a StateError is raised describing the directory path")
def then_state_error_directory(context: dict[str, Any]) -> None:
    exc = context["exc"]
    assert isinstance(exc, StateError), f"Expected StateError, got {exc!r}"
    assert "directory" in str(exc).lower()


# --- _parse_ledger_int OverflowError ---


@given("a float infinity value for a ledger integer field")
def given_float_inf(context: dict[str, Any], tmp_path: Path) -> None:
    context["value"] = float("inf")
    context["ledger_file"] = tmp_path / "sync_ledger.json"


@when("_parse_ledger_int parses the value")
def when_parse_ledger_int(context: dict[str, Any]) -> None:
    try:
        _parse_ledger_int(context["value"], 0, "word_count", context["ledger_file"])
        context["exc"] = None
    except (StateError, OverflowError) as exc:
        context["exc"] = exc


@then("a StateError is raised and no OverflowError leaks")
def then_state_error_no_overflow(context: dict[str, Any]) -> None:
    assert isinstance(context["exc"], StateError), f"Expected StateError, got {context['exc']!r}"


# --- Cross-instance threads & cross-process locking ---


@given("a shared temporary ledger directory")
def given_shared_ledger_dir(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "shared_ledger"
    state_dir.mkdir(parents=True, exist_ok=True)
    context["state_dir"] = state_dir


@when("8 threads using distinct SyncLedgerService instances each commit 10 entries")
def when_cross_instance_thread_commits(context: dict[str, Any]) -> None:
    state_dir: Path = context["state_dir"]
    barrier = threading.Barrier(8)

    def worker(worker_id: int) -> None:
        svc = SyncLedgerService(state_dir)
        barrier.wait()
        for idx in range(10):
            entry = SyncLedgerEntry(
                source_id=f"doc_t{worker_id}_{idx}",
                part_index=0,
                title=f"Title {worker_id}-{idx}",
                content_hash=f"hash_{worker_id}_{idx}",
                logical_hash=f"hash_{worker_id}_{idx}",
                target_type="notebooklm",
                notebook_slug="nb",
            )
            svc.commit_export_mapping(
                notebook_slug="nb",
                target_type="notebooklm",
                entries=[entry],
                txn_id=f"txn_t{worker_id}_{idx}",
            )

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker, i) for i in range(8)]
        for fut in futures:
            fut.result()


@then("all 80 entries and 80 audit records persist without loss")
def then_verify_80_commits(context: dict[str, Any]) -> None:
    state_dir: Path = context["state_dir"]
    svc = SyncLedgerService(state_dir)
    ledger = svc.load_ledger()
    assert len(ledger.entries) == 80
    lines = [
        json.loads(line)
        for line in svc.audit_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 80


@when("4 subprocesses each commit 10 entries with distinct SyncLedgerService instances")
def when_cross_process_commits(context: dict[str, Any]) -> None:
    state_dir: Path = context["state_dir"]
    script = (
        "import sys\n"
        "from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService\n"
        "state_dir, worker_id = sys.argv[1], sys.argv[2]\n"
        "svc = SyncLedgerService(state_dir)\n"
        "for idx in range(10):\n"
        "    entry = SyncLedgerEntry(\n"
        "        source_id=f'doc_p{worker_id}_{idx}',\n"
        "        part_index=0,\n"
        "        title=f'Title {worker_id}-{idx}',\n"
        "        content_hash=f'hash_{worker_id}_{idx}',\n"
        "        logical_hash=f'hash_{worker_id}_{idx}',\n"
        "        target_type='notebooklm',\n"
        "        notebook_slug='nb',\n"
        "    )\n"
        "    svc.commit_export_mapping(\n"
        "        notebook_slug='nb',\n"
        "        target_type='notebooklm',\n"
        "        entries=[entry],\n"
        "        txn_id=f'txn_p{worker_id}_{idx}',\n"
        "    )\n"
    )
    procs = [
        subprocess.Popen(  # noqa: S603
            [sys.executable, "-c", script, str(state_dir), str(worker_id)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for worker_id in range(4)
    ]
    failures = []
    for proc in procs:
        _out, err = proc.communicate(timeout=60)
        if proc.returncode != 0:
            failures.append((proc.returncode, err))
    assert failures == [], f"Subprocess commit failures: {failures}"


@then("all 40 entries and 40 audit records persist without loss")
def then_verify_40_commits(context: dict[str, Any]) -> None:
    state_dir: Path = context["state_dir"]
    svc = SyncLedgerService(state_dir)
    ledger = svc.load_ledger()
    assert len(ledger.entries) == 40
    lines = [
        json.loads(line)
        for line in svc.audit_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 40


# --- Lock contention timeout ---


@given("a shared temporary ledger directory with its lock file held exclusively")
def given_lock_held_externally(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "contended_ledger"
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / ".sync_ledger.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    _lock_fd_exclusive(fd, timeout=2.0)
    context["state_dir"] = state_dir
    context["lock_fd"] = fd


@when("_ledger_lock is acquired with a short timeout")
def when_acquire_lock_short_timeout(context: dict[str, Any]) -> None:
    svc = SyncLedgerService(context["state_dir"])
    fd: int = context["lock_fd"]
    try:
        with svc._ledger_lock(timeout=0.05):  # noqa: SLF001
            context["exc"] = None
    except (TimeoutError, OSError) as exc:
        context["exc"] = exc
    finally:
        _unlock_fd(fd)
        with suppress(OSError):
            os.close(fd)


@then("a TimeoutError is raised cleanly")
def then_timeout_error_raised(context: dict[str, Any]) -> None:
    exc = context["exc"]
    assert isinstance(exc, TimeoutError), f"Expected TimeoutError, got {exc!r}"


# --- Stray temp files cleanup ---


@given("temporary persistence stores configured to fail during file replacement")
def given_stores_fail_replace(context: dict[str, Any], tmp_path: Path) -> None:
    context["base_dir"] = tmp_path


@when("each store attempts to save valid state")
def when_each_store_saves_and_fails(context: dict[str, Any]) -> None:
    base_dir: Path = context["base_dir"]
    state = IngestionState(
        entries={
            "a": StateEntry(
                source_id="a",
                content_hash=ContentHash.from_payload("a"),
                notebooklm_id="nb-1",
            )
        }
    )
    entry = WatchlistEntry(
        entry_id="w1",
        target_uri="https://example.com",
        title="Example",
        notebook_name="nb",
    )
    errors: list[tuple[str, str]] = []

    with patch.object(Path, "replace", side_effect=OSError("disk full")):
        try:
            JsonStateRepository(base_dir / "state.json").save(state)
        except OSError as exc:
            errors.append(("JsonStateRepository", type(exc).__name__))

        try:
            AtomicJsonStateRepository(base_dir / "atomic.json").save(state)
        except OSError as exc:
            errors.append(("AtomicJsonStateRepository", type(exc).__name__))

        try:
            AtomicWatchlistRepository(base_dir / "watchlist.json").save_entries([entry])
        except OSError as exc:
            errors.append(("AtomicWatchlistRepository", type(exc).__name__))

        try:
            SyncLedgerService(base_dir / "ledger").save_ledger(SyncMappingLedger())
        except OSError as exc:
            errors.append(("SyncLedgerService", type(exc).__name__))

    context["errors"] = errors
    context["leftovers"] = list(base_dir.rglob("*.tmp.*"))


@then("each save propagates the OSError and leaves zero temp files")
def then_no_leftover_tmp(context: dict[str, Any]) -> None:
    assert len(context["errors"]) == 4, f"Expected 4 OSError results, got {context['errors']}"
    assert context["leftovers"] == [], f"Leftover temp files found: {context['leftovers']}"


# --- Windows concurrent lock init EACCES race ---


@given("a simulated Windows zero-byte lock descriptor whose initial byte write raises EACCES")
def given_simulated_win32_eacces_lock(context: dict[str, Any], tmp_path: Path) -> None:
    lock_path = tmp_path / "win_init.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    context["lock_fd"] = fd
    context["try_lock_calls"] = 0


@when("_lock_fd_exclusive acquires the lock")
def when_lock_fd_exclusive_simulated_win32(context: dict[str, Any]) -> None:
    import errno

    fd: int = context["lock_fd"]

    def _fake_try_lock(_fd: int) -> bool:
        context["try_lock_calls"] += 1
        return context["try_lock_calls"] >= 2

    try:
        with (
            patch("notebookbridge.services.sync_ledger.sys.platform", "win32"),
            patch(
                "notebookbridge.services.sync_ledger.os.write",
                side_effect=PermissionError(errno.EACCES, "Permission denied"),
            ),
            patch(
                "notebookbridge.services.sync_ledger._try_lock_fd_once",
                side_effect=_fake_try_lock,
            ),
        ):
            _lock_fd_exclusive(fd, timeout=1.0)
        context["exc"] = None
    except OSError as exc:
        context["exc"] = exc
    finally:
        with suppress(OSError):
            os.close(fd)


@then("the lock acquisition completes cleanly without leaking PermissionError")
def then_lock_acquired_no_permission_error(context: dict[str, Any]) -> None:
    assert context["exc"] is None, f"Unexpected error: {context['exc']!r}"
    assert context["try_lock_calls"] == 2
