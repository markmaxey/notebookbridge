"""BDD step definitions for PlaywrightNotebookLMGateway feature."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.domain.models import SourceDocument

scenarios("../features/11_playwright_gateway.feature")


@given(
    "a PlaywrightNotebookLMGateway initialized with a mock browser context",
    target_fixture="context",
)
def given_playwright_gateway(tmp_path: Path) -> dict[str, Any]:
    mock_page = MagicMock()
    mock_page.goto.return_value = None
    mock_page.title.return_value = "NotebookLM"

    # Mock elements for notebook selection, upload, and deletion
    mock_page.locator.return_value.count.return_value = 1
    mock_page.locator.return_value.get_attribute.return_value = "nb_123_id"

    user_data_dir = tmp_path / "mock_pwb"

    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=user_data_dir,
        headless=True,
        page_factory=lambda: mock_page,
    )
    return {"gateway": gateway, "mock_page": mock_page, "result": None}


@when('selecting notebook titled "Kingdom Investing"')
def when_select_notebook(context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    context["result"] = gateway.select_notebook("Kingdom Investing")


@when('uploading a SourceDocument titled "Test Research Paper" to notebook "nb_123"')
def when_upload_source(context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    doc = SourceDocument(id="doc_101", title="Test Research Paper", content="Sample content text")
    context["result"] = gateway.upload_source("nb_123", doc)


@when('requesting deletion of remote source "src_999" from notebook "nb_123"')
def when_delete_source(context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    context["result"] = gateway.delete_source("nb_123", "src_999")


@then("the gateway should return a valid remote notebook identifier")
def then_valid_notebook_id(context: dict[str, Any]) -> None:
    result = context["result"]
    assert result is not None
    assert isinstance(result, str)
    assert len(result) > 0


@then("the gateway should return a valid remote source identifier")
def then_valid_source_id(context: dict[str, Any]) -> None:
    result = context["result"]
    assert result is not None
    assert isinstance(result, str)
    assert len(result) > 0


@then("the gateway should confirm successful deletion")
def then_confirm_deletion(context: dict[str, Any]) -> None:
    assert context["result"] is True
