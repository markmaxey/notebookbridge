"""BDD step definitions for Iteration 6 WS-3 adapter contract conformance & rollback."""

from __future__ import annotations

import hashlib
import subprocess
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper
from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter
from notebookbridge.adapters.ocr_engine import OCREngineAdapter
from notebookbridge.adapters.os_scheduler import (
    CRON_BEGIN_MARKER,
    CRON_END_MARKER,
    OSSchedulerAdapter,
    ScheduleFrequency,
)
from notebookbridge.adapters.playwright_gateway import (
    PlaywrightNotebookLMGateway,
    _atomic_write_bytes,
)

if TYPE_CHECKING:
    from pathlib import Path
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.adapters.tray_scheduler import TrayScheduler, TraySchedulerStatus
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.domain.audio_studio import AudioGenerationState, AudioOverviewArtifactHandle
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway, SummarizationGatewayProtocol
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.target import TargetProvider
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService
from notebookbridge.services.target_engine import TargetProviderRegistry
from notebookbridge.services.target_pull import PullConflictPolicy, TargetPullService

FEATURE_FILE = "../../features/sources_discovery/iter6_adapter_contract_rollback.feature"

_FAKE_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _make_doc(doc_id: str, title: str, content: str, filename: str = "") -> SourceDocument:
    meta = ContextMetadata(
        source_url=f"https://example.com/{doc_id}",
        title=title,
        author="tester",
        created_at="2026-01-01T00:00:00+00:00",
        filename=filename or f"{doc_id}.md",
    )
    return SourceDocument(
        id=doc_id,
        title=title,
        content=content,
        metadata=meta,
    )


class _StubGateway:
    def __init__(self, sources: list[dict[str, str]] | None = None) -> None:
        self._sources = sources or []

    def authenticate(self) -> bool:
        return True

    def create_notebook(self, name: str) -> str:
        return f"nb_{name}"

    def select_notebook(self, name: str) -> str:
        return f"nb_{name}"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        return f"src_{notebook_id}_{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = notebook_id, remote_source_id
        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return list(self._sources)

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        _ = notebook_id
        for src in self._sources:
            if src.get("id") == remote_source_id:
                return dict(src)
        return {}


class _FakeProvider:
    def __init__(self, docs: list[SourceDocument] | None = None) -> None:
        self._docs = docs or []
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        return "fake_target"

    def ensure_notebook_exists(self, title: str) -> str:
        return f"nb_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        return f"doc_{notebook_id}_{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = notebook_id, remote_source_id
        return True

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        _ = destination_id
        return list(self._docs)


def _corrupt_bundle_content(member_id: str) -> str:
    return (
        f'<!-- nb-source:start id="{member_id}" part="1" total="1" '
        f'sha256="deadbeef" -->\n'
        "corrupted payload without end marker"
    )


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


@scenario(FEATURE_FILE, "All target providers conform to the TargetProvider protocol")
def test_target_providers_conform_to_protocol() -> None:
    pass


@scenario(FEATURE_FILE, "PlaywrightNotebookLMGateway conforms to gateway protocols")
def test_playwright_gateway_conforms_to_protocols() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "TargetProviderRegistry registers retrieves and auto-creates notebooks",
)
def test_target_provider_registry_auto_create() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "TargetPullService rolls back created and overwritten files when write_source fails mid-batch",
)
def test_target_pull_rollback_on_write_failure() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "TargetPullService rolls back files when ledger commit fails after all writes",
)
def test_target_pull_rollback_on_ledger_failure() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PlaywrightNotebookLMGateway cleans up Playwright runtime when context launch fails",
)
def test_playwright_get_page_cleanup_on_failure() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PlaywrightNotebookLMGateway removes orphaned audio when transcript write fails",
)
def test_playwright_download_removes_orphan_audio() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PlaywrightNotebookLMGateway restores prior audio bytes "
    "when transcript write fails on overwrite",
)
def test_playwright_download_restores_prior_audio() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebClipperEndpoint rolls back socket and running flag when thread start fails",
)
def test_web_clipper_start_rollback() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebClipperEndpoint closes socket and resets state even when shutdown fails",
)
def test_web_clipper_stop_cleanup_on_shutdown_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Target providers prune stale last_pull_metadata when framed bundle uncompaction fails",
)
def test_notebooklm_provider_prunes_metadata_on_corrupt_bundle() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AnythingLLMProvider and LocalRAGProvider prune stale last_pull_metadata on corrupt bundle",
)
def test_external_providers_prune_metadata_on_corrupt_bundle() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "OCREngineAdapter produces deterministic doc_id for identical image bytes and paths",
)
def test_ocr_doc_id_is_deterministic() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "OSSchedulerAdapter Linux crontab install is idempotent across repeated calls",
)
def test_os_scheduler_crontab_idempotent() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebClipperEndpoint clipping is idempotent for identical repeated URLs",
)
def test_web_clipper_clip_idempotent() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "TrayScheduler lifecycle transitions are idempotent and clean",
)
def test_tray_scheduler_lifecycle_idempotent() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "IMAPEmailAdapter extracts attachments with capitalized Content-Disposition header",
)
def test_imap_uppercase_content_disposition_attachment() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "GmailAttachmentScraper returns empty list for zero and negative limits",
)
def test_gmail_scraper_zero_and_negative_limit() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "GmailAttachmentScraper passes configured timeout to IMAP4_SSL",
)
def test_gmail_scraper_passes_timeout() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AnythingLLMProvider and LocalRAGProvider handle malformed null JSON fields safely",
)
def test_external_providers_handle_malformed_json() -> None:
    pass


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------


