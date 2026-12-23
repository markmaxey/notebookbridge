"""BDD step definitions for UC-1: Import, Process, and Export Workflows."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter
from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter, ScheduleStatus
from notebookbridge.domain.models import (
    ContentHash,
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.recursive_url_crawler import RecursiveUrlCrawler
from notebookbridge.gui.bookmark_wizard import get_selected_bookmarks
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.import_export import ImportExportView
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    make_entry_key,
)

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/uc_import_process_export_e2e.feature"


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Import local files, folders, URLs, and crawls, Process on disk, "
        "and Export to NotebookLM"
    ),
)
def test_import_local_files_folders_urls_process_export_notebooklm() -> None:
    """Scenario 1: Import files, folders, URLs, and crawls, process, and export."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Import browser bookmarks via checklist, Process on disk, "
        "and Export keeping files on disk only"
    ),
)
def test_import_browser_bookmarks_process_export_disk_only() -> None:
    """Scenario 2: Import bookmarks via checklist, process, and keep on disk only."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Enforce strict per-notebook disk and state isolation when processing "
        "two notebooks before exporting later"
    ),
)
def test_enforce_strict_per_notebook_disk_and_state_isolation() -> None:
    """Scenario 3: Enforce strict per-notebook disk and state isolation."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Import cloud folders, YouTube playlists, and podcast shows, "
        "Process transcripts, and Export to Obsidian"
    ),
)
def test_import_cloud_media_process_transcripts_export_obsidian() -> None:
    """Scenario 4: Import cloud drives and media transcripts, export to Obsidian."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Discover Similar Resources, Process selections, "
        "and Export to multiple targets simultaneously"
    ),
)
def test_discover_similar_resources_process_export_multiple_targets() -> None:
    """Scenario 5: Discover similar resources, process, and export to multiple targets."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Import IMAP email with Just-In-Time credentials, Process attachments, "
        "and Export to AnythingLLM or LocalRAG"
    ),
)
def test_import_imap_email_jit_credentials_process_export_anythingllm() -> None:
    """Scenario 6: Import IMAP emails and attachments with JIT credentials."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Aggregate one or more existing NotebookLM notebooks with new files and links, "
        "Process on disk, and Export to a combined destination"
    ),
)
def test_aggregate_existing_notebooks_with_new_files_process_export() -> None:
    """Scenario 7: Aggregate existing notebooks with new files and links."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Just-In-Time target authentication prompt during Step 3 Export "
        "after Import and Process"
    ),
)
def test_jit_target_authentication_prompt_during_step3_export() -> None:
    """Scenario 8: JIT target authentication prompt during Step 3 Export."""


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Scheduled Auto-Update executes Import diff check, Process, "
        "and Export via OS Scheduler"
    ),
)
def test_scheduled_auto_update_executes_import_diff_process_export() -> None:
    """Scenario 9: Scheduled Auto-Update executes import diff check, process, and export."""


@scenario(
    FEATURE_FILE,
    "End-to-end Export to both NotebookLM and AnythingLLM simultaneously",
)
def test_export_both_notebooklm_and_anythingllm_simultaneously() -> None:
    """Scenario 10: Multi-target export runs NotebookLM and AnythingLLM without skipping."""


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared BDD context dictionary."""
    return {}


def _create_app_and_view(
    store: AppConfigStore,
) -> tuple[NotebookBridgeUniversalApp, ImportExportView]:
    """Initialize NotebookBridgeUniversalApp and ImportExportView with sync task setup."""
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store, headless=True)
    page = MagicMock()
    page.title = ""
    page.services = []
    page.session = None  # Ensure _page_has_running_loop returns False for sync background tasks
    app.main(page)
    view = ImportExportView(app)
    return app, view


# ---------------------------------------------------------------------------
# Scenario 1 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "minimal global setup is saved in config.json and target NotebookLM authentication is active"
)
def given_setup_saved_and_notebooklm_auth_active(context: dict[str, Any], tmp_path: Path) -> None:
    """Setup minimal config.json with active NotebookLM target gateway."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)
    mock_gw = MagicMock()
    mock_gw.is_authenticated.return_value = True
    mock_gw.authenticate.return_value = True
    app._target_gateway = mock_gw  # noqa: SLF001

    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        return_value={"status": "ok"}
    )

    context["app"] = app
    context["view"] = view
    context["mock_gateway"] = mock_gw
    context["config_store"] = store
    context["tmp_path"] = tmp_path


