"""BDD step definitions for live NotebookLM discovery and TargetProvider extensions."""

import io
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import (
    PlaywrightNotebookLMGateway,
    _parse_source_element,
)
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.cli import main
from notebookbridge.domain.exceptions import InterfaceDriftError, ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.domain.target import TargetProvider
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.targets import ObsidianTargetProvider
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.workspaces.process_targets import ProcessTargetsWorkspace
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.notebook_consolidation import validate_merge_destination_name

_FEATURE = "../../features/processing_targets/live_notebooklm_sync_and_merge.feature"


@scenario(_FEATURE, "Refreshing and listing all existing NotebookLM notebooks in the GUI")
def test_refresh_and_list_existing_notebooks() -> None:
    """Scenario 1: Refreshing and listing all existing NotebookLM notebooks in the GUI."""


@scenario(
    _FEATURE,
    "Targeting a single existing notebook for source additions and compaction with metrics "
    "feedback",
)
def test_targeting_single_notebook_compaction_metrics() -> None:
    """Scenario 2: Targeting single notebook for source additions and compaction with metrics."""


@scenario(
    _FEATURE,
    "Merging multiple selected notebooks with compaction into a unique new notebook",
)
def test_merging_multiple_selected_notebooks_unique() -> None:
    """Scenario 3: Merging multiple selected notebooks into a unique new notebook."""


@scenario(
    _FEATURE,
    "Preserving unextractable remote sources untouched during live compaction",
)
def test_preserving_unextractable_sources_untouched() -> None:
    """Scenario 4: Preserving unextractable remote sources untouched during live compaction."""


@pytest.fixture
def sync_context(tmp_path: Path) -> dict[str, Any]:
    """Test scenario execution context holding gateway, providers, and results."""
    return {"tmp_path": tmp_path}


def _build_mock_pw_page() -> MagicMock:  # noqa: C901
    mock_page = MagicMock()
    mock_page.goto.return_value = None

    card_loc = MagicMock()
    card_loc.count.return_value = 2
    el1 = MagicMock()
    el1.get_attribute.return_value = "nb-alpha"
    el1.inner_text.return_value = "Alpha Project"
    el2 = MagicMock()
    el2.get_attribute.return_value = "nb-beta"
    el2.inner_text.return_value = "Beta Research"
    card_loc.all.return_value = [el1, el2]

    src_loc = MagicMock()
    src_loc.count.return_value = 2
    s1 = MagicMock()

    def s1_get_attr(attr: str) -> str | None:
        if attr == "data-source-id":
            return "src-1"
        if attr == "data-source-kind":
            return "text"
        if attr == "data-extractable":
            return "true"
        if attr == "data-content":
            return "Playwright extracted text 1"
        return None

    s1.get_attribute.side_effect = s1_get_attr
    s1.inner_text.return_value = "Doc One"

    s2 = MagicMock()

    def s2_get_attr(attr: str) -> str | None:
        if attr == "data-source-id":
            return "src-2"
        if attr == "data-source-kind":
            return "pdf"
        if attr == "data-extractable":
            return "false"
        if attr == "data-content":
            return ""
        return None

    s2.get_attribute.side_effect = s2_get_attr
    s2.inner_text.return_value = "Doc Two"
    src_loc.all.return_value = [s1, s2]

    del_loc = MagicMock()
    del_loc.count.return_value = 1

    def locator_side_effect(selector: str) -> Any:
        if selector in (
            "[data-notebook-id]",
            "div.notebook-card",
            "button[aria-label*='Notebook']",
            ".notebook-title",
        ):
            return card_loc
        if selector in (
            "[data-source-id]",
            "div.source-card",
            "div.source-item",
            "button[aria-label*='Source']",
            ".source-title",
        ):
            return src_loc
        if selector in (
            "button[aria-label*='Delete']",
            "button:has-text('Remove')",
            "i.material-icons:has-text('delete')",
            "div[role='menuitem']:has-text('Delete')",
        ):
            return del_loc
        empty_loc = MagicMock()
        empty_loc.count.return_value = 0
        return empty_loc

    mock_page.locator.side_effect = locator_side_effect
    return mock_page


