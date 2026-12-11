"""Cloud storage scrapers adapter for Google Drive, OneDrive, and Dropbox shared content."""

import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import ClassVar
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument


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
        try:
            parsed = urlparse(url)
        except (ValueError, AttributeError):
            return False
        else:
            if parsed.scheme not in ("http", "https"):
                return False
            netloc = parsed.netloc.lower()
            return "drive.google.com" in netloc or "docs.google.com" in netloc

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
                    folder_title = data.get("title", "Shared Folder")
                    items = data.get("items", [])
                    for idx, item in enumerate(items, start=1):
                        item_id = str(item.get("id", f"item_{idx}"))
                        item_title = item.get("title", f"Document {idx}")
                        item_content = item.get("content", "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=item.get("author", ""),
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

                doc_id = str(data.get("id", "gdrive_doc"))
                doc_title = data.get("title", "Untitled Document")
                doc_content = data.get("content", "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=data.get("author", ""),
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
        try:
            parsed = urlparse(url)
        except (ValueError, AttributeError):
            return False
        else:
            if parsed.scheme not in ("http", "https"):
                return False
            netloc = parsed.netloc.lower()
            return (
                "1drv.ms" in netloc or "onedrive.live.com" in netloc or "sharepoint.com" in netloc
            )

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
                    folder_title = data.get("title", "Shared Folder")
                    items = data.get("items", [])
                    for idx, item in enumerate(items, start=1):
                        item_id = str(item.get("id", f"item_{idx}"))
                        item_title = item.get("title", f"Document {idx}")
                        item_content = item.get("content", "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=item.get("author", ""),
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

                doc_id = str(data.get("id", "onedrive_doc"))
                doc_title = data.get("title", "Untitled Document")
                doc_content = data.get("content", "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=data.get("author", ""),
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
        try:
            parsed = urlparse(url)
        except (ValueError, AttributeError):
            return False
        else:
            if parsed.scheme not in ("http", "https"):
                return False
            netloc = parsed.netloc.lower()
            return "dropbox.com" in netloc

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
                    folder_title = data.get("title", "Shared")
                    items = data.get("items", [])
                    for idx, item in enumerate(items, start=1):
                        item_id = str(item.get("id", f"item_{idx}"))
                        item_title = item.get("title", f"Document {idx}")
                        item_content = item.get("content", "")
                        metadata = ContextMetadata(
                            source_url=url,
                            title=item_title,
                            author=item.get("author", ""),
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

                doc_id = str(data.get("id", "dropbox_doc"))
                doc_title = data.get("title", "Untitled Document")
                doc_content = data.get("content", "")
                metadata = ContextMetadata(
                    source_url=url,
                    title=doc_title,
                    author=data.get("author", ""),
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
