"""Step definitions for mutation-triggered source compaction, capacity re-packing, and metrics."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import (
    SourceCapacityMetric,
    SourceDocument,
)
from notebookbridge.domain.state import IngestionState
from notebookbridge.services.notebook_compaction import (
    SingleNotebookCompactionEngine,
)

FEATURE_FILE = "../../features/processing_targets/mutation_triggered_compaction.feature"


class MockMutationTargetProvider:
    """Mock TargetProvider tracking document uploads and remote deletions."""

    def __init__(self, call_log: list[str] | None = None) -> None:
        self.call_log: list[str] = call_log if call_log is not None else []
        self.ensured_notebooks: list[str] = []
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.deleted_sources: list[tuple[str, str]] = []

    def target_name(self) -> str:
        return "mock_mutation_target"

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensured_notebooks.append(title)
        self.call_log.append(f"ensure_notebook_exists:{title}")
        return f"remote_nb_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        self.call_log.append(f"upload_document:{document.id}")
        return f"remote_doc_{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.deleted_sources.append((notebook_id, remote_source_id))
        self.call_log.append(f"delete_source:{remote_source_id}")
        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": n, "title": n} for n in self.ensured_notebooks]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []


class MockFailingTargetProvider:
    """Mock TargetProvider simulating mid-mutation upload failure."""

    def __init__(self, fail_on_upload_index: int = 2, call_log: list[str] | None = None) -> None:
        self.call_log: list[str] = call_log if call_log is not None else []
        self.fail_on_upload_index = fail_on_upload_index
        self.upload_count = 0
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.deleted_sources: list[tuple[str, str]] = []

    def target_name(self) -> str:
        return "mock_failing_target"

    def ensure_notebook_exists(self, title: str) -> str:
        self.call_log.append(f"ensure_notebook_exists:{title}")
        return f"remote_nb_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.upload_count += 1
        if self.upload_count == self.fail_on_upload_index:
            self.call_log.append(f"upload_document_failed:{document.id}")
            msg = "Mid-mutation upload failure"
            raise RuntimeError(msg)
        self.uploaded_docs.append((notebook_id, document))
        self.call_log.append(f"upload_document:{document.id}")
        return f"remote_doc_{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.deleted_sources.append((notebook_id, remote_source_id))
        self.call_log.append(f"delete_source:{remote_source_id}")
        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []


# -----------------------------------------------------------------------------
# Scenario 1
# -----------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Compacting and combining a newly added source into an existing under-capacity bundle",
)
def test_compacting_and_combining_newly_added_source() -> None:
    """Scenario 1: Source addition compacts under capacity limit with metrics."""


@given(
    (
        "a target notebook with an existing under-capacity bundle "
        "and a newly added source with boilerplate"
    ),
    target_fixture="scenario_context",
)
def given_target_notebook_with_existing_bundle_and_new_source(tmp_path: Path) -> dict[str, Any]:
    state_file = tmp_path / "state.json"
    state_repo = AtomicJsonStateRepository(state_file)
    initial_state = IngestionState()
    initial_state.register_source(
        source_id="bundle_existing",
        content_hash="hash_existing_200",
        notebooklm_id="remote_bundle_existing",
    )
    state_repo.save(initial_state)

    existing_doc = SourceDocument(
        id="bundle_existing",
        title="Existing Bundle Doc",
        content=" ".join(["existing"] * 200),
    )
    new_doc = SourceDocument(
        id="doc_new",
        title="New Source Doc",
        content="<nav>Navigation Header</nav>\n\n"
        + " ".join(["content"] * 150)
        + "\n\n<footer>Footer Notice</footer>",
    )
    call_log: list[str] = []
    target_provider = MockMutationTargetProvider(call_log=call_log)
    engine = SingleNotebookCompactionEngine(
        state_repository=state_repo,
        call_log=call_log,
    )
    engine.register_notebook("Target Notebook", [existing_doc])
    return {
        "engine": engine,
        "state_repo": state_repo,
        "state_file": state_file,
        "target_provider": target_provider,
        "call_log": call_log,
        "existing_doc": existing_doc,
        "new_doc": new_doc,
        "notebook_name": "Target Notebook",
        "archive_dir": tmp_path / "archives",
    }


@when("a source addition mutation runs with max_words_per_bundle capacity remaining")
def when_source_addition_mutation_runs(scenario_context: dict[str, Any]) -> None:
    engine: SingleNotebookCompactionEngine = scenario_context["engine"]
    provider = scenario_context["target_provider"]
    new_doc = scenario_context["new_doc"]
    notebook_name = scenario_context["notebook_name"]
    result = engine.apply_source_mutations(
        notebook_name=notebook_name,
        added_or_updated=[new_doc],
        target_provider=provider,
        archive_dir=scenario_context["archive_dir"],
        max_words=1000,
    )
    scenario_context["result"] = result


@then(
    "the added source is compacted into a re-packed ConsolidatedSource bundle and reports "
    "before/after word counts, mutation counts, and per-source size and capacity metrics"
)
def then_added_source_compacted_with_metrics(scenario_context: dict[str, Any]) -> None:
    result = scenario_context["result"]
    state_repo = scenario_context["state_repo"]

    # 1. Compacts into 1 ConsolidatedSource bundle under max_words=1000
    assert len(result.consolidated_sources) == 1
    bundle = result.consolidated_sources[0]
    assert bundle.word_count <= 1000
    assert "existing" in bundle.content
    assert "content" in bundle.content
    assert "<nav>" not in bundle.content
    assert "<footer>" not in bundle.content

    # 2. StateEntry.notebooklm_id stores the returned remote_source_id (not notebook_name)
    saved_state = state_repo.load()
    bundle_entry = saved_state.get_entry(bundle.id)
    assert bundle_entry is not None
    assert bundle_entry.notebooklm_id.startswith("remote_doc_")
    assert bundle_entry.notebooklm_id != scenario_context["notebook_name"]

    # Active SourceDocument entry is persisted with logical_hash and bundle remote ID
    doc_entry = saved_state.get_entry("doc_new")
    assert doc_entry is not None
    assert doc_entry.notebooklm_id.startswith("remote_doc_")
    assert doc_entry.logical_hash is not None

    # Pre-mutation backup in Phase 0 preserves base sources
    assert result.backup_path is not None
    assert result.backup_path.exists()
    backup_files = [f.name for f in result.backup_path.glob("*.md")]
    assert "bundle_existing.md" in backup_files

    # 3. before_source_metrics / after_bundle_metrics record metrics
    assert len(result.before_source_metrics) >= 2
    for m in result.before_source_metrics:
        assert m.word_count > 0
        assert m.byte_size > 0
        assert m.capacity_limit_words == 1000
        assert m.capacity_used_pct > 0.0
        assert m.remaining_capacity_words >= 0

    assert len(result.after_bundle_metrics) == 1
    after_m = result.after_bundle_metrics[0]
    assert after_m.word_count > 0
    assert after_m.byte_size > 0
    assert after_m.capacity_limit_words == 1000
    assert after_m.capacity_used_pct > 0.0

    # Guard capacity_limit_words <= 0 without ZeroDivisionError
    zero_m = SourceCapacityMetric.from_document(scenario_context["new_doc"], capacity_limit_words=0)
    assert zero_m.capacity_used_pct == 0.0
    assert zero_m.remaining_capacity_words == 0

    # 4. Mutation metrics
    assert result.mutation_metrics.added_count == 1
    assert result.mutation_metrics.updated_count == 0
    assert result.mutation_metrics.deleted_count == 0

    # 5. format_metrics_summary()
    summary = result.format_metrics_summary()
    assert "Original Words:" in summary
    assert "Compacted Words:" in summary
    assert "added=1" in summary
    assert "Before Sources:" in summary
    assert "After Bundles:" in summary

    # 6. Pre-existing remote ID of re-packed base_sources is pruned in Phase 2
    provider = scenario_context["target_provider"]
    deleted_remote_ids = [rem_id for _nb_id, rem_id in provider.deleted_sources]
    assert "remote_bundle_existing" in deleted_remote_ids

    # 7. Re-ingesting a tracked source with whitespace/CRLF drift short-circuits as no-op
    engine: SingleNotebookCompactionEngine = scenario_context["engine"]
    uploads_before = len(provider.uploaded_docs)
    deletes_before = len(provider.deleted_sources)
    drifted_doc = SourceDocument(
        id="doc_new",
        title="New Source Doc",
        content=scenario_context["new_doc"].content.replace("\n", "\r\n").replace(" ", "  ")
        + "   ",
    )
    noop_result = engine.apply_source_mutations(
        notebook_name=scenario_context["notebook_name"],
        added_or_updated=[drifted_doc],
        target_provider=provider,
        archive_dir=scenario_context["archive_dir"],
        max_words=1000,
    )
    assert noop_result.mutation_metrics.unchanged_skipped_count == 1
    assert noop_result.changes_needed is False
    assert noop_result.is_optimal is True
    assert noop_result.remote_synced is False
    assert len(provider.uploaded_docs) == uploads_before
    assert len(provider.deleted_sources) == deletes_before


# -----------------------------------------------------------------------------
# Scenario 2
# -----------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Re-compacting and re-packing remaining sources after version replacement or deletion",
)
def test_recompacting_and_repacking_after_replacement_or_deletion() -> None:
    """Scenario 2: Source replacement and deletion re-packs cleanly with Phase 2 prune."""


@given(
    "a target notebook containing three synced sources across bundles",
    target_fixture="scenario_context",
)
def given_target_notebook_with_three_synced_sources(tmp_path: Path) -> dict[str, Any]:
    state_file = tmp_path / "state.json"
    state_repo = AtomicJsonStateRepository(state_file)
    initial_state = IngestionState()
    initial_state.register_source(
        source_id="doc_v1",
        content_hash="hash_v1",
        notebooklm_id="remote_doc_v1",
        url="https://example.com/docs/guide_v1",
    )
    initial_state.register_source(
        source_id="doc_deleted",
        content_hash="hash_deleted",
        notebooklm_id="remote_doc_deleted",
    )
    initial_state.register_source(
        source_id="doc_keep",
        content_hash="hash_keep",
        notebooklm_id="remote_doc_keep",
    )
    state_repo.save(initial_state)

    doc_v1 = SourceDocument(
        id="doc_v1",
        title="Guide v1",
        content="Guide version one content baseline text with initial details.",
        url="https://example.com/docs/guide_v1",
    )
    doc_deleted = SourceDocument(
        id="doc_deleted",
        title="Doc Deleted",
        content="Obsolete content that will be deleted from active set.",
    )
    doc_keep = SourceDocument(
        id="doc_keep",
        title="Doc Keep",
        content="Persistent reference content to remain active in notebook.",
    )
    call_log: list[str] = []
    target_provider = MockMutationTargetProvider(call_log=call_log)
    engine = SingleNotebookCompactionEngine(
        state_repository=state_repo,
        call_log=call_log,
    )
    engine.register_notebook("Target Notebook", [doc_v1, doc_deleted, doc_keep])
    return {
        "engine": engine,
        "state_repo": state_repo,
        "state_file": state_file,
        "target_provider": target_provider,
        "call_log": call_log,
        "doc_v1": doc_v1,
        "doc_deleted": doc_deleted,
        "doc_keep": doc_keep,
        "notebook_name": "Target Notebook",
        "archive_dir": tmp_path / "archives",
    }


@when("one source is replaced by a newer version and another source is deleted")
def when_one_source_replaced_and_another_deleted(scenario_context: dict[str, Any]) -> None:
    engine: SingleNotebookCompactionEngine = scenario_context["engine"]
    provider = scenario_context["target_provider"]
    notebook_name = scenario_context["notebook_name"]

    doc_v2 = SourceDocument(
        id="doc_v2",
        title="Guide v2",
        content="Guide version two upgraded content with refreshed instructions.",
        url="https://example.com/docs/guide_v1",
    )
    scenario_context["doc_v2"] = doc_v2
    result = engine.apply_source_mutations(
        notebook_name=notebook_name,
        added_or_updated=[doc_v2],
        removed_source_ids=["doc_deleted"],
        target_provider=provider,
        archive_dir=scenario_context["archive_dir"],
        max_words=2000,
    )
    scenario_context["result"] = result


@then(
    "the remaining active sources are re-compacted without the deleted or superseded content "
    "and report updated, deleted, and per-source capacity metrics"
)
def then_remaining_sources_recompacted(scenario_context: dict[str, Any]) -> None:
    result = scenario_context["result"]
    provider = scenario_context["target_provider"]
    state_repo = scenario_context["state_repo"]

    # Content verification: doc_v2 and doc_keep present; doc_v1 and doc_deleted absent
    combined_content = "\n".join(b.content for b in result.consolidated_sources)
    assert "Guide version two upgraded content" in combined_content
    assert "Persistent reference content to remain active" in combined_content
    assert "version one content baseline" not in combined_content
    assert "Obsolete content that will be deleted" not in combined_content

    # Metrics verification
    assert result.mutation_metrics.updated_count == 1
    assert result.mutation_metrics.deleted_count == 1
    assert len(result.before_source_metrics) >= 3
    assert len(result.after_bundle_metrics) >= 1

    # Uploads Phase 1 and deletes obsolete remote IDs (including re-packed base_sources) in Phase 2
    assert len(provider.uploaded_docs) >= 1
    deleted_remote_ids = [rem_id for _nb_id, rem_id in provider.deleted_sources]
    assert "remote_doc_deleted" in deleted_remote_ids
    assert "remote_doc_v1" in deleted_remote_ids
    assert "remote_doc_keep" in deleted_remote_ids

    # Removing a nonexistent source ID does not increment deleted_count and short-circuits
    engine: SingleNotebookCompactionEngine = scenario_context["engine"]
    uploads_before = len(provider.uploaded_docs)
    deletes_before = len(provider.deleted_sources)
    missing_rem_res = engine.apply_source_mutations(
        notebook_name=scenario_context["notebook_name"],
        removed_source_ids=["nonexistent_source_id"],
        target_provider=provider,
        archive_dir=scenario_context["archive_dir"],
        max_words=2000,
    )
    assert missing_rem_res.mutation_metrics.deleted_count == 0
    assert missing_rem_res.changes_needed is False
    assert missing_rem_res.is_optimal is True
    assert len(provider.uploaded_docs) == uploads_before
    assert len(provider.deleted_sources) == deletes_before

    # Check state persistence including URL and logical_hash on active documents
    saved_state = state_repo.load()
    assert not saved_state.has_source("doc_deleted")
    assert not saved_state.has_source("doc_v1")
    v2_entry = saved_state.get_entry("doc_v2")
    assert v2_entry is not None
    assert v2_entry.url == "https://example.com/docs/guide_v1"
    assert v2_entry.logical_hash is not None
    assert v2_entry.notebooklm_id.startswith("remote_doc_")
    keep_entry = saved_state.get_entry("doc_keep")
    assert keep_entry is not None
    assert keep_entry.logical_hash is not None

    # Pre-mutation backup in Phase 0 preserves all base sources (including deleted/superseded)
    assert result.backup_path is not None
    assert result.backup_path.exists()
    backup_files = [f.name for f in result.backup_path.glob("*.md")]
    assert "doc_v1.md" in backup_files
    assert "doc_deleted.md" in backup_files
    assert "doc_keep.md" in backup_files


# -----------------------------------------------------------------------------
# Scenario 3
# -----------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Preserving existing remote bundles if compacted replacement upload fails",
)
def test_preserving_existing_remote_bundles_on_upload_failure() -> None:
    """Scenario 3: Mid-mutation failure leaves remote sources intact and state uncorrupted."""


@given(
    "a target provider whose upload_document call fails mid-mutation",
    target_fixture="scenario_context",
)
def given_target_provider_failing_upload(tmp_path: Path) -> dict[str, Any]:
    state_file = tmp_path / "state.json"
    state_repo = AtomicJsonStateRepository(state_file)
    initial_state = IngestionState()
    initial_state.register_source(
        source_id="existing_bundle_1",
        content_hash="hash_1",
        notebooklm_id="remote_existing_1",
    )
    initial_state.register_source(
        source_id="existing_bundle_2",
        content_hash="hash_2",
        notebooklm_id="remote_existing_2",
    )
    state_repo.save(initial_state)

    doc1 = SourceDocument(id="doc1", title="Doc 1", content=" ".join(["word1"] * 40))
    doc2 = SourceDocument(id="doc2", title="Doc 2", content=" ".join(["word2"] * 40))

    call_log: list[str] = []
    target_provider = MockFailingTargetProvider(fail_on_upload_index=2, call_log=call_log)
    engine = SingleNotebookCompactionEngine(
        state_repository=state_repo,
        call_log=call_log,
    )
    engine.register_notebook("Failing Notebook", [doc1, doc2])
    return {
        "engine": engine,
        "state_repo": state_repo,
        "state_file": state_file,
        "target_provider": target_provider,
        "call_log": call_log,
        "notebook_name": "Failing Notebook",
        "doc1": doc1,
        "doc2": doc2,
        "initial_state_content": state_file.read_text(encoding="utf-8"),
        "archive_dir": tmp_path / "archives",
    }


@when("mutation-triggered compaction runs")
def when_mutation_compaction_runs(scenario_context: dict[str, Any]) -> None:
    engine: SingleNotebookCompactionEngine = scenario_context["engine"]
    provider = scenario_context["target_provider"]
    notebook_name = scenario_context["notebook_name"]

    mutation_doc = SourceDocument(
        id="mutation_doc",
        title="Mutation Doc",
        content=" ".join(["mutated"] * 40),
    )
    with pytest.raises(RuntimeError, match="Mid-mutation upload failure"):
        engine.apply_source_mutations(
            notebook_name=notebook_name,
            added_or_updated=[mutation_doc],
            target_provider=provider,
            archive_dir=scenario_context["archive_dir"],
            max_words=50,
            obsolete_remote_ids=["remote_existing_1", "remote_existing_2"],
        )


@then("obsolete remote sources are not deleted and state.json is not corrupted")
def then_obsolete_sources_not_deleted_and_state_uncorrupted(
    scenario_context: dict[str, Any],
) -> None:
    provider = scenario_context["target_provider"]
    state_file: Path = scenario_context["state_file"]
    initial_content = scenario_context["initial_state_content"]

    # delete_source was NEVER called (0 calls)
    assert len(provider.deleted_sources) == 0

    # state.json on disk remains identical to pre-mutation state
    current_content = state_file.read_text(encoding="utf-8")
    assert current_content == initial_content
