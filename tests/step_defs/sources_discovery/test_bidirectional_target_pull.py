"""BDD step definitions for Feature 37.3: Bidirectional Target Pull."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx
import pytest
import yaml
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from pathlib import Path

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.cli import main as cli_main
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.gui.targets import ObsidianTargetProvider
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.metadata_audit import MetadataAuditService
from notebookbridge.services.notebook_sync_coordinator import (
    ExportTargetRequest,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService
from notebookbridge.services.target_pull import (
    PullConflictItem,
    PullConflictPolicy,
    PullExecutionResult,
    PullPreviewResult,
    TargetPullService,
)

FEATURE_FILE = "../../features/sources_discovery/bidirectional_target_pull.feature"


@scenario(
    FEATURE_FILE,
    "Pull NotebookLM notebook into Source Library with automatic bundle uncompaction",
)
def test_pull_notebooklm_with_bundle_uncompaction() -> None:
    """Scenario 1: Pull NotebookLM notebook with bundle uncompaction and synthesis."""


@scenario(
    FEATURE_FILE,
    "Pull Obsidian vault, AnythingLLM workspace, or Local RAG collection non-destructively",
)
def test_pull_obsidian_anythingllm_localrag_with_3way_conflicts() -> None:
    """Scenario 2: Pull Obsidian, AnythingLLM, or Local RAG with 3-way conflict detection."""


@scenario(
    FEATURE_FILE,
    "Round-trip pull and re-push NotebookLM sources created both with and without NotebookBridge",
)
def test_roundtrip_pull_and_repush_notebooklm_sources() -> None:
    """Scenario 3: Full round-trip pull, audit, re-compact/push, and re-pull."""


@scenario(
    FEATURE_FILE,
    "CLI pull handles httpx network errors cleanly with exit code 1",
)
def test_cli_pull_handles_httpx_error_cleanly() -> None:
    """Scenario 4: CLI pull catches httpx.HTTPError and returns exit code 1."""


@scenario(
    FEATURE_FILE,
    "Second same-day KEEP_BOTH pull produces distinct source_id and ledger entry",
)
def test_second_same_day_keep_both_pull_distinct_source_id() -> None:
    """Scenario 5: Second same-day KEEP_BOTH pull avoids source_id collision in ledger."""


class FakeNotebookLMGateway:
    """In-memory NotebookLMGateway double supporting upload, list, fetch, and delete."""

    def __init__(self, notebooks: dict[str, dict[str, Any]] | None = None) -> None:
        self.notebooks: dict[str, dict[str, Any]] = notebooks or {}
        self._counter = 100

    def authenticate(self) -> bool:
        return True

    def create_notebook(self, name: str) -> str:
        nb_id = f"nb_{name.lower().replace(' ', '_')}"
        if nb_id not in self.notebooks:
            self.notebooks[nb_id] = {"id": nb_id, "title": name, "sources": {}}
        return nb_id

    def select_notebook(self, name: str) -> str:
        for nb_id, nb in self.notebooks.items():
            if nb_id == name or nb.get("title") == name:
                return nb_id
        return self.create_notebook(name)

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        if notebook_id not in self.notebooks:
            self.notebooks[notebook_id] = {"id": notebook_id, "title": notebook_id, "sources": {}}
        self._counter += 1
        src_id = f"remote_{self._counter}"
        self.notebooks[notebook_id]["sources"][src_id] = {
            "id": src_id,
            "title": document.title or src_id,
            "kind": "text",
            "extractable": "true",
            "content": document.content,
            "source_url": document.metadata.source_url if document.metadata else "",
            "author": document.metadata.author if document.metadata else "",
            "remote_updated_at": "2026-12-18T12:00:00+00:00",
        }
        return src_id

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        nb = self.notebooks.get(notebook_id)
        if not nb:
            return False
        return nb["sources"].pop(remote_source_id, None) is not None

    def list_notebooks(self) -> list[dict[str, str]]:
        return [
            {
                "id": nb_id,
                "title": str(nb.get("title", nb_id)),
                "source_count": str(len(nb.get("sources", {}))),
            }
            for nb_id, nb in self.notebooks.items()
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        nb = self.notebooks.get(notebook_id, {})
        sources = nb.get("sources", {})
        return [
            {
                "id": str(src["id"]),
                "title": str(src.get("title", src["id"])),
                "kind": str(src.get("kind", "text")),
                "extractable": str(src.get("extractable", "true")),
                "content": str(src.get("content", "")),
            }
            for src in sources.values()
        ]

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        nb = self.notebooks.get(notebook_id, {})
        src = nb.get("sources", {}).get(remote_source_id, {})
        return {k: str(v) for k, v in src.items()}


def _split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    if not raw_text.startswith("---\n"):
        return {}, raw_text
    parts = raw_text.split("---\n", 2)
    if len(parts) < 3:
        return {}, raw_text
    return yaml.safe_load(parts[1]) or {}, parts[2]


@pytest.fixture
def pull_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    config_path = tmp_path / "config" / "config.json"
    monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(config_path))
    return {
        "tmp_path": tmp_path,
        "workspace_dir": ws_dir,
        "state_dir": st_dir,
        "config_path": config_path,
        "library_service": SourceLibraryService(),
        "ledger_service": SyncLedgerService(st_dir),
        "audit_service": MetadataAuditService(),
    }


# --- Scenario 1: Pull NotebookLM notebook into Source Library ---


@given(
    "a remote Google NotebookLM notebook containing both framed NotebookBridge bundles "
    "and unframed user sources"
)
def given_remote_nlm_notebook_mixed(pull_ctx: dict[str, Any]) -> None:
    doc_a = SourceDocument(
        id="src_alpha",
        title="Alpha Design Spec",
        content="Alpha spec paragraph one.\n\nAlpha spec paragraph two.",
        metadata=ContextMetadata(
            source_url="https://docs.example.com/alpha",
            title="Alpha Design Spec",
            author="Alice",
            created_at="2026-12-01T09:00:00+00:00",
            filename="alpha_spec.md",
            content_type="text/markdown",
            resource_location="https://docs.example.com/alpha",
            scraped_at="2026-12-02T10:00:00+00:00",
            origin_provider="web",
            origin_uri="https://docs.example.com/alpha",
            tags=("architecture", "spec"),
        ),
    )
    doc_b = SourceDocument(
        id="src_beta",
        title="Beta Meeting Notes",
        content="Beta meeting summary with verbatim points.",
        metadata=ContextMetadata(
            source_url="local://beta_notes.md",
            title="Beta Meeting Notes",
            author="Bob",
            created_at="2026-12-03T11:00:00+00:00",
            filename="beta_notes.md",
            content_type="text/markdown",
            resource_location="local://beta_notes.md",
            scraped_at="2026-12-04T12:00:00+00:00",
            origin_provider="local",
            origin_uri="local://beta_notes.md",
        ),
    )
    bundles = ConsolidationService().consolidate(
        [doc_a, doc_b], notebook_name="NB Mixed", lossless=True
    )
    assert len(bundles) == 1

    gateway = FakeNotebookLMGateway(
        {
            "nb_mixed_1": {
                "id": "nb_mixed_1",
                "title": "NB Mixed",
                "sources": {
                    "remote_bundle_1": {
                        "id": "remote_bundle_1",
                        "title": bundles[0].title,
                        "kind": "text",
                        "extractable": "true",
                        "content": bundles[0].content,
                        "remote_updated_at": "2026-12-10T08:00:00+00:00",
                    },
                    "remote_web_2": {
                        "id": "remote_web_2",
                        "title": "External Web Guide",
                        "kind": "web",
                        "extractable": "true",
                        "content": "Extracted web guide content from NotebookLM.",
                        "source_url": "https://example.org/guide",
                        "author": "Carol",
                        "remote_updated_at": "2026-12-12T14:30:00+00:00",
                    },
                    "remote_pdf_3": {
                        "id": "remote_pdf_3",
                        "title": "Uploaded Research PDF",
                        "kind": "pdf",
                        "extractable": "true",
                        "content": "Extracted PDF body text from NotebookLM.",
                    },
                    "remote_audio_4": {
                        "id": "remote_audio_4",
                        "title": "Locked Podcast Audio",
                        "kind": "audio",
                        "extractable": "false",
                        "content": "",
                    },
                },
            }
        }
    )
    pull_ctx["gateway"] = gateway
    pull_ctx["provider"] = NotebookLMTargetProvider(gateway)
    pull_ctx["orig_docs"] = [doc_a, doc_b]


@when("TargetPullService previews and executes a pull into the local Source Library")
def when_pull_service_previews_and_executes(pull_ctx: dict[str, Any]) -> None:
    service = TargetPullService(
        library_service=pull_ctx["library_service"],
        ledger_service=pull_ctx["ledger_service"],
        audit_service=pull_ctx["audit_service"],
    )
    provider: NotebookLMTargetProvider = pull_ctx["provider"]

    preview = service.preview_pull(
        provider=provider,
        destination_id="nb_mixed_1",
        destination_name="NB Mixed",
        workspace_dir=pull_ctx["workspace_dir"],
        relative_subdir="pulled/nlm",
    )
    result = service.execute_pull(
        provider=provider,
        destination_id="nb_mixed_1",
        destination_name="NB Mixed",
        workspace_dir=pull_ctx["workspace_dir"],
        relative_subdir="pulled/nlm",
        conflict_policy=PullConflictPolicy.KEEP_BOTH,
    )
    # Re-pull immediately to verify identical hash idempotency (no duplication)
    repull_preview = service.preview_pull(
        provider=provider,
        destination_id="nb_mixed_1",
        destination_name="NB Mixed",
        workspace_dir=pull_ctx["workspace_dir"],
        relative_subdir="pulled/nlm",
    )
    repull_result = service.execute_pull(
        provider=provider,
        destination_id="nb_mixed_1",
        destination_name="NB Mixed",
        workspace_dir=pull_ctx["workspace_dir"],
        relative_subdir="pulled/nlm",
    )

    pull_ctx["pull_service"] = service
    pull_ctx["preview"] = preview
    pull_ctx["result"] = result
    pull_ctx["repull_preview"] = repull_preview
    pull_ctx["repull_result"] = repull_result


@then("framed bundles are uncompacted into individual SourceDocuments with original provenance")
def then_framed_bundles_uncompacted(pull_ctx: dict[str, Any]) -> None:
    preview: PullPreviewResult = pull_ctx["preview"]
    result: PullExecutionResult = pull_ctx["result"]
    ws_dir: Path = pull_ctx["workspace_dir"]
    lib: SourceLibraryService = pull_ctx["library_service"]

    assert isinstance(preview, PullPreviewResult)
    assert isinstance(result, PullExecutionResult)

    pulled_by_id = {d.id: d for d in preview.pulled_documents}
    assert "src_alpha" in pulled_by_id
    assert "src_beta" in pulled_by_id

    alpha = pulled_by_id["src_alpha"]
    assert alpha.content == "Alpha spec paragraph one.\n\nAlpha spec paragraph two."
    assert alpha.metadata.origin_provider == "web"
    assert alpha.metadata.origin_uri == "https://docs.example.com/alpha"
    assert alpha.metadata.author == "Alice"

    beta = pulled_by_id["src_beta"]
    assert beta.content == "Beta meeting summary with verbatim points."
    assert beta.metadata.origin_provider == "local"
    assert beta.metadata.origin_uri == "local://beta_notes.md"

    indexed = {e.source_id: e for e in lib.index_workspace(ws_dir)}
    assert "src_alpha" in indexed
    assert "src_beta" in indexed
    assert indexed["src_alpha"].path.is_relative_to(ws_dir / "pulled" / "nlm")


@then(
    "extractable unframed remote sources are imported as individual SourceDocuments "
    "while unextractable media emit warnings"
)
def then_unframed_imported_and_unextractable_warned(pull_ctx: dict[str, Any]) -> None:
    preview: PullPreviewResult = pull_ctx["preview"]
    result: PullExecutionResult = pull_ctx["result"]
    ws_dir: Path = pull_ctx["workspace_dir"]
    lib: SourceLibraryService = pull_ctx["library_service"]

    pulled_by_id = {d.id: d for d in preview.pulled_documents}
    web_id = "nlm_nb_mixed_1_remote_web_2"
    pdf_id = "nlm_nb_mixed_1_remote_pdf_3"
    assert web_id in pulled_by_id
    assert pdf_id in pulled_by_id

    web_doc = pulled_by_id[web_id]
    assert web_doc.title == "External Web Guide"
    assert web_doc.metadata.origin_provider == "notebooklm"
    assert web_doc.metadata.origin_uri == "https://example.org/guide"
    assert web_doc.metadata.source_url == "https://example.org/guide"
    assert web_doc.metadata.content_type == "text/html"
    assert web_doc.metadata.file_format == "text/html"
    assert web_doc.metadata.author == "Carol"
    assert web_doc.metadata.creation_date == "2026-12-12T14:30:00+00:00"
    assert "notebooklm:nb_mixed_1" in web_doc.metadata.tags
    assert "kind:web" in web_doc.metadata.tags

    pdf_doc = pulled_by_id[pdf_id]
    assert pdf_doc.metadata.origin_provider == "notebooklm"
    assert (
        pdf_doc.metadata.origin_uri
        == "https://notebooklm.google.com/notebook/nb_mixed_1#source=remote_pdf_3"
    )
    assert pdf_doc.metadata.content_type == "application/pdf"
    assert pdf_doc.metadata.file_format == "application/pdf"
    assert "kind:pdf" in pdf_doc.metadata.tags

    assert any("Locked Podcast Audio" in w or "remote_audio_4" in w for w in preview.warnings)
    assert any("Locked Podcast Audio" in w or "remote_audio_4" in w for w in result.warnings)

    indexed = {e.source_id: e for e in lib.index_workspace(ws_dir)}
    assert web_id in indexed
    assert pdf_id in indexed
    fm, _ = _split_frontmatter(indexed[web_id].path.read_text(encoding="utf-8"))
    assert fm["origin_provider"] == "notebooklm"
    assert fm["origin_uri"] == "https://example.org/guide"
    assert fm["original_content_type"] == "text/html"


@then('sync_ledger.json records sync_direction "pull" without duplicating identical content hashes')
def then_ledger_records_pull_without_duplication(pull_ctx: dict[str, Any]) -> None:
    ledger_service: SyncLedgerService = pull_ctx["ledger_service"]
    repull_preview: PullPreviewResult = pull_ctx["repull_preview"]
    repull_result: PullExecutionResult = pull_ctx["repull_result"]
    ws_dir: Path = pull_ctx["workspace_dir"]

    ledger = ledger_service.load_ledger()
    assert ledger.schema_version == 2
    pull_entries = [e for e in ledger.entries.values() if e.sync_direction == "pull"]
    pulled_ids = {e.source_id for e in pull_entries}
    expected_ids = {
        "src_alpha",
        "src_beta",
        "nlm_nb_mixed_1_remote_web_2",
        "nlm_nb_mixed_1_remote_pdf_3",
    }
    assert expected_ids <= pulled_ids

    assert len(repull_preview.identical_source_ids) == 4
    assert repull_result.written_paths == []
    md_files = list((ws_dir / "pulled" / "nlm").glob("*.md"))
    assert len(md_files) == 4


# --- Scenario 2: Pull Obsidian, AnythingLLM, or Local RAG non-destructively ---


@given(
    "external sources in Obsidian, AnythingLLM, or Local RAG and an active local Source Library "
    "with sync_ledger.json"
)
def given_external_targets_and_active_library(pull_ctx: dict[str, Any]) -> None:
    ws_dir: Path = pull_ctx["workspace_dir"]
    lib: SourceLibraryService = pull_ctx["library_service"]
    ledger_svc: SyncLedgerService = pull_ctx["ledger_service"]

    # 1. Obsidian Vault setup covering all 3-way conflict scenarios:
    #    - doc_identical: local == remote == ledger
    #    - doc_ff: local == ledger, remote changed (clean_fast_forward)
    #    - doc_ahead: local changed, remote == ledger (local_ahead)
    #    - doc_conflict_keep: local changed, remote changed (concurrent_conflict -> KEEP_BOTH)
    #    - doc_conflict_ow: local changed, remote changed (concurrent_conflict -> OVERWRITE_LOCAL)
    #    - doc_conflict_skip: local changed, remote changed (concurrent_conflict -> SKIP)
    #    - doc_unledgered: exists on disk, no ledger entry (concurrent_conflict)
    vault_dir = pull_ctx["tmp_path"] / "obsidian_vault"
    nb_vault = vault_dir / "team_notes"
    nb_vault.mkdir(parents=True, exist_ok=True)

    base_entries: list[SyncLedgerEntry] = []

    def _seed_local_and_ledger(
        sid: str,
        title: str,
        local_body: str,
        ledger_body: str | None,
        subdir: str = "synced/obsidian",
    ) -> Path:
        doc = SourceDocument(
            id=sid,
            title=title,
            content=local_body,
            metadata=ContextMetadata(
                title=title,
                filename=f"{sid}.md",
                content_type="text/markdown",
                created_at="2026-12-01T00:00:00+00:00",
                scraped_at="2026-12-01T00:00:00+00:00",
                resource_location=f"{subdir}/{sid}.md",
                origin_provider="obsidian",
                origin_uri=str(nb_vault / f"{sid}.md"),
            ),
        )
        p = lib.write_source(doc, ws_dir, relative_subdir=subdir)
        if ledger_body is not None:
            l_hash = ContentHash.from_payload(ledger_body).hash_value
            base_entries.append(
                SyncLedgerEntry(
                    source_id=sid,
                    part_index=0,
                    title=title,
                    content_hash=l_hash,
                    logical_hash=l_hash,
                    target_type="obsidian",
                    notebook_slug="team_notes",
                    target_destination_id="team_notes",
                    target_destination_name="team_notes",
                    origin_provider="obsidian",
                    origin_uri=str(nb_vault / f"{sid}.md"),
                    sync_direction="push",
                    last_synced_at="2026-12-10T00:00:00+00:00",
                )
            )
        return p

    _seed_local_and_ledger(
        "doc_identical",
        "Identical Note",
        "Same content everywhere.",
        "Same content everywhere.",
    )
    _seed_local_and_ledger("doc_ff", "Fast Forward Note", "Old synced body.", "Old synced body.")
    _seed_local_and_ledger(
        "doc_ahead", "Local Ahead Note", "Edited locally ahead.", "Old synced body."
    )
    _seed_local_and_ledger(
        "doc_conflict_keep",
        "Conflict Keep Note",
        "Local divergent edit.",
        "Common ancestor body.",
    )
    _seed_local_and_ledger(
        "doc_conflict_ow",
        "Conflict Overwrite Note",
        "Local edit to overwrite.",
        "Common ancestor body.",
    )
    _seed_local_and_ledger(
        "doc_conflict_skip",
        "Conflict Skip Note",
        "Local edit to keep.",
        "Common ancestor body.",
    )
    _seed_local_and_ledger("doc_unledgered", "Unledgered Collision", "Unledgered local body.", None)

    ledger_svc.commit_export_mapping("team_notes", "obsidian", base_entries)

    def _write_vault_note(sid: str, title: str, body: str) -> None:
        fm = yaml.safe_dump(
            {
                "source_id": sid,
                "title": title,
                "origin_provider": "obsidian",
                "origin_uri": str(nb_vault / f"{sid}.md"),
                "original_timestamp": "2026-12-15T10:00:00+00:00",
                "original_content_type": "text/markdown",
            },
            sort_keys=False,
        )
        (nb_vault / f"{sid}.md").write_text(f"---\n{fm}---\n{body}", encoding="utf-8")

    _write_vault_note("doc_identical", "Identical Note", "Same content everywhere.")
    _write_vault_note("doc_ff", "Fast Forward Note", "Updated remote body from Obsidian.")
    _write_vault_note("doc_ahead", "Local Ahead Note", "Old synced body.")
    _write_vault_note("doc_conflict_keep", "Conflict Keep Note", "Remote divergent edit A.")
    _write_vault_note("doc_conflict_ow", "Conflict Overwrite Note", "Remote divergent edit B.")
    _write_vault_note("doc_conflict_skip", "Conflict Skip Note", "Remote divergent edit C.")
    _write_vault_note("doc_unledgered", "Unledgered Collision", "Remote unledgered body.")
    _write_vault_note("doc_new_remote", "New Obsidian Note", "Brand new note from Obsidian vault.")

    # 2. AnythingLLM REST mock provider
    def _allm_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/workspace/ws-alpha":
            return httpx.Response(
                200,
                json={
                    "workspace": {
                        "slug": "ws-alpha",
                        "documents": [
                            {
                                "id": "allm_doc_1",
                                "title": "AnythingLLM Note",
                                "kind": "markdown",
                                "extractable": "true",
                                "content": "Content pulled from AnythingLLM workspace.",
                                "author": "Alice Researcher",
                                "source_url": "https://allm.local/docs/allm_doc_1",
                                "remote_updated_at": "2026-12-10T11:30:00+00:00",
                            }
                        ],
                    }
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    # 3. LocalRAG REST mock provider
    def _rag_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/rag/collections/col-1/documents":
            return httpx.Response(
                200,
                json={
                    "documents": [
                        {
                            "id": "rag_doc_1",
                            "title": "LocalRAG Chunk",
                            "kind": "text",
                            "extractable": "true",
                            "content": "Content pulled from Local RAG vector collection.",
                            "author": "Bob Indexer",
                            "url": "https://rag.local/chunks/rag_doc_1",
                            "updatedAt": "2026-12-11T14:45:00+00:00",
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    pull_ctx["vault_dir"] = vault_dir
    pull_ctx["obsidian_provider"] = ObsidianTargetProvider(vault_dir=vault_dir)
    pull_ctx["allm_provider"] = AnythingLLMProvider(
        base_url="http://allm.local",
        client=httpx.Client(
            base_url="http://allm.local", transport=httpx.MockTransport(_allm_handler)
        ),
    )
    pull_ctx["rag_provider"] = LocalRAGProvider(
        base_url="http://rag.local",
        client=httpx.Client(
            base_url="http://rag.local", transport=httpx.MockTransport(_rag_handler)
        ),
    )


@when(
    "TargetPullService runs 3-way conflict detection across remote_hash, ledger_hash, "
    "and local_hash"
)
def when_run_3way_conflict_detection(
    pull_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    service = TargetPullService(
        library_service=pull_ctx["library_service"],
        ledger_service=pull_ctx["ledger_service"],
        audit_service=pull_ctx["audit_service"],
    )
    obs_provider: ObsidianTargetProvider = pull_ctx["obsidian_provider"]
    ws_dir: Path = pull_ctx["workspace_dir"]

    preview = service.preview_pull(
        provider=obs_provider,
        destination_id="team_notes",
        destination_name="team_notes",
        workspace_dir=ws_dir,
        relative_subdir="synced/obsidian",
    )

    result = service.execute_pull(
        provider=obs_provider,
        destination_id="team_notes",
        destination_name="team_notes",
        workspace_dir=ws_dir,
        relative_subdir="synced/obsidian",
        conflict_policy=PullConflictPolicy.KEEP_BOTH,
        per_item_policies={
            "doc_conflict_keep": PullConflictPolicy.KEEP_BOTH,
            "doc_conflict_ow": PullConflictPolicy.OVERWRITE_LOCAL,
            "doc_conflict_skip": PullConflictPolicy.SKIP,
            "doc_unledgered": PullConflictPolicy.KEEP_BOTH,
        },
    )

    # Also pull from AnythingLLM & LocalRAG into separate folders
    allm_result = service.execute_pull(
        provider=pull_ctx["allm_provider"],
        destination_id="ws-alpha",
        destination_name="ws-alpha",
        workspace_dir=ws_dir,
        relative_subdir="synced/anythingllm",
    )
    rag_result = service.execute_pull(
        provider=pull_ctx["rag_provider"],
        destination_id="col-1",
        destination_name="col-1",
        workspace_dir=ws_dir,
        relative_subdir="synced/localrag",
    )

    # Verify CLI pull parity (dry-run + actual pull from Obsidian into an isolated workspace)
    cli_ws = pull_ctx["tmp_path"] / "cli_workspace"
    cli_st = pull_ctx["tmp_path"] / "cli_state"
    cli_ws.mkdir(parents=True, exist_ok=True)
    cli_st.mkdir(parents=True, exist_ok=True)
    cli_dry_exit = cli_main(
        [
            "pull",
            "--target",
            "obsidian",
            "--source",
            "team_notes",
            "--folder",
            "cli_pulled",
            "--dry-run",
            "--workspace-dir",
            str(cli_ws),
            "--state-dir",
            str(cli_st),
            "--vault-dir",
            str(pull_ctx["vault_dir"]),
        ]
    )
    cli_exit = cli_main(
        [
            "pull",
            "--target",
            "obsidian",
            "--source",
            "team_notes",
            "--folder",
            "cli_pulled",
            "--conflict-policy",
            "overwrite",
            "--auto-fix-metadata",
            "--workspace-dir",
            str(cli_ws),
            "--state-dir",
            str(cli_st),
            "--vault-dir",
            str(pull_ctx["vault_dir"]),
        ]
    )
    captured = capsys.readouterr()

    pull_ctx["obs_preview"] = preview
    pull_ctx["obs_result"] = result
    pull_ctx["allm_result"] = allm_result
    pull_ctx["rag_result"] = rag_result
    pull_ctx["cli_ws"] = cli_ws
    pull_ctx["cli_dry_exit"] = cli_dry_exit
    pull_ctx["cli_exit"] = cli_exit
    pull_ctx["cli_stdout"] = captured.out
    pull_ctx["cli_stderr"] = captured.err


@then(
    'clean remote updates fast-forward locally, unpushed local edits are flagged as "local_ahead", '
    "and concurrent edits prompt Keep Both, Overwrite Local, or Skip"
)
def then_verify_3way_matrix_outcomes(pull_ctx: dict[str, Any]) -> None:
    preview: PullPreviewResult = pull_ctx["obs_preview"]
    result: PullExecutionResult = pull_ctx["obs_result"]
    ws_dir: Path = pull_ctx["workspace_dir"]
    obs_dir = ws_dir / "synced" / "obsidian"

    assert "doc_identical" in preview.identical_source_ids
    assert any(d.id == "doc_ff" for d in preview.fast_forward_documents)
    assert any(d.id == "doc_new_remote" for d in preview.new_documents)

    ahead_ids = {item.source_id: item for item in preview.local_ahead_items}
    assert "doc_ahead" in ahead_ids
    assert ahead_ids["doc_ahead"].status == "local_ahead"

    conflict_map: dict[str, PullConflictItem] = {c.source_id: c for c in preview.conflicts}
    assert {"doc_conflict_keep", "doc_conflict_ow", "doc_conflict_skip", "doc_unledgered"} <= set(
        conflict_map
    )
    for item in conflict_map.values():
        assert item.status == "concurrent_conflict"
        assert item.proposed_keep_both_path is not None
        assert "_pulled_" in item.proposed_keep_both_path.name

    # Fast-forward updated local file
    assert "doc_ff" in result.fast_forwarded_source_ids
    ff_text = (obs_dir / "doc_ff.md").read_text(encoding="utf-8")
    assert "Updated remote body from Obsidian." in ff_text

    # Local ahead NOT overwritten
    assert "doc_ahead" in result.local_ahead_source_ids
    assert "Edited locally ahead." in (obs_dir / "doc_ahead.md").read_text(encoding="utf-8")
    assert any("doc_ahead" in w for w in result.warnings)

    # KEEP_BOTH kept original and created <stem>_pulled_<date>.md
    keep_text = (obs_dir / "doc_conflict_keep.md").read_text(encoding="utf-8")
    assert "Local divergent edit." in keep_text
    pulled_keep_files = list(obs_dir.glob("doc_conflict_keep_pulled_*.md"))
    assert len(pulled_keep_files) == 1
    assert "Remote divergent edit A." in pulled_keep_files[0].read_text(encoding="utf-8")

    # Unledgered collision kept both
    assert "Unledgered local body." in (obs_dir / "doc_unledgered.md").read_text(encoding="utf-8")
    assert len(list(obs_dir.glob("doc_unledgered_pulled_*.md"))) == 1

    # OVERWRITE_LOCAL replaced local
    ow_text = (obs_dir / "doc_conflict_ow.md").read_text(encoding="utf-8")
    assert "Remote divergent edit B." in ow_text

    # SKIP kept local untouched
    assert "doc_conflict_skip" in result.skipped_source_ids
    assert "Local edit to keep." in (obs_dir / "doc_conflict_skip.md").read_text(encoding="utf-8")


@then("accepted pulled documents pass MetadataAuditService and save into the chosen Library Folder")
def then_verify_audit_and_library_folder_save(pull_ctx: dict[str, Any]) -> None:
    obs_result: PullExecutionResult = pull_ctx["obs_result"]
    allm_result: PullExecutionResult = pull_ctx["allm_result"]
    rag_result: PullExecutionResult = pull_ctx["rag_result"]
    ws_dir: Path = pull_ctx["workspace_dir"]
    lib: SourceLibraryService = pull_ctx["library_service"]

    assert obs_result.audit_report is not None
    assert obs_result.audit_report.blocking_count == 0
    assert (ws_dir / "synced" / "obsidian" / "doc_new_remote.md").is_file()

    assert allm_result.written_paths
    assert (ws_dir / "synced" / "anythingllm").is_dir()

    assert rag_result.written_paths
    assert (ws_dir / "synced" / "localrag").is_dir()

    entries = {e.source_id: e for e in lib.index_workspace(ws_dir)}
    assert "allm_doc_1" in entries
    assert entries["allm_doc_1"].origin_provider == "anythingllm"
    assert entries["allm_doc_1"].author == "Alice Researcher"
    assert entries["allm_doc_1"].origin_uri == "https://allm.local/docs/allm_doc_1"
    assert entries["allm_doc_1"].original_timestamp == "2026-12-10T11:30:00+00:00"
    assert "rag_doc_1" in entries
    assert entries["rag_doc_1"].origin_provider == "local_rag"
    assert entries["rag_doc_1"].author == "Bob Indexer"
    assert entries["rag_doc_1"].origin_uri == "https://rag.local/chunks/rag_doc_1"
    assert entries["rag_doc_1"].original_timestamp == "2026-12-11T14:45:00+00:00"

    allm_listed = pull_ctx["allm_provider"].list_sources("ws-alpha")
    assert allm_listed[0]["author"] == "Alice Researcher"
    assert allm_listed[0]["source_url"] == "https://allm.local/docs/allm_doc_1"
    assert allm_listed[0]["remote_updated_at"] == "2026-12-10T11:30:00+00:00"

    rag_listed = pull_ctx["rag_provider"].list_sources("col-1")
    assert rag_listed[0]["author"] == "Bob Indexer"
    assert rag_listed[0]["source_url"] == "https://rag.local/chunks/rag_doc_1"
    assert rag_listed[0]["remote_updated_at"] == "2026-12-11T14:45:00+00:00"

    # CLI pull parity assertions
    cli_ws: Path = pull_ctx["cli_ws"]
    assert pull_ctx["cli_dry_exit"] == 0, pull_ctx["cli_stderr"]
    assert pull_ctx["cli_exit"] == 0, pull_ctx["cli_stderr"]
    assert pull_ctx["cli_stdout"].isascii()
    assert "[OK]" in pull_ctx["cli_stdout"]
    assert (cli_ws / "cli_pulled" / "doc_new_remote.md").is_file()


# --- Scenario 3: Full Round-Trip Pull and Re-Push ---


@given(
    "a remote NotebookLM notebook containing one framed NotebookBridge bundle "
    "and one unframed user-uploaded source with remote title, kind, and source_url"
)
def given_roundtrip_nlm_notebook(pull_ctx: dict[str, Any]) -> None:
    nb_doc = SourceDocument(
        id="nb_origin_doc_1",
        title="Original NB Created Doc",
        content="Verbatim content created with NotebookBridge.\n\nSecond paragraph.",
        metadata=ContextMetadata(
            source_url="https://example.com/nb-created",
            title="Original NB Created Doc",
            author="Dana",
            created_at="2026-12-05T08:00:00+00:00",
            filename="nb_origin_doc_1.md",
            content_type="text/markdown",
            resource_location="https://example.com/nb-created",
            scraped_at="2026-12-05T08:05:00+00:00",
            origin_provider="web",
            origin_uri="https://example.com/nb-created",
            tags=("orig", "nb"),
        ),
    )
    bundles = ConsolidationService().consolidate(
        [nb_doc], notebook_name="Roundtrip NB", lossless=True
    )
    gateway = FakeNotebookLMGateway(
        {
            "nb_rt": {
                "id": "nb_rt",
                "title": "Roundtrip NB",
                "sources": {
                    "r_framed_1": {
                        "id": "r_framed_1",
                        "title": bundles[0].title,
                        "kind": "text",
                        "extractable": "true",
                        "content": bundles[0].content,
                        "remote_updated_at": "2026-12-05T08:05:00+00:00",
                    },
                    "r_unframed_2": {
                        "id": "r_unframed_2",
                        "title": "User Uploaded YouTube Lecture",
                        "kind": "youtube",
                        "extractable": "true",
                        "content": "Transcript extracted by NotebookLM for YouTube lecture.",
                        "source_url": "https://youtube.com/watch?v=dQw4w9WgXcQ",
                        "author": "Prof. Smith",
                        "remote_updated_at": "2026-12-14T16:00:00+00:00",
                    },
                },
            }
        }
    )
    pull_ctx["rt_gateway"] = gateway
    pull_ctx["rt_provider"] = NotebookLMTargetProvider(gateway)
    pull_ctx["rt_orig_nb_doc"] = nb_doc


@when(
    "TargetPullService pulls both sources into the local Source Library, "
    "passes MetadataAuditService, re-compacts and pushes back to NotebookLM, and pulls again"
)
def when_roundtrip_pull_audit_recompact_push_repull(pull_ctx: dict[str, Any]) -> None:
    lib: SourceLibraryService = pull_ctx["library_service"]
    ledger_svc: SyncLedgerService = pull_ctx["ledger_service"]
    audit_svc: MetadataAuditService = pull_ctx["audit_service"]
    ws_dir: Path = pull_ctx["workspace_dir"]
    gateway: FakeNotebookLMGateway = pull_ctx["rt_gateway"]
    provider: NotebookLMTargetProvider = pull_ctx["rt_provider"]

    pull_service = TargetPullService(lib, ledger_svc, audit_svc)

    # 1. First pull from remote NotebookLM
    first_pull = pull_service.execute_pull(
        provider=provider,
        destination_id="nb_rt",
        destination_name="Roundtrip NB",
        workspace_dir=ws_dir,
        relative_subdir="rt_folder",
    )

    # 2. Reconstruct SourceDocuments from local Source Library files and audit
    indexed_entries = lib.index_workspace(ws_dir, ledger=ledger_svc.load_ledger())
    local_docs: list[SourceDocument] = []
    for entry in indexed_entries:
        raw_text = entry.path.read_text(encoding="utf-8")
        fm, body = _split_frontmatter(raw_text)
        local_docs.append(
            SourceDocument(
                id=entry.source_id,
                title=entry.title,
                content=body,
                metadata=ContextMetadata(
                    source_url=str(
                        fm.get("source_url") or entry.origin_uri or entry.original_source_location
                    ),
                    title=entry.title,
                    author=entry.author,
                    created_at=entry.original_timestamp,
                    filename=str(fm.get("filename") or entry.path.name),
                    content_type=entry.original_content_type,
                    resource_location=entry.original_source_location,
                    scraped_at=entry.processed_timestamp,
                    creation_date=entry.original_timestamp,
                    modification_date=entry.processed_timestamp,
                    file_format=str(fm.get("file_format") or entry.original_content_type),
                    origin_provider=entry.origin_provider,
                    origin_uri=entry.origin_uri,
                    tags=entry.tags,
                ),
                content_hash=ContentHash.from_payload(body),
            )
        )

    audit_report = audit_svc.audit(
        docs=local_docs,
        ledger=ledger_svc.load_ledger(),
        target_type="notebooklm",
        target_destination_id="nb_rt",
    )

    # 3. Replace remote sources with newly compacted/pushed lossless bundle via coordinator
    gateway.notebooks["nb_rt"]["sources"].clear()
    coordinator = NotebookSyncCoordinator(lib, ledger_svc, metadata_audit_service=audit_svc)
    export_res = coordinator.execute_export(
        sources=local_docs,
        targets=[
            ExportTargetRequest(
                target_type="notebooklm",
                notebook_slug="nb_rt",
                notebook_name="Roundtrip NB",
                provider=provider,
            )
        ],
        workspace_dir=ws_dir,
        lossless=True,
        relative_subdir="rt_folder",
    )

    # 4. Pull again from NotebookLM
    second_preview = pull_service.preview_pull(
        provider=provider,
        destination_id="nb_rt",
        destination_name="Roundtrip NB",
        workspace_dir=ws_dir,
        relative_subdir="rt_folder",
    )
    second_pull = pull_service.execute_pull(
        provider=provider,
        destination_id="nb_rt",
        destination_name="Roundtrip NB",
        workspace_dir=ws_dir,
        relative_subdir="rt_folder",
    )

    pull_ctx["rt_first_pull"] = first_pull
    pull_ctx["rt_audit_report"] = audit_report
    pull_ctx["rt_export_res"] = export_res
    pull_ctx["rt_second_preview"] = second_preview
    pull_ctx["rt_second_pull"] = second_pull


@then(
    "the NotebookBridge-created source retains its exact original source_id, provenance, "
    "and content across the full round-trip"
)
def then_nb_created_retains_identity_and_content(pull_ctx: dict[str, Any]) -> None:
    orig_doc: SourceDocument = pull_ctx["rt_orig_nb_doc"]
    second_preview: PullPreviewResult = pull_ctx["rt_second_preview"]
    pulled_map = {d.id: d for d in second_preview.pulled_documents}

    assert orig_doc.id in pulled_map
    restored = pulled_map[orig_doc.id]
    assert restored.content == orig_doc.content
    assert restored.metadata.origin_provider == "web"
    assert restored.metadata.origin_uri == "https://example.com/nb-created"
    assert restored.metadata.author == "Dana"


@then(
    "the unframed NotebookLM source synthesizes valid internal ContextMetadata and "
    "YAML frontmatter from NotebookLM metadata and survives re-compaction and re-pull "
    "without duplication or audit failures"
)
def then_unframed_survives_roundtrip_without_duplication(pull_ctx: dict[str, Any]) -> None:
    audit_report = pull_ctx["rt_audit_report"]
    export_res = pull_ctx["rt_export_res"]
    second_preview: PullPreviewResult = pull_ctx["rt_second_preview"]
    second_pull: PullExecutionResult = pull_ctx["rt_second_pull"]
    ws_dir: Path = pull_ctx["workspace_dir"]

    assert audit_report.passed is True, f"Audit failed: {audit_report.issues}"
    assert export_res.failed_targets == {}
    assert second_pull.audit_report is None or second_pull.audit_report.blocking_count == 0

    synth_id = "nlm_nb_rt_r_unframed_2"
    pulled_map = {d.id: d for d in second_preview.pulled_documents}
    assert synth_id in pulled_map

    restored_unframed = pulled_map[synth_id]
    assert restored_unframed.title == "User Uploaded YouTube Lecture"
    assert restored_unframed.content == "Transcript extracted by NotebookLM for YouTube lecture."
    assert restored_unframed.metadata.origin_provider == "notebooklm"
    assert restored_unframed.metadata.origin_uri == "https://youtube.com/watch?v=dQw4w9WgXcQ"
    assert restored_unframed.metadata.content_type == "video/youtube"
    assert restored_unframed.metadata.file_format == "video/youtube"
    assert restored_unframed.metadata.author == "Prof. Smith"

    # Identical content hashes on re-pull -> no file duplication
    assert set(second_preview.identical_source_ids) == {"nb_origin_doc_1", synth_id}
    assert second_pull.written_paths == []
    md_files = list((ws_dir / "rt_folder").glob("*.md"))
    assert len(md_files) == 2

    rt_path = ws_dir / "rt_folder" / "nlm_nb_rt_r_unframed_2.md"
    fm, _ = _split_frontmatter(rt_path.read_text(encoding="utf-8"))
    assert fm["source_id"] == synth_id
    assert fm["origin_provider"] == "notebooklm"
    assert fm["origin_uri"] == "https://youtube.com/watch?v=dQw4w9WgXcQ"
    assert fm["original_content_type"] == "video/youtube"


# --- Scenario 4: CLI Pull httpx.HTTPError Handling ---


@given(
    "an AnythingLLM workspace pull whose HTTP transport raises an httpx.HTTPError",
    target_fixture="http_err_ctx",
)
def given_anythingllm_pull_raising_httpx_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    def _failing_transport(request: httpx.Request) -> httpx.Response:
        msg = "Connection refused by AnythingLLM"
        raise httpx.ConnectError(msg, request=request)

    failing_client = httpx.Client(
        base_url="http://allm.unreachable",
        transport=httpx.MockTransport(_failing_transport),
    )
    failing_provider = AnythingLLMProvider(
        base_url="http://allm.unreachable",
        client=failing_client,
    )
    monkeypatch.setattr(
        "notebookbridge.cli._build_target_provider_lazy",
        lambda *_args, **_kwargs: failing_provider,
    )
    ws_dir = tmp_path / "ws"
    st_dir = tmp_path / "state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    return {"ws_dir": ws_dir, "st_dir": st_dir}


@when("notebookbridge pull runs against that AnythingLLM endpoint")
def when_cli_pull_runs_against_failing_allm(
    http_err_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = cli_main(
        [
            "pull",
            "--target",
            "anythingllm",
            "--source",
            "ws-down",
            "--endpoint",
            "http://allm.unreachable",
            "--workspace-dir",
            str(http_err_ctx["ws_dir"]),
            "--state-dir",
            str(http_err_ctx["st_dir"]),
        ]
    )
    captured = capsys.readouterr()
    http_err_ctx["rc"] = rc
    http_err_ctx["err"] = captured.err


@then("CLI pull prints an error message to stderr and returns exit code 1 without crashing")
def then_cli_pull_returns_1_with_error(http_err_ctx: dict[str, Any]) -> None:
    assert http_err_ctx["rc"] == 1
    assert "[ERROR] Pull failed:" in http_err_ctx["err"]


# --- Scenario 5: Second Same-Day KEEP_BOTH Pull Distinct source_id ---


@given(
    "a source that has already completed one same-day KEEP_BOTH concurrent-conflict pull",
    target_fixture="keep_both_ctx",
)
def given_source_with_first_same_day_keep_both_pull(tmp_path: Path) -> dict[str, Any]:
    ws_dir = tmp_path / "ws"
    st_dir = tmp_path / "state"
    vault_dir = tmp_path / "vault"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    (vault_dir / "kb_nb").mkdir(parents=True, exist_ok=True)

    lib = SourceLibraryService()
    ledger_svc = SyncLedgerService(st_dir)
    audit_svc = MetadataAuditService()
    pull_svc = TargetPullService(lib, ledger_svc, audit_svc)

    base_body = "Original baseline content."
    local_doc = SourceDocument(
        id="doc_keep_multi",
        title="doc_keep_multi",
        content="Local divergent edit staying on disk.",
        metadata=ContextMetadata(
            filename="doc_keep_multi.md",
            source_url="https://example.com/doc_keep_multi",
            content_type="text/markdown",
            resource_location="https://example.com/doc_keep_multi",
        ),
    )
    lib.write_source(local_doc, ws_dir, relative_subdir="synced")
    ledger_svc.commit_export_mapping(
        notebook_slug="kb_nb",
        target_type="obsidian",
        entries=[
            SyncLedgerEntry(
                source_id="doc_keep_multi",
                part_index=0,
                title="doc_keep_multi",
                content_hash=ContentHash.from_payload(base_body).hash_value,
                logical_hash=ContentHash.from_logical_payload(base_body).hash_value,
                target_type="obsidian",
                notebook_slug="kb_nb",
                target_destination_id="kb_nb",
                target_destination_name="kb_nb",
            )
        ],
    )

    remote_file = vault_dir / "kb_nb" / "doc_keep_multi.md"
    remote_file.write_text(
        "---\nsource_id: doc_keep_multi\ntitle: doc_keep_multi\n"
        "original_timestamp: 2026-12-18T08:00:00+00:00\n"
        "processed_timestamp: 2026-12-18T08:00:00+00:00\n"
        "original_source_location: kb_nb/doc_keep_multi.md\n"
        "original_content_type: text/markdown\n---\n"
        "Remote divergent edit v1.",
        encoding="utf-8",
    )
    provider = ObsidianTargetProvider(vault_dir=vault_dir)
    first_res = pull_svc.execute_pull(
        provider=provider,
        destination_id="kb_nb",
        destination_name="kb_nb",
        workspace_dir=ws_dir,
        relative_subdir="synced",
        conflict_policy=PullConflictPolicy.KEEP_BOTH,
    )
    return {
        "ws_dir": ws_dir,
        "ledger_svc": ledger_svc,
        "pull_svc": pull_svc,
        "provider": provider,
        "remote_file": remote_file,
        "first_res": first_res,
    }


@when("a second same-day KEEP_BOTH concurrent-conflict pull occurs for the same source")
def when_second_same_day_keep_both_pull_occurs(keep_both_ctx: dict[str, Any]) -> None:
    remote_file: Path = keep_both_ctx["remote_file"]
    remote_file.write_text(
        "---\nsource_id: doc_keep_multi\ntitle: doc_keep_multi\n"
        "original_timestamp: 2026-12-18T09:00:00+00:00\n"
        "processed_timestamp: 2026-12-18T09:00:00+00:00\n"
        "original_source_location: kb_nb/doc_keep_multi.md\n"
        "original_content_type: text/markdown\n---\n"
        "Remote divergent edit v2.",
        encoding="utf-8",
    )
    pull_svc: TargetPullService = keep_both_ctx["pull_svc"]
    second_res = pull_svc.execute_pull(
        provider=keep_both_ctx["provider"],
        destination_id="kb_nb",
        destination_name="kb_nb",
        workspace_dir=keep_both_ctx["ws_dir"],
        relative_subdir="synced",
        conflict_policy=PullConflictPolicy.KEEP_BOTH,
    )
    keep_both_ctx["second_res"] = second_res


@then(
    "the second pulled copy receives a distinct filename and source_id in sync_ledger.json "
    "without overwriting the first pulled entry"
)
def then_second_keep_both_pull_has_distinct_ledger_entry(
    keep_both_ctx: dict[str, Any],
) -> None:
    first_res: PullExecutionResult = keep_both_ctx["first_res"]
    second_res: PullExecutionResult = keep_both_ctx["second_res"]
    ledger_svc: SyncLedgerService = keep_both_ctx["ledger_svc"]
    ws_dir: Path = keep_both_ctx["ws_dir"]

    assert len(first_res.written_paths) == 1
    assert len(second_res.written_paths) == 1
    first_path = first_res.written_paths[0]
    second_path = second_res.written_paths[0]
    assert first_path != second_path
    assert "_2.md" in second_path.name
    assert "Remote divergent edit v1." in first_path.read_text(encoding="utf-8")
    assert "Remote divergent edit v2." in second_path.read_text(encoding="utf-8")

    pulled_entries = {
        e.source_id: e
        for e in ledger_svc.load_ledger().entries.values()
        if e.source_id.startswith("doc_keep_multi_pulled_")
    }
    assert len(pulled_entries) == 2
    assert any(sid.endswith("_2") for sid in pulled_entries)
    assert any(not sid.endswith("_2") for sid in pulled_entries)
    assert (ws_dir / "synced" / "doc_keep_multi.md").is_file()
