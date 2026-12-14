"""Deduplication service for detecting duplicate sources before sync."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from notebookbridge.domain.watchlist import SourceChangeStatus

if TYPE_CHECKING:
    from notebookbridge.domain.models import SourceDocument
    from notebookbridge.domain.state import IngestionState


class DeduplicationService:
    """Service to detect duplicate payload hashes and canonical URLs across runs."""

    def compute_hash(self, content: str) -> str:
        """Computes SHA-256 hash of document content string."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def classify_source_change(
        self, source: SourceDocument, state: IngestionState
    ) -> SourceChangeStatus:
        """Classify document change status against recorded ingestion state."""
        target_hash = self.compute_hash(source.content)

        doc_url = getattr(source, "url", None) or (
            source.metadata.source_url if source.metadata else None
        )

        has_url_match = False
        for recorded_source in state.sources.values():
            rec_hash = getattr(recorded_source, "payload_hash", None) or (
                str(recorded_source.content_hash)
                if getattr(recorded_source, "content_hash", None)
                else None
            )
            if rec_hash == target_hash:
                return SourceChangeStatus.UNCHANGED

            rec_url = getattr(recorded_source, "url", None)
            if doc_url and rec_url and doc_url == rec_url:
                has_url_match = True

        if has_url_match:
            return SourceChangeStatus.MODIFIED

        return SourceChangeStatus.NEW

    def is_duplicate(
        self,
        source: SourceDocument,
        state: IngestionState,
        *,
        allow_url_update: bool = False,
    ) -> bool:
        """Returns True if the source payload or URL matches an existing state record."""
        status = self.classify_source_change(source, state)
        if allow_url_update:
            return status == SourceChangeStatus.UNCHANGED
        return status in {SourceChangeStatus.UNCHANGED, SourceChangeStatus.MODIFIED}
