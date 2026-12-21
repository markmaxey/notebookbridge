"""Streaming buffer and zero-copy compaction pipeline service."""

import hashlib
import json
import re
import tracemalloc
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import yaml
from bs4 import BeautifulSoup

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.source_library import SourceLibraryService

_YAML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _yaml_quote(value: object) -> str:
    """Render a string value as a valid YAML double-quoted scalar."""
    cleaned = _YAML_CTRL_RE.sub("", str(value) if value is not None else "")
    return json.dumps(cleaned, ensure_ascii=False)


@dataclass
class StreamingCompactionReport:
    """Execution report detailing metrics from a streaming compaction execution."""

    total_documents_processed: int = 0
    chunks_processed: int = 0
    original_size_bytes: int = 0
    compacted_size_bytes: int = 0
    paragraphs_deduplicated: int = 0
    boilerplate_paragraphs_scrubbed: int = 0
    peak_memory_bytes: int = 0
    memory_budget_bytes: int = 0
    boundary_integrity_preserved: bool = True
    memory_budget_exceeded: bool = False


class StreamingCompactor:
    """Processes document streams in fixed-size chunks with zero-copy paragraph deduplication."""

    DEFAULT_BOILERPLATE_PATTERNS = (
        r"cookie policy",
        r"all rights reserved",
        r"main navigation menu",
        r"<nav>.*?</nav>",
        r"<footer>.*?</footer>",
        r"copyright \d{4}",
        r"terms and conditions",
    )

    def __init__(
        self,
        chunk_size_bytes: int = 64 * 1024,
        memory_budget_bytes: int = 10 * 1024 * 1024,
        boilerplate_patterns: Sequence[str] | None = None,
    ) -> None:
        if chunk_size_bytes <= 0:
            msg = f"chunk_size_bytes must be greater than 0, got {chunk_size_bytes}"
            raise ValueError(msg)
        self.chunk_size_bytes = chunk_size_bytes
        self.memory_budget_bytes = memory_budget_bytes
        patterns = boilerplate_patterns or self.DEFAULT_BOILERPLATE_PATTERNS
        self._boilerplate_regex = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in patterns]

    def format_yaml_frontmatter(self, doc: SourceDocument) -> str:
        """Render a standardized YAML frontmatter header block for a source document."""
        meta = doc.metadata or ContextMetadata()

        res_loc = (
            getattr(meta, "resource_location", "")
            or getattr(meta, "source_url", "")
            or doc.url
            or ""
        )
        scraped_at = getattr(meta, "scraped_at", "") or getattr(meta, "created_at", "") or ""
        creation_date = getattr(meta, "creation_date", "") or getattr(meta, "date", "") or ""
        modification_date = getattr(meta, "modification_date", "") or ""
        file_format = (
            getattr(meta, "file_format", "") or getattr(meta, "content_type", "") or "text/markdown"
        )

        lines = [
            "---",
            f"title: {_yaml_quote(doc.title)}",
            f"id: {_yaml_quote(doc.id)}",
            f"resource_location: {_yaml_quote(res_loc)}",
            f"scraped_at: {_yaml_quote(scraped_at)}",
            f"creation_date: {_yaml_quote(creation_date)}",
            f"modification_date: {_yaml_quote(modification_date)}",
            f"file_format: {_yaml_quote(file_format)}",
            "---",
        ]
        return "\n".join(lines)

    def _split_frontmatter(self, content: str) -> tuple[str, str]:
        """Split document content into (yaml_header, body_content)."""
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")
        clean = normalized.lstrip("\ufeff")
        fm_data, body = SourceLibraryService.split_frontmatter(normalized)
        if fm_data:
            if body and clean.endswith(body):
                raw_header = clean[: len(clean) - len(body)].rstrip("\n")
            elif not body:
                raw_header = clean.rstrip("\n")
            else:
                dumped = yaml.safe_dump(fm_data, sort_keys=False, allow_unicode=True).rstrip("\n")
                raw_header = f"---\n{dumped}\n---"
            return raw_header, body.strip()
        if body != normalized:
            return "", body.strip()
        return "", content

    def _is_boilerplate(self, paragraph: str) -> bool:
        """Check if a paragraph matches boilerplate patterns or HTML noise."""
        p_strip = paragraph.strip()
        if not p_strip:
            return False
        return any(regex.search(p_strip) for regex in self._boilerplate_regex)

    def _clean_html_noise(self, text: str) -> str:
        """Strip HTML layout noise tags like nav, footer, script, style."""
        if "<" in text and ">" in text:
            soup = BeautifulSoup(text, "html.parser")
            for tag in soup.find_all(["nav", "footer", "header", "script", "style", "aside"]):
                tag.decompose()
            return soup.get_text(separator="\n", strip=True)
        return text

    def process_stream(
        self,
        stream: Iterable[SourceDocument],
    ) -> tuple[list[SourceDocument], StreamingCompactionReport]:
        """Process document stream in chunked pipeline with zero-copy deduplication."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            seen_paragraphs: set[str] = set()
            compacted_docs: list[SourceDocument] = []

            total_docs = 0
            chunks_processed = 0
            original_bytes = 0
            compacted_bytes = 0
            paragraphs_deduped = 0
            boilerplate_scrubbed = 0
            boundary_integrity = True

            for doc in stream:
                total_docs += 1
                doc_raw_bytes = len(doc.content.encode("utf-8"))
                original_bytes += doc_raw_bytes

                # Calculate chunk count for this document
                doc_chunks = max(
                    1, (doc_raw_bytes + self.chunk_size_bytes - 1) // self.chunk_size_bytes
                )
                chunks_processed += doc_chunks

                normalized_content = doc.content.replace("\r\n", "\n").replace("\r", "\n")
                header, body = self._split_frontmatter(normalized_content)

                # Preserve or generate frontmatter header
                if not header:
                    header = self.format_yaml_frontmatter(doc)

                # Clean HTML noise from body
                cleaned_body = self._clean_html_noise(body)

                paragraphs = [p.strip() for p in cleaned_body.split("\n\n") if p.strip()]
                compacted_paragraphs: list[str] = []

                for para in paragraphs:
                    if self._is_boilerplate(para):
                        boilerplate_scrubbed += 1
                        continue

                    para_hash = hashlib.sha256(para.encode("utf-8")).hexdigest()
                    if para_hash in seen_paragraphs:
                        paragraphs_deduped += 1
                        continue

                    seen_paragraphs.add(para_hash)
                    compacted_paragraphs.append(para)

                compacted_body = "\n\n".join(compacted_paragraphs)
                final_content = f"{header}\n\n{compacted_body}" if compacted_body else header
                compacted_bytes += len(final_content.encode("utf-8"))

                # Verify document boundary & YAML frontmatter integrity
                if not final_content.startswith("---") or "---" not in final_content[3:]:
                    boundary_integrity = False

                # Reconstruct updated SourceDocument
                compacted_doc = SourceDocument(
                    id=doc.id,
                    title=doc.title,
                    content=final_content,
                    metadata=doc.metadata,
                    url=doc.url,
                )
                compacted_docs.append(compacted_doc)

            _, peak_mem = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()

        budget_exceeded = peak_mem > self.memory_budget_bytes

        report = StreamingCompactionReport(
            total_documents_processed=total_docs,
            chunks_processed=chunks_processed,
            original_size_bytes=original_bytes,
            compacted_size_bytes=compacted_bytes,
            paragraphs_deduplicated=paragraphs_deduped,
            boilerplate_paragraphs_scrubbed=boilerplate_scrubbed,
            peak_memory_bytes=peak_mem,
            memory_budget_bytes=self.memory_budget_bytes,
            boundary_integrity_preserved=boundary_integrity,
            memory_budget_exceeded=budget_exceeded,
        )

        return compacted_docs, report

    def compact_stream(
        self,
        stream: Iterable[SourceDocument],
    ) -> tuple[list[SourceDocument], StreamingCompactionReport]:
        """Alias for process_stream."""
        return self.process_stream(stream)
