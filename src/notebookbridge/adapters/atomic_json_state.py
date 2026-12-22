"""JSON-backed implementation of StateRepository with strict atomic write and fsync semantics."""

import errno
import json
import os
import threading
from contextlib import suppress
from pathlib import Path
from typing import Never
from uuid import uuid4

from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import (
    IngestionState,
    StateEntry,
    StateRepository,
    normalize_source_id_key,
)

_PATH_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}


def get_path_lock(path: Path) -> threading.RLock:
    """Return a shared in-process RLock keyed by resolved file path."""
    key = os.path.normcase(str(path.resolve(strict=False)))
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock


def reject_json_constant(token: str) -> Never:
    """Reject non-standard JSON constants such as NaN, Infinity, and -Infinity."""
    msg = f"Invalid non-standard JSON constant: {token}"
    raise ValueError(msg)


_DEFAULT_RETRY_BACKOFF: tuple[float, ...] = (
    (0.02, 0.04, 0.08, 0.16, 0.25, 0.35, 0.50, 0.75, 1.0, 1.25)
    if os.name == "nt"
    else (0.02, 0.04, 0.08, 0.16, 0.25, 0.35, 0.50)
)


def atomic_replace_with_retry(
    temp_path: Path,
    target_path: Path,
    backoff_delays: tuple[float, ...] = _DEFAULT_RETRY_BACKOFF,
) -> None:
    """Atomically replace target_path with temp_path, retrying on Windows PermissionError."""
    lock = get_path_lock(target_path)
    for delay in backoff_delays:
        try:
            with lock:
                temp_path.replace(target_path)
        except PermissionError:
            threading.Event().wait(delay)
        else:
            return
    with lock:
        temp_path.replace(target_path)


def _open_read_with_retry(
    path: Path,
    encoding: str = "utf-8-sig",
    backoff_delays: tuple[float, ...] = _DEFAULT_RETRY_BACKOFF,
) -> str:
    """Read text from path, retrying transient Windows PermissionError during atomic replace."""
    lock = get_path_lock(path)
    for delay in backoff_delays:
        try:
            with lock:
                return path.read_text(encoding=encoding)
        except PermissionError:
            threading.Event().wait(delay)
    with lock:
        return path.read_text(encoding=encoding)


_replace_with_retry = atomic_replace_with_retry


class AtomicJsonStateRepository(StateRepository):
    """Persists IngestionState aggregate atomically with fsync and safe temp-file cleanup."""

    def __init__(self, file_path: str | Path = "state.json") -> None:
        self.file_path = Path(file_path)

    def load(self) -> IngestionState:
        """Load and return the current IngestionState aggregate from state file."""
        try:
            raw_text = _open_read_with_retry(self.file_path, encoding="utf-8-sig")
            data = json.loads(raw_text, parse_constant=reject_json_constant)
        except FileNotFoundError:
            return IngestionState()
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError, ValueError) as exc:
            msg = f"State repository file at {self.file_path} is corrupted or invalid JSON: {exc}"
            raise StateError(msg) from exc
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                return IngestionState()
            msg = f"Failed to read state repository file at {self.file_path}: {exc}"
            raise StateError(msg) from exc

        if not isinstance(data, dict):
            msg = (
                f"State repository file at {self.file_path} is corrupted: "
                "root JSON value must be an object."
            )
            raise StateError(msg)

        entries_raw = data.get("entries", {})
        if not isinstance(entries_raw, dict):
            msg = (
                f"State repository file at {self.file_path} is corrupted: "
                "'entries' must be a JSON object."
            )
            raise StateError(msg)
        entries: dict[str, StateEntry] = {}
        for source_id, raw_entry in entries_raw.items():
            if isinstance(raw_entry, dict):
                norm_key = normalize_source_id_key(source_id)
                c_hash = raw_entry.get("content_hash", "")
                l_hash = raw_entry.get("logical_hash") or c_hash
                url = raw_entry.get("url", "")
                entries[norm_key] = StateEntry(
                    source_id=raw_entry.get("source_id", source_id),
                    content_hash=c_hash,
                    notebooklm_id=raw_entry.get("notebooklm_id", ""),
                    last_synced_at=raw_entry.get("last_synced_at", ""),
                    url=url,
                    logical_hash=l_hash,
                )

        return IngestionState(entries=entries)

    def save(self, state: IngestionState) -> None:
        """Persist the IngestionState aggregate atomically via temporary file replacement.

        Writes JSON to a unique temporary file, flushes buffers, executes os.fsync to guarantee
        flush to physical storage, and performs atomic replacement via Path.replace().
        Cleans up temporary files on any failure.
        """
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "entries": {
                normalize_source_id_key(source_id): {
                    "source_id": entry.source_id,
                    "content_hash": str(entry.content_hash),
                    "logical_hash": str(entry.logical_hash or entry.content_hash),
                    "url": entry.url,
                    "notebooklm_id": entry.notebooklm_id,
                    "last_synced_at": entry.last_synced_at,
                }
                for source_id, entry in state.entries.items()
            }
        }

        temp_path = self.file_path.parent / f"{self.file_path.name}.tmp.{uuid4().hex}"
        try:
            with temp_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            _replace_with_retry(temp_path, self.file_path)
        finally:
            with suppress(OSError):
                if temp_path.exists():
                    temp_path.unlink()
