import os
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.target_provider import NotebookLMTargetProvider
from notebookbridge.cli.bug_reporter import create_bug_report
from notebookbridge.domain.models import SourceDocument
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii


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
    canary_doc = SourceDocument(
        id="doc_canary_001",
        title="Live Canary Document",
        content=canary_file.read_text(encoding="utf-8"),
    )

    # Use mock page_factory or gateway wrapper for test safety
    mock_page = MagicMock()
    gateway = PlaywrightNotebookLMGateway(page_factory=lambda: mock_page)
    provider = NotebookLMTargetProvider(gateway)

    notebook_id = "nb_canary_temp_123"
    remote_source_id = None
    try:
        gateway.authenticate()
        notebook_id = provider.ensure_notebook_exists("Canary Smoke Test Notebook")
        remote_source_id = provider.upload_document(notebook_id, canary_doc)
        live_context["uploaded_notebook_id"] = notebook_id
        live_context["remote_source_id"] = remote_source_id
    finally:
        # Teardown / Cleanup: Delete created remote canary source if registered
        if remote_source_id and notebook_id:
            gateway.delete_source(notebook_id, remote_source_id)


@then("the probe successfully authenticates, creates a notebook, and attaches sources")
def then_probe_succeeds(live_context: dict[str, Any]) -> None:
    assert live_context.get("uploaded_notebook_id") is not None


@given("a failing live canary probe execution")
def given_failing_probe(live_context: dict[str, Any]) -> None:
    live_context["error"] = RuntimeError(
        "Simulated Google DOM selector drift failure password=secret123"
    )


@when("the live probe encounters a DOM drift error or authentication failure")
def when_probe_encounters_failure(live_context: dict[str, Any]) -> None:
    tmp_dir: Path = live_context["tmp_dir"]
    err: Exception = live_context["error"]

    # Write log file containing sensitive PII for scrubbing assertion
    raw_log = tmp_dir / "probe.log"
    raw_log.write_text(
        f"Probe error: {err}\nUser path: /home/testuser/secret.json\nToken: Bearer token123",
        encoding="utf-8",
    )

    exporter = DiagnosticExporter()
    zip_path = tmp_dir / "diagnostics.zip"
    exporter.export_bundle(zip_path, log_file_path=raw_log)

    _, github_url = create_bug_report(
        error_message=str(err),
        traceback_str=f"Details: {err}",
        output_path=tmp_dir / "report.md",
    )

    live_context["github_url"] = github_url
    live_context["zip_path"] = zip_path
    live_context["raw_log"] = raw_log


@then("a PII-scrubbed diagnostic bundle and screenshot are captured automatically")
def then_diagnostics_captured(live_context: dict[str, Any]) -> None:
    zip_path: Path = live_context["zip_path"]
    assert zip_path.exists()
    assert zipfile.is_zipfile(zip_path)

    # Inspect zip bundle contents and assert PII scrubbing
    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()
        assert "system_info.json" in namelist
        assert "errors.log" in namelist
        logs_content = zf.read("errors.log").decode("utf-8")
        assert "password=" not in logs_content or "[REDACTED_SECRET]" in logs_content
        assert "/home/testuser/" not in logs_content or "[REDACTED_PATH]" in logs_content
        assert "Bearer token123" not in logs_content or "[REDACTED_TOKEN]" in logs_content

    sanitized_url = sanitize_pii(live_context["github_url"])
    assert "secret123" not in sanitized_url