def _build_mock_allm_client() -> httpx.Client:
    def allm_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/workspaces":
            return httpx.Response(
                200,
                json={
                    "workspaces": [
                        {"id": "ws-1", "name": "Workspace 1", "slug": "ws-1"},
                        {"id": "ws-2", "name": "Workspace 2", "slug": "ws-2"},
                    ]
                },
            )
        if request.url.path == "/api/v1/workspace/ws-1":
            return httpx.Response(
                200,
                json={
                    "workspace": {
                        "documents": [
                            {
                                "id": "doc-1",
                                "title": "Doc 1",
                                "kind": "text",
                                "extractable": "true",
                                "content": "Content 1",
                            }
                        ]
                    }
                },
            )
        if request.url.path == "/api/v1/workspace/ws-1/doc-1" and request.method == "DELETE":
            return httpx.Response(200, json={"success": True})
        return httpx.Response(404)

    return httpx.Client(
        base_url="http://allm-mock",
        transport=httpx.MockTransport(allm_handler),
    )


def _build_mock_localrag_client() -> httpx.Client:
    def localrag_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/rag/collections":
            return httpx.Response(
                200,
                json={
                    "collections": [
                        {"id": "col-1", "title": "Col 1", "document_count": 1},
                        {"id": "col-2", "title": "Col 2", "document_count": 0},
                    ]
                },
            )
        if request.url.path == "/api/v1/rag/collections/col-1/documents":
            return httpx.Response(
                200,
                json={
                    "documents": [
                        {
                            "id": "rag-doc-1",
                            "title": "RAG Doc 1",
                            "kind": "text",
                            "extractable": "true",
                            "content": "RAG Content",
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/rag/collections/missing-404/documents":
            return httpx.Response(404, json={"error": "collection not found"})
        if request.url.path == "/api/v1/rag/collections/error-500/documents":
            return httpx.Response(500, json={"error": "internal vector db fault"})
        if (
            request.url.path == "/api/v1/rag/collections/col-1/documents/rag-doc-1"
            and request.method == "DELETE"
        ):
            return httpx.Response(200, json={"success": True})
        return httpx.Response(404)

    return httpx.Client(
        base_url="http://rag-mock",
        transport=httpx.MockTransport(localrag_handler),
    )


@given(
    "an authenticated gateway returning multiple existing NotebookLM notebooks",
    target_fixture="sync_context",
)
def given_authenticated_gateway_returning_notebooks(tmp_path: Path) -> dict[str, Any]:
    mock_page = _build_mock_pw_page()
    pw_gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "mock_pw_profile",
        headless=True,
        page_factory=lambda: mock_page,
    )
    nlm_provider = NotebookLMTargetProvider(pw_gateway)
    allm_provider = AnythingLLMProvider(
        base_url="http://allm-mock",
        api_key="mock-test-key",  # pragma: allowlist secret
        client=_build_mock_allm_client(),
    )
    localrag_provider = LocalRAGProvider(
        base_url="http://rag-mock",
        client=_build_mock_localrag_client(),
    )

    vault_dir = tmp_path / "obsidian_vault"
    nb1_dir = vault_dir / "study_notes"
    nb1_dir.mkdir(parents=True)
    (nb1_dir / "note1.md").write_text("# Note 1\nSome obsidian content", encoding="utf-8")
    (nb1_dir / "note2.txt").write_text("Text note content", encoding="utf-8")
    nb2_dir = vault_dir / "research_vault"
    nb2_dir.mkdir(parents=True)
    (nb2_dir / "a_delete_me.txt").write_text("Delete me temporary file", encoding="utf-8")
    (nb2_dir / "paper.md").write_text("# Research Paper\nAbstract content", encoding="utf-8")
    (nb2_dir / "diagram.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe\xfd")
    (nb2_dir / "manual.pdf").write_bytes(b"%PDF-1.4\n\xff\xfe\xfd\xfc")
    (nb2_dir / "corrupted.md").write_bytes(b"\xff\xfe\xfd invalid utf-8")

    obsidian_provider = ObsidianTargetProvider(vault_dir=vault_dir)

    return {
        "tmp_path": tmp_path,
        "mock_page": mock_page,
        "pw_gateway": pw_gateway,
        "nlm_provider": nlm_provider,
        "allm_provider": allm_provider,
        "localrag_provider": localrag_provider,
        "obsidian_provider": obsidian_provider,
        "refresh_results": {},
    }


@when("the user clicks Refresh Notebooks in the GUI")
def when_user_clicks_refresh_notebooks(sync_context: dict[str, Any]) -> None:
    providers: dict[str, TargetProvider] = {
        "notebooklm": sync_context["nlm_provider"],
        "anythingllm": sync_context["allm_provider"],
        "localrag": sync_context["localrag_provider"],
        "obsidian": sync_context["obsidian_provider"],
    }

    results: dict[str, Any] = {}
    for name, provider in providers.items():
        notebooks = provider.list_notebooks()
        first_nb_id = notebooks[0]["id"] if notebooks else "default"
        sources = provider.list_sources(first_nb_id)
        first_src_id = sources[0]["id"] if sources else "default_src"
        deleted = provider.delete_source(first_nb_id, first_src_id)
        results[name] = {
            "notebooks": notebooks,
            "sources": sources,
            "deleted": deleted,
        }

    sync_context["refresh_results"] = results


@then("all existing notebooks appear in the live inventory for single or multi-selection")
def then_all_existing_notebooks_appear(sync_context: dict[str, Any]) -> None:
    results: dict[str, Any] = sync_context["refresh_results"]
    pw_gateway: PlaywrightNotebookLMGateway = sync_context["pw_gateway"]
    tmp_path: Path = sync_context["tmp_path"]

    # 1. Assert runtime protocol compliance for all TargetProviders and Gateway
    assert isinstance(sync_context["nlm_provider"], TargetProvider)
    assert isinstance(sync_context["allm_provider"], TargetProvider)
    assert isinstance(sync_context["localrag_provider"], TargetProvider)
    assert isinstance(sync_context["obsidian_provider"], TargetProvider)
    assert isinstance(pw_gateway, NotebookLMGateway)

    # 2. Check each provider's list_notebooks and list_sources schema compliance
    expected_nb_keys = {"id", "title", "source_count"}
    expected_src_keys = {"id", "title", "kind", "extractable", "content"}

    for name, data in results.items():
        notebooks = data["notebooks"]
        assert len(notebooks) >= 2, f"Provider {name} returned fewer than 2 notebooks"
        for nb in notebooks:
            assert expected_nb_keys.issubset(nb.keys()), f"{name} notebook missing keys: {nb}"
            assert isinstance(nb["id"], str)
            assert isinstance(nb["title"], str)
            assert isinstance(nb["source_count"], str)

        sources = data["sources"]
        assert len(sources) >= 1, f"Provider {name} returned empty sources"
        for src in sources:
            assert expected_src_keys.issubset(src.keys()), f"{name} source missing keys: {src}"
            assert isinstance(src["id"], str)
            assert isinstance(src["title"], str)
            assert isinstance(src["kind"], str)
            assert isinstance(src["extractable"], str)
            assert isinstance(src["content"], str)

        assert isinstance(data["deleted"], bool)
        assert data["deleted"] is True, f"Provider {name} delete_source should return True"

    # 3. Test PlaywrightNotebookLMGateway list_notebooks / list_sources directly
    gw_notebooks = pw_gateway.list_notebooks()
    assert len(gw_notebooks) == 2
    assert expected_nb_keys.issubset(gw_notebooks[0].keys())

    mock_page: MagicMock = sync_context["mock_page"]
    mock_page.goto.reset_mock()
    gw_sources = pw_gateway.list_sources("nb-alpha")
    assert len(gw_sources) == 2
    assert expected_src_keys.issubset(gw_sources[0].keys())
    assert gw_sources[0]["extractable"] == "true"
    assert gw_sources[0]["content"] == "Playwright extracted text 1"
    assert gw_sources[1]["extractable"] == "false"
    assert gw_sources[1]["kind"] == "pdf"
    mock_page.goto.assert_called_with("https://notebooklm.google.com/notebook/nb-alpha")

    # Verify _parse_source_element defaults extractable to 'false' on empty or whitespace content
    el_empty = MagicMock()
    el_empty.get_attribute.side_effect = lambda a: "empty_src" if a == "data-source-id" else ""
    el_empty.inner_text.return_value = "Empty Content Note"
    parsed_empty = _parse_source_element(0, el_empty)
    assert parsed_empty["extractable"] == "false"
    assert parsed_empty["content"] == ""

    # Verify empty extraction does not fabricate phantom fallbacks
    empty_loc_page = MagicMock()
    empty_loc_page.locator.return_value.count.return_value = 1
    empty_loc_page.locator.return_value.all.return_value = []
    empty_pw_gw = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "empty_profile",
        page_factory=lambda: empty_loc_page,
    )
    assert empty_pw_gw.list_notebooks() == []
    assert empty_pw_gw.list_sources("nb-empty") == []

    # 4. Test ObsidianTargetProvider path traversal and binary non-extractable detection
    obs_provider: ObsidianTargetProvider = sync_context["obsidian_provider"]
    with pytest.raises(ValidationError, match="Path traversal detected"):
        obs_provider.list_sources("../outside_vault")

    with pytest.raises(ValidationError, match="Path traversal detected"):
        obs_provider.delete_source("research_vault", "../../outside.txt")

    with pytest.raises(ValidationError, match="Path traversal detected"):
        obs_provider.delete_source("research_vault", "/etc/forbidden.txt")

    research_sources = {s["title"]: s for s in obs_provider.list_sources("research_vault")}
    assert "diagram" in research_sources
    assert research_sources["diagram"]["extractable"] == "false"
    assert research_sources["diagram"]["kind"] == "png"
    assert research_sources["diagram"]["content"] == ""

    assert "manual" in research_sources
    assert research_sources["manual"]["extractable"] == "false"
    assert research_sources["manual"]["kind"] == "pdf"
    assert research_sources["manual"]["content"] == ""

    # Verify pull_sources skips non-markdown/binary files and catches UnicodeDecodeError
    pulled_sources = obs_provider.pull_sources("research_vault")
    assert len(pulled_sources) == 1
    assert pulled_sources[0].id == "paper.md"
    assert pulled_sources[0].title == "paper"
    assert "Abstract content" in pulled_sources[0].content
    assert pulled_sources[0].metadata.origin_provider == "obsidian"

    # 5. Test LocalRAGProvider error propagation (404 empty collection vs 500 error)
    rag_provider: LocalRAGProvider = sync_context["localrag_provider"]
    assert rag_provider.list_sources("missing-404") == []
    with pytest.raises(httpx.HTTPStatusError):
        rag_provider.list_sources("error-500")

    # 6. Test InterfaceDriftError when no fallback selector matches
    drift_page = MagicMock()
    drift_page.locator.return_value.count.return_value = 0
    drift_page.content.return_value = "<html><body>Drifted NotebookLM</body></html>"
    drift_gw = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "drift_profile",
        page_factory=lambda: drift_page,
    )
    with pytest.raises(InterfaceDriftError):
        drift_gw.list_notebooks()

    with pytest.raises(InterfaceDriftError):
        drift_gw.list_sources("nb-1")

    # 7. Test unauthenticated session error when user_data_dir has no cookies and no page_factory
    unauth_gw = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "empty_unauth_profile",
        page_factory=None,
    )
    with pytest.raises(ValidationError, match="not authenticated"):
        unauth_gw.list_notebooks()

    with pytest.raises(ValidationError, match="not authenticated"):
        unauth_gw.list_sources("nb-1")


