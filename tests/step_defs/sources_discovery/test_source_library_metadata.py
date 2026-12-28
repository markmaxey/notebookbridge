"""BDD step definitions for Source Library Metadata Filtering, Sorting, and CAS Blobs."""

# ruff: noqa: SLF001

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import (
    BlobMetadataRecord,
    BlobRefcountRecord,
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
)
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
    make_bundle_key,
    make_entry_key,
)
from tests.fixtures.hostile_fs import build_hostile_fs_corpus

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/sources_discovery/source_library_metadata.feature"


@scenario(
    FEATURE_FILE,
    "Filter local sources by original timestamp range, processed timestamp range, "
    "location, and content type",
)
def test_filter_local_sources_by_metadata() -> None:
    """Scenario 1: Filter sources by timestamps, location, and content type."""


@scenario(
    FEATURE_FILE,
    "Sort matching source subset by metadata columns and reuse items linked to other notebooks",
)
def test_sort_matching_source_subset_and_reuse_linked_items() -> None:
    """Scenario 2: Sort metadata columns and reuse items linked across notebooks."""


@scenario(
    FEATURE_FILE,
    "Source Library indexer excludes hostile filesystem junk and symlink escapes",
)
def test_source_library_excludes_hostile_fs_junk() -> None:
    """Scenario 3: Source Library excludes __MACOSX, AppleDouble, and external symlinks."""


@pytest.fixture
def context(tmp_path: Path) -> dict[str, Any]:
    return {
        "workspace_dir": tmp_path / "workspace",
        "state_dir": tmp_path / "state",
        "service": SourceLibraryService(),
        "entries": [],
        "filtered_entries": [],
        "selected_entries": [],
        "staged_docs": [],
        "ledger_service": None,
        "active_ledger": None,
    }


@given(
    "a local Source Library with uncompacted Markdown documents containing "
    "YAML frontmatter and sidecar metadata"
)
def given_source_library_with_uncompacted_docs(context: dict[str, Any]) -> None:
    ws: Path = context["workspace_dir"]
    ws.mkdir(parents=True, exist_ok=True)
    service: SourceLibraryService = context["service"]

    # Doc 1: Colons, quotes, location docs/cpp, tags, body with "c++ [v1]"
    doc1 = SourceDocument(
        id="doc_cpp_guide",
        title='C++: Modern Idioms & "Advanced" Techniques',
        content="Content of C++ guide with c++ [v1] keyword and tips.",
        metadata=ContextMetadata(
            source_url='https://example.com/guide:v1?test="val"&part=1:2',
            title='C++: Modern Idioms & "Advanced" Techniques',
            author="Bjarne S.",
            created_at="2026-01-10T10:00:00Z",
            filename="cpp_guide.md",
            content_type="text/markdown",
            resource_location="docs/cpp/cpp_guide.md",
            scraped_at="2026-02-01T12:00:00Z",
        ),
    )
    p1 = service.write_source(doc1, ws, tags=("cpp", "programming"), relative_subdir="docs/cpp")

    # Verify YAML frontmatter round-trip preserves colons and quotes
    raw_text = p1.read_text(encoding="utf-8")
    assert "---" in raw_text
    parts = raw_text.split("---", 2)
    fm = yaml.safe_load(parts[1])
    assert fm["title"] == 'C++: Modern Idioms & "Advanced" Techniques'
    assert fm["source_url"] == 'https://example.com/guide:v1?test="val"&part=1:2'
    assert "linked_notebooks" not in fm  # NEVER written to .md frontmatter!

    # Verify CAS blob and metadata sidecar exist
    body_hash, logical_hash = service.compute_body_content_hash(raw_text)
    blob_path = ws / ".library" / "blobs" / body_hash.hash_value
    meta_path = ws / ".library" / "blobs" / f"{body_hash.hash_value}.meta.json"
    assert blob_path.is_file()
    assert meta_path.is_file()
    assert blob_path.read_text(encoding="utf-8") == doc1.content

    # Verify BlobMetadataRecord sidecar structure
    meta_data = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
    rec = BlobMetadataRecord(
        sha256=meta_data["sha256"],
        title=meta_data["title"],
        metadata=meta_data["metadata"],
    )
    assert rec.sha256 == body_hash.hash_value

    # Verify mutating frontmatter tags/title does NOT change body hashes
    modified_text = raw_text.replace("Bjarne S.", "Bjarne Stroustrup (Updated)")
    body_hash2, logical_hash2 = service.compute_body_content_hash(modified_text)
    assert body_hash2 == body_hash
    assert logical_hash2 == logical_hash

    # Doc 2: Python architecture doc
    doc2 = SourceDocument(
        id="doc_py_arch",
        title="Python Architecture: Clean Design",
        content="Clean architecture patterns in modern Python 3.11+ systems.",
        metadata=ContextMetadata(
            source_url="https://example.com/python:arch",
            title="Python Architecture: Clean Design",
            author="Guido V.",
            created_at="2026-01-15T10:00:00Z",
            filename="py_arch.md",
            content_type="text/markdown",
            resource_location="docs/python/py_arch.md",
            scraped_at="2026-02-05T12:00:00Z",
        ),
    )
    service.write_source(doc2, ws, tags=("python", "architecture"), relative_subdir="docs/python")

    # Doc 3: Research paper (different location, content type, date)
    doc3 = SourceDocument(
        id="doc_ml_paper",
        title="Machine Learning: Attention Mechanisms",
        content="Transformer neural network architectures and multi-head attention.",
        metadata=ContextMetadata(
            source_url="https://example.com/ml:transformers",
            title="Machine Learning: Attention Mechanisms",
            author="Vaswani et al.",
            created_at="2026-02-01T10:00:00Z",
            filename="ml_paper.md",
            content_type="application/pdf",
            resource_location="research/ml/ml_paper.md",
            scraped_at="2026-02-10T12:00:00Z",
        ),
    )
    service.write_source(doc3, ws, tags=("ml", "ai"), relative_subdir="research/ml")

    # Index workspace
    entries = service.index_workspace(ws)
    assert len(entries) == 3
    # Ensure .library/blobs files are NEVER indexed as .md sources
    assert all(".library" not in str(e.path) for e in entries)
    context["entries"] = entries


