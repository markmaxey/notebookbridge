"""Watchlist monitoring service for polling scheduled sources and detecting changes."""

from __future__ import annotations

import contextlib
import hashlib
import logging
import os
import threading
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import httpx

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.adapters.tray_scheduler import SystemTrayAdapter, TrayScheduler
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.watchlist import (
    ChangeSummaryArtifact,
    SourceChangeStatus,
    WatchlistEntry,
    WatchlistSourceKind,
)
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer
from notebookbridge.utils.cloud_placeholders import is_macos_junk_path

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
    from notebookbridge.adapters.webhook_relay import WebhookRelayHub

logger = logging.getLogger(__name__)

HTTP_NOT_MODIFIED = 304
HTTP_BAD_REQUEST = 400
_ASCII_SPACE = 0x20
_ASCII_DEL = 0x7F
_IGNORED_LOCAL_EXTS = frozenset(
    {
        ".pyc",
        ".pyo",
        ".so",
        ".dll",
        ".exe",
        ".whl",
        ".zip",
        ".tar",
        ".gz",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".pdf",
        ".db",
        ".sqlite",
    }
)


def _collect_local_files(path: Path) -> list[Path]:
    """Collect regular non-hidden files under path while blocking symlink escapes."""
    root_resolved = path.resolve()
    files: list[Path] = []
    for candidate in sorted(path.rglob("*")):
        if is_macos_junk_path(candidate):
            continue
        if any(part.startswith(".") for part in candidate.relative_to(path).parts):
            continue
        if candidate.suffix.lower() in _IGNORED_LOCAL_EXTS:
            continue
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved.is_relative_to(root_resolved) and resolved.is_file():
            files.append(candidate)
    return files


