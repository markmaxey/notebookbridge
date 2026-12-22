"""pytest-bdd step definitions for Iteration 3 WS-1 follow-up bug fixes."""

from __future__ import annotations

import errno
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.audio_studio import TranscriptSegment
from notebookbridge.domain.citation_lineage import CitationLinkType
from notebookbridge.domain.exceptions import ConsolidationError, StateError
from notebookbridge.domain.models import ContextMetadata, Notebook, SourceDocument
from notebookbridge.services.citation_service import (
    DIRECT_MATCH_THRESHOLD,
    CitationVerificationService,
)
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    validate_merge_destination_name,
)

scenarios("../../features/core_domain/iter3_ws1_followups.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("an AtomicWatchlistRepository backed by an existing watchlist file")
def given_watchlist_repo_with_file(context: dict[str, Any], tmp_path: Path) -> None:
    watchlist_file = tmp_path / "watchlist.json"
    watchlist_file.write_text('{"entries": []}', encoding="utf-8")
    context["watchlist_file"] = watchlist_file
    context["repo"] = AtomicWatchlistRepository(file_path=watchlist_file)


@when("load_entries encounters a non-ENOENT PermissionError")
def when_load_entries_permission_error(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    with (
        patch.object(Path, "open", side_effect=PermissionError(errno.EACCES, "denied")),
        pytest.raises(StateError) as exc_info,
    ):
        repo.load_entries()
    context["entries_exc"] = exc_info.value


@then("load_entries should raise StateError")
def then_load_entries_raises_state_error(context: dict[str, Any]) -> None:
    assert isinstance(context["entries_exc"], StateError)
    assert "Failed to read watchlist repository file" in str(context["entries_exc"])


@when("load_entries encounters an ENOENT OSError")
def when_load_entries_enoent(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    with patch.object(Path, "open", side_effect=OSError(errno.ENOENT, "missing")):
        context["entries_enoent_result"] = repo.load_entries()


@then("load_entries should return an empty list")
def then_load_entries_returns_empty(context: dict[str, Any]) -> None:
    assert context["entries_enoent_result"] == []


@when("load_entries encounters invalid UTF-8 bytes")
def when_load_entries_invalid_utf8(context: dict[str, Any]) -> None:
    watchlist_file: Path = context["watchlist_file"]
    repo: AtomicWatchlistRepository = context["repo"]
    watchlist_file.write_bytes(b"\xff\xfe\x00invalid")
    with pytest.raises(StateError) as exc_info:
        repo.load_entries()
    context["entries_corrupt_exc"] = exc_info.value


@then("load_entries should raise StateError mentioning corruption")
def then_load_entries_raises_corrupt_state_error(context: dict[str, Any]) -> None:
    assert isinstance(context["entries_corrupt_exc"], StateError)
    assert "corrupted or invalid JSON" in str(context["entries_corrupt_exc"])


@given("an AtomicWatchlistRepository with a saved baseline snapshot")
def given_watchlist_repo_with_baseline(context: dict[str, Any], tmp_path: Path) -> None:
    watchlist_file = tmp_path / "watchlist.json"
    repo = AtomicWatchlistRepository(file_path=watchlist_file)
    repo.save_baseline("entry-1", "baseline content")
    context["repo"] = repo


@when("load_baseline encounters a non-ENOENT PermissionError")
def when_load_baseline_permission_error(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    with (
        patch.object(Path, "read_text", side_effect=PermissionError(errno.EACCES, "denied")),
        pytest.raises(StateError) as exc_info,
    ):
        repo.load_baseline("entry-1")
    context["baseline_exc"] = exc_info.value


@then("load_baseline should raise StateError")
def then_load_baseline_raises_state_error(context: dict[str, Any]) -> None:
    assert isinstance(context["baseline_exc"], StateError)
    assert "Failed to read watchlist baseline snapshot" in str(context["baseline_exc"])


@when("load_baseline encounters an ENOENT OSError")
def when_load_baseline_enoent(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    with patch.object(Path, "read_text", side_effect=OSError(errno.ENOENT, "missing")):
        context["baseline_enoent_result"] = repo.load_baseline("entry-1")


@then("load_baseline should return None")
def then_load_baseline_returns_none(context: dict[str, Any]) -> None:
    assert context["baseline_enoent_result"] is None


@when("load_baseline reads a missing entry id")
def when_load_baseline_missing(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    context["baseline_enoent_result"] = repo.load_baseline("does-not-exist")


@given("a CitationVerificationService and source document with five distinct words")
def given_citation_service_and_source(context: dict[str, Any]) -> None:
    context["service"] = CitationVerificationService()
    context["source_five"] = SourceDocument(
        source_id="src-5",
        title="Five Words",
        content="alpha beta gamma delta epsilon",
        metadata=ContextMetadata(source_url="https://example.com/five"),
    )
    context["source_four"] = SourceDocument(
        source_id="src-4",
        title="Four Words",
        content="alpha beta gamma delta",
        metadata=ContextMetadata(source_url="https://example.com/four"),
    )


@when("building a lineage graph for a transcript segment with exact 0.8 similarity")
def when_build_graph_exact_threshold(context: dict[str, Any]) -> None:
    service: CitationVerificationService = context["service"]
    seg = TranscriptSegment("Host", 0.0, 1.0, "alpha beta gamma delta")
    sim = service.compute_similarity(seg.text, context["source_five"].content)
    assert sim == DIRECT_MATCH_THRESHOLD == 0.8
    context["graph_exact"] = service.build_lineage_graph([seg], [context["source_five"]])


@then("the citation edge should have link_type DIRECT_MATCH and confidence_score 0.8")
def then_edge_is_direct_match(context: dict[str, Any]) -> None:
    edges = context["graph_exact"].edges
    assert len(edges) == 1
    assert edges[0].link_type == CitationLinkType.DIRECT_MATCH
    assert edges[0].confidence_score == 0.8


@when("building a lineage graph for a transcript segment with 0.75 similarity")
def when_build_graph_below_threshold(context: dict[str, Any]) -> None:
    service: CitationVerificationService = context["service"]
    seg = TranscriptSegment("Host", 0.0, 1.0, "alpha beta gamma")
    sim = service.compute_similarity(seg.text, context["source_four"].content)
    assert sim == 0.75
    context["graph_below"] = service.build_lineage_graph([seg], [context["source_four"]])


@then("the citation edge should have link_type PARAPHRASED and confidence_score 0.75")
def then_edge_is_paraphrased(context: dict[str, Any]) -> None:
    edges = context["graph_below"].edges
    assert len(edges) == 1
    assert edges[0].link_type == CitationLinkType.PARAPHRASED
    assert edges[0].confidence_score == 0.75


@when("validating empty and whitespace-only merge destination names")
def when_validate_blank_dest_names(context: dict[str, Any]) -> None:
    context["blank_results"] = [
        (
            candidate,
            allow_overwrite,
            validate_merge_destination_name(
                candidate,
                selected_source_titles=["Alpha"],
                existing_titles=["Beta"],
                allow_overwrite=allow_overwrite,
            ),
        )
        for candidate in ("", "   ", "\t\n ")
        for allow_overwrite in (False, True)
    ]


@then("every blank destination name should return invalid with empty suggestion")
def then_blank_dest_names_invalid(context: dict[str, Any]) -> None:
    for candidate, allow_overwrite, outcome in context["blank_results"]:
        assert outcome == (False, ""), (
            f"Expected (False, '') for {candidate!r} (allow_overwrite={allow_overwrite}), "
            f"got {outcome!r}"
        )


@when("validating a padded valid merge destination name")
def when_validate_padded_dest_name(context: dict[str, Any]) -> None:
    context["padded_result"] = validate_merge_destination_name(
        "  Combined Research  ",
        selected_source_titles=["Alpha"],
        existing_titles=["Beta"],
    )


@then("the valid destination name should be returned stripped")
def then_padded_dest_name_stripped(context: dict[str, Any]) -> None:
    assert context["padded_result"] == (True, "Combined Research")


@given("a MultiNotebookConsolidationEngine and a sample source notebook")
def given_consolidation_engine_and_notebook(context: dict[str, Any]) -> None:
    context["engine"] = MultiNotebookConsolidationEngine()
    context["notebook"] = Notebook(
        id="nb-1",
        name="Alpha",
        sources=[SourceDocument(id="s-1", title="Doc 1", content="hello world")],
    )


@when("consolidating into a whitespace-only destination name with collision checks enabled")
def when_consolidate_whitespace_dest(context: dict[str, Any]) -> None:
    engine: MultiNotebookConsolidationEngine = context["engine"]
    with pytest.raises(ConsolidationError) as exc_info:
        engine.consolidate_multi_notebooks(
            source_notebooks=[context["notebook"]],
            target_notebook_name="   ",
            existing_destination_titles=["Existing"],
        )
    context["consolidation_exc"] = exc_info.value


@then("ConsolidationError should mention empty or whitespace-only")
def then_consolidation_error_mentions_whitespace(context: dict[str, Any]) -> None:
    msg = str(context["consolidation_exc"]).lower()
    assert "empty" in msg
    assert "whitespace" in msg
