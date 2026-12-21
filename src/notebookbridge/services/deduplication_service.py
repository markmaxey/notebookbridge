"""Deduplication service for detecting duplicate sources before sync."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from notebookbridge.domain.models import (
    ContentHash,
    is_periodic_report,
    parse_document_version,
)
from notebookbridge.domain.state import StateEntry, normalize_source_id_key
from notebookbridge.domain.watchlist import SourceChangeStatus

if TYPE_CHECKING:
    from collections.abc import Iterable

    from notebookbridge.domain.models import DocumentVersionInfo, SourceDocument
    from notebookbridge.domain.state import IngestionState


@dataclass(frozen=True)
class DeduplicationResult:
    """Detailed result of deduplication and change-classification analysis."""

    status: SourceChangeStatus
    superseded_entry: StateEntry | None = None
    doc_family: str = ""
    logical_hash: ContentHash | None = None


def _is_entry_hash_match(entry: StateEntry, logical_hash: ContentHash, raw_hash: str) -> bool:
    entry_log_hash = getattr(entry, "logical_hash", None)
    if entry_log_hash is not None and (
        entry_log_hash == logical_hash or str(entry_log_hash) == str(logical_hash)
    ):
        return True

    entry_c_hash = getattr(entry, "content_hash", None)
    if entry_c_hash is not None and (str(entry_c_hash) in (raw_hash, str(logical_hash))):
        return True

    return getattr(entry, "payload_hash", None) == raw_hash


def _find_scoped_identity_result(
    entries: Iterable[StateEntry],
    norm_id: str,
    doc_url: str,
    source_content: str,
    logical_hash: ContentHash,
) -> DeduplicationResult | None:
    raw_hash = hashlib.sha256(source_content.encode("utf-8")).hexdigest()
    for entry in entries:
        entry_norm_id = normalize_source_id_key(entry.source_id)
        entry_url = (getattr(entry, "url", None) or "").strip()

        id_match = bool(norm_id and entry_norm_id and norm_id == entry_norm_id)
        url_match = bool(doc_url and entry_url and doc_url == entry_url)

        if id_match or url_match:
            is_match = _is_entry_hash_match(entry, logical_hash, raw_hash)
            status = SourceChangeStatus.UNCHANGED if is_match else SourceChangeStatus.MODIFIED
            return DeduplicationResult(
                status=status,
                superseded_entry=None,
                doc_family="",
                logical_hash=logical_hash,
            )
    return None


def _find_version_family_result(
    entries: Iterable[StateEntry],
    new_info: DocumentVersionInfo,
    logical_hash: ContentHash,
) -> DeduplicationResult | None:
    matching_entries: list[tuple[StateEntry, DocumentVersionInfo]] = []
    for entry in entries:
        if is_periodic_report(entry.source_id) or (entry.url and is_periodic_report(entry.url)):
            continue
        entry_info = parse_document_version(entry.source_id)
        if entry_info is None and entry.url:
            entry_info = parse_document_version(entry.url)
        if entry_info is not None and entry_info.doc_family == new_info.doc_family:
            matching_entries.append((entry, entry_info))

    if not matching_entries:
        return None

    matching_entries.sort(key=lambda item: item[1].version_key, reverse=True)
    highest_entry, highest_info = matching_entries[0]
    if new_info.version_key > highest_info.version_key:
        return DeduplicationResult(
            status=SourceChangeStatus.VERSION_UPGRADE,
            superseded_entry=highest_entry,
            doc_family=new_info.doc_family,
            logical_hash=logical_hash,
        )
    if new_info.version_key < highest_info.version_key:
        return DeduplicationResult(
            status=SourceChangeStatus.SUPERSEDED_OLDER,
            superseded_entry=highest_entry,
            doc_family=new_info.doc_family,
            logical_hash=logical_hash,
        )
    return None


class DeduplicationService:
    """Service to detect duplicate payload hashes and canonical URLs across runs."""

    def compute_hash(self, content: str) -> str:
        """Computes SHA-256 hash of document content string."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def classify_change_detailed(
        self, source: SourceDocument, state: IngestionState
    ) -> DeduplicationResult:
        """Classify document change status with detailed version lineage inspection."""
        logical_hash = ContentHash.from_logical_payload(source.content)
        norm_id = normalize_source_id_key(source.id or source.source_id)
        doc_url = (
            getattr(source, "url", None)
            or (source.metadata.source_url if source.metadata else None)
            or ""
        ).strip()

        entries = state.entries.values() if hasattr(state, "entries") else state.sources.values()

        # 1. Scoped identity match: matching normalized source_id OR non-empty URL
        identity_result = _find_scoped_identity_result(
            entries, norm_id, doc_url, source.content, logical_hash
        )
        if identity_result is not None:
            return identity_result

        # 2. Version family check across non-periodic documents
        new_info = parse_document_version(source.title or source.id) or parse_document_version(
            source.id or source.source_id
        )
        if new_info is not None:
            ver_result = _find_version_family_result(entries, new_info, logical_hash)
            if ver_result is not None:
                return ver_result

        # 3. Default to NEW
        return DeduplicationResult(
            status=SourceChangeStatus.NEW,
            superseded_entry=None,
            doc_family=new_info.doc_family if new_info else "",
            logical_hash=logical_hash,
        )

    def classify_source_change(
        self, source: SourceDocument, state: IngestionState
    ) -> SourceChangeStatus:
        """Classify document change status against recorded ingestion state."""
        return self.classify_change_detailed(source, state).status

    def is_duplicate(
        self,
        source: SourceDocument,
        state: IngestionState,
        *,
        allow_url_update: bool = False,
    ) -> bool:
        """Returns True if the source payload or URL matches an existing state record."""
        result = self.classify_change_detailed(source, state)
        status = result.status
        if allow_url_update:
            return status in {
                SourceChangeStatus.UNCHANGED,
                SourceChangeStatus.SUPERSEDED_OLDER,
            }
        if status in {
            SourceChangeStatus.UNCHANGED,
            SourceChangeStatus.MODIFIED,
            SourceChangeStatus.SUPERSEDED_OLDER,
        }:
            return True

        # Legacy fallback when allow_url_update=False:
        # check if any recorded source matches payload hash
        target_hash = self.compute_hash(source.content)
        entries = state.entries.values() if hasattr(state, "entries") else state.sources.values()
        for recorded_source in entries:
            rec_hash = getattr(recorded_source, "payload_hash", None) or (
                str(recorded_source.content_hash)
                if getattr(recorded_source, "content_hash", None)
                else None
            )
            if rec_hash == target_hash:
                return True

        return False
