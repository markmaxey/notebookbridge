"""NotebookLM, AnythingLLM, and LocalRAG target provider adapter implementations."""

from __future__ import annotations

import dataclasses
import html
import logging
import re
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import httpx
import yaml

from notebookbridge.domain.exceptions import CompactionIntegrityError, ValidationError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
    sanitize_notebook_slug,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.services.consolidation import ConsolidationService, LosslessBundleCodec

if TYPE_CHECKING:
    from notebookbridge.domain.protocols import NotebookLMGateway

logger = logging.getLogger(__name__)

_HTTP_NOT_FOUND = 404
_FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n(?:---|\.\.\.)\r?\n?(.*)$", re.DOTALL)

_KIND_TO_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "web": "text/html",
    "url": "text/html",
    "website": "text/html",
    "youtube": "video/youtube",
    "gdoc": "application/vnd.google-apps.document",
    "google_doc": "application/vnd.google-apps.document",
    "google_docs": "application/vnd.google-apps.document",
    "google-doc": "application/vnd.google-apps.document",
    "audio": "audio/mpeg",
    "markdown": "text/markdown",
    "md": "text/markdown",
}


def _map_kind_to_mime(kind: str) -> str:
    """Map NotebookLM/target source kind string to MIME content type."""
    return _KIND_TO_MIME.get(kind.strip().lower(), "text/plain")


def _is_valid_iso_timestamp(val: str) -> bool:
    """Return True if val is a valid ISO-8601 timestamp string."""
    if not val or not val.strip():
        return False
    clean = val.strip().replace("Z", "+00:00")
    try:
        datetime.fromisoformat(clean)
    except ValueError:
        return False
    else:
        return True


