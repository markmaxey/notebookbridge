"""Merge Notebooks view with live NotebookLM browser and Preview & Confirm."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import flet as ft

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState
from notebookbridge.gui.targets import build_target_provider
from notebookbridge.gui.theme import (
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    SemanticPalette,
    get_semantic_palette,
    resolve_is_dark,
)
from notebookbridge.services.auth_sessions import AuthSessionManager
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    MultiNotebookConsolidationResult,
    validate_merge_destination_name,
)
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = logging.getLogger(__name__)

DEFAULT_DESTINATION_NOTEBOOK: Final[str] = "Merged Notebook"
MINIMUM_SOURCE_NOTEBOOKS: Final[int] = 2
_DESKTOP_INPUT_WIDTH: Final[int] = 340
_MOBILE_INPUT_WIDTH: Final[int] = 260


class MergeNotebooksView:
    """View component for multi-notebook consolidation with live browser and Preview & Confirm."""

    def __init__(
        self,
        app: Any,  # noqa: ANN401
        sync_coordinator: NotebookSyncCoordinator | None = None,
    ) -> None:
        self.app: Any = app
        self.consolidation_engine = MultiNotebookConsolidationEngine()
        self.target_provider: Any = None
        self._sync_coordinator: NotebookSyncCoordinator | None = sync_coordinator

        # Selection state
        self.selected_source_ids: set[str] = set()
        self.live_notebooks: list[dict[str, str]] = []
        self._custom_source_groups: dict[str, list[SourceDocument]] = {}
        self._custom_unextractable: dict[str, list[str]] = {}

        # Merge configuration
        self.destination_notebook_name: str = DEFAULT_DESTINATION_NOTEBOOK
        self.allow_overwrite: bool = False
        self.suggested_destination_name: str | None = None
        self.collision_warning: str | None = None
        self._preview_result: MultiNotebookConsolidationResult | None = None

        # Warnings and results
        self.unextractable_warnings: list[str] = []
        self.skipped_unextractable: list[str] = []
        self.last_result: MultiNotebookConsolidationResult | None = None
        self.status_message: str = "Select at least 2 notebooks from NotebookLM to merge."
        self.merge_in_progress: bool = False

        # Programmatic-only export paths (TD-036: UI checkboxes removed)
        self.export_target_enabled: bool = True
        self.export_obsidian_enabled: bool = False
        self.export_cloud_backup_enabled: bool = False
        self.obsidian_vault_dir: Path | str | None = None
        self.cloud_backup_dir: Path | str | None = None

        self._init_browser_and_dest_controls()
        self._init_preview_and_status_controls()

        self._root_control: ft.Control | None = None
        self._sync_inventory_from_state()
        self._sync_auth_prompt()

    def _init_browser_and_dest_controls(self) -> None:
        """Initialize live NotebookLM browser, destination picker, and warning banners."""
        input_w = self._input_width()

        # --- 1. Live NotebookLM Browser Controls ---
        self._refresh_button = ft.FilledButton(
            "Refresh Notebooks",
            icon=ft.Icons.REFRESH,
            tooltip="Refresh live Google NotebookLM notebook list",
            on_click=lambda _e: self.refresh_notebooks(),
        )
        self._sign_in_button = ft.FilledButton(
            "Sign in to NotebookLM",
            icon=ft.Icons.LOGIN,
            tooltip="Authenticate Google NotebookLM session",
            on_click=self._on_inline_signin_clicked,
        )
        palette = self._palette()
        self._sign_in_prompt_container = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.LOCK_OUTLINE, color=palette.warning),
                    ft.Text(
                        "Sign in to Google NotebookLM to browse live notebooks.",
                        size=13,
                        color=palette.warning,
                    ),
                    self._sign_in_button,
                ],
                wrap=True,
                spacing=SPACING_S,
                run_spacing=SPACING_S,
            ),
            bgcolor=palette.warning_bg,
            border=ft.Border.all(1, palette.warning),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self._empty_notebooks_text = ft.Text(
            f"At least {MINIMUM_SOURCE_NOTEBOOKS} notebooks in NotebookLM are required to merge. "
            "Found: 0.",
            size=13,
            italic=True,
            color=ft.Colors.ON_SURFACE_VARIANT,
            visible=False,
        )
        self._source_checklist_column = ft.Column(spacing=6)
        self._selection_warning = ft.Text(
            f"Select at least {MINIMUM_SOURCE_NOTEBOOKS} notebooks to merge.",
            color=palette.warning,
            size=12,
            italic=True,
            visible=False,
        )

        # --- 2. Destination Selector / Create New ---
        self._dest_dropdown = ft.Dropdown(
            label="Existing Destination (Optional)",
            options=[],
            width=input_w,
            on_select=self._on_dest_dropdown_selected,
        )
        self._dest_name_field = ft.TextField(
            label="Destination Notebook Name",
            value=self.destination_notebook_name,
            hint_text="e.g. Consolidated Research",
            width=input_w,
            on_change=self._on_dest_name_changed,
            on_submit=self._on_dest_name_submitted,
        )
        self._create_new_dest_button = ft.OutlinedButton(
            "Create New",
            icon=ft.Icons.ADD,
            tooltip="Use a brand-new destination notebook name",
            on_click=self._on_create_new_dest_clicked,
        )
        self._use_suggested_button = ft.OutlinedButton(
            "Use Suggested",
            icon=ft.Icons.AUTO_FIX_HIGH,
            on_click=lambda _e: self.apply_suggested_destination_name(),
        )
        self._collision_text = ft.Text("", size=13, color=ft.Colors.ON_ERROR_CONTAINER)
        self._collision_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.ERROR),
                            ft.Text(
                                "Destination Collision Detected",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.ON_ERROR_CONTAINER,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self._collision_text,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border=ft.Border.all(1, ft.Colors.ERROR),
            border_radius=8,
            padding=12,
            visible=False,
        )

        self._unextractable_column = ft.Column(spacing=SPACING_XS)
        self._unextractable_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=palette.warning),
                            ft.Text(
                                "Unextractable Source Warnings",
                                weight=ft.FontWeight.BOLD,
                                color=palette.warning,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self._unextractable_column,
                ],
                spacing=6,
            ),
            bgcolor=palette.warning_bg,
            border=ft.Border.all(1, palette.warning),
            border_radius=8,
            padding=12,
            visible=False,
        )

    def _init_preview_and_status_controls(self) -> None:
        """Initialize Preview & Confirm panel, progress bar, and status summary controls."""
        input_w = self._input_width()

        # --- 3. Primary CTA & Preview & Confirm Panel ---
        self._execute_merge_button = ft.FilledButton(
            "Preview Merge Plan (No Changes Saved)",
            icon=ft.Icons.CALL_MERGE,
            tooltip="Select at least 2 notebooks to merge",
            disabled=True,
            on_click=self._on_merge_preview_clicked,
        )
        self._progress_bar = ft.ProgressBar(visible=False, value=0.0)

        self._preview_stats_text = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        self._preview_bundle_viewer = ft.TextField(
            label="Merged Bundle Preview (Inspect Before Confirming)",
            value="",
            multiline=True,
            read_only=True,
            min_lines=5,
            max_lines=12,
            width=input_w,
        )
        self._jit_collision_text = ft.Text(
            "",
            size=13,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_ERROR_CONTAINER,
        )
        self._jit_overwrite_confirm_checkbox = ft.Checkbox(
            label="Confirm overwriting all sources in the existing destination notebook",
            value=False,
            on_change=self._on_jit_overwrite_changed,
        )
        self._jit_collision_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.ERROR),
                            ft.Text(
                                "Existing Destination Overwrite Warning",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.ON_ERROR_CONTAINER,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self._jit_collision_text,
                    self._jit_overwrite_confirm_checkbox,
                ],
                spacing=SPACING_S,
            ),
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border=ft.Border.all(2, ft.Colors.ERROR),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self._confirm_merge_button = ft.FilledButton(
            "Confirm & Merge",
            icon=ft.Icons.CHECK_CIRCLE,
            tooltip="Consolidate and write merged bundles to destination notebook",
            on_click=self._on_confirm_merge_clicked,
        )
        self._cancel_preview_button = ft.OutlinedButton(
            "Cancel",
            icon=ft.Icons.CLOSE,
            tooltip="Cancel preview without changing remote notebooks",
            on_click=self._on_cancel_preview_clicked,
        )
        self._preview_confirm_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Preview & Confirm", weight=ft.FontWeight.BOLD, size=15),
                    self._preview_stats_text,
                    self._preview_bundle_viewer,
                    self._jit_collision_container,
                    ft.Row(
                        controls=[
                            self._confirm_merge_button,
                            self._cancel_preview_button,
                        ],
                        wrap=True,
                        spacing=SPACING_S,
                        run_spacing=SPACING_S,
                    ),
                ],
                spacing=SPACING_S,
            ),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border=ft.Border.all(1, ft.Colors.OUTLINE),
            border_radius=8,
            padding=12,
            visible=False,
        )

        # --- 4. Status & Results Output ---
        self._status_text = ft.Text(self.status_message, italic=True, size=13)
        self._result_stats_column = ft.Column(spacing=SPACING_XS)
        self._result_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("Merge Results Summary", weight=ft.FontWeight.BOLD, size=14),
                        self._result_stats_column,
                    ],
                    spacing=SPACING_S,
                ),
                padding=12,
            ),
            visible=False,
        )

    def _input_width(self) -> int:
        ff = str(getattr(self.app, "form_factor", "DESKTOP")).upper()
        return _MOBILE_INPUT_WIDTH if ff == "MOBILE" else _DESKTOP_INPUT_WIDTH

    @property
    def state(self) -> GuiWorkspaceState:
        """Return shared GuiWorkspaceState or construct a fallback."""
        ws_state = getattr(self.app, "workspace_state", None)
        if isinstance(ws_state, GuiWorkspaceState):
            return ws_state
        fallback = GuiWorkspaceState()
        self.app.workspace_state = fallback
        return fallback

    @property
    def sync_coordinator(self) -> NotebookSyncCoordinator:
        """Return shared NotebookSyncCoordinator or construct a fallback."""
        if self._sync_coordinator is not None:
            return self._sync_coordinator
        coord = getattr(self.app, "sync_coordinator", None)
        if isinstance(coord, NotebookSyncCoordinator):
            return coord
        lib_service = getattr(self.app, "source_library_service", None) or SourceLibraryService()
        ledger_service = getattr(self.app, "sync_ledger_service", None)
        if ledger_service is None:
            ledger_dir = Path(getattr(self.app, "workspace_dir", self.state.state_dir)) / ".ledger"
            ledger_service = SyncLedgerService(ledger_dir)
        coord = NotebookSyncCoordinator(
            library_service=lib_service,
            ledger_service=ledger_service,
            consolidation_engine=self.consolidation_engine.consolidation_service,
            multi_consolidation_engine=self.consolidation_engine,
        )
        with contextlib.suppress(Exception):
            self.app.sync_coordinator = coord
        return coord

    @property
    def coordinator(self) -> PipelineCoordinator:
        """Return shared PipelineCoordinator or construct a fallback."""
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

    @property
    def workspace_dir(self) -> Path:
        """Return resolved unified workspace directory from app or config."""
        app_ws = getattr(self.app, "workspace_dir", None)
        if isinstance(app_ws, str | Path):
            return Path(app_ws)
        cfg = self.config_store.load()
        return Path(cfg.workspace_dir)

    @property
    def is_selection_valid(self) -> bool:
        """Return True if at least 2 source notebooks are selected."""
        return len(self.selected_source_ids) >= MINIMUM_SOURCE_NOTEBOOKS

    @property
    def selected_source_titles(self) -> list[str]:
        """Return titles of all currently selected source notebooks."""
        titles: list[str] = []
        for nb in self.live_notebooks or ():
            if not isinstance(nb, dict):
                continue
            nb_id = nb.get("id") or nb.get("title", "")
            if nb_id in self.selected_source_ids:
                titles.append(nb.get("title") or nb_id)
        for custom_id in self._custom_source_groups:
            if custom_id in self.selected_source_ids and custom_id not in titles:
                titles.append(custom_id)
        return titles

    def update_page(self) -> None:
        """Refresh active Flet page if mounted."""
        sync_banner = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_banner):
            with contextlib.suppress(Exception):
                sync_banner()
        page = getattr(self.app, "_page", None)
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def _record_error(self, exc: BaseException) -> None:
        """Translate error, sync app._last_error_exc, update status, and refresh banner."""
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if hasattr(self.app, "_last_error_exc") or hasattr(self.app, "_sync_error_banner"):
            with contextlib.suppress(Exception):
                self.app._last_error_exc = exc  # noqa: SLF001
        self._set_status(f"{report.title}: {report.user_guidance}", is_error=True)
        self.update_page()

    def attach_target_provider(self, provider: Any) -> None:  # noqa: ANN401
        """Attach explicit target provider backend for compaction and live merge."""
        self.target_provider = provider

    def _is_notebooklm_authenticated(self) -> bool:
        if self.state.auth_required:
            return False
        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        gateway = getattr(self.app, "_target_gateway", None)
        if provider is not None or gateway is not None:
            return True
        if self.live_notebooks or self.state.live_notebooks:
            return True
        try:
            auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
                config_store=self.config_store
            )
            return auth_mgr.get_status("notebooklm").status == "connected"
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed checking NotebookLM auth status: %s", exc)
            return False

    def _sync_auth_prompt(self) -> None:
        self._sign_in_prompt_container.visible = not self._is_notebooklm_authenticated()

    def register_notebook_sources(
        self,
        notebook_name: str,
        sources: Sequence[Any],
        unextractable: Sequence[str] | None = None,
    ) -> None:
        """Register custom notebook sources and unextractables programmatically."""
        doc_list: list[SourceDocument] = []
        for s in sources:
            if isinstance(s, SourceDocument):
                doc_list.append(s)
            elif isinstance(s, dict):
                doc_list.append(
                    SourceDocument(
                        id="" if s.get("id") is None else str(s.get("id", "")),
                        title=str(s.get("title") or s.get("id") or ""),
                        content="" if s.get("content") is None else str(s.get("content", "")),
                    )
                )
        self._custom_source_groups[notebook_name] = doc_list
        if unextractable is not None:
            self._custom_unextractable[notebook_name] = list(unextractable)

        existing_ids = {nb.get("id") for nb in self.live_notebooks if isinstance(nb, dict)}
        if notebook_name not in existing_ids:
            self.live_notebooks.append(
                {
                    "id": notebook_name,
                    "title": notebook_name,
                    "source_count": str(len(doc_list)),
                }
            )
        self._render_source_checklist()

    def select_source_notebook(
        self,
        notebook_id: str,
        *,
        selected: bool | None = None,
    ) -> None:
        """Toggle or explicitly set selection state for a source notebook."""
        if selected is None:
            if notebook_id in self.selected_source_ids:
                self.selected_source_ids.remove(notebook_id)
            else:
                self.selected_source_ids.add(notebook_id)
        elif selected:
            self.selected_source_ids.add(notebook_id)
        else:
            self.selected_source_ids.discard(notebook_id)

        self._reset_target_selection_state()
        self._render_source_checklist()
        self.refresh_unextractable_warnings()
        self.check_destination_collision()

    def set_destination_name(self, name: str) -> None:
        """Programmatically set destination notebook name."""
        self.destination_notebook_name = name.strip() or DEFAULT_DESTINATION_NOTEBOOK
        if self._dest_name_field.value != self.destination_notebook_name:
            self._dest_name_field.value = self.destination_notebook_name
        self._reset_target_selection_state()
        self.check_destination_collision()

    def set_allow_overwrite(self, allow: bool) -> None:  # noqa: FBT001
        """Programmatically set allow_overwrite flag (for JIT Preview & Confirm)."""
        self.allow_overwrite = allow
        self._jit_overwrite_confirm_checkbox.value = allow
        self.check_destination_collision()

    def set_export_target(self, enabled: bool) -> None:  # noqa: FBT001
        """Programmatically toggle export to target backend."""
        self.export_target_enabled = enabled

    def set_export_obsidian(self, enabled: bool) -> None:  # noqa: FBT001
        """Programmatically toggle export to Obsidian vault."""
        self.export_obsidian_enabled = enabled

    def set_export_cloud_backup(self, enabled: bool) -> None:  # noqa: FBT001
        """Programmatically toggle export to Cloud Storage Backup directory."""
        self.export_cloud_backup_enabled = enabled

    def apply_suggested_destination_name(self) -> None:
        """Apply suggested destination name to avoid collision."""
        if self.suggested_destination_name:
            self.set_destination_name(self.suggested_destination_name)

    def refresh_notebooks(self) -> list[dict[str, str]]:
        """Refresh live notebook inventory from target provider or state."""
        provider = self._resolve_target_provider(dry_run=False)
        if provider is not None and hasattr(provider, "list_notebooks"):
            try:
                fetched = provider.list_notebooks()
                if isinstance(fetched, list):
                    normalized: list[dict[str, str]] = [
                        {
                            "id": "" if item.get("id") is None else str(item.get("id", "")),
                            "title": (
                                "" if item.get("title") is None else str(item.get("title", ""))
                            ),
                            "source_count": str(item.get("source_count", "0")),
                        }
                        for item in fetched
                        if isinstance(item, dict)
                    ]
                    self.live_notebooks = normalized
                    self.state.live_notebooks = normalized
                    valid_ids = {nb["id"] or nb["title"] for nb in normalized}
                    valid_ids.update(self._custom_source_groups.keys())
                    self.selected_source_ids.intersection_update(valid_ids)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to refresh live notebooks from provider: %s", exc)
                self._set_status(f"Failed to refresh notebooks: {exc}", is_error=True)

        self._sync_inventory_from_state()
        self._sync_auth_prompt()
        self._render_source_checklist()
        self.refresh_unextractable_warnings()
        self.check_destination_collision()
        return self.live_notebooks

    def refresh_unextractable_warnings(self) -> list[str]:
        """Scan selected source notebooks and update pre-merge unextractable warnings."""
        selected_titles = self.selected_source_titles
        groups = self._collect_source_groups(selected_titles)
        unext_items: list[str] = []
        for g in groups:
            for u in g.get("skipped_unextractable", None) or ():
                if u not in unext_items:
                    unext_items.append(u)

        self.skipped_unextractable = unext_items
        self.unextractable_warnings = [
            (
                f"Unextractable source '{item}' remaining in original notebook "
                f"will be omitted from merged notebook."
            )
            for item in unext_items
        ]
        self._update_unextractable_banner()
        return self.unextractable_warnings

    def check_destination_collision(self) -> tuple[bool, str]:
        """Validate destination name against selected source titles and existing inventory."""
        dest_name = (self._dest_name_field.value or self.destination_notebook_name).strip()
        selected_titles = self.selected_source_titles
        existing_titles = self._get_existing_titles()

        is_valid, suggested = validate_merge_destination_name(
            dest_name=dest_name,
            selected_source_titles=selected_titles,
            existing_titles=existing_titles,
            allow_overwrite=self.allow_overwrite,
        )

        num_selected = len(self.selected_source_ids)
        total_available = len(self.live_notebooks)
        if total_available < MINIMUM_SOURCE_NOTEBOOKS and not self._custom_source_groups:
            self._execute_merge_button.disabled = True
            self._execute_merge_button.tooltip = (
                f"At least {MINIMUM_SOURCE_NOTEBOOKS} notebooks in NotebookLM "
                "are required to merge."
            )
            self._selection_warning.visible = False
        elif num_selected < MINIMUM_SOURCE_NOTEBOOKS:
            self._execute_merge_button.disabled = True
            self._execute_merge_button.tooltip = "Select at least 2 notebooks to merge"
            self._selection_warning.value = (
                f"Select at least {MINIMUM_SOURCE_NOTEBOOKS} notebooks to merge."
            )
            self._selection_warning.visible = True
        else:
            self._selection_warning.visible = False

        dest_lower = dest_name.lower()
        selected_lower = {t.strip().lower() for t in selected_titles if t.strip()}
        if not dest_name and num_selected >= MINIMUM_SOURCE_NOTEBOOKS:
            self._execute_merge_button.disabled = True
            self.suggested_destination_name = None
            warning_msg = "Destination notebook name cannot be empty."
            self._execute_merge_button.tooltip = warning_msg
            self.collision_warning = warning_msg
            self._update_collision_banner(warning_msg)
        elif dest_lower in selected_lower and num_selected >= MINIMUM_SOURCE_NOTEBOOKS:
            self._execute_merge_button.disabled = True
            self.suggested_destination_name = suggested
            warning_msg = (
                "Destination notebook cannot match a selected source notebook: "
                f"'{dest_name}' collides with source titles. Suggested: '{suggested}'."
            )
            self._execute_merge_button.tooltip = (
                "Destination notebook cannot match a selected source notebook"
            )
            self.collision_warning = warning_msg
            self._update_collision_banner(warning_msg)
        elif not is_valid and num_selected >= MINIMUM_SOURCE_NOTEBOOKS:
            # Existing destination collision: Preview & Confirm stays enabled for JIT warning
            self._execute_merge_button.disabled = False
            self._execute_merge_button.tooltip = (
                f"Preview merge (destination '{dest_name}' already exists)"
            )
            self.suggested_destination_name = suggested
            warning_msg = (
                f"Notebook '{dest_name}' already exists—overwrite all sources? "
                f"Suggested: '{suggested}'."
            )
            self.collision_warning = warning_msg
            self._update_collision_banner(warning_msg)
        else:
            if num_selected >= MINIMUM_SOURCE_NOTEBOOKS:
                self._execute_merge_button.disabled = False
                self._execute_merge_button.tooltip = "Preview merged notebook before confirming"
            self.collision_warning = None
            self.suggested_destination_name = None
            self._update_collision_banner(None)

        return is_valid, suggested

    def preview_merge(self) -> MultiNotebookConsolidationResult | None:
        """Execute dry-run merge preview and populate Preview & Confirm panel."""
        return self.run_merge(dry_run=True)

    def execute_merge(self) -> MultiNotebookConsolidationResult | None:
        """Execute confirmed non-dry-run merge."""
        return self.run_merge(dry_run=False)

    def merge_selected_notebooks(
        self,
        dest_notebook_title: str | None = None,
        *,
        allow_overwrite: bool = False,
        dry_run: bool = False,
    ) -> MultiNotebookConsolidationResult | None:
        """Direct method for running merge matching workspace contract."""
        if dest_notebook_title is not None:
            self.set_destination_name(dest_notebook_title)
        self.set_allow_overwrite(allow_overwrite)
        return self.run_merge(dry_run=dry_run)

    def _palette(self) -> SemanticPalette:
        return get_semantic_palette(resolve_is_dark(getattr(self.app, "_page", None)))

    def _reset_target_selection_state(self) -> None:
        """Reset destructive overwrite state, stale previews, and ProgressBar."""
        self.allow_overwrite = False
        self._preview_result = None
        self._preview_confirm_container.visible = False
        self._jit_collision_container.visible = False
        self._jit_overwrite_confirm_checkbox.value = False
        self._preview_bundle_viewer.value = ""
        self._progress_bar.value = 0.0
        self._progress_bar.visible = False

    def _clear_preview(self) -> None:
        self._preview_result = None
        self._preview_confirm_container.visible = False
        self._jit_collision_container.visible = False
        self._jit_overwrite_confirm_checkbox.value = False
        self._preview_bundle_viewer.value = ""

    def _populate_preview_panel(
        self,
        result: MultiNotebookConsolidationResult,
        dest_name: str,
        existing_titles: list[str],
    ) -> None:
        """Populate Preview & Confirm panel with merged bundles and JIT collision warning."""
        self._preview_result = result
        self._preview_stats_text.value = (
            f"Destination: '{result.target_notebook_name}' | "
            f"Bundles: {len(result.bundles)} | "
            f"Word savings: {result.word_count_savings:,} words | "
            f"Bundle reduction: {result.bundle_count_reduction}"
        )
        chunks = [
            f"=== Bundle {idx}: {b.title} ===\n{b.content}"
            for idx, b in enumerate(result.bundles, 1)
        ]
        self._preview_bundle_viewer.value = "\n\n".join(chunks) or "(No merged text)"

        dest_exists = dest_name.strip().lower() in {
            t.strip().lower() for t in existing_titles if t.strip()
        }
        self._jit_collision_container.visible = dest_exists
        if dest_exists:
            self._jit_collision_text.value = (
                f"Notebook '{dest_name}' already exists—overwrite all sources?"
            )
        else:
            self._jit_collision_text.value = ""
        self._preview_confirm_container.visible = True

    def _validate_merge_inputs(
        self,
        *,
        dry_run: bool,
    ) -> tuple[str, list[str], list[str]] | None:
        """Validate selection and destination name before running merge."""
        if not self.is_selection_valid:
            msg = f"Please select at least {MINIMUM_SOURCE_NOTEBOOKS} source notebooks to merge."
            self._set_status(msg, is_error=True)
            self._selection_warning.visible = True
            self.update_page()
            return None

        self._selection_warning.visible = False
        dest_name = (self._dest_name_field.value or self.destination_notebook_name).strip()
        if not dest_name:
            self._set_status("Destination notebook name cannot be empty.", is_error=True)
            return None

        selected_titles = self.selected_source_titles
        if len(selected_titles) < MINIMUM_SOURCE_NOTEBOOKS:
            msg = f"Please select at least {MINIMUM_SOURCE_NOTEBOOKS} source notebooks to merge."
            self._set_status(msg, is_error=True)
            self._selection_warning.visible = True
            self.update_page()
            return None
        existing_titles = self._get_existing_titles()
        is_valid, suggested = validate_merge_destination_name(
            dest_name=dest_name,
            selected_source_titles=selected_titles,
            existing_titles=existing_titles,
            allow_overwrite=self.allow_overwrite,
        )

        selected_lower = {t.strip().lower() for t in selected_titles if t.strip()}
        if dest_name.lower() in selected_lower:
            msg = (
                f"Destination collision: '{dest_name}' matches a selected source. "
                f"Suggested: '{suggested}'"
            )
            self._set_status(msg, is_error=True)
            return None

        if not dry_run and not is_valid:
            msg = f"Destination collision: '{dest_name}' exists. Suggested: '{suggested}'"
            self._set_status(msg, is_error=True)
            return None

        return dest_name, selected_titles, existing_titles

    def run_merge(
        self,
        *,
        dry_run: bool = False,
    ) -> MultiNotebookConsolidationResult | None:
        """Run multi-notebook merge with background dispatch via PipelineCoordinator."""
        if self.merge_in_progress:
            return None
        validated = self._validate_merge_inputs(dry_run=dry_run)
        if validated is None:
            return None
        dest_name, selected_titles, existing_titles = validated

        source_groups = self._collect_source_groups(selected_titles)
        provider = self._resolve_target_provider(dry_run=dry_run)

        self.merge_in_progress = True
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._execute_merge_button.disabled = True
        self._confirm_merge_button.disabled = True
        self._cancel_preview_button.disabled = True
        self._set_status(
            f"Merging {len(selected_titles)} notebooks into '{dest_name}' (dry_run={dry_run})..."
        )

        def _task() -> MultiNotebookConsolidationResult:
            res = self.sync_coordinator.execute_merge(
                source_notebooks=source_groups,
                target_notebook_name=dest_name,
                target_provider=provider if (self.export_target_enabled and not dry_run) else None,
                dry_run=dry_run,
                allow_overwrite=True if dry_run else self.allow_overwrite,
                existing_destination_titles=existing_titles,
                skipped_unextractable=self.skipped_unextractable,
            )

            if not dry_run:
                self._persist_merged_outputs(res, dest_name)
            return res

        def _on_success(result: MultiNotebookConsolidationResult) -> None:
            self.merge_in_progress = False
            self._progress_bar.visible = False
            self._progress_bar.value = 0.0
            self._confirm_merge_button.disabled = False
            self._cancel_preview_button.disabled = False
            self.last_result = result
            self.unextractable_warnings = list(result.unextractable_warnings)
            self.skipped_unextractable = list(result.skipped_unextractable)
            self._update_unextractable_banner()
            self._render_result_summary(result)

            if dry_run:
                self._populate_preview_panel(result, dest_name, existing_titles)
            else:
                self._clear_preview()
                self.set_allow_overwrite(False)

            self.check_destination_collision()

            msg = (
                f"Multi-notebook merge -> '{result.target_notebook_name}' "
                f"(dry_run={result.dry_run}): bundles={len(result.bundles)}, "
                f"savings={result.word_count_savings}w, "
                f"bundle_reduction={result.bundle_count_reduction}, "
                f"uploaded={len(result.uploaded_doc_ids)}."
            )
            self._set_status(msg)
            self.update_page()

        def _on_failure(exc: BaseException) -> None:
            self.merge_in_progress = False
            self._progress_bar.visible = False
            self._progress_bar.value = 0.0
            self._confirm_merge_button.disabled = False
            self._cancel_preview_button.disabled = False
            self.check_destination_collision()
            self._record_error(exc)

        page = getattr(self.app, "_page", None)
        try:
            return self.coordinator.run_background_task(
                _task,
                page=page,
                on_complete=_on_success,
                on_error=_on_failure,
                workspace_state=self.state,
            )
        except Exception as exc:  # noqa: BLE001
            _on_failure(exc)
            return None

    def build(self) -> ft.Control:
        """Construct and return the root Flet control container for Merge Notebooks."""
        input_w = self._input_width()
        self._dest_dropdown.width = input_w
        self._dest_name_field.width = input_w
        self._preview_bundle_viewer.width = input_w

        self._render_source_checklist()
        self._sync_auth_prompt()
        self._update_unextractable_banner()
        self.check_destination_collision()

        header_section = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.CALL_MERGE, size=24, color=ft.Colors.PRIMARY),
                        ft.Text("Merge Notebooks", size=20, weight=ft.FontWeight.BOLD),
                    ],
                    wrap=True,
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                ),
                ft.Text(
                    "Select two or more NotebookLM notebooks, preview the merged bundle, "
                    "and confirm.",
                    color=ft.Colors.ON_SURFACE_VARIANT,
                    size=13,
                ),
            ],
            spacing=SPACING_XS,
        )

        source_section = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    f"1. NotebookLM Notebooks (Select {MINIMUM_SOURCE_NOTEBOOKS}+)",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                self._refresh_button,
                            ],
                            wrap=True,
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        self._sign_in_prompt_container,
                        self._empty_notebooks_text,
                        self._selection_warning,
                        self._source_checklist_column,
                    ],
                    spacing=SPACING_S,
                ),
                padding=12,
            ),
        )

        dest_section = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "2. Destination Notebook",
                            weight=ft.FontWeight.BOLD,
                            size=14,
                        ),
                        self._collision_banner,
                        self._dest_dropdown,
                        ft.Row(
                            controls=[
                                self._dest_name_field,
                                self._create_new_dest_button,
                                self._use_suggested_button,
                            ],
                            wrap=True,
                            spacing=SPACING_S,
                            run_spacing=SPACING_S,
                        ),
                    ],
                    spacing=SPACING_S,
                ),
                padding=12,
            ),
        )

        action_section = ft.Row(
            controls=[
                self._execute_merge_button,
            ],
            wrap=True,
            spacing=SPACING_S,
            run_spacing=SPACING_S,
        )

        status_section = ft.Column(
            controls=[
                self._progress_bar,
                self._preview_confirm_container,
                self._status_text,
                self._result_card,
            ],
            spacing=6,
        )

        self._root_control = ft.Column(
            controls=[
                header_section,
                ft.Divider(height=1),
                self._unextractable_banner,
                source_section,
                dest_section,
                action_section,
                status_section,
            ],
            spacing=SPACING_M,
            scroll=ft.ScrollMode.ALWAYS,
        )
        return self._root_control

    # --- Private Helpers ---

    def _sync_inventory_from_state(self) -> None:
        """Sync live inventory from state.live_notebooks and custom sources."""
        titles_seen = {
            t
            for nb in self.live_notebooks
            if isinstance(nb, dict) and (t := nb.get("title") or nb.get("id", ""))
        }
        if self.state.live_notebooks:
            for nb in self.state.live_notebooks:
                if not isinstance(nb, dict):
                    continue
                nb_title = nb.get("title") or nb.get("id", "")
                if nb_title and nb_title not in titles_seen:
                    self.live_notebooks.append(nb)
                    titles_seen.add(nb_title)

        options = [
            ft.dropdown.Option(key=title, text=title)
            for nb in self.live_notebooks
            if isinstance(nb, dict) and (title := nb.get("title") or nb.get("id", ""))
        ]
        self._dest_dropdown.options = options

    def _get_existing_titles(self) -> list[str]:
        """Return all existing notebook titles known to inventory or state."""
        existing: list[str] = [
            nb.get("title", "")
            for nb in self.live_notebooks or ()
            if isinstance(nb, dict) and nb.get("title")
        ]
        for name in self._custom_source_groups:
            if name not in existing:
                existing.append(name)
        for slug in self.state.sessions:
            if slug not in existing:
                existing.append(slug)
        return existing

    def _collect_source_groups(self, selected_titles: Sequence[str]) -> list[dict[str, Any]]:
        """Collect source document groups and unextractable items for consolidation engine."""
        provider = self._resolve_target_provider(dry_run=False)
        return [self._resolve_single_title_group(title, provider) for title in selected_titles]

    def _resolve_single_title_group(
        self,
        title: str,
        provider: Any,  # noqa: ANN401
    ) -> dict[str, Any]:
        """Resolve documents and unextractables for a single source title."""
        if title in self._custom_source_groups:
            return {
                "name": title,
                "title": title,
                "documents": list(self._custom_source_groups[title]),
                "skipped_unextractable": list(self._custom_unextractable.get(title, [])),
            }

        provider_group = self._resolve_from_target_provider(title, provider)
        if provider_group is not None:
            return provider_group

        slug = sanitize_notebook_slug(title)
        if slug in self.state.sessions:
            session = self.state.sessions[slug]
            session_unext = [
                str(item.get("title") or item.get("id") or "unextractable")
                for item in session.candidate_sources
                if str(item.get("extractable", "true")).lower() == "false"
            ]
            return {
                "name": title,
                "title": title,
                "documents": list(session.extracted_documents),
                "skipped_unextractable": session_unext,
            }

        active_slug = sanitize_notebook_slug(self.state.active_notebook)
        if slug == active_slug and self.state.extracted_documents:
            return {
                "name": title,
                "title": title,
                "documents": list(self.state.extracted_documents),
                "skipped_unextractable": [],
            }

        return {
            "name": title,
            "title": title,
            "documents": [],
            "skipped_unextractable": [],
        }

    def _resolve_from_target_provider(
        self,
        title: str,
        provider: Any,  # noqa: ANN401
    ) -> dict[str, Any] | None:
        """Attempt to resolve documents and unextractables from active target provider."""
        if provider is None or not hasattr(provider, "list_sources"):
            return None

        matched_id = None
        for nb in self.live_notebooks or ():
            if isinstance(nb, dict) and (nb.get("title") == title or nb.get("id") == title):
                matched_id = nb.get("id")
                break
        if not matched_id:
            return None

        try:
            raw_sources = provider.list_sources(matched_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed listing sources for %s: %s", title, exc)
            self._set_status(f"Failed loading sources for '{title}': {exc}", is_error=True)
            return None

        docs: list[SourceDocument] = []
        unext: list[str] = []
        for s in raw_sources or ():
            if not isinstance(s, dict):
                continue
            is_ext = str(s.get("extractable", "true")).strip().lower() != "false"
            raw_content = "" if s.get("content") is None else str(s.get("content", ""))
            content = raw_content.strip()
            s_title = str(s.get("title") or s.get("id") or "Untitled")
            if is_ext and content:
                docs.append(
                    SourceDocument(
                        id="" if s.get("id") is None else str(s.get("id", "")),
                        title=s_title,
                        content=raw_content,
                    )
                )
            else:
                unext.append(s_title)
        return {
            "name": title,
            "title": title,
            "documents": docs,
            "skipped_unextractable": unext,
        }

    def _resolve_target_provider(self, *, dry_run: bool) -> Any:  # noqa: ANN401
        """Resolve active target provider backend."""
        custom_provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if custom_provider is not None:
            return custom_provider
        if dry_run:
            return None
        gateway = getattr(self.app, "_target_gateway", None)
        if self.state.target_backend == "NotebookLM" and gateway is None:
            return None
        try:
            cfg = self.config_store.load()
            ws_dir = self.workspace_dir
            vault_path = Path(
                self.obsidian_vault_dir or cfg.obsidian_vault_dir or (ws_dir / "vault")
            )
            return build_target_provider(
                self.state.target_backend,
                base_url=self.state.target_endpoint,
                api_key=self.state.target_api_key,
                vault_dir=vault_path,
                gateway=gateway,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to resolve target provider: %s", exc)
            return None

    def _persist_merged_outputs(
        self, result: MultiNotebookConsolidationResult, dest_name: str
    ) -> None:
        """Persist merged bundles to isolated disk folder and optional coordinator exports."""
        dest_slug = sanitize_notebook_slug(dest_name)
        cfg = self.config_store.load()
        ws_dir = self.workspace_dir

        try:
            dest_dir = resolve_notebook_dir(ws_dir, dest_name)
        except ValidationError:
            dest_dir = ws_dir / "notebooks" / dest_slug
        dest_dir.mkdir(parents=True, exist_ok=True)

        for bundle in result.bundles:
            safe_title = sanitize_notebook_slug(bundle.title)
            safe_id = sanitize_notebook_slug(bundle.id)[:8]
            bundle_file = dest_dir / f"{safe_title}_{safe_id}.md"
            SourceLibraryService.write_text_file_atomic(
                bundle_file,
                bundle.content,
                encoding="utf-8",
            )

        session = self.state.switch_notebook(dest_name)
        session.consolidated_bundles = list(result.bundles)
        self.state.consolidated_bundles = list(result.bundles)
        self.state.save_active_session_state()

        if self.export_obsidian_enabled and result.bundles:
            vault_dir = Path(
                self.obsidian_vault_dir or cfg.obsidian_vault_dir or (ws_dir / "vault")
            )
            self.sync_coordinator.export_to_obsidian(
                documents=result.bundles,
                vault_dir=vault_dir,
                notebook_name=dest_name,
            )

        if self.export_cloud_backup_enabled and result.bundles:
            backup_root = Path(
                self.cloud_backup_dir
                or cfg.cloud_backup_dir
                or (self.state.downloads_dir / "cloud_backups")
            )
            self.sync_coordinator.export_to_cloud_backup(
                documents=result.bundles,
                backup_dir=backup_root,
                notebook_name=dest_name,
                timestamped=True,
            )

    def _render_source_checklist(self) -> None:
        """Render checkboxes for selecting source notebooks and empty state if < 2."""
        items: list[ft.Control] = []
        count = len(self.live_notebooks)
        if count < MINIMUM_SOURCE_NOTEBOOKS:
            self._empty_notebooks_text.value = (
                f"At least {MINIMUM_SOURCE_NOTEBOOKS} notebooks in NotebookLM are required "
                f"to merge. Found: {count}."
            )
            self._empty_notebooks_text.visible = True
        else:
            self._empty_notebooks_text.visible = False

        for nb in self.live_notebooks or ():
            if not isinstance(nb, dict):
                continue
            nb_id = nb.get("id") or nb.get("title", "")
            nb_title = nb.get("title") or nb_id
            count_str = nb.get("source_count", "0")
            is_selected = nb_id in self.selected_source_ids

            items.append(
                ft.Checkbox(
                    label=f"{nb_title} ({count_str} sources)",
                    value=is_selected,
                    on_change=lambda e, tid=nb_id: self._on_checkbox_toggle(e, tid),
                )
            )

        self._source_checklist_column.controls = items
        self._selection_warning.visible = (
            count >= MINIMUM_SOURCE_NOTEBOOKS and not self.is_selection_valid
        )
        self.update_page()

    def _on_checkbox_toggle(
        self,
        e: Any = None,  # noqa: ANN401
        target_id: str = "",
    ) -> None:
        """Handle source checklist checkbox toggle event."""
        val = getattr(getattr(e, "control", None), "value", None)
        self.select_source_notebook(target_id, selected=bool(val))

    def _update_collision_banner(self, message: str | None) -> None:
        """Update collision warning banner visibility and text."""
        if message:
            self._collision_text.value = message
            self._collision_banner.visible = True
        else:
            self._collision_text.value = ""
            self._collision_banner.visible = False
        self.update_page()

    def _update_unextractable_banner(self) -> None:
        """Update unextractable warning banner visibility and items."""
        if self.unextractable_warnings:
            palette = self._palette()
            self._unextractable_column.controls = [
                ft.Text(f"- {w}", size=12, color=palette.warning)
                for w in self.unextractable_warnings
            ]
            self._unextractable_banner.bgcolor = palette.warning_bg
            self._unextractable_banner.border = ft.Border.all(1, palette.warning)
            self._unextractable_banner.visible = True
        else:
            self._unextractable_column.controls = []
            self._unextractable_banner.visible = False
        self.update_page()

    def _render_result_summary(self, result: MultiNotebookConsolidationResult) -> None:
        """Render consolidation summary stats inside result card."""
        stats = [
            f"Target Notebook: {result.target_notebook_name}",
            f"Consolidated Bundles: {len(result.bundles)}",
            f"Word Count Savings: {result.word_count_savings:,} words",
            f"Bundle Reduction: {result.bundle_count_reduction}",
            f"Uploaded Document IDs: {len(result.uploaded_doc_ids)}",
            f"Dry Run: {result.dry_run}",
        ]
        self._result_stats_column.controls = [ft.Text(f"- {s}", size=13) for s in stats]
        self._result_card.visible = True

    def _set_status(self, message: str, *, is_error: bool = False) -> None:
        """Update status message locally and propagate to unified bottom status bar."""
        self.status_message = message
        self._status_text.value = message
        self._status_text.color = ft.Colors.ERROR if is_error else ft.Colors.ON_SURFACE

        set_status_bar = getattr(self.app, "set_status_bar", None)
        if callable(set_status_bar):
            with contextlib.suppress(Exception):
                set_status_bar(message)
        else:
            set_status = getattr(self.app, "set_status", None)
            if callable(set_status):
                with contextlib.suppress(Exception):
                    set_status(message)

    # --- Control Event Handlers ---

    def _on_inline_signin_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        reauth_fn = getattr(self.app, "_on_reauth_click", None)
        if callable(reauth_fn):
            reauth_fn()
            return
        auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
            config_store=self.config_store
        )

        def _auth_task() -> bool:
            gw = getattr(self.app, "_target_gateway", None)
            if gw is not None and hasattr(gw, "close"):
                with contextlib.suppress(Exception):
                    gw.close()
            status = auth_mgr.launch_system_browser_signin("notebooklm")
            return status.status == "connected"

        def _on_done(ok: bool) -> None:  # noqa: FBT001
            self.state.auth_required = not ok
            self._sync_auth_prompt()
            if ok:
                self.refresh_notebooks()
            self.update_page()

        def _on_err(exc: BaseException) -> None:
            self._record_error(exc)

        self.coordinator.run_background_task(
            _auth_task,
            page=getattr(self.app, "_page", None),
            on_complete=_on_done,
            on_error=_on_err,
        )

    def _on_dest_dropdown_selected(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._dest_dropdown.value
        if val:
            self.set_destination_name(str(val))

    def _on_create_new_dest_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._dest_dropdown.value = None
        existing_lower = {t.strip().lower() for t in self._get_existing_titles() if t.strip()}
        candidate = DEFAULT_DESTINATION_NOTEBOOK
        idx = 2
        while candidate.lower() in existing_lower:
            candidate = f"{DEFAULT_DESTINATION_NOTEBOOK} {idx}"
            idx += 1
        self.set_destination_name(candidate)

    def _on_dest_name_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._dest_name_field.value
        self.destination_notebook_name = str(val or "").strip()
        self._reset_target_selection_state()
        self.check_destination_collision()

    def _on_dest_name_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle keyboard Enter on destination input by opening Preview & Confirm."""
        self._on_merge_preview_clicked()

    def _on_jit_overwrite_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._jit_overwrite_confirm_checkbox.value
        self.allow_overwrite = bool(val)
        self.check_destination_collision()

    def _on_merge_preview_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Run merge preview and open Preview & Confirm before mutating remote."""
        self.preview_merge()

    def _on_confirm_merge_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Execute confirmed merge from Preview & Confirm."""
        dest_name = (self._dest_name_field.value or self.destination_notebook_name).strip()
        existing_lower = {t.strip().lower() for t in self._get_existing_titles() if t.strip()}
        dest_exists = dest_name.lower() in existing_lower
        if dest_exists and not bool(self._jit_overwrite_confirm_checkbox.value):
            msg = f"Confirm overwriting existing notebook '{dest_name}' before merging."
            self._set_status(msg, is_error=True)
            self.update_page()
            return
        if dest_exists:
            self.allow_overwrite = True
        self.execute_merge()

    def _on_cancel_preview_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self._clear_preview()
        self._set_status("Merge preview cancelled. No remote changes made.")
        self.update_page()


def build_merge_notebooks_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and mounting Merge Notebooks view."""
    view = MergeNotebooksView(app)
    return view.build()
