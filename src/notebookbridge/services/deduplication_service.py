"""Deduplication service for detecting duplicate sources before sync."""

import hashlib

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.state import IngestionState


class DeduplicationService:
    """Service to detect duplicate payload hashes and canonical URLs across runs."""

    def compute_hash(self, content: str) -> str:
        """Computes SHA-256 hash of document content string."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def is_duplicate(self, source: SourceDocument, state: IngestionState) -> bool:
        """Returns True if the source payload or URL matches an existing state record."""
        target_hash = self.compute_hash(source.content)

        # Check payload hash match in existing state
        for recorded_source in state.sources.values():
            rec_hash = getattr(recorded_source, "payload_hash", None) or (
                str(recorded_source.content_hash)
                if getattr(recorded_source, "content_hash", None)
                else None
            )
            if rec_hash == target_hash:
                return True
            rec_url = getattr(recorded_source, "url", None)
            doc_url = getattr(source, "url", None) or (
                source.metadata.source_url if source.metadata else None
            )
            if doc_url and rec_url and doc_url == rec_url:
                return True

        return False
