"""NotebookLM target provider adapter implementation."""

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.domain.target import TargetProvider


class NotebookLMTargetProvider(TargetProvider):
    """TargetProvider implementation wrapping NotebookLMGateway for Google NotebookLM."""

    def __init__(self, gateway: NotebookLMGateway) -> None:
        self.gateway = gateway

    def target_name(self) -> str:
        """Return the target backend identifier."""
        return "notebooklm"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure notebook with title exists on Google NotebookLM and return remote ID."""
        return self.gateway.select_notebook(title)

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload source document to designated Google NotebookLM notebook."""
        return self.gateway.upload_source(notebook_id, document)

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebooks on Google NotebookLM if supported by gateway."""
        list_fn = getattr(self.gateway, "list_notebooks", None)
        if callable(list_fn):
            res: list[dict[str, str]] = list_fn()
            return res
        return []