# --- Scenario 2: Targeting a single existing notebook for compaction with metrics feedback ---


@given(
    "a live notebook selected from the GUI inventory or CLI consolidate workflow",
    target_fixture="sync_context",
)
def given_live_notebook_selected(tmp_path: Path) -> dict[str, Any]:
    mock_provider = MagicMock(spec=TargetProvider)
    mock_provider.list_notebooks.return_value = [
        {"id": "nb-alpha", "title": "Alpha Project", "source_count": "1"},
        {"id": "nb-beta", "title": "Beta Research", "source_count": "2"},
    ]
    mock_provider.list_sources.return_value = [
        {
            "id": "src-1",
            "title": "Doc One",
            "kind": "text",
            "extractable": "true",
            "content": "Alpha initial content words and facts.",
        }
    ]
    mock_provider.ensure_notebook_exists.return_value = "nb-alpha"
    mock_provider.upload_document.return_value = "remote-up-1"
    mock_provider.delete_source.return_value = True

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    ws = ProcessTargetsWorkspace(app)
    app._workspaces[WorkspaceName.PROCESS_TARGETS.value] = ws  # noqa: SLF001
    ws.attach_target_provider(mock_provider)
    ws.build()
    notebooks = ws.refresh_live_notebooks()
    assert len(notebooks) == 2
    assert len(ws.live_notebooks) == 2

    ws.select_live_notebook("nb-alpha")
    assert ws.selected_notebook_id == "nb-alpha"
    assert ws.compaction_notebook_title == "Alpha Project"

    # Test Finding 3: Editing target notebook title manually clears selected_notebook_id
    assert ws._target_notebook_field is not None  # noqa: SLF001
    title_event = MagicMock()
    title_event.control.value = "Custom Manual Title"
    ws._target_notebook_field.on_change(title_event)  # noqa: SLF001
    assert ws.selected_notebook_id is None
    assert ws.compaction_notebook_title == "Custom Manual Title"

    # Test selected_notebook_id reconciliation on set_active_notebook
    app.set_active_notebook("Beta Research")
    assert ws.selected_notebook_id == "nb-beta"
    assert ws.compaction_notebook_title == "Beta Research"

    app.set_active_notebook("Unknown Nonexistent Notebook")
    assert ws.selected_notebook_id is None
    assert ws.compaction_notebook_title == "Unknown Nonexistent Notebook"

    # Re-select "nb-alpha" via select_live_notebook and verify app.set_active_notebook sync
    ws.select_live_notebook("nb-alpha")
    assert ws.selected_notebook_id == "nb-alpha"
    assert ws.compaction_notebook_title == "Alpha Project"
    assert app.workspace_state.active_notebook == "Alpha Project"

    # Verify live_notebooks state synchronization
    assert ws.state.live_notebooks == ws.live_notebooks

    return {
        "tmp_path": tmp_path,
        "mock_provider": mock_provider,
        "app": app,
        "ws": ws,
    }


