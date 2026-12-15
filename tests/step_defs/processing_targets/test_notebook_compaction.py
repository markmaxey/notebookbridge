"""Step definitions for single-notebook resource compaction engine."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    SingleNotebookCompactionEngine,
)

scenarios("../../features/processing_targets/notebook_compaction.feature")


class MockTargetProvider:
    """Mock TargetProvider for tracking calls and uploaded documents."""

    def __init__(self, call_log: list[str] | None = None) -> None:
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.ensured_notebooks: list[str] = []
        self.call_log: list[str] = call_log if call_log is not None else []

    def target_name(self) -> str:
        return "mock_provider"

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensured_notebooks.append(title)
        self.call_log.append(f"ensure_notebook_exists:{title}")
        return f"remote_id_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        self.call_log.append(f"upload_document:{document.id}")
        return f"remote_doc_{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": n, "title": n} for n in self.ensured_notebooks]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.call_log.append(f"delete_source:{notebook_id}:{remote_source_id}")
        return True


@pytest.fixture
def context() -> dict[str, Any]:
    call_log: list[str] = []
    engine = SingleNotebookCompactionEngine(call_log=call_log)
    provider = MockTargetProvider(call_log=call_log)
    return {
        "engine": engine,
        "target_provider": provider,
        "call_log": call_log,
    }


# Given steps
@given(
    parsers.parse(
        'an existing notebook "{notebook_name}" with uncompacted source documents '
        "containing layout noise and duplicate paragraphs"
    )
)
def given_uncompacted_notebook(context: dict[str, Any], notebook_name: str) -> None:
    context["notebook_name"] = notebook_name
    doc1 = SourceDocument(
        id="doc_1",
        title="Research Paper 1",
        content=(
            "<nav>Main Navigation Menu</nav>\n"
            "Cookie Policy: We use cookies to track user data.\n\n"
            "Quantum computing leverages superposition and entanglement to perform "
            "complex computations.\n\n"
            "This is a shared paragraph appearing in multiple places across sources.\n\n"
            "<footer>Copyright 2026. All rights reserved.</footer>"
        ),
    )
    doc2 = SourceDocument(
        id="doc_2",
        title="Research Paper 2",
        content=(
            "Quantum computing leverages superposition and entanglement to perform "
            "complex computations.\n\n"
            "This is a shared paragraph appearing in multiple places across sources.\n\n"
            "Superconducting qubits operate at cryogenic temperatures.\n\n"
            "All rights reserved."
        ),
    )
    docs = [doc1, doc2]
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook(notebook_name, docs)


@given(parsers.parse('an existing notebook "{notebook_name}" with {count:d} source documents'))
def given_notebook_with_n_documents(
    context: dict[str, Any], notebook_name: str, count: int
) -> None:
    context["notebook_name"] = notebook_name
    docs: list[SourceDocument] = []
    for i in range(1, count + 1):
        doc = SourceDocument(
            id=f"legal_doc_{i}",
            title=f"Legal Brief {i}",
            content=(
                f"# Legal Brief {i}\n\n"
                f"This is legal case analysis clause number {i}.\n\n"
                "Cookie Policy: Terms and conditions apply.\n\n"
                "Duplicate boilerplate legal clause appearing in all documents."
            ),
        )
        docs.append(doc)
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook(notebook_name, docs)


@given(parsers.parse('an existing notebook "{notebook_name}"'))
def given_existing_notebook(context: dict[str, Any], notebook_name: str) -> None:
    context["notebook_name"] = notebook_name
    doc1 = SourceDocument(
        id="spec_1",
        title="Spec 1",
        content=(
            "System architecture overview.\n\nCookie Policy: Notice.\n\nRepeated spec description."
        ),
    )
    doc2 = SourceDocument(
        id="spec_2",
        title="Spec 2",
        content=(
            "API endpoint documentation.\n\nRepeated spec description.\n\nAll rights reserved."
        ),
    )
    docs = [doc1, doc2]
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook(notebook_name, docs)


@given(
    parsers.parse(
        'an existing notebook "{notebook_name}" whose sources contain zero boilerplate '
        "or redundancy"
    )
)
def given_optimal_notebook(context: dict[str, Any], notebook_name: str) -> None:
    context["notebook_name"] = notebook_name
    doc1 = SourceDocument(
        id="optimal_1",
        title="Optimal Source 1",
        content="Unique paragraph A describing clean system specification.",
    )
    docs = [doc1]
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook(notebook_name, docs)


# When steps
@when("single-notebook compaction is executed")
def when_execute_single_notebook_compaction(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    notebook_name: str = context["notebook_name"]
    provider = context["target_provider"]
    archive_dir = tmp_path / "archives"

    result = engine.compact_notebook(
        notebook_name=notebook_name,
        target_provider=provider,
        dry_run=False,
        archive_dir=archive_dir,
    )
    context["result"] = result


@when("notebook compaction is executed")
def when_execute_notebook_compaction(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    notebook_name: str = context["notebook_name"]
    provider = context["target_provider"]
    archive_dir = tmp_path / "archives"

    result = engine.compact_notebook(
        notebook_name=notebook_name,
        target_provider=provider,
        dry_run=False,
        archive_dir=archive_dir,
    )
    context["result"] = result


@when("single-notebook compaction is executed with dry-run mode enabled")
def when_execute_compaction_dry_run(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    notebook_name: str = context["notebook_name"]
    provider = context["target_provider"]
    archive_dir = tmp_path / "archives"

    result = engine.compact_notebook(
        notebook_name=notebook_name,
        target_provider=provider,
        dry_run=True,
        archive_dir=archive_dir,
    )
    context["result"] = result


# Then steps
@then("web boilerplate noise and duplicate paragraphs across sources should be stripped")
def then_boilerplate_and_duplicates_stripped(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    assert result.changes_needed is True
    for bundle in result.consolidated_sources:
        assert "<nav>" not in bundle.content
        assert "<footer>" not in bundle.content
        assert "Cookie Policy" not in bundle.content
        assert "All rights reserved." not in bundle.content

    all_content = "\n\n".join(b.content for b in result.consolidated_sources)
    dup_phrase = "This is a shared paragraph appearing in multiple places across sources."
    assert all_content.count(dup_phrase) <= 1


@then("the remaining content should be re-bundled into capacity-optimized consolidated sources")
def then_rebundled_into_consolidated_sources(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    assert len(result.consolidated_sources) > 0
    for bundle in result.consolidated_sources:
        assert "Quantum computing" in bundle.content or "Superconducting qubits" in bundle.content


@then("updated consolidated sources should be synced to target notebook via TargetProvider")
def then_synced_to_target_provider(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    provider: MockTargetProvider = context["target_provider"]
    assert result.remote_synced is True
    assert len(provider.uploaded_docs) > 0
    assert provider.ensured_notebooks == [context["notebook_name"]]


@then(
    "a local timestamped backup of original Markdown sources should be created "
    "in the local archive directory"
)
def then_backup_created_in_archive_dir(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    assert result.backup_path is not None
    assert result.backup_path.exists()
    assert result.backup_path.is_dir()

    backed_up_files = list(result.backup_path.glob("*.md"))
    assert len(backed_up_files) == len(context["documents"])


@then("before any remote source deletion or update occurs")
def then_before_remote_deletion_or_update(context: dict[str, Any]) -> None:
    call_log: list[str] = context["call_log"]
    assert "local_backup_created" in call_log
    backup_idx = call_log.index("local_backup_created")

    upload_indices = [i for i, entry in enumerate(call_log) if entry.startswith("upload_document")]
    if upload_indices:
        assert backup_idx < min(upload_indices), "Backup was not created before remote upload!"


@then("estimated word count savings and bundle count reduction stats should be generated")
def then_dry_run_stats_generated(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    assert result.original_word_count > 0
    assert result.word_count_savings >= 0
    assert result.original_source_count == len(context["documents"])
    assert result.compacted_bundle_count > 0


@then("no remote notebook modification or state store updates should occur")
def then_no_remote_modification_or_state_updates(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    provider: MockTargetProvider = context["target_provider"]
    assert result.remote_synced is False
    assert result.state_updated is False
    assert len(provider.uploaded_docs) == 0
    assert result.backup_path is None


@then("the engine should report zero compaction changes needed")
def then_report_zero_changes_needed(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    assert result.changes_needed is False
    assert result.is_optimal is True
    assert result.word_count_savings == 0
    assert result.bundle_count_reduction == 0


@then("existing target notebook sources should remain untouched")
def then_sources_remain_untouched(context: dict[str, Any]) -> None:
    result: CompactionResult = context["result"]
    provider: MockTargetProvider = context["target_provider"]
    assert result.remote_synced is False
    assert len(provider.uploaded_docs) == 0
