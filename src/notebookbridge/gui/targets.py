"""Target provider implementations and factory decoupled from PipelineCoordinator."""

from __future__ import annotations

import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
    _is_valid_iso_timestamp,
    _split_yaml_frontmatter,
    validate_destination_name,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService
from notebookbridge.services.target_engine import TargetProviderRegistry

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from notebookbridge.domain.protocols import NotebookLMGateway


def validate_writable_destination_dir(path: Path | str) -> Path:
    """Validate and create a writable destination directory, rejecting traversal."""
    if not path or not str(path).strip():
        msg = "Destination directory path cannot be empty."
        raise ValidationError(msg)
    raw = Path(path)
    if ".." in raw.parts:
        msg = f"Path traversal '..' is not allowed in destination path '{path}'."
        raise ValidationError(msg)
    resolved = raw.expanduser().resolve()
    if resolved.exists() and not resolved.is_dir():
        msg = f"Destination path is an existing non-directory file: '{resolved}'."
        raise ValidationError(msg)
    try:
        resolved.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        msg = f"Cannot create destination directory '{resolved}': {exc}"
        raise ValidationError(msg) from exc

    probe = resolved / f".nb_write_probe_{os.getpid()}_{threading.get_ident()}.tmp"
    try:
        probe.touch()
        probe.unlink(missing_ok=True)
    except OSError as exc:
        msg = f"Destination directory '{resolved}' is not writable: {exc}"
        raise ValidationError(msg) from exc

    return resolved


