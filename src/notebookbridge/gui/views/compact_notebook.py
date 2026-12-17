"""UC-2: Compact a Notebook view for previewing and compacting single notebook resources."""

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
from notebookbridge.gui.targets import ObsidianTargetProvider, build_target_provider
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

DEFAULT_NOTEBOOK_NAME: Final[str] = "NotebookBridge Sync"
SUMMARY_ENTITIES_LIMIT: Final[int] = 3


class CompactNotebookView:
    """UC-2 view component for single-notebook compaction, preview, and target modes."""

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
        self._unextractable_sources_map: dict[str, list[str]] = {}
        self.entities_at_risk: list[str] = []
        self.guardrail_blocked: bool = False
        self.guardrail_enabled: bool = pruning_engine is not None
        self.pruning_query: str = ""
        self._status_message: str = "Ready to preview or compact notebook."
        self.archive_dir_override: Path | None = None
        self.is_compacting: bool = False
        self.is_refreshing: bool = False

        # --- Flet Controls ---
        # 1. Source Notebook Selection
        default_nb = self._initial_notebook_name()
        self.notebook_field = ft.TextField(
            label="Target Notebook Title",
            value=default_nb,
            hint_text="Enter or select existing notebook name",
            expand=True,
            on_change=self._on_notebook_field_changed,
            on_submit=self._on_field_submitted,
        )
        self.notebook_dropdown = ft.Dropdown(
            label="Select Notebook",
            options=[],
            width=260,
            on_select=self._on_notebook_dropdown_changed,
        )
        self.refresh_button = ft.FilledButton(
            "Refresh Live Notebooks",
            icon=ft.Icons.REFRESH,
            tooltip="Refresh live notebooks inventory",
            on_click=self._on_refresh_clicked,
        )

        # 2. Target Mode Choice
        self.create_new_radio = ft.Radio(
            value=CompactionTargetMode.CREATE_NEW_NOTEBOOK.value,
            label="Create New Compacted Notebook",
        )
        self.replace_inplace_radio = ft.Radio(
            value=CompactionTargetMode.REPLACE_IN_PLACE.value,
            label="Replace Original Notebook Resources In-Place",
        )
        self.target_mode_radio = ft.RadioGroup(
            content=ft.Column(
                controls=[
                    self.create_new_radio,
                    self.replace_inplace_radio,
                ],
                spacing=4,
            ),
            value=self.target_mode.value,
            on_change=self._on_target_mode_radio_changed,
        )

        # 2a. CREATE_NEW_NOTEBOOK Section
        self.new_notebook_name_field = ft.TextField(
            label="New Compacted Notebook Name",
            value="",
            hint_text="Leave blank to default to '<name> (Compacted YYYY-MM-DD)'",
            expand=True,
            on_submit=self._on_field_submitted,
        )
        self.unextractable_warning_column = ft.Column(spacing=4)
        self.unextractable_warning_container = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.AMBER_800),
                            ft.Text(
                                "Unextractable Source Warning",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.AMBER_900,
                            ),
                        ],
                        spacing=8,
                    ),
                    ft.Text(
                        "The following unextractable sources remain only in the original "
                        "notebook and were not copied to the new compacted notebook:",
                        size=12,
                        color=ft.Colors.AMBER_900,
                    ),
                    self.unextractable_warning_column,
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.AMBER_50,
            border=ft.Border.all(1, ft.Colors.AMBER_300),
            border_radius=8,
            padding=12,
            visible=False,
        )
        self.create_new_section = ft.Column(
            controls=[
                self.new_notebook_name_field,
                self.unextractable_warning_container,
            ],
            spacing=8,
            visible=True,
        )

        # 2b. REPLACE_IN_PLACE Section
        self.confirm_replace_checkbox = ft.Checkbox(
            label="Replace Original Notebook Resources In-Place",
            value=False,
            on_change=self._on_confirm_replace_changed,
        )
        self.replace_backup_notice = ft.Text(
            "Notice: A timestamped local backup will be saved under "
            "<workspace_dir>/archives/<slug>_<timestamp>/ prior to modifying target resources.",
            size=12,
            italic=True,
            color=ft.Colors.GREY_700,
        )
        self.replace_section = ft.Column(
            controls=[
                self.confirm_replace_checkbox,
                self.replace_backup_notice,
            ],
            spacing=6,
            visible=False,
        )

        # 3. Content Loss Safety Guardrail
        self.force_prune_checkbox = ft.Checkbox(
            label="Force Prune (override ContentLossGuardrail)",
            value=False,
            on_change=self._on_force_prune_changed,
        )
        self.content_loss_text = ft.Text("", size=12, color=ft.Colors.RED_900)
        self.content_loss_column = ft.Column(spacing=4)
        self.content_loss_banner = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.BLOCK, color=ft.Colors.RED_700),
                            ft.Text(
                                "Content Loss Guardrail Blocked",
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.RED_900,
                            ),
                        ],
                        spacing=8,
                    ),
                    self.content_loss_text,
                    self.content_loss_column,
                    ft.Text(
                        "Pruning would drop high-value unique entities from the notebook. "
                        "Remote replacement or creation has been halted. "
                        "To proceed, confirm 'Force Prune' and retry.",
                        size=12,
                        color=ft.Colors.RED_900,
                    ),
                ],
                spacing=6,
            ),
            bgcolor=ft.Colors.RED_50,
            border=ft.Border.all(1, ft.Colors.RED_300),
            border_radius=8,
            padding=12,
            visible=False,
        )

        # 4. Optional Extra Exports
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
            expand=True,
        )
        self.cloud_storage_backup_checkbox = ft.Checkbox(
            label="Cloud Storage Backup",
            value=False,
        )

        # 5. Actions & Preview
        self.preview_button = ft.OutlinedButton(
            "Preview Compaction",
            icon=ft.Icons.PREVIEW,
            tooltip="Preview compaction statistics without mutating targets",
            on_click=self._on_preview_clicked,
        )
        self.execute_button = ft.FilledButton(
            "Compact Notebook",
            icon=ft.Icons.COMPRESS,
            tooltip="Execute compaction on the target notebook",
            on_click=self._on_execute_clicked,
        )
        self.dry_run_button = self.preview_button
        self.dry_run_checkbox = ft.Checkbox(
            label="Dry-Run Preview Only",
            value=True,
            visible=False,
            on_change=self._on_dry_run_changed,
        )

        # 6. Status & Metrics Output
        self.status_text = ft.Text(self._status_message, italic=True, size=13)
        self.metrics_summary_text = ft.Text("", selectable=True, size=12)
        self.backup_path_text = ft.Text("", size=12, color=ft.Colors.GREY_800, selectable=True)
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

        # Synchronize live notebooks dropdown on init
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

    def _apply_mounted_update(self, control: ft.Control) -> None:
        """Update a single Flet 1.1.4 control only while attached to a live page."""
        if getattr(control, "page", None) is not None:
            with contextlib.suppress(Exception):
                control.update()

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
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if feedback_control is not None:
            feedback_control.value = f"{report.title}: {report.user_guidance}"
        self.update_page()

    def _initial_notebook_name(self) -> str:
        """Return initial notebook name from state or constant."""
        ws_state = getattr(self.app, "workspace_state", None)
        if isinstance(ws_state, GuiWorkspaceState) and ws_state.active_notebook:
            return ws_state.active_notebook
        return DEFAULT_NOTEBOOK_NAME

    def _sync_inventory_from_state(self) -> None:
        """Sync live notebook inventory from state to dropdown."""
        notebooks = self.state.live_notebooks
        options: list[ft.dropdown.Option] = []
        for nb in notebooks:
            title = nb.get("title") or nb.get("name") or nb.get("id") or "Untitled"
            options.append(ft.dropdown.Option(key=title, text=title))
        self.notebook_dropdown.options = options
        current = self.notebook_field.value.strip()
        if current and any(opt.key == current for opt in options):
            self.notebook_dropdown.value = current
        elif options and not self.notebook_dropdown.value:
            self.notebook_dropdown.value = options[0].key

    def get_selected_notebook_name(self) -> str:
        """Return current notebook title from text field or state."""
        return (
            self.notebook_field.value.strip() or self.state.active_notebook or DEFAULT_NOTEBOOK_NAME
        )

    def set_selected_notebook(self, name: str) -> None:
        """Programmatically select or enter a notebook name."""
        cleaned = name.strip()
        self.notebook_field.value = cleaned
        self.notebook_dropdown.value = cleaned
        self._on_notebook_name_changed(cleaned)

    def get_target_mode(self) -> CompactionTargetMode:
        """Return active target execution mode."""
        if bool(self.confirm_replace_checkbox.value):
            return CompactionTargetMode.REPLACE_IN_PLACE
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
        if self.get_selected_notebook_name() == notebook_name:
            self._sync_unextractable_warning_banner(notebook_name, list(unextractable or []))

    def get_unextractable_sources(self, notebook_name: str) -> list[str]:
        """Return list of known unextractable source titles for a notebook."""
        if notebook_name in self._unextractable_sources_map:
            return list(self._unextractable_sources_map[notebook_name])

        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if provider is not None and hasattr(provider, "list_sources"):
            with contextlib.suppress(Exception):
                raw_sources = provider.list_sources(notebook_name)
                unext: list[str] = []
                for item in raw_sources:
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

        # 1. Registered in compaction engine
        registered = self.compaction_engine.get_notebook_sources(notebook_name)
        if registered:
            return list(registered), unextractables

        # 2. Target provider or app provider
        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if provider is not None:
            getter = getattr(provider, "get_notebook_sources", None)
            if callable(getter):
                docs = getter(notebook_name)
                if isinstance(docs, list) and docs:
                    return list(docs), unextractables

            notebooks_map = getattr(provider, "notebooks", None)
            if isinstance(notebooks_map, dict) and notebook_name in notebooks_map:
                return list(notebooks_map[notebook_name]), unextractables

            lister = getattr(provider, "list_sources", None)
            if callable(lister):
                with contextlib.suppress(Exception):
                    raw_items = lister(notebook_name)
                    ext_docs: list[SourceDocument] = []
                    unext_items: list[str] = []
                    for item in raw_items:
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

        # 3. Active notebook session
        slug = sanitize_notebook_slug(notebook_name)
        if slug in self.state.sessions:
            session = self.state.sessions[slug]
            if session.extracted_documents:
                return list(session.extracted_documents), unextractables

        # TD-029: Gate extracted_documents fallback strictly on matching active notebook slug
        active_slug = sanitize_notebook_slug(self.state.active_notebook)
        if slug == active_slug and self.state.extracted_documents:
            return list(self.state.extracted_documents), unextractables

        # 4. Fallback to candidate sources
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
                    content = candidate_path.read_text(encoding="utf-8", errors="ignore").strip()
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
            self.unextractable_warning_column.controls = [
                ft.Text(
                    f"Unextractable source '{item}' remains only in original notebook "
                    f"'{notebook_name}' and was not copied to '{dest_name}'.",
                    size=12,
                    color=ft.Colors.AMBER_900,
                )
                for item in unextractable
            ]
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
            results = getattr(report, "results", [])
            for r in results:
                if getattr(r, "is_blocked", False) or getattr(r, "unique_entities", None):
                    for ent in getattr(r, "unique_entities", []):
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
            ft.Text(f"- Entity at risk: {ent}", size=12, color=ft.Colors.RED_900)
            for ent in entities
        ]
        self.content_loss_banner.visible = True

        status_msg = (
            f"Content loss guardrail blocked compaction: {len(entities)} entity(ies) at risk "
            f"({', '.join(entities[:SUMMARY_ENTITIES_LIMIT])}"
            f"{'...' if len(entities) > SUMMARY_ENTITIES_LIMIT else ''}). "
            "Confirm force-prune to proceed."
        )
        self._set_status(status_msg, is_error=True)
        self.record_error(exc, self.status_text)
        self.update_page()

    def _export_to_obsidian(self, result: CompactionResult) -> Path:
        """Export compacted bundles to Obsidian vault directory."""
        raw_vault = (
            self.obsidian_vault_field.value.strip() if self.obsidian_vault_field.value else ""
        )
        vault_dir = (
            Path(raw_vault).expanduser()
            if raw_vault
            else self.state.downloads_dir / "obsidian_vault"
        )
        provider = ObsidianTargetProvider(vault_dir=vault_dir)
        target_nb = result.target_notebook_name or result.notebook_name
        nb_id = provider.ensure_notebook_exists(target_nb)
        for bundle in result.consolidated_sources:
            bundle_doc = SourceDocument(
                id=bundle.id,
                title=bundle.title,
                content=bundle.content,
            )
            provider.upload_document(nb_id, bundle_doc)
        return vault_dir / nb_id

    def _export_to_cloud_backup(self, result: CompactionResult) -> Path:
        """Create cloud backup archive directory containing compacted bundles."""
        try:
            config_store = getattr(self.app, "config_store", None) or AppConfigStore()
            cfg_cloud_dir = config_store.load().cloud_backup_dir
        except (StateError, OSError):
            cfg_cloud_dir = ""

        cloud_root = (
            Path(cfg_cloud_dir) if cfg_cloud_dir else self.state.downloads_dir / "cloud_backups"
        )

        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        target_nb = result.target_notebook_name or result.notebook_name
        clean_name = sanitize_notebook_slug(target_nb)
        cloud_dir = cloud_root / f"{clean_name}_{timestamp}"
        cloud_dir.mkdir(parents=True, exist_ok=True)
        for idx, bundle in enumerate(result.consolidated_sources, 1):
            b_id = bundle.id or f"bundle_{idx}"
            b_file = cloud_dir / f"{b_id}.md"
            header = (
                f"# {bundle.title}\n\n"
                if bundle.title and not bundle.content.startswith("#")
                else ""
            )
            b_file.write_text(f"{header}{bundle.content}", encoding="utf-8")
        return cloud_dir

    def _set_status(self, message: str, *, is_error: bool = False) -> None:
        """Update status message locally and propagate to unified bottom status bar."""
        self._status_message = message
        self.status_text.value = message
        self.status_text.color = ft.Colors.RED_700 if is_error else ft.Colors.ON_SURFACE

        set_status_bar = getattr(self.app, "set_status_bar", None)
        if callable(set_status_bar):
            with contextlib.suppress(Exception):
                set_status_bar(message)
        else:
            set_status = getattr(self.app, "set_status", None)
            if callable(set_status):
                with contextlib.suppress(Exception):
                    set_status(message)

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
        target_mode = self.get_target_mode()

        # Replacement confirmation check
        effective_confirm = (
            confirm_replace
            if confirm_replace is not None
            else bool(self.confirm_replace_checkbox.value)
        )
        if target_mode == CompactionTargetMode.REPLACE_IN_PLACE and not effective_confirm:
            msg = "Confirmation required to replace existing notebook in-place."
            err = ValidationError(msg)
            self._set_status(msg, is_error=True)
            self.record_error(err, self.status_text)
            raise err

        effective_force_prune = (
            force_prune if force_prune is not None else bool(self.force_prune_checkbox.value)
        )

        # Resolve extractable documents and unextractable items
        sources, unextractable = self.resolve_notebook_sources(notebook_name)

        # Content Loss Safety Guardrail pre-check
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

        # Target notebook naming
        raw_new_name = (
            self.new_notebook_name_field.value.strip() if self.new_notebook_name_field.value else ""
        )
        if target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK:
            today_str = datetime.now(UTC).strftime("%Y-%m-%d")
            dest_new_name = raw_new_name or f"{notebook_name} (Compacted {today_str})"
        else:
            dest_new_name = ""

        archive_root = self._resolve_archive_dir()
        provider = self._resolve_target_provider(dry_run=dry_run)

        try:
            if dry_run:
                result = self.sync_coordinator.preview_compaction(
                    notebook_name=notebook_name,
                    sources=sources,
                    max_words=self.state.max_words,
                    archive_dir=archive_root,
                    target_mode=target_mode,
                    new_notebook_name=dest_new_name,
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

        # Optional extra exports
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

        # Update state and active session
        self.last_compaction_result = result
        self.state.active_session.last_compaction_result = result
        self.app.last_compaction_result = result

        # Update metrics and summary UI
        summary = result.format_metrics_summary()
        self._set_status(summary)
        self.metrics_summary_text.value = summary
        if result.backup_path:
            self.backup_path_text.value = f"Local Backup: {result.backup_path}"
        else:
            self.backup_path_text.value = "Local Backup: None (dry-run preview)"
        self.metrics_container.visible = True

        # Synchronize unextractable warnings
        if result.unextractable_warnings:
            self.unextractable_warning_column.controls = [
                ft.Text(f"- {w}", size=12, color=ft.Colors.AMBER_900)
                for w in result.unextractable_warnings
            ]
            self.unextractable_warning_container.visible = True
        elif target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and unextractable:
            self._sync_unextractable_warning_banner(notebook_name, unextractable)
        else:
            self.unextractable_warning_container.visible = False

        object.__setattr__(result, "dry_run", dry_run)
        self.update_page()
        return result

    def preview_compaction(self) -> CompactionResult:
        """Run dry-run preview compaction without mutating remote targets or state."""
        self.dry_run_checkbox.value = True
        return self.run_compaction(dry_run=True)

    def execute_compaction(
        self,
        *,
        confirm_replace: bool | None = None,
        force_prune: bool | None = None,
    ) -> CompactionResult:
        """Run live compaction syncing to target provider and saving backups."""
        self.dry_run_checkbox.value = False
        return self.run_compaction(
            dry_run=False,
            confirm_replace=confirm_replace,
            force_prune=force_prune,
        )

    def _fetch_live_notebooks_io(self) -> list[dict[str, str]]:
        """Pure I/O fetcher for live notebooks without UI mutations."""
        gateway = getattr(self.app, "_target_gateway", None)
        provider = self.target_provider or getattr(self.app, "_target_provider", None)

        if gateway is not None and hasattr(gateway, "list_notebooks"):
            try:
                return list(gateway.list_notebooks())
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gateway list_notebooks failed: %s", exc)
        elif provider is not None and hasattr(provider, "list_notebooks"):
            try:
                return list(provider.list_notebooks())
            except Exception as exc:  # noqa: BLE001
                logger.warning("Provider list_notebooks failed: %s", exc)
        elif self.state.live_notebooks:
            return list(self.state.live_notebooks)
        return []

    def refresh_live_notebooks(self, *, update_ui: bool = True) -> list[dict[str, str]]:
        """Refresh live notebook inventory via target gateway or provider."""
        notebooks = self._fetch_live_notebooks_io()
        if update_ui:
            self.state.live_notebooks = notebooks
            self._sync_inventory_from_state()
            msg = f"Refreshed {len(notebooks)} live notebook(s)."
            self._set_status(msg)
            self.update_page()
        return notebooks

    # --- UI Event Handlers ---

    def _on_field_submitted(self, _e: Any = None) -> None:  # noqa: ANN401
        """Handle keyboard Enter on input fields by triggering preview."""
        self._on_preview_clicked()

    def _on_notebook_field_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.notebook_field.value
        self._on_notebook_name_changed(val or "")

    def _on_notebook_dropdown_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.notebook_dropdown.value
        if val:
            self.notebook_field.value = val
            self._on_notebook_name_changed(val)

    def _on_notebook_name_changed(self, name: str) -> None:
        cleaned = name.strip()
        if cleaned:
            self.state.switch_notebook(cleaned)
            unextractable = self.get_unextractable_sources(cleaned)
            self._sync_unextractable_warning_banner(cleaned, unextractable)
            self.update_page()

    def _on_target_mode_radio_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.target_mode_radio.value
        if val:
            with contextlib.suppress(ValueError):
                self.target_mode = CompactionTargetMode(val)
        self._sync_mode_visibility()
        self.update_page()

    def _sync_mode_visibility(self) -> None:
        mode = self.get_target_mode()
        is_replace = mode == CompactionTargetMode.REPLACE_IN_PLACE
        self.replace_section.visible = is_replace
        self.create_new_section.visible = not is_replace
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
        is_checked = bool(val)
        if is_checked:
            self.guardrail_blocked = False
            self.content_loss_banner.visible = False
        self.update_page()

    def _on_export_obsidian_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.export_obsidian_checkbox.value
        self.obsidian_vault_field.visible = bool(val)
        self.update_page()

    def _on_dry_run_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is None:
            val = self.dry_run_checkbox.value

    def _on_refresh_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self.is_refreshing or self.is_compacting:
            return
        self.is_refreshing = True
        self.refresh_button.disabled = True
        self._set_status("Refreshing live notebooks...")
        self.update_page()

        def _task() -> list[dict[str, str]]:
            return self._fetch_live_notebooks_io()

        def _on_complete(notebooks: list[dict[str, str]]) -> None:
            self.is_refreshing = False
            self.refresh_button.disabled = False
            self.state.live_notebooks = notebooks
            self._sync_inventory_from_state()
            msg = f"Refreshed {len(notebooks)} live notebook(s)."
            self._set_status(msg)
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_refreshing = False
            self.refresh_button.disabled = False
            self.record_error(exc, self.status_text)
            self.update_page()

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_preview_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self.is_compacting:
            return
        self.is_compacting = True
        self.preview_button.disabled = True
        self.execute_button.disabled = True
        self.refresh_button.disabled = True
        self._set_status("Previewing compaction...")
        self.update_page()

        def _task() -> CompactionResult:
            return self.preview_compaction()

        def _on_complete(_res: CompactionResult) -> None:
            self.is_compacting = False
            self.preview_button.disabled = False
            self.execute_button.disabled = False
            self.refresh_button.disabled = False
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_compacting = False
            self.preview_button.disabled = False
            self.execute_button.disabled = False
            self.refresh_button.disabled = False
            if isinstance(exc, ContentLossBlockedError):
                self._handle_content_loss_blocked(exc)
            else:
                self.record_error(exc, self.status_text)
            self.update_page()

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_execute_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        if self.is_compacting:
            return
        self.is_compacting = True
        self.preview_button.disabled = True
        self.execute_button.disabled = True
        self.refresh_button.disabled = True
        self._set_status("Executing compaction...")
        self.update_page()

        def _task() -> CompactionResult:
            return self.execute_compaction()

        def _on_complete(res: CompactionResult) -> None:
            self.is_compacting = False
            self.preview_button.disabled = False
            self.execute_button.disabled = False
            self.refresh_button.disabled = False
            if not getattr(res, "dry_run", False):
                self.confirm_replace_checkbox.value = False
                self.force_prune_checkbox.value = False
                if self.target_mode == CompactionTargetMode.REPLACE_IN_PLACE:
                    self.target_mode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
                    self.target_mode_radio.value = CompactionTargetMode.CREATE_NEW_NOTEBOOK.value
                    self._sync_mode_visibility()
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.is_compacting = False
            self.preview_button.disabled = False
            self.execute_button.disabled = False
            self.refresh_button.disabled = False
            if isinstance(exc, ContentLossBlockedError):
                self._handle_content_loss_blocked(exc)
            else:
                self.record_error(exc, self.status_text)
            self.update_page()

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    # --- View Builder ---

    def build(self) -> ft.Control:
        """Construct and return the complete Flet view control hierarchy."""
        return ft.Column(
            controls=[
                # Header
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.COMPRESS, size=28, color=ft.Colors.PRIMARY),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "UC-2: Compact a Notebook",
                                    weight=ft.FontWeight.BOLD,
                                    size=20,
                                ),
                                ft.Text(
                                    "Extract, preview, and re-bundle notebook resources "
                                    "under capacity limits with safety guardrails.",
                                    size=13,
                                    color=ft.Colors.GREY_700,
                                ),
                            ],
                            spacing=2,
                        ),
                    ],
                    spacing=12,
                ),
                ft.Divider(),
                # Section 1: Source Notebook Selection
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "1. Source Notebook Selection",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                ft.Row(
                                    controls=[
                                        self.notebook_dropdown,
                                        self.notebook_field,
                                        self.refresh_button,
                                    ],
                                    spacing=10,
                                ),
                            ],
                            spacing=8,
                        ),
                        padding=12,
                    ),
                ),
                # Section 2: Compaction Mode & Target Settings
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "2. Target Compaction Mode",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                self.target_mode_radio,
                                ft.Divider(),
                                self.create_new_section,
                                self.replace_section,
                            ],
                            spacing=8,
                        ),
                        padding=12,
                    ),
                ),
                # Section 3: Content Loss Guardrail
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
                            spacing=8,
                        ),
                        padding=12,
                    ),
                ),
                # Section 4: Extra Exports & Backups
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "4. Optional Extra Exports",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                ft.Row(
                                    controls=[
                                        self.keep_local_backup_checkbox,
                                        self.export_obsidian_checkbox,
                                        self.cloud_storage_backup_checkbox,
                                    ],
                                    spacing=16,
                                ),
                                self.obsidian_vault_field,
                            ],
                            spacing=8,
                        ),
                        padding=12,
                    ),
                ),
                # Section 5: Execution & Preview Controls
                ft.Card(
                    content=ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    "5. Execute or Preview Compaction",
                                    weight=ft.FontWeight.BOLD,
                                    size=14,
                                ),
                                self.dry_run_checkbox,
                                ft.Row(
                                    controls=[
                                        self.preview_button,
                                        self.execute_button,
                                    ],
                                    spacing=10,
                                ),
                                self.status_text,
                                self.metrics_container,
                            ],
                            spacing=10,
                        ),
                        padding=12,
                    ),
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            expand=True,
        )


def build_compact_notebook_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and mounting UC-2 Compact a Notebook view."""
    view = CompactNotebookView(app)
    setattr(app, "_compact_notebook_view", view)  # noqa: B010
    return view.build()
