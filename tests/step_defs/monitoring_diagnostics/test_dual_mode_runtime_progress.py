from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../../features/monitoring_diagnostics/dual_mode_runtime_progress.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.populate_mock_candidate_sources(3)
    context["app"] = app


@when(parsers.parse("an ingestion task is executed with {count:d} selected candidate sources"))
def when_execute_ingestion(context: dict[str, Any], count: int) -> None:  # noqa: ARG001
    app: NotebookBridgeUniversalApp = context["app"]
    app.execute_ingestion_job_async()


@then("the job progress should reach 100 percent")
def then_check_progress_100(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_job_progress() == 100


@then(parsers.parse('the stage status label should display "{expected_status}"'))
def then_check_stage_label(context: dict[str, Any], expected_status: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_stage_status_label() == expected_status


@given(parsers.parse('a NotebookBridgeUniversalApp instance in "{mode}" mode'))
def given_app_mode(context: dict[str, Any], mode: str) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.set_runtime_mode(mode)
    context["app"] = app


@when(parsers.parse('the user switches runtime mode to "{mode}" with endpoint "{endpoint}"'))
def when_switch_mode(context: dict[str, Any], mode: str, endpoint: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.set_runtime_mode(mode, endpoint=endpoint)


@then(parsers.parse('the active runtime mode should be "{expected_mode}"'))
def then_check_active_mode(context: dict[str, Any], expected_mode: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_runtime_mode() == expected_mode


@then(parsers.parse('the active server endpoint should be "{expected_endpoint}"'))
def then_check_active_endpoint(context: dict[str, Any], expected_endpoint: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_server_endpoint() == expected_endpoint