@when(
    "the user completes Step 1 Import with local files, directories, single URLs, "
    "and recursive crawl seeds, runs Step 2 Process to clean and deduplicate onto isolated "
    "per-notebook disk storage, and chooses Google NotebookLM in Step 3 Export"
)
def when_user_completes_step1_step2_step3_notebooklm(context: dict[str, Any]) -> None:
    """Import local files, crawl web seeds, deduplicate/process, and export to NotebookLM."""
    view: ImportExportView = context["view"]
    tmp_path: Path = context["tmp_path"]

    # Validate empty field error paths first
    view._file_path_field.value = ""  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001
    assert view._file_path_field.error is not None  # noqa: SLF001

    view._file_path_field.value = str(tmp_path / "does_not_exist_12345.txt")  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001
    assert view.state.last_error is not None

    view._web_url_field.value = ""  # noqa: SLF001
    view._on_crawl_web_clicked()  # noqa: SLF001
    assert view._web_url_field.error is not None  # noqa: SLF001

    # Exercise clear candidates callback on a temporary staged item
    view.state.merge_candidates([{"id": "temp_clear", "title": "Temp", "selected": True}])
    view._on_clear_candidates_clicked()  # noqa: SLF001
    assert not view.state.candidate_sources

    # Switch notebook via UI callbacks
    view._on_notebook_name_changed(  # noqa: SLF001
        ft.Event(name="change", control=ft.TextField(value=view.state.active_notebook))
    )
    view._on_switch_notebook_clicked()  # noqa: SLF001

    # Local file via UI click handler
    local_file = tmp_path / "sample_doc.txt"
    local_file.write_text("Sample knowledge content for research.", encoding="utf-8")
    view._file_path_field.value = str(local_file)  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001

    # Local directory
    docs_dir = tmp_path / "extra_docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "chapter1.md").write_text("Chapter 1: Foundations", encoding="utf-8")
    view._file_path_field.value = str(docs_dir)  # noqa: SLF001
    view._on_scan_files_clicked()  # noqa: SLF001

    # Web URL / crawl seed via UI click handler
    crawl_doc = SourceDocument(
        id="crawl_seed_1",
        title="Knowledge Web Hub",
        content="Recursive crawl seed web text.",
        url="https://example.com/research",
        content_hash=ContentHash.from_payload("Recursive crawl seed web text."),
    )
    view._web_url_field.value = "https://example.com/research"  # noqa: SLF001
    view._crawl_depth_field.value = "1"  # noqa: SLF001
    view._crawl_max_pages_field.value = "1"  # noqa: SLF001
    with patch.object(RecursiveUrlCrawler, "crawl", return_value=[crawl_doc]):
        view._on_crawl_web_clicked()  # noqa: SLF001

    # Add duplicate document to test deduplication accounting
    dup_doc = SourceDocument(
        id="dup_doc_1",
        title="Duplicate Sample",
        content="Sample knowledge content for research.",
        url=str(local_file),
        content_hash=ContentHash.from_payload("Sample knowledge content for research."),
    )
    view.state.extracted_documents.append(dup_doc)

    # Exercise candidate checklist UI handlers cleanly
    view.build()
    view._on_deselect_all_candidates_clicked()  # noqa: SLF001
    view._on_select_all_candidates_clicked()  # noqa: SLF001
    view._on_toggle_candidate(0, ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view._on_dedup_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view._on_boilerplate_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view._on_max_words_changed(ft.Event(name="change", control=ft.TextField(value="500000")))  # noqa: SLF001

    # Step 2: Process to local disk via UI callbacks
    view._on_preview_diff_clicked()  # noqa: SLF001
    view._on_process_local_disk_clicked()  # noqa: SLF001
    written = list(view.last_processed_paths)
    context["written_paths"] = written

    # Step 3: Export to NotebookLM via UI callbacks
    view._on_dest_notebooklm_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view._on_dest_disk_changed(ft.Event(name="change", control=ft.Checkbox(value=False)))  # noqa: SLF001
    export_results = view.execute_export()
    context["export_results"] = export_results

    # Exercise standalone fallback scanner & missing-path export guards on an isolated view
    minimal_app = MagicMock(spec=["workspace_state", "config_store"])
    minimal_app.workspace_state = view.state.__class__()
    minimal_app.config_store = context["config_store"]
    fallback_view = ImportExportView(minimal_app)
    assert fallback_view.execute_export() == []
    assert fallback_view.process_to_local_disk() == []
    assert fallback_view._scan_files_worker(str(docs_dir)) >= 1  # noqa: SLF001
    fallback_view.dest_disk_only = False
    fallback_view.dest_obsidian = True
    fallback_view._obsidian_dir_field.value = ""  # noqa: SLF001
    assert any(
        "Obsidian vault directory path is required." in r for r in fallback_view.execute_export()
    )
    fallback_view.dest_obsidian = False
    fallback_view.dest_cloud_backup = True
    fallback_view._cloud_backup_field.value = ""  # noqa: SLF001
    assert any(
        "Cloud backup directory path is required." in r for r in fallback_view.execute_export()
    )


@then(
    "100% of imported items are accounted for (cleaned or reported as deduplicated), "
    "persisted under notebooks/<notebook_slug>/, uploaded to NotebookLM, and confirmed in "
    "the unified status bar"
)
def then_imported_items_accounted_and_confirmed_in_status_bar(
    context: dict[str, Any],
) -> None:
    """Verify disk isolation, remote upload, and unified status bar confirmation."""
    view: ImportExportView = context["view"]
    written_paths: list[Path] = context["written_paths"]
    export_results: list[str] = context["export_results"]
    store: AppConfigStore = context["config_store"]
    cfg = store.load()

    assert written_paths, "Expected processed files on disk"
    nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    assert nb_dir.exists(), f"Notebook directory {nb_dir} must exist"

    for path in written_paths:
        assert path.exists(), f"Processed file {path} must exist"
        assert path.is_relative_to(nb_dir), f"{path} must reside under {nb_dir}"

    assert any(res == "NotebookLM" for res in export_results)
    assert "Export completed:" in view.status_message


# ---------------------------------------------------------------------------
# Scenario 2 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "minimal global setup is saved in config.json and a Netscape HTML or "
    "Chrome JSON bookmark export file exists"
)
def given_setup_saved_and_bookmark_file_exists(context: dict[str, Any], tmp_path: Path) -> None:
    """Setup minimal config and generate standard Netscape HTML bookmark file."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)
    mock_gw = MagicMock()
    app._target_gateway = mock_gw  # noqa: SLF001

    html_content = (
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>\n"
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n'
        "<TITLE>Bookmarks</TITLE>\n"
        "<H1>Bookmarks</H1>\n"
        "<DL><p>\n"
        "    <DT><H3>Engineering</H3>\n"
        "    <DL><p>\n"
        '        <DT><A HREF="https://python.org">Python Official</A>\n'
        '        <DT><A HREF="https://flet.dev">Flet Framework</A>\n'
        '        <DT><A HREF="https://pytest.org">Pytest Testing</A>\n'
        "    </DL><p>\n"
        "</DL><p>\n"
    )
    bookmark_path = tmp_path / "bookmarks.html"
    bookmark_path.write_text(html_content, encoding="utf-8")

    context["app"] = app
    context["view"] = view
    context["mock_gateway"] = mock_gw
    context["config_store"] = store
    context["bookmark_path"] = bookmark_path


@when(
    "the user imports bookmarks in Step 1 using Select All, Deselect All, and per-item toggles, "
    'runs Step 2 Process, and selects zero external targets ("Keep on Disk Only") in Step 3 Export'
)
def when_user_imports_bookmarks_checklist_and_exports_disk_only(
    context: dict[str, Any],
) -> None:
    """Load bookmarks, exercise checklist selection toggles, process, and export to disk only."""
    view: ImportExportView = context["view"]
    bm_path: Path = context["bookmark_path"]

    view._bookmark_path_field.value = ""  # noqa: SLF001
    view._on_load_bookmarks_clicked()  # noqa: SLF001
    assert view._bookmark_path_field.error is not None  # noqa: SLF001

    view._bookmark_path_field.value = str(bm_path)  # noqa: SLF001
    view._on_load_bookmarks_clicked()  # noqa: SLF001
    items = list(view._bookmark_items)  # noqa: SLF001
    assert len(items) == 3

    view.select_all_bookmarks()
    assert len(get_selected_bookmarks(view._bookmark_items)) == 3  # noqa: SLF001

    view.deselect_all_bookmarks()
    assert len(get_selected_bookmarks(view._bookmark_items)) == 0  # noqa: SLF001

    # Toggle items 1 and 2 back on
    view.toggle_bookmark(items[0].id)
    view.toggle_bookmark(items[1].id)
    assert len(get_selected_bookmarks(view._bookmark_items)) == 2  # noqa: SLF001

    staged_count = view.stage_selected_bookmarks()
    assert staged_count == 2
    assert len(view.state.candidate_sources) == 2

    written = view.process_to_local_disk()
    context["written_paths"] = written

    view.dest_disk_only = True
    view.dest_notebooklm = False
    view.dest_obsidian = False
    view.dest_anythingllm = False
    view.dest_cloud_backup = False

    export_results = view.execute_export()
    view._on_execute_export_clicked()  # noqa: SLF001
    context["export_results"] = export_results


@then(
    "every checked bookmark URL is processed and persisted as Markdown bundles under "
    "notebooks/<notebook_slug>/ with zero remote uploads attempted"
)
def then_checked_bookmarks_persisted_with_zero_remote_uploads(
    context: dict[str, Any],
) -> None:
    """Verify bookmarks persisted as markdown files on disk without remote network calls."""
    view: ImportExportView = context["view"]
    written_paths: list[Path] = context["written_paths"]
    export_results: list[str] = context["export_results"]
    store: AppConfigStore = context["config_store"]
    cfg = store.load()

    assert written_paths, "At least one bundle file must be written"
    nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)

    for p in written_paths:
        assert p.exists()
        assert p.is_relative_to(nb_dir)

    all_content = "\n".join(p.read_text(encoding="utf-8") for p in written_paths)
    assert "https://python.org" in all_content
    assert "https://flet.dev" in all_content
    assert "https://pytest.org" not in all_content

    assert export_results == ["Disk Only"]
    mock_gw: MagicMock = context["mock_gateway"]
    assert mock_gw.upload_sources.call_count == 0


# ---------------------------------------------------------------------------
# Scenario 3 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "Notebook A and Notebook B are each processed into Step 2 local disk storage "
    "with zero remote targets"
)
def given_two_notebooks_processed_into_step2(context: dict[str, Any], tmp_path: Path) -> None:
    """Process Notebook A and Notebook B separately into local disk storage."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)

    # Process Notebook A
    view.switch_notebook("Notebook A")
    doc_a = tmp_path / "doc_a.txt"
    doc_a.write_text("Notebook A isolated research content.", encoding="utf-8")
    view._scan_files_worker(str(doc_a))  # noqa: SLF001
    view.process_to_local_disk()

    # Process Notebook B
    view.switch_notebook("Notebook B")
    doc_b = tmp_path / "doc_b.txt"
    doc_b.write_text("Notebook B isolated analysis content.", encoding="utf-8")
    view._scan_files_worker(str(doc_b))  # noqa: SLF001
    view.process_to_local_disk()

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["tmp_path"] = tmp_path


