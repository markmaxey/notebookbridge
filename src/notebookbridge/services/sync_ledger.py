"""Bipartite SyncLedgerService for multi-notebook compaction tracking and state migration."""

from __future__ import annotations

import errno
import json
import os
import sys
import threading
import time
import urllib.parse
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import (
    AtomicJsonStateRepository,
    atomic_replace_with_retry,
    reject_json_constant,
)
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import normalize_source_id_key

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

_PROCESS_LOCKS_GUARD = threading.Lock()
_PROCESS_LOCKS: dict[str, threading.RLock] = {}
_THREAD_LOCK_STATE = threading.local()


def _lock_key(lock_path: Path) -> str:
    """Return a canonical case-normalized key for lock_path."""
    return os.path.normcase(str(lock_path.resolve(strict=False)))


def _get_process_lock(lock_path: Path) -> threading.RLock:
    """Return a process-wide re-entrant lock keyed by the canonical lock file path."""
    key = _lock_key(lock_path)
    with _PROCESS_LOCKS_GUARD:
        lock = _PROCESS_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PROCESS_LOCKS[key] = lock
        return lock


def _try_lock_fd_once(fd: int) -> bool:
    """Attempt a single non-blocking exclusive advisory OS lock; return True if acquired."""
    if sys.platform == "win32":
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return False
            raise
        return True

    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _lock_fd_exclusive(fd: int, timeout: float = 30.0) -> None:
    """Acquire an exclusive non-blocking advisory OS lock with bounded retry backoff."""
    if sys.platform == "win32" and os.fstat(fd).st_size == 0:
        try:
            os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
        except OSError as exc:
            # Another process may have already initialized and locked byte 0 on Windows.
            if exc.errno not in (errno.EACCES, errno.EAGAIN):
                raise
    deadline = time.monotonic() + timeout
    attempt = 0
    while not _try_lock_fd_once(fd):
        if time.monotonic() >= deadline:
            msg = f"Timed out acquiring ledger lock after {timeout:.1f}s"
            raise TimeoutError(msg)
        time.sleep(min(0.001 * (2 ** min(attempt, 5)), 0.02))
        attempt += 1


def _unlock_fd(fd: int) -> None:
    """Release an advisory OS lock held on fd."""
    if sys.platform == "win32":
        with suppress(OSError):
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        with suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)


@dataclass(frozen=True)
class TargetLinkRecord:
    """Record representing a link between a source document and a target destination."""

    target_type: str
    target_destination_id: str
    target_destination_name: str
    sync_direction: str
    last_synced_at: str
    origin_provider: str = ""
    origin_uri: str = ""


@dataclass
class SyncLedgerEntry:
    """Immutable or mutable record tracking mapping of a source part to a notebook target."""

    source_id: str
    part_index: int
    title: str
    content_hash: str
    logical_hash: str
    target_type: str
    notebook_slug: str
    bundle_id: str | None = None
    remote_source_id: str | None = None
    last_synced_at: str = ""
    locally_deleted: bool = False
    origin_provider: str = "local"
    origin_uri: str = ""
    target_destination_id: str = ""
    target_destination_name: str = ""
    sync_direction: str = "push"
    remote_updated_at: str = ""

    def __post_init__(self) -> None:
        if not self.target_destination_id and self.notebook_slug:
            self.target_destination_id = self.notebook_slug
        if not self.target_destination_name and self.notebook_slug:
            self.target_destination_name = self.notebook_slug
        if not self.notebook_slug and self.target_destination_name:
            self.notebook_slug = self.target_destination_name
        if not self.notebook_slug and self.target_destination_id:
            self.notebook_slug = self.target_destination_id


@dataclass
class BundleManifest:
    """Manifest tracking remote bundle composition and lifecycle state."""

    bundle_id: str
    generation: int
    remote_source_id: str | None
    member_source_ids: list[str]
    member_content_hashes: dict[str, str]
    word_count: int
    pending_delete: bool = False