@when("the user adds, updates, or deletes sources and triggers compaction on that notebook")
def when_user_triggers_compaction_on_notebook(sync_context: dict[str, Any]) -> None:
    tmp_path: Path = sync_context["tmp_path"]
    mock_provider = sync_context["mock_provider"]
    ws: ProcessTargetsWorkspace = sync_context["ws"]

    engine = SingleNotebookCompactionEngine()
    new_doc = SourceDocument(
        id="new-doc-1",
        title="New Study Doc",
        content="New study content words expanding knowledge.",
    )
    result = engine.compact_live_notebook(
        notebook_id="nb-alpha",
        notebook_name="Alpha Project",
        target_provider=mock_provider,
        new_sources=[new_doc],
        max_words=500_000,
        archive_dir=tmp_path / "backups",
        removed_source_ids=["src-1"],
    )
    sync_context["compaction_result"] = result

    # GUI compaction trigger
    ws.sync_or_compact_selected_notebook(new_sources=[new_doc], removed_source_ids=["src-1"])
    sync_context["gui_compaction_result"] = ws.last_compaction_result

    # CLI consolidate with --compact
    cli_doc_file = tmp_path / "cli_sources.json"
    cli_doc_file.write_text(
        json.dumps([{"id": "c1", "title": "CLI Source", "content": "CLI words for compaction."}]),
        encoding="utf-8",
    )
    buf = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = buf
        exit_code = main(
            [
                "consolidate",
                "--compact",
                "--source-file",
                str(cli_doc_file),
                "--notebook-name",
                "Alpha Project",
            ]
        )
    finally:
        sys.stdout = old_stdout
    assert exit_code == 0
    sync_context["cli_stdout"] = buf.getvalue()

    # Standard CLI consolidate without --compact
    buf_std = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = buf_std
        exit_code_std = main(
            [
                "consolidate",
                "--source-file",
                str(cli_doc_file),
                "--notebook-name",
                "Alpha Project",
            ]
        )
    finally:
        sys.stdout = old_stdout
    assert exit_code_std == 0
    sync_context["cli_stdout_std"] = buf_std.getvalue()