@given("instantiated NotebookLM, AnythingLLM, and LocalRAG target providers")
def given_all_target_providers(ctx: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/workspaces":
            return httpx.Response(200, json={"workspaces": []})
        if request.url.path.startswith("/api/v1/workspace/"):
            return httpx.Response(200, json={"workspace": {"documents": []}})
        if request.url.path == "/api/v1/rag/collections":
            return httpx.Response(200, json={"collections": []})
        if request.url.path.endswith("/documents"):
            return httpx.Response(200, json={"documents": []})
        return httpx.Response(200, json={})

    client = httpx.Client(base_url="http://localhost:9999", transport=httpx.MockTransport(handler))
    ctx["providers"] = [
        NotebookLMTargetProvider(_StubGateway()),
        AnythingLLMProvider(base_url="http://localhost:9999", client=client),
        LocalRAGProvider(base_url="http://localhost:9999", client=client),
    ]


@when("I verify runtime protocol conformance and empty list responses")
def when_verify_target_protocol(ctx: dict[str, Any]) -> None:
    ctx["checks"] = [
        (
            isinstance(p, TargetProvider),
            isinstance(p.target_name(), str) and bool(p.target_name()),
            p.list_notebooks(),
            p.list_sources("empty"),
            p.pull_sources("empty"),
        )
        for p in ctx["providers"]
    ]


@then("every provider satisfies the TargetProvider protocol and returns expected types")
def then_target_protocol_ok(ctx: dict[str, Any]) -> None:
    for is_proto, has_name, nbs, srcs, pulled in ctx["checks"]:
        assert is_proto is True
        assert has_name is True
        assert nbs == []
        assert srcs == []
        assert pulled == []


@given("a PlaywrightNotebookLMGateway instance with a stub page factory")
def given_playwright_gateway_stub(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["gateway"] = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "profile",
        page_factory=MagicMock,
    )


@when("I check runtime protocol conformance")
def when_check_playwright_protocol(ctx: dict[str, Any]) -> None:
    gw = ctx["gateway"]
    ctx["is_nlm"] = isinstance(gw, NotebookLMGateway)
    ctx["is_sum"] = isinstance(gw, SummarizationGatewayProtocol)


@then("it satisfies both NotebookLMGateway and SummarizationGatewayProtocol")
def then_playwright_protocol_ok(ctx: dict[str, Any]) -> None:
    assert ctx["is_nlm"] is True
    assert ctx["is_sum"] is True


@given("a TargetProviderRegistry with a fake TargetProvider")
def given_registry_with_fake(ctx: dict[str, Any]) -> None:
    registry = TargetProviderRegistry()
    registry.register(_FakeProvider())
    ctx["registry"] = registry


@when("I invoke auto_create_and_upload for the registered target")
def when_registry_auto_create(ctx: dict[str, Any]) -> None:
    doc = _make_doc("d1", "Title", "Body")
    ctx["result"] = ctx["registry"].auto_create_and_upload("fake_target", "MyNB", doc)


@then(
    "the registry returns the notebook ID and document ID and raises KeyError for unknown targets"
)
def then_registry_ok(ctx: dict[str, Any]) -> None:
    assert ctx["result"] == ("nb_MyNB", "doc_nb_MyNB_d1")
    with pytest.raises(KeyError):
        ctx["registry"].get("missing_target")


@given(
    "a workspace with an existing source and a pull batch of three documents "
    "where item two fails to write"
)
def given_pull_write_failure(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    existing_path = ws / "existing.md"
    existing_content = "---\nsource_id: existing\ntitle: Existing\n---\nOLD CONTENT\n"
    existing_path.write_text(existing_content, encoding="utf-8")

    docs = [
        _make_doc("existing", "Existing", "UPDATED REMOTE CONTENT", filename="existing.md"),
        _make_doc("doc2", "Doc Two", "Second doc content", filename="doc2.md"),
        _make_doc("doc3", "Doc Three", "Third doc content", filename="doc3.md"),
    ]
    lib = SourceLibraryService()
    real_write = lib.write_source
    call_count = {"n": 0}

    def flaky_write(*args: Any, **kwargs: Any) -> Path:
        call_count["n"] += 1
        if call_count["n"] == 2:
            msg = "disk full"
            raise OSError(msg)
        return real_write(*args, **kwargs)

    ctx["ws"] = ws
    ctx["existing_path"] = existing_path
    ctx["existing_content"] = existing_content
    ctx["service"] = TargetPullService(
        library_service=lib,
        ledger_service=SyncLedgerService(tmp_path / "state"),
    )
    ctx["provider"] = _FakeProvider(docs)
    ctx["flaky_write"] = flaky_write
    ctx["lib"] = lib


@when("execute_pull encounters a write error on the second document")
def when_execute_pull_write_error(ctx: dict[str, Any]) -> None:
    with (
        patch.object(ctx["lib"], "write_source", side_effect=ctx["flaky_write"]),
        pytest.raises(OSError, match="disk full"),
    ):
        ctx["service"].execute_pull(
            ctx["provider"],
            "dest-1",
            ctx["ws"],
            conflict_policy=PullConflictPolicy.OVERWRITE_LOCAL,
        )


@then("the newly created file is removed and the overwritten file retains its original content")
def then_pull_rolled_back(ctx: dict[str, Any]) -> None:
    assert ctx["existing_path"].read_text(encoding="utf-8") == ctx["existing_content"]
    assert not (ctx["ws"] / "doc2.md").exists()
    assert not (ctx["ws"] / "doc3.md").exists()
    if "new_path" in ctx:
        assert not ctx["new_path"].exists()


@given("a workspace with an existing source and a pull batch where ledger commit fails")
def given_pull_ledger_failure(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    existing_path = ws / "existing.md"
    existing_content = "---\nsource_id: existing\ntitle: Existing\n---\nOLD CONTENT\n"
    existing_path.write_text(existing_content, encoding="utf-8")

    docs = [
        _make_doc("existing", "Existing", "UPDATED REMOTE CONTENT", filename="existing.md"),
        _make_doc("newdoc", "New Doc", "New doc content", filename="newdoc.md"),
    ]
    ledger = SyncLedgerService(tmp_path / "state")
    ctx["ws"] = ws
    ctx["existing_path"] = existing_path
    ctx["existing_content"] = existing_content
    ctx["new_path"] = ws / "newdoc.md"
    ctx["ledger"] = ledger
    ctx["service"] = TargetPullService(
        library_service=SourceLibraryService(),
        ledger_service=ledger,
    )
    ctx["provider"] = _FakeProvider(docs)


@when("execute_pull fails during commit_export_mapping")
def when_execute_pull_ledger_error(ctx: dict[str, Any]) -> None:
    with (
        patch.object(
            ctx["ledger"],
            "commit_export_mapping",
            side_effect=RuntimeError("ledger write error"),
        ),
        pytest.raises(RuntimeError, match="ledger write error"),
    ):
        ctx["service"].execute_pull(
            ctx["provider"],
            "dest-1",
            ctx["ws"],
            conflict_policy=PullConflictPolicy.OVERWRITE_LOCAL,
        )


@given("a PlaywrightNotebookLMGateway whose persistent context launch raises an error")
def given_playwright_launch_fail(ctx: dict[str, Any], tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "storage_state.json").write_text("{}", encoding="utf-8")

    mock_pw = MagicMock()
    mock_cm = MagicMock()
    mock_cm.start.return_value = mock_pw

    mock_resolver = MagicMock()
    mock_resolver.launch_persistent_context.side_effect = RuntimeError("launch boom")

    ctx["mock_pw"] = mock_pw
    ctx["mock_cm"] = mock_cm
    ctx["gateway"] = PlaywrightNotebookLMGateway(
        user_data_dir=profile,
        runtime_resolver=mock_resolver,
    )


@when("_get_page is called without a page factory")
def when_get_page_called(ctx: dict[str, Any]) -> None:
    with (
        patch(
            "notebookbridge.adapters.playwright_gateway.sync_playwright",
            return_value=ctx["mock_cm"],
        ),
        pytest.raises(RuntimeError, match="launch boom"),
    ):
        ctx["gateway"]._get_page()  # noqa: SLF001


@then("the started Playwright runtime is stopped and gateway state is reset")
def then_playwright_cleaned_up(ctx: dict[str, Any]) -> None:
    ctx["mock_pw"].stop.assert_called_once()
    assert ctx["gateway"]._playwright is None  # noqa: SLF001
    assert ctx["gateway"]._context is None  # noqa: SLF001
    assert ctx["gateway"]._page is None  # noqa: SLF001


@given("a PlaywrightNotebookLMGateway downloading a new audio overview artifact")
def given_playwright_new_audio(ctx: dict[str, Any], tmp_path: Path) -> None:
    stub_page = MagicMock()
    stub_page.audio_bytes = b"NEW_AUDIO_DATA"
    stub_page.transcript_segments = []
    del stub_page.locator

    out_dir = tmp_path / "audio_out"
    out_dir.mkdir()
    ctx["out_dir"] = out_dir
    ctx["audio_path"] = out_dir / "art_123.mp3"
    ctx["handle"] = AudioOverviewArtifactHandle(
        artifact_id="art_123",
        notebook_id="nb_1",
        host_profile=MagicMock(),
        state=AudioGenerationState.COMPLETED,
    )
    ctx["gateway"] = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "profile",
        page_factory=lambda: stub_page,
    )


@when("writing the transcript JSON fails after writing the audio file")
def when_transcript_write_fails(ctx: dict[str, Any]) -> None:
    def fail_on_json(dest: Path, data: bytes) -> None:
        if dest.suffix == ".json":
            msg = "transcript write failed"
            raise OSError(msg)
        _atomic_write_bytes(dest, data)

    with (
        patch(
            "notebookbridge.adapters.playwright_gateway._atomic_write_bytes",
            side_effect=fail_on_json,
        ),
        pytest.raises(OSError, match="transcript write failed"),
    ):
        ctx["gateway"].download_audio_and_transcript(ctx["handle"], ctx["out_dir"])


@then("the newly created audio file is removed")
def then_orphan_audio_removed(ctx: dict[str, Any]) -> None:
    assert not ctx["audio_path"].exists()


@given("a target directory with an existing audio file for an artifact")
def given_existing_audio_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    stub_page = MagicMock()
    stub_page.audio_bytes = b"NEW_AUDIO_DATA"
    stub_page.transcript_segments = []
    del stub_page.locator

    out_dir = tmp_path / "audio_out"
    out_dir.mkdir()
    audio_path = out_dir / "art_456.mp3"
    audio_path.write_bytes(b"ORIGINAL_AUDIO_BYTES")
    ctx["out_dir"] = out_dir
    ctx["audio_path"] = audio_path
    ctx["handle"] = AudioOverviewArtifactHandle(
        artifact_id="art_456",
        notebook_id="nb_1",
        host_profile=MagicMock(),
        state=AudioGenerationState.COMPLETED,
    )
    ctx["gateway"] = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "profile",
        page_factory=lambda: stub_page,
    )


@when("download_audio_and_transcript fails while writing the transcript JSON")
def when_overwrite_transcript_fails(ctx: dict[str, Any]) -> None:
    def fail_on_json(dest: Path, data: bytes) -> None:
        if dest.suffix == ".json":
            msg = "transcript overwrite failed"
            raise OSError(msg)
        _atomic_write_bytes(dest, data)

    with (
        patch(
            "notebookbridge.adapters.playwright_gateway._atomic_write_bytes",
            side_effect=fail_on_json,
        ),
        pytest.raises(OSError, match="transcript overwrite failed"),
    ):
        ctx["gateway"].download_audio_and_transcript(ctx["handle"], ctx["out_dir"])


@then("the existing audio file is restored to its previous bytes")
def then_audio_restored(ctx: dict[str, Any]) -> None:
    assert ctx["audio_path"].read_bytes() == b"ORIGINAL_AUDIO_BYTES"


@given("a WebClipperEndpoint whose background thread fails to start")
def given_web_clipper_thread_fail(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = WebClipperEndpoint(host="127.0.0.1", port=0)


@when("start is called on the endpoint")
def when_web_clipper_start_fails(ctx: dict[str, Any]) -> None:
    fake_thread = MagicMock()
    fake_thread.start.side_effect = RuntimeError("cannot start thread")
    with (
        patch("notebookbridge.adapters.web_clipper.threading.Thread", return_value=fake_thread),
        pytest.raises(RuntimeError, match="cannot start thread"),
    ):
        ctx["endpoint"].start()


@then("the server socket is closed and is_running returns False")
def then_web_clipper_rolled_back(ctx: dict[str, Any]) -> None:
    assert ctx["endpoint"].is_running() is False
    assert ctx["endpoint"]._server is None  # noqa: SLF001
    assert ctx["endpoint"]._thread is None  # noqa: SLF001


@given("a started WebClipperEndpoint whose server shutdown raises an error")
def given_started_web_clipper(ctx: dict[str, Any]) -> None:
    ep = WebClipperEndpoint(host="127.0.0.1", port=0)
    ep.start()
    ctx["endpoint"] = ep


@when("stop is called on the endpoint")
def when_web_clipper_stop_errors(ctx: dict[str, Any]) -> None:
    server = ctx["endpoint"]._server  # noqa: SLF001
    with (
        patch.object(server, "shutdown", side_effect=RuntimeError("shutdown boom")),
        pytest.raises(RuntimeError, match="shutdown boom"),
    ):
        ctx["endpoint"].stop()


@then("the server socket is still closed and is_running returns False")
def then_web_clipper_stopped_cleanly(ctx: dict[str, Any]) -> None:
    assert ctx["endpoint"].is_running() is False
    assert ctx["endpoint"]._server is None  # noqa: SLF001
    assert ctx["endpoint"]._thread is None  # noqa: SLF001


@given("a NotebookLMTargetProvider receiving a corrupt framed bundle source")
def given_nlm_corrupt_bundle(ctx: dict[str, Any]) -> None:
    src = {
        "id": "r1",
        "title": "Corrupt Bundle",
        "kind": "text",
        "extractable": "true",
        "content": _corrupt_bundle_content("orphan_member_1"),
    }
    ctx["provider"] = NotebookLMTargetProvider(_StubGateway([src]))


@when("pull_sources runs on the provider")
def when_nlm_pull_runs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = ctx["provider"].pull_sources("nb-1")


@then("warnings record the corruption and last_pull_metadata contains no orphan member IDs")
def then_nlm_metadata_pruned(ctx: dict[str, Any]) -> None:
    assert ctx["docs"] == []
    assert ctx["provider"].last_pull_warnings
    assert "orphan_member_1" not in ctx["provider"].last_pull_metadata


@given("AnythingLLM and LocalRAG providers receiving a corrupt framed bundle source")
def given_external_corrupt_bundles(ctx: dict[str, Any]) -> None:
    corrupt_content = _corrupt_bundle_content("orphan_ext_1")

    def handler(request: httpx.Request) -> httpx.Response:
        doc = {
            "id": "d1",
            "title": "Corrupt",
            "kind": "text",
            "extractable": "true",
            "content": corrupt_content,
        }
        if request.url.path.startswith("/api/v1/workspace/"):
            return httpx.Response(200, json={"workspace": {"documents": [doc]}})
        return httpx.Response(200, json={"documents": [doc]})

    client = httpx.Client(base_url="http://localhost:9999", transport=httpx.MockTransport(handler))
    ctx["any_provider"] = AnythingLLMProvider(base_url="http://localhost:9999", client=client)
    ctx["rag_provider"] = LocalRAGProvider(base_url="http://localhost:9999", client=client)


@when("pull_sources runs on both providers")
def when_external_pull_runs(ctx: dict[str, Any]) -> None:
    ctx["any_docs"] = ctx["any_provider"].pull_sources("ws-1")
    ctx["rag_docs"] = ctx["rag_provider"].pull_sources("col-1")


@then("neither provider retains orphan member IDs in last_pull_metadata")
def then_external_metadata_pruned(ctx: dict[str, Any]) -> None:
    assert ctx["any_docs"] == []
    assert ctx["rag_docs"] == []
    assert "orphan_ext_1" not in ctx["any_provider"].last_pull_metadata
    assert "orphan_ext_1" not in ctx["rag_provider"].last_pull_metadata


@given("an OCREngineAdapter with stubbed Tesseract extraction")
def given_ocr_adapter_stub(ctx: dict[str, Any], tmp_path: Path) -> None:
    adapter = OCREngineAdapter()
    img_path = tmp_path / "scan.png"
    img_path.write_bytes(_FAKE_PNG_1X1)
    ctx["adapter"] = adapter
    ctx["img_path"] = img_path


@when("extract_to_source_document is called twice with identical bytes and identical path")
def when_ocr_called_twice(ctx: dict[str, Any]) -> None:
    with patch.object(ctx["adapter"], "extract_text", return_value="hello ocr"):
        ctx["bytes_doc_1"] = ctx["adapter"].extract_to_source_document(_FAKE_PNG_1X1)
        ctx["bytes_doc_2"] = ctx["adapter"].extract_to_source_document(_FAKE_PNG_1X1)
        ctx["path_doc_1"] = ctx["adapter"].extract_to_source_document(ctx["img_path"])
        ctx["path_doc_2"] = ctx["adapter"].extract_to_source_document(ctx["img_path"])


@then("the generated doc_id values match deterministically across calls")
def then_ocr_doc_ids_deterministic(ctx: dict[str, Any]) -> None:
    expected_bytes_id = f"ocr_{hashlib.sha256(_FAKE_PNG_1X1).hexdigest()[:8]}"
    expected_path_id = (
        f"ocr_{hashlib.sha256(str(ctx['img_path'].resolve()).encode('utf-8')).hexdigest()[:8]}"
    )
    assert ctx["bytes_doc_1"].id == expected_bytes_id
    assert ctx["bytes_doc_2"].id == expected_bytes_id
    assert ctx["path_doc_1"].id == expected_path_id
    assert ctx["path_doc_2"].id == expected_path_id


@given("an OSSchedulerAdapter configured for Linux crontab with a recording subprocess guard")
def given_os_scheduler_linux(ctx: dict[str, Any]) -> None:
    state = {"crontab": "0 1 * * * /usr/bin/true\n"}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd == ["crontab", "-l"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=state["crontab"], stderr="")
        if cmd == ["crontab", "-"]:
            state["crontab"] = str(kwargs.get("input", ""))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    guard = MagicMock()
    guard.run.side_effect = fake_run
    ctx["state"] = state
    ctx["scheduler"] = OSSchedulerAdapter(subprocess_guard=guard, platform_name="linux", env={})


@when("install_schedule is called twice with daily frequency")
def when_install_schedule_twice(ctx: dict[str, Any]) -> None:
    ctx["scheduler"].install_schedule(ScheduleFrequency.DAILY, notebook="work")
    ctx["scheduler"].install_schedule(ScheduleFrequency.DAILY, notebook="work")


@then("the resulting crontab contains exactly one NotebookBridge schedule block")
def then_single_crontab_block(ctx: dict[str, Any]) -> None:
    crontab = ctx["state"]["crontab"]
    assert crontab.count(CRON_BEGIN_MARKER) == 1
    assert crontab.count(CRON_END_MARKER) == 1


@given("a WebClipperEndpoint with an in-memory IngestionState")
def given_web_clipper_with_state(ctx: dict[str, Any]) -> None:
    ctx["state"] = IngestionState()
    ctx["endpoint"] = WebClipperEndpoint(state=ctx["state"])


@when("the same URL and content are clipped twice")
def when_clip_twice(ctx: dict[str, Any]) -> None:
    payload = {
        "url": "https://example.com/article",
        "title": "Article",
        "content": "<p>Hello world</p>",
    }
    ctx["res1"] = ctx["endpoint"].handle_clip_request(payload)
    ctx["res2"] = ctx["endpoint"].handle_clip_request(payload)


@then("both responses return the same source_id and content_hash")
def then_clip_idempotent(ctx: dict[str, Any]) -> None:
    assert ctx["res1"]["source_id"] == ctx["res2"]["source_id"]
    assert ctx["res1"]["content_hash"] == ctx["res2"]["content_hash"]


@given("a TrayScheduler with a no-op callback")
def given_tray_scheduler(ctx: dict[str, Any]) -> None:
    ctx["scheduler"] = TrayScheduler(interval_seconds=60.0, sync_callback=lambda: None)


@when("start pause resume and stop are called repeatedly")
def when_tray_lifecycle_repeated(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    sched.start()
    sched.start()
    ctx["after_start"] = sched.status
    sched.pause()
    sched.pause()
    ctx["after_pause"] = sched.status
    sched.resume()
    sched.resume()
    ctx["after_resume"] = sched.status
    sched.stop()
    sched.stop()
    ctx["after_stop"] = sched.status


@then("each transition leaves the scheduler in the expected consistent state")
def then_tray_states_consistent(ctx: dict[str, Any]) -> None:
    assert ctx["after_start"] == TraySchedulerStatus.RUNNING
    assert ctx["after_pause"] == TraySchedulerStatus.PAUSED
    assert ctx["after_resume"] == TraySchedulerStatus.RUNNING
    assert ctx["after_stop"] == TraySchedulerStatus.STOPPED


@given("a raw MIME message with Content-Disposition set to uppercase ATTACHMENT and no filename")
def given_imap_uppercase_disposition(ctx: dict[str, Any]) -> None:
    ctx["raw_mime"] = (
        "From: sender@example.com\r\n"
        "Subject: Test\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="b1"\r\n'
        "\r\n"
        "--b1\r\n"
        "Content-Type: text/plain\r\n"
        "\r\n"
        "Body text\r\n"
        "--b1\r\n"
        "Content-Type: text/plain\r\n"
        "Content-Disposition: ATTACHMENT\r\n"
        "\r\n"
        "attached payload\r\n"
        "--b1--\r\n"
    )
    ctx["adapter"] = IMAPEmailAdapter(
        username="u",
        password="p",  # noqa: S106 # pragma: allowlist secret
    )


@when("parse_raw_mime parses the message")
def when_imap_parse(ctx: dict[str, Any]) -> None:
    ctx["summary"] = ctx["adapter"].parse_raw_mime(ctx["raw_mime"])


@then("the part is extracted as an attachment rather than dropped")
def then_imap_attachment_extracted(ctx: dict[str, Any]) -> None:
    assert len(ctx["summary"].attachments) == 1
    assert ctx["summary"].attachments[0][1] == b"attached payload"


@given("a GmailAttachmentScraper with three mocked IMAP message IDs")
def given_gmail_three_messages(ctx: dict[str, Any]) -> None:
    client = MagicMock()
    client.select.return_value = ("OK", [b"3"])
    client.search.return_value = ("OK", [b"1 2 3"])
    ctx["client"] = client
    ctx["scraper"] = GmailAttachmentScraper(
        username="u",
        password="p",  # noqa: S106 # pragma: allowlist secret
        client=client,
    )


@when("fetch_attachments is called with limit 0 and limit -1")
def when_gmail_zero_neg_limit(ctx: dict[str, Any]) -> None:
    ctx["res_zero"] = ctx["scraper"].fetch_attachments(limit=0)
    ctx["res_neg"] = ctx["scraper"].fetch_attachments(limit=-1)


@then("both calls return an empty list without fetching messages")
def then_gmail_empty_no_fetch(ctx: dict[str, Any]) -> None:
    assert ctx["res_zero"] == []
    assert ctx["res_neg"] == []
    ctx["client"].fetch.assert_not_called()


@given("a GmailAttachmentScraper configured with a custom timeout")
def given_gmail_custom_timeout(ctx: dict[str, Any]) -> None:
    ctx["scraper"] = GmailAttachmentScraper(
        username="u",
        password="p",  # noqa: S106 # pragma: allowlist secret
        timeout=12.5,
    )


@when("connect establishes a new IMAP4_SSL connection")
def when_gmail_connect(ctx: dict[str, Any]) -> None:
    mock_imap_cls = MagicMock()
    ctx["mock_imap_cls"] = mock_imap_cls
    with patch("notebookbridge.adapters.gmail_scraper.imaplib.IMAP4_SSL", mock_imap_cls):
        ctx["scraper"].connect()


@then("IMAP4_SSL is invoked with that timeout")
def then_gmail_timeout_passed(ctx: dict[str, Any]) -> None:
    ctx["mock_imap_cls"].assert_called_once_with("imap.gmail.com", 993, timeout=12.5)


@given(
    "AnythingLLM and LocalRAG HTTP transports returning JSON payloads "
    "with null and wrong-typed fields"
)
def given_malformed_json_providers(ctx: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/rag/collections" and request.method == "POST":
            return httpx.Response(
                200,
                content=b"null",
                headers={"content-type": "application/json"},
            )
        exact_payloads: dict[str, Any] = {
            "/api/v1/workspace/new": {"workspace": None},
            "/api/v1/workspaces": {"workspaces": None},
            "/api/v1/rag/collections": {"collections": None},
        }
        suffix_payloads: dict[str, Any] = {
            "/upload": {"document": None},
            "/ingest": {"document_id": None},
            "/documents": {"documents": None},
        }
        if path in exact_payloads:
            payload = exact_payloads[path]
        elif path.startswith("/api/v1/workspace/"):
            payload = {"workspace": [None]}
        else:
            payload = next(
                (val for sfx, val in suffix_payloads.items() if path.endswith(sfx)),
                {},
            )
        return httpx.Response(200, json=payload)

    client = httpx.Client(base_url="http://localhost:9999", transport=httpx.MockTransport(handler))
    ctx["any_provider"] = AnythingLLMProvider(base_url="http://localhost:9999", client=client)
    ctx["rag_provider"] = LocalRAGProvider(base_url="http://localhost:9999", client=client)


@when("ensure_notebook_exists upload_document list_notebooks and list_sources are called")
def when_malformed_json_calls(ctx: dict[str, Any]) -> None:
    doc = _make_doc("d1", "Doc", "body")
    ctx["any_slug"] = ctx["any_provider"].ensure_notebook_exists("My Space")
    ctx["any_doc_id"] = ctx["any_provider"].upload_document("my-space", doc)
    ctx["any_nbs"] = ctx["any_provider"].list_notebooks()
    ctx["any_srcs"] = ctx["any_provider"].list_sources("my-space")

    ctx["rag_col"] = ctx["rag_provider"].ensure_notebook_exists("My Col")
    ctx["rag_doc_id"] = ctx["rag_provider"].upload_document("my_col", doc)
    ctx["rag_nbs"] = ctx["rag_provider"].list_notebooks()
    ctx["rag_srcs"] = ctx["rag_provider"].list_sources("my_col")


@then("the providers return safe fallback values without raising AttributeError or TypeError")
def then_malformed_json_safe(ctx: dict[str, Any]) -> None:
    assert ctx["any_slug"] == "my-space"
    assert ctx["any_doc_id"] == "doc-d1"
    assert ctx["any_nbs"] == []
    assert ctx["any_srcs"] == []
    assert ctx["rag_col"] == "my_col"
    assert ctx["rag_doc_id"] == "doc-d1"
    assert ctx["rag_nbs"] == []
    assert ctx["rag_srcs"] == []
