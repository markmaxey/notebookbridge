"""Source Inspector & Sync History Dashboard View Model."""

from dataclasses import dataclass
from typing import Any

from notebooklm.domain.state import IngestionState, StateEntry


@dataclass
class SourceItemViewModel:
    """View model representing a single source entry for GUI dashboard rendering."""

    source_id: str
    content_hash: str
    notebooklm_source_id: str | None
    is_synced: bool
    last_updated_at: str
    title: str = ""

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

    def __init__(self, state: IngestionState | None = None) -> None:
        self.state: IngestionState = state or IngestionState()

    def load_state(self, state: IngestionState) -> None:
        """Replace active ingestion state."""
        self.state = state

    @staticmethod
    def _is_entry_synced(entry: StateEntry) -> bool:
        nb_id = entry.notebooklm_id
        return bool(nb_id and nb_id.strip() and nb_id.lower() != "pending")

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

            if status_filter == "SYNCED" and not is_synced:
                continue
            if status_filter in ("PENDING", "UNSYNCED") and is_synced:
                continue

            vm = SourceItemViewModel(
                source_id=entry.source_id,
                content_hash=str(entry.content_hash),
                notebooklm_source_id=nb_source_id,
                is_synced=is_synced,
                last_updated_at=entry.last_updated_at,
                title=entry.source_id,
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