@then(
    "existing extractable sources and new sources are compacted and synced to that target notebook "
    "while CLI and GUI report before/after compaction totals, add/update/delete counts, and each "
    "source's size and capacity usage"
)
def then_compacted_and_synced_with_metrics(sync_context: dict[str, Any]) -> None:
    result = sync_context["compaction_result"]
    mock_provider = sync_context["mock_provider"]
    ws: ProcessTargetsWorkspace = sync_context["ws"]
    cli_out: str = sync_context["cli_stdout"]
    cli_out_std: str = sync_context["cli_stdout_std"]

    assert result.original_word_count > 0
    assert result.compacted_word_count > 0
    assert result.mutation_metrics.added_count == 1
    assert result.mutation_metrics.deleted_count == 1
    assert result.remote_synced is True
    assert result.deleted_remote_ids == ["src-1"]

    # Verify upload_document targeted "nb-alpha"
    assert mock_provider.upload_document.call_args[0][0] == "nb-alpha"

    assert len(result.before_source_metrics) >= 1
    for m in result.before_source_metrics:
        assert m.word_count > 0
        assert m.byte_size > 0
        assert isinstance(m.capacity_used_pct, float)
        assert m.remaining_capacity_words > 0

    assert len(result.after_bundle_metrics) >= 1
    for m in result.after_bundle_metrics:
        assert m.word_count > 0
        assert m.byte_size > 0
        assert isinstance(m.capacity_used_pct, float)
        assert m.remaining_capacity_words > 0

    # GUI metrics verification
    assert ws.last_compaction_result is not None
    gui_status = ws.compaction_status
    assert "Alpha Project" in gui_status
    assert "Original Words:" in gui_status
    assert "Compacted Words:" in gui_status
    assert "Mutations: added=1" in gui_status
    assert "capacity used:" in gui_status

    # CLI --compact metrics verification
    assert "Notebook: Alpha Project" in cli_out
    assert "Original Words:" in cli_out
    assert "Compacted Words:" in cli_out
    assert "Mutations: added=1" in cli_out
    assert "capacity used:" in cli_out

    # Standard CLI consolidate metrics verification
    assert "Notebook: Alpha Project" in cli_out_std
    assert "Original Words:" in cli_out_std
    assert "Compacted Words:" in cli_out_std
    assert "Mutations: added=1" in cli_out_std
    assert "capacity used:" in cli_out_std

    # Verify GUI non-dry-run compaction persisted state.json and updated ingestion_state
    assert (ws.state.state_dir / "state.json").exists()
    assert ws.state.ingestion_state is not None

    # Verify PipelineCoordinator.run_target_compaction defaults to active_notebook
    pipeline_coord = PipelineCoordinator()
    app: NotebookBridgeUniversalApp = sync_context["app"]
    compaction_res = pipeline_coord.run_target_compaction(
        app.workspace_state,
        target_provider=mock_provider,
        dry_run=True,
    )
    assert compaction_res.notebook_name == "Alpha Project"

    # Verify worker-thread safe execution with update_ui=False
    refreshed = ws.refresh_live_notebooks(update_ui=False)
    assert len(refreshed) == 2

    # Verify ValidationError triggers auth_required and clears on success
    failing_provider = MagicMock(spec=TargetProvider)
    failing_provider.list_notebooks.side_effect = ValidationError("Session expired")
    ws.attach_target_provider(failing_provider)
    ws.refresh_live_notebooks(update_ui=True)
    assert ws.state.auth_required is True
    assert ws._auth_fallback_active is True  # noqa: SLF001

    # Restore provider
    ws.attach_target_provider(mock_provider)
    ws.refresh_live_notebooks(update_ui=True)
    assert ws.state.auth_required is False
    assert ws._auth_fallback_active is False  # noqa: SLF001


