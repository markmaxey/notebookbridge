"""Shared GUI workspace state, legacy view aliases, and PII-safe error translation."""

from __future__ import annotations

import hashlib
import traceback
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import DomainError
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry, WatchlistSourceKind
from notebookbridge.services.consolidation import ConsolidationMode
from notebookbridge.utils.diagnostics import sanitize_pii

if TYPE_CHECKING:
    from notebookbridge.domain.audio_studio import AudioDownloadArtifact
    from notebookbridge.domain.models import (
        ConsolidatedSource,
        GatedRegistrationProfile,
        SourceDocument,
    )


class WorkspaceName(StrEnum):
    """Canonical ADR 0014 six-workspace navigation taxonomy."""

    SETUP_PRESETS = "Setup & Presets"
    SOURCES_DISCOVERY = "Sources & Discovery"
    PROCESS_TARGETS = "Process & Targets"
    AUDIO_STUDIO = "Audio Studio"
    MONITOR_EXTRACT = "Monitor & Extract"
    STATE_SETTINGS_DIAGNOSTICS = "State, Settings & Diagnostics"


VIEW_ALIASES: Final[dict[str, tuple[str, int]]] = {
    "Source Checklist": (WorkspaceName.SOURCES_DISCOVERY, 0),
    "Progress Monitor": (WorkspaceName.MONITOR_EXTRACT, 0),
    "Notebook Extractor": (WorkspaceName.MONITOR_EXTRACT, 1),
    "State Inspector": (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 0),
    "Settings & Overrides": (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 1),
    "Diagnostics": (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 2),
}

_ERROR_CATALOG: Final[dict[str, tuple[str, str]]] = {
    "ValidationError": (
        "Input or Configuration Validation Failed",
        "Check the highlighted settings, email format, or required target configuration and retry.",
    ),
    "StateError": (
        "Ingestion State File Error",
        "Verify the configured state directory is writable and state.json is valid JSON.",
    ),
    "ConsolidationError": (
        "Document Consolidation Failed",
        "Ensure max_words is a positive integer and selected sources contain valid text.",
    ),
    "ContentLossBlockedError": (
        "Content Loss Guardrail Triggered",
        "Pruning would remove unique entities. Adjust pruning rules or enable force-prune.",
    ),
    "InterfaceDriftError": (
        "Upstream UI Selector Drift Detected",
        "Target web UI selectors changed. Export a diagnostics bundle or inspect session health.",
    ),
    "IMAPAdapterError": (
        "IMAP Mailbox Connection Failed",
        "Check IMAP server host, port, credentials, and target mailbox folder name.",
    ),
    "GmailScraperError": (
        "Gmail Attachment Extraction Failed",
        "Verify Gmail session authentication and attachment download permissions.",
    ),
    "ParserError": (
        "Document Parsing Failed",
        "Verify the file format is supported and not locked or corrupted.",
    ),
    "DocumentCorruptedError": (
        "Corrupted Source Document",
        "The source document could not be decoded. Re-export or replace the damaged file.",
    ),
    "OCRError": (
        "OCR Text Recognition Failed",
        "Ensure Tesseract OCR dependencies are installed and the image file is readable.",
    ),
    "WebhookRelayError": (
        "Webhook Dispatch Failed",
        "Confirm the webhook URL is reachable and the HMAC secret matches the receiver.",
    ),
    "MediaExtractionError": (
        "Media Transcript Extraction Failed",
        "Check the media URL accessibility or enable local Audio STT fallback.",
    ),
    "TimeoutError": (
        "Operation Timed Out",
        "The external service or local task took too long. Verify connectivity and retry.",
    ),
    "DomainError": (
        "NotebookBridge Domain Error",
        "Review the technical summary below or export diagnostics for further investigation.",
    ),
}


@dataclass(frozen=True)
class FriendlyErrorReport:
    """PII-scrubbed user-friendly error report surfaced across GUI workspaces."""

    title: str
    user_guidance: str
    technical_summary: str
    traceback_text: str


class FriendlyErrorTranslator:
    """Translates exceptions into PII-scrubbed FriendlyErrorReport objects."""

    @classmethod
    def translate(cls, exc: BaseException) -> FriendlyErrorReport:
        """Translate an exception into a sanitized FriendlyErrorReport."""
        exc_type_name = type(exc).__name__
        mapping = _ERROR_CATALOG.get(exc_type_name)
        if mapping is None and isinstance(exc, DomainError):
            mapping = _ERROR_CATALOG["DomainError"]
        if mapping is None:
            mapping = (
                "Unexpected Operation Error",
                "An unexpected error occurred. Export a diagnostic bundle or review details.",
            )

        raw_title, raw_guidance = mapping
        raw_message = str(exc).strip() or exc_type_name
        raw_summary = f"{exc_type_name}: {raw_message}"
        raw_tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        if not raw_tb:
            raw_tb = raw_summary

        return FriendlyErrorReport(
            title=sanitize_pii(raw_title),
            user_guidance=sanitize_pii(raw_guidance),
            technical_summary=sanitize_pii(raw_summary),
            traceback_text=sanitize_pii(raw_tb),
        )