@when("the user later opens Step 3 Export for Notebook A to push to Google NotebookLM and Obsidian")
def when_user_opens_step3_export_for_notebook_a(context: dict[str, Any]) -> None:
    """Switch back to Notebook A and export simultaneously to NotebookLM and Obsidian."""
    view: ImportExportView = context["view"]
    app: NotebookBridgeUniversalApp = context["app"]
    tmp_path: Path = context["tmp_path"]

    mock_gw = MagicMock()
    mock_gw.is_authenticated.return_value = True
    mock_gw.authenticate.return_value = True
    app._target_gateway = mock_gw  # noqa: SLF001

    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        return_value={"status": "ok"}
    )

    view.switch_notebook("Notebook A")
    vault_dir = tmp_path / "obsidian_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    view.dest_notebooklm = True
    view.dest_obsidian = True
    view.dest_disk_only = False
    view._obsidian_dir_field.value = str(vault_dir)  # noqa: SLF001

    export_results = view.execute_export()
    context["vault_dir"] = vault_dir
    context["export_results"] = export_results
    context["mock_gateway"] = mock_gw


@then(
    "Notebook A exports 100% of Notebook A's processed resources from notebooks/notebook_a/ "
    "and zero files or state entries from Notebook B"
)
def then_notebook_a_exports_strictly_isolated_from_notebook_b(
    context: dict[str, Any],
) -> None:
    """Verify strict per-notebook isolation on disk and in Obsidian vault."""
    store: AppConfigStore = context["config_store"]
    vault_dir: Path = context["vault_dir"]
    cfg = store.load()

    dir_a = resolve_notebook_dir(cfg.workspace_dir, "Notebook A")
    dir_b = resolve_notebook_dir(cfg.workspace_dir, "Notebook B")

    assert dir_a.exists()
    assert dir_b.exists()

    files_a = list(dir_a.glob("*.md"))
    files_b = list(dir_b.glob("*.md"))

    assert files_a, "Notebook A must have files"
    assert files_b, "Notebook B must have files"

    vault_a = vault_dir / "notebook_a"
    vault_b = vault_dir / "notebook_b"

    assert vault_a.exists(), "Obsidian vault subfolder for Notebook A must exist"
    assert not vault_b.exists(), "Obsidian vault subfolder for Notebook B must NOT exist"

    vault_files_a = list(vault_a.glob("*.md"))
    assert vault_files_a, "Notebook A files must be exported to Obsidian"
    for f in vault_files_a:
        content = f.read_text(encoding="utf-8")
        assert "Notebook A" in content or "doc_a" in f.name
        assert "Notebook B" not in content