# --- Scenario 3: Merging multiple selected notebooks with compaction into a unique new notebook ---


@given(
    "two existing notebooks selected in the GUI merge list",
    target_fixture="sync_context",
)
def given_two_existing_notebooks_selected(tmp_path: Path) -> dict[str, Any]:
    mock_provider = MagicMock(spec=TargetProvider)
    mock_provider.list_notebooks.return_value = [
        {"id": "nb-1", "title": "Alpha Project", "source_count": "1"},
        {"id": "nb-2", "title": "Beta Research", "source_count": "1"},
    ]
    mock_provider.list_sources.side_effect = lambda nb_id: (
        [
            {
                "id": "s1",
                "title": "Doc A",
                "kind": "text",
                "extractable": "true",
                "content": "Alpha content words.",
            },
            {
                "id": "s1_empty",
                "title": "Doc A Empty",
                "kind": "text",
                "extractable": "true",
                "content": "   ",
            },
        ]
        if nb_id == "nb-1"
        else [
            {
                "id": "s2",
                "title": "Doc B",
                "kind": "text",
                "extractable": "true",
                "content": "Beta content words.",
            }
        ]
    )
    mock_provider.ensure_notebook_exists.return_value = "nb-merged"
    mock_provider.upload_document.return_value = "up-merged-1"
    mock_provider.delete_source = MagicMock(return_value=True)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    ws = ProcessTargetsWorkspace(app)
    ws.attach_target_provider(mock_provider)
    ws.build()
    ws.refresh_live_notebooks()
    ws.select_merge_notebook("nb-1")
    ws.select_merge_notebook("nb-2")
    assert ws.selected_merge_notebook_ids == {"nb-1", "nb-2"}

    return {
        "tmp_path": tmp_path,
        "mock_provider": mock_provider,
        "app": app,
        "ws": ws,
    }


