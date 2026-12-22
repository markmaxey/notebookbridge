"""JSON-backed persistent store for watchlist entries and baseline content snapshots."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import threading
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import (
    atomic_replace_with_retry,
    reject_json_constant,
)
from notebookbridge.domain.exceptions import StateError, ValidationError
from notebookbridge.domain.watchlist import WatchlistEntry

if TYPE_CHECKING:
    from collections.abc import Sequence


class AtomicWatchlistRepository:
    """Thread-safe repository for watchlist entries and baseline snapshots with atomic writes."""

    def __init__(
        self,
        file_path: str | Path = "watchlist.json",
        snapshots_dir: str | Path | None = None,
    ) -> None:
        self.file_path = Path(file_path)
        if snapshots_dir is None:
            self.snapshots_dir = self.file_path.parent / "snapshots"
        else:
            self.snapshots_dir = Path(snapshots_dir)
        self._lock = threading.RLock()

    @staticmethod
    def _safe_entry_filename(entry_id: str) -> str:
        safe_name = re.sub(r"[^\w\-_.]", "_", entry_id)
        digest = hashlib.sha256(entry_id.encode("utf-8")).hexdigest()[:12]
        prefix = safe_name[:100] if safe_name else "entry"
        return f"{prefix}_{digest}.txt"

    def _parse_entries(self, entries_raw: list[object]) -> list[WatchlistEntry]:
        """Parse and validate raw JSON entry dicts, wrapping errors as StateError."""
        entries: list[WatchlistEntry] = []
        for item in entries_raw:
            if not isinstance(item, dict):
                continue
            try:
                entries.append(WatchlistEntry.from_dict(item))
            except (ValidationError, TypeError, KeyError, ValueError) as exc:
                msg = (
                    f"Watchlist repository file at {self.file_path} is corrupted: "
                    f"invalid entry record: {exc}"
                )
                raise StateError(msg) from exc
        return entries

    def load_entries(self) -> list[WatchlistEntry]:
        """Load and return all configured WatchlistEntry records."""
        with self._lock:
            try:
                with self.file_path.open(encoding="utf-8-sig") as f:
                    data = json.load(f, parse_constant=reject_json_constant)
            except FileNotFoundError:
                return []
            except (json.JSONDecodeError, UnicodeDecodeError, RecursionError, ValueError) as exc:
                msg = (
                    f"Watchlist repository file at {self.file_path} is corrupted "
                    f"or invalid JSON: {exc}"
                )
                raise StateError(msg) from exc
            except OSError as exc:
                if exc.errno == errno.ENOENT:
                    return []
                msg = f"Failed to read watchlist repository file at {self.file_path}: {exc}"
                raise StateError(msg) from exc

            if not isinstance(data, dict):
                msg = (
                    f"Watchlist repository file at {self.file_path} is corrupted: "
                    "root JSON value must be an object."
                )
                raise StateError(msg)

            entries_raw = data.get("entries", [])
            if isinstance(entries_raw, dict):
                entries_raw = list(entries_raw.values())
            elif not isinstance(entries_raw, list):
                msg = (
                    f"Watchlist repository file at {self.file_path} is corrupted: "
                    "'entries' must be a JSON array or object."
                )
                raise StateError(msg)

            return self._parse_entries(entries_raw)

    def save_entries(self, entries: Sequence[WatchlistEntry]) -> None:
        """Persist watchlist entries atomically with fsync and safe temp-file cleanup."""
        with self._lock:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            data = {"entries": [entry.to_dict() for entry in entries]}

            temp_path = self.file_path.parent / f"{self.file_path.name}.tmp.{uuid4().hex}"
            try:
                with temp_path.open("w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, allow_nan=False)
                    f.flush()
                    os.fsync(f.fileno())
                atomic_replace_with_retry(temp_path, self.file_path)
            finally:
                with suppress(OSError):
                    if temp_path.exists():
                        temp_path.unlink()

    def upsert_entry(self, entry: WatchlistEntry) -> WatchlistEntry:
        """Add or update a watchlist entry by entry_id."""
        with self._lock:
            entries = self.load_entries()
            found = False
            for i, existing in enumerate(entries):
                if existing.entry_id == entry.entry_id:
                    entries[i] = entry
                    found = True
                    break
            if not found:
                entries.append(entry)
            self.save_entries(entries)
            return entry

    def get_entry(self, entry_id: str) -> WatchlistEntry | None:
        """Retrieve a single watchlist entry by entry_id."""
        with self._lock:
            for existing in self.load_entries():
                if existing.entry_id == entry_id:
                    return existing
            return None

    def remove_entry(self, entry_id: str) -> bool:
        """Remove a watchlist entry by entry_id and clean up its baseline snapshot."""
        with self._lock:
            entries = self.load_entries()
            new_entries = [e for e in entries if e.entry_id != entry_id]
            if len(new_entries) < len(entries):
                self.save_entries(new_entries)
                snapshot_path = self.snapshots_dir / self._safe_entry_filename(entry_id)
                with suppress(OSError):
                    snapshot_path.unlink(missing_ok=True)
                return True
            return False

    def save_baseline(self, entry_id: str, content: str) -> Path:
        """Write baseline document snapshot atomically and return target Path."""
        with self._lock:
            self.snapshots_dir.mkdir(parents=True, exist_ok=True)
            filename = self._safe_entry_filename(entry_id)
            target_path = self.snapshots_dir / filename
            temp_path = self.snapshots_dir / f"{filename}.tmp.{uuid4().hex}"
            try:
                with temp_path.open("w", encoding="utf-8") as f:
                    f.write(content)
                    f.flush()
                    os.fsync(f.fileno())
                atomic_replace_with_retry(temp_path, target_path)
                return target_path
            finally:
                with suppress(OSError):
                    if temp_path.exists():
                        temp_path.unlink()

    def load_baseline(self, entry_id: str) -> str | None:
        """Load baseline document snapshot for an entry if available."""
        with self._lock:
            filename = self._safe_entry_filename(entry_id)
            target_path = self.snapshots_dir / filename
            if target_path.is_symlink():
                msg = f"Watchlist baseline snapshot at {target_path} must not be a symlink."
                raise StateError(msg)
            resolved_dir = self.snapshots_dir.resolve()
            if not target_path.resolve().is_relative_to(resolved_dir):
                msg = f"Watchlist baseline snapshot path escapes snapshots directory: {target_path}"
                raise StateError(msg)
            try:
                return target_path.read_text(encoding="utf-8")
            except FileNotFoundError:
                return None
            except UnicodeDecodeError as exc:
                msg = f"Watchlist baseline snapshot at {target_path} is not valid UTF-8: {exc}"
                raise StateError(msg) from exc
            except OSError as exc:
                if exc.errno == errno.ENOENT:
                    return None
                msg = f"Failed to read watchlist baseline snapshot at {target_path}: {exc}"
                raise StateError(msg) from exc