def _atomic_write_text(dest: Path, text: str) -> None:
    """Write text payload atomically to dest using temporary file and fsync."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest.parent / f".tmp_{dest.name}_{uuid4().hex}"
    try:
        with temp_path.open("w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        atomic_replace_with_retry(temp_path, dest)
    finally:
        if temp_path.exists():
            with contextlib.suppress(OSError):
                temp_path.unlink()


@dataclass(frozen=True)
class WatchlistPollOutcome:
    """Outcome of an individual watchlist entry polling attempt."""

    entry: WatchlistEntry
    status: SourceChangeStatus
    current_content: str | None = None
    baseline_content: str | None = None
    error_message: str = ""


@dataclass(frozen=True)
class WatchlistCycleResult:
    """Consolidated summary of a completed watchlist polling cycle."""

    checked_count: int
    changed_outcomes: tuple[WatchlistPollOutcome, ...]
    unchanged_entry_ids: tuple[str, ...]
    error_entry_ids: tuple[str, ...]
    summary_artifacts: tuple[ChangeSummaryArtifact, ...] = field(default_factory=tuple)


def _should_poll(entry: WatchlistEntry, now: datetime, *, force: bool) -> bool:
    """Determine whether an enabled entry should be polled in the current cycle."""
    if force or not entry.last_checked_at:
        return True
    try:
        last_dt = datetime.fromisoformat(entry.last_checked_at)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=UTC)
        now_utc = now.replace(tzinfo=UTC) if now.tzinfo is None else now
        return (now_utc - last_dt).total_seconds() >= entry.interval_seconds
    except Exception:  # noqa: BLE001
        return True


class WatchlistMonitorService:
    """Monitors configured watchlist entries on schedules and triggers conditional updates."""

    def __init__(  # noqa: PLR0913
        self,
        repository: AtomicWatchlistRepository,
        *,
        dedup_service: DeduplicationService | None = None,
        http_get: Callable[..., httpx.Response] | None = None,
        local_reader: Callable[[Path], str] | None = None,
        archive_dir: Path | str | None = None,
        summarizer: Any | None = None,  # noqa: ANN401
        tray_adapter: SystemTrayAdapter | None = None,
        webhook_hub: WebhookRelayHub | None = None,
        diff_analyzer: ContentDiffAnalyzer | None = None,
    ) -> None:
        self.repository = repository
        self.dedup_service = dedup_service or DeduplicationService()
        self._http_get = http_get
        self._local_reader = local_reader
        self.archive_dir = Path(archive_dir) if archive_dir else None
        self.summarizer = summarizer
        self.tray_adapter = tray_adapter
        self.webhook_hub = webhook_hub
        self.diff_analyzer = diff_analyzer or ContentDiffAnalyzer()
        self._lock = threading.RLock()
        self._last_cycle_result: WatchlistCycleResult | None = None

    @property
    def last_cycle_result(self) -> WatchlistCycleResult | None:
        """Return the result of the most recently executed polling cycle."""
        with self._lock:
            return self._last_cycle_result

    def register_entry(  # noqa: PLR0913
        self,
        target_uri: str,
        title: str,
        *,
        entry_id: str | None = None,
        notebook_name: str = "default",
        source_kind: WatchlistSourceKind = WatchlistSourceKind.WEB_PAGE,
        interval_seconds: int = 3600,
        enabled: bool = True,
    ) -> WatchlistEntry:
        """Register and persist a new monitored source with schedule configuration."""
        if isinstance(source_kind, str) and not isinstance(source_kind, WatchlistSourceKind):
            source_kind = WatchlistSourceKind(source_kind)

        if source_kind in {
            WatchlistSourceKind.WEB_PAGE,
            WatchlistSourceKind.RSS_FEED,
            WatchlistSourceKind.MEDIA_CHANNEL,
        }:
            if any(ord(c) < _ASCII_SPACE or ord(c) == _ASCII_DEL for c in target_uri):
                msg = (
                    f"Invalid target URI '{target_uri!r}' for {source_kind.value}. "
                    "Must not contain control characters."
                )
                raise ValidationError(msg)
            parsed = urllib.parse.urlparse(target_uri)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc.strip():
                msg = (
                    f"Invalid target URI '{target_uri}' for {source_kind.value}. "
                    "Must have an 'http' or 'https' scheme and a non-empty host."
                )
                raise ValidationError(msg)
        elif source_kind == WatchlistSourceKind.LOCAL_DIR and (
            not target_uri or not target_uri.strip()
        ):
            msg = "Target URI cannot be empty for LOCAL_DIR."
            raise ValidationError(msg)

        if not entry_id:
            digest = hashlib.sha256(target_uri.encode("utf-8")).hexdigest()[:12]
            entry_id = f"wl_{digest}"

        entry = WatchlistEntry(
            entry_id=entry_id,
            target_uri=target_uri,
            title=title,
            notebook_name=notebook_name,
            source_kind=source_kind,
            interval_seconds=interval_seconds,
            enabled=enabled,
        )

        with self._lock:
            return self.repository.upsert_entry(entry)

    def list_entries(self) -> list[WatchlistEntry]:
        """Return all persisted watchlist entries."""
        with self._lock:
            return self.repository.load_entries()

    def remove_entry(self, entry_id: str) -> bool:
        """Remove a watchlist entry by entry_id."""
        with self._lock:
            return self.repository.remove_entry(entry_id)

    def poll_entry(self, entry_id: str) -> WatchlistPollOutcome:
        """Poll an individual entry for updates using conditional HTTP or local file checks."""
        with self._lock:
            entry = self.repository.get_entry(entry_id)
            if entry is None:
                msg = f"Watchlist entry '{entry_id}' not found."
                raise KeyError(msg)

            if entry.source_kind in {
                WatchlistSourceKind.WEB_PAGE,
                WatchlistSourceKind.RSS_FEED,
                WatchlistSourceKind.MEDIA_CHANNEL,
            }:
                return self._poll_http_entry(entry)
            if entry.source_kind == WatchlistSourceKind.LOCAL_DIR:
                return self._poll_local_dir_entry(entry)

            return WatchlistPollOutcome(
                entry=entry,
                status=SourceChangeStatus.ERROR,
                error_message=f"Unsupported source kind: {entry.source_kind}",
            )

    def _poll_http_entry(self, entry: WatchlistEntry) -> WatchlistPollOutcome:
        """Execute conditional HTTP poll for a remote watchlist target."""
        headers: dict[str, str] = {}
        if entry.etag:
            headers["If-None-Match"] = entry.etag
        if entry.last_modified:
            headers["If-Modified-Since"] = entry.last_modified

        get_fn = self._http_get or httpx.get
        try:
            response = get_fn(
                entry.target_uri,
                headers=headers,
                timeout=15.0,
                follow_redirects=True,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("HTTP poll failed for entry %s: %s", entry.entry_id, exc)
            return WatchlistPollOutcome(
                entry=entry,
                status=SourceChangeStatus.ERROR,
                error_message=str(exc),
            )

        now_iso = datetime.now(UTC).isoformat()

        if response.status_code == HTTP_NOT_MODIFIED:
            entry.last_checked_at = now_iso
            if "etag" in response.headers:
                entry.etag = response.headers["etag"]
            if "last-modified" in response.headers:
                entry.last_modified = response.headers["last-modified"]
            updated = self.repository.upsert_entry(entry)
            return WatchlistPollOutcome(entry=updated, status=SourceChangeStatus.UNCHANGED)

        if response.status_code >= HTTP_BAD_REQUEST:
            reason = getattr(response, "reason_phrase", "")
            msg = f"HTTP {response.status_code}: {reason}".strip()
            return WatchlistPollOutcome(
                entry=entry,
                status=SourceChangeStatus.ERROR,
                error_message=msg,
            )

        text = response.text
        new_hash = self.dedup_service.compute_hash(text)
        new_etag = response.headers.get("etag", entry.etag)
        new_last_modified = response.headers.get("last-modified", entry.last_modified)

        if entry.last_content_hash and entry.last_content_hash == new_hash:
            entry.etag = new_etag
            entry.last_modified = new_last_modified
            entry.last_checked_at = now_iso
            updated = self.repository.upsert_entry(entry)
            return WatchlistPollOutcome(entry=updated, status=SourceChangeStatus.UNCHANGED)

        status = SourceChangeStatus.MODIFIED if entry.last_content_hash else SourceChangeStatus.NEW
        baseline = (
            self.repository.load_baseline(entry.entry_id) if entry.last_content_hash else None
        )
        snapshot_path = self.repository.save_baseline(entry.entry_id, text)

        entry.etag = new_etag
        entry.last_modified = new_last_modified
        entry.last_content_hash = new_hash
        entry.last_checked_at = now_iso
        entry.baseline_snapshot_path = str(snapshot_path)
        updated = self.repository.upsert_entry(entry)
        return WatchlistPollOutcome(
            entry=updated,
            status=status,
            current_content=text,
            baseline_content=baseline,
        )

    def _read_local_content(self, path: Path) -> tuple[str | None, str]:
        """Read content from local file or directory, returning (content, error)."""
        try:
            if not path.exists():
                return None, f"Path not found: {path}"
            if path.is_file():
                if self._local_reader:
                    text = self._local_reader(path)
                else:
                    text = path.read_text(encoding="utf-8")
            elif path.is_dir():
                files = _collect_local_files(path)
                if not files:
                    return None, f"Directory is empty: {path}"
                if self._local_reader:
                    text = "\n\n".join(self._local_reader(f) for f in files)
                else:
                    text = "\n\n".join(
                        f.read_text(encoding="utf-8", errors="replace") for f in files
                    )
            else:
                return None, f"Path is neither a regular file nor a directory: {path}"

            if not text:
                return None, f"Path content is empty: {path}"
        except Exception as exc:  # noqa: BLE001
            return None, str(exc)

        return text, ""

    def _poll_local_dir_entry(self, entry: WatchlistEntry) -> WatchlistPollOutcome:
        """Poll local directory or single file for changes."""
        path = Path(entry.target_uri)
        text, err = self._read_local_content(path)
        if text is None:
            return WatchlistPollOutcome(
                entry=entry,
                status=SourceChangeStatus.ERROR,
                error_message=err,
            )

        now_iso = datetime.now(UTC).isoformat()
        new_hash = self.dedup_service.compute_hash(text)

        if entry.last_content_hash and entry.last_content_hash == new_hash:
            entry.last_checked_at = now_iso
            updated = self.repository.upsert_entry(entry)
            return WatchlistPollOutcome(entry=updated, status=SourceChangeStatus.UNCHANGED)

        status = SourceChangeStatus.MODIFIED if entry.last_content_hash else SourceChangeStatus.NEW
        baseline = (
            self.repository.load_baseline(entry.entry_id) if entry.last_content_hash else None
        )
        snapshot_path = self.repository.save_baseline(entry.entry_id, text)

        entry.last_content_hash = new_hash
        entry.last_checked_at = now_iso
        entry.baseline_snapshot_path = str(snapshot_path)
        updated = self.repository.upsert_entry(entry)
        return WatchlistPollOutcome(
            entry=updated,
            status=status,
            current_content=text,
            baseline_content=baseline,
        )

    def run_cycle(self, *, force: bool = False) -> WatchlistCycleResult:
        """Execute a full monitoring cycle over all enabled entries."""
        with self._lock:
            entries = self.repository.load_entries()
            now = datetime.now(UTC)
            checked_count = 0
            changed_outcomes: list[WatchlistPollOutcome] = []
            unchanged_ids: list[str] = []
            error_ids: list[str] = []

            for entry in entries:
                if not entry.enabled:
                    continue

                if _should_poll(entry, now, force=force):
                    checked_count += 1
                    outcome = self.poll_entry(entry.entry_id)
                    if outcome.status in {SourceChangeStatus.NEW, SourceChangeStatus.MODIFIED}:
                        changed_outcomes.append(outcome)
                    elif outcome.status == SourceChangeStatus.UNCHANGED:
                        unchanged_ids.append(entry.entry_id)
                    elif outcome.status == SourceChangeStatus.ERROR:
                        error_ids.append(entry.entry_id)

            summary_artifacts: list[ChangeSummaryArtifact] = []
            if changed_outcomes and (
                self.archive_dir or self.summarizer or self.tray_adapter or self.webhook_hub
            ):
                summary_artifacts = self.summarize_and_notify(
                    changed_outcomes,
                    archive_dir=self.archive_dir,
                    gateway=self.summarizer,
                    tray_adapter=self.tray_adapter,
                    webhook_hub=self.webhook_hub,
                )

            result = WatchlistCycleResult(
                checked_count=checked_count,
                changed_outcomes=tuple(changed_outcomes),
                unchanged_entry_ids=tuple(unchanged_ids),
                error_entry_ids=tuple(error_ids),
                summary_artifacts=tuple(summary_artifacts),
            )
            self._last_cycle_result = result
            return result

    def summarize_and_notify(  # noqa: C901, PLR0912, PLR0913, PLR0915
        self,
        changed_outcomes: Sequence[WatchlistPollOutcome] | None = None,
        *,
        notebook_name: str = "default",
        archive_dir: Path | str | None = None,
        gateway: Any | None = None,  # noqa: ANN401
        gateway_factory: Callable[[], Any] | None = None,
        tray_adapter: SystemTrayAdapter | None = None,
        webhook_hub: WebhookRelayHub | None = None,
        prompt: str = "",
    ) -> list[ChangeSummaryArtifact]:
        """Generate What's New change summaries, write to disk, and dispatch alerts."""
        with self._lock:
            if changed_outcomes is None:
                outcomes = (
                    list(self._last_cycle_result.changed_outcomes)
                    if self._last_cycle_result
                    else []
                )
            else:
                outcomes = list(changed_outcomes)

            effective_outcomes = [
                o
                for o in outcomes
                if o.status in {SourceChangeStatus.NEW, SourceChangeStatus.MODIFIED}
            ]
            if not effective_outcomes:
                return []

            deltas = [
                self.diff_analyzer.compute_delta(
                    entry_id=outcome.entry.entry_id,
                    target_uri=outcome.entry.target_uri,
                    title=outcome.entry.title or outcome.entry.target_uri,
                    baseline_text=outcome.baseline_content,
                    current_text=outcome.current_content or "",
                )
                for outcome in effective_outcomes
            ]

            bundles = self.diff_analyzer.package_delta_bundles(deltas, notebook_name=notebook_name)
            if bundles:
                delta_docs = [
                    SourceDocument(
                        id=f"delta_{b.id}",
                        title=b.title,
                        content=b.content,
                        url="",
                    )
                    for b in bundles
                ]
            else:
                delta_docs = [
                    self.diff_analyzer._format_delta_document(d)  # noqa: SLF001
                    for d in deltas
                    if d.has_changes
                ]

            gw: Any = gateway
            created_from_factory = False
            if gw is None:
                if gateway_factory is not None:
                    gw = gateway_factory()
                    created_from_factory = True
                elif callable(self.summarizer) and not hasattr(
                    self.summarizer, "summarize_changes"
                ):
                    gw = self.summarizer()
                    created_from_factory = True
                elif self.summarizer is not None:
                    gw = self.summarizer

            effective_notebook_id = (
                f"nb_{hashlib.sha256(notebook_name.encode('utf-8')).hexdigest()[:12]}"
            )
            summary_markdown = ""

            try:
                if (
                    gw is not None
                    and hasattr(gw, "select_notebook")
                    and callable(gw.select_notebook)
                ):
                    with contextlib.suppress(Exception):
                        selected_id = gw.select_notebook(notebook_name)
                        if selected_id is not None and str(selected_id).strip():
                            effective_notebook_id = str(selected_id).strip()

                if gw is not None and hasattr(gw, "upload_source") and callable(gw.upload_source):
                    for doc in delta_docs:
                        gw.upload_source(effective_notebook_id, doc)

                if (
                    gw is not None
                    and hasattr(gw, "summarize_changes")
                    and callable(gw.summarize_changes)
                ):
                    raw_summary = gw.summarize_changes(
                        effective_notebook_id, delta_docs, prompt=prompt
                    )
                    summary_markdown = str(raw_summary) if raw_summary is not None else ""

                if not summary_markdown.strip():
                    lines = [
                        f"# What's New Digest: {notebook_name}",
                        f"Generated: {datetime.now(UTC).isoformat()}",
                        "",
                        "## Changed Sources",
                    ]
                    for outcome in effective_outcomes:
                        title = outcome.entry.title or outcome.entry.target_uri
                        lines.append(f"- **{title}** ({outcome.status.value})")
                    lines.append("")
                    for doc in delta_docs:
                        lines.append(doc.content)
                        lines.append("")
                    summary_markdown = "\n".join(lines).strip()
            finally:
                if (
                    created_from_factory
                    and gw is not None
                    and hasattr(gw, "close")
                    and callable(gw.close)
                ):
                    with contextlib.suppress(Exception):
                        gw.close()

            resolved_archive_dir = Path(
                archive_dir or self.archive_dir or "./whats_new_summaries"
            ).expanduser()
            timestamp_str = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            uuid8 = uuid4().hex[:8]
            dest_path = resolved_archive_dir / f"whats_new_{timestamp_str}_{uuid8}.md"
            _atomic_write_text(dest_path, summary_markdown)

            for outcome in effective_outcomes:
                current = self.repository.get_entry(outcome.entry.entry_id)
                if current is None:
                    continue
                current.last_summary_path = str(dest_path.resolve())
                self.repository.upsert_entry(current)

            artifact = ChangeSummaryArtifact(
                summary_id=f"sum_{uuid8}",
                notebook_id=effective_notebook_id,
                summary_markdown=summary_markdown,
                archive_path=str(dest_path.resolve()),
                generated_at=datetime.now(UTC).isoformat(),
                changed_entry_ids=tuple(outcome.entry.entry_id for outcome in effective_outcomes),
            )

            effective_tray = tray_adapter or self.tray_adapter
            if effective_tray is not None:
                count = len(effective_outcomes)
                effective_tray.notify(
                    "What's New Change Summary",
                    f"Generated summary for {count} changed source(s).",
                )

            effective_webhook = webhook_hub or self.webhook_hub
            if effective_webhook is not None:
                effective_webhook.dispatch_event(
                    (
                        "summary_generated",
                        {
                            "summary_id": artifact.summary_id,
                            "notebook_id": artifact.notebook_id,
                            "archive_path": artifact.archive_path,
                            "changed_entry_ids": list(artifact.changed_entry_ids),
                            "summary_markdown": artifact.summary_markdown,
                        },
                    )
                )

            return [artifact]

    def attach_to_scheduler(self, interval_seconds: float = 60.0) -> TrayScheduler:
        """Create and wire a TrayScheduler for periodic background watchlist polling."""

        def _sync_step() -> None:
            self.run_cycle(force=False)

        return TrayScheduler(
            interval_seconds=interval_seconds,
            sync_callback=_sync_step,
        )
