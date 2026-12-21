"""BDD step definitions for Iteration 3 GUI backend controller bug fixes."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.bookmark_wizard import BookmarkImporter
from notebookbridge.gui.desktop_installer import DesktopInstallerGenerator
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.targets import ObsidianTargetProvider
from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.hardened_event_hub import HardenedEventHub

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE = "../../features/core_domain/iter3_gui_backend_controllers.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(_FEATURE, "Pipeline document collection skips HTTP URLs and invalid paths safely")
def test_collect_documents_skips_urls_and_invalid_paths() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "Remote ingest rejects malformed or non-dict JSON 200 responses")
def test_post_remote_ingest_rejects_bad_json() -> None:
    """Scenario wrapper."""


@scenario(
    _FEATURE,
    "Remote event forwarding ignores bad JSON and deduplicates rewritten progress events",
)
def test_forward_remote_events_hardening() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "ObsidianTargetProvider upload_document blocks path traversal")
def test_obsidian_upload_blocks_traversal() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "DesktopInstallerGenerator sanitizes desktop shortcut newlines")
def test_desktop_shortcut_sanitizes_newlines() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "DesktopInstallerGenerator escapes XML special characters in WiX spec")
def test_wix_spec_escapes_xml() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "Diagnostic GUI export blocks path traversal in output_name")
def test_diagnostics_export_blocks_traversal() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "HelpLinker falls back to HTTPS URL when target markdown file is missing")
def test_help_linker_missing_file_fallback() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "BookmarkImporter falls back to root key when Chrome JSON root name is null")
def test_bookmark_importer_null_root_name() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "WebDashboard ingest_job publishes pipeline_error for unexpected exceptions")
def test_web_dashboard_ingest_publishes_error_on_runtime_error() -> None:
    """Scenario wrapper."""


@scenario(_FEATURE, "PipelineCoordinator brackets IPv6 host in dashboard_url")
def test_pipeline_dashboard_url_brackets_ipv6() -> None:
    """Scenario wrapper."""


# --- Scenario 1: _collect_documents ---


@given("a workspace state with a long HTTP URL source and a null-byte local path source")
def given_ws_with_bad_paths(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path / "state", downloads_dir=tmp_path / "downloads")
    long_url = "https://example.com/" + ("a" * 400)
    state.candidate_sources = [
        {"id": "url_1", "title": "Long URL", "path_or_url": long_url, "selected": True},
        {"id": "bad_1", "title": "Null Path", "path_or_url": "bad\x00path.txt", "selected": True},
    ]
    ctx["state"] = state


@when("PipelineCoordinator collects candidate documents")
def when_collect_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = PipelineCoordinator._collect_documents(ctx["state"])  # noqa: SLF001


@then("both sources are collected safely without filesystem errors")
def then_both_docs_collected(ctx: dict[str, Any]) -> None:
    docs: list[SourceDocument] = ctx["docs"]
    assert len(docs) == 2
    assert {d.id for d in docs} == {"url_1", "bad_1"}
    assert docs[0].metadata is not None
    assert docs[0].metadata.is_local is False


# --- Scenario 2: _post_remote_ingest ---


@given("a remote ingest endpoint returning HTTP 200 with invalid JSON")
def given_remote_bad_json(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = "http://localhost:8999"


@when("PipelineCoordinator posts a remote ingest request")
def when_post_remote_ingest(ctx: dict[str, Any]) -> None:
    bad_json_resp = httpx.Response(200, text="<html>not json</html>")
    list_json_resp = httpx.Response(200, json=["unexpected", "list"])
    with (
        patch("notebookbridge.gui.pipeline.httpx.post", return_value=bad_json_resp),
        pytest.raises(ValidationError, match="invalid JSON") as exc_invalid,
    ):
        PipelineCoordinator._post_remote_ingest(ctx["endpoint"], {})  # noqa: SLF001
    with (
        patch("notebookbridge.gui.pipeline.httpx.post", return_value=list_json_resp),
        pytest.raises(ValidationError, match="unexpected JSON type") as exc_type,
    ):
        PipelineCoordinator._post_remote_ingest(ctx["endpoint"], {})  # noqa: SLF001
    ctx["exc_invalid"] = exc_invalid.value
    ctx["exc_type"] = exc_type.value


@then("a ValidationError is raised for invalid JSON")
def then_invalid_json_error(ctx: dict[str, Any]) -> None:
    assert "invalid JSON" in str(ctx["exc_invalid"])


@then("a non-dict JSON 200 response also raises a ValidationError")
def then_non_dict_json_error(ctx: dict[str, Any]) -> None:
    assert "unexpected JSON type" in str(ctx["exc_type"])


# --- Scenario 3: _forward_remote_events ---


@given("a remote events endpoint returning malformed JSON")
def given_remote_events_bad_json(ctx: dict[str, Any]) -> None:
    ctx["coord"] = PipelineCoordinator(event_hub=HardenedEventHub())


@when("PipelineCoordinator forwards remote events")
def when_forward_remote_events(ctx: dict[str, Any]) -> None:
    coord: PipelineCoordinator = ctx["coord"]
    bad_resp = httpx.Response(200, text="{broken json")
    with patch("notebookbridge.gui.pipeline.httpx.get", return_value=bad_resp):
        coord._forward_remote_events("http://localhost:8999", min_progress=75)  # noqa: SLF001

    dup_payload = [
        {
            "event_type": "pipeline_progress",
            "timestamp": "2026-12-21T00:00:00+00:00",
            "payload": {"progress": 50, "stage": "Working"},
        },
        {
            "event_type": "pipeline_progress",
            "timestamp": "2026-12-21T00:00:00+00:00",
            "payload": {"progress": 50, "stage": "Working"},
        },
    ]
    dup_resp = httpx.Response(200, json=dup_payload)
    with patch("notebookbridge.gui.pipeline.httpx.get", return_value=dup_resp):
        coord._forward_remote_events("http://localhost:8999", min_progress=75)  # noqa: SLF001


@then("no exception is raised")
def then_no_exc_raised(ctx: dict[str, Any]) -> None:
    assert ctx["coord"] is not None


@then("duplicate pipeline_progress events in the same batch are forwarded only once")
def then_dup_events_deduped(ctx: dict[str, Any]) -> None:
    coord: PipelineCoordinator = ctx["coord"]
    events = coord.event_hub.get_recent_events(limit=10)
    rewritten = [e for e in events if e.event_type == "remote_pipeline_stage"]
    assert len(rewritten) == 1


# --- Scenario 4: ObsidianTargetProvider.upload_document ---


@given("an ObsidianTargetProvider rooted at a temporary vault directory")
def given_obsidian_provider(ctx: dict[str, Any], tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    ctx["vault"] = vault
    ctx["outside"] = tmp_path / "outside"
    ctx["provider"] = ObsidianTargetProvider(vault_dir=vault)


@when("upload_document is called with a traversing or absolute notebook identifier")
def when_upload_traversing(ctx: dict[str, Any]) -> None:
    provider: ObsidianTargetProvider = ctx["provider"]
    doc = SourceDocument(id="d1", title="Note", content="Body")
    with pytest.raises(ValidationError, match="Path traversal") as exc_rel:
        provider.upload_document("../outside", doc)
    with pytest.raises(ValidationError, match="Path traversal") as exc_abs:
        provider.upload_document(str(ctx["outside"].resolve()), doc)
    ctx["exc_rel"] = exc_rel.value
    ctx["exc_abs"] = exc_abs.value


@then("a ValidationError is raised and no file is written outside the vault")
def then_no_file_outside_vault(ctx: dict[str, Any]) -> None:
    assert "Path traversal" in str(ctx["exc_rel"])
    assert "Path traversal" in str(ctx["exc_abs"])
    assert not ctx["outside"].exists()


# --- Scenario 5: DesktopInstallerGenerator.generate_desktop_shortcut ---


@given("desktop shortcut fields containing embedded CR and LF characters")
def given_dirty_shortcut_fields(ctx: dict[str, Any]) -> None:
    ctx["gen"] = DesktopInstallerGenerator()


@when("generate_desktop_shortcut is called")
def when_generate_shortcut(ctx: dict[str, Any]) -> None:
    gen: DesktopInstallerGenerator = ctx["gen"]
    ctx["desktop"] = gen.generate_desktop_shortcut(
        app_name="MyApp\nExec=/bin/sh -c id",
        comment="Line1\r\nHidden=true",
    )


@then("no injected desktop entry key line is produced")
def then_no_injected_key(ctx: dict[str, Any]) -> None:
    lines = ctx["desktop"].splitlines()
    assert not any(line.startswith("Hidden=") for line in lines)
    assert sum(1 for line in lines if line.startswith("Exec=")) == 1


# --- Scenario 6: DesktopInstallerGenerator.generate_wix_msi_spec ---


@given("WiX MSI fields containing ampersands and quotes")
def given_wix_special_chars(ctx: dict[str, Any]) -> None:
    ctx["gen"] = DesktopInstallerGenerator()


@when("generate_wix_msi_spec is called")
def when_generate_wix(ctx: dict[str, Any]) -> None:
    gen: DesktopInstallerGenerator = ctx["gen"]
    ctx["wix_xml"] = gen.generate_wix_msi_spec(
        app_name='R&D "Notes" <App>',
        manufacturer="Alice & Bob",
    )


@then("the resulting WiX specification parses as well-formed XML")
def then_wix_is_valid_xml(ctx: dict[str, Any]) -> None:
    root = ET.fromstring(ctx["wix_xml"])  # noqa: S314
    product = root.find("{http://schemas.microsoft.com/wix/2006/wi}Product")
    assert product is not None
    assert product.attrib["Name"] == 'R&D "Notes" <App>'
    assert product.attrib["Manufacturer"] == "Alice & Bob"


# --- Scenario 7: export_diagnostics_gui_action ---


@given("a destination directory for diagnostic export")
def given_diag_dest(ctx: dict[str, Any], tmp_path: Path) -> None:
    dest = tmp_path / "diag_out"
    dest.mkdir()
    ctx["dest"] = dest
    ctx["escape"] = tmp_path / "escape.zip"


@when("export_diagnostics_gui_action is called with a traversing or absolute output_name")
def when_diag_traversal(ctx: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="escapes destination") as exc_rel:
        export_diagnostics_gui_action(ctx["dest"], output_name="../escape.zip")
    with pytest.raises(ValidationError, match="escapes destination") as exc_abs:
        export_diagnostics_gui_action(ctx["dest"], output_name=str(ctx["escape"].resolve()))
    ctx["exc_rel"] = exc_rel.value
    ctx["exc_abs"] = exc_abs.value


@then("a ValidationError is raised")
def then_diag_validation_error(ctx: dict[str, Any]) -> None:
    assert "escapes destination" in str(ctx["exc_rel"])
    assert "escapes destination" in str(ctx["exc_abs"])
    assert not ctx["escape"].exists()


# --- Scenario 8: HelpLinker.get_documentation_url ---


@given("a HelpLinker whose docs directory exists but lacks the requested markdown file")
def given_help_linker_empty_docs(ctx: dict[str, Any], tmp_path: Path) -> None:
    empty_docs = tmp_path / "docs"
    empty_docs.mkdir()
    ctx["linker"] = HelpLinker(docs_dir=empty_docs)


@when("get_documentation_url is called for that topic")
def when_get_doc_url(ctx: dict[str, Any]) -> None:
    ctx["url"] = ctx["linker"].get_documentation_url(HelpTopic.SETUP_GATED_AUTH)


@then("an HTTPS GitHub fallback URL is returned")
def then_https_fallback(ctx: dict[str, Any]) -> None:
    assert ctx["url"].startswith("https://github.com/")
    assert "USER_GUIDE.md#gated-auth" in ctx["url"]


# --- Scenario 9: BookmarkImporter.parse_json_bookmarks ---


@given("a Chrome JSON bookmark payload whose root name is null")
def given_chrome_null_root_name(ctx: dict[str, Any]) -> None:
    ctx["payload"] = json.dumps(
        {
            "roots": {
                "bookmark_bar": {
                    "type": "folder",
                    "name": None,
                    "children": [
                        {"type": "url", "name": "Example", "url": "https://example.com"},
                    ],
                }
            }
        }
    )


@when("parse_json_bookmarks is called")
def when_parse_json_bookmarks(ctx: dict[str, Any]) -> None:
    ctx["bookmarks"] = BookmarkImporter().parse_json_bookmarks(ctx["payload"])


@then("the parsed bookmark uses the root key as its folder name")
def then_root_key_used(ctx: dict[str, Any]) -> None:
    assert len(ctx["bookmarks"]) == 1
    assert ctx["bookmarks"][0]["folder"] == "bookmark_bar"


# --- Scenario 10: WebDashboard ingest_job ---


@given("a WebDashboard whose job_executor raises RuntimeError")
def given_dashboard_raising_runtime(ctx: dict[str, Any]) -> None:
    hub = HardenedEventHub()

    def _boom(_req: Any) -> dict[str, Any]:
        msg = "boom disk full"
        raise RuntimeError(msg)

    dashboard = WebDashboard(event_hub=hub, job_executor=_boom)
    ctx["hub"] = hub
    ctx["client"] = TestClient(dashboard.app, raise_server_exceptions=False)


@when("POST /api/v1/jobs/ingest is invoked")
def when_post_ingest_job(ctx: dict[str, Any]) -> None:
    ctx["response"] = ctx["client"].post(
        "/api/v1/jobs/ingest",
        json={"target_backend": "obsidian", "documents": []},
    )


@then("the error propagates and a pipeline_error event is published to EventHub")
def then_pipeline_error_published(ctx: dict[str, Any]) -> None:
    assert ctx["response"].status_code == 500
    events = ctx["hub"].get_recent_events(limit=10)
    errors = [e for e in events if e.event_type == "pipeline_error"]
    assert len(errors) == 1
    assert "boom disk full" in errors[0].payload["error"]


# --- Scenario 11: PipelineCoordinator IPv6 dashboard_url ---


@given('a mocked uvicorn dashboard server bound to IPv6 loopback "::1"')
def given_mocked_ipv6_server(ctx: dict[str, Any]) -> None:
    sock = MagicMock()
    sock.getsockname.return_value = ("::1", 45678, 0, 0)
    raw_server = MagicMock()
    raw_server.sockets = [sock]
    fake_server = MagicMock()
    fake_server.started = True
    fake_server.servers = [raw_server]
    fake_server.run.return_value = None
    ctx["fake_server"] = fake_server
    ctx["coord"] = PipelineCoordinator()


@when("PipelineCoordinator starts the dashboard server")
def when_start_ipv6_dashboard(ctx: dict[str, Any]) -> None:
    with patch(
        "notebookbridge.gui.pipeline.create_dashboard_server",
        return_value=ctx["fake_server"],
    ):
        ctx["url"] = ctx["coord"].start_dashboard_server(host="::1", port=0)
    ctx["coord"].stop_dashboard_server()


@then("the returned dashboard_url brackets the IPv6 host")
def then_ipv6_bracketed(ctx: dict[str, Any]) -> None:
    assert ctx["url"] == "http://[::1]:45678"
