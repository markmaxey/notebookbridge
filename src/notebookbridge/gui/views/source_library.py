"""Passive Source Library view component for NotebookBridge GUI.

Provides metadata search, date/location/content-type filtering, column sorting,
dynamic selection totals, and batch actions (Add to Notebook, Remove from Notebook, Delete Locally).
"""

from __future__ import annotations

import contextlib
import logging
import threading
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

import flet as ft

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.state import (
    FriendlyErrorTranslator,
    SourceLibraryFilterState,
    UseCaseDestination,
)
from notebookbridge.gui.targets import build_target_provider
from notebookbridge.gui.theme import (
    SPACING_L,
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    get_semantic_palette,
    resolve_is_dark,
    with_semantics,
)
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
)
from notebookbridge.services.sync_ledger import SyncLedgerService

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.domain.target import TargetProvider

logger = logging.getLogger(__name__)

MAX_PREVIEW_ITEMS: Final[int] = 5

DATE_FIELDS: Final[list[tuple[str, str]]] = [
    ("original_timestamp", "Original Timestamp"),
    ("processed_timestamp", "Processed Timestamp"),
]

SORT_COLUMNS: Final[list[tuple[str, str]]] = [
    ("title", "Title"),
    ("original_timestamp", "Original Timestamp"),
    ("processed_timestamp", "Processed Timestamp"),
    ("word_count", "Word Count"),
    ("original_content_type", "Content Type"),
]


