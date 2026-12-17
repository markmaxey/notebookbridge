"""Passive Source Library view component for NotebookBridge GUI.

Provides metadata search, date/location/content-type filtering, column sorting,
dynamic selection totals, and batch actions (Add to Notebook, Remove from Notebook, Delete Locally).
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

import flet as ft

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.state import SourceLibraryFilterState
from notebookbridge.gui.targets import build_target_provider
from notebookbridge.gui.theme import (
    SPACING_L,
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    get_semantic_palette,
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

    def _init_filter_controls(self) -> None:
        self._search_field = ft.TextField(
            label="Search Sources",
            hint_text="Filter by keyword, title, or path...",
            expand=True,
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
            width=180,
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
            width=180,
        )
        self._linked_notebook_dd = ft.Dropdown(
            label="Linked Notebook",
            value="",
            options=[ft.dropdown.Option("", "All Notebooks")],
            expand=True,
        )
        self._sort_by_dd = ft.Dropdown(
            label="Sort By",
            value="title",
            options=[ft.dropdown.Option(k, v) for k, v in SORT_COLUMNS],
            width=180,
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
            "Add to Notebook(s)",
            icon=ft.Icons.ADD_TO_PHOTOS,
            on_click=self._on_add_to_notebooks_clicked,
            tooltip="Stage selected sources in Update Notebook",
        )
        self._remove_from_notebook_btn = ft.OutlinedButton(
            "Remove from Notebook",
            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
            on_click=self._on_remove_from_notebook_clicked,
            tooltip="Remove selected sources from linked remote notebook",
        )
        self._delete_locally_btn = ft.OutlinedButton(
            "Delete Locally",
            icon=ft.Icons.DELETE_OUTLINE,
            on_click=self._on_delete_locally_clicked,
            tooltip="Delete selected files from local disk",
        )
        self._also_remove_remote_chk = ft.Checkbox(
            label="Also remove from linked NotebookLM notebooks",
            value=False,
            tooltip="Also remove from linked NotebookLM notebooks",
        )
        self._delete_full_bundle_chk = ft.Checkbox(
            label="Missing Sibling Sources — Delete Entire Bundle Instead?",
            value=False,
            tooltip="Delete entire bundle instead if siblings missing",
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
        self._zero_match_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Icon(ft.Icons.SEARCH_OFF, size=36, color=ft.Colors.GREY_500),
                    self._zero_match_text,
                    ft.Text(
                        "Try clearing search queries or expanding timestamp and location filters.",
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Container(height=SPACING_XS),
                    ft.OutlinedButton(
                        "Reset Filters",
                        icon=ft.Icons.REFRESH,
                        on_click=self._on_reset_filters_clicked,
                        tooltip="Reset all filters to defaults",
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=SPACING_S,
            ),
            padding=SPACING_L,
            alignment=ft.Alignment(0, 0),
            visible=False,
        )
        self._table_column = ft.Column(spacing=SPACING_XS, expand=True)

    def _apply_mounted_update(self, control: ft.Control) -> None:
        """Safely update a Flet control only if attached to an active page."""
        with contextlib.suppress(RuntimeError, AttributeError):
            if getattr(control, "page", None) is not None:
                control.update()

    def build(self) -> ft.Control:
        """Construct Flet control tree for Source Library."""
        palette = get_semantic_palette(
            getattr(self.page, "theme_mode", ft.ThemeMode.SYSTEM) == ft.ThemeMode.DARK
        )

        header_row = ft.Row(
            controls=[
                ft.Icon(ft.Icons.LIBRARY_BOOKS, size=24, color=ft.Colors.PRIMARY),
                ft.Text("Source Library", size=22, weight=ft.FontWeight.BOLD),
                ft.IconButton(
                    icon=ft.Icons.REFRESH,
                    tooltip="Refresh Source Library",
                    on_click=self._on_refresh_clicked,
                ),
            ],
            spacing=SPACING_S,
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
                            wrap=True,
                        ),
                    ],
                    spacing=SPACING_S,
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
                            wrap=True,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=SPACING_S,
            )
        )

        table_container = ft.Container(
            content=ft.Column(
                controls=[
                    self._progress_bar,
                    self._status_text,
                    self._zero_match_container,
                    self._table_column,
                ],
                spacing=SPACING_S,
                expand=True,
            ),
            expand=True,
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
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
            padding=SPACING_M,
            expand=True,
        )
        return self._built_control

    # --- Filtering and Sorting Logic ---

    def validate_date_range(self, start: str, end: str) -> bool:
        """Validate that start_date <= end_date if both are populated."""
        s = start.strip()
        e = end.strip()
        if s and e and s > e:
            self._date_error_text.visible = True
            self._apply_mounted_update(self._date_error_text)
            return False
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

        is_empty = len(self._filtered_entries) == 0
        self._zero_match_container.visible = is_empty
        self._table_column.visible = not is_empty
        self._render_table_rows()
        self._update_selection_totals()

        for ctrl in (self._zero_match_container, self._table_column):
            self._apply_mounted_update(ctrl)

    def _render_table_rows(self) -> None:
        """Render selectable source items with metadata badges."""
        rows: list[ft.Control] = []
        for entry in self._filtered_entries:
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
            title_text = ft.Text(entry.title, weight=ft.FontWeight.W_500, size=14, expand=True)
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
            nbs_text = (
                ft.Text(
                    f"Linked: {', '.join(entry.linked_notebooks)}",
                    size=11,
                    color=ft.Colors.PRIMARY,
                )
                if entry.linked_notebooks
                else ft.Container()
            )

            row_card = ft.Card(
                content=ft.Container(
                    content=ft.Row(
                        controls=[
                            chk,
                            ft.Icon(ft.Icons.DESCRIPTION, size=18, color=ft.Colors.PRIMARY),
                            ft.Column(
                                controls=[
                                    ft.Row(controls=[title_text, words_badge], spacing=SPACING_S),
                                    ft.Row(controls=[loc_text, nbs_text], spacing=SPACING_M),
                                ],
                                spacing=SPACING_XS,
                                expand=True,
                            ),
                        ],
                        spacing=SPACING_S,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=SPACING_S,
                )
            )
            rows.append(row_card)

        self._table_column.controls = rows

    def _update_selection_totals(self) -> None:
        selected_entries = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        count = len(selected_entries)
        words = sum(e.word_count for e in selected_entries)
        self._selection_totals_text.value = f"Selected: {count} sources ({words} words)"
        self._apply_mounted_update(self._selection_totals_text)

    # --- Event Handlers ---

    def _on_search_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_filter_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_apply_filters_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

    def _on_sort_changed(self, _e: Any = None) -> None:  # noqa: ANN401
        self.apply_filters()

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

    def _on_refresh_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self._is_refreshing:
            return
        self._is_refreshing = True
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._status_text.value = "Scanning workspace sources..."
        self._apply_mounted_update(self._progress_bar)
        self._apply_mounted_update(self._status_text)

        cfg_store = getattr(self.app, "config_store", None)
        ws_dir = Path(cfg_store.load().workspace_dir) if cfg_store else Path("workspace")
        st_dir = Path(cfg_store.load().state_dir) if cfg_store else Path("state")

        def _worker() -> list[SourceLibraryEntry]:
            ledger_svc = SyncLedgerService(st_dir)
            ledger = ledger_svc.load_ledger()
            return self.source_library_service.index_workspace(ws_dir, ledger=ledger)

        def _on_done(entries: list[SourceLibraryEntry]) -> None:
            self._is_refreshing = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._status_text.value = f"Indexed {len(entries)} local sources."
            self.set_entries(entries)
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        def _on_error(exc: BaseException) -> None:
            self._is_refreshing = False
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            self._status_text.value = f"[ERROR] Indexing failed: {exc}"
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        coord = getattr(self.app, "coordinator", None)
        if coord is not None:
            coord.run_background_task(
                _worker,
                page=self.page,
                on_complete=_on_done,
                on_error=_on_error,
            )
        else:
            try:
                res = _worker()
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
            else:
                _on_done(res)

    def _on_add_to_notebooks_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "[WARN] Select at least one source to add to notebook."
            self._apply_mounted_update(self._status_text)
            return

        open_fn = getattr(self.app, "open_source_library_selection_in_update", None)
        if callable(open_fn):
            open_fn(selected)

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
            dlg.open = False
            if self.page is not None:
                self.page.update()
            self._execute_local_deletion(selected, bool(self._also_remove_remote_chk.value))

        def _on_cancel(_e: Any = None) -> None:  # noqa: ANN401
            dlg.open = False
            if self.page is not None:
                self.page.update()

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
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "[WARN] Select at least one source to delete."
            self._apply_mounted_update(self._status_text)
            return

        dlg = self.create_delete_locally_dialog()
        if self.page is not None:
            self.page.overlay.append(dlg)
            dlg.open = True
            self.page.update()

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

    def _execute_local_deletion(
        self,
        selected: list[SourceLibraryEntry],
        remove_remote: bool,  # noqa: FBT001
    ) -> None:
        cfg_store = getattr(self.app, "config_store", None)
        ws_dir = Path(cfg_store.load().workspace_dir) if cfg_store else Path("workspace")
        st_dir = Path(cfg_store.load().state_dir) if cfg_store else Path("state")
        paths = [e.path for e in selected if e.path.exists()]
        coord = self._resolve_sync_coordinator(st_dir)

        def _worker() -> int:
            res = coord.delete_local_sources(paths, ws_dir, remove_remote=remove_remote)
            return len(res.deleted_paths)

        def _on_done(deleted_count: int) -> None:
            self._selected_entry_ids.clear()
            self._status_text.value = f"[OK] Deleted {deleted_count} source(s) locally."
            self._on_refresh_clicked()

        def _on_error(exc: BaseException) -> None:
            self._status_text.value = f"[ERROR] Local deletion failed: {exc}"
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        pipe_coord = getattr(self.app, "coordinator", None)
        if pipe_coord is not None:
            pipe_coord.run_background_task(
                _worker,
                page=self.page,
                on_complete=_on_done,
                on_error=_on_error,
            )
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
        delete_full_bundle = bool(self._delete_full_bundle_chk.value)
        sync_coord = self._resolve_sync_coordinator(st_dir)
        provider = self._resolve_target_provider()

        def _worker() -> None:
            self._run_batch_notebook_removal(
                notebook_map=notebook_map,
                ws_dir=ws_dir,
                provider=provider,
                sync_coord=sync_coord,
                delete_full_bundle=delete_full_bundle,
            )

        def _on_done(_res: object = None) -> None:
            self._on_refresh_clicked()

        def _on_error(exc: BaseException) -> None:
            self._status_text.value = f"[ERROR] Notebook removal failed: {exc}"
            self._progress_bar.value = 0.0
            self._progress_bar.visible = False
            for ctrl in (self._progress_bar, self._status_text):
                self._apply_mounted_update(ctrl)

        coord = getattr(self.app, "coordinator", None)
        if coord is not None:
            coord.run_background_task(
                _worker,
                page=self.page,
                on_complete=_on_done,
                on_error=_on_error,
            )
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
        if nb_count == 1:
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
            dlg.open = False
            if self.page is not None:
                self.page.update()
            self._execute_batch_notebook_removal(notebook_map, ws_dir, st_dir)

        def _on_cancel(_e: Any = None) -> None:  # noqa: ANN401
            dlg.open = False
            if self.page is not None:
                self.page.update()

        dlg.actions = [
            ft.TextButton("Cancel", on_click=_on_cancel, tooltip="Cancel removal"),
            ft.FilledButton(
                "Confirm Removal",
                on_click=_on_confirm,
                tooltip="Confirm removal from notebook",
            ),
        ]
        return dlg

    _create_remove_dialog = create_remove_dialog

    def _on_remove_from_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        selected = [e for e in self._entries if e.source_id in self._selected_entry_ids]
        if not selected:
            self._status_text.value = "[WARN] Select at least one source to remove from notebook."
            self._apply_mounted_update(self._status_text)
            return

        notebook_to_sources: dict[str, list[SourceLibraryEntry]] = {}
        for e in selected:
            for nb in e.linked_notebooks:
                if nb:
                    notebook_to_sources.setdefault(nb, []).append(e)

        if not notebook_to_sources:
            self._status_text.value = (
                "[WARN] Selected sources are not linked to any active notebook in the ledger."
            )
            self._apply_mounted_update(self._status_text)
            return

        cfg_store = getattr(self.app, "config_store", None)
        loaded_cfg = cfg_store.load() if cfg_store else None
        ws_dir = Path(loaded_cfg.workspace_dir) if loaded_cfg else Path("workspace")
        st_dir = Path(loaded_cfg.state_dir) if loaded_cfg else Path("state")

        dlg = self.create_remove_dialog(notebook_to_sources, selected, ws_dir=ws_dir, st_dir=st_dir)
        if self.page is not None:
            self.page.overlay.append(dlg)
            dlg.open = True
            self.page.update()


def build_source_library_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and building a SourceLibraryView control container."""
    return SourceLibraryView(app).build()
