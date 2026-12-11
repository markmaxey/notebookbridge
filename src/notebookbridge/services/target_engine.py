"""TargetProvider registry and auto-creation target engine service."""

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.target import TargetProvider


class TargetProviderRegistry:
    """Registry and engine service for managing multi-target notebook distribution providers."""

    def __init__(self) -> None:
        self._providers: dict[str, TargetProvider] = {}

    def register(self, provider: TargetProvider) -> None:
        """Register a TargetProvider instance under its target_name."""
        self._providers[provider.target_name()] = provider

    def get(self, name: str) -> TargetProvider:
        """Retrieve a registered TargetProvider by name or raise KeyError."""
        if name not in self._providers:
            raise KeyError(name)
        return self._providers[name]

    def auto_create_and_upload(
        self, target_name: str, notebook_title: str, document: SourceDocument
    ) -> tuple[str, str]:
        """Ensure notebook exists on target provider and upload document.

        Returns:
            Tuple of (remote_notebook_id, remote_document_id).
        """
        provider = self.get(target_name)
        notebook_id = provider.ensure_notebook_exists(notebook_title)
        remote_doc_id = provider.upload_document(notebook_id, document)
        return notebook_id, remote_doc_id
