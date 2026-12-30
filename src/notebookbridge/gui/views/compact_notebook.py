"""Compact a Notebook view with live NotebookLM browser and Preview & Confirm."""

from __future__ import annotations

import contextlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import flet as ft

from notebookbridge.domain.exceptions import ContentLossBlockedError, StateError, ValidationError
from notebookbridge.domain.models import (
    ContextMetadata,
    SourceDocument,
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
from notebookbridge.services.metadata_audit import MetadataAuditService
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    CompactionTargetMode,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.domain.target import TargetProvider
    from notebookbridge.services.pruning_service import SourcePruningEngine

logger = logging.getLogger(__name__)

DEFAULT_NOTEBOOK_NAME: Final[str] = ""
SUMMARY_ENTITIES_LIMIT: Final[int] = 3
_DESKTOP_INPUT_WIDTH: Final[int] = 340
_MOBILE_INPUT_WIDTH: Final[int] = 260


class CompactNotebookView:
    """View component for single-notebook compaction with live browser and Preview & Confirm."""

    def __init__(
        self,
        app: Any,  # noqa: ANN401
        compaction_engine: SingleNotebookCompactionEngine | None = None,
        pruning_engine: SourcePruningEngine | None = None,
        target_provider: TargetProvider | None = None,
        sync_coordinator: NotebookSyncCoordinator | None = None,
    ) -> None:
        self.app: Any = app
        self.compaction_engine: SingleNotebookCompactionEngine = (
            compaction_engine or SingleNotebookCompactionEngine()
        )
        self.pruning_engine: SourcePruningEngine | None = pruning_engine
        self.target_provider: TargetProvider | None = target_provider
        self._sync_coordinator: NotebookSyncCoordinator | None = sync_coordinator

        # State tracking
        self.target_mode: CompactionTargetMode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
        self.last_compaction_result: CompactionResult | None = None
        self._preview_result: CompactionResult | None = None
        self._unextractable_sources_map: dict[str, list[str]] = {}
        self.entities_at_risk: list[str] = []
        self.guardrail_blocked: bool = False
        self.guardrail_enabled: bool = pruning_engine is not None
        self.pruning_query: str = ""
        self._status_message: str = "Select a notebook from NotebookLM to compact."
        self.archive_dir_override: Path | None = None
        self.is_compacting: bool = False
        self.is_refreshing: bool = False
        self._selected_notebook_name: str = self._initial_notebook_name()

        self._init_browser_and_mode_controls()
        self._init_guardrail_and_preview_controls()

        self._sync_inventory_from_state()
        self._sync_auth_prompt()

    def _init_browser_and_mode_controls(self) -> None:
        """Initialize live NotebookLM browser, mode radio, and target name controls."""
        input_w = self._input_width()

        # --- 1. Live NotebookLM Notebook Browser ---
        self.refresh_button = ft.FilledButton(
            "Refresh Notebooks",
            icon=ft.Icons.REFRESH,
            tooltip="Refresh live Google NotebookLM notebook list",
            on_click=self._on_refresh_clicked,
        )
        palette = self._palette()
        self.create_new_notebook_cta = ft.OutlinedButton(
            "Create New Notebook",
            icon=ft.Icons.ADD,
            tooltip="Configure a new compacted destination notebook",
            on_click=self._on_create_new_cta_clicked,
        )
        self.sign_in_button = ft.FilledButton(
            "Sign in to NotebookLM",
            icon=ft.Icons.LOGIN,
            tooltip="Authenticate Google NotebookLM session",
            on_click=self._on_inline_signin_clicked,
        )
        self.sign_in_prompt_container = ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.LOCK_OUTLINE, color=palette.warning),
                    ft.Text(
                        "Sign in to Google NotebookLM to browse live notebooks.",
                        size=13,
                        color=palette.warning,
                    ),
                    self.sign_in_button,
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
        self.empty_notebooks_text = ft.Text(
            "No notebooks found in Google NotebookLM. Click 'Create New Notebook' to create one.",
            size=13,
            italic=True,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.empty_state_container = ft.Container(
            content=ft.Column(
                controls=[
                    self.empty_notebooks_text,
                    self.create_new_notebook_cta,
                ],
                spacing=SPACING_S,
            ),
            padding=SPACING_S,
            visible=False,
        )
        self.notebook_browser_column = ft.Column(spacing=SPACING_XS)
        self.notebook_browser_group = ft.RadioGroup(
            content=self.notebook_browser_column,
            value=self._selected_notebook_name or None,
            on_change=self._on_browser_selection_changed,
        )

        # --- 2. Target Mode Choice ---
        self.create_new_radio = ft.Radio(
            value=CompactionTargetMode.CREATE_NEW_NOTEBOOK.value,
            label="Create New Notebook",
        )
        self.replace_inplace_radio = ft.Radio(
            value=CompactionTargetMode.REPLACE_IN_PLACE.value,
            label="Replace in Place",
        )
        self.target_mode_radio = ft.RadioGroup(
            content=ft.Column(
                controls=[
                    self.create_new_radio,
                    self.replace_inplace_radio,
                ],
                spacing=SPACING_XS,
            ),
            value=self.target_mode.value,
            on_change=self._on_target_mode_radio_changed,
        )

        # 2a. CREATE_NEW_NOTEBOOK Section
        self.new_notebook_name_field = ft.TextField(
            label="New Compacted Notebook Name",
            value="",
            hint_text="Blank defaults to '<name> (Compacted YYYY-MM-DD)'",
            width=input_w,
            on_change=self._on_new_notebook_name_changed,
            on_submit=self._on_field_submitted,
        )
        self.target_name_collision_text = ft.Text(
            "",
            size=13,
            color=ft.Colors.ON_ERROR_CONTAINER,
        )
        self.target_name_collision_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.ERROR),
                            ft.Text(
                                "Target Name Already Exists",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.ON_ERROR_CONTAINER,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self.target_name_collision_text,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border=ft.Border.all(1, ft.Colors.ERROR),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self.unextractable_warning_column = ft.Column(spacing=SPACING_XS)
        self.unextractable_warning_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=palette.warning),
                            ft.Text(
                                "Unextractable Source Warning",
                                weight=ft.FontWeight.BOLD,
                                color=palette.warning,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    ft.Text(
                        "The following unextractable sources remain only in the original "
                        "notebook and will not be copied:",
                        size=12,
                        color=palette.warning,
                    ),
                    self.unextractable_warning_column,
                ],
                spacing=6,
            ),
            bgcolor=palette.warning_bg,
            border=ft.Border.all(1, palette.warning),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self.create_new_section = ft.Column(
            controls=[
                self.new_notebook_name_field,
                self.target_name_collision_banner,
                self.unextractable_warning_container,
            ],
            spacing=SPACING_S,
            visible=True,
        )

        # 2b. REPLACE_IN_PLACE Section & Destructive Confirmation
        self.confirm_replace_checkbox = ft.Checkbox(
            label="Confirm replacing original notebook sources in place (local backup saved first)",
            value=False,
            on_change=self._on_confirm_replace_changed,
        )
        self.replace_backup_notice = ft.Text(
            "A timestamped local backup is saved under <workspace>/archives/ before replacement.",
            size=12,
            italic=True,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.replace_section = ft.Column(
            controls=[
                self.replace_backup_notice,
            ],
            spacing=6,
            visible=False,
        )

        # --- 3. Content Loss Safety Guardrail ---
        self._init_guardrail_section(input_w)

    def _init_guardrail_and_preview_controls(self) -> None:
        """Initialize guardrail, optional exports, Preview & Confirm, and status controls."""
        input_w = self._input_width()
        self._init_preview_and_status_controls(input_w)

    def _init_guardrail_section(self, input_w: int) -> None:
        _ = input_w
        self.force_prune_checkbox = ft.Checkbox(
            label="Force prune (allow removing more content than usual)",
            value=False,
            on_change=self._on_force_prune_changed,
        )
        self.content_loss_text = ft.Text("", size=12, color=ft.Colors.ON_ERROR_CONTAINER)
        self.content_loss_column = ft.Column(spacing=SPACING_XS)
        self.content_loss_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.BLOCK, color=ft.Colors.ERROR),
                            ft.Text(
                                "Content Loss Guardrail Blocked",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.ON_ERROR_CONTAINER,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self.content_loss_text,
                    self.content_loss_column,
                    ft.Text(
                        "Pruning would drop high-value unique entities. "
                        "Confirm 'Force Prune' to proceed.",
                        size=12,
                        color=ft.Colors.ON_ERROR_CONTAINER,
                    ),
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border=ft.Border.all(1, ft.Colors.ERROR),
            border_radius=8,
            padding=12,
            visible=False,
        )

        # --- 4. Optional Extra Exports (TD-036 delegated to NotebookSyncCoordinator) ---
        self.keep_local_backup_checkbox = ft.Checkbox(
            label="Keep Local Backup (Disk)",
            value=True,
        )
        self.export_obsidian_checkbox = ft.Checkbox(
            label="Export to Obsidian Vault",
            value=False,
            on_change=self._on_export_obsidian_changed,
        )
        self.obsidian_vault_field = ft.TextField(
            label="Obsidian Vault Directory",
            value="",
            hint_text="Default: ~/.notebookbridge/obsidian_vault",
            visible=False,
            width=input_w,
        )
        self.cloud_storage_backup_checkbox = ft.Checkbox(
            label="Cloud Storage Backup",
            value=False,
        )

    def _init_preview_and_status_controls(self, input_w: int) -> None:
        """Initialize Preview & Confirm panel and status output controls."""
        # --- 5. Primary CTA & Preview & Confirm Panel ---
        self.execute_button = ft.FilledButton(
            "Compact Notebook",
            icon=ft.Icons.COMPRESS,
            tooltip="Audit metadata and preview lossless compaction before modifying NotebookLM",
            disabled=not bool(self._selected_notebook_name.strip()),
            on_click=self._on_compact_clicked,
        )
        self.progress_bar = ft.ProgressBar(value=0.0, visible=False)

        self.preview_stats_text = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        self.preview_audit_text = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.preview_bundle_viewer = ft.TextField(
            label="Compacted Bundle Preview (Inspect Before Confirming)",
            value="",
            multiline=True,
            read_only=True,
            min_lines=5,
            max_lines=12,
            width=input_w,
        )
        self.destructive_warning_text = ft.Text(
            "Destructive Action: Replace in Place deletes original extractable sources "
            "and uploads compacted bundles.",
            size=13,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_ERROR_CONTAINER,
        )
        self.destructive_warning_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.ERROR),
                            ft.Text(
                                "Replace in Place Confirmation Required",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.ON_ERROR_CONTAINER,
                            ),
                        ],
                        spacing=SPACING_S,
                    ),
                    self.destructive_warning_text,
                    self.confirm_replace_checkbox,
                ],
                spacing=SPACING_S,
            ),
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border=ft.Border.all(2, ft.Colors.ERROR),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self.confirm_compact_button = ft.FilledButton(
            "Confirm & Compact",
            icon=ft.Icons.CHECK_CIRCLE,
            tooltip="Apply compacted bundles to NotebookLM",
            on_click=self._on_confirm_compact_clicked,
        )
        self.cancel_preview_button = ft.OutlinedButton(
            "Cancel",
            icon=ft.Icons.CLOSE,
            tooltip="Cancel preview without changing remote notebook",
            on_click=self._on_cancel_preview_clicked,
        )
        self.preview_confirm_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Preview & Confirm", weight=ft.FontWeight.BOLD, size=15),
                    self.preview_stats_text,
                    self.preview_audit_text,
                    self.preview_bundle_viewer,
                    self.destructive_warning_container,
                    ft.Row(
                        controls=[
                            self.confirm_compact_button,
                            self.cancel_preview_button,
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

        # --- 6. Status & Metrics Output ---
        self.status_text = ft.Text(self._status_message, italic=True, size=13)
        self.metrics_summary_text = ft.Text("", selectable=True, size=12)
        self.backup_path_text = ft.Text(
            "", size=12, color=ft.Colors.ON_SURFACE_VARIANT, selectable=True
        )
        self.metrics_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text("Compaction Metrics Summary", weight=ft.FontWeight.BOLD, size=14),
                    self.metrics_summary_text,
                    self.backup_path_text,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=8,
            padding=12,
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
            compaction_engine=self.compaction_engine,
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

    def _page(self) -> ft.Page | None:
        """Retrieve attached Flet page if available."""
        return getattr(self.app, "_page", None)

    def update_page(self) -> None:
        """Refresh active Flet page if mounted."""
        sync_fn = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_fn):
            with contextlib.suppress(Exception):
                sync_fn()
        page = self._page()
        if page is not None:
            with contextlib.suppress(Exception):
                page.update()

    def record_error(self, exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator and update feedback control."""
        msg = str(exc).lower()
        if "not authenticated" in msg or "notebookbridge auth" in msg:
            self.state.auth_required = True
        self._sync_auth_prompt()
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if hasattr(self.app, "_last_error_exc") or hasattr(self.app, "_sync_error_banner"):
            with contextlib.suppress(Exception):
                self.app._last_error_exc = exc  # noqa: SLF001
        if feedback_control is not None:
            feedback_control.value = f"{report.title}: {report.user_guidance}"
        self.update_page()

    def _initial_notebook_name(self) -> str:
        """Return initial notebook name from state or constant."""
        ws_state = getattr(self.app, "workspace_state", None)
        if isinstance(ws_state, GuiWorkspaceState) and ws_state.active_notebook:
            return ws_state.active_notebook
        return DEFAULT_NOTEBOOK_NAME

    def _is_notebooklm_authenticated(self) -> bool:
        """Check whether NotebookLM session or injected provider/gateway is ready."""
        if self.state.auth_required:
            return False
        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        gateway = getattr(self.app, "_target_gateway", None)
        if provider is not None or gateway is not None:
            return True
        if self.state.live_notebooks:
            return True
        cfg_store = getattr(self.app, "config_store", None)
        try:
            auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
                config_store=cfg_store if isinstance(cfg_store, AppConfigStore) else None
            )
            return auth_mgr.get_status("notebooklm").status == "connected"
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed checking NotebookLM auth status: %s", exc)
            return False

    def _sync_auth_prompt(self) -> None:
        """Show inline NotebookLM sign-in prompt when session is unauthenticated."""
        self.sign_in_prompt_container.visible = not self._is_notebooklm_authenticated()

    def _sync_inventory_from_state(self) -> None:
        """Sync live notebook inventory from state to the single-select browser."""
        notebooks = self.state.live_notebooks
        controls: list[ft.Control] = []
        titles: list[str] = []
        for nb in notebooks or ():
            if not isinstance(nb, dict):
                continue
            title = str(nb.get("title") or nb.get("name") or nb.get("id") or "Untitled")
            count_str = str(nb.get("source_count", "")).strip()
            label = f"{title} ({count_str} sources)" if count_str else title
            titles.append(title)
            controls.append(ft.Radio(value=title, label=label))

        self.notebook_browser_column.controls = controls
        self.empty_state_container.visible = len(controls) == 0

        current = self._selected_notebook_name.strip()
        if current and current in titles:
            self.notebook_browser_group.value = current
            self._sync_unextractable_warning_banner(
                current, self.get_unextractable_sources(current)
            )
        elif titles and not self._selected_notebook_name:
            self._selected_notebook_name = titles[0]
            self.notebook_browser_group.value = titles[0]
            self._sync_unextractable_warning_banner(
                titles[0], self.get_unextractable_sources(titles[0])
            )
        elif not titles:
            self.notebook_browser_group.value = None
        if hasattr(self, "confirm_compact_button"):
            self._sync_target_name_collision()
        if hasattr(self, "execute_button"):
            self.execute_button.disabled = (
                not bool(self.get_selected_notebook_name())
                or self.is_compacting
                or self.is_refreshing
            )

    def get_selected_notebook_name(self) -> str:
        """Return currently selected notebook title."""
        return (
            self._selected_notebook_name.strip()
            or str(self.notebook_browser_group.value or "").strip()
            or self.state.active_notebook
            or DEFAULT_NOTEBOOK_NAME
        )

    def set_selected_notebook(self, name: str) -> None:
        """Programmatically select a notebook name in the live browser."""
        cleaned = name.strip()
        self._selected_notebook_name = cleaned
        self.notebook_browser_group.value = cleaned or None
        self.execute_button.disabled = (
            not bool(self.get_selected_notebook_name()) or self.is_compacting or self.is_refreshing
        )
        self._clear_preview()
        self._on_notebook_name_changed(cleaned)

    def get_target_mode(self) -> CompactionTargetMode:
        """Return active target execution mode."""
        raw_val = self.target_mode_radio.value or self.target_mode.value
        try:
            return CompactionTargetMode(raw_val)
        except ValueError:
            return CompactionTargetMode.CREATE_NEW_NOTEBOOK

    def register_notebook(
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument],
        unextractable: Sequence[str] | None = None,
    ) -> None:
        """Register source documents and unextractable items for a notebook."""
        self.compaction_engine.register_notebook(notebook_name, sources)
        if unextractable is not None:
            self._unextractable_sources_map[notebook_name] = list(unextractable)
        if not any(
            (nb.get("title") or nb.get("id")) == notebook_name for nb in self.state.live_notebooks
        ):
            self.state.live_notebooks.append(
                {
                    "id": notebook_name,
                    "title": notebook_name,
                    "source_count": str(len(sources)),
                }
            )
            self._sync_inventory_from_state()
        if self.get_selected_notebook_name() == notebook_name:
            self._sync_unextractable_warning_banner(notebook_name, list(unextractable or []))

    def get_unextractable_sources(self, notebook_name: str) -> list[str]:
        """Return list of known unextractable source titles for a notebook."""
        if notebook_name in self._unextractable_sources_map:
            return list(self._unextractable_sources_map[notebook_name])

        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if provider is not None and hasattr(provider, "list_sources"):
            try:
                raw_sources = provider.list_sources(notebook_name)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed listing unextractable sources for %s: %s", notebook_name, exc
                )
                self._set_status(
                    f"Failed checking unextractable sources for '{notebook_name}': {exc}",
                    is_error=True,
                )
            else:
                unext: list[str] = []
                for item in raw_sources or ():
                    if not isinstance(item, dict):
                        continue
                    ext_val = str(item.get("extractable", "true")).strip().lower()
                    content = str(item.get("content", "")).strip()
                    if ext_val == "false" or not content:
                        unext.append(str(item.get("title") or item.get("id") or "unextractable"))
                if unext:
                    self._unextractable_sources_map[notebook_name] = unext
                    return unext
        return []

    def resolve_notebook_sources(  # noqa: C901, PLR0912, PLR0911
        self, notebook_name: str
    ) -> tuple[list[SourceDocument], list[str]]:
        """Resolve extractable source documents and unextractable items for a notebook."""
        unextractables = self.get_unextractable_sources(notebook_name)

        registered = self.compaction_engine.get_notebook_sources(notebook_name)
        if registered:
            return list(registered), unextractables

        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if provider is not None:
            getter = getattr(provider, "get_notebook_sources", None)
            if callable(getter):
                docs = getter(notebook_name)
                if isinstance(docs, list) and docs:
                    return list(docs), unextractables

            notebooks_map = getattr(provider, "notebooks", None)
            if isinstance(notebooks_map, dict) and notebook_name in notebooks_map:
                raw_or_docs = notebooks_map[notebook_name]
                if raw_or_docs and isinstance(raw_or_docs[0], SourceDocument):
                    return list(raw_or_docs), unextractables

            lister = getattr(provider, "list_sources", None)
            if callable(lister):
                try:
                    raw_items = lister(notebook_name)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed resolving sources for %s: %s", notebook_name, exc)
                    self._set_status(
                        f"Failed loading sources for '{notebook_name}': {exc}",
                        is_error=True,
                    )
                else:
                    ext_docs: list[SourceDocument] = []
                    unext_items: list[str] = []
                    for item in raw_items or ():
                        if not isinstance(item, dict):
                            continue
                        ext_val = str(item.get("extractable", "true")).strip().lower()
                        content = str(item.get("content", "")).strip()
                        if ext_val == "false" or not content:
                            unext_items.append(
                                str(item.get("title") or item.get("id") or "unextractable")
                            )
                        else:
                            ext_docs.append(
                                SourceDocument(
                                    id=str(item.get("id", "")),
                                    title=str(item.get("title") or item.get("id", "")),
                                    content=content,
                                )
                            )
                    if ext_docs or unext_items:
                        self._unextractable_sources_map[notebook_name] = unext_items
                        return ext_docs, unext_items

        slug = sanitize_notebook_slug(notebook_name)
        if slug in self.state.sessions:
            session = self.state.sessions[slug]
            if session.extracted_documents:
                return list(session.extracted_documents), unextractables

        active_slug = sanitize_notebook_slug(self.state.active_notebook)
        if (
            slug == active_slug
            or (not self.state.active_notebook and notebook_name == "Extracted Notebook")
        ) and self.state.extracted_documents:
            return list(self.state.extracted_documents), unextractables

        working = self._resolve_working_documents()
        return working, unextractables

    def _resolve_working_documents(self) -> list[SourceDocument]:
        """Convert selected non-mock candidate sources to SourceDocuments."""
        docs: list[SourceDocument] = []
        seen_ids: set[str] = set()
        for item in self.state.candidate_sources:
            if not item.get("selected", True) or item.get("is_mock"):
                continue
            cid = str(item.get("id", "")).strip() or f"src_{len(docs) + 1}"
            if cid in seen_ids:
                continue
            title = str(item.get("title", cid))
            raw_path = str(item.get("path_or_url", "")).strip()
            content = str(item.get("content", "")).strip()
            is_local = False
            if not content and raw_path:
                candidate_path = Path(raw_path)
                if candidate_path.is_file():
                    content = SourceLibraryService.read_text_file(
                        candidate_path, encoding="utf-8", errors="ignore"
                    ).strip()
                    is_local = True
            if not content:
                content = str(item.get("content_preview", "")).strip() or title

            docs.append(
                SourceDocument(
                    id=cid,
                    title=title,
                    content=content,
                    metadata=ContextMetadata(
                        source_url=raw_path,
                        title=title,
                        is_local=is_local or not raw_path.startswith(("http://", "https://")),
                    ),
                )
            )
            seen_ids.add(cid)
        return docs

    def _resolve_archive_dir(self) -> Path:
        """Resolve base archive directory for timestamped local backups."""
        if self.archive_dir_override is not None:
            path = Path(self.archive_dir_override)
            path.mkdir(parents=True, exist_ok=True)
            return path
        ws_dir = getattr(self.app, "workspace_dir", None)
        if isinstance(ws_dir, str | Path):
            base = Path(ws_dir)
        else:
            config_store = getattr(self.app, "config_store", None) or AppConfigStore()
            try:
                base = Path(config_store.load().workspace_dir)
            except (StateError, OSError):
                base = Path(self.state.state_dir)

        archive_dir = base / "archives"
        archive_dir.mkdir(parents=True, exist_ok=True)
        return archive_dir

    def _resolve_target_provider(self, *, dry_run: bool) -> TargetProvider | None:
        """Resolve or construct TargetProvider for remote sync."""
        custom = self.target_provider or getattr(self.app, "_target_provider", None)
        if custom is not None:
            return custom  # type: ignore[no-any-return]
        if dry_run:
            return None
        gateway = getattr(self.app, "_target_gateway", None)
        if self.state.target_backend == "NotebookLM" and gateway is None:
            return None
        raw_vault = (
            self.obsidian_vault_field.value.strip() if self.obsidian_vault_field.value else ""
        )
        vault_dir = (
            Path(raw_vault).expanduser()
            if raw_vault
            else self.state.downloads_dir / "obsidian_vault"
        )
        return build_target_provider(
            self.state.target_backend,
            base_url=self.state.target_endpoint,
            api_key=self.state.target_api_key,
            vault_dir=vault_dir,
            gateway=gateway,
        )

    def _find_existing_notebook_collision(self, target_name: str) -> str | None:
        """Return matching existing notebook title if target_name collides case-insensitively."""
        candidate = target_name.strip().casefold()
        if not candidate:
            return None
        for nb in self.state.live_notebooks:
            title = str(nb.get("title") or nb.get("name") or nb.get("id") or "").strip()
            if title and title.casefold() == candidate:
                return title
        return None

    def _sync_target_name_collision(self, candidate_name: str | None = None) -> str | None:
        """Update inline collision warning and confirm button for target notebook name."""
        if self.get_target_mode() != CompactionTargetMode.CREATE_NEW_NOTEBOOK:
            self.new_notebook_name_field.error = None
            self.target_name_collision_text.value = ""
            self.target_name_collision_banner.visible = False
            self.confirm_compact_button.disabled = self.is_compacting
            return None

        raw_name = (
            candidate_name.strip()
            if candidate_name is not None
            else (
                self.new_notebook_name_field.value.strip()
                if self.new_notebook_name_field.value
                else ""
            )
        )
        matched_title = self._find_existing_notebook_collision(raw_name)
        if matched_title is not None:
            msg = (
                f"A notebook named '{matched_title}' already exists. "
                "Choose a different name or switch to Replace in Place."
            )
            self.new_notebook_name_field.error = msg
            self.target_name_collision_text.value = msg
            self.target_name_collision_banner.visible = True
            self.confirm_compact_button.disabled = True
            return matched_title

        self.new_notebook_name_field.error = None
        self.target_name_collision_text.value = ""
        self.target_name_collision_banner.visible = False
        self.confirm_compact_button.disabled = self.is_compacting
        return None

    def _sync_unextractable_warning_banner(
        self, notebook_name: str, unextractable: list[str]
    ) -> None:
        """Synchronize unextractable source warning banner visibility and items."""
        mode = self.get_target_mode()
        if mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and unextractable:
            dest_name = (
                self.new_notebook_name_field.value.strip()
                if self.new_notebook_name_field.value
                else f"{notebook_name} (Compacted {datetime.now(UTC).strftime('%Y-%m-%d')})"
            )
            palette = self._palette()
            self.unextractable_warning_column.controls = [
                ft.Text(
                    f"Unextractable source '{item}' remains only in original notebook "
                    f"'{notebook_name}' and was not copied to '{dest_name}'.",
                    size=12,
                    color=palette.warning,
                )
                for item in unextractable
            ]
            self.unextractable_warning_container.bgcolor = palette.warning_bg
            self.unextractable_warning_container.border = ft.Border.all(1, palette.warning)
            self.unextractable_warning_container.visible = True
        else:
            self.unextractable_warning_column.controls = []
            self.unextractable_warning_container.visible = False

    def _handle_content_loss_blocked(self, exc: ContentLossBlockedError) -> None:
        """Process ContentLossBlockedError, extract entities at risk, and surface banner."""
        self.guardrail_blocked = True
        report: Any = getattr(exc, "audit_report", None)
        entities: list[str] = []
        if report is not None:
            results = getattr(report, "results", None) or ()
            for r in results:
                unique_ents = getattr(r, "unique_entities", None) or ()
                if getattr(r, "is_blocked", False) or unique_ents:
                    for ent in unique_ents:
                        if ent not in entities:
                            entities.append(ent)
        if not entities:
            msg_str = str(exc)
            entities = [msg_str] if msg_str else ["Unique named entities / key facts at risk"]

        self.entities_at_risk = entities
        self.content_loss_text.value = (
            f"Blocked: {len(entities)} unique entity(ies) or key fact(s) would be dropped."
        )
        self.content_loss_column.controls = [
            ft.Text(f"- Entity at risk: {ent}", size=12, color=ft.Colors.ON_ERROR_CONTAINER)
            for ent in entities
        ]
        self.content_loss_banner.visible = True

        preview_ents = ", ".join(str(e) for e in entities[:SUMMARY_ENTITIES_LIMIT])
        status_msg = (
            f"Content loss guardrail blocked compaction: {len(entities)} entity(ies) at risk "
            f"({preview_ents}"
            f"{'...' if len(entities) > SUMMARY_ENTITIES_LIMIT else ''}). "
            "Confirm force-prune to proceed."
        )
        self._set_status(status_msg, is_error=True)
        self.record_error(exc, self.status_text)
        self.update_page()

    def _export_to_obsidian(self, result: CompactionResult) -> Path:
        """Delegate Obsidian export to NotebookSyncCoordinator (TD-036)."""
        raw_vault = (
            self.obsidian_vault_field.value.strip() if self.obsidian_vault_field.value else ""
        )
        vault_dir = (
            Path(raw_vault).expanduser()
            if raw_vault
            else self.state.downloads_dir / "obsidian_vault"
        )
        target_nb = result.target_notebook_name or result.notebook_name
        self.sync_coordinator.export_to_obsidian(
            documents=result.consolidated_sources,
            vault_dir=vault_dir,
            notebook_name=target_nb,
        )
        return vault_dir / sanitize_notebook_slug(target_nb)

    def _export_to_cloud_backup(self, result: CompactionResult) -> Path:
        """Delegate timestamped cloud backup export to NotebookSyncCoordinator (TD-036)."""
        try:
            config_store = getattr(self.app, "config_store", None) or AppConfigStore()
            cfg_cloud_dir = config_store.load().cloud_backup_dir
        except (StateError, OSError):
            cfg_cloud_dir = ""

        cloud_root = (
            Path(cfg_cloud_dir) if cfg_cloud_dir else self.state.downloads_dir / "cloud_backups"
        )
        target_nb = result.target_notebook_name or result.notebook_name
        return self.sync_coordinator.export_to_cloud_backup(
            documents=result.consolidated_sources,
            backup_dir=cloud_root,
            notebook_name=target_nb,
            timestamped=True,
        )

    def _set_status(self, message: str, *, is_error: bool = False) -> None:
        """Update status message locally and propagate to unified bottom status bar."""
        self._status_message = message
        self.status_text.value = message
        self.status_text.color = ft.Colors.ERROR if is_error else ft.Colors.ON_SURFACE

        set_status_bar = getattr(self.app, "set_status_bar", None)
        if callable(set_status_bar):
            with contextlib.suppress(Exception):
                set_status_bar(message)
        else:
            set_status = getattr(self.app, "set_status", None)
            if callable(set_status):
                with contextlib.suppress(Exception):
                    set_status(message)

    def _palette(self) -> SemanticPalette:
        return get_semantic_palette(resolve_is_dark(self._page()))

    def _apply_mounted_update(self, control: ft.Control) -> None:
        with contextlib.suppress(RuntimeError, AttributeError):
            if getattr(control, "page", None) is not None:
                control.update()

    def _reset_target_selection_state(self) -> None:
        """Reset destructive checkboxes, stale previews, guardrail banner, and ProgressBar."""
        self._preview_result = None
        self.preview_confirm_container.visible = False
        self.destructive_warning_container.visible = False
        self.confirm_replace_checkbox.value = False
        self.force_prune_checkbox.value = False
        self.guardrail_blocked = False
        self.content_loss_banner.visible = False
        self.preview_bundle_viewer.value = ""
        self.progress_bar.value = 0.0
        self.progress_bar.visible = False
        for ctrl in (
            self.confirm_replace_checkbox,
            self.force_prune_checkbox,
            self.preview_confirm_container,
            self.destructive_warning_container,
            self.content_loss_banner,
            self.preview_bundle_viewer,
            self.progress_bar,
        ):
            self._apply_mounted_update(ctrl)

    def _clear_preview(self) -> None:
        self._preview_result = None
        self.preview_confirm_container.visible = False
        self.destructive_warning_container.visible = False
        self.confirm_replace_checkbox.value = False
        self.preview_bundle_viewer.value = ""
        self._apply_mounted_update(self.confirm_replace_checkbox)

    def _populate_preview_panel(self, result: CompactionResult, audit_summary: str) -> None:
        """Populate Preview & Confirm panel with stats, bundle content, and destructive warning."""
        self._preview_result = result
        mode = self.get_target_mode()
        nb_name = self.get_selected_notebook_name()

        self.preview_stats_text.value = (
            f"Sources: {result.original_source_count} -> {result.compacted_bundle_count} "
            f"bundle(s) (-{result.bundle_count_reduction}) | "
            f"Word savings: {result.word_count_savings:,} words "
            f"({result.original_word_count:,} -> {result.compacted_word_count:,})"
        )
        self.preview_audit_text.value = audit_summary

        bundle_chunks = []
        for idx, bundle in enumerate(result.consolidated_sources, 1):
            title = getattr(bundle, "title", f"Bundle {idx}")
            content = getattr(bundle, "content", "")
            bundle_chunks.append(f"=== Bundle {idx}: {title} ===\n{content}")
        self.preview_bundle_viewer.value = "\n\n".join(bundle_chunks) or "(No bundle text)"

        is_replace = mode == CompactionTargetMode.REPLACE_IN_PLACE
        self.destructive_warning_container.visible = is_replace
        if is_replace:
            self.destructive_warning_text.value = (
                f"Destructive Action: 'Replace in Place' will delete original extractable "
                f"sources from '{nb_name}' and upload compacted bundles (local backup saved first)."
            )
        self.preview_confirm_container.visible = True

    # --- Core Execution Methods ---

    def run_compaction(  # noqa: C901, PLR0912, PLR0915
        self,
        *,
        dry_run: bool = False,
        confirm_replace: bool | None = None,
        force_prune: bool | None = None,
    ) -> CompactionResult:
        """Execute single-notebook compaction engine with target modes and safety checks."""
        notebook_name = self.get_selected_notebook_name()
        if not notebook_name:
            if self.state.extracted_documents:
                notebook_name = "Extracted Notebook"
            else:
                msg = "Select a notebook from NotebookLM before compacting."
                err = ValidationError(msg)
                self._set_status(msg, is_error=True)
                self.record_error(err, self.status_text)
                raise err

        target_mode = self.get_target_mode()

        effective_confirm = (
            confirm_replace
            if confirm_replace is not None
            else bool(self.confirm_replace_checkbox.value)
        )
        if (
            not dry_run
            and target_mode == CompactionTargetMode.REPLACE_IN_PLACE
            and not effective_confirm
        ):
            msg = "Confirmation required to replace existing notebook in-place."
            err = ValidationError(msg)
            self._set_status(msg, is_error=True)
            self.record_error(err, self.status_text)
            raise err

        effective_force_prune = (
            force_prune if force_prune is not None else bool(self.force_prune_checkbox.value)
        )

        sources, unextractable = self.resolve_notebook_sources(notebook_name)

        if self.guardrail_enabled and self.pruning_engine is not None:
            try:
                retained_docs, _ = self.pruning_engine.prune_with_guardrail(
                    sources,
                    query=self.pruning_query,
                    force_prune=effective_force_prune,
                )
                sources = retained_docs
                self.guardrail_blocked = False
                self.content_loss_banner.visible = False
            except ContentLossBlockedError as exc:
                self._handle_content_loss_blocked(exc)
                raise

        # Run Metadata Audit during preview & execution
        audit_summary = "Metadata Audit: no sources to audit."
        if sources:
            audit_report = MetadataAuditService().audit(
                docs=sources,
                ledger=self.sync_coordinator.ledger_service.load_ledger(),
                target_type="notebooklm",
                target_destination_id=sanitize_notebook_slug(notebook_name),
            )
            warning_count = sum(1 for i in audit_report.issues if i.severity == "warning")
            audit_summary = (
                f"Metadata Audit: passed={audit_report.passed}, "
                f"warnings={warning_count}, "
                f"blocking={audit_report.blocking_count}"
            )

        raw_new_name = (
            self.new_notebook_name_field.value.strip() if self.new_notebook_name_field.value else ""
        )
        colliding_title: str | None = None
        if target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK:
            today_str = datetime.now(UTC).strftime("%Y-%m-%d")
            dest_new_name = raw_new_name or f"{notebook_name} (Compacted {today_str})"
            colliding_title = self._sync_target_name_collision(dest_new_name)
            if colliding_title is not None and not dry_run:
                msg = (
                    f"Cannot create compacted notebook '{dest_new_name}': a notebook named "
                    f"'{colliding_title}' already exists. Choose a different name or switch "
                    "to Replace in Place."
                )
                err = ValidationError(msg)
                self._set_status(msg, is_error=True)
                self.record_error(err, self.status_text)
                self.update_page()
                raise err
        else:
            dest_new_name = ""
            self._sync_target_name_collision()

        archive_root = self._resolve_archive_dir()
        provider = self._resolve_target_provider(dry_run=dry_run)

        try:
            if dry_run:
                result = self.sync_coordinator.preview_compaction(
                    notebook_name=notebook_name,
                    sources=sources,
                    max_words=self.state.max_words,
                    archive_dir=archive_root,
                    target_mode=CompactionTargetMode.CREATE_NEW_NOTEBOOK,
                    new_notebook_name=dest_new_name or notebook_name,
                    skipped_unextractable=unextractable,
                )
            else:
                result = self.sync_coordinator.execute_compaction(
                    notebook_name=notebook_name,
                    target_provider=provider,
                    sources=sources,
                    max_words=self.state.max_words,
                    archive_dir=archive_root,
                    target_mode=target_mode,
                    confirm_replace=effective_confirm,
                    new_notebook_name=dest_new_name,
                    skipped_unextractable=unextractable,
                )
        except ContentLossBlockedError as exc:
            self._handle_content_loss_blocked(exc)
            raise
        except Exception as exc:
            self.record_error(exc, self.status_text)
            raise

        if not dry_run:
            if bool(self.keep_local_backup_checkbox.value) and result.backup_path is None:
                backup_path = self.compaction_engine.create_local_backup(
                    notebook_name, sources, archive_root
                )
                result.backup_path = backup_path
            if bool(self.export_obsidian_checkbox.value):
                self._export_to_obsidian(result)
            if bool(self.cloud_storage_backup_checkbox.value):
                self._export_to_cloud_backup(result)

        self.last_compaction_result = result
        self.state.active_session.last_compaction_result = result
        self.app.last_compaction_result = result

        summary = result.format_metrics_summary()
        self._set_status(summary)
        self.metrics_summary_text.value = summary
        if result.backup_path:
            self.backup_path_text.value = f"Local Backup: {result.backup_path}"
        else:
            self.backup_path_text.value = "Local Backup: None (dry-run preview)"
        self.metrics_container.visible = True

        if dry_run:
            self._populate_preview_panel(result, audit_summary)
        else:
            self._clear_preview()

        if result.unextractable_warnings:
            palette = self._palette()
            self.unextractable_warning_column.controls = [
                ft.Text(f"- {w}", size=12, color=palette.warning)
                for w in result.unextractable_warnings
            ]
            self.unextractable_warning_container.bgcolor = palette.warning_bg
            self.unextractable_warning_container.border = ft.Border.all(1, palette.warning)
            self.unextractable_warning_container.visible = True
        elif target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and unextractable:
            self._sync_unextractable_warning_banner(notebook_name, unextractable)
        else:
            self.unextractable_warning_container.visible = False

        object.__setattr__(result, "dry_run", dry_run)
        self.update_page()
        return result

    def preview_compaction(self) -> CompactionResult:
        """Run Metadata Audit + lossless compaction preview without mutating targets."""
        return self.run_compaction(dry_run=True)

    def execute_compaction(
        self,
        *,
        confirm_replace: bool | None = None,
        force_prune: bool | None = None,
    ) -> CompactionResult:
        """Run live compaction syncing to target provider and saving backups."""
        return self.run_compaction(
            dry_run=False,
            confirm_replace=confirm_replace,
            force_prune=force_prune,
        )

    def _fetch_live_notebooks_io(self) -> list[dict[str, str]]:
        """Pure I/O fetcher for live notebooks without UI mutations."""
        self._last_refresh_error: str | None = None
        gateway = getattr(self.app, "_target_gateway", None)
        provider = self.target_provider or getattr(self.app, "_target_provider", None)

        if gateway is not None and hasattr(gateway, "list_notebooks"):
            try:
                return list(gateway.list_notebooks())
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gateway list_notebooks failed: %s", exc)
                self._last_refresh_error = f"Failed to refresh notebooks: {exc}"
        elif provider is not None and hasattr(provider, "list_notebooks"):
            try:
                return list(provider.list_notebooks())
            except Exception as exc:  # noqa: BLE001
                logger.warning("Provider list_notebooks failed: %s", exc)
                self._last_refresh_error = f"Failed to refresh notebooks: {exc}"
        elif self.state.live_notebooks:
            return list(self.state.live_notebooks)
        return []

    def refresh_live_notebooks(self, *, update_ui: bool = True) -> list[dict[str, str]]:
        """Refresh live notebook inventory via target gateway or provider."""
        notebooks = self._fetch_live_notebooks_io()
        refresh_error = getattr(self, "_last_refresh_error", None)
        if update_ui:
            if refresh_error:
                self._sync_auth_prompt()
                self._set_status(str(refresh_error), is_error=True)
            else:
                self.state.live_notebooks = notebooks
                self._sync_inventory_from_state()
                self._sync_auth_prompt()
                msg = f"Refreshed {len(notebooks)} live notebook(s)."
                self._set_status(msg)
            self.update_page()
        return notebooks

    # --- UI Event Handlers ---

    def _on_new_notebook_name_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is not None:
            self.new_notebook_name_field.value = str(val)
        prev_error = self.new_notebook_name_field.error
        prev_banner_visible = self.target_name_collision_banner.visible
        prev_banner_text = self.target_name_collision_text.value
        prev_confirm_disabled = self.confirm_compact_button.disabled

        self._sync_target_name_collision()

        if self.new_notebook_name_field.error != prev_error:
            self._apply_mounted_update(self.new_notebook_name_field)
        if (
            self.target_name_collision_banner.visible != prev_banner_visible
            or self.target_name_collision_text.value != prev_banner_text
        ):
            self._apply_mounted_update(self.target_name_collision_banner)
        if self.confirm_compact_button.disabled != prev_confirm_disabled:
            self._apply_mounted_update(self.confirm_compact_button)

    def _on_field_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle keyboard Enter on input fields by opening Preview & Confirm."""
        self._on_compact_clicked()

    def _on_browser_selection_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.notebook_browser_group.value
        if val:
            self._selected_notebook_name = str(val).strip()
            self.execute_button.disabled = (
                not bool(self.get_selected_notebook_name())
                or self.is_compacting
                or self.is_refreshing
            )
            self._reset_target_selection_state()
            self._on_notebook_name_changed(self._selected_notebook_name)

    def _on_notebook_name_changed(self, name: str) -> None:
        cleaned = name.strip()
        if cleaned:
            self.state.switch_notebook(cleaned)
            unextractable = self.get_unextractable_sources(cleaned)
            self._sync_unextractable_warning_banner(cleaned, unextractable)
            self.update_page()

    def _on_create_new_cta_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.target_mode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
        self.target_mode_radio.value = CompactionTargetMode.CREATE_NEW_NOTEBOOK.value
        self.confirm_replace_checkbox.value = False
        self._sync_mode_visibility()
        self.update_page()

    def _on_inline_signin_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        reauth_fn = getattr(self.app, "_on_reauth_click", None)
        if callable(reauth_fn):
            reauth_fn()
            return
        cfg_store = getattr(self.app, "config_store", None)
        auth_mgr = getattr(self.app, "auth_manager", None) or AuthSessionManager(
            config_store=cfg_store if isinstance(cfg_store, AppConfigStore) else None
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
                self.refresh_live_notebooks()
            self.update_page()

        def _on_err(exc: BaseException) -> None:
            self.record_error(exc, self.status_text)

        self.coordinator.run_background_task(
            _auth_task,
            page=self._page(),
            on_complete=_on_done,
            on_error=_on_err,
        )

    def _on_target_mode_radio_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.target_mode_radio.value
        if val:
            with contextlib.suppress(ValueError):
                self.target_mode = CompactionTargetMode(val)
        if self.target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK:
            self.confirm_replace_checkbox.value = False
        self._sync_mode_visibility()
        self._clear_preview()
        self.update_page()

    def _sync_mode_visibility(self) -> None:
        mode = self.get_target_mode()
        is_replace = mode == CompactionTargetMode.REPLACE_IN_PLACE
        self.replace_section.visible = is_replace
        self.create_new_section.visible = not is_replace
        self._sync_target_name_collision()
        nb_name = self.get_selected_notebook_name()
        unextractable = self.get_unextractable_sources(nb_name)
        self._sync_unextractable_warning_banner(nb_name, unextractable)

    def _on_confirm_replace_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.confirm_replace_checkbox.value
        is_confirmed = bool(val)
        if is_confirmed:
            self.target_mode = CompactionTargetMode.REPLACE_IN_PLACE
            self.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
        self._sync_mode_visibility()
        self.update_page()

    def _on_force_prune_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.force_prune_checkbox.value
        if bool(val):
            self.guardrail_blocked = False
            self.content_loss_banner.visible = False
        self.update_page()

    def _on_export_obsidian_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.export_obsidian_checkbox.value
        self.obsidian_vault_field.visible = bool(val)
        self.update_page()

    def _on_refresh_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self.is_refreshing or self.is_compacting:
            return
        self.is_refreshing = True
        self.refresh_button.disabled = True
        self.progress_bar.value = None
        self.progress_bar.visible = True
        self._set_status("Refreshing live notebooks...")
        self.update_page()

        def _task() -> list[dict[str, str]]:
            return self._fetch_live_notebooks_io()

        def _on_complete(notebooks: list[dict[str, str]]) -> None:
            self.is_refreshing = False
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            self.state.live_notebooks = notebooks
            self._sync_inventory_from_state()
            self._sync_auth_prompt()
            self._set_status(f"Refreshed {len(notebooks)} live notebook(s).")
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_refreshing = False
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            self.record_error(exc, self.status_text)
            self.update_page()

        try:
            self.coordinator.run_background_task(
                _task,
                page=self._page(),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_compact_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Run Metadata Audit + lossless compaction and open Preview & Confirm."""
        if self.is_compacting:
            return
        self.is_compacting = True
        self.execute_button.disabled = True
        self.refresh_button.disabled = True
        self.progress_bar.value = None
        self.progress_bar.visible = True
        self._set_status("Running metadata audit and building compaction preview...")
        self.update_page()

        def _task() -> CompactionResult:
            return self.preview_compaction()

        def _on_complete(res: CompactionResult) -> None:
            self.is_compacting = False
            self.execute_button.disabled = not bool(self.get_selected_notebook_name())
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            self._sync_target_name_collision(res.target_notebook_name or None)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_compacting = False
            self.execute_button.disabled = not bool(self.get_selected_notebook_name())
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            if isinstance(exc, ContentLossBlockedError):
                self._handle_content_loss_blocked(exc)
            else:
                self.record_error(exc, self.status_text)
            self._sync_target_name_collision()
            self.update_page()

        try:
            self.coordinator.run_background_task(
                _task,
                page=self._page(),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_confirm_compact_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        """Execute confirmed remote mutation from Preview & Confirm."""
        if self.is_compacting:
            return
        self.is_compacting = True
        self.execute_button.disabled = True
        self.confirm_compact_button.disabled = True
        self.cancel_preview_button.disabled = True
        self.refresh_button.disabled = True
        self.progress_bar.value = None
        self.progress_bar.visible = True
        self._set_status("Applying compacted bundles to NotebookLM...")
        self.update_page()

        def _task() -> CompactionResult:
            return self.execute_compaction()

        def _on_complete(res: CompactionResult) -> None:
            self.is_compacting = False
            self.execute_button.disabled = not bool(self.get_selected_notebook_name())
            self.cancel_preview_button.disabled = False
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            if not getattr(res, "dry_run", False):
                self.confirm_replace_checkbox.value = False
                self.force_prune_checkbox.value = False
                if self.target_mode == CompactionTargetMode.REPLACE_IN_PLACE:
                    self.target_mode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
                    self.target_mode_radio.value = CompactionTargetMode.CREATE_NEW_NOTEBOOK.value
                    self._sync_mode_visibility()
            self._sync_target_name_collision()
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_compacting = False
            self.execute_button.disabled = not bool(self.get_selected_notebook_name())
            self.cancel_preview_button.disabled = False
            self.refresh_button.disabled = False
            self.progress_bar.value = 0.0
            self.progress_bar.visible = False
            if isinstance(exc, ContentLossBlockedError):
                self._handle_content_loss_blocked(exc)
            else:
                self.record_error(exc, self.status_text)
            self._sync_target_name_collision()
            self.update_page()

        try:
            self.coordinator.run_background_task(
                _task,
                page=self._page(),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_cancel_preview_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self.is_compacting:
            return
        self._clear_preview()
        self._set_status("Compaction preview cancelled. No remote changes made.")
        self.update_page()

    # --- View Builder ---

    def build(self) -> ft.Control:
        """Construct and return the complete Flet view control hierarchy."""
        input_w = self._input_width()
        self.new_notebook_name_field.width = input_w
        self.obsidian_vault_field.width = input_w
        self.preview_bundle_viewer.width = input_w
        self._sync_inventory_from_state()
        self._sync_auth_prompt()

        return ft.Column(
            controls=[
                # Header
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.COMPRESS, size=28, color=ft.Colors.PRIMARY),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "Compact a Notebook",
                                    weight=ft.FontWeight.BOLD,
                                    size=20,
                                ),
                                ft.Text(
                                    "Browse your NotebookLM notebooks, preview compaction savings, "
                                    "and confirm before updating.",
                                    size=13,
                                    color=ft.Colors.ON_SURFACE_VARIANT,
                                ),
                            ],
                            spacing=2,
                        ),
                    ],
                    wrap=True,
                    spacing=SPACING_S,
                    run_spacing=SPACING_S,
                ),
                ft.Divider(),
                # Section 1: Live NotebookLM Notebook Browser
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.Text(
                                            "1. NotebookLM Notebook Browser",
                                            weight=ft.FontWeight.BOLD,
                                            size=14,
                                        ),
                                        self.refresh_button,
                                    ],
                                    wrap=True,
                                    spacing=SPACING_S,
                                    run_spacing=SPACING_S,
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                                self.sign_in_prompt_container,
                                self.empty_state_container,
                                self.notebook_browser_group,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=12,
                    ),
                ),
                # Section 2: Compaction Mode
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "2. Compaction Mode",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                self.target_mode_radio,
                                ft.Divider(),
                                self.create_new_section,
                                self.replace_section,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=12,
                    ),
                ),
                # Section 3: Content Loss Safety Guardrail
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "3. Content Loss Safety Guardrail",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                self.content_loss_banner,
                                self.force_prune_checkbox,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=12,
                    ),
                ),
                # Section 4: Optional Local & Archive Exports
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "4. Local Backup & Optional Exports",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                ft.Row(
                                    controls=[
                                        self.keep_local_backup_checkbox,
                                        self.export_obsidian_checkbox,
                                        self.cloud_storage_backup_checkbox,
                                    ],
                                    wrap=True,
                                    spacing=SPACING_M,
                                    run_spacing=SPACING_S,
                                ),
                                self.obsidian_vault_field,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=12,
                    ),
                ),
                # Section 5: Preview & Confirm
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        self.execute_button,
                                    ],
                                    wrap=True,
                                    spacing=SPACING_S,
                                    run_spacing=SPACING_S,
                                ),
                                self.progress_bar,
                                self.preview_confirm_container,
                                self.status_text,
                                self.metrics_container,
                            ],
                            spacing=SPACING_S,
                        ),
                        padding=12,
                    ),
                ),
            ],
            scroll=ft.ScrollMode.ALWAYS,
            spacing=SPACING_M,
        )


def build_compact_notebook_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory helper constructing and mounting CompactNotebookView."""
    view = CompactNotebookView(app)
    return view.build()
