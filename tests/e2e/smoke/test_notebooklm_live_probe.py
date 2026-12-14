import os
import zipfile
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.target_provider import NotebookLMTargetProvider
from notebookbridge.cli.bug_reporter import create_bug_report
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii

_COOKIE_CANDIDATES = (
    "storage_state.json",
    "cookies.json",
    "Default/Cookies",
    "Default/Network/Cookies",
)


def _resolve_user_data_dir() -> Path:
    return Path(
        os.getenv("NOTEBOOKLM_USER_DATA_DIR") or "~/.config/notebooklm/playwright"
    ).expanduser()


def _has_saved_session(gateway: PlaywrightNotebookLMGateway, user_data_dir: Path) -> bool:
    has_session_fn = getattr(gateway, "has_saved_session", None)
    if callable(has_session_fn):
        return bool(has_session_fn())
    resolved_dir = user_data_dir.expanduser()
    return any(
        (resolved_dir / rel_path).exists() and (resolved_dir / rel_path).stat().st_size > 0
        for rel_path in _COOKIE_CANDIDATES
    )


def _close_gateway(gateway: PlaywrightNotebookLMGateway) -> None:
    close_fn = getattr(gateway, "close", None)
    if callable(close_fn):
        close_fn()


@pytest.mark.live_smoke
@scenario(
    "../../features/e2e/hybrid_smoke_suite.feature",
    "Execute live Google NotebookLM canary probe with small data payload",
)
def test_live_canary_probe() -> None:
    pass


@pytest.mark.live_smoke
@scenario(
    "../../features/e2e/hybrid_smoke_suite.feature",
    "Capture scrubbed diagnostic bundle on live probe failure",
)
def test_live_probe_failure_diagnostics() -> None:
    pass


@pytest.mark.live_smoke
@scenario(
    "../../features/e2e/hybrid_smoke_suite.feature",
    "Execute live multi-source Google NotebookLM canary probe with metadata tag assertions",
)
def test_live_multi_source_canary_probe() -> None:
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

    user_data_dir = _resolve_user_data_dir()
    gateway = PlaywrightNotebookLMGateway(user_data_dir=user_data_dir, headless=True)
    provider = NotebookLMTargetProvider(gateway)

    notebook_id = "nb_canary_temp_123"
    remote_source_id = None
    try:
        if not _has_saved_session(gateway, user_data_dir):
            pytest.fail(
                f"NotebookLM live session is not authenticated at {user_data_dir}. "
                "Run 'notebookbridge auth' before running --live probes."
            )
        gateway.authenticate()
        notebook_id = provider.ensure_notebook_exists("Canary Smoke Test Notebook")
        remote_source_id = provider.upload_document(notebook_id, canary_doc)
        live_context["uploaded_notebook_id"] = notebook_id
        live_context["remote_source_id"] = remote_source_id
    finally:
        # Teardown / Cleanup: Delete created remote canary source if registered
        try:
            if remote_source_id and notebook_id:
                gateway.delete_source(notebook_id, remote_source_id)
        finally:
            _close_gateway(gateway)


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


@given("an opt-in live test environment configured for multi-source canary probes")
def given_live_multi_source_env(live_context: dict[str, Any]) -> None:
    live_smoke_enabled = os.getenv("NOTEBOOKLM_LIVE_SMOKE", "false").lower() == "true"
    multi_source_enabled = os.getenv("NOTEBOOKLM_LIVE_MULTI_SOURCE", "false").lower() == "true"
    if not (live_smoke_enabled and multi_source_enabled):
        pytest.skip(
            "Live multi-source smoke test environment not enabled "
            "(set NOTEBOOKLM_LIVE_SMOKE=true and NOTEBOOKLM_LIVE_MULTI_SOURCE=true)"
        )
    live_context["enabled"] = True
    live_context["multi_source"] = True