@when("the user merges them into a new destination notebook name")
def when_user_merges_notebooks(sync_context: dict[str, Any]) -> None:
    ws: ProcessTargetsWorkspace = sync_context["ws"]
    mock_provider = sync_context["mock_provider"]

    dest_name = "Merged Study"

    # Direct validation function contract check
    val_res, val_sug = validate_merge_destination_name(
        "Alpha Project", ["Alpha Project"], ["Alpha Project"], allow_overwrite=False
    )
    assert val_res is False
    assert val_sug.startswith("Alpha Project (Merged ")

    # 1. Direct GUI collision rejection check
    blocked_res = ws.merge_selected_notebooks(
        dest_notebook_title="Alpha Project",
        allow_overwrite=False,
    )
    assert blocked_res is None
    assert "Destination collision" in ws.merge_status
    assert "Alpha Project (Merged " in ws.merge_status

    # 2. Direct GUI collision overwrite override check
    overwrite_res = ws.merge_selected_notebooks(
        dest_notebook_title="Alpha Project",
        allow_overwrite=True,
    )
    assert overwrite_res is not None
    assert overwrite_res.target_notebook_name == "Alpha Project"

    # 3. Successful merge to unique new destination
    valid_res = ws.merge_selected_notebooks(dest_notebook_title=dest_name)
    assert valid_res is not None

    sync_context.update(
        {
            "merge_res": valid_res,
            "mock_provider": mock_provider,
        }
    )


@then(
    "their extractable sources are compacted into the new notebook while source notebooks stay "
    "intact and name collisions are guarded"
)
def then_extractable_sources_compacted_source_intact(sync_context: dict[str, Any]) -> None:
    merge_res = sync_context["merge_res"]
    assert merge_res is not None
    assert merge_res.target_notebook_name == "Merged Study"
    assert len(merge_res.bundles) >= 1

    # Source notebooks stay intact: delete_source was NEVER called for either source notebook
    mock_provider = sync_context["mock_provider"]
    assert mock_provider.delete_source.call_count == 0
    assert mock_provider.upload_document.called

    # Verify empty content source was filtered out during merge
    for call in mock_provider.upload_document.call_args_list:
        uploaded_doc = call[0][1]
        assert "s1_empty" not in uploaded_doc.id
        assert "Doc A Empty" not in uploaded_doc.content


# --- Scenario 4: Preserving unextractable remote sources untouched during live compaction ---


