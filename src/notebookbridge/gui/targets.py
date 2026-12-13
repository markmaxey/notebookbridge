"""Target provider implementations and factory decoupled from PipelineCoordinator."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.obsidian import ObsidianExporter

if TYPE_CHECKING:
    from notebookbridge.domain.models import SourceDocument
    from notebookbridge.domain.protocols import NotebookLMGateway


class ObsidianTargetProvider(TargetProvider):
    """TargetProvider adapter wrapping ObsidianExporter for local Obsidian vaults."""

    def __init__(
        self,
        vault_dir: Path | str,
        exporter: ObsidianExporter | None = None,
    ) -> None:
        self.vault_dir: Path = Path(vault_dir).expanduser()
        self.exporter: ObsidianExporter = exporter or ObsidianExporter()

    def target_name(self) -> str:
        """Return the unique backend identifier."""
        return "obsidian"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure an Obsidian vault subdirectory exists for title and return its ID."""
        cleaned = re.sub(r"[^\w\s-]", "", title).strip()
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
        return [
            {"id": entry.name, "title": entry.name}
            for entry in sorted(self.vault_dir.iterdir())
            if entry.is_dir()
        ]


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


__all__ = ["ObsidianTargetProvider", "build_target_provider"]
