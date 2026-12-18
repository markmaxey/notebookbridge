from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain import SourceDocument, TargetProvider

scenarios("../../features/processing_targets/target_provider_domain.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a mock target provider class implementing TargetProvider")
def given_mock_target_provider(context: dict[str, Any]) -> None:
    class MockTargetProvider:
        def target_name(self) -> str:
            return "mock"

        def ensure_notebook_exists(self, title: str) -> str:
            _ = title
            return "nb-123"

        def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
            _ = (notebook_id, document)
            return "doc-remote-123"

        def list_notebooks(self) -> list[dict[str, str]]:
            return [{"id": "nb-123", "title": "Mock Notebook"}]

        def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
            _ = notebook_id
            return []

        def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
            _ = (notebook_id, remote_source_id)
            return True

        def pull_sources(self, destination_id: str) -> list[SourceDocument]:
            _ = destination_id
            return []

    context["provider_instance"] = MockTargetProvider()


@when("checking runtime protocol compliance")
def when_checking_compliance(context: dict[str, Any]) -> None:
    instance = context["provider_instance"]
    context["is_compliant"] = isinstance(instance, TargetProvider)


@then("it is identified as a valid TargetProvider")
def then_valid_target_provider(context: dict[str, Any]) -> None:
    assert context["is_compliant"] is True