# ---------------------------------------------------------------------------
# Scenario 4 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "minimal global setup is complete and cloud storage folders (Google Drive, OneDrive, Dropbox) "
    "plus media or RSS URLs are provided"
)
def given_setup_complete_and_cloud_media_urls_provided(
    context: dict[str, Any], tmp_path: Path
) -> None:
    """Provide cloud drive URLs and media/RSS URLs."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["tmp_path"] = tmp_path
    context["cloud_url"] = "https://drive.google.com/drive/folders/folder_alpha_123"
    context["media_url"] = "https://youtube.com/watch?v=deep_learning_ep1"


@when(
    "the user selects cloud items and media feeds in Step 1 Import, processes all transcripts "
    "and deduplication in Step 2 Process, and chooses Obsidian Vault in Step 3 Export "
    "(providing the vault folder Just-In-Time)"
)
def when_user_imports_cloud_and_media_and_exports_to_obsidian(
    context: dict[str, Any],
) -> None:
    """Import cloud drive items and media feeds, process transcripts, and export to Obsidian."""
    view: ImportExportView = context["view"]
    tmp_path: Path = context["tmp_path"]

    # Exercise empty cloud / media URL error paths before valid ingestion
    view._cloud_url_field.value = ""  # noqa: SLF001
    view._on_queue_cloud_clicked()  # noqa: SLF001
    assert view._cloud_url_field.error is not None  # noqa: SLF001

    view._media_url_field.value = ""  # noqa: SLF001
    view._on_extract_media_clicked()  # noqa: SLF001
    assert view._media_url_field.error is not None  # noqa: SLF001

    # Queue cloud drive item
    view._cloud_url_field.value = context["cloud_url"]  # noqa: SLF001
    view._on_queue_cloud_clicked()  # noqa: SLF001

    # Extract media transcript
    transcript_text = "Detailed podcast discussion on neural network compression techniques."
    view._media_url_field.value = context["media_url"]  # noqa: SLF001
    with patch.object(
        MediaTranscriptExtractor,
        "extract_youtube_transcript",
        return_value=transcript_text,
    ):
        view._on_extract_media_clicked()  # noqa: SLF001

    view.state.auto_compaction = False
    written = view.process_to_local_disk()
    context["written_paths"] = written

    # Step 3 JIT Obsidian export via UI callbacks
    vault_dir = tmp_path / "obsidian_vault_media"
    vault_dir.mkdir(parents=True, exist_ok=True)

    view._on_dest_obsidian_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view.dest_disk_only = False
    view._obsidian_dir_field.value = str(vault_dir)  # noqa: SLF001
    view._on_save_obsidian_preferences_clicked()  # noqa: SLF001

    export_results = view.execute_export()
    context["vault_dir"] = vault_dir
    context["export_results"] = export_results


@then(
    "every processed cloud file and media transcript is written cleanly into "
    "notebooks/<notebook_slug>/ and the Obsidian vault subfolder <vault>/<notebook_slug>/"
)
def then_cloud_and_media_transcripts_written_cleanly(
    context: dict[str, Any],
) -> None:
    """Verify cloud items and transcripts are written into local storage and Obsidian vault."""
    view: ImportExportView = context["view"]
    vault_dir: Path = context["vault_dir"]
    store: AppConfigStore = context["config_store"]
    cfg = store.load()

    slug = view.state.active_notebook_slug
    local_nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    vault_nb_dir = vault_dir / slug

    assert local_nb_dir.exists()
    assert vault_nb_dir.exists()

    local_files = list(local_nb_dir.glob("*.md"))
    vault_files = list(vault_nb_dir.glob("*.md"))

    assert len(local_files) >= 2
    assert len(vault_files) >= 2

    # Check transcript presence in both folders
    local_contents = [f.read_text(encoding="utf-8") for f in local_files]
    vault_contents = [f.read_text(encoding="utf-8") for f in vault_files]

    assert any("neural network compression" in c for c in local_contents)
    assert any("neural network compression" in c for c in vault_contents)


# ---------------------------------------------------------------------------
# Scenario 5 Step Definitions
# ---------------------------------------------------------------------------


@given("minimal global setup is complete and active targets exist")
def given_setup_complete_and_active_targets_exist(context: dict[str, Any], tmp_path: Path) -> None:
    """Setup app with active NotebookLM target gateway and cloud backup folder."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)
    mock_gw = MagicMock()
    mock_gw.is_authenticated.return_value = True
    mock_gw.authenticate.return_value = True
    app._target_gateway = mock_gw  # noqa: SLF001

    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        return_value={"status": "ok"}
    )

    cloud_backup_dir = tmp_path / "cloud_mirror"
    cloud_backup_dir.mkdir(parents=True, exist_ok=True)

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["mock_gateway"] = mock_gw
    context["cloud_backup_dir"] = cloud_backup_dir
    context["tmp_path"] = tmp_path


