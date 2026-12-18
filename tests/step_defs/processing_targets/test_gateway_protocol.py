"""BDD step definitions for NotebookLMGateway protocol definition."""

from typing import Any

from pytest_bdd import given, scenarios, then

from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway

scenarios("../../features/processing_targets/gateway_protocol.feature")


class DummyGateway:
    """Mock gateway implementation for protocol compliance checking."""

    def authenticate() -> None:
        pass

    def create_notebook(self, name: str) -> str:
        _ = name
        return "notebook_123"

    def select_notebook(self, name: str) -> str:
        _ = name
        return "notebook_123"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        _ = (notebook_id, document)
        return "remote_src_456"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = (notebook_id, remote_source_id)
        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        _ = (notebook_id, remote_source_id)
        return {
            "id": remote_source_id,
            "title": "Mock Source",
            "kind": "text",
            "extractable": "true",
            "content": "Mock Content",
        }


@given("a mock gateway class implementing NotebookLMGateway", target_fixture="context")
def given_mock_gateway_class() -> dict[str, Any]:
    return {"gateway": DummyGateway()}


@then("it should satisfy the NotebookLMGateway runtime protocol check")
def then_satisfy_protocol(context: dict[str, Any]) -> None:
    gateway = context["gateway"]
    assert isinstance(gateway, NotebookLMGateway)
