"""Cloud storage scrapers adapter for Google Drive, OneDrive, and Dropbox shared content."""

from __future__ import annotations

import contextlib
import importlib
import inspect
import json
import logging
import mimetypes
import os
import shutil
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Literal, Protocol, cast, runtime_checkable
from urllib.parse import quote, urlparse
from urllib.request import url2pathname
from uuid import uuid4

import httpx
from bs4 import BeautifulSoup

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
    from notebookbridge.services.browser_runtime import BrowserRuntimeResolver

logger = logging.getLogger(__name__)


class _AuthSessionsModule(Protocol):
    """Typed structural contract for lazily loaded auth_sessions module."""

    AuthSessionManager: type[AuthSessionManager]
    PROVIDER_DISPLAY_NAMES: dict[ProviderKind, str]
    PROVIDER_LOGIN_URLS: dict[ProviderKind, str]
    normalize_provider: Callable[[ProviderKind | str], ProviderKind]


def _load_auth_sessions() -> _AuthSessionsModule:
    """Lazily import auth_sessions to avoid circular imports with adapters/__init__.py."""
    return cast(
        "_AuthSessionsModule",
        importlib.import_module("notebookbridge.services.auth_sessions"),
    )


def _file_uri_to_path(uri: str) -> Path:
    """Convert a file:// URI into a local Path portably across POSIX and Windows."""
    parsed = urlparse(uri)
    raw_path = url2pathname(parsed.path)
    if parsed.netloc and parsed.netloc != "localhost":
        raw_path = f"//{parsed.netloc}{raw_path}"
    return Path(raw_path)


def _host_matches(url: str, domains: tuple[str, ...]) -> bool:
    """Return True if url uses http/https and its hostname matches or is a subdomain of domains."""
    try:
        parsed = urlparse(url)
    except (ValueError, AttributeError):
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname
    if not host:
        return False
    norm = host.lower().rstrip(".")
    return any(norm == domain or norm.endswith(f".{domain}") for domain in domains)


def _safe_str(value: object, default: str = "") -> str:
    """Coerce an optional JSON value to string, substituting default for None."""
    if value is None:
        return default
    return value if isinstance(value, str) else str(value)


@runtime_checkable
class SupportsIsSet(Protocol):
    """Protocol for cancellation token or threading.Event."""

    def is_set(self) -> bool:
        """Return True if cancellation has been requested."""
        ...


class CloudStorageScraper(ABC):
    """Abstract base class for cloud storage scrapers."""

    def __init__(self, fetcher: Callable[[str], str] | None = None) -> None:
        self.fetcher = fetcher or self._default_fetcher

    def _default_fetcher(self, url: str) -> str:
        try:
            response = httpx.get(url, timeout=10.0, follow_redirects=True)
            response.raise_for_status()
        except Exception as err:
            msg = f"Failed to fetch cloud storage URL {url!r}: {err}"
            raise ValidationError(msg) from err
        else:
            return response.text

    @classmethod
    @abstractmethod
    def can_handle(cls, url: str) -> bool:
        """Return True if this scraper can handle the given URL."""

    @abstractmethod
    def extract_sources(self, url: str) -> list[SourceDocument]:
        """Extract source documents from the given cloud storage URL."""


