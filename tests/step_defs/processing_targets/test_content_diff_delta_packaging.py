"""Step definitions for 27.2 Content Diff Analyzer & Delta Digest Packaging."""

from __future__ import annotations

import re
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ConsolidationError, ValidationError
from notebookbridge.domain.models import ConsolidatedSource, ContentHash
from notebookbridge.domain.watchlist import ContentDelta, SourceChangeStatus
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer

scenarios("../../features/processing_targets/content_diff_delta_packaging.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Test scenario context dictionary."""
    return {}


# ---------------------------------------------------------------------------
# Scenario 1: Computing structured added, modified, and removed section diffs
# ---------------------------------------------------------------------------


@given(
    "a baseline Markdown document and an updated version with added, modified, and removed sections"
)
def given_baseline_and_updated_markdown(context: dict[str, Any]) -> None:
    context["baseline"] = (
        "# Overview\n"
        "System architecture overview text.\n\n"
        "# Legacy Section\n"
        "This section will be removed.\n\n"
        "# Core Features\n"
        "Original feature set.\n"
    )
    context["updated"] = (
        "# Overview\n"
        "System architecture overview text.\n\n"
        "# Core Features\n"
        "Updated and expanded feature set.\n\n"
        "# New Additions\n"
        "Brand new capabilities introduced.\n"
    )
    context["entry_id"] = "source-entry-1"
    context["target_uri"] = "https://example.com/docs"
    context["title"] = "Architecture Spec"


@when("ContentDiffAnalyzer computes the delta between baseline and updated content")
def when_compute_delta_sections(context: dict[str, Any]) -> None:
    # CPU guard validation checks
    with pytest.raises((ConsolidationError, ValidationError)):
        ContentDiffAnalyzer(max_diff_lines=0)
    with pytest.raises((ConsolidationError, ValidationError)):
        ContentDiffAnalyzer(max_diff_lines=-5)

    analyzer = ContentDiffAnalyzer(max_diff_lines=10_000)
    delta = analyzer.compute_delta(
        entry_id=context["entry_id"],
        target_uri=context["target_uri"],
        title=context["title"],
        baseline_text=context["baseline"],
        current_text=context["updated"],
    )
    context["delta"] = delta

    # Truncation guard verification: oversized text truncated cleanly
    small_analyzer = ContentDiffAnalyzer(max_diff_lines=4)
    truncated_delta = small_analyzer.compute_delta(
        entry_id="truncated-entry",
        target_uri="https://example.com/truncated",
        title="Truncated Spec",
        baseline_text=context["baseline"],
        current_text=context["updated"],
    )
    context["truncated_delta"] = truncated_delta

    # New source verification: None baseline
    new_delta = analyzer.compute_delta(
        entry_id="new-entry",
        target_uri="https://example.com/new",
        title="New Spec",
        baseline_text=None,
        current_text=context["updated"],
    )
    context["new_delta"] = new_delta


@then(
    "the resulting ContentDelta should categorize added_sections, "
    "modified_sections, and removed_sections accurately with has_changes=True"
)
def then_categorize_sections_accurately(context: dict[str, Any]) -> None:
    delta: ContentDelta = context["delta"]
    assert delta.has_changes is True
    assert delta.change_status == SourceChangeStatus.MODIFIED

    # Verify added sections
    added_headings = [s.heading for s in delta.added_sections]
    assert "New Additions" in added_headings
    for s in delta.added_sections:
        assert s.change_type == "added"
        assert s.previous_text == ""
        assert s.current_text != ""

    # Verify modified sections
    modified_headings = [s.heading for s in delta.modified_sections]
    assert "Core Features" in modified_headings
    for s in delta.modified_sections:
        assert s.change_type == "modified"
        assert s.previous_text != ""
        assert s.current_text != ""
        assert s.previous_text != s.current_text

    # Verify removed sections
    removed_headings = [s.heading for s in delta.removed_sections]
    assert "Legacy Section" in removed_headings
    for s in delta.removed_sections:
        assert s.change_type == "removed"
        assert s.previous_text != ""
        assert s.current_text == ""

    # Unchanged section must not appear in any diff collection
    assert "Overview" not in added_headings
    assert "Overview" not in modified_headings
    assert "Overview" not in removed_headings

    # Unified diff present
    assert delta.unified_diff != ""

    # Truncated delta verification
    assert context["truncated_delta"].has_changes is True

    # New delta verification
    new_delta: ContentDelta = context["new_delta"]
    assert new_delta.has_changes is True
    assert new_delta.change_status == SourceChangeStatus.NEW
    assert len(new_delta.added_sections) > 0
    assert len(new_delta.modified_sections) == 0
    assert len(new_delta.removed_sections) == 0

    # Fenced code block comments must not be split as Markdown headings
    fenced_delta = ContentDiffAnalyzer().compute_delta(
        entry_id="fence-entry",
        target_uri="https://example.com/fence",
        title="Code Fence Spec",
        baseline_text="# Guide\n```python\n# not a heading\nx = 1\n```\n",
        current_text="# Guide\n```python\n# not a heading\nx = 2\n```\n",
    )
    assert [s.heading for s in fenced_delta.modified_sections] == ["Guide"]
    assert not fenced_delta.added_sections


# ---------------------------------------------------------------------------
# Scenario 2: Packaging detected changes into a focused What's New delta bundle
# ---------------------------------------------------------------------------


@given("one or more ContentDelta objects with detected changes")
def given_content_deltas_with_changes(context: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()
    d1 = analyzer.compute_delta(
        entry_id="doc-1",
        target_uri="https://example.com/api",
        title="API Reference",
        baseline_text="# API\nVersion 1.0\n",
        current_text="# API\nVersion 2.0\n\n# Deprecations\nEndpoints removed.\n",
    )
    d2 = analyzer.compute_delta(
        entry_id="doc-2",
        target_uri="https://example.com/guide",
        title="User Guide",
        baseline_text=None,
        current_text="# Guide\nGetting started with the tool.\n",
    )
    context["deltas"] = [d1, d2]


@when("ContentDiffAnalyzer packages the deltas into What's New bundles under a max_words cap")
def when_package_deltas_into_bundles(context: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()

    # Boundary check for max_words <= 0
    with pytest.raises(ConsolidationError):
        analyzer.package_delta_bundles(context["deltas"], max_words=0)
    with pytest.raises(ConsolidationError):
        analyzer.package_delta_bundles(context["deltas"], max_words=-50)

    bundles = analyzer.package_delta_bundles(
        context["deltas"],
        notebook_name="Engineering Knowledge",
        max_words=500_000,
    )
    context["bundles"] = bundles


@then(
    "the produced ConsolidatedSource bundles should include change headers, "
    "diff excerpts, and valid SHA-256 ContentHash values"
)
def then_bundles_include_headers_and_hashes(context: dict[str, Any]) -> None:
    bundles: list[ConsolidatedSource] = context["bundles"]
    assert len(bundles) >= 1

    for bundle in bundles:
        assert "What's New" in bundle.title
        assert "What's New" in bundle.content
        assert "Change Status" in bundle.content
        assert "Unified Diff Excerpt" in bundle.content

        assert bundle.composite_hash is not None
        assert isinstance(bundle.composite_hash, ContentHash)
        assert len(bundle.composite_hash.hash_value) == 64
        assert re.match(r"^[0-9a-f]{64}$", bundle.composite_hash.hash_value)
        assert bundle.word_count <= 500_000


# ---------------------------------------------------------------------------
# Scenario 3: Reporting zero changes when monitored sources match prior baseline
# ---------------------------------------------------------------------------


@given("identical baseline and current document payloads")
def given_identical_baseline_and_current(context: dict[str, Any]) -> None:
    content = "# Unchanged Title\nLine 1 of identical content.\nLine 2 of identical content.\n"
    context["baseline"] = content
    context["current"] = content


@when("ContentDiffAnalyzer computes the delta and attempts to package delta bundles")
def when_compute_delta_and_package_identical(context: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()
    delta = analyzer.compute_delta(
        entry_id="unchanged-1",
        target_uri="https://example.com/unchanged",
        title="Unchanged Document",
        baseline_text=context["baseline"],
        current_text=context["current"],
    )
    context["delta"] = delta
    bundles = analyzer.package_delta_bundles([delta])
    context["bundles"] = bundles


@then(
    "ContentDelta.has_changes should be False and zero delta "
    "ConsolidatedSource bundles should be emitted"
)
def then_no_changes_and_zero_bundles(context: dict[str, Any]) -> None:
    delta: ContentDelta = context["delta"]
    assert delta.has_changes is False
    assert delta.change_status == SourceChangeStatus.UNCHANGED
    assert len(delta.added_sections) == 0
    assert len(delta.modified_sections) == 0
    assert len(delta.removed_sections) == 0
    assert delta.unified_diff == ""
    assert len(context["bundles"]) == 0