@when(
    "the user discovers similar resources by topic or existing notebook content in Step 1 Import, "
    "selects candidate URLs via checklist, runs Step 2 Process, and exports to both NotebookLM "
    "and Cloud Storage Backup in Step 3 Export (resolving JIT cloud folder prompt)"
)
def when_user_discovers_similar_resources_and_exports_multitarget(
    context: dict[str, Any],
) -> None:
    """Discover similar resources, select candidate URLs, process, and export to multi-targets."""
    view: ImportExportView = context["view"]
    cloud_backup_dir: Path = context["cloud_backup_dir"]

    # Mock ResourceRecommendationEngine
    mock_recs = [
        ResourceRecommendation(
            url="https://arxiv.org/abs/2103.00020",
            title="Learning Transferable Visual Models",
            snippet="CLIP research paper abstract and methodology.",
            relevance_score=0.94,
        ),
        ResourceRecommendation(
            url="https://arxiv.org/abs/1706.03762",
            title="Attention Is All You Need",
            snippet="Transformer architecture foundation paper.",
            relevance_score=0.98,
        ),
    ]

    view._topic_field.value = "transformer architectures"  # noqa: SLF001
    with patch.object(
        ResourceRecommendationEngine,
        "recommend_resources",
        return_value=mock_recs,
    ):
        view._on_discover_resources_clicked()  # noqa: SLF001
        view._on_stage_discover_results_clicked()  # noqa: SLF001

    assert len(view.state.candidate_sources) >= 2

    view.state.auto_compaction = False
    written = view.process_to_local_disk()
    context["written_paths"] = written

    # Step 3 Multi-target export via UI callbacks
    view.dest_notebooklm = True
    view._on_dest_cloud_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view.dest_disk_only = False
    view._cloud_backup_field.value = str(cloud_backup_dir)  # noqa: SLF001
    view._on_save_cloud_preferences_clicked()  # noqa: SLF001

    export_results = view.execute_export()
    context["export_results"] = export_results


@then(
    "100% of selected resources are processed on disk, uploaded to NotebookLM, and mirrored "
    "to the selected Google Drive, Dropbox, or OneDrive folder"
)
def then_resources_processed_uploaded_and_mirrored(
    context: dict[str, Any],
) -> None:
    """Verify resources were uploaded to NotebookLM and mirrored to Cloud Backup."""
    view: ImportExportView = context["view"]
    cloud_backup_dir: Path = context["cloud_backup_dir"]
    store: AppConfigStore = context["config_store"]
    export_results: list[str] = context["export_results"]
    cfg = store.load()

    slug = view.state.active_notebook_slug
    local_nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    cloud_matches = sorted(p for p in cloud_backup_dir.iterdir() if p.is_dir())
    assert len(cloud_matches) == 1, f"Expected 1 timestamped backup for {slug}, got {cloud_matches}"
    cloud_nb_dir = cloud_matches[0]
    assert cloud_nb_dir.name.startswith(("default_", slug.replace("_", "-"), slug))

    assert local_nb_dir.exists()
    assert cloud_nb_dir.exists()

    local_files = list(local_nb_dir.glob("*.md"))
    cloud_files = list(cloud_nb_dir.glob("*.md"))

    assert len(local_files) >= 2
    assert len(cloud_files) >= 2

    assert any(res == "NotebookLM" for res in export_results)
    assert any(res.startswith("Cloud Backup (") for res in export_results)


