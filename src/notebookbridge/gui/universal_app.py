"""Flet universal cross-platform application and adaptive 6-workspace shell."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import logging
import math
import os
import shutil
import subprocess  # nosec B404
import sys
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import flet as ft
import flet.app as ft_app

from notebookbridge import __version__

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from notebookbridge.adapters.ocr_engine import OCREngineAdapter
    from notebookbridge.extractors.parsers import CompositeDocumentParser

from notebookbridge.domain.exceptions import (
    LegacyDocumentFormatError,
    StateError,
    UnsupportedFormatError,
    ValidationError,
)
from notebookbridge.domain.models import (
    ContextMetadata,
    SourceDocument,
    SourceLibraryEntry,
)
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.constants import IMAGE_EXTENSIONS
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import (
    FriendlyErrorTranslator,
    GuiWorkspaceState,
    UseCaseDestination,
)
from notebookbridge.gui.theme import (
    build_dark_theme,
    build_light_theme,
    get_semantic_palette,
    resolve_flet_theme_mode,
    resolve_is_dark,
)
from notebookbridge.services.update_checker import (
    DailyUpdateChecker,
    HttpResponse,
    UpdateCheckResult,
)
from notebookbridge.utils.cloud_placeholders import (
    SkippedFileEntry,
    format_skip_reason,
    is_cloud_only_placeholder,
)
from notebookbridge.utils.diagnostics import sanitize_pii

logger = logging.getLogger(__name__)


PRIMARY_USE_CASE_DESTINATIONS: Final[list[str]] = [
    UseCaseDestination.ADD_SYNC_SOURCES.value,
    UseCaseDestination.SOURCE_LIBRARY.value,
    UseCaseDestination.COMPACT_NOTEBOOK.value,
    UseCaseDestination.MERGE_NOTEBOOKS.value,
    UseCaseDestination.SETTINGS_TOOLS.value,
]

VIEW_NAMES: Final[list[str]] = PRIMARY_USE_CASE_DESTINATIONS

VIEW_ICONS: Final[dict[str, ft.IconData]] = {
    UseCaseDestination.ADD_SYNC_SOURCES.value: ft.Icons.UPLOAD_FILE,
    UseCaseDestination.SOURCE_LIBRARY.value: ft.Icons.LIBRARY_BOOKS,
    UseCaseDestination.COMPACT_NOTEBOOK.value: ft.Icons.COMPRESS,
    UseCaseDestination.MERGE_NOTEBOOKS.value: ft.Icons.MERGE_TYPE,
    UseCaseDestination.SETTINGS_TOOLS.value: ft.Icons.SETTINGS,
}

NAVIGATION_STYLE_SIDE_DRAWER: Final[str] = "SIDE_DRAWER"
NAVIGATION_STYLE_BOTTOM_NAV_BAR: Final[str] = "BOTTOM_NAV_BAR"

FILTER_CATEGORIES: Final[list[str]] = ["All", "Web", "PDF", "Media", "Email"]
MAX_INSPECT_FILE_SIZE: Final[int] = 1_000_000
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


class _UrllibUpdateHttpClient:
    """Minimal HTTPS-only HTTP client for DailyUpdateChecker."""

    def get(self, url: str) -> HttpResponse:
        if not url.startswith("https://"):
            msg = f"Unsupported update URL scheme: {url}"
            raise ValueError(msg)
        req = urllib.request.Request(  # noqa: S310
            url,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "NotebookBridge"},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
                return HttpResponse(status_code=int(resp.status), body=resp.read())
        except urllib.error.HTTPError as exc:
            return HttpResponse(status_code=int(exc.code), body=exc.read())


class NotebookBridgeUniversalApp:
    """Adaptive cross-platform Flet UI application for NotebookBridge."""

    def __init__(  # noqa: PLR0913, PLR0915
        self,
        form_factor: str = "DESKTOP",
        headless: bool = False,  # noqa: FBT001, FBT002
        *,
        audio_gateway: Any = _UNSET,  # noqa: ANN401
        audio_download_gateway: Any = _UNSET,  # noqa: ANN401
        target_gateway: Any = _UNSET,  # noqa: ANN401
        imap_factory: Any = None,  # noqa: ANN401
        config_store: AppConfigStore | None = None,
        update_checker: DailyUpdateChecker | None = None,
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

        self.config_store: AppConfigStore = config_store or AppConfigStore()

        from notebookbridge.services.auth_sessions import AuthSessionManager

        self.auth_manager: Any = AuthSessionManager(config_store=self.config_store)

        default_gateway: Any = None
        if any(gw is _UNSET for gw in (target_gateway, audio_gateway, audio_download_gateway)):
            from notebookbridge.adapters.playwright_gateway import (
                PlaywrightNotebookLMGateway,
            )

            default_user_data_dir = os.getenv("NOTEBOOKLM_USER_DATA_DIR") or str(
                self.auth_manager.get_profile_dir("notebooklm")
            )
            default_gateway = PlaywrightNotebookLMGateway(user_data_dir=default_user_data_dir)

        self._audio_gateway: Any = default_gateway if audio_gateway is _UNSET else audio_gateway
        self._audio_download_gateway: Any = (
            default_gateway if audio_download_gateway is _UNSET else audio_download_gateway
        )
        self._target_gateway: Any = default_gateway if target_gateway is _UNSET else target_gateway
        self._imap_factory: Any = imap_factory
        self._update_checker: DailyUpdateChecker | None = update_checker
        self._available_update: UpdateCheckResult | None = None
        self._update_check_started: bool = False
        self._update_banner_button: ft.TextButton | None = None

        self._views: list[str] = list(VIEW_NAMES)
        if not self.config_store.are_configured_paths_writable():
            self._active_view = UseCaseDestination.SETTINGS_TOOLS.value
            self._active_section = "setup"
        else:
            self._active_view = UseCaseDestination.ADD_SYNC_SOURCES.value
            self._active_section = None
        self._cached_views: dict[str, Any] = {}
        self._help_linker: HelpLinker = HelpLinker()

        self._page: ft.Page | None = None
        self._error_banner_container: ft.Container | None = None
        self._content_container: ft.Container | None = None
        self._workspace_area_container: ft.Container | None = None
        self._status_bar_container: ft.Container | None = None
        self._last_error_exc: BaseException | None = None
        self._error_details_expanded: bool = False

        # Persistent 1-Click Re-Auth banner
        self._reauth_banner_container: ft.Container = ft.Container(visible=False)

        # Source discovery & checklist filter state (Feature 24.2)
        self._active_category_filter: str = "All"
        self._search_query: str = ""

        # Configuration overrides state (Feature 24.3)
        self._config_defaults: dict[str, Any] = {
            **DEFAULT_CONFIG_SETTINGS,
            "state_dir": str(self.workspace_state.state_dir),
        }
        self._config_overrides: dict[str, Any] = {}

        # Dual-mode runtime & progress monitoring state (Feature 24.4)
        self._runtime_mode: str = "LOCAL_ENGINE"
        self._server_endpoint: str = "http://localhost:8000"
        self._job_progress: int = 0
        self._stage_status_label: str = "Idle"

        self._desktop_rail: ft.NavigationRail | None = None
        self._file_picker: ft.FilePicker | None = None
        self._picker_in_flight: bool = False
        self._closing_dialogs: set[int] = set()
        self._dialog_stack: list[ft.AlertDialog] = []
        self._dialog_dismiss_handlers: dict[int, tuple[Any, Any]] = {}
        self._skipped_placeholders: list[Path] = []
        self._skipped_reasons: list[SkippedFileEntry] = []
        self._document_parser: CompositeDocumentParser | None = None
        self._clipboard_service: ft.Clipboard | None = None
        self._url_launcher: ft.UrlLauncher | None = None

    @property
    def _open_dialogs(self) -> list[int]:
        """Return ordered dialog IDs for compatibility with existing test assertions."""
        return [id(d) for d in self._dialog_stack]

    def _load_config_resilient(self) -> AppConfig:
        """Load AppConfig with safe default fallback and schema_version coercion."""
        try:
            cfg = self.config_store.load()
        except (StateError, ValueError, TypeError, OSError) as exc:
            logger.warning("Failed to load AppConfig; falling back to defaults: %s", exc)
            self._report_error(
                StateError(
                    f"Configuration file could not be read and defaults were restored: {exc}"
                )
            )
            return AppConfig()
        raw_version = getattr(cfg, "schema_version", 2)
        if not isinstance(raw_version, int) or isinstance(raw_version, bool) or raw_version < 1:
            cfg = replace(cfg, schema_version=2)
        return cfg

    def set_active_notebook(
        self,
        notebook_name: str,
        *,
        _sync_field: bool = True,
    ) -> None:
        """Update active notebook across workspace state."""
        resolved = notebook_name if not _sync_field else (notebook_name or "").strip()
        self.workspace_state.active_notebook = resolved

        if _sync_field and self._page is not None:
            self._page.update()

    def _report_error(self, exc: BaseException) -> None:
        """Translate and record error, setting auth_required if unauthenticated session detected."""
        from notebookbridge.gui.error_classification import is_recoverable_auth_error

        if is_recoverable_auth_error(exc):
            self.workspace_state.auth_required = True
        self._last_error_exc = exc
        self._error_details_expanded = False
        report = FriendlyErrorTranslator.translate(exc)
        self.workspace_state.last_error = report
        self._sync_error_banner()

    def _sync_reauth_banner(self, *, update_page: bool = True) -> None:
        """Update the persistent 1-Click Re-Auth banner."""
        if getattr(self, "_reauth_banner_container", None) is not None:
            if not self.workspace_state.auth_required:
                self._reauth_banner_container.visible = False
                self._reauth_banner_container.content = None
            else:
                palette = get_semantic_palette(resolve_is_dark(self._page))
                self._reauth_banner_container.visible = True
                self._reauth_banner_container.bgcolor = palette.warning_bg
                self._reauth_banner_container.border = ft.Border.all(1, palette.warning)
                self._reauth_banner_container.padding = ft.Padding.symmetric(
                    horizontal=16, vertical=10
                )
                self._reauth_banner_container.content = ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.LOCK_RESET, color=palette.warning),
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "NotebookLM Session Authentication Required",
                                    weight=ft.FontWeight.BOLD,
                                    color=palette.warning,
                                ),
                                ft.Text(
                                    "Your target session is unauthenticated. "
                                    "Click 1-Click Re-Auth to reconnect.",
                                    color=palette.warning,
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
        if update_page and self._page is not None:
            self._page.update()

    @staticmethod
    def _is_incomplete_auth_error(exc: BaseException) -> bool:
        """Return True for expected incomplete/cancelled/redirected sign-in ValidationErrors."""
        if not isinstance(exc, ValidationError):
            return False
        msg = str(exc).lower()
        return any(
            marker in msg
            for marker in (
                "not authenticated",
                "redirected to sign-in",
                "cancelled",
                "browser window was closed",
                "timed out",
            )
        )

    def _on_reauth_click(self, _e: Any = None) -> None:  # noqa: ANN401
        """Execute 1-Click Re-Auth via target gateway in background task."""

        def _auth_task() -> bool:
            gw = self._target_gateway
            if gw is not None and hasattr(gw, "authenticate"):
                timeout = getattr(self.workspace_state, "auth_timeout_seconds", 300) * 1000
                auth_headless = bool(getattr(self.workspace_state, "auth_headless", False))
                try:
                    return bool(gw.authenticate(timeout_ms=timeout, headless=auth_headless))
                except TypeError:
                    try:
                        return bool(gw.authenticate(timeout_ms=timeout))
                    except TypeError:
                        return bool(gw.authenticate())
            return False

        def _on_auth_complete(success: bool) -> None:  # noqa: FBT001
            if success:
                self.workspace_state.auth_required = False
                self.workspace_state.last_error = None
                self._last_error_exc = None
                self._error_details_expanded = False
            else:
                self.workspace_state.auth_required = True
                self.set_status_bar(
                    "Sign-in was not completed. Please finish Google sign-in before closing "
                    "the browser window, then click 1-Click Re-Auth.",
                    severity="warning",
                )
            self._sync_error_banner()

        def _on_auth_error(exc: BaseException) -> None:
            self.workspace_state.auth_required = True
            if self._is_incomplete_auth_error(exc):
                self.workspace_state.last_error = None
                self._last_error_exc = None
                self._error_details_expanded = False
                self.set_status_bar(
                    "Sign-in was not completed. Please finish Google sign-in before closing "
                    "the browser window, then click 1-Click Re-Auth.",
                    severity="warning",
                )
                self._sync_error_banner()
                return
            self._report_error(exc)

        self.coordinator.run_background_task(
            _auth_task,
            page=self._page,
            on_complete=_on_auth_complete,
            on_error=_on_auth_error,
            workspace_state=self.workspace_state,
        )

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
        return self.workspace_state.register_watchlist_entry(
            target_uri,
            interval_seconds=interval_seconds,
            title=title,
            entry_id=entry_id,
            source_kind=source_kind,
        )

    def refresh_change_summaries(self) -> list[dict[str, Any]]:
        """Refresh What's New change summaries on the universal app."""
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
        legacy_map = {
            "Setup & Presets": (UseCaseDestination.SETTINGS_TOOLS.value, section or "setup"),
            "Sources & Discovery": (UseCaseDestination.ADD_SYNC_SOURCES.value, None),
            "Process & Targets": (UseCaseDestination.ADD_SYNC_SOURCES.value, None),
            "Monitor & Extract": (UseCaseDestination.SETTINGS_TOOLS.value, section or "activity"),
            "State, Settings & Diagnostics": (
                UseCaseDestination.SETTINGS_TOOLS.value,
                section or "diagnostics",
            ),
            "Update Notebook": (UseCaseDestination.ADD_SYNC_SOURCES.value, None),
            "Import, Process & Export": (UseCaseDestination.ADD_SYNC_SOURCES.value, None),
            "Source Checklist": (UseCaseDestination.ADD_SYNC_SOURCES.value, None),
            "Progress Monitor": (UseCaseDestination.SETTINGS_TOOLS.value, "activity"),
            "Notebook Extractor": (UseCaseDestination.SETTINGS_TOOLS.value, "activity"),
            "State Inspector": (UseCaseDestination.SETTINGS_TOOLS.value, "diagnostics"),
            "Settings & Overrides": (UseCaseDestination.SETTINGS_TOOLS.value, "setup"),
            "Diagnostics": (UseCaseDestination.SETTINGS_TOOLS.value, "diagnostics"),
        }
        if view_name in legacy_map:
            return legacy_map[view_name]

        return view_name, section

    def navigate_to_view(
        self,
        view_name: str,
        section: str | None = None,
        *,
        force: bool = False,
    ) -> None:
        """Navigate to the specified destination workspace.

        Args:
            view_name: Target canonical workspace title or legacy view alias.
            section: Optional section within the view (e.g. for Settings & Tools).
            force: Compatibility argument for legacy calls.
        """
        _ = force
        if view_name in ("Audio Studio", "notebookbridge.gui.workspaces.audio_studio"):
            msg = "Audio Studio is no longer available in the GUI."
            raise ValueError(msg)

        resolved_view, resolved_section = self._resolve_legacy_view_target(view_name, section)

        if resolved_view not in self._views:
            msg = f"Unknown view name '{view_name}'. Available: {self._views}"
            raise ValueError(msg)

        self._active_view = resolved_view
        self._active_section = resolved_section

        active_idx = self._views.index(resolved_view)
        if self._page is not None:
            if self._desktop_rail is not None:
                self._desktop_rail.selected_index = active_idx
            if hasattr(self._page, "navigation_bar") and self._page.navigation_bar is not None:
                self._page.navigation_bar.selected_index = active_idx

        if (
            resolved_view == UseCaseDestination.SETTINGS_TOOLS.value
            and self._active_section is not None
        ):
            ctrl = self._get_or_create_view_controller(resolved_view)
            if hasattr(ctrl, "select_section"):
                ctrl.select_section(self._active_section)

        self._update_ui()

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
        if ext in IMAGE_EXTENSIONS:
            return "ocr"
        return _EXTENSION_TYPE_MAP.get(ext, "doc")

    @staticmethod
    def _parse_local_source_file(
        file_path: Path,
        parser: CompositeDocumentParser,
        ocr_adapter: OCREngineAdapter,
    ) -> SourceDocument:
        from notebookbridge.utils.metadata import extract_file_metadata

        ext = file_path.suffix.lower()
        file_meta = extract_file_metadata(file_path)
        if ext in IMAGE_EXTENSIONS:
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
            ocr_applied=parsed_doc.metadata.ocr_applied,
            transcription_tier=parsed_doc.metadata.transcription_tier,
            jit_fallback_notice=parsed_doc.metadata.jit_fallback_notice,
        )
        for attr in (
            "char_count",
            "page_count",
            "chars_per_page",
            "low_yield_warning",
            "low_yield_pdf",
            "extraction_quality",
            "fidelity_warnings",
            "raw_pdf_passthrough",
        ):
            if hasattr(parsed_doc.metadata, attr):
                object.__setattr__(merged_meta, attr, getattr(parsed_doc.metadata, attr))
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

    def _get_document_parser(self) -> CompositeDocumentParser:
        """Return a cached CompositeDocumentParser instance reused across scans (TD-024)."""
        if self._document_parser is None:
            from notebookbridge.extractors.parsers import CompositeDocumentParser

            self._document_parser = CompositeDocumentParser()
        return self._document_parser

    @staticmethod
    def _collect_local_files(root: Path, max_depth: int) -> list[Path]:
        """Collect files under root up to max_depth levels without following symlinks."""
        if root.is_file():
            return [root]
        if max_depth < 1:
            return []
        collected: list[Path] = []
        stack: list[tuple[Path, int]] = [(root, 1)]
        while stack:
            current_dir, depth = stack.pop()
            try:
                entries = sorted(current_dir.iterdir(), key=lambda p: p.name)
            except OSError as exc:
                logger.warning("Skipping unreadable directory %s: %s", current_dir, exc)
                continue
            for entry in entries:
                if entry.is_symlink():
                    continue
                if entry.name == "__MACOSX" or entry.name.startswith("._"):
                    continue
                if entry.is_file():
                    collected.append(entry)
                elif entry.is_dir() and depth < max_depth:
                    stack.append((entry, depth + 1))
        collected.sort(key=lambda p: p.relative_to(root).as_posix())
        return collected

    def load_candidate_sources_from_path_async(
        self,
        source_path: str,
        *,
        update_ui: bool = True,
        max_depth: int = 1,
    ) -> None:
        """Scan candidate sources asynchronously without blocking the UI thread."""

        def _scan_task() -> None:
            self.load_candidate_sources_from_path(source_path, update_ui=False, max_depth=max_depth)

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
            self.load_candidate_sources_from_path(
                source_path, update_ui=update_ui, max_depth=max_depth
            )

    @staticmethod
    def _is_legacy_doc_error(exc: BaseException, parser_error_cls: type[BaseException]) -> bool:
        if isinstance(exc, LegacyDocumentFormatError):
            return True
        exc_msg = str(exc).lower()
        return isinstance(exc, parser_error_cls) and (
            ("legacy" in exc_msg and ".doc" in exc_msg) or "ole2" in exc_msg
        )

    @classmethod
    def _build_local_candidate_entry(
        cls, file_path: Path, enriched_doc: SourceDocument
    ) -> dict[str, Any]:
        ext = file_path.suffix.lower()
        meta = enriched_doc.metadata
        page_count = int(getattr(meta, "page_count", 0) or 0)
        low_yield_pdf = bool(
            getattr(meta, "low_yield_pdf", False) or getattr(meta, "low_yield_warning", False)
        )
        raw_warnings = getattr(meta, "fidelity_warnings", ()) or ()
        if isinstance(raw_warnings, list | tuple):
            fidelity_warnings = [str(w).strip() for w in raw_warnings if str(w).strip()]
        elif str(raw_warnings).strip():
            fidelity_warnings = [str(raw_warnings).strip()]
        else:
            fidelity_warnings = []
        preview = " ".join(enriched_doc.content.split())[:280]
        entry: dict[str, Any] = {
            "id": enriched_doc.id,
            "title": file_path.name if ext in IMAGE_EXTENSIONS else enriched_doc.title,
            "file_type": cls._classify_file_type(ext),
            "word_count": enriched_doc.word_count,
            "selected": True,
            "is_mock": False,
            "path_or_url": str(file_path),
            "content": enriched_doc.content,
            "content_preview": preview or f"Parsed content for {file_path.name}",
            "low_yield_pdf": low_yield_pdf,
            "fidelity_warnings": fidelity_warnings,
        }
        if page_count > 0:
            entry["page_count"] = page_count
        return entry

    def _record_skipped(
        self,
        file_path: Path,
        category: str,
        *,
        detail: str = "",
        retryable_placeholder: bool = False,
    ) -> None:
        self._skipped_placeholders.append(file_path)
        self._skipped_reasons.append(
            SkippedFileEntry(
                path=file_path,
                category=category,
                reason=format_skip_reason(file_path, category, detail=detail),
                retryable_placeholder=retryable_placeholder,
            )
        )

    def _handle_local_parse_error(
        self,
        file_path: Path,
        exc: BaseException,
        parser_error_cls: type[BaseException],
        ocr_unavailable_cls: type[BaseException],
    ) -> None:
        if isinstance(exc, UnsupportedFormatError) or self._is_legacy_doc_error(
            exc, parser_error_cls
        ):
            logger.warning("Skipping unsupported source %s: %s", file_path, exc)
            self._record_skipped(file_path, "unsupported_extension")
            return
        if isinstance(exc, ocr_unavailable_cls):
            logger.warning("Skipping image source %s (OCR unavailable): %s", file_path, exc)
            self._record_skipped(file_path, "ocr_unavailable")
            return
        logger.warning("Skipping unreadable source %s: %s", file_path, exc)
        self._record_skipped(file_path, "unreadable", detail=str(exc))
        self._report_error(exc)

    def load_candidate_sources_from_path(
        self,
        source_path: str,
        *,
        update_ui: bool = True,
        max_depth: int = 1,
    ) -> None:
        """Scan candidate sources from a local directory or file using cached parsers.

        Args:
            source_path: Target directory or file path string.
            update_ui: Whether to refresh the mounted Flet UI upon completion.
            max_depth: Maximum directory recursion depth (1 = immediate children only).
        """
        self._skipped_placeholders = []
        self._skipped_reasons = []
        path = Path(source_path).expanduser()
        if not path.exists():
            self._report_error(ValidationError(f"Source path does not exist: {source_path}"))
            if update_ui:
                self._update_ui()
            return

        files = self._collect_local_files(path, max_depth=max_depth)
        if not files:
            if update_ui:
                self._update_ui()
            return

        from notebookbridge.adapters.ocr_engine import (
            OCREngineAdapter,
            OCREngineUnavailableError,
            OCRError,
        )
        from notebookbridge.extractors.parsers import ParserError

        parser = self._get_document_parser()
        ocr_adapter = getattr(self, "_ocr_adapter", None) or OCREngineAdapter()

        found_sources: list[dict[str, Any]] = []
        for file_path in files:
            if is_cloud_only_placeholder(file_path):
                self._record_skipped(
                    file_path,
                    "cloud_placeholder",
                    retryable_placeholder=True,
                )
                continue
            try:
                enriched_doc = self._parse_local_source_file(file_path, parser, ocr_adapter)
            except (ParserError, OCRError, OSError, ValidationError) as exc:
                self._handle_local_parse_error(
                    file_path,
                    exc,
                    ParserError,
                    OCREngineUnavailableError,
                )
                continue

            self._upsert_extracted_document(enriched_doc)
            found_sources.append(self._build_local_candidate_entry(file_path, enriched_doc))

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
            if value is None:
                return
            raw_dir = str(value).strip()
            if not raw_dir:
                return
            self.workspace_state.sync_state_dir(raw_dir)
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

        category_row = ft.Row(controls=chip_controls, scroll=ft.ScrollMode.ALWAYS)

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

        list_container = ft.Column(
            controls=checklist_rows,
            scroll=ft.ScrollMode.ALWAYS,
            expand=True,
        )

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

    def _is_dialog_open(self, dlg: ft.AlertDialog) -> bool:
        return any(existing is dlg for existing in self._dialog_stack)

    @staticmethod
    def _present_dialog_on_page(
        pg: ft.Page | None,
        dlg: ft.AlertDialog,
        chained_on_dismiss: Callable[[Any], None],
    ) -> None:
        if pg is None:
            dlg.open = True
            return
        if hasattr(pg, "show_dialog") and callable(pg.show_dialog):
            try:
                pg.show_dialog(dlg)
            except Exception:  # noqa: BLE001
                dlg.on_dismiss = chained_on_dismiss
                dlg.open = True
                with contextlib.suppress(Exception):
                    pg.update()
            return
        dlg.open = True
        pg.update()

    def open_dialog(
        self,
        dlg: ft.AlertDialog,
        *,
        modal: bool = False,
        on_dismiss: Callable[[Any], None] | None = None,
    ) -> None:
        """Open a Flet AlertDialog centrally via page.show_dialog with chained on_dismiss."""
        dlg.modal = modal
        raw_on_dismiss = getattr(dlg, "on_dismiss", None)
        if getattr(raw_on_dismiss, "_nb_chained", False):
            existing_on_dismiss = getattr(dlg, "_nb_orig_on_dismiss", None)
        else:
            existing_on_dismiss = raw_on_dismiss
            setattr(dlg, "_nb_orig_on_dismiss", existing_on_dismiss)  # noqa: B010
        dlg_id = id(dlg)
        if not self._is_dialog_open(dlg):
            self._dialog_stack.append(dlg)
        self._dialog_dismiss_handlers[dlg_id] = (existing_on_dismiss, on_dismiss)

        def _chained_on_dismiss(e: Any = None) -> None:  # noqa: ANN401
            if dlg_id in self._closing_dialogs or not self._is_dialog_open(dlg):
                return
            handlers = self._dialog_dismiss_handlers.get(dlg_id)
            self.close_dialog(dlg, _from_dismiss=True)
            if handlers is not None:
                existing_cb, user_cb = handlers
                if callable(existing_cb) and existing_cb is not _chained_on_dismiss:
                    existing_cb(e)
                if callable(user_cb) and user_cb is not existing_cb:
                    user_cb(e)

        setattr(_chained_on_dismiss, "_nb_chained", True)  # noqa: B010
        dlg.on_dismiss = _chained_on_dismiss
        self._present_dialog_on_page(self._page, dlg, _chained_on_dismiss)

    def _invoke_dialog_dismiss_handlers(self, dlg_id: int, *, invoke: bool) -> None:
        handlers = self._dialog_dismiss_handlers.pop(dlg_id, None)
        if not invoke or handlers is None:
            return
        existing_cb, user_cb = handlers
        if callable(existing_cb):
            existing_cb(None)
        if callable(user_cb) and user_cb is not existing_cb:
            user_cb(None)

    def close_dialog(
        self,
        dlg: ft.AlertDialog | None = None,
        *,
        _from_dismiss: bool = False,
    ) -> None:
        """Close a Flet AlertDialog centrally while preserving order of stacked dialogs."""
        if dlg is None:
            if self._dialog_stack:
                self.close_dialog(self._dialog_stack[-1], _from_dismiss=_from_dismiss)
                return
            if self._page is not None and hasattr(self._page, "pop_dialog"):
                with contextlib.suppress(Exception):
                    self._page.pop_dialog()
            return
        dlg_id = id(dlg)
        if dlg_id in self._closing_dialogs or not self._is_dialog_open(dlg):
            return
        self._closing_dialogs.add(dlg_id)
        is_top = self._dialog_stack[-1] is dlg
        self._dialog_stack = [existing for existing in self._dialog_stack if existing is not dlg]
        try:
            dlg.open = False
            pg = self._page
            if pg is not None:
                if is_top and hasattr(pg, "pop_dialog") and callable(pg.pop_dialog):
                    with contextlib.suppress(Exception):
                        pg.pop_dialog()
                overlay = getattr(pg, "overlay", None)
                if isinstance(overlay, list) and dlg in overlay:
                    with contextlib.suppress(ValueError):
                        overlay.remove(dlg)
                with contextlib.suppress(Exception):
                    pg.update()
            self._invoke_dialog_dismiss_handlers(dlg_id, invoke=not _from_dismiss)
        finally:
            self._closing_dialogs.discard(dlg_id)

    def _show_preview_dialog(self, item: dict[str, Any]) -> None:
        """Show full scrollable content preview modal dialog for a source item."""
        if self._page is None:
            return

        title = str(item.get("title", "Source Preview"))
        preview_text = str(
            item.get("content") or item.get("content_preview") or "No preview content available."
        )

        dialog = ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Container(
                width=None if self.form_factor == "MOBILE" else 760,
                height=420,
                content=ft.Column(
                    controls=[ft.Text(preview_text, size=13, selectable=True)],
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
            ),
            actions=[
                ft.TextButton("Close", on_click=lambda _e: self.close_dialog(dialog)),
            ],
        )
        self.open_dialog(dialog)

    def _close_dialog(self, dialog: ft.AlertDialog | None = None) -> None:
        self.close_dialog(dialog)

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

    def _apply_status_bar_severity(self, severity: str) -> None:
        """Apply semantic color, icon, and surface tint for the bottom status bar."""
        palette = get_semantic_palette(resolve_is_dark(self._page))
        sev = severity.lower().strip()
        styles = {
            "error": (palette.error, ft.FontWeight.W_600, ft.Icons.ERROR_OUTLINE, palette.error_bg),
            "warning": (
                palette.warning,
                ft.FontWeight.W_600,
                ft.Icons.WARNING_AMBER_ROUNDED,
                palette.warning_bg,
            ),
            "success": (
                palette.success,
                ft.FontWeight.W_500,
                ft.Icons.CHECK_CIRCLE_OUTLINE,
                ft.Colors.SURFACE_CONTAINER,
            ),
        }
        style = styles.get(sev)
        if hasattr(self, "_bottom_status_text") and self._bottom_status_text is not None:
            self._bottom_status_text.color = style[0] if style else None
            self._bottom_status_text.weight = style[1] if style else ft.FontWeight.NORMAL
        if hasattr(self, "_bottom_status_icon") and self._bottom_status_icon is not None:
            if style is not None:
                self._bottom_status_icon.icon = style[2]
                self._bottom_status_icon.color = style[0]
            self._bottom_status_icon.visible = style is not None
        if self._status_bar_container is not None:
            is_alert = sev in ("error", "warning") and style is not None
            self._status_bar_container.bgcolor = style[3] if style else ft.Colors.SURFACE_CONTAINER
            border_color = style[0] if is_alert else ft.Colors.OUTLINE_VARIANT
            self._status_bar_container.border = ft.Border(
                top=ft.BorderSide(2 if is_alert else 1, border_color)
            )

    def set_status_bar(
        self,
        message: str,
        progress: float | None = 0.0,
        *,
        indeterminate: bool = False,
        severity: str = "info",
    ) -> None:
        """Update the unified bottom status bar message, severity styling, and progress."""
        self._stage_status_label = message
        if indeterminate or progress is None:
            val: float | None = None
            bar_visible = True
        else:
            raw = float(progress)
            if math.isnan(raw) or raw <= 0.0:
                val = 0.0
            elif raw > 1.0:
                val = min(1.0, raw / 100.0)
            else:
                val = raw
            self._job_progress = round(val * 100)
            bar_visible = val > 0.0
        if hasattr(self, "_bottom_status_text") and self._bottom_status_text is not None:
            self._bottom_status_text.value = message
        self._apply_status_bar_severity(severity)
        if hasattr(self, "_bottom_progress_bar") and self._bottom_progress_bar is not None:
            self._bottom_progress_bar.value = val
            self._bottom_progress_bar.visible = bar_visible
        if self._page is not None:
            self._page.update()

    def open_help_topic(self, topic: HelpTopic | str) -> None:
        """Open the contextual Help guide for a specific topic."""
        if hasattr(self, "_browser_opener") and callable(self._browser_opener):
            opener = self._browser_opener
            self._help_linker._browser_opener = lambda url: bool(opener(url))  # noqa: SLF001
        self._help_linker.open_help_in_browser(topic)

    def build_help_info_icon(
        self,
        topic: HelpTopic | str,
        *,
        tooltip: str = "Learn more",
    ) -> ft.IconButton:
        """Build a standardized (i) contextual help IconButton."""
        return ft.IconButton(
            icon=ft.Icons.INFO_OUTLINE,
            icon_size=18,
            tooltip=tooltip,
            on_click=lambda _e, target=topic: self.open_help_topic(target),
        )

    def open_contextual_guide(self, _e: Any = None) -> None:  # noqa: ANN401
        """Open the contextual guide for the current view/section."""
        view_topics: dict[str, HelpTopic] = {
            UseCaseDestination.ADD_SYNC_SOURCES.value: HelpTopic.ADD_SYNC_SOURCES,
            UseCaseDestination.UPDATE_NOTEBOOK.value: HelpTopic.UPDATE_NOTEBOOK,
            UseCaseDestination.SOURCE_LIBRARY.value: HelpTopic.SOURCE_LIBRARY,
            UseCaseDestination.COMPACT_NOTEBOOK.value: HelpTopic.COMPACT_NOTEBOOK,
            UseCaseDestination.MERGE_NOTEBOOKS.value: HelpTopic.MERGE_NOTEBOOKS,
        }
        settings_topics: dict[str, HelpTopic] = {
            "activity": HelpTopic.SYNC_ERRORS,
            "diagnostics": HelpTopic.PREFLIGHT_HEALTH,
        }
        if self._active_view == UseCaseDestination.SETTINGS_TOOLS.value:
            section = getattr(self, "_active_section", "preferences")
            topic: HelpTopic | str = settings_topics.get(section, HelpTopic.SETTINGS_TOOLS)
        else:
            topic = view_topics.get(self._active_view, self._active_view)

        self.open_help_topic(topic)

    def _build_unified_status_bar(self) -> ft.Container:
        is_mobile = self.form_factor == "MOBILE"
        self._bottom_status_icon = ft.Icon(
            ft.Icons.INFO_OUTLINE,
            size=18,
            visible=False,
        )
        self._bottom_status_text = ft.Text(
            self._stage_status_label,
            size=13,
            expand=True,
            max_lines=3,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        self._bottom_progress_bar = ft.ProgressBar(
            value=0.0,
            visible=False,
            width=70 if is_mobile else 150,
        )

        version_badge = ft.Text(
            f"v{__version__}",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
            tooltip=f"NotebookBridge v{__version__}",
        )
        setattr(version_badge, "semantics_label", f"Version v{__version__}")  # noqa: B010

        self._update_banner_button = ft.TextButton(
            "",
            icon=ft.Icons.SYSTEM_UPDATE_ALT,
            tooltip="A newer NotebookBridge release is available",
            visible=False,
            on_click=self._on_update_banner_click,
        )
        setattr(self._update_banner_button, "semantics_label", "Update available")  # noqa: B010

        guide_btn = ft.TextButton(
            "Help",
            icon=ft.Icons.HELP_OUTLINE,
            tooltip="Open contextual Help guide",
            on_click=self.open_contextual_guide,
        )
        setattr(guide_btn, "semantics_label", "Help")  # noqa: B010

        content = ft.Row(
            controls=[
                self._bottom_status_icon,
                self._bottom_status_text,
                self._bottom_progress_bar,
                version_badge,
                self._update_banner_button,
                guide_btn,
            ],
            spacing=8,
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self._sync_update_banner(update_page=False)
        return ft.Container(
            content=content,
            padding=ft.Padding.symmetric(horizontal=10 if is_mobile else 16, vertical=8),
            bgcolor=ft.Colors.SURFACE_CONTAINER,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )

    def _get_update_checker(self) -> DailyUpdateChecker:
        if self._update_checker is None:
            state_path = Path(self.workspace_state.state_dir) / "update_state.json"
            self._update_checker = DailyUpdateChecker(
                current_version=__version__,
                state_path=state_path,
                http_client=_UrllibUpdateHttpClient(),
            )
        return self._update_checker

    def _sync_update_banner(self, *, update_page: bool = True) -> None:
        btn = self._update_banner_button
        if btn is None:
            return
        result = self._available_update
        if result is not None and result.status == "update_available" and result.available_version:
            version = result.available_version
            btn.content = f"Update v{version}"
            btn.tooltip = f"NotebookBridge v{version} is available (click to download)"
            setattr(btn, "semantics_label", f"Update available: v{version}")  # noqa: B010
            btn.visible = True
        else:
            btn.content = ""
            btn.visible = False
        if update_page and self._page is not None:
            with contextlib.suppress(Exception):
                self._page.update()

    def _on_update_banner_click(self, _e: Any = None) -> None:  # noqa: ANN401
        result = self._available_update
        if result is None or not result.available_version:
            return
        repo = (
            self._update_checker.repo
            if self._update_checker is not None
            else "markmaxey/notebookbridge"
        )
        target_url = result.download_url or f"https://github.com/{repo}/releases/latest"
        self._launch_external_url(target_url)

    def check_for_updates_once(self) -> UpdateCheckResult | None:
        """Run DailyUpdateChecker once and update the status-bar footer if newer."""
        try:
            result = self._get_update_checker().check_for_updates()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Non-fatal update check failure: %s", exc)
            return None
        self._available_update = result
        page = self._page
        if page is not None and self.coordinator.is_page_loop_running(page):

            def _sync_on_ui() -> None:
                self._sync_update_banner(update_page=True)

            with contextlib.suppress(Exception):
                loop = page.session.connection.loop
                if loop.is_running() and not loop.is_closed():
                    loop.call_soon_threadsafe(_sync_on_ui)
        else:
            self._sync_update_banner(update_page=True)
        return result

    def _start_background_update_check(self) -> None:
        if self._update_check_started:
            return
        if self.headless and self._update_checker is None:
            return
        self._update_check_started = True
        thread = threading.Thread(
            target=self.check_for_updates_once,
            name="nb-update-checker",
            daemon=True,
        )
        thread.start()

    def refresh_profile_badge(self) -> None:
        """Update the sidebar profile badge text to reflect active AppConfig settings."""
        if hasattr(self, "_profile_title_text") and hasattr(self, "_profile_subtitle_text"):
            cfg = self._load_config_resilient()
            self._profile_title_text.value = cfg.profile_name or "Anonymous Local"
            self._profile_subtitle_text.value = f"Workspace: {Path(cfg.workspace_dir).name}"
            if self._page is not None:
                self._page.update()

    _refresh_profile_badge = refresh_profile_badge

    def _on_profile_badge_click(self, _e: Any = None) -> None:  # noqa: ANN401
        self.navigate_to_view(
            UseCaseDestination.SETTINGS_TOOLS.value, section="preferences", force=True
        )

    def apply_theme_mode(self, mode: str) -> None:
        """Apply theme mode live across page without resetting active view or scroll."""
        resolved = resolve_flet_theme_mode(mode)
        if self._page is not None:
            self._page.theme_mode = resolved
            self._page.theme = build_light_theme()
            self._page.dark_theme = build_dark_theme()
            self._sync_reauth_banner(update_page=False)
            self._sync_error_banner(update_page=False)
            self._page.update()

    def _on_keyboard_event(self, e: Any = None) -> None:  # noqa: ANN401
        """Dismiss the top-most open modal dialog when Escape is pressed."""
        if getattr(e, "key", None) == "Escape" and self._dialog_stack:
            self.close_dialog(self._dialog_stack[-1])

    def open_source_library_selection_in_update(
        self, entries: Sequence[SourceLibraryEntry]
    ) -> None:
        """Stage selected Source Library entries into Add & Sync Sources wizard."""
        from notebookbridge.services.source_library import SourceLibraryService

        candidates: list[dict[str, Any]] = []
        unreadable: list[str] = []
        for entry in entries:
            content = ""
            if entry.path and entry.path.is_file():
                try:
                    raw = SourceLibraryService.read_text_file(entry.path, encoding="utf-8")
                    _, parsed_body = SourceLibraryService.split_frontmatter(raw)
                    content = parsed_body.strip() if parsed_body != raw else parsed_body
                except OSError as exc:
                    logger.warning(
                        "Skipping unreadable source library file %s: %s", entry.path, exc
                    )
                    unreadable.append(entry.title or entry.path.name)
                    continue
            doc = SourceDocument(
                id=entry.source_id,
                title=entry.title,
                content=content,
                metadata=ContextMetadata(
                    title=entry.title,
                    author=entry.author,
                    resource_location=entry.original_source_location or str(entry.path),
                    creation_date=entry.original_timestamp,
                    modification_date=entry.processed_timestamp,
                    is_local=True,
                ),
            )
            self._upsert_extracted_document(doc)
            candidates.append(
                {
                    "id": doc.id,
                    "title": doc.title,
                    "file_type": "markdown",
                    "path_or_url": doc.metadata.resource_location or str(entry.path),
                    "content": doc.content,
                    "content_preview": doc.content[:280],
                    "selected": True,
                }
            )
        if unreadable:
            self.set_status_bar(
                f"Skipped {len(unreadable)} unreadable file(s): {', '.join(unreadable[:3])}",
                progress=0.0,
            )
        if candidates:
            self.workspace_state.clear_staged_snapshot = None
            self.workspace_state.merge_candidates(candidates)
        self.workspace_state.wizard_state.invalidate_compaction()
        cached_ctrl = self._cached_views.get(UseCaseDestination.ADD_SYNC_SOURCES.value)
        if cached_ctrl is not None:
            if hasattr(cached_ctrl, "invalidate_compaction"):
                cached_ctrl.invalidate_compaction()
            if hasattr(cached_ctrl, "_sync_candidate_controls"):
                cached_ctrl._sync_candidate_controls()  # noqa: SLF001
            elif hasattr(cached_ctrl, "_update_candidate_list"):
                cached_ctrl._update_candidate_list()  # noqa: SLF001
        self.navigate_to_view(UseCaseDestination.ADD_SYNC_SOURCES.value)

    def _on_page_resized(self, _e: Any = None) -> None:  # noqa: ANN401
        """Track page.width via page.on_resize and swap shell across 600px breakpoint."""
        page = self._page
        if page is None:
            return
        width = getattr(page, "width", None)
        mobile_breakpoint = 600
        if isinstance(width, int | float) and width > 0:
            new_ff = "MOBILE" if width < mobile_breakpoint else "DESKTOP"
            if new_ff != self.form_factor:
                self.form_factor = new_ff
                for ctrl in self._cached_views.values():
                    if hasattr(ctrl, "on_form_factor_changed"):
                        ctrl.on_form_factor_changed(new_ff)
                if hasattr(page, "clean"):
                    cfg = self._load_config_resilient()
                    self._mount_shell(page, cfg)
                with contextlib.suppress(Exception):
                    page.update()

    def main(self, page: ft.Page) -> None:
        """Flet entrypoint method for building the application layout.

        Args:
            page: Flet Page instance.
        """
        self._page = page
        page.title = "NotebookBridge Universal"
        page.on_disconnect = self._shutdown_session
        page.on_resize = self._on_page_resized
        page.on_keyboard_event = self._on_keyboard_event
        self.ensure_file_picker()
        page_width = getattr(page, "width", None)
        mobile_breakpoint = 600
        if isinstance(page_width, int | float) and page_width > 0:
            self.form_factor = "MOBILE" if page_width < mobile_breakpoint else "DESKTOP"

        page.theme = build_light_theme()
        page.dark_theme = build_dark_theme()
        cfg = self._load_config_resilient()
        page.theme_mode = resolve_flet_theme_mode(cfg.theme_mode)
        self._mount_shell(page, cfg)
        self._start_background_update_check()

    def _mount_shell(self, page: ft.Page, cfg: AppConfig) -> None:
        """Mount DESKTOP NavigationRail or MOBILE NavigationBar preserving active view."""
        if hasattr(page, "clean"):
            page.clean()
        self._status_bar_container = self._build_unified_status_bar()

        active_index = (
            self._views.index(self._active_view) if self._active_view in self._views else 0
        )

        if self.get_navigation_style() == NAVIGATION_STYLE_SIDE_DRAWER:
            page.navigation_bar = None
            page.appbar = None
            brand_header = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.AUTO_STORIES, color=ft.Colors.PRIMARY, size=24),
                        ft.Text("NotebookBridge", size=18, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=8,
                ),
                padding=ft.Padding.symmetric(horizontal=16, vertical=16),
            )

            rail_destinations = [
                ft.NavigationRailDestination(
                    label=name,
                    icon=VIEW_ICONS.get(name, ft.Icons.LABEL),
                )
                for name in self._views
            ]

            rail = ft.NavigationRail(
                selected_index=max(active_index, 0),
                destinations=rail_destinations,
                on_change=self._on_nav_bar_change,
                expand=True,
                group_alignment=-0.9,
            )
            self._desktop_rail = rail

            self._profile_title_text = ft.Text(
                cfg.profile_name or "Anonymous Local", weight=ft.FontWeight.BOLD, size=13
            )
            self._profile_subtitle_text = ft.Text(
                f"Workspace: {Path(cfg.workspace_dir).name}",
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
                tooltip="Open Preferences",
                on_click=self._on_profile_badge_click,
            )
            setattr(profile_badge, "semantics_label", "Open Preferences")  # noqa: B010

            sidebar = ft.Container(
                content=ft.Column(
                    [
                        brand_header,
                        rail,
                        ft.Divider(),
                        profile_badge,
                    ],
                    expand=True,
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
            self._desktop_rail = None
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
            )

            self._workspace_area_container = ft.Container(
                content=self._build_active_view_content(),
                expand=True,
            )
            self._error_banner_container = ft.Container(visible=False)

            main_content = ft.Column(
                [
                    self._reauth_banner_container,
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

        self._sync_error_banner(update_page=False)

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

    def _get_or_create_view_controller(self, view_name: str) -> Any:  # noqa: ANN401
        if view_name not in self._cached_views:
            if view_name == UseCaseDestination.ADD_SYNC_SOURCES.value:
                from notebookbridge.gui.views.add_sync_wizard import (
                    AddSyncWizardView,
                )

                ctrl = AddSyncWizardView(self)
            elif view_name == UseCaseDestination.SOURCE_LIBRARY.value:
                from notebookbridge.gui.views.source_library import (
                    SourceLibraryView,
                )

                ctrl = SourceLibraryView(self)
            elif view_name == UseCaseDestination.COMPACT_NOTEBOOK.value:
                from notebookbridge.gui.views.compact_notebook import (
                    CompactNotebookView,
                )

                ctrl = CompactNotebookView(self)
            elif view_name == UseCaseDestination.MERGE_NOTEBOOKS.value:
                from notebookbridge.gui.views.merge_notebooks import (
                    MergeNotebooksView,
                )

                ctrl = MergeNotebooksView(self)
            elif view_name == UseCaseDestination.SETTINGS_TOOLS.value:
                from notebookbridge.gui.views.settings_tools import (
                    SettingsToolsView,
                )

                active_section = getattr(self, "_active_section", "setup")
                try:
                    ctrl = SettingsToolsView(self, active_section=active_section)
                except (StateError, ValueError, TypeError, OSError) as exc:
                    self._report_error(
                        StateError(
                            f"Configuration file could not be read and defaults were restored: "
                            f"{exc}"
                        )
                    )
                    orig_store = self.config_store

                    class _FallbackConfigStore(AppConfigStore):
                        def load(self) -> AppConfig:
                            return AppConfig()

                    self.config_store = _FallbackConfigStore(orig_store.config_path)
                    try:
                        ctrl = SettingsToolsView(self, active_section=active_section)
                    finally:
                        self.config_store = orig_store
                        ctrl.config_store = orig_store
            else:
                return None
            self._cached_views[view_name] = ctrl
        return self._cached_views[view_name]

    def _build_active_view_content(self) -> ft.Control:
        view_ctrl = self._get_or_create_view_controller(self._active_view)
        if view_ctrl is not None:
            cached_ctrl = getattr(view_ctrl, "built_control", None)
            if cached_ctrl is None:
                cached_ctrl = view_ctrl.build()
                view_ctrl.built_control = cached_ctrl
            return cached_ctrl  # type: ignore[no-any-return]
        return ft.Text(f"View {self._active_view} not implemented")

    def _clear_error_banner(self, _e: Any = None) -> None:  # noqa: ANN401
        self.workspace_state.last_error = None
        self._last_error_exc = None
        self._error_details_expanded = False
        self._sync_error_banner()

    def _toggle_error_details(self, _e: Any = None) -> None:  # noqa: ANN401
        self._error_details_expanded = not bool(getattr(self, "_error_details_expanded", False))
        self._sync_error_banner()

    def _register_page_service(self, service: ft.Service) -> None:
        """Attach a Flet 1.1.4 service to page.services when not already present."""
        pg = self._page
        if pg is None:
            return
        svcs: Any = getattr(pg, "services", None)
        if svcs is None:
            svcs = getattr(pg, "_services", None)
        if isinstance(svcs, list):
            if service not in svcs:
                svcs.append(service)
        elif svcs is not None and hasattr(svcs, "register_service"):
            existing = getattr(svcs, "_services", None)
            if isinstance(existing, list) and any(s is service for s in existing):
                return
            svcs.register_service(service)

    def _launch_external_url(self, url: str) -> bool:
        """Open an external URL via Flet 1.1.4 UrlLauncher service."""
        pg = self._page
        if pg is None:
            return False
        try:
            if self._url_launcher is None:
                self._url_launcher = ft.UrlLauncher()
            launcher = self._url_launcher
            self._register_page_service(launcher)
            loop = getattr(pg, "loop", None)
            run_task_fn = getattr(pg, "run_task", None)
            if (
                loop is not None
                and hasattr(loop, "is_running")
                and loop.is_running()
                and callable(run_task_fn)
            ):
                run_task_fn(launcher.launch_url, url)
                return True
        except Exception:  # noqa: BLE001
            return False
        return False

    def show_snackbar(
        self,
        message: str,
        *,
        action: str | None = None,
        on_action: Callable[[Any], None] | None = None,
        duration: int = 4000,
    ) -> ft.SnackBar:
        """Display a Flet 1.1.4 SnackBar via page.show_dialog."""
        snack = ft.SnackBar(
            content=ft.Text(message),
            action=action,
            on_action=on_action,
            duration=duration,
        )
        pg = self._page
        if pg is not None and hasattr(pg, "show_dialog") and callable(pg.show_dialog):
            with contextlib.suppress(Exception):
                pg.show_dialog(snack)
        return snack

    def _copy_text_to_clipboard(self, text: str) -> bool:
        """Attempt clipboard copy; return False when clipboard access is unavailable."""
        writer = getattr(self, "_clipboard_writer", None)
        if callable(writer):
            try:
                writer(text)
            except Exception:  # noqa: BLE001
                return False
            else:
                return True

        pg = self._page
        if pg is None:
            return False
        try:
            if self._clipboard_service is None:
                self._clipboard_service = ft.Clipboard()
            cb = self._clipboard_service
            self._register_page_service(cb)
            loop = getattr(pg, "loop", None)
            run_task_fn = getattr(pg, "run_task", None)
            if (
                loop is not None
                and hasattr(loop, "is_running")
                and loop.is_running()
                and callable(run_task_fn)
            ):
                run_task_fn(cb.set, text)
                return True
        except Exception:  # noqa: BLE001
            return False
        return False

    def _resolve_banner_error_exc(self) -> BaseException | None:
        """Return cached exception only if it matches the active workspace_state.last_error."""
        err = self.workspace_state.last_error
        if err is None:
            self._last_error_exc = None
            return None
        exc = getattr(self, "_last_error_exc", None)
        if exc is not None:
            translated = FriendlyErrorTranslator.translate(exc)
            if translated.technical_summary != err.technical_summary:
                self._last_error_exc = None
                return None
        return exc

    def _is_gh_cli_authenticated(self) -> bool:
        """Return True when GitHub CLI (gh) is installed and authenticated."""
        probe = getattr(self, "_gh_available_probe", None)
        if callable(probe):
            try:
                return bool(probe())
            except Exception:  # noqa: BLE001
                return False
        gh_path = shutil.which("gh")
        if not gh_path:
            return False
        try:
            proc = subprocess.run(  # nosec B603 # noqa: S603
                [gh_path, "auth", "status"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return proc.returncode == 0

    def _reveal_diagnostic_zip(self, zip_path: Path) -> None:
        """Open the folder containing the diagnostic ZIP for drag-and-drop attachment."""
        handler = getattr(self, "_reveal_path_handler", None)
        if callable(handler):
            with contextlib.suppress(Exception):
                handler(zip_path)
            return
        if self.headless:
            return
        folder = zip_path.parent
        try:
            if sys.platform == "win32":
                explorer_bin = shutil.which("explorer")
                if explorer_bin:
                    subprocess.Popen([explorer_bin, "/select,", str(zip_path)])  # nosec B603 # noqa: S603
                else:
                    os.startfile(str(folder))  # type: ignore[attr-defined]  # nosec B606 # noqa: S606
            elif sys.platform == "darwin":
                open_bin = shutil.which("open")
                if open_bin:
                    subprocess.Popen([open_bin, "-R", str(zip_path)])  # nosec B603 # noqa: S603
            else:
                xdg_bin = shutil.which("xdg-open")
                if xdg_bin:
                    subprocess.Popen([xdg_bin, str(folder)])  # nosec B603 # noqa: S603
        except OSError:
            pass

    def _collect_recent_activity_logs(self, max_entries: int = 50) -> str:
        """Return recent activity log lines from cached Settings & Tools view if available."""
        cached_views = getattr(self, "_cached_views", {})
        settings_view = (
            cached_views.get("Settings & Tools") if isinstance(cached_views, dict) else None
        )
        log_list = getattr(settings_view, "activity_log_list", None) if settings_view else None
        controls = getattr(log_list, "controls", None)
        if not controls:
            return ""
        lines: list[str] = []
        for ctrl in controls[-max_entries:]:
            val = getattr(ctrl, "value", None)
            if isinstance(val, str) and val.strip():
                lines.append(val.strip())
        return "\n".join(lines)

    def _resolve_bug_report_error_details(
        self,
        exc: BaseException | None,
    ) -> tuple[str, str, str]:
        """Return (error_message, traceback_text, issue_title_subject) for bug report modal."""
        if exc is not None:
            report = FriendlyErrorTranslator.translate(exc)
            return report.technical_summary, report.traceback_text, report.title
        if self.workspace_state.last_error is not None:
            report = self.workspace_state.last_error
            details = [
                part
                for part in (report.technical_summary, report.user_guidance)
                if part and part.strip()
            ]
            err_msg = " - ".join(dict.fromkeys(details)) if details else report.title
            tb_str = report.traceback_text or report.technical_summary or ""
            title_msg = report.title or "Unexpected Operation Error"
            return err_msg, tb_str, title_msg
        return "Unexpected Operation Error", "", "Unexpected Operation Error"

    def open_bug_report_modal_for_error(  # noqa: PLR0915
        self,
        exc: BaseException | None = None,
        view_name: str = "",
        *,
        diagnostic_zip_path: Path | None = None,
    ) -> None:
        """Generate PII-scrubbed diagnostics + Markdown, copy to clipboard, and open issue URL."""
        active_view = view_name.strip() or str(getattr(self, "_active_view", ""))
        err_msg, tb_str, title_msg = self._resolve_bug_report_error_details(exc)

        if diagnostic_zip_path is not None and diagnostic_zip_path.is_file():
            zip_path = diagnostic_zip_path
        else:
            dl_dir = Path(self.workspace_state.downloads_dir)
            dl_dir.mkdir(parents=True, exist_ok=True)
            exc_type = type(exc).__name__ if exc is not None else "OperationError"
            recent_logs = self._collect_recent_activity_logs()
            error_context: dict[str, Any] = {
                "exception_type": exc_type,
                "error_message": err_msg,
                "traceback": tb_str,
                "active_view": active_view,
            }
            if recent_logs:
                error_context["recent_logs"] = recent_logs
            zip_path = export_diagnostics_gui_action(
                destination_dir=dl_dir,
                error_context=error_context,
            )

        from notebookbridge.cli.bug_reporter import GitHubBugReporter

        reporter = GitHubBugReporter()
        report_md = reporter.generate_report_markdown(
            err_msg,
            tb_str,
            active_view=active_view,
            attachment_path=zip_path,
        )
        issue_title = f"Bug: {sanitize_pii(title_msg)[:60]}"
        issue_url = reporter.build_github_issue_url(
            title=issue_title,
            body=report_md,
        )

        clipboard_ok = self._copy_text_to_clipboard(report_md)
        self._last_bug_report_markdown = report_md
        self._last_bug_report_url = issue_url
        self._last_diagnostic_zip_path = zip_path
        self._last_clipboard_copied = clipboard_ok

        gh_available = self._is_gh_cli_authenticated()

        notice_text = (
            (
                "The GitHub issue form has been pre-filled with the scrubbed error report, "
                "and the full report has been copied to your clipboard."
            )
            if clipboard_ok
            else (
                "Clipboard access was unavailable. The GitHub issue URL includes the scrubbed "
                "summary; copy the full Markdown report below if needed."
            )
        )
        zip_guidance_text = (
            f"Created {zip_path.name} automatically. GitHub cannot attach .zip files "
            "automatically from a URL — click 'Submit directly via GitHub CLI' or drag and "
            "drop the .zip onto the opened issue."
            if gh_available
            else (
                f"Created {zip_path.name} automatically and opened its folder. GitHub cannot "
                "attach .zip files automatically from a URL — drag and drop it onto the GitHub "
                "issue."
            )
        )
        submit_status = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT, visible=False)
        dlg_controls: list[ft.Control] = [
            ft.Text(
                notice_text,
                size=13,
                weight=ft.FontWeight.W_600 if not clipboard_ok else ft.FontWeight.NORMAL,
                color=ft.Colors.ERROR if not clipboard_ok else ft.Colors.ON_SURFACE,
            ),
            ft.Text(
                zip_guidance_text,
                size=12,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            ft.TextField(
                label="Scrubbed Bug Report Markdown (Copy Fallback)",
                value=report_md,
                multiline=True,
                min_lines=4,
                max_lines=8,
                read_only=True,
                width=360 if self.form_factor == "DESKTOP" else 280,
            ),
            ft.Text(
                f"Sanitized diagnostic bundle saved: {zip_path.name} ({zip_path.parent})",
                size=12,
                color=ft.Colors.ON_SURFACE_VARIANT,
                selectable=True,
            ),
            submit_status,
        ]

        def _launch_issue(_e: Any = None) -> None:  # noqa: ANN401
            self._launch_external_url(issue_url)

        def _reveal_zip(_e: Any = None) -> None:  # noqa: ANN401
            self._reveal_diagnostic_zip(zip_path)

        def _submit_via_gh(_e: Any = None) -> None:  # noqa: ANN401
            ok, msg = reporter.submit_github_issue(
                title=issue_title,
                body=report_md,
                labels=["bug"],
            )
            submit_status.visible = True
            submit_status.value = (
                f"Submitted issue: {msg}" if ok else f"Direct submission failed: {msg}"
            )
            submit_status.color = ft.Colors.PRIMARY if ok else ft.Colors.ERROR
            with contextlib.suppress(RuntimeError):
                if submit_status.page is not None:
                    submit_status.update()

        actions: list[ft.Control] = []
        if gh_available:
            actions.append(
                ft.FilledButton(
                    "Submit directly via GitHub CLI",
                    icon=ft.Icons.SEND,
                    on_click=_submit_via_gh,
                )
            )
        actions.extend(
            [
                ft.OutlinedButton(
                    "Reveal Diagnostic ZIP",
                    icon=ft.Icons.FOLDER_OPEN,
                    on_click=_reveal_zip,
                ),
                ft.FilledButton(
                    "Open GitHub Issue",
                    icon=ft.Icons.OPEN_IN_BROWSER,
                    on_click=_launch_issue,
                ),
                ft.TextButton("Close", on_click=lambda _e: self.close_dialog(dlg)),
            ]
        )

        dlg = ft.AlertDialog(
            title=ft.Text("Create GitHub Issue", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                controls=dlg_controls,
                spacing=8,
                tight=True,
            ),
            scrollable=True,
            actions=actions,
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._last_bug_report_dialog = dlg
        self.open_dialog(dlg)
        if not gh_available:
            self._launch_external_url(issue_url)
            self._reveal_diagnostic_zip(zip_path)

    def _sync_error_banner(self, *, update_page: bool = True) -> None:
        """Update the persistent global error banner without rebuilding _content_container."""
        self._sync_reauth_banner(update_page=False)
        if self._error_banner_container is not None:
            err = self.workspace_state.last_error
            active_ctrl = self._cached_views.get(self._active_view)
            active_err_card = (
                getattr(active_ctrl, "_error_card_container", None)
                if active_ctrl is not None
                else None
            )
            inline_error_visible = bool(
                active_err_card is not None and getattr(active_err_card, "visible", False)
            )
            if err is None:
                self._last_error_exc = None
                self._error_banner_container.visible = False
                self._error_banner_container.content = None
                self._error_details_expanded = False
            elif inline_error_visible:
                self._error_banner_container.visible = False
                self._error_banner_container.content = None
            else:
                self._resolve_banner_error_exc()
                palette = get_semantic_palette(resolve_is_dark(self._page))
                details_expanded = bool(getattr(self, "_error_details_expanded", False))
                heading = err.title or "Unexpected Operation Error"
                summary_text = err.user_guidance or "An unexpected operation error occurred."
                tech_payload = "\n\n".join(
                    part for part in (err.technical_summary, err.traceback_text) if part
                ).strip()

                from notebookbridge.gui.error_classification import should_suppress_bug_report

                banner_exc = self._resolve_banner_error_exc()
                action_controls: list[ft.Control] = []
                if banner_exc is None or not should_suppress_bug_report(banner_exc):
                    action_controls.append(
                        ft.FilledButton(
                            "Create GitHub Issue",
                            icon=ft.Icons.BUG_REPORT,
                            on_click=lambda _e: self.open_bug_report_modal_for_error(
                                exc=self._resolve_banner_error_exc(),
                                view_name=self._active_view,
                            ),
                        )
                    )
                if tech_payload:
                    action_controls.append(
                        ft.OutlinedButton(
                            "Technical Details",
                            icon=(
                                ft.Icons.EXPAND_LESS if details_expanded else ft.Icons.EXPAND_MORE
                            ),
                            on_click=self._toggle_error_details,
                        )
                    )
                action_controls.append(
                    ft.TextButton(
                        "Dismiss",
                        icon=ft.Icons.CLOSE,
                        on_click=self._clear_error_banner,
                    )
                )

                banner_col_controls: list[ft.Control] = [
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.ERROR_OUTLINE, color=palette.error),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        heading,
                                        weight=ft.FontWeight.BOLD,
                                        color=palette.error,
                                    ),
                                    ft.Text(
                                        summary_text,
                                        color=palette.on_surface,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.Row(
                                controls=action_controls,
                                wrap=True,
                                spacing=8,
                                run_spacing=8,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )
                ]

                if details_expanded and tech_payload:
                    banner_col_controls.append(
                        ft.Container(
                            content=ft.Text(
                                tech_payload,
                                size=12,
                                selectable=True,
                                color=palette.on_surface,
                            ),
                            bgcolor=palette.surface_container,
                            border_radius=6,
                            padding=8,
                            border=ft.Border.all(1, palette.error),
                        )
                    )

                self._error_banner_container.visible = True
                self._error_banner_container.bgcolor = palette.error_bg
                self._error_banner_container.border = ft.Border.all(1, palette.error)
                self._error_banner_container.padding = ft.Padding.symmetric(
                    horizontal=16, vertical=10
                )
                self._error_banner_container.content = ft.Column(
                    controls=banner_col_controls,
                    spacing=8,
                )
        if update_page and self._page is not None:
            self._page.update()

    def _update_ui(self) -> None:
        if self._page is not None:
            if self._workspace_area_container is not None:
                self._workspace_area_container.content = self._build_active_view_content()
            elif self._content_container is not None:
                self._content_container.content = self._build_active_view_content()
            self._sync_error_banner(update_page=False)
            with contextlib.suppress(Exception):
                self._page.update()

    @staticmethod
    def _find_existing_file_picker(page: Any) -> ft.FilePicker | None:  # noqa: ANN401
        for attr in ("services", "overlay"):
            container = getattr(page, attr, None)
            if isinstance(container, list):
                existing = next((c for c in container if isinstance(c, ft.FilePicker)), None)
                if existing is not None:
                    return existing
        return None

    def ensure_file_picker(self) -> ft.FilePicker | None:
        """Return centralized FilePicker registered in page.services (or page.overlay fallback)."""
        page = self._page
        if page is None:
            return None

        existing = self._find_existing_file_picker(page)
        if existing is not None:
            self._file_picker = existing
            return existing

        if self._file_picker is None:
            with contextlib.suppress(Exception):
                self._file_picker = ft.FilePicker()
        if self._file_picker is None:
            return None

        services = getattr(page, "services", None)
        overlay = getattr(page, "overlay", None)
        if isinstance(services, list) and self._file_picker not in services:
            services.append(self._file_picker)
        elif isinstance(overlay, list) and self._file_picker not in overlay:
            overlay.append(self._file_picker)
        return self._file_picker

    def _dispatch_picker_coro(
        self,
        page: ft.Page,
        coro_fn: Callable[[], Any],
        *,
        is_patched: bool,
    ) -> bool:
        """Run an async FilePicker coroutine via page.run_task or deterministic headless."""
        if self.coordinator.is_page_loop_running(page) or (
            not isinstance(page, ft.Page) and callable(getattr(page, "run_task", None))
        ):
            self._picker_in_flight = True
            try:
                page.run_task(coro_fn)
            except (RuntimeError, AttributeError, TypeError, ValueError):
                self._picker_in_flight = False
                return False
            return True

        if is_patched:
            self._picker_in_flight = True
            try:
                asyncio.run(coro_fn())
            except (RuntimeError, asyncio.CancelledError):
                self._picker_in_flight = False
                return False
            return True
        return False

    def pick_directory(
        self,
        title: str,
        on_result: Callable[[str | None], None],
        *,
        on_error: Callable[[BaseException], None] | None = None,
    ) -> bool:
        """Invoke centralized FilePicker directory selection guarded by _picker_in_flight."""
        page = self._page
        picker = self.ensure_file_picker()
        if page is None or picker is None or self._picker_in_flight:
            return False

        is_patched = (
            getattr(picker.get_directory_path, "__func__", None)
            is not ft.FilePicker.get_directory_path
        )

        async def _pick() -> None:
            chosen: str | None = None
            err: Exception | None = None
            try:
                chosen = await picker.get_directory_path(dialog_title=title)
            except Exception as exc:  # noqa: BLE001
                err = exc
            finally:
                self._picker_in_flight = False

            if err is not None:
                if on_error is not None:
                    on_error(err)
                else:
                    self._report_error(err)
            else:
                on_result(chosen)

        return self._dispatch_picker_coro(page, _pick, is_patched=is_patched)

    def pick_files(
        self,
        title: str,
        on_result: Callable[[list[str]], None],
        *,
        allowed_extensions: list[str] | None = None,
        allow_multiple: bool = False,
        on_error: Callable[[BaseException], None] | None = None,
    ) -> bool:
        """Invoke centralized FilePicker file selection guarded by _picker_in_flight."""
        page = self._page
        picker = self.ensure_file_picker()
        if page is None or picker is None or self._picker_in_flight:
            return False

        is_patched = getattr(picker.pick_files, "__func__", None) is not ft.FilePicker.pick_files

        async def _pick() -> None:
            files: Any = None
            err: Exception | None = None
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
                    allow_multiple=allow_multiple,
                )
            except Exception as exc:  # noqa: BLE001
                err = exc
            finally:
                self._picker_in_flight = False

            if err is not None:
                if on_error is not None:
                    on_error(err)
                else:
                    self._report_error(err)
            else:
                paths = [str(f.path) for f in (files or []) if getattr(f, "path", None)]
                on_result(paths)

        return self._dispatch_picker_coro(page, _pick, is_patched=is_patched)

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


def open_dialog_on_page(
    pg: Any,  # noqa: ANN401
    dlg: ft.AlertDialog,
    *,
    modal: bool = False,
    on_dismiss: Callable[[Any], None] | None = None,
) -> None:
    """Fallback dialog opener on a raw Flet Page when no UniversalApp is attached."""
    if pg is None:
        return
    dlg.modal = modal
    if callable(on_dismiss):
        dlg.on_dismiss = on_dismiss
    if hasattr(pg, "show_dialog") and callable(pg.show_dialog):
        with contextlib.suppress(Exception):
            pg.show_dialog(dlg)
            return
    overlay = getattr(pg, "overlay", None)
    if isinstance(overlay, list) and dlg not in overlay:
        overlay.append(dlg)
    dlg.open = True
    with contextlib.suppress(Exception):
        pg.update()


def close_dialog_on_page(pg: Any, dlg: ft.AlertDialog) -> None:  # noqa: ANN401
    """Fallback dialog closer on a raw Flet Page when no UniversalApp is attached."""
    dlg.open = False
    if pg is None:
        return
    if hasattr(pg, "pop_dialog") and callable(pg.pop_dialog):
        with contextlib.suppress(Exception):
            if pg.pop_dialog() is not None:
                return
    with contextlib.suppress(Exception):
        pg.update()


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
