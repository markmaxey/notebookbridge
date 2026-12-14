"""Sources & Discovery workspace builder."""

from __future__ import annotations

import hashlib
import inspect
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import flet as ft
import httpx

from notebookbridge.adapters.cloud_storage import CloudStorageFactory
from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper
from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter, IMAPProvider
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.media import ItemSelectionFilter, MediaTranscriptExtractor
from notebookbridge.extractors.recursive_url_crawler import RecursiveUrlCrawler
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.audio_downloader import AudioSTTFallbackPipeline
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)
from notebookbridge.services.web_discovery import WebResourceDiscoveryService

if TYPE_CHECKING:
    from collections.abc import Sequence

_HTTP_OK = 200


class _RobotsAwareCrawlingPolicy(EthicalCrawlingPolicy):
    """EthicalCrawlingPolicy extension that fetches and enforces robots.txt per origin."""

    def can_fetch(self, url: str, user_agent: str | None = None) -> bool:
        if not super().can_fetch(url, user_agent=user_agent):
            return False
        if not self.respect_robotstxt:
            return True

        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        parser = self._parser_cache.get(origin)
        if parser is None:
            parser = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            parser.set_url(robots_url)
            try:
                resp = httpx.get(
                    robots_url,
                    headers=self.get_headers(),
                    timeout=3.0,
                    follow_redirects=True,
                )
                if resp.status_code == _HTTP_OK:
                    parser.parse(resp.text.splitlines())
                else:
                    parser.parse(["User-agent: *", "Allow: /"])
            except (httpx.HTTPError, OSError):
                parser.parse(["User-agent: *", "Allow: /"])
            self._parser_cache[origin] = parser

        return parser.can_fetch(user_agent or self.user_agent, url)


@dataclass(frozen=True)
class _CrawlParams:
    url: str
    max_depth: int
    max_pages: int
    use_dynamic: bool
    respect_robots: bool
    force_dynamic: bool


@dataclass(frozen=True)
class _ImapParams:
    provider: IMAPProvider
    host: str
    port: int
    username: str
    password: str
    folder: str
    subject_query: str
    extract_attachments: bool


@dataclass(frozen=True)
class _MediaParams:
    url: str
    platform: str
    max_items: int | None
    title_pattern: str | None
    stt_enabled: bool
    downloads_dir: Path
    passthrough_enabled: bool = False


@dataclass(frozen=True)
class _CrawlForm:
    seed_url: ft.TextField
    max_depth: ft.TextField
    max_pages: ft.TextField
    use_dynamic: ft.Checkbox
    respect_robots: ft.Checkbox
    status_text: ft.Text


@dataclass(frozen=True)
class _ImapForm:
    provider: ft.Dropdown
    host: ft.TextField
    port: ft.TextField
    username: ft.TextField
    password: ft.TextField
    folder: ft.TextField
    subject: ft.TextField
    extract_attachments: ft.Checkbox
    status_text: ft.Text


@dataclass(frozen=True)
class _MediaForm:
    media_url: ft.TextField
    platform: ft.Dropdown
    max_items: ft.TextField
    title_pattern: ft.TextField
    stt_enabled: ft.Checkbox
    passthrough_enabled: ft.Checkbox
    status_text: ft.Text


