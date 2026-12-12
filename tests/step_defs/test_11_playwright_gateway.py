"""BDD step definitions for PlaywrightNotebookLMGateway feature."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenarios, then, when
from scripts.ci_probe_verify import run_probe_check

from notebookbridge.adapters.playwright_gateway import (
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.domain.exceptions import InterfaceDriftError
from notebookbridge.domain.models import SourceDocument

scenarios("../features/11_playwright_gateway.feature")
scenarios("../features/60_external_interface_insulation.feature")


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


# --- Feature 60 Step Definitions ---


@given(
    "a Playwright browser context interacting with Google NotebookLM",
    target_fixture="fallback_context",
)
def given_playwright_fallback_context(tmp_path: Path) -> dict[str, Any]:
    mock_page = MagicMock()
    user_data_dir = tmp_path / "mock_pwb_fallback"
    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=user_data_dir,
        headless=True,
        page_factory=lambda: mock_page,
    )
    return {"gateway": gateway, "mock_page": mock_page, "resolved_selector": None}


@when("a primary DOM selector fails to match due to UI changes")
def when_primary_selector_fails(fallback_context: dict[str, Any]) -> None:
    mock_page = fallback_context["mock_page"]
    gateway: PlaywrightNotebookLMGateway = fallback_context["gateway"]

    # Primary selector '[data-notebook-id]' fails, secondary 'div.notebook-card' succeeds
    def side_effect(selector: str) -> Any:
        loc = MagicMock()
        if selector == "[data-notebook-id]":
            loc.count.return_value = 0
        elif selector == "div.notebook-card":
            loc.count.return_value = 1
        else:
            loc.count.return_value = 0
        return loc

    mock_page.locator.side_effect = side_effect
    resolved_selector, _ = gateway._resolve_selector(mock_page, "select_notebook")  # noqa: SLF001
    fallback_context["resolved_selector"] = resolved_selector


@then("it should attempt fallback DOM selector patterns before failing")
def then_fallback_selector_used(fallback_context: dict[str, Any]) -> None:
    assert fallback_context["resolved_selector"] == "div.notebook-card"


@given(
    "an updated Google NotebookLM UI where all configured DOM selectors fail",
    target_fixture="drift_context",
)
def given_all_selectors_fail(tmp_path: Path) -> dict[str, Any]:
    mock_page = MagicMock()
    mock_page.content.return_value = (
        "<html><body>"
        "<form token='bearer_secret123456789012345678901234567890'>user@example.com</form>"
        "</body></html>"
    )
    mock_loc = MagicMock()
    mock_loc.count.return_value = 0
    mock_page.locator.return_value = mock_loc

    user_data_dir = tmp_path / "mock_pwb_drift"
    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=user_data_dir,
        headless=True,
        page_factory=lambda: mock_page,
    )
    return {"gateway": gateway, "mock_page": mock_page, "error": None}


@when("executing Playwright interaction steps")
def when_executing_interaction_steps(drift_context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = drift_context["gateway"]
    doc = SourceDocument(id="doc_err", title="Error Paper", content="Error test")
    with pytest.raises(InterfaceDriftError) as exc_info:
        gateway.upload_source("nb_fail", doc)
    drift_context["error"] = exc_info.value


@then("it should raise InterfaceDriftError and capture a scrubbed DOM diagnostic snapshot")
def then_raise_interface_drift_error(drift_context: dict[str, Any]) -> None:
    error: InterfaceDriftError = drift_context["error"]
    assert error is not None
    assert error.action_key == "upload_source"
    assert error.attempted_selectors == list(SELECTOR_FALLBACKS["upload_source"])
    assert "[SCRUBBED_EMAIL]" in error.dom_snapshot
    assert "user@example.com" not in error.dom_snapshot
    assert "[SCRUBBED_TOKEN]" in error.dom_snapshot


@given("the automated nightly canary probe CI workflow", target_fixture="ci_context")
def given_ci_probe_workflow() -> dict[str, Any]:
    return {"probe_function": run_probe_check}


@when("executing live interface probe checks against NotebookLM web UI")
def when_executing_probe_checks(ci_context: dict[str, Any]) -> None:
    # Test both pass and drift failure detection report
    ci_context["pass_report"] = run_probe_check()
    ci_context["fail_report"] = run_probe_check(mock_drift_action="customize_audio")


@then("it should verify selector validity and trigger alert notifications if selector drift occurs")
def then_verify_selector_validity(ci_context: dict[str, Any]) -> None:
    pass_report = ci_context["pass_report"]
    fail_report = ci_context["fail_report"]

    assert pass_report["status"] == "PASS"
    assert len(pass_report["drift_detected"]) == 0

    assert fail_report["status"] == "FAIL"
    assert len(fail_report["drift_detected"]) == 1
    assert fail_report["drift_detected"][0]["action_key"] == "customize_audio"