def _parse_html_payload(html_content: str) -> tuple[str, str]:
    soup = BeautifulSoup(html_content, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text().strip() if title_tag else "Untitled Document"

    suffixes = (
        " - Google Docs",
        " - Google Sheets",
        " - Google Slides",
        " - OneDrive",
        " - Dropbox",
    )
    for suffix in suffixes:
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()

    body = soup.find("body")
    text = body.get_text(separator="\n").strip() if body else soup.get_text(separator="\n").strip()
    return title, text


class GoogleDriveScraper(CloudStorageScraper):
    """Scraper for Google Drive shared files and folders."""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return _host_matches(url, ("drive.google.com", "docs.google.com"))

    def extract_sources(self, url: str) -> list[SourceDocument]:
        if not self.can_handle(url):
            msg = f"Invalid or unsupported Google Drive URL: {url!r}"
            raise ValidationError(msg)

        try:
            raw_content = self.fetcher(url)
        except Exception as err:
            msg = f"Failed to fetch content from Google Drive URL {url!r}: {err}"
            raise ValidationError(msg) from err
        else:
            docs: list[SourceDocument] = []
            try:
                data = json.loads(raw_content)
            except (json.JSONDecodeError, TypeError):
                data = None

            if isinstance(data, dict):
                if data.get("is_folder") or "items" in data:
                    folder_title = _safe_str(data.get("title"), "Shared Folder")
                    raw_items = data.get("items", [])
                    items = raw_items if isinstance(raw_items, list) else []
                    for idx, item in enumerate(items, start=1):
                        if not isinstance(item, dict):
                            continue
                        item_id = _safe_str(item.get("id"), f"item_{idx}")
                        item_title = _safe_str(item.get("title"), f"Document {idx}")
                        item_content = _safe_str(item.get("content"), "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=_safe_str(item.get("author"), ""),
                            breadcrumbs=("Google Drive", folder_title),
                        )
                        docs.append(
                            SourceDocument(
                                id=item_id,
                                title=item_title,
                                content=item_content,
                                url=url,
                                metadata=metadata,
                            )
                        )
                    return docs

                doc_id = _safe_str(data.get("id"), "gdrive_doc")
                doc_title = _safe_str(data.get("title"), "Untitled Document")
                doc_content = _safe_str(data.get("content"), "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=_safe_str(data.get("author"), ""),
                    breadcrumbs=("Google Drive",),
                )
                return [
                    SourceDocument(
                        id=doc_id,
                        title=doc_title,
                        content=doc_content,
                        url=url,
                        metadata=metadata,
                    )
                ]

            title, text = _parse_html_payload(raw_content)
            metadata = ContextMetadata(
                source_url=url,
                title=title,
                breadcrumbs=("Google Drive",),
            )
            return [
                SourceDocument(
                    id="gdrive_doc",
                    title=title,
                    content=text,
                    url=url,
                    metadata=metadata,
                )
            ]


class OneDriveScraper(CloudStorageScraper):
    """Scraper for OneDrive and SharePoint shared links."""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return _host_matches(url, ("1drv.ms", "onedrive.live.com", "sharepoint.com"))

    def extract_sources(self, url: str) -> list[SourceDocument]:
        if not self.can_handle(url):
            msg = f"Invalid or unsupported OneDrive URL: {url!r}"
            raise ValidationError(msg)

        try:
            raw_content = self.fetcher(url)
        except Exception as err:
            msg = f"Failed to fetch content from OneDrive URL {url!r}: {err}"
            raise ValidationError(msg) from err
        else:
            docs: list[SourceDocument] = []
            try:
                data = json.loads(raw_content)
            except (json.JSONDecodeError, TypeError):
                data = None

            if isinstance(data, dict):
                if data.get("is_folder") or "items" in data:
                    folder_title = _safe_str(data.get("title"), "Shared Folder")
                    raw_items = data.get("items", [])
                    items = raw_items if isinstance(raw_items, list) else []
                    for idx, item in enumerate(items, start=1):
                        if not isinstance(item, dict):
                            continue
                        item_id = _safe_str(item.get("id"), f"item_{idx}")
                        item_title = _safe_str(item.get("title"), f"Document {idx}")
                        item_content = _safe_str(item.get("content"), "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=_safe_str(item.get("author"), ""),
                            breadcrumbs=("OneDrive", folder_title),
                        )
                        docs.append(
                            SourceDocument(
                                id=item_id,
                                title=item_title,
                                content=item_content,
                                url=url,
                                metadata=metadata,
                            )
                        )
                    return docs

                doc_id = _safe_str(data.get("id"), "onedrive_doc")
                doc_title = _safe_str(data.get("title"), "Untitled Document")
                doc_content = _safe_str(data.get("content"), "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=_safe_str(data.get("author"), ""),
                    breadcrumbs=("OneDrive",),
                )
                return [
                    SourceDocument(
                        id=doc_id,
                        title=doc_title,
                        content=doc_content,
                        url=url,
                        metadata=metadata,
                    )
                ]

            title, text = _parse_html_payload(raw_content)
            metadata = ContextMetadata(
                source_url=url,
                title=title,
                breadcrumbs=("OneDrive",),
            )
            return [
                SourceDocument(
                    id="onedrive_doc",
                    title=title,
                    content=text,
                    url=url,
                    metadata=metadata,
                )
            ]


class DropboxScraper(CloudStorageScraper):
    """Scraper for Dropbox shared links."""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return _host_matches(url, ("dropbox.com",))

    def extract_sources(self, url: str) -> list[SourceDocument]:
        if not self.can_handle(url):
            msg = f"Invalid or unsupported Dropbox URL: {url!r}"
            raise ValidationError(msg)

        try:
            raw_content = self.fetcher(url)
        except Exception as err:
            msg = f"Failed to fetch content from Dropbox URL {url!r}: {err}"
            raise ValidationError(msg) from err
        else:
            docs: list[SourceDocument] = []
            try:
                data = json.loads(raw_content)
            except (json.JSONDecodeError, TypeError):
                data = None

            if isinstance(data, dict):
                if data.get("is_folder") or "items" in data:
                    folder_title = _safe_str(data.get("title"), "Shared")
                    raw_items = data.get("items", [])
                    items = raw_items if isinstance(raw_items, list) else []
                    for idx, item in enumerate(items, start=1):
                        if not isinstance(item, dict):
                            continue
                        item_id = _safe_str(item.get("id"), f"item_{idx}")
                        item_title = _safe_str(item.get("title"), f"Document {idx}")
                        item_content = _safe_str(item.get("content"), "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=_safe_str(item.get("author"), ""),
                            breadcrumbs=("Dropbox", folder_title),
                        )
                        docs.append(
                            SourceDocument(
                                id=item_id,
                                title=item_title,
                                content=item_content,
                                url=url,
                                metadata=metadata,
                            )
                        )
                    return docs

                doc_id = _safe_str(data.get("id"), "dropbox_doc")
                doc_title = _safe_str(data.get("title"), "Untitled Document")
                doc_content = _safe_str(data.get("content"), "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=_safe_str(data.get("author"), ""),
                    breadcrumbs=("Dropbox",),
                )
                return [
                    SourceDocument(
                        id=doc_id,
                        title=doc_title,
                        content=doc_content,
                        url=url,
                        metadata=metadata,
                    )
                ]

            title, text = _parse_html_payload(raw_content)
            metadata = ContextMetadata(
                source_url=url,
                title=title,
                breadcrumbs=("Dropbox",),
            )
            return [
                SourceDocument(
                    id="dropbox_doc",
                    title=title,
                    content=text,
                    url=url,
                    metadata=metadata,
                )
            ]


class CloudStorageFactory:
    """Factory for instantiating the appropriate cloud storage scraper for a URL."""

    _scrapers: ClassVar[list[type[CloudStorageScraper]]] = [
        GoogleDriveScraper,
        OneDriveScraper,
        DropboxScraper,
    ]

    @classmethod
    def register_scraper(cls, scraper_cls: type[CloudStorageScraper]) -> None:
        """Register a new cloud storage scraper class."""
        if scraper_cls not in cls._scrapers:
            cls._scrapers.append(scraper_cls)

    @classmethod
    def get_scraper(
        cls, url: str, fetcher: Callable[[str], str] | None = None
    ) -> CloudStorageScraper:
        """Return an initialized scraper for the given URL or raise ValidationError."""
        for scraper_cls in cls._scrapers:
            if scraper_cls.can_handle(url):
                return scraper_cls(fetcher=fetcher)

        msg = f"No cloud storage scraper available for URL: {url!r}"
        raise ValidationError(msg)


DEFAULT_SUPPORTED_CLOUD_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".pdf",
        ".docx",
        ".doc",
        ".pptx",
        ".ppt",
        ".xlsx",
        ".xls",
        ".html",
        ".htm",
        ".csv",
        ".json",
        ".rtf",
        ".odt",
        ".mp3",
        ".wav",
        ".m4a",
    }
)

