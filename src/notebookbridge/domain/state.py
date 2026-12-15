"""Ingestion state aggregate root and repository protocol for NotebookLM."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Protocol, runtime_checkable

from notebookbridge.domain.models import HASH_HEX_REGEX, ContentHash


def _coerce_content_hash(val: ContentHash | str) -> ContentHash:
    """Coerce a string or ContentHash instance into a validated ContentHash."""
    if isinstance(val, ContentHash):
        return val
    stripped = val.strip().lower()
    if HASH_HEX_REGEX.match(stripped):
        return ContentHash.from_string(stripped)
    return ContentHash.from_payload(val)


def normalize_source_id_key(source_id: str) -> str:
    """Normalize a source ID key for cross-OS state dictionary indexing."""
    cleaned = source_id.strip()
    if not cleaned or "://" in cleaned:
        return cleaned

    forward = cleaned.replace("\\", "/")
    m = re.match(r"^([a-zA-Z]:)(.*)$", forward)
    if not m:
        return PurePosixPath(forward).as_posix()

    drive, rest = m.group(1), m.group(2)
    if not rest or rest == "/":
        return f"{drive}/"
    norm_rest = PurePosixPath(rest).as_posix()
    if norm_rest == ".":
        return f"{drive}/"
    prefix = "" if norm_rest.startswith("/") else "/"
    return f"{drive}{prefix}{norm_rest}"


@dataclass(frozen=True)
class StateEntry:
    """Immutable record tracking state for a single ingested source."""

    source_id: str
    content_hash: ContentHash
    notebooklm_id: str
    last_synced_at: str = ""
    url: str = ""
    logical_hash: ContentHash | None = None

    def __post_init__(self) -> None:
        if isinstance(self.content_hash, str):
            object.__setattr__(self, "content_hash", _coerce_content_hash(self.content_hash))
        if not self.last_synced_at:
            object.__setattr__(self, "last_synced_at", datetime.now(UTC).isoformat())
        if self.logical_hash is not None:
            if isinstance(self.logical_hash, str):
                object.__setattr__(self, "logical_hash", _coerce_content_hash(self.logical_hash))
        else:
            object.__setattr__(self, "logical_hash", self.content_hash)

    @property
    def notebooklm_source_id(self) -> str:
        """Alias for notebooklm_id."""
        return self.notebooklm_id

    @property
    def last_updated_at(self) -> str:
        """Alias for last_synced_at."""
        return self.last_synced_at

    @property
    def payload_hash(self) -> str:
        """Alias for content_hash string representation."""
        return str(self.content_hash)


@dataclass(frozen=True)
class SourceState(StateEntry):
    """Immutable record tracking state for a single source (subclass of StateEntry)."""

    def __init__(  # noqa: PLR0913
        self,
        source_id: str,
        payload_hash: str | ContentHash = "",
        notebooklm_id: str = "",
        last_updated_at: str = "",
        url: str = "",
        content_hash: ContentHash | str | None = None,
        last_synced_at: str = "",
        logical_hash: ContentHash | str | None = None,
    ) -> None:
        c_hash_raw = content_hash if content_hash is not None else payload_hash
        c_hash = _coerce_content_hash(c_hash_raw) if c_hash_raw else ContentHash.from_payload("")
        synced_at = last_updated_at or last_synced_at or datetime.now(UTC).isoformat()
        l_hash = _coerce_content_hash(logical_hash) if logical_hash is not None else c_hash
        object.__setattr__(self, "source_id", source_id)
        object.__setattr__(self, "content_hash", c_hash)
        object.__setattr__(self, "notebooklm_id", notebooklm_id)
        object.__setattr__(self, "last_synced_at", synced_at)
        object.__setattr__(self, "url", url)
        object.__setattr__(self, "logical_hash", l_hash)


@dataclass
class IngestionState:
    """Aggregate root tracking mapped source IDs, payload hashes, and NotebookLM IDs."""

    entries: dict[str, StateEntry] = field(default_factory=dict)

    @property
    def sources(self) -> dict[str, StateEntry]:
        """Alias for entries dictionary."""
        return self.entries

    def register_source(  # noqa: PLR0913
        self,
        source_id: str,
        content_hash: ContentHash | str,
        notebooklm_id: str,
        last_synced_at: str | None = None,
        *,
        url: str = "",
        logical_hash: ContentHash | str | None = None,
    ) -> StateEntry:
        """Register or update ingestion state for a source document."""
        c_hash = _coerce_content_hash(content_hash)
        l_hash = _coerce_content_hash(logical_hash) if logical_hash is not None else c_hash
        entry = StateEntry(
            source_id=source_id,
            content_hash=c_hash,
            notebooklm_id=notebooklm_id,
            last_synced_at=last_synced_at or "",
            url=url,
            logical_hash=l_hash,
        )
        self.entries[normalize_source_id_key(source_id)] = entry
        return entry

    def is_present(self, source_id: str) -> bool:
        """Check if a source_id is present in state."""
        return normalize_source_id_key(source_id) in self.entries

    def has_source(self, source_id: str) -> bool:
        """Alias for is_present."""
        return self.is_present(source_id)

    def get_entry(self, source_id: str) -> StateEntry | None:
        """Retrieve StateEntry for source_id, or None if not registered."""
        return self.entries.get(normalize_source_id_key(source_id))

    def is_synced(self, source_id: str, content_hash: ContentHash | str) -> bool:
        """Check if source_id exists in state and its content hash matches."""
        entry = self.get_entry(source_id)
        if entry is None:
            return False
        c_hash = _coerce_content_hash(content_hash)
        return entry.content_hash == c_hash

    def __contains__(self, source_id: str) -> bool:
        return self.is_present(source_id)


@runtime_checkable
class StateRepository(Protocol):
    """Abstract protocol defining persistence operations for IngestionState aggregates."""

    def load(self) -> IngestionState:
        """Load and return the current IngestionState aggregate."""
        ...

    def save(self, state: IngestionState) -> None:
        """Persist the IngestionState aggregate."""
        ...