@dataclass
class LedgerAuditRecord:
    """Transaction audit record recorded into append-only ledger_audit.jsonl."""

    txn_id: str
    action: str
    notebook_slug: str
    bundle_id: str
    remote_source_id: str
    status: str
    timestamp: str


@dataclass
class SyncMappingLedger:
    """Bipartite ledger storing source part entries and composite bundle manifests."""

    schema_version: int = 2
    entries: dict[str, SyncLedgerEntry] = field(default_factory=dict)
    bundles: dict[str, BundleManifest] = field(default_factory=dict)


def make_entry_key(
    normalized_source_id: str, part_index: int, target_type: str, notebook_slug: str
) -> str:
    """Generate unambiguous URL-encoded bipartite ledger key for a source part entry."""
    parts = [
        urllib.parse.quote(str(normalized_source_id), safe=""),
        urllib.parse.quote(str(part_index), safe=""),
        urllib.parse.quote(str(target_type), safe=""),
        urllib.parse.quote(str(notebook_slug), safe=""),
    ]
    return "::".join(parts)


def make_bundle_key(target_type: str, notebook_slug: str, bundle_id: str) -> str:
    """Generate unambiguous URL-encoded bipartite ledger key for a bundle manifest."""
    parts = [
        urllib.parse.quote(str(target_type), safe=""),
        urllib.parse.quote(str(notebook_slug), safe=""),
        urllib.parse.quote(str(bundle_id), safe=""),
    ]
    return "::".join(parts)


def _import_state_file_entries(
    file_path: Path,
    slug: str,
    entries: dict[str, SyncLedgerEntry],
    bundles: dict[str, BundleManifest],
) -> None:
    """Read a legacy state.json file and populate bipartite entries and bundles."""
    if not file_path.is_file():
        return
    repo = AtomicJsonStateRepository(file_path)
    try:
        legacy_state = repo.load()
    except (json.JSONDecodeError, OSError, StateError):
        return

    for state_entry in legacy_state.entries.values():
        legacy_bundle_id = f"legacy_{state_entry.notebooklm_id or state_entry.source_id}"
        entry = SyncLedgerEntry(
            source_id=state_entry.source_id,
            part_index=0,
            title=Path(state_entry.source_id).stem or state_entry.source_id,
            content_hash=str(state_entry.content_hash),
            logical_hash=str(state_entry.logical_hash or state_entry.content_hash),
            target_type="notebooklm",
            notebook_slug=slug,
            bundle_id=legacy_bundle_id,
            remote_source_id=state_entry.notebooklm_id or None,
            last_synced_at=state_entry.last_synced_at,
            locally_deleted=False,
            origin_provider="local",
            origin_uri="",
            target_destination_id=slug,
            target_destination_name=slug,
            sync_direction="push",
            remote_updated_at="",
        )
        ekey = make_entry_key(
            normalize_source_id_key(state_entry.source_id),
            0,
            "notebooklm",
            slug,
        )
        entries[ekey] = entry

        bkey = make_bundle_key("notebooklm", slug, legacy_bundle_id)
        if bkey not in bundles:
            bundles[bkey] = BundleManifest(
                bundle_id=legacy_bundle_id,
                generation=1,
                remote_source_id=state_entry.notebooklm_id or None,
                member_source_ids=[state_entry.source_id],
                member_content_hashes={state_entry.source_id: str(state_entry.content_hash)},
                word_count=0,
                pending_delete=False,
            )
        else:
            b = bundles[bkey]
            if state_entry.source_id not in b.member_source_ids:
                b.member_source_ids.append(state_entry.source_id)
            b.member_content_hashes[state_entry.source_id] = str(state_entry.content_hash)


