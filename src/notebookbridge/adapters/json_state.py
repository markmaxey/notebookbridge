"""JSON-backed implementation of StateRepository with atomic write semantics."""

import errno
import json
import os
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import (
    _open_read_with_retry,
    atomic_replace_with_retry,
    reject_json_constant,
)
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import (
    IngestionState,
    StateEntry,
    StateRepository,
    normalize_source_id_key,
)


class JsonStateRepository(StateRepository):
    """Persists IngestionState to a JSON file atomically using temporary file replacement."""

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
                entry_source_id = raw_entry.get("source_id", source_id)
                entry_hash = raw_entry.get("content_hash", "")
                entry_nlm_id = raw_entry.get("notebooklm_id", "")
                entry_synced_at = raw_entry.get("last_synced_at", "")
                if not all(
                    isinstance(val, str)
                    for val in (entry_source_id, entry_hash, entry_nlm_id, entry_synced_at)
                ):
                    msg = (
                        f"State repository file at {self.file_path} is corrupted: "
                        f"entry '{source_id}' fields must be strings."
                    )
                    raise StateError(msg)
                norm_key = normalize_source_id_key(source_id)
                entries[norm_key] = StateEntry(
                    source_id=entry_source_id,
                    content_hash=entry_hash,
                    notebooklm_id=entry_nlm_id,
                    last_synced_at=entry_synced_at,
                )

        return IngestionState(entries=entries)

    def save(self, state: IngestionState) -> None:
        """Persist the IngestionState aggregate atomically via temporary file replacement."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "entries": {
                normalize_source_id_key(source_id): {
                    "source_id": entry.source_id,
                    "content_hash": str(entry.content_hash),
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
            atomic_replace_with_retry(temp_path, self.file_path)
        finally:
            with suppress(OSError):
                if temp_path.exists():
                    temp_path.unlink()
