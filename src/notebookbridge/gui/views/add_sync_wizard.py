"""3-Screen Add & Sync Sources Wizard view (Capability 38, Feature 38.1)."""

from __future__ import annotations

import contextlib
import hashlib
import inspect
import logging
import math
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal, cast

import flet as ft

from notebookbridge.adapters.cloud_storage import CloudDriveBrowserService
from notebookbridge.adapters.imap_adapter import IMAPEmailAdapter, IMAPProvider
from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter
from notebookbridge.domain.exceptions import InterfaceDriftError, StateError, ValidationError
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
from notebookbridge.gui.components.bundle_inspector import (
    BundleFileEntry,
    BundleInspector,
    BundleSummary,
    sanitize_plain_english,
    strip_bundle_framing,
)
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.constants import SUPPORTED_EXTENSIONS
from notebookbridge.gui.pipeline import PipelineCoordinator, build_target_provider
from notebookbridge.gui.state import (
    ClearStagedSnapshot,
    FriendlyErrorTranslator,
    GuiWorkspaceState,
    WizardState,
)
from notebookbridge.gui.targets import validate_destination_name
from notebookbridge.gui.theme import (
    SPACING_L,
    SPACING_M,
    SPACING_S,
    SPACING_XL,
    SPACING_XS,
    SemanticPalette,
    get_semantic_palette,
    resolve_is_dark,
    with_semantics,
)
from notebookbridge.gui.views.mixed_file_browser import MixedFilesystemBrowserDialog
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
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
    validate_library_folder_name,
)
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService
from notebookbridge.services.target_pull import PullConflictPolicy, TargetPullService
from notebookbridge.services.transcription_waterfall import MediaTranscriptionWaterfall
from notebookbridge.utils.cloud_placeholders import (
    SkippedFileEntry,
    format_skip_reason,
    hydrate_cloud_placeholder,
    is_cloud_only_placeholder,
    scan_local_folder,
)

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
_MAX_RECURSIVE_SCAN_DEPTH: Final[int] = 64
_COLLAPSE_GROUP_THRESHOLD: Final[int] = 20
_NOTEBOOKLM_SOURCE_LIMIT: Final[int] = 50
_INLINE_PREVIEW_LIMIT: Final[int] = 4000
_MAX_TCP_PORT: Final[int] = 65535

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


@dataclass
class LibraryResyncState:
    """Isolated state for Browse Local Library re-sync mode (Feature 46.2)."""

    original_start: str | None = None
    original_end: str | None = None
    processed_start: str | None = None
    processed_end: str | None = None
    location_prefix: str = ""
    origins: set[str] = field(default_factory=set)
    content_types: set[str] = field(default_factory=set)
    selected_bundle_ids: set[str] = field(default_factory=set)
    selected_targets: set[str] = field(default_factory=set)
    auth_recovery_required: bool = False
    pending_resync_resume: bool = False
    status_message: str = ""


_RESYNC_ORIGIN_CHIPS: Final[list[tuple[str, str]]] = [
    ("Local Folder", "local_folder"),
    ("Web", "web"),
    ("Email", "email"),
    ("Cloud Drive", "cloud_drive"),
    ("Media", "media"),
]

