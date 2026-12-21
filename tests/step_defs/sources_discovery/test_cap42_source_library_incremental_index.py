"""BDD step definitions for Cap 42 incremental SourceLibraryService index and date bounds."""

# ruff: noqa: SLF001

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
    _is_after,
    _is_before,
)
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncMappingLedger,
    make_entry_key,
)

FEATURE_FILE = "../../features/sources_discovery/cap42_source_library_incremental_index.feature"


@scenario(
    FEATURE_FILE,
    "Reuse cached SourceLibraryEntry metadata when mtime_ns and size are unchanged",
)
def test_reuse_cached_entry_metadata_when_unchanged() -> None:
    """Scenario 1: Cache hit skips disk read, preserves fidelity metadata, refreshes links."""


@scenario(
    FEATURE_FILE,
    "Invalidate cached metadata when a file changes and prune deleted files",
)
def test_invalidate_modified_and_evict_deleted_files() -> None:
    """Scenario 2: Modified file is re-parsed and deleted file is evicted from cache."""


@scenario(
    FEATURE_FILE,
    "Always dispatch GUI SourceLibraryView refresh off the UI thread",
)
def test_source_library_refresh_runs_off_ui_thread_without_coordinator() -> None:
    """Scenario 3: Refresh uses a background worker thread even when coordinator is None."""


@scenario(
    FEATURE_FILE,
    "Compare ISO-8601 date boundaries using datetime.fromisoformat",
)
def test_compare_iso8601_date_boundaries_with_fromisoformat() -> None:
    """Scenario 4: _is_before and _is_after compare parsed datetimes with tz/precision safety."""


def _make_ledger(source_id: str, slugs: tuple[str, ...]) -> SyncMappingLedger:
    entries: dict[str, SyncLedgerEntry] = {}
    for slug in slugs:
        entry = SyncLedgerEntry(
            source_id=source_id,
            part_index=0,
            title=source_id,
            content_hash="abc123",
            logical_hash="abc123",
            target_type="notebooklm",
            notebook_slug=slug,
            target_destination_id=slug,
            target_destination_name=slug,
            origin_provider="local",
            origin_uri="",
            sync_direction="push",
            last_synced_at="2026-01-15T12:00:00Z",
        )
        key = make_entry_key(
            normalized_source_id=source_id,
            part_index=0,
            target_type="notebooklm",
            notebook_slug=slug,
        )
        entries[key] = entry
    return SyncMappingLedger(entries=entries)


def _write_md(path: Path, frontmatter: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter}\n---\n{body}\n", encoding="utf-8")


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {
        "workspace_dir": tmp_path / "workspace",
        "service": SourceLibraryService(),
        "first_entries": [],
        "second_entries": [],
        "read_calls": [],
        "doc_a": None,
        "doc_b": None,
        "tz_entries": [],
        "filtered_tz": [],
    }


