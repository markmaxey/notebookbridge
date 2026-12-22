"""Source Inspector & Sync History Dashboard View Model."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState, StateEntry, StateRepository

MAX_PREVIEW_CHARS = 200


@dataclass
class SourceItemViewModel:
    """View model representing a single source entry for GUI dashboard rendering."""

    source_id: str
    content_hash: str
    notebooklm_source_id: str | None
    is_synced: bool
    last_updated_at: str
    title: str = ""
    word_count: int = 0
    estimated_tokens: int = 0
    file_type: str = "txt"
    error_message: str | None = None
    sync_attempts: int = 0

    def __post_init__(self) -> None:
        if not self.title:
            object.__setattr__(self, "title", self.source_id)


@dataclass
class DashboardStats:
    """Summary statistics for ingested sources and synchronization state."""

    total_sources: int
    synced_sources: int
    pending_sources: int


class SourceInspectorDashboard:
    """Dashboard view model managing source inspection and sync history view."""

    def __init__(
        self,
        state: IngestionState | None = None,
        retry_handler: Callable[[str], str] | None = None,
        state_repo: StateRepository | None = None,
    ) -> None:
        self.state: IngestionState = state or IngestionState()
        self._retry_handler: Callable[[str], str] | None = retry_handler
        self._state_repo: StateRepository | None = state_repo
        self._contents: dict[str, str] = {}
        self._file_types: dict[str, str] = {}
        self._error_messages: dict[str, str | None] = {}
        self._sync_attempts: dict[str, int] = {}
        self._sync_history: list[dict[str, Any]] = []

    def set_source_content(
        self,
        source_id: str,
        content: str,
        file_type: str = "txt",
        error_message: str | None = None,
        sync_attempts: int = 0,
    ) -> None:
        """Register or update source content, file type, error message, and sync attempts."""
        self._contents[source_id] = content
        self._file_types[source_id] = file_type
        self._error_messages[source_id] = error_message
        self._sync_attempts[source_id] = sync_attempts

    def load_state(self, state: IngestionState) -> None:
        """Replace active ingestion state."""
        self.state = state

    @staticmethod
    def _is_entry_synced(entry: StateEntry) -> bool:
        nb_id = entry.notebooklm_id
        return bool(nb_id and nb_id.strip() and nb_id.strip().lower() != "pending")

    def get_stats(self) -> DashboardStats:
        """Compute sync statistics from active state."""
        total = len(self.state.entries)
        synced = sum(1 for entry in self.state.entries.values() if self._is_entry_synced(entry))
        pending = total - synced
        return DashboardStats(
            total_sources=total,
            synced_sources=synced,
            pending_sources=pending,
        )

    def get_sources(
        self,
        filter_status: str = "ALL",
        search_query: str = "",
    ) -> list[SourceItemViewModel]:
        """Return filtered source view models matching status and query criteria."""
        view_models: list[SourceItemViewModel] = []
        status_filter = filter_status.upper().strip()
        query_lower = search_query.lower().strip()

        for entry in self.state.entries.values():
            is_synced = self._is_entry_synced(entry)
            nb_source_id = entry.notebooklm_id if is_synced else None
            error_msg = self._error_messages.get(entry.source_id)

            if status_filter == "SYNCED" and not is_synced:
                continue
            if status_filter in ("PENDING", "UNSYNCED") and is_synced:
                continue
            if status_filter == "FAILED" and not (not is_synced or error_msg is not None):
                continue

            content = self._contents.get(entry.source_id, "")
            word_count = len(content.split()) if content else 0
            estimated_tokens = len(content) // 4 if content else 0
            file_type = self._file_types.get(entry.source_id, "txt")
            sync_attempts = self._sync_attempts.get(entry.source_id, 0)

            vm = SourceItemViewModel(
                source_id=entry.source_id,
                content_hash=str(entry.content_hash),
                notebooklm_source_id=nb_source_id,
                is_synced=is_synced,
                last_updated_at=entry.last_updated_at,
                title=entry.source_id,
                word_count=word_count,
                estimated_tokens=estimated_tokens,
                file_type=file_type,
                error_message=error_msg,
                sync_attempts=sync_attempts,
            )

            if query_lower:
                match_id = query_lower in vm.source_id.lower()
                match_title = query_lower in vm.title.lower()
                match_remote = bool(
                    vm.notebooklm_source_id and query_lower in vm.notebooklm_source_id.lower()
                )
                if not (match_id or match_title or match_remote):
                    continue

            view_models.append(vm)

        return view_models

    def get_source_details(self, source_id: str) -> dict[str, Any]:
        """Return formatted detail dictionary for specified source."""
        entry = self.state.get_entry(source_id)
        if entry is None:
            return {}
        is_synced = self._is_entry_synced(entry)
        return {
            "source_id": entry.source_id,
            "content_hash": str(entry.content_hash),
            "notebooklm_source_id": entry.notebooklm_id if is_synced else None,
            "is_synced": is_synced,
            "last_updated_at": entry.last_updated_at,
        }

    def get_detailed_source_inspection(self, source_id: str) -> dict[str, Any]:
        """Return detailed source inspection details including content preview and tokens."""
        entry = self.state.get_entry(source_id)
        if entry is None and source_id not in self._contents:
            return {}

        content = self._contents.get(source_id, "")
        char_count = len(content)
        word_count = len(content.split()) if content else 0
        estimated_tokens = char_count // 4
        is_synced = self._is_entry_synced(entry) if entry else False
        nb_id = entry.notebooklm_id if (entry and is_synced) else None
        content_hash = str(entry.content_hash) if entry else ""
        last_updated_at = entry.last_updated_at if entry else datetime.now(UTC).isoformat()

        return {
            "source_id": source_id,
            "title": source_id,
            "content_hash": content_hash,
            "notebooklm_source_id": nb_id,
            "is_synced": is_synced,
            "last_updated_at": last_updated_at,
            "content": content,
            "content_preview": (
                content[:MAX_PREVIEW_CHARS] if len(content) > MAX_PREVIEW_CHARS else content
            ),
            "char_count": char_count,
            "word_count": word_count,
            "estimated_tokens": estimated_tokens,
            "file_type": self._file_types.get(source_id, "txt"),
            "error_message": self._error_messages.get(source_id),
            "sync_attempts": self._sync_attempts.get(source_id, 0),
        }

    def record_sync_event(
        self,
        source_id: str,
        status: str,
        error_message: str | None = None,
        notebooklm_id: str | None = None,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        """Record a sync event in the audit timeline log."""
        event = {
            "source_id": source_id,
            "status": status,
            "timestamp": timestamp or datetime.now(UTC).isoformat(),
            "error_message": error_message,
            "notebooklm_id": notebooklm_id,
        }
        self._sync_history.append(event)
        return event

    def get_sync_history(self) -> list[dict[str, Any]]:
        """Return the complete audit timeline log of synchronization events."""
        if not self._sync_history and self.state.entries:
            for entry in self.state.entries.values():
                is_synced = self._is_entry_synced(entry)
                err = self._error_messages.get(entry.source_id)
                status = "SUCCESS" if is_synced else ("FAILED" if err else "PENDING")
                self._sync_history.append(
                    {
                        "source_id": entry.source_id,
                        "status": status,
                        "timestamp": entry.last_updated_at,
                        "error_message": err,
                        "notebooklm_id": entry.notebooklm_id if is_synced else None,
                    }
                )
        return list(self._sync_history)

    def retry_sync_entry(self, source_id: str) -> bool:
        """Attempt to retry synchronization for a single source entry."""
        entry = self.state.get_entry(source_id)
        if entry is None and source_id not in self._contents:
            return False

        self._sync_attempts[source_id] = self._sync_attempts.get(source_id, 0) + 1

        if self._retry_handler is not None:
            try:
                raw_nb_id = self._retry_handler(source_id)
                nb_id = "" if raw_nb_id is None else str(raw_nb_id).strip()
            except Exception as exc:  # noqa: BLE001
                self._error_messages[source_id] = str(exc)
                self.record_sync_event(
                    source_id=source_id,
                    status="FAILED",
                    error_message=str(exc),
                    notebooklm_id=None,
                )
                return False
            if not nb_id:
                err_msg = f"Retry handler returned empty remote ID for '{source_id}'."
                self._error_messages[source_id] = err_msg
                self.record_sync_event(
                    source_id=source_id,
                    status="FAILED",
                    error_message=err_msg,
                    notebooklm_id=None,
                )
                return False
        else:
            nb_id = (
                entry.notebooklm_id
                if entry
                and entry.notebooklm_id
                and entry.notebooklm_id.strip()
                and entry.notebooklm_id.strip().lower() != "pending"
                else f"remote_{source_id}"
            )

        self._error_messages[source_id] = None
        if entry:
            c_hash = entry.content_hash
        else:
            content = self._contents.get(source_id, source_id)
            c_hash = ContentHash.from_payload(content)

        self.state.register_source(
            source_id=source_id,
            content_hash=c_hash,
            notebooklm_id=nb_id,
            last_synced_at=datetime.now(UTC).isoformat(),
        )
        if self._state_repo is not None:
            self._state_repo.save(self.state)

        self.record_sync_event(
            source_id=source_id,
            status="SUCCESS",
            error_message=None,
            notebooklm_id=nb_id,
        )
        return True

    def batch_retry_failed(self) -> int:
        """Retry synchronization for all failed or pending source entries."""
        candidates: list[str] = []
        for source_id, entry in list(self.state.entries.items()):
            if not self._is_entry_synced(entry) or self._error_messages.get(source_id) is not None:
                candidates.append(source_id)

        for source_id in list(self._contents.keys()):
            if source_id not in candidates:
                entry = self.state.get_entry(source_id)
                if (
                    entry is None
                    or not self._is_entry_synced(entry)
                    or self._error_messages.get(source_id) is not None
                ):
                    candidates.append(source_id)

        retried_count = 0
        for source_id in candidates:
            if self.retry_sync_entry(source_id):
                retried_count += 1
        return retried_count

    def export_sync_history_json(self) -> str:
        """Export the complete sync history timeline log as formatted JSON."""
        history = self.get_sync_history()
        return json.dumps(history, indent=2)
