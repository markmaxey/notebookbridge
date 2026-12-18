"""NotebookLM, AnythingLLM, and LocalRAG target provider adapter implementations."""

import dataclasses
import re
from pathlib import Path
from typing import Any

import httpx

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.domain.target import TargetProvider

_HTTP_NOT_FOUND = 404


def validate_destination_name(title: str) -> str:
    """Validate destination name rejecting empty, punctuation-only, or path traversal segments."""
    if not isinstance(title, str):
        msg = f"Destination title must be a string, got {type(title).__name__}."
        raise ValidationError(msg)
    stripped = title.strip()
    if not stripped:
        msg = "Destination title cannot be empty or whitespace only."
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
        workspace = data.get("workspace", {})
        slug: str = (
            workspace.get("slug") or workspace.get("id") or valid_title.lower().replace(" ", "-")
        )
        return slug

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
            f"/api/v1/workspace/{notebook_id}/upload", json=payload, headers=headers
        )
        res.raise_for_status()
        data = res.json()
        doc_info = data.get("document", {})
        doc_id: str = doc_info.get("id") or f"doc-{document.id}"
        return doc_id

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available workspaces on AnythingLLM."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.get("/api/v1/workspaces", headers=headers)
        res.raise_for_status()
        data = res.json()
        workspaces = data.get("workspaces", [])
        return [
            {
                "id": str(ws.get("slug", ws.get("id", ""))),
                "title": str(ws.get("name", "")),
                "source_count": str(ws.get("source_count", len(ws.get("documents", [])))),
            }
            for ws in workspaces
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List documents in an AnythingLLM workspace."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.get(f"/api/v1/workspace/{notebook_id}", headers=headers)
        res.raise_for_status()
        data = res.json()
        raw_ws = data.get("workspace", {})
        if isinstance(raw_ws, list) and raw_ws:
            ws_dict = raw_ws[0]
        elif isinstance(raw_ws, dict):
            ws_dict = raw_ws
        else:
            ws_dict = {}
        documents = ws_dict.get("documents", [])
        return [
            {
                "id": str(doc.get("id") or doc.get("docId") or doc.get("name", "")),
                "title": str(doc.get("title") or doc.get("name") or doc.get("filename") or ""),
                "kind": str(doc.get("kind") or "text"),
                "extractable": str(doc.get("extractable", "true")).lower(),
                "content": str(doc.get("content") or ""),
            }
            for doc in documents
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a document from an AnythingLLM workspace."""
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        res = self.client.delete(
            f"/api/v1/workspace/{notebook_id}/{remote_source_id}", headers=headers
        )
        return res.is_success


class LocalRAGProvider(TargetProvider):
    """TargetProvider implementation for Local RAG vector DB REST API."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.client: httpx.Client = client or httpx.Client(base_url=self.base_url)

    def target_name(self) -> str:
        """Return the target backend identifier."""
        return "localrag"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure a vector DB collection with the given title exists and return collection ID."""
        valid_title = validate_destination_name(title)
        res = self.client.post("/api/v1/rag/collections", json={"name": valid_title})
        res.raise_for_status()
        data = res.json()
        collection_id: str = data.get("collection_id") or valid_title.lower().replace(" ", "_")
        return collection_id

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
        res = self.client.post(f"/api/v1/rag/collections/{notebook_id}/ingest", json=payload)
        res.raise_for_status()
        data = res.json()
        doc_id: str = data.get("document_id") or f"doc-{document.id}"
        return doc_id

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available vector collections in Local RAG."""
        res = self.client.get("/api/v1/rag/collections")
        res.raise_for_status()
        data = res.json()
        collections = data.get("collections", [])
        return [
            {
                "id": str(c.get("id", "")),
                "title": str(c.get("title", c.get("name", ""))),
                "source_count": str(c.get("document_count", c.get("source_count", "0"))),
            }
            for c in collections
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List documents in a Local RAG vector collection."""
        res = self.client.get(f"/api/v1/rag/collections/{notebook_id}/documents")
        if res.status_code == _HTTP_NOT_FOUND:
            return []
        res.raise_for_status()
        data = res.json()
        docs = data.get("documents", [])
        return [
            {
                "id": str(d.get("id") or d.get("document_id") or ""),
                "title": str(d.get("title") or d.get("name") or ""),
                "kind": str(d.get("kind") or "text"),
                "extractable": str(d.get("extractable", "true")).lower(),
                "content": str(d.get("content") or ""),
            }
            for d in docs
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a document from a Local RAG collection."""
        res = self.client.delete(
            f"/api/v1/rag/collections/{notebook_id}/documents/{remote_source_id}"
        )
        return res.is_success
