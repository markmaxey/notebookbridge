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
from notebookbridge.domain.models import resolve_notebook_dir, sanitize_notebook_slug
from notebookbridge.domain.state import IngestionState, StateEntry
from notebookbridge.domain.watchlist import (
    SourceChangeStatus,
    WatchlistEntry,
    WatchlistSourceKind,
)
from notebookbridge.gui.config import resolve_default_storage_roots
from notebookbridge.services.consolidation import ConsolidationMode
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.utils.diagnostics import sanitize_pii

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.domain.audio_studio import AudioDownloadArtifact
    from notebookbridge.domain.models import (
        ConsolidatedSource,
        GatedRegistrationProfile,
        SourceDocument,
    )
    from notebookbridge.services.metadata_audit import MetadataAuditReport
    from notebookbridge.services.notebook_compaction import LosslessVerificationReport


class UseCaseDestination(StrEnum):
    """Destination workspaces for use-case driven navigation."""

    ADD_SYNC_SOURCES = "Add & Sync Sources"
    UPDATE_NOTEBOOK = "Update Notebook"
    SOURCE_LIBRARY = "Source Library"
    COMPACT_NOTEBOOK = "Compact a Notebook"
    MERGE_NOTEBOOKS = "Merge Notebooks"
    SETTINGS_TOOLS = "Settings & Tools"


@dataclass
class WizardState:
    """State for the 3-screen Add & Sync Sources wizard."""

    current_step: int = 1
    enabled_source_types: list[str] = field(default_factory=lambda: ["Local Files & Folders"])
    library_folder: str = ""
    selected_destinations: dict[str, Any] = field(default_factory=dict)
    compacted_bundles: list[ConsolidatedSource] = field(default_factory=list)
    verification_report: LosslessVerificationReport | None = None
    audit_report: MetadataAuditReport | None = None

    def invalidate_compaction(self) -> None:
        """Reset Screen 2 bundles and verification/audit reports on Screen 1 mutation."""
        self.compacted_bundles = []
        self.verification_report = None
        self.audit_report = None


@dataclass
class SourceLibraryFilterState:
    """In-memory filter criteria for the Source Library view."""

    search_query: str = ""
    start_date: str = ""
    end_date: str = ""
    date_field: str = "original_timestamp"
    location_prefix: str = ""
    content_type: str = ""
    linked_notebook: str = ""
    sort_by: str = "title"
    sort_descending: bool = False


@dataclass
class ClearStagedSnapshot:
    """Snapshot of cleared staged items to support undo."""

    candidate_sources: list[dict[str, Any]] = field(default_factory=list)
    extracted_documents: list[SourceDocument] = field(default_factory=list)
    consolidated_bundles: list[ConsolidatedSource] = field(default_factory=list)
    notebook_slug: str = ""


