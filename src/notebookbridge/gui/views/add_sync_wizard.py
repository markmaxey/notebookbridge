"""3-Screen Add & Sync Sources Wizard view (Capability 38, Feature 38.1)."""

from __future__ import annotations

import contextlib
import hashlib
import logging
import re
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import flet as ft

from notebookbridge.adapters.cloud_storage import CloudDriveBrowserService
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
    WizardState,
)
from notebookbridge.gui.targets import validate_destination_name
from notebookbridge.gui.theme import SPACING_M, SPACING_S, SPACING_XS
from notebookbridge.services.auth_sessions import AuthSessionManager, build_inline_signin_card
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService
from notebookbridge.services.media_discovery import MediaDiscoveryService
from notebookbridge.services.metadata_audit import (
    MetadataAuditReport,
    MetadataAuditService,
    MetadataIssue,
)
from notebookbridge.services.notebook_compaction import (
    CompactionDiffSummary,
    LocalNotebookExporter,
    LosslessVerificationReport,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine
from notebookbridge.services.source_library import (
    SourceLibraryService,
    validate_library_folder_name,
)
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService
from notebookbridge.services.target_pull import PullConflictPolicy, TargetPullService
from notebookbridge.services.transcription_waterfall import MediaTranscriptionWaterfall
from notebookbridge.utils.cloud_placeholders import hydrate_cloud_placeholder, scan_local_folder

if TYPE_CHECKING:
    from notebookbridge.gui.config import AppConfig

logger = logging.getLogger(__name__)

WIZARD_SOURCE_TYPES: Final[list[str]] = [
    "Local Files & Folders",
    "URL",
    "Browser Bookmarks",
    "Cloud Drives",
    "YouTube & Podcasts",
    "IMAP Email",
    "Discover Similar",
    "Import from NotebookLM, Obsidian & Connected Apps",
]

_LEGACY_SOURCE_TYPE_ALIASES: Final[dict[str, str]] = {
    "Files & Folders": "Local Files & Folders",
    "Web URLs & Crawls": "URL",
    "Existing Notebooks": "Import from NotebookLM, Obsidian & Connected Apps",
    "From Connected Apps": "Import from NotebookLM, Obsidian & Connected Apps",
}

_MOBILE_INPUT_WIDTH: Final[int] = 260
_DESKTOP_INPUT_WIDTH: Final[int] = 340
_BOOKMARK_SNACK_DURATION_MS: Final[int] = 5000
_MAX_SCAN_FILES: Final[int] = 200
_COLLAPSE_GROUP_THRESHOLD: Final[int] = 20
_NOTEBOOKLM_SOURCE_LIMIT: Final[int] = 50

_STEP_MIN: Final[int] = 1
_STEP_MAX: Final[int] = 3


def _deduplicate_paragraphs_with_count(text: str) -> tuple[str, int]:
    """Remove duplicate non-empty paragraphs while preserving order and count."""
    if not text.strip():
        return text, 0
    paragraphs = re.split(r"\n{2,}", text)
    seen: set[str] = set()
    kept: list[str] = []
    removed = 0
    for para in paragraphs:
        norm = " ".join(para.split()).strip().lower()
        if not norm:
            continue
        if norm in seen:
            removed += 1
            continue
        seen.add(norm)
        kept.append(para)
    return "\n\n".join(kept), removed


class AddSyncWizardView:
    """3-Screen Add & Sync Sources wizard (Choose Sources -> Clean & Inspect -> Sync)."""

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app: Any = app

        self.selected_source_type: str = "Local Files & Folders"
        self.status_message: str = "Ready to stage sources."
        self.last_diff: dict[str, int] | None = None
        self.last_processed_paths: list[Path] = []
        self._bookmark_items: list[BookmarkSelectionItem] = []

        # Destination toggles
        self.dest_disk_only: bool = True
        self.dest_notebooklm: bool = False
        self.dest_obsidian: bool = False
        self.dest_anythingllm: bool = False
        self.dest_local_rag: bool = False
        self.dest_cloud_backup: bool = False

        # Processing / schedule options
        self.schedule_frequency: str = "daily"
        self.enable_dedup: bool = True
        self.enable_boilerplate: bool = True
        self.max_words: int = self.state.max_words
        self.sync_mode: str = "FULL_SYNC"
        self._local_rag_collection: str = "default_collection"

        self._file_picker: ft.FilePicker | None = None
        self._root_control: ft.Control | None = None
        self._built_control: ft.Control | None = None
        self._inspector_open: bool = False
        self._inspected_markdown_cache: str = ""
        self._diff_summaries: list[CompactionDiffSummary] = []

        # Feedback / status controls
        self._diff_summary_text = ft.Text(
            "Verification required: click 'Build & Verify Bundles'.",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._process_feedback_text = ft.Text("", size=13, weight=ft.FontWeight.W_500)
        self._export_feedback_text = ft.Text("", size=13, weight=ft.FontWeight.W_500)
        self._schedule_feedback_text = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self._error_card_container = ft.Container(visible=False)

        self._step_indicator_text = ft.Text(
            "Step 1 of 3: Choose Sources",
            size=14,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.PRIMARY,
        )
        self._helper_text = ft.Text(
            "Pick one or more source types below, then stage items for compaction.",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        self._init_source_controls()
        self._init_process_controls()
        self._init_export_controls()
        self._init_wizard_containers()

    # --- Properties ---

    @property
    def built_control(self) -> ft.Control | None:
        """Cached Flet root control for view switching."""
        return self._built_control

    @built_control.setter
    def built_control(self, value: ft.Control | None) -> None:
        self._built_control = value

    @property
    def page(self) -> ft.Page | None:
        """Return active mounted Flet page from host app."""
        return getattr(self.app, "_page", None)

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
    def wizard_state(self) -> WizardState:
        """Return typed WizardState stored on workspace state."""
        ws = self.state
        w_state = getattr(ws, "wizard_state", None)
        if isinstance(w_state, WizardState):
            return w_state
        created = WizardState()
        ws.wizard_state = created
        return created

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

    def _input_width(
        self, desktop: int = _DESKTOP_INPUT_WIDTH, mobile: int = _MOBILE_INPUT_WIDTH
    ) -> int:
        ff = str(getattr(self.app, "form_factor", "DESKTOP")).upper()
        return mobile if ff == "MOBILE" else desktop

    # --- Control Initialization ---

    def _init_source_controls(self) -> None:
        w = self._input_width()
        self._file_path_field = ft.TextField(
            label="Directory or File Path to Ingest",
            hint_text="e.g. /home/user/documents or C:\\docs",
            width=w,
            on_submit=self._on_scan_files_clicked,
        )
        self._file_scan_status = ft.Text(
            "Select a folder or press Enter to scan.", size=12, color=ft.Colors.ON_SURFACE_VARIANT
        )
        self._skipped_placeholders: list[Path] = []
        self._onedrive_placeholder_banner = ft.Container(visible=False)
        self._web_url_field = ft.TextField(
            label="URL",
            hint_text="https://example.com/docs",
            width=w,
            on_submit=self._on_crawl_web_clicked,
        )
        self._crawl_depth_field = ft.TextField(
            label="Max Depth", value="2", width=110, on_submit=self._on_crawl_web_clicked
        )
        self._crawl_max_pages_field = ft.TextField(
            label="Max Pages", value="10", width=110, on_submit=self._on_crawl_web_clicked
        )
        self._crawl_cancel_event = threading.Event()
        self._crawl_progress_bar = ft.ProgressBar(value=0.0, visible=False)
        self._crawl_cancel_btn = ft.OutlinedButton(
            "Cancel",
            icon=ft.Icons.CANCEL,
            visible=False,
            on_click=self._on_cancel_crawl_clicked,
        )
        self._crawl_status = ft.Text(
            "Ready to crawl web URL.", size=12, color=ft.Colors.ON_SURFACE_VARIANT
        )
        self._bookmark_path_field = ft.TextField(
            label="Browser Bookmark Export File",
            hint_text="bookmarks.html or bookmarks.json",
            width=w,
            on_submit=self._on_load_bookmarks_clicked,
        )
        self._bookmark_status = ft.Text(
            "Ready to load bookmarks.", size=12, color=ft.Colors.ON_SURFACE_VARIANT
        )
        self._bookmark_checklist_container = ft.Container()
        self._cloud_url_field = ft.TextField(
            label="Cloud Drive URL (Google Drive, Dropbox, OneDrive)",
            hint_text="https://drive.google.com/drive/folders/...",
            width=w,
            on_submit=self._on_queue_cloud_clicked,
        )
        self._media_url_field = ft.TextField(
            label="Media URL (YouTube, Vimeo, Podcast RSS)",
            hint_text="https://youtube.com/watch?v=... or https://podcast.rss",
            width=w,
            on_submit=self._on_extract_media_clicked,
        )
        self._media_max_items_field = ft.TextField(
            label="Max Items", value="5", width=110, on_submit=self._on_extract_media_clicked
        )
        self._media_search_field = ft.TextField(
            label="Search YouTube / Podcasts (no API key needed)",
            hint_text="e.g. retrieval augmented generation",
            width=w,
            on_submit=self._on_search_media_clicked,
        )
        self._media_search_results_container = ft.Container()
        self._media_discovered_items: list[Any] = []
        self._imap_host_field = ft.TextField(
            label="IMAP Host",
            value="imap.gmail.com",
            width=self._input_width(280, 220),
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_port_field = ft.TextField(
            label="Port", value="993", width=100, on_submit=self._on_scan_imap_clicked
        )
        self._imap_user_field = ft.TextField(
            label="IMAP Email / Username",
            value=self.config_store.load().primary_email,
            width=self._input_width(280, 220),
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_pass_field = ft.TextField(
            label="App Password",
            password=True,
            can_reveal_password=True,
            width=self._input_width(280, 220),
            on_submit=self._on_scan_imap_clicked,
        )
        self._imap_folder_field = ft.TextField(
            label="Folder", value="INBOX", width=130, on_submit=self._on_scan_imap_clicked
        )
        self._imap_subject_field = ft.TextField(
            label="Subject Filter Query",
            hint_text="e.g. Research Brief",
            width=self._input_width(280, 220),
            on_submit=self._on_scan_imap_clicked,
        )
        self._topic_field = ft.TextField(
            label="Topic / Keyword Query",
            hint_text="e.g. Machine learning optimization",
            width=self._input_width(300, 240),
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
        self._discover_results: list[dict[str, Any]] = []
        self._discover_preview_container = ft.Container()
        self._existing_notebooks_dd = ft.Dropdown(
            label="Available Library Folders / Notebooks",
            options=[],
            width=self._input_width(300, 240),
        )
        self._candidate_filter_field = ft.TextField(
            label="Filter staged sources",
            hint_text="Search staged by title or path...",
            width=self._input_width(240, 200),
            on_change=self._on_candidate_filter_changed,
            on_submit=self._on_candidate_filter_submitted,
        )
        self._origin_group_expanded: dict[str, bool] = {}
        self._selected_preview_candidate_id: str = ""
        self._candidate_preview_title = ft.Text(
            "Select a staged item to preview its content.",
            weight=ft.FontWeight.BOLD,
            size=13,
        )
        self._candidate_preview_text = ft.Text("", size=12, selectable=True)
        self._candidate_preview_container = ft.Container(
            content=ft.Column(
                controls=[
                    self._candidate_preview_title,
                    ft.Divider(height=1),
                    self._candidate_preview_text,
                ],
                spacing=SPACING_XS,
                scroll=ft.ScrollMode.ALWAYS,
            ),
            padding=SPACING_S,
            height=180,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )
        self._candidate_container = ft.Container()
        self._review_dialog_container: ft.Container | None = None
        self._review_dialog_filter_field: ft.TextField | None = None
        self._review_dialog_filter_query: str = ""
        self._active_review_dialog: ft.AlertDialog | None = None
        self._source_chips_row = ft.Row(
            wrap=True,
            spacing=SPACING_S,
            run_spacing=SPACING_S,
        )
        self._stacked_panels_column = ft.Column(spacing=SPACING_M)
        self._footer_staged_text = ft.Text("0 sources staged", weight=ft.FontWeight.BOLD, size=14)
        self._review_staged_btn = ft.OutlinedButton(
            "Review Staged (0)",
            icon=ft.Icons.CHECKLIST,
            tooltip="Review, toggle, or clear staged sources",
            on_click=self._on_review_staged_clicked,
        )
        self._next_to_step2_btn = ft.FilledButton(
            "Next: Clean & Inspect",
            icon=ft.Icons.ARROW_FORWARD,
            tooltip="Proceed to clean, compact, and inspect bundles",
            on_click=lambda _e: self.go_to_step(2),
        )

    def _init_process_controls(self) -> None:
        self._dedup_chk = ft.Checkbox(
            label="Deduplicate paragraphs",
            value=self.enable_dedup,
            on_change=self._on_dedup_changed,
        )
        self._boilerplate_chk = ft.Checkbox(
            label="Remove web boilerplate",
            value=self.enable_boilerplate,
            on_change=self._on_boilerplate_changed,
        )
        self._max_words_field = ft.TextField(
            label="Max words per bundle",
            value=str(self.max_words),
            width=180,
            on_change=self._on_max_words_changed,
            on_submit=lambda _e: self.build_and_verify_bundles(),
        )
        self._step2_progress = ft.ProgressBar(value=0.0, visible=False, width=280)
        self._verification_status_text = ft.Text(
            "Verification required: click 'Build & Verify Bundles'.",
            size=13,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._step2_bundle_limit_text = ft.Text(
            "",
            size=12,
            color=ft.Colors.AMBER_900,
        )
        self._step2_bundle_limit_advisory = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=ft.Colors.AMBER_900, size=18),
                    self._step2_bundle_limit_text,
                ],
                spacing=SPACING_S,
                wrap=True,
            ),
            bgcolor=ft.Colors.AMBER_50,
            border=ft.Border.all(1, ft.Colors.AMBER_300),
            border_radius=8,
            padding=10,
            visible=False,
        )
        self._diff_details_column = ft.Column(spacing=SPACING_XS)
        self._verification_metrics_tile = ft.ExpansionTile(
            title=ft.Text("Verification & Bundle Metrics", weight=ft.FontWeight.W_600, size=13),
            expanded=False,
            controls=[self._diff_details_column],
        )
        self._selected_bundle_idx: int = 0
        self._bundle_selector_dd = ft.Dropdown(
            label="Select Bundle (1..N)",
            options=[],
            width=240,
            on_select=self._on_bundle_selector_changed,
        )
        self._bundle_prev_btn = ft.OutlinedButton(
            "Prev",
            icon=ft.Icons.ARROW_BACK,
            tooltip="View previous bundle",
            on_click=lambda _e: self._select_inspected_bundle(self._selected_bundle_idx - 1),
        )
        self._bundle_next_btn = ft.OutlinedButton(
            "Next",
            icon=ft.Icons.ARROW_FORWARD,
            tooltip="View next bundle",
            on_click=lambda _e: self._select_inspected_bundle(self._selected_bundle_idx + 1),
        )
        self._bundle_reader_meta_text = ft.Text(
            "",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._bundle_reader_text = ft.TextField(
            label="Bundle Content Reader",
            value="",
            multiline=True,
            read_only=True,
            min_lines=6,
            max_lines=14,
            width=self._input_width(640, 280),
        )
        self._inspector_column = ft.Column(spacing=SPACING_S)
        self._inspector_container = ft.Container(visible=False)
        self._build_verify_btn = ft.FilledButton(
            "Build & Verify Bundles",
            icon=ft.Icons.VERIFIED,
            tooltip="Consolidate staged sources and verify lossless round-trip integrity",
            on_click=lambda _e: self.build_and_verify_bundles(),
        )
        self._inspect_bundles_btn = ft.OutlinedButton(
            "Inspect Compacted Content",
            icon=ft.Icons.PREVIEW,
            tooltip="View full compacted Markdown and member metadata",
            on_click=lambda _e: self.open_bundle_inspector(),
        )
        self._back_to_step1_btn = ft.OutlinedButton(
            "Back: Choose Sources",
            icon=ft.Icons.ARROW_BACK,
            tooltip="Return to Screen 1 to edit or add sources",
            on_click=lambda _e: self.go_to_step(1),
        )
        self._next_to_step3_btn = ft.FilledButton(
            "Next: Choose Destinations & Sync",
            icon=ft.Icons.ARROW_FORWARD,
            tooltip="Proceed after lossless verification passes",
            disabled=True,
            on_click=lambda _e: self.go_to_step(3),
        )

    def _init_export_controls(self) -> None:
        w = self._input_width()
        initial_nbs = {self.state.active_notebook} if self.state.active_notebook else set()
        self.selected_export_notebooks: set[str] = set(initial_nbs)
        self.available_export_notebooks: list[str] = sorted(initial_nbs)

        self._library_folder_dd = ft.Dropdown(
            label="Library Folder",
            value="",
            options=[ft.dropdown.Option("", "(Source Library Root)")],
            width=self._input_width(280, 220),
            on_select=self._on_library_folder_dd_selected,
        )
        self._library_folder_field = ft.TextField(
            label="New or Custom Library Subfolder",
            value="",
            hint_text="Blank saves to Source Library root",
            width=self._input_width(280, 220),
            on_change=self._on_library_folder_changed,
        )
        self._library_folder_error = ft.Text("", color=ft.Colors.ERROR, size=12, visible=False)

        self._inline_create_name_field = ft.TextField(
            label="New destination name",
            hint_text="Enter notebook or vault name",
            width=self._input_width(280, 220),
            on_submit=self._on_inline_create_submitted,
        )
        self._inline_create_error_text = ft.Text("", color=ft.Colors.ERROR, size=12, visible=False)
        self._inline_create_btn = ft.FilledButton(
            "Add Destination",
            icon=ft.Icons.ADD,
            tooltip="Create and select this destination",
            on_click=self._on_inline_create_clicked,
        )
        self._export_notebooks_checklist = ft.Column(spacing=SPACING_XS)
        self._render_export_notebooks_checklist()

        self._dest_disk_chk = ft.Checkbox(
            label="Source Library Only (Local Markdown)",
            value=self.dest_disk_only,
            on_change=self._on_dest_disk_changed,
        )
        self._dest_notebooklm_chk = ft.Checkbox(
            label="Google NotebookLM",
            value=self.dest_notebooklm,
            on_change=self._on_dest_notebooklm_changed,
        )
        self._dest_obsidian_chk = ft.Checkbox(
            label="Obsidian Vault",
            value=self.dest_obsidian,
            on_change=self._on_dest_obsidian_changed,
        )
        self._dest_anythingllm_chk = ft.Checkbox(
            label="AnythingLLM",
            value=self.dest_anythingllm,
            on_change=self._on_dest_anythingllm_changed,
        )
        self._dest_local_rag_chk = ft.Checkbox(
            label="Local RAG",
            value=self.dest_local_rag,
            on_change=self._on_dest_local_rag_changed,
        )
        self._dest_cloud_chk = ft.Checkbox(
            label="Cloud Storage Backup",
            value=self.dest_cloud_backup,
            on_change=self._on_dest_cloud_changed,
        )
        self._ingestion_mode_dropdown = ft.Dropdown(
            label="Ingestion Mode",
            value=self.sync_mode,
            options=[
                ft.dropdown.Option("FULL_SYNC", "Full Sync"),
                ft.dropdown.Option("INCREMENTAL", "Incremental"),
                ft.dropdown.Option("DRY_RUN", "Dry Run Only"),
            ],
            width=w,
            on_select=self._on_ingestion_mode_changed,
        )
        self._nlm_over_50_confirm_chk = ft.Checkbox(
            label="Confirm pushing >50 bundles to Google NotebookLM (50-source limit per notebook)",
            value=False,
        )

        loaded_cfg = self.config_store.load()
        self._obsidian_dir_field = ft.TextField(
            label="Obsidian Vault Directory",
            value=loaded_cfg.obsidian_vault_dir,
            hint_text="e.g. /home/user/Obsidian/Vault",
            width=w,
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
            width=self._input_width(300, 240),
            on_submit=self._on_save_anythingllm_preferences_clicked,
        )
        self._anythingllm_key_field = ft.TextField(
            label="AnythingLLM API Key",
            value=self.state.target_api_key,
            password=True,
            can_reveal_password=True,
            width=self._input_width(280, 220),
            on_submit=self._on_save_anythingllm_preferences_clicked,
        )
        self._local_rag_collection_field = ft.TextField(
            label="Local RAG Collection Folder",
            value=self._local_rag_collection,
            hint_text="e.g. research_docs",
            width=self._input_width(280, 220),
        )
        self._cloud_backup_field = ft.TextField(
            label="Cloud Backup Directory",
            value=loaded_cfg.cloud_backup_dir,
            hint_text="e.g. /home/user/CloudBackup",
            width=w,
            on_submit=self._on_save_cloud_preferences_clicked,
        )
        self._obsidian_jit_container = ft.Container(visible=self.dest_obsidian)
        self._anythingllm_jit_container = ft.Container(visible=self.dest_anythingllm)
        self._local_rag_jit_container = ft.Container(visible=self.dest_local_rag)
        self._cloud_jit_container = ft.Container(visible=self.dest_cloud_backup)
        self._notebooklm_note_container = ft.Container(visible=self.dest_notebooklm)

        self._audit_summary_text = ft.Text(
            "Pre-Update Metadata Audit not run yet.",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._audit_issues_column = ft.Column(spacing=SPACING_XS)
        self._auto_fix_audit_btn = ft.OutlinedButton(
            "Auto-Fix Metadata",
            icon=ft.Icons.BUILD,
            tooltip="Automatically populate missing metadata fields",
            visible=False,
            on_click=lambda _e: self.apply_metadata_auto_fixes(),
        )
        self._review_audit_modal_btn = ft.OutlinedButton(
            "Review Audit Details",
            icon=ft.Icons.ASSIGNMENT_LATE,
            tooltip="Open Pre-Update Metadata Audit modal summary",
            on_click=lambda _e: self._open_metadata_audit_modal(),
        )
        self._step3_progress = ft.ProgressBar(value=0.0, visible=False, width=280)
        self._back_to_step2_btn = ft.OutlinedButton(
            "Back: Clean & Inspect",
            icon=ft.Icons.ARROW_BACK,
            tooltip="Return to Screen 2 to inspect or rebuild bundles",
            on_click=lambda _e: self.go_to_step(2),
        )
        self._sync_to_targets_btn = ft.FilledButton(
            "Sync to Targets",
            icon=ft.Icons.SYNC,
            tooltip="Save to Source Library and push to selected destinations",
            on_click=lambda _e: self.sync_to_targets(),
        )

        self._schedule_freq_dd = ft.Dropdown(
            label="Schedule Frequency",
            value=self.schedule_frequency,
            options=[
                ft.dropdown.Option("hourly", "Hourly"),
                ft.dropdown.Option("daily", "Daily"),
                ft.dropdown.Option("weekly", "Weekly"),
            ],
            width=160,
        )

    def _init_wizard_containers(self) -> None:
        self._screen1_container = ft.Container(expand=True, visible=True)
        self._screen2_container = ft.Container(expand=True, visible=True)
        self._screen3_container = ft.Container(expand=True, visible=True)
        self._active_screen_host = ft.Container(expand=True)

    # --- Responsive Resize Support ---

    def on_form_factor_changed(self, form_factor: str) -> None:
        """Resize explicit input widths when viewport crosses desktop/mobile threshold."""
        is_mobile = str(form_factor).strip().upper() == "MOBILE"
        w = _MOBILE_INPUT_WIDTH if is_mobile else _DESKTOP_INPUT_WIDTH
        for fld in (
            self._file_path_field,
            self._web_url_field,
            self._bookmark_path_field,
            self._cloud_url_field,
            self._media_url_field,
            self._obsidian_dir_field,
            self._cloud_backup_field,
        ):
            fld.width = w
        for fld in (
            self._imap_host_field,
            self._imap_user_field,
            self._imap_pass_field,
            self._imap_subject_field,
            self._library_folder_dd,
            self._library_folder_field,
            self._inline_create_name_field,
            self._anythingllm_key_field,
            self._local_rag_collection_field,
        ):
            fld.width = 220 if is_mobile else 280
        for fld in (
            self._topic_field,
            self._existing_notebooks_dd,
            self._anythingllm_endpoint_field,
        ):
            fld.width = 240 if is_mobile else 300
        self._candidate_filter_field.width = 200 if is_mobile else 240
        if self._review_dialog_filter_field is not None:
            self._review_dialog_filter_field.width = 200 if is_mobile else 240
        self._apply_mounted_update(self._active_screen_host)

    # --- Invalidation & Navigation ---

    def invalidate_compaction(self) -> None:
        """Invalidate Screen 2 bundles & verification whenever Screen 1 staged inputs mutate."""
        self.wizard_state.invalidate_compaction()
        self.state.consolidated_bundles = []
        self._diff_summaries = []
        self._inspected_markdown_cache = ""
        self._inspector_open = False
        self._inspector_container.visible = False
        self._step2_bundle_limit_advisory.visible = False
        self._selected_bundle_idx = 0
        self._bundle_selector_dd.options = []
        self._bundle_selector_dd.value = None
        self._bundle_reader_meta_text.value = ""
        self._bundle_reader_text.value = ""
        self._nlm_over_50_confirm_chk.value = False
        self._verification_status_text.value = (
            "Verification required: click 'Build & Verify Bundles'."
        )
        self._verification_status_text.color = ft.Colors.ON_SURFACE_VARIANT
        self._diff_details_column.controls = []
        self._next_to_step3_btn.disabled = True
        self._refresh_diff_view()
        self._apply_mounted_update(self._next_to_step3_btn)
        self._apply_mounted_update(self._verification_status_text)

    def can_proceed_from_step2(self) -> bool:
        """Return True only when lossless round-trip verification passes for current bundles."""
        report = self.wizard_state.verification_report
        return bool(report is not None and report.passed and self.wizard_state.compacted_bundles)

    def go_to_step(self, step: int) -> None:
        """Navigate between Wizard Screen 1, Screen 2, and Screen 3."""
        clamped = max(_STEP_MIN, min(_STEP_MAX, step))
        if clamped == _STEP_MAX and not self.can_proceed_from_step2():
            self._set_status(
                "[WARN] Lossless verification must pass before choosing destinations.",
                is_error=True,
            )
            return

        self.wizard_state.current_step = clamped
        if clamped == 1:
            self._step_indicator_text.value = "Step 1 of 3: Choose Sources"
            self._helper_text.value = (
                "Pick one or more source types below, then stage items for compaction."
            )
            self._screen1_container.visible = True
            self._active_screen_host.content = self._build_screen1()
        elif clamped == _STEP_MAX - 1:
            self._step_indicator_text.value = "Step 2 of 3: Clean, Compact & Inspect"
            self._helper_text.value = (
                "Clean text, build lossless bundles, and inspect content before syncing."
            )
            self._next_to_step3_btn.disabled = not self.can_proceed_from_step2()
            self._screen2_container.visible = True
            self._active_screen_host.content = self._build_screen2()
        else:
            self._step_indicator_text.value = "Step 3 of 3: Choose Destinations & Sync"
            self._helper_text.value = "Choose a library folder and targets, run audit, then sync."
            self._refresh_library_folders()
            self._refresh_jit_panels()
            self.run_metadata_audit()
            self._screen3_container.visible = True
            self._active_screen_host.content = self._build_screen3()

        self._apply_mounted_update(self._step_indicator_text)
        self._apply_mounted_update(self._helper_text)
        self._apply_mounted_update(self._active_screen_host)
        self.update_page()

    # --- Status & UI Update Helpers ---

    def _apply_mounted_update(self, control: ft.Control) -> None:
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

    def _set_status(self, message: str, *, is_error: bool = False, progress: float = 0.0) -> None:
        self.status_message = message
        if is_error:
            logger.warning("AddSyncWizardView status error: %s", message)

        set_bar_fn = getattr(self.app, "set_status_bar", None)
        if callable(set_bar_fn):
            with contextlib.suppress(Exception):
                set_bar_fn(message, progress=progress)
        elif hasattr(self.app, "_stage_status_label"):
            self.app._stage_status_label = message  # noqa: SLF001
            if hasattr(self.app, "_job_progress"):
                self.app._job_progress = progress  # noqa: SLF001

        self.update_page()

    def record_error(self, exc: BaseException, feedback: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator and surface to user."""
        msg = str(exc).lower()
        if "not authenticated" in msg or "notebookbridge auth" in msg:
            self.state.auth_required = True
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if hasattr(self.app, "_last_error_exc") or hasattr(self.app, "_sync_error_banner"):
            with contextlib.suppress(Exception):
                self.app._last_error_exc = exc  # noqa: SLF001
        warning_str = f"[WARN] {report.title}: {report.user_guidance}"
        if feedback is not None:
            feedback.value = warning_str
            feedback.color = ft.Colors.ERROR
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
                            spacing=SPACING_S,
                        ),
                        ft.Text(report.user_guidance, size=13),
                        ft.ExpansionTile(
                            title=ft.Text("Technical Details", size=12),
                            controls=[
                                ft.Container(
                                    content=ft.Text(str(exc), size=11, font_family="monospace"),
                                    padding=SPACING_S,
                                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                                    border_radius=4,
                                )
                            ],
                        ),
                    ],
                    spacing=SPACING_S,
                ),
                padding=SPACING_M,
            )
        )
        self._error_card_container.visible = True
        self.update_page()

    def _open_dialog(
        self,
        dlg: ft.AlertDialog,
        *,
        modal: bool = False,
        on_dismiss: Any = None,  # noqa: ANN401
    ) -> None:
        app_open = getattr(self.app, "open_dialog", None)
        if callable(app_open):
            app_open(dlg, modal=modal, on_dismiss=on_dismiss)
            return
        pg = self.page
        if pg is None:
            return
        from notebookbridge.gui.universal_app import open_dialog_on_page

        open_dialog_on_page(pg, dlg, modal=modal, on_dismiss=on_dismiss)

    def _close_dialog(self, dlg: ft.AlertDialog) -> None:
        app_close = getattr(self.app, "close_dialog", None)
        if callable(app_close):
            app_close(dlg)
            return
        from notebookbridge.gui.universal_app import close_dialog_on_page

        close_dialog_on_page(self.page, dlg)

    # --- File/Directory Picker Helpers ---

    def _ensure_file_picker(self) -> ft.FilePicker | None:
        ensure_fn = getattr(self.app, "ensure_file_picker", None)
        if callable(ensure_fn):
            picked = ensure_fn()
            if isinstance(picked, ft.FilePicker):
                return picked
        page = getattr(self.app, "_page", None)
        if page is None:
            return None
        services = getattr(page, "services", None)
        if isinstance(services, list):
            existing = next((svc for svc in services if isinstance(svc, ft.FilePicker)), None)
            if existing is not None:
                self._file_picker = existing
                return existing
        if (
            self._file_picker is not None
            and isinstance(services, list)
            and self._file_picker not in services
        ):
            services.append(self._file_picker)
        return self._file_picker

    def _pick_directory(self, target_field: ft.TextField, title: str) -> None:
        def _on_picked(chosen: str | None) -> None:
            if chosen:
                target_field.value = chosen
                target_field.error = None
                self.update_page()
                if target_field is self._file_path_field:
                    self._on_scan_files_clicked()

        app_pick_dir = getattr(self.app, "pick_directory", None)
        if callable(app_pick_dir):
            app_pick_dir(title, _on_picked, on_error=self.record_error)
            return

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
                _on_picked(chosen)

        page.run_task(_pick)

    def _pick_file(
        self,
        target_field: ft.TextField,
        title: str,
        allowed_extensions: list[str] | None = None,
    ) -> None:
        def _on_files_picked(paths: list[str]) -> None:
            if paths:
                target_field.value = paths[0]
                target_field.error = None
                self.update_page()

        app_pick_files = getattr(self.app, "pick_files", None)
        if callable(app_pick_files):
            app_pick_files(
                title,
                _on_files_picked,
                allowed_extensions=allowed_extensions,
                allow_multiple=False,
                on_error=self.record_error,
            )
            return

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
                paths = [str(f.path) for f in (files or []) if getattr(f, "path", None)]
                _on_files_picked(paths)

        page.run_task(_pick)

    # --- Source Type Chips & Multi-Select Panels ---

    def _normalize_source_type(self, source_type: str) -> str:
        return _LEGACY_SOURCE_TYPE_ALIASES.get(source_type, source_type)

    def toggle_source_type(
        self,
        source_type: str,
        *,
        enabled: bool | None = None,
    ) -> None:
        """Select a single source type pill in Screen 1 (single-select)."""
        canonical = self._normalize_source_type(source_type)
        if canonical not in WIZARD_SOURCE_TYPES:
            return
        if enabled is False:
            if canonical in self.wizard_state.enabled_source_types:
                self.wizard_state.enabled_source_types.remove(canonical)
            if not self.wizard_state.enabled_source_types:
                self.wizard_state.enabled_source_types = [WIZARD_SOURCE_TYPES[0]]
            self.selected_source_type = self.wizard_state.enabled_source_types[0]
        else:
            self.wizard_state.enabled_source_types = [canonical]
            self.selected_source_type = canonical
        self._rebuild_source_chips()
        self._rebuild_stacked_source_panels()
        self._apply_mounted_update(self._source_chips_row)
        self._apply_mounted_update(self._stacked_panels_column)
        self.update_page()

    def select_source_type(self, source_type: str) -> None:
        """Select source_type as the single active source pill in Screen 1."""
        self.toggle_source_type(source_type, enabled=True)

    def _rebuild_source_chips(self) -> None:
        chips: list[ft.Control] = []
        active_type = self._normalize_source_type(self.selected_source_type)
        if active_type not in WIZARD_SOURCE_TYPES:
            active_type = WIZARD_SOURCE_TYPES[0]
        for s_type in WIZARD_SOURCE_TYPES:
            is_active = s_type == active_type
            chips.append(
                ft.Chip(
                    label=ft.Text(s_type),
                    selected=is_active,
                    tooltip=f"Select {s_type}",
                    on_select=lambda _e, target=s_type: self.select_source_type(target),
                )
            )
        self._source_chips_row.controls = chips

    def _rebuild_stacked_source_panels(self) -> None:
        builders = {
            "Local Files & Folders": self._build_files_panel,
            "URL": self._build_web_panel,
            "Browser Bookmarks": self._build_bookmarks_panel,
            "Cloud Drives": self._build_cloud_panel,
            "YouTube & Podcasts": self._build_media_panel,
            "IMAP Email": self._build_imap_panel,
            "Discover Similar": self._build_discover_panel,
            "Import from NotebookLM, Obsidian & Connected Apps": (
                self._build_existing_notebooks_panel
            ),
        }
        active_type = self._normalize_source_type(self.selected_source_type)
        if active_type not in builders:
            active_type = WIZARD_SOURCE_TYPES[0]
        builder = builders[active_type]
        header_controls: list[ft.Control] = [
            ft.Text(active_type, weight=ft.FontWeight.BOLD, size=14),
        ]
        info_fn = getattr(self.app, "build_help_info_icon", None)
        if callable(info_fn):
            header_controls.append(info_fn("ADD_SYNC_SOURCES", tooltip=f"Help for {active_type}"))
        self._stacked_panels_column.controls = [
            ft.Card(
                content=ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=header_controls,
                                spacing=SPACING_XS,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            builder(),
                        ],
                        spacing=SPACING_S,
                    ),
                    padding=SPACING_M,
                )
            )
        ]

    # --- Screen 1 Staged Sources & Footer ---

    def _update_footer_counts(self) -> None:
        candidates = self.state.candidate_sources
        total = len(candidates)
        selected = sum(1 for c in candidates if c.get("selected", True))
        self._footer_staged_text.value = f"{selected} sources staged"
        if hasattr(self._review_staged_btn, "content"):
            self._review_staged_btn.content = f"Review Staged ({total})"
        self._next_to_step2_btn.disabled = selected == 0
        self._apply_mounted_update(self._footer_staged_text)
        self._apply_mounted_update(self._review_staged_btn)
        self._apply_mounted_update(self._next_to_step2_btn)

    def _select_candidate_preview(self, cand: dict[str, Any]) -> None:
        """Update the Content Preview pane for the clicked staged candidate."""
        self._selected_preview_candidate_id = str(cand.get("id") or "")
        title = str(cand.get("title") or cand.get("path_or_url") or "Source Preview")
        preview = str(
            cand.get("content") or cand.get("content_preview") or "No preview content available."
        )
        self._candidate_preview_title.value = f"Content Preview: {title}"
        self._candidate_preview_text.value = preview[:4000]
        self._apply_mounted_update(self._candidate_preview_title)
        self._apply_mounted_update(self._candidate_preview_text)
        self._apply_mounted_update(self._candidate_preview_container)

    def _toggle_origin_group(self, group_name: str) -> None:
        """Toggle expand/collapse state for an origin_group in the staged tree."""
        current = self._origin_group_expanded.get(group_name, True)
        self._origin_group_expanded[group_name] = not current
        self._update_candidate_list()
        self._apply_mounted_update(self._candidate_container)
        self.update_page()

    def _upsert_extracted_document(self, doc: SourceDocument) -> None:
        self.state.clear_staged_snapshot = None
        self.app._clear_staged_snapshot = None  # noqa: SLF001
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
        self.invalidate_compaction()
        self._update_candidate_list()
        self.update_page()

    def _build_candidate_list_content(
        self,
        filter_field: ft.TextField,
        filter_query: str,
        *,
        include_remove: bool = False,
    ) -> ft.Control:
        candidates = self.state.candidate_sources
        if not candidates:
            return ft.Container(
                content=ft.Text(
                    "No candidate sources staged yet.",
                    italic=True,
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                padding=SPACING_S,
            )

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
                    spacing=SPACING_XS,
                    wrap=True,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
        )

        query = filter_query.strip().lower()
        grouped: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        for idx, cand in enumerate(candidates):
            cid = str(cand.get("id") or idx)
            title = str(cand.get("title") or cand.get("path_or_url") or cid)
            url = str(cand.get("path_or_url") or "")
            if query and query not in title.lower() and query not in url.lower():
                continue
            group_name = str(cand.get("origin_group") or cand.get("file_type") or "other")
            grouped.setdefault(group_name, []).append((idx, cand))

        items: list[ft.Control] = []
        for group_name, group_entries in grouped.items():
            if group_name not in self._origin_group_expanded:
                self._origin_group_expanded[group_name] = (
                    len(group_entries) <= _COLLAPSE_GROUP_THRESHOLD
                )
            is_expanded = bool(self._origin_group_expanded[group_name]) or bool(query)
            group_header = ft.Row(
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.EXPAND_LESS if is_expanded else ft.Icons.EXPAND_MORE,
                        icon_size=18,
                        tooltip=f"Toggle {group_name} ({len(group_entries)})",
                        on_click=lambda _e, grp=group_name: self._toggle_origin_group(grp),
                    ),
                    ft.Text(
                        f"{group_name} ({len(group_entries)})",
                        weight=ft.FontWeight.BOLD,
                        size=13,
                    ),
                ],
                spacing=SPACING_XS,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
            items.append(group_header)
            if not is_expanded:
                continue
            for idx, cand in group_entries:
                cid = str(cand.get("id") or idx)
                title = str(cand.get("title") or cand.get("path_or_url") or cid)
                ftype = str(cand.get("file_type") or "file")
                url = str(cand.get("path_or_url") or "")
                is_sel = bool(cand.get("selected", True))

                chk = ft.Checkbox(
                    label=f"[{ftype}] {title}" + (f" ({url})" if url and url != title else ""),
                    value=is_sel,
                    on_change=lambda e, index=idx: self._on_toggle_candidate(index, e),
                    tooltip=title,
                )
                preview_btn = ft.IconButton(
                    icon=ft.Icons.PREVIEW,
                    icon_size=16,
                    tooltip=f"Preview {title}",
                    on_click=lambda _e, c=cand: self._select_candidate_preview(c),
                )
                row_controls: list[ft.Control] = [chk, preview_btn]
                if include_remove:
                    row_controls.append(
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=16,
                            tooltip=f"Remove {title}",
                            on_click=lambda _e, index=idx: self._on_remove_candidate(index),
                        )
                    )
                items.append(
                    ft.Container(
                        content=ft.Row(
                            controls=row_controls,
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=ft.Padding(16, 0, 0, 0),
                    )
                )

        tree_view = ft.ListView(
            controls=items,
            height=360,
            spacing=2,
            scroll=ft.ScrollMode.ALWAYS,
        )
        col_controls: list[ft.Control] = [
            header_row,
            filter_field,
            ft.Container(
                content=tree_view,
                padding=SPACING_S,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                border_radius=4,
            ),
        ]
        if not include_remove:
            col_controls.append(self._candidate_preview_container)
        return ft.Column(
            controls=col_controls,
            spacing=SPACING_S,
        )

    def _update_candidate_list(self) -> None:
        self._update_footer_counts()
        self._candidate_container.content = self._build_candidate_list_content(
            self._candidate_filter_field,
            self._candidate_filter_field.value or "",
            include_remove=False,
        )

    def _refresh_review_dialog_content(self) -> None:
        if self._review_dialog_container is None or self._review_dialog_filter_field is None:
            return
        self._review_dialog_container.content = self._build_candidate_list_content(
            self._review_dialog_filter_field,
            self._review_dialog_filter_query,
            include_remove=True,
        )
        self._apply_mounted_update(self._review_dialog_container)

    def _sync_candidate_controls(self) -> None:
        self._update_candidate_list()
        self._apply_mounted_update(self._candidate_container)
        self._refresh_review_dialog_content()

    def _build_candidate_dialog_content(self) -> ft.Control:
        """Build fresh isolated controls for the Review Staged dialog."""
        filter_field = ft.TextField(
            label="Filter staged sources",
            hint_text="Search staged by title or path...",
            value=self._review_dialog_filter_query,
            width=self._input_width(240, 200),
            on_change=self._on_review_dialog_filter_changed,
            on_submit=self._on_review_dialog_filter_changed,
        )
        self._review_dialog_filter_field = filter_field
        dialog_container = ft.Container(
            content=self._build_candidate_list_content(
                filter_field,
                self._review_dialog_filter_query,
                include_remove=True,
            ),
            width=520,
        )
        self._review_dialog_container = dialog_container
        return dialog_container

    def _on_review_dialog_filter_changed(self, e: Any = None) -> None:  # noqa: ANN401
        ctrl = getattr(e, "control", None) or self._review_dialog_filter_field
        self._review_dialog_filter_query = str(getattr(ctrl, "value", "") or "")
        self._refresh_review_dialog_content()
        self.update_page()

    def _on_remove_candidate(self, index: int) -> None:
        if 0 <= index < len(self.state.candidate_sources):
            self.state.candidate_sources.pop(index)
            self.invalidate_compaction()
            self._sync_candidate_controls()
            self.update_page()

    def _close_review_staged_dialog(self) -> None:
        dlg = self._active_review_dialog
        self._active_review_dialog = None
        self._review_dialog_container = None
        self._review_dialog_filter_field = None
        if dlg is not None:
            self._close_dialog(dlg)

    def _on_review_staged_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._update_candidate_list()
        dlg = ft.AlertDialog(
            title=ft.Text("Review Staged Sources", weight=ft.FontWeight.BOLD),
            content=self._build_candidate_dialog_content(),
            actions=[
                ft.TextButton(
                    "Done",
                    on_click=lambda _ev: self._close_review_staged_dialog(),
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._active_review_dialog = dlg
        self._open_dialog(dlg)

    def _on_candidate_filter_changed(self, _e: Any = None) -> None:  # noqa: ANN401
        self._sync_candidate_controls()
        self.update_page()

    def _on_candidate_filter_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self._sync_candidate_controls()
        self.update_page()

    def _on_toggle_candidate(self, index: int, e: Any) -> None:  # noqa: ANN401
        if 0 <= index < len(self.state.candidate_sources):
            val = getattr(getattr(e, "control", e), "value", None)
            if val is None:
                val = not self.state.candidate_sources[index].get("selected", True)
            self.state.candidate_sources[index]["selected"] = bool(val)
            self.invalidate_compaction()
            self._sync_candidate_controls()
            self.update_page()

    def select_all_candidates(self) -> None:
        """Select all staged candidate sources."""
        for c in self.state.candidate_sources:
            c["selected"] = True
        self.invalidate_compaction()
        self._sync_candidate_controls()
        self.update_page()

    def deselect_all_candidates(self) -> None:
        """Deselect all staged candidate sources."""
        for c in self.state.candidate_sources:
            c["selected"] = False
        self.invalidate_compaction()
        self._sync_candidate_controls()
        self.update_page()

    def _on_select_all_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.select_all_candidates()

    def _on_deselect_all_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.deselect_all_candidates()

    def _show_clear_undo_snack_bar(self) -> None:
        page = getattr(self.app, "_page", None)
        snack = ft.SnackBar(
            content=ft.Text("Staged sources cleared"),
            action="Undo",
            duration=_BOOKMARK_SNACK_DURATION_MS,
            on_action=lambda _e: self.undo_clear_staged(),
        )
        if page is not None:
            page.snack_bar = snack
            snack.open = True
            with contextlib.suppress(Exception):
                page.update()

    def _on_clear_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        snapshot = ClearStagedSnapshot(
            candidate_sources=list(self.state.candidate_sources),
            extracted_documents=list(self.state.extracted_documents),
            consolidated_bundles=list(self.state.consolidated_bundles),
        )
        self.state.clear_staged_snapshot = snapshot
        self.app._clear_staged_snapshot = snapshot  # noqa: SLF001
        self.state.candidate_sources.clear()
        self.state.extracted_documents.clear()
        self.invalidate_compaction()
        self._sync_candidate_controls()
        self._set_status("[OK] Cleared staged candidate sources.")
        self._show_clear_undo_snack_bar()
        self.update_page()

    def undo_clear_staged(self) -> None:
        """Restore cleared staged sources from snapshot."""
        snapshot = getattr(self.state, "clear_staged_snapshot", None) or getattr(
            self.app, "_clear_staged_snapshot", None
        )
        if isinstance(snapshot, ClearStagedSnapshot):
            self.state.candidate_sources = list(snapshot.candidate_sources)
            self.state.extracted_documents = list(snapshot.extracted_documents)
            self.state.consolidated_bundles = list(snapshot.consolidated_bundles)
            self.state.clear_staged_snapshot = None
            self.app._clear_staged_snapshot = None  # noqa: SLF001
            self.invalidate_compaction()
            self._sync_candidate_controls()
            self._set_status("[OK] Restored staged sources.")
            self.update_page()

    # --- Source Intake Methods & Workers ---

    def collect_documents(self) -> list[SourceDocument]:
        """Synthesize SourceDocuments from staged candidate_sources and extracted_documents."""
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
                        content = SourceLibraryService.read_text_file(
                            p, encoding="utf-8", errors="replace"
                        )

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

    def _scan_files_worker(self, path_str: str) -> int:
        target_path = Path(path_str).expanduser()
        if not target_path.exists():
            msg = f"Source path does not exist: {path_str}"
            raise ValidationError(msg)

        loader = getattr(self.app, "load_candidate_sources_from_path", None)
        if callable(loader):
            loader(str(target_path), update_ui=False)
            self._skipped_placeholders = list(getattr(self.app, "_skipped_placeholders", []))
            self.invalidate_compaction()
            return len(self.state.candidate_sources)

        if target_path.is_dir():
            scan_result = scan_local_folder(target_path)
            self._skipped_placeholders = list(scan_result.skipped_placeholders)
            raw_candidates = list(scan_result.candidates[:_MAX_SCAN_FILES])
            candidates = []
            for cand in raw_candidates:
                cand_path = str(cand.get("path_or_url") or cand.get("path") or "")
                cand_id = str(
                    cand.get("id")
                    or f"file_{hashlib.sha256(cand_path.encode('utf-8')).hexdigest()[:8]}"
                )
                cand_title = str(
                    cand.get("title")
                    or cand.get("name")
                    or (Path(cand_path).name if cand_path else cand_id)
                )
                text = str(cand.get("content") or "")
                if not text and cand_path:
                    with contextlib.suppress(OSError):
                        text = SourceLibraryService.read_text_file(
                            cand_path, encoding="utf-8", errors="replace"
                        )
                doc = SourceDocument(
                    id=cand_id,
                    title=cand_title,
                    content=text,
                    url=cand_path,
                    content_hash=ContentHash.from_payload(text),
                    metadata=ContextMetadata(
                        source_url=cand_path,
                        origin_group=str(cand.get("origin_group") or "local"),
                    ),
                )
                self.state.extracted_documents.append(doc)
                candidates.append(
                    {
                        "id": cand_id,
                        "title": cand_title,
                        "file_type": str(
                            cand.get("file_type")
                            or (Path(cand_path).suffix.lstrip(".") if cand_path else "")
                            or "txt"
                        ),
                        "path_or_url": cand_path,
                        "origin_group": str(cand.get("origin_group") or "local"),
                        "content": text,
                        "content_preview": str(cand.get("content_preview") or text[:200]),
                        "selected": bool(cand.get("selected", True)),
                    }
                )
        else:
            self._skipped_placeholders = []
            try:
                text = SourceLibraryService.read_text_file(
                    target_path, encoding="utf-8", errors="replace"
                )
            except OSError:
                return 0
            cid = f"file_{hashlib.sha256(str(target_path).encode('utf-8')).hexdigest()[:8]}"
            doc = SourceDocument(
                id=cid,
                title=target_path.name,
                content=text,
                url=str(target_path),
                content_hash=ContentHash.from_payload(text),
                metadata=ContextMetadata(source_url=str(target_path), origin_group="local"),
            )
            self.state.extracted_documents.append(doc)
            candidates = [
                {
                    "id": cid,
                    "title": target_path.name,
                    "file_type": target_path.suffix.lstrip(".") or "txt",
                    "path_or_url": str(target_path),
                    "origin_group": "local",
                    "content": text,
                    "content_preview": text[:200],
                    "selected": True,
                }
            ]
        added = self.state.merge_candidates(candidates)
        self.invalidate_compaction()
        return added

    def _sync_onedrive_placeholder_banner(self) -> None:
        if not self._skipped_placeholders:
            self._onedrive_placeholder_banner.visible = False
            self._onedrive_placeholder_banner.content = None
            return
        count = len(self._skipped_placeholders)
        self._onedrive_placeholder_banner.visible = True
        self._onedrive_placeholder_banner.bgcolor = ft.Colors.AMBER_100
        self._onedrive_placeholder_banner.padding = ft.Padding.symmetric(horizontal=12, vertical=8)
        self._onedrive_placeholder_banner.border_radius = 6
        self._onedrive_placeholder_banner.content = ft.Row(
            controls=[
                ft.Icon(ft.Icons.CLOUD_OFF, color=ft.Colors.AMBER_900),
                ft.Text(
                    f"Skipped {count} cloud-only OneDrive placeholder file(s). "
                    "Download locally to include them.",
                    color=ft.Colors.AMBER_900,
                    expand=True,
                ),
                ft.FilledButton(
                    "Download & Retry",
                    icon=ft.Icons.CLOUD_DOWNLOAD,
                    on_click=self._on_retry_onedrive_placeholders_clicked,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _on_retry_onedrive_placeholders_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        for placeholder in list(self._skipped_placeholders):
            with contextlib.suppress(OSError):
                hydrate_cloud_placeholder(placeholder)
        self._on_scan_files_clicked()

    def _crawl_web_worker(self, url: str, depth: int, max_pages: int) -> int:
        crawler = RecursiveUrlCrawler(
            max_pages_per_domain=max_pages,
            max_depth=depth,
            policy=EthicalCrawlingPolicy(respect_robotstxt=True),
        )

        def _on_progress(count: int, _current_url: str) -> None:
            self._crawl_status.value = f"{count} pages fetched..."
            self._apply_mounted_update(self._crawl_status)

        outcome = crawler.crawl_with_report(
            url,
            cancel_event=self._crawl_cancel_event,
            progress_callback=_on_progress,
            raise_on_empty_failure=True,
        )
        docs = outcome.documents
        candidates: list[dict[str, Any]] = []
        for doc in docs:
            self.state.extracted_documents.append(doc)
            candidates.append(
                {
                    "id": doc.id,
                    "title": doc.title,
                    "file_type": "web",
                    "path_or_url": doc.url,
                    "origin_group": doc.metadata.origin_group or "web",
                    "content": doc.content,
                    "content_preview": doc.content[:200],
                    "selected": True,
                }
            )
        added = self.state.merge_candidates(candidates)
        self.invalidate_compaction()
        return added

    def _on_cancel_crawl_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._crawl_cancel_event.set()
        self._crawl_status.value = "Cancelling web crawl..."
        self._apply_mounted_update(self._crawl_status)

    def _on_scan_files_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        target = (self._file_path_field.value or "").strip()
        if not target:
            self._file_path_field.error = "Enter a file or directory path."
            self.update_page()
            return
        self._file_path_field.error = None

        def _on_complete(count: int) -> None:
            self.invalidate_compaction()
            self._sync_onedrive_placeholder_banner()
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

        self._crawl_cancel_event = threading.Event()
        self._crawl_progress_bar.value = None
        self._crawl_progress_bar.visible = True
        self._crawl_cancel_btn.visible = True
        self._crawl_status.value = f"Crawling {url}..."
        self.update_page()

        def _on_complete(added: int) -> None:
            self._crawl_progress_bar.value = 0.0
            self._crawl_progress_bar.visible = False
            self._crawl_cancel_btn.visible = False
            self.invalidate_compaction()
            self._update_candidate_list()
            msg = (
                f"Crawl cancelled ({added} candidate(s) staged)."
                if self._crawl_cancel_event.is_set()
                else f"[OK] Crawled web resources from {url} ({added} candidate(s) added)."
            )
            self._crawl_status.value = msg
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self._crawl_progress_bar.value = 0.0
            self._crawl_progress_bar.visible = False
            self._crawl_cancel_btn.visible = False
            self.record_error(exc, self._crawl_status)

        self.coordinator.run_background_task(
            self._crawl_web_worker,
            url,
            depth,
            max_pages,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def load_bookmarks(self, path_or_content: str | Path) -> list[BookmarkSelectionItem]:
        """Load browser bookmark export from file path or raw HTML/JSON string."""
        items = load_bookmark_checklist(path_or_content)
        self._bookmark_items = list(items)
        self._update_bookmark_list()
        self._set_status(f"[OK] Loaded {len(items)} bookmarks.")
        self.update_page()
        return self._bookmark_items

    def select_all_bookmarks(self) -> None:
        """Select all loaded bookmarks."""
        self._bookmark_items = select_all_bookmarks(self._bookmark_items)
        self._update_bookmark_list()
        self.update_page()

    def deselect_all_bookmarks(self) -> None:
        """Deselect all loaded bookmarks."""
        self._bookmark_items = deselect_all_bookmarks(self._bookmark_items)
        self._update_bookmark_list()
        self.update_page()

    def toggle_folder(self, folder_name: str) -> None:
        """Toggle all bookmark items in folder_name."""
        self._bookmark_items = toggle_folder(self._bookmark_items, folder_name)
        self._update_bookmark_list()
        self.update_page()

    def toggle_bookmark(self, item_id: str) -> None:
        """Toggle selection for a single bookmark item."""
        self._bookmark_items = toggle_bookmark(self._bookmark_items, item_id)
        self._update_bookmark_list()
        self.update_page()

    def stage_selected_bookmarks(self) -> int:
        """Stage selected bookmarks into candidate_sources."""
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
        self.invalidate_compaction()
        self._update_candidate_list()
        self._set_status(f"[OK] Staged {len(selected)} bookmarks ({added} new).")
        self.update_page()
        return added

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
        self._cloud_url_field.error = None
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
        self.invalidate_compaction()
        self._update_candidate_list()
        self._set_status("[OK] Queued cloud drive URL.")
        self.update_page()

    def _on_open_cloud_browser_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        auth_mgr = AuthSessionManager(config_store=self.config_store)
        browser = CloudDriveBrowserService(auth_manager=auth_mgr)
        provider_dd = ft.Dropdown(
            label="Cloud Provider",
            value="gdrive",
            options=[
                ft.dropdown.Option("gdrive", "Google Drive"),
                ft.dropdown.Option("onedrive", "OneDrive"),
                ft.dropdown.Option("dropbox", "Dropbox"),
            ],
            width=220,
        )
        status_txt = ft.Text("Select a provider and click Browse Folder.", size=12)
        items_col = ft.Column(spacing=SPACING_XS)
        selected_urls: dict[str, dict[str, Any]] = {}

        def _load_folder(_ev: Any = None) -> None:  # noqa: ANN401
            prov = str(provider_dd.value or "gdrive")
            try:
                page_data = browser.list_folder(prov, "root")
            except Exception as exc:  # noqa: BLE001
                status_txt.value = f"Cloud browser note: {exc}"
                items_col.controls = []
            else:
                status_txt.value = f"Folder {page_data.folder_path}: {len(page_data.items)} item(s)"
                chks: list[ft.Control] = []
                for it in page_data.items:
                    url = it.download_url or it.path
                    chks.append(
                        ft.Checkbox(
                            label=f"[{it.item_type}] {it.name}",
                            value=False,
                            on_change=lambda ev, item_obj=it, item_url=url: (
                                selected_urls.__setitem__(
                                    item_obj.item_id,
                                    {
                                        "id": f"cloud_{item_obj.item_id}",
                                        "title": item_obj.name,
                                        "file_type": "cloud",
                                        "path_or_url": item_url,
                                        "content_preview": f"Cloud item: {item_obj.path}",
                                        "selected": True,
                                    },
                                )
                                if ev.control.value
                                else selected_urls.pop(item_obj.item_id, None)
                            ),
                        )
                    )
                items_col.controls = chks
            self.update_page()

        def _stage_and_close(_ev: Any = None) -> None:  # noqa: ANN401
            if selected_urls:
                self.state.merge_candidates(list(selected_urls.values()))
                self.invalidate_compaction()
                self._update_candidate_list()
                self._set_status(f"[OK] Staged {len(selected_urls)} cloud drive item(s).")
            self._close_dialog(dlg)

        dlg = ft.AlertDialog(
            title=ft.Text("Browse Cloud Drives", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                provider_dd,
                                ft.FilledButton("Load Root Folder", on_click=_load_folder),
                            ],
                            spacing=SPACING_S,
                            wrap=True,
                        ),
                        status_txt,
                        ft.Container(
                            content=ft.Column(controls=[items_col], scroll=ft.ScrollMode.ALWAYS),
                            height=220,
                        ),
                    ],
                    spacing=SPACING_S,
                ),
                width=500,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _ev: self._close_dialog(dlg)),
                ft.FilledButton("Stage Selected", on_click=_stage_and_close),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._open_dialog(dlg)

    def _on_search_media_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        query = (self._media_search_field.value or "").strip()
        if not query:
            self._media_search_field.error = "Enter a search query or playlist/feed URL."
            self.update_page()
            return
        self._media_search_field.error = None
        try:
            max_items = int((self._media_max_items_field.value or "5").strip())
        except ValueError:
            max_items = 5

        def _worker() -> list[Any]:
            svc = MediaDiscoveryService()
            if query.startswith(("http://", "https://")):
                return svc.expand_playlist_or_feed(query, max_items=max_items)
            return svc.search_public_media(query, max_results=max_items)

        def _on_complete(items: list[Any]) -> None:
            self._media_discovered_items = items
            rows: list[ft.Control] = [
                ft.Row(
                    controls=[
                        ft.Text(
                            f"[{getattr(item, 'source_kind', 'media')}] "
                            f"{getattr(item, 'title', '')}",
                            expand=True,
                        ),
                        ft.TextButton(
                            "Stage",
                            on_click=lambda _ev, it=item: self._stage_media_item(it),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
                for item in items
            ]
            self._media_search_results_container.content = ft.Column(
                controls=rows or [ft.Text("No matching public media found.", italic=True)],
                spacing=SPACING_XS,
            )
            self._apply_mounted_update(self._media_search_results_container)
            self.update_page()

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=self.record_error,
        )

    def _stage_media_item(self, item: Any) -> None:  # noqa: ANN401
        url = str(getattr(item, "url", "") or "")
        if not url:
            return
        self._media_url_field.value = url
        self._on_extract_media_clicked()

    def _on_extract_media_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        url = (self._media_url_field.value or "").strip()
        if not url:
            self._media_url_field.error = "Enter a media URL."
            self.update_page()
            return
        self._media_url_field.error = None
        waterfall = MediaTranscriptionWaterfall()
        extractor = MediaTranscriptExtractor()

        def _worker() -> int:
            try:
                wf_res = waterfall.transcribe(url)
                transcript = wf_res.markdown_body or wf_res.transcript or ""
            except Exception:  # noqa: BLE001
                transcript = extractor.extract_youtube_transcript(url) or ""
            cid = f"media_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:8]}"
            doc = SourceDocument(
                id=cid,
                title=f"Media: {url}",
                content=transcript,
                url=url,
                content_hash=ContentHash.from_payload(transcript),
                metadata=ContextMetadata(source_url=url, origin_group="media"),
            )
            self.state.extracted_documents.append(doc)
            return self.state.merge_candidates(
                [
                    {
                        "id": cid,
                        "title": f"Media: {url}",
                        "file_type": "media",
                        "path_or_url": url,
                        "origin_group": "media",
                        "content": transcript,
                        "content_preview": transcript[:200],
                        "selected": True,
                    }
                ]
            )

        def _on_complete(added: int) -> None:
            self.invalidate_compaction()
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
            self.invalidate_compaction()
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

        def _worker() -> list[dict[str, Any]]:
            engine = ResourceRecommendationEngine()
            recs = engine.recommend_resources(
                {
                    "title": self.state.active_notebook or "staged",
                    "sources": self.collect_documents(),
                },
                user_description=topic,
                max_results=max_recs,
                similarity_threshold=min_rel,
            )
            items: list[dict[str, Any]] = []
            for r in recs:
                cid = f"rec_{hashlib.sha256(r.url.encode('utf-8')).hexdigest()[:8]}"
                items.append(
                    {
                        "id": cid,
                        "title": r.title,
                        "file_type": "discovery",
                        "path_or_url": r.url,
                        "origin_group": "discover",
                        "content_preview": r.snippet,
                        "selected": True,
                    }
                )
            return items

        def _on_complete(items: list[dict[str, Any]]) -> None:
            self._discover_results = items
            self._render_discover_preview_checklist()
            self._set_status(f"[OK] Found {len(items)} similar resource(s) to preview.")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _render_discover_preview_checklist(self) -> None:
        if not self._discover_results:
            self._discover_preview_container.content = ft.Text(
                "No matching resources found.", italic=True, size=12
            )
            return
        rows: list[ft.Control] = [
            ft.Checkbox(
                label=f"{item['title']} ({item['path_or_url']})",
                value=bool(item.get("selected", True)),
                on_change=lambda e, it=item: it.__setitem__("selected", bool(e.control.value)),
            )
            for item in self._discover_results
        ]
        rows.append(
            ft.FilledButton(
                "Stage Selected Discovered",
                icon=ft.Icons.ADD_TASK,
                on_click=self._on_stage_discover_results_clicked,
            )
        )
        self._discover_preview_container.content = ft.Column(controls=rows, spacing=SPACING_XS)

    def _on_stage_discover_results_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        chosen = [item for item in self._discover_results if item.get("selected", True)]
        added = self.state.merge_candidates(chosen)
        self.invalidate_compaction()
        self._update_candidate_list()
        self._set_status(f"[OK] Staged {added} discovered resource(s).")
        self.update_page()

    def _update_existing_notebooks_options(self) -> None:
        names: set[str] = set()
        for s_name in self.state.sessions:
            if s_name and s_name != "default_notebook":
                names.add(s_name)
        for nb in self.state.live_notebooks:
            t = nb.get("title") or nb.get("id")
            if t:
                names.add(t)
        cfg = self.config_store.load()
        ws_nb_dir = Path(cfg.workspace_dir) / "notebooks"
        for d in SourceLibraryService.list_directory_entries(
            ws_nb_dir,
            dirs_only=True,
            include_hidden=False,
        ):
            names.add(d.name)
        sorted_names = sorted(names)
        self._existing_notebooks_dd.options = [ft.dropdown.Option(n, n) for n in sorted_names]
        if sorted_names and not self._existing_notebooks_dd.value:
            self._existing_notebooks_dd.value = sorted_names[0]

    def _load_sources_from_notebook_dir(self, source_nb: str) -> list[SourceDocument]:
        cfg = self.config_store.load()
        docs: list[SourceDocument] = []
        try:
            nb_dir = resolve_notebook_dir(cfg.workspace_dir, source_nb)
            if nb_dir.is_dir():
                for f in nb_dir.glob("*.md"):
                    with contextlib.suppress(OSError):
                        text = SourceLibraryService.read_text_file(
                            f, encoding="utf-8", errors="replace"
                        )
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
            self._set_status("[WARN] Select a folder or connected notebook to import.")
            return
        source_slug = sanitize_notebook_slug(source_nb)
        if self.state.active_notebook and source_slug == self.state.active_notebook_slug:
            self._set_status("[WARN] Select a different source to import from.")
            return

        docs: list[SourceDocument] = []
        if source_slug in self.state.sessions:
            docs = list(self.state.sessions[source_slug].extracted_documents)
        if not docs:
            docs = self._load_sources_from_notebook_dir(source_nb)
        if not docs:
            gateway = getattr(self.app, "_target_gateway", None)
            if gateway is not None and hasattr(gateway, "list_sources"):
                with contextlib.suppress(Exception):
                    for item in gateway.list_sources(source_nb) or []:
                        if item.get("extractable") == "true" and item.get("content"):
                            content = str(item["content"])
                            docs.append(
                                SourceDocument(
                                    id=str(item.get("id", "nb_src")),
                                    title=str(item.get("title", "Notebook Source")),
                                    content=content,
                                    content_hash=ContentHash.from_payload(content),
                                )
                            )

        candidates: list[dict[str, Any]] = []
        for doc in docs:
            self.state.extracted_documents.append(doc)
            candidates.append(
                {
                    "id": doc.id,
                    "title": doc.title,
                    "file_type": "markdown",
                    "path_or_url": doc.url or f"notebook://{source_nb}/{doc.id}",
                    "content": doc.content,
                    "content_preview": doc.content[:200],
                    "selected": True,
                }
            )
        added = self.state.merge_candidates(candidates)
        self.invalidate_compaction()
        self._update_candidate_list()
        self._set_status(f"[OK] Imported {added} source(s) from '{source_nb}'.")
        self.update_page()

    def _on_open_connected_pull_modal(self, _e: Any = None) -> None:  # noqa: ANN401
        cfg = self.config_store.load()
        target_dd = ft.Dropdown(
            label="Connected App",
            value="NotebookLM",
            options=[
                ft.dropdown.Option("NotebookLM", "Google NotebookLM"),
                ft.dropdown.Option("Obsidian", "Obsidian Vault"),
                ft.dropdown.Option("AnythingLLM", "AnythingLLM"),
                ft.dropdown.Option("Local RAG", "Local RAG"),
            ],
            width=220,
        )
        dest_field = ft.TextField(
            label="Destination / Notebook ID",
            hint_text="e.g. Research Notebook or folder",
            width=240,
        )
        policy_dd = ft.Dropdown(
            label="Conflict Policy",
            value=PullConflictPolicy.KEEP_BOTH.value,
            options=[
                ft.dropdown.Option(PullConflictPolicy.KEEP_BOTH.value, "Keep Both"),
                ft.dropdown.Option(PullConflictPolicy.OVERWRITE_LOCAL.value, "Overwrite Local"),
                ft.dropdown.Option(PullConflictPolicy.SKIP.value, "Skip Conflicts"),
            ],
            width=200,
        )
        preview_txt = ft.Text("Enter a destination ID and click Preview Pull.", size=12)

        def _build_provider() -> Any:  # noqa: ANN401
            target = str(target_dd.value or "NotebookLM")
            vault_dir = (
                self._obsidian_dir_field.value
                or cfg.obsidian_vault_dir
                or (Path(cfg.workspace_dir) / "vault")
            )
            return build_target_provider(
                target,
                base_url=self.state.target_endpoint or cfg.target_endpoint,
                api_key=self.state.target_api_key,
                vault_dir=Path(vault_dir),
                gateway=getattr(self.app, "_target_gateway", None),
            )

        def _preview_pull(_ev: Any = None) -> None:  # noqa: ANN401
            dest_id = (dest_field.value or "").strip()
            provider = _build_provider()
            if provider is None:
                preview_txt.value = "Target provider is not configured."
                self.update_page()
                return
            pull_svc = TargetPullService(state_dir=self.state.state_dir)
            try:
                res = pull_svc.preview_pull(provider, dest_id, cfg.workspace_dir)
            except Exception as exc:  # noqa: BLE001
                preview_txt.value = f"Preview failed: {exc}"
            else:
                preview_txt.value = (
                    f"Found {len(res.pulled_documents)} source(s): "
                    f"{len(res.new_documents)} new, {len(res.fast_forward_documents)} updates, "
                    f"{len(res.conflicts)} conflict(s)."
                )
            self.update_page()

        def _pull_and_stage(_ev: Any = None) -> None:  # noqa: ANN401
            dest_id = (dest_field.value or "").strip()
            provider = _build_provider()
            if provider is None:
                preview_txt.value = "Target provider is not configured."
                self.update_page()
                return
            pull_svc = TargetPullService(state_dir=self.state.state_dir)
            try:
                policy = PullConflictPolicy(
                    str(policy_dd.value or PullConflictPolicy.KEEP_BOTH.value)
                )
                res = pull_svc.execute_pull(
                    provider,
                    dest_id,
                    cfg.workspace_dir,
                    conflict_policy=policy,
                    auto_fix_metadata=True,
                )
                pulled_docs = provider.pull_sources(dest_id)
                for doc in pulled_docs:
                    self._upsert_extracted_document(doc)
                self._set_status(
                    f"[OK] Pulled {len(res.written_paths)} file(s) from {res.target_type}."
                )
                self._close_dialog(dlg)
            except Exception as exc:  # noqa: BLE001
                preview_txt.value = f"Pull failed: {exc}"
                self.update_page()

        dlg = ft.AlertDialog(
            title=ft.Text("Pull from Connected Apps", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(controls=[target_dd, dest_field], spacing=SPACING_S, wrap=True),
                        policy_dd,
                        ft.OutlinedButton("Preview Pull", on_click=_preview_pull),
                        preview_txt,
                    ],
                    spacing=SPACING_S,
                ),
                width=500,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _ev: self._close_dialog(dlg)),
                ft.FilledButton("Pull & Stage Sources", on_click=_pull_and_stage),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._open_dialog(dlg)

    # --- Screen 2: Clean, Compact & Verify ---

    def _on_dedup_changed(self, e: Any) -> None:  # noqa: ANN401
        self.enable_dedup = bool(getattr(getattr(e, "control", e), "value", True))
        self.invalidate_compaction()

    def _on_boilerplate_changed(self, e: Any) -> None:  # noqa: ANN401
        self.enable_boilerplate = bool(getattr(getattr(e, "control", e), "value", True))
        self.invalidate_compaction()

    def _on_max_words_changed(self, e: Any) -> None:  # noqa: ANN401
        raw = str(getattr(getattr(e, "control", e), "value", "") or "").strip()
        if raw.isdigit() and int(raw) > 0:
            self.max_words = int(raw)
        self.invalidate_compaction()

    def _clean_documents_with_diffs(
        self,
        docs: list[SourceDocument],
    ) -> tuple[list[SourceDocument], list[CompactionDiffSummary]]:
        engine = SingleNotebookCompactionEngine()
        cleaned: list[SourceDocument] = []
        diffs: list[CompactionDiffSummary] = []

        for doc in docs:
            orig_words = len(doc.content.split())
            text = doc.content
            bp_removed = 0
            dup_removed = 0

            if self.enable_boilerplate:
                before_lines = len([ln for ln in text.splitlines() if ln.strip()])
                text = engine.strip_boilerplate(text)
                after_lines = len([ln for ln in text.splitlines() if ln.strip()])
                bp_removed = max(0, before_lines - after_lines)

            if self.enable_dedup:
                text, dup_removed = _deduplicate_paragraphs_with_count(text)

            cleaned_text = text if text.strip() else doc.content
            new_words = len(cleaned_text.split())
            cleaned.append(
                SourceDocument(
                    id=doc.id,
                    title=doc.title,
                    content=cleaned_text,
                    metadata=doc.metadata,
                    content_hash=ContentHash.from_payload(cleaned_text),
                    url=doc.url,
                    part_index=doc.part_index,
                )
            )
            diffs.append(
                CompactionDiffSummary(
                    source_id=doc.id or doc.title,
                    original_word_count=orig_words,
                    transformed_word_count=new_words,
                    removed_boilerplate_lines=bp_removed,
                    removed_duplicate_paragraphs=dup_removed,
                )
            )
        return cleaned, diffs

    def _reset_step2_progress(self) -> None:
        self._step2_progress.value = 0.0
        self._step2_progress.visible = False
        self._apply_mounted_update(self._step2_progress)

    def build_and_verify_bundles(self) -> LosslessVerificationReport | None:
        """Consolidate staged sources losslessly and verify round-trip fidelity."""
        docs = self.collect_documents()
        if not docs:
            self.invalidate_compaction()
            self._verification_status_text.value = (
                "No sources staged. Return to Screen 1 to add sources."
            )
            self._verification_status_text.color = ft.Colors.ERROR
            self._set_status("[WARN] Stage at least one source before compacting.", is_error=True)
            self.update_page()
            return None

        self._step2_progress.value = None
        self._step2_progress.visible = True
        self._apply_mounted_update(self._step2_progress)

        try:
            max_words_val = self.max_words
            if self._max_words_field.value:
                with contextlib.suppress(ValueError):
                    parsed = int(self._max_words_field.value.strip())
                    if parsed > 0:
                        max_words_val = parsed

            cleaned_docs, diffs = self._clean_documents_with_diffs(docs)
            consolidator = ConsolidationService(default_max_words=max_words_val)
            bundles = consolidator.consolidate(
                cleaned_docs,
                notebook_name=self.wizard_state.library_folder or "staged_sources",
                max_words=max_words_val,
                mode=ConsolidationMode.FULL_SYNC,
                lossless=True,
            )
            engine = SingleNotebookCompactionEngine(consolidation_service=consolidator)
            raw_report = engine.verify_lossless_roundtrip(
                cleaned_docs,
                bundles,
                raise_on_error=False,
            )
            report = LosslessVerificationReport(
                passed=raw_report.passed,
                input_count=raw_report.input_count,
                uncompacted_count=raw_report.uncompacted_count,
                mismatched_source_ids=list(raw_report.mismatched_source_ids),
                errors=list(raw_report.errors),
                diff_summaries=diffs,
            )
            self._diff_summaries = diffs
            self.wizard_state.compacted_bundles = list(bundles)
            self.wizard_state.verification_report = report
            self.state.consolidated_bundles = list(bundles)

            self._render_step2_verification_details(report, bundles, diffs)
        except Exception as exc:  # noqa: BLE001
            self.invalidate_compaction()
            self.record_error(exc, self._process_feedback_text)
            return None
        else:
            return report
        finally:
            self._reset_step2_progress()

    def _render_step2_verification_details(
        self,
        report: LosslessVerificationReport,
        bundles: list[ConsolidatedSource],
        diffs: list[CompactionDiffSummary],
    ) -> None:
        if report.passed and bundles:
            self._verification_status_text.value = (
                f"[OK] Lossless verification passed: {len(bundles)} bundle(s) verified "
                f"({report.uncompacted_count}/{report.input_count} sources round-tripped verbatim)."
            )
            self._verification_status_text.color = ft.Colors.GREEN_700
            self._next_to_step3_btn.disabled = False
            self._set_status(self._verification_status_text.value)
        else:
            errs = "; ".join(report.errors) or "Verification failed."
            self._verification_status_text.value = f"[WARN] Verification failed: {errs}"
            self._verification_status_text.color = ft.Colors.ERROR
            self._next_to_step3_btn.disabled = True
            self._set_status(self._verification_status_text.value, is_error=True)

        rows: list[ft.Control] = [
            ft.Text(
                f"- {d.source_id}: {d.original_word_count} -> {d.transformed_word_count} words "
                f"(boilerplate lines removed: {d.removed_boilerplate_lines}, "
                f"duplicate paragraphs removed: {d.removed_duplicate_paragraphs})",
                size=12,
            )
            for d in diffs
        ]
        self._diff_details_column.controls = rows
        self._inspected_markdown_cache = self._format_bundles_markdown(bundles)

        over_50 = len(bundles) > _NOTEBOOKLM_SOURCE_LIMIT
        self._step2_bundle_limit_advisory.visible = over_50
        if over_50:
            self._step2_bundle_limit_text.value = (
                f"Advisory: {len(bundles)} bundles exceed Google NotebookLM's 50-source-per-"
                "notebook limit. Increase 'Max words per bundle' (up to 500,000) or split across "
                "notebooks."
            )
        else:
            self._step2_bundle_limit_text.value = ""

        self._bundle_selector_dd.options = [
            ft.dropdown.Option(str(i), f"Bundle {i + 1} of {len(bundles)}: {b.title}")
            for i, b in enumerate(bundles)
        ]
        if bundles:
            self._select_inspected_bundle(0)

        self._apply_mounted_update(self._verification_status_text)
        self._apply_mounted_update(self._step2_bundle_limit_advisory)
        self._apply_mounted_update(self._diff_details_column)
        self._apply_mounted_update(self._bundle_selector_dd)
        self._apply_mounted_update(self._next_to_step3_btn)
        self.update_page()

    @staticmethod
    def _format_bundles_markdown(bundles: list[ConsolidatedSource]) -> str:
        sections: list[str] = []
        for idx, b in enumerate(bundles, 1):
            members = ", ".join(b.source_ids) if b.source_ids else "none"
            header = f"### Bundle {idx}: {b.title} ({b.id})\nMembers: {members}\n"
            sections.append(f"{header}\n{b.content}")
        return "\n\n---\n\n".join(sections)

    def get_inspected_bundle_markdown(self) -> str:
        """Return full inspectable Markdown across all compacted bundles."""
        if self._inspected_markdown_cache:
            return self._inspected_markdown_cache
        return self._format_bundles_markdown(self.wizard_state.compacted_bundles)

    def _on_bundle_selector_changed(self, e: Any = None) -> None:  # noqa: ANN401
        raw = getattr(getattr(e, "control", None), "value", None)
        if raw is None:
            raw = self._bundle_selector_dd.value
        if raw is not None:
            with contextlib.suppress(ValueError):
                self._select_inspected_bundle(int(str(raw)))

    def _select_inspected_bundle(self, idx: int) -> None:
        bundles = self.wizard_state.compacted_bundles
        if not bundles:
            self._selected_bundle_idx = 0
            self._bundle_reader_meta_text.value = ""
            self._bundle_reader_text.value = ""
            self._bundle_prev_btn.disabled = True
            self._bundle_next_btn.disabled = True
            return
        clamped = max(0, min(len(bundles) - 1, idx))
        self._selected_bundle_idx = clamped
        self._bundle_selector_dd.value = str(clamped)
        bundle = bundles[clamped]
        members = ", ".join(bundle.source_ids) if bundle.source_ids else "none"
        words = len(bundle.content.split())
        self._bundle_reader_meta_text.value = (
            f"Bundle {clamped + 1} of {len(bundles)}: {bundle.title} "
            f"({words} words | ID: {bundle.id} | Members: {members})"
        )
        self._bundle_reader_text.value = (
            f"### Bundle {clamped + 1}: {bundle.title}\nMembers: {members}\n\n{bundle.content}"
        )
        self._bundle_prev_btn.disabled = clamped <= 0
        self._bundle_next_btn.disabled = clamped >= len(bundles) - 1
        for ctrl in (
            self._bundle_selector_dd,
            self._bundle_prev_btn,
            self._bundle_next_btn,
            self._bundle_reader_meta_text,
            self._bundle_reader_text,
        ):
            self._apply_mounted_update(ctrl)

    def open_bundle_inspector(self) -> None:
        """Populate and reveal the full compacted bundle Markdown + Bundle 1..N reader."""
        bundles = self.wizard_state.compacted_bundles
        if not bundles:
            self._inspector_column.controls = [
                ft.Text(
                    "No compacted bundles yet. Click 'Build & Verify Bundles' first.",
                    italic=True,
                    size=12,
                )
            ]
        else:
            full_md = self._format_bundles_markdown(bundles)
            self._inspected_markdown_cache = full_md
            self._bundle_selector_dd.options = [
                ft.dropdown.Option(str(i), f"Bundle {i + 1} of {len(bundles)}: {b.title}")
                for i, b in enumerate(bundles)
            ]
            self._select_inspected_bundle(self._selected_bundle_idx)
            self._inspector_column.controls = [
                ft.Row(
                    controls=[
                        self._bundle_selector_dd,
                        self._bundle_prev_btn,
                        self._bundle_next_btn,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                self._bundle_reader_meta_text,
                self._bundle_reader_text,
            ]

        self._inspector_open = True
        self._inspector_container.content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text("Compacted Bundle Inspector", weight=ft.FontWeight.BOLD, size=14),
                        ft.TextButton(
                            "Hide Inspector",
                            on_click=lambda _e: self._hide_bundle_inspector(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                *self._inspector_column.controls,
            ],
            spacing=SPACING_S,
        )
        self._inspector_container.visible = True
        self._apply_mounted_update(self._inspector_container)
        self.update_page()

    def _hide_bundle_inspector(self) -> None:
        self._inspector_open = False
        self._inspector_container.visible = False
        self._apply_mounted_update(self._inspector_container)
        self.update_page()

    # --- Legacy Step 2 Operations (Backward Compat for ImportExportView) ---

    def _refresh_diff_view(self) -> None:
        self._diff_summary_text.value = "Dry-run diff not generated yet. Click 'Preview Changes'."
        self._process_feedback_text.value = ""
        self.last_diff = None

    def preview_diff(self) -> dict[str, int]:
        """Generate dry-run diff preview for staged sources."""
        docs = self.collect_documents()
        diff = self.state.preview_diff(docs)
        self.last_diff = diff
        summary_str = ", ".join(f"{k}={v}" for k, v in diff.items())
        self._diff_summary_text.value = f"[OK] Dry-run diff: {summary_str}"
        self._set_status(f"[OK] Dry-run diff preview: {summary_str}")
        self.update_page()
        return diff

    def process_to_local_disk(self) -> list[Path]:
        """Persist isolated markdown files under workspace storage (legacy compat)."""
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
                    src_lib_svc.write_source(
                        doc,
                        ws_dir,
                        relative_subdir=self.wizard_state.library_folder,
                    )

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

    # --- Screen 3: Library Folder, Multi-Target Pickers, Metadata Audit & Sync ---

    def _refresh_library_folders(self) -> None:
        cfg = self.config_store.load()
        svc = getattr(self.app, "source_library_service", None) or SourceLibraryService()
        folders = svc.list_library_folders(cfg.workspace_dir)
        options = [ft.dropdown.Option("", "(Source Library Root)")]
        options.extend(ft.dropdown.Option(f, f) for f in folders)
        self._library_folder_dd.options = options
        if self.wizard_state.library_folder in folders:
            self._library_folder_dd.value = self.wizard_state.library_folder
        else:
            self._library_folder_dd.value = ""

    def _on_library_folder_dd_selected(self, e: Any) -> None:  # noqa: ANN401
        chosen = str(getattr(e, "data", "") or "")
        self.wizard_state.library_folder = chosen
        self._library_folder_field.value = chosen
        self._library_folder_error.visible = False
        self.update_page()

    def _on_library_folder_changed(self, e: Any) -> None:  # noqa: ANN401
        raw = str(getattr(getattr(e, "control", e), "value", "") or "")
        try:
            clean = validate_library_folder_name(raw)
        except ValidationError as exc:
            self._library_folder_error.value = str(exc)
            self._library_folder_error.visible = True
            self._library_folder_field.error = str(exc)
        else:
            self._library_folder_error.value = ""
            self._library_folder_error.visible = False
            self._library_folder_field.error = None
            self.wizard_state.library_folder = clean
        self.update_page()

    def _enabled_audit_target_types(self) -> list[str]:
        """Return enabled target types for pre-update metadata audit."""
        targets: list[str] = []
        if self.dest_notebooklm:
            targets.append("notebooklm")
        if self.dest_anythingllm:
            targets.append("anythingllm")
        if not targets:
            targets.append("source_library")
        return targets

    def run_metadata_audit(self) -> MetadataAuditReport:
        """Run automatic Pre-Update Metadata Audit on Screen 3."""
        docs = self.collect_documents()
        ledger_svc = SyncLedgerService(self.state.state_dir)
        ledger = ledger_svc.load_ledger()
        dest_raw = (
            next(iter(sorted(self.selected_export_notebooks)), "")
            or self.wizard_state.library_folder
            or "library_root"
        )
        dest_id = sanitize_notebook_slug(dest_raw)
        audit_svc = MetadataAuditService()
        merged_issues: list[MetadataIssue] = []
        seen_keys: set[tuple[str, str, str, str, str]] = set()
        for target_type in self._enabled_audit_target_types():
            sub_report = audit_svc.audit(
                docs=docs,
                ledger=ledger,
                target_type=target_type,
                target_destination_id=dest_id,
            )
            for issue in sub_report.issues:
                key = (
                    issue.source_id,
                    issue.field_name,
                    repr(issue.expected_value),
                    repr(issue.actual_value),
                    issue.severity,
                )
                if key not in seen_keys:
                    seen_keys.add(key)
                    merged_issues.append(issue)

        report = MetadataAuditReport(
            passed=not merged_issues,
            issues=merged_issues,
            auto_fixable_count=sum(1 for i in merged_issues if i.can_auto_fix),
            blocking_count=sum(1 for i in merged_issues if i.severity == "error"),
        )
        self.wizard_state.audit_report = report
        self._render_audit_report(report)
        return report

    def _render_audit_report(self, report: MetadataAuditReport) -> None:
        if report.blocking_count > 0:
            self._audit_summary_text.value = (
                f"[WARN] Metadata Audit found {report.blocking_count} blocking error(s) "
                f"and {len(report.issues)} total issue(s)."
            )
            self._audit_summary_text.color = ft.Colors.ERROR
            self._sync_to_targets_btn.disabled = True
        elif report.issues:
            self._audit_summary_text.value = (
                f"[WARN] Metadata Audit found {len(report.issues)} warning(s) "
                f"({report.auto_fixable_count} auto-fixable)."
            )
            self._audit_summary_text.color = ft.Colors.AMBER_800
            self._sync_to_targets_btn.disabled = False
        else:
            self._audit_summary_text.value = "[OK] Metadata Audit passed with zero issues."
            self._audit_summary_text.color = ft.Colors.GREEN_700
            self._sync_to_targets_btn.disabled = False

        self._auto_fix_audit_btn.visible = report.auto_fixable_count > 0
        self._audit_issues_column.controls = [
            ft.Text(
                f"[{issue.severity.upper()}] {issue.source_id}: {issue.field_name} "
                f"(expected {issue.expected_value})",
                size=12,
                color=ft.Colors.ERROR if issue.severity == "error" else ft.Colors.AMBER_900,
            )
            for issue in report.issues[:20]
        ]
        self._apply_mounted_update(self._audit_summary_text)
        self._apply_mounted_update(self._auto_fix_audit_btn)
        self._apply_mounted_update(self._audit_issues_column)
        self._apply_mounted_update(self._sync_to_targets_btn)

    def apply_metadata_auto_fixes(self) -> None:
        """Apply explicit user-approved metadata auto-fixes and re-run audit."""
        report = self.wizard_state.audit_report
        if report is None:
            return
        docs = self.collect_documents()
        audit_svc = MetadataAuditService()
        ledger_svc = SyncLedgerService(self.state.state_dir)
        repaired = audit_svc.apply_audit_fixes(
            docs=docs,
            report=report,
            ledger_service=ledger_svc,
            fix_approved=True,
        )
        self.state.extracted_documents = list(repaired)
        self.run_metadata_audit()
        self._set_status("[OK] Applied metadata auto-fixes.")

    def _open_metadata_audit_modal(self) -> ft.AlertDialog:
        """Open a modal AlertDialog summarizing Pre-Update Metadata Audit findings."""
        report = self.wizard_state.audit_report or self.run_metadata_audit()
        if report.blocking_count > 0:
            summary_msg = (
                f"[WARN] Metadata Audit found {report.blocking_count} blocking error(s) "
                f"and {len(report.issues)} total issue(s)."
            )
            summary_color = ft.Colors.ERROR
        elif report.issues:
            summary_msg = (
                f"[WARN] Metadata Audit found {len(report.issues)} warning(s) "
                f"({report.auto_fixable_count} auto-fixable)."
            )
            summary_color = ft.Colors.AMBER_800
        else:
            summary_msg = "[OK] Metadata Audit passed with zero issues."
            summary_color = ft.Colors.GREEN_700

        issue_controls: list[ft.Control] = [
            ft.Text(
                f"[{issue.severity.upper()}] {issue.source_id}: {issue.field_name} "
                f"(expected {issue.expected_value}, got {issue.actual_value})",
                size=12,
                color=ft.Colors.ERROR if issue.severity == "error" else ft.Colors.AMBER_900,
            )
            for issue in report.issues
        ]
        if not issue_controls:
            issue_controls = [
                ft.Text(
                    "All staged sources passed pre-update metadata checks.",
                    size=12,
                    color=ft.Colors.GREEN_700,
                )
            ]

        actions: list[ft.Control] = []
        dlg_holder: list[ft.AlertDialog] = []

        def _on_modal_autofix(_ev: Any) -> None:  # noqa: ANN401
            self.apply_metadata_auto_fixes()
            if dlg_holder:
                self._close_dialog(dlg_holder[0])

        if report.auto_fixable_count > 0:
            actions.append(
                ft.FilledButton(
                    "Auto-Fix Metadata",
                    icon=ft.Icons.BUILD,
                    on_click=_on_modal_autofix,
                )
            )
        actions.append(
            ft.TextButton(
                "Close",
                on_click=lambda _ev: self._close_dialog(dlg_holder[0]) if dlg_holder else None,
            )
        )

        dlg = ft.AlertDialog(
            title=ft.Text("Pre-Update Metadata Audit", weight=ft.FontWeight.BOLD),
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(summary_msg, weight=ft.FontWeight.W_600, color=summary_color),
                        ft.Container(
                            content=ft.Column(
                                controls=issue_controls,
                                spacing=SPACING_XS,
                                scroll=ft.ScrollMode.ALWAYS,
                            ),
                            height=220,
                            padding=SPACING_S,
                            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                            border_radius=4,
                        ),
                    ],
                    spacing=SPACING_S,
                ),
                width=520,
            ),
            actions=actions,
            actions_alignment=ft.MainAxisAlignment.END,
        )
        dlg_holder.append(dlg)
        self._open_dialog(dlg)
        return dlg

    def _reset_step3_progress(self) -> None:
        self._step3_progress.value = 0.0
        self._step3_progress.visible = False
        self._apply_mounted_update(self._step3_progress)

    def sync_to_targets(self) -> list[str]:
        """Persist to Source Library and push to selected destinations."""
        if not self.can_proceed_from_step2():
            self._set_status(
                "[WARN] Build and verify bundles on Screen 2 before syncing.",
                is_error=True,
            )
            return []

        report = self.run_metadata_audit()
        if report.blocking_count > 0:
            self._set_status(
                "[WARN] Resolve blocking metadata audit errors before syncing.",
                is_error=True,
            )
            return []

        self._step3_progress.value = None
        self._step3_progress.visible = True
        self._apply_mounted_update(self._step3_progress)

        results: list[str] = []
        try:
            cfg = self.config_store.load()
            ws_dir = Path(cfg.workspace_dir)
            docs = self.collect_documents()
            src_lib_svc = (
                getattr(self.app, "source_library_service", None) or SourceLibraryService()
            )
            written_paths = [
                src_lib_svc.write_source(
                    doc,
                    ws_dir,
                    relative_subdir=self.wizard_state.library_folder,
                )
                for doc in docs
            ]
            self.last_processed_paths = written_paths
            results = self.execute_export()
            self.wizard_state.selected_destinations = {
                "library_folder": self.wizard_state.library_folder,
                "notebooklm": self.dest_notebooklm,
                "obsidian": self.dest_obsidian,
                "anythingllm": self.dest_anythingllm,
                "local_rag": self.dest_local_rag,
                "cloud_backup": self.dest_cloud_backup,
                "notebooks": sorted(self.selected_export_notebooks),
            }
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self._export_feedback_text)
            return []
        finally:
            self._reset_step3_progress()
        return results

    # --- Export Helpers ---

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

    def _on_ingestion_mode_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._ingestion_mode_dropdown.value
        if val:
            self.sync_mode = str(val)

    def _on_dest_disk_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_disk_only = bool(getattr(getattr(e, "control", e), "value", True))
        self.update_page()

    def _on_dest_notebooklm_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_notebooklm = bool(getattr(getattr(e, "control", e), "value", False))
        self._refresh_jit_panels()
        self.update_page()

    def _on_dest_obsidian_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_obsidian = bool(getattr(getattr(e, "control", e), "value", False))
        self._refresh_jit_panels()
        self.update_page()

    def _on_dest_anythingllm_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_anythingllm = bool(getattr(getattr(e, "control", e), "value", False))
        self._refresh_jit_panels()
        self.update_page()

    def _on_dest_local_rag_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_local_rag = bool(getattr(getattr(e, "control", e), "value", False))
        self._refresh_jit_panels()
        self.update_page()

    def _on_dest_cloud_changed(self, e: Any) -> None:  # noqa: ANN401
        self.dest_cloud_backup = bool(getattr(getattr(e, "control", e), "value", False))
        self._refresh_jit_panels()
        self.update_page()

    def _on_save_obsidian_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        vault_dir = (self._obsidian_dir_field.value or "").strip()
        cfg = self.config_store.load()
        cfg.obsidian_vault_dir = vault_dir
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved Obsidian vault path: {vault_dir}")

    def _on_save_anythingllm_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        endpoint = (self._anythingllm_endpoint_field.value or "").strip()
        api_key = (self._anythingllm_key_field.value or "").strip()
        self.state.target_endpoint = endpoint
        self.state.target_api_key = api_key
        cfg = self.config_store.load()
        cfg.target_endpoint = endpoint
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved AnythingLLM endpoint: {endpoint}")

    def _on_save_cloud_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        backup_dir = (self._cloud_backup_field.value or "").strip()
        cfg = self.config_store.load()
        cfg.cloud_backup_dir = backup_dir
        self.config_store.save(cfg)
        self._set_status(f"[OK] Saved Cloud Backup path: {backup_dir}")

    def _export_to_obsidian(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        vault_path_str = (self._obsidian_dir_field.value or cfg.obsidian_vault_dir).strip()
        if not vault_path_str:
            return "[WARN] Obsidian vault directory path is required."
        exporter = ObsidianExporter()
        docs_to_export: list[SourceDocument | ConsolidatedSource] = list(docs)
        folder_name = (
            self.wizard_state.library_folder or self.state.active_notebook or "default_notebook"
        )
        written = exporter.export_vault(
            documents=docs_to_export,
            vault_dir=Path(vault_path_str),
            notebook_name=folder_name,
        )
        return f"Obsidian ({len(written)} files) [OK]"

    def _export_to_cloud_backup(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        backup_path_str = (self._cloud_backup_field.value or cfg.cloud_backup_dir).strip()
        if not backup_path_str:
            return "[WARN] Cloud backup directory path is required."
        folder_slug = sanitize_notebook_slug(
            self.state.active_notebook or self.wizard_state.library_folder
        )
        dest_cloud_dir = Path(backup_path_str) / folder_slug
        dest_cloud_dir.mkdir(parents=True, exist_ok=True)
        for doc in docs:
            safe_id = sanitize_notebook_slug(doc.id or doc.title)
            SourceLibraryService.write_text_file_atomic(
                dest_cloud_dir / f"{safe_id}.md",
                doc.content,
                encoding="utf-8",
            )
        return f"Cloud Backup ({len(docs)} files) [OK]"

    def _export_to_local_rag(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        coll = (self._local_rag_collection_field.value or "default_collection").strip()
        provider = build_target_provider(
            "LocalRAG",
            vault_dir=Path(cfg.workspace_dir) / "local_rag",
        )
        if provider is None:
            return "[WARN] Local RAG provider unavailable."
        dest_id = provider.ensure_notebook_exists(coll)
        for doc in docs:
            provider.upload_document(dest_id, doc)
        return f"Local RAG ({len(docs)} files) [OK]"

    def _export_to_target_pipeline(
        self,
        docs: list[SourceDocument],
        cfg: AppConfig,
        target_name: str | None = None,
    ) -> str:
        resolved_target = target_name or ("NotebookLM" if self.dest_notebooklm else "AnythingLLM")
        try:
            provider = build_target_provider(
                resolved_target,
                base_url=self.state.target_endpoint or cfg.target_endpoint,
                api_key=self.state.target_api_key,
                vault_dir=Path(cfg.workspace_dir) / "vault",
                gateway=getattr(self.app, "_target_gateway", None),
            )
            if provider:
                selected_list = [nb for nb in sorted(self.selected_export_notebooks) if nb]
                if selected_list:
                    target_notebooks = selected_list
                elif self.state.active_notebook:
                    target_notebooks = [self.state.active_notebook]
                else:
                    target_notebooks = [self.wizard_state.library_folder or "default"]
                for nb in target_notebooks:
                    self.coordinator.execute_target_pipeline(
                        self.state,
                        notebook_name=nb,
                        target_provider=provider,
                        added_or_updated=docs,
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Target export warning: %s", exc)
            return f"{resolved_target} (Deferred) [WARN]"
        else:
            if provider:
                return f"{resolved_target} [OK]"
            return f"{resolved_target} (Staged/Mocked) [OK]"

    def _blocks_over_notebooklm_limit(self) -> bool:
        return (
            self.dest_notebooklm
            and len(self.wizard_state.compacted_bundles) > _NOTEBOOKLM_SOURCE_LIMIT
            and not bool(self._nlm_over_50_confirm_chk.value)
        )

    def _set_export_warning(self, msg: str, color: str = ft.Colors.AMBER_800) -> None:
        self._export_feedback_text.value = msg
        self._export_feedback_text.color = color
        self._set_status(msg, is_error=True)
        self.update_page()

    def execute_export(self) -> list[str]:  # noqa: C901
        """Execute simultaneous exports to all selected destinations."""
        docs = self.collect_documents()
        if not docs:
            self._set_export_warning(
                "[WARN] No sources available to export. Stage sources on Screen 1 first."
            )
            return []

        if self._blocks_over_notebooklm_limit():
            self._set_export_warning(
                f"[WARN] {len(self.wizard_state.compacted_bundles)} bundles exceed Google "
                "NotebookLM's 50-source limit. Confirm the >50 bundle warning before syncing.",
                color=ft.Colors.AMBER_900,
            )
            return []

        cfg = self.config_store.load()
        results: list[str] = []

        if self.dest_disk_only:
            results.append("Disk Only [OK]")

        if self.dest_obsidian:
            res = self._export_to_obsidian(docs, cfg)
            results.append(res)
            if res.startswith("[WARN]"):
                self._set_export_warning(res)
                return results

        if self.dest_cloud_backup:
            res = self._export_to_cloud_backup(docs, cfg)
            results.append(res)
            if res.startswith("[WARN]"):
                self._set_export_warning(res)
                return results

        if self.dest_local_rag:
            results.append(self._export_to_local_rag(docs, cfg))

        if self.dest_notebooklm:
            results.append(self._export_to_target_pipeline(docs, cfg, "NotebookLM"))

        if self.dest_anythingllm:
            results.append(self._export_to_target_pipeline(docs, cfg, "AnythingLLM"))

        self._record_ledger_links(docs, results)
        summary = f"[OK] Export completed: {', '.join(results)}"
        self._export_feedback_text.value = summary
        self._export_feedback_text.color = ft.Colors.GREEN_700
        self._set_status(summary)
        self.update_page()
        return results

    def _record_ledger_links(self, docs: list[SourceDocument], results: list[str]) -> None:
        if not any("[OK]" in r for r in results):
            return
        ledger_svc = SyncLedgerService(self.state.state_dir)
        dest_name = (
            next(iter(sorted(self.selected_export_notebooks)), "")
            or self.wizard_state.library_folder
            or "source_library"
        )
        dest_slug = sanitize_notebook_slug(dest_name)
        target_types: list[str] = []
        if self.dest_notebooklm and any(
            r.startswith("NotebookLM") and "[OK]" in r for r in results
        ):
            target_types.append("notebooklm")
        if self.dest_anythingllm and any(
            r.startswith("AnythingLLM") and "[OK]" in r for r in results
        ):
            target_types.append("anythingllm")
        if not target_types:
            target_types.append("local_library")

        for target_type in target_types:
            entries = [
                SyncLedgerEntry(
                    source_id=doc.id or doc.source_id,
                    part_index=0,
                    title=doc.title,
                    content_hash=(
                        doc.content_hash.hash_value
                        if doc.content_hash
                        else ContentHash.from_payload(doc.content).hash_value
                    ),
                    logical_hash=ContentHash.from_logical_payload(doc.content).hash_value,
                    target_type=target_type,
                    notebook_slug=dest_slug,
                    target_destination_id=dest_slug,
                    target_destination_name=dest_name,
                    sync_direction="push",
                )
                for doc in docs
            ]
            if entries:
                with contextlib.suppress(Exception):
                    ledger_svc.commit_export_mapping(
                        notebook_slug=dest_slug,
                        target_type=target_type,
                        entries=entries,
                    )

    def _on_execute_export_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.execute_export()

    def register_schedule(self, frequency: str | None = None) -> Any:  # noqa: ANN401
        """Register OS background sync schedule and update watchlist repository."""
        freq = (frequency or self.schedule_frequency or "daily").strip().lower()
        target_name = self.state.active_notebook or self.wizard_state.library_folder or "default"
        target_slug = sanitize_notebook_slug(target_name)
        adapter = OSSchedulerAdapter()
        try:
            status = adapter.install_schedule(frequency=freq, notebook=target_name)
            seconds_map = {"hourly": 3600, "daily": 86400, "weekly": 604800}
            self.state.register_watchlist_entry(
                target_uri=f"notebook://{target_slug}",
                title=target_name,
                interval_seconds=seconds_map.get(freq, 86400),
                notebook_name=target_name,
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

    def _on_register_schedule_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.schedule_frequency = str(self._schedule_freq_dd.value or "daily")
        self.register_schedule(self.schedule_frequency)

    # --- Sub-panel Builders (Screen 1) ---

    def _build_files_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._file_path_field,
                        ft.OutlinedButton(
                            "Browse...",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._pick_directory(
                                self._file_path_field, "Select Directory to Scan"
                            ),
                        ),
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._onedrive_placeholder_banner,
                self._file_scan_status,
            ],
            spacing=SPACING_S,
        )

    def _build_web_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._web_url_field,
                        self._crawl_depth_field,
                        self._crawl_max_pages_field,
                        ft.FilledButton(
                            "Crawl & Ingest",
                            icon=ft.Icons.TRAVEL_EXPLORE,
                            on_click=self._on_crawl_web_clicked,
                        ),
                        self._crawl_cancel_btn,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._crawl_progress_bar,
                self._crawl_status,
            ],
            spacing=SPACING_S,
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
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._bookmark_status,
                self._bookmark_checklist_container,
            ],
            spacing=SPACING_S,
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
                        ft.OutlinedButton(
                            "Browse Cloud Drives",
                            icon=ft.Icons.CLOUD_CIRCLE,
                            on_click=self._on_open_cloud_browser_clicked,
                        ),
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
            ],
            spacing=SPACING_S,
        )

    def _build_media_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._media_url_field,
                        self._media_max_items_field,
                        ft.FilledButton(
                            "Extract Transcript",
                            icon=ft.Icons.PODCASTS,
                            on_click=self._on_extract_media_clicked,
                        ),
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                ft.Row(
                    controls=[
                        self._media_search_field,
                        ft.OutlinedButton(
                            "Search Media",
                            icon=ft.Icons.SEARCH,
                            on_click=self._on_search_media_clicked,
                        ),
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._media_search_results_container,
            ],
            spacing=SPACING_S,
        )

    def _build_imap_panel(self) -> ft.Control:
        return ft.Column(
            controls=[
                ft.Text(
                    "IMAP Email Configuration",
                    weight=ft.FontWeight.BOLD,
                    size=13,
                ),
                ft.Row(
                    controls=[
                        self._imap_host_field,
                        self._imap_port_field,
                        self._imap_user_field,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                ft.Row(
                    controls=[
                        self._imap_pass_field,
                        self._imap_folder_field,
                        self._imap_subject_field,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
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
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
            ],
            spacing=SPACING_S,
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
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._discover_preview_container,
            ],
            spacing=SPACING_S,
        )

    def _build_existing_notebooks_panel(self) -> ft.Control:
        self._update_existing_notebooks_options()
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._existing_notebooks_dd,
                        ft.FilledButton(
                            "Import Sources from Folder",
                            icon=ft.Icons.FILE_DOWNLOAD,
                            on_click=self._on_import_existing_notebook_clicked,
                        ),
                        ft.OutlinedButton(
                            "Pull from Connected Apps",
                            icon=ft.Icons.CLOUD_DOWNLOAD,
                            on_click=self._on_open_connected_pull_modal,
                        ),
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
            ],
            spacing=SPACING_S,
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
                padding=SPACING_S,
            )
            return

        folders: dict[str, list[BookmarkSelectionItem]] = {}
        for item in self._bookmark_items:
            folders.setdefault(item.folder, []).append(item)

        selected_count = len([i for i in self._bookmark_items if i.selected])
        total_count = len(self._bookmark_items)

        controls: list[ft.Control] = [
            ft.Text(
                f"Loaded: {total_count} bookmarks ({selected_count} selected) "
                f"across {len(folders)} folders",
                weight=ft.FontWeight.BOLD,
                size=13,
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
                spacing=SPACING_S,
                wrap=True,
            ),
        ]

        for folder_name, items in folders.items():
            all_folder_selected = all(it.selected for it in items)
            folder_chk = ft.Checkbox(
                label=f"Folder: {folder_name} ({len(items)} items)",
                value=all_folder_selected,
                on_change=lambda _e, fname=folder_name: self.toggle_folder(fname),
            )
            item_rows = [
                ft.Container(
                    content=ft.Checkbox(
                        label=f"{it.title} -> {it.url}",
                        value=it.selected,
                        on_change=lambda _e, iid=it.id: self.toggle_bookmark(iid),
                    ),
                    padding=ft.Padding(20, 0, 0, 0),
                )
                for it in items
            ]
            controls.append(
                ft.Container(
                    content=ft.Column(controls=[folder_chk, *item_rows], spacing=2),
                    padding=SPACING_S,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=4,
                )
            )

        self._bookmark_checklist_container.content = ft.Column(controls=controls, spacing=SPACING_S)

    def _refresh_jit_panels(self) -> None:
        self._obsidian_jit_container.visible = self.dest_obsidian
        self._obsidian_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Obsidian Vault Configuration", weight=ft.FontWeight.BOLD, size=13),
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
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                    ),
                ],
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._anythingllm_jit_container.visible = self.dest_anythingllm
        self._anythingllm_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("AnythingLLM Configuration", weight=ft.FontWeight.BOLD, size=13),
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
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                    ),
                ],
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._local_rag_jit_container.visible = self.dest_local_rag
        self._local_rag_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Local RAG Configuration", weight=ft.FontWeight.BOLD, size=13),
                    self._local_rag_collection_field,
                ],
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._cloud_jit_container.visible = self.dest_cloud_backup
        self._cloud_jit_container.content = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Cloud Storage Backup", weight=ft.FontWeight.BOLD, size=13),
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
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                    ),
                ],
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

        self._notebooklm_note_container.visible = self.dest_notebooklm
        auth_mgr = AuthSessionManager(config_store=self.config_store)
        auth_status = auth_mgr.get_status("notebooklm")
        is_connected = auth_status.status == "connected" and not self.state.auth_required
        auth_note = (
            "[OK] NotebookLM session ready."
            if is_connected
            else "[WARN] Sign in to Google NotebookLM before pushing."
        )
        nlm_controls: list[ft.Control] = [
            ft.Text(
                auth_note,
                size=12,
                color=ft.Colors.GREEN_700 if is_connected else ft.Colors.AMBER_900,
            ),
        ]
        if not is_connected:
            nlm_controls.append(
                build_inline_signin_card(
                    "notebooklm",
                    on_success=self._on_notebooklm_jit_signin_success,
                    auth_manager=auth_mgr,
                    coordinator=self.coordinator,
                    page=self.page,
                )
            )
        bundle_count = len(self.wizard_state.compacted_bundles)
        if bundle_count > _NOTEBOOKLM_SOURCE_LIMIT:
            nlm_controls.append(
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Icon(
                                        ft.Icons.WARNING_AMBER_ROUNDED,
                                        color=ft.Colors.AMBER_900,
                                        size=18,
                                    ),
                                    ft.Text(
                                        f"NotebookLM 50-Source Limit Warning: {bundle_count} "
                                        "bundles exceed the 50-source limit per notebook.",
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=ft.Colors.AMBER_900,
                                    ),
                                ],
                                spacing=SPACING_S,
                                wrap=True,
                            ),
                            self._nlm_over_50_confirm_chk,
                        ],
                        spacing=SPACING_XS,
                    ),
                    bgcolor=ft.Colors.AMBER_50,
                    border=ft.Border.all(1, ft.Colors.AMBER_300),
                    border_radius=6,
                    padding=8,
                )
            )
        nlm_controls.extend(
            [
                ft.Text("Select Target Notebook(s):", size=13, weight=ft.FontWeight.W_500),
                self._export_notebooks_checklist,
                ft.Row(
                    controls=[
                        self._inline_create_name_field,
                        self._inline_create_btn,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._inline_create_error_text,
            ]
        )
        self._notebooklm_note_container.content = ft.Container(
            content=ft.Column(
                controls=nlm_controls,
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
        )

    def _on_notebooklm_jit_signin_success(self) -> None:
        self.state.auth_required = False
        self._refresh_jit_panels()
        self.update_page()

    # --- 3 Wizard Screen Builders ---

    def _build_screen1(self) -> ft.Control:
        self._rebuild_source_chips()
        self._rebuild_stacked_source_panels()
        self._update_candidate_list()

        scroll_body = ft.Column(
            controls=[
                ft.Text("Select Source Types", weight=ft.FontWeight.BOLD, size=15),
                self._source_chips_row,
                ft.Divider(height=1),
                self._stacked_panels_column,
                ft.Divider(height=1),
                self._candidate_container,
            ],
            spacing=SPACING_M,
            scroll=ft.ScrollMode.ALWAYS,
            expand=True,
        )

        sticky_footer = ft.Container(
            content=ft.Row(
                controls=[
                    self._footer_staged_text,
                    ft.Row(
                        controls=[
                            self._review_staged_btn,
                            self._next_to_step2_btn,
                        ],
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
            ),
            padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

        self._screen1_container.visible = True
        self._screen1_container.content = ft.Column(
            controls=[scroll_body, sticky_footer],
            spacing=SPACING_S,
            expand=True,
        )
        return self._screen1_container

    def _build_screen2(self) -> ft.Control:
        self._next_to_step3_btn.disabled = not self.can_proceed_from_step2()

        info_fn = getattr(self.app, "build_help_info_icon", None)
        step2_title_row: list[ft.Control] = [
            ft.Text(
                "Cleaning & Bundle Options",
                weight=ft.FontWeight.BOLD,
                size=15,
            )
        ]
        if callable(info_fn):
            step2_title_row.append(
                info_fn(
                    "step-2-clean-compact-inspect",
                    tooltip="Learn about Step 2 cleaning and bundles",
                )
            )

        scroll_body = ft.Column(
            controls=[
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=step2_title_row,
                                    spacing=SPACING_XS,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Row(
                                    controls=[
                                        self._dedup_chk,
                                        self._boilerplate_chk,
                                    ],
                                    spacing=SPACING_M,
                                    wrap=True,
                                ),
                                ft.Row(
                                    controls=[
                                        self._max_words_field,
                                    ],
                                    spacing=SPACING_M,
                                    wrap=True,
                                ),
                                ft.Row(
                                    controls=[
                                        self._build_verify_btn,
                                        self._inspect_bundles_btn,
                                    ],
                                    spacing=SPACING_S,
                                    wrap=True,
                                ),
                                self._step2_progress,
                                self._verification_status_text,
                                self._step2_bundle_limit_advisory,
                                self._verification_metrics_tile,
                                self._process_feedback_text,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=SPACING_M,
                    )
                ),
                self._inspector_container,
            ],
            spacing=SPACING_M,
            scroll=ft.ScrollMode.ALWAYS,
            expand=True,
        )

        sticky_footer = ft.Container(
            content=ft.Row(
                controls=[
                    self._back_to_step1_btn,
                    self._next_to_step3_btn,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
            ),
            padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

        self._screen2_container.visible = True
        self._screen2_container.content = ft.Column(
            controls=[scroll_body, sticky_footer],
            spacing=SPACING_S,
            expand=True,
        )
        return self._screen2_container

    def _build_screen3(self) -> ft.Control:
        scroll_body = ft.Column(
            controls=[
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "Source Library Destination Folder",
                                    weight=ft.FontWeight.BOLD,
                                    size=15,
                                ),
                                ft.Row(
                                    controls=[
                                        self._library_folder_dd,
                                        self._library_folder_field,
                                    ],
                                    spacing=SPACING_S,
                                    wrap=True,
                                ),
                                self._library_folder_error,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=SPACING_M,
                    )
                ),
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.Text(
                                            "Destination Targets",
                                            weight=ft.FontWeight.BOLD,
                                            size=15,
                                        ),
                                        self._ingestion_mode_dropdown,
                                    ],
                                    spacing=SPACING_M,
                                    wrap=True,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Row(
                                    controls=[
                                        self._dest_disk_chk,
                                        self._dest_notebooklm_chk,
                                        self._dest_obsidian_chk,
                                        self._dest_anythingllm_chk,
                                        self._dest_local_rag_chk,
                                        self._dest_cloud_chk,
                                    ],
                                    spacing=SPACING_M,
                                    wrap=True,
                                ),
                                self._obsidian_jit_container,
                                self._anythingllm_jit_container,
                                self._local_rag_jit_container,
                                self._cloud_jit_container,
                                self._notebooklm_note_container,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=SPACING_M,
                    )
                ),
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.Text(
                                            "Pre-Update Metadata Audit",
                                            weight=ft.FontWeight.BOLD,
                                            size=15,
                                        ),
                                        ft.OutlinedButton(
                                            "Re-run Audit",
                                            icon=ft.Icons.FACT_CHECK,
                                            on_click=lambda _e: self.run_metadata_audit(),
                                        ),
                                        self._review_audit_modal_btn,
                                        self._auto_fix_audit_btn,
                                    ],
                                    spacing=SPACING_S,
                                    wrap=True,
                                ),
                                self._audit_summary_text,
                                self._audit_issues_column,
                                self._step3_progress,
                                self._export_feedback_text,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=SPACING_M,
                    )
                ),
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "Auto-Update Background Schedule",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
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
                                    spacing=SPACING_S,
                                    wrap=True,
                                ),
                                self._schedule_feedback_text,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=SPACING_M,
                    )
                ),
            ],
            spacing=SPACING_M,
            scroll=ft.ScrollMode.ALWAYS,
            expand=True,
        )

        sticky_footer = ft.Container(
            content=ft.Row(
                controls=[
                    self._back_to_step2_btn,
                    self._sync_to_targets_btn,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
            ),
            padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

        self._screen3_container.visible = True
        self._screen3_container.content = ft.Column(
            controls=[scroll_body, sticky_footer],
            spacing=SPACING_S,
            expand=True,
        )
        return self._screen3_container

    def build(self) -> ft.Control:
        """Build the 3-screen Add & Sync Sources wizard control tree."""
        header_section = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.UPLOAD_FILE, size=24, color=ft.Colors.PRIMARY),
                        ft.Text("Add & Sync Sources", size=20, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=SPACING_S,
                ),
                self._step_indicator_text,
                self._helper_text,
            ],
            spacing=SPACING_XS,
        )

        step = self.wizard_state.current_step
        if step == _STEP_MAX - 1:
            self._step_indicator_text.value = "Step 2 of 3: Clean, Compact & Inspect"
            self._helper_text.value = (
                "Clean text, build lossless bundles, and inspect content before syncing."
            )
            self._active_screen_host.content = self._build_screen2()
        elif step == _STEP_MAX:
            self._step_indicator_text.value = "Step 3 of 3: Choose Destinations & Sync"
            self._helper_text.value = "Choose a library folder and targets, run audit, then sync."
            self._refresh_library_folders()
            self._refresh_jit_panels()
            self._active_screen_host.content = self._build_screen3()
        else:
            self._step_indicator_text.value = "Step 1 of 3: Choose Sources"
            self._helper_text.value = (
                "Pick one or more source types below, then stage items for compaction."
            )
            self._active_screen_host.content = self._build_screen1()

        self._root_control = ft.Container(
            content=ft.Column(
                controls=[
                    header_section,
                    ft.Divider(height=1),
                    self._error_card_container,
                    self._active_screen_host,
                ],
                spacing=SPACING_S,
                expand=True,
            ),
            padding=SPACING_M,
            expand=True,
        )
        self._built_control = self._root_control
        return self._root_control


def build_add_sync_wizard_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Build and return the Flet UI control tree for Add & Sync Sources."""
    return AddSyncWizardView(app).build()