@when(
    "the user applies metadata filters for original timestamp range, "
    "processed timestamp range, folder location, and content type"
)
def when_user_applies_metadata_filters(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    entries: list[SourceLibraryEntry] = context["entries"]

    # Verify invalid date range raises ValidationError
    with pytest.raises(ValidationError):
        service.filter_and_sort(
            entries,
            SourceFilterCriteria(original_start="2026-02-01", original_end="2026-01-01"),
        )
    with pytest.raises(ValidationError):
        service.filter_and_sort(
            entries,
            SourceFilterCriteria(processed_start="2026-03-01", processed_end="2026-02-01"),
        )

    # Verify literal substring search with regex characters does not error
    literal_results = service.filter_and_sort(entries, SourceFilterCriteria(query="c++ [v1]"))
    assert len(literal_results) == 1
    assert literal_results[0].source_id == "doc_cpp_guide"

    # Apply combined multi-facet filter
    criteria = SourceFilterCriteria(
        original_start="2026-01-01",
        original_end="2026-01-20",
        processed_start="2026-02-01",
        processed_end="2026-02-08",
        location_prefix="docs",
        content_type="text/markdown",
    )
    context["filtered_entries"] = service.filter_and_sort(entries, criteria)


@then("only sources satisfying all active filter criteria are displayed in the Source Library view")
def then_only_satisfying_sources_displayed(context: dict[str, Any]) -> None:
    filtered: list[SourceLibraryEntry] = context["filtered_entries"]
    assert len(filtered) == 2
    matched_ids = {e.source_id for e in filtered}
    assert matched_ids == {"doc_cpp_guide", "doc_py_arch"}

    # GUI view checks
    class MockApp:
        def __init__(self) -> None:
            self.workspace_state = None
            self.source_library_service = context["service"]
            self.opened_update_entries: list[SourceLibraryEntry] = []
            self.status_message = ""

        def open_source_library_selection_in_update(
            self, entries: list[SourceLibraryEntry]
        ) -> None:
            self.opened_update_entries = list(entries)

        def set_status_bar(self, msg: str, **_kwargs: Any) -> None:
            self.status_message = msg

    app = MockApp()
    view = SourceLibraryView(app)
    view.build()
    view.set_entries(context["entries"])

    # Date range validation in GUI
    assert view.validate_date_range("2026-02-01", "2026-01-01") is False
    assert view._date_error_text.visible is True
    assert view.validate_date_range("2026-01-01", "2026-02-01") is True
    assert view._date_error_text.visible is False

    # Zero match empty state + Reset Filters
    view._search_field.value = "nonexistent_query_xyz"
    view.apply_filters()
    assert view._zero_match_container.visible is True
    assert "No local sources match the selected metadata filters" in str(
        view._zero_match_text.value
    )
    view._on_reset_filters_clicked()
    assert view._zero_match_container.visible is False
    assert view._search_field.value == ""
    context["gui_view"] = view
    context["gui_app"] = app


@then("selection totals for file count and word count update dynamically")
def then_selection_totals_update_dynamically(context: dict[str, Any]) -> None:
    filtered: list[SourceLibraryEntry] = context["filtered_entries"]
    total_files = len(filtered)
    total_words = sum(e.word_count for e in filtered)
    assert total_files == 2
    assert total_words > 0
    context["total_files"] = total_files
    context["total_words"] = total_words

    # GUI dynamic totals check
    view: Any = context.get("gui_view")
    if view is not None:
        view.set_selected_entries(filtered)
        assert f"{total_files}" in view._selection_totals_text.value
        assert f"{total_words}" in view._selection_totals_text.value


@given("a filtered subset of local sources linked to existing notebooks in the sync ledger")
def given_filtered_subset_linked_to_notebooks(context: dict[str, Any]) -> None:
    ws: Path = context["workspace_dir"]
    st: Path = context["state_dir"]
    st.mkdir(parents=True, exist_ok=True)
    service: SourceLibraryService = context["service"]

    # Re-initialize workspace docs if running scenario in isolation
    if not context["entries"]:
        given_source_library_with_uncompacted_docs(context)

    ledger_service = SyncLedgerService(st)
    ledger = ledger_service.load_ledger()

    # Link doc_cpp_guide to "cpp-deep-dive" and "reference-vault"
    e1_key = make_entry_key("doc_cpp_guide", 0, "notebooklm", "cpp-deep-dive")
    ledger.entries[e1_key] = SyncLedgerEntry(
        source_id="doc_cpp_guide",
        part_index=0,
        title='C++: Modern Idioms & "Advanced" Techniques',
        content_hash="mock_hash_1",
        logical_hash="mock_lhash_1",
        target_type="notebooklm",
        notebook_slug="cpp-deep-dive",
        bundle_id="b1",
        remote_source_id="rem1",
    )
    e2_key = make_entry_key("doc_cpp_guide", 0, "obsidian", "reference-vault")
    ledger.entries[e2_key] = SyncLedgerEntry(
        source_id="doc_cpp_guide",
        part_index=0,
        title='C++: Modern Idioms & "Advanced" Techniques',
        content_hash="mock_hash_1",
        logical_hash="mock_lhash_1",
        target_type="obsidian",
        notebook_slug="reference-vault",
    )

    # Link doc_py_arch to "python-core"
    e3_key = make_entry_key("doc_py_arch", 0, "notebooklm", "python-core")
    ledger.entries[e3_key] = SyncLedgerEntry(
        source_id="doc_py_arch",
        part_index=0,
        title="Python Architecture: Clean Design",
        content_hash="mock_hash_2",
        logical_hash="mock_lhash_2",
        target_type="notebooklm",
        notebook_slug="python-core",
    )

    # Add active BundleManifest referencing doc_cpp_guide's body hash
    entries = service.index_workspace(ws)
    cpp_entry = next(e for e in entries if e.source_id == "doc_cpp_guide")
    py_entry = next(e for e in entries if e.source_id == "doc_py_arch")
    b_key = make_bundle_key("notebooklm", "cpp-deep-dive", "b1")
    ledger.bundles[b_key] = BundleManifest(
        bundle_id="b1",
        generation=1,
        remote_source_id="rem1",
        member_source_ids=["doc_cpp_guide"],
        member_content_hashes={"doc_cpp_guide": cpp_entry.content_hash},
        word_count=cpp_entry.word_count,
        pending_delete=False,
    )
    ledger_service.save_ledger(ledger)

    # Index with ledger enrichment
    enriched_entries = service.index_workspace(ws, ledger=ledger)
    enriched_cpp = next(e for e in enriched_entries if e.source_id == "doc_cpp_guide")
    assert sorted(enriched_cpp.linked_notebooks) == ["cpp-deep-dive", "reference-vault"]

    # Verify inspect_blob_refcounts returns BlobRefcountRecord
    ref_records = service.inspect_blob_refcounts(ws, ledger)
    cpp_record = next(r for r in ref_records if r.sha256 == cpp_entry.content_hash)
    assert isinstance(cpp_record, BlobRefcountRecord)
    assert cpp_record.refcount == 1
    assert cpp_record.tombstoned is False

    # Verify unexported active source (doc_py_arch) has refcount == 0 and tombstoned is False
    py_record = next(r for r in ref_records if r.sha256 == py_entry.content_hash)
    assert isinstance(py_record, BlobRefcountRecord)
    assert py_record.refcount == 0
    assert py_record.tombstoned is False
    assert py_record.blob_path.exists()
    assert py_record.meta_path.exists()

    # Test tombstone_and_vacuum behavior:
    # 1. Simulate deleting doc_cpp_guide .md from disk while bundle still references it
    cpp_entry.path.unlink()
    # Now cpp_guide blob is tombstoned, but active doc_py_arch blob is NOT tombstoned
    ref_records_after = service.inspect_blob_refcounts(ws, ledger)
    cpp_record_after = next(r for r in ref_records_after if r.sha256 == cpp_entry.content_hash)
    py_record_after = next(r for r in ref_records_after if r.sha256 == py_entry.content_hash)
    assert cpp_record_after.tombstoned is True
    assert py_record_after.tombstoned is False
    assert py_record_after.refcount == 0

    # Vacuum attempt must NOT delete blob while refcount == 1, and must NOT delete active source_B
    deleted_paths = service.tombstone_and_vacuum([], ledger, ws)
    assert len(deleted_paths) == 0
    assert cpp_record_after.blob_path.exists()
    assert cpp_record_after.meta_path.exists()
    assert py_record_after.blob_path.exists()
    assert py_record_after.meta_path.exists()

    # 2. When bundle is removed from ledger (refcount reaches 0), vacuum deletes
    # tombstoned blob + meta, but preserves active source_B (doc_py_arch) whose refcount is also 0
    ledger.bundles.pop(b_key)
    ledger_service.save_ledger(ledger)
    deleted_paths_after = service.tombstone_and_vacuum([], ledger, ws)
    assert len(deleted_paths_after) == 2
    assert set(deleted_paths_after) == {cpp_record_after.blob_path, cpp_record_after.meta_path}
    assert not cpp_record_after.blob_path.exists()
    assert not cpp_record_after.meta_path.exists()

    # Active source_B (doc_py_arch) with refcount == 0 keeps both blob and .meta.json intact
    assert py_record_after.blob_path.exists()
    assert py_record_after.meta_path.exists()
    assert py_record_after.blob_path not in deleted_paths_after
    assert py_record_after.meta_path not in deleted_paths_after

    # Also verify targeted vacuum with explicit source_id preserves active source_B
    deleted_targeted = service.tombstone_and_vacuum(["doc_py_arch"], ledger, ws)
    assert len(deleted_targeted) == 0
    assert py_record_after.blob_path.exists()
    assert py_record_after.meta_path.exists()

    # Re-write doc_cpp_guide for remaining sorting step
    doc1 = SourceDocument(
        id="doc_cpp_guide",
        title='C++: Modern Idioms & "Advanced" Techniques',
        content="Content of C++ guide with c++ [v1] keyword and tips.",
        metadata=ContextMetadata(
            source_url='https://example.com/guide:v1?test="val"',
            title='C++: Modern Idioms & "Advanced" Techniques',
            author="Bjarne S.",
            created_at="2026-01-10T10:00:00Z",
            filename="cpp_guide.md",
            content_type="text/markdown",
            resource_location="docs/cpp/cpp_guide.md",
            scraped_at="2026-02-01T12:00:00Z",
        ),
    )
    service.write_source(doc1, ws, tags=("cpp",), relative_subdir="docs/cpp")

    context["ledger_service"] = ledger_service
    context["active_ledger"] = ledger
    context["entries"] = service.index_workspace(ws, ledger=ledger)


@when(
    "the user sorts the table by metadata columns including title, timestamps, "
    "word count, and content type"
)
def when_user_sorts_table_by_metadata_columns(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    entries: list[SourceLibraryEntry] = context["entries"]

    # Test sorting by title ascending
    by_title_asc = service.filter_and_sort(
        entries, SourceFilterCriteria(sort_by="title", descending=False)
    )
    assert by_title_asc[0].title <= by_title_asc[-1].title

    # Test sorting by word_count descending
    by_words_desc = service.filter_and_sort(
        entries, SourceFilterCriteria(sort_by="word_count", descending=True)
    )
    assert by_words_desc[0].word_count >= by_words_desc[-1].word_count

    # Test sorting by original_timestamp descending
    by_otime_desc = service.filter_and_sort(
        entries, SourceFilterCriteria(sort_by="original_timestamp", descending=True)
    )
    assert by_otime_desc[0].original_timestamp >= by_otime_desc[-1].original_timestamp

    # Test sorting by processed_timestamp ascending
    by_ptime_asc = service.filter_and_sort(
        entries, SourceFilterCriteria(sort_by="processed_timestamp", descending=False)
    )
    assert by_ptime_asc[0].processed_timestamp <= by_ptime_asc[-1].processed_timestamp

    # Test sorting by original_content_type
    by_ctype = service.filter_and_sort(
        entries, SourceFilterCriteria(sort_by="original_content_type", descending=False)
    )
    assert len(by_ctype) == len(entries)


@when("the user selects sources and triggers Add to Notebook(s)")
def when_user_selects_sources_and_triggers_add(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["entries"]
    selected = [e for e in entries if e.source_id == "doc_py_arch"]
    assert len(selected) == 1
    context["selected_entries"] = selected


@then(
    "the selected items are staged directly into Update Notebook export readiness "
    "without redundant disk reprocessing"
)
def then_selected_items_staged_directly(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    ws: Path = context["workspace_dir"]
    selected: list[SourceLibraryEntry] = context["selected_entries"]

    # Verify that resolve_blob_document restores full SourceDocument from CAS blob
    entry = selected[0]
    resolved_doc = service.resolve_blob_document(entry.content_hash, ws)
    assert resolved_doc is not None
    assert resolved_doc.title == entry.title
    assert resolved_doc.metadata.source_url == "https://example.com/python:arch"
    assert resolved_doc.content_hash is not None
    assert resolved_doc.content_hash.hash_value == entry.content_hash
    context["staged_docs"] = [resolved_doc]

    # GUI Add to Notebook(s) and Delete Locally dialog checks
    view: Any = context.get("gui_view")
    app: Any = context.get("gui_app")
    if view is None or app is None:

        class MockApp:
            def __init__(self) -> None:
                self.opened_update_entries: list[SourceLibraryEntry] = []
                self.source_library_service = service
                self.config_store = None
                self._page = None
                self.status_message = ""
                self.sync_coordinator = None

            def open_source_library_selection_in_update(
                self, entries: list[SourceLibraryEntry]
            ) -> None:
                self.opened_update_entries = list(entries)

            def set_status_bar(self, msg: str, **_kwargs: Any) -> None:
                self.status_message = msg

        app = MockApp()
        view = SourceLibraryView(app)
        view.set_entries(context["entries"])
        context["gui_view"] = view
        context["gui_app"] = app

    view.set_selected_entries(selected)
    view._on_add_to_notebooks_clicked()
    assert len(app.opened_update_entries) == 1
    assert app.opened_update_entries[0].source_id == "doc_py_arch"

    delete_dlg = view.create_delete_locally_dialog()
    assert delete_dlg.title.value == "Delete selected local sources?"
    assert view._also_remove_remote_chk.value is False

    # Verify _apply_mounted_update handles unmounted vs mounted controls safely
    unmounted_ctrl = ft.Text("unmounted")
    view._apply_mounted_update(unmounted_ctrl)  # Safely no-ops without raising RuntimeError

    class _MockMountedControl:
        def __init__(self) -> None:
            self.page = object()
            self.updated = False

        def update(self) -> None:
            self.updated = True

    mock_mounted = _MockMountedControl()
    view._apply_mounted_update(mock_mounted)
    assert mock_mounted.updated is True

    # Verify multi-notebook batch removal in SourceLibraryView
    entry_alpha = dataclasses.replace(
        selected[0],
        linked_notebooks=("python-core",),
    )
    all_entries: list[SourceLibraryEntry] = context.get("entries", [])
    other_entry = next(
        (e for e in all_entries if e.source_id != selected[0].source_id), selected[0]
    )
    entry_beta = dataclasses.replace(
        other_entry,
        source_id="doc_cpp_guide",
        linked_notebooks=("cpp-deep-dive",),
    )
    view.set_entries([entry_alpha, entry_beta])
    view.set_selected_entries([entry_alpha, entry_beta])

    remove_dlg = view.create_remove_dialog(
        {"python-core": [entry_alpha], "cpp-deep-dive": [entry_beta]},
        [entry_alpha, entry_beta],
    )
    assert "2 Linked Notebooks" in str(remove_dlg.title.value)
    assert "cpp-deep-dive" in str(remove_dlg.content.controls[0].value)
    assert "python-core" in str(remove_dlg.content.controls[0].value)

    # Verify confirm callback dispatches removal across all linked notebooks without skipping
    class _TrackingSyncCoordinator:
        def __init__(self) -> None:
            self.removal_calls: list[tuple[str, list[str]]] = []

        def remove_sources_from_notebook(
            self,
            notebook_slug: str,
            source_ids: list[str],
            **_kwargs: Any,
        ) -> None:
            self.removal_calls.append((notebook_slug, list(source_ids)))

    tracking_sync = _TrackingSyncCoordinator()
    app.sync_coordinator = tracking_sync

    # Execute confirmation callback
    confirm_btn: Any = remove_dlg.actions[1]
    confirm_btn.on_click()

    assert {c[0] for c in tracking_sync.removal_calls} == {"python-core", "cpp-deep-dive"}
    py_calls = [c for c in tracking_sync.removal_calls if c[0] == "python-core"]
    assert py_calls[0][1] == ["doc_py_arch"]
    cpp_calls = [c for c in tracking_sync.removal_calls if c[0] == "cpp-deep-dive"]
    assert cpp_calls[0][1] == ["doc_cpp_guide"]


@then("existing linked notebook relationships remain intact in the sync ledger")
def then_existing_linked_notebook_relationships_remain_intact(
    context: dict[str, Any],
) -> None:
    ledger_service: SyncLedgerService = context["ledger_service"]
    # Check that python-core link still exists
    py_links = ledger_service.get_linked_notebooks("doc_py_arch")
    assert "python-core" in py_links


@given("a Source Library workspace populated with a hostile filesystem corpus")
def given_source_library_hostile_fs(context: dict[str, Any], tmp_path: Path) -> None:
    ws: Path = context["workspace_dir"]
    corpus = build_hostile_fs_corpus(ws, outside_dir=tmp_path / "outside_lib")
    context["corpus"] = corpus


@when("SourceLibraryService indexes the workspace and lists library folders and directory entries")
def when_source_library_scans_hostile_fs(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    ws: Path = context["workspace_dir"]
    context["hostile_entries"] = service.index_workspace(ws)
    context["hostile_folders"] = service.list_library_folders(ws)
    context["hostile_dir_entries"] = service.list_directory_entries(ws)


@then(
    "__MACOSX, AppleDouble files, and external symlinks are excluded while valid control "
    "documents are indexed"
)
def then_source_library_excludes_hostile_junk(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["hostile_entries"]
    folders: list[str] = context["hostile_folders"]
    dir_entries: list[Path] = context["hostile_dir_entries"]
    corpus = context["corpus"]

    entry_paths = [e.path for e in entries]
    assert all("__MACOSX" not in p.parts for p in entry_paths)
    assert all(not p.name.startswith("._") for p in entry_paths)
    assert all("__MACOSX" not in f.split("/") for f in folders)
    assert all("__MACOSX" not in p.parts and not p.name.startswith("._") for p in dir_entries)

    if corpus.symlink_path is not None:
        assert corpus.symlink_path not in entry_paths

    indexed_names = {p.name for p in entry_paths}
    assert "notes.md" in indexed_names
    assert "guide.md" in indexed_names
