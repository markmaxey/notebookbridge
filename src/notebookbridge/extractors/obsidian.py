"""Obsidian-compatible Markdown vault exporter with YAML front matter and wikilinks."""

import os
import re
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any

import yaml

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.models import (
    ConsolidatedSource,
    SourceDocument,
    sanitize_notebook_slug,
)

_WINDOWS_RESERVED_STEMS = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)
_MAX_FILENAME_BYTES = 240


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    """Truncate string to at most max_bytes in UTF-8 without splitting multibyte chars."""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore").rstrip("_")


def _write_text_atomic(target: Path, content: str) -> None:
    """Atomically write UTF-8 text to target via a sibling temp file and replace."""
    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            delete=False,
            suffix=".tmp",
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        atomic_replace_with_retry(tmp_path, target)
        replaced = True
    finally:
        if not replaced and tmp_path is not None:
            with suppress(OSError):
                tmp_path.unlink()


class ObsidianExporter:
    """Exporter for generating Obsidian-compatible Markdown files.

    Includes YAML front matter and wikilinks formatting.
    """

    def __init__(self, sanitize_wikilinks: bool = True) -> None:  # noqa: FBT001, FBT002
        self.sanitize_wikilinks = sanitize_wikilinks

    def sanitize_filename(self, title: str, hash_prefix: str = "") -> str:
        """Sanitize title into filesystem and Obsidian safe note name."""
        cleaned = re.sub(r"[^\w\s-]", "", title)
        cleaned = re.sub(r"[-\s]+", "_", cleaned).strip("_").lower()
        if not cleaned:
            cleaned = "untitled_note"
        if cleaned in _WINDOWS_RESERVED_STEMS:
            cleaned = f"note_{cleaned}"
        safe_prefix = re.sub(r"[^\w-]", "", hash_prefix).strip("_")[:8] if hash_prefix else ""
        suffix = f"_{safe_prefix}" if safe_prefix else ""
        max_stem_bytes = max(1, _MAX_FILENAME_BYTES - len(suffix.encode("utf-8")) - 3)
        cleaned = _truncate_utf8_bytes(cleaned, max_stem_bytes) or "untitled_note"
        return f"{cleaned}{suffix}.md"

    def _sanitize_data_uris(self, content: str) -> str:
        """Strip or truncate embedded base64 data URIs to protect against token overflow."""
        content = re.sub(
            r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+",
            "[Embedded Image Data Truncated]",
            content,
        )
        return re.sub(
            r"data:[^;]+;base64,[A-Za-z0-9+/=]{100,}",
            "[Data URI Truncated]",
            content,
        )

    def convert_wikilinks(
        self,
        text: str,
        auto_link_phrases: bool = False,  # noqa: FBT001, FBT002
    ) -> str:
        """Convert breadcrumbs and chapter markers into Obsidian [[wikilink]] syntax."""
        placeholders: list[str] = []
        sentinel_prefix = "NB_CODE_"
        while sentinel_prefix in text:
            sentinel_prefix += "X_"

        def _stash_protected(match: re.Match[str]) -> str:
            token = f"\x00{sentinel_prefix}{len(placeholders)}\x00"
            placeholders.append(match.group(0))
            return token

        # Protect fenced code blocks, inline code spans, and existing wikilinks/embeds
        masked = re.sub(
            r"```[\s\S]*?```|`[^`\n]+`|!?\[\[[^\[\]\n]+\]\]",
            _stash_protected,
            text,
        )

        # Convert breadcrumbs like "Section A > Topic B" to "[[Section A]] > [[Topic B]]"
        # Require capitalized segment starts to avoid rewriting comparison prose
        # such as latency or score thresholds
        masked = re.sub(
            r"\b([A-Z][A-Za-z0-9_-]*(?:\s+[A-Z0-9][A-Za-z0-9_-]*)*)\s*>\s*([A-Z][A-Za-z0-9_-]*(?:\s+[A-Z0-9][A-Za-z0-9_-]*)*)\b",
            r"[[\1]] > [[\2]]",
            masked,
        )
        pattern = (
            r"\bSee\s+(Chapter\s+\d+|Section\s+\d+|[A-Z][a-zA-Z0-9_]*(?:\s+[A-Z0-9][a-zA-Z0-9_]*)*)"
            if auto_link_phrases
            else r"\bSee\s+(Chapter\s+\d+|Section\s+\d+)"
        )
        masked = re.sub(pattern, r"See [[\1]]", masked)

        for idx, original in enumerate(placeholders):
            masked = masked.replace(f"\x00{sentinel_prefix}{idx}\x00", original)
        return masked

    def format_front_matter(self, doc: SourceDocument | ConsolidatedSource) -> str:
        """Format document metadata into YAML front matter block."""
        front_matter_data: dict[str, Any] = {
            "title": doc.title,
            "word_count": doc.word_count,
        }

        if isinstance(doc, SourceDocument):
            hash_val = doc.content_hash.hash_value if doc.content_hash else ""
            front_matter_data["content_hash"] = hash_val
            front_matter_data["author"] = doc.metadata.author
            front_matter_data["source_url"] = doc.metadata.source_url
            front_matter_data["created_at"] = doc.metadata.created_at
            front_matter_data["breadcrumbs"] = list(doc.metadata.breadcrumbs)
        elif isinstance(doc, ConsolidatedSource):
            hash_val = doc.composite_hash.hash_value if doc.composite_hash else ""
            front_matter_data["content_hash"] = hash_val
            front_matter_data["source_ids"] = list(doc.source_ids)

        dumped = yaml.safe_dump(front_matter_data, sort_keys=False)
        return f"---\n{dumped}---\n"

    def format_document(self, doc: SourceDocument | ConsolidatedSource) -> str:
        """Format complete Markdown document with front matter and body."""
        front_matter = self.format_front_matter(doc)
        content = self._sanitize_data_uris(doc.content)
        if self.sanitize_wikilinks:
            content = self.convert_wikilinks(content)

        return f"{front_matter}\n# {doc.title}\n\n{content}\n"

    def export_document(
        self,
        doc: SourceDocument | ConsolidatedSource,
        vault_dir: Path | str,
        hash_prefix: str = "",
    ) -> Path:
        """Export a single document to the specified vault directory."""
        vault_path = Path(vault_dir)
        vault_path.mkdir(parents=True, exist_ok=True)

        filename = self.sanitize_filename(doc.title, hash_prefix=hash_prefix)
        file_path = vault_path / filename

        formatted_content = self.format_document(doc)
        _write_text_atomic(file_path, formatted_content)
        return file_path

    def export_vault(
        self,
        documents: list[SourceDocument | ConsolidatedSource],
        vault_dir: Path | str,
        generate_index: bool = True,  # noqa: FBT001, FBT002
        notebook_name: str | None = None,
    ) -> list[Path]:
        """Export multiple documents to vault directory and optionally generate index.

        If notebook_name is provided, exports into a sanitized notebook subfolder
        within vault_dir; otherwise exports flat into vault_dir.
        """
        if notebook_name is not None:
            slug = sanitize_notebook_slug(notebook_name)
            vault_path = Path(vault_dir) / slug
        else:
            vault_path = Path(vault_dir)
        vault_path.mkdir(parents=True, exist_ok=True)

        exported_paths: list[Path] = []
        used_filenames: set[str] = set()

        for doc in documents:
            base_filename = self.sanitize_filename(doc.title)
            if base_filename in used_filenames:
                h_val = (
                    doc.content_hash.hash_value
                    if isinstance(doc, SourceDocument) and doc.content_hash
                    else (
                        doc.composite_hash.hash_value
                        if isinstance(doc, ConsolidatedSource) and doc.composite_hash
                        else doc.id
                    )
                )
                candidate = self.sanitize_filename(doc.title, hash_prefix=h_val)
                if candidate in used_filenames:
                    base_stem = candidate[:-3]
                    counter = 2
                    while candidate in used_filenames:
                        counter_suffix = f"_{counter}"
                        max_bytes = _MAX_FILENAME_BYTES - len(counter_suffix.encode("utf-8")) - 3
                        stem = _truncate_utf8_bytes(base_stem, max(1, max_bytes))
                        candidate = f"{stem}{counter_suffix}.md"
                        counter += 1
                    file_path = vault_path / candidate
                    _write_text_atomic(file_path, self.format_document(doc))
                    exported = file_path
                else:
                    exported = self.export_document(doc, vault_path, hash_prefix=h_val)
            else:
                exported = self.export_document(doc, vault_path)
            used_filenames.add(exported.name)
            exported_paths.append(exported)

        if generate_index:
            index_path = vault_path / "_Vault_Index.md"
            index_front_matter = yaml.safe_dump(
                {"title": "Vault Index", "doc_count": len(documents)},
                sort_keys=False,
            )
            links = "\n".join(f"- [[{doc.title}]]" for doc in documents)
            index_content = f"---\n{index_front_matter}---\n\n# Vault Index\n\n{links}\n"
            _write_text_atomic(index_path, index_content)
            exported_paths.append(index_path)

        return exported_paths
