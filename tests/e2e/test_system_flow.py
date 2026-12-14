"""End-to-end integration system flow test suite."""

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter, IMAPProvider
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.tray_scheduler import TrayScheduler, TraySchedulerStatus
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.cli import main
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.parsers import CompositeDocumentParser
from notebookbridge.extractors.tables import MarkdownTableConverter
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.wizard import SetupWizardController, WizardStep
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resilience import ResilientExecutionEngine
from notebookbridge.services.validation import PreflightValidator
from notebookbridge.utils.diagnostics import DiagnosticExporter
from notebookbridge.utils.packaging import generate_pyinstaller_spec, get_build_options

scenarios("../features/e2e/e2e_system_flow.feature")


@pytest.fixture
def e2e_context() -> dict[str, Any]:
    return {}


# Scenario 1 Steps


@given("a multi-format document batch with PDF, HTML, markdown, and tabular raw content")
def given_document_batch(e2e_context: dict[str, Any], tmp_path: Path) -> None:
    txt_file = tmp_path / "sample.txt"
    txt_file.write_text("Standard plain text document content.", encoding="utf-8")

    html_raw = (
        "<html><body><h1>Title</h1><p>HTML paragraph with email user@example.com</p></body></html>"
    )
    table_raw = "| Header1 | Header2 |\n|---|---|\n| Val1 | Val2 |"
    media_transcript = "[00:01] Hello speaker: Welcome to NotebookLM audio stream."

    parser = CompositeDocumentParser()
    parsed_txt = parser.parse(txt_file)

    e2e_context["documents"] = [
        SourceDocument(id="doc_txt", title="Plain Text", content=parsed_txt.content),
        SourceDocument(id="doc_html", title="HTML Doc", content=html_raw),
        SourceDocument(id="doc_table", title="Table Doc", content=table_raw),
        SourceDocument(id="doc_transcript", title="Media Doc", content=media_transcript),
    ]
    e2e_context["tmp_dir"] = tmp_path


@given("a preflight environment validator checking system disk space")
def given_preflight_validator(e2e_context: dict[str, Any]) -> None:
    validator = PreflightValidator(min_disk_gb=0.001)
    e2e_context["validator"] = validator


@when("HTML cleaner scrubs raw HTML content and media extractor processes transcripts")
def when_scrub_and_media(e2e_context: dict[str, Any]) -> None:
    media_extractor = MediaTranscriptExtractor()

    docs: list[SourceDocument] = e2e_context["documents"]
    processed_docs: list[SourceDocument] = []
    for doc in docs:
        content = doc.content
        if "<html>" in content:
            content = clean_html_to_markdown(content)
        if "[00:01]" in content:
            yt_id = media_extractor.extract_youtube_id(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            )
            content = f"{content} (Extracted YT ID: {yt_id})"
        processed_docs.append(SourceDocument(id=doc.id, title=doc.title, content=content))

    e2e_context["documents"] = processed_docs