_FALLBACK_MIME_TYPES: dict[str, str] = {
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".json": "application/json",
    ".html": "text/html",
    ".htm": "text/html",
    ".pdf": "application/pdf",
    ".rtf": "application/rtf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}


def _guess_mime_type(filename: str) -> str:
    """Resolve MIME type deterministically even when host OS registry omits extensions."""
    suffix = Path(filename).suffix.lower()
    mime, _ = mimetypes.guess_type(filename)
    return mime or _FALLBACK_MIME_TYPES.get(suffix, "application/octet-stream")


@dataclass(frozen=True)
class CloudDriveItem:
    """Represents a file or folder in a cloud drive hierarchy."""

    item_id: str
    name: str
    item_type: Literal["folder", "file"]
    path: str
    size_bytes: int = 0
    modified_at: str = ""
    mime_type: str = ""
    download_url: str = ""


@dataclass
class CloudDrivePage:
    """Paginated collection of items returned by cloud drive navigation."""

    folder_id: str
    folder_path: str
    items: list[CloudDriveItem] = field(default_factory=list)
    next_cursor: str | None = None


@dataclass(frozen=True)
class _ScanOptions:
    """Internal traversal configuration for recursive cloud folder scans."""

    valid_exts: frozenset[str] | set[str]
    cancel_event: SupportsIsSet | None = None
    progress_callback: Callable[..., None] | None = None


class CloudDriveBrowserService:
    """Interactive cloud drive browser prioritizing local OS sync folders with remote fallback."""

    def __init__(  # noqa: PLR0913
        self,
        auth_manager: AuthSessionManager | None = None,
        fetcher: Callable[..., object] | None = None,
        local_folders: Mapping[str, Path] | None = None,
        page: object | None = None,
        context_factory: Callable[..., object] | None = None,
        runtime_resolver: BrowserRuntimeResolver | None = None,
    ) -> None:
        auth_mod = _load_auth_sessions()
        self.auth_manager: AuthSessionManager = (
            auth_manager if auth_manager is not None else auth_mod.AuthSessionManager()
        )
        self._fetcher = fetcher
        self._local_folders_override = dict(local_folders) if local_folders is not None else None
        self._page = page
        self._context_factory = context_factory
        self._runtime_resolver = runtime_resolver

    @staticmethod
    def _resolve_provider_info(
        provider: ProviderKind | str,
    ) -> tuple[ProviderKind | None, str, str]:
        """Return (ProviderKind | None, canonical_id, display_name)."""
        auth_mod = _load_auth_sessions()
        try:
            p_kind = auth_mod.normalize_provider(provider)
        except (ValueError, KeyError):
            p_kind = None
            raw = str(provider)
            return None, raw, raw
        else:
            display = auth_mod.PROVIDER_DISPLAY_NAMES.get(p_kind, p_kind.value)
            return p_kind, p_kind.value, display

    def _get_detected_local_folders(self) -> dict[str, Path]:
        """Return detected or overridden local cloud sync folders."""
        if self._local_folders_override is not None:
            return self._local_folders_override
        return self.auth_manager.detect_local_cloud_folders()

    def get_local_sync_folder(self, provider: ProviderKind | str) -> Path | None:
        """Resolve mounted local OS sync folder for the given provider if present."""
        p_kind, _, display_name = self._resolve_provider_info(provider)
        detected = self._get_detected_local_folders()

        keys_to_check: list[str] = [str(provider), str(provider).lower()]
        if p_kind is not None:
            keys_to_check.extend(
                [
                    p_kind.value,
                    p_kind.name,
                    p_kind.name.lower(),
                    display_name,
                ]
            )

        for key in keys_to_check:
            if key and key in detected:
                candidate = detected[key]
                if isinstance(candidate, Path) and candidate.is_dir():
                    return candidate
        return None

    def is_local_sync_available(self, provider: ProviderKind | str) -> bool:
        """Return True if a mounted local sync folder is available for provider."""
        return self.get_local_sync_folder(provider) is not None

    def list_folder(
        self,
        provider: ProviderKind | str,
        folder_id: str = "root",
        *,
        cursor: str | None = None,
    ) -> CloudDrivePage:
        """List immediate child items of a folder, prioritizing local sync folders."""
        local_root = self.get_local_sync_folder(provider)
        if local_root is not None:
            return self._list_local_folder(local_root, folder_id)
        return self._list_remote_folder(provider, folder_id, cursor=cursor)

    def _list_local_folder(self, local_root: Path, folder_id: str) -> CloudDrivePage:
        """Browse a mounted local desktop cloud sync folder."""
        resolved_root = local_root.resolve()
        if folder_id in ("root", "", "/"):
            target_dir = resolved_root
            folder_path = "/"
        else:
            if "\x00" in folder_id:
                msg = f"Invalid folder path containing null byte: {folder_id!r}"
                raise ValidationError(msg)
            cand = Path(folder_id)
            target_dir = cand.resolve() if cand.is_absolute() else (resolved_root / cand).resolve()

            try:
                rel = target_dir.relative_to(resolved_root)
                folder_path = f"/{rel.as_posix()}" if rel.as_posix() != "." else "/"
            except ValueError:
                msg = f"Folder path traverses outside provider root: {folder_id!r}"
                raise ValidationError(msg) from None

        if not target_dir.exists() or not target_dir.is_dir():
            msg = f"Folder not found: {folder_id!r}"
            raise ValidationError(msg)

        items: list[CloudDriveItem] = []

        def _safe_is_dir(entry_path: Path) -> bool:
            try:
                return entry_path.is_dir()
            except OSError:
                return False

        for entry in sorted(
            target_dir.iterdir(),
            key=lambda p: (not _safe_is_dir(p), p.name.lower()),
        ):
            if entry.name.startswith("."):
                continue
            item = self._build_local_drive_item(entry, resolved_root)
            if item is not None:
                items.append(item)

        return CloudDrivePage(
            folder_id=folder_id,
            folder_path=folder_path,
            items=items,
            next_cursor=None,
        )

    @staticmethod
    def _build_local_drive_item(entry: Path, resolved_root: Path) -> CloudDriveItem | None:
        """Build a CloudDriveItem for a local directory or file inside resolved_root."""
        try:
            resolved_entry = entry.resolve()
            if not resolved_entry.is_relative_to(resolved_root):
                return None
            rel_str = entry.relative_to(resolved_root).as_posix()
            stat = entry.stat()
            mtime_iso = datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()
            is_dir = entry.is_dir()
            is_file = entry.is_file()
        except OSError:
            return None

        if is_dir:
            return CloudDriveItem(
                item_id=rel_str,
                name=entry.name,
                item_type="folder",
                path=f"/{rel_str}",
                size_bytes=0,
                modified_at=mtime_iso,
                mime_type="inode/directory",
                download_url=resolved_entry.as_uri(),
            )
        if is_file:
            return CloudDriveItem(
                item_id=rel_str,
                name=entry.name,
                item_type="file",
                path=f"/{rel_str}",
                size_bytes=stat.st_size,
                modified_at=mtime_iso,
                mime_type=_guess_mime_type(entry.name),
                download_url=resolved_entry.as_uri(),
            )
        return None

    def _invoke_remote_fetcher(
        self,
        prov_str: str,
        folder_id: str,
        cursor: str | None,
    ) -> object:
        """Invoke injectable remote fetcher supporting 1, 2, or 3 parameter signatures."""
        assert self._fetcher is not None  # noqa: S101
        try:
            sig = inspect.signature(self._fetcher)
            params = sig.parameters
            has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params.values())
            positional_count = sum(
                1
                for p in params.values()
                if p.kind
                in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                )
            )
            if "cursor" in params or positional_count >= 3:  # noqa: PLR2004
                return self._fetcher(prov_str, folder_id, cursor)
            if positional_count == 2 or has_varargs:  # noqa: PLR2004
                return self._fetcher(prov_str, folder_id)
        except (TypeError, ValueError):
            pass

        try:
            return self._fetcher(folder_id)
        except TypeError:
            return self._fetcher(prov_str, folder_id)

    def _list_remote_folder(
        self,
        provider: ProviderKind | str,
        folder_id: str,
        *,
        cursor: str | None = None,
    ) -> CloudDrivePage:
        """Browse remote provider via injectable fetcher, page, or authenticated profile."""
        p_kind, prov_str, display_name = self._resolve_provider_info(provider)

        if self._fetcher is not None:
            raw = self._invoke_remote_fetcher(prov_str, folder_id, cursor)
            return self._parse_remote_page(folder_id, raw)

        if self._page is not None:
            return self._browse_with_page(self._page, p_kind, folder_id, cursor=cursor)

        if p_kind is None:
            msg = f"Unsupported cloud drive provider: {provider!r}"
            raise ValidationError(msg)

        profile_dir = self.auth_manager.get_profile_dir(p_kind)
        status = self.auth_manager.get_status(p_kind)
        if status.status != "connected":
            msg = f"Sign in to {display_name} to continue (profile: {profile_dir})."
            raise ValidationError(msg)

        return self._browse_via_playwright_profile(p_kind, profile_dir, folder_id, cursor=cursor)

    def _browse_via_playwright_profile(
        self,
        p_kind: ProviderKind,
        profile_dir: Path,
        folder_id: str,
        *,
        cursor: str | None = None,
    ) -> CloudDrivePage:
        """Launch authenticated Playwright profile for remote cloud drive browsing."""
        self.auth_manager.clean_stale_locks(profile_dir)
        playwright_obj: object = None
        context: object = None
        try:
            if self._context_factory is not None:
                context = self._context_factory(profile_dir=profile_dir, headless=True)
            else:
                playwright_mod = importlib.import_module("playwright.sync_api")
                # Background-only: callers must dispatch off any active asyncio/Flet UI loop.
                playwright_obj = playwright_mod.sync_playwright().start()
                chromium = getattr(playwright_obj, "chromium", None)
                if chromium is None:
                    msg = "Playwright chromium launcher unavailable."
                    raise ValidationError(msg)
                runtime_mod = importlib.import_module("notebookbridge.services.browser_runtime")
                resolver = self._runtime_resolver or runtime_mod.BrowserRuntimeResolver()
                context = resolver.launch_persistent_context(
                    playwright_obj,
                    profile_dir,
                    headless=True,
                )

            pages = getattr(context, "pages", None)
            if isinstance(pages, list) and pages:
                page = pages[0]
            else:
                new_page = getattr(context, "new_page", None)
                page = new_page() if callable(new_page) else None
            return self._browse_with_page(page, p_kind, folder_id, cursor=cursor)
        finally:
            close_ctx = getattr(context, "close", None)
            if callable(close_ctx):
                with contextlib.suppress(Exception):
                    close_ctx()
            stop_pw = getattr(playwright_obj, "stop", None)
            if callable(stop_pw):
                with contextlib.suppress(Exception):
                    stop_pw()

    @staticmethod
    def _resolve_provider_folder_url(
        p_kind: ProviderKind | None,
        folder_id: str,
    ) -> str:
        """Resolve provider home or nested folder URL for Playwright navigation."""
        if folder_id.startswith(("http://", "https://")):
            return folder_id
        if p_kind is None:
            return ""

        auth_mod = _load_auth_sessions()
        is_root = folder_id in ("root", "", "/")
        prov_val = p_kind.value
        resolved = ""
        if prov_val == "gdrive":
            resolved = (
                "https://drive.google.com/drive/my-drive"
                if is_root
                else f"https://drive.google.com/drive/folders/{quote(folder_id, safe='')}"
            )
        elif prov_val == "onedrive":
            resolved = (
                "https://onedrive.live.com"
                if is_root
                else f"https://onedrive.live.com/?id={quote(folder_id, safe='')}"
            )
        elif prov_val == "dropbox":
            rel_path = folder_id.strip("/")
            resolved = (
                "https://www.dropbox.com/home"
                if is_root
                else f"https://www.dropbox.com/home/{quote(rel_path, safe='/')}"
            )
        else:
            resolved = auth_mod.PROVIDER_LOGIN_URLS.get(p_kind, "")
        return resolved

    @staticmethod
    def _wait_for_page_ready(page: object) -> None:
        """Wait for dynamic DOM readiness using condition-based Playwright waits."""
        wait_load = getattr(page, "wait_for_load_state", None)
        if callable(wait_load):
            wait_load("domcontentloaded")

        wait_selector = getattr(page, "wait_for_selector", None)
        if callable(wait_selector):
            selector = "[data-item-id], [data-id], [data-resource-id]"
            try:
                sig = inspect.signature(wait_selector)
                accepts_timeout = "timeout" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                )
            except (TypeError, ValueError):
                accepts_timeout = False

            try:
                if accepts_timeout:
                    wait_selector(selector, timeout=5000)
                else:
                    wait_selector(selector)
            except Exception as err:
                if (
                    not isinstance(err, TimeoutError)
                    and "timeout" not in type(err).__name__.lower()
                    and "timeout" not in str(err).lower()
                ):
                    raise

    def _browse_with_page(
        self,
        page: object,
        p_kind: ProviderKind | None,
        folder_id: str,
        *,
        cursor: str | None = None,
    ) -> CloudDrivePage:
        """Extract folder items from an injectable or Playwright Page object."""
        list_fn = getattr(page, "list_folder", None)
        if callable(list_fn):
            try:
                raw = list_fn(folder_id, cursor=cursor)
            except TypeError:
                raw = list_fn(folder_id)
            return self._parse_remote_page(folder_id, raw)

        target_url = self._resolve_provider_folder_url(p_kind, folder_id)

        goto_fn = getattr(page, "goto", None)
        if target_url and callable(goto_fn):
            goto_fn(target_url)

        self._wait_for_page_ready(page)

        eval_fn = getattr(page, "evaluate", None)
        if callable(eval_fn):
            raw_items = eval_fn(
                """() => {
                    const nodes = document.querySelectorAll(
                        '[data-item-id], [data-id], [data-resource-id]'
                    );
                    return Array.from(nodes).map((el, idx) => ({
                        id: el.getAttribute('data-item-id')
                            || el.getAttribute('data-id')
                            || el.getAttribute('data-resource-id')
                            || `item_${idx}`,
                        name: (el.getAttribute('data-name') || el.textContent || '').trim(),
                        item_type: el.getAttribute('data-item-type') === 'folder'
                            ? 'folder'
                            : 'file',
                        download_url: el.getAttribute('href')
                            || el.getAttribute('data-download-url')
                            || '',
                    }));
                }"""
            )
            return self._parse_remote_page(folder_id, raw_items)

        msg = "Playwright page object does not expose list_folder or evaluate methods."
        raise ValidationError(msg)

    @staticmethod
    def _normalize_remote_payload(raw: object) -> dict[str, object]:
        """Coerce raw remote response (JSON string, dict, or list) into a dict."""
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except (json.JSONDecodeError, TypeError) as err:
                msg = f"Failed to parse remote folder listing JSON: {err}"
                raise ValidationError(msg) from err
            if isinstance(parsed, dict):
                return parsed
            if isinstance(parsed, list):
                return {"items": parsed}
            msg = f"Unexpected remote folder payload JSON type: {type(parsed)!r}"
            raise ValidationError(msg)

        if isinstance(raw, dict):
            return raw
        if isinstance(raw, list):
            return {"items": raw}

        msg = f"Invalid remote folder response format: {type(raw)!r}"
        raise ValidationError(msg)

    def _parse_remote_page(self, folder_id: str, raw: object) -> CloudDrivePage:
        """Parse raw response from remote fetcher into CloudDrivePage."""
        if isinstance(raw, CloudDrivePage):
            return raw

        data = self._normalize_remote_payload(raw)
        folder_path = str(data.get("folder_path", f"/{folder_id}".replace("//", "/")))
        next_cursor = str(data["next_cursor"]) if data.get("next_cursor") else None
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raw_items = []

        items: list[CloudDriveItem] = []
        for raw_it in raw_items:
            if isinstance(raw_it, CloudDriveItem):
                items.append(raw_it)
            elif isinstance(raw_it, dict):
                items.append(self._parse_single_remote_item(raw_it, folder_path))

        return CloudDrivePage(
            folder_id=folder_id,
            folder_path=folder_path,
            items=items,
            next_cursor=next_cursor,
        )

    @staticmethod
    def _parse_single_remote_item(
        raw_it: dict[str, object],
        folder_path: str,
    ) -> CloudDriveItem:
        i_id = str(raw_it.get("id") or raw_it.get("item_id", ""))
        name = str(raw_it.get("name") or raw_it.get("title", ""))
        raw_type = raw_it.get("item_type")
        item_type: Literal["folder", "file"]
        if raw_type == "folder":
            item_type = "folder"
        elif raw_type == "file":
            item_type = "file"
        else:
            item_type = "folder" if raw_it.get("is_folder") else "file"

        path = str(raw_it.get("path") or f"{folder_path.rstrip('/')}/{name}".lstrip("/"))
        raw_size = raw_it.get("size_bytes", raw_it.get("size", 0))
        try:
            size = (
                max(0, int(raw_size))
                if not isinstance(raw_size, bool)
                and isinstance(raw_size, int | float | str)
                and str(raw_size).strip()
                else 0
            )
        except (ValueError, OverflowError):
            size = 0
        mtime = str(raw_it.get("modified_at", raw_it.get("modified", "")))
        mime = str(raw_it.get("mime_type", ""))
        if not mime and item_type == "file":
            mime = _guess_mime_type(name)
        download_url = str(raw_it.get("download_url", raw_it.get("url", "")))

        return CloudDriveItem(
            item_id=i_id,
            name=name,
            item_type=item_type,
            path=path,
            size_bytes=size,
            modified_at=mtime,
            mime_type=mime,
            download_url=download_url,
        )

    def scan_folder_recursive(
        self,
        provider: ProviderKind | str,
        folder_id: str = "root",
        *,
        cancel_event: SupportsIsSet | None = None,
        progress_callback: Callable[..., None] | None = None,
        supported_extensions: frozenset[str] | set[str] | None = None,
    ) -> list[CloudDriveItem]:
        """Recursively scan a cloud or local folder, reporting progress and cancellation."""
        options = _ScanOptions(
            valid_exts=(
                supported_extensions
                if supported_extensions is not None
                else DEFAULT_SUPPORTED_CLOUD_EXTENSIONS
            ),
            cancel_event=cancel_event,
            progress_callback=progress_callback,
        )

        scanned_files: list[CloudDriveItem] = []
        queue: deque[str] = deque([folder_id])
        visited: set[str] = set()

        while queue:
            if cancel_event is not None and cancel_event.is_set():
                return scanned_files

            current_id = queue.popleft()
            if current_id in visited:
                continue
            visited.add(current_id)

            if self._scan_folder_pages(provider, current_id, queue, scanned_files, options):
                return scanned_files

        if cancel_event is not None and cancel_event.is_set():
            return scanned_files

        if not scanned_files:
            folder_label = folder_id if folder_id not in ("root", "") else "/"
            msg = f"No supported files found in '{folder_label}'"
            raise ValidationError(msg)

        return scanned_files

    def _scan_folder_pages(
        self,
        provider: ProviderKind | str,
        folder_id: str,
        queue: deque[str],
        scanned_files: list[CloudDriveItem],
        options: _ScanOptions,
    ) -> bool:
        """Iterate paginated responses for a folder. Returns True if cancelled."""
        cursor: str | None = None
        seen_cursors: set[str] = set()

        while True:
            if options.cancel_event is not None and options.cancel_event.is_set():
                return True

            page = self.list_folder(provider, folder_id, cursor=cursor)
            if self._collect_page_files(page, queue, scanned_files, options):
                return True

            if not page.next_cursor or page.next_cursor in seen_cursors:
                return False
            seen_cursors.add(page.next_cursor)
            cursor = page.next_cursor

    @staticmethod
    def _collect_page_files(
        page: CloudDrivePage,
        queue: deque[str],
        scanned_files: list[CloudDriveItem],
        options: _ScanOptions,
    ) -> bool:
        """Append child files/subfolders from page. Returns True if cancelled."""
        for item in page.items:
            if options.cancel_event is not None and options.cancel_event.is_set():
                return True

            if item.item_type == "folder":
                queue.append(item.item_id)
            elif item.item_type == "file":
                ext = Path(item.name).suffix.lower()
                if ext in options.valid_exts:
                    scanned_files.append(item)
                    if options.progress_callback is not None:
                        try:
                            options.progress_callback(len(scanned_files))
                        except TypeError:
                            options.progress_callback(len(scanned_files), item)
        return False

    def download_items(
        self,
        provider: ProviderKind | str,
        items: list[CloudDriveItem],
        dest_dir: Path | str,
    ) -> list[SourceDocument]:
        """Download or copy selected items to destination directory and return SourceDocuments."""
        _, prov_id, prov_name = self._resolve_provider_info(provider)

        dest_path = Path(dest_dir)
        dest_path.mkdir(parents=True, exist_ok=True)
        local_root = self.get_local_sync_folder(provider)

        docs: list[SourceDocument] = []
        used_targets: set[Path] = set()
        for item in items:
            if item.item_type != "file":
                continue
            target_file = self._resolve_unique_target_path(dest_path, item, used_targets)
            used_targets.add(target_file)
            doc = self._download_single_item(
                item,
                target_file,
                local_root,
                prov_id,
                prov_name,
            )
            docs.append(doc)

        return docs

    @staticmethod
    def _resolve_unique_target_path(
        dest_path: Path,
        item: CloudDriveItem,
        used_targets: set[Path],
    ) -> Path:
        """Return a collision-free destination path inside dest_path."""
        base_name = Path(item.name or item.item_id or "untitled").name
        if base_name in ("", ".", ".."):
            base_name = "untitled"
        candidate = dest_path / base_name
        if candidate not in used_targets and not candidate.exists():
            return candidate

        stem = Path(base_name).stem
        suffix = Path(base_name).suffix
        counter = 1
        while candidate in used_targets or candidate.exists():
            candidate = dest_path / f"{stem}_{counter}{suffix}"
            counter += 1
        return candidate

    def _download_single_item(
        self,
        item: CloudDriveItem,
        target_file: Path,
        local_root: Path | None,
        prov_id: str,
        prov_name: str,
    ) -> SourceDocument:
        content = self._fetch_item_content(item, target_file, local_root, prov_id)

        file_size = (
            item.size_bytes
            if item.size_bytes > 0
            else (target_file.stat().st_size if target_file.exists() else 0)
        )
        source_url = item.download_url or target_file.resolve().as_uri()
        file_ext = Path(item.name).suffix.lstrip(".").lower()

        metadata = ContextMetadata(
            title=item.name,
            filename=target_file.name,
            source_url=source_url,
            breadcrumbs=(prov_name, item.path),
            content_type=item.mime_type or "application/octet-stream",
            file_size=file_size,
            is_local=local_root is not None,
            modification_date=item.modified_at,
            file_format=file_ext,
            origin_provider=prov_id,
            origin_uri=item.download_url or item.path,
        )

        return SourceDocument(
            id=item.item_id,
            title=item.name,
            content=content,
            url=source_url,
            metadata=metadata,
        )

    def _fetch_item_content(
        self,
        item: CloudDriveItem,
        target_file: Path,
        local_root: Path | None,
        prov_id: str = "",
    ) -> str:
        if local_root is not None:
            return self._fetch_local_item_content(item, target_file, local_root)
        return self._fetch_remote_item_content(item, target_file, prov_id)

    @staticmethod
    def _fetch_local_item_content(
        item: CloudDriveItem,
        target_file: Path,
        local_root: Path,
    ) -> str:
        if "\x00" in item.path:
            msg = f"Invalid local item path containing null byte: {item.path!r}"
            raise ValidationError(msg)
        resolved_root = local_root.resolve()
        src_path = (resolved_root / item.path.lstrip("/")).resolve()
        if not src_path.is_relative_to(resolved_root):
            msg = f"Local item path escapes sync folder: {item.path!r}"
            raise ValidationError(msg)
        if not src_path.exists() and item.download_url.startswith("file://"):
            uri_path = _file_uri_to_path(item.download_url).resolve()
            if uri_path.is_relative_to(resolved_root):
                src_path = uri_path

        if not src_path.exists() or not src_path.is_file():
            return ""

        if src_path != target_file.resolve():
            CloudDriveBrowserService._atomic_copy_file(src_path, target_file)
        try:
            return target_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return target_file.read_text(encoding="latin-1")

    @staticmethod
    def _atomic_write_bytes(target_file: Path, raw_bytes: bytes) -> None:
        """Atomically write bytes to target_file via temp file, fsync, and os.replace."""
        temp_path = target_file.parent / f"{target_file.name}.tmp.{uuid4().hex}"
        try:
            with temp_path.open("wb") as handle:
                handle.write(raw_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            atomic_replace_with_retry(temp_path, target_file)
        finally:
            if temp_path.exists():
                with contextlib.suppress(OSError):
                    temp_path.unlink()

    @staticmethod
    def _atomic_copy_file(src_path: Path, target_file: Path) -> None:
        """Atomically copy src_path to target_file via temp file, fsync, and os.replace."""
        temp_path = target_file.parent / f"{target_file.name}.tmp.{uuid4().hex}"
        try:
            with src_path.open("rb") as src_handle, temp_path.open("wb") as dst_handle:
                shutil.copyfileobj(src_handle, dst_handle)
                dst_handle.flush()
                os.fsync(dst_handle.fileno())
            with contextlib.suppress(OSError):
                shutil.copystat(src_path, temp_path)
            atomic_replace_with_retry(temp_path, target_file)
        finally:
            if temp_path.exists():
                with contextlib.suppress(OSError):
                    temp_path.unlink()

    @staticmethod
    def _write_and_decode_bytes(target_file: Path, raw_bytes: bytes) -> str:
        """Persist raw bytes atomically to target_file and decode as UTF-8 with Latin-1 fallback."""
        CloudDriveBrowserService._atomic_write_bytes(target_file, raw_bytes)
        try:
            return raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return raw_bytes.decode("latin-1")

    def _invoke_download_fetcher(self, prov_id: str, target: str) -> object:
        """Invoke injectable remote fetcher for item download supporting 1- or 2-arg callables."""
        assert self._fetcher is not None  # noqa: S101
        try:
            sig = inspect.signature(self._fetcher)
            params = sig.parameters
            has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params.values())
            positional = [
                p
                for p in params.values()
                if p.kind
                in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                )
            ]
        except (TypeError, ValueError):
            return self._fetcher(target)

        if len(positional) >= 2 or has_varargs:  # noqa: PLR2004
            return self._fetcher(prov_id, target)
        return self._fetcher(target)

    def _fetch_remote_via_fetcher(
        self,
        item: CloudDriveItem,
        target_file: Path,
        prov_id: str,
    ) -> str:
        target = item.download_url or item.item_id
        if not target:
            msg = f"Missing download target for remote item {item.name!r}"
            raise ValidationError(msg)
        try:
            res = self._invoke_download_fetcher(prov_id, target)
        except ValidationError:
            raise
        except Exception as err:
            msg = f"Failed to download cloud item {item.name!r} via fetcher: {err}"
            raise ValidationError(msg) from err

        if res is None:
            msg = f"Remote fetcher returned no content for {item.name!r} ({target!r})"
            raise ValidationError(msg)
        if isinstance(res, bytes):
            return self._write_and_decode_bytes(target_file, res)
        content = str(res)
        self._atomic_write_bytes(target_file, content.encode("utf-8"))
        return content

    def _fetch_remote_via_http(self, item: CloudDriveItem, target_file: Path) -> str:
        try:
            response = httpx.get(item.download_url, timeout=15.0, follow_redirects=True)
            response.raise_for_status()
        except (httpx.HTTPError, OSError, ValueError) as err:
            msg = f"Failed to download cloud item {item.name!r}: {err}"
            raise ValidationError(msg) from err

        raw_content = getattr(response, "content", None)
        if isinstance(raw_content, bytes | bytearray):
            return self._write_and_decode_bytes(target_file, bytes(raw_content))
        content = str(getattr(response, "text", ""))
        self._atomic_write_bytes(target_file, content.encode("utf-8"))
        return content

    def _fetch_remote_item_content(
        self,
        item: CloudDriveItem,
        target_file: Path,
        prov_id: str = "",
    ) -> str:
        if self._fetcher is not None:
            return self._fetch_remote_via_fetcher(item, target_file, prov_id)

        if item.download_url.startswith("file://"):
            src_file = _file_uri_to_path(item.download_url)
            if not src_file.exists() or not src_file.is_file():
                msg = f"Local URI target missing for {item.name!r}: {item.download_url!r}"
                raise ValidationError(msg)
            return self._write_and_decode_bytes(target_file, src_file.read_bytes())

        if item.download_url.startswith(("http://", "https://")):
            return self._fetch_remote_via_http(item, target_file)

        msg = f"No downloadable URL or fetcher available for remote item {item.name!r}"
        raise ValidationError(msg)
