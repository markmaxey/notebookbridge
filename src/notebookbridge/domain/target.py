"""TargetProvider domain protocol definition."""

from typing import Protocol, runtime_checkable

from notebookbridge.domain.models import SourceDocument


@runtime_checkable
class TargetProvider(Protocol):
    """Abstract interface for notebook target backends."""

    def target_name(self) -> str:
        """Return the unique backend identifier (e.g., 'notebooklm')."""
        ...

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure a notebook with the given title exists and return its remote ID."""
        ...

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a source document to the target notebook and return remote doc ID."""
        ...

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebooks on the target provider."""
        ...