@given(
    "a live notebook containing both text sources and an unextractable PDF or media source",
    target_fixture="sync_context",
)
def given_live_notebook_with_unextractable(tmp_path: Path) -> dict[str, Any]:
    mock_provider = MagicMock(spec=TargetProvider)
    mock_provider.list_sources.return_value = [
        {
            "id": "txt-1",
            "title": "Doc Text 1",
            "kind": "text",
            "extractable": "true",
            "content": "Important research findings words repeated text " * 15,
        },
        {
            "id": "txt-2",
            "title": "Doc Text 2",
            "kind": "text",
            "extractable": "true",
            "content": "Important research findings words repeated text " * 15,
        },
        {
            "id": "pdf-unextractable",
            "title": "Manual PDF",
            "kind": "pdf",
            "extractable": "false",
            "content": "",
        },
        {
            "id": "empty-extractable-doc",
            "title": "Blank Extractable Note",
            "kind": "text",
            "extractable": "true",
            "content": "   ",
        },
    ]
    mock_provider.ensure_notebook_exists.return_value = "nb-preservation"
    mock_provider.upload_document.return_value = "up-bundle-1"
    mock_provider.delete_source = MagicMock(return_value=True)

    return {
        "tmp_path": tmp_path,
        "mock_provider": mock_provider,
        "nb_id": "nb-preservation",
    }


@when("live compaction executes")
def when_live_compaction_executes(sync_context: dict[str, Any]) -> None:
    tmp_path: Path = sync_context["tmp_path"]
    mock_provider = sync_context["mock_provider"]
    nb_id: str = sync_context["nb_id"]

    engine = SingleNotebookCompactionEngine()
    res = engine.compact_live_notebook(
        notebook_id=nb_id,
        notebook_name="Preservation Notebook",
        target_provider=mock_provider,
        new_sources=(),
        archive_dir=tmp_path / "backups",
    )
    sync_context["compaction_result"] = res


@then("the unextractable source is preserved untouched and reported as skipped_unextractable")
def then_unextractable_preserved_and_reported(sync_context: dict[str, Any]) -> None:
    res = sync_context["compaction_result"]
    mock_provider = sync_context["mock_provider"]
    tmp_path: Path = sync_context["tmp_path"]

    # 1. Non-vacuous verification: remote synced and extractable sources were pruned
    assert res.remote_synced is True
    assert mock_provider.delete_source.call_count == 2
    assert set(res.deleted_remote_ids) == {"txt-1", "txt-2"}
    assert "pdf-unextractable" not in res.deleted_remote_ids
    assert "empty-extractable-doc" not in res.deleted_remote_ids

    for call in mock_provider.delete_source.call_args_list:
        assert "pdf-unextractable" not in call[0]
        assert "Manual PDF" not in call[0]
        assert "empty-extractable-doc" not in call[0]
        assert "Blank Extractable Note" not in call[0]

    # 2. Assert recorded in result.skipped_unextractable and mutation_metrics
    assert (
        "Manual PDF" in res.skipped_unextractable
        or "pdf-unextractable" in res.skipped_unextractable
    )
    assert (
        "Blank Extractable Note" in res.skipped_unextractable
        or "empty-extractable-doc" in res.skipped_unextractable
    )
    assert res.mutation_metrics.unextractable_preserved_count == 2

    # 3. Assert InterfaceDriftError on refresh sets manual-entry fallback status cleanly
    drift_provider = MagicMock(spec=TargetProvider)
    drift_provider.list_notebooks.side_effect = InterfaceDriftError(
        action_key="list_notebooks",
        attempted_selectors=[".notebook-card", "[data-notebook-id]"],
        dom_snapshot="<html><body>Drifted DOM</body></html>",
    )
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "state_drift")
    app.workspace_state.downloads_dir = tmp_path / "downloads_drift"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    ws = ProcessTargetsWorkspace(app)
    ws.attach_target_provider(drift_provider)
    ws.build()
    drift_res = ws.refresh_live_notebooks()
    assert drift_res == []
    assert ws.drift_fallback_active is True
    assert "Interface drift detected" in ws.drift_fallback_message
    assert "manual" in ws.live_inventory_status.lower()

    # 4. Assert unauthenticated ValidationError fallback and 1-click re-auth banner
    unauth_provider = MagicMock(spec=TargetProvider)
    unauth_provider.list_notebooks.side_effect = ValidationError("Gateway not authenticated")
    ws.attach_target_provider(unauth_provider)
    unauth_res = ws.refresh_live_notebooks()
    assert unauth_res == []
    assert ws.auth_fallback_active is True
    assert "Authentication required" in ws.auth_fallback_message
    assert (
        "manual" in ws.live_inventory_status.lower()
        or "re-auth" in ws.live_inventory_status.lower()
    )