# ---------------------------------------------------------------------------
# Scenario 6 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "minimal global setup is complete while IMAP credentials and target API settings "
    "are unconfigured"
)
def given_setup_complete_with_unconfigured_imap_and_target_api(
    context: dict[str, Any], tmp_path: Path
) -> None:
    """Setup app with unconfigured IMAP credentials and target API."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    cfg.primary_email = ""
    cfg.target_endpoint = ""
    store.save(cfg)

    app, view = _create_app_and_view(store)
    view.state.target_endpoint = ""
    view.state.target_api_key = ""
    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        return_value={"status": "ok"}
    )

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["tmp_path"] = tmp_path


@when(
    "the user selects IMAP email in Step 1 Import (entering credentials Just-In-Time), "
    "processes messages and attachments in Step 2 Process, and exports to AnythingLLM or LocalRAG "
    "in Step 3 Export (entering endpoint/API key Just-In-Time)"
)
def when_user_imports_imap_jit_and_exports_anythingllm(
    context: dict[str, Any],
) -> None:
    """Enter JIT IMAP credentials, scan emails/attachments, process, and export to AnythingLLM."""
    view: ImportExportView = context["view"]

    # JIT IMAP credentials
    view._imap_user_field.value = "researcher@example.com"  # noqa: SLF001
    view._imap_pass_field.value = "secret_app_password"  # noqa: SLF001
    view._on_save_imap_clicked()  # noqa: SLF001

    email_doc = SourceDocument(
        id="imap_msg_1",
        title="Weekly Lab Digest",
        content="Weekly summary of findings and literature references.",
        url="imap://inbox/101",
        content_hash=ContentHash.from_payload("Weekly summary of findings"),
    )
    attachment_doc = SourceDocument(
        id="imap_attach_1",
        title="appendix_data.csv",
        content="param,value\nlr,0.001\nepochs,50",
        url="imap://inbox/101/attach/1",
        content_hash=ContentHash.from_payload("param,value\nlr,0.001"),
    )

    with (
        patch.object(IMAPEmailAdapter, "connect"),
        patch.object(IMAPEmailAdapter, "disconnect"),
        patch.object(IMAPEmailAdapter, "search_inbox", return_value=[MagicMock()]),
        patch.object(
            IMAPEmailAdapter,
            "convert_to_source_documents",
            return_value=[email_doc, attachment_doc],
        ),
    ):
        view._on_scan_imap_clicked()  # noqa: SLF001

    view.state.auto_compaction = False
    written = view.process_to_local_disk()
    context["written_paths"] = written

    # Step 3 JIT AnythingLLM export via UI callbacks
    view._on_dest_anythingllm_changed(ft.Event(name="change", control=ft.Checkbox(value=True)))  # noqa: SLF001
    view.dest_disk_only = False
    view._anythingllm_endpoint_field.value = "http://localhost:3001/api/v1"  # noqa: SLF001
    view._anythingllm_key_field.value = "sk-anythingllm-secret-key"  # noqa: SLF001
    view._on_save_anythingllm_preferences_clicked()  # noqa: SLF001

    export_results = view.execute_export()
    context["export_results"] = export_results


@then(
    "every matching email and attachment is cleaned under notebooks/<notebook_slug>/ "
    "and synced to the configured target endpoint"
)
def then_matching_emails_and_attachments_cleaned_and_synced(
    context: dict[str, Any],
) -> None:
    """Verify email messages and attachments are cleaned to markdown and synced."""
    view: ImportExportView = context["view"]
    store: AppConfigStore = context["config_store"]
    export_results: list[str] = context["export_results"]
    cfg = store.load()

    local_nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    assert local_nb_dir.exists()

    files = list(local_nb_dir.glob("*.md"))
    assert len(files) >= 2

    contents = [f.read_text(encoding="utf-8") for f in files]
    assert any("Weekly summary" in c for c in contents)
    assert any(
        "appendix_data" in f.name or "lr,0.001" in c for f, c in zip(files, contents, strict=False)
    )

    assert any(res == "AnythingLLM" for res in export_results)
    assert cfg.primary_email == "researcher@example.com"


# ---------------------------------------------------------------------------
# Scenario 7 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "one or more existing NotebookLM notebooks alongside local files, cloud folders, or media URLs"
)
def given_existing_notebooks_alongside_local_sources(
    context: dict[str, Any], tmp_path: Path
) -> None:
    """Setup existing notebook directory and supplementary local files."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    # Populate existing notebook directory
    existing_dir = resolve_notebook_dir(cfg.workspace_dir, "Existing Notebook Alpha")
    existing_dir.mkdir(parents=True, exist_ok=True)
    (existing_dir / "extracted_topic_a.md").write_text(
        "Extracted topic A from previous NotebookLM session.", encoding="utf-8"
    )

    # Supplementary local file
    supp_file = tmp_path / "supplemental_notes.txt"
    supp_file.write_text("Supplementary notes from local researcher.", encoding="utf-8")

    app, view = _create_app_and_view(store)

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["tmp_path"] = tmp_path
    context["supp_file"] = supp_file


@when(
    "the user selects the existing notebooks and external sources together in Step 1 Import "
    "(seeing any unextractable-source warning), deduplicates and consolidates them in Step 2 "
    "Process, and exports to a target notebook or Obsidian in Step 3 Export"
)
def when_user_aggregates_existing_notebook_and_exports(
    context: dict[str, Any],
) -> None:
    """Import existing notebook sources and local files, deduplicate, and export to Obsidian."""
    view: ImportExportView = context["view"]
    supp_file: Path = context["supp_file"]
    tmp_path: Path = context["tmp_path"]

    view.build()
    view._update_existing_notebooks_options()  # noqa: SLF001
    view.switch_notebook("Unified Research")

    # Exercise guard branches before importing existing notebook sources
    view._existing_notebooks_dd.value = ""  # noqa: SLF001
    view._on_import_existing_notebook_clicked()  # noqa: SLF001
    view._existing_notebooks_dd.value = "Unified Research"  # noqa: SLF001
    view._on_import_existing_notebook_clicked()  # noqa: SLF001

    # Import existing notebook sources
    view._existing_notebooks_dd.value = "Existing Notebook Alpha"  # noqa: SLF001
    view._on_import_existing_notebook_clicked()  # noqa: SLF001

    # Ingest supplementary external file
    view._scan_files_worker(str(supp_file))  # noqa: SLF001

    view.state.auto_compaction = False
    written = view.process_to_local_disk()
    context["written_paths"] = written

    # Step 3 Export to Obsidian
    vault_dir = tmp_path / "obsidian_vault_unified"
    vault_dir.mkdir(parents=True, exist_ok=True)

    view.dest_obsidian = True
    view.dest_disk_only = False
    view._obsidian_dir_field.value = str(vault_dir)  # noqa: SLF001

    export_results = view.execute_export()
    context["vault_dir"] = vault_dir
    context["export_results"] = export_results


