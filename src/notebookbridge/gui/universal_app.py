"""Flet universal cross-platform application and adaptive 6-workspace shell."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import logging
import os
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Protocol

import flet as ft
import flet.app as ft_app

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

from notebookbridge.adapters.ocr_engine import OCREngineAdapter, OCRError
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
    sanitize_notebook_slug,
)
from notebookbridge.extractors.parsers import CompositeDocumentParser, ParserError
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import (
    VIEW_ALIASES,
    FriendlyErrorTranslator,
    GuiWorkspaceState,
    UseCaseDestination,
    WorkspaceName,
)
from notebookbridge.gui.views.compact_notebook import build_compact_notebook_view
from notebookbridge.gui.views.import_export import build_import_export_view
from notebookbridge.gui.views.merge_notebooks import build_merge_notebooks_view
from notebookbridge.gui.views.settings_tools import build_settings_tools_view
from notebookbridge.gui.workspaces import (
    MonitorExtractWorkspace,
    ProcessTargetsWorkspace,
    SetupPresetsWorkspace,
    SourcesDiscoveryWorkspace,
    StateDiagnosticsWorkspace,
)
from notebookbridge.utils.metadata import extract_file_metadata

logger = logging.getLogger(__name__)


class _WorkspaceBuilder(Protocol):
    def build(self) -> ft.Control: ...


PRIMARY_USE_CASE_DESTINATIONS: Final[list[str]] = [
    UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
    UseCaseDestination.COMPACT_NOTEBOOK.value,
    UseCaseDestination.MERGE_NOTEBOOKS.value,
]

VIEW_NAMES: Final[list[str]] = PRIMARY_USE_CASE_DESTINATIONS

VIEW_ICONS: Final[dict[str, ft.IconData]] = {
    UseCaseDestination.IMPORT_PROCESS_EXPORT.value: ft.Icons.TRAVEL_EXPLORE,
    UseCaseDestination.COMPACT_NOTEBOOK.value: ft.Icons.COMPRESS,
    UseCaseDestination.MERGE_NOTEBOOKS.value: ft.Icons.MERGE_TYPE,
}

NAVIGATION_STYLE_SIDE_DRAWER: Final[str] = "SIDE_DRAWER"
NAVIGATION_STYLE_BOTTOM_NAV_BAR: Final[str] = "BOTTOM_NAV_BAR"

FILTER_CATEGORIES: Final[list[str]] = ["All", "Web", "PDF", "Media", "Email"]
MAX_INSPECT_FILE_SIZE: Final[int] = 1_000_000
_IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"}
)
_EXTENSION_TYPE_MAP: Final[dict[str, str]] = {
    ".pdf": "pdf",
    ".html": "web",
    ".htm": "web",
    ".xhtml": "web",
    ".url": "web",
    ".eml": "email",
    ".msg": "email",
    ".mp3": "media",
    ".mp4": "media",
    ".m4a": "media",
    ".wav": "media",
}

DEFAULT_CONFIG_SETTINGS: Final[dict[str, Any]] = {
    "max_words": 500000,
    "state_dir": "~/.notebookbridge/state",
    "log_level": "INFO",
    "auto_compaction": True,
    "target_backend": "NotebookLM",
}

_UNSET: Final[Any] = object()


class NotebookBridgeUniversalApp:
    """Adaptive cross-platform Flet UI application for NotebookBridge."""

    def __init__(  # noqa: PLR0913
        self,
        form_factor: str = "DESKTOP",
        headless: bool = False,  # noqa: FBT001, FBT002
        *,
        audio_gateway: Any = _UNSET,  # noqa: ANN401
        audio_download_gateway: Any = _UNSET,  # noqa: ANN401
        target_gateway: Any = _UNSET,  # noqa: ANN401
        imap_factory: Any = None,  # noqa: ANN401
        config_store: AppConfigStore | None = None,
    ) -> None:
        """Initialize the universal app with a specified form factor and optional gateways.

        Args:
            form_factor: Screen form factor, either "DESKTOP" or "MOBILE".
            headless: Whether the application is running in headless mode.
            audio_gateway: Optional AudioGatewayProtocol implementation for Audio Studio.
                Defaults to a shared PlaywrightNotebookLMGateway when omitted; pass None
                explicitly to leave unwired.
            audio_download_gateway: Optional AudioDownloadGatewayProtocol implementation.
                Defaults to a shared PlaywrightNotebookLMGateway when omitted; pass None
                explicitly to leave unwired.
            target_gateway: Optional NotebookLMGateway implementation for TargetProvider.
                Defaults to a shared PlaywrightNotebookLMGateway when omitted; pass None
                explicitly to leave unwired.
            imap_factory: Optional IMAP adapter factory for email ingestion.
        """
        normalized_form_factor = form_factor.strip().upper()
        if normalized_form_factor not in ("DESKTOP", "MOBILE"):
            msg = f"Invalid form factor '{form_factor}'. Expected 'DESKTOP' or 'MOBILE'."
            raise ValueError(msg)

        self.form_factor: str = normalized_form_factor
        self.headless: bool = headless

        self.workspace_state: GuiWorkspaceState = GuiWorkspaceState()
        self.coordinator: PipelineCoordinator = PipelineCoordinator(
            workspace_state=self.workspace_state
        )

        default_gateway: PlaywrightNotebookLMGateway | None = None
        if any(gw is _UNSET for gw in (target_gateway, audio_gateway, audio_download_gateway)):
            default_gateway = PlaywrightNotebookLMGateway()

        self._audio_gateway: Any = default_gateway if audio_gateway is _UNSET else audio_gateway
        self._audio_download_gateway: Any = (
            default_gateway if audio_download_gateway is _UNSET else audio_download_gateway
        )
        self._target_gateway: Any = default_gateway if target_gateway is _UNSET else target_gateway
        self._imap_factory: Any = imap_factory
        self.config_store: AppConfigStore = config_store or AppConfigStore()

        self._views: list[str] = list(VIEW_NAMES)
        setup_ok = self.config_store.is_setup_complete_and_writable()
        self._active_view: str = (
            UseCaseDestination.IMPORT_PROCESS_EXPORT.value
            if setup_ok
            else UseCaseDestination.SETTINGS_TOOLS.value
        )
        self._active_section: str | None = None if setup_ok else "setup"

        self._page: ft.Page | None = None
        self._error_banner_container: ft.Container | None = None
        self._content_container: ft.Container | None = None
        self._workspace_area_container: ft.Container | None = None
        self._status_bar_container: ft.Container | None = None
        self.pending_leave_warning: bool = False

        # Persistent top context bar, Quick Ingest drawer, and 1-Click Re-Auth banner
        self._reauth_banner_container: ft.Container = ft.Container(visible=False)
        self._context_bar_container: ft.Container = ft.Container()
        self._quick_ingest_container: ft.Container = ft.Container(visible=False)
        self._quick_ingest_expanded: bool = False
        self._active_notebook_field: ft.TextField | None = None
        self._quick_ingest_source_field: ft.TextField | None = None
        self._quick_ingest_notebook_field: ft.TextField | None = None
        self._quick_ingest_diff_text: ft.Text | None = None
        self._quick_ingest_status_text: ft.Text | None = None
        self._build_context_bar()
        self._build_quick_ingest_drawer()

        # Source discovery & checklist filter state (Feature 24.2)
        self._active_category_filter: str = "All"
        self._search_query: str = ""

        # Configuration overrides state (Feature 24.3)
        self._config_defaults: dict[str, Any] = dict(DEFAULT_CONFIG_SETTINGS)
        self._config_overrides: dict[str, Any] = {}

        # Dual-mode runtime & progress monitoring state (Feature 24.4)
        self._runtime_mode: str = "LOCAL_ENGINE"
        self._server_endpoint: str = "http://localhost:8000"
        self._job_progress: int = 0
        self._stage_status_label: str = "Idle"

        self._desktop_rail: ft.NavigationRail | None = None

        # Modular legacy workspace builders (Audio Studio retired in Cap 32 Wave 3)
        self._workspaces: dict[str, _WorkspaceBuilder] = {
            WorkspaceName.SETUP_PRESETS.value: SetupPresetsWorkspace(self),
            WorkspaceName.SOURCES_DISCOVERY.value: SourcesDiscoveryWorkspace(self),
            WorkspaceName.PROCESS_TARGETS.value: ProcessTargetsWorkspace(self),
            WorkspaceName.MONITOR_EXTRACT.value: MonitorExtractWorkspace(self),
            WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value: StateDiagnosticsWorkspace(self),
        }

    def set_active_notebook(  # noqa: C901
        self,
        notebook_name: str,
        *,
        _sync_field: bool = True,
    ) -> None:
        """Update active notebook across workspace state and synchronize workspaces."""
        resolved = (
            notebook_name
            if not _sync_field
            else ((notebook_name or "").strip() or "NotebookBridge Sync")
        )
        self.workspace_state.active_notebook = resolved

        if _sync_field and self._active_notebook_field is not None:
            self._active_notebook_field.value = resolved
        if self._quick_ingest_notebook_field is not None:
            self._quick_ingest_notebook_field.value = resolved

        # Synchronize ProcessTargetsWorkspace
        process_ws: Any = self._workspaces.get(WorkspaceName.PROCESS_TARGETS.value)
        if process_ws is not None:
            if hasattr(process_ws, "_compaction_notebook_title"):
                process_ws._compaction_notebook_title = resolved  # noqa: SLF001
            target_field = getattr(process_ws, "_target_notebook_field", None)
            if target_field is not None:
                target_field.value = resolved

            live_nbs = getattr(process_ws, "live_notebooks", [])
            matched_id: str | None = None
            for nb in live_nbs:
                if nb.get("title") == resolved:
                    matched_id = nb.get("id")
                    break
            process_ws.selected_notebook_id = matched_id
            render_fn = getattr(process_ws, "_render_inventory_controls", None)
            if callable(render_fn):
                render_fn()

        # Synchronize MonitorExtractWorkspace
        monitor_ws: Any = self._workspaces.get(WorkspaceName.MONITOR_EXTRACT.value)
        if monitor_ws is not None:
            os_field = getattr(monitor_ws, "_os_schedule_notebook_field", None)
            if os_field is not None:
                os_field.value = resolved
            wl_field = getattr(monitor_ws, "_wl_notebook_field", None)
            if wl_field is not None:
                wl_field.value = resolved

        if _sync_field and self._page is not None:
            self._page.update()

    def run_quick_ingest_preview(self, docs: Sequence[SourceDocument]) -> dict[str, int]:
        """Compute dry-run diff preview counts without executing upload."""
        return self.workspace_state.preview_diff(docs)

    def _report_error(self, exc: BaseException) -> None:
        """Translate and record error, setting auth_required if unauthenticated session detected."""
        msg = str(exc).lower()
        if "not authenticated" in msg or "notebookbridge auth" in msg:
            self.workspace_state.auth_required = True
        report = FriendlyErrorTranslator.translate(exc)
        self.workspace_state.last_error = report
        self._sync_error_banner()
        self._sync_reauth_banner()

    def _sync_reauth_banner(self) -> None:
        """Update the persistent 1-Click Re-Auth banner."""
        if getattr(self, "_reauth_banner_container", None) is not None:
            if not self.workspace_state.auth_required:
                self._reauth_banner_container.visible = False
                self._reauth_banner_container.content = None
            else:
                self._reauth_banner_container.visible = True
                self._reauth_banner_container.bgcolor = ft.Colors.AMBER_100
                self._reauth_banner_container.padding = ft.Padding.symmetric(
                    horizontal=16, vertical=10
                )
                self._reauth_banner_container.content = ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.LOCK_RESET, color=ft.Colors.AMBER_900),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "NotebookLM Session Authentication Required",
                                    weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.AMBER_900,
                                ),
                                ft.Text(
                                    "Your target session is unauthenticated. "
                                    "Click 1-Click Re-Auth to reconnect.",
                                    color=ft.Colors.AMBER_900,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.FilledButton(
                            "1-Click Re-Auth",
                            icon=ft.Icons.REFRESH,
                            on_click=self._on_reauth_click,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
        if self._page is not None:
            self._page.update()

    def _on_reauth_click(self, _e: Any = None) -> None:  # noqa: ANN401
        """Execute 1-Click Re-Auth via target gateway in background task."""

        def _auth_task() -> bool:
            gw = self._target_gateway
            if gw is not None and hasattr(gw, "authenticate"):
                timeout = getattr(self.workspace_state, "auth_timeout_seconds", 300) * 1000
                try:
                    return bool(gw.authenticate(timeout_ms=timeout))
                except TypeError:
                    return bool(gw.authenticate())
            return False

        def _on_auth_complete(success: bool) -> None:  # noqa: FBT001
            if success:
                self.workspace_state.auth_required = False
                self.workspace_state.last_error = None
            else:
                self.workspace_state.auth_required = True
            self._sync_reauth_banner()
            self._sync_error_banner()

        def _on_auth_error(exc: BaseException) -> None:
            self.workspace_state.auth_required = True
            self._report_error(exc)

        self.coordinator.run_background_task(
            _auth_task,
            page=self._page,
            on_complete=_on_auth_complete,
            on_error=_on_auth_error,
            workspace_state=self.workspace_state,
        )

    def _build_context_bar(self) -> ft.Container:
        self._active_notebook_field = ft.TextField(
            value=self.workspace_state.active_notebook,
            label="Active Notebook",
            dense=True,
            width=280,
            on_change=lambda e: self.set_active_notebook(e.control.value, _sync_field=False),
            on_blur=lambda e: self.set_active_notebook(e.control.value, _sync_field=True),
            on_submit=lambda e: self.set_active_notebook(e.control.value, _sync_field=True),
        )
        bar_row = ft.Row(
            controls=[
                ft.Icon(ft.Icons.BOOKMARK_BORDER, color=ft.Colors.PRIMARY),
                self._active_notebook_field,
                ft.FilledButton(
                    "Quick Ingest",
                    icon=ft.Icons.BOLT,
                    on_click=self._toggle_quick_ingest,
                ),
            ],
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
        )
        self._context_bar_container = ft.Container(
            content=bar_row,
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border_radius=6,
        )
        return self._context_bar_container

    def _toggle_quick_ingest(self, _e: Any = None) -> None:  # noqa: ANN401
        self._quick_ingest_expanded = not self._quick_ingest_expanded
        if self._quick_ingest_container is not None:
            self._quick_ingest_container.visible = self._quick_ingest_expanded
        if self._page is not None:
            self._page.update()

    def _build_quick_ingest_drawer(self) -> ft.Container:
        self._quick_ingest_source_field = ft.TextField(
            label="Source Path or URL",
            hint_text="Enter file path, directory, or URL",
            expand=True,
            dense=True,
        )
        self._quick_ingest_notebook_field = ft.TextField(
            value=self.workspace_state.active_notebook,
            label="Target Notebook",
            read_only=True,
            width=240,
            dense=True,
        )
        self._quick_ingest_diff_text = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self._quick_ingest_status_text = ft.Text("", size=12, color=ft.Colors.PRIMARY)

        drawer_content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.BOLT, color=ft.Colors.AMBER_600),
                        ft.Text("Quick Ingest & Sync", weight=ft.FontWeight.BOLD, size=15),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        self._quick_ingest_source_field,
                        self._quick_ingest_notebook_field,
                    ],
                    spacing=12,
                ),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Preview Diff",
                            icon=ft.Icons.DIFFERENCE,
                            on_click=self._on_quick_ingest_preview_click,
                        ),
                        ft.FilledButton(
                            "Run Sync",
                            icon=ft.Icons.SYNC,
                            on_click=self._on_quick_ingest_sync_click,
                        ),
                        self._quick_ingest_status_text,
                    ],
                    spacing=12,
                ),
                self._quick_ingest_diff_text,
            ],
            spacing=8,
        )
        self._quick_ingest_container = ft.Container(
            content=drawer_content,
            visible=self._quick_ingest_expanded,
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=8,
            margin=ft.Margin.only(bottom=8),
        )
        return self._quick_ingest_container

    def _stage_quick_ingest_source(self, raw_source: str) -> None:
        """Stage raw path or URL into candidate sources and extracted documents."""
        source_val = raw_source.strip()
        if not source_val:
            return

        if source_val.startswith(("http://", "https://")):
            url_hash = hashlib.sha256(source_val.encode("utf-8")).hexdigest()[:12]
            content = f"Extracted web content from {source_val}"
            doc = SourceDocument(
                id=f"url_{url_hash}",
                title=source_val,
                content=content,
                metadata=ContextMetadata(
                    source_url=source_val,
                    title=source_val,
                    is_local=False,
                    resource_location=source_val,
                ),
                content_hash=ContentHash.from_payload(content),
                url=source_val,
            )
            self._upsert_extracted_document(doc)
            self._merge_local_candidates(
                [
                    {
                        "id": doc.id,
                        "title": doc.title,
                        "path_or_url": source_val,
                        "url": source_val,
                        "selected": True,
                        "category": "Web",
                    }
                ]
            )
        else:
            self.load_candidate_sources_from_path(source_val, update_ui=False)

    def _on_quick_ingest_preview_click(self, _e: Any = None) -> None:  # noqa: ANN401
        source_val = (
            self._quick_ingest_source_field.value.strip()
            if self._quick_ingest_source_field and self._quick_ingest_source_field.value
            else ""
        )
        if source_val:
            self._stage_quick_ingest_source(source_val)

        docs = self.workspace_state.extracted_documents
        counts = self.run_quick_ingest_preview(docs)
        summary = (
            f"Diff Preview: Unchanged={counts.get('UNCHANGED', 0)}, "
            f"Upgrades={counts.get('VERSION_UPGRADE', 0)}, "
            f"New={counts.get('NEW', 0)}, "
            f"Modified={counts.get('MODIFIED', 0)}, "
            f"Superseded Older={counts.get('SUPERSEDED_OLDER', 0)}"
        )
        if self._quick_ingest_diff_text is not None:
            self._quick_ingest_diff_text.value = summary
        if self._page is not None:
            self._page.update()

    def _on_quick_ingest_sync_click(self, _e: Any = None) -> None:  # noqa: ANN401
        source_val = (
            self._quick_ingest_source_field.value.strip()
            if self._quick_ingest_source_field and self._quick_ingest_source_field.value
            else ""
        )
        if source_val:
            self._stage_quick_ingest_source(source_val)

        if self._quick_ingest_status_text is not None:
            self._quick_ingest_status_text.value = "Starting quick sync..."
        if self._page is not None:
            self._page.update()

        def _on_update(progress: int, stage: str) -> None:
            if self._quick_ingest_status_text is not None:
                self._quick_ingest_status_text.value = f"[{progress}%] {stage}"
            if self._page is not None:
                self._page.update()

        self.execute_ingestion_job_async(on_update=_on_update)

    @property
    def _candidate_sources(self) -> list[dict[str, Any]]:
        return self.workspace_state.candidate_sources

    @_candidate_sources.setter
    def _candidate_sources(self, value: list[dict[str, Any]]) -> None:
        self.workspace_state.candidate_sources = value

    def register_watchlist_entry(
        self,
        target_uri: str,
        *,
        interval_seconds: int = 3600,
        title: str = "",
        entry_id: str | None = None,
        source_kind: str = "WEB_PAGE",
    ) -> dict[str, Any]:
        """Register a new watchlist entry on the universal app."""
        sources_ws: Any = self._workspaces.get(WorkspaceName.SOURCES_DISCOVERY.value)
        if sources_ws and hasattr(sources_ws, "register_watchlist_entry"):
            res: dict[str, Any] = sources_ws.register_watchlist_entry(
                target_uri,
                interval_seconds=interval_seconds,
                title=title,
                entry_id=entry_id,
                source_kind=source_kind,
            )
            return res
        return self.workspace_state.register_watchlist_entry(
            target_uri,
            interval_seconds=interval_seconds,
            title=title,
            entry_id=entry_id,
            source_kind=source_kind,
        )

    def refresh_change_summaries(self) -> list[dict[str, Any]]:
        """Refresh What's New change summaries on the universal app."""
        monitor_ws: Any = self._workspaces.get(WorkspaceName.MONITOR_EXTRACT.value)
        if monitor_ws and hasattr(monitor_ws, "refresh_change_summaries"):
            res: list[dict[str, Any]] = monitor_ws.refresh_change_summaries()
            return res
        return self.workspace_state.change_summaries

    def get_navigation_style(self) -> str:
        """Return the navigation shell style for the configured form factor."""
        if self.form_factor == "DESKTOP":
            return NAVIGATION_STYLE_SIDE_DRAWER
        return NAVIGATION_STYLE_BOTTOM_NAV_BAR

    def get_view_names(self) -> list[str]:
        """Return the list of available canonical workspace names."""
        return list(self._views)

    def _resolve_legacy_view_target(
        self, view_name: str, section: str | None
    ) -> tuple[str, str | None]:
        resolved_view = view_name
        resolved_section = section

        if view_name == WorkspaceName.SETUP_PRESETS.value:
            resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
            resolved_section = section or "setup"
        elif view_name in (
            WorkspaceName.SOURCES_DISCOVERY.value,
            WorkspaceName.PROCESS_TARGETS.value,
        ):
            resolved_view = UseCaseDestination.IMPORT_PROCESS_EXPORT.value
        elif view_name == WorkspaceName.MONITOR_EXTRACT.value:
            resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
            resolved_section = section or "activity"
        elif view_name == WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value:
            resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
            resolved_section = section or "diagnostics"
        elif view_name in VIEW_ALIASES:
            target_workspace, subtab_idx = VIEW_ALIASES[view_name]
            if target_workspace in (
                WorkspaceName.SOURCES_DISCOVERY.value,
                WorkspaceName.PROCESS_TARGETS.value,
            ):
                resolved_view = UseCaseDestination.IMPORT_PROCESS_EXPORT.value
            elif target_workspace == WorkspaceName.MONITOR_EXTRACT.value:
                resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
                resolved_section = "activity"
            elif target_workspace == WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value:
                resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
                resolved_section = "diagnostics" if subtab_idx in {0, 2} else "setup"
            elif target_workspace == WorkspaceName.SETUP_PRESETS.value:
                resolved_view = UseCaseDestination.SETTINGS_TOOLS.value
                resolved_section = "setup"

        return resolved_view, resolved_section

    def navigate_to_view(  # noqa: C901
        self,
        view_name: str,
        section: str | None = None,
        *,
        force: bool = False,
    ) -> None:
        """Navigate to the specified workspace or legacy Capability 24 view alias.

        Args:
            view_name: Target canonical workspace title or legacy view alias.
            section: Optional section within the view (e.g. for Settings & Tools).
            force: Whether to bypass leave setup warnings.
        """
        if view_name == WorkspaceName.AUDIO_STUDIO.value:
            msg = "Audio Studio is no longer available in the GUI."
            raise ValueError(msg)

        resolved_view, resolved_section = self._resolve_legacy_view_target(view_name, section)

        if (
            resolved_view not in self._views
            and resolved_view != UseCaseDestination.SETTINGS_TOOLS.value
        ):
            msg = f"Unknown view name '{view_name}'. Available: {self._views}"
            raise ValueError(msg)

        if (
            not force
            and self._active_view == UseCaseDestination.SETTINGS_TOOLS.value
            and getattr(self, "_active_section", None) == "setup"
            and not self.config_store.is_setup_complete_and_writable()
        ):
            self.pending_leave_warning = True
            self._show_leave_setup_warning(resolved_view, resolved_section)
            return

        self._active_view = resolved_view
        self._active_section = resolved_section

        if resolved_view in self._views:
            active_idx = self._views.index(resolved_view)
            if self._page is not None:
                if self._desktop_rail is not None:
                    self._desktop_rail.selected_index = active_idx
                if self._page.drawer is not None:
                    self._page.drawer.selected_index = active_idx
                if self._page.navigation_bar is not None:
                    self._page.navigation_bar.selected_index = active_idx
        elif self._page is not None:
            if self._desktop_rail is not None:
                self._desktop_rail.selected_index = None
            if self._page.drawer is not None:
                self._page.drawer.selected_index = -1
            if self._page.navigation_bar is not None:
                self._page.navigation_bar.selected_index = -1

        self._update_ui()

    def _show_leave_setup_warning(self, target_view: str, target_section: str | None) -> None:
        if self._page is None:
            return

        def _leave_anyway(_e: Any) -> None:  # noqa: ANN401
            self._close_dialog(dialog)
            self.pending_leave_warning = False
            self.navigate_to_view(target_view, target_section, force=True)

        def _stay(_e: Any) -> None:  # noqa: ANN401
            self._close_dialog(dialog)
            self.pending_leave_warning = False

        dialog = ft.AlertDialog(
            title=ft.Text("Incomplete Setup"),
            content=ft.Text(
                "Leaving setup without completing it may cause application instability or "
                "data loss. Are you sure?"
            ),
            actions=[
                ft.TextButton("Stay in Setup", on_click=_stay),
                ft.TextButton(
                    "Leave Anyway",
                    on_click=_leave_anyway,
                    style=ft.ButtonStyle(color=ft.Colors.ERROR),
                ),
            ],
        )
        self._page.show_dialog(dialog)

    @property
    def active_view(self) -> str:
        """Return the name/title of the currently active workspace."""
        return self._active_view

    def get_active_view_title(self) -> str:
        """Return the title of the currently active workspace."""
        return self._active_view

    # --- Feature 24.2: Candidate Source Discovery & Checklist Matrix ---

    @staticmethod
    def _classify_file_type(ext: str) -> str:
        if ext in _IMAGE_EXTENSIONS:
            return "ocr"
        return _EXTENSION_TYPE_MAP.get(ext, "doc")

    @staticmethod
    def _parse_local_source_file(
        file_path: Path,
        parser: CompositeDocumentParser,
        ocr_adapter: OCREngineAdapter,
    ) -> SourceDocument:
        ext = file_path.suffix.lower()
        file_meta = extract_file_metadata(file_path)
        if ext in _IMAGE_EXTENSIONS:
            parsed_doc = ocr_adapter.extract_to_source_document(file_path, metadata=file_meta)
        else:
            parsed_doc = parser.parse(file_path)

        doc_title = parsed_doc.title or file_path.name
        merged_meta = ContextMetadata(
            source_url=parsed_doc.metadata.source_url or file_path.resolve().as_uri(),
            title=doc_title,
            author=parsed_doc.metadata.author,
            created_at=file_meta.creation_date or parsed_doc.metadata.created_at,
            breadcrumbs=parsed_doc.metadata.breadcrumbs,
            filename=file_meta.filename or file_path.name,
            file_size=file_meta.file_size,
            creation_date=file_meta.creation_date,
            modification_date=file_meta.modification_date,
            resource_location=file_meta.resource_location or file_path.as_posix(),
            file_format=file_meta.file_format or ext,
            is_local=True,
        )
        return SourceDocument(
            id=parsed_doc.id or f"local_{file_path.stem}",
            title=doc_title,
            content=parsed_doc.content,
            metadata=merged_meta,
            content_hash=parsed_doc.content_hash,
            url=parsed_doc.url or file_path.as_posix(),
        )

    def _upsert_extracted_document(self, doc: SourceDocument) -> None:
        doc_loc = doc.metadata.resource_location if doc.metadata else ""
        for idx, existing in enumerate(self.workspace_state.extracted_documents):
            existing_loc = existing.metadata.resource_location if existing.metadata else ""
            if existing.id == doc.id or (doc_loc and existing_loc == doc_loc):
                self.workspace_state.extracted_documents[idx] = doc
                return
        self.workspace_state.extracted_documents.append(doc)

    def _merge_local_candidates(self, found_sources: list[dict[str, Any]]) -> None:
        by_path = {
            str(item["path_or_url"]): item for item in found_sources if item.get("path_or_url")
        }
        for idx, existing in enumerate(self.workspace_state.candidate_sources):
            existing_path = str(existing.get("path_or_url", ""))
            if existing_path in by_path:
                updated = dict(by_path[existing_path])
                updated["selected"] = existing.get("selected", True)
                self.workspace_state.candidate_sources[idx] = updated
        self.workspace_state.merge_candidates(found_sources)

    def load_candidate_sources_from_path_async(
        self, source_path: str, *, update_ui: bool = True
    ) -> None:
        """Scan candidate sources asynchronously without blocking the UI thread."""

        def _scan_task() -> None:
            self.load_candidate_sources_from_path(source_path, update_ui=False)

        def _on_complete(_res: Any) -> None:  # noqa: ANN401
            if update_ui:
                self._update_ui()

        def _on_error(exc: BaseException) -> None:
            self._report_error(exc)
            if update_ui:
                self._update_ui()

        if self._page is not None and self.coordinator.is_page_loop_running(self._page):
            self.coordinator.run_background_task(
                _scan_task,
                page=self._page,
                on_complete=_on_complete,
                on_error=_on_error,
                workspace_state=self.workspace_state,
            )
        else:
            self.load_candidate_sources_from_path(source_path, update_ui=update_ui)

    def load_candidate_sources_from_path(
        self,
        source_path: str,
        *,
        update_ui: bool = True,
    ) -> None:
        """Scan candidate sources from a local directory or file using real parsers and OCR.

        Args:
            source_path: Target directory or file path string.
            update_ui: Whether to refresh the mounted Flet UI upon completion.
        """
        path = Path(source_path).expanduser()
        if not path.exists():
            self._report_error(ValidationError(f"Source path does not exist: {source_path}"))
            if update_ui:
                self._update_ui()
            return

        files = (
            [path]
            if path.is_file()
            else sorted((p for p in path.iterdir() if p.is_file()), key=lambda p: p.name)
        )
        if not files:
            if update_ui:
                self._update_ui()
            return

        parser = CompositeDocumentParser()
        ocr_adapter = getattr(self, "_ocr_adapter", None) or OCREngineAdapter()

        found_sources: list[dict[str, Any]] = []
        for file_path in files:
            ext = file_path.suffix.lower()
            try:
                enriched_doc = self._parse_local_source_file(file_path, parser, ocr_adapter)
            except (ParserError, OCRError, OSError, ValidationError) as exc:
                logger.warning("Skipping unreadable source %s: %s", file_path, exc)
                self._report_error(exc)
                continue

            self._upsert_extracted_document(enriched_doc)
            preview = " ".join(enriched_doc.content.split())[:280]
            found_sources.append(
                {
                    "id": enriched_doc.id,
                    "title": file_path.name if ext in _IMAGE_EXTENSIONS else enriched_doc.title,
                    "file_type": self._classify_file_type(ext),
                    "word_count": enriched_doc.word_count,
                    "selected": True,
                    "is_mock": False,
                    "path_or_url": str(file_path),
                    "content_preview": preview or f"Parsed content for {file_path.name}",
                }
            )

        if found_sources:
            self._merge_local_candidates(found_sources)

        if update_ui:
            self._update_ui()

    def populate_mock_candidate_sources(self, count: int, *, update_ui: bool = True) -> None:
        """Populate candidate sources with generic mock items tagged is_mock=True.

        Args:
            count: Number of mock items to generate.
            update_ui: Whether to refresh the mounted Flet UI upon completion.
        """
        types = ["pdf", "web", "email", "media"]
        self._candidate_sources = [
            {
                "id": f"doc_{i + 1}",
                "title": f"Candidate Source {i + 1}",
                "file_type": types[i % len(types)],
                "word_count": (i + 1) * 750,
                "selected": True,
                "is_mock": True,
                "path_or_url": f"/mock/path/doc_{i + 1}.txt",
                "content_preview": f"Mock content preview for candidate source {i + 1}.",
            }
            for i in range(count)
        ]
        if update_ui:
            self._update_ui()

    def populate_typed_candidate_sources(self) -> None:
        """Populate candidate sources with explicit mixed PDF, Web, Email, and Media items."""
        self._candidate_sources = [
            {
                "id": "doc_pdf",
                "title": "Annual_Report.pdf",
                "file_type": "pdf",
                "word_count": 3400,
                "selected": True,
                "is_mock": True,
                "path_or_url": "/docs/Annual_Report.pdf",
                "content_preview": "PDF report content preview.",
            },
            {
                "id": "doc_web",
                "title": "TechCrunch Article",
                "file_type": "web",
                "word_count": 1200,
                "selected": True,
                "is_mock": True,
                "path_or_url": "https://techcrunch.com/article",
                "content_preview": "Web article content preview.",
            },
            {
                "id": "doc_email",
                "title": "Project Update Email",
                "file_type": "email",
                "word_count": 450,
                "selected": True,
                "is_mock": True,
                "path_or_url": "mailto:update@example.com",
                "content_preview": "Email thread content preview.",
            },
            {
                "id": "doc_media",
                "title": "Podcast Episode 42 Transcript",
                "file_type": "media",
                "word_count": 5600,
                "selected": True,
                "is_mock": True,
                "path_or_url": "/media/podcast_ep42.mp3",
                "content_preview": "Audio transcript preview.",
            },
        ]
        self._update_ui()

    def get_candidate_sources(self) -> list[dict[str, Any]]:
        """Return all loaded candidate sources."""
        return list(self._candidate_sources)

    def get_selected_candidate_count(self) -> int:
        """Return total number of currently selected candidate items."""
        return sum(1 for item in self._candidate_sources if item.get("selected"))

    def select_all_candidates(self) -> None:
        """Select all candidate sources in the matrix."""
        for item in self._candidate_sources:
            item["selected"] = True
        self._update_ui()

    def deselect_all_candidates(self) -> None:
        """Deselect all candidate sources in the matrix."""
        for item in self._candidate_sources:
            item["selected"] = False
        self._update_ui()

    def toggle_candidate_selection(self, candidate_id: str) -> None:
        """Toggle selection state for a single candidate by ID.

        Args:
            candidate_id: Unique candidate item identifier.
        """
        for item in self._candidate_sources:
            if item.get("id") == candidate_id:
                item["selected"] = not item.get("selected", False)
                break
        self._update_ui()

    def apply_category_filter(self, category: str) -> None:
        """Apply active category filter chip.

        Args:
            category: Category name e.g. "All", "Web", "PDF", "Media", "Email".
        """
        self._active_category_filter = category
        self._update_ui()

    def set_search_filter(self, query: str) -> None:
        """Set search query string filter.

        Args:
            query: Search query text.
        """
        self._search_query = query
        self._update_ui()

    def get_visible_candidate_sources(self) -> list[dict[str, Any]]:
        """Return candidate sources matching current category and search filters."""
        cat_lower = self._active_category_filter.strip().lower()
        query_lower = self._search_query.strip().lower()

        visible: list[dict[str, Any]] = []
        for item in self._candidate_sources:
            item_type = str(item.get("file_type", "")).lower()

            # Category match
            if cat_lower not in ("all", item_type):
                continue

            # Search query match
            if query_lower:
                title = str(item.get("title", "")).lower()
                cid = str(item.get("id", "")).lower()
                path = str(item.get("path_or_url", "")).lower()
                if query_lower not in title and query_lower not in cid and query_lower not in path:
                    continue

            visible.append(item)
        return visible

    # --- Feature 24.3: Universal Configuration Manager & Default Overrides Editor ---

    def _sync_override_to_workspace_state(self, key: str, value: Any) -> None:  # noqa: ANN401
        if key == "max_words":
            self.workspace_state.max_words = int(value)
        elif key == "state_dir":
            self.workspace_state.state_dir = Path(str(value)).expanduser()
        elif key == "log_level":
            self.workspace_state.log_level = str(value)
        elif key == "auto_compaction":
            self.workspace_state.auto_compaction = bool(value)
        elif key == "target_backend":
            self.workspace_state.target_backend = str(value)

    def update_config_override(self, key: str, value: Any) -> None:  # noqa: ANN401
        """Update or set a configuration parameter override.

        Args:
            key: Setting key name.
            value: Setting value to override.
        """
        self._config_overrides[key] = value
        self._sync_override_to_workspace_state(key, value)
        self._update_ui()

    def get_config_value(self, key: str) -> Any:  # noqa: ANN401
        """Return active configuration value for key (override or system default).

        Args:
            key: Setting key name.

        Returns:
            Setting value if overridden or default value.
        """
        if key in self._config_overrides:
            return self._config_overrides[key]
        return self._config_defaults.get(key)

    def reset_config_to_defaults(self) -> None:
        """Reset all user configuration overrides back to system defaults."""
        self._config_overrides.clear()
        for key, default_val in self._config_defaults.items():
            self._sync_override_to_workspace_state(key, default_val)
        self._update_ui()

    def get_all_config_values(self) -> dict[str, Any]:
        """Return full active configuration combining defaults and overrides."""
        merged = dict(self._config_defaults)
        merged.update(self._config_overrides)
        return merged

    def _build_settings_overrides_view(self) -> ft.Control:
        """Build the Flet UI control tree for the Settings & Overrides tab."""
        max_words_val = str(self.get_config_value("max_words"))
        state_dir_val = str(self.get_config_value("state_dir"))
        log_level_val = str(self.get_config_value("log_level"))

        max_words_field = ft.TextField(
            label="Maximum Words Cap (max_words)",
            value=max_words_val,
        )
        max_words_field.on_change = lambda e: self._on_max_words_change(
            max_words_field,
            e.control.value or "",
        )

        state_dir_field = ft.TextField(
            label="State Directory (state_dir)",
            value=state_dir_val,
            on_change=lambda e: self.update_config_override("state_dir", e.control.value or ""),
        )

        log_level_dropdown = ft.Dropdown(
            label="Log Level",
            value=log_level_val,
            options=[
                ft.dropdown.Option("DEBUG"),
                ft.dropdown.Option("INFO"),
                ft.dropdown.Option("WARNING"),
                ft.dropdown.Option("ERROR"),
            ],
            on_select=lambda e: self.update_config_override(
                "log_level", getattr(e, "data", "INFO") or "INFO"
            ),
        )

        reset_btn = ft.FilledButton(
            "Reset to Defaults",
            icon=ft.Icons.RESTORE,
            on_click=lambda _: self.reset_config_to_defaults(),
        )

        return ft.Column(
            controls=[
                ft.Text("Universal Configuration & Overrides", size=20, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Manage runtime overrides and default settings for NotebookBridge pipelines.",
                    italic=True,
                ),
                ft.Divider(),
                max_words_field,
                state_dir_field,
                log_level_dropdown,
                ft.Divider(),
                reset_btn,
            ],
            spacing=15,
            expand=True,
        )

    def _on_max_words_change(self, field: ft.TextField, val_str: str) -> None:
        try:
            val = int(val_str.strip())
        except ValueError:
            field.error = "Enter a positive integer (> 0)."
            if self._page is not None:
                self._page.update()
            return
        if val <= 0:
            field.error = "Enter a positive integer (> 0)."
            if self._page is not None:
                self._page.update()
            return
        field.error = None
        self.update_config_override("max_words", val)

    # --- Feature 24.4: Dual-Mode Local/Remote Runtime & Live Progress Notifications ---

    def set_runtime_mode(self, mode: str, endpoint: str = "http://localhost:8000") -> None:
        """Set active execution runtime mode and remote server endpoint.

        Args:
            mode: Runtime mode string, e.g. "LOCAL_ENGINE" or "REMOTE_SERVER".
            endpoint: Remote server HTTP/WebSocket endpoint URL.
        """
        self._runtime_mode = mode
        if endpoint:
            self._server_endpoint = endpoint
        self._update_ui()

    def get_runtime_mode(self) -> str:
        """Return currently active runtime execution mode."""
        return self._runtime_mode

    def get_server_endpoint(self) -> str:
        """Return active remote server endpoint URL."""
        return self._server_endpoint

    def _emit_ingestion_update(
        self,
        on_update: Callable[[int, str], None] | None,
        pct: int,
        stage: str,
    ) -> None:
        self._job_progress = pct
        self._stage_status_label = stage
        if on_update is not None:
            on_update(pct, stage)
        self._update_ui()

    def _notify_ingestion_progress(
        self,
        on_update: Callable[[int, str], None] | None,
        pct: int,
        stage: str,
    ) -> None:
        if on_update is None:
            return
        if self._page is not None and self.coordinator.is_page_loop_running(self._page):

            async def _notify_on_ui() -> None:
                on_update(self._job_progress, self._stage_status_label)

            self._page.run_task(_notify_on_ui)
            return
        on_update(pct, stage)

    def execute_ingestion_job_async(
        self,
        *,
        on_update: Callable[[int, str], None] | None = None,
    ) -> None:
        """Execute ingestion via PipelineCoordinator for real sources, or complete mocks."""
        has_real_sources = bool(self.workspace_state.extracted_documents) or any(
            item.get("selected", True) and not item.get("is_mock", False)
            for item in self.workspace_state.candidate_sources
        )

        if not has_real_sources:
            self._emit_ingestion_update(on_update, 100, "Ingestion complete")
            return

        if self.coordinator.is_page_loop_running(self._page):
            self._job_progress = 0
            self._stage_status_label = "Starting ingestion..."
            if on_update is not None:
                on_update(0, "Starting ingestion...")

        def _on_progress(pct: int, stage: str) -> None:
            self._job_progress = pct
            self._stage_status_label = stage
            self._notify_ingestion_progress(on_update, pct, stage)

        def _run_real() -> dict[str, Any]:
            if self._runtime_mode == "REMOTE_SERVER":
                return self.coordinator.run_remote_ingestion(
                    self.workspace_state,
                    self._server_endpoint,
                    progress_callback=_on_progress,
                )
            return self.coordinator.run_ingestion(
                self.workspace_state,
                target_gateway=self._target_gateway,
                progress_callback=_on_progress,
            )

        def _on_complete(_summary: dict[str, Any]) -> None:
            self._emit_ingestion_update(on_update, 100, "Ingestion complete")

        def _on_error(exc: BaseException) -> None:
            self._report_error(exc)
            report = self.workspace_state.last_error or FriendlyErrorTranslator.translate(exc)
            self._emit_ingestion_update(on_update, self._job_progress, f"Error: {report.title}")

        self.coordinator.run_background_task(
            _run_real,
            page=self._page,
            on_complete=_on_complete,
            on_error=_on_error,
            workspace_state=self.workspace_state,
        )

    def get_job_progress(self) -> int:
        """Return current job progress percentage (0-100)."""
        return self._job_progress

    def get_stage_status_label(self) -> str:
        """Return current ingestion stage status label."""
        return self._stage_status_label

    # --- UI Layout & Navigation Engine ---

    def _build_source_checklist_view(self) -> ft.Control:
        """Build the Flet UI control tree for the Source Checklist matrix view."""
        chip_controls: list[ft.Control] = []
        for cat in FILTER_CATEGORIES:
            is_selected = self._active_category_filter.lower() == cat.lower()
            chip_controls.append(
                ft.Chip(
                    label=ft.Text(f"[{cat}]" if is_selected else cat),
                    selected=is_selected,
                    on_select=lambda _e, category=cat: self.apply_category_filter(category),
                )
            )

        category_row = ft.Row(controls=chip_controls, scroll=ft.ScrollMode.AUTO)

        search_field = ft.TextField(
            label="Search sources...",
            value=self._search_query,
            on_change=lambda e: self.set_search_filter(e.control.value or ""),
            expand=True,
        )

        select_all_btn = ft.FilledButton(
            "Select All",
            icon=ft.Icons.CHECK_BOX,
            on_click=lambda _: self.select_all_candidates(),
        )
        deselect_all_btn = ft.OutlinedButton(
            "Deselect All",
            icon=ft.Icons.CHECK_BOX_OUTLINE_BLANK,
            on_click=lambda _: self.deselect_all_candidates(),
        )

        total = len(self._candidate_sources)
        selected_cnt = self.get_selected_candidate_count()
        counter_text = ft.Text(f"Selected: {selected_cnt} / {total}", weight=ft.FontWeight.BOLD)

        action_row = ft.Row(
            controls=[select_all_btn, deselect_all_btn, counter_text],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        visible_items = self.get_visible_candidate_sources()
        checklist_rows: list[ft.Control] = []

        if not visible_items:
            checklist_rows.append(ft.Text("No candidate sources found.", italic=True))
        else:
            for item in visible_items:
                cid = str(item.get("id"))
                title = str(item.get("title"))
                file_type = str(item.get("file_type")).upper()
                word_count = item.get("word_count", 0)
                is_checked = bool(item.get("selected", False))

                chk = ft.Checkbox(
                    label=f"{title} [{file_type}] (~{word_count} words)",
                    value=is_checked,
                    on_change=lambda _e, candidate_id=cid: self.toggle_candidate_selection(
                        candidate_id
                    ),
                )
                preview_btn = ft.IconButton(
                    icon=ft.Icons.PREVIEW,
                    tooltip="Preview Source Content",
                    on_click=lambda _e, source_item=item: self._show_preview_dialog(source_item),
                )
                item_row = ft.Row(
                    controls=[chk, preview_btn],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
                checklist_rows.append(item_row)

        list_container = ft.Column(controls=checklist_rows, scroll=ft.ScrollMode.AUTO, expand=True)

        return ft.Column(
            controls=[
                ft.Text("Candidate Source Discovery Checklist", size=20, weight=ft.FontWeight.BOLD),
                search_field,
                category_row,
                action_row,
                ft.Divider(),
                list_container,
            ],
            expand=True,
        )

    def _show_preview_dialog(self, item: dict[str, Any]) -> None:
        """Show content preview modal dialog for a source item via Flet 1.1.4 API."""
        if self._page is None:
            return

        title = str(item.get("title", "Source Preview"))
        preview_text = str(item.get("content_preview", "No preview content available."))

        dialog = ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Text(preview_text),
            actions=[
                ft.TextButton("Close", on_click=lambda _e: self._close_dialog(dialog)),
            ],
        )
        self._page.show_dialog(dialog)

    def _close_dialog(self, dialog: ft.AlertDialog | None = None) -> None:
        if self._page is not None:
            popped = self._page.pop_dialog()
            if popped is None and dialog is not None:
                dialog.open = False
                self._page.update()
        elif dialog is not None:
            dialog.open = False

    def _shutdown_session(self, _e: Any = None) -> None:  # noqa: ANN401
        """Shut down coordinator resources and close any active gateway instances."""
        self.coordinator.shutdown()
        seen_ids: set[int] = set()
        for gateway in (
            self._target_gateway,
            self._audio_gateway,
            self._audio_download_gateway,
        ):
            if gateway is None or id(gateway) in seen_ids:
                continue
            seen_ids.add(id(gateway))
            close_fn = getattr(gateway, "close", None)
            if callable(close_fn):
                with contextlib.suppress(Exception):
                    close_fn()

    def set_status_bar(self, message: str, *, progress: float | None = None) -> None:
        """Update the unified bottom status bar message and progress."""
        self._stage_status_label = message
        if progress is not None:
            self._job_progress = int(progress * 100) if progress <= 1.0 else min(100, int(progress))
        if hasattr(self, "_bottom_status_text") and self._bottom_status_text is not None:
            self._bottom_status_text.value = message
        if hasattr(self, "_bottom_progress_bar") and self._bottom_progress_bar is not None:
            self._bottom_progress_bar.value = progress
        if self._page is not None:
            self._page.update()

    def open_contextual_guide(self, _e: Any = None) -> None:  # noqa: ANN401
        """Open the contextual guide for the current view/section."""
        linker = HelpLinker()
        topic: HelpTopic | str = self._active_view

        if self._active_view == UseCaseDestination.SETTINGS_TOOLS.value:
            section = getattr(self, "_active_section", "setup")
            if section == "setup":
                topic = HelpTopic.SETUP_GATED_AUTH
            elif section == "activity":
                topic = HelpTopic.SYNC_ERRORS
            elif section == "diagnostics":
                topic = HelpTopic.PREFLIGHT_HEALTH
            else:
                topic = HelpTopic.SETTINGS_TOOLS
        elif self._active_view == UseCaseDestination.IMPORT_PROCESS_EXPORT.value:
            topic = HelpTopic.UC1_IMPORT_EXPORT
        elif self._active_view == UseCaseDestination.COMPACT_NOTEBOOK.value:
            topic = HelpTopic.UC2_COMPACT
        elif self._active_view == UseCaseDestination.MERGE_NOTEBOOKS.value:
            topic = HelpTopic.UC3_MERGE

        linker.open_help_in_browser(topic)

    def _build_unified_status_bar(self) -> ft.Container:
        is_mobile = self.form_factor == "MOBILE"
        self._bottom_status_text = ft.Text(
            self._stage_status_label,
            size=13,
            expand=True,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        self._bottom_progress_bar = ft.ProgressBar(value=0, width=70 if is_mobile else 150)

        guide_btn = ft.TextButton(
            "[? Guide]",
            on_click=self.open_contextual_guide,
        )
        notebook_text = ft.Text(
            sanitize_notebook_slug(self.workspace_state.active_notebook),
            size=13,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.PRIMARY,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )

        content = ft.Row(
            controls=[
                ft.Icon(ft.Icons.BOOK, size=16, color=ft.Colors.PRIMARY),
                notebook_text,
                ft.VerticalDivider(),
                self._bottom_status_text,
                self._bottom_progress_bar,
                guide_btn,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Container(
            content=content,
            padding=ft.Padding.symmetric(horizontal=10 if is_mobile else 16, vertical=8),
            bgcolor=ft.Colors.SURFACE_CONTAINER,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

    def _build_settings_menu(self) -> ft.PopupMenuButton:
        return ft.PopupMenuButton(
            icon=ft.Icons.SETTINGS,
            tooltip="Settings & Tools",
            items=[
                ft.PopupMenuItem(
                    content=ft.Row([ft.Icon(ft.Icons.TUNE), ft.Text("Setup & Preferences")]),
                    on_click=lambda _: self.navigate_to_view(
                        UseCaseDestination.SETTINGS_TOOLS.value, "setup"
                    ),
                ),
                ft.PopupMenuItem(
                    content=ft.Row(
                        [ft.Icon(ft.Icons.MONITOR_HEART), ft.Text("Activity Log & Metrics")]
                    ),
                    on_click=lambda _: self.navigate_to_view(
                        UseCaseDestination.SETTINGS_TOOLS.value, "activity"
                    ),
                ),
                ft.PopupMenuItem(
                    content=ft.Row(
                        [ft.Icon(ft.Icons.BUG_REPORT), ft.Text("Diagnostics & Bug Report")]
                    ),
                    on_click=lambda _: self.navigate_to_view(
                        UseCaseDestination.SETTINGS_TOOLS.value, "diagnostics"
                    ),
                ),
            ],
        )

    def refresh_profile_badge(self) -> None:
        """Update the sidebar profile badge text to reflect active AppConfig settings."""
        if hasattr(self, "_profile_title_text") and hasattr(self, "_profile_subtitle_text"):
            cfg = self.config_store.load()
            self._profile_title_text.value = cfg.profile_name or "Anonymous Local"
            self._profile_subtitle_text.value = cfg.default_export_target or "Local Export"
            if self._page is not None:
                self._page.update()

    _refresh_profile_badge = refresh_profile_badge

    def main(self, page: ft.Page) -> None:
        """Flet entrypoint method for building the application layout.

        Args:
            page: Flet Page instance.
        """
        self._page = page
        page.title = "NotebookBridge Universal"
        page.on_disconnect = self._shutdown_session

        self._status_bar_container = self._build_unified_status_bar()

        active_index = (
            self._views.index(self._active_view) if self._active_view in self._views else -1
        )

        if self.get_navigation_style() == NAVIGATION_STYLE_SIDE_DRAWER:
            rail_destinations = [
                ft.NavigationRailDestination(
                    label=name,
                    icon=VIEW_ICONS.get(name, ft.Icons.LABEL),
                )
                for name in self._views
            ]

            rail = ft.NavigationRail(
                selected_index=(
                    None
                    if self._active_view == UseCaseDestination.SETTINGS_TOOLS.value
                    else max(active_index, 0)
                ),
                destinations=rail_destinations,
                on_change=self._on_nav_bar_change,
                expand=True,
                group_alignment=-0.9,
            )
            self._desktop_rail = rail

            cfg = self.config_store.load()
            self._profile_title_text = ft.Text(
                cfg.profile_name or "Anonymous Local", weight=ft.FontWeight.BOLD, size=13
            )
            self._profile_subtitle_text = ft.Text(
                cfg.default_export_target or "Local Export",
                size=11,
                color=ft.Colors.ON_SURFACE_VARIANT,
            )

            profile_badge = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.ACCOUNT_CIRCLE),
                        ft.Column(
                            [self._profile_title_text, self._profile_subtitle_text], spacing=0
                        ),
                    ]
                ),
                padding=10,
                ink=True,
                tooltip="Open Setup & Profile Preferences",
                on_click=lambda _e: self.navigate_to_view(
                    UseCaseDestination.SETTINGS_TOOLS.value, "setup", force=True
                ),
            )

            sidebar = ft.Container(
                content=ft.Column(
                    [
                        rail,
                        ft.Divider(),
                        self._build_settings_menu(),
                        profile_badge,
                    ]
                ),
                width=220,
                bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            )

            self._workspace_area_container = ft.Container(
                content=self._build_active_view_content(),
                expand=True,
            )

            self._error_banner_container = ft.Container(visible=False)

            main_content = ft.Column(
                [
                    self._reauth_banner_container,
                    self._context_bar_container,
                    self._quick_ingest_container,
                    self._workspace_area_container,
                ],
                expand=True,
            )

            body = ft.Row([sidebar, ft.VerticalDivider(width=1), main_content], expand=True)
            page.add(
                ft.Column(
                    [self._error_banner_container, body, self._status_bar_container], expand=True
                )
            )

        else:
            bar_destinations = [
                ft.NavigationBarDestination(
                    label=name,
                    icon=VIEW_ICONS.get(name, ft.Icons.LABEL),
                )
                for name in self._views
            ]
            nav_bar = ft.NavigationBar(
                selected_index=max(active_index, 0),
                destinations=bar_destinations,
                on_change=self._on_nav_bar_change,
            )
            page.navigation_bar = nav_bar
            page.appbar = ft.AppBar(
                title=ft.Text("NotebookBridge"),
                actions=[self._build_settings_menu()],
            )

            self._workspace_area_container = ft.Container(
                content=self._build_active_view_content(),
                expand=True,
            )
            self._error_banner_container = ft.Container(visible=False)

            main_content = ft.Column(
                [
                    self._reauth_banner_container,
                    self._context_bar_container,
                    self._quick_ingest_container,
                    self._workspace_area_container,
                ],
                expand=True,
            )
            page.add(
                ft.Column(
                    [self._error_banner_container, main_content, self._status_bar_container],
                    expand=True,
                )
            )

        self._sync_reauth_banner()
        self._sync_error_banner()

    def _on_drawer_change(self, e: Any = None) -> None:  # noqa: ANN401
        index_str = getattr(e, "data", "0")
        try:
            index = int(index_str)
        except (ValueError, TypeError):
            index = 0
        if 0 <= index < len(self._views):
            self.navigate_to_view(self._views[index])
            if (
                self._page is not None
                and self.coordinator.is_page_loop_running(self._page)
                and self._page.drawer is not None
            ):
                self._page.run_task(self._page.close_drawer)

    def _on_nav_bar_change(self, e: Any = None) -> None:  # noqa: ANN401
        index_str = (
            getattr(e, "control", e).selected_index
            if hasattr(getattr(e, "control", e), "selected_index")
            else getattr(e, "data", "0")
        )
        try:
            index = int(index_str)
        except (ValueError, TypeError):
            index = 0
        if 0 <= index < len(self._views):
            self.navigate_to_view(self._views[index])

    def _build_active_view_content(self) -> ft.Control:
        if self._active_view == UseCaseDestination.IMPORT_PROCESS_EXPORT.value:
            return build_import_export_view(self)
        if self._active_view == UseCaseDestination.COMPACT_NOTEBOOK.value:
            return build_compact_notebook_view(self)
        if self._active_view == UseCaseDestination.MERGE_NOTEBOOKS.value:
            return build_merge_notebooks_view(self)
        if self._active_view == UseCaseDestination.SETTINGS_TOOLS.value:
            return build_settings_tools_view(self, getattr(self, "_active_section", "setup"))

        # Fallback for deprecated workspaces (until wave 3)
        if self._active_view in self._workspaces:
            workspace = self._workspaces[self._active_view]
            return workspace.build()

        return ft.Text(f"View {self._active_view} not implemented")

    def _clear_error_banner(self, _e: Any = None) -> None:  # noqa: ANN401
        self.workspace_state.last_error = None
        self._sync_error_banner()

    def _sync_error_banner(self) -> None:
        """Update the persistent global error banner without rebuilding _content_container."""
        self._sync_reauth_banner()
        if self._error_banner_container is not None:
            err = self.workspace_state.last_error
            if err is None:
                self._error_banner_container.visible = False
                self._error_banner_container.content = None
            else:
                self._error_banner_container.visible = True
                self._error_banner_container.bgcolor = ft.Colors.ERROR_CONTAINER
                self._error_banner_container.padding = ft.Padding.symmetric(
                    horizontal=16, vertical=10
                )
                self._error_banner_container.content = ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.ERROR_OUTLINE, color=ft.Colors.ERROR),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    err.title,
                                    weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.ON_ERROR_CONTAINER,
                                ),
                                ft.Text(
                                    f"{err.user_guidance} ({err.technical_summary})",
                                    color=ft.Colors.ON_ERROR_CONTAINER,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.TextButton(
                            "Clear Error",
                            icon=ft.Icons.CLEAR,
                            on_click=self._clear_error_banner,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
        if self._page is not None:
            self._page.update()

    def _update_ui(self) -> None:
        if self._page is not None:
            if self._workspace_area_container is not None:
                self._workspace_area_container.content = self._build_active_view_content()
            elif self._content_container is not None:
                self._content_container.content = self._build_active_view_content()
            self._sync_reauth_banner()
            self._sync_error_banner()

    def run(self) -> None:
        """Launch the Flet application UI."""
        run_universal_app(desktop=self.form_factor == "DESKTOP")


def build_web_session_entrypoint(
    form_factor: str = "DESKTOP",
) -> Callable[[ft.Page], None]:
    """Build an isolated per-session Flet entrypoint callable for web deployments.

    Each connecting web client page gets its own independent NotebookBridgeUniversalApp
    instance, isolated GuiWorkspaceState, and dedicated PipelineCoordinator lifecycle.

    Args:
        form_factor: Screen form factor, either "DESKTOP" or "MOBILE".

    Returns:
        Callable accepting a Flet Page instance for session initialization.
    """

    def _session_main(page: ft.Page) -> None:
        session_app = NotebookBridgeUniversalApp(form_factor=form_factor)
        setattr(page, "_session_app", session_app)  # noqa: B010
        session_app.main(page)

    return _session_main


def should_fallback_to_web_gui(
    env: Mapping[str, str] | None = None,
    platform_name: str | None = None,
    force_desktop: bool = False,  # noqa: FBT001, FBT002
) -> bool:
    """Determine if GUI should automatically fall back to web mode on WSL or headless displays."""
    if force_desktop:
        return False
    if env is None:
        env = os.environ
    if platform_name is None:
        platform_name = sys.platform
    if not platform_name.startswith("linux"):
        return False

    is_wsl = bool(env.get("WSL_DISTRO_NAME") or env.get("WSL_INTEROP"))
    display = env.get("DISPLAY")
    wayland = env.get("WAYLAND_DISPLAY")

    if is_wsl and not display:
        return True
    return not (display or wayland)


def _schedule_desktop_smoke_shutdown(page: ft.Page, timeout: float) -> None:
    """Schedule a daemon timer to close the desktop window during smoke probes."""

    def _close_window() -> None:
        try:
            window = getattr(page, "window", None)
            if window is not None:
                destroy_fn = getattr(window, "destroy", None)
                close_fn = getattr(window, "close", None)
                if callable(destroy_fn):
                    page.run_task(destroy_fn)
                elif callable(close_fn):
                    page.run_task(close_fn)
        except Exception as err:  # noqa: BLE001
            logger.warning("Error closing page window in desktop smoke check: %s", err)
        finally:
            with contextlib.suppress(Exception):
                page.on_disconnect = None

    timer = threading.Timer(timeout, _close_window)
    timer.daemon = True
    timer.start()


def run_universal_app(  # noqa: PLR0913
    desktop: bool = True,  # noqa: FBT001, FBT002
    *,
    web: bool = False,
    host: str = "127.0.0.1",
    port: int = 8550,
    open_browser: bool = True,
    force_desktop: bool = False,
    desktop_smoke_timeout: float | None = None,
) -> None:
    """Dispatch and launch the NotebookBridge universal application.

    Args:
        desktop: True for desktop form factor ("DESKTOP"), False for mobile ("MOBILE").
        web: When True, serve the Flet app over HTTP/WebSocket instead of native window.
        host: Host address to bind in web mode.
        port: TCP port to bind in web mode.
        open_browser: When web=True, open the user's browser automatically if True.
        force_desktop: When True, suppress automatic headless/WSL web fallback.
        desktop_smoke_timeout: When set in native desktop mode, closes the window after
            the specified seconds for CI smoke verification.
    """
    if not web and should_fallback_to_web_gui(force_desktop=force_desktop):
        web = True
        logger.info(
            "Headless display or WSL environment detected; falling back to web browser GUI mode."
        )
    elif not web and not force_desktop and importlib.util.find_spec("flet_desktop") is None:
        web = True
        logger.info("flet_desktop package not installed; falling back to web browser GUI mode.")

    form_factor = "DESKTOP" if desktop else "MOBILE"
    app: NotebookBridgeUniversalApp | None = None
    try:
        if web:
            view = ft.AppView.WEB_BROWSER if open_browser else ft.AppView.FLET_APP_WEB
            logger.info(
                "Launching NotebookBridge Universal App "
                "(form_factor=%s, view=%s, host=%s, port=%s)...",
                form_factor,
                view.value,
                host,
                port,
            )
            entrypoint = build_web_session_entrypoint(form_factor)
            if not open_browser:
                prev_force_web = os.environ.get("FLET_FORCE_WEB_SERVER")
                os.environ["FLET_FORCE_WEB_SERVER"] = "1"
                try:
                    ft_app.run(entrypoint, host=host, port=port, view=view, no_cdn=True)
                finally:
                    if prev_force_web is None:
                        os.environ.pop("FLET_FORCE_WEB_SERVER", None)
                    else:
                        os.environ["FLET_FORCE_WEB_SERVER"] = prev_force_web
                return

            ft_app.run(entrypoint, host=host, port=port, view=view, no_cdn=True)
            return

        logger.info("Launching NotebookBridge Universal App (form_factor=%s)...", form_factor)
        app = NotebookBridgeUniversalApp(form_factor=form_factor)

        if desktop_smoke_timeout is not None and desktop_smoke_timeout > 0:

            def entrypoint_main(page: ft.Page) -> None:
                if app is not None:
                    app.main(page)
                _schedule_desktop_smoke_shutdown(page, desktop_smoke_timeout)

            ft_app.run(entrypoint_main, view=ft.AppView.FLET_APP)
        else:
            ft_app.run(app.main, view=ft.AppView.FLET_APP)
    finally:
        if app is not None:
            app._shutdown_session()  # noqa: SLF001