_RESYNC_CONTENT_TYPE_CHIPS: Final[list[tuple[str, str]]] = [
    ("PDF", "pdf"),
    ("Markdown", "markdown"),
    ("Office docs", "office"),
    ("Web/HTML", "web_html"),
    ("Audio/Transcripts", "audio_transcript"),
    ("Mixed Bundle", "mixed_bundle"),
]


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
        self._export_alert_container = ft.Container(visible=False)
        self._pending_nlm_auth_retry: bool = False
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
        self._init_cap46_controls()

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

    def _safe_load_config(self) -> AppConfig:
        """Load AppConfig or fall back to defaults if config.json is unreadable."""
        try:
            return self.config_store.load()
        except (StateError, OSError) as exc:
            logger.warning("Failed loading config.json during wizard init: %s", exc)
            return AppConfig()

    def _input_width(
        self, desktop: int = _DESKTOP_INPUT_WIDTH, mobile: int = _MOBILE_INPUT_WIDTH
    ) -> int:
        ff = str(getattr(self.app, "form_factor", "DESKTOP")).upper()
        return mobile if ff == "MOBILE" else desktop

    # --- Control Initialization ---

    def _init_source_controls(self) -> None:  # noqa: PLR0915
        w = self._input_width()
        self._file_path_field = ft.TextField(
            label="Directory or File Path to Ingest",
            hint_text="e.g. /home/user/documents or C:\\docs",
            width=w,
            on_submit=self._on_scan_files_clicked,
        )
        self._file_scan_progress_bar = ft.ProgressBar(value=0.0, visible=False)
        self._file_scan_status = ft.Text(
            "Select a folder or press Enter to scan.", size=12, color=ft.Colors.ON_SURFACE_VARIANT
        )
        self._skipped_placeholders: list[Path] = []
        self._is_hydrating_placeholders: bool = False
        self._skipped_files_tile = ft.ExpansionTile(
            title=ft.Text("Skipped files (0)", weight=ft.FontWeight.W_600),
            subtitle=ft.Text("Cloud-only or legacy files needing attention.", size=12),
            expanded=False,
            visible=False,
            controls=[],
        )
        self._onedrive_placeholder_banner = ft.Container(
            content=self._skipped_files_tile,
            visible=False,
        )
        self._is_crawling: bool = False
        self._is_extracting_media: bool = False
        self._is_discovering: bool = False
        self._is_building_bundles: bool = False
        self._auto_fixed_count: int = 0
        self._preview_raw_pdf_checkbox: ft.Checkbox | None = None
        self._last_pull_and_stage_fn: Any = None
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
            value=self._safe_load_config().primary_email,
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
        self._candidate_list_container = ft.Container()
        self._review_dialog_container: ft.Container | None = None
        self._review_dialog_list_container: ft.Container | None = None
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
        palette = self._palette()
        self._step2_bundle_limit_text = ft.Text(
            "",
            size=12,
            color=palette.warning,
        )
        self._step2_bundle_limit_advisory = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=palette.warning, size=18),
                    self._step2_bundle_limit_text,
                ],
                spacing=SPACING_S,
                wrap=True,
            ),
            bgcolor=palette.warning_bg,
            border=ft.Border.all(1, palette.warning),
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
            disabled=True,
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
        _ingestion_mode_tooltip = (
            "Full Sync: Re-uploads every staged bundle (use for a clean overwrite or first sync). "
            "Incremental: Skips sources whose SHA-256 hash is unchanged in the ledger (faster "
            "repeat updates). "
            "Dry Run Only: Previews bundle counts and target plan without uploading or changing "
            "the sync ledger."
        )
        self._ingestion_mode_dropdown = ft.Dropdown(
            label="Ingestion Mode",
            value=self.sync_mode,
            tooltip=_ingestion_mode_tooltip,
            options=[
                ft.dropdown.Option("FULL_SYNC", "Full Sync"),
                ft.dropdown.Option("INCREMENTAL", "Incremental"),
                ft.dropdown.Option("DRY_RUN", "Dry Run Only"),
            ],
            width=w,
            on_select=self._on_ingestion_mode_changed,
        )
        self._ingestion_mode_helper_text = ft.Text(
            self._describe_ingestion_mode(self.sync_mode),
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._nlm_over_50_confirm_chk = ft.Checkbox(
            label="Confirm pushing >50 bundles to Google NotebookLM (50-source limit per notebook)",
            value=False,
        )

        loaded_cfg = self._safe_load_config()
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
            label="AnythingLLM API Key (session-only)",
            value=self.state.target_api_key,
            password=True,
            can_reveal_password=True,
            helper="Stored in memory for this session only (not written to config.json).",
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
        palette_audit = self._palette()
        self._audit_blocking_text = ft.Text(
            "",
            size=13,
            color=palette_audit.error,
        )
        self._audit_blocking_banner = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.ERROR_OUTLINE, color=palette_audit.error, size=18),
                    ft.Column(
                        controls=[
                            ft.Text(
                                "Cannot Sync — Metadata Issue",
                                weight=ft.FontWeight.BOLD,
                                size=13,
                                color=palette_audit.error,
                            ),
                            self._audit_blocking_text,
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    self._auto_fix_audit_btn,
                ],
                spacing=SPACING_S,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=palette_audit.error_bg,
            border=ft.Border.all(1, palette_audit.error),
            border_radius=8,
            padding=SPACING_M,
            visible=False,
        )
        self._audit_expansion_tile = ft.ExpansionTile(
            title=ft.Text("Metadata Diagnostics", weight=ft.FontWeight.BOLD, size=15),
            subtitle=self._audit_summary_text,
            expanded=False,
            visible=False,
            maintain_state=True,
            expanded_cross_axis_alignment=ft.CrossAxisAlignment.START,
            tile_padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_XS),
            controls_padding=ft.Padding.only(
                left=SPACING_M, right=SPACING_M, bottom=SPACING_M, top=0
            ),
            controls=[
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Re-run Audit",
                            icon=ft.Icons.FACT_CHECK,
                            on_click=lambda _e: self.run_metadata_audit(),
                        ),
                        self._review_audit_modal_btn,
                    ],
                    spacing=SPACING_S,
                    wrap=True,
                ),
                self._audit_issues_column,
            ],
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
        self._inspect_bundles_btn.disabled = True
        self._next_to_step3_btn.disabled = True
        self._refresh_diff_view()
        self._apply_mounted_update(self._inspect_bundles_btn)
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
                "Lossless verification must pass before choosing destinations.",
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
            self._inspect_bundles_btn.disabled = not bool(self.wizard_state.compacted_bundles)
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
            with contextlib.suppress(Exception):
                sync_fn()
            return
        page = getattr(self.app, "_page", None)
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def _set_status(
        self,
        message: str,
        *,
        is_error: bool = False,
        progress: float = 0.0,
        severity: str | None = None,
    ) -> None:
        self.status_message = message
        resolved_severity = severity or ("warning" if is_error else "info")
        if is_error or resolved_severity in ("warning", "error"):
            logger.warning("AddSyncWizardView status error: %s", message)

        set_bar_fn = getattr(self.app, "set_status_bar", None)
        if callable(set_bar_fn):
            with contextlib.suppress(Exception):
                set_bar_fn(message, progress=progress, severity=resolved_severity)
        elif hasattr(self.app, "_stage_status_label"):
            self.app._stage_status_label = message  # noqa: SLF001
            if hasattr(self.app, "_job_progress"):
                self.app._job_progress = progress  # noqa: SLF001

        self.update_page()

    def _palette(self) -> SemanticPalette:
        return get_semantic_palette(resolve_is_dark(self.page))

    def _dismiss_error_card(self, _e: Any = None) -> None:  # noqa: ANN401
        self._error_card_container.visible = False
        self._error_card_container.content = None
        self.state.last_error = None
        if hasattr(self.app, "_clear_error_banner"):
            with contextlib.suppress(Exception):
                self.app._clear_error_banner()  # noqa: SLF001
        self.update_page()

    def _build_error_card(self, exc: BaseException, report: Any) -> ft.Card:  # noqa: ANN401
        palette = self._palette()
        card_controls: list[ft.Control] = [
            ft.Row(
                controls=[
                    ft.Icon(ft.Icons.ERROR_OUTLINE, color=palette.error, size=18),
                    ft.Text(
                        report.title,
                        weight=ft.FontWeight.BOLD,
                        size=13,
                        color=palette.error,
                        expand=True,
                    ),
                ],
                spacing=SPACING_S,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Text(report.user_guidance, size=12),
        ]
        detail_text = str(exc).strip()
        if detail_text:
            card_controls.append(
                ft.ExpansionTile(
                    title=ft.Semantics(
                        label="Technical Details",
                        button=True,
                        container=True,
                        content=ft.Container(
                            content=ft.Text("Technical Details", size=12),
                            height=28,
                            alignment=ft.Alignment.CENTER_LEFT,
                        ),
                    ),
                    dense=True,
                    min_tile_height=32,
                    tile_padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=0),
                    controls_padding=ft.Padding.only(top=SPACING_XS),
                    controls=[
                        ft.Container(
                            content=ft.Text(
                                detail_text,
                                size=11,
                                font_family="monospace",
                                color=palette.on_surface,
                            ),
                            padding=SPACING_S,
                            bgcolor=palette.surface_container,
                            border_radius=4,
                        )
                    ],
                )
            )

        def _on_report_error(_e: Any = None) -> None:  # noqa: ANN401
            if hasattr(self.app, "open_bug_report_modal_for_error"):
                with contextlib.suppress(Exception):
                    self.app.open_bug_report_modal_for_error(
                        exc=exc,
                        view_name=getattr(self.app, "_active_view", "add_sync_wizard"),
                    )

        action_btns: list[ft.Control] = [
            ft.FilledButton(
                "Create GitHub Issue",
                icon=ft.Icons.BUG_REPORT,
                on_click=_on_report_error,
            ),
            ft.TextButton(
                "Dismiss",
                icon=ft.Icons.CLOSE,
                on_click=self._dismiss_error_card,
            ),
        ]
        card_controls.append(ft.Row(controls=action_btns, spacing=SPACING_S, wrap=True))
        card_col = ft.Column(controls=card_controls, spacing=SPACING_XS)
        return ft.Card(
            margin=0,
            content=ft.Container(
                content=card_col,
                padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S),
            ),
        )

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
        warning_str = f"{report.title}: {report.user_guidance}"
        if feedback is not None:
            feedback.value = warning_str
            feedback.color = self._palette().error
        self._set_status(report.title, is_error=True)

        self._error_card_container.content = self._build_error_card(exc, report)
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
        if len(preview) > _INLINE_PREVIEW_LIMIT:
            self._candidate_preview_text.value = (
                f"{preview[:_INLINE_PREVIEW_LIMIT]}\n\n"
                "... [Preview truncated — open full preview to read all.]"
            )
        else:
            self._candidate_preview_text.value = preview
        self._apply_mounted_update(self._candidate_preview_title)
        self._apply_mounted_update(self._candidate_preview_text)
        self._apply_mounted_update(self._candidate_preview_container)

    def _on_toggle_raw_pdf_passthrough(self, cand: dict[str, Any], e: Any) -> None:  # noqa: ANN401
        val = bool(getattr(getattr(e, "control", e), "value", False))
        cand["raw_pdf_passthrough"] = val
        cand["_raw_pdf_user_override"] = True
        self.invalidate_compaction()
        self.update_page()

    @staticmethod
    def _collapse_scanned_pdf_warnings(warnings: list[str]) -> list[str]:
        """Collapse repeated per-page scanned-PDF OCR warnings into one range summary."""
        page_re = re.compile(r"\bpage\s+(\d+)\b.*?(?:scanned|ocr)", re.IGNORECASE)
        scanned_pages: list[int] = []
        other_warnings: list[str] = []
        for warn in warnings:
            match = page_re.search(warn)
            if match:
                scanned_pages.append(int(match.group(1)))
            else:
                other_warnings.append(warn)
        if not scanned_pages:
            return other_warnings
        unique_pages = sorted(set(scanned_pages))
        ranges: list[str] = []
        start = end = unique_pages[0]
        for page_num in unique_pages[1:]:
            if page_num == end + 1:
                end = page_num
            else:
                ranges.append(f"{start}-{end}" if start != end else str(start))
                start = end = page_num
        ranges.append(f"{start}-{end}" if start != end else str(start))
        if len(unique_pages) == 1:
            summary = (
                f"Page {unique_pages[0]} appears to be scanned and OCR isn't installed "
                "-- you can still sync it as a raw PDF."
            )
        else:
            summary = (
                f"Pages {', '.join(ranges)} appear to be scanned and OCR isn't installed "
                "-- you can still sync it as a raw PDF."
            )
        return [summary, *other_warnings]

    def open_source_preview_dialog(self, cand: dict[str, Any]) -> ft.AlertDialog:
        """Open full scrollable Source Preview AlertDialog sized via Container(width=880)."""
        palette = self._palette()
        title = str(cand.get("title") or cand.get("path_or_url") or "Source Preview")
        full_text = str(
            cand.get("content") or cand.get("content_preview") or "No preview content available."
        )
        word_count = len(full_text.split())
        char_count = len(full_text)
        is_pdf = str(cand.get("file_type") or "").lower() == "pdf" or str(
            cand.get("path_or_url") or ""
        ).lower().endswith(".pdf")
        is_low_yield = bool(cand.get("low_yield_pdf"))

        if (
            is_pdf
            and is_low_yield
            and self.dest_notebooklm
            and not cand.get("_raw_pdf_user_override")
            and cand.get("raw_pdf_passthrough") is None
        ):
            cand["raw_pdf_passthrough"] = True

        raw_pdf_chk = ft.Checkbox(
            label="Upload original PDF directly",
            value=bool(cand.get("raw_pdf_passthrough", False)),
            disabled=not is_pdf,
            semantics_label="Upload original PDF directly",
            tooltip="Send the original PDF file directly instead of extracted text",
            on_change=lambda e, c=cand: self._on_toggle_raw_pdf_passthrough(c, e),
        )
        self._preview_raw_pdf_checkbox = raw_pdf_chk

        stats_parts = [f"{word_count} words", f"{char_count} characters"]
        page_count = cand.get("page_count")
        if page_count:
            stats_parts.append(f"{page_count} pages")
        transcription_tier = str(cand.get("transcription_tier") or "").strip()
        if transcription_tier:
            stats_parts.append(f"Tier: {transcription_tier}")
        raw_warnings = cand.get("fidelity_warnings") or ()
        raw_warning_list = (
            [str(w).strip() for w in raw_warnings if str(w).strip()]
            if isinstance(raw_warnings, list | tuple)
            else ([str(raw_warnings).strip()] if str(raw_warnings).strip() else [])
        )
        fidelity_warnings = self._collapse_scanned_pdf_warnings(raw_warning_list)

        body_controls: list[ft.Control] = [
            ft.Text(
                " | ".join(stats_parts),
                size=12,
                color=palette.on_surface_variant,
            ),
        ]
        if is_pdf:
            body_controls.append(
                ft.Container(
                    content=raw_pdf_chk,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=6,
                    padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=SPACING_XS),
                )
            )
        if fidelity_warnings:
            body_controls.append(
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(
                                f"Fidelity warning: {warn}",
                                size=12,
                                color=palette.warning,
                            )
                            for warn in fidelity_warnings
                        ],
                        spacing=SPACING_XS,
                    ),
                    bgcolor=palette.warning_bg,
                    border=ft.Border.all(1, palette.warning),
                    border_radius=6,
                    padding=SPACING_S,
                )
            )
        if is_low_yield:
            body_controls.append(
                ft.Container(
                    content=ft.Text(
                        "This PDF has very little selectable text (it may be scanned or "
                        "image-based). Enable 'Upload original PDF directly' above to preserve "
                        "full visual layout.",
                        size=12,
                        color=palette.warning,
                    ),
                    bgcolor=palette.warning_bg,
                    border=ft.Border.all(1, palette.warning),
                    border_radius=6,
                    padding=SPACING_S,
                )
            )

        body_controls.append(ft.Divider(height=1))
        body_controls.append(ft.Text(full_text, size=13, selectable=True))

        dlg_ref: list[ft.AlertDialog] = []

        def _close(_e: Any = None) -> None:  # noqa: ANN401
            if dlg_ref:
                self._close_dialog(dlg_ref[0])

        dlg = ft.AlertDialog(
            title=ft.Text(f"Source Preview: {title}", weight=ft.FontWeight.BOLD),
            semantics_label="Source Preview",
            content=ft.Container(
                width=880,
                content=ft.Column(
                    controls=body_controls,
                    spacing=SPACING_S,
                    scroll=ft.ScrollMode.ALWAYS,
                    height=440,
                ),
            ),
            actions=[
                ft.TextButton("Close", on_click=_close),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        dlg_ref.append(dlg)
        self._open_dialog(dlg)
        return dlg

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

    def _build_candidate_tree_view(
        self,
        filter_query: str,
        *,
        include_remove: bool = False,
        list_height: int = 360,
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

        if not grouped:
            return ft.Container(
                content=ft.Text(
                    "No matching staged sources.",
                    italic=True,
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                padding=SPACING_S,
            )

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
                full_label = f"[{ftype}] {title}" + (f" ({url})" if url and url != title else "")

                chk = ft.Checkbox(
                    value=is_sel,
                    semantics_label=full_label,
                    on_change=lambda e, index=idx: self._on_toggle_candidate(index, e),
                    tooltip=full_label,
                )
                label_txt = ft.Container(
                    content=ft.Text(
                        full_label,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        tooltip=full_label,
                        size=13,
                    ),
                    expand=True,
                    tooltip=full_label,
                )
                preview_btn = with_semantics(
                    f"Preview {title}",
                    ft.IconButton(
                        icon=ft.Icons.PREVIEW,
                        icon_size=16,
                        tooltip=f"Preview {title}",
                        on_click=lambda _e, c=cand: self.open_source_preview_dialog(c),
                    ),
                )
                row_controls: list[ft.Control] = [chk, label_txt, preview_btn]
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
                            spacing=SPACING_XS,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=ft.Padding(16, 0, 0, 0),
                    )
                )

        return ft.ListView(
            controls=items,
            height=list_height,
            spacing=2,
            scroll=ft.ScrollMode.ALWAYS,
        )

    def _build_candidate_header_row(self) -> ft.Row:
        candidates = self.state.candidate_sources
        selected_count = len([c for c in candidates if c.get("selected", True)])
        return ft.Row(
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

    def _build_candidate_list_content(
        self,
        filter_field: ft.TextField,
        filter_query: str,
        *,
        include_remove: bool = False,
    ) -> ft.Control:
        tree_view = self._build_candidate_tree_view(filter_query, include_remove=include_remove)
        col_controls: list[ft.Control] = [
            self._build_candidate_header_row(),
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
        tree_view = self._build_candidate_tree_view(
            self._candidate_filter_field.value or "",
            include_remove=False,
        )
        self._candidate_list_container.content = tree_view
        if self._candidate_container.content is None:
            self._candidate_container.content = ft.Column(
                controls=[
                    self._build_candidate_header_row(),
                    self._candidate_filter_field,
                    ft.Container(
                        content=self._candidate_list_container,
                        padding=SPACING_S,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        border_radius=4,
                    ),
                    self._candidate_preview_container,
                ],
                spacing=SPACING_S,
            )
        else:
            col = self._candidate_container.content
            if isinstance(col, ft.Column) and col.controls:
                col.controls[0] = self._build_candidate_header_row()
        self._apply_mounted_update(self._candidate_list_container)

    def _refresh_review_dialog_content(self) -> None:
        if self._review_dialog_list_container is None or self._review_dialog_filter_field is None:
            return
        self._review_dialog_list_container.content = self._build_candidate_tree_view(
            self._review_dialog_filter_query,
            include_remove=True,
            list_height=240,
        )
        self._apply_mounted_update(self._review_dialog_list_container)

    def _sync_candidate_controls(self) -> None:
        self._update_candidate_list()
        self._apply_mounted_update(self._candidate_container)
        self._refresh_review_dialog_content()

    def _build_candidate_dialog_content(self) -> ft.Control:
        """Build isolated controls for Review Staged keeping filter_field outside rebuilt list."""
        filter_field = ft.TextField(
            label="Filter staged sources",
            hint_text="Search staged by title or path...",
            value=self._review_dialog_filter_query,
            width=self._input_width(240, 200),
            on_change=self._on_review_dialog_filter_changed,
            on_submit=self._on_review_dialog_filter_changed,
        )
        self._review_dialog_filter_field = filter_field
        list_container = ft.Container(
            content=self._build_candidate_tree_view(
                self._review_dialog_filter_query,
                include_remove=True,
                list_height=240,
            ),
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=4,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        self._review_dialog_list_container = list_container
        dialog_container = ft.Container(
            content=ft.Column(
                controls=[
                    self._build_candidate_header_row(),
                    filter_field,
                    list_container,
                ],
                spacing=SPACING_S,
                tight=True,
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
            removed = self.state.candidate_sources.pop(index)
            removed_id = str(removed.get("id") or "")
            if removed_id:
                self.state.extracted_documents = [
                    d for d in self.state.extracted_documents if d.id != removed_id
                ]
            self.invalidate_compaction()
            self._sync_candidate_controls()
            self.update_page()

    def _close_review_staged_dialog(self) -> None:
        dlg = self._active_review_dialog
        self._active_review_dialog = None
        self._review_dialog_container = None
        self._review_dialog_list_container = None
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
        show_fn = getattr(self.app, "show_snackbar", None)
        if callable(show_fn):
            with contextlib.suppress(Exception):
                show_fn(
                    "Staged sources cleared",
                    action="Undo",
                    on_action=lambda _e: self.undo_clear_staged(),
                    duration=_BOOKMARK_SNACK_DURATION_MS,
                )
                return
        page = getattr(self.app, "_page", None)
        if page is None:
            return
        snack = ft.SnackBar(
            content=ft.Text("Staged sources cleared"),
            action="Undo",
            duration=_BOOKMARK_SNACK_DURATION_MS,
            on_action=lambda _e: self.undo_clear_staged(),
        )
        show_dialog = getattr(page, "show_dialog", None)
        if callable(show_dialog):
            with contextlib.suppress(Exception):
                show_dialog(snack)
            return
        if hasattr(page, "snack_bar"):
            page.snack_bar = snack
            snack.open = True
            with contextlib.suppress(Exception):
                page.update()

    def _on_clear_candidates_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        snapshot = ClearStagedSnapshot(
            candidate_sources=list(self.state.candidate_sources),
            extracted_documents=list(self.state.extracted_documents),
            consolidated_bundles=list(self.state.consolidated_bundles),
            notebook_slug=self.state.active_notebook_slug,
        )
        self.state.clear_staged_snapshot = snapshot
        self.app._clear_staged_snapshot = snapshot  # noqa: SLF001
        self.state.candidate_sources.clear()
        self.state.extracted_documents.clear()
        self.invalidate_compaction()
        self._sync_candidate_controls()
        self._set_status("Cleared staged candidate sources.")
        self._show_clear_undo_snack_bar()
        self.update_page()

    def undo_clear_staged(self) -> None:
        """Restore cleared staged sources from snapshot."""
        snapshot = getattr(self.state, "clear_staged_snapshot", None) or getattr(
            self.app, "_clear_staged_snapshot", None
        )
        if isinstance(snapshot, ClearStagedSnapshot):
            if snapshot.notebook_slug and snapshot.notebook_slug != self.state.active_notebook_slug:
                self._set_status("Cannot undo clear from another notebook.")
                return
            self.state.candidate_sources = list(snapshot.candidate_sources)
            self.state.extracted_documents = list(snapshot.extracted_documents)
            self.state.consolidated_bundles = list(snapshot.consolidated_bundles)
            self.state.clear_staged_snapshot = None
            self.app._clear_staged_snapshot = None  # noqa: SLF001
            self.invalidate_compaction()
            self._sync_candidate_controls()
            self._set_status("Restored staged sources.")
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

    def _scan_files_worker(
        self,
        path_str: str,
        *,
        include_subfolders: bool = False,
    ) -> int:
        target_path = Path(path_str).expanduser()
        if not target_path.exists():
            msg = f"Source path does not exist: {path_str}"
            raise ValidationError(msg)

        max_depth = _MAX_RECURSIVE_SCAN_DEPTH if include_subfolders else 1
        loader = getattr(self.app, "load_candidate_sources_from_path", None)
        if callable(loader):
            loader(str(target_path), update_ui=False, max_depth=max_depth)
            self._skipped_placeholders = list(getattr(self.app, "_skipped_placeholders", []))
            self._skipped_reasons = list(getattr(self.app, "_skipped_reasons", []))
            self.invalidate_compaction()
            return len(self.state.candidate_sources)

        if target_path.is_dir():
            scan_result = scan_local_folder(
                target_path,
                recursive=include_subfolders,
                extensions=set(SUPPORTED_EXTENSIONS),
            )
            self._skipped_placeholders = list(scan_result.skipped_placeholders)
            self._skipped_reasons = list(scan_result.skipped_reasons)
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
            if target_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                self._skipped_placeholders = [target_path]
                self._skipped_reasons = [
                    SkippedFileEntry(
                        path=target_path,
                        category="unsupported_extension",
                        reason=format_skip_reason(target_path, "unsupported_extension"),
                    )
                ]
                return 0
            self._skipped_placeholders = []
            self._skipped_reasons = []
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
        entries: list[SkippedFileEntry] = list(getattr(self, "_skipped_reasons", []))
        if not entries and self._skipped_placeholders:

            def _fallback_category(path: Path) -> str:
                if is_cloud_only_placeholder(path):
                    return "cloud_placeholder"
                if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    return "unsupported_extension"
                return "unreadable"

            entries = [
                SkippedFileEntry(
                    path=p,
                    category=(category := _fallback_category(p)),
                    reason=format_skip_reason(p, category),
                    retryable_placeholder=(category == "cloud_placeholder"),
                )
                for p in self._skipped_placeholders
            ]
        if not entries:
            self._skipped_files_tile.visible = False
            self._skipped_files_tile.controls = []
            self._onedrive_placeholder_banner.visible = False
            return
        palette = self._palette()
        count = len(entries)
        self._skipped_files_tile.title = ft.Text(
            f"Skipped files ({count})",
            weight=ft.FontWeight.W_600,
            color=palette.warning,
        )
        self._skipped_files_tile.subtitle = ft.Text(
            f"Skipped {count} file(s). Expand to view the plain-English reason for each file. "
            "Valid sibling files continue to import normally.",
            size=12,
            color=palette.warning,
        )
        self._skipped_files_tile.expanded = False
        self._skipped_files_tile.visible = True
        file_rows: list[ft.Control] = [
            ft.Text(
                f"{entry.path.name} -- {sanitize_plain_english(entry.reason)}",
                size=12,
                color=palette.on_surface_variant,
                no_wrap=False,
            )
            for entry in entries
        ]
        retryable_placeholders = [e.path for e in entries if e.retryable_placeholder]
        if retryable_placeholders:
            file_rows.append(
                ft.FilledButton(
                    "Retry OneDrive downloads",
                    icon=ft.Icons.CLOUD_DOWNLOAD,
                    disabled=self._is_hydrating_placeholders,
                    tooltip="Attempt to download skipped cloud-only files and re-scan",
                    on_click=self._on_retry_onedrive_placeholders_clicked,
                )
            )
        self._skipped_files_tile.controls = file_rows
        self._onedrive_placeholder_banner.visible = True
        self._onedrive_placeholder_banner.bgcolor = palette.warning_bg
        self._onedrive_placeholder_banner.border = ft.Border.all(1.5, palette.warning)
        self._onedrive_placeholder_banner.padding = ft.Padding.symmetric(horizontal=12, vertical=8)
        self._onedrive_placeholder_banner.border_radius = 6
        self._onedrive_placeholder_banner.content = self._skipped_files_tile

    def _on_retry_onedrive_placeholders_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self._is_hydrating_placeholders or not self._skipped_placeholders:
            return
        placeholders = [p for p in self._skipped_placeholders if is_cloud_only_placeholder(p)]
        if not placeholders:
            return
        self._is_hydrating_placeholders = True
        self._sync_onedrive_placeholder_banner()
        self._apply_mounted_update(self._skipped_files_tile)

        def _worker() -> list[str]:
            failures: list[str] = []
            for placeholder in placeholders:
                try:
                    hydrate_cloud_placeholder(placeholder)
                except OSError as exc:
                    failures.append(f"{placeholder.name}: {exc}")
            return failures

        def _on_complete(failures: list[str]) -> None:
            self._is_hydrating_placeholders = False
            if failures:
                self._set_status(
                    f"Could not download {len(failures)} file(s): {'; '.join(failures[:3])}",
                    is_error=True,
                )
                self._sync_onedrive_placeholder_banner()
                return
            self._sync_onedrive_placeholder_banner()
            self._on_scan_files_clicked()

        def _on_error(exc: BaseException) -> None:
            self._is_hydrating_placeholders = False
            self._sync_onedrive_placeholder_banner()
            self.record_error(exc, self._file_scan_status)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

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
        seen_ids = {d.id for d in self.state.extracted_documents if d.id}
        seen_urls = {
            (d.url or (d.metadata.source_url if d.metadata else "")).strip()
            for d in self.state.extracted_documents
            if (d.url or (d.metadata.source_url if d.metadata else "")).strip()
        }
        for doc in docs:
            canonical_url = (
                doc.url or (doc.metadata.source_url if doc.metadata else "") or url
            ).strip()
            doc_id = (doc.id or "").strip()
            if not doc_id:
                doc_id = f"web_{hashlib.sha256(canonical_url.encode('utf-8')).hexdigest()[:12]}"
                staged_doc = SourceDocument(
                    id=doc_id,
                    source_id=doc_id,
                    title=doc.title,
                    content=doc.content,
                    metadata=doc.metadata,
                    content_hash=doc.content_hash or ContentHash.from_payload(doc.content),
                    url=canonical_url,
                )
            else:
                staged_doc = doc
            if doc_id in seen_ids or (canonical_url and canonical_url in seen_urls):
                continue
            seen_ids.add(doc_id)
            if canonical_url:
                seen_urls.add(canonical_url)
            self.state.extracted_documents.append(staged_doc)
            candidates.append(
                {
                    "id": doc_id,
                    "title": staged_doc.title,
                    "file_type": "web",
                    "path_or_url": canonical_url,
                    "origin_group": staged_doc.metadata.origin_group or "web",
                    "content": staged_doc.content,
                    "content_preview": staged_doc.content[:280],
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
            msg = f"Scanned sources from {target} ({count} total staged)."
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

    def _on_crawl_web_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901, PLR0915
        if self._is_crawling:
            return
        url = (self._web_url_field.value or "").strip()
        if not url:
            self._web_url_field.error = "Enter a valid HTTP/HTTPS seed URL."
            self.update_page()
            return
        self._web_url_field.error = None

        depth_raw = (self._crawl_depth_field.value or "2").strip()
        pages_raw = (self._crawl_max_pages_field.value or "10").strip()
        invalid_bounds = False
        try:
            depth = int(depth_raw)
        except ValueError:
            depth = -1
        if depth < 0:
            self._crawl_depth_field.error = "Enter an integer >= 0."
            invalid_bounds = True
        else:
            self._crawl_depth_field.error = None
        try:
            max_pages = int(pages_raw)
        except ValueError:
            max_pages = 0
        if max_pages < 1:
            self._crawl_max_pages_field.error = "Enter an integer >= 1."
            invalid_bounds = True
        else:
            self._crawl_max_pages_field.error = None
        if invalid_bounds:
            self.update_page()
            return

        self._is_crawling = True
        self._crawl_cancel_event = threading.Event()
        self._crawl_progress_bar.value = None
        self._crawl_progress_bar.visible = True
        self._crawl_cancel_btn.visible = True
        self._crawl_status.value = f"Crawling {url}..."
        self.update_page()

        def _on_complete(added: int) -> None:
            self._is_crawling = False
            self._crawl_progress_bar.value = 0.0
            self._crawl_progress_bar.visible = False
            self._crawl_cancel_btn.visible = False
            self.invalidate_compaction()
            self._update_candidate_list()
            msg = (
                f"Crawl cancelled ({added} candidate(s) staged)."
                if self._crawl_cancel_event.is_set()
                else f"Crawled web resources from {url} ({added} candidate(s) added)."
            )
            self._crawl_status.value = msg
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self._is_crawling = False
            self._crawl_progress_bar.value = 0.0
            self._crawl_progress_bar.visible = False
            self._crawl_cancel_btn.visible = False
            self.record_error(exc, self._crawl_status)

        try:
            self.coordinator.run_background_task(
                self._crawl_web_worker,
                url,
                depth,
                max_pages,
                page=getattr(self.app, "_page", None),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def load_bookmarks(self, path_or_content: str | Path) -> list[BookmarkSelectionItem]:
        """Load browser bookmark export from file path or raw HTML/JSON string."""
        items = load_bookmark_checklist(path_or_content)
        self._bookmark_items = list(items)
        self._update_bookmark_list()
        self._set_status(f"Loaded {len(items)} bookmarks.")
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
        if not selected:
            return 0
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
        self._set_status(f"Staged {len(selected)} bookmarks ({added} new).")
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
            msg = f"Loaded {len(items)} bookmarks."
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
        self._set_status("Queued cloud drive URL.")
        self.update_page()

    def _on_open_cloud_browser_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
            config_store=self.config_store
        )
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
            status_txt.value = f"Loading {prov} folder..."
            self.update_page()

            def _fetch_folder() -> Any:  # noqa: ANN401
                return browser.list_folder(prov, "root")

            def _on_loaded(page_data: Any) -> None:  # noqa: ANN401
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
                                        "content": str(
                                            getattr(item_obj, "content", "") or ""
                                        ).strip(),
                                        "content_preview": (
                                            str(getattr(item_obj, "content", "") or "").strip()[
                                                :280
                                            ]
                                            or f"Cloud item: {item_obj.path}"
                                        ),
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

            def _on_failed(exc: BaseException) -> None:
                status_txt.value = f"Cloud browser note: {exc}"
                items_col.controls = []
                self.update_page()

            self.coordinator.run_background_task(
                _fetch_folder,
                page=getattr(self, "page", None),
                on_complete=_on_loaded,
                on_error=_on_failed,
            )

        def _stage_and_close(_ev: Any = None) -> None:  # noqa: ANN401
            if selected_urls:
                self.state.merge_candidates(list(selected_urls.values()))
                self.invalidate_compaction()
                self._update_candidate_list()
                self._set_status(f"Staged {len(selected_urls)} cloud drive item(s).")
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
            max_items = 0
        if max_items < 1:
            self._media_max_items_field.error = "Enter an integer >= 1."
            self.update_page()
            return
        self._media_max_items_field.error = None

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

    def _on_extract_media_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901, PLR0915
        if self._is_extracting_media:
            return
        url = (self._media_url_field.value or "").strip()
        if not url:
            self._media_url_field.error = "Enter a media URL."
            self.update_page()
            return
        self._media_url_field.error = None
        self._is_extracting_media = True
        try:
            waterfall = MediaTranscriptionWaterfall()
            extractor = MediaTranscriptExtractor()
        except Exception as exc:  # noqa: BLE001
            self._is_extracting_media = False
            self.record_error(exc)
            return

        def _worker() -> tuple[SourceDocument, dict[str, Any]] | None:
            transcription_tier = ""
            fidelity_warnings: list[str] = []
            try:
                wf_res = waterfall.transcribe(url)
                transcript = (wf_res.markdown_body or wf_res.transcript or "").strip()
                tier_used = getattr(wf_res, "tier_used", None)
                transcription_tier = str(
                    getattr(wf_res, "transcription_tier", "")
                    or (getattr(tier_used, "value", tier_used) if tier_used else "")
                ).strip()
                raw_warnings = getattr(wf_res, "fidelity_warnings", ()) or ()
                fidelity_warnings = [str(w).strip() for w in raw_warnings if str(w).strip()]
            except Exception:  # noqa: BLE001
                transcript = (extractor.extract_youtube_transcript(url) or "").strip()
                transcription_tier = "native_captions" if transcript else "unavailable"
            if not transcript:
                return None
            cid = f"media_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:8]}"
            meta = ContextMetadata(
                source_url=url,
                origin_group="media",
                transcription_tier=transcription_tier,
            )
            if fidelity_warnings:
                object.__setattr__(meta, "fidelity_warnings", list(fidelity_warnings))
            doc = SourceDocument(
                id=cid,
                title=f"Media: {url}",
                content=transcript,
                url=url,
                content_hash=ContentHash.from_payload(transcript),
                metadata=meta,
            )
            cand: dict[str, Any] = {
                "id": cid,
                "title": f"Media: {url}",
                "file_type": "media",
                "path_or_url": url,
                "origin_group": "media",
                "content": transcript,
                "content_preview": transcript[:280],
                "transcription_tier": transcription_tier,
                "fidelity_warnings": fidelity_warnings,
                "selected": True,
            }
            return doc, cand

        def _on_complete(payload: tuple[SourceDocument, dict[str, Any]] | None) -> None:
            self._is_extracting_media = False
            if payload is None:
                self._set_status(
                    "No transcript could be extracted (empty transcript). Nothing was staged.",
                    is_error=True,
                )
                self.update_page()
                return
            doc, cand = payload
            self.state.extracted_documents.append(doc)
            added = self.state.merge_candidates([cand])
            self.invalidate_compaction()
            self._update_candidate_list()
            self._set_status(f"Extracted media transcript ({added} added).")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self._is_extracting_media = False
            self.record_error(exc)

        try:
            self.coordinator.run_background_task(
                _worker,
                page=getattr(self.app, "_page", None),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_save_imap_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        email_val = (self._imap_user_field.value or "").strip()
        if not email_val or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_val):
            self._imap_user_field.error = "Enter a valid email address before saving."
            self._set_status("Enter a valid email address before saving.", is_error=True)
            self.update_page()
            return
        self._imap_user_field.error = None
        try:
            cfg = self.config_store.load()
            cfg.primary_email = email_val
            self.config_store.save(cfg)
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc)
            return
        self._set_status(f"Saved primary email to preferences: {email_val}")
        self.update_page()

    def _on_scan_imap_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901, PLR0915
        user = (self._imap_user_field.value or "").strip()
        password = (self._imap_pass_field.value or "").strip()
        host = (self._imap_host_field.value or "").strip()
        folder = (self._imap_folder_field.value or "").strip()
        subject_query = (self._imap_subject_field.value or "").strip()
        port_raw = (self._imap_port_field.value or "993").strip()

        has_error = False
        if not host:
            self._imap_host_field.error = "IMAP host is required."
            has_error = True
        else:
            self._imap_host_field.error = None
        if not user:
            self._imap_user_field.error = "IMAP email / username is required."
            has_error = True
        else:
            self._imap_user_field.error = None
        if not password:
            self._imap_pass_field.error = "IMAP password or app password is required."
            has_error = True
        else:
            self._imap_pass_field.error = None
        if not folder:
            self._imap_folder_field.error = "IMAP folder is required (e.g. INBOX)."
            has_error = True
        else:
            self._imap_folder_field.error = None
        try:
            port = int(port_raw)
        except ValueError:
            port = 0
        if port < 1 or port > _MAX_TCP_PORT:
            self._imap_port_field.error = "Enter a port between 1 and 65535."
            has_error = True
        else:
            self._imap_port_field.error = None
        if has_error:
            self._set_status("Fix the highlighted IMAP settings before scanning.", is_error=True)
            self.update_page()
            return

        def _worker() -> tuple[list[SourceDocument], list[dict[str, Any]]]:
            adapter = IMAPEmailAdapter(
                username=user,
                password=password,
                provider=IMAPProvider.GMAIL,
                host=host,
                port=port,
            )
            try:
                adapter.connect()
                search_kwargs: dict[str, Any] = {"subject_query": subject_query}
                if "folder" in inspect.signature(adapter.search_inbox).parameters:
                    search_kwargs["folder"] = folder
                msgs = adapter.search_inbox(**search_kwargs)
                docs = [d for m in msgs for d in adapter.convert_to_source_documents(m)]
                candidates: list[dict[str, Any]] = [
                    {
                        "id": d.id,
                        "title": d.title,
                        "file_type": "email",
                        "path_or_url": d.url,
                        "content": d.content,
                        "content_preview": d.content[:280],
                        "selected": True,
                    }
                    for d in docs
                ]
                return docs, candidates
            finally:
                adapter.disconnect()

        def _on_complete(payload: tuple[list[SourceDocument], list[dict[str, Any]]]) -> None:
            docs, candidates = payload
            self.state.extracted_documents.extend(docs)
            added = self.state.merge_candidates(candidates)
            self.invalidate_compaction()
            self._update_candidate_list()
            if added == 0:
                self._set_status(
                    f"Scanned IMAP folder '{folder}' and found 0 new email(s).",
                    is_error=True,
                )
            else:
                self._set_status(f"Scanned IMAP emails ({added} candidate(s) added).")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc)

        self.coordinator.run_background_task(
            _worker,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_discover_resources_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901
        if self._is_discovering:
            return
        topic = (self._topic_field.value or "").strip()
        notebook_title = self.state.active_notebook or "staged"
        docs = self.collect_documents()
        if not topic and not docs:
            self._topic_field.error = "Enter a topic or stage at least one source first."
            self.update_page()
            return
        self._topic_field.error = None

        has_error = False
        try:
            max_recs = int((self._topic_max_field.value or "5").strip())
        except ValueError:
            max_recs = 0
        if max_recs < 1:
            self._topic_max_field.error = "Enter an integer >= 1."
            has_error = True
        else:
            self._topic_max_field.error = None
        try:
            min_rel = float((self._topic_rel_field.value or "0.6").strip())
        except ValueError:
            min_rel = -1.0
        if not math.isfinite(min_rel) or min_rel < 0.0 or min_rel > 1.0:
            self._topic_rel_field.error = "Enter a value between 0.0 and 1.0."
            has_error = True
        else:
            self._topic_rel_field.error = None
        if has_error:
            self.update_page()
            return

        self._is_discovering = True

        def _worker() -> list[dict[str, Any]]:
            engine = ResourceRecommendationEngine()
            recs = engine.recommend_resources(
                {
                    "title": notebook_title,
                    "sources": docs,
                },
                user_description=topic,
                max_results=max_recs,
                similarity_threshold=min_rel,
            )
            items: list[dict[str, Any]] = []
            for r in recs:
                cid = f"rec_{hashlib.sha256(r.url.encode('utf-8')).hexdigest()[:8]}"
                snippet = str(r.snippet or "")
                items.append(
                    {
                        "id": cid,
                        "title": r.title,
                        "file_type": "discovery",
                        "path_or_url": r.url,
                        "origin_group": "discover",
                        "content": snippet,
                        "content_preview": snippet[:280],
                        "selected": True,
                    }
                )
            return items

        def _on_complete(items: list[dict[str, Any]]) -> None:
            self._is_discovering = False
            self._discover_results = items
            self._render_discover_preview_checklist()
            self._set_status(f"Found {len(items)} similar resource(s) to preview.")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self._is_discovering = False
            self.record_error(exc)

        try:
            self.coordinator.run_background_task(
                _worker,
                page=getattr(self.app, "_page", None),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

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
        self._set_status(f"Staged {added} discovered resource(s).")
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

    def _on_import_existing_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901, PLR0912
        source_nb = (self._existing_notebooks_dd.value or "").strip()
        if not source_nb:
            self._set_status("Select a folder or connected notebook to import.")
            return
        source_slug = sanitize_notebook_slug(source_nb)
        if self.state.active_notebook and source_slug == self.state.active_notebook_slug:
            self._set_status("Select a different source to import from.")
            return

        docs: list[SourceDocument] = []
        if source_slug in self.state.sessions:
            docs = list(self.state.sessions[source_slug].extracted_documents)
        if not docs:
            docs = self._load_sources_from_notebook_dir(source_nb)
        if not docs:
            gateway = getattr(self.app, "_target_gateway", None)
            if gateway is not None and hasattr(gateway, "list_sources"):
                try:
                    raw_items = gateway.list_sources(source_nb) or []
                except Exception as exc:  # noqa: BLE001
                    self._set_status(
                        f"Could not import sources from '{source_nb}': {exc}",
                        is_error=True,
                    )
                    self.update_page()
                    return
                for item in raw_items:
                    if not isinstance(item, dict):
                        continue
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

        if not docs:
            self._set_status(
                f"No extractable sources found in '{source_nb}' (0 sources imported).",
                is_error=True,
            )
            self.update_page()
            return

        candidates: list[dict[str, Any]] = []
        existing_ids = {d.id for d in self.state.extracted_documents}
        for doc in docs:
            if doc.id in existing_ids:
                self.state.extracted_documents = [
                    d for d in self.state.extracted_documents if d.id != doc.id
                ]
            self.state.extracted_documents.append(doc)
            existing_ids.add(doc.id)
            candidates.append(
                {
                    "id": doc.id,
                    "title": doc.title,
                    "file_type": "markdown",
                    "path_or_url": doc.url or f"notebook://{source_nb}/{doc.id}",
                    "content": doc.content,
                    "content_preview": doc.content[:280],
                    "selected": True,
                }
            )
        added = self.state.merge_candidates(candidates)
        self.invalidate_compaction()
        self._update_candidate_list()
        if added == 0:
            self._set_status(
                f"Imported 0 new source(s) from '{source_nb}' (all already staged).",
                is_error=True,
            )
        else:
            self._set_status(f"Imported {added} source(s) from '{source_nb}'.")
        self.update_page()

    def _on_open_connected_pull_modal(self, _e: Any = None) -> None:  # noqa: ANN401, C901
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
            pulled_cache: list[SourceDocument] = []

            class _CachingProvider:
                """Proxy capturing pull_sources result once to avoid double remote pulls."""

                def __getattr__(self, name: str) -> Any:  # noqa: ANN401
                    return getattr(provider, name)

                def pull_sources(self, destination_id: str) -> list[SourceDocument]:
                    docs = list(provider.pull_sources(destination_id))
                    pulled_cache.clear()
                    pulled_cache.extend(docs)
                    return docs

            try:
                policy = PullConflictPolicy(
                    str(policy_dd.value or PullConflictPolicy.KEEP_BOTH.value)
                )
                res = pull_svc.execute_pull(
                    cast("Any", _CachingProvider()),
                    dest_id,
                    cfg.workspace_dir,
                    conflict_policy=policy,
                    auto_fix_metadata=True,
                )
                for doc in pulled_cache:
                    self._upsert_extracted_document(doc)
                self._set_status(f"Pulled {len(res.written_paths)} file(s) from {res.target_type}.")
                self._close_dialog(dlg)
            except Exception as exc:  # noqa: BLE001
                preview_txt.value = f"Pull failed: {exc}"
                self.update_page()

        self._last_pull_and_stage_fn = _pull_and_stage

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
        try:
            parsed = int(raw)
        except ValueError:
            parsed = 0
        if parsed > 0:
            self.max_words = parsed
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
        if self._is_building_bundles:
            return None
        docs = self.collect_documents()
        if not docs:
            self.invalidate_compaction()
            self._verification_status_text.value = (
                "No sources staged. Return to Screen 1 to add sources."
            )
            self._verification_status_text.color = ft.Colors.ERROR
            self._set_status("Stage at least one source before compacting.", is_error=True)
            self.update_page()
            return None

        max_words_val = self.max_words
        if self._max_words_field.value:
            try:
                parsed = int(self._max_words_field.value.strip())
            except ValueError:
                parsed = 0
            if parsed <= 0:
                self._max_words_field.error = "Enter a positive integer for max words."
                self._set_status("Enter a positive integer for max words.", is_error=True)
                self.update_page()
                return None
            self._max_words_field.error = None
            max_words_val = parsed

        self._is_building_bundles = True
        self._step2_progress.value = None
        self._step2_progress.visible = True
        self._apply_mounted_update(self._step2_progress)

        try:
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
            self._is_building_bundles = False
            self._reset_step2_progress()

    def _resolve_original_filename_for_source_id(self, source_id: str) -> str:
        """Resolve synthetic source_id to the user's original source basename."""
        for attr in ("candidate_sources", "discovered_candidates"):
            for cand in getattr(self.state, attr, ()) or ():
                if str(cand.get("id") or "") == source_id:
                    raw_path = str(cand.get("path_or_url") or "").strip()
                    return (
                        (Path(raw_path).name if raw_path else "")
                        or str(cand.get("title") or source_id).strip()
                        or source_id
                    )
        for doc in self.state.extracted_documents:
            if str(getattr(doc, "id", "") or "") == source_id:
                raw_url = str(getattr(doc, "url", "") or "").strip()
                return (
                    (Path(raw_url).name if raw_url else "")
                    or str(getattr(doc, "title", "") or source_id).strip()
                    or source_id
                )
        return source_id

    def _render_step2_verification_details(
        self,
        report: LosslessVerificationReport,
        bundles: list[ConsolidatedSource],
        diffs: list[CompactionDiffSummary],
    ) -> None:
        if report.passed and bundles:
            self._verification_status_text.value = (
                f"Lossless verification passed: {len(bundles)} bundle(s) verified "
                f"({report.uncompacted_count}/{report.input_count} sources round-tripped verbatim)."
            )
            self._verification_status_text.color = self._palette().success
            self._next_to_step3_btn.disabled = False
            self._set_status(self._verification_status_text.value)
        else:
            errs = "; ".join(report.errors) or "Verification failed."
            self._verification_status_text.value = f"Verification failed: {errs}"
            self._verification_status_text.color = self._palette().error
            self._next_to_step3_btn.disabled = True
            self._set_status(self._verification_status_text.value, is_error=True)

        palette = self._palette()
        rows: list[ft.Control] = []
        for d in diffs:
            display_name = self._resolve_original_filename_for_source_id(d.source_id)
            orig = max(0, int(d.original_word_count))
            comp = max(0, int(d.transformed_word_count))
            reduction_pct = round(((orig - comp) / orig) * 100) if orig > 0 else 0
            rows.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(
                                ft.Icons.DESCRIPTION_OUTLINED,
                                size=16,
                                color=palette.on_surface_variant,
                            ),
                            ft.Text(
                                display_name,
                                size=12,
                                weight=ft.FontWeight.W_600,
                            ),
                            ft.Text(
                                f"{orig} -> {comp} words",
                                size=12,
                                color=palette.on_surface,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    f"-{reduction_pct}%",
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=palette.success
                                    if reduction_pct > 0
                                    else palette.on_surface_variant,
                                ),
                                bgcolor=palette.surface_container,
                                border_radius=12,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                            ),
                            ft.Text(
                                f"Boilerplate: {d.removed_boilerplate_lines} | "
                                f"Dupes: {d.removed_duplicate_paragraphs}",
                                size=11,
                                color=palette.on_surface_variant,
                            ),
                        ],
                        spacing=SPACING_S,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                    ),
                    bgcolor=palette.surface_container,
                    border_radius=6,
                    padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=6),
                )
            )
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

        self._inspect_bundles_btn.disabled = not bool(bundles)
        self._apply_mounted_update(self._verification_status_text)
        self._apply_mounted_update(self._step2_bundle_limit_advisory)
        self._apply_mounted_update(self._diff_details_column)
        self._apply_mounted_update(self._bundle_selector_dd)
        self._apply_mounted_update(self._inspect_bundles_btn)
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
        """Populate and reveal the graphical two-column BundleInspector for Step 2."""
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
            summaries = self._build_bundle_summaries_from_compacted()
            self._step2_bundle_inspector.set_palette(self._palette())
            self._step2_bundle_inspector.update_bundles(summaries)
            self._inspector_column.controls = [
                self._step2_bundle_inspector.build(),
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
        self._diff_summary_text.value = f"Dry-run diff: {summary_str}"
        self._set_status(f"Dry-run diff preview: {summary_str}")
        self.update_page()
        return diff

    def process_to_local_disk(self) -> list[Path]:
        """Persist isolated markdown files under workspace storage (legacy compat)."""
        docs = self.collect_documents()
        if not docs:
            msg = "No candidate sources staged to process. Add sources in Step 1 first."
            self._process_feedback_text.value = msg
            self._process_feedback_text.color = self._palette().warning
            self._set_status(msg, is_error=True)
            self.update_page()
            return []

        max_words_val = self.max_words
        if self._max_words_field.value:
            with contextlib.suppress(ValueError):
                parsed = int(self._max_words_field.value.strip())
                if parsed > 0:
                    max_words_val = parsed

        try:
            cfg = self.config_store.load()
            ws_dir = Path(cfg.workspace_dir)
            exporter = LocalNotebookExporter()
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
            msg = f"Processed {len(written)} files to {dest_dir}"
            self._process_feedback_text.value = msg
            self._process_feedback_text.color = self._palette().success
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

    def _compute_audit_report(
        self,
        docs: list[SourceDocument],
        ledger_svc: SyncLedgerService,
    ) -> MetadataAuditReport:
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

        return MetadataAuditReport(
            passed=not merged_issues,
            issues=merged_issues,
            auto_fixable_count=sum(1 for i in merged_issues if i.can_auto_fix),
            blocking_count=sum(1 for i in merged_issues if i.severity == "error"),
        )

    def _rebuild_bundles_in_place_if_needed(self, *, had_bundles: bool) -> None:
        if not had_bundles:
            return
        with contextlib.suppress(Exception):
            self.build_and_verify_bundles()

    def run_metadata_audit(self, *, auto_fix: bool = True) -> MetadataAuditReport:
        """Run Pre-Update Metadata Audit, silently auto-fixing safe issues first."""
        docs = self.collect_documents()
        ledger_svc = SyncLedgerService(self.state.state_dir)
        report = self._compute_audit_report(docs, ledger_svc)
        self._auto_fixed_count = 0

        if auto_fix and report.auto_fixable_count > 0 and docs:
            had_bundles = bool(self.wizard_state.compacted_bundles)
            fixed_count = report.auto_fixable_count
            audit_svc = MetadataAuditService()
            repaired = audit_svc.apply_audit_fixes(
                docs=docs,
                report=report,
                ledger_service=ledger_svc,
                fix_approved=True,
            )
            self.state.extracted_documents = list(repaired)
            self._auto_fixed_count = fixed_count
            self._rebuild_bundles_in_place_if_needed(had_bundles=had_bundles)
            report = self._compute_audit_report(self.collect_documents(), ledger_svc)

        self.wizard_state.audit_report = report
        self._render_audit_report(report)
        return report

    def _render_audit_report(self, report: MetadataAuditReport) -> None:
        palette = self._palette()
        auto_note = (
            f" (auto-fixed {self._auto_fixed_count} item(s))" if self._auto_fixed_count > 0 else ""
        )
        if report.blocking_count > 0:
            self._audit_summary_text.value = (
                f"Cannot sync: metadata audit found {report.blocking_count} blocking error(s) "
                f"and {len(report.issues)} total issue(s){auto_note}."
            )
            self._audit_summary_text.color = palette.error
            self._audit_blocking_text.value = self._audit_summary_text.value
            self._audit_blocking_banner.visible = True
            self._sync_to_targets_btn.disabled = True
        elif report.issues:
            self._audit_summary_text.value = (
                f"Metadata Audit found {len(report.issues)} warning(s) "
                f"({report.auto_fixable_count} auto-fixable){auto_note}."
            )
            self._audit_summary_text.color = palette.warning
            self._audit_blocking_text.value = ""
            self._audit_blocking_banner.visible = False
            self._sync_to_targets_btn.disabled = False
        elif self._auto_fixed_count > 0:
            self._audit_summary_text.value = f"Metadata OK{auto_note}."
            self._audit_summary_text.color = palette.success
            self._audit_blocking_text.value = ""
            self._audit_blocking_banner.visible = False
            self._sync_to_targets_btn.disabled = False
        else:
            self._audit_summary_text.value = "Metadata Audit passed with zero issues."
            self._audit_summary_text.color = palette.success
            self._audit_blocking_text.value = ""
            self._audit_blocking_banner.visible = False
            self._sync_to_targets_btn.disabled = False

        self._audit_expansion_tile.visible = False
        self._audit_expansion_tile.expanded = False
        self._auto_fix_audit_btn.visible = report.auto_fixable_count > 0
        self._audit_issues_column.visible = bool(report.issues)
        self._audit_issues_column.controls = [
            ft.Text(
                f"[{issue.severity.upper()}] {issue.source_id}: {issue.field_name} "
                f"(expected {issue.expected_value})",
                size=12,
                color=palette.error if issue.severity == "error" else palette.warning,
            )
            for issue in report.issues[:20]
        ]
        self._apply_mounted_update(self._audit_summary_text)
        self._apply_mounted_update(self._audit_blocking_banner)
        self._apply_mounted_update(self._auto_fix_audit_btn)
        self._apply_mounted_update(self._audit_issues_column)
        self._apply_mounted_update(self._sync_to_targets_btn)

    def apply_metadata_auto_fixes(self) -> None:
        """Apply metadata auto-fixes while preserving selections and rebuilding bundles in place."""
        report = self.wizard_state.audit_report
        if report is None:
            return
        had_bundles = bool(self.wizard_state.compacted_bundles)
        fixed_count = report.auto_fixable_count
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
        self._rebuild_bundles_in_place_if_needed(had_bundles=had_bundles)
        self.run_metadata_audit(auto_fix=False)
        self._auto_fixed_count = fixed_count
        if self.wizard_state.audit_report is not None:
            self._render_audit_report(self.wizard_state.audit_report)
        self._set_status(
            f"Metadata OK (auto-fixed {fixed_count} item(s))."
            if fixed_count > 0
            else "Applied metadata auto-fixes."
        )

    def _open_metadata_audit_modal(self) -> ft.AlertDialog:
        """Open a modal AlertDialog summarizing Pre-Update Metadata Audit findings."""
        palette = self._palette()
        report = self.wizard_state.audit_report or self.run_metadata_audit()
        if report.blocking_count > 0:
            summary_msg = (
                f"Metadata Audit found {report.blocking_count} blocking error(s) "
                f"and {len(report.issues)} total issue(s)."
            )
            summary_color = palette.error
        elif report.issues:
            summary_msg = (
                f"Metadata Audit found {len(report.issues)} warning(s) "
                f"({report.auto_fixable_count} auto-fixable)."
            )
            summary_color = palette.warning
        else:
            summary_msg = "Metadata Audit passed with zero issues."
            summary_color = palette.success

        issue_controls: list[ft.Control] = [
            ft.Text(
                f"[{issue.severity.upper()}] {issue.source_id}: {issue.field_name} "
                f"(expected {issue.expected_value}, got {issue.actual_value})",
                size=12,
                color=palette.error if issue.severity == "error" else palette.warning,
            )
            for issue in report.issues
        ]
        if not issue_controls:
            issue_controls = [
                ft.Text(
                    "All staged sources passed pre-update metadata checks.",
                    size=12,
                    color=palette.success,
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
        """Persist to Source Library and push to selected destinations.

        Dispatches export work through ``run_background_task`` so synchronous
        Playwright callers (``execute_target_pipeline``) never run inside Flet's
        asyncio event-loop thread. Sibling ``sync_playwright().start()`` sites
        to keep off event loops: ``dynamic_scraper.py:117``,
        ``cloud_storage.py:773``, and ``auth_sessions.py:515``.
        """
        if not self.can_proceed_from_step2():
            self._set_status(
                "Build and verify bundles on Screen 2 before syncing.",
                is_error=True,
            )
            return []

        report = self.run_metadata_audit()
        if report.blocking_count > 0:
            self._set_status(
                "Resolve blocking metadata audit errors before syncing.",
                is_error=True,
            )
            return []

        self._step3_progress.value = None
        self._step3_progress.visible = True
        self._sync_to_targets_btn.disabled = True
        self._apply_mounted_update(self._step3_progress)
        self._apply_mounted_update(self._sync_to_targets_btn)

        try:
            cfg = self.config_store.load()
            ws_dir = Path(cfg.workspace_dir)
            docs = self.collect_documents()
            src_lib_svc = (
                getattr(self.app, "source_library_service", None) or SourceLibraryService()
            )
            library_folder = self.wizard_state.library_folder
            selected_notebooks = sorted(self.selected_export_notebooks)
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self._export_feedback_text)
            self._sync_to_targets_btn.disabled = False
            self._apply_mounted_update(self._sync_to_targets_btn)
            self._reset_step3_progress()
            return []

        def _do_sync() -> tuple[list[Path], list[str]]:
            written_paths = [
                src_lib_svc.write_source(
                    doc,
                    ws_dir,
                    relative_subdir=library_folder,
                )
                for doc in docs
            ]
            results = self.execute_export()
            return written_paths, results

        def _on_complete(payload: tuple[list[Path], list[str]]) -> None:
            written_paths, _results = payload
            self.last_processed_paths = written_paths
            self.wizard_state.selected_destinations = {
                "library_folder": library_folder,
                "notebooklm": self.dest_notebooklm,
                "obsidian": self.dest_obsidian,
                "anythingllm": self.dest_anythingllm,
                "local_rag": self.dest_local_rag,
                "cloud_backup": self.dest_cloud_backup,
                "notebooks": selected_notebooks,
            }
            self._sync_to_targets_btn.disabled = False
            self._apply_mounted_update(self._sync_to_targets_btn)
            self._reset_step3_progress()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, self._export_feedback_text)
            self._sync_to_targets_btn.disabled = False
            self._apply_mounted_update(self._sync_to_targets_btn)
            self._reset_step3_progress()

        out = self.coordinator.run_background_task(
            _do_sync,
            page=self.page,
            on_complete=_on_complete,
            on_error=_on_error,
        )
        return out[1] if out is not None else []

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

    @staticmethod
    def _describe_ingestion_mode(mode: str) -> str:
        """Return plain-English help explaining what an ingestion mode does and when to pick it."""
        descriptions = {
            "FULL_SYNC": (
                "Full Sync uploads every staged bundle to selected targets — choose this for "
                "first-time syncs or when you want a complete refresh."
            ),
            "INCREMENTAL": (
                "Incremental skips sources whose SHA-256 content hash already matches the sync "
                "ledger — choose this for faster routine updates with unchanged files."
            ),
            "DRY_RUN": (
                "Dry Run Only previews bundle counts and target destinations with zero uploads "
                "and no ledger changes — choose this to verify your plan safely before syncing."
            ),
        }
        return descriptions.get(mode, descriptions["FULL_SYNC"])

    def _on_ingestion_mode_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._ingestion_mode_dropdown.value
        if val:
            self.sync_mode = str(val)
            self._ingestion_mode_helper_text.value = self._describe_ingestion_mode(self.sync_mode)
            self._apply_mounted_update(self._ingestion_mode_helper_text)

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
        if not vault_dir:
            self._obsidian_dir_field.error = "Enter a valid Obsidian vault directory path."
            self._set_status("Enter a valid Obsidian vault directory path.", is_error=True)
            self.update_page()
            return
        self._obsidian_dir_field.error = None
        cfg = self.config_store.load()
        cfg.obsidian_vault_dir = vault_dir
        self.config_store.save(cfg)
        self._set_status(f"Saved Obsidian vault path: {vault_dir}")
        self.update_page()

    def _on_save_anythingllm_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        endpoint = (self._anythingllm_endpoint_field.value or "").strip()
        if not endpoint or not endpoint.startswith(("http://", "https://")):
            self._anythingllm_endpoint_field.error = (
                "Enter a valid http:// or https:// endpoint URL."
            )
            self._set_status("Enter a valid AnythingLLM endpoint URL.", is_error=True)
            self.update_page()
            return
        self._anythingllm_endpoint_field.error = None
        api_key = (self._anythingllm_key_field.value or "").strip()
        self.state.target_endpoint = endpoint
        self.state.target_api_key = api_key
        cfg = self.config_store.load()
        cfg.target_endpoint = endpoint
        self.config_store.save(cfg)
        self._set_status(f"Saved AnythingLLM endpoint: {endpoint} (API key is session-only).")
        self.update_page()

    def _on_save_cloud_preferences_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        backup_dir = (self._cloud_backup_field.value or "").strip()
        if not backup_dir:
            self._cloud_backup_field.error = "Enter a valid Cloud Backup directory path."
            self._set_status("Enter a valid Cloud Backup directory path.", is_error=True)
            self.update_page()
            return
        self._cloud_backup_field.error = None
        cfg = self.config_store.load()
        cfg.cloud_backup_dir = backup_dir
        self.config_store.save(cfg)
        self._set_status(f"Saved Cloud Backup path: {backup_dir}")
        self.update_page()

    def _export_to_obsidian(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        vault_path_str = (self._obsidian_dir_field.value or cfg.obsidian_vault_dir).strip()
        if not vault_path_str:
            return "Obsidian vault directory path is required."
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
        return f"Obsidian ({len(written)} files)"

    def _export_to_cloud_backup(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        backup_path_str = (self._cloud_backup_field.value or cfg.cloud_backup_dir).strip()
        if not backup_path_str:
            return "Cloud backup directory path is required."
        folder_name = self.state.active_notebook or self.wizard_state.library_folder or "default"
        sync_coord = getattr(self.app, "sync_coordinator", None)
        if sync_coord is None:
            from notebookbridge.services.notebook_sync_coordinator import (
                NotebookSyncCoordinator,
            )

            lib_svc = getattr(self.app, "source_library_service", None) or SourceLibraryService()
            ledger_svc = getattr(self.app, "sync_ledger_service", None) or SyncLedgerService(
                self.state.state_dir
            )
            sync_coord = NotebookSyncCoordinator(
                library_service=lib_svc,
                ledger_service=ledger_svc,
            )
        sync_coord.export_to_cloud_backup(
            docs,
            Path(backup_path_str),
            notebook_name=folder_name,
            timestamped=True,
        )
        return f"Cloud Backup ({len(docs)} files)"

    def _export_to_local_rag(self, docs: list[SourceDocument], cfg: AppConfig) -> str:
        coll = (self._local_rag_collection_field.value or "default_collection").strip()
        provider = build_target_provider(
            "LocalRAG",
            vault_dir=Path(cfg.workspace_dir) / "local_rag",
        )
        if provider is None:
            return "Local RAG provider unavailable."
        dest_id = provider.ensure_notebook_exists(coll)
        for doc in docs:
            provider.upload_document(dest_id, doc)
        return f"Local RAG ({len(docs)} files)"

    @staticmethod
    def _is_auth_error(exc: Exception) -> bool:
        from notebookbridge.gui.error_classification import is_recoverable_auth_error

        if is_recoverable_auth_error(exc):
            return True
        err_name = type(exc).__name__.lower()
        msg = str(exc).lower()
        if any(tok in err_name for tok in ("auth", "unauthorized", "permission")):
            return True
        auth_keywords = (
            "not authenticated",
            "not signed in",
            "re-authenticate",
            "run 'notebookbridge auth'",
            "authentication",
            "unauthenticated",
            "session expired",
            "sign in",
            "login required",
            "invalid cookie",
            "missing credential",
            "token expired",
            "401",
            "403",
        )
        return any(kw in msg for kw in auth_keywords)

    @staticmethod
    def _strip_cli_auth_hints(text: str) -> str:
        """Remove CLI command hints so the GUI always guides users graphically."""
        cleaned = " ".join(text.split()).strip()
        for phrase in (
            "Run 'notebookbridge auth' or click 'Authenticate NotebookLM'.",
            "Run 'notebookbridge auth' and complete Google sign-in.",
            "Run 'notebookbridge auth' to sign in.",
            "Run 'notebookbridge auth'.",
            "Run 'notebookbridge auth'",
        ):
            cleaned = cleaned.replace(phrase, "Use the Sign in button below to authenticate.")
        return " ".join(cleaned.split()).strip()

    @classmethod
    def _format_defer_reason(cls, target: str, exc: Exception) -> str:
        if cls._is_auth_error(exc):
            return f"{target} (Deferred: authentication required — click Sign in below)"
        if isinstance(exc, InterfaceDriftError):
            return (
                f"{target} (Deferred: {target} page layout changed and could not be read "
                "automatically. Refresh or update NotebookBridge.)"
            )
        short = cls._strip_cli_auth_hints(str(exc))
        if not short:
            short = type(exc).__name__
        return f"{target} (Deferred: {short})"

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
            if self._is_auth_error(exc):
                self.state.auth_required = True
                if resolved_target == "NotebookLM":
                    self._pending_nlm_auth_retry = True
                with contextlib.suppress(Exception):
                    self._refresh_jit_panels()
            return self._format_defer_reason(resolved_target, exc)
        else:
            if provider:
                return resolved_target
            return f"{resolved_target} (Staged/Mocked)"

    @staticmethod
    def _is_export_warning(res: str) -> bool:
        return res.endswith(("is required.", "unavailable.", "(Deferred)")) or "(Deferred:" in res

    def _blocks_over_notebooklm_limit(self) -> bool:
        return (
            self.dest_notebooklm
            and len(self.wizard_state.compacted_bundles) > _NOTEBOOKLM_SOURCE_LIMIT
            and not bool(self._nlm_over_50_confirm_chk.value)
        )

    def _dismiss_export_alert(self, _e: Any = None) -> None:  # noqa: ANN401
        self._export_alert_container.visible = False
        self._export_alert_container.content = None
        self._apply_mounted_update(self._export_alert_container)
        self.update_page()

    def _show_export_alert(
        self,
        msg: str,
        *,
        severity: str = "warning",
        show_nlm_signin: bool = False,
        show_nlm_retry: bool = False,
    ) -> None:
        palette = self._palette()
        is_error = severity == "error"
        is_success = severity == "success"
        accent = palette.error if is_error else (palette.success if is_success else palette.warning)
        bg = (
            palette.error_bg
            if is_error
            else (palette.surface_container if is_success else palette.warning_bg)
        )
        icon_name = (
            ft.Icons.ERROR_OUTLINE
            if is_error
            else (ft.Icons.CHECK_CIRCLE_OUTLINE if is_success else ft.Icons.WARNING_AMBER_ROUNDED)
        )
        heading = "Sync Error" if is_error else ("Ready to Sync" if is_success else "Sync Warning")
        actions: list[ft.Control] = []
        if show_nlm_signin:
            actions.append(
                ft.FilledButton(
                    "Sign in to NotebookLM",
                    icon=ft.Icons.LOGIN,
                    tooltip="Open guided browser sign-in for Google NotebookLM",
                    on_click=lambda _e: self._launch_notebooklm_signin_from_alert(),
                )
            )
        if show_nlm_retry:
            actions.append(
                ft.FilledButton(
                    "Retry Sync to NotebookLM",
                    icon=ft.Icons.SYNC,
                    tooltip="Retry syncing your staged content to Google NotebookLM",
                    on_click=lambda _e: self.execute_export(),
                )
            )
        body_controls: list[ft.Control] = [
            ft.Row(
                controls=[
                    ft.Icon(icon_name, color=accent, size=20),
                    ft.Text(
                        heading,
                        weight=ft.FontWeight.BOLD,
                        size=14,
                        color=accent,
                        expand=True,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=16,
                        tooltip="Dismiss alert",
                        on_click=self._dismiss_export_alert,
                    ),
                ],
                spacing=SPACING_S,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Text(msg, size=13, color=palette.on_surface, selectable=True),
        ]
        if actions:
            body_controls.append(ft.Row(controls=actions, spacing=SPACING_S, wrap=True))
        self._export_alert_container.content = ft.Container(
            content=ft.Column(controls=body_controls, spacing=SPACING_XS),
            bgcolor=bg,
            border=ft.Border.all(1.5, accent),
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S),
        )
        self._export_alert_container.visible = True
        self._apply_mounted_update(self._export_alert_container)

    def _launch_notebooklm_signin_from_alert(self) -> None:
        auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
            config_store=self.config_store
        )

        def _do_auth() -> Any:  # noqa: ANN401
            gw = getattr(self.app, "_target_gateway", None)
            if gw is not None and hasattr(gw, "close"):
                with contextlib.suppress(Exception):
                    gw.close()
            return auth_mgr.launch_system_browser_signin("notebooklm")

        def _on_done(status: Any) -> None:  # noqa: ANN401
            if getattr(status, "is_connected", getattr(status, "connected", False)):
                self._on_notebooklm_jit_signin_success()
            else:
                reason = self._strip_cli_auth_hints(
                    str(getattr(status, "message", "Sign-in was not completed."))
                )
                self._show_export_alert(reason, severity="warning", show_nlm_signin=True)
                self._set_status(reason, is_error=True, severity="warning")
                self.update_page()

        def _on_err(exc: BaseException) -> None:
            reason = self._strip_cli_auth_hints(str(exc)) or "Could not start Google sign-in."
            self._show_export_alert(reason, severity="error", show_nlm_signin=True)
            self._set_status(reason, is_error=True, severity="error")
            self.update_page()

        self._show_export_alert(
            "Opening a browser window so you can sign in to Google NotebookLM...",
            severity="warning",
        )
        self.coordinator.run_background_task(
            _do_auth,
            page=self.page,
            on_complete=_on_done,
            on_error=_on_err,
        )

    def _set_export_warning(self, msg: str, color: str | None = None) -> None:
        self._export_feedback_text.value = msg
        self._export_feedback_text.color = color or self._palette().warning
        self._show_export_alert(
            msg,
            severity="warning",
            show_nlm_signin=self.state.auth_required and self.dest_notebooklm,
        )
        self._set_status(msg, is_error=True, severity="warning")
        self.update_page()

    def _filter_incremental_docs(
        self,
        docs: list[SourceDocument],
    ) -> tuple[list[SourceDocument], int]:
        """Filter out documents whose SHA-256 hash already exists in the sync ledger."""
        import hashlib

        ledger = SyncLedgerService(self.state.state_dir).load_ledger()
        known_hashes: set[tuple[str, str]] = {
            (entry.source_id, entry.content_hash)
            for entry in ledger.entries.values()
            if entry.content_hash
        }
        changed: list[SourceDocument] = []
        skipped = 0
        for doc in docs:
            digest = hashlib.sha256((doc.content or "").encode("utf-8")).hexdigest()
            if (doc.id, digest) in known_hashes:
                skipped += 1
            else:
                changed.append(doc)
        return changed, skipped

    def execute_export(self) -> list[str]:  # noqa: C901, PLR0911, PLR0912, PLR0915
        """Execute simultaneous exports to all selected destinations."""
        docs = self.collect_documents()
        if not docs:
            self._set_export_warning(
                "No sources available to export. Stage sources on Screen 1 first."
            )
            return []

        if self._blocks_over_notebooklm_limit():
            self._set_export_warning(
                f"{len(self.wizard_state.compacted_bundles)} bundles exceed Google "
                "NotebookLM's 50-source limit. Confirm the >50 bundle warning before syncing.",
                color=self._palette().warning,
            )
            return []

        if self.sync_mode == "DRY_RUN":
            bundle_count = len(self.wizard_state.compacted_bundles) or len(docs)
            targets: list[str] = []
            if self.dest_disk_only:
                targets.append("Disk Only")
            if self.dest_obsidian:
                targets.append("Obsidian")
            if self.dest_cloud_backup:
                targets.append("Cloud Backup")
            if self.dest_local_rag:
                targets.append("Local RAG")
            if self.dest_notebooklm:
                targets.append("NotebookLM")
            if self.dest_anythingllm:
                targets.append("AnythingLLM")
            targets_label = ", ".join(targets) or "none selected"
            summary = (
                f"Dry Run preview: {bundle_count} bundle(s) ({len(docs)} source(s)) "
                f"would sync to {targets_label}. No files uploaded or ledger updated."
            )
            self._export_feedback_text.value = summary
            self._export_feedback_text.color = ft.Colors.PRIMARY
            self._dismiss_export_alert()
            self._set_status(summary, is_error=False, severity="info")
            self.update_page()
            return [f"Dry Run ({len(docs)} source(s), {bundle_count} bundle(s))"]

        skipped_count = 0
        if self.sync_mode == "INCREMENTAL":
            docs, skipped_count = self._filter_incremental_docs(docs)
            if not docs:
                summary = (
                    f"Incremental sync: skipped {skipped_count} unchanged source(s); "
                    "nothing new to export."
                )
                self._export_feedback_text.value = summary
                self._export_feedback_text.color = self._palette().success
                self._dismiss_export_alert()
                self._set_status(summary, is_error=False, severity="success")
                self.update_page()
                return [f"Skipped {skipped_count} unchanged"]

        try:
            cfg = self.config_store.load()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, self._export_feedback_text)
            return []
        results: list[str] = []

        if self.dest_disk_only:
            results.append("Disk Only")

        if self.dest_obsidian:
            res = self._export_to_obsidian(docs, cfg)
            results.append(res)
            if self._is_export_warning(res):
                self._set_export_warning(res)
                return results

        if self.dest_cloud_backup:
            res = self._export_to_cloud_backup(docs, cfg)
            results.append(res)
            if self._is_export_warning(res):
                self._set_export_warning(res)
                return results

        if self.dest_local_rag:
            results.append(self._export_to_local_rag(docs, cfg))

        if self.dest_notebooklm:
            results.append(self._export_to_target_pipeline(docs, cfg, "NotebookLM"))

        if self.dest_anythingllm:
            results.append(self._export_to_target_pipeline(docs, cfg, "AnythingLLM"))

        self._record_ledger_links(docs, results)
        has_warning = any(self._is_export_warning(r) for r in results)
        skipped_note = f" ({skipped_count} unchanged skipped)" if skipped_count else ""
        summary = (
            f"Export finished with warnings: {', '.join(results)}{skipped_note}"
            if has_warning
            else f"Export completed: {', '.join(results)}{skipped_note}"
        )
        if has_warning:
            self._export_feedback_text.value = (
                f"Export finished with warnings{skipped_note} -- see Sync Warning above."
            )
            self._export_feedback_text.color = self._palette().warning
            self._show_export_alert(
                summary,
                severity="warning",
                show_nlm_signin=self.state.auth_required and self.dest_notebooklm,
            )
            self._set_status(
                f"Export finished with warnings{skipped_note}.",
                is_error=True,
                severity="warning",
            )
        else:
            self._export_feedback_text.value = summary
            self._export_feedback_text.color = self._palette().success
            self._dismiss_export_alert()
            self._set_status(summary, is_error=False, severity="success")
        self.update_page()
        return results

    def _record_ledger_links(self, docs: list[SourceDocument], results: list[str]) -> None:
        if not any(not self._is_export_warning(r) for r in results):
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
            r.startswith("NotebookLM") and not self._is_export_warning(r) for r in results
        ):
            target_types.append("notebooklm")
        if self.dest_anythingllm and any(
            r.startswith("AnythingLLM") and not self._is_export_warning(r) for r in results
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
                try:
                    ledger_svc.commit_export_mapping(
                        notebook_slug=dest_slug,
                        target_type=target_type,
                        entries=entries,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed updating sync ledger for %s: %s", target_type, exc)
                    self._set_status(
                        f"Export succeeded, but sync ledger update failed for {target_type}: {exc}",
                        is_error=True,
                    )

    def _on_execute_export_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.coordinator.run_background_task(
            self.execute_export,
            page=getattr(self, "page", None),
        )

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
            msg = f"Auto-update schedule registered: {freq} via {adapter.backend_name}"
            self._schedule_feedback_text.value = msg
            self._schedule_feedback_text.color = self._palette().success
            self._set_status(msg)
            self.update_page()
            return status

    def _on_register_schedule_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.schedule_frequency = str(self._schedule_freq_dd.value or "daily")
        self.register_schedule(self.schedule_frequency)

    # --- Sub-panel Builders (Screen 1) ---

    def _filter_picked_supported_paths(self, paths: list[str]) -> list[str]:
        """Partition picked paths into supported strings and skipped unsupported files."""
        cleaned: list[str] = []
        skipped_paths: list[Path] = []
        for p in paths:
            if not p or not (trimmed := p.strip()):
                continue
            if Path(trimmed).suffix.lower() in SUPPORTED_EXTENSIONS:
                cleaned.append(trimmed)
            else:
                skipped_paths.append(Path(trimmed))
        if skipped_paths:
            self._skipped_placeholders = list(skipped_paths)
            self._skipped_reasons = [
                SkippedFileEntry(
                    path=sp,
                    category="unsupported_extension",
                    reason=format_skip_reason(sp, "unsupported_extension"),
                )
                for sp in skipped_paths
            ]
            self._sync_onedrive_placeholder_banner()
            if not cleaned:
                self._set_status("Skipped unsupported file(s).")
                self.update_page()
        return cleaned

    def _pick_files_for_scan(self, target_field: ft.TextField, title: str) -> None:
        """Open a multi-select file picker and stage chosen files into target_field."""
        allowed_exts = sorted(ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS)

        def _on_files_picked(paths: list[str]) -> None:
            cleaned = self._filter_picked_supported_paths(paths)
            if not cleaned:
                return
            target_field.value = "; ".join(cleaned) if len(cleaned) > 1 else cleaned[0]
            target_field.error = None
            self.update_page()
            if target_field is self._file_path_field:
                self._on_scan_files_clicked()

        app_pick_files = getattr(self.app, "pick_files", None)
        if callable(app_pick_files):
            app_pick_files(
                title,
                _on_files_picked,
                allowed_extensions=allowed_exts,
                allow_multiple=True,
                on_error=self.record_error,
            )
            return

        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            try:
                files = await picker.pick_files(
                    dialog_title=title,
                    file_type=ft.FilePickerFileType.CUSTOM,
                    allowed_extensions=allowed_exts,
                    allow_multiple=True,
                )
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc)
            else:
                picked = [str(f.path) for f in (files or []) if getattr(f, "path", None)]
                _on_files_picked(picked)

        page.run_task(_pick)

    def _build_files_panel(self) -> ft.Control:
        browse_btn = ft.OutlinedButton(
            content="Browse...",
            icon=ft.Icons.FOLDER_OPEN,
            tooltip="Open in-app browser to select files and folders",
            on_click=lambda _e: self.open_mixed_file_browser(),
        )
        setattr(browse_btn, "semantics_label", "Browse files or folder")  # noqa: B010
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self._file_path_field,
                        browse_btn,
                    ],
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                self._onedrive_placeholder_banner,
                self._file_scan_progress_bar,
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
        auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
            config_store=self.config_store
        )
        auth_status = auth_mgr.get_status("notebooklm")
        is_connected = auth_status.status == "connected" and not self.state.auth_required
        palette = self._palette()
        auth_note = (
            "NotebookLM session ready."
            if is_connected
            else "Sign in to Google NotebookLM before pushing."
        )
        nlm_controls: list[ft.Control] = [
            ft.Text(
                auth_note,
                size=12,
                color=palette.success if is_connected else palette.warning,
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
                                        color=palette.warning,
                                        size=18,
                                    ),
                                    ft.Text(
                                        f"NotebookLM 50-Source Limit Warning: {bundle_count} "
                                        "bundles exceed the 50-source limit per notebook.",
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=palette.warning,
                                    ),
                                ],
                                spacing=SPACING_S,
                                wrap=True,
                            ),
                            self._nlm_over_50_confirm_chk,
                        ],
                        spacing=SPACING_XS,
                    ),
                    bgcolor=palette.warning_bg,
                    border=ft.Border.all(1, palette.warning),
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
        if self._pending_nlm_auth_retry:
            self._pending_nlm_auth_retry = False
            self._set_status(
                "Signed in to Google NotebookLM. Completing your pending sync...",
                is_error=False,
                severity="success",
            )

            def _after_retry(results: list[str]) -> None:
                has_warning = any(self._is_export_warning(r) for r in results)
                if results and not has_warning:
                    self._show_export_alert(
                        f"Signed in and synced: {', '.join(results)}",
                        severity="success",
                    )
                self.update_page()

            self.coordinator.run_background_task(
                self.execute_export,
                page=getattr(self, "page", None),
                on_complete=_after_retry,
            )
            return
        self._show_export_alert(
            "Signed in to Google NotebookLM. Click Retry Sync to NotebookLM "
            "to upload your staged content.",
            severity="success",
            show_nlm_retry=True,
        )
        self._set_status("Signed in to Google NotebookLM.", is_error=False, severity="success")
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
                ft.Container(
                    content=self._candidate_container,
                    padding=ft.Padding.only(bottom=SPACING_XL),
                ),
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
                                self._ingestion_mode_helper_text,
                                ft.Row(
                                    controls=[
                                        ft.Icon(
                                            ft.Icons.CHECK_CIRCLE_OUTLINE,
                                            size=16,
                                            color=ft.Colors.PRIMARY,
                                        ),
                                        ft.Text(
                                            "Always saves normalized Markdown to your "
                                            "local Source Library.",
                                            size=12,
                                            color=ft.Colors.ON_SURFACE_VARIANT,
                                        ),
                                    ],
                                    spacing=SPACING_XS,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Row(
                                    controls=[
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
                    content=ft.Column(
                        controls=[
                            self._audit_blocking_banner,
                            ft.Container(
                                content=ft.Column(
                                    controls=[
                                        self._step3_progress,
                                        self._export_alert_container,
                                        self._export_feedback_text,
                                    ],
                                    spacing=SPACING_S,
                                ),
                                padding=ft.Padding.only(
                                    left=SPACING_M, right=SPACING_M, bottom=SPACING_M
                                ),
                            ),
                        ],
                        spacing=0,
                    )
                ),
                ft.Card(
                    content=ft.Container(
                        content=self._build_preview_bundle_inspector(),
                        padding=SPACING_M,
                    )
                ),
                ft.Container(
                    content=ft.Card(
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
                    padding=ft.Padding.only(bottom=SPACING_XL),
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
                    ft.Row(
                        controls=[self._mode_switcher],
                        scroll=ft.ScrollMode.AUTO,
                    ),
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
        if self.wizard_mode == "browse_library":
            self._step_indicator_text.value = "Browse Local Library"
            self._helper_text.value = (
                "Filter previously imported bundles and re-sync directly to destinations."
            )
            self._active_screen_host.content = self._build_browse_library_mode_panel()
        self._built_control = self._root_control
        return self._root_control

    # --- Capability 46: Mixed Browser, Browse Local Library & Shared BundleInspector ---

    def _init_cap46_controls(self) -> None:
        self.wizard_mode: Literal["add_sources", "browse_library"] = "add_sources"
        self.library_resync_state = LibraryResyncState()
        self._skipped_reasons: list[SkippedFileEntry] = []
        self._step2_bundle_inspector = BundleInspector(
            (),
            page=self.page,
            palette=self._palette(),
            mode_label="step2_preview",
            embedded_in_scroll=True,
        )
        self._preview_bundle_inspector = BundleInspector(
            (),
            page=self.page,
            palette=self._palette(),
            mode_label="preview",
            embedded_in_scroll=True,
        )
        self._library_bundle_inspector = BundleInspector(
            (),
            page=self.page,
            palette=self._palette(),
            on_selection_change=self._on_resync_selection_changed,
            mode_label="library_resync",
            embedded_in_scroll=True,
        )
        self._mode_switcher = ft.SegmentedButton(
            selected=["add_sources"],
            allow_multiple_selection=False,
            allow_empty_selection=False,
            segments=[
                ft.Segment(
                    value="add_sources",
                    label=ft.Text("Add New Sources"),
                    icon=ft.Icon(ft.Icons.ADD_CIRCLE_OUTLINE),
                ),
                ft.Segment(
                    value="browse_library",
                    label=ft.Text("Browse Local Library"),
                    icon=ft.Icon(ft.Icons.LIBRARY_BOOKS_OUTLINED),
                ),
            ],
            on_change=self._on_mode_switcher_changed,
        )
        self._resync_location_field = ft.TextField(
            label="Folder / path prefix",
            hint_text="e.g. research/",
            dense=True,
            width=220,
            on_change=self._on_resync_location_changed,
        )
        self._resync_count_badge = ft.Text(
            "Showing 0 of 0 bundles",
            size=12,
            weight=ft.FontWeight.W_600,
        )
        self._resync_status_text = ft.Text("", size=12)
        self._resync_auth_card_container = ft.Container(visible=False)
        self._resync_library_entries: list[SourceLibraryEntry] = []
        self._resync_filtered_entries: list[SourceLibraryEntry] = []

    def _on_mode_switcher_changed(self, e: Any) -> None:  # noqa: ANN401
        raw = getattr(getattr(e, "control", None), "selected", None)
        mode_val = "add_sources"
        if isinstance(raw, list | set | tuple) and raw:
            mode_val = str(next(iter(raw)))
        elif isinstance(raw, str) and raw:
            mode_val = raw
        if mode_val == "browse_library":
            self.set_wizard_mode("browse_library")
        else:
            self.set_wizard_mode("add_sources")

    def set_wizard_mode(self, mode: Literal["add_sources", "browse_library"]) -> None:
        """Switch between Add New Sources and Browse Local Library without losing staged items."""
        self.wizard_mode = mode
        self._mode_switcher.selected = [mode]
        if mode == "browse_library":
            self._step_indicator_text.value = "Browse Local Library"
            self._helper_text.value = (
                "Filter previously imported bundles and re-sync directly to destinations."
            )
            self._active_screen_host.content = self._build_browse_library_mode_panel()
        else:
            step = self.wizard_state.current_step
            if step == _STEP_MAX - 1:
                self._step_indicator_text.value = "Step 2 of 3: Clean, Compact & Inspect"
                self._active_screen_host.content = self._build_screen2()
            elif step == _STEP_MAX:
                self._step_indicator_text.value = "Step 3 of 3: Choose Destinations & Sync"
                self._active_screen_host.content = self._build_screen3()
            else:
                self._step_indicator_text.value = "Step 1 of 3: Choose Sources"
                self._active_screen_host.content = self._build_screen1()
        self._apply_mounted_update(self._mode_switcher)
        self._apply_mounted_update(self._step_indicator_text)
        self._apply_mounted_update(self._helper_text)
        self._apply_mounted_update(self._active_screen_host)

    def open_mixed_file_browser(
        self,
        *,
        start_dir: Path | None = None,
        run_async: bool = True,
    ) -> MixedFilesystemBrowserDialog:
        """Open the custom in-app mixed files & folders browser dialog."""

        def _handle_confirm(selected_paths: list[Path]) -> None:
            self._on_mixed_browser_confirmed(
                selected_paths,
                include_subfolders=dialog.state.include_subfolders,
            )

        dialog = MixedFilesystemBrowserDialog(
            start_dir=start_dir,
            page=self.page,
            palette=self._palette(),
            on_confirm=_handle_confirm,
            run_async=run_async,
        )
        dialog.open()
        return dialog

    @staticmethod
    def _format_scan_progress_message(  # noqa: PLR0913
        *,
        file_index: int,
        total_files: int,
        filename: str,
        page_index: int | None = None,
        total_pages: int | None = None,
        elapsed_seconds: float | None = None,
        scanned_hint: bool = False,
    ) -> str:
        """Build a plain-English file/page progress line with elapsed time and optional hint."""
        parts = [f"Processing {file_index}/{total_files}: {filename}"]
        if page_index is not None and total_pages is not None and total_pages > 0:
            parts.append(f"(page {page_index}/{total_pages})")
        msg = " ".join(parts)
        if elapsed_seconds is not None and elapsed_seconds >= 0:
            msg = f"{msg} - {round(elapsed_seconds)}s elapsed"
        if scanned_hint:
            msg = (
                f"{msg}. Scanned PDF detected; enable 'Upload original PDF directly' "
                "to skip slow text extraction."
            )
        return msg

    def _update_file_scan_progress(self, *, fraction: float | None, message: str) -> None:
        self._file_scan_progress_bar.value = (
            max(0.0, min(1.0, fraction)) if fraction is not None else None
        )
        self._file_scan_progress_bar.visible = True
        self._file_scan_status.value = message
        self._apply_mounted_update(self._file_scan_progress_bar)
        self._apply_mounted_update(self._file_scan_status)

    def _reset_file_scan_progress(self, *, status_text: str = "") -> None:
        self._file_scan_progress_bar.value = 0.0
        self._file_scan_progress_bar.visible = False
        self._file_scan_status.value = status_text
        self._apply_mounted_update(self._file_scan_progress_bar)
        self._apply_mounted_update(self._file_scan_status)

    def _on_cancel_file_scan(self) -> None:
        self._file_scan_cancelled = True
        self._reset_file_scan_progress(status_text="Scan cancelled.")

    def _on_mixed_browser_confirmed(  # noqa: C901
        self,
        selected_paths: list[Path],
        *,
        include_subfolders: bool = True,
    ) -> None:
        if not selected_paths:
            return
        self._file_scan_cancelled = False
        paths_snapshot = list(selected_paths)
        total_items = len(paths_snapshot)
        started_at = time.monotonic()
        self._file_path_field.value = str(paths_snapshot[0])
        self._update_file_scan_progress(
            fraction=0.0 if total_items > 1 else None,
            message=self._format_scan_progress_message(
                file_index=1,
                total_files=total_items,
                filename=paths_snapshot[0].name or str(paths_snapshot[0]),
                elapsed_seconds=0.0,
            ),
        )
        self._apply_mounted_update(self._file_path_field)

        def _worker() -> tuple[int, list[Path], list[SkippedFileEntry]]:
            before_count = len(self.state.candidate_sources)
            all_placeholders: list[Path] = []
            all_reasons: list[SkippedFileEntry] = []
            seen_placeholders: set[Path] = set()
            seen_reasons: set[tuple[Path, str]] = set()
            for idx, target in enumerate(paths_snapshot, start=1):
                if getattr(self, "_file_scan_cancelled", False):
                    break
                elapsed = time.monotonic() - started_at
                self._update_file_scan_progress(
                    fraction=(idx - 1) / total_items if total_items > 0 else None,
                    message=self._format_scan_progress_message(
                        file_index=idx,
                        total_files=total_items,
                        filename=target.name or str(target),
                        elapsed_seconds=elapsed,
                        scanned_hint=target.suffix.lower() == ".pdf" and elapsed >= 5.0,  # noqa: PLR2004
                    ),
                )
                self._scan_files_worker(
                    str(target),
                    include_subfolders=include_subfolders,
                )
                for placeholder in self._skipped_placeholders:
                    if placeholder not in seen_placeholders:
                        seen_placeholders.add(placeholder)
                        all_placeholders.append(placeholder)
                for reason in self._skipped_reasons:
                    key = (reason.path, reason.category)
                    if key not in seen_reasons:
                        seen_reasons.add(key)
                        all_reasons.append(reason)
            added_total = max(0, len(self.state.candidate_sources) - before_count)
            return added_total, all_placeholders, all_reasons

        def _on_complete(result: tuple[int, list[Path], list[SkippedFileEntry]]) -> None:
            added_total, all_placeholders, all_reasons = result
            self._skipped_placeholders = all_placeholders
            self._skipped_reasons = all_reasons
            self.invalidate_compaction()
            self._sync_onedrive_placeholder_banner()
            self._update_candidate_list()
            total = len(self.state.candidate_sources)
            msg = (
                f"Scanned {len(paths_snapshot)} selected item(s) "
                f"({added_total} newly added, {total} total staged)."
            )
            self._reset_file_scan_progress(status_text=msg)
            self._set_status(msg)
            self._apply_mounted_update(self._onedrive_placeholder_banner)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self._reset_file_scan_progress()
            self.record_error(exc, self._file_scan_status)
            self._apply_mounted_update(self._file_scan_status)

        self.coordinator.run_background_task(
            _worker,
            page=self.page,
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def set_library_entries_for_resync(self, entries: list[SourceLibraryEntry]) -> None:
        """Inject or load local Source Library entries for Browse Local Library mode."""
        self._resync_library_entries = list(entries)
        self._apply_resync_filters()

    def clear_library_filters(self) -> None:
        """Reset all Browse Local Library metadata filter chips and location prefix."""
        rs = self.library_resync_state
        rs.original_start = None
        rs.original_end = None
        rs.processed_start = None
        rs.processed_end = None
        rs.location_prefix = ""
        rs.origins.clear()
        rs.content_types.clear()
        self._resync_location_field.value = ""
        self._apply_resync_filters()
        if self.wizard_mode == "browse_library":
            self._active_screen_host.content = self._build_browse_library_mode_panel()
            self._apply_mounted_update(self._active_screen_host)

    def _on_resync_location_changed(self, e: Any) -> None:  # noqa: ANN401
        val = str(getattr(getattr(e, "control", None), "value", "") or "")
        self.library_resync_state.location_prefix = val
        self._apply_resync_filters()

    def _on_resync_selection_changed(self, selected_ids: set[str]) -> None:
        self.library_resync_state.selected_bundle_ids = set(selected_ids)

    def _load_library_entries_if_needed(self) -> list[SourceLibraryEntry]:
        if self._resync_library_entries:
            return self._resync_library_entries
        lib_svc = getattr(self.app, "source_library_service", None)
        if lib_svc is not None and hasattr(lib_svc, "scan_library"):
            with contextlib.suppress(Exception):
                root = getattr(self.state, "source_library_dir", None)
                if root:
                    self._resync_library_entries = list(lib_svc.scan_library(root))
        return self._resync_library_entries

    def _apply_resync_filters(self) -> list[SourceLibraryEntry]:
        all_entries = self._load_library_entries_if_needed()
        rs = self.library_resync_state
        criteria = SourceFilterCriteria(
            original_start=rs.original_start,
            original_end=rs.original_end,
            processed_start=rs.processed_start,
            processed_end=rs.processed_end,
            location_prefix=rs.location_prefix,
            origins=tuple(sorted(rs.origins)),
            content_types=tuple(sorted(rs.content_types)),
        )
        svc = SourceLibraryService()
        try:
            filtered = svc.filter_and_sort(all_entries, criteria)
        except ValidationError as exc:
            rs.status_message = sanitize_plain_english(str(exc))
            filtered = []
        self._resync_filtered_entries = filtered
        self._resync_count_badge.value = f"Showing {len(filtered)} of {len(all_entries)} bundles"
        summaries = [self._entry_to_bundle_summary(e) for e in filtered]
        self._library_bundle_inspector.set_palette(self._palette())
        self._library_bundle_inspector.update_bundles(summaries)
        self._apply_mounted_update(self._resync_count_badge)
        return filtered

    def _build_bundle_summaries_from_compacted(self) -> list[BundleSummary]:  # noqa: C901, PLR0912
        """Convert staged compacted bundles into shared BundleSummary view models."""
        doc_by_id: dict[str, SourceDocument] = {
            doc.id: doc for doc in getattr(self.state, "extracted_documents", ()) if doc.id
        }
        cand_by_id: dict[str, dict[str, Any]] = {}
        for attr in ("candidate_sources", "discovered_candidates"):
            for cand in getattr(self.state, attr, ()) or ():
                if isinstance(cand, dict) and cand.get("id"):
                    cand_by_id.setdefault(str(cand["id"]), cand)

        nb_block_re = re.compile(
            r'<!--\s*nb-source:start\s+[^>]*id="([^"]+)"[^>]*-->(.*?)<!--\s*nb-source:end\b[^>]*-->',
            re.DOTALL | re.IGNORECASE,
        )

        summaries: list[BundleSummary] = []
        for idx, bundle in enumerate(self.wizard_state.compacted_bundles, start=1):
            raw_content = str(getattr(bundle, "content", "") or "")
            raw_title = str(getattr(bundle, "title", "") or f"Bundle {idx}")
            raw_id = str(getattr(bundle, "id", "") or f"bundle_{idx}")
            words = len(raw_content.split())
            comp_hash = getattr(bundle, "composite_hash", None)
            sha256_val = str(
                getattr(comp_hash, "hash_value", "") or getattr(bundle, "payload_hash", "") or ""
            )

            embedded_by_id: dict[str, str] = {}
            for match in nb_block_re.finditer(raw_content):
                embedded_by_id[match.group(1)] = match.group(2)

            member_ids = tuple(getattr(bundle, "source_ids", ()) or ())
            if not member_ids and embedded_by_id:
                member_ids = tuple(embedded_by_id.keys())

            file_entries: list[BundleFileEntry] = []
            for sid in member_ids:
                doc = doc_by_id.get(sid)
                cand = cand_by_id.get(sid, {})
                orig_path = str(
                    cand.get("path_or_url")
                    or cand.get("path")
                    or (doc.url if doc else "")
                    or (doc.metadata.source_url if doc and doc.metadata else "")
                    or ""
                )
                if orig_path:
                    basename = Path(orig_path.split("?", 1)[0]).name or str(
                        (doc.title if doc else "") or cand.get("title") or sid
                    )
                else:
                    raw_name = str((doc.title if doc else "") or cand.get("title") or sid)
                    basename = (
                        Path(raw_name).name if ("/" in raw_name or "\\" in raw_name) else raw_name
                    )

                member_raw = (
                    (doc.content if doc else "")
                    or str(cand.get("content") or "")
                    or embedded_by_id.get(sid, "")
                )
                clean_body = strip_bundle_framing(member_raw)
                content_type = str(
                    (doc.metadata.content_type if doc and doc.metadata else "")
                    or cand.get("file_type")
                    or (Path(basename).suffix.lstrip(".") if Path(basename).suffix else "")
                    or "markdown"
                )
                file_size_bytes: int | None = None
                if orig_path:
                    with contextlib.suppress(OSError):
                        p_obj = Path(orig_path)
                        if p_obj.is_file():
                            file_size_bytes = p_obj.stat().st_size
                page_count_raw = cand.get("page_count")
                page_count = int(page_count_raw) if isinstance(page_count_raw, int) else None
                transcription_tier = str(cand.get("transcription_tier") or "").strip()
                member_sha = ""
                if doc is not None and getattr(doc, "content_hash", None) is not None:
                    member_sha = str(getattr(doc.content_hash, "hash_value", "") or "")
                file_entries.append(
                    BundleFileEntry(
                        file_id=sid,
                        filename=basename,
                        content_type=content_type,
                        word_count=len(clean_body.split()),
                        markdown_content=clean_body or f"# {basename}\n\nReady to sync.",
                        plain_text=clean_body,
                        is_low_yield=bool(cand.get("low_yield_pdf")),
                        sha256=member_sha or sha256_val,
                        mime_type=f"text/{content_type}"
                        if content_type in ("markdown", "plain")
                        else content_type,
                        internal_path=orig_path,
                        source_path=orig_path,
                        file_size_bytes=file_size_bytes,
                        page_count=page_count,
                        transcription_tier=transcription_tier,
                    )
                )

            if not file_entries:
                clean_bundle = strip_bundle_framing(raw_content)
                file_entries.append(
                    BundleFileEntry(
                        file_id=f"{raw_id}_md",
                        filename=f"{sanitize_notebook_slug(raw_title)}.md",
                        content_type="markdown",
                        word_count=len(clean_bundle.split()) or words,
                        markdown_content=clean_bundle or f"# {raw_title}\n\nReady to sync.",
                        plain_text=clean_bundle,
                        sha256=sha256_val,
                        mime_type="text/markdown",
                        internal_path=str(getattr(bundle, "url", "") or ""),
                    )
                )

            summaries.append(
                BundleSummary(
                    bundle_id=raw_id,
                    title=raw_title,
                    created_date="New",
                    added_date="Staged",
                    word_count=words,
                    tags=(),
                    source_origin_label="Add New Sources",
                    source_origin_icon="local_folder",
                    synced_targets=("Local Library",),
                    slug=sanitize_notebook_slug(raw_title),
                    files=tuple(file_entries),
                )
            )
        return summaries

    def _build_preview_bundle_inspector(self) -> ft.Control:
        """Build the shared BundleInspector for newly built bundles on Screen 3."""
        summaries = self._build_bundle_summaries_from_compacted()
        self._preview_bundle_inspector.set_palette(self._palette())
        self._preview_bundle_inspector.update_bundles(summaries)
        return self._preview_bundle_inspector.build()

    @staticmethod
    def _entry_to_bundle_summary(entry: SourceLibraryEntry) -> BundleSummary:
        content = ""
        with contextlib.suppress(OSError, UnicodeDecodeError):
            content = SourceLibraryService.read_text_file(
                entry.path, encoding="utf-8", errors="replace"
            )
        clean_content = strip_bundle_framing(content)
        orig_location = str(entry.original_source_location or "")
        display_filename = (
            Path(orig_location.split("?", 1)[0]).name or entry.path.name
            if orig_location
            else entry.path.name
        )
        file_size_bytes: int | None = None
        with contextlib.suppress(OSError):
            if entry.path.is_file():
                file_size_bytes = entry.path.stat().st_size
        file_entry = BundleFileEntry(
            file_id=entry.source_id,
            filename=display_filename,
            content_type=entry.original_content_type or "markdown",
            word_count=entry.word_count,
            markdown_content=clean_content or f"# {entry.title}\n\nNo preview text available.",
            plain_text=clean_content,
            is_low_yield=entry.extraction_quality == "low_yield",
            sha256=entry.file_sha256,
            mime_type=entry.original_content_type or "text/markdown",
            internal_path=str(entry.path),
            source_path=orig_location,
            file_size_bytes=file_size_bytes,
            modified_date=entry.original_timestamp[:10] if entry.original_timestamp else "",
        )
        targets = tuple(entry.linked_notebooks) if entry.linked_notebooks else ("Local Library",)
        return BundleSummary(
            bundle_id=entry.source_id,
            title=entry.title or entry.path.stem,
            created_date=entry.original_timestamp[:10] if entry.original_timestamp else "Unknown",
            added_date=entry.processed_timestamp[:10] if entry.processed_timestamp else "Unknown",
            word_count=entry.word_count,
            tags=tuple(entry.tags),
            source_origin_label=entry.original_source_location or "Local Folder",
            source_origin_icon="local_folder",
            synced_targets=targets,
            slug=entry.source_id,
            files=(file_entry,),
        )

    def sync_selected_library_bundles(self) -> bool:
        """Route selected local library bundles directly to destinations with skip_import=True."""
        rs = self.library_resync_state
        selected = sorted(
            rs.selected_bundle_ids or self._library_bundle_inspector.state.selected_bundle_ids
        )
        if not selected:
            rs.status_message = "Select at least one bundle to sync."
            self._resync_status_text.value = rs.status_message
            self._apply_mounted_update(self._resync_status_text)
            return False
        targets = sorted(rs.selected_targets) or ["AnythingLLM"]
        if "Google NotebookLM" in targets and getattr(self.state, "auth_required", False):
            rs.auth_recovery_required = True
            rs.pending_resync_resume = True
            rs.status_message = "Sign in to Google NotebookLM to resume syncing selected bundles."
            self._resync_status_text.value = rs.status_message
            self._render_resync_auth_card()
            self._apply_mounted_update(self._resync_status_text)
            self._apply_mounted_update(self._resync_auth_card_container)
            return False

        rs.auth_recovery_required = False
        rs.pending_resync_resume = False
        sync_fn = getattr(self.coordinator, "sync_library_bundles", None)
        if callable(sync_fn):
            sync_fn(selected, targets=targets, skip_import=True)
        rs.status_message = (
            f"Synced {len(selected)} bundle(s) to {', '.join(targets)} "
            "(no local Markdown files were re-imported)."
        )
        self._resync_status_text.value = rs.status_message
        self._render_resync_auth_card()
        self._apply_mounted_update(self._resync_status_text)
        self._apply_mounted_update(self._resync_auth_card_container)
        return True

    def complete_resync_auth_and_resume(self) -> bool:
        """Clear expired NotebookLM auth state and automatically resume pending re-sync."""
        self.state.auth_required = False
        rs = self.library_resync_state
        rs.auth_recovery_required = False
        if rs.pending_resync_resume:
            rs.pending_resync_resume = False
            return self.sync_selected_library_bundles()
        self._render_resync_auth_card()
        self._apply_mounted_update(self._resync_auth_card_container)
        return True

    def _render_resync_auth_card(self) -> None:
        rs = self.library_resync_state
        if not rs.auth_recovery_required:
            self._resync_auth_card_container.visible = False
            self._resync_auth_card_container.content = None
            return
        palette = self._palette()
        self._resync_auth_card_container.visible = True
        self._resync_auth_card_container.content = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.LOCK_OUTLINE, color=palette.warning, size=20),
                    ft.Column(
                        controls=[
                            ft.Text(
                                "Sign in to NotebookLM",
                                weight=ft.FontWeight.BOLD,
                                color=palette.warning,
                            ),
                            ft.Text(
                                "Your Google NotebookLM session has expired. "
                                "Sign in below and your selected bundles will sync automatically.",
                                size=12,
                                color=palette.on_surface_variant,
                            ),
                        ],
                        spacing=2,
                    ),
                    ft.FilledButton(
                        content="Sign in to NotebookLM",
                        icon=ft.Icons.LOGIN,
                        on_click=lambda _e: self.complete_resync_auth_and_resume(),
                    ),
                ],
                spacing=SPACING_S,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
            ),
            bgcolor=palette.warning_bg,
            border=ft.Border.all(1.5, palette.warning),
            border_radius=8,
            padding=SPACING_M,
        )

    def _toggle_origin_chip(self, origin_key: str, selected: bool) -> None:  # noqa: FBT001
        if selected:
            self.library_resync_state.origins.add(origin_key)
        else:
            self.library_resync_state.origins.discard(origin_key)
        self._apply_resync_filters()
        if self.wizard_mode == "browse_library":
            self._active_screen_host.content = self._build_browse_library_mode_panel()
            self._apply_mounted_update(self._active_screen_host)

    def _toggle_content_type_chip(self, ct_key: str, selected: bool) -> None:  # noqa: FBT001
        if selected:
            self.library_resync_state.content_types.add(ct_key)
        else:
            self.library_resync_state.content_types.discard(ct_key)
        self._apply_resync_filters()
        if self.wizard_mode == "browse_library":
            self._active_screen_host.content = self._build_browse_library_mode_panel()
            self._apply_mounted_update(self._active_screen_host)

    def _build_browse_library_mode_panel(self) -> ft.Control:
        palette = self._palette()
        all_entries = self._load_library_entries_if_needed()
        filtered = self._apply_resync_filters()
        rs = self.library_resync_state

        read_only_note = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=16, color=palette.info),
                    ft.Text(
                        "Normalized Markdown is already stored in your local Source Library.",
                        size=12,
                        color=palette.on_surface_variant,
                    ),
                ],
                spacing=SPACING_XS,
            ),
            padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=4),
        )

        origin_chips = [
            ft.Chip(
                label=ft.Text(label),
                selected=key in rs.origins,
                on_select=lambda e, k=key: self._toggle_origin_chip(
                    k,
                    bool(getattr(getattr(e, "control", None), "selected", False)),
                ),
            )
            for label, key in _RESYNC_ORIGIN_CHIPS
        ]
        type_chips = [
            ft.Chip(
                label=ft.Text(label),
                selected=key in rs.content_types,
                on_select=lambda e, k=key: self._toggle_content_type_chip(
                    k,
                    bool(getattr(getattr(e, "control", None), "selected", False)),
                ),
            )
            for label, key in _RESYNC_CONTENT_TYPE_CHIPS
        ]
        chip_bar = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text("Origin:", size=12, weight=ft.FontWeight.W_600),
                        *origin_chips,
                        self._resync_location_field,
                    ],
                    spacing=SPACING_XS,
                    run_spacing=SPACING_XS,
                    wrap=True,
                ),
                ft.Row(
                    controls=[
                        ft.Text("Type:", size=12, weight=ft.FontWeight.W_600),
                        *type_chips,
                    ],
                    spacing=SPACING_XS,
                    run_spacing=SPACING_XS,
                    wrap=True,
                ),
                ft.Row(
                    controls=[
                        self._resync_count_badge,
                        ft.TextButton(
                            content="Clear filters",
                            icon=ft.Icons.CLEAR_ALL,
                            on_click=lambda _e: self.clear_library_filters(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
            ],
            spacing=SPACING_XS,
        )

        self._render_resync_auth_card()

        if not all_entries:
            body_area: ft.Control = ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Icon(
                            ft.Icons.LIBRARY_BOOKS_OUTLINED,
                            size=40,
                            color=palette.on_surface_variant,
                        ),
                        ft.Text(
                            "Your local Source Library is empty.",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            "Import documents or folders first, then return here to re-sync them "
                            "to any destination without re-importing.",
                            size=12,
                            color=palette.on_surface_variant,
                        ),
                        ft.FilledButton(
                            content="Add New Sources",
                            icon=ft.Icons.ADD,
                            on_click=lambda _e: self.set_wizard_mode("add_sources"),
                        ),
                    ],
                    spacing=SPACING_S,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=SPACING_L,
            )
        elif not filtered:
            body_area = ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Icon(ft.Icons.SEARCH_OFF, size=40, color=palette.on_surface_variant),
                        ft.Text(
                            "No bundles match your current filters.",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            "Try adjusting or clearing the active filter chips to see all "
                            f"{len(all_entries)} imported bundle(s).",
                            size=12,
                            color=palette.on_surface_variant,
                        ),
                        ft.OutlinedButton(
                            content="Clear filters",
                            icon=ft.Icons.CLEAR_ALL,
                            on_click=lambda _e: self.clear_library_filters(),
                        ),
                    ],
                    spacing=SPACING_S,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=SPACING_L,
            )
        else:
            body_area = self._library_bundle_inspector.build()

        sync_footer = ft.Row(
            controls=[
                ft.FilledButton(
                    content="Sync Selected Bundles",
                    icon=ft.Icons.SYNC,
                    on_click=lambda _e: self.sync_selected_library_bundles(),
                ),
                self._resync_status_text,
            ],
            spacing=SPACING_S,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        return ft.Column(
            controls=[
                read_only_note,
                chip_bar,
                self._resync_auth_card_container,
                body_area,
                sync_footer,
            ],
            spacing=SPACING_S,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )


def build_add_sync_wizard_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Build and return the Flet UI control tree for Add & Sync Sources."""
    return AddSyncWizardView(app).build()