@then(
    "every extractable notebook source and external source is unified under the target "
    "notebook's isolated disk folder and exported cleanly to every chosen destination"
)
def then_sources_unified_under_target_disk_and_exported(
    context: dict[str, Any],
) -> None:
    """Verify aggregated notebook sources are unified in local disk and Obsidian vault."""
    view: ImportExportView = context["view"]
    vault_dir: Path = context["vault_dir"]
    store: AppConfigStore = context["config_store"]
    cfg = store.load()

    slug = view.state.active_notebook_slug
    local_nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    vault_nb_dir = vault_dir / slug

    assert local_nb_dir.exists()
    assert vault_nb_dir.exists()

    local_files = list(local_nb_dir.glob("*.md"))
    vault_files = list(vault_nb_dir.glob("*.md"))

    assert len(local_files) >= 2
    assert len(vault_files) >= 2

    # Verify both the existing notebook content and supplementary notes are present
    local_texts = [f.read_text(encoding="utf-8") for f in local_files]
    assert any("Extracted topic A" in t for t in local_texts)
    assert any("Supplementary notes" in t for t in local_texts)


# ---------------------------------------------------------------------------
# Scenario 8 Step Definitions
# ---------------------------------------------------------------------------


@given("minimal global setup is complete without active remote NotebookLM authentication")
def given_setup_complete_without_active_remote_auth(
    context: dict[str, Any], tmp_path: Path
) -> None:
    """Setup app without active NotebookLM gateway."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)
    app._target_gateway = None  # noqa: SLF001
    app.workspace_state.auth_required = False

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["tmp_path"] = tmp_path


@when(
    "the user imports local files in Step 1, processes them onto isolated disk storage in Step 2, "
    "and selects Google NotebookLM in Step 3 Export"
)
def when_user_imports_processes_and_selects_unauthenticated_notebooklm(
    context: dict[str, Any],
) -> None:
    """Import local files, process to disk, and attempt export to unauthenticated NotebookLM."""
    view: ImportExportView = context["view"]
    tmp_path: Path = context["tmp_path"]

    doc_file = tmp_path / "unauth_draft.md"
    doc_file.write_text("# Unauthenticated Draft\nCritical content to retain.", encoding="utf-8")
    view._scan_files_worker(str(doc_file))  # noqa: SLF001

    written = view.process_to_local_disk()
    assert written, "Step 2 process must produce local files"
    context["written_paths"] = written

    view.dest_notebooklm = True
    view.dest_disk_only = False

    results_before = view.execute_export()
    context["results_before"] = results_before


@then(
    "the app prompts Just-In-Time for authentication before completing the remote export "
    "without losing any processed local files"
)
def then_app_prompts_jit_auth_and_completes_export_without_data_loss(
    context: dict[str, Any],
) -> None:
    """Verify JIT authentication warning, check zero data loss, and complete export on re-auth."""
    view: ImportExportView = context["view"]
    app: NotebookBridgeUniversalApp = context["app"]
    written_paths: list[Path] = context["written_paths"]
    results_before: list[str] = context["results_before"]

    # Export before auth returns deferred warning with specific reason
    assert any(r.startswith("NotebookLM (Deferred") for r in results_before)

    # Flag auth requirement on workspace state
    view.state.auth_required = True
    view._refresh_jit_panels()  # noqa: SLF001

    # Verify zero data loss on disk
    for p in written_paths:
        assert p.exists()
        assert "Critical content to retain" in p.read_text(encoding="utf-8")

    # Complete JIT authentication
    mock_gw = MagicMock()
    mock_gw.is_authenticated.return_value = True
    mock_gw.authenticate.return_value = True
    app._target_gateway = mock_gw  # noqa: SLF001
    view.state.auth_required = False
    view.coordinator.execute_target_pipeline = MagicMock(  # type: ignore[method-assign]
        return_value={"status": "ok"}
    )

    # Re-attempt export now that gateway is authenticated
    results_after = view.execute_export()
    assert any(r == "NotebookLM" for r in results_after)


# ---------------------------------------------------------------------------
# Scenario 9 Step Definitions
# ---------------------------------------------------------------------------


@given(
    "a monitored source and destination configuration registered under "
    "Auto-Update Schedule in Import, Process, and Export"
)
def given_monitored_source_and_destination_registered_for_schedule(
    context: dict[str, Any], tmp_path: Path
) -> None:
    """Register daily auto-update schedule and monitor initial document."""
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    store.save(cfg)

    app, view = _create_app_and_view(store)

    # Initial file
    init_file = tmp_path / "monitored_spec.txt"
    init_file.write_text("Specification V1.0 initial baseline.", encoding="utf-8")
    view._scan_files_worker(str(init_file))  # noqa: SLF001
    view.process_to_local_disk()

    # Register OS scheduler via UI handler
    with patch.object(
        OSSchedulerAdapter,
        "install_schedule",
        return_value=ScheduleStatus(
            installed=True,
            backend="crontab",
            frequency="daily",
            command="notebookbridge watch --run-once --notebook default",
        ),
    ):
        view._schedule_freq_dd.value = "daily"  # noqa: SLF001
        view._on_register_schedule_clicked()  # noqa: SLF001
        assert "daily" in view.status_message

    backup_dir = tmp_path / "scheduled_cloud_backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    view.dest_cloud_backup = True
    view.dest_disk_only = False
    view._cloud_backup_field.value = str(backup_dir)  # noqa: SLF001

    context["app"] = app
    context["view"] = view
    context["config_store"] = store
    context["monitored_file"] = init_file
    context["backup_dir"] = backup_dir
    context["tmp_path"] = tmp_path


@when("the OS background schedule triggers after an upstream content change")
def when_os_background_schedule_triggers_after_upstream_change(
    context: dict[str, Any],
) -> None:
    """Trigger update when upstream content changes."""
    view: ImportExportView = context["view"]
    monitored_file: Path = context["monitored_file"]

    # Upstream content modification
    monitored_file.write_text(
        "Specification V2.0 updated baseline with added modules.", encoding="utf-8"
    )
    view._scan_files_worker(str(monitored_file))  # noqa: SLF001

    diff = view.preview_diff()
    context["diff"] = diff

    written = view.process_to_local_disk()
    context["written_paths"] = written

    export_results = view.execute_export()
    context["export_results"] = export_results


@then(
    "changed sources are re-imported, re-processed under notebooks/<notebook_slug>/, "
    "and exported to all configured destinations"
)
def then_changed_sources_reprocessed_and_exported(
    context: dict[str, Any],
) -> None:
    """Verify updated content was re-processed under notebook dir and mirrored to backup."""
    view: ImportExportView = context["view"]
    backup_dir: Path = context["backup_dir"]
    store: AppConfigStore = context["config_store"]
    export_results: list[str] = context["export_results"]
    cfg = store.load()

    slug = view.state.active_notebook_slug
    local_nb_dir = resolve_notebook_dir(cfg.workspace_dir, view.state.active_notebook)
    backup_matches = sorted(p for p in backup_dir.iterdir() if p.is_dir())
    assert len(backup_matches) == 1, (
        f"Expected 1 timestamped backup for {slug}, got {backup_matches}"
    )
    backup_nb_dir = backup_matches[0]
    assert backup_nb_dir.name.startswith(("default_", slug.replace("_", "-"), slug))

    assert local_nb_dir.exists()
    assert backup_nb_dir.exists()

    local_files = list(local_nb_dir.glob("*.md"))
    backup_files = list(backup_nb_dir.glob("*.md"))

    assert local_files, "Local processed files must exist"
    assert backup_files, "Backup mirrored files must exist"

    # Confirm updated content appears in processed and exported files
    local_texts = [f.read_text(encoding="utf-8") for f in local_files]
    backup_texts = [f.read_text(encoding="utf-8") for f in backup_files]

    assert any("Specification V2.0" in t for t in local_texts)
    assert any("Specification V2.0" in t for t in backup_texts)
    assert any(r.startswith("Cloud Backup (") for r in export_results)


# ---------------------------------------------------------------------------
# Scenario 10 Step Definitions (Multi-target NotebookLM + AnythingLLM)
# ---------------------------------------------------------------------------


@when("the user stages sources and checks both NotebookLM and AnythingLLM in Step 3 Export")
def when_user_checks_both_notebooklm_and_anythingllm(context: dict[str, Any]) -> None:
    """Stage source, seed an AnythingLLM ledger mismatch, and export to both targets."""
    view: ImportExportView = context["view"]
    dest_name = "Multi Target NB"
    dest_slug = sanitize_notebook_slug(dest_name)
    doc = SourceDocument(
        id="multi_tgt_doc_1",
        title="Multi Target Spec",
        content="Multi target body content for NotebookLM and AnythingLLM.",
        content_hash=ContentHash.from_payload(
            "Multi target body content for NotebookLM and AnythingLLM."
        ),
    )
    view.state.extracted_documents = [doc]
    view.available_export_notebooks = [dest_name]
    view.selected_export_notebooks = {dest_name}

    ledger_svc = SyncLedgerService(view.state.state_dir)
    ledger_svc.commit_export_mapping(
        notebook_slug=dest_slug,
        target_type="anythingllm",
        entries=[
            SyncLedgerEntry(
                source_id=doc.id,
                part_index=0,
                title=doc.title,
                content_hash=ContentHash.from_payload("stale anythingllm hash").hash_value,
                logical_hash=ContentHash.from_logical_payload("stale anythingllm hash").hash_value,
                target_type="anythingllm",
                notebook_slug=dest_slug,
                target_destination_id=dest_slug,
                target_destination_name=dest_name,
            )
        ],
    )

    view.dest_disk_only = False
    view.dest_notebooklm = True
    view.dest_anythingllm = True
    view.state.target_endpoint = "http://localhost:3001"
    view.state.target_api_key = "test-key"  # pragma: allowlist secret

    audit_report = view.run_metadata_audit(auto_fix=False)
    context["multi_audit_report"] = audit_report
    view.apply_metadata_auto_fixes()
    export_results = view.execute_export()
    context["multi_export_results"] = export_results
    context["multi_dest_slug"] = dest_slug


@then(
    "MetadataAuditService audits both targets and execute_export uploads and commits "
    "sync_ledger.json entries for both NotebookLM and AnythingLLM"
)
def then_both_notebooklm_and_anythingllm_audited_exported_and_ledgered(
    context: dict[str, Any],
) -> None:
    """Verify audit, execute_target_pipeline, and ledger commits ran for both targets."""
    view: ImportExportView = context["view"]
    audit_report = context["multi_audit_report"]
    export_results: list[str] = context["multi_export_results"]
    dest_slug: str = context["multi_dest_slug"]

    assert any(issue.field_name == "ledger.content_hash" for issue in audit_report.issues)
    assert any(r == "NotebookLM" for r in export_results)
    assert any(r == "AnythingLLM" for r in export_results)

    pipeline_mock: MagicMock = view.coordinator.execute_target_pipeline  # type: ignore[assignment]
    assert pipeline_mock.call_count == 2
    called_targets = {
        call.kwargs["target_provider"].target_name() for call in pipeline_mock.call_args_list
    }
    assert called_targets == {"notebooklm", "anythingllm"}

    ledger = SyncLedgerService(view.state.state_dir).load_ledger()
    nlm_key = make_entry_key("multi_tgt_doc_1", 0, "notebooklm", dest_slug)
    allm_key = make_entry_key("multi_tgt_doc_1", 0, "anythingllm", dest_slug)
    assert nlm_key in ledger.entries
    assert allm_key in ledger.entries
