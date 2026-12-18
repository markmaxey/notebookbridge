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

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List available sources in a notebook on the target provider.

        Args:
            notebook_id: Target remote notebook ID.

        Returns:
            List of dictionaries representing sources (e.g.
            {"id", "title", "kind", "extractable", "content"}).
        """
        ...

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a remote source document from a notebook.

        Args:
            notebook_id: Target remote notebook ID.
            remote_source_id: Remote source document ID to delete.

        Returns:
            True if deletion succeeded, False otherwise.
        """
        ...

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        """Pull extractable sources from the destination as SourceDocument instances.

        Args:
            destination_id: Target remote notebook ID, workspace slug, collection, or folder.

        Returns:
            List of extracted or uncompacted SourceDocument instances.
        """
        ...