@given("a workspace containing Markdown source documents indexed once by SourceLibraryService")
def given_workspace_indexed_once_with_fidelity(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["workspace_dir"]
    doc_a = ws / "docs" / "alpha.md"
    doc_b = ws / "docs" / "beta.md"
    _write_md(
        doc_a,
        (
            "source_id: src-alpha\n"
            "title: Alpha Report\n"
            "extraction_quality: degraded\n"
            "fidelity_warnings:\n"
            "  - OCR confidence low on page 2\n"
            "  - Missing embedded table border\n"
            "original_timestamp: '2026-01-10T10:00:00Z'\n"
            "processed_timestamp: '2026-01-11T10:00:00Z'"
        ),
        "Alpha body content for caching test.",
    )
    _write_md(
        doc_b,
        (
            "source_id: src-beta\n"
            "title: Beta Notes\n"
            "extraction_quality: full\n"
            "fidelity_warnings: []\n"
            "original_timestamp: '2026-01-12T10:00:00Z'\n"
            "processed_timestamp: '2026-01-13T10:00:00Z'"
        ),
        "Beta body content for caching test.",
    )
    service: SourceLibraryService = ctx["service"]
    initial_ledger = _make_ledger("src-alpha", ("nb-one",))
    ctx["first_entries"] = service.index_workspace(ws, ledger=initial_ledger)
    ctx["doc_a"] = doc_a
    ctx["doc_b"] = doc_b
    assert len(ctx["first_entries"]) == 2
    assert len(service._index_cache) == 2


@when("index_workspace is invoked a second time without modifying those files")
def when_index_workspace_called_second_time(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    ws: Path = ctx["workspace_dir"]
    service: SourceLibraryService = ctx["service"]
    read_calls: list[Path] = []
    original_read_text = Path.read_text

    def tracking_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        read_calls.append(self)
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", tracking_read_text)
    updated_ledger = _make_ledger("src-alpha", ("nb-one", "nb-two"))
    ctx["second_entries"] = service.index_workspace(ws, ledger=updated_ledger)
    ctx["read_calls"] = read_calls


@then("unchanged files are served from the mtime_ns and size cache without re-reading disk content")
def then_served_from_cache_without_disk_read(ctx: dict[str, Any]) -> None:
    assert ctx["read_calls"] == []
    by_id = {e.source_id: e for e in ctx["second_entries"]}
    alpha = by_id["src-alpha"]
    beta = by_id["src-beta"]
    assert alpha.extraction_quality == "degraded"
    assert alpha.fidelity_warnings == (
        "OCR confidence low on page 2",
        "Missing embedded table border",
    )
    assert beta.extraction_quality == "full"
    assert beta.fidelity_warnings == ()


@then("linked_notebooks metadata is still enriched freshly from the provided ledger")
def then_linked_notebooks_refreshed_freshly(ctx: dict[str, Any]) -> None:
    first_by_id = {e.source_id: e for e in ctx["first_entries"]}
    second_by_id = {e.source_id: e for e in ctx["second_entries"]}
    assert first_by_id["src-alpha"].linked_notebooks == ("nb-one",)
    assert second_by_id["src-alpha"].linked_notebooks == ("nb-one", "nb-two")
    assert second_by_id["src-beta"].linked_notebooks == ()

    # Re-indexing with no ledger must not leak cached linked_notebooks.
    no_ledger_entries = ctx["service"].index_workspace(ctx["workspace_dir"], ledger=None)
    no_ledger_by_id = {e.source_id: e for e in no_ledger_entries}
    assert no_ledger_by_id["src-alpha"].linked_notebooks == ()


@given("a workspace indexed once by SourceLibraryService")
def given_workspace_indexed_for_invalidation(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["workspace_dir"]
    doc_a = ws / "keep_and_modify.md"
    doc_b = ws / "to_delete.md"
    _write_md(
        doc_a,
        "source_id: src-mod\ntitle: Original Title\nextraction_quality: full",
        "Original body text.",
    )
    _write_md(
        doc_b,
        "source_id: src-del\ntitle: Deleted Doc",
        "Soon to be removed.",
    )
    service: SourceLibraryService = ctx["service"]
    ctx["first_entries"] = service.index_workspace(ws)
    ctx["doc_a"] = doc_a
    ctx["doc_b"] = doc_b
    assert len(ctx["first_entries"]) == 2
    assert len(service._index_cache) == 2


@when("one Markdown file is modified and another is deleted before re-indexing")
def when_modify_one_and_delete_another(ctx: dict[str, Any]) -> None:
    doc_a: Path = ctx["doc_a"]
    doc_b: Path = ctx["doc_b"]
    old_stat = doc_a.stat()
    _write_md(
        doc_a,
        (
            "source_id: src-mod\n"
            "title: Updated Title\n"
            "extraction_quality: low_yield\n"
            "fidelity_warnings:\n"
            "  - Truncated output"
        ),
        "Updated body text with extra words.",
    )
    # Bump mtime explicitly in case filesystem timer granularity is coarse.
    new_mtime_ns = old_stat.st_mtime_ns + 1_000_000_000
    os.utime(doc_a, ns=(new_mtime_ns, new_mtime_ns))
    doc_b.unlink()
    ctx["second_entries"] = ctx["service"].index_workspace(ctx["workspace_dir"])


@then("the modified file is re-parsed from disk")
def then_modified_file_reparsed(ctx: dict[str, Any]) -> None:
    by_id = {e.source_id: e for e in ctx["second_entries"]}
    assert "src-mod" in by_id
    mod = by_id["src-mod"]
    assert mod.title == "Updated Title"
    assert mod.extraction_quality == "low_yield"
    assert mod.fidelity_warnings == ("Truncated output",)
    assert mod.word_count == 6


@then("the deleted file is evicted from the index cache and omitted from returned entries")
def then_deleted_file_evicted(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    deleted_key = str(ctx["doc_b"].resolve())
    assert deleted_key not in service._index_cache
    by_id = {e.source_id: e for e in ctx["second_entries"]}
    assert "src-del" not in by_id
    assert len(ctx["second_entries"]) == 1


@given("SourceLibraryEntry timestamps with mixed precision or timezone offsets")
def given_entries_with_mixed_timestamps(ctx: dict[str, Any], tmp_path: Path) -> None:
    # +02:00 offset: 2026-01-15T10:00:00+02:00 == 2026-01-15T08:00:00Z
    entry_earlier_utc = SourceLibraryEntry(
        source_id="tz-earlier",
        title="Earlier in UTC",
        path=tmp_path / "earlier.md",
        content_hash="h1",
        logical_hash="h1",
        original_timestamp="2026-01-15T10:00:00+02:00",
        processed_timestamp="2026-01-15T10:00:00+02:00",
        original_source_location="earlier.md",
        original_content_type="text/markdown",
        author="",
        tags=(),
        linked_notebooks=(),
        word_count=10,
    )
    # Naive timestamp treated as UTC when compared against aware bound
    entry_later_utc = SourceLibraryEntry(
        source_id="tz-later",
        title="Later in UTC",
        path=tmp_path / "later.md",
        content_hash="h2",
        logical_hash="h2",
        original_timestamp="2026-01-15T09:30:00",
        processed_timestamp="2026-01-15T09:30:00.500Z",
        original_source_location="later.md",
        original_content_type="text/markdown",
        author="",
        tags=(),
        linked_notebooks=(),
        word_count=10,
    )
    ctx["tz_entries"] = [entry_earlier_utc, entry_later_utc]


@when("SourceLibraryService filters entries by start and end date bounds")
def when_filter_by_start_and_end_bounds(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    criteria = SourceFilterCriteria(
        original_start="2026-01-15T09:00:00Z",
        original_end="2026-01-15T10:00:00Z",
    )
    ctx["filtered_tz"] = service.filter_and_sort(ctx["tz_entries"], criteria)


@then("_is_before and _is_after compare parsed datetime values rather than prefix string slices")
def then_is_before_and_is_after_use_datetime_fromisoformat(ctx: dict[str, Any]) -> None:
    # A naive prefix slice would wrongly think "2026-01-15T10:00" >= "2026-01-15T09:00".
    assert _is_before("2026-01-15T10:00:00+02:00", "2026-01-15T09:00:00Z") is True
    assert _is_after("2026-01-15T08:00:00-05:00", "2026-01-15T12:00:00Z") is True
    assert _is_before("2026-01-15T09:30:00", "2026-01-15T09:00:00Z") is False
    # Date-only end bound includes times later that same day.
    assert _is_after("2026-01-15T23:59:59Z", "2026-01-15") is False
    assert _is_after("2026-01-16T00:00:00Z", "2026-01-15") is True
    # Unparseable timestamps safely fall back to string prefix comparison.
    assert _is_before("not-a-date-a", "not-a-date-b") is True
    assert _is_after("not-a-date-z", "not-a-date-b") is True
    assert [e.source_id for e in ctx["filtered_tz"]] == ["tz-later"]


@given("a SourceLibraryView whose app has no coordinator attached")
def given_source_library_view_without_coordinator(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["workspace_dir"]
    ws.mkdir(parents=True, exist_ok=True)
    _write_md(ws / "threaded.md", "source_id: src-thread\ntitle: Threaded Doc", "Body text.")

    class _FakeConfigStore:
        def load(self) -> Any:
            class _Cfg:
                workspace_dir = str(ws)
                state_dir = str(ws.parent / "state")

            return _Cfg()

    class _FakeApp:
        coordinator = None
        config_store = _FakeConfigStore()

    ctx["ui_thread_id"] = threading.get_ident()
    ctx["worker_thread_ids"] = []
    ctx["refresh_done"] = threading.Event()
    view = SourceLibraryView(_FakeApp())

    original_index = view.source_library_service.index_workspace

    def tracking_index(workspace_dir: Path, ledger: Any = None) -> list[SourceLibraryEntry]:
        ctx["worker_thread_ids"].append(threading.get_ident())
        try:
            return original_index(workspace_dir, ledger=ledger)
        finally:
            ctx["refresh_done"].set()

    view.source_library_service.index_workspace = tracking_index  # type: ignore[method-assign]
    ctx["sl_view"] = view


@when("the user triggers Refresh in Source Library")
def when_user_triggers_refresh_in_source_library(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["sl_view"]
    view._on_refresh_clicked()
    assert ctx["refresh_done"].wait(timeout=5.0), "index_workspace did not complete in time"


@then(
    "index_workspace runs on a background worker thread rather than synchronously on the UI thread"
)
def then_index_workspace_ran_on_worker_thread(ctx: dict[str, Any]) -> None:
    worker_ids: list[int] = ctx["worker_thread_ids"]
    assert len(worker_ids) == 1
    assert worker_ids[0] != ctx["ui_thread_id"]
    view: SourceLibraryView = ctx["sl_view"]
    # Wait briefly for daemon thread post-callback if still finishing.
    deadline_event = threading.Event()
    for _ in range(100):
        if not view._is_refreshing:
            break
        deadline_event.wait(0.01)
    assert view._is_refreshing is False
    assert view._progress_bar.value == 0.0
    assert view._progress_bar.visible is False