class ObsidianTargetProvider(TargetProvider):
    """TargetProvider adapter wrapping ObsidianExporter for local Obsidian vaults."""

    def __init__(
        self,
        vault_dir: Path | str,
        exporter: ObsidianExporter | None = None,
    ) -> None:
        self.vault_dir: Path = Path(vault_dir).expanduser()
        self.exporter: ObsidianExporter = exporter or ObsidianExporter()
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        """Return the unique backend identifier."""
        return "obsidian"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure an Obsidian vault subdirectory exists for title and return its ID."""
        cleaned_title = validate_destination_name(title)
        cleaned = re.sub(r"[^\w\s-]", "", cleaned_title).strip()
        folder_name = re.sub(r"[-\s]+", "_", cleaned).strip("_").lower() or "notebook_vault"
        target_dir = self.vault_dir / folder_name
        target_dir.mkdir(parents=True, exist_ok=True)
        return folder_name

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Export a SourceDocument into the Obsidian vault notebook folder."""
        target_dir = self.vault_dir / notebook_id if notebook_id else self.vault_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        hash_prefix = document.content_hash.hash_value[:8] if document.content_hash else ""
        exported_path = self.exporter.export_document(
            document,
            target_dir,
            hash_prefix=hash_prefix,
        )
        return str(exported_path)

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebook folders in the Obsidian vault directory."""
        if not self.vault_dir.exists():
            return []
        items: list[dict[str, str]] = []
        for entry in sorted(self.vault_dir.iterdir()):
            if entry.is_dir():
                count = sum(
                    1 for f in entry.iterdir() if f.is_file() and not f.name.startswith(".")
                )
                items.append(
                    {
                        "id": entry.name,
                        "title": entry.name,
                        "source_count": str(count),
                    }
                )
        return items

    def _resolve_notebook_dir(self, notebook_id: str) -> Path:
        """Resolve and validate containment of notebook folder within vault_dir."""
        vault_root = self.vault_dir.resolve()
        if not notebook_id:
            return vault_root
        target_dir = (self.vault_dir / notebook_id).resolve()
        if not target_dir.is_relative_to(vault_root):
            msg = f"Path traversal detected in notebook identifier '{notebook_id}'."
            raise ValidationError(msg)
        return target_dir

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List note files in the specified vault folder."""
        target_dir = self._resolve_notebook_dir(notebook_id)
        if not target_dir.exists() or not target_dir.is_dir():
            return []
        sources: list[dict[str, str]] = []
        for file_path in sorted(target_dir.iterdir()):
            if file_path.is_file() and not file_path.name.startswith("."):
                try:
                    content = file_path.read_text(encoding="utf-8")
                    kind = "markdown" if file_path.suffix.lower() == ".md" else "text"
                    extractable = "true"
                except UnicodeDecodeError:
                    content = ""
                    kind = file_path.suffix.lstrip(".").lower() or "binary"
                    extractable = "false"
                except OSError:
                    continue

                sources.append(
                    {
                        "id": file_path.name,
                        "title": file_path.stem,
                        "kind": kind,
                        "extractable": extractable,
                        "content": content,
                    }
                )
        return sources

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a note file from the specified vault folder."""
        target_dir = self._resolve_notebook_dir(notebook_id)
        remote_path = Path(remote_source_id)
        file_path = (
            remote_path.resolve()
            if remote_path.is_absolute()
            else (target_dir / remote_source_id).resolve()
        )
        if not file_path.is_relative_to(target_dir):
            msg = f"Path traversal detected in remote source identifier '{remote_source_id}'."
            raise ValidationError(msg)
        if file_path.exists() and file_path.is_file():
            try:
                file_path.unlink()
            except OSError:
                return False
            else:
                return True
        return False

    def pull_sources(self, destination_id: str = "") -> list[SourceDocument]:
        """Pull markdown documents from vault destination folder as SourceDocument instances."""
        self.last_pull_warnings = []
        self.last_pull_metadata = {}
        target_dir = self._resolve_notebook_dir(destination_id)
        if not target_dir.exists() or not target_dir.is_dir():
            return []
        utc_now = datetime.now(UTC).isoformat()
        docs: list[SourceDocument] = []
        for file_path in sorted(target_dir.iterdir()):
            if not file_path.is_file() or file_path.name.startswith("."):
                continue
            if file_path.suffix.lower() != ".md":
                self.last_pull_warnings.append(
                    f"Skipped non-markdown file '{file_path.name}' in Obsidian vault."
                )
                continue
            try:
                raw_text = file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                self.last_pull_warnings.append(
                    f"Skipped unreadable binary/non-UTF-8 file '{file_path.name}' "
                    "in Obsidian vault."
                )
                continue
            except OSError:
                continue

            fm, body = _split_yaml_frontmatter(raw_text)
            doc_content = body if fm else raw_text
            doc_id = str(fm.get("source_id") or file_path.name)
            title = str(fm.get("title") or file_path.stem)
            origin_provider = str(fm.get("origin_provider") or "obsidian")
            origin_uri = str(fm.get("origin_uri") or fm.get("source_url") or str(file_path))
            author = str(fm.get("author") or "")
            raw_orig_ts = str(fm.get("original_timestamp") or fm.get("created_at") or "")
            orig_ts = raw_orig_ts if _is_valid_iso_timestamp(raw_orig_ts) else utc_now
            raw_proc_ts = str(fm.get("processed_timestamp") or fm.get("scraped_at") or "")
            proc_ts = raw_proc_ts if _is_valid_iso_timestamp(raw_proc_ts) else utc_now
            content_type = str(
                fm.get("original_content_type") or fm.get("content_type") or "text/markdown"
            )
            source_url = str(fm.get("source_url") or origin_uri)
            raw_tags = fm.get("tags") or ()
            tags = tuple(str(t) for t in raw_tags) if isinstance(raw_tags, list | tuple) else ()
            filename = str(fm.get("filename") or file_path.name)

            docs.append(
                SourceDocument(
                    id=doc_id,
                    title=title,
                    content=doc_content,
                    metadata=ContextMetadata(
                        source_url=source_url,
                        title=title,
                        author=author,
                        created_at=orig_ts,
                        filename=filename,
                        content_type=content_type,
                        file_size=len(doc_content.encode("utf-8")),
                        resource_location=str(fm.get("original_source_location") or origin_uri),
                        scraped_at=proc_ts,
                        creation_date=orig_ts,
                        modification_date=proc_ts,
                        file_format=str(fm.get("file_format") or content_type),
                        origin_provider=origin_provider,
                        origin_uri=origin_uri,
                        tags=tags,
                    ),
                    content_hash=ContentHash.from_payload(doc_content),
                    url=source_url,
                )
            )
            self.last_pull_metadata[doc_id] = {
                "remote_source_id": file_path.name,
                "remote_updated_at": orig_ts,
            }
        return docs


class _LocalDirectoryRAGProvider(ObsidianTargetProvider):
    """Local filesystem TargetProvider fallback when LocalRAG has no remote URL."""

    def target_name(self) -> str:
        """Return the LocalRAG backend identifier."""
        return "localrag"


def build_target_provider(
    backend: str,
    *,
    base_url: str = "",
    api_key: str = "",
    vault_dir: Path | None = None,
    gateway: NotebookLMGateway | None = None,
) -> TargetProvider:
    """Factory building a TargetProvider instance for the selected backend."""
    normalized = backend.strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    if normalized == "notebooklm":
        if gateway is None:
            msg = (
                "NotebookLM target requires an authenticated NotebookLMGateway. "
                "Select LocalRAG, AnythingLLM, or Obsidian for local/REST targets."
            )
            raise ValidationError(msg)
        return NotebookLMTargetProvider(gateway=gateway)
    if normalized == "anythingllm":
        resolved_url = base_url.strip() or "http://localhost:3001"
        return AnythingLLMProvider(base_url=resolved_url, api_key=api_key or None)
    if normalized == "localrag":
        if not base_url.strip() and vault_dir is not None:
            return _LocalDirectoryRAGProvider(vault_dir=Path(vault_dir).expanduser())
        resolved_url = base_url.strip() or "http://localhost:8000"
        return LocalRAGProvider(base_url=resolved_url)
    if normalized == "obsidian":
        resolved_vault = (
            Path(vault_dir).expanduser()
            if vault_dir is not None
            else Path.home() / ".notebookbridge" / "obsidian_vault"
        )
        return ObsidianTargetProvider(vault_dir=resolved_vault)

    msg = f"Unsupported target backend '{backend}'."
    raise ValidationError(msg)


def execute_target_ingestion(  # noqa: PLR0913
    *,
    target_backend: str,
    documents: Sequence[Mapping[str, str]],
    target_endpoint: str = "",
    target_api_key: str = "",
    vault_dir: str | Path | None = None,
    max_words: int = 500_000,
    consolidation_mode: str = "full_sync",
    gateway: NotebookLMGateway | None = None,
    progress_callback: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Consolidate serialized documents and upload bundles to the selected target backend."""
    try:
        mode = ConsolidationMode(consolidation_mode.strip().lower())
    except ValueError as exc:
        msg = f"Unsupported consolidation mode '{consolidation_mode}'."
        raise ValidationError(msg) from exc

    consolidation = ConsolidationService(default_max_words=max_words)
    vault_path = Path(vault_dir).expanduser() if vault_dir else None
    provider = build_target_provider(
        target_backend,
        base_url=target_endpoint,
        api_key=target_api_key,
        vault_dir=vault_path,
        gateway=gateway,
    )

    docs: list[SourceDocument] = []
    for idx, item in enumerate(documents, start=1):
        doc_id = str(item.get("id", "")).strip() or f"remote_doc_{idx}"
        title = str(item.get("title", "")).strip() or doc_id
        content = str(item.get("content", "")).strip() or title
        source_url = str(item.get("source_url", "")).strip()
        is_local = not source_url.startswith(("http://", "https://"))
        docs.append(
            SourceDocument(
                id=doc_id,
                title=title,
                content=content,
                metadata=ContextMetadata(
                    source_url=source_url,
                    title=title,
                    is_local=is_local,
                ),
            )
        )

    if not docs:
        return {
            "status": "skipped",
            "documents_count": 0,
            "bundles_count": 0,
            "uploaded": [],
        }

    if progress_callback is not None:
        progress_callback(50, "Consolidating source bundles")

    notebook_title = f"NotebookBridge {target_backend}"
    bundles = consolidation.consolidate(
        docs,
        notebook_name=notebook_title,
        max_words=max_words,
        mode=mode,
    )

    if progress_callback is not None:
        progress_callback(75, f"Uploading bundles to {target_backend}")

    registry = TargetProviderRegistry()
    registry.register(provider)

    uploaded: list[dict[str, str]] = []
    for bundle in bundles:
        bundle_doc = SourceDocument(
            id=bundle.id,
            title=bundle.title,
            content=bundle.content,
            metadata=ContextMetadata(title=bundle.title, is_local=True),
            content_hash=bundle.composite_hash,
        )
        remote_nb_id, remote_doc_id = registry.auto_create_and_upload(
            provider.target_name(),
            notebook_title,
            bundle_doc,
        )
        uploaded.append(
            {
                "bundle_id": bundle.id,
                "notebook_id": remote_nb_id,
                "remote_doc_id": remote_doc_id,
            }
        )

    return {
        "status": "completed",
        "documents_count": len(docs),
        "bundles_count": len(bundles),
        "uploaded": uploaded,
    }


__all__ = [
    "ObsidianTargetProvider",
    "build_target_provider",
    "execute_target_ingestion",
    "validate_destination_name",
    "validate_writable_destination_dir",
]
