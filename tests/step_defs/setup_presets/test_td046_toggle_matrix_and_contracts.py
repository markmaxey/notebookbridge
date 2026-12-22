"""Step definitions for td046_toggle_matrix_and_contracts.feature."""

# ruff: noqa: SLF001

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
)
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.targets import _LocalDirectoryRAGProvider, build_target_provider
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

scenarios("../../features/setup_presets/td046_toggle_matrix_and_contracts.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("a workspace state with auto_compaction disabled and a custom target provider")
def given_ws_auto_compaction_false(ctx: dict[str, Any]) -> None:
    ctx["ws_state"] = GuiWorkspaceState(auto_compaction=False)
    ctx["target_provider"] = MagicMock(name="custom_target_provider")


@given("a workspace state with auto_compaction enabled and a custom target provider")
def given_ws_auto_compaction_true(ctx: dict[str, Any]) -> None:
    ctx["ws_state"] = GuiWorkspaceState(auto_compaction=True)
    ctx["target_provider"] = MagicMock(name="custom_target_provider")


@when("PipelineCoordinator executes the target pipeline")
def when_coordinator_executes_pipeline(ctx: dict[str, Any]) -> None:
    coord = PipelineCoordinator()
    ingest_spy = MagicMock(return_value={"status": "ingested"})
    compact_spy = MagicMock(return_value=SimpleNamespace(dry_run=False))
    with (
        patch.object(coord, "run_ingestion", ingest_spy),
        patch.object(coord, "run_target_compaction", compact_spy),
    ):
        ctx["result"] = coord.execute_target_pipeline(
            ctx["ws_state"],
            notebook_name="Contract NB",
            target_provider=ctx["target_provider"],
        )
    ctx["ingest_spy"] = ingest_spy
    ctx["compact_spy"] = compact_spy


@then("run_ingestion should be called with the forwarded target_provider")
def then_run_ingestion_called(ctx: dict[str, Any]) -> None:
    spy: MagicMock = ctx["ingest_spy"]
    spy.assert_called_once()
    assert spy.call_args.kwargs["target_provider"] is ctx["target_provider"]


@then("run_target_compaction should not be called")
def then_run_compaction_not_called(ctx: dict[str, Any]) -> None:
    ctx["compact_spy"].assert_not_called()


@then("run_target_compaction should be called with the forwarded target_provider")
def then_run_compaction_called(ctx: dict[str, Any]) -> None:
    spy: MagicMock = ctx["compact_spy"]
    spy.assert_called_once()
    assert spy.call_args.kwargs["target_provider"] is ctx["target_provider"]


@then("run_ingestion should not be called")
def then_run_ingestion_not_called(ctx: dict[str, Any]) -> None:
    ctx["ingest_spy"].assert_not_called()


@given("a localrag backend configuration with a blank endpoint and a vault directory")
def given_localrag_blank_with_vault(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["backend"] = "localrag"
    ctx["base_url"] = "   "
    ctx["vault_dir"] = tmp_path / "rag_vault"


@given("a localrag backend configuration with a blank endpoint and no vault directory")
def given_localrag_blank_no_vault(ctx: dict[str, Any]) -> None:
    ctx["backend"] = "localrag"
    ctx["base_url"] = ""
    ctx["vault_dir"] = None


@given(parsers.parse('a localrag backend configuration with endpoint "{endpoint}"'))
def given_localrag_populated(ctx: dict[str, Any], endpoint: str) -> None:
    ctx["backend"] = "localrag"
    ctx["base_url"] = endpoint
    ctx["vault_dir"] = None


@given("an anythingllm backend configuration with blank endpoint")
def given_anythingllm_blank(ctx: dict[str, Any]) -> None:
    ctx["backend"] = "anythingllm"
    ctx["base_url"] = ""
    ctx["vault_dir"] = None


@given(parsers.parse('an anythingllm backend configuration with endpoint "{endpoint}"'))
def given_anythingllm_populated(ctx: dict[str, Any], endpoint: str) -> None:
    ctx["backend"] = "anythingllm"
    ctx["base_url"] = endpoint
    ctx["vault_dir"] = None


@when("build_target_provider is invoked")
def when_build_provider(ctx: dict[str, Any]) -> None:
    ctx["provider"] = build_target_provider(
        ctx["backend"],
        base_url=ctx["base_url"],
        vault_dir=ctx["vault_dir"],
    )


@then(parsers.parse('the returned provider should report target_name "{name}"'))
def then_provider_target_name(ctx: dict[str, Any], name: str) -> None:
    assert ctx["provider"].target_name() == name


@then("the provider should be a local directory fallback backed by the vault directory")
def then_provider_local_fallback(ctx: dict[str, Any]) -> None:
    provider = ctx["provider"]
    assert isinstance(provider, _LocalDirectoryRAGProvider)
    assert provider.vault_dir == ctx["vault_dir"]


@then(parsers.parse('the returned provider should be LocalRAGProvider targeting "{url}"'))
def then_provider_localrag_url(ctx: dict[str, Any], url: str) -> None:
    provider = ctx["provider"]
    assert isinstance(provider, LocalRAGProvider)
    assert provider.base_url == url


@then(parsers.parse('the returned provider should target "{url}"'))
def then_provider_anythingllm_url(ctx: dict[str, Any], url: str) -> None:
    provider = ctx["provider"]
    assert isinstance(provider, AnythingLLMProvider)
    assert provider.base_url == url


@given("a mocked recursive crawler returning the same web URL twice across runs")
def given_mock_crawler(ctx: dict[str, Any]) -> None:
    url = "https://example.com/guide/architecture"
    ctx["url"] = url
    doc = SourceDocument(
        id="",
        title="Architecture Guide",
        content="Detailed guide content for deterministic web ID verification.",
        metadata=ContextMetadata(source_url=url, origin_group="web"),
        url=url,
    )
    ctx["crawler_outcome"] = SimpleNamespace(documents=[doc])


@when("AddSyncWizardView runs _crawl_web_worker twice for the same URL")
def when_crawl_twice(ctx: dict[str, Any]) -> None:
    ws_state = GuiWorkspaceState()
    app = SimpleNamespace(
        workspace_state=ws_state,
        coordinator=PipelineCoordinator(),
        _page=None,
        form_factor="DESKTOP",
    )
    wizard = AddSyncWizardView(app)
    with patch(
        "notebookbridge.gui.views.add_sync_wizard.RecursiveUrlCrawler.crawl_with_report",
        return_value=ctx["crawler_outcome"],
    ):
        ctx["added_first"] = wizard._crawl_web_worker(ctx["url"], depth=1, max_pages=5)
        ctx["first_ids"] = [d.id for d in ws_state.extracted_documents]
        ctx["added_second"] = wizard._crawl_web_worker(ctx["url"], depth=1, max_pages=5)
        ctx["second_ids"] = [d.id for d in ws_state.extracted_documents]
    ctx["ws_state"] = ws_state


@then("both runs should derive the same deterministic web_ hash ID")
def then_deterministic_web_id(ctx: dict[str, Any]) -> None:
    assert ctx["added_first"] == 1
    assert ctx["added_second"] == 0
    assert len(ctx["first_ids"]) == 1
    assert ctx["first_ids"][0].startswith("web_")
    assert ctx["first_ids"] == ctx["second_ids"]


@then("only one candidate entry should exist for that URL")
def then_single_web_candidate(ctx: dict[str, Any]) -> None:
    matches = [c for c in ctx["ws_state"].candidate_sources if c.get("path_or_url") == ctx["url"]]
    assert len(matches) == 1
    assert matches[0]["id"] == ctx["first_ids"][0]


@given("a normal parsed PDF document and a low-yield parsed PDF document")
def given_pdf_docs(ctx: dict[str, Any], tmp_path: Path) -> None:
    normal_path = tmp_path / "normal.pdf"
    normal_path.write_bytes(b"%PDF-1.4")
    low_path = tmp_path / "scanned.pdf"
    low_path.write_bytes(b"%PDF-1.4")

    normal_meta = ContextMetadata(title="Normal PDF", file_format="pdf", is_local=True)
    object.__setattr__(normal_meta, "low_yield_pdf", False)
    object.__setattr__(normal_meta, "page_count", 4)

    low_meta = ContextMetadata(title="Scanned PDF", file_format="pdf", is_local=True)
    object.__setattr__(low_meta, "low_yield_pdf", True)
    object.__setattr__(low_meta, "page_count", 10)

    ctx["normal_pair"] = (
        normal_path,
        SourceDocument(
            id="pdf_normal",
            title="Normal PDF",
            content="Sufficient extracted text from normal PDF document.",
            metadata=normal_meta,
        ),
    )
    ctx["low_pair"] = (
        low_path,
        SourceDocument(
            id="pdf_low",
            title="Scanned PDF",
            content="Tiny text.",
            metadata=low_meta,
        ),
    )


@when("UniversalGuiApp builds local candidate entries for both")
def when_build_candidate_entries(ctx: dict[str, Any]) -> None:
    ctx["normal_entry"] = NotebookBridgeUniversalApp._build_local_candidate_entry(
        *ctx["normal_pair"]
    )
    ctx["low_entry"] = NotebookBridgeUniversalApp._build_local_candidate_entry(*ctx["low_pair"])


@then('both candidate dicts should contain "content" and "low_yield_pdf" keys')
def then_required_keys_present(ctx: dict[str, Any]) -> None:
    for key in ("content", "low_yield_pdf"):
        assert key in ctx["normal_entry"]
        assert key in ctx["low_entry"]
    assert ctx["normal_entry"]["low_yield_pdf"] is False


@then('the low-yield PDF candidate should set "low_yield_pdf" to True')
def then_low_yield_flag_true(ctx: dict[str, Any]) -> None:
    assert ctx["low_entry"]["low_yield_pdf"] is True