class SourceLibraryView:
    """Presentation view for local Markdown Source Library."""

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app: Any = app
        self._entries: list[SourceLibraryEntry] = []
        self._filtered_entries: list[SourceLibraryEntry] = []
        self._selected_entry_ids: set[str] = set()
        self._built_control: ft.Control | None = None
        self._is_refreshing: bool = False
        self._is_mutating: bool = False

        self.filter_state = SourceLibraryFilterState()

        # Initialize controls
        self._init_filter_controls()
        self._init_action_controls()
        self._init_table_controls()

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
    def source_library_service(self) -> SourceLibraryService:
        """Return SourceLibraryService from host app or fallback."""
        svc = getattr(self.app, "source_library_service", None)
        if isinstance(svc, SourceLibraryService):
            return svc
        fallback = SourceLibraryService()
        self.app.source_library_service = fallback
        return fallback

    def _input_width(self, desktop: int = 220, mobile: int = 200) -> int:
        ff = str(getattr(self.app, "form_factor", "DESKTOP")).upper()
        return mobile if ff == "MOBILE" else desktop

    def on_form_factor_changed(self, form_factor: str) -> None:
        """Update explicit filter widths when viewport crosses desktop/mobile threshold."""
        is_mobile = str(form_factor).strip().upper() == "MOBILE"
        self._search_field.width = 200 if is_mobile else 240
        self._linked_notebook_dd.width = 200 if is_mobile else 220
        for ctrl in (
            self._date_field_dd,
            self._content_type_dd,
            self._sort_by_dd,
        ):
            ctrl.width = 220 if is_mobile else 240
        for ctrl in (
            self._start_date_field,
            self._end_date_field,
            self._location_field,
        ):
            ctrl.width = 180
        if self._built_control is not None:
            self._apply_mounted_update(self._built_control)

    def _init_filter_controls(self) -> None:
        self._search_field = ft.TextField(
            label="Search Sources",
            hint_text="Filter by keyword, title, or path...",
            width=self._input_width(240, 200),
            on_submit=self._on_search_submitted,
        )
        self._start_date_field = ft.TextField(
            label="Start Date (YYYY-MM-DD)",
            hint_text="e.g. 2026-01-01",
            width=180,
            on_submit=self._on_filter_submitted,
        )
        self._end_date_field = ft.TextField(
            label="End Date (YYYY-MM-DD)",
            hint_text="e.g. 2026-12-31",
            width=180,
            on_submit=self._on_filter_submitted,
        )
        self._date_field_dd = ft.Dropdown(
            label="Date Filter By",
            value="original_timestamp",
            options=[ft.dropdown.Option(k, v) for k, v in DATE_FIELDS],
            width=self._input_width(240, 220),
            on_select=self._on_filter_submitted,
        )
        self._date_error_text = ft.Text(
            "Start date cannot be after end date",
            color=ft.Colors.ERROR,
            size=12,
            visible=False,
        )
        self._location_field = ft.TextField(
            label="Location Prefix",
            hint_text="e.g. docs/cpp",
            width=180,
            on_submit=self._on_filter_submitted,
        )
        self._content_type_dd = ft.Dropdown(
            label="Content Type",
            value="",
            options=[
                ft.dropdown.Option("", "All Content Types"),
                ft.dropdown.Option("text/markdown", "Markdown (.md)"),
                ft.dropdown.Option("application/pdf", "PDF (.pdf)"),
                ft.dropdown.Option("text/html", "Web HTML"),
            ],
            width=self._input_width(240, 220),
            on_select=self._on_filter_submitted,
        )
        self._linked_notebook_dd = ft.Dropdown(
            label="Linked Notebook",
            value="",
            options=[ft.dropdown.Option("", "All Notebooks")],
            width=self._input_width(220, 200),
            on_select=self._on_filter_submitted,
        )
        self._sort_by_dd = ft.Dropdown(
            label="Sort By",
            value="title",
            options=[ft.dropdown.Option(k, v) for k, v in SORT_COLUMNS],
            width=self._input_width(240, 220),
            on_select=self._on_filter_submitted,
        )
        self._sort_desc_chk = ft.Checkbox(
            label="Descending",
            value=False,
            on_change=self._on_sort_changed,
            tooltip="Sort order descending",
        )
        self._reset_filters_btn = ft.OutlinedButton(
            "Reset Filters",
            icon=ft.Icons.CLEAR_ALL,
            on_click=self._on_reset_filters_clicked,
            tooltip="Reset all filters to defaults",
        )

    def _init_action_controls(self) -> None:
        self._selection_totals_text = ft.Text(
            "Selected: 0 sources (0 words)",
            size=13,
            weight=ft.FontWeight.W_500,
        )
        self._add_to_notebooks_btn = ft.FilledButton(
            "Stage Selected Sources",
            icon=ft.Icons.ADD_TO_PHOTOS,
            on_click=self._on_add_to_notebooks_clicked,
            disabled=True,
            tooltip="Stage selected sources into Add & Sync Sources wizard",
        )
        self._remove_from_notebook_btn = ft.OutlinedButton(
            "Remove from Notebook",
            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
            on_click=self._on_remove_from_notebook_clicked,
            disabled=True,
            tooltip="Remove selected sources from linked remote notebook",
        )
        self._delete_locally_btn = ft.OutlinedButton(
            "Delete Locally",
            icon=ft.Icons.DELETE_OUTLINE,
            on_click=self._on_delete_locally_clicked,
            disabled=True,
            tooltip="Delete selected files from local disk",
        )
        self._also_remove_remote_chk = ft.Checkbox(
            label="Also remove from linked NotebookLM notebooks",
            value=False,
            tooltip="Also remove from linked NotebookLM notebooks",
        )
        self._delete_full_bundle_chk = ft.Checkbox(
            label="Also delete the entire compacted bundle if other sources in it are missing",
            value=False,
            tooltip="Delete entire compacted bundle if other sources in it are missing",
        )
        self._reconcile_btn = ft.OutlinedButton(
            "Reconcile",
            icon=ft.Icons.SYNC,
            on_click=self._on_reconcile_clicked,
            tooltip="Reconcile pending notebook deletions and clean up unused blobs",
        )

    def _init_table_controls(self) -> None:
        self._progress_bar = ft.ProgressBar(value=0.0, visible=False)
        self._status_text = ft.Text(
            "Ready.",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._zero_match_text = ft.Text(
            "No local sources match the selected metadata filters",
            size=15,
            weight=ft.FontWeight.W_500,
            text_align=ft.TextAlign.CENTER,
        )
        self._zero_match_hint_text = ft.Text(
            "Try clearing search queries or expanding timestamp and location filters.",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
            text_align=ft.TextAlign.CENTER,
        )
        self._go_to_add_sync_btn = ft.FilledButton(
            "Go to Add & Sync Sources",
            icon=ft.Icons.ADD,
            on_click=self._on_go_to_add_sync_clicked,
            tooltip="Open Add & Sync Sources to import local files",
            visible=False,
        )
        self._zero_match_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Icon(
                        ft.Icons.SEARCH_OFF,
                        size=36,
                        color=get_semantic_palette(resolve_is_dark(self.page)).on_surface_variant,
                    ),
                    self._zero_match_text,
                    self._zero_match_hint_text,
                    ft.Container(height=SPACING_XS),
                    ft.Row(
                        controls=[
                            self._go_to_add_sync_btn,
                            ft.OutlinedButton(
                                "Reset Filters",
                                icon=ft.Icons.REFRESH,
                                on_click=self._on_reset_filters_clicked,
                                tooltip="Reset all filters to defaults",
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=SPACING_S,
            ),
            padding=SPACING_L,
            alignment=ft.Alignment(0, 0),
            visible=False,
        )
        self._page_size: int = 50
        self._current_page: int = 0
        self._prev_page_btn = ft.OutlinedButton(
            "Previous Page",
            icon=ft.Icons.CHEVRON_LEFT,
            on_click=self._on_prev_page_clicked,
            disabled=True,
            tooltip="Show previous page of sources",
        )
        self._next_page_btn = ft.OutlinedButton(
            "Next Page",
            icon=ft.Icons.CHEVRON_RIGHT,
            on_click=self._on_next_page_clicked,
            disabled=True,
            tooltip="Show next page of sources",
        )
        self._page_indicator_text = ft.Text(
            "Page 1 of 1",
            size=13,
            weight=ft.FontWeight.W_500,
        )
        self._pagination_row = ft.Row(
            controls=[
                self._prev_page_btn,
                self._page_indicator_text,
                self._next_page_btn,
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=SPACING_S,
            run_spacing=SPACING_S,
            wrap=True,
            visible=False,
        )
        self._table_column = ft.ListView(
            height=360, spacing=SPACING_XS, scroll=ft.ScrollMode.ALWAYS
        )
        self._explorer_list_column = self._table_column
        self._active_preview_entry: SourceLibraryEntry | None = None
        self._inspector_content_body = ft.Column(
            controls=[
                ft.Text(
                    "Select a file row to inspect its extracted content.",
                    size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ],
            spacing=SPACING_S,
            scroll=ft.ScrollMode.AUTO,
        )
        self._inspector_metadata_body = ft.Column(
            controls=[
                ft.Text(
                    "Select a file row to inspect size, mtime, SHA-256, and cache status.",
                    size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ],
            spacing=SPACING_S,
            scroll=ft.ScrollMode.AUTO,
        )
        self._inspector_content_tab = ft.Container(
            content=self._inspector_content_body,
            padding=SPACING_S,
            expand=True,
        )
        self._inspector_metadata_tab = ft.Container(
            content=self._inspector_metadata_body,
            padding=SPACING_S,
            expand=True,
        )
        self._inspector_tabs = ft.Tabs(
            length=2,
            selected_index=0,
            expand=True,
            content=ft.Column(
                controls=[
                    ft.TabBar(
                        tabs=[
                            ft.Tab(label="Content", icon=ft.Icons.DESCRIPTION_OUTLINED),
                            ft.Tab(label="Metadata", icon=ft.Icons.INFO_OUTLINE),
                        ]
                    ),
                    ft.TabBarView(
                        controls=[
                            self._inspector_content_tab,
                            self._inspector_metadata_tab,
                        ],
                        expand=True,
                    ),
                ],
                expand=True,
            ),
        )
        self._force_rescan_btn = ft.OutlinedButton(
            "Force Rescan",
            icon=ft.Icons.SYNC,
            tooltip="Bypass scan cache and recompute SHA-256 and metadata",
            on_click=self._on_force_rescan_clicked,
        )
        setattr(self._force_rescan_btn, "semantics_label", "Force Rescan")  # noqa: B010

    def _apply_mounted_update(self, control: ft.Control) -> None:
        """Safely update a Flet control only if attached to an active page."""
        with contextlib.suppress(RuntimeError, AttributeError):
            if getattr(control, "page", None) is not None:
                control.update()

    def _open_dialog(self, dlg: ft.AlertDialog) -> None:
        app_open = getattr(self.app, "open_dialog", None)
        if callable(app_open):
            app_open(dlg)
            return
        pg = self.page
        if pg is not None:
            from notebookbridge.gui.universal_app import open_dialog_on_page

            open_dialog_on_page(pg, dlg)

    def _close_dialog(self, dlg: ft.AlertDialog) -> None:
        app_close = getattr(self.app, "close_dialog", None)
        if callable(app_close):
            app_close(dlg)
            return
        dlg.open = False
        pg = self.page
        if pg is not None:
            with contextlib.suppress(Exception):
                pg.update()

    def record_error(self, exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator and update feedback control."""
        report = FriendlyErrorTranslator.translate(exc)
        ws_state = getattr(self.app, "workspace_state", None)
        if ws_state is not None and hasattr(ws_state, "last_error"):
            ws_state.last_error = report
        if hasattr(self.app, "_last_error_exc"):
            with contextlib.suppress(Exception):
                self.app._last_error_exc = exc  # noqa: SLF001
        sync_fn = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_fn):
            with contextlib.suppress(Exception):
                sync_fn()
        target = feedback_control or self._status_text
        target.value = f"{report.title}: {report.user_guidance}"
        self._apply_mounted_update(target)

    def build(self) -> ft.Control:
        """Construct Flet control tree for Source Library."""
        palette = get_semantic_palette(
            getattr(self.page, "theme_mode", ft.ThemeMode.SYSTEM) == ft.ThemeMode.DARK
        )

        header_row = ft.Row(
            controls=[
                ft.Icon(ft.Icons.LIBRARY_BOOKS, size=24, color=ft.Colors.PRIMARY),
                ft.Text("Source Library", size=22, weight=ft.FontWeight.BOLD),
                with_semantics(
                    "Refresh Source Library",
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Refresh Source Library",
                        on_click=self._on_refresh_clicked,
                    ),
                ),
                with_semantics(
                    "Force Rescan",
                    self._force_rescan_btn,
                ),
                with_semantics(
                    "Reconcile pending deletions",
                    self._reconcile_btn,
                ),
            ],
            spacing=SPACING_S,
            run_spacing=SPACING_S,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        subtitle_text = ft.Text(
            "Search, filter, and organize local Markdown sources across notebooks.",
            size=13,
            color=palette.on_surface_variant,
        )

        # Filter card
        filter_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                self._search_field,
                                ft.FilledButton(
                                    "Apply Filters",
                                    icon=ft.Icons.FILTER_LIST,
                                    on_click=self._on_apply_filters_clicked,
                                    tooltip="Apply search and filter criteria",
                                ),
                                self._reset_filters_btn,
                            ],
                            spacing=SPACING_S,
                            run_spacing=SPACING_M,
                            wrap=True,
                        ),
                        ft.Row(
                            controls=[
                                self._date_field_dd,
                                self._start_date_field,
                                self._end_date_field,
                                self._location_field,
                                self._content_type_dd,
                            ],
                            spacing=SPACING_S,
                            run_spacing=SPACING_M,
                            wrap=True,
                        ),
                        self._date_error_text,
                        ft.Row(
                            controls=[
                                self._linked_notebook_dd,
                                self._sort_by_dd,
                                self._sort_desc_chk,
                            ],
                            spacing=SPACING_S,
                            run_spacing=SPACING_M,
                            wrap=True,
                        ),
                    ],
                    spacing=SPACING_M,
                ),
                padding=SPACING_M,
            ),
        )

        # Batch Action Bar
        action_bar = ft.Card(
            content=ft.Container(
                content=ft.Row(
                    controls=[
                        self._selection_totals_text,
                        ft.Row(
                            controls=[
                                ft.TextButton(
                                    "Select All",
                                    on_click=self._on_select_all_clicked,
                                    tooltip="Select all matching sources",
                                ),
                                ft.TextButton(
                                    "Deselect All",
                                    on_click=self._on_deselect_all_clicked,
                                    tooltip="Deselect all sources",
                                ),
                                self._add_to_notebooks_btn,
                                self._remove_from_notebook_btn,
                                self._delete_locally_btn,
                            ],
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            wrap=True,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                    wrap=True,
                ),
                padding=SPACING_S,
            )
        )

        left_pane = ft.Container(
            content=ft.Column(
                controls=[
                    self._progress_bar,
                    self._status_text,
                    self._zero_match_container,
                    self._table_column,
                    self._pagination_row,
                ],
                spacing=SPACING_S,
            ),
            expand=True,
        )
        inspector_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("Inspector", size=14, weight=ft.FontWeight.W_600),
                        ft.Container(content=self._inspector_tabs, height=360),
                    ],
                    spacing=SPACING_S,
                ),
                padding=SPACING_S,
                bgcolor=palette.surface_container,
            ),
            expand=True,
        )
        table_container = ft.Container(
            content=ft.Row(
                controls=[left_pane, inspector_card],
                spacing=SPACING_M,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            height=480,
        )

        self._built_control = ft.Container(
            content=ft.Column(
                controls=[
                    header_row,
                    subtitle_text,
                    ft.Divider(height=1),
                    filter_card,
                    action_bar,
                    table_container,
                ],
                spacing=SPACING_M,
                scroll=ft.ScrollMode.ALWAYS,
                expand=True,
            ),
            padding=SPACING_M,
            expand=True,
        )
        self.apply_filters()
        return self._built_control

    # --- Filtering and Sorting Logic ---

    def validate_date_range(self, start: str, end: str) -> bool:
        """Validate ISO YYYY-MM-DD format and ensure start_date <= end_date when populated."""
        s = start.strip()
        e = end.strip()
        parsed_start: date | None = None
        parsed_end: date | None = None
        if s:
            try:
                parsed_start = date.fromisoformat(s)
            except ValueError:
                self._date_error_text.value = "Start date must use YYYY-MM-DD format."
                self._date_error_text.visible = True
                self._apply_mounted_update(self._date_error_text)
                return False
        if e:
            try:
                parsed_end = date.fromisoformat(e)
            except ValueError:
                self._date_error_text.value = "End date must use YYYY-MM-DD format."
                self._date_error_text.visible = True
                self._apply_mounted_update(self._date_error_text)
                return False
        if parsed_start is not None and parsed_end is not None and parsed_start > parsed_end:
            self._date_error_text.value = "Start date cannot be after end date."
            self._date_error_text.visible = True
            self._apply_mounted_update(self._date_error_text)
            return False
        self._date_error_text.value = ""
        self._date_error_text.visible = False
        self._apply_mounted_update(self._date_error_text)
        return True

    def set_entries(self, entries: Sequence[SourceLibraryEntry]) -> None:
        """Update source entries and refresh linked notebook options."""
        self._entries = list(entries)
        # Update linked notebooks dropdown
        unique_nbs: set[str] = set()
        for entry in self._entries:
            unique_nbs.update(entry.linked_notebooks)
        self._linked_notebook_dd.options = [ft.dropdown.Option("", "All Notebooks")] + [
            ft.dropdown.Option(nb, nb) for nb in sorted(unique_nbs)
        ]
        self._apply_mounted_update(self._linked_notebook_dd)
        self.apply_filters()

    def set_selected_entries(self, entries: Sequence[SourceLibraryEntry]) -> None:
        """Set active selection and update totals and row checkboxes."""
        self._selected_entry_ids = {e.source_id for e in entries}
        self._update_selection_totals()
        self._render_table_rows()

    def apply_filters(self) -> None:
        """Filter and sort current entries according to active criteria."""
        start_date = (self._start_date_field.value or "").strip()
        end_date = (self._end_date_field.value or "").strip()
        if not self.validate_date_range(start_date, end_date):
            return

        date_field = str(self._date_field_dd.value or "original_timestamp")
        orig_start = start_date if date_field == "original_timestamp" else ""
        orig_end = end_date if date_field == "original_timestamp" else ""
        proc_start = start_date if date_field == "processed_timestamp" else ""
        proc_end = end_date if date_field == "processed_timestamp" else ""

        criteria = SourceFilterCriteria(
            query=(self._search_field.value or "").strip(),
            original_start=orig_start,
            original_end=orig_end,
            processed_start=proc_start,
            processed_end=proc_end,
            location_prefix=(self._location_field.value or "").strip(),
            content_type=(self._content_type_dd.value or "").strip(),
            linked_notebook=(self._linked_notebook_dd.value or "").strip(),
            sort_by=cast("Any", str(self._sort_by_dd.value or "title")),
            descending=bool(self._sort_desc_chk.value),
        )

        svc = self.source_library_service
        try:
            self._filtered_entries = svc.filter_and_sort(self._entries, criteria)
        except ValidationError as exc:
            self._date_error_text.value = str(exc)
            self._date_error_text.visible = True
            self._apply_mounted_update(self._date_error_text)
            return

        self._current_page = 0
        is_empty = len(self._filtered_entries) == 0
        is_library_empty = len(self._entries) == 0
        if is_library_empty:
            self._zero_match_hint_text.value = (
                "Your Source Library is empty. Add & Sync Sources to import local Markdown sources."
            )
        else:
            self._zero_match_hint_text.value = (
                "Try clearing search queries or expanding timestamp and location filters."
            )
        self._go_to_add_sync_btn.visible = is_empty and is_library_empty
        self._zero_match_container.visible = is_empty
        self._table_column.visible = not is_empty
        self._render_table_rows()
        self._update_selection_totals()

        for ctrl in (
            self._zero_match_hint_text,
            self._go_to_add_sync_btn,
            self._zero_match_container,
            self._table_column,
            self._pagination_row,
        ):
            self._apply_mounted_update(ctrl)

    def _resolve_linked_targets(
        self,
        entry: SourceLibraryEntry,
        *,
        ledger_errors: list[Exception] | None = None,
    ) -> list[str]:
        """Resolve multi-target linkages via SyncLedgerService.get_linked_targets()."""
        cfg_store = getattr(self.app, "config_store", None)
        if cfg_store is not None:
            try:
                st_dir = Path(cfg_store.load().state_dir)
                ledger_svc = SyncLedgerService(st_dir)
                records = ledger_svc.get_linked_targets(entry.source_id)
                if records:
                    return [
                        f"{rec.target_type}: "
                        f"{rec.target_destination_name or rec.target_destination_id}"
                        for rec in records
                    ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed reading sync ledger for %s: %s", entry.source_id, exc)
                if ledger_errors is not None:
                    ledger_errors.append(exc)
                else:
                    self._status_text.value = (
                        f"Warning: could not read sync ledger ({exc}). Showing cached links."
                    )
                    self._apply_mounted_update(self._status_text)
        if entry.linked_notebooks:
            return [f"NotebookLM: {nb}" for nb in entry.linked_notebooks]
        return []

    def _read_entry_markdown(self, entry: SourceLibraryEntry) -> tuple[dict[str, str], str]:
        """Read local Markdown file and split YAML frontmatter metadata from body."""
        meta: dict[str, str] = {}
        body = ""
        if entry.path and entry.path.is_file():
            with contextlib.suppress(OSError):
                raw = SourceLibraryService.read_text_file(entry.path, encoding="utf-8")
                parsed, parsed_body = SourceLibraryService.split_frontmatter(raw)
                meta = {str(k): str(v) for k, v in parsed.items() if v is not None}
                body = parsed_body.strip() if parsed_body != raw else parsed_body
        if not body:
            body = "_No local Markdown body found on disk._"
        return meta, body

    def create_reader_dialog(self, entry: SourceLibraryEntry) -> ft.AlertDialog:
        """Build full-content Markdown reader AlertDialog with metadata header."""
        meta, body = self._read_entry_markdown(entry)
        linked_targets = self._resolve_linked_targets(entry)
        targets_label = ", ".join(linked_targets) if linked_targets else "Unlinked (Local Only)"
        author = meta.get("author") or entry.author or "Unknown"
        origin = (
            meta.get("original_source_location")
            or entry.original_source_location
            or str(entry.path)
        )
        orig_ts = meta.get("original_timestamp") or entry.original_timestamp or "N/A"
        proc_ts = meta.get("processed_timestamp") or entry.processed_timestamp or "N/A"

        metadata_header = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        f"Author: {author} | Words: {entry.word_count} | "
                        f"Type: {entry.original_content_type or 'text/markdown'}",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Text(
                        f"Origin: {origin}",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Text(
                        f"Original: {orig_ts} | Processed: {proc_ts}",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Text(
                        f"Linked Targets: {targets_label}",
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.PRIMARY,
                    ),
                ],
                spacing=SPACING_XS,
            ),
            padding=SPACING_S,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border_radius=6,
        )

        dlg_ref: list[ft.AlertDialog] = []

        def _on_close(_e: Any = None) -> None:  # noqa: ANN401
            if dlg_ref:
                self._close_dialog(dlg_ref[0])

        def _on_add_to_wizard(_e: Any = None) -> None:  # noqa: ANN401
            _on_close()
            self._stage_entries_into_wizard([entry])

        dlg = ft.AlertDialog(
            title=ft.Text(entry.title, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                width=640,
                height=420,
                content=ft.Column(
                    controls=[
                        metadata_header,
                        ft.Divider(height=1),
                        ft.Markdown(value=body, selectable=True),
                    ],
                    spacing=SPACING_S,
                    scroll=ft.ScrollMode.ALWAYS,
                ),
            ),
            actions=[
                ft.TextButton("Close", tooltip="Close reader", on_click=_on_close),
                ft.FilledButton(
                    "Stage Selected Sources",
                    icon=ft.Icons.ADD_TO_PHOTOS,
                    tooltip="Stage this source in Add & Sync Sources wizard",
                    on_click=_on_add_to_wizard,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        dlg_ref.append(dlg)
        return dlg

    def open_reader_dialog(self, entry: SourceLibraryEntry) -> ft.AlertDialog:
        """Open full-content Markdown reader dialog for an entry."""
        dlg = self.create_reader_dialog(entry)
        self._open_dialog(dlg)
        return dlg

    def _render_table_rows(self) -> None:
        """Render bounded page of selectable source items with metadata badges and links."""
        rows: list[ft.Control] = []
        total = len(self._filtered_entries)
        total_pages = max(1, (total + self._page_size - 1) // self._page_size)
        max_page = total_pages - 1
        self._current_page = max(0, min(self._current_page, max_page))
        self._pagination_row.visible = total > self._page_size
        self._page_indicator_text.value = f"Page {self._current_page + 1} of {total_pages}"
        self._prev_page_btn.disabled = self._current_page <= 0
        self._next_page_btn.disabled = self._current_page >= max_page
        start = self._current_page * self._page_size
        end = start + self._page_size
        ledger_errors: list[Exception] = []
        for entry in self._filtered_entries[start:end]:
            is_checked = entry.source_id in self._selected_entry_ids

            def _make_toggle(sid: str) -> Any:  # noqa: ANN401
                def _handler(_e: Any = None) -> None:  # noqa: ANN401
                    if sid in self._selected_entry_ids:
                        self._selected_entry_ids.remove(sid)
                    else:
                        self._selected_entry_ids.add(sid)
                    self._update_selection_totals()

                return _handler

            chk = ft.Checkbox(
                value=is_checked,
                on_change=_make_toggle(entry.source_id),
                tooltip=f"Select source {entry.title}",
            )
            title_text = ft.Text(entry.title, weight=ft.FontWeight.W_500, size=14)
            words_badge = ft.Container(
                content=ft.Text(f"{entry.word_count} words", size=11),
                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                border_radius=4,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            )
            loc_text = ft.Text(
                entry.original_source_location or str(entry.path),
                size=11,
                color=ft.Colors.ON_SURFACE_VARIANT,
                no_wrap=True,
                max_lines=1,
            )

            linked_targets = self._resolve_linked_targets(entry, ledger_errors=ledger_errors)
            target_badges: list[ft.Control] = [
                ft.Container(
                    content=ft.Text(lbl, size=11, color=ft.Colors.PRIMARY),
                    padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                    border_radius=4,
                    bgcolor=ft.Colors.PRIMARY_CONTAINER,
                )
                for lbl in linked_targets
            ]

            clickable_summary = ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[title_text, words_badge],
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            wrap=True,
                        ),
                        ft.Row(
                            controls=[loc_text, *target_badges],
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            wrap=True,
                        ),
                    ],
                    spacing=SPACING_XS,
                ),
                ink=True,
                tooltip=f"Preview {entry.title}",
                on_click=lambda _e, item=entry: self.select_preview_entry(item),
            )
            setattr(clickable_summary, "semantics_label", f"Preview {entry.title}")  # noqa: B010

            read_btn = ft.OutlinedButton(
                "Read Full Content",
                icon=ft.Icons.MENU_BOOK,
                tooltip=f"Read full content of {entry.title}",
                on_click=lambda _e, item=entry: self.open_reader_dialog(item),
            )

            row_card = ft.Card(
                content=ft.Container(
                    content=ft.Row(
                        controls=[
                            chk,
                            ft.Icon(ft.Icons.DESCRIPTION, size=18, color=ft.Colors.PRIMARY),
                            clickable_summary,
                            read_btn,
                        ],
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=SPACING_S,
                )
            )
            rows.append(row_card)

        self._table_column.controls = rows
        if ledger_errors:
            if len(ledger_errors) == 1:
                self._status_text.value = (
                    f"Warning: could not read sync ledger ({ledger_errors[0]}). "
                    "Showing cached links."
                )
            else:
                self._status_text.value = (
                    f"Warning: could not read sync ledger for {len(ledger_errors)} sources "
                    f"({ledger_errors[0]}). Showing cached links."
                )
            self._apply_mounted_update(self._status_text)

    def _sync_action_buttons(self) -> None:
        has_selection = bool([e for e in self._entries if e.source_id in self._selected_entry_ids])
        locked = self._is_mutating or not has_selection
        self._add_to_notebooks_btn.disabled = locked
        self._remove_from_notebook_btn.disabled = locked
        self._delete_locally_btn.disabled = locked
        self._reconcile_btn.disabled = self._is_mutating
        for btn in (
            self._add_to_notebooks_btn,
            self._remove_from_notebook_btn,
            self._delete_locally_btn,
            self._reconcile_btn,
        ):
            self._apply_mounted_update(btn)

    def _update_selection_totals(self) -> None:
        selected_entries = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        count = len(selected_entries)
        words = sum(e.word_count for e in selected_entries)
        self._selection_totals_text.value = f"Selected: {count} sources ({words} words)"
        self._apply_mounted_update(self._selection_totals_text)
        self._sync_action_buttons()

    # --- Event Handlers ---

    def _on_search_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_filter_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_apply_filters_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_sort_changed(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_go_to_add_sync_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        nav_fn = getattr(self.app, "navigate_to_view", None)
        if callable(nav_fn):
            nav_fn(UseCaseDestination.ADD_SYNC_SOURCES.value)

    def _on_prev_page_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self._current_page <= 0:
            return
        self._current_page -= 1
        self._render_table_rows()
        for ctrl in (self._table_column, self._pagination_row):
            self._apply_mounted_update(ctrl)

    def _on_next_page_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        total = len(self._filtered_entries)
        max_page = max(0, (total - 1) // self._page_size) if total else 0
        if self._current_page >= max_page:
            return
        self._current_page += 1
        self._render_table_rows()
        for ctrl in (self._table_column, self._pagination_row):
            self._apply_mounted_update(ctrl)

    def _on_reconcile_clicked(self, _e: Any = None) -> None:  # noqa: ANN401, C901
        if self._is_mutating:
            return
        self._is_mutating = True
        self._sync_action_buttons()
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._status_text.value = "Reconciling pending deletions..."
        for ctrl in (self._progress_bar, self._status_text):
            self._apply_mounted_update(ctrl)

        cfg_store = getattr(self.app, "config_store", None)
        try:
            loaded_cfg = cfg_store.load() if cfg_store else None
            ws_dir = Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace")
            st_dir = Path(loaded_cfg.state_dir) if loaded_cfg else Path("state")
            sync_coord = self._resolve_sync_coordinator(st_dir)
            target_provider = self._resolve_target_provider()
        except Exception as exc:  # noqa: BLE001
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._sync_action_buttons()
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)
            return

        def _worker() -> int:
            return sync_coord.reconcile_pending_deletes(
                ws_dir,
                target_provider=target_provider,
            )

        def _on_done(remaining: int) -> None:
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            if remaining == 0:
                self._status_text.value = "Reconcile complete. No pending deletions remain."
            else:
                self._status_text.value = (
                    f"Reconcile complete. {remaining} pending deletion(s) remain."
                )
            self._sync_action_buttons()
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        def _on_error(exc: BaseException) -> None:
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._sync_action_buttons()
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)

        pipe_coord = getattr(self.app, "coordinator", None)
        if pipe_coord is not None:
            try:
                pipe_coord.run_background_task(
                    _worker,
                    page=self.page,
                    on_complete=_on_done,
                    on_error=_on_error,
                )
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
        else:
            self._dispatch_refresh_off_thread(_worker, _on_done, _on_error)

    def _on_reset_filters_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._search_field.value = ""
        self._start_date_field.value = ""
        self._end_date_field.value = ""
        self._date_error_text.visible = False
        self._location_field.value = ""
        self._content_type_dd.value = ""
        self._linked_notebook_dd.value = ""
        self._sort_by_dd.value = "title"
        self._sort_desc_chk.value = False
        self.apply_filters()
        for ctrl in (
            self._search_field,
            self._start_date_field,
            self._end_date_field,
            self._date_error_text,
            self._location_field,
            self._content_type_dd,
            self._linked_notebook_dd,
            self._sort_by_dd,
            self._sort_desc_chk,
        ):
            self._apply_mounted_update(ctrl)

    def _on_select_all_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        for entry in self._filtered_entries:
            self._selected_entry_ids.add(entry.source_id)
        self._update_selection_totals()
        self._render_table_rows()
        self._apply_mounted_update(self._table_column)

    def _on_deselect_all_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._selected_entry_ids.clear()
        self._update_selection_totals()
        self._render_table_rows()
        self._apply_mounted_update(self._table_column)

    def select_preview_entry(self, entry: SourceLibraryEntry) -> None:
        """Update right-hand Content and Metadata inspector tabs without toggling selection."""
        self._active_preview_entry = entry
        palette = get_semantic_palette(resolve_is_dark(self.page))
        _meta, body = self._read_entry_markdown(entry)
        content_controls: list[ft.Control] = [
            ft.Text(entry.title, size=15, weight=ft.FontWeight.W_600),
        ]
        if entry.extraction_quality.lower() == "low" or entry.fidelity_warnings:
            warning_lines = [
                f"Low-yield extraction warning ({entry.extraction_quality or 'warning'})",
                *entry.fidelity_warnings,
            ]
            content_controls.append(
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Text(line, size=12, color=palette.error) for line in warning_lines
                        ],
                        spacing=SPACING_XS,
                    ),
                    padding=SPACING_S,
                    border_radius=6,
                    bgcolor=ft.Colors.ERROR_CONTAINER,
                )
            )
        content_controls.append(
            ft.Text(body or "(No extracted text available.)", size=12, selectable=True)
        )
        self._inspector_content_body.controls = content_controls

        mtime_display = (
            f"{entry.file_mtime_ns} ns"
            if entry.file_mtime_ns
            else (entry.processed_timestamp or "unknown")
        )
        meta_rows = [
            f"Size: {entry.file_size} bytes",
            f"Modified: {mtime_display}",
            f"SHA-256: {entry.file_sha256 or 'not computed'}",
            f"Cache status: {entry.cache_status or 'unknown'}",
            f"Type: {entry.original_content_type}",
            f"Location: {entry.original_source_location}",
        ]
        self._inspector_metadata_body.controls = [
            ft.Text(line, size=12, selectable=True) for line in meta_rows
        ]
        for ctrl in (self._inspector_content_body, self._inspector_metadata_body):
            self._apply_mounted_update(ctrl)

    def _on_force_rescan_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._on_refresh_clicked(force_rescan=True)

    def _on_refresh_clicked(  # noqa: C901
        self,
        _e: Any = None,  # noqa: ANN401
        *,
        force_rescan: bool = False,
    ) -> None:
        if self._is_refreshing:
            return
        self._is_refreshing = True
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._status_text.value = (
            "Force rescanning workspace sources..."
            if force_rescan
            else "Scanning workspace sources..."
        )
        self._apply_mounted_update(self._progress_bar)
        self._apply_mounted_update(self._status_text)

        cfg_store = getattr(self.app, "config_store", None)
        try:
            loaded_cfg = cfg_store.load() if cfg_store else None
            ws_dir = Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace")
            st_dir = Path(loaded_cfg.state_dir) if loaded_cfg else Path("state")
        except Exception as exc:  # noqa: BLE001
            self._is_refreshing = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)
            return

        def _worker() -> list[SourceLibraryEntry]:
            ledger_svc = SyncLedgerService(st_dir)
            ledger = ledger_svc.load_ledger()
            if force_rescan:
                return self.source_library_service.index_workspace(
                    ws_dir, ledger=ledger, force_rescan=True
                )
            return self.source_library_service.index_workspace(ws_dir, ledger=ledger)

        def _on_done(entries: list[SourceLibraryEntry]) -> None:
            self._is_refreshing = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._status_text.value = f"Indexed {len(entries)} local sources."
            self.set_entries(entries)
            if self._active_preview_entry is not None:
                prev_path = str(self._active_preview_entry.path.resolve())
                match = next(
                    (e for e in entries if str(e.path.resolve()) == prev_path),
                    None,
                )
                if match is not None:
                    self.select_preview_entry(match)
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        def _on_error(exc: BaseException) -> None:
            self._is_refreshing = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)

        coord = getattr(self.app, "coordinator", None)
        if coord is not None:
            try:
                coord.run_background_task(
                    _worker,
                    page=self.page,
                    on_complete=_on_done,
                    on_error=_on_error,
                )
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
        else:
            self._dispatch_refresh_off_thread(_worker, _on_done, _on_error)

    def _dispatch_refresh_off_thread(
        self,
        worker: Any,  # noqa: ANN401
        on_done: Any,  # noqa: ANN401
        on_error: Any,  # noqa: ANN401
    ) -> None:
        """Run refresh worker on a daemon thread and marshal completion safely."""
        page = self.page

        def _marshal(callback: Any, arg: Any) -> None:  # noqa: ANN401
            run_task = getattr(page, "run_task", None) if page is not None else None
            if callable(run_task):

                async def _apply() -> None:
                    callback(arg)

                try:
                    run_task(_apply)
                except RuntimeError:
                    callback(arg)
            else:
                callback(arg)

        def _threaded_refresh() -> None:
            try:
                res = worker()
            except Exception as exc:  # noqa: BLE001
                _marshal(on_error, exc)
            else:
                _marshal(on_done, res)

        threading.Thread(target=_threaded_refresh, daemon=True).start()

    def _sync_cached_wizard_view(self) -> None:
        cached_views = getattr(self.app, "_cached_views", None)
        if not isinstance(cached_views, dict):
            return
        wizard_ctrl = cached_views.get(UseCaseDestination.ADD_SYNC_SOURCES.value)
        if wizard_ctrl is None:
            return
        if hasattr(wizard_ctrl, "invalidate_compaction"):
            wizard_ctrl.invalidate_compaction()
        if hasattr(wizard_ctrl, "_sync_candidate_controls"):
            wizard_ctrl._sync_candidate_controls()  # noqa: SLF001
        elif hasattr(wizard_ctrl, "_update_candidate_list"):
            wizard_ctrl._update_candidate_list()  # noqa: SLF001

    def _stage_entries_into_wizard(self, entries: Sequence[SourceLibraryEntry]) -> None:
        """Stage entries into AddSyncWizardView / WizardState and navigate to ADD_SYNC_SOURCES."""
        open_fn = getattr(self.app, "open_source_library_selection_in_update", None)
        if callable(open_fn):
            open_fn(entries)
            self._sync_cached_wizard_view()
            return

        ws_state = getattr(self.app, "workspace_state", None)
        if ws_state is not None:
            for entry in entries:
                _, body = self._read_entry_markdown(entry)
                doc = SourceDocument(
                    id=entry.source_id,
                    title=entry.title,
                    content=body,
                    metadata=ContextMetadata(
                        title=entry.title,
                        author=entry.author,
                        resource_location=entry.original_source_location or str(entry.path),
                        creation_date=entry.original_timestamp,
                        modification_date=entry.processed_timestamp,
                        is_local=True,
                    ),
                )
                if hasattr(ws_state, "extracted_documents"):
                    ws_state.extracted_documents = [
                        d for d in ws_state.extracted_documents if d.id != doc.id
                    ]
                    ws_state.extracted_documents.append(doc)
                if hasattr(ws_state, "merge_candidates"):
                    ws_state.merge_candidates(
                        [
                            {
                                "id": doc.id,
                                "title": doc.title,
                                "file_type": "markdown",
                                "path_or_url": doc.metadata.resource_location or "",
                                "content": doc.content,
                                "content_preview": doc.content[:200],
                                "selected": True,
                            }
                        ]
                    )
            if hasattr(ws_state, "wizard_state"):
                ws_state.wizard_state.invalidate_compaction()

        nav_fn = getattr(self.app, "navigate_to_view", None)
        if callable(nav_fn):
            nav_fn(UseCaseDestination.ADD_SYNC_SOURCES.value)

    def _on_add_to_notebooks_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "Select at least one source to add to wizard."
            self._apply_mounted_update(self._status_text)
            return

        self._stage_entries_into_wizard(selected)

    def create_delete_locally_dialog(self) -> ft.AlertDialog:
        """Build confirmation dialog for local file deletion."""
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        items_text = ", ".join(e.title for e in selected[:MAX_PREVIEW_ITEMS])
        if len(selected) > MAX_PREVIEW_ITEMS:
            items_text += f" and {len(selected) - MAX_PREVIEW_ITEMS} more..."

        dlg = ft.AlertDialog(
            title=ft.Text("Delete selected local sources?"),
            content=ft.Column(
                controls=[
                    ft.Text(f"Are you sure you want to delete {len(selected)} local source(s)?"),
                    ft.Text(items_text, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                    ft.Container(height=SPACING_S),
                    self._also_remove_remote_chk,
                ],
                spacing=SPACING_XS,
                tight=True,
            ),
            actions_alignment=ft.MainAxisAlignment.END,
        )

        def _on_confirm(_e: Any = None) -> None:  # noqa: ANN401
            self._close_dialog(dlg)
            self._execute_local_deletion(selected, bool(self._also_remove_remote_chk.value))

        def _on_cancel(_e: Any = None) -> None:  # noqa: ANN401
            self._close_dialog(dlg)

        dlg.actions = [
            ft.TextButton("Cancel", on_click=_on_cancel, tooltip="Cancel deletion"),
            ft.FilledButton(
                "Delete Locally",
                on_click=_on_confirm,
                tooltip="Confirm delete locally",
            ),
        ]
        return dlg

    def _on_delete_locally_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self._is_mutating:
            return
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "Select at least one source to delete."
            self._apply_mounted_update(self._status_text)
            return

        dlg = self.create_delete_locally_dialog()
        self._open_dialog(dlg)

    def _resolve_target_provider(self) -> TargetProvider:
        provider: TargetProvider | None = getattr(self.app, "_target_provider", None)
        if provider is not None:
            return provider
        gateway = getattr(self.app, "_target_gateway", None)
        if gateway is not None:
            return build_target_provider("NotebookLM", gateway=gateway)
        return build_target_provider("LocalRAG")

    def _resolve_sync_coordinator(self, st_dir: Path) -> NotebookSyncCoordinator:
        sync_coord: NotebookSyncCoordinator | None = getattr(self.app, "sync_coordinator", None)
        if sync_coord is not None:
            return sync_coord
        return NotebookSyncCoordinator(self.source_library_service, SyncLedgerService(st_dir))

    @staticmethod
    def _existing_entry_paths(selected: Sequence[SourceLibraryEntry]) -> list[Path]:
        paths: list[Path] = []
        for entry in selected:
            if entry.path is None:
                continue
            try:
                if entry.path.exists():
                    paths.append(entry.path)
            except OSError:
                continue
        return paths

    def _execute_local_deletion(  # noqa: C901, PLR0915
        self,
        selected: list[SourceLibraryEntry],
        remove_remote: bool,  # noqa: FBT001
    ) -> None:
        if self._is_mutating:
            return
        self._is_mutating = True
        self._sync_action_buttons()
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._apply_mounted_update(self._progress_bar)

        def _on_error(exc: BaseException) -> None:
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._sync_action_buttons()
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)

        cfg_store = getattr(self.app, "config_store", None)
        try:
            loaded_cfg = cfg_store.load() if cfg_store else None
            ws_dir = Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace")
            st_dir = Path(loaded_cfg.state_dir) if loaded_cfg else Path("state")
            paths = self._existing_entry_paths(selected)
            coord = self._resolve_sync_coordinator(st_dir)
            target_provider = self._resolve_target_provider() if remove_remote else None
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)
            return

        def _worker() -> Any:  # noqa: ANN401
            return coord.delete_local_sources(
                paths,
                ws_dir,
                remove_remote=remove_remote,
                target_provider=target_provider,
            )

        def _on_done(res: Any) -> None:  # noqa: ANN401
            if hasattr(res, "deleted_paths"):
                deleted_count = len(res.deleted_paths)
            elif res is None:
                deleted_count = 0
            else:
                deleted_count = int(res)
            failed_paths = getattr(res, "failed_paths", {}) or {}
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._selected_entry_ids.clear()
            self._sync_action_buttons()
            if failed_paths:
                detail = "; ".join(
                    f"{p.name if isinstance(p, Path) else str(p)}: {msg}"
                    for p, msg in failed_paths.items()
                )
                self.record_error(PermissionError(detail), self._status_text)
                self._apply_mounted_update(self._progress_bar)
                if deleted_count > 0:
                    self._on_refresh_clicked()
                return
            self._status_text.value = f"Deleted {deleted_count} source(s) locally."
            self._on_refresh_clicked()

        pipe_coord = getattr(self.app, "coordinator", None)
        if pipe_coord is not None:
            try:
                pipe_coord.run_background_task(
                    _worker,
                    page=self.page,
                    on_complete=_on_done,
                    on_error=_on_error,
                )
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
        else:
            try:
                c = _worker()
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
            else:
                _on_done(c)

    def _run_batch_notebook_removal(
        self,
        notebook_map: dict[str, list[SourceLibraryEntry]],
        ws_dir: Path,
        provider: TargetProvider,
        sync_coord: NotebookSyncCoordinator,
        delete_full_bundle: bool,  # noqa: FBT001
    ) -> None:
        failed_notebooks: list[str] = []
        for nb_slug, entries in notebook_map.items():
            nb_source_ids = [e.source_id for e in entries]
            try:
                sync_coord.remove_sources_from_notebook(
                    notebook_slug=nb_slug,
                    source_ids=nb_source_ids,
                    workspace_dir=ws_dir,
                    target_provider=provider,
                    delete_full_bundle=delete_full_bundle,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to remove sources from notebook %s: %s", nb_slug, exc)
                failed_notebooks.append(nb_slug)

        if failed_notebooks:
            failed_str = ", ".join(failed_notebooks)
            msg = f"Removal failed for {len(failed_notebooks)} notebook(s): {failed_str}"
            raise ValidationError(msg)

    def _execute_batch_notebook_removal(
        self,
        notebook_map: dict[str, list[SourceLibraryEntry]],
        ws_dir: Path,
        st_dir: Path,
    ) -> None:
        if self._is_mutating:
            return
        self._is_mutating = True
        self._sync_action_buttons()
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._apply_mounted_update(self._progress_bar)

        def _on_error(exc: BaseException) -> None:
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._sync_action_buttons()
            self.record_error(exc, self._status_text)
            self._apply_mounted_update(self._progress_bar)

        delete_full_bundle = bool(self._delete_full_bundle_chk.value)
        try:
            sync_coord = self._resolve_sync_coordinator(st_dir)
            provider = self._resolve_target_provider()
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)
            return

        def _worker() -> None:
            self._run_batch_notebook_removal(
                notebook_map=notebook_map,
                ws_dir=ws_dir,
                provider=provider,
                sync_coord=sync_coord,
                delete_full_bundle=delete_full_bundle,
            )

        def _on_done(_res: object = None) -> None:
            self._is_mutating = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            removed_ids = {e.source_id for entries in notebook_map.values() for e in entries}
            self._selected_entry_ids -= removed_ids
            self._status_text.value = (
                f"Removed {len(removed_ids)} source(s) from {len(notebook_map)} notebook(s)."
            )
            self._apply_mounted_update(self._status_text)
            self._sync_action_buttons()
            self._on_refresh_clicked()

        coord = getattr(self.app, "coordinator", None)
        if coord is not None:
            try:
                coord.run_background_task(
                    _worker,
                    page=self.page,
                    on_complete=_on_done,
                    on_error=_on_error,
                )
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
        else:
            try:
                _worker()
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
            else:
                _on_done()

    def create_remove_dialog(
        self,
        target_notebooks: dict[str, list[SourceLibraryEntry]] | str,
        selected: list[SourceLibraryEntry] | None = None,
        _source_ids: list[str] | None = None,
        ws_dir: Path | None = None,
        st_dir: Path | None = None,
    ) -> ft.AlertDialog:
        if isinstance(target_notebooks, str):
            notebook_map: dict[str, list[SourceLibraryEntry]] = {target_notebooks: selected or []}
            active_selected = selected or []
        else:
            notebook_map = target_notebooks
            active_selected = selected or list(
                {e.source_id: e for entries in notebook_map.values() for e in entries}.values()
            )

        if ws_dir is None or st_dir is None:
            cfg_store = getattr(self.app, "config_store", None)
            loaded_cfg = cfg_store.load() if cfg_store else None
            ws_dir = ws_dir or (Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace"))
            st_dir = st_dir or (Path(loaded_cfg.state_dir) if loaded_cfg else Path("state"))

        nb_count = len(notebook_map)
        if nb_count == 0:
            dialog_title = "No Linked Notebooks to Remove From"
            dialog_desc = (
                f"None of the {len(active_selected)} selected source(s) are linked to any "
                "notebook. Local files will remain intact."
            )
        elif nb_count == 1:
            single_nb = next(iter(notebook_map))
            dialog_title = f"Remove from '{single_nb}'?"
            dialog_desc = (
                f"Remove {len(active_selected)} source(s) from '{single_nb}'. "
                "Local files will remain intact."
            )
        else:
            nb_list_str = ", ".join(f"'{nb}'" for nb in sorted(notebook_map))
            dialog_title = f"Remove from {nb_count} Linked Notebooks?"
            dialog_desc = (
                f"Remove {len(active_selected)} source(s) across linked notebooks: {nb_list_str}. "
                "Local files will remain intact."
            )

        dlg = ft.AlertDialog(
            title=ft.Text(dialog_title),
            content=ft.Column(
                controls=[
                    ft.Text(dialog_desc),
                    self._delete_full_bundle_chk,
                ],
                tight=True,
                spacing=SPACING_S,
            ),
            actions_alignment=ft.MainAxisAlignment.END,
        )

        def _on_confirm(_e: Any = None) -> None:  # noqa: ANN401
            self._close_dialog(dlg)
            self._execute_batch_notebook_removal(notebook_map, ws_dir, st_dir)

        def _on_cancel(_e: Any = None) -> None:  # noqa: ANN401
            self._close_dialog(dlg)

        dlg.actions = [
            ft.TextButton("Cancel", on_click=_on_cancel, tooltip="Cancel removal"),
            ft.FilledButton(
                "Confirm Removal",
                on_click=_on_confirm,
                tooltip="Confirm removal from notebook",
                disabled=nb_count == 0,
            ),
        ]
        return dlg

    _create_remove_dialog = create_remove_dialog

    def _on_remove_from_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self._is_mutating:
            return
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "Select at least one source to remove from notebook."
            self._apply_mounted_update(self._status_text)
            return

        notebook_to_sources: dict[str, list[SourceLibraryEntry]] = {}
        for e in selected:
            for nb in e.linked_notebooks:
                if nb:
                    notebook_to_sources.setdefault(nb, []).append(e)

        if not notebook_to_sources:
            self._status_text.value = (
                "Selected sources are not linked to any active notebook in the ledger."
            )
            self._apply_mounted_update(self._status_text)
            return

        cfg_store = getattr(self.app, "config_store", None)
        loaded_cfg = cfg_store.load() if cfg_store else None
        ws_dir = Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace")
        st_dir = Path(loaded_cfg.state_dir) if loaded_cfg else Path("state")

        dlg = self.create_remove_dialog(notebook_to_sources, selected, ws_dir=ws_dir, st_dir=st_dir)
        self._open_dialog(dlg)


def build_source_library_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and building a SourceLibraryView control container."""
    return SourceLibraryView(app).build()
