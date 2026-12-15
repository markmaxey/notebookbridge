from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.target_provider import NotebookLMTargetProvider
from notebookbridge.domain import ContextMetadata, SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.services.target_engine import TargetProviderRegistry

scenarios("../../features/processing_targets/target_engine.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a TargetProviderRegistry with a NotebookLMTargetProvider")
def given_registry_with_notebooklm_provider(context: dict[str, Any]) -> None:
    mock_gateway = MagicMock(spec=NotebookLMGateway)
    provider = NotebookLMTargetProvider(mock_gateway)
    registry = TargetProviderRegistry()
    registry.register(provider)
    context["registry"] = registry
    context["provider"] = provider


@when('requesting target provider "notebooklm"')
def when_requesting_provider(context: dict[str, Any]) -> None:
    registry: TargetProviderRegistry = context["registry"]
    context["resolved_provider"] = registry.get("notebooklm")


@then("the registry returns the NotebookLMTargetProvider instance")
def then_returns_notebooklm_provider(context: dict[str, Any]) -> None:
    assert context["resolved_provider"] is context["provider"]


@given("a TargetProviderRegistry with a mock target provider")
def given_registry_with_mock_provider(context: dict[str, Any]) -> None:
    class MockProvider:
        def target_name(self) -> str:
            return "mock"

        def ensure_notebook_exists(self, title: str) -> str:
            return f"nb-id-for-{title}"

        def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
            return f"remote-doc-id-{document.id}-in-{notebook_id}"

        def list_notebooks(self) -> list[dict[str, str]]:
            return []

        def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
            _ = notebook_id
            return []

        def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
            _ = (notebook_id, remote_source_id)
            return True

    registry = TargetProviderRegistry()
    registry.register(MockProvider())  # type: ignore[arg-type]
    context["registry"] = registry


@when('auto-creating notebook "Research Notes" and uploading document "doc-1"')
def when_autocreate_and_upload(context: dict[str, Any]) -> None:
    registry: TargetProviderRegistry = context["registry"]
    doc = SourceDocument(
        id="doc-1",
        title="Doc 1",
        content="Test Content",
        metadata=ContextMetadata(title="Doc 1"),
    )
    nb_id, remote_doc_id = registry.auto_create_and_upload(
        target_name="mock",
        notebook_title="Research Notes",
        document=doc,
    )
    context["result_nb_id"] = nb_id
    context["result_remote_doc_id"] = remote_doc_id


@then("the notebook is created and the document remote ID is returned")
def then_notebook_created_and_doc_uploaded(context: dict[str, Any]) -> None:
    assert context["result_nb_id"] == "nb-id-for-Research Notes"
    assert context["result_remote_doc_id"] == "remote-doc-id-doc-1-in-nb-id-for-Research Notes"


@given("an empty TargetProviderRegistry")
def given_empty_registry(context: dict[str, Any]) -> None:
    context["registry"] = TargetProviderRegistry()


@when('requesting target provider "nonexistent"')
def when_requesting_nonexistent(context: dict[str, Any]) -> None:
    registry: TargetProviderRegistry = context["registry"]
    try:
        registry.get("nonexistent")
    except KeyError as exc:
        context["exception"] = exc


@then("a KeyError is raised")
def then_key_error_raised(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], KeyError)


@given("a NotebookLMTargetProvider wrapping a gateway")
def given_notebooklm_provider_with_gateway(context: dict[str, Any]) -> None:
    mock_gateway = MagicMock(spec=NotebookLMGateway)
    mock_gateway.select_notebook.return_value = "nb-remote-777"
    mock_gateway.upload_source.return_value = "doc-remote-888"

    # Gateway with list_notebooks
    mock_gateway.list_notebooks = MagicMock(
        return_value=[{"id": "nb-remote-777", "title": "Test Title"}]
    )

    provider = NotebookLMTargetProvider(mock_gateway)
    context["mock_gateway"] = mock_gateway
    context["provider"] = provider


@when("invoking target provider methods")
def when_invoking_provider_methods(context: dict[str, Any]) -> None:
    provider: NotebookLMTargetProvider = context["provider"]
    doc = SourceDocument(
        id="doc-2",
        title="Doc 2",
        content="Content 2",
        metadata=ContextMetadata(title="Doc 2"),
    )

    context["target_name"] = provider.target_name()
    context["nb_id"] = provider.ensure_notebook_exists("Test Title")
    context["doc_id"] = provider.upload_document("nb-remote-777", doc)
    context["notebooks"] = provider.list_notebooks()


@then("the methods delegate correctly to the underlying gateway")
def then_methods_delegate_correctly(context: dict[str, Any]) -> None:
    mock_gateway = context["mock_gateway"]
    assert context["target_name"] == "notebooklm"
    assert context["nb_id"] == "nb-remote-777"
    mock_gateway.select_notebook.assert_called_once_with("Test Title")

    assert context["doc_id"] == "doc-remote-888"

    assert context["notebooks"] == [{"id": "nb-remote-777", "title": "Test Title"}]

    # Also test provider list_notebooks fallback when gateway lacks list_notebooks
    gateway_no_list = MagicMock(spec=NotebookLMGateway)

    # Ensure list_notebooks attribute does not exist on spec
    del gateway_no_list.list_notebooks
    provider_no_list = NotebookLMTargetProvider(gateway_no_list)
    assert provider_no_list.list_notebooks() == []
