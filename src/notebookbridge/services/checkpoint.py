"""Checkpoint and batch recovery service for NotebookLM document ingestion."""

from collections.abc import Callable, Sequence
from typing import Any

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.state import StateRepository, normalize_source_id_key
from notebookbridge.services.resilience import ResilientExecutionEngine


class CheckpointService:
    """Manages batch ingestion execution, updating state checkpoints atomically per document."""

    def __init__(
        self,
        repo: StateRepository,
        execution_engine: ResilientExecutionEngine | None = None,
    ) -> None:
        self.repo = repo
        self.execution_engine = execution_engine

    def process_batch(
        self,
        items: Sequence[SourceDocument],
        sync_fn: Callable[[SourceDocument], str],
        *,
        stop_on_error: bool = True,
    ) -> dict[str, Any]:
        """Process a batch of source documents, skipping already-synced items.

        Args:
            items: Sequence of SourceDocument entities to process.
            sync_fn: Callable returning assigned NotebookLM remote ID.
            stop_on_error: Whether to stop processing remaining items on error.

        Returns:
            Dictionary containing batch statistics and recorded errors.
        """
        state = self.repo.load()

        success_count = 0
        skipped_count = 0
        error_count = 0
        errors: list[dict[str, str]] = []

        for doc in items:
            c_hash = doc.content_hash or ""
            if state.is_synced(doc.id, c_hash):
                skipped_count += 1
                continue

            entry_key = normalize_source_id_key(doc.id)
            registered = False
            had_previous = entry_key in state.entries
            previous_entry = state.entries.get(entry_key)
            try:
                if self.execution_engine is not None:
                    notebooklm_id = self.execution_engine.execute(lambda d=doc: sync_fn(d))
                else:
                    notebooklm_id = sync_fn(doc)

                state.register_source(
                    source_id=doc.id,
                    content_hash=c_hash,
                    notebooklm_id=notebooklm_id,
                )
                registered = True
                self.repo.save(state)
                success_count += 1
            except Exception as exc:  # noqa: BLE001
                if registered:
                    if had_previous and previous_entry is not None:
                        state.entries[entry_key] = previous_entry
                    else:
                        state.entries.pop(entry_key, None)
                error_count += 1
                errors.append({"source_id": doc.id, "error": str(exc)})
                if stop_on_error:
                    break

        return {
            "processed_count": len(items),
            "success_count": success_count,
            "skipped_count": skipped_count,
            "error_count": error_count,
            "errors": errors,
        }