_ERROR_CATALOG: Final[dict[str, tuple[str, str]]] = {
    "ValidationError": (
        "Input or Configuration Validation Failed",
        "Check the highlighted settings, email format, or required target configuration and retry.",
    ),
    "StateError": (
        "Ingestion State File Error",
        (
            "Verify the configured state directory is writable and local state/ledger files "
            "(state.json or sync_ledger.json) are valid JSON."
        ),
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
    "OCREngineUnavailableError": (
        "OCR Engine Unavailable",
        (
            "Tesseract OCR is not installed on this system. Install Tesseract OCR to read text "
            "from images, or convert the image to a PDF or text document."
        ),
    ),
    "WebhookRelayError": (
        "Webhook Dispatch Failed",
        "Confirm the webhook URL is reachable and the HMAC secret matches the receiver.",
    ),
    "MediaExtractionError": (
        "Media Transcript Extraction Failed",
        (
            "Click 'Sign in to Google' for NotebookLM transcription or install local "
            "transcription with `uv sync --extra stt`."
        ),
    ),
    "NetworkError": (
        "Network Connection Failed",
        "Check your internet connection, proxy settings, or target URL and retry.",
    ),
    "BrowserRuntimeMissingError": (
        "Browser Runtime Missing",
        (
            "Install Microsoft Edge or Google Chrome, or configure the managed browser runtime in "
            "Settings & Tools."
        ),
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
        mapping: tuple[str, str] | None = None
        for base_cls in type(exc).__mro__:
            mapping = _ERROR_CATALOG.get(base_cls.__name__)
            if mapping is not None:
                break
        if mapping is None and isinstance(exc, DomainError):
            mapping = _ERROR_CATALOG["DomainError"]
        if mapping is None:
            mapping = (
                "Unexpected Operation Error",
                "An unexpected error occurred. Export a diagnostic bundle or review details.",
            )

        raw_title, raw_guidance = mapping
        raw_message = str(exc).strip() or exc_type_name
        clean_title = raw_title.replace("[OK]", "").replace("[WARN]", "").strip()
        clean_guidance = raw_guidance.replace("[OK]", "").replace("[WARN]", "").strip()
        clean_message = (
            raw_message.replace("[OK]", "").replace("[WARN]", "").replace("(Deferred)", "").strip()
        )
        raw_summary = f"{exc_type_name}: {clean_message}"
        raw_tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        if not raw_tb:
            raw_tb = raw_summary

        return FriendlyErrorReport(
            title=sanitize_pii(clean_title),
            user_guidance=sanitize_pii(clean_guidance),
            technical_summary=sanitize_pii(raw_summary),
            traceback_text=sanitize_pii(raw_tb),
        )


def _default_state_dir() -> Path:
    return resolve_default_storage_roots()[1]


def _default_downloads_dir() -> Path:
    return resolve_default_storage_roots()[2]


def _default_subtabs() -> dict[str, int]:
    return {dest.value: 0 for dest in UseCaseDestination}


@dataclass
class NotebookWorkspaceSession:
    """Per-notebook isolated workspace session state."""

    notebook_slug: str
    candidate_sources: list[dict[str, Any]] = field(default_factory=list)
    extracted_documents: list[SourceDocument] = field(default_factory=list)
    consolidated_bundles: list[ConsolidatedSource] = field(default_factory=list)
    ingestion_state: IngestionState = field(default_factory=IngestionState)
    last_compaction_result: Any = None


@dataclass(init=False)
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
    audio_artifacts: list[AudioDownloadArtifact] = field(default_factory=list)
    watchlist_entries: list[dict[str, Any]] = field(default_factory=list)
    change_summaries: list[dict[str, Any]] = field(default_factory=list)
    auth_timeout_seconds: int = 300
    auth_headless: bool = False
    auth_profile_dir: str = ""
    active_notebook: str = ""
    live_notebooks: list[dict[str, str]] = field(default_factory=list)
    auth_required: bool = False
    last_error: FriendlyErrorReport | None = None
    active_subtabs: dict[str, int] = field(default_factory=_default_subtabs)
    sessions: dict[str, NotebookWorkspaceSession] = field(default_factory=dict)
    wizard_state: WizardState = field(default_factory=WizardState)
    clear_staged_snapshot: ClearStagedSnapshot | None = None

    def __init__(  # noqa: PLR0913
        self,
        state_dir: Path | str | None = None,
        downloads_dir: Path | str | None = None,
        *,
        active_profile: GatedRegistrationProfile | None = None,
        target_backend: str = "NotebookLM",
        target_endpoint: str = "",
        target_api_key: str = "",
        consolidation_mode: ConsolidationMode = ConsolidationMode.FULL_SYNC,
        max_words: int = 500_000,
        log_level: str = "INFO",
        auto_compaction: bool = True,
        candidate_sources: list[dict[str, Any]] | None = None,
        extracted_documents: list[SourceDocument] | None = None,
        consolidated_bundles: list[ConsolidatedSource] | None = None,
        ingestion_state: IngestionState | None = None,
        audio_artifacts: list[AudioDownloadArtifact] | None = None,
        watchlist_entries: list[dict[str, Any]] | None = None,
        change_summaries: list[dict[str, Any]] | None = None,
        auth_timeout_seconds: int = 300,
        auth_headless: bool = False,
        auth_profile_dir: str = "",
        active_notebook: str = "",
        live_notebooks: list[dict[str, str]] | None = None,
        auth_required: bool = False,
        last_error: FriendlyErrorReport | None = None,
        active_subtabs: dict[str, int] | None = None,
        sessions: dict[str, NotebookWorkspaceSession] | None = None,
        wizard_state: WizardState | None = None,
        clear_staged_snapshot: ClearStagedSnapshot | None = None,
    ) -> None:
        self.state_dir = (
            Path(state_dir).expanduser() if state_dir is not None else _default_state_dir()
        )
        self.downloads_dir = (
            Path(downloads_dir).expanduser()
            if downloads_dir is not None
            else _default_downloads_dir()
        )
        self.active_profile = active_profile
        self.target_backend = target_backend
        self.target_endpoint = target_endpoint
        self.target_api_key = target_api_key
        self.consolidation_mode = consolidation_mode
        self.max_words = max_words
        self.log_level = log_level
        self.auto_compaction = auto_compaction
        self.audio_artifacts = list(audio_artifacts) if audio_artifacts is not None else []
        self.watchlist_entries = list(watchlist_entries) if watchlist_entries is not None else []
        self.change_summaries = list(change_summaries) if change_summaries is not None else []
        self.auth_timeout_seconds = auth_timeout_seconds
        self.auth_headless = auth_headless
        self.auth_profile_dir = auth_profile_dir
        self.active_notebook = active_notebook
        self.live_notebooks = list(live_notebooks) if live_notebooks is not None else []
        self.auth_required = auth_required
        self.last_error = last_error
        self.active_subtabs = (
            dict(active_subtabs) if active_subtabs is not None else _default_subtabs()
        )
        self.sessions = dict(sessions) if sessions is not None else {}
        self.wizard_state = wizard_state if wizard_state is not None else WizardState()
        self.clear_staged_snapshot = clear_staged_snapshot

        slug = sanitize_notebook_slug(self.active_notebook)
        if slug not in self.sessions:
            if (
                candidate_sources is not None
                or extracted_documents is not None
                or consolidated_bundles is not None
                or ingestion_state is not None
            ):
                init_state = (
                    ingestion_state
                    if ingestion_state is not None
                    else self._load_or_seed_state(self.active_notebook)
                )
                self.sessions[slug] = NotebookWorkspaceSession(
                    notebook_slug=slug,
                    candidate_sources=list(candidate_sources)
                    if candidate_sources is not None
                    else [],
                    extracted_documents=list(extracted_documents)
                    if extracted_documents is not None
                    else [],
                    consolidated_bundles=list(consolidated_bundles)
                    if consolidated_bundles is not None
                    else [],
                    ingestion_state=init_state,
                )
            else:
                self.switch_notebook(self.active_notebook)

        self.__post_init__()

    def __post_init__(self) -> None:
        self.state_dir = Path(self.state_dir).expanduser()
        self.downloads_dir = Path(self.downloads_dir).expanduser()

    @property
    def active_notebook_slug(self) -> str:
        """Return the sanitized slug of the active notebook."""
        return sanitize_notebook_slug(self.active_notebook)

    @property
    def active_session(self) -> NotebookWorkspaceSession:
        """Return the active notebook session, initializing or loading if absent."""
        slug = self.active_notebook_slug
        if slug not in self.sessions:
            return self.switch_notebook(self.active_notebook)
        return self.sessions[slug]

    @property
    def candidate_sources(self) -> list[dict[str, Any]]:
        """Return candidate sources for the active notebook session."""
        return self.active_session.candidate_sources

    @candidate_sources.setter
    def candidate_sources(self, value: list[dict[str, Any]]) -> None:
        self.active_session.candidate_sources = value

    @property
    def extracted_documents(self) -> list[SourceDocument]:
        """Return extracted documents for the active notebook session."""
        return self.active_session.extracted_documents

    @extracted_documents.setter
    def extracted_documents(self, value: list[SourceDocument]) -> None:
        self.active_session.extracted_documents = value

    @property
    def consolidated_bundles(self) -> list[ConsolidatedSource]:
        """Return consolidated bundles for the active notebook session."""
        return self.active_session.consolidated_bundles

    @consolidated_bundles.setter
    def consolidated_bundles(self, value: list[ConsolidatedSource]) -> None:
        self.active_session.consolidated_bundles = value

    @property
    def ingestion_state(self) -> IngestionState:
        """Return ingestion state for the active notebook session."""
        return self.active_session.ingestion_state

    @ingestion_state.setter
    def ingestion_state(self, value: IngestionState) -> None:
        self.active_session.ingestion_state = value

    def notebook_state_file(self, notebook_name: str | None = None) -> Path:
        """Return the canonical per-notebook state file path."""
        target_name = notebook_name if notebook_name is not None else self.active_notebook
        nb_dir = resolve_notebook_dir(self.state_dir, target_name)
        return nb_dir / "state.json"

    def save_active_session_state(self) -> Path:
        """Atomically persist the active session's ingestion_state to global state.json."""
        target_file = self.state_dir / "state.json"
        repo = AtomicJsonStateRepository(target_file)
        repo.save(self.active_session.ingestion_state)
        return target_file

    def _load_or_seed_state(
        self, notebook_name: str, *, state_dir: Path | None = None
    ) -> IngestionState:
        """Load state from global state.json or legacy per-notebook state.json read-only."""
        base_dir = state_dir if state_dir is not None else self.state_dir
        nb_file = resolve_notebook_dir(base_dir, notebook_name) / "state.json"
        legacy_file = base_dir / "state.json"
        if legacy_file.is_file():
            return AtomicJsonStateRepository(legacy_file).load()
        if nb_file.is_file():
            return AtomicJsonStateRepository(nb_file).load()
        return IngestionState()

    def switch_notebook(self, notebook_name: str) -> NotebookWorkspaceSession:
        """Switch active notebook, loading or non-destructively seeding per-notebook state."""
        self.active_notebook = notebook_name
        slug = sanitize_notebook_slug(notebook_name)
        if slug in self.sessions:
            return self.sessions[slug]

        loaded_state = self._load_or_seed_state(notebook_name)
        session = NotebookWorkspaceSession(
            notebook_slug=slug,
            ingestion_state=loaded_state,
        )
        self.sessions[slug] = session
        return session

    def sync_state_dir(self, new_dir: Path | str) -> None:
        """Update state_dir and reload ingestion_state and watchlist_entries atomically."""
        prev_dir = self.state_dir.expanduser().resolve()
        resolved = Path(new_dir).expanduser().resolve()
        dir_changed = resolved != prev_dir
        loaded_state = self._load_or_seed_state(self.active_notebook, state_dir=resolved)
        watchlist_repo = AtomicWatchlistRepository(resolved / "watchlist.json")
        existing_wh_secrets = (
            {}
            if dir_changed
            else {
                e.get("entry_id"): e.get("webhook_secret", "")
                for e in self.watchlist_entries
                if e.get("entry_id")
            }
        )
        loaded_watchlist = [
            {
                "entry_id": entry.entry_id,
                "target_uri": entry.target_uri,
                "title": entry.title,
                "notebook_name": entry.notebook_name,
                "interval_seconds": entry.interval_seconds,
                "source_kind": entry.source_kind.value,
                "enabled": entry.enabled,
                "last_summary_path": entry.last_summary_path,
                "webhook_url": entry.webhook_url,
                "webhook_secret_ref": entry.webhook_secret_ref,
                "webhook_secret": existing_wh_secrets.get(entry.entry_id, ""),
            }
            for entry in watchlist_repo.load_entries()
        ]
        self.state_dir = resolved
        if dir_changed:
            active_slug = self.active_notebook_slug
            self.sessions = {
                slug: session for slug, session in self.sessions.items() if slug == active_slug
            }
        self.ingestion_state = loaded_state
        self.watchlist_entries = loaded_watchlist

    def register_watchlist_entry(  # noqa: PLR0913
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
        notebook_name: str = "default",
        webhook_url: str = "",
        webhook_secret: str = "",
        webhook_secret_ref: str = "",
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
            notebook_name=notebook_name,
            source_kind=kind_enum,
            interval_seconds=interval_seconds,
            enabled=True,
            webhook_url=webhook_url,
            webhook_secret_ref=webhook_secret_ref,
        )
        repo = AtomicWatchlistRepository(file_path=self.state_dir / "watchlist.json")
        saved = repo.upsert_entry(entry)
        entry_data: dict[str, Any] = {
            "entry_id": saved.entry_id,
            "target_uri": saved.target_uri,
            "title": saved.title,
            "notebook_name": saved.notebook_name,
            "interval_seconds": saved.interval_seconds,
            "source_kind": saved.source_kind.value,
            "enabled": saved.enabled,
            "last_summary_path": saved.last_summary_path,
            "webhook_url": saved.webhook_url,
            "webhook_secret_ref": saved.webhook_secret_ref,
            "webhook_secret": webhook_secret,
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

    def remove_watchlist_entry(self, entry_id: str) -> bool:
        """Remove a watchlist entry from both disk repository and in-memory list."""
        repo = AtomicWatchlistRepository(file_path=self.state_dir / "watchlist.json")
        removed_disk = repo.remove_entry(entry_id)
        before_len = len(self.watchlist_entries)
        self.watchlist_entries = [
            e for e in self.watchlist_entries if e.get("entry_id") != entry_id
        ]
        removed_mem = len(self.watchlist_entries) < before_len
        return removed_disk or removed_mem

    def upsert_state_entry(
        self,
        source_id: str,
        content_hash: str,
        notebooklm_id: str,
        url: str = "",
    ) -> StateEntry:
        """Upsert a state entry into state.json and update ingestion_state."""
        repo = AtomicJsonStateRepository(self.state_dir / "state.json")
        loaded_state = repo.load()
        entry = loaded_state.register_source(
            source_id=source_id,
            content_hash=content_hash,
            notebooklm_id=notebooklm_id,
            url=url,
        )
        repo.save(loaded_state)
        self.ingestion_state = loaded_state
        return entry

    def preview_diff(self, docs: Sequence[SourceDocument]) -> dict[str, int]:
        """Classify change status for staged documents and return counts keyed by status name."""
        dedup = DeduplicationService()
        counts: dict[str, int] = {
            SourceChangeStatus.UNCHANGED.name: 0,
            SourceChangeStatus.VERSION_UPGRADE.name: 0,
            SourceChangeStatus.NEW.name: 0,
            SourceChangeStatus.MODIFIED.name: 0,
            SourceChangeStatus.SUPERSEDED_OLDER.name: 0,
        }
        for doc in docs:
            result = dedup.classify_change_detailed(doc, self.ingestion_state)
            status_name = (
                result.status.name if hasattr(result.status, "name") else str(result.status)
            )
            counts[status_name] = counts.get(status_name, 0) + 1
        return counts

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