class SourcesDiscoveryWorkspace(BaseWorkspace):
    """Workspace 2: Source Checklist, Local & Cloud, Web Crawl & IMAP, Media & Recommender."""

    workspace_name = WorkspaceName.SOURCES_DISCOVERY

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self._local_scan_status: str = "Ready to scan local directory or queue cloud URL."
        self._clipper_status: str = "Web Clipper server stopped."
        self._crawl_imap_status: str = "Configure web crawl depth or IMAP folder ingestion."
        self._media_rec_status: str = "Expand media playlists or generate topic recommendations."

        # Persisted input values across UI rebuilds
        self._local_dir_value: str | None = None
        self._cloud_url_value: str = ""
        self._clipper_port_value: str = "0"
        self._seed_url_value: str = ""
        self._max_depth_value: str = "2"
        self._max_pages_value: str = "10"
        self._use_dynamic: bool = False
        self._respect_robots: bool = True

        self._imap_provider: str = IMAPProvider.GMAIL.name
        self._imap_host: str = ""
        self._imap_port: str = "993"
        self._imap_user: str = ""
        self._imap_pass: str = ""
        self._imap_folder: str = "INBOX"
        self._imap_subject: str = ""
        self._imap_attachments: bool = True

        self._media_url_value: str = ""
        self._media_platform: str = "auto"
        self._max_media_items: str = "5"
        self._title_pattern: str = ""
        self._stt_enabled: bool = True
        self._passthrough_enabled: bool = False
        self._topic_value: str = ""
        self._max_recs: str = "5"
        self._min_relevance: str = "0.6"
        self._watchlist_uri_value: str = ""
        self._watchlist_interval_value: str = "3600"
        self._watchlist_status: str = "Ready to register monitored watchlist sources."

        self._clipper_endpoint: WebClipperEndpoint | None = None
        self._clipper_lock: threading.Lock = threading.Lock()
        self._clipped_items: list[dict[str, Any]] = []
        self._disconnect_hooked_pages: set[int] = set()

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Sources & Discovery."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Source Checklist", self._build_checklist_tab()),
                        ("Local & Cloud", self._build_local_cloud_tab()),
                        ("Web Crawl & IMAP", self._build_crawl_imap_tab()),
                        ("Media & Recommender", self._build_media_recommender_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _refresh_after_task(self) -> None:
        update_ui_fn = getattr(self.app, "_update_ui", None)
        if callable(update_ui_fn):
            update_ui_fn()
        else:
            self.update_page()

    def _upsert_documents(
        self,
        docs: Sequence[SourceDocument],
        *,
        file_type: str,
        default_url: str = "",
    ) -> int:
        candidates: list[dict[str, Any]] = []
        for doc in docs:
            existing_idx = next(
                (
                    idx
                    for idx, existing in enumerate(self.state.extracted_documents)
                    if existing.id == doc.id and doc.id
                ),
                None,
            )
            if existing_idx is not None:
                self.state.extracted_documents[existing_idx] = doc
            else:
                self.state.extracted_documents.append(doc)

            source_url = doc.url or (doc.metadata.source_url if doc.metadata else "") or default_url
            preview = " ".join(doc.content.split())[:280]
            cid = doc.id or f"{file_type}_{len(self.state.candidate_sources) + len(candidates) + 1}"
            candidates.append(
                {
                    "id": cid,
                    "title": doc.title or source_url or cid,
                    "file_type": file_type,
                    "word_count": doc.word_count,
                    "selected": True,
                    "is_mock": False,
                    "path_or_url": source_url,
                    "content_preview": preview or f"Extracted {file_type} content",
                }
            )
        return self.state.merge_candidates(candidates)

    def _parse_int_field(
        self,
        field: ft.TextField,
        default: str,
        *,
        min_value: int,
        error_msg: str,
    ) -> int | None:
        raw = (field.value or default).strip()
        try:
            val = int(raw)
        except ValueError:
            field.error = error_msg
            self.update_page()
            return None
        if val < min_value:
            field.error = error_msg
            self.update_page()
            return None
        field.error = None
        return val

    def _build_checklist_tab(self) -> ft.Control:
        legacy_builder = getattr(self.app, "_build_source_checklist_view", None)
        if callable(legacy_builder):
            ctrl = legacy_builder()
            if isinstance(ctrl, ft.Control):
                return ctrl

        total = len(self.state.candidate_sources)
        selected = sum(1 for item in self.state.candidate_sources if item.get("selected"))
        return ft.Column(
            controls=[
                ft.Text(f"Candidate Sources ({selected} / {total} selected)"),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Select All",
                            icon=ft.Icons.CHECK_BOX,
                            on_click=lambda _e: self._toggle_all(selected=True),
                        ),
                        ft.OutlinedButton(
                            "Deselect All",
                            icon=ft.Icons.CHECK_BOX_OUTLINE_BLANK,
                            on_click=lambda _e: self._toggle_all(selected=False),
                        ),
                    ],
                    spacing=10,
                ),
            ],
            spacing=12,
            expand=True,
        )

    def _toggle_all(self, *, selected: bool) -> None:
        if selected and hasattr(self.app, "select_all_candidates"):
            self.app.select_all_candidates()
        elif not selected and hasattr(self.app, "deselect_all_candidates"):
            self.app.deselect_all_candidates()
        else:
            for item in self.state.candidate_sources:
                item["selected"] = selected
            self.update_page()

    @staticmethod
    def _supports_kwarg(fn: Any, param_name: str) -> bool:  # noqa: ANN401
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            return False
        return param_name in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )

    def _count_scanned_for_target(self, target_path: Path) -> int:
        resolved_target = target_path.resolve()
        matched = 0
        for item in self.state.candidate_sources:
            raw_loc = str(item.get("path_or_url", "")).strip()
            if not raw_loc or raw_loc.startswith(("http://", "https://")):
                continue
            loc_path = Path(raw_loc).expanduser().resolve()
            if resolved_target in {loc_path, loc_path.parent}:
                matched += 1
        return matched

    def _run_local_scan(self, dir_field: ft.TextField, scan_status: ft.Text) -> None:
        target = (dir_field.value or "").strip()
        self._local_dir_value = target
        if not target:
            dir_field.error = "Enter a directory path to scan."
            self.update_page()
            return
        dir_field.error = None
        loader = getattr(self.app, "load_candidate_sources_from_path", None)
        if not callable(loader):
            msg = "Local source scanner is not available on this host."
            self._local_scan_status = msg
            self._set_status(scan_status, msg)
            return

        def _on_scan_complete(_res: Any) -> None:  # noqa: ANN401
            target_path = Path(target).expanduser()
            if not target_path.exists():
                msg = f"Directory not found: {target}"
            else:
                scanned_count = self._count_scanned_for_target(target_path)
                if scanned_count == 0:
                    msg = f"No parseable sources found in {target}."
                else:
                    msg = (
                        f"Scanned sources from {target} "
                        f"({scanned_count} source(s), {len(self.state.candidate_sources)} total)"
                    )
            self._local_scan_status = msg
            scan_status.value = msg
            self._refresh_after_task()

        def _on_scan_error(exc: BaseException) -> None:
            self.record_error(exc, scan_status)
            self._local_scan_status = str(scan_status.value or "")

        loader_kwargs = {"update_ui": False} if self._supports_kwarg(loader, "update_ui") else {}
        try:
            self.coordinator.run_background_task(
                loader,
                target,
                page=getattr(self.app, "_page", None),
                on_complete=_on_scan_complete,
                on_error=_on_scan_error,
                **loader_kwargs,
            )
        except Exception as exc:  # noqa: BLE001
            _on_scan_error(exc)

    def _run_cloud_ingest(self, cloud_url_field: ft.TextField, scan_status: ft.Text) -> None:
        url = (cloud_url_field.value or "").strip()
        self._cloud_url_value = url
        parsed = urlparse(url)
        if not url or parsed.scheme not in ("http", "https") or not parsed.netloc:
            cloud_url_field.error = "Enter a valid HTTP/HTTPS cloud storage URL."
            self.update_page()
            return
        cloud_url_field.error = None

        cloud_fetcher = getattr(self.app, "_cloud_fetcher", None)

        def _extract_cloud() -> list[SourceDocument]:
            factory_fn = getattr(CloudStorageFactory, "create_scraper", None)
            scraper = (
                factory_fn(url)
                if callable(factory_fn)
                else CloudStorageFactory.get_scraper(url, fetcher=cloud_fetcher)
            )
            return scraper.extract_sources(url)

        def _on_complete(docs: list[SourceDocument]) -> None:
            added = self._upsert_documents(docs, file_type="web", default_url=url)
            msg = f"Ingested {added} cloud document(s) from {url}."
            self._local_scan_status = msg
            scan_status.value = msg
            self._refresh_after_task()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, scan_status)
            self._local_scan_status = str(scan_status.value or "")

        self.coordinator.run_background_task(
            _extract_cloud,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _ensure_page_disconnect_cleanup(self) -> None:
        page = getattr(self.app, "_page", None)
        if page is None or id(page) in self._disconnect_hooked_pages:
            return
        self._disconnect_hooked_pages.add(id(page))
        prev_disconnect = getattr(page, "on_disconnect", None)

        def _on_disconnect(event: Any = None) -> None:  # noqa: ANN401
            self._stop_web_clipper()
            if callable(prev_disconnect):
                prev_disconnect(event)

        page.on_disconnect = _on_disconnect

    def _start_web_clipper(self, port_field: ft.TextField, clipper_status: ft.Text) -> None:
        port = self._parse_int_field(
            port_field,
            "0",
            min_value=0,
            error_msg="Enter a non-negative integer port.",
        )
        if port is None:
            return
        self._clipper_port_value = str(port)

        if self._clipper_endpoint is not None and self._clipper_endpoint.is_running():
            msg = f"Web Clipper already running on http://127.0.0.1:{self._clipper_endpoint.port}"
            self._clipper_status = msg
            self._set_status(clipper_status, msg)
            return

        endpoint = WebClipperEndpoint(
            host="127.0.0.1",
            port=port,
            state=self.state.ingestion_state,
        )
        orig_handler = endpoint.handle_clip_request
        clipped_queue = self._clipped_items
        clipper_lock = self._clipper_lock

        def _recording_handler(
            payload_dict: Any,  # noqa: ANN401
            token_header: str | None = None,
        ) -> dict[str, Any]:
            result = orig_handler(payload_dict, token_header=token_header)
            with clipper_lock:
                clipped_queue.append(result)
            return result

        endpoint.handle_clip_request = _recording_handler  # type: ignore[method-assign]
        endpoint.start()
        self._clipper_endpoint = endpoint
        self._ensure_page_disconnect_cleanup()
        msg = f"Web Clipper listening on http://127.0.0.1:{endpoint.port}"
        self._clipper_status = msg
        self._set_status(clipper_status, msg)

    def _stop_web_clipper(self, clipper_status: ft.Text | None = None) -> None:
        if self._clipper_endpoint is not None:
            self._clipper_endpoint.stop()
            self._clipper_endpoint = None
        msg = "Web Clipper server stopped."
        self._clipper_status = msg
        if clipper_status is not None:
            self._set_status(clipper_status, msg)

    def _drain_web_clipper(self, clipper_status: ft.Text) -> None:
        with self._clipper_lock:
            drained = list(self._clipped_items)
            self._clipped_items.clear()

        if not drained:
            msg = "No clipped web items queued."
            self._clipper_status = msg
            self._set_status(clipper_status, msg)
            return
        docs = [
            SourceDocument(
                id=str(item.get("source_id", "")),
                title=str(item.get("title") or item.get("url", "")),
                content=str(item.get("cleaned_content") or ""),
                url=str(item.get("url", "")),
                metadata=ContextMetadata(
                    source_url=str(item.get("url", "")),
                    title=str(item.get("title") or item.get("url", "")),
                ),
            )
            for item in drained
        ]
        added = self._upsert_documents(docs, file_type="web")
        msg = f"Drained {added} clipped web source(s) to checklist."
        self._clipper_status = msg
        clipper_status.value = msg
        self._refresh_after_task()

    def _build_local_cloud_tab(self) -> ft.Control:
        scan_status = ft.Text(self._local_scan_status, italic=True)
        clipper_status = ft.Text(self._clipper_status, italic=True)
        dir_val = (
            self._local_dir_value
            if self._local_dir_value is not None
            else str(self.state.downloads_dir)
        )
        dir_field = ft.TextField(
            label="Local Directory Path",
            value=dir_val,
            on_change=lambda e: setattr(self, "_local_dir_value", e.control.value or ""),
            expand=True,
        )
        cloud_url_field = ft.TextField(
            label="Cloud Storage / Web Clipper URL",
            value=self._cloud_url_value,
            on_change=lambda e: setattr(self, "_cloud_url_value", e.control.value or ""),
        )
        clipper_port_field = ft.TextField(
            label="Web Clipper Port",
            value=self._clipper_port_value,
            on_change=lambda e: setattr(self, "_clipper_port_value", e.control.value or "0"),
        )

        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        dir_field,
                        ft.OutlinedButton(
                            "Browse Scan Dir",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._open_directory_picker(
                                dir_field,
                                "Select Local Directory to Scan",
                                status_text=scan_status,
                                on_picked=lambda picked: setattr(self, "_local_dir_value", picked),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                ft.FilledButton(
                    "Scan Local Path",
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=lambda _e: self._run_local_scan(dir_field, scan_status),
                ),
                ft.Divider(),
                cloud_url_field,
                ft.OutlinedButton(
                    "Queue Cloud URL",
                    icon=ft.Icons.CLOUD_DOWNLOAD,
                    on_click=lambda _e: self._run_cloud_ingest(cloud_url_field, scan_status),
                ),
                scan_status,
                ft.Divider(),
                clipper_port_field,
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Start Web Clipper",
                            icon=ft.Icons.PLAY_ARROW,
                            on_click=lambda _e: self._start_web_clipper(
                                clipper_port_field, clipper_status
                            ),
                        ),
                        ft.OutlinedButton(
                            "Stop Web Clipper",
                            icon=ft.Icons.STOP,
                            on_click=lambda _e: self._stop_web_clipper(clipper_status),
                        ),
                        ft.OutlinedButton(
                            "Drain Web Clipper",
                            icon=ft.Icons.DOWNLOAD_DONE,
                            on_click=lambda _e: self._drain_web_clipper(clipper_status),
                        ),
                    ],
                    spacing=8,
                ),
                clipper_status,
                ft.Divider(),
                ft.Text("Watchlist Monitoring", weight=ft.FontWeight.BOLD),
                ft.TextField(
                    label="Watchlist URI",
                    value=self._watchlist_uri_value,
                    on_change=lambda e: setattr(
                        self, "_watchlist_uri_value", e.control.value or ""
                    ),
                ),
                ft.TextField(
                    label="Polling Interval (seconds)",
                    value=self._watchlist_interval_value,
                    on_change=lambda e: setattr(
                        self, "_watchlist_interval_value", e.control.value or "3600"
                    ),
                ),
                ft.FilledButton(
                    "Add to Watchlist",
                    icon=ft.Icons.BOOKMARK_ADD,
                    on_click=lambda _e: self._on_add_watchlist_clicked(),
                ),
                ft.Text(self._watchlist_status, italic=True),
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_add_watchlist_clicked(self) -> None:
        uri = (self._watchlist_uri_value or "").strip()
        interval_str = (self._watchlist_interval_value or "3600").strip()
        interval = int(interval_str) if interval_str.isdigit() and int(interval_str) > 0 else 3600
        if not uri:
            self._watchlist_status = "Watchlist URI cannot be empty."
            self._refresh_after_task()
            return
        entry = self.register_watchlist_entry(uri, interval_seconds=interval)
        self._watchlist_status = f"Added watchlist entry: {entry.get('entry_id')}"
        self._refresh_after_task()

    def register_watchlist_entry(
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
    ) -> dict[str, Any]:
        """Register a new watchlist entry into GUI workspace state."""
        e_id = entry_id or f"wl_{hashlib.sha256(target_uri.encode('utf-8')).hexdigest()[:12]}"
        entry_data = {
            "entry_id": e_id,
            "target_uri": target_uri,
            "title": title or target_uri,
            "interval_seconds": interval_seconds,
            "source_kind": source_kind,
            "enabled": True,
        }
        existing = next(
            (e for e in self.state.watchlist_entries if e.get("entry_id") == e_id),
            None,
        )
        if existing:
            existing.update(entry_data)
        else:
            self.state.watchlist_entries.append(entry_data)
        self._watchlist_status = f"Added watchlist entry: {e_id}"
        return entry_data

    def _execute_crawl_job(self, params: _CrawlParams) -> list[SourceDocument]:
        policy = _RobotsAwareCrawlingPolicy(
            default_delay_seconds=0.0,
            respect_robotstxt=params.respect_robots,
        )
        page_factory = getattr(self.app, "_dynamic_page_factory", None)
        if params.force_dynamic:
            with DynamicWebScraper(policy=policy, page_factory=page_factory) as scraper:
                return [scraper.scrape_url(params.url)]

        crawler = RecursiveUrlCrawler(
            max_pages_per_domain=params.max_pages,
            max_depth=params.max_depth,
            policy=policy,
        )
        default_fetch = crawler._default_fetcher  # noqa: SLF001

        def _policy_fetcher(target_url: str) -> SourceDocument | None:
            if not policy.can_fetch(target_url):
                return None
            if params.use_dynamic:
                with DynamicWebScraper(policy=policy, page_factory=page_factory) as scraper:
                    return scraper.scrape_url(target_url)
            return default_fetch(target_url)

        crawler.fetcher = _policy_fetcher
        return crawler.crawl(params.url)

    def _run_web_crawl(self, form: _CrawlForm, *, force_dynamic: bool = False) -> None:
        url = (form.seed_url.value or "").strip()
        self._seed_url_value = url
        parsed = urlparse(url)
        if not url or parsed.scheme not in ("http", "https") or not parsed.netloc:
            form.seed_url.error = "Enter a valid HTTP/HTTPS URL."
            self.update_page()
            return
        form.seed_url.error = None

        max_depth = self._parse_int_field(
            form.max_depth,
            "2",
            min_value=0,
            error_msg="Enter a non-negative integer depth.",
        )
        max_pages = self._parse_int_field(
            form.max_pages,
            "10",
            min_value=1,
            error_msg="Enter a positive integer (>= 1).",
        )
        if max_depth is None or max_pages is None:
            return
        self._max_depth_value = str(max_depth)
        self._max_pages_value = str(max_pages)

        params = _CrawlParams(
            url=url,
            max_depth=max_depth,
            max_pages=max_pages,
            use_dynamic=bool(form.use_dynamic.value),
            respect_robots=bool(form.respect_robots.value),
            force_dynamic=force_dynamic,
        )

        def _on_complete(docs: list[SourceDocument]) -> None:
            added = self._upsert_documents(docs, file_type="web", default_url=url)
            msg = f"Crawled {len(docs)} page(s), added {added} candidate(s)."
            self._crawl_imap_status = msg
            form.status_text.value = msg
            self._refresh_after_task()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, form.status_text)
            self._crawl_imap_status = str(form.status_text.value or "")

        self.coordinator.run_background_task(
            self._execute_crawl_job,
            params,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _execute_imap_fetch(self, params: _ImapParams) -> list[SourceDocument]:
        imap_factory = getattr(self.app, "_imap_factory", None)
        injected: Any = None
        if callable(imap_factory):
            try:
                injected = imap_factory(
                    provider=params.provider,
                    host=params.host,
                    port=params.port,
                    username=params.username,
                    password=params.password,
                    folder=params.folder,
                )
            except TypeError:
                injected = imap_factory()

        subject_text = params.subject_query.strip()
        gmail_query = f'SUBJECT "{subject_text}"' if subject_text else "ALL"

        if injected is not None and hasattr(injected, "fetch_attachments"):
            fetch_kwargs: dict[str, Any] = {"folder_name": params.folder, "include_body": True}
            if self._supports_kwarg(injected.fetch_attachments, "query"):
                fetch_kwargs["query"] = gmail_query
            docs = list(injected.fetch_attachments(**fetch_kwargs))
            return docs if params.extract_attachments else [d for d in docs if not d.is_attachment]

        if injected is not None and hasattr(injected, "search_inbox"):
            try:
                messages = injected.search_inbox(subject_query=params.subject_query)
                docs = [
                    doc for msg in messages for doc in injected.convert_to_source_documents(msg)
                ]
            finally:
                if hasattr(injected, "disconnect"):
                    injected.disconnect()
            if params.extract_attachments:
                return docs
            return [d for d in docs if "_attachment_" not in d.id]

        if params.provider == IMAPProvider.GMAIL or params.folder.upper() != "INBOX":
            scraper = GmailAttachmentScraper(
                username=params.username,
                password=params.password,
                host=params.host,
                port=params.port,
                client=injected,
            )
            try:
                scraper.connect()
                docs = scraper.fetch_attachments(
                    folder_name=params.folder,
                    query=gmail_query,
                    include_body=True,
                )
            finally:
                scraper.disconnect()
            return docs if params.extract_attachments else [d for d in docs if not d.is_attachment]

        adapter = IMAPEmailAdapter(
            username=params.username,
            password=params.password,
            provider=params.provider,
            host=params.host,
            port=params.port,
            client=injected,
        )
        try:
            adapter.connect()
            messages = adapter.search_inbox(subject_query=params.subject_query)
            docs = [doc for msg in messages for doc in adapter.convert_to_source_documents(msg)]
        finally:
            adapter.disconnect()
        if params.extract_attachments:
            return docs
        return [d for d in docs if "_attachment_" not in d.id]

    def _run_imap_ingest(self, form: _ImapForm) -> None:
        username = (form.username.value or "").strip()
        if not username:
            form.username.error = "Enter an IMAP username or email."
            self.update_page()
            return
        form.username.error = None
        self._imap_user = username

        port = self._parse_int_field(
            form.port,
            "993",
            min_value=1,
            error_msg="Enter a valid positive port.",
        )
        if port is None:
            return
        self._imap_port = str(port)

        provider_key = str(form.provider.value or IMAPProvider.GMAIL.name)
        provider = (
            IMAPProvider[provider_key]
            if provider_key in IMAPProvider.__members__
            else IMAPProvider.GMAIL
        )
        host = (form.host.value or "").strip() or provider.value[0] or "imap.gmail.com"
        params = _ImapParams(
            provider=provider,
            host=host,
            port=port,
            username=username,
            password=form.password.value or "",
            folder=(form.folder.value or "INBOX").strip() or "INBOX",
            subject_query=(form.subject.value or "").strip(),
            extract_attachments=bool(form.extract_attachments.value),
        )

        def _on_complete(docs: list[SourceDocument]) -> None:
            added = self._upsert_documents(docs, file_type="email")
            msg = f"Fetched {len(docs)} email/attachment document(s), added {added} candidate(s)."
            self._crawl_imap_status = msg
            form.status_text.value = msg
            self._refresh_after_task()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, form.status_text)
            self._crawl_imap_status = str(form.status_text.value or "")

        self.coordinator.run_background_task(
            self._execute_imap_fetch,
            params,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _build_crawl_imap_tab(self) -> ft.Control:
        crawl_status = ft.Text(self._crawl_imap_status, italic=True)
        seed_url_field = ft.TextField(
            label="Seed Web URL",
            value=self._seed_url_value,
            on_change=lambda e: setattr(self, "_seed_url_value", e.control.value or ""),
        )
        max_depth_field = ft.TextField(
            label="Max Crawl Depth",
            value=self._max_depth_value,
            on_change=lambda e: setattr(self, "_max_depth_value", e.control.value or "2"),
        )
        max_pages_field = ft.TextField(
            label="Max Pages Per Domain",
            value=self._max_pages_value,
            on_change=lambda e: setattr(self, "_max_pages_value", e.control.value or "10"),
        )
        use_dynamic_chk = ft.Checkbox(
            label="Use Dynamic Playwright Scraper",
            value=self._use_dynamic,
            on_change=lambda e: setattr(self, "_use_dynamic", bool(e.control.value)),
        )
        robots_chk = ft.Checkbox(
            label="Enforce robots.txt Ethical Policy",
            value=self._respect_robots,
            on_change=lambda e: setattr(self, "_respect_robots", bool(e.control.value)),
        )

        imap_provider_dd = ft.Dropdown(
            label="IMAP Provider",
            value=self._imap_provider,
            options=[ft.dropdown.Option(p.name) for p in IMAPProvider],
            on_select=lambda e: setattr(
                self,
                "_imap_provider",
                str(getattr(e, "data", None) or e.control.value or IMAPProvider.GMAIL.name),
            ),
        )
        imap_host_field = ft.TextField(
            label="IMAP Host",
            value=self._imap_host,
            on_change=lambda e: setattr(self, "_imap_host", e.control.value or ""),
        )
        imap_port_field = ft.TextField(
            label="IMAP Port",
            value=self._imap_port,
            on_change=lambda e: setattr(self, "_imap_port", e.control.value or "993"),
        )
        imap_user_field = ft.TextField(
            label="IMAP Username / Email",
            value=self._imap_user,
            on_change=lambda e: setattr(self, "_imap_user", e.control.value or ""),
        )
        imap_pass_field = ft.TextField(
            label="IMAP Password / App Token",
            value=self._imap_pass,
            password=True,
            can_reveal_password=True,
            on_change=lambda e: setattr(self, "_imap_pass", e.control.value or ""),
        )
        imap_folder_field = ft.TextField(
            label="IMAP Folder",
            value=self._imap_folder,
            on_change=lambda e: setattr(self, "_imap_folder", e.control.value or "INBOX"),
        )
        imap_subject_field = ft.TextField(
            label="Subject Query (optional)",
            value=self._imap_subject,
            on_change=lambda e: setattr(self, "_imap_subject", e.control.value or ""),
        )
        imap_attachments_chk = ft.Checkbox(
            label="Extract Email Attachments",
            value=self._imap_attachments,
            on_change=lambda e: setattr(self, "_imap_attachments", bool(e.control.value)),
        )

        crawl_form = _CrawlForm(
            seed_url=seed_url_field,
            max_depth=max_depth_field,
            max_pages=max_pages_field,
            use_dynamic=use_dynamic_chk,
            respect_robots=robots_chk,
            status_text=crawl_status,
        )
        imap_form = _ImapForm(
            provider=imap_provider_dd,
            host=imap_host_field,
            port=imap_port_field,
            username=imap_user_field,
            password=imap_pass_field,
            folder=imap_folder_field,
            subject=imap_subject_field,
            extract_attachments=imap_attachments_chk,
            status_text=crawl_status,
        )

        return ft.Column(
            controls=[
                seed_url_field,
                ft.Row(controls=[max_depth_field, max_pages_field], spacing=10),
                use_dynamic_chk,
                robots_chk,
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Run Web Crawl",
                            icon=ft.Icons.LANGUAGE,
                            on_click=lambda _e: self._run_web_crawl(
                                crawl_form, force_dynamic=False
                            ),
                        ),
                        ft.OutlinedButton(
                            "Scrape Dynamic Page",
                            icon=ft.Icons.WEB,
                            on_click=lambda _e: self._run_web_crawl(crawl_form, force_dynamic=True),
                        ),
                    ],
                    spacing=10,
                ),
                ft.Divider(),
                imap_provider_dd,
                ft.Row(controls=[imap_host_field, imap_port_field], spacing=10),
                ft.Row(controls=[imap_user_field, imap_pass_field], spacing=10),
                ft.Row(controls=[imap_folder_field, imap_subject_field], spacing=10),
                imap_attachments_chk,
                ft.FilledButton(
                    "Fetch IMAP Emails",
                    icon=ft.Icons.EMAIL,
                    on_click=lambda _e: self._run_imap_ingest(imap_form),
                ),
                crawl_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _build_media_document(
        self,
        *,
        title: str,
        media_url: str,
        transcript: str,
        params: _MediaParams,
        stt_pipeline: AudioSTTFallbackPipeline,
    ) -> SourceDocument:
        resolved_transcript = transcript.strip()
        needs_stt = not resolved_transcript or resolved_transcript.startswith(
            ("[Transcript unavailable", "[Vimeo captions unavailable")
        )
        if (params.stt_enabled or params.passthrough_enabled) and needs_stt and media_url:
            passthrough_gateway = (
                getattr(self.app, "_target_gateway", None) if params.passthrough_enabled else None
            )
            fallback_res = stt_pipeline.process_audio_fallback(
                media_url,
                params.downloads_dir,
                allow_local_stt=params.stt_enabled,
                passthrough_gateway=passthrough_gateway,
            )
            resolved_transcript = fallback_res.transcript

        doc_id = f"media_{hashlib.sha256(f'{title}:{media_url}'.encode()).hexdigest()[:10]}"
        return SourceDocument(
            id=doc_id,
            title=title or media_url,
            content=resolved_transcript or title,
            url=media_url,
            metadata=ContextMetadata(source_url=media_url, title=title or media_url),
        )

    def _execute_media_job(self, params: _MediaParams) -> list[SourceDocument]:
        extractor = MediaTranscriptExtractor()
        selection_filter = ItemSelectionFilter(
            max_items=params.max_items,
            title_pattern=params.title_pattern,
        )
        stt_pipeline = AudioSTTFallbackPipeline(
            stt_engine=(getattr(self.app, "_stt_engine", None) if params.stt_enabled else None),
            downloader=getattr(self.app, "_audio_downloader", None),
        )

        url = params.url
        lowered = url.lower()
        platform = params.platform

        if platform == "rss" or lowered.endswith((".xml", ".rss")) or url.lstrip().startswith("<"):
            rss_xml = (
                url
                if url.lstrip().startswith("<")
                else httpx.get(url, timeout=10.0, follow_redirects=True).text
            )
            episodes = extractor.expand_apple_podcast_show(
                url,
                rss_content=rss_xml,
                selection_filter=selection_filter,
            )
            return [
                self._build_media_document(
                    title=str(ep.get("title") or url),
                    media_url=str(ep.get("media_url") or ep.get("enclosure_url") or url),
                    transcript=str(ep.get("transcript") or ""),
                    params=params,
                    stt_pipeline=stt_pipeline,
                )
                for ep in episodes
            ]

        if platform == "apple" or "podcasts.apple.com" in lowered:
            episodes = extractor.expand_apple_podcast_show(url, selection_filter=selection_filter)
            return [
                self._build_media_document(
                    title=str(ep.get("title") or url),
                    media_url=str(ep.get("media_url") or url),
                    transcript=str(ep.get("transcript") or ""),
                    params=params,
                    stt_pipeline=stt_pipeline,
                )
                for ep in episodes
            ]

        if platform == "vimeo" or "vimeo.com" in lowered:
            vtt_map = getattr(self.app, "_vimeo_vtt_map", None)
            if "showcase" in lowered:
                vid_urls = extractor.expand_vimeo_showcase(
                    url,
                    selection_filter=selection_filter,
                    mock_items=getattr(self.app, "_vimeo_showcase_items", None),
                )
                return [
                    self._build_media_document(
                        title=vid_url,
                        media_url=vid_url,
                        transcript=extractor.extract_vimeo_captions(vid_url, vtt_data=vtt_map),
                        params=params,
                        stt_pipeline=stt_pipeline,
                    )
                    for vid_url in vid_urls
                ]
            return [
                self._build_media_document(
                    title=url,
                    media_url=url,
                    transcript=extractor.extract_vimeo_captions(url, vtt_data=vtt_map),
                    params=params,
                    stt_pipeline=stt_pipeline,
                )
            ]

        caption_data = getattr(self.app, "_youtube_caption_data", None)
        if "list=" in lowered or "playlist" in lowered:
            vid_urls = extractor.expand_youtube_playlist(
                url,
                selection_filter=selection_filter,
                mock_items=getattr(self.app, "_youtube_playlist_items", None),
            )
            return [
                self._build_media_document(
                    title=vid_url,
                    media_url=vid_url,
                    transcript=extractor.extract_youtube_transcript(
                        vid_url, caption_data=caption_data
                    ),
                    params=params,
                    stt_pipeline=stt_pipeline,
                )
                for vid_url in vid_urls
            ]

        return [
            self._build_media_document(
                title=url,
                media_url=url,
                transcript=extractor.extract_youtube_transcript(url, caption_data=caption_data),
                params=params,
                stt_pipeline=stt_pipeline,
            )
        ]

    def _run_media_extract(self, form: _MediaForm) -> None:
        url = (form.media_url.value or "").strip()
        self._media_url_value = url
        if not url:
            form.media_url.error = "Enter a media or playlist URL."
            self.update_page()
            return
        form.media_url.error = None

        max_items = self._parse_int_field(
            form.max_items,
            "5",
            min_value=1,
            error_msg="Enter a positive integer (>= 1).",
        )
        if max_items is None:
            return
        self._max_media_items = str(max_items)

        pattern_str = (form.title_pattern.value or "").strip() or None
        params = _MediaParams(
            url=url,
            platform=str(form.platform.value or "auto"),
            max_items=max_items,
            title_pattern=pattern_str,
            stt_enabled=bool(form.stt_enabled.value),
            downloads_dir=self.state.downloads_dir,
            passthrough_enabled=bool(form.passthrough_enabled.value),
        )

        def _on_complete(docs: list[SourceDocument]) -> None:
            added = self._upsert_documents(docs, file_type="media", default_url=url)
            msg = f"Expanded {len(docs)} media episode(s), added {added} candidate(s)."
            self._media_rec_status = msg
            form.status_text.value = msg
            self._refresh_after_task()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, form.status_text)
            self._media_rec_status = str(form.status_text.value or "")

        self.coordinator.run_background_task(
            self._execute_media_job,
            params,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _execute_recommendations(
        self,
        topic: str,
        max_recs: int,
        min_rel: float,
        docs_snapshot: Sequence[SourceDocument],
    ) -> list[ResourceRecommendation]:
        search_adapter = getattr(self.app, "_search_adapter", None)
        engine = ResourceRecommendationEngine(search_adapter=search_adapter)
        target_notebook = {
            "name": "NotebookBridge Workspace",
            "description": topic,
            "sources": list(docs_snapshot),
        }
        recs = engine.recommend_resources(
            target_notebook,
            topic,
            max_results=max_recs,
            similarity_threshold=min_rel,
        )
        if docs_snapshot and callable(search_adapter):
            seen_urls = {r.url for r in recs}
            discovered = WebResourceDiscoveryService(
                search_adapter=search_adapter
            ).discover_candidates(
                docs_snapshot,
                min_relevance=min_rel,
            )
            for cand in discovered:
                if cand.url not in seen_urls and len(recs) < max_recs:
                    seen_urls.add(cand.url)
                    recs.append(
                        ResourceRecommendation(
                            url=cand.url,
                            title=cand.title,
                            snippet=cand.snippet,
                            relevance_score=cand.relevance_score,
                            auto_approved=cand.auto_approved,
                            source=cand.source,
                        )
                    )
        return recs

    def _run_recommender(
        self,
        *,
        topic_field: ft.TextField,
        max_recs_field: ft.TextField,
        min_rel_field: ft.TextField,
        status_text: ft.Text,
    ) -> None:
        docs_snapshot = list(self.state.extracted_documents)
        topic = (topic_field.value or "").strip()
        self._topic_value = topic
        if not topic and not docs_snapshot:
            topic_field.error = "Enter a topic description or load source documents first."
            self.update_page()
            return
        topic_field.error = None

        max_recs = self._parse_int_field(
            max_recs_field,
            "5",
            min_value=1,
            error_msg="Enter a positive integer (>= 1).",
        )
        if max_recs is None:
            return
        self._max_recs = str(max_recs)

        try:
            min_rel = float((min_rel_field.value or "0.6").strip())
        except ValueError:
            min_rel_field.error = "Enter a number between 0.0 and 1.0."
            self.update_page()
            return
        if not (0.0 <= min_rel <= 1.0):
            min_rel_field.error = "Enter a number between 0.0 and 1.0."
            self.update_page()
            return
        min_rel_field.error = None
        self._min_relevance = str(min_rel)

        def _on_complete(recs: list[ResourceRecommendation]) -> None:
            candidate_items: list[dict[str, Any]] = []
            for rec in recs:
                checklist_item = rec.to_checklist_item()
                candidate_items.append(
                    {
                        "id": f"rec_{hashlib.sha256(rec.url.encode()).hexdigest()[:10]}",
                        "title": rec.title,
                        "file_type": "web",
                        "word_count": max(len((rec.snippet or rec.title).split()), 1),
                        "selected": bool(checklist_item.get("checked", False)),
                        "is_mock": False,
                        "path_or_url": rec.url,
                        "content_preview": (
                            f"[Score: {rec.relevance_score:.2f}] {rec.snippet or rec.title}"
                        ),
                        "relevance_score": rec.relevance_score,
                        "source": rec.source,
                    }
                )
            added = self.state.merge_candidates(candidate_items)
            msg = f"Recommended {len(recs)} resource(s), added {added} checklist item(s)."
            self._media_rec_status = msg
            status_text.value = msg
            self._refresh_after_task()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._media_rec_status = str(status_text.value or "")

        self.coordinator.run_background_task(
            self._execute_recommendations,
            topic,
            max_recs,
            min_rel,
            docs_snapshot,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _build_media_recommender_tab(self) -> ft.Control:
        media_status = ft.Text(self._media_rec_status, italic=True)
        media_url_field = ft.TextField(
            label="Media / Playlist URL",
            value=self._media_url_value,
            on_change=lambda e: setattr(self, "_media_url_value", e.control.value or ""),
        )
        platform_dd = ft.Dropdown(
            label="Media Source Type",
            value=self._media_platform,
            options=[
                ft.dropdown.Option("auto", "Auto-Detect"),
                ft.dropdown.Option("youtube", "YouTube / Playlist"),
                ft.dropdown.Option("vimeo", "Vimeo / Showcase"),
                ft.dropdown.Option("apple", "Apple Podcasts"),
                ft.dropdown.Option("rss", "Podcast RSS Feed"),
            ],
            on_select=lambda e: setattr(
                self,
                "_media_platform",
                str(getattr(e, "data", None) or e.control.value or "auto"),
            ),
        )
        max_items_field = ft.TextField(
            label="Max Media Items",
            value=self._max_media_items,
            on_change=lambda e: setattr(self, "_max_media_items", e.control.value or "5"),
        )
        title_pattern_field = ft.TextField(
            label="Title Filter Pattern (regex)",
            value=self._title_pattern,
            on_change=lambda e: setattr(self, "_title_pattern", e.control.value or ""),
        )
        stt_checkbox = ft.Checkbox(
            label="Enable Local Audio STT Fallback",
            value=self._stt_enabled,
            on_change=lambda e: setattr(self, "_stt_enabled", bool(e.control.value)),
        )
        passthrough_checkbox = ft.Checkbox(
            label="NotebookLM Native Media Passthrough",
            value=self._passthrough_enabled,
            on_change=lambda e: setattr(self, "_passthrough_enabled", bool(e.control.value)),
        )

        topic_field = ft.TextField(
            label="Recommender Topic Prompt",
            value=self._topic_value,
            on_change=lambda e: setattr(self, "_topic_value", e.control.value or ""),
        )
        max_recs_field = ft.TextField(
            label="Max Recommendations",
            value=self._max_recs,
            on_change=lambda e: setattr(self, "_max_recs", e.control.value or "5"),
        )
        min_rel_field = ft.TextField(
            label="Min Relevance (0.0 - 1.0)",
            value=self._min_relevance,
            on_change=lambda e: setattr(self, "_min_relevance", e.control.value or "0.6"),
        )

        media_form = _MediaForm(
            media_url=media_url_field,
            platform=platform_dd,
            max_items=max_items_field,
            title_pattern=title_pattern_field,
            stt_enabled=stt_checkbox,
            passthrough_enabled=passthrough_checkbox,
            status_text=media_status,
        )

        return ft.Column(
            controls=[
                media_url_field,
                platform_dd,
                ft.Row(controls=[max_items_field, title_pattern_field], spacing=10),
                stt_checkbox,
                passthrough_checkbox,
                ft.FilledButton(
                    "Expand & Extract Media",
                    icon=ft.Icons.AUDIO_FILE,
                    on_click=lambda _e: self._run_media_extract(media_form),
                ),
                ft.Divider(),
                topic_field,
                ft.Row(controls=[max_recs_field, min_rel_field], spacing=10),
                ft.FilledButton(
                    "Recommend Resources",
                    icon=ft.Icons.RECOMMEND,
                    on_click=lambda _e: self._run_recommender(
                        topic_field=topic_field,
                        max_recs_field=max_recs_field,
                        min_rel_field=min_rel_field,
                        status_text=media_status,
                    ),
                ),
                media_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _set_status(self, control: ft.Text, message: str) -> None:
        control.value = message
        self.update_page()