def _parse_ledger_int(value: object, default: int, field_name: str, ledger_file: Path) -> int:
    """Parse an integer ledger field strictly, rejecting booleans and non-numeric values."""
    if value is None:
        return default
    if isinstance(value, bool):
        msg = (
            f"Sync ledger file at {ledger_file} is corrupted: "
            f"'{field_name}' must be an integer, got boolean."
        )
        raise StateError(msg)
    if not isinstance(value, int | str | float):
        msg = f"Sync ledger file at {ledger_file} is corrupted: '{field_name}' must be an integer."
        raise StateError(msg)
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        msg = f"Sync ledger file at {ledger_file} is corrupted: '{field_name}' must be an integer."
        raise StateError(msg) from exc


def _require_ledger_dict(value: object, field_name: str, ledger_file: Path) -> dict[str, Any]:
    """Ensure a ledger JSON field is an object."""
    if not isinstance(value, dict):
        msg = (
            f"Sync ledger file at {ledger_file} is corrupted: '{field_name}' must be a JSON object."
        )
        raise StateError(msg)
    return value


def _parse_ledger_str(value: object, default: str = "") -> str:
    """Coerce a ledger JSON scalar to string, returning default for None."""
    return default if value is None else str(value)


def _parse_ledger_bool(value: object) -> bool:
    """Parse a ledger boolean field without treating 'false' as True."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def _require_ledger_list(value: object, field_name: str, ledger_file: Path) -> list[Any]:
    """Ensure a ledger JSON field is an array."""
    if not isinstance(value, list):
        msg = (
            f"Sync ledger file at {ledger_file} is corrupted: '{field_name}' must be a JSON array."
        )
        raise StateError(msg)
    return value


class SyncLedgerService:
    """Service managing the bipartite sync ledger, audit trail, and legacy state migration."""

    def __init__(self, state_dir: Path | str) -> None:
        self.state_dir = Path(state_dir)
        self.ledger_file = self.state_dir / "sync_ledger.json"
        self.audit_file = self.state_dir / "ledger_audit.jsonl"
        self._lock_file = self.state_dir / ".sync_ledger.lock"
        self._lock = threading.RLock()

    @contextmanager
    def _ledger_lock(self, timeout: float = 30.0) -> Generator[None]:
        """Acquire both an in-process per-path RLock and a cross-process advisory file lock."""
        # Create state_dir before resolving so Windows 8.3 short paths and casing
        # resolve identically for every thread entering the lock concurrently.
        self.state_dir.mkdir(parents=True, exist_ok=True)
        resolved_key = _lock_key(self._lock_file)
        proc_lock = _get_process_lock(self._lock_file)

        with proc_lock:
            depths: dict[str, int] = getattr(_THREAD_LOCK_STATE, "depths", None) or {}
            current_depth = depths.get(resolved_key, 0)
            if current_depth > 0:
                depths[resolved_key] = current_depth + 1
                _THREAD_LOCK_STATE.depths = depths
                try:
                    yield
                finally:
                    depths[resolved_key] = current_depth
                return

            fd = os.open(self._lock_file, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                _lock_fd_exclusive(fd, timeout=timeout)
                depths[resolved_key] = 1
                _THREAD_LOCK_STATE.depths = depths
                try:
                    yield
                finally:
                    depths.pop(resolved_key, None)
                    _unlock_fd(fd)
            finally:
                with suppress(OSError):
                    os.close(fd)

    def load_ledger(self) -> SyncMappingLedger:
        """Load active ledger, running one-way migration if sync_ledger.json is absent."""
        with self._ledger_lock():
            if not self.ledger_file.exists():
                return self.migrate_from_legacy_state()

            if self.ledger_file.is_dir():
                msg = f"Sync ledger path at {self.ledger_file} is a directory, not a file."
                raise StateError(msg)

            try:
                with self.ledger_file.open(encoding="utf-8") as f:
                    data = json.load(f, parse_constant=reject_json_constant)
            except (json.JSONDecodeError, UnicodeDecodeError, RecursionError, ValueError) as exc:
                msg = f"Sync ledger file at {self.ledger_file} is corrupted or invalid JSON: {exc}"
                raise StateError(msg) from exc
            except OSError:
                return SyncMappingLedger()

            root = _require_ledger_dict(data, "root", self.ledger_file)
            raw_entries = _require_ledger_dict(root.get("entries", {}), "entries", self.ledger_file)
            raw_bundles = _require_ledger_dict(root.get("bundles", {}), "bundles", self.ledger_file)

            schema_version = _parse_ledger_int(
                root.get("schema_version", 2), 2, "schema_version", self.ledger_file
            )
            entries: dict[str, SyncLedgerEntry] = {}
            for k, raw in raw_entries.items():
                if isinstance(raw, dict):
                    dest_id = str(
                        raw.get("target_destination_id") or raw.get("notebook_slug") or ""
                    )
                    dest_name = str(
                        raw.get("target_destination_name") or raw.get("notebook_slug") or ""
                    )
                    nb_slug = str(raw.get("notebook_slug") or dest_id or "default")
                    raw_content_hash = _parse_ledger_str(raw.get("content_hash"))
                    raw_logical_hash = raw.get("logical_hash", raw_content_hash)
                    entries[k] = SyncLedgerEntry(
                        source_id=_parse_ledger_str(raw.get("source_id")),
                        part_index=_parse_ledger_int(
                            raw.get("part_index", 0), 0, "part_index", self.ledger_file
                        ),
                        title=_parse_ledger_str(raw.get("title")),
                        content_hash=raw_content_hash,
                        logical_hash=_parse_ledger_str(raw_logical_hash, raw_content_hash),
                        target_type=_parse_ledger_str(raw.get("target_type"), "notebooklm"),
                        notebook_slug=nb_slug,
                        bundle_id=raw.get("bundle_id"),
                        remote_source_id=raw.get("remote_source_id"),
                        last_synced_at=_parse_ledger_str(raw.get("last_synced_at")),
                        locally_deleted=_parse_ledger_bool(raw.get("locally_deleted", False)),
                        origin_provider=_parse_ledger_str(raw.get("origin_provider"), "local"),
                        origin_uri=_parse_ledger_str(raw.get("origin_uri")),
                        target_destination_id=dest_id,
                        target_destination_name=dest_name,
                        sync_direction=_parse_ledger_str(raw.get("sync_direction"), "push"),
                        remote_updated_at=_parse_ledger_str(raw.get("remote_updated_at")),
                    )

            bundles: dict[str, BundleManifest] = {}
            for k, raw in raw_bundles.items():
                if isinstance(raw, dict):
                    member_ids = _require_ledger_list(
                        raw.get("member_source_ids", []), "member_source_ids", self.ledger_file
                    )
                    member_hashes = _require_ledger_dict(
                        raw.get("member_content_hashes", {}),
                        "member_content_hashes",
                        self.ledger_file,
                    )
                    bundles[k] = BundleManifest(
                        bundle_id=_parse_ledger_str(raw.get("bundle_id")),
                        generation=_parse_ledger_int(
                            raw.get("generation", 1), 1, "generation", self.ledger_file
                        ),
                        remote_source_id=raw.get("remote_source_id"),
                        member_source_ids=list(member_ids),
                        member_content_hashes=dict(member_hashes),
                        word_count=_parse_ledger_int(
                            raw.get("word_count", 0), 0, "word_count", self.ledger_file
                        ),
                        pending_delete=_parse_ledger_bool(raw.get("pending_delete", False)),
                    )

            return SyncMappingLedger(
                schema_version=schema_version, entries=entries, bundles=bundles
            )

    def save_ledger(self, ledger: SyncMappingLedger) -> Path:
        """Atomically persist ledger to sync_ledger.json with fsync and safe temp cleanup."""
        with self._ledger_lock():
            self.state_dir.mkdir(parents=True, exist_ok=True)
            data = {
                "schema_version": ledger.schema_version,
                "entries": {k: asdict(v) for k, v in ledger.entries.items()},
                "bundles": {k: asdict(v) for k, v in ledger.bundles.items()},
            }
            content = json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False)
            temp_path = self.state_dir / f"sync_ledger.json.tmp.{uuid4().hex}"
            try:
                with temp_path.open("w", encoding="utf-8") as f:
                    f.write(content)
                    f.flush()
                    os.fsync(f.fileno())
                atomic_replace_with_retry(temp_path, self.ledger_file)
            finally:
                with suppress(OSError):
                    if temp_path.exists():
                        temp_path.unlink()
            return self.ledger_file

    def append_audit(self, record: LedgerAuditRecord) -> None:
        """Append a transaction record line to ledger_audit.jsonl."""
        with self._ledger_lock():
            self.state_dir.mkdir(parents=True, exist_ok=True)
            line = json.dumps(asdict(record), ensure_ascii=True, allow_nan=False)
            with self.audit_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def commit_export_mapping(
        self,
        notebook_slug: str,
        target_type: str,
        entries: Sequence[SyncLedgerEntry],
        bundles: Sequence[BundleManifest] = (),
        txn_id: str | None = None,
    ) -> SyncMappingLedger:
        """Commit export mapping entries and bundles for a notebook target with audit log."""
        with self._ledger_lock():
            ledger = self.load_ledger()
            txn = txn_id or f"txn_{uuid4().hex[:12]}"
            now = datetime.now(UTC).isoformat()

            for entry in entries:
                if not entry.target_destination_id and entry.notebook_slug:
                    entry.target_destination_id = entry.notebook_slug
                if not entry.target_destination_name and entry.notebook_slug:
                    entry.target_destination_name = entry.notebook_slug
                norm_id = normalize_source_id_key(entry.source_id)
                dest_key = entry.target_destination_id or entry.notebook_slug
                k = make_entry_key(norm_id, entry.part_index, entry.target_type, dest_key)
                ledger.entries[k] = entry

            for bundle in bundles:
                bk = make_bundle_key(target_type, notebook_slug, bundle.bundle_id)
                ledger.bundles[bk] = bundle

            self.save_ledger(ledger)

            if bundles:
                for bundle in bundles:
                    self.append_audit(
                        LedgerAuditRecord(
                            txn_id=txn,
                            action="commit_export",
                            notebook_slug=notebook_slug,
                            bundle_id=bundle.bundle_id,
                            remote_source_id=bundle.remote_source_id or "",
                            status="COMMITTED",
                            timestamp=now,
                        )
                    )
            elif entries:
                for entry in entries:
                    self.append_audit(
                        LedgerAuditRecord(
                            txn_id=txn,
                            action="commit_export",
                            notebook_slug=notebook_slug,
                            bundle_id=entry.bundle_id or "",
                            remote_source_id=entry.remote_source_id or "",
                            status="COMMITTED",
                            timestamp=now,
                        )
                    )
            else:
                self.append_audit(
                    LedgerAuditRecord(
                        txn_id=txn,
                        action="commit_export",
                        notebook_slug=notebook_slug,
                        bundle_id="",
                        remote_source_id="",
                        status="COMMITTED",
                        timestamp=now,
                    )
                )

            return ledger

    def get_linked_targets(self, source_id: str) -> tuple[TargetLinkRecord, ...]:
        """Return all active target destination linkages for a source ID."""
        ledger = self.load_ledger()
        norm_source_id = normalize_source_id_key(source_id)
        linked: list[TargetLinkRecord] = []
        seen: set[tuple[str, str]] = set()

        for entry in ledger.entries.values():
            if not entry.locally_deleted and (
                entry.source_id == source_id
                or normalize_source_id_key(entry.source_id) == norm_source_id
            ):
                dest_id = entry.target_destination_id or entry.notebook_slug
                dest_name = entry.target_destination_name or entry.notebook_slug
                key = (entry.target_type, dest_id)
                if key not in seen:
                    seen.add(key)
                    linked.append(
                        TargetLinkRecord(
                            target_type=entry.target_type,
                            target_destination_id=dest_id,
                            target_destination_name=dest_name,
                            sync_direction=entry.sync_direction,
                            last_synced_at=entry.last_synced_at,
                            origin_provider=entry.origin_provider,
                            origin_uri=entry.origin_uri,
                        )
                    )

        return tuple(linked)

    def get_linked_notebooks(self, source_id: str) -> tuple[str, ...]:
        """Return a sorted tuple of distinct notebook slugs linked to an active source ID."""
        ledger = self.load_ledger()
        norm_source_id = normalize_source_id_key(source_id)
        linked: set[str] = set()

        for entry in ledger.entries.values():
            slug = (
                entry.notebook_slug or entry.target_destination_name or entry.target_destination_id
            )
            if (
                not entry.locally_deleted
                and slug
                and (
                    entry.source_id == source_id
                    or normalize_source_id_key(entry.source_id) == norm_source_id
                )
            ):
                linked.add(slug)

        return tuple(sorted(linked))

    def mark_pending_delete(
        self,
        target_type: str,
        notebook_slug: str,
        bundle_id: str,
        replacement_bundle: BundleManifest | None = None,
    ) -> SyncMappingLedger:
        """Mark a bundle as pending deletion during two-phase selective remote removal."""
        with self._ledger_lock():
            ledger = self.load_ledger()
            bk = make_bundle_key(target_type, notebook_slug, bundle_id)
            remote_source_id = ""

            if bk in ledger.bundles:
                ledger.bundles[bk].pending_delete = True
                remote_source_id = ledger.bundles[bk].remote_source_id or ""

            if replacement_bundle is not None:
                rep_k = make_bundle_key(target_type, notebook_slug, replacement_bundle.bundle_id)
                ledger.bundles[rep_k] = replacement_bundle

            self.save_ledger(ledger)

            txn = f"txn_{uuid4().hex[:12]}"
            now = datetime.now(UTC).isoformat()
            self.append_audit(
                LedgerAuditRecord(
                    txn_id=txn,
                    action="mark_pending_delete",
                    notebook_slug=notebook_slug,
                    bundle_id=bundle_id,
                    remote_source_id=remote_source_id,
                    status="PENDING_DELETE",
                    timestamp=now,
                )
            )
            return ledger

    def clear_pending_delete(
        self, target_type: str, notebook_slug: str, bundle_id: str
    ) -> SyncMappingLedger:
        """Clear a pending delete by removing the finalized bundle from the active ledger."""
        with self._ledger_lock():
            ledger = self.load_ledger()
            bk = make_bundle_key(target_type, notebook_slug, bundle_id)
            removed = ledger.bundles.pop(bk, None)
            remote_source_id = (removed.remote_source_id or "") if removed else ""

            self.save_ledger(ledger)

            txn = f"txn_{uuid4().hex[:12]}"
            now = datetime.now(UTC).isoformat()
            self.append_audit(
                LedgerAuditRecord(
                    txn_id=txn,
                    action="clear_pending_delete",
                    notebook_slug=notebook_slug,
                    bundle_id=bundle_id,
                    remote_source_id=remote_source_id,
                    status="CLEARED",
                    timestamp=now,
                )
            )
            return ledger

    def migrate_from_legacy_state(self, state_dir: Path | None = None) -> SyncMappingLedger:
        """Import legacy v1 state.json files under 'default' and notebooks/<slug>/ under <slug>."""
        with self._ledger_lock():
            target_dir = Path(state_dir) if state_dir is not None else self.state_dir
            entries: dict[str, SyncLedgerEntry] = {}
            bundles: dict[str, BundleManifest] = {}

            notebooks_dir = target_dir / "notebooks"
            if notebooks_dir.is_dir():
                for slug_dir in sorted(notebooks_dir.iterdir()):
                    if slug_dir.is_dir():
                        _import_state_file_entries(
                            slug_dir / "state.json", slug_dir.name, entries, bundles
                        )

            root_state_path = target_dir / "state.json"
            if root_state_path.is_file():
                _import_state_file_entries(root_state_path, "default", entries, bundles)

            ledger = SyncMappingLedger(schema_version=2, entries=entries, bundles=bundles)
            self.save_ledger(ledger)
            return ledger
