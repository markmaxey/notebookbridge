"""Pure domain entities, value objects, and enums for monitored watchlists and diffing."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from notebookbridge.domain.exceptions import ValidationError


class SourceChangeStatus(StrEnum):
    """Classification status of a monitored source during scheduled change-detection."""

    NEW = "NEW"
    UNCHANGED = "UNCHANGED"
    MODIFIED = "MODIFIED"
    ERROR = "ERROR"
    VERSION_UPGRADE = "VERSION_UPGRADE"
    SUPERSEDED_OLDER = "SUPERSEDED_OLDER"


class WatchlistSourceKind(StrEnum):
    """Supported source ingestion kinds for scheduled monitoring."""

    WEB_PAGE = "WEB_PAGE"
    RSS_FEED = "RSS_FEED"
    MEDIA_CHANNEL = "MEDIA_CHANNEL"
    LOCAL_DIR = "LOCAL_DIR"
    CLOUD_FOLDER = "CLOUD_FOLDER"


def _parse_enabled_flag(raw: object) -> bool:
    """Parse a watchlist 'enabled' flag, handling string booleans safely."""
    if isinstance(raw, str):
        norm = raw.strip().lower()
        if norm in {"true", "1", "yes"}:
            return True
        if norm in {"false", "0", "no", ""}:
            return False
        msg = f"Invalid watchlist 'enabled' value: {raw!r}"
        raise ValidationError(msg)
    return bool(raw)


def _opt_str(data: dict[str, Any], key: str, default: str = "") -> str:
    """Return a string value from data, substituting default when missing or None."""
    val = data.get(key, default)
    return default if val is None else str(val)


@dataclass
class WatchlistEntry:
    """Configured entry in the monitored source watchlist."""

    entry_id: str
    target_uri: str
    title: str
    notebook_name: str = "default"
    source_kind: WatchlistSourceKind = WatchlistSourceKind.WEB_PAGE
    interval_seconds: int = 3600
    enabled: bool = True
    etag: str = ""
    last_modified: str = ""
    last_content_hash: str = ""
    last_checked_at: str = ""
    baseline_snapshot_path: str = ""
    last_summary_path: str = ""
    webhook_url: str = ""
    webhook_secret_ref: str = ""

    def __post_init__(self) -> None:
        """Validate intervals and coerce source kind if necessary."""
        if (
            isinstance(self.interval_seconds, bool)
            or not isinstance(self.interval_seconds, int)
            or self.interval_seconds <= 0
        ):
            msg = (
                f"Invalid interval_seconds: {self.interval_seconds!r}. "
                "Polling interval must be a positive integer."
            )
            raise ValidationError(msg)

        if isinstance(self.source_kind, str) and not isinstance(
            self.source_kind, WatchlistSourceKind
        ):
            try:
                self.source_kind = WatchlistSourceKind(self.source_kind)
            except ValueError as exc:
                msg = f"Invalid watchlist source_kind: {self.source_kind!r}"
                raise ValidationError(msg) from exc

    def to_dict(self) -> dict[str, Any]:
        """Convert entry into serializable dictionary representation."""
        return {
            "entry_id": self.entry_id,
            "target_uri": self.target_uri,
            "title": self.title,
            "notebook_name": self.notebook_name,
            "source_kind": str(self.source_kind.value),
            "interval_seconds": self.interval_seconds,
            "enabled": self.enabled,
            "etag": self.etag,
            "last_modified": self.last_modified,
            "last_content_hash": self.last_content_hash,
            "last_checked_at": self.last_checked_at,
            "baseline_snapshot_path": self.baseline_snapshot_path,
            "last_summary_path": self.last_summary_path,
            "webhook_url": self.webhook_url,
            "webhook_secret_ref": self.webhook_secret_ref,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WatchlistEntry:
        """Create a WatchlistEntry from a raw dictionary."""
        entry_id = data.get("entry_id")
        target_uri = data.get("target_uri")
        if not isinstance(entry_id, str) or not isinstance(target_uri, str):
            msg = "Watchlist entry requires string 'entry_id' and 'target_uri' fields."
            raise ValidationError(msg)

        source_kind_raw = data.get("source_kind", WatchlistSourceKind.WEB_PAGE)
        try:
            source_kind = (
                WatchlistSourceKind(source_kind_raw)
                if isinstance(source_kind_raw, str)
                else source_kind_raw
            )
            if not isinstance(source_kind, WatchlistSourceKind):
                msg = f"Invalid watchlist source_kind: {source_kind_raw!r}"
                raise ValidationError(msg)
        except ValueError as exc:
            msg = f"Invalid watchlist source_kind: {source_kind_raw!r}"
            raise ValidationError(msg) from exc

        interval_raw = data.get("interval_seconds", 3600)
        if isinstance(interval_raw, bool) or not isinstance(interval_raw, int | str | float):
            msg = "Watchlist entry 'interval_seconds' must be an integer."
            raise ValidationError(msg)
        if isinstance(interval_raw, float) and (
            not math.isfinite(interval_raw) or not interval_raw.is_integer()
        ):
            msg = "Watchlist entry 'interval_seconds' must be an integer."
            raise ValidationError(msg)
        try:
            interval_seconds = int(interval_raw)
        except (TypeError, ValueError, OverflowError) as exc:
            msg = "Watchlist entry 'interval_seconds' must be an integer."
            raise ValidationError(msg) from exc

        return cls(
            entry_id=entry_id,
            target_uri=target_uri,
            title=_opt_str(data, "title"),
            notebook_name=_opt_str(data, "notebook_name", "default"),
            source_kind=source_kind,
            interval_seconds=interval_seconds,
            enabled=_parse_enabled_flag(data.get("enabled", True)),
            etag=_opt_str(data, "etag"),
            last_modified=_opt_str(data, "last_modified"),
            last_content_hash=_opt_str(data, "last_content_hash"),
            last_checked_at=_opt_str(data, "last_checked_at"),
            baseline_snapshot_path=_opt_str(data, "baseline_snapshot_path"),
            last_summary_path=_opt_str(data, "last_summary_path"),
            webhook_url=_opt_str(data, "webhook_url"),
            webhook_secret_ref=_opt_str(data, "webhook_secret_ref"),
        )


@dataclass(frozen=True)
class SectionDiff:
    """Structural heading-level difference detected in document content."""

    change_type: Literal["added", "modified", "removed"]
    heading: str
    previous_text: str
    current_text: str


@dataclass(frozen=True)
class ContentDelta:
    """Aggregate diff delta for a monitored source between polling cycles."""

    entry_id: str
    target_uri: str
    title: str
    change_status: SourceChangeStatus
    added_sections: tuple[SectionDiff, ...] = field(default_factory=tuple)
    modified_sections: tuple[SectionDiff, ...] = field(default_factory=tuple)
    removed_sections: tuple[SectionDiff, ...] = field(default_factory=tuple)
    unified_diff: str = ""

    @property
    def has_changes(self) -> bool:
        """True if any modification or new addition was detected."""
        if self.change_status in {SourceChangeStatus.NEW, SourceChangeStatus.MODIFIED}:
            return True
        if self.added_sections or self.modified_sections or self.removed_sections:
            return True
        return bool(self.unified_diff.strip())


@dataclass(frozen=True)
class ChangeSummaryArtifact:
    """Immutable record tracking generated 'What's New' NotebookLM summary artifact."""

    summary_id: str
    notebook_id: str
    summary_markdown: str
    archive_path: str
    generated_at: str
    changed_entry_ids: tuple[str, ...] = field(default_factory=tuple)
