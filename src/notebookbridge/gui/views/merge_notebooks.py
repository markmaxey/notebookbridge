"""UC-3: Merge Notebooks view for consolidating multiple source notebooks."""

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
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState
from notebookbridge.gui.targets import build_target_provider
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


class MergeNotebooksView:
    """UC-3 view component for multi-notebook consolidation, collision guarding, and export."""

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

        # Warnings and results
        self.unextractable_warnings: list[str] = []
        self.skipped_unextractable: list[str] = []
        self.last_result: MultiNotebookConsolidationResult | None = None
        self.status_message: str = "Ready to merge notebooks."
        self.merge_in_progress: bool = False

        # Simultaneous export options
        self.export_target_enabled: bool = True
        self.export_obsidian_enabled: bool = False
        self.export_cloud_backup_enabled: bool = False
        self.obsidian_vault_dir: Path | str | None = None
        self.cloud_backup_dir: Path | str | None = None

        # Action Buttons
        self._execute_merge_button = ft.FilledButton(
            "Execute Merge",
            icon=ft.Icons.CALL_MERGE,
            tooltip="Select at least 2 notebooks to merge",
            disabled=True,
            on_click=lambda _e: self.execute_merge(),
        )
        self._preview_merge_button = ft.OutlinedButton(
            "Dry-Run Preview",
            icon=ft.Icons.PREVIEW,
            tooltip="Preview merge without mutating targets",
            on_click=lambda _e: self.preview_merge(),
        )

        # Flet controls (lazily initialized in build())
        self._root_control: ft.Control | None = None
        self._source_checklist_column = ft.Column(spacing=6)
        self._selection_warning = ft.Text(
            f"Please select at least {MINIMUM_SOURCE_NOTEBOOKS} source notebooks to merge.",
            color=ft.Colors.AMBER_800,
            size=12,
            italic=True,
            visible=False,
        )
        self._dest_name_field = ft.TextField(
            label="Destination Notebook Name",
            value=self.destination_notebook_name,
            hint_text="e.g. Consolidated Research",
            expand=True,
            on_change=self._on_dest_name_changed,
            on_submit=self._on_dest_name_submitted,
        )
        self._allow_overwrite_checkbox = ft.Checkbox(
            label="Allow overwrite if destination notebook already exists",
            value=self.allow_overwrite,
            on_change=self._on_allow_overwrite_changed,
        )
        self._collision_text = ft.Text("", size=13, color=ft.Colors.RED_900)
        self._collision_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.RED_700),
                            ft.Text(
                                "Destination Collision Detected",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.RED_900,
                            ),
                        ],
                        spacing=8,
                    ),
                    self._collision_text,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.RED_50,
            border=ft.Border.all(1, ft.Colors.RED_300),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self._unextractable_column = ft.Column(spacing=4)
        self._unextractable_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.AMBER_800),
                            ft.Text(
                                "Unextractable Source Warnings",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.AMBER_900,
                            ),
                        ],
                        spacing=8,
                    ),
                    self._unextractable_column,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.AMBER_50,
            border=ft.Border.all(1, ft.Colors.AMBER_300),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self._target_export_checkbox = ft.Checkbox(
            label="Target Backend (Google NotebookLM or configured provider)",
            value=self.export_target_enabled,
            on_change=self._on_export_target_changed,
        )
        self._obsidian_export_checkbox = ft.Checkbox(
            label="Obsidian Vault",
            value=self.export_obsidian_enabled,
            on_change=self._on_export_obsidian_changed,
        )
        self._obsidian_path_field = ft.TextField(
            label="Obsidian Vault Directory",
            value="",
            hint_text="e.g. ~/Documents/Obsidian/Vault",
            expand=True,
            visible=False,
            on_submit=self._on_dest_name_submitted,
        )
        self._obsidian_browse_button = ft.OutlinedButton(
            "Browse...",
            icon=ft.Icons.FOLDER_OPEN,
            tooltip="Browse for Obsidian Vault folder",
            visible=False,
            on_click=self._on_browse_obsidian_clicked,
        )
        self._backup_export_checkbox = ft.Checkbox(
            label="Cloud Storage Backup",
            value=self.export_cloud_backup_enabled,
            on_change=self._on_export_backup_changed,
        )
        self._cloud_backup_path_field = ft.TextField(
            label="Cloud Backup Directory",
            value="",
            hint_text="e.g. ~/Google Drive/NotebookBridge Backup",
            expand=True,
            visible=False,
            on_submit=self._on_dest_name_submitted,
        )
        self._cloud_backup_browse_button = ft.OutlinedButton(
            "Browse...",
            icon=ft.Icons.FOLDER_OPEN,
            tooltip="Browse for Cloud Backup folder",
            visible=False,
            on_click=self._on_browse_cloud_clicked,
        )
        self._cloud_browse_button = self._cloud_backup_browse_button
        self._status_text = ft.Text(self.status_message, italic=True, size=13)
        self._progress_bar = ft.ProgressBar(visible=False, value=0.0)
        self._result_stats_column = ft.Column(spacing=4)
        self._result_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("Merge Results Summary", weight=ft.FontWeight.BOLD, size=14),
                        self._result_stats_column,
                    ],
                    spacing=8,
                ),
                padding=12,
            ),
            visible=False,
        )

        # Initialize inventory from state
        self._sync_inventory_from_state()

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
        lib_service = getattr(self.app, "source_library_service", None)
        if lib_service is None:
            lib_service = SourceLibraryService()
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

    def _apply_mounted_update(self, control: ft.Control) -> None:
        """Update a single Flet 1.1.4 control only while attached to a live page."""
        if getattr(control, "page", None) is not None:
            with contextlib.suppress(Exception):
                control.update()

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
        for nb in self.live_notebooks:
            nb_id = nb.get("id") or nb.get("title", "")
            if nb_id in self.selected_source_ids:
                titles.append(nb.get("title") or nb_id)
        for custom_id in self._custom_source_groups:
            if custom_id in self.selected_source_ids and custom_id not in titles:
                titles.append(custom_id)
        return titles

    def update_page(self) -> None:
        """Refresh active Flet page if mounted."""
        page = getattr(self.app, "_page", None)
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def attach_target_provider(self, provider: Any) -> None:  # noqa: ANN401
        """Attach explicit target provider backend for compaction and live merge."""
        self.target_provider = provider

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
                        id=str(s.get("id", "")),
                        title=str(s.get("title") or s.get("id", "")),
                        content=str(s.get("content", "")),
                    )
                )
        self._custom_source_groups[notebook_name] = doc_list
        if unextractable is not None:
            self._custom_unextractable[notebook_name] = list(unextractable)

        # Ensure registered notebook is present in live_notebooks inventory
        existing_ids = {nb.get("id") for nb in self.live_notebooks}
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

        self._render_source_checklist()
        self.refresh_unextractable_warnings()
        self.check_destination_collision()

    def set_destination_name(self, name: str) -> None:
        """Programmatically set destination notebook name."""
        self.destination_notebook_name = name.strip() or DEFAULT_DESTINATION_NOTEBOOK
        if self._dest_name_field.value != self.destination_notebook_name:
            self._dest_name_field.value = self.destination_notebook_name
        self.check_destination_collision()

    def set_allow_overwrite(self, allow: bool) -> None:  # noqa: FBT001
        """Programmatically set allow_overwrite flag."""
        self.allow_overwrite = allow
        self._allow_overwrite_checkbox.value = allow
        self.check_destination_collision()

    def set_export_target(self, enabled: bool) -> None:  # noqa: FBT001
        """Toggle export to target backend (Google NotebookLM)."""
        self.export_target_enabled = enabled
        self._target_export_checkbox.value = enabled

    def set_export_obsidian(self, enabled: bool) -> None:  # noqa: FBT001
        """Toggle export to Obsidian vault."""
        self.export_obsidian_enabled = enabled
        self._obsidian_export_checkbox.value = enabled

    def set_export_cloud_backup(self, enabled: bool) -> None:  # noqa: FBT001
        """Toggle export to Cloud Storage Backup directory."""
        self.export_cloud_backup_enabled = enabled
        self._backup_export_checkbox.value = enabled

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
                            "id": str(item.get("id", "")),
                            "title": str(item.get("title", "")),
                            "source_count": str(item.get("source_count", "0")),
                        }
                        for item in fetched
                        if isinstance(item, dict)
                    ]
                    self.live_notebooks = normalized
                    self.state.live_notebooks = normalized
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to refresh live notebooks from provider: %s", exc)

        self._sync_inventory_from_state()
        self._render_source_checklist()
        self.refresh_unextractable_warnings()
        return self.live_notebooks

    def refresh_unextractable_warnings(self) -> list[str]:
        """Scan selected source notebooks and update pre-merge unextractable warnings."""
        selected_titles = self.selected_source_titles
        groups = self._collect_source_groups(selected_titles)
        unext_items: list[str] = []
        for g in groups:
            for u in g.get("skipped_unextractable", []):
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
        if num_selected < MINIMUM_SOURCE_NOTEBOOKS:
            self._execute_merge_button.disabled = True
            self._execute_merge_button.tooltip = "Select at least 2 notebooks to merge"
            self._selection_warning.value = (
                f"Select at least {MINIMUM_SOURCE_NOTEBOOKS} notebooks to merge."
            )
            self._selection_warning.visible = True
        elif not is_valid:
            self._execute_merge_button.disabled = True
            self.suggested_destination_name = suggested
            if dest_name in selected_titles:
                warning_msg = (
                    "Destination notebook cannot match a selected source notebook: "
                    f"'{dest_name}' collides with source titles. Suggested: '{suggested}'."
                )
                self._execute_merge_button.tooltip = (
                    "Destination notebook cannot match a selected source notebook"
                )
            else:
                warning_msg = (
                    f"Destination collision: '{dest_name}' already exists or collides "
                    f"with source titles. Suggested: '{suggested}'. "
                    "Enable overwrite confirmation to proceed."
                )
                self._execute_merge_button.tooltip = (
                    f"Destination collision: '{dest_name}' already exists"
                )
            self.collision_warning = warning_msg
            self._update_collision_banner(warning_msg)
        else:
            self._execute_merge_button.disabled = False
            self._execute_merge_button.tooltip = "Execute merge"
            self._selection_warning.visible = False
            self.collision_warning = None
            self.suggested_destination_name = None
            self._update_collision_banner(None)

        return is_valid, suggested

    def preview_merge(self) -> MultiNotebookConsolidationResult | None:
        """Execute dry-run merge preview."""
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
        """Direct method for running merge matching legacy workspace contract."""
        if dest_notebook_title is not None:
            self.set_destination_name(dest_notebook_title)
        self.set_allow_overwrite(allow_overwrite)
        return self.run_merge(dry_run=dry_run)

    def run_merge(  # noqa: PLR0915
        self,
        *,
        dry_run: bool = False,
    ) -> MultiNotebookConsolidationResult | None:
        """Run multi-notebook merge with background dispatch via PipelineCoordinator."""
        if not self.is_selection_valid:
            msg = f"Please select at least {MINIMUM_SOURCE_NOTEBOOKS} source notebooks to merge."
            self._set_status(msg, is_error=True)
            self._selection_warning.visible = True
            self.update_page()
            return None

        self._selection_warning.visible = False
        dest_name = (self._dest_name_field.value or self.destination_notebook_name).strip()
        if not dest_name:
            msg = "Destination notebook name cannot be empty."
            self._set_status(msg, is_error=True)
            return None

        is_valid, suggested = self.check_destination_collision()
        if not is_valid:
            msg = f"Destination collision: '{dest_name}' exists. Suggested: '{suggested}'"
            self._set_status(msg, is_error=True)
            return None

        selected_titles = self.selected_source_titles
        source_groups = self._collect_source_groups(selected_titles)
        provider = self._resolve_target_provider(dry_run=dry_run)
        existing_titles = self._get_existing_titles()

        self.merge_in_progress = True
        self._progress_bar.value = None
        self._progress_bar.visible = True
        self._execute_merge_button.disabled = True
        self._preview_merge_button.disabled = True
        self._set_status(
            f"Merging {len(selected_titles)} notebooks into '{dest_name}' (dry_run={dry_run})..."
        )

        def _task() -> MultiNotebookConsolidationResult:
            res = self.sync_coordinator.execute_merge(
                source_notebooks=source_groups,
                target_notebook_name=dest_name,
                target_provider=provider if (self.export_target_enabled and not dry_run) else None,
                dry_run=dry_run,
                allow_overwrite=self.allow_overwrite,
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
            self._preview_merge_button.disabled = False
            self.last_result = result
            self.unextractable_warnings = list(result.unextractable_warnings)
            self.skipped_unextractable = list(result.skipped_unextractable)
            self._update_unextractable_banner()
            self._render_result_summary(result)

            if not result.dry_run:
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
            self._preview_merge_button.disabled = False
            self.check_destination_collision()
            report = FriendlyErrorTranslator.translate(exc)
            self.state.last_error = report
            self._set_status(f"{report.title}: {report.user_guidance}", is_error=True)
            self.update_page()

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
        """Construct and return the root Flet control container for UC-3 Merge Notebooks."""
        self._render_source_checklist()
        self._update_unextractable_banner()
        self.check_destination_collision()

        header_section = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.CALL_MERGE, size=24, color=ft.Colors.PRIMARY),
                        ft.Text("Merge Notebooks", size=20, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=8,
                ),
                ft.Text(
                    "Consolidate multiple source notebooks into a unified destination notebook "
                    "with deduplication, overwrite protection, and simultaneous "
                    "multi-target exports.",
                    color=ft.Colors.ON_SURFACE_VARIANT,
                    size=13,
                ),
            ],
            spacing=4,
        )

        source_section = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(
                                    f"Source Notebooks (Select {MINIMUM_SOURCE_NOTEBOOKS} or more)",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.REFRESH,
                                    tooltip="Refresh Notebook Inventory",
                                    on_click=lambda _e: self.refresh_notebooks(),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        self._selection_warning,
                        self._source_checklist_column,
                    ],
                    spacing=8,
                ),
                padding=12,
            ),
        )

        dest_section = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "Destination Notebook & Collision Guard",
                            weight=ft.FontWeight.BOLD,
                            size=14,
                        ),
                        self._collision_banner,
                        ft.Row(
                            controls=[
                                self._dest_name_field,
                                ft.OutlinedButton(
                                    "Use Suggested",
                                    icon=ft.Icons.AUTO_FIX_HIGH,
                                    on_click=lambda _e: self.apply_suggested_destination_name(),
                                ),
                            ],
                            spacing=8,
                        ),
                        self._allow_overwrite_checkbox,
                    ],
                    spacing=8,
                ),
                padding=12,
            ),
        )

        export_section = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("Simultaneous Export Targets", weight=ft.FontWeight.BOLD, size=14),
                        self._target_export_checkbox,
                        self._obsidian_export_checkbox,
                        ft.Row(
                            controls=[
                                self._obsidian_path_field,
                                self._obsidian_browse_button,
                            ],
                            spacing=8,
                        ),
                        self._backup_export_checkbox,
                        ft.Row(
                            controls=[
                                self._cloud_backup_path_field,
                                self._cloud_backup_browse_button,
                            ],
                            spacing=8,
                        ),
                    ],
                    spacing=6,
                ),
                padding=12,
            ),
        )

        action_section = ft.Row(
            controls=[
                self._preview_merge_button,
                self._execute_merge_button,
            ],
            spacing=10,
        )

        status_section = ft.Column(
            controls=[
                self._progress_bar,
                self._status_text,
                self._result_card,
            ],
            spacing=6,
        )

        self._root_control = ft.Container(
            content=ft.Column(
                controls=[
                    header_section,
                    ft.Divider(height=1),
                    self._unextractable_banner,
                    source_section,
                    dest_section,
                    export_section,
                    action_section,
                    status_section,
                ],
                spacing=12,
                scroll=ft.ScrollMode.AUTO,
            ),
            padding=16,
            expand=True,
        )
        return self._root_control

    # --- Private Helpers ---

    def _sync_inventory_from_state(self) -> None:
        """Sync live inventory from state.live_notebooks, state.sessions, and custom sources."""
        titles_seen = {nb.get("title") for nb in self.live_notebooks if nb.get("title")}
        if self.state.live_notebooks:
            for nb in self.state.live_notebooks:
                nb_title = nb.get("title") or nb.get("id", "")
                if nb_title and nb_title not in titles_seen:
                    self.live_notebooks.append(nb)
                    titles_seen.add(nb_title)

        for slug, session in self.state.sessions.items():
            if slug not in titles_seen:
                self.live_notebooks.append(
                    {
                        "id": slug,
                        "title": slug,
                        "source_count": str(
                            len(session.candidate_sources) or len(session.extracted_documents)
                        ),
                    }
                )
                titles_seen.add(slug)

    def _get_existing_titles(self) -> list[str]:
        """Return all existing notebook titles known to inventory or state."""
        existing: list[str] = [nb.get("title", "") for nb in self.live_notebooks if nb.get("title")]
        for name in self._custom_source_groups:
            if name not in existing:
                existing.append(name)
        for slug in self.state.sessions:
            if slug not in existing:
                existing.append(slug)
        return existing

    def _collect_source_groups(self, selected_titles: Sequence[str]) -> list[dict[str, Any]]:
        """Collect source document groups and unextractable items for consolidation engine."""
        groups: list[dict[str, Any]] = []
        provider = self._resolve_target_provider(dry_run=False)

        for title in selected_titles:
            group = self._resolve_single_title_group(title, provider)
            groups.append(group)

        return groups

    def _resolve_single_title_group(
        self,
        title: str,
        provider: Any,  # noqa: ANN401
    ) -> dict[str, Any]:
        """Resolve documents and unextractables for a single source title."""
        # 1. Custom registered source groups
        if title in self._custom_source_groups:
            return {
                "name": title,
                "title": title,
                "documents": list(self._custom_source_groups[title]),
                "skipped_unextractable": list(self._custom_unextractable.get(title, [])),
            }

        # 2. Live target provider listing
        provider_group = self._resolve_from_target_provider(title, provider)
        if provider_group is not None:
            return provider_group

        # 3. State isolated sessions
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

        # 4. Fallback to state extracted documents ONLY if matching active notebook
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
        for nb in self.live_notebooks:
            if nb.get("title") == title or nb.get("id") == title:
                matched_id = nb.get("id")
                break
        if not matched_id:
            return None

        try:
            raw_sources = provider.list_sources(matched_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed listing sources for %s: %s", title, exc)
            return None

        docs: list[SourceDocument] = []
        unext: list[str] = []
        for s in raw_sources:
            is_ext = str(s.get("extractable", "true")).strip().lower() != "false"
            content = str(s.get("content", "")).strip()
            s_title = str(s.get("title") or s.get("id", "Untitled"))
            if is_ext and content:
                docs.append(
                    SourceDocument(
                        id=str(s.get("id", "")),
                        title=s_title,
                        content=str(s.get("content", "")),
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
        except Exception:  # noqa: BLE001
            return None

    def _persist_merged_outputs(
        self, result: MultiNotebookConsolidationResult, dest_name: str
    ) -> None:
        """Persist merged bundles to isolated disk folder, Obsidian vault, and Cloud backup."""
        dest_slug = sanitize_notebook_slug(dest_name)
        cfg = self.config_store.load()
        ws_dir = self.workspace_dir

        # 1. Isolated disk directory under <workspace_dir>/notebooks/<dest_slug>/
        try:
            dest_dir = resolve_notebook_dir(ws_dir, dest_name)
        except ValidationError:
            dest_dir = ws_dir / "notebooks" / dest_slug
        dest_dir.mkdir(parents=True, exist_ok=True)

        for bundle in result.bundles:
            safe_title = sanitize_notebook_slug(bundle.title)
            bundle_file = dest_dir / f"{safe_title}_{bundle.id[:8]}.md"
            bundle_file.write_text(bundle.content, encoding="utf-8")

        # 2. State workspace session persistence
        session = self.state.switch_notebook(dest_name)
        session.consolidated_bundles = list(result.bundles)
        self.state.consolidated_bundles = list(result.bundles)
        self.state.save_active_session_state()

        # 3. Simultaneous Obsidian Vault export
        if self.export_obsidian_enabled and result.bundles:
            vault_dir = Path(
                self.obsidian_vault_dir or cfg.obsidian_vault_dir or (ws_dir / "vault")
            )
            exporter = ObsidianExporter()
            export_docs: list[SourceDocument | Any] = list(result.bundles)
            exporter.export_vault(export_docs, vault_dir=vault_dir, notebook_name=dest_name)

        # 4. Simultaneous Cloud Storage Backup mirroring
        if self.export_cloud_backup_enabled and result.bundles:
            backup_root = Path(
                self.cloud_backup_dir or cfg.cloud_backup_dir or (ws_dir / "cloud_backup")
            )
            backup_dest = backup_root / dest_slug
            backup_dest.mkdir(parents=True, exist_ok=True)
            for bundle in result.bundles:
                safe_title = sanitize_notebook_slug(bundle.title)
                backup_file = backup_dest / f"{safe_title}_{bundle.id[:8]}.md"
                backup_file.write_text(bundle.content, encoding="utf-8")

    def _render_source_checklist(self) -> None:
        """Render checkboxes for selecting source notebooks."""
        items: list[ft.Control] = []
        if not self.live_notebooks:
            items.append(
                ft.Text("No notebooks discovered. Click Refresh to scan.", italic=True, size=12)
            )
        else:
            for nb in self.live_notebooks:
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
        self._selection_warning.visible = not self.is_selection_valid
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
            self._unextractable_column.controls = [
                ft.Text(f"- {w}", size=12, color=ft.Colors.AMBER_900)
                for w in self.unextractable_warnings
            ]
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
        self._status_text.color = ft.Colors.RED_700 if is_error else ft.Colors.ON_SURFACE

        # Update app-level unified bottom status bar if implemented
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

    def _on_dest_name_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._dest_name_field.value
        self.destination_notebook_name = (val or "").strip()
        self.check_destination_collision()

    def _on_allow_overwrite_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._allow_overwrite_checkbox.value
        self.allow_overwrite = bool(val)
        self.check_destination_collision()

    def _on_export_target_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._target_export_checkbox.value
        self.export_target_enabled = bool(val)

    def _on_dest_name_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle keyboard Enter on destination or path inputs."""
        if not self._execute_merge_button.disabled:
            self.execute_merge()
        else:
            self.preview_merge()

    def _on_browse_obsidian_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle browse button click for Obsidian Vault."""
        picker = getattr(self.app, "_file_picker", None)
        if picker is not None and hasattr(picker, "get_directory_path"):
            picker.get_directory_path(dialog_title="Select Obsidian Vault Directory")
        else:
            self._set_status("File picker not attached to current session.")

    def _on_browse_cloud_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle browse button click for Cloud Backup directory."""
        picker = getattr(self.app, "_file_picker", None)
        if picker is not None and hasattr(picker, "get_directory_path"):
            picker.get_directory_path(dialog_title="Select Cloud Backup Directory")
        else:
            self._set_status("File picker not attached to current session.")

    def _on_export_obsidian_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._obsidian_export_checkbox.value
        self.export_obsidian_enabled = bool(val)
        self._obsidian_path_field.visible = bool(val)
        self._obsidian_browse_button.visible = bool(val)
        self.update_page()

    def _on_export_backup_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self._backup_export_checkbox.value
        self.export_cloud_backup_enabled = bool(val)
        self._cloud_backup_path_field.visible = bool(val)
        self._cloud_backup_browse_button.visible = bool(val)
        self.update_page()


def build_merge_notebooks_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and mounting UC-3 Merge Notebooks view."""
    view = MergeNotebooksView(app)
    return view.build()
