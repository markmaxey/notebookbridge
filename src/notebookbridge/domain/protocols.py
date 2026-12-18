"""Pure domain protocols defining abstract interfaces for infrastructure gateways."""

from typing import Protocol, runtime_checkable

from notebookbridge.domain.models import SourceDocument


@runtime_checkable
class NotebookLMGateway(Protocol):
    """Abstract protocol defining Playwright or external API gateway operations for NotebookLM."""

    def authenticate(self) -> bool | None:
        """Authenticate or verify existing active session credentials with Google NotebookLM."""
        ...

    def create_notebook(self, name: str) -> str:
        """Create a new notebook with the given name on NotebookLM.

        Args:
            name: Target notebook title/name.

        Returns:
            The remote notebook ID assigned by NotebookLM.
        """
        ...

    def select_notebook(self, name: str) -> str:
        """Select an existing notebook topic or create a new notebook by name.

        Args:
            name: Target notebook title/name.

        Returns:
            The remote notebook ID assigned by NotebookLM.
        """
        ...

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a SourceDocument to the designated remote notebook.

        Args:
            notebook_id: Target remote notebook ID.
            document: SourceDocument entity to upload.

        Returns:
            The remote source ID assigned to the uploaded document.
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

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebooks on NotebookLM.

        Returns:
            List of dictionaries representing notebooks (e.g. {"id", "title", "source_count"}).
        """
        ...

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List remote sources for the specified notebook.

        Args:
            notebook_id: Target remote notebook ID.

        Returns:
            List of dictionaries representing sources (e.g.
            {"id", "title", "kind", "extractable", "content"}).
        """
        ...

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        """Fetch remote source content and metadata for a source in a notebook.

        Args:
            notebook_id: Target remote notebook ID.
            remote_source_id: Remote source document ID.

        Returns:
            Dictionary containing {"id", "title", "kind", "extractable", "content"}
            plus optional "source_url", "author", "remote_updated_at".
        """
        ...


@runtime_checkable
class SummarizationGatewayProtocol(Protocol):
    """Protocol for gateways capable of generating change summaries."""

    def summarize_changes(
        self,
        notebook_id: str,
        delta_documents: list[SourceDocument],
        *,
        prompt: str = "",
    ) -> str:
        """Generate a concise change summary for the provided delta documents."""
        ...
