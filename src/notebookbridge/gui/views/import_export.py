"""UC-1: Import, Process & Export view for multi-source intake, compaction, and export."""

from __future__ import annotations

import contextlib
import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import flet as ft

from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter, IMAPProvider
from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.extractors.recursive_url_crawler import RecursiveUrlCrawler
from notebookbridge.gui.bookmark_wizard import (
    BookmarkSelectionItem,
    deselect_all_bookmarks,
    get_selected_bookmarks,
    load_bookmark_checklist,
    select_all_bookmarks,
    toggle_bookmark,
    toggle_folder,
)
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator, build_target_provider
from notebookbridge.gui.state import (
    ClearStagedSnapshot,
    FriendlyErrorTranslator,
    GuiWorkspaceState,
)
from notebookbridge.gui.targets import validate_destination_name
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine
from notebookbridge.services.source_library import SourceLibraryService

if TYPE_CHECKING:
    from notebookbridge.gui.config import AppConfig

logger = logging.getLogger(__name__)

SOURCE_TYPES: Final[list[str]] = [
    "Files & Folders",
    "Web URLs & Crawls",
    "Browser Bookmarks",
    "Cloud Drives",
    "YouTube & Podcasts",
    "IMAP Email",
    "Discover Similar",
    "Existing Notebooks",
]


