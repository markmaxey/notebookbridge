"""Consolidation domain service for packaging source documents into consolidated sources."""

import hashlib
import html
import re
from collections.abc import Sequence
from enum import Enum
from typing import Any

import yaml

from notebookbridge.domain.exceptions import CompactionIntegrityError, ConsolidationError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)


def _validate_positive_int(value: object, name: str) -> int:
    """Validate value is a strictly positive int (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        msg = f"{name} must be greater than 0, got {value}"
        raise ConsolidationError(msg)
    return value


def _parse_int_field(value: object, field_name: str, source_id: str, default: int = 0) -> int:
    """Parse a non-bool integer frontmatter field or raise CompactionIntegrityError."""
    if value is None:
        return default
    if isinstance(value, bool):
        msg = f"Invalid boolean for '{field_name}' in document '{source_id}': {value!r}"
        raise CompactionIntegrityError(msg)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError as exc:
            msg = f"Invalid integer for '{field_name}' in document '{source_id}': {value!r}"
            raise CompactionIntegrityError(msg) from exc
    msg = f"Invalid type for '{field_name}' in document '{source_id}': {type(value).__name__}"
    raise CompactionIntegrityError(msg)


class LosslessBundleCodec:
    """Deterministic lossless framing codec for bundling SourceDocuments.

    Wraps formatted YAML metadata and exact raw body inside HTML boundary comments:
    <!-- nb-source:start id="<escaped_id>" part="<part_index + 1>"
         total="<total_parts>" sha256="<content_hash>" -->
    ---
    ... YAML frontmatter ...
    ---

    exact raw body
    <!-- nb-source:end id="<escaped_id>" part="<part_index + 1>" -->
    """

    START_MARKER_PATTERN = re.compile(
        r'<!--\s*nb-source:start\s+id="(?P<id>[^"]+)"\s+part="(?P<part>\d+)"\s+total="(?P<total>\d+)"\s+sha256="(?P<sha>[^"]+)"\s*-->'
    )
    END_MARKER_PATTERN = re.compile(
        r'<!--\s*nb-source:end\s+id="(?P<id>[^"]+)"\s+part="(?P<part>\d+)"\s*-->'
    )

    @classmethod
    def pack_document(
        cls,
        doc: SourceDocument,
        *,
        part_index: int = 0,
        total_parts: int = 1,
    ) -> str:
        """Wrap formatted YAML metadata header and exact raw body in HTML boundary comments.

        part_index is 0-based in Python models, while part="<k>" in comment marker is 1-based
        (part = part_index + 1).
        """
        escaped_id = html.escape(doc.id or doc.source_id, quote=True)
        part_num = part_index + 1
        content_hash = (
            doc.content_hash.hash_value
            if doc.content_hash
            else ContentHash.from_payload(doc.content).hash_value
        )
        meta = doc.metadata

        source_id = doc.id or doc.source_id
        doc_title = doc.title or (meta.title if meta else "")
        author = meta.author if meta else ""
        orig_ts = (meta.creation_date or meta.created_at or meta.date) if meta else ""
        proc_ts = (meta.scraped_at or meta.created_at) if meta else ""
        orig_loc = (
            (meta.resource_location or meta.source_url or doc.url or meta.filename)
            if meta
            else (doc.url or "")
        )
        orig_ct = (meta.file_format or meta.content_type) if meta else ""
        origin_prov = meta.origin_provider if meta else ""
        origin_uri = meta.origin_uri if meta else ""
        tags = list(getattr(meta, "tags", ())) if meta and hasattr(meta, "tags") else []

        frontmatter: dict[str, object] = {
            "source_id": source_id,
            "title": doc_title,
            "author": author,
            "original_timestamp": orig_ts,
            "processed_timestamp": proc_ts,
            "original_source_location": orig_loc,
            "original_content_type": orig_ct,
            "origin_provider": origin_prov,
            "origin_uri": origin_uri,
            "tags": tags,
            "part_index": part_index,
            "total_parts": total_parts,
            "content_hash": content_hash,
        }

        if meta:
            if meta.source_url:
                frontmatter["source_url"] = meta.source_url
            if meta.filename:
                frontmatter["filename"] = meta.filename
            if meta.file_size:
                frontmatter["file_size"] = meta.file_size
            if meta.duration_seconds:
                frontmatter["duration_seconds"] = meta.duration_seconds
            if meta.modification_date:
                frontmatter["modification_date"] = meta.modification_date
            if meta.breadcrumbs:
                frontmatter["breadcrumbs"] = list(meta.breadcrumbs)

        yaml_str = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)

        start_tag = (
            f'<!-- nb-source:start id="{escaped_id}" part="{part_num}" '
            f'total="{total_parts}" sha256="{content_hash}" -->'
        )
        end_tag = f'<!-- nb-source:end id="{escaped_id}" part="{part_num}" -->'
        return f"{start_tag}\n---\n{yaml_str}---\n\n{doc.content}\n{end_tag}"

    @classmethod
    def split_preserving_text(cls, text: str, max_words: int) -> list[str]:
        """Split text along paragraph then line then character-offset word boundaries.

        Concatenating the resulting chunks ("".join(chunks)) restores text byte-for-byte.
        """
        max_words = _validate_positive_int(max_words, "max_words")

        words = text.split()
        if len(words) <= max_words:
            return [text] if text else [""]

        # Step 1: Split by paragraphs preserving delimiters
        para_units = re.split(r"(?<=\n\n)", text)

        # Step 2: Subdivide any paragraph exceeding max_words by line boundaries
        line_units: list[str] = []
        for p_unit in para_units:
            if len(p_unit.split()) <= max_words:
                line_units.append(p_unit)
            else:
                l_units = re.split(r"(?<=\n)", p_unit)
                for l_unit in l_units:
                    if len(l_unit.split()) <= max_words:
                        line_units.append(l_unit)
                    else:
                        # Step 3: Subdivide line exceeding cap by character-offset word boundaries
                        w_units = cls._split_line_at_word_boundaries(l_unit, max_words)
                        line_units.extend(w_units)

        # Step 4: Group atomic units into chunks <= max_words
        chunks: list[str] = []
        current_chunk: list[str] = []
        current_word_count = 0

        for unit in line_units:
            unit_words = len(unit.split())
            if current_chunk and (current_word_count + unit_words > max_words):
                chunks.append("".join(current_chunk))
                current_chunk = [unit]
                current_word_count = unit_words
            else:
                current_chunk.append(unit)
                current_word_count += unit_words

        if current_chunk:
            chunks.append("".join(current_chunk))

        return chunks

    @classmethod
    def _split_line_at_word_boundaries(cls, line: str, max_words: int) -> list[str]:
        """Split a single line into character-preserving chunks at word boundaries."""
        matches = list(re.finditer(r"\S+", line))
        if len(matches) <= max_words:
            return [line]

        chunks: list[str] = []
        cur_start = 0
        idx = 0
        while idx < len(matches):
            take = min(max_words, len(matches) - idx)
            if idx + take < len(matches):
                next_word_start = matches[idx + take].start()
                chunks.append(line[cur_start:next_word_start])
                cur_start = next_word_start
            else:
                chunks.append(line[cur_start:])
            idx += take

        return chunks


class ConsolidationMode(Enum):
    """Execution mode for consolidating source documents."""

    CONSOLIDATE_ONLY = "consolidate_only"
    FILL_CAPACITY = "fill_capacity"
    FULL_SYNC = "full_sync"


class ConsolidationService:
    """Consolidates SourceDocument entities into ConsolidatedSource bundles.

    Enforces maximum word count limits per bundle without splitting document boundaries
    when possible, and splits single oversized documents across multiple bundles when necessary.
    """

    def __init__(self, default_max_words: int = 500_000) -> None:
        self.default_max_words = _validate_positive_int(default_max_words, "default_max_words")

    def consolidate(  # noqa: C901, PLR0912, PLR0913, PLR0915
        self,
        documents: Sequence[SourceDocument],
        notebook_name: str = "default",
        max_words: int | None = None,
        mode: ConsolidationMode = ConsolidationMode.FULL_SYNC,
        target_capacity: int = 50,
        lossless: bool = False,  # noqa: FBT001, FBT002
    ) -> list[ConsolidatedSource]:
        """Consolidate source documents into one or more ConsolidatedSource aggregate bundles.

        Args:
            documents: Sequence of SourceDocument items to consolidate.
            notebook_name: Target notebook name for naming bundles.
            max_words: Maximum word count cap per bundle. Defaults to self.default_max_words.
            mode: Consolidation execution mode (CONSOLIDATE_ONLY, FILL_CAPACITY, FULL_SYNC).
            target_capacity: Maximum number of raw sources to include when in FILL_CAPACITY mode.
            lossless: Whether to encode bundles with deterministic boundary framing.

        Returns:
            List of ConsolidatedSource aggregate objects.

        Raises:
            ConsolidationError: If max_words is <= 0.
        """
        cap = _validate_positive_int(
            max_words if max_words is not None else self.default_max_words,
            "max_words",
        )

        if not documents:
            return []

        target_docs = self._filter_documents_by_mode(documents, mode, target_capacity)
        if not target_docs:
            return []

        bundles: list[ConsolidatedSource] = []
        current_parts: list[tuple[str, str]] = []  # (doc_id, formatted_markdown_block)
        current_word_count = 0

        slug = self._slugify(notebook_name)

        def flush_bundle() -> None:
            nonlocal current_parts, current_word_count
            if not current_parts:
                return

            bundle_idx = len(bundles) + 1
            bundle_id = f"{slug}_bundle_{bundle_idx}"
            bundle_title = f"{notebook_name} - Bundle {bundle_idx}"
            bundle_content = "\n\n".join(chunk for _, chunk in current_parts)
            source_ids = tuple(dict.fromkeys(doc_id for doc_id, _ in current_parts))

            bundles.append(
                ConsolidatedSource(
                    id=bundle_id,
                    title=bundle_title,
                    content=bundle_content,
                    source_ids=source_ids,
                )
            )
            current_parts = []
            current_word_count = 0

        for doc in target_docs:
            if lossless:
                doc_words = len(doc.content.split())
                if doc_words > cap:
                    flush_bundle()
                    chunks = LosslessBundleCodec.split_preserving_text(doc.content, cap)
                    total_parts = len(chunks)
                    for chunk_idx, chunk_text in enumerate(chunks):
                        part_doc = SourceDocument(
                            id=doc.id,
                            title=doc.title,
                            content=chunk_text,
                            metadata=doc.metadata,
                            content_hash=doc.content_hash,
                            url=doc.url,
                            part_index=chunk_idx,
                        )
                        formatted_part = LosslessBundleCodec.pack_document(
                            part_doc,
                            part_index=chunk_idx,
                            total_parts=total_parts,
                        )
                        bundle_idx = len(bundles) + 1
                        bundle_id = f"{slug}_bundle_{bundle_idx}"
                        bundle_title = f"{notebook_name} - Bundle {bundle_idx}"
                        bundles.append(
                            ConsolidatedSource(
                                id=bundle_id,
                                title=bundle_title,
                                content=formatted_part,
                                source_ids=(doc.id,),
                            )
                        )
                else:
                    formatted_doc = LosslessBundleCodec.pack_document(
                        doc,
                        part_index=0,
                        total_parts=1,
                    )
                    packed_words = len(formatted_doc.split())
                    if current_parts and (current_word_count + packed_words > cap):
                        flush_bundle()
                    current_parts.append((doc.id, formatted_doc))
                    current_word_count += packed_words
            else:
                formatted_doc = self._format_doc_markdown(doc)
                doc_words = len(formatted_doc.split())

                if doc_words > cap:
                    # Flush any pending accumulated docs first
                    flush_bundle()
                    # Split oversized document into chunks
                    chunks = self._split_document_content(doc, cap)
                    for chunk_idx, chunk_text in enumerate(chunks, 1):
                        header = self._format_chunk_header(doc.title, chunk_idx)
                        formatted_chunk = f"{header}\n\n{chunk_text}"
                        bundle_idx = len(bundles) + 1
                        bundle_id = f"{slug}_bundle_{bundle_idx}"
                        bundle_title = f"{notebook_name} - Bundle {bundle_idx}"
                        bundles.append(
                            ConsolidatedSource(
                                id=bundle_id,
                                title=bundle_title,
                                content=formatted_chunk,
                                source_ids=(doc.id,),
                            )
                        )
                else:
                    if current_parts and (current_word_count + doc_words > cap):
                        flush_bundle()

                    current_parts.append((doc.id, formatted_doc))
                    current_word_count += doc_words

        flush_bundle()
        return bundles

    def uncompact(  # noqa: C901, PLR0912, PLR0915
        self,
        bundles: Sequence[ConsolidatedSource | str] | str,
    ) -> list[SourceDocument]:
        """Parse lossless bundle framing and restore original SourceDocuments verbatim.

        Guards against single str vs Sequence input and verifies content_hash integrity.
        Raises CompactionIntegrityError on any missing parts, corrupted syntax, or hash mismatch.
        """
        if isinstance(bundles, str):
            bundle_texts = [bundles] if bundles.strip() else []
        else:
            bundle_texts = [
                b.content if isinstance(b, ConsolidatedSource) else str(b) for b in bundles
            ]

        if not bundle_texts or all(not t.strip() for t in bundle_texts):
            return []

        parts_by_id: dict[str, list[dict[str, Any]]] = {}
        total_markers_found = 0

        for bundle_idx, text in enumerate(bundle_texts):
            pos = 0
            while pos < len(text):
                start_match = LosslessBundleCodec.START_MARKER_PATTERN.search(text, pos)
                if not start_match:
                    if LosslessBundleCodec.END_MARKER_PATTERN.search(text, pos):
                        msg = f"Orphaned end marker found in bundle {bundle_idx}"
                        raise CompactionIntegrityError(msg)
                    break

                if text[pos : start_match.start()].strip():
                    msg = (
                        f"Corrupted bundle: extraneous content outside markers in "
                        f"bundle {bundle_idx}"
                    )
                    raise CompactionIntegrityError(msg)

                s_id = html.unescape(start_match.group("id"))
                part_num = int(start_match.group("part"))
                total_parts = int(start_match.group("total"))
                expected_sha = start_match.group("sha")

                escaped_s_id = re.escape(start_match.group("id"))
                end_pat = re.compile(
                    rf'<!--\s*nb-source:end\s+id="{escaped_s_id}"\s+part="{part_num}"\s*-->'
                )
                end_match = end_pat.search(text, start_match.end())
                if not end_match:
                    msg = f"Truncated bundle: missing closing marker for id={s_id} part={part_num}"
                    raise CompactionIntegrityError(msg)

                intermediate_start = LosslessBundleCodec.START_MARKER_PATTERN.search(
                    text, start_match.end(), end_match.start()
                )
                if intermediate_start:
                    msg = f"Corrupted bundle: nested or overlapping markers for id={s_id}"
                    raise CompactionIntegrityError(msg)

                block_content = (
                    text[start_match.end() : end_match.start()]
                    .removeprefix("\r\n")
                    .removeprefix("\n")
                    .removesuffix("\r\n")
                    .removesuffix("\n")
                )

                fm_match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n\r?\n", block_content, re.DOTALL)
                if not fm_match:
                    msg = f"Missing or corrupted YAML frontmatter in block for id={s_id}"
                    raise CompactionIntegrityError(msg)

                fm_str = fm_match.group(1)
                try:
                    loaded = yaml.safe_load(fm_str)
                except Exception as exc:
                    msg = f"Failed to parse YAML frontmatter for id={s_id}: {exc}"
                    raise CompactionIntegrityError(msg) from exc

                if loaded is None:
                    frontmatter: dict[str, Any] = {}
                elif isinstance(loaded, dict):
                    frontmatter = loaded
                else:
                    msg = f"Frontmatter must be a mapping for id={s_id}"
                    raise CompactionIntegrityError(msg)

                raw_body = block_content[fm_match.end() :]

                part_index = _parse_int_field(
                    frontmatter.get("part_index", part_num - 1),
                    "part_index",
                    s_id,
                    default=part_num - 1,
                )
                doc_total_parts = _parse_int_field(
                    frontmatter.get("total_parts", total_parts),
                    "total_parts",
                    s_id,
                    default=total_parts,
                )
                doc_hash = str(frontmatter.get("content_hash") or expected_sha)

                if s_id not in parts_by_id:
                    parts_by_id[s_id] = []

                parts_by_id[s_id].append(
                    {
                        "source_id": s_id,
                        "part_index": part_index,
                        "total_parts": doc_total_parts,
                        "expected_sha": doc_hash,
                        "frontmatter": frontmatter,
                        "body": raw_body,
                    }
                )
                total_markers_found += 1
                pos = end_match.end()

            if text[pos:].strip():
                msg = f"Corrupted bundle: extraneous content after markers in bundle {bundle_idx}"
                raise CompactionIntegrityError(msg)

        if total_markers_found == 0:
            msg = "Corrupted bundle: no valid framing boundary markers found"
            raise CompactionIntegrityError(msg)

        restored_docs: list[SourceDocument] = []
        for s_id, parts in parts_by_id.items():
            sorted_parts = sorted(parts, key=lambda p: int(p["part_index"]))
            total_parts = sorted_parts[0]["total_parts"]
            expected_sha = sorted_parts[0]["expected_sha"]

            if any(p["total_parts"] != total_parts for p in sorted_parts):
                msg = f"Inconsistent total_parts across parts for document '{s_id}'"
                raise CompactionIntegrityError(msg)

            if len(sorted_parts) != total_parts:
                msg = (
                    f"Incomplete parts for document '{s_id}': "
                    f"expected {total_parts} parts, got {len(sorted_parts)}"
                )
                raise CompactionIntegrityError(msg)

            indices = [p["part_index"] for p in sorted_parts]
            if indices != list(range(total_parts)):
                msg = f"Non-contiguous part indices for document '{s_id}': {indices}"
                raise CompactionIntegrityError(msg)

            full_content = "".join(p["body"] for p in sorted_parts)
            actual_sha = ContentHash.from_payload(full_content).hash_value
            if actual_sha != expected_sha:
                msg = (
                    f"Content hash mismatch for document '{s_id}': "
                    f"expected {expected_sha}, got {actual_sha}"
                )
                raise CompactionIntegrityError(msg)

            fm = sorted_parts[0]["frontmatter"]
            raw_tags = fm.get("tags") or ()
            parsed_tags = (
                tuple(str(t) for t in raw_tags) if isinstance(raw_tags, list | tuple) else ()
            )
            raw_breadcrumbs = fm.get("breadcrumbs") or ()
            parsed_breadcrumbs = (
                tuple(str(b) for b in raw_breadcrumbs)
                if isinstance(raw_breadcrumbs, list | tuple)
                else ()
            )
            meta = ContextMetadata(
                source_url=str(fm.get("source_url") or fm.get("original_source_location") or ""),
                title=str(fm.get("title") or ""),
                author=str(fm.get("author") or ""),
                created_at=str(fm.get("created_at") or fm.get("original_timestamp") or ""),
                breadcrumbs=parsed_breadcrumbs,
                filename=str(fm.get("filename") or ""),
                content_type=str(fm.get("content_type") or fm.get("original_content_type") or ""),
                file_size=_parse_int_field(fm.get("file_size"), "file_size", s_id),
                sender=str(fm.get("sender") or ""),
                subject=str(fm.get("subject") or ""),
                date=str(fm.get("date") or ""),
                is_attachment=bool(fm.get("is_attachment", False)),
                is_cached=bool(fm.get("is_cached", False)),
                is_local=bool(fm.get("is_local", False)),
                scraped_at=str(fm.get("scraped_at") or fm.get("processed_timestamp") or ""),
                creation_date=str(fm.get("creation_date") or fm.get("original_timestamp") or ""),
                modification_date=str(fm.get("modification_date") or ""),
                resource_location=str(
                    fm.get("resource_location") or fm.get("original_source_location") or ""
                ),
                duration_seconds=_parse_int_field(
                    fm.get("duration_seconds"), "duration_seconds", s_id
                ),
                file_format=str(fm.get("file_format") or fm.get("original_content_type") or ""),
                origin_provider=str(fm.get("origin_provider") or ""),
                origin_uri=str(fm.get("origin_uri") or ""),
                tags=parsed_tags,
            )

            raw_title = fm.get("title")
            restored_doc = SourceDocument(
                id=s_id,
                title=str(raw_title) if raw_title is not None else s_id,
                content=full_content,
                metadata=meta,
                content_hash=ContentHash(hash_value=actual_sha),
                url=meta.source_url,
                part_index=0,
            )
            restored_docs.append(restored_doc)

        return restored_docs

    @classmethod
    def _filter_documents_by_mode(
        cls,
        documents: Sequence[SourceDocument],
        mode: ConsolidationMode,
        target_capacity: int,
    ) -> list[SourceDocument]:
        if mode == ConsolidationMode.CONSOLIDATE_ONLY:
            return [doc for doc in documents if cls._is_local_or_cached(doc)]
        if mode == ConsolidationMode.FILL_CAPACITY:
            if (
                isinstance(target_capacity, bool)
                or not isinstance(target_capacity, int)
                or target_capacity < 0
            ):
                msg = f"target_capacity must be non-negative, got {target_capacity}"
                raise ConsolidationError(msg)
            return list(documents)[:target_capacity]
        return list(documents)

    def process_documents(
        self,
        documents: Sequence[SourceDocument],
        notebook_name: str = "default",
        max_words: int | None = None,
        mode: ConsolidationMode = ConsolidationMode.FULL_SYNC,
        target_capacity: int = 50,
    ) -> list[ConsolidatedSource]:
        """Alias for consolidate to support process_documents terminology."""
        return self.consolidate(
            documents,
            notebook_name=notebook_name,
            max_words=max_words,
            mode=mode,
            target_capacity=target_capacity,
        )

    @staticmethod
    def _is_local_or_cached(doc: SourceDocument) -> bool:
        if doc.is_cached or doc.is_local:
            return True
        url = (doc.url or (doc.metadata.source_url if doc.metadata else "")).strip().lower()
        if not url:
            return True
        if url.startswith(("file://", "local://", "cache://")):
            return True
        return not url.startswith(("http://", "https://", "imap://", "email://", "ftp://"))

    @staticmethod
    def _format_doc_markdown(doc: SourceDocument) -> str:
        meta = doc.metadata
        yaml_lines = ["---"]
        doc_title = doc.title or (meta.title if meta else "")
        if doc_title:
            yaml_lines.append(f"title: {doc_title}")
        if meta:
            location = meta.resource_location or meta.source_url
            if location:
                yaml_lines.append(f"resource_location: {location}")
            if meta.scraped_at:
                yaml_lines.append(f"scraped_at: {meta.scraped_at}")
            if meta.creation_date:
                yaml_lines.append(f"creation_date: {meta.creation_date}")
            if meta.modification_date:
                yaml_lines.append(f"modification_date: {meta.modification_date}")
            if meta.author:
                yaml_lines.append(f"author: {meta.author}")
            if meta.file_format:
                yaml_lines.append(f"file_format: {meta.file_format}")
        yaml_lines.append("---\n")
        header = "\n".join(yaml_lines)
        return f"{header}\n# {doc.title}\n\n{doc.content}"

    @staticmethod
    def _format_chunk_header(title: str, chunk_idx: int) -> str:
        return f"# {title} (Part {chunk_idx})"

    @staticmethod
    def _slugify(text: str) -> str:
        cleaned = re.sub(r"[^\w\s-]", "", text.lower())
        slug = re.sub(r"[-\s]+", "_", cleaned).strip("_") or "notebook"
        title_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:6]
        return f"{slug}_{title_hash}"

    @staticmethod
    def _split_document_content(doc: SourceDocument, cap: int) -> list[str]:
        words = doc.content.split()
        if not words:
            return [""]

        # Calculate exact header word cost dynamically for chunks
        sample_header = ConsolidationService._format_chunk_header(doc.title, chunk_idx=100)
        header_word_cost = len(sample_header.split())
        effective_cap = max(1, cap - header_word_cost)

        chunks: list[str] = []
        for i in range(0, len(words), effective_cap):
            chunk_words = words[i : i + effective_cap]
            chunks.append(" ".join(chunk_words))
        return chunks