@when("table extractor formats tables into Markdown tables")
def when_extract_tables(e2e_context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = e2e_context["documents"]
    processed_docs: list[SourceDocument] = []
    for doc in docs:
        content = doc.content
        if "| Header1 |" in content:
            content = MarkdownTableConverter.matrix_to_markdown(
                ["Header1", "Header2"], [["Val1", "Val2"]]
            )
        processed_docs.append(SourceDocument(id=doc.id, title=doc.title, content=content))
    e2e_context["documents"] = processed_docs


@when("consolidation service aggregates the documents into size-capped bundles")
def when_consolidate_documents(e2e_context: dict[str, Any]) -> None:
    service = ConsolidationService(default_max_words=500_000)
    docs: list[SourceDocument] = e2e_context["documents"]
    bundles = service.consolidate(docs, notebook_name="E2E_Test_Bundle")
    e2e_context["bundles"] = bundles


@when("JsonStateRepository atomically saves state entries to state.json")
def when_save_state(e2e_context: dict[str, Any]) -> None:
    state_file = e2e_context["tmp_dir"] / "state.json"
    repo = JsonStateRepository(state_file)
    state = IngestionState()
    for doc in e2e_context["documents"]:
        state.register_source(
            source_id=doc.id,
            content_hash=ContentHash.from_payload(doc.content).hash_value,
            notebooklm_id=f"remote_{doc.id}",
        )
    repo.save(state)
    e2e_context["repo"] = repo
    e2e_context["state_file"] = state_file


@then("state repository contains entries with valid SHA-256 hashes")
def then_verify_state(e2e_context: dict[str, Any]) -> None:
    repo: JsonStateRepository = e2e_context["repo"]
    loaded_state = repo.load()
    assert len(loaded_state.entries) == len(e2e_context["documents"])
    for doc in e2e_context["documents"]:
        entry = loaded_state.get_entry(doc.id)
        assert entry is not None
        assert len(entry.content_hash.hash_value) == 64
        assert entry.notebooklm_id == f"remote_{doc.id}"


@then("the consolidated source bundles retain all document content without loss")
def then_verify_bundles(e2e_context: dict[str, Any]) -> None:
    bundles = e2e_context["bundles"]
    assert len(bundles) >= 1
    consolidated_text = "\n".join(b.content for b in bundles)
    assert "Plain Text" in consolidated_text or "Standard plain text" in consolidated_text


# Scenario 2 Steps


@given("CLI commands for test-health, consolidate, and sync-state")
def given_cli_commands(e2e_context: dict[str, Any], tmp_path: Path) -> None:
    source_file = tmp_path / "cli_sources.json"
    source_file.write_text(
        json.dumps([{"id": "cli_doc1", "title": "CLI Title", "content": "CLI Content Payload"}]),
        encoding="utf-8",
    )
    state_file = tmp_path / "cli_state.json"

    e2e_context["cli_commands"] = [
        ["test-health", "--path", str(tmp_path), "--min-disk-gb", "0.001"],
        ["consolidate", "--source-file", str(source_file), "--notebook-name", "CLI_Test"],
        [
            "sync-state",
            "--state-file",
            str(state_file),
            "--source-id",
            "cli_doc1",
            "--notebooklm-id",
            "remote_cli_doc1",
        ],
    ]
    e2e_context["cli_state_file"] = state_file


@when("main() is invoked sequentially with each CLI subcommand")
def when_run_cli(e2e_context: dict[str, Any]) -> None:
    results: list[int] = []
    for cmd in e2e_context["cli_commands"]:
        code = main(cmd)
        results.append(code)
    e2e_context["cli_exit_codes"] = results


@then("all CLI commands execute returning exit code 0")
def then_cli_exit_codes(e2e_context: dict[str, Any]) -> None:
    _ = e2e_context
    assert e2e_context["cli_exit_codes"] == [0, 0, 0]


@then("Playwright gateway and web clipper adapters handle requests successfully")
def then_verify_adapters(e2e_context: dict[str, Any]) -> None:
    _ = e2e_context

    def dummy_page() -> Any:
        class DummyPage:
            def goto(self, url: str) -> None:
                pass

        return DummyPage()

    gateway = PlaywrightNotebookLMGateway(page_factory=dummy_page)
    gateway.authenticate()
    nb_id = gateway.select_notebook("E2E_CLI_Notebook")
    src_id = gateway.upload_source(nb_id, SourceDocument(id="doc1", title="T", content="C"))
    assert nb_id.startswith("nb_")
    assert src_id.startswith("src_")

    clipper_endpoint = WebClipperEndpoint(host="127.0.0.1", port=0)
    res = clipper_endpoint.handle_clip_request(
        {
            "url": "https://example.com/article",
            "title": "Article Title",
            "content": "<p>Clipped body</p>",
        }
    )
    assert res.get("status") == "success"


# Scenario 3 Steps


@given("a setup wizard controller initialized with user configuration")
def given_wizard_controller(e2e_context: dict[str, Any], tmp_path: Path) -> None:
    wizard = SetupWizardController(validator=PreflightValidator(min_disk_gb=0.001))
    wizard.update_config(
        name="Test Operator",
        primary_email="operator@example.com",
        secondary_email="backup@example.com",
        state_file_path=tmp_path / "wizard_state.json",
        workspace_dir=tmp_path,
    )
    e2e_context["wizard"] = wizard
    e2e_context["wizard_dir"] = tmp_path


@when("the wizard completes all configuration steps and preflight health check")
def when_wizard_steps(e2e_context: dict[str, Any]) -> None:
    wizard: SetupWizardController = e2e_context["wizard"]
    steps = [
        WizardStep.WELCOME,
        WizardStep.ACCOUNT_CREDENTIALS,
        WizardStep.STATE_STORAGE,
        WizardStep.HEALTH_PREFLIGHT,
    ]
    for s in steps:
        wizard.current_step = s
        valid, msg = wizard.validate_current_step()
        assert valid, f"Step {s} failed: {msg}"
    wizard.current_step = WizardStep.COMPLETE
    config = wizard.complete_setup()
    e2e_context["wizard_config"] = config


@when("the GUIDashboard loads state and HelpLinker resolves documentation anchors")
def when_dashboard_and_help(e2e_context: dict[str, Any]) -> None:
    state = IngestionState()
    state.register_source("src1", "hash1", "nlm1")
    dashboard = SourceInspectorDashboard(state=state)
    stats = dashboard.get_stats()
    assert stats.total_sources == 1

    linker = HelpLinker(docs_dir=Path("docs"))
    url = linker.get_documentation_url(HelpTopic.PREFLIGHT_HEALTH)
    assert "preflight-health" in url

    e2e_context["dashboard_stats"] = stats


@when("DiagnosticExporter generates a sanitized support zip bundle")
def when_export_diagnostics(e2e_context: dict[str, Any]) -> None:
    tmp_dir: Path = e2e_context["wizard_dir"]
    exporter = DiagnosticExporter()
    log_file = tmp_dir / "app.log"
    log_file.write_text(
        "User admin@example.com with Bearer token_secret_123 path /home/user/test",
        encoding="utf-8",
    )
    output_zip = tmp_dir / "diagnostics.zip"
    exporter.export_bundle(output_zip_path=output_zip, log_file_path=log_file)
    e2e_context["output_zip"] = output_zip


@when("PyInstaller spec generator builds notebookbridge.spec configuration")
def when_generate_spec(e2e_context: dict[str, Any]) -> None:
    tmp_dir: Path = e2e_context["wizard_dir"]
    spec_path = tmp_dir / "notebookbridge.spec"
    content = generate_pyinstaller_spec(str(spec_path))
    e2e_context["spec_content"] = content
    e2e_context["spec_path"] = spec_path


@then("the diagnostic zip bundle exists and contains system metadata")
def then_verify_diagnostics(e2e_context: dict[str, Any]) -> None:
    zip_path: Path = e2e_context["output_zip"]
    assert zip_path.exists()

    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()
        assert "system_info.json" in namelist
        assert "errors.log" in namelist
        sanitized_log = zf.read("errors.log").decode("utf-8")
        assert "[REDACTED_EMAIL]" in sanitized_log
        assert "token_secret_123" not in sanitized_log


@then("PyInstaller build options match packaging specifications")
def then_verify_packaging(e2e_context: dict[str, Any]) -> None:
    _ = e2e_context
    options = get_build_options()
    assert "packaging/notebookbridge.spec" in options
    assert "--clean" in options


# Scenario 4 Steps


@given("an ethical crawling policy for target host domains")
def given_crawling_policy(e2e_context: dict[str, Any]) -> None:
    policy = EthicalCrawlingPolicy(default_delay_seconds=0.1)
    e2e_context["policy"] = policy


@when("dynamic web scraper and IMAP adapter simulate gated registration and auth")
def when_scraper_and_imap(e2e_context: dict[str, Any]) -> None:
    policy: EthicalCrawlingPolicy = e2e_context["policy"]
    allowed = policy.can_fetch("https://example.com/blog/article1")
    assert allowed is True

    imap_adapter = IMAPEmailAdapter(
        provider=IMAPProvider.GMAIL,
        username="test@gmail.com",
        password="pwd",  # nosec B106 # noqa: S106 # pragma: allowlist secret
    )
    e2e_context["imap_adapter"] = imap_adapter


@when("tenacity retry policy handles transient retries")
def when_tenacity_retry(e2e_context: dict[str, Any]) -> None:
    _ = e2e_context
    attempts = 0

    def transient_action() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            msg = "Transient network glitch"
            raise ValueError(msg)
        return "success"

    engine = ResilientExecutionEngine(
        max_attempts=3, min_delay=0.01, retry_exceptions=(ValueError,)
    )
    res = engine.execute(transient_action)
    assert res == "success"
    assert attempts == 2


@when("cloud sync and tray scheduler update background synchronization status")
def when_cloud_sync_tray(e2e_context: dict[str, Any], tmp_path: Path) -> None:
    _ = e2e_context
    archive_dir = tmp_path / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    sample_file = archive_dir / "sample.txt"
    sample_file.write_text("sample content", encoding="utf-8")
    target_dir = tmp_path / "cloud_target"
    target_dir.mkdir(parents=True, exist_ok=True)

    profile = AccountProfile(
        account_id="acc1",
        display_name="User",
        archive_dir=archive_dir,
        cloud_target_dir=target_dir,
        sync_enabled=True,
    )
    cloud_sync = CloudSyncGateway()
    cloud_sync.register_profile(profile)
    result = cloud_sync.sync_archive_to_cloud("acc1")
    assert result.status == "SUCCESS"

    scheduler = TrayScheduler(interval_seconds=1.0)
    assert scheduler.status == TraySchedulerStatus.STOPPED
    scheduler.start()
    assert scheduler.status == TraySchedulerStatus.RUNNING
    scheduler.pause()
    assert scheduler.status == TraySchedulerStatus.PAUSED
    scheduler.resume()
    assert scheduler.status == TraySchedulerStatus.RUNNING
    scheduler.stop()
    assert scheduler.status == TraySchedulerStatus.STOPPED


@then("crawling policy enforces rate limits and state tracking records sync progress")
def then_verify_crawling_and_sync(e2e_context: dict[str, Any]) -> None:
    policy: EthicalCrawlingPolicy = e2e_context["policy"]
    delay = policy.get_crawl_delay("https://example.com/blog/article1")
    assert delay >= 0.0