def _split_yaml_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Split raw Markdown text into YAML frontmatter dict and body text."""
    match = _FRONTMATTER_RE.match(raw_text)
    if not match:
        return {}, raw_text
    fm_raw = match.group(1)
    body = match.group(2)
    with suppress(yaml.YAMLError, ValueError, TypeError):
        data = yaml.safe_load(fm_raw)
        if isinstance(data, dict):
            return data, body
    return {}, body


def _synthesize_notebooklm_source_document(
    notebook_id: str,
    remote: dict[str, str],
    utc_now: str,
) -> SourceDocument:
    """Synthesize a full SourceDocument with ContextMetadata from unframed NotebookLM metadata."""
    remote_source_id = str(remote.get("id") or "").strip() or "source"
    title = str(remote.get("title") or "").strip() or remote_source_id
    kind = str(remote.get("kind") or "text").strip().lower() or "text"
    content = str(remote.get("content") or "")
    author = str(remote.get("author") or "").strip()
    raw_source_url = str(remote.get("source_url") or "").strip()
    source_url = (
        raw_source_url
        or f"https://notebooklm.google.com/notebook/{notebook_id}#source={remote_source_id}"
    )
    remote_updated_at = str(remote.get("remote_updated_at") or "").strip()
    orig_ts = remote_updated_at if _is_valid_iso_timestamp(remote_updated_at) else utc_now
    mime_type = _map_kind_to_mime(kind)
    source_id = f"nlm_{notebook_id}_{remote_source_id}"
    tags = (f"notebooklm:{notebook_id}", f"kind:{kind}")
    filename = f"{sanitize_notebook_slug(source_id)}.md"

    meta = ContextMetadata(
        source_url=source_url,
        title=title,
        author=author,
        created_at=orig_ts,
        filename=filename,
        content_type=mime_type,
        file_size=len(content.encode("utf-8")),
        resource_location=source_url,
        scraped_at=utc_now,
        creation_date=orig_ts,
        modification_date=utc_now,
        file_format=mime_type,
        origin_provider="notebooklm",
        origin_uri=source_url,
        tags=tags,
    )
    return SourceDocument(
        id=source_id,
        title=title,
        content=content,
        metadata=meta,
        content_hash=ContentHash.from_payload(content),
        url=source_url,
    )


def _prune_pull_metadata(
    metadata: dict[str, dict[str, str]],
    docs: list[SourceDocument],
) -> dict[str, dict[str, str]]:
    """Retain pull metadata only for documents successfully restored or extracted."""
    valid_ids = {doc.id for doc in docs if doc.id}
    return {k: v for k, v in metadata.items() if k in valid_ids}


def _uncompact_framed_payloads(
    framed_entries: list[tuple[str, dict[str, str], str]],
    warnings: list[str],
) -> list[SourceDocument]:
    """Uncompact framed NotebookBridge bundles, falling back per-bundle on corruption."""
    if not framed_entries:
        return []
    consolidation = ConsolidationService()
    payloads = [c for _, _, c in framed_entries]
    try:
        return consolidation.uncompact(payloads)
    except CompactionIntegrityError as exc:
        logger.warning("Batch bundle uncompaction fallback triggered: %s", exc)

    restored: list[SourceDocument] = []
    for remote_id, meta, payload in framed_entries:
        try:
            restored.extend(consolidation.uncompact(payload))
        except CompactionIntegrityError as exc:
            title = str(meta.get("title") or remote_id)
            warn = f"Failed to uncompact framed source '{title}' (id={remote_id}): {exc}"
            logger.warning(warn)
            warnings.append(warn)
    return restored


def _build_external_source_document(
    item: dict[str, str],
    *,
    default_provider: str,
    default_uri: str,
    utc_now: str,
) -> SourceDocument:
    """Construct a SourceDocument from an AnythingLLM or LocalRAG source payload."""
    remote_id = str(item.get("id") or "").strip() or "source"
    raw_content = str(item.get("content") or "")
    fm, body = _split_yaml_frontmatter(raw_content)
    doc_content = body if fm else raw_content

    doc_id = str(fm.get("source_id") or remote_id)
    title = str(fm.get("title") or item.get("title") or doc_id)
    kind = str(item.get("kind") or "text").strip().lower()
    origin_provider = str(fm.get("origin_provider") or default_provider)
    origin_uri = str(
        fm.get("origin_uri") or fm.get("source_url") or item.get("source_url") or default_uri
    )
    author = str(fm.get("author") or item.get("author") or "")
    raw_orig_ts = str(
        fm.get("original_timestamp") or fm.get("created_at") or item.get("remote_updated_at") or ""
    )
    orig_ts = raw_orig_ts if _is_valid_iso_timestamp(raw_orig_ts) else utc_now
    raw_proc_ts = str(fm.get("processed_timestamp") or fm.get("scraped_at") or "")
    proc_ts = raw_proc_ts if _is_valid_iso_timestamp(raw_proc_ts) else utc_now
    mime_type = str(
        fm.get("original_content_type")
        or fm.get("content_type")
        or ("text/markdown" if kind in {"markdown", "md", "text"} else _map_kind_to_mime(kind))
    )
    raw_tags = fm.get("tags") or ()
    tags = tuple(str(t) for t in raw_tags) if isinstance(raw_tags, list | tuple) else ()
    filename = str(fm.get("filename") or f"{sanitize_notebook_slug(doc_id)}.md")
    source_url = str(fm.get("source_url") or item.get("source_url") or origin_uri)

    meta = ContextMetadata(
        source_url=source_url,
        title=title,
        author=author,
        created_at=orig_ts,
        filename=filename,
        content_type=mime_type,
        file_size=len(doc_content.encode("utf-8")),
        resource_location=str(fm.get("original_source_location") or origin_uri),
        scraped_at=proc_ts,
        creation_date=orig_ts,
        modification_date=proc_ts,
        file_format=str(fm.get("file_format") or mime_type),
        origin_provider=origin_provider,
        origin_uri=origin_uri,
        tags=tags,
    )
    return SourceDocument(
        id=doc_id,
        title=title,
        content=doc_content,
        metadata=meta,
        content_hash=ContentHash.from_payload(doc_content),
        url=source_url,
    )


def validate_destination_name(title: str) -> str:
    """Validate destination name rejecting empty, punctuation-only, or path traversal segments."""
    if not isinstance(title, str):
        msg = f"Destination title must be a string, got {type(title).__name__}."
        raise ValidationError(msg)
    stripped = title.strip()
    if not stripped:
        msg = "Destination title cannot be empty or whitespace only."
        raise ValidationError(msg)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in stripped):  # noqa: PLR2004
        msg = "Destination title cannot contain control characters."
        raise ValidationError(msg)
    if ".." in stripped or ".." in Path(stripped).parts:
        msg = f"Path traversal '..' is not allowed in destination title '{title}'."
        raise ValidationError(msg)
    if not re.search(r"\w", stripped):
        msg = f"Destination title must contain alphanumeric characters: '{title}'."
        raise ValidationError(msg)
    return stripped


class NotebookLMTargetProvider(TargetProvider):
    """TargetProvider implementation wrapping NotebookLMGateway for Google NotebookLM."""

    def __init__(self, gateway: NotebookLMGateway) -> None:
        self.gateway = gateway
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        """Return the target backend identifier."""
        return "notebooklm"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure notebook with title exists on Google NotebookLM and return remote ID."""
        valid_title = validate_destination_name(title)
        return self.gateway.select_notebook(valid_title)

    def create_notebook(self, title: str) -> str:
        """Create a new notebook with the given title via gateway."""
        valid_title = validate_destination_name(title)
        create_fn = getattr(self.gateway, "create_notebook", None)
        if callable(create_fn):
            res: str = create_fn(valid_title)
            return res
        return self.ensure_notebook_exists(valid_title)

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload source document to designated Google NotebookLM notebook."""
        return self.gateway.upload_source(notebook_id, document)

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebooks on Google NotebookLM if supported by gateway."""
        list_fn = getattr(self.gateway, "list_notebooks", None)
        if callable(list_fn):
            res: list[dict[str, str]] = list_fn()
            return res
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List available sources in a notebook on Google NotebookLM via gateway."""
        list_fn = getattr(self.gateway, "list_sources", None)
        if callable(list_fn):
            res: list[dict[str, str]] = list_fn(notebook_id)
            return res
        return []

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        """Fetch remote source content and metadata via gateway."""
        fetch_fn = getattr(self.gateway, "fetch_source_content", None)
        if callable(fetch_fn):
            res: dict[str, str] = fetch_fn(notebook_id, remote_source_id)
            return res
        return {}

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a remote source from Google NotebookLM via gateway."""
        delete_fn = getattr(self.gateway, "delete_source", None)
        if callable(delete_fn):
            res: bool = bool(delete_fn(notebook_id, remote_source_id))
            return res
        return False

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        """Pull extractable remote sources from a Google NotebookLM notebook."""
        self.last_pull_warnings = []
        self.last_pull_metadata = {}
        utc_now = datetime.now(UTC).isoformat()

        framed_entries: list[tuple[str, dict[str, str], str]] = []
        unframed_docs: list[SourceDocument] = []

        for item in self.list_sources(destination_id):
            remote_id = str(item.get("id") or "").strip()
            title = str(item.get("title") or remote_id)
            kind = str(item.get("kind") or "text").strip().lower()
            if str(item.get("extractable", "true")).strip().lower() == "false":
                warn = (
                    f"Skipped unextractable NotebookLM source '{title}' "
                    f"(id={remote_id}, kind={kind})."
                )
                logger.warning(warn)
                self.last_pull_warnings.append(warn)
                continue

            fetched = self.fetch_source_content(destination_id, remote_id) if remote_id else {}
            merged: dict[str, str] = {
                **item,
                **{k: str(v) for k, v in fetched.items() if v is not None and v != ""},
            }
            extractable = str(merged.get("extractable", "true")).strip().lower()
            content = str(merged.get("content") or "")
            if extractable == "false" or not content.strip():
                m_title = str(merged.get("title") or title)
                m_kind = str(merged.get("kind") or kind).strip().lower()
                warn = (
                    f"Skipped unextractable NotebookLM source '{m_title}' "
                    f"(id={remote_id}, kind={m_kind})."
                )
                logger.warning(warn)
                self.last_pull_warnings.append(warn)
                continue

            if LosslessBundleCodec.START_MARKER_PATTERN.search(content):
                framed_entries.append((remote_id, merged, content))
                for match in LosslessBundleCodec.START_MARKER_PATTERN.finditer(content):
                    member_id = html.unescape(match.group("id"))
                    self.last_pull_metadata[member_id] = {
                        "remote_source_id": remote_id,
                        "remote_updated_at": str(merged.get("remote_updated_at") or ""),
                    }
            else:
                doc = _synthesize_notebooklm_source_document(destination_id, merged, utc_now)
                unframed_docs.append(doc)
                self.last_pull_metadata[doc.id] = {
                    "remote_source_id": remote_id,
                    "remote_updated_at": str(merged.get("remote_updated_at") or utc_now),
                }

        uncompacted_docs = _uncompact_framed_payloads(framed_entries, self.last_pull_warnings)
        docs = [*uncompacted_docs, *unframed_docs]
        self.last_pull_metadata = _prune_pull_metadata(self.last_pull_metadata, docs)
        return docs