class ImportExportView:
    """UC-1 view component for multi-source import, local processing, and target export."""

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app: Any = app

        # State mirrors
        self.active_notebook_name: str = self.state.active_notebook
        self.selected_source_type: str = "Files & Folders"
        self.status_message: str = "Ready to import sources."
        self.last_diff: dict[str, int] | None = None
        self.last_processed_paths: list[Path] = []

        # Bookmark items
        self._bookmark_items: list[BookmarkSelectionItem] = []

        # Export destination toggles
        self.dest_disk_only: bool = True
        self.dest_notebooklm: bool = False
        self.dest_obsidian: bool = False
        self.dest_anythingllm: bool = False
        self.dest_cloud_backup: bool = False

        # Schedule and process settings
        self.schedule_frequency: str = "daily"
        self.enable_dedup: bool = True
        self.enable_boilerplate: bool = True
        self.max_words: int = self.state.max_words
        self.sync_mode: str = "FULL_SYNC"

        # Internal file picker service reference
        self._file_picker: ft.FilePicker | None = None

        # Root and feedback text controls
        self._root_control: ft.Control | None = None
        self._diff_summary_text = ft.Text(
            "Dry-run diff not generated yet. Click 'Preview Changes'.",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._process_feedback_text = ft.Text("", size=13, weight=ft.FontWeight.W_500)
        self._export_feedback_text = ft.Text("", size=13, weight=ft.FontWeight.W_500)
        self._schedule_feedback_text = ft.Text("", size=12, color=ft.Colors.GREY_700)
        self._error_card_container = ft.Container(visible=False)

        # Initialize sub-sections
        self._init_source_controls()
        self._init_process_controls()
        self._init_export_controls()

    def _init_source_controls(self) -> None:
        self._notebook_field = ft.TextField(
            label="Active Notebook Name",
            value=self.active_notebook_name,
            hint_text="e.g. Research Sync",
            expand=True,
            on_change=self._on_notebook_name_changed,
            on_submit=self._on_switch_notebook_clicked,
        )
        self._file_path_field = ft.TextField(
            label="Directory or File Path to Ingest",
            hint_text="e.g. /home/user/documents or C:\\docs",
            expand=True,
            on_submit=self._on_scan_files_clicked,
        )
        self._file_scan_status = ft.Text(
            "Ready to scan local path.", size=12, color=ft.Colors.GREY_700
        )
        self._web_url_field = ft.TextField(
            label="Seed Web URL",
            hint_text="https://example.com/docs",
            expand=True,
            on_submit=self._on_crawl_web_clicked,
        )
        self._crawl_depth_field = ft.TextField(
            label="Max Depth", value="2", width=110, on_submit=self._on_crawl_web_clicked
        )
        self._crawl_max_pages_field = ft.TextField(
            label="Max Pages", value="10", width=110, on_submit=self._on_crawl_web_clicked
        )
        self._robots_chk = ft.Checkbox(label="Respect robots.txt", value=True)
        self._crawl_status = ft.Text("Ready to crawl web URL.", size=12, color=ft.Colors.GREY_700)
        self._bookmark_path_field = ft.TextField(
            label="Browser Bookmark Export File",
            hint_text="bookmarks.html or bookmarks.json",
            expand=True,
            on_submit=self._on_load_bookmarks_clicked,
        )
        self._bookmark_status = ft.Text(
            "Ready to load bookmarks.", size=12, color=ft.Colors.GREY_700
        )
        self._bookmark_checklist_container = ft.Container()
        self._cloud_url_field = ft.TextField(
            label="Cloud Drive URL (Google Drive, Dropbox, OneDrive)",
            hint_text="https://drive.google.com/drive/folders/...",
            expand=True,
            on_submit=self._on_queue_cloud_clicked,
        )
        self._media_url_field = ft.TextField(
            label="Media URL (YouTube, Vimeo, Podcast RSS)",
            hint_text="https://youtube.com/watch?v=... or https://podcast.rss",
            expand=True,
            on_submit=self._on_extract_media_clicked,
        )
        self._media_max_items_field = ft.TextField(
            label="Max Items", value="5", width=110, on_submit=self._on_extract_media_clicked
        )
        self._media_stt_chk = ft.Checkbox(label="Enable STT Fallback", value=True)
        self._imap_host_field = ft.TextField(
            label="IMAP Host",
            value="imap.gmail.com",
            expand=True,
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_port_field = ft.TextField(
            label="Port", value="993", width=100, on_submit=self._on_scan_imap_clicked
        )
        self._imap_user_field = ft.TextField(
            label="IMAP Email / Username",
            value=self.config_store.load().primary_email,
            expand=True,
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_pass_field = ft.TextField(
            label="App Password",
            password=True,
            can_reveal_password=True,
            expand=True,
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_folder_field = ft.TextField(
            label="Folder", value="INBOX", width=130, on_submit=self._on_scan_imap_clicked
        )
        self._imap_subject_field = ft.TextField(
            label="Subject Filter Query",
            hint_text="e.g. Research Brief",
            expand=True,
            on_submit=self._on_scan_imap_clicked,
        )
        self._topic_field = ft.TextField(
            label="Topic / Keyword Query",
            hint_text="e.g. Machine learning optimization",
            expand=True,
            on_submit=self._on_discover_resources_clicked,
        )
        self._topic_max_field = ft.TextField(
            label="Max Results", value="5", width=110, on_submit=self._on_discover_resources_clicked
        )
        self._topic_rel_field = ft.TextField(
            label="Min Relevance (0-1)",
            value="0.6",
            width=130,
            on_submit=self._on_discover_resources_clicked,
        )
        self._existing_notebooks_dd = ft.Dropdown(
            label="Available Notebooks",
            options=[],
            expand=True,
        )
        self._candidate_filter_field = ft.TextField(
            label="Filter staged sources",
            hint_text="Search staged by title or path...",
            expand=True,
            on_change=self._on_candidate_filter_changed,
            on_submit=self._on_candidate_filter_submitted,
        )
        self._candidate_container = ft.Container()
        self._source_chips_row = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8)
        self._source_panel_container = ft.Container(padding=8)

    def _init_process_controls(self) -> None:
        self._dedup_chk = ft.Checkbox(
            label="Enable deduplication",
            value=self.enable_dedup,
            on_change=self._on_dedup_changed,
        )
        self._boilerplate_chk = ft.Checkbox(
            label="Strip boilerplate / header noise",
            value=self.enable_boilerplate,
            on_change=self._on_boilerplate_changed,
        )
        self._source_lib_always_chk = ft.Checkbox(
            label="Source Library (Always Saved Uncompacted)",
            value=True,
            disabled=True,
        )
        self._max_words_field = ft.TextField(
            label="Max Words per Bundle",
            value=str(self.max_words),
            width=180,
            on_change=self._on_max_words_changed,
            on_submit=self._on_preview_diff_clicked,
        )
        self._sync_mode_dropdown = ft.Dropdown(
            label="Consolidation Mode",
            value=self.sync_mode,
            options=[
                ft.dropdown.Option("FULL_SYNC", "Full Sync"),
                ft.dropdown.Option("INCREMENTAL", "Incremental"),
                ft.dropdown.Option("DRY_RUN", "Dry Run Only"),
            ],
            width=180,
        )

    def _init_export_controls(self) -> None:
        self.selected_export_notebooks: set[str] = {self.active_notebook_name}
        self.available_export_notebooks: list[str] = [self.active_notebook_name]
        self._inline_create_name_field = ft.TextField(
            label="New destination name",
            hint_text="Enter notebook or vault name",
            expand=True,
            on_submit=self._on_inline_create_submitted,
        )
        self._inline_create_error_text = ft.Text("", color=ft.Colors.ERROR, size=12, visible=False)
        self._inline_create_btn = ft.FilledButton(
            "Add Destination",
            icon=ft.Icons.ADD,
            tooltip="Create and select this destination",
            on_click=self._on_inline_create_clicked,
        )
        self._export_notebooks_checklist = ft.Column(spacing=4)
        self._render_export_notebooks_checklist()

        self._dest_disk_chk = ft.Checkbox(
            label="Keep on Disk Only",
            value=self.dest_disk_only,
            on_change=self._on_dest_disk_changed,
        )
        self._dest_notebooklm_chk = ft.Checkbox(
            label="Google NotebookLM",
            value=self.dest_notebooklm,
            on_change=self._on_dest_notebooklm_changed,
        )
        self._dest_obsidian_chk = ft.Checkbox(
            label="Obsidian / Logseq Vault",
            value=self.dest_obsidian,
            on_change=self._on_dest_obsidian_changed,
        )
        self._dest_anythingllm_chk = ft.Checkbox(
            label="AnythingLLM / LocalRAG",
            value=self.dest_anythingllm,
            on_change=self._on_dest_anythingllm_changed,
        )
        self._dest_cloud_chk = ft.Checkbox(
            label="Cloud Storage Backup",
            value=self.dest_cloud_backup,
            on_change=self._on_dest_cloud_changed,
        )

        loaded_cfg = self.config_store.load()
        self._obsidian_dir_field = ft.TextField(
            label="Obsidian Vault Directory",
            value=loaded_cfg.obsidian_vault_dir,
            hint_text="e.g. /home/user/Obsidian/Vault",
            expand=True,
            on_submit=self._on_save_obsidian_preferences_clicked,
        )
        ep_default = (
            loaded_cfg.target_endpoint
            or self.state.target_endpoint
            or "http://localhost:3001/api/v1"
        )
        self._anythingllm_endpoint_field = ft.TextField(
            label="AnythingLLM Endpoint URL",
            value=ep_default,
            expand=True,
            on_submit=self._on_save_anythingllm_preferences_clicked,
        )
        self._anythingllm_key_field = ft.TextField(
            label="AnythingLLM API Key",
            value=self.state.target_api_key,
            password=True,
            can_reveal_password=True,
            expand=True,
            on_submit=self._on_save_anythingllm_preferences_clicked,
        )
        self._cloud_backup_field = ft.TextField(
            label="Cloud Backup Directory",
            value=loaded_cfg.cloud_backup_dir,
            hint_text="e.g. /home/user/CloudBackup",
            expand=True,
            on_submit=self._on_save_cloud_preferences_clicked,
        )
        self._obsidian_jit_container = ft.Container(visible=self.dest_obsidian)
        self._anythingllm_jit_container = ft.Container(visible=self.dest_anythingllm)
        self._cloud_jit_container = ft.Container(visible=self.dest_cloud_backup)
        self._notebooklm_note_container = ft.Container(visible=self.dest_notebooklm)

        self._schedule_freq_dd = ft.Dropdown(
            label="Schedule Frequency",
            value=self.schedule_frequency,
            options=[
                ft.dropdown.Option("hourly", "Hourly"),
                ft.dropdown.Option("daily", "Daily"),
                ft.dropdown.Option("weekly", "Weekly"),
            ],
            width=150,
        )

    # --- Property Accessors ---

    @property
    def state(self) -> GuiWorkspaceState:
        """Return shared GuiWorkspaceState from app or create fallback."""
        ws_state = getattr(self.app, "workspace_state", None)
        if isinstance(ws_state, GuiWorkspaceState):
            return ws_state
        fallback = GuiWorkspaceState()
        self.app.workspace_state = fallback
        return fallback

    @property
    def coordinator(self) -> PipelineCoordinator:
        """Return shared PipelineCoordinator from app or create fallback."""
        coord = getattr(self.app, "coordinator", None)
        if isinstance(coord, PipelineCoordinator):
            return coord
        fallback = PipelineCoordinator()
        self.app.coordinator = fallback
        return fallback

    @property
    def config_store(self) -> AppConfigStore:
        """Return AppConfigStore from app or create fallback."""
        store = getattr(self.app, "config_store", None)
        if isinstance(store, AppConfigStore):
            return store
        fallback = AppConfigStore()
        self.app.config_store = fallback
        return fallback

    # --- Status & UI Update Helpers ---

    def _apply_mounted_update(self, control: ft.Control) -> None:
        """Safely update a Flet control only if attached to an active page."""
        with contextlib.suppress(RuntimeError, AttributeError):
            if getattr(control, "page", None) is not None:
                control.update()

    def update_page(self) -> None:
        """Refresh mounted Flet page if attached."""
        sync_fn = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_fn):
            sync_fn()
            return
        page = getattr(self.app, "_page", None)
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def _set_status(
        self, message: str, *, is_error: bool = False, progress: int | None = None
    ) -> None:
        """Update unified status message across app and local status bar."""
        self.status_message = message
        if is_error:
            logger.warning("ImportExportView status error: %s", message)

        set_bar_fn = getattr(self.app, "set_status_bar", None)
        if callable(set_bar_fn):
            with contextlib.suppress(Exception):
                set_bar_fn(message, progress=progress or 0.0)
        elif hasattr(self.app, "_stage_status_label"):
            self.app._stage_status_label = message  # noqa: SLF001
            if progress is not None and hasattr(self.app, "_job_progress"):
                self.app._job_progress = progress  # noqa: SLF001

        self.update_page()

    def record_error(self, exc: BaseException, feedback: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator and surface to user."""
        msg = str(exc).lower()
        if "not authenticated" in msg or "notebookbridge auth" in msg:
            self.state.auth_required = True
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        warning_str = f"[WARN] {report.title}: {report.user_guidance}"
        if feedback is not None:
            feedback.value = warning_str
            feedback.color = ft.Colors.RED_700
        self._set_status(f"[WARN] {report.title}", is_error=True)

        self._error_card_container.content = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.ERROR, size=20),
                                ft.Text(
                                    report.title,
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                    color=ft.Colors.ERROR,
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Text(report.user_guidance, size=13),
                        ft.ExpansionTile(
                            title=ft.Text("Technical Details", size=12),
                            controls=[
                                ft.Container(
                                    content=ft.Text(str(exc), size=11, font_family="monospace"),
                                    padding=8,
                                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                                    border_radius=4,
                                )
                            ],
                        ),
                    ],
                    spacing=8,
                ),
                padding=12,
            )
        )
        self._error_card_container.visible = True
        self.update_page()

    def _render_export_notebooks_checklist(self) -> None:
        checks: list[ft.Control] = []
        for nb in self.available_export_notebooks:
            is_chk = nb in self.selected_export_notebooks

            def _make_toggle(target_nb: str) -> Any:  # noqa: ANN401
                def _handler(_e: Any = None) -> None:  # noqa: ANN401
                    if target_nb in self.selected_export_notebooks:
                        if len(self.selected_export_notebooks) > 1:
                            self.selected_export_notebooks.remove(target_nb)
                    else:
                        self.selected_export_notebooks.add(target_nb)

                return _handler

            checks.append(
                ft.Checkbox(
                    label=nb,
                    value=is_chk,
                    on_change=_make_toggle(nb),
                    tooltip=f"Select {nb} for export",
                )
            )
        self._export_notebooks_checklist.controls = checks

    def _inline_create_destination(self, name: str | None = None) -> bool:
        """Validate and create missing destination inline without upfront setup friction."""
        target_name = (
            name if name is not None else self._inline_create_name_field.value or ""
        ).strip()
        try:
            clean_name = validate_destination_name(target_name)
        except ValidationError as exc:
            self._inline_create_error_text.value = str(exc)
            self._inline_create_error_text.visible = True
            self._inline_create_name_field.error = str(exc)
            self._apply_mounted_update(self._inline_create_error_text)
            self._apply_mounted_update(self._inline_create_name_field)
            return False

        if clean_name not in self.available_export_notebooks:
            self.available_export_notebooks.append(clean_name)
        self.selected_export_notebooks.add(clean_name)

        self._inline_create_error_text.value = ""
        self._inline_create_error_text.visible = False
        self._inline_create_name_field.error = None
        self._inline_create_name_field.value = ""

        self._render_export_notebooks_checklist()
        self._apply_mounted_update(self._inline_create_error_text)
        self._apply_mounted_update(self._inline_create_name_field)
        self._apply_mounted_update(self._export_notebooks_checklist)
        return True

    def _on_inline_create_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self._inline_create_destination()

    def _on_inline_create_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._inline_create_destination()

    def _on_candidate_filter_changed(self, _e: Any = None) -> None:  # noqa: ANN401
        self._update_candidate_list()
        self.update_page()

    def _on_candidate_filter_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self._update_candidate_list()
        self.update_page()

    def _upsert_extracted_document(self, doc: SourceDocument) -> None:
        """Upsert document into extracted_documents and invalidate clear staged snapshot."""
        setattr(self.state, "clear_staged_snapshot", None)  # noqa: B010
        setattr(self.app, "_clear_staged_snapshot", None)  # noqa: B010
        existing = next((d for d in self.state.extracted_documents if d.id == doc.id), None)
        if existing is not None:
            self.state.extracted_documents.remove(existing)
        self.state.extracted_documents.append(doc)
        cand = {
            "id": doc.id,
            "title": doc.title,
            "file_type": "markdown",
            "path_or_url": doc.metadata.resource_location or doc.url or "",
            "content": doc.content,
            "content_preview": doc.content[:200],
            "selected": True,
        }
        self.state.merge_candidates([cand])
        self._update_candidate_list()
        self.update_page()

    def _show_clear_undo_snack_bar(self) -> None:
        """Display 5-second SnackBar with Undo action when staged sources are cleared."""
        page = getattr(self.app, "_page", None)
        snack = ft.SnackBar(
            content=ft.Text("Staged sources cleared"),
            action="Undo",
            duration=5000,
            on_action=lambda _e: self.undo_clear_staged(),
        )
        if page is not None:
            page.snack_bar = snack
            snack.open = True
            with contextlib.suppress(Exception):
                page.update()

    def undo_clear_staged(self) -> None:
        """Restore staged sources from snapshot across view switches."""
        snapshot = getattr(self.state, "clear_staged_snapshot", None) or getattr(
            self.app, "_clear_staged_snapshot", None
        )
        if isinstance(snapshot, ClearStagedSnapshot):
            self.state.candidate_sources = list(snapshot.candidate_sources)
            self.state.extracted_documents = list(snapshot.extracted_documents)
            self.state.consolidated_bundles = list(snapshot.consolidated_bundles)
            setattr(self.state, "clear_staged_snapshot", None)  # noqa: B010
            setattr(self.app, "_clear_staged_snapshot", None)  # noqa: B010
            self._update_candidate_list()
            self._refresh_diff_view()
            self._set_status(f"[OK] Restored staged sources for '{self.state.active_notebook}'.")
            self.update_page()

    # --- File/Directory Picker Services ---

    def _ensure_file_picker(self) -> ft.FilePicker | None:
        page = getattr(self.app, "_page", None)
        if page is None:
            return None
        services = getattr(page, "services", None)
        if isinstance(services, list):
            existing = next((svc for svc in services if isinstance(svc, ft.FilePicker)), None)
            if existing is not None:
                self._file_picker = existing
                return existing
        if self._file_picker is None:
            with contextlib.suppress(Exception):
                self._file_picker = ft.FilePicker()
        if (
            self._file_picker is not None
            and isinstance(services, list)
            and self._file_picker not in services
        ):
            services.append(self._file_picker)
        return self._file_picker

    def _pick_directory(self, target_field: ft.TextField, title: str) -> None:
        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            try:
                chosen = await picker.get_directory_path(dialog_title=title)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc)
            else:
                if chosen:
                    target_field.value = chosen
                    target_field.error = None
                    self.update_page()

        page.run_task(_pick)

    def _pick_file(
        self,
        target_field: ft.TextField,
        title: str,
        allowed_extensions: list[str] | None = None,
    ) -> None:
        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            try:
                ftype = (
                    ft.FilePickerFileType.CUSTOM
                    if allowed_extensions
                    else ft.FilePickerFileType.ANY
                )
                files = await picker.pick_files(
                    dialog_title=title,
                    file_type=ftype,
                    allowed_extensions=allowed_extensions,
                    allow_multiple=False,
                )
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc)
            else:
                if files and files[0].path:
                    target_field.value = files[0].path
                    target_field.error = None
                    self.update_page()

        page.run_task(_pick)

    # --- Core Document Synthesis ---

    def collect_documents(self) -> list[SourceDocument]:
        """Synthesize SourceDocuments from active candidate_sources and extracted_documents."""
        docs: list[SourceDocument] = list(self.state.extracted_documents)
        seen_ids = {d.id for d in docs if d.id}

        for item in self.state.candidate_sources:
            if not item.get("selected", True) or item.get("is_mock"):
                continue
            cid = str(item.get("id") or item.get("path_or_url") or f"src_{len(docs) + 1}").strip()
            if cid in seen_ids:
                continue

            raw_path = str(item.get("path_or_url") or item.get("url") or "").strip()
            title = str(item.get("title") or raw_path or cid)
            content = str(item.get("content") or item.get("content_preview") or title).strip()

            if raw_path and (not content or content == title or content.startswith("Extracted")):
                p = Path(raw_path)
                if p.is_file():
                    with contextlib.suppress(OSError):
                        content = p.read_text(encoding="utf-8", errors="replace")

            doc = SourceDocument(
                id=cid,
                title=title,
                content=content or f"Source content for {title}",
                url=raw_path,
                content_hash=ContentHash.from_payload(content or title),
                metadata=ContextMetadata(source_url=raw_path),
            )
            docs.append(doc)
            seen_ids.add(cid)

        return docs

    # --- Step 1 Operations ---

    def switch_notebook(self, notebook_name: str) -> None:
        """Switch active notebook session and update the UI."""
        name = notebook_name.strip() or "default"
        self.active_notebook_name = name
        self._notebook_field.value = name
        self.state.switch_notebook(name)
        self._set_status(f"[OK] Switched active notebook to '{name}'")
        self._update_candidate_list()
        self._refresh_diff_view()
        self.update_page()

    def select_source_type(self, source_type: str) -> None:
        """Select active source type and switch the configuration sub-panel."""
        if source_type in SOURCE_TYPES:
            self.selected_source_type = source_type
            self._rebuild_source_chips()
            self._source_panel_container.content = self._build_active_source_panel()
            self.update_page()

    def load_bookmarks(self, path_or_content: str | Path) -> list[BookmarkSelectionItem]:
        """Load browser bookmark export from file path or raw HTML/JSON string."""
        items = load_bookmark_checklist(path_or_content)
        self._bookmark_items = list(items)
        self._update_bookmark_list()
        self._set_status(f"[OK] Loaded {len(items)} bookmarks.")
        self.update_page()
        return self._bookmark_items

    def select_all_bookmarks(self) -> None:
        """Select all currently loaded bookmarks."""
        self._bookmark_items = select_all_bookmarks(self._bookmark_items)
        self._update_bookmark_list()
        self.update_page()

    def deselect_all_bookmarks(self) -> None:
        """Deselect all currently loaded bookmarks."""
        self._bookmark_items = deselect_all_bookmarks(self._bookmark_items)
        self._update_bookmark_list()
        self.update_page()

    def toggle_folder(self, folder_name: str) -> None:
        """Toggle all bookmark items under folder_name."""
        self._bookmark_items = toggle_folder(self._bookmark_items, folder_name)
        self._update_bookmark_list()
        self.update_page()

    def toggle_bookmark(self, item_id: str) -> None:
        """Toggle selection for a specific bookmark item."""
        self._bookmark_items = toggle_bookmark(self._bookmark_items, item_id)
        self._update_bookmark_list()
        self.update_page()

    def stage_selected_bookmarks(self) -> int:
        """Stage all selected bookmarks into active notebook candidate_sources."""
        selected = get_selected_bookmarks(self._bookmark_items)
        candidates: list[dict[str, Any]] = []
        for item in selected:
            cid = item.id or f"bm_{hashlib.sha256(item.url.encode('utf-8')).hexdigest()[:8]}"
            candidates.append(
                {
                    "id": cid,
                    "title": item.title or item.url,
                    "path_or_url": item.url,
                    "file_type": "bookmark",
                    "selected": True,
                    "content": f"Bookmark: {item.title}\nURL: {item.url}\nFolder: {item.folder}",
                    "content_preview": f"Bookmark: {item.folder} -> {item.url}",
                }
            )
        added = self.state.merge_candidates(candidates)
        self._update_candidate_list()
        msg = (
            f"[OK] Staged {len(selected)} bookmarks ({added} new) into "
            f"'{self.state.active_notebook}'."
        )
        self._set_status(msg)
        self.update_page()
        return added

    # --- Step 2 Operations ---

    def preview_diff(self) -> dict[str, int]:
        """Generate dry-run diff preview for all staged sources."""
        docs = self.collect_documents()
        diff = self.state.preview_diff(docs)
        self.last_diff = diff
        summary_str = ", ".join(f"{k}={v}" for k, v in diff.items())
        self._diff_summary_text.value = f"[OK] Dry-run diff: {summary_str}"
        self._set_status(f"[OK] Dry-run diff preview: {summary_str}")
        self.update_page()
        return diff

    def process_to_local_disk(self) -> list[Path]:
        """Persist isolated markdown files under <workspace_dir>/notebooks/<slug>/."""
        docs = self.collect_documents()
        if not docs:
            msg = "[WARN] No candidate sources staged to process. Add sources in Step 1 first."
            self._process_feedback_text.value = msg
            self._process_feedback_text.color = ft.Colors.AMBER_800
            self._set_status(msg, is_error=True)
            self.update_page()
            return []

        cfg = self.config_store.load()
        ws_dir = Path(cfg.workspace_dir)
        exporter = LocalNotebookExporter()
        max_words_val = self.max_words
        if self._max_words_field.value:
            with contextlib.suppress(ValueError):
                max_words_val = int(self._max_words_field.value.strip())

        try:
            src_lib_svc = (
                getattr(self.app, "source_library_service", None) or SourceLibraryService()
            )
            for doc in docs:
                with contextlib.suppress(Exception):
                    src_lib_svc.write_source(doc, ws_dir)

            written = exporter.extract_notebook_sources(
                notebook_name_or_id=self.state.active_notebook,
                output_dir=ws_dir,
                compact=False,
                max_words=max_words_val,
                sources=docs,
                isolate_notebook_dir=True,
            )
            self.state.save_active_session_state()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self._process_feedback_text)
            return []
        else:
            dest_dir = resolve_notebook_dir(ws_dir, self.state.active_notebook)
            self.last_processed_paths = list(written)
            msg = f"[OK] Processed {len(written)} files to {dest_dir}"
            self._process_feedback_text.value = msg
            self._process_feedback_text.color = ft.Colors.GREEN_700
            self._set_status(msg)
            self.update_page()
            return self.last_processed_paths

    # --- Step 3 Operations ---

    def _export_to_obsidian(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        vault_path_str = (self._obsidian_dir_field.value or cfg.obsidian_vault_dir).strip()
        if not vault_path_str:
            return "[WARN] Obsidian vault directory path is required."
        exporter = ObsidianExporter()
        docs_to_export: list[SourceDocument | ConsolidatedSource] = list(docs)
        written = exporter.export_vault(
            documents=docs_to_export,
            vault_dir=Path(vault_path_str),
            notebook_name=self.state.active_notebook,
        )
        return f"Obsidian ({len(written)} files) [OK]"

    def _export_to_cloud_backup(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        backup_path_str = (self._cloud_backup_field.value or cfg.cloud_backup_dir).strip()
        if not backup_path_str:
            return "[WARN] Cloud backup directory path is required."
        dest_cloud_dir = Path(backup_path_str) / self.state.active_notebook_slug
        dest_cloud_dir.mkdir(parents=True, exist_ok=True)
        for doc in docs:
            safe_id = sanitize_notebook_slug(doc.id or doc.title)
            (dest_cloud_dir / f"{safe_id}.md").write_text(doc.content, encoding="utf-8")
        return f"Cloud Backup ({len(docs)} files) [OK]"

    def _export_to_target_pipeline(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        target_name = "NotebookLM" if self.dest_notebooklm else "AnythingLLM"
        try:
            provider = build_target_provider(
                target_name,
                base_url=self.state.target_endpoint or cfg.target_endpoint,
                api_key=self.state.target_api_key,
                vault_dir=Path(cfg.workspace_dir) / "vault",
                gateway=getattr(self.app, "_target_gateway", None),
            )
            if provider:
                if self.selected_export_notebooks:
                    target_notebooks = [nb for nb in sorted(self.selected_export_notebooks) if nb]
                elif self.state.active_notebook:
                    target_notebooks = [self.state.active_notebook]
                else:
                    target_notebooks = ["default"]
                if not target_notebooks:
                    target_notebooks = [self.state.active_notebook or "default"]
                for nb in target_notebooks:
                    self.coordinator.execute_target_pipeline(
                        self.state,
                        notebook_name=nb,
                        target_provider=provider,
                        added_or_updated=docs,
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Target export warning: %s", exc)
            return f"{target_name} (Deferred) [WARN]"
        else:
            if provider:
                return f"{target_name} [OK]"
            return f"{target_name} (Staged/Mocked) [OK]"

    def execute_export(self) -> list[str]:
        """Execute simultaneous exports to all selected destinations."""
        docs = self.collect_documents()
        if not docs:
            msg = "[WARN] No sources available to export. Process sources in Step 2 first."
            self._export_feedback_text.value = msg
            self._export_feedback_text.color = ft.Colors.AMBER_800
            self._set_status(msg, is_error=True)
            self.update_page()
            return []

        cfg = self.config_store.load()
        results: list[str] = []

        if self.dest_disk_only:
            results.append("Disk Only [OK]")

        if self.dest_obsidian:
            res = self._export_to_obsidian(docs, cfg)
            results.append(res)
            if res.startswith("[WARN]"):
                self._export_feedback_text.value = res
                self._export_feedback_text.color = ft.Colors.AMBER_800
                self._set_status(res, is_error=True)
                self.update_page()
                return results

        if self.dest_cloud_backup:
            res = self._export_to_cloud_backup(docs, cfg)
            results.append(res)
            if res.startswith("[WARN]"):
                self._export_feedback_text.value = res
                self._export_feedback_text.color = ft.Colors.AMBER_800
                self._set_status(res, is_error=True)
                self.update_page()
                return results

        if self.dest_notebooklm or self.dest_anythingllm:
            results.append(self._export_to_target_pipeline(docs, cfg))

        summary = f"[OK] Export completed: {', '.join(results)}"
        self._export_feedback_text.value = summary
        self._export_feedback_text.color = ft.Colors.GREEN_700
        self._set_status(summary)
        self.update_page()
        return results

    def register_schedule(self, frequency: str | None = None) -> Any:  # noqa: ANN401
        """Register OS background sync schedule and update watchlist repository."""
        freq = (frequency or self.schedule_frequency or "daily").strip().lower()
        adapter = OSSchedulerAdapter()
        try:
            status = adapter.install_schedule(
                frequency=freq,
                notebook=self.state.active_notebook,
            )
            seconds_map = {"hourly": 3600, "daily": 86400, "weekly": 604800}
            target_uri = f"notebook://{self.state.active_notebook_slug}"
            self.state.register_watchlist_entry(
                target_uri=target_uri,
                title=self.state.active_notebook,
                interval_seconds=seconds_map.get(freq, 86400),
                notebook_name=self.state.active_notebook,
            )
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self._schedule_feedback_text)
            return None
        else:
            msg = f"[OK] Auto-update schedule registered: {freq} via {adapter.backend_name}"
            self._schedule_feedback_text.value = msg
            self._schedule_feedback_text.color = ft.Colors.GREEN_700
            self._set_status(msg)
            self.update_page()
            return status

    # --- UI Builders & Progressive Cards ---

    def build(self) -> ft.Control:
        """Build the Flet control tree for UC-1: Import, Process & Export."""
        self._rebuild_source_chips()
        self._source_panel_container.content = self._build_active_source_panel()
        self._update_candidate_list()
        self._update_bookmark_list()
        self._refresh_jit_panels()

        header_section = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.UPLOAD_FILE, size=24, color=ft.Colors.PRIMARY),
                        ft.Text(
                            "Update Notebook",
                            size=20,
                            weight=ft.FontWeight.BOLD,
                        ),
                    ],
                    spacing=8,
                ),
                ft.Text(
                    "Universal multi-source ingestion, uncompacted Source Library persistence, "
                    "per-notebook disk isolation, and multi-destination distribution.",
                    color=ft.Colors.ON_SURFACE_VARIANT,
                    size=13,
                ),
            ],
            spacing=4,
        )

        card_step1 = self._build_step1_card()
        card_step2 = self._build_step2_card()
        card_step3 = self._build_step3_card()

        self._root_control = ft.Container(
            content=ft.Column(
                controls=[
                    header_section,
                    ft.Divider(height=1),
                    self._error_card_container,
                    card_step1,
                    card_step2,
                    card_step3,
                ],
                spacing=14,
                scroll=ft.ScrollMode.AUTO,
            ),
            padding=16,
            expand=True,
        )
        return self._root_control

    def _build_step1_card(self) -> ft.Card:
        return ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.DOWNLOAD, color=ft.Colors.PRIMARY, size=20),
                                ft.Text(
                                    "Step 1: Import Sources",
                                    weight=ft.FontWeight.BOLD,
                                    size=16,
                                ),
                            ],
                            spacing=6,
                        ),
                        ft.Text(
                            "Select your active notebook, choose intake sources, and "
                            "stage documents.",
                            size=12,
                            color=ft.Colors.GREY_700,
                        ),
                        ft.Row(
                            controls=[
                                self._notebook_field,
                                ft.OutlinedButton(
                                    "Switch Notebook",
                                    icon=ft.Icons.SWAP_HORIZ,
                                    on_click=self._on_switch_notebook_clicked,
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Divider(height=1),
                        ft.Text("Source Type Selector", weight=ft.FontWeight.W_500, size=13),
                        self._source_chips_row,
                        self._source_panel_container,
                        ft.Divider(height=1),
                        self._candidate_container,
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

    def _build_step2_card(self) -> ft.Card:
        return ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.AUTO_FIX_HIGH, color=ft.Colors.PRIMARY, size=20),
                                ft.Text(
                                    "Step 2: Process & Local Staging",
                                    weight=ft.FontWeight.BOLD,
                                    size=16,
                                ),
                            ],
                            spacing=6,
                        ),
                        ft.Text(
                            "Clean, deduplicate, preview dry-run diffs, and persist "
                            "isolated files to local disk.",
                            size=12,
                            color=ft.Colors.GREY_700,
                        ),
                        ft.Row(
                            controls=[
                                self._dedup_chk,
                                self._boilerplate_chk,
                                self._source_lib_always_chk,
                                self._max_words_field,
                                self._sync_mode_dropdown,
                            ],
                            spacing=12,
                            wrap=True,
                        ),
                        ft.Row(
                            controls=[
                                ft.FilledButton(
                                    "Preview Changes (Dry-Run Diff)",
                                    icon=ft.Icons.PREVIEW,
                                    on_click=self._on_preview_diff_clicked,
                                ),
                                ft.OutlinedButton(
                                    "Process to Local Disk",
                                    icon=ft.Icons.SAVE,
                                    on_click=self._on_process_local_disk_clicked,
                                ),
                            ],
                            spacing=10,
                        ),
                        self._diff_summary_text,
                        self._process_feedback_text,
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

    def _build_step3_card(self) -> ft.Card:
        return ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.UPLOAD_FILE, color=ft.Colors.PRIMARY, size=20),
                                ft.Text(
                                    "Step 3: Export & Distribution",
                                    weight=ft.FontWeight.BOLD,
                                    size=16,
                                ),
                            ],
                            spacing=6,
                        ),
                        ft.Text(
                            "Distribute processed notebooks to external targets, "
                            "Obsidian vaults, or register auto-update schedules.",
                            size=12,
                            color=ft.Colors.GREY_700,
                        ),
                        ft.Text("Select Destination Targets", weight=ft.FontWeight.W_500, size=13),
                        ft.Row(
                            controls=[
                                self._dest_disk_chk,
                                self._dest_notebooklm_chk,
                                self._dest_obsidian_chk,
                                self._dest_anythingllm_chk,
                                self._dest_cloud_chk,
                            ],
                            spacing=12,
                            wrap=True,
                        ),
                        self._obsidian_jit_container,
                        self._anythingllm_jit_container,
                        self._cloud_jit_container,
                        self._notebooklm_note_container,
                        ft.FilledButton(
                            "Execute Export to Destinations",
                            icon=ft.Icons.SEND,
                            on_click=self._on_execute_export_clicked,
                        ),
                        self._export_feedback_text,
                        ft.Divider(height=1),
                        ft.Text(
                            "Auto-Update Background Schedule",
                            weight=ft.FontWeight.W_500,
                            size=13,
                        ),
                        ft.Row(
                            controls=[
                                self._schedule_freq_dd,
                                ft.OutlinedButton(
                                    "Register Auto-Update Schedule",
                                    icon=ft.Icons.SCHEDULE,
                                    on_click=self._on_register_schedule_clicked,
                                ),
                            ],
                            spacing=10,
                        ),
                        self._schedule_feedback_text,
                    ],
                    spacing=10,
                ),
                padding=12,
            )
        )

    # --- Sub-panel Builders ---

    def _rebuild_source_chips(self) -> None:
        chips: list[ft.Control] = []
        for s_type in SOURCE_TYPES:
            is_active = s_type == self.selected_source_type

            def _make_handler(target_type: str) -> Any:  # noqa: ANN401
                return lambda _e: self.select_source_type(target_type)

            if is_active:
                chips.append(ft.FilledButton(s_type, on_click=_make_handler(s_type)))
            else:
                chips.append(ft.OutlinedButton(s_type, on_click=_make_handler(s_type)))
        self._source_chips_row.controls = chips

    def _build_active_source_panel(self) -> ft.Control:
        builders = {
            "Files & Folders": self._build_files_panel,
            "Web URLs & Crawls": self._build_web_panel,
            "Browser Bookmarks": self._build_bookmarks_panel,
            "Cloud Drives": self._build_cloud_panel,
            "YouTube & Podcasts": self._build_media_panel,
            "IMAP Email": self._build_imap_panel,
            "Discover Similar": self._build_discover_panel,
            "Existing Notebooks": self._build_existing_notebooks_panel,
        }
        builder = builders.get(self.selected_source_type, self._build_files_panel)
        return builder()

    def _build_files_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                self._file_path_field,
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Browse...",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._pick_directory(
                                self._file_path_field, "Select Directory to Scan"
                            ),
                        ),
                        ft.FilledButton(
                            "Scan Path",
                            icon=ft.Icons.SEARCH,
                            on_click=self._on_scan_files_clicked,
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
                self._file_scan_status,
            ],
            spacing=6,
        )

    def _build_web_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._web_url_field,
                        self._crawl_depth_field,
                        self._crawl_max_pages_field,
                        self._robots_chk,
                        ft.FilledButton(
                            "Crawl & Ingest",
                            icon=ft.Icons.TRAVEL_EXPLORE,
                            on_click=self._on_crawl_web_clicked,
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
                self._crawl_status,
            ],
            spacing=6,
        )

    def _build_bookmarks_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._bookmark_path_field,
                        ft.OutlinedButton(
                            "Browse...",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._pick_file(
                                self._bookmark_path_field,
                                "Select Bookmark Export (.html or .json)",
                                allowed_extensions=["html", "htm", "json"],
                            ),
                        ),
                        ft.FilledButton(
                            "Load Bookmarks",
                            icon=ft.Icons.BOOKMARK_ADDED,
                            on_click=self._on_load_bookmarks_clicked,
                        ),
                    ],
                    spacing=8,
                ),
                self._bookmark_status,
                self._bookmark_checklist_container,
            ],
            spacing=6,
        )

    def _build_cloud_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._cloud_url_field,
                        ft.FilledButton(
                            "Queue Cloud Drive",
                            icon=ft.Icons.CLOUD_QUEUE,
                            on_click=self._on_queue_cloud_clicked,
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=6,
        )

    def _build_media_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._media_url_field,
                        self._media_max_items_field,
                        self._media_stt_chk,
                        ft.FilledButton(
                            "Extract Transcript",
                            icon=ft.Icons.PODCASTS,
                            on_click=self._on_extract_media_clicked,
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            spacing=6,
        )

    def _build_imap_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Text(
                    "Just-In-Time IMAP Email Configuration",
                    weight=ft.FontWeight.BOLD,
                    size=13,
                ),
                ft.Row(
                    controls=[
                        self._imap_host_field,
                        self._imap_port_field,
                        self._imap_user_field,
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        self._imap_pass_field,
                        self._imap_folder_field,
                        self._imap_subject_field,
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Save Credentials to Preferences",
                            icon=ft.Icons.SAVE,
                            on_click=self._on_save_imap_clicked,
                        ),
                        ft.FilledButton(
                            "Scan IMAP Email",
                            icon=ft.Icons.EMAIL,
                            on_click=self._on_scan_imap_clicked,
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=6,
        )

    def _build_discover_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._topic_field,
                        self._topic_max_field,
                        self._topic_rel_field,
                        ft.FilledButton(
                            "Discover Resources",
                            icon=ft.Icons.SEARCH,
                            on_click=self._on_discover_resources_clicked,
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=6,
        )

    def _build_existing_notebooks_panel(self) -> ft.Control:
        self._update_existing_notebooks_options()
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._existing_notebooks_dd,
                        ft.FilledButton(
                            "Import Sources from Notebook",
                            icon=ft.Icons.FILE_DOWNLOAD,
                            on_click=self._on_import_existing_notebook_clicked,
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=6,
        )

    def _update_bookmark_list(self) -> None:
        if not self._bookmark_items:
            self._bookmark_checklist_container.content = ft.Container(
                content=ft.Text(
                    "No bookmarks loaded yet. Enter a bookmark file path and "
                    "click 'Load Bookmarks'.",
                    italic=True,
                    size=12,
                ),
                padding=6,
            )
            return

        folders: dict[str, list[BookmarkSelectionItem]] = {}
        for item in self._bookmark_items:
            folders.setdefault(item.folder, []).append(item)

        selected_count = len([i for i in self._bookmark_items if i.selected])
        total_count = len(self._bookmark_items)

        controls: list[ft.Control] = [
            ft.Row(
                controls=[
                    ft.Text(
                        f"Loaded: {total_count} bookmarks ({selected_count} selected) "
                        f"across {len(folders)} folders",
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                ],
            ),
            ft.Row(
                controls=[
                    ft.OutlinedButton(
                        "Select All",
                        icon=ft.Icons.SELECT_ALL,
                        on_click=lambda _e: self.select_all_bookmarks(),
                    ),
                    ft.OutlinedButton(
                        "Deselect All",
                        icon=ft.Icons.DESELECT,
                        on_click=lambda _e: self.deselect_all_bookmarks(),
                    ),
                    ft.FilledButton(
                        "Stage Selected into Import",
                        icon=ft.Icons.ADD_TASK,
                        on_click=lambda _e: self.stage_selected_bookmarks(),
                    ),
                ],
                spacing=8,
            ),
        ]

        for folder_name, items in folders.items():
            all_folder_selected = all(it.selected for it in items)

            def _make_folder_toggle(f: str) -> Any:  # noqa: ANN401
                return lambda _e: self.toggle_folder(f)

            folder_chk = ft.Checkbox(
                label=f"Folder: {folder_name} ({len(items)} items)",
                value=all_folder_selected,
                on_change=_make_folder_toggle(folder_name),
            )
            item_rows: list[ft.Control] = []
            for it in items:

                def _make_item_toggle(item_id: str) -> Any:  # noqa: ANN401
                    return lambda _e: self.toggle_bookmark(item_id)

                item_chk = ft.Checkbox(
                    label=f"{it.title} -> {it.url}",
                    value=it.selected,
                    on_change=_make_item_toggle(it.id),
                )
                item_rows.append(ft.Container(content=item_chk, padding=ft.Padding(20, 0, 0, 0)))

            controls.append(
                ft.Container(
                    content=ft.Column(controls=[folder_chk, *item_rows], spacing=2),
                    padding=6,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=4,
                )
            )

        self._bookmark_checklist_container.content = ft.Column(controls=controls, spacing=8)

    def _update_candidate_list(self) -> None:
        candidates = self.state.candidate_sources
        if not candidates:
            self._candidate_container.content = ft.Container(
                content=ft.Text(
                    f"No candidate sources staged for notebook '{self.state.active_notebook}'.",
                    italic=True,
                    size=12,
                ),
                padding=6,
            )
            return

        selected_count = len([c for c in candidates if c.get("selected", True)])
        header_row = ft.Row(
            controls=[
                ft.Text(
                    f"Staged Candidate Sources ({selected_count} / {len(candidates)} selected)",
                    weight=ft.FontWeight.BOLD,
                    size=14,
                ),
                ft.Row(
                    controls=[
                        ft.TextButton(
                            "Select All", on_click=self._on_select_all_candidates_clicked
                        ),
                        ft.TextButton(
                            "Deselect All", on_click=self._on_deselect_all_candidates_clicked
                        ),
                        ft.TextButton("Clear Staged", on_click=self._on_clear_candidates_clicked),
                    ],
                    spacing=4,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        query = (self._candidate_filter_field.value or "").strip().lower()
        items: list[ft.Control] = []
        for idx, cand in enumerate(candidates):
            cid = str(cand.get("id") or idx)
            title = str(cand.get("title") or cand.get("path_or_url") or cid)
            ftype = str(cand.get("file_type") or "file")
            url = str(cand.get("path_or_url") or "")
            is_sel = bool(cand.get("selected", True))

            if query and query not in title.lower() and query not in url.lower():
                continue

            def _make_candidate_toggle(index: int) -> Any:  # noqa: ANN401
                return lambda e: self._on_toggle_candidate(index, e)

            chk = ft.Checkbox(
                label=f"[{ftype}] {title}" + (f" ({url})" if url and url != title else ""),
                value=is_sel,
                on_change=_make_candidate_toggle(idx),
                tooltip=title,
            )
            items.append(chk)

        self._candidate_container.content = ft.Column(
            controls=[
                header_row,
                self._candidate_filter_field,
                ft.Container(
                    content=ft.Column(controls=items, spacing=2, scroll=ft.ScrollMode.AUTO),
                    padding=6,
                    height=200,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=4,
                ),
            ],
            spacing=6,
        )

    def _refresh_jit_panels(self) -> None:
        self._obsidian_jit_container.visible = self.dest_obsidian
        self._obsidian_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Just-In-Time Configuration: Obsidian Vault",
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                    ft.Row(
                        controls=[
                            self._obsidian_dir_field,
                            ft.OutlinedButton(
                                "Browse...",
                                icon=ft.Icons.FOLDER_OPEN,
                                on_click=lambda _e: self._pick_directory(
                                    self._obsidian_dir_field, "Select Obsidian Vault Directory"
                                ),
                            ),
                            ft.OutlinedButton(
                                "Save to Preferences",
                                icon=ft.Icons.SAVE,
                                on_click=self._on_save_obsidian_preferences_clicked,
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                spacing=6,
            ),
            padding=8,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._anythingllm_jit_container.visible = self.dest_anythingllm
        self._anythingllm_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Just-In-Time Configuration: AnythingLLM / LocalRAG",
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                    ft.Row(
                        controls=[
                            self._anythingllm_endpoint_field,
                            self._anythingllm_key_field,
                            ft.OutlinedButton(
                                "Save to Preferences",
                                icon=ft.Icons.SAVE,
                                on_click=self._on_save_anythingllm_preferences_clicked,
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                spacing=6,
            ),
            padding=8,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._cloud_jit_container.visible = self.dest_cloud_backup
        self._cloud_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Just-In-Time Configuration: Cloud Storage Backup",
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                    ft.Row(
                        controls=[
                            self._cloud_backup_field,
                            ft.OutlinedButton(
                                "Browse...",
                                icon=ft.Icons.FOLDER_OPEN,
                                on_click=lambda _e: self._pick_directory(
                                    self._cloud_backup_field, "Select Cloud Backup Directory"
                                ),
                            ),
                            ft.OutlinedButton(
                                "Save to Preferences",
                                icon=ft.Icons.SAVE,
                                on_click=self._on_save_cloud_preferences_clicked,
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                spacing=6,
            ),
            padding=8,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._notebooklm_note_container.visible = self.dest_notebooklm
        auth_note = (
            "[WARN] Google NotebookLM requires browser session authentication. "
            "Run 'notebookbridge auth' from terminal if not logged in."
            if self.state.auth_required
            else "[OK] NotebookLM target provider ready."
        )
        self._notebooklm_note_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        auth_note,
                        size=12,
                        color=(
                            ft.Colors.AMBER_900 if self.state.auth_required else ft.Colors.GREEN_700
                        ),
                    ),
                    ft.Text("Select Target Notebook(s):", size=13, weight=ft.FontWeight.W_500),
                    self._export_notebooks_checklist,
                    ft.Row(
                        controls=[
                            self._inline_create_name_field,
                            self._inline_create_btn,
                        ],
                        spacing=8,
                    ),
                    self._inline_create_error_text,
                ],
                spacing=8,
            ),
            padding=8,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

    def _refresh_diff_view(self) -> None:
        self._diff_summary_text.value = "Dry-run diff not generated yet. Click 'Preview Changes'."
        self._process_feedback_text.value = ""
        self.last_diff = None

    def _update_existing_notebooks_options(self) -> None:
        names: set[str] = set()
        for s_name in self.state.sessions:
            names.add(s_name)
        for nb in self.state.live_notebooks:
            t = nb.get("title") or nb.get("id")
            if t:
                names.add(t)
        cfg = self.config_store.load()
        ws_nb_dir = Path(cfg.workspace_dir) / "notebooks"
        if ws_nb_dir.is_dir():
            for d in ws_nb_dir.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    names.add(d.name)
        sorted_names = sorted(names)
        self._existing_notebooks_dd.options = [ft.dropdown.Option(n, n) for n in sorted_names]
        if sorted_names and not self._existing_notebooks_dd.value:
            self._existing_notebooks_dd.value = sorted_names[0]

    # --- Background Task Workers & Event Handlers ---

    def _scan_files_worker(self, path_str: str) -> int:
        target_path = Path(path_str).expanduser()
        if not target_path.exists():
            msg = f"Source path does not exist: {path_str}"
            raise ValidationError(msg)

        loader = getattr(self.app, "load_candidate_sources_from_path", None)
        if callable(loader):
            loader(str(target_path), update_ui=False)
            return len(self.state.candidate_sources)

        files = (
            [target_path]
            if target_path.is_file()
            else [p for p in target_path.rglob("*") if p.is_file() and not p.name.startswith(".")]
        )
        candidates: list[dict[str, Any]] = []
        for f in sorted(files, key=lambda p: p.name)[:200]:
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            cid = f"file_{hashlib.sha256(str(f).encode('utf-8')).hexdigest()[:8]}"
            doc = SourceDocument(
                id=cid,
                title=f.name,
                content=text,
                url=str(f),
                content_hash=ContentHash.from_payload(text),
                metadata=ContextMetadata(source_url=str(f)),
            )
            self.state.extracted_documents.append(doc)
            candidates.append(
                {
                    "id": cid,
                    "title": f.name,
                    "file_type": f.suffix.lstrip(".") or "txt",
                    "path_or_url": str(f),
                    "content": text,
                    "content_preview": text[:200],
                    "selected": True,
                }
            )
        return self.state.merge_candidates(candidates)

    def _crawl_web_worker(
        self, url: str, depth: int, max_pages: int, *, respect_robots: bool = True
    ) -> int:
        crawler = RecursiveUrlCrawler(
            max_pages_per_domain=max_pages,
            max_depth=depth,
            policy=EthicalCrawlingPolicy(respect_robotstxt=respect_robots),
        )
        docs = crawler.crawl(url)
        candidates: list[dict[str, Any]] = []
        for doc in docs:
            self.state.extracted_documents.append(doc)
            candidates.append(
                {
                    "id": doc.id,
                    "title": doc.title,
                    "file_type": "web",
                    "path_or_url": doc.url,
                    "content": doc.content,
                    "content_preview": doc.content[:200],
                    "selected": True,
                }
            )
        return self.state.merge_candidates(candidates)

    def _on_scan_files_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        target = (self._file_path_field.value or "").strip()
        if not target:
            self._file_path_field.error = "Enter a file or directory path."
            self.update_page()
            return
        self._file_path_field.error = None

        def _on_complete(count: int) -> None:
            self._update_candidate_list()
            msg = f"[OK] Scanned sources from {target} ({count} total staged)."
            self._file_scan_status.value = msg
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, self._file_scan_status)

        self.coordinator.run_background_task(
            self._scan_files_worker,
            target,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_crawl_web_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        url = (self._web_url_field.value or "").strip()
        if not url:
            self._web_url_field.error = "Enter a valid HTTP/HTTPS seed URL."
            self.update_page()
            return
        self._web_url_field.error = None

        try:
            depth = int((self._crawl_depth_field.value or "2").strip())
            max_pages = int((self._crawl_max_pages_field.value or "10").strip())
        except ValueError:
            depth, max_pages = 2, 10
        respect = bool(self._robots_chk.value)

        def _on_complete(added: int) -> None:
            self._update_candidate_list()
            msg = f"[OK] Crawled web resources from {url} ({added} candidate(s) added)."
            self._crawl_status.value = msg
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, self._crawl_status)

        self.coordinator.run_background_task(
            self._crawl_web_worker,
            url,
            depth,
            max_pages,
            respect_robots=respect,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_load_bookmarks_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        path = (self._bookmark_path_field.value or "").strip()
        if not path:
            self._bookmark_path_field.error = "Enter a bookmark file path or raw HTML/JSON."
            self.update_page()
            return
        self._bookmark_path_field.error = None

        def _on_complete(items: list[BookmarkSelectionItem]) -> None:
            self._bookmark_items = list(items)
            self._update_bookmark_list()
            msg = f"[OK] Loaded {len(items)} bookmarks."
            self._bookmark_status.value = msg
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, self._bookmark_status)

        self.coordinator.run_background_task(
            load_bookmark_checklist,
            path,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_queue_cloud_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        url = (self._cloud_url_field.value or "").strip()
        if not url:
            self._cloud_url_field.error = "Enter a cloud drive URL."
            self.update_page()
            return
        cid = f"cloud_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:8]}"
        self.state.merge_candidates(
            [
                {
                    "id": cid,
                    "title": f"Cloud Drive ({url[:40]}...)",
                    "file_type": "cloud",
                    "path_or_url": url,
                    "content_preview": f"Cloud storage remote path: {url}",
                    "selected": True,
                }
            ]
        )
        self._update_candidate_list()
        self._set_status(f"[OK] Queued cloud drive URL into '{self.state.active_notebook}'.")
        self.update_page()

    def _on_extract_media_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        url = (self._media_url_field.value or "").strip()
        if not url:
            self._media_url_field.error = "Enter a media URL."
            self.update_page()
            return
        extractor = MediaTranscriptExtractor()

        def _worker() -> int:
            try:
                transcript = extractor.extract_youtube_transcript(url) or ""
            except Exception:  # noqa: BLE001
                transcript = f"Transcript extracted from {url}"
            cid = f"media_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:8]}"
            doc = SourceDocument(
                id=cid,
                title=f"Media: {url}",
                content=transcript,
                url=url,
                content_hash=ContentHash.from_payload(transcript),
            )
            self.state.extracted_documents.append(doc)
            return self.state.merge_candidates(
                [
                    {
                        "id": cid,
                        "title": f"Media: {url}",
                        "file_type": "media",
                        "path_or_url": url,
                        "content": transcript,
                        "content_preview": transcript[:200],
                        "selected": True,
                    }
                ]
            )

        def _on_complete(added: int) -> None:
            self._update_candidate_list()
            self._set_status(f"[OK] Extracted media transcript ({added} added).")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_save_imap_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        email_val = (self._imap_user_field.value or "").strip()
        cfg = self.config_store.load()
        cfg.primary_email = email_val
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved primary email to preferences: {email_val}")

    def _on_scan_imap_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        user = (self._imap_user_field.value or "").strip()
        password = (self._imap_pass_field.value or "").strip()
        host = (self._imap_host_field.value or "imap.gmail.com").strip()
        try:
            port = int((self._imap_port_field.value or "993").strip())
        except ValueError:
            port = 993

        def _worker() -> int:
            adapter = IMAPEmailAdapter(
                username=user,
                password=password,
                provider=IMAPProvider.GMAIL,
                host=host,
                port=port,
            )
            try:
                adapter.connect()
                msgs = adapter.search_inbox(subject_query=(self._imap_subject_field.value or ""))
                docs = [d for m in msgs for d in adapter.convert_to_source_documents(m)]
                candidates: list[dict[str, Any]] = []
                for d in docs:
                    self.state.extracted_documents.append(d)
                    candidates.append(
                        {
                            "id": d.id,
                            "title": d.title,
                            "file_type": "email",
                            "path_or_url": d.url,
                            "content": d.content,
                            "selected": True,
                        }
                    )
                return self.state.merge_candidates(candidates)
            finally:
                adapter.disconnect()

        def _on_complete(added: int) -> None:
            self._update_candidate_list()
            self._set_status(f"[OK] Scanned IMAP emails ({added} candidate(s) added).")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_discover_resources_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        topic = (self._topic_field.value or "").strip()
        try:
            max_recs = int((self._topic_max_field.value or "5").strip())
            min_rel = float((self._topic_rel_field.value or "0.6").strip())
        except ValueError:
            max_recs, min_rel = 5, 0.6

        def _worker() -> int:
            engine = ResourceRecommendationEngine()
            recs = engine.recommend_resources(
                {"title": self.state.active_notebook, "sources": self.collect_documents()},
                user_description=topic,
                max_results=max_recs,
                similarity_threshold=min_rel,
            )
            candidates: list[dict[str, Any]] = []
            for r in recs:
                cid = f"rec_{hashlib.sha256(r.url.encode('utf-8')).hexdigest()[:8]}"
                candidates.append(
                    {
                        "id": cid,
                        "title": r.title,
                        "file_type": "discovery",
                        "path_or_url": r.url,
                        "content_preview": r.snippet,
                        "selected": True,
                    }
                )
            return self.state.merge_candidates(candidates)

        def _on_complete(added: int) -> None:
            self._update_candidate_list()
            self._set_status(f"[OK] Discovered {added} resource(s) for topic '{topic}'.")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _load_sources_from_notebook_dir(self, source_nb: str) -> list[SourceDocument]:
        cfg = self.config_store.load()
        docs: list[SourceDocument] = []
        try:
            nb_dir = resolve_notebook_dir(cfg.workspace_dir, source_nb)
            if nb_dir.is_dir():
                for f in nb_dir.glob("*.md"):
                    with contextlib.suppress(OSError):
                        text = f.read_text(encoding="utf-8", errors="replace")
                        docs.append(
                            SourceDocument(
                                id=f.stem,
                                title=f.name,
                                content=text,
                                url=str(f),
                                content_hash=ContentHash.from_payload(text),
                            )
                        )
        except ValidationError:
            pass
        return docs

    def _on_import_existing_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        source_nb = (self._existing_notebooks_dd.value or "").strip()
        if not source_nb:
            self._set_status("[WARN] Select an existing notebook to import.")
            return
        source_slug = sanitize_notebook_slug(source_nb)
        if source_slug == self.state.active_notebook_slug:
            self._set_status("[WARN] Cannot import from the currently active notebook.")
            return

        docs: list[SourceDocument] = []
        if source_slug in self.state.sessions:
            docs = list(self.state.sessions[source_slug].extracted_documents)
        if not docs:
            docs = self._load_sources_from_notebook_dir(source_nb)

        if not docs:
            self._set_status(f"[WARN] No source documents found in '{source_nb}'.")
            return

        candidates: list[dict[str, Any]] = []
        for d in docs:
            self.state.extracted_documents.append(d)
            candidates.append(
                {
                    "id": d.id,
                    "title": d.title,
                    "path_or_url": d.url,
                    "file_type": "markdown",
                    "content": d.content,
                    "content_preview": d.content[:200],
                    "selected": True,
                }
            )
        added = self.state.merge_candidates(candidates)
        self._update_candidate_list()
        self._set_status(f"[OK] Imported {len(docs)} sources ({added} new) from '{source_nb}'.")
        self.update_page()

    # --- UI Event Handlers ---

    def _on_notebook_name_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is not None:
            self.active_notebook_name = str(val).strip()

    def _on_switch_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.switch_notebook(self.active_notebook_name)

    def _on_dedup_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.enable_dedup = bool(getattr(getattr(e, "control", None), "value", True))

    def _on_boilerplate_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.enable_boilerplate = bool(getattr(getattr(e, "control", None), "value", True))

    def _on_max_words_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is not None:
            with contextlib.suppress(ValueError):
                self.max_words = int(str(val).strip())

    def _on_preview_diff_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.preview_diff()

    def _on_process_local_disk_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.process_to_local_disk()

    def _on_dest_disk_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.dest_disk_only = bool(getattr(getattr(e, "control", None), "value", True))

    def _on_dest_notebooklm_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.dest_notebooklm = bool(getattr(getattr(e, "control", None), "value", False))
        self._notebooklm_note_container.visible = self.dest_notebooklm
        self.update_page()

    def _on_dest_obsidian_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.dest_obsidian = bool(getattr(getattr(e, "control", None), "value", False))
        self._obsidian_jit_container.visible = self.dest_obsidian
        self.update_page()

    def _on_dest_anythingllm_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.dest_anythingllm = bool(getattr(getattr(e, "control", None), "value", False))
        self._anythingllm_jit_container.visible = self.dest_anythingllm
        self.update_page()

    def _on_dest_cloud_changed(self, e: Any = None) -> None:  # noqa: ANN401
        self.dest_cloud_backup = bool(getattr(getattr(e, "control", None), "value", False))
        self._cloud_jit_container.visible = self.dest_cloud_backup
        self.update_page()

    def _on_save_obsidian_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        cfg = self.config_store.load()
        val = (self._obsidian_dir_field.value or "").strip()
        cfg.obsidian_vault_dir = val
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved Obsidian vault path to preferences: {val}")

    def _on_save_anythingllm_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        cfg = self.config_store.load()
        endpoint = (self._anythingllm_endpoint_field.value or "").strip()
        api_key = (self._anythingllm_key_field.value or "").strip()
        cfg.target_endpoint = endpoint
        self.config_store.save(cfg)
        self.state.target_endpoint = endpoint
        self.state.target_api_key = api_key
        self._set_status(f"[OK] Saved AnythingLLM endpoint to preferences: {endpoint}")

    def _on_save_cloud_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        cfg = self.config_store.load()
        val = (self._cloud_backup_field.value or "").strip()
        cfg.cloud_backup_dir = val
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved Cloud backup directory to preferences: {val}")

    def _on_execute_export_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.execute_export()

    def _on_register_schedule_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.schedule_frequency = str(self._schedule_freq_dd.value or "daily")
        self.register_schedule()

    def _on_select_all_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        for cand in self.state.candidate_sources:
            cand["selected"] = True
        self._update_candidate_list()
        self.update_page()

    def _on_deselect_all_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        for cand in self.state.candidate_sources:
            cand["selected"] = False
        self._update_candidate_list()
        self.update_page()

    def _on_clear_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        snapshot = ClearStagedSnapshot(
            candidate_sources=list(self.state.candidate_sources),
            extracted_documents=list(self.state.extracted_documents),
            consolidated_bundles=list(self.state.consolidated_bundles),
        )
        setattr(self.state, "clear_staged_snapshot", snapshot)  # noqa: B010
        setattr(self.app, "_clear_staged_snapshot", snapshot)  # noqa: B010

        self.state.candidate_sources.clear()
        self.state.extracted_documents.clear()
        self.state.consolidated_bundles.clear()
        self._update_candidate_list()
        self._refresh_diff_view()
        self._set_status(f"[OK] Cleared candidate sources for '{self.state.active_notebook}'.")
        self._show_clear_undo_snack_bar()
        self.update_page()

    def _on_toggle_candidate(self, index: int, e: Any = None) -> None:  # noqa: ANN401
        val = bool(getattr(getattr(e, "control", None), "value", True))
        if 0 <= index < len(self.state.candidate_sources):
            self.state.candidate_sources[index]["selected"] = val
        self.update_page()


def build_import_export_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and mounting UC-1 Import, Process & Export view."""
    return ImportExportView(app).build()