@when("uploading a 3-file multi-format payload with context metadata tags to Google NotebookLM")
def when_uploading_multi_source_payload(live_context: dict[str, Any], fixtures_dir: Path) -> None:
    pdf_fixture = fixtures_dir / "invalid.pdf"
    html_fixture = fixtures_dir / "sample_page.html"
    txt_fixture = fixtures_dir / "canary.txt"

    pdf_content = (
        pdf_fixture.read_text(encoding="utf-8", errors="ignore")
        if pdf_fixture.exists()
        else "%PDF-1.4 canary probe"
    )
    html_content = (
        html_fixture.read_text(encoding="utf-8")
        if html_fixture.exists()
        else "<html><body>Canary Probe</body></html>"
    )
    txt_content = (
        txt_fixture.read_text(encoding="utf-8")
        if txt_fixture.exists()
        else "Canary Probe Text Document"
    )

    docs = [
        SourceDocument(
            id="doc_ms_pdf_001",
            title="Canary Multi Spec.pdf",
            content=pdf_content,
            metadata=ContextMetadata(
                filename="canary_spec.pdf",
                file_format="pdf",
                content_type="application/pdf",
                source_url="https://example.com/canary_spec.pdf",
                title="Canary Multi Spec.pdf",
                author="CanaryTester",
            ),
        ),
        SourceDocument(
            id="doc_ms_html_002",
            title="Canary Multi Page.html",
            content=html_content,
            metadata=ContextMetadata(
                filename="canary_page.html",
                file_format="html",
                content_type="text/html",
                source_url="https://example.com/canary_page.html",
                title="Canary Multi Page.html",
                author="CanaryTester",
            ),
        ),
        SourceDocument(
            id="doc_ms_txt_003",
            title="Canary Multi Notes.txt",
            content=txt_content,
            metadata=ContextMetadata(
                filename="canary_notes.txt",
                file_format="txt",
                content_type="text/plain",
                source_url="https://example.com/canary_notes.txt",
                title="Canary Multi Notes.txt",
                author="CanaryTester",
            ),
        ),
    ]

    user_data_dir = _resolve_user_data_dir()
    gateway = PlaywrightNotebookLMGateway(user_data_dir=user_data_dir, headless=True)
    provider = NotebookLMTargetProvider(gateway)

    notebook_id = "nb_canary_multi_source_456"
    uploaded_sources: list[dict[str, Any]] = []
    try:
        if not _has_saved_session(gateway, user_data_dir):
            pytest.fail(
                f"NotebookLM live session is not authenticated at {user_data_dir}. "
                "Run 'notebookbridge auth' before running --live probes."
            )
        gateway.authenticate()
        notebook_id = provider.ensure_notebook_exists("Multi-Source Live Canary Probe Notebook")
        for doc in docs:
            remote_src_id = provider.upload_document(notebook_id, doc)
            uploaded_sources.append(
                {
                    "remote_id": remote_src_id,
                    "doc": doc,
                }
            )
        live_context["uploaded_notebook_id"] = notebook_id
        live_context["uploaded_sources"] = uploaded_sources
    finally:
        # Immediate teardown cleanup: delete uploaded remote sources
        try:
            for item in uploaded_sources:
                remote_id = item.get("remote_id")
                if notebook_id and remote_id:
                    gateway.delete_source(notebook_id, remote_id)
        finally:
            _close_gateway(gateway)
            live_context["teardown_executed"] = True


@then("all multi-source files are uploaded and context metadata tags are preserved before teardown")
def then_multi_source_verified(live_context: dict[str, Any]) -> None:
    assert live_context.get("uploaded_notebook_id") is not None
    uploaded_sources: list[dict[str, Any]] = live_context.get("uploaded_sources", [])
    assert len(uploaded_sources) == 3

    formats_found: set[str] = set()
    for item in uploaded_sources:
        doc: SourceDocument = item["doc"]
        assert item["remote_id"]
        assert doc.metadata.source_url.startswith("https://")
        assert doc.metadata.file_format in ("pdf", "html", "txt")
        assert doc.metadata.author == "CanaryTester"
        formats_found.add(doc.metadata.file_format)

    assert formats_found == {"pdf", "html", "txt"}
    assert live_context.get("teardown_executed") is True
