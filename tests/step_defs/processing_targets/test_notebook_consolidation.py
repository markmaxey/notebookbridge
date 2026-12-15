"""Step definitions for 48_notebook_consolidation.feature."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ConsolidationError
from notebookbridge.domain.models import ConsolidatedSource, Notebook, SourceDocument
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    MultiNotebookConsolidationResult,
)

scenarios("../../features/processing_targets/notebook_consolidation.feature")


class MockTargetProvider:
    """Mock TargetProvider for testing multi-notebook consolidation."""

    def __init__(self, existing_notebooks: list[str] | None = None) -> None:
        self.notebooks: dict[str, str] = {}
        if existing_notebooks:
            for title in existing_notebooks:
                self.notebooks[title] = f"nb_{title.lower().replace(' ', '_')}"
        self.uploaded_docs: list[dict[str, Any]] = []

    def target_name(self) -> str:
        return "mock_provider"

    def ensure_notebook_exists(self, title: str) -> str:
        if title not in self.notebooks:
            self.notebooks[title] = f"nb_{title.lower().replace(' ', '_')}"
        return self.notebooks[title]

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        doc_id = f"uploaded_{document.id}"
        self.uploaded_docs.append(
            {
                "notebook_id": notebook_id,
                "doc_id": doc_id,
                "document": document,
            }
        )
        return doc_id

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": nid, "title": title} for title, nid in self.notebooks.items()]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = (notebook_id, remote_source_id)
        return True


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1
@given('two source notebooks "Notebook Alpha" and "Notebook Beta" with existing source documents')
def given_alpha_and_beta_notebooks(context: dict[str, Any]) -> None:
    src_alpha = ConsolidatedSource(
        id="alpha_1",
        title="Alpha Guide",
        content=(
            "This is the comprehensive guide for Alpha project. "
            "It contains foundational information. "
            "Paragraph A: Architectural design principles for scalable systems."
        ),
    )
    src_beta = ConsolidatedSource(
        id="beta_1",
        title="Beta Guide",
        content=(
            "This is the comprehensive guide for Beta project. "
            "It contains operational information. "
            "Paragraph B: Operations and deployment runbooks."
        ),
    )

    nb_alpha = Notebook(id="alpha_id", name="Notebook Alpha", sources=(src_alpha,))
    nb_beta = Notebook(id="beta_id", name="Notebook Beta", sources=(src_beta,))

    context["source_notebooks"] = [nb_alpha, nb_beta]
    context["target_provider"] = MockTargetProvider()


@when('multi-notebook consolidation is executed targeting new notebook "Merged Knowledge Vault"')
def when_consolidate_new_target(context: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    result = engine.consolidate_multi_notebooks(
        source_notebooks=context["source_notebooks"],
        target_notebook_name="Merged Knowledge Vault",
        target_provider=context["target_provider"],
        dry_run=False,
    )
    context["result"] = result


@then('target notebook "Merged Knowledge Vault" should be created in TargetProvider')
def then_target_notebook_created(context: dict[str, Any]) -> None:
    provider: MockTargetProvider = context["target_provider"]
    assert "Merged Knowledge Vault" in provider.notebooks
    target_id = provider.notebooks["Merged Knowledge Vault"]
    assert target_id == "nb_merged_knowledge_vault"


@then(
    "consolidated source bundles from both notebooks should be deduplicated, "
    "compacted, and uploaded"
)
def then_bundles_compacted_and_uploaded(context: dict[str, Any]) -> None:
    result: MultiNotebookConsolidationResult = context["result"]
    provider: MockTargetProvider = context["target_provider"]

    assert len(result.bundles) > 0
    assert len(provider.uploaded_docs) == len(result.bundles)
    uploaded_notebook_ids = {u["notebook_id"] for u in provider.uploaded_docs}
    assert "nb_merged_knowledge_vault" in uploaded_notebook_ids


@then("original sources from both notebooks should be preserved locally")
def then_original_sources_preserved(context: dict[str, Any]) -> None:
    result: MultiNotebookConsolidationResult = context["result"]
    assert len(result.original_documents) == 2
    doc_ids = {doc.id for doc in result.original_documents}
    assert "alpha_1" in doc_ids
    assert "beta_1" in doc_ids


# Scenario 2
@given(
    'source notebooks "Notebook Gamma" and "Notebook Delta" and '
    'existing target notebook "Master Notebook"'
)
def given_gamma_delta_master(context: dict[str, Any]) -> None:
    shared_redundant_paragraph = (
        "Paragraph Redundant: This paragraph contains repeated information that exists across "
        "multiple notebooks and should be pruned during paragraph-level compaction."
    )
    src_gamma = ConsolidatedSource(
        id="gamma_1",
        title="Gamma Specs",
        content=f"Gamma specific module details.\n\n{shared_redundant_paragraph}",
    )
    src_delta = ConsolidatedSource(
        id="delta_1",
        title="Delta Specs",
        content=f"Delta specific module details.\n\n{shared_redundant_paragraph}",
    )

    nb_gamma = Notebook(id="gamma_id", name="Notebook Gamma", sources=(src_gamma,))
    nb_delta = Notebook(id="delta_id", name="Notebook Delta", sources=(src_delta,))

    context["source_notebooks"] = [nb_gamma, nb_delta]
    context["target_provider"] = MockTargetProvider(existing_notebooks=["Master Notebook"])
    context["shared_paragraph"] = shared_redundant_paragraph


@when('multi-notebook consolidation is executed targeting existing notebook "Master Notebook"')
def when_consolidate_existing_target(context: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    result = engine.consolidate_multi_notebooks(
        source_notebooks=context["source_notebooks"],
        target_notebook_name="Master Notebook",
        target_provider=context["target_provider"],
        dry_run=False,
    )
    context["result"] = result


@then(
    'consolidated documents from "Notebook Gamma" and "Notebook Delta" '
    'should be merged into "Master Notebook"'
)
def then_merged_into_existing_master(context: dict[str, Any]) -> None:
    provider: MockTargetProvider = context["target_provider"]
    assert "Master Notebook" in provider.notebooks
    assert len(provider.uploaded_docs) > 0
    for uploaded in provider.uploaded_docs:
        assert uploaded["notebook_id"] == "nb_master_notebook"


@then("paragraph-level redundancies across source notebooks should be pruned during compaction")
def then_redundancies_pruned(context: dict[str, Any]) -> None:
    result: MultiNotebookConsolidationResult = context["result"]
    shared_para: str = context["shared_paragraph"]

    total_occurrences = sum(doc.content.count(shared_para) for doc in result.compacted_documents)
    assert total_occurrences == 1
    assert result.word_count_savings >= 0


# Scenario 3
@given('source notebooks "Notebook Epsilon" and "Notebook Zeta"')
def given_epsilon_and_zeta(context: dict[str, Any]) -> None:
    shared_text = (
        "Shared redundant paragraph text across Epsilon and Zeta notebooks to evaluate "
        "dry-run word count savings and bundle count reduction preview capabilities."
    )
    src_eps = ConsolidatedSource(
        id="eps_1",
        title="Epsilon Doc",
        content=f"Epsilon research notes.\n\n{shared_text}",
    )
    src_zet = ConsolidatedSource(
        id="zet_1",
        title="Zeta Doc",
        content=f"Zeta research notes.\n\n{shared_text}",
    )

    nb_eps = Notebook(id="eps_id", name="Notebook Epsilon", sources=(src_eps,))
    nb_zet = Notebook(id="zet_id", name="Notebook Zeta", sources=(src_zet,))

    context["source_notebooks"] = [nb_eps, nb_zet]
    context["target_provider"] = MockTargetProvider()


@when("multi-notebook consolidation is executed with dry-run mode enabled")
def when_consolidate_dry_run(context: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    result = engine.consolidate_multi_notebooks(
        source_notebooks=context["source_notebooks"],
        target_notebook_name="Preview Target Notebook",
        target_provider=context["target_provider"],
        dry_run=True,
    )
    context["result"] = result


@then(
    "projected word count savings, bundle count reduction, "
    "and deduplication statistics should be returned"
)
def then_preview_stats_returned(context: dict[str, Any]) -> None:
    result: MultiNotebookConsolidationResult = context["result"]
    assert result.dry_run is True
    assert isinstance(result.word_count_savings, int)
    assert isinstance(result.bundle_count_reduction, int)
    assert "raw_documents_count" in result.deduplication_stats
    assert "deduplicated_documents_count" in result.deduplication_stats
    assert result.deduplication_stats["raw_documents_count"] == 2


@then("no remote notebook or local state repository should be mutated")
def then_no_mutation(context: dict[str, Any]) -> None:
    provider: MockTargetProvider = context["target_provider"]
    assert len(provider.notebooks) == 0
    assert len(provider.uploaded_docs) == 0


# Scenario 4
@given('empty source notebooks "Notebook Empty 1" and "Notebook Empty 2"')
def given_empty_notebooks(context: dict[str, Any]) -> None:
    nb1 = Notebook(id="empty_1", name="Notebook Empty 1", sources=())
    nb2 = Notebook(id="empty_2", name="Notebook Empty 2", sources=())
    context["source_notebooks"] = [nb1, nb2]
    context["target_provider"] = MockTargetProvider()


@when('multi-notebook consolidation is executed targeting "Target Notebook"')
def when_consolidate_empty_notebooks(context: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    try:
        result = engine.consolidate_multi_notebooks(
            source_notebooks=context["source_notebooks"],
            target_notebook_name="Target Notebook",
            target_provider=context["target_provider"],
            dry_run=False,
        )
        context["result"] = result
    except ConsolidationError as exc:
        context["error"] = exc


@then("a consolidation error or empty payload notification should be returned gracefully")
def then_empty_handled_gracefully(context: dict[str, Any]) -> None:
    error = context.get("error")
    result = context.get("result")
    is_error_raised = isinstance(error, ConsolidationError)
    is_empty_status = (
        isinstance(result, MultiNotebookConsolidationResult) and result.status == "empty_payload"
    )
    assert is_error_raised or is_empty_status, (
        "Expected ConsolidationError or empty payload status result"
    )
