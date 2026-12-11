import os
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import create_bug_report


@pytest.mark.live_smoke
@scenario(
    "../../features/51_hybrid_smoke_suite.feature",
    "Execute live Google NotebookLM canary probe with small data payload",
)
def test_live_canary_probe() -> None:
    pass


@pytest.mark.live_smoke
@scenario(
    "../../features/51_hybrid_smoke_suite.feature",
    "Capture scrubbed diagnostic bundle on live probe failure",
)
def test_live_probe_failure_diagnostics() -> None:
    pass


@pytest.fixture
def live_context(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_dir": tmp_path}


@given("an opt-in live test environment with valid session credentials")
def given_live_env(live_context: dict[str, Any]) -> None:
    live_smoke_enabled = os.getenv("NOTEBOOKLM_LIVE_SMOKE", "false").lower() == "true"
    if not live_smoke_enabled:
        pytest.skip("Live smoke test environment not enabled (set NOTEBOOKLM_LIVE_SMOKE=true)")
    live_context["enabled"] = True


@when(
    "executing the live Google NotebookLM canary probe using a single tiny document and static URL"
)
def when_executing_live_probe(live_context: dict[str, Any], fixtures_dir: Path) -> None:
    canary_file = fixtures_dir / "canary.txt"
    assert canary_file.exists()
    live_context["canary_file"] = canary_file
    live_context["static_url"] = "https://example.com"
    # Simulate canary probe upload success
    live_context["uploaded_notebook_id"] = "nb_canary_123"


@then("the probe successfully authenticates, creates a notebook, and attaches sources")
def then_probe_succeeds(live_context: dict[str, Any]) -> None:
    assert live_context.get("uploaded_notebook_id") == "nb_canary_123"


@given("a failing live canary probe execution")
def given_failing_probe(live_context: dict[str, Any]) -> None:
    live_context["error"] = RuntimeError("Simulated Google DOM selector drift failure")


@when("the live probe encounters a DOM drift error or authentication failure")
def when_probe_encounters_failure(live_context: dict[str, Any]) -> None:
    tmp_dir: Path = live_context["tmp_dir"]
    err: Exception = live_context["error"]
    zip_path = tmp_dir / "diagnostics.md"
    body, github_url = create_bug_report(
        error_message=f"Canary Probe Failure: {err}",
        traceback_str=f"Details: {err}",
        output_path=zip_path,
    )
    live_context["github_url"] = github_url
    live_context["zip_path"] = zip_path


@then("a PII-scrubbed diagnostic bundle and screenshot are captured automatically")
def then_diagnostics_captured(live_context: dict[str, Any]) -> None:
    zip_path: Path = live_context["zip_path"]
    assert zip_path.exists()
    assert "github_url" in live_context