class AnythingLLMProvider(TargetProvider):
    """TargetProvider implementation for AnythingLLM workspace REST API."""

    def __init__(
        self,
        base_url: str = "http://localhost:3001",
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client: httpx.Client = client or httpx.Client(base_url=self.base_url)
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        """Return the target backend identifier."""
        return "anythingllm"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure an AnythingLLM workspace with the given title exists and return workspace slug."""
        valid_title = validate_destination_name(title)
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.post("/api/v1/workspace/new", json={"name": valid_title}, headers=headers)
        res.raise_for_status()
        data = res.json()
        raw_workspace = data.get("workspace") if isinstance(data, dict) else None
        workspace = raw_workspace if isinstance(raw_workspace, dict) else {}
        return str(
            workspace.get("slug") or workspace.get("id") or valid_title.lower().replace(" ", "-")
        )

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a source document to an AnythingLLM workspace."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        meta: dict[str, Any] = (
            dataclasses.asdict(document.metadata)
            if dataclasses.is_dataclass(document.metadata)
            else {}
        )
        payload = {
            "title": document.title,
            "content": document.content,
            "metadata": meta,
        }
        res = self.client.post(
            f"/api/v1/workspace/{quote(str(notebook_id), safe='')}/upload",
            json=payload,
            headers=headers,
        )
        res.raise_for_status()
        data = res.json()
        raw_doc_info = data.get("document") if isinstance(data, dict) else None
        doc_info = raw_doc_info if isinstance(raw_doc_info, dict) else {}
        return str(doc_info.get("id") or f"doc-{document.id}")

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available workspaces on AnythingLLM."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.get("/api/v1/workspaces", headers=headers)
        res.raise_for_status()
        data = res.json()
        raw_workspaces = data.get("workspaces") if isinstance(data, dict) else None
        workspaces = raw_workspaces if isinstance(raw_workspaces, list) else []
        results: list[dict[str, str]] = []
        for ws in workspaces:
            if not isinstance(ws, dict):
                continue
            raw_docs = ws.get("documents")
            fallback_count = len(raw_docs) if isinstance(raw_docs, list) else 0
            source_count = ws.get("source_count")
            if isinstance(source_count, bool):
                source_count = None
            count_str = str(source_count if source_count is not None else fallback_count)
            results.append(
                {
                    "id": str(ws.get("slug") or ws.get("id") or ""),
                    "title": str(ws.get("name") or ""),
                    "source_count": count_str,
                }
            )
        return results

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List documents in an AnythingLLM workspace."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.get(
            f"/api/v1/workspace/{quote(str(notebook_id), safe='')}",
            headers=headers,
        )
        res.raise_for_status()
        data = res.json()
        raw_ws = data.get("workspace") if isinstance(data, dict) else None
        if isinstance(raw_ws, list) and raw_ws and isinstance(raw_ws[0], dict):
            ws_dict = raw_ws[0]
        elif isinstance(raw_ws, dict):
            ws_dict = raw_ws
        else:
            ws_dict = {}
        raw_docs = ws_dict.get("documents")
        documents = raw_docs if isinstance(raw_docs, list) else []
        return [
            {
                "id": str(doc.get("id") or doc.get("docId") or doc.get("name", "")),
                "title": str(doc.get("title") or doc.get("name") or doc.get("filename") or ""),
                "kind": str(doc.get("kind") or "text"),
                "extractable": str(doc.get("extractable", "true")).lower(),
                "content": str(doc.get("content") or ""),
                "author": str(doc.get("author") or ""),
                "source_url": str(doc.get("source_url") or doc.get("url") or ""),
                "remote_updated_at": str(
                    doc.get("remote_updated_at")
                    or doc.get("updatedAt")
                    or doc.get("createdAt")
                    or ""
                ),
            }
            for doc in documents
            if isinstance(doc, dict)
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a document from an AnythingLLM workspace."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.delete(
            f"/api/v1/workspace/{quote(str(notebook_id), safe='')}"
            f"/{quote(str(remote_source_id), safe='')}",
            headers=headers,
        )
        return res.is_success

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        """Pull extractable documents from an AnythingLLM workspace."""
        self.last_pull_warnings = []
        self.last_pull_metadata = {}
        utc_now = datetime.now(UTC).isoformat()

        framed_entries: list[tuple[str, dict[str, str], str]] = []
        plain_docs: list[SourceDocument] = []

        for item in self.list_sources(destination_id):
            remote_id = str(item.get("id") or "").strip()
            title = str(item.get("title") or remote_id)
            kind = str(item.get("kind") or "text").strip().lower()
            extractable = str(item.get("extractable", "true")).strip().lower()
            content = str(item.get("content") or "")
            if extractable == "false" or not content.strip():
                warn = (
                    f"Skipped unextractable AnythingLLM document '{title}' "
                    f"(id={remote_id}, kind={kind})."
                )
                logger.warning(warn)
                self.last_pull_warnings.append(warn)
                continue

            if LosslessBundleCodec.START_MARKER_PATTERN.search(content):
                framed_entries.append((remote_id, item, content))
                for match in LosslessBundleCodec.START_MARKER_PATTERN.finditer(content):
                    member_id = html.unescape(match.group("id"))
                    self.last_pull_metadata[member_id] = {
                        "remote_source_id": remote_id,
                        "remote_updated_at": str(item.get("remote_updated_at") or ""),
                    }
            else:
                doc = _build_external_source_document(
                    item,
                    default_provider="anythingllm",
                    default_uri=f"{self.base_url}/api/v1/workspace/{destination_id}/{remote_id}",
                    utc_now=utc_now,
                )
                plain_docs.append(doc)
                self.last_pull_metadata[doc.id] = {
                    "remote_source_id": remote_id,
                    "remote_updated_at": str(item.get("remote_updated_at") or ""),
                }

        uncompacted_docs = _uncompact_framed_payloads(framed_entries, self.last_pull_warnings)
        docs = [*uncompacted_docs, *plain_docs]
        self.last_pull_metadata = _prune_pull_metadata(self.last_pull_metadata, docs)
        return docs


class LocalRAGProvider(TargetProvider):
    """TargetProvider implementation for Local RAG vector DB REST API."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.client: httpx.Client = client or httpx.Client(base_url=self.base_url)
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        """Return the target backend identifier."""
        return "localrag"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure a vector DB collection with the given title exists and return collection ID."""
        valid_title = validate_destination_name(title)
        res = self.client.post("/api/v1/rag/collections", json={"name": valid_title})
        res.raise_for_status()
        data = res.json()
        return str(
            (data.get("collection_id") if isinstance(data, dict) else None)
            or valid_title.lower().replace(" ", "_")
        )

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Ingest source document chunks into designated vector collection."""
        meta: dict[str, Any] = (
            dataclasses.asdict(document.metadata)
            if dataclasses.is_dataclass(document.metadata)
            else {}
        )
        payload = {
            "title": document.title,
            "content": document.content,
            "metadata": meta,
        }
        res = self.client.post(
            f"/api/v1/rag/collections/{quote(str(notebook_id), safe='')}/ingest",
            json=payload,
        )
        res.raise_for_status()
        data = res.json()
        return str(
            (data.get("document_id") if isinstance(data, dict) else None) or f"doc-{document.id}"
        )

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available vector collections in Local RAG."""
        res = self.client.get("/api/v1/rag/collections")
        res.raise_for_status()
        data = res.json()
        raw_collections = data.get("collections") if isinstance(data, dict) else None
        collections = raw_collections if isinstance(raw_collections, list) else []
        results: list[dict[str, str]] = []
        for c in collections:
            if not isinstance(c, dict):
                continue
            doc_count = c.get("document_count")
            if isinstance(doc_count, bool) or doc_count is None:
                doc_count = c.get("source_count")
            if isinstance(doc_count, bool):
                doc_count = None
            results.append(
                {
                    "id": str(c.get("id") or ""),
                    "title": str(c.get("title") or c.get("name") or ""),
                    "source_count": str(doc_count if doc_count is not None else "0"),
                }
            )
        return results

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List documents in a Local RAG vector collection."""
        res = self.client.get(
            f"/api/v1/rag/collections/{quote(str(notebook_id), safe='')}/documents"
        )
        if res.status_code == _HTTP_NOT_FOUND:
            return []
        res.raise_for_status()
        data = res.json()
        raw_docs = data.get("documents") if isinstance(data, dict) else None
        docs = raw_docs if isinstance(raw_docs, list) else []
        return [
            {
                "id": str(d.get("id") or d.get("document_id") or ""),
                "title": str(d.get("title") or d.get("name") or ""),
                "kind": str(d.get("kind") or "text"),
                "extractable": str(d.get("extractable", "true")).lower(),
                "content": str(d.get("content") or ""),
                "author": str(d.get("author") or ""),
                "source_url": str(d.get("source_url") or d.get("url") or ""),
                "remote_updated_at": str(
                    d.get("remote_updated_at") or d.get("updatedAt") or d.get("createdAt") or ""
                ),
            }
            for d in docs
            if isinstance(d, dict)
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a document from a Local RAG collection."""
        res = self.client.delete(
            f"/api/v1/rag/collections/{quote(str(notebook_id), safe='')}"
            f"/documents/{quote(str(remote_source_id), safe='')}"
        )
        return res.is_success

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        """Pull extractable documents from a Local RAG vector collection."""
        self.last_pull_warnings = []
        self.last_pull_metadata = {}
        utc_now = datetime.now(UTC).isoformat()

        framed_entries: list[tuple[str, dict[str, str], str]] = []
        plain_docs: list[SourceDocument] = []

        for item in self.list_sources(destination_id):
            remote_id = str(item.get("id") or "").strip()
            title = str(item.get("title") or remote_id)
            kind = str(item.get("kind") or "text").strip().lower()
            extractable = str(item.get("extractable", "true")).strip().lower()
            content = str(item.get("content") or "")
            if extractable == "false" or not content.strip():
                warn = (
                    f"Skipped unextractable Local RAG document '{title}' "
                    f"(id={remote_id}, kind={kind})."
                )
                logger.warning(warn)
                self.last_pull_warnings.append(warn)
                continue

            if LosslessBundleCodec.START_MARKER_PATTERN.search(content):
                framed_entries.append((remote_id, item, content))
                for match in LosslessBundleCodec.START_MARKER_PATTERN.finditer(content):
                    member_id = html.unescape(match.group("id"))
                    self.last_pull_metadata[member_id] = {
                        "remote_source_id": remote_id,
                        "remote_updated_at": str(item.get("remote_updated_at") or ""),
                    }
            else:
                doc = _build_external_source_document(
                    item,
                    default_provider="local_rag",
                    default_uri=(
                        f"{self.base_url}/api/v1/rag/collections/{destination_id}"
                        f"/documents/{remote_id}"
                    ),
                    utc_now=utc_now,
                )
                plain_docs.append(doc)
                self.last_pull_metadata[doc.id] = {
                    "remote_source_id": remote_id,
                    "remote_updated_at": str(item.get("remote_updated_at") or ""),
                }

        uncompacted_docs = _uncompact_framed_payloads(framed_entries, self.last_pull_warnings)
        docs = [*uncompacted_docs, *plain_docs]
        self.last_pull_metadata = _prune_pull_metadata(self.last_pull_metadata, docs)
        return docs