def _default_state_dir() -> Path:
    return Path.home() / ".notebookbridge" / "state"


def _default_downloads_dir() -> Path:
    return Path.home() / ".notebookbridge" / "downloads"


def _default_subtabs() -> dict[str, int]:
    return {workspace.value: 0 for workspace in WorkspaceName}


@dataclass
class GuiWorkspaceState:
    """Single source of truth shared across all 6 GUI workspaces."""

    state_dir: Path = field(default_factory=_default_state_dir)
    downloads_dir: Path = field(default_factory=_default_downloads_dir)
    active_profile: GatedRegistrationProfile | None = None
    target_backend: str = "NotebookLM"
    target_endpoint: str = ""
    target_api_key: str = ""
    consolidation_mode: ConsolidationMode = ConsolidationMode.FULL_SYNC
    max_words: int = 500_000
    log_level: str = "INFO"
    auto_compaction: bool = True
    candidate_sources: list[dict[str, Any]] = field(default_factory=list)
    extracted_documents: list[SourceDocument] = field(default_factory=list)
    consolidated_bundles: list[ConsolidatedSource] = field(default_factory=list)
    ingestion_state: IngestionState = field(default_factory=IngestionState)
    audio_artifacts: list[AudioDownloadArtifact] = field(default_factory=list)
    watchlist_entries: list[dict[str, Any]] = field(default_factory=list)
    change_summaries: list[dict[str, Any]] = field(default_factory=list)
    last_error: FriendlyErrorReport | None = None
    active_subtabs: dict[str, int] = field(default_factory=_default_subtabs)

    def __post_init__(self) -> None:
        self.state_dir = Path(self.state_dir).expanduser()
        self.downloads_dir = Path(self.downloads_dir).expanduser()

    def sync_state_dir(self, new_dir: Path | str) -> None:
        """Update state_dir and reload ingestion_state and watchlist_entries atomically."""
        resolved = Path(new_dir).expanduser().resolve()
        self.state_dir = resolved
        repo = AtomicJsonStateRepository(resolved / "state.json")
        self.ingestion_state = repo.load()
        watchlist_repo = AtomicWatchlistRepository(resolved / "watchlist.json")
        self.watchlist_entries = [
            {
                "entry_id": entry.entry_id,
                "target_uri": entry.target_uri,
                "title": entry.title,
                "interval_seconds": entry.interval_seconds,
                "source_kind": entry.source_kind.value,
                "enabled": entry.enabled,
                "last_summary_path": entry.last_summary_path,
            }
            for entry in watchlist_repo.load_entries()
        ]

    def register_watchlist_entry(
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
    ) -> dict[str, Any]:
        """Register a watchlist entry in GUI state and persist it atomically."""
        e_id = entry_id or f"wl_{hashlib.sha256(target_uri.encode('utf-8')).hexdigest()[:12]}"
        kind_enum = (
            source_kind
            if isinstance(source_kind, WatchlistSourceKind)
            else WatchlistSourceKind(source_kind)
        )
        entry = WatchlistEntry(
            entry_id=e_id,
            target_uri=target_uri,
            title=title or target_uri,
            source_kind=kind_enum,
            interval_seconds=interval_seconds,
            enabled=True,
        )
        repo = AtomicWatchlistRepository(file_path=self.state_dir / "watchlist.json")
        saved = repo.upsert_entry(entry)
        entry_data: dict[str, Any] = {
            "entry_id": saved.entry_id,
            "target_uri": saved.target_uri,
            "title": saved.title,
            "interval_seconds": saved.interval_seconds,
            "source_kind": saved.source_kind.value,
            "enabled": saved.enabled,
            "last_summary_path": saved.last_summary_path,
        }
        existing = next(
            (e for e in self.watchlist_entries if e.get("entry_id") == e_id),
            None,
        )
        if existing:
            existing.update(entry_data)
        else:
            self.watchlist_entries.append(entry_data)
        return entry_data

    def merge_candidates(self, items: list[dict[str, Any]]) -> int:
        """Merge candidate source items into candidate_sources without URI/ID duplicates."""
        seen_keys: set[str] = set()
        for existing in self.candidate_sources:
            seen_keys.update(self._candidate_keys(existing))

        added = 0
        for item in items:
            keys = self._candidate_keys(item)
            if keys and any(key in seen_keys for key in keys):
                continue
            self.candidate_sources.append(dict(item))
            seen_keys.update(keys)
            added += 1
        return added

    @staticmethod
    def _candidate_keys(item: dict[str, Any]) -> list[str]:
        keys: list[str] = []
        for uri_field in ("path_or_url", "url"):
            raw_uri = str(item.get(uri_field, "")).strip()
            if raw_uri:
                keys.append(f"uri:{raw_uri}")
        raw_id = str(item.get("id", "")).strip()
        if raw_id:
            keys.append(f"id:{raw_id}")
        if not keys:
            raw_title = str(item.get("title", "")).strip()
            if raw_title:
                keys.append(f"title:{raw_title}")
        return keys
