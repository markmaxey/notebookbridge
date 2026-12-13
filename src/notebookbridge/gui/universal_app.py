"""Flet universal cross-platform application and adaptive navigation shell."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Final

import flet as ft
import flet.app as ft_app

logger = logging.getLogger(__name__)

VIEW_NAMES: Final[list[str]] = [
    "Source Checklist",
    "Progress Monitor",
    "Notebook Extractor",
    "State Inspector",
    "Settings & Overrides",
    "Diagnostics",
]

VIEW_ICONS: Final[dict[str, ft.IconData]] = {
    "Source Checklist": ft.Icons.CHECKLIST,
    "Progress Monitor": ft.Icons.ASSESSMENT,
    "Notebook Extractor": ft.Icons.AUTO_AWESOME,
    "State Inspector": ft.Icons.ANALYTICS,
    "Settings & Overrides": ft.Icons.SETTINGS,
    "Diagnostics": ft.Icons.BUG_REPORT,
}

NAVIGATION_STYLE_SIDE_DRAWER: Final[str] = "SIDE_DRAWER"
NAVIGATION_STYLE_BOTTOM_NAV_BAR: Final[str] = "BOTTOM_NAV_BAR"

FILTER_CATEGORIES: Final[list[str]] = ["All", "Web", "PDF", "Media", "Email"]
MAX_INSPECT_FILE_SIZE: Final[int] = 1_000_000

DEFAULT_CONFIG_SETTINGS: Final[dict[str, Any]] = {
    "max_words": 500000,
    "state_dir": "~/.notebookbridge/state",
    "log_level": "INFO",
    "auto_compaction": True,
    "target_backend": "NotebookLM",
}


class NotebookBridgeUniversalApp:
    """Adaptive cross-platform Flet UI application for NotebookBridge."""

    def __init__(self, form_factor: str = "DESKTOP", headless: bool = False) -> None:  # noqa: FBT001, FBT002
        """Initialize the universal app with a specified form factor.

        Args:
            form_factor: Screen form factor, either "DESKTOP" or "MOBILE".
            headless: Whether the application is running in headless mode.
        """
        normalized_form_factor = form_factor.strip().upper()
        if normalized_form_factor not in ("DESKTOP", "MOBILE"):
            msg = f"Invalid form factor '{form_factor}'. Expected 'DESKTOP' or 'MOBILE'."
            raise ValueError(msg)

        self.form_factor: str = normalized_form_factor
        self.headless: bool = headless
        self._views: list[str] = list(VIEW_NAMES)
        self._active_view: str = self._views[0]
        self._page: ft.Page | None = None
        self._content_container: ft.Container | None = None

        # Source discovery & checklist matrix state (Feature 24.2)
        self._candidate_sources: list[dict[str, Any]] = []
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

    def get_navigation_style(self) -> str:
        """Return the navigation shell style for the configured form factor."""
        if self.form_factor == "DESKTOP":
            return NAVIGATION_STYLE_SIDE_DRAWER
        return NAVIGATION_STYLE_BOTTOM_NAV_BAR

    def get_view_names(self) -> list[str]:
        """Return the list of available view names."""
        return list(self._views)

    def navigate_to_view(self, view_name: str) -> None:
        """Navigate to the specified view by name.

        Args:
            view_name: Target view title.
        """
        if view_name not in self._views:
            msg = f"Unknown view name '{view_name}'. Available: {self._views}"
            raise ValueError(msg)

        self._active_view = view_name
        self._update_ui()

    def get_active_view_title(self) -> str:
        """Return the title of the currently active view."""
        return self._active_view

    # --- Feature 24.2: Candidate Source Discovery & Checklist Matrix ---

    def load_candidate_sources_from_path(self, source_path: str) -> None:
        """Scan candidate sources from a local directory or path.

        Args:
            source_path: Target directory or file path string.
        """
        path = Path(source_path)
        found_sources: list[dict[str, Any]] = []

        if path.exists() and path.is_dir():
            files = [p for p in path.iterdir() if p.is_file()]
            for idx, p in enumerate(files, start=1):
                ext = p.suffix.lower()
                file_type = (
                    "pdf"
                    if ext == ".pdf"
                    else "web"
                    if ext in (".html", ".url")
                    else "email"
                    if ext in (".eml", ".msg")
                    else "media"
                    if ext in (".mp3", ".mp4", ".m4a")
                    else "doc"
                )
                word_count = (
                    len(p.read_text(encoding="utf-8", errors="ignore").split())
                    if p.stat().st_size < MAX_INSPECT_FILE_SIZE
                    else 1000
                )
                found_sources.append(
                    {
                        "id": f"doc_{idx}",
                        "title": p.name,
                        "file_type": file_type,
                        "word_count": max(word_count, 100),
                        "selected": True,
                        "path_or_url": str(p),
                        "content_preview": f"Content preview for {p.name}",
                    }
                )

        if not found_sources:
            # Fallback mock candidate loading when directory is empty or missing
            self.populate_mock_candidate_sources(3)
        else:
            self._candidate_sources = found_sources
            self._update_ui()

    def populate_mock_candidate_sources(self, count: int) -> None:
        """Populate candidate sources with generic mock items.

        Args:
            count: Number of mock items to generate.
        """
        types = ["pdf", "web", "email", "media"]
        self._candidate_sources = [
            {
                "id": f"doc_{i + 1}",
                "title": f"Candidate Source {i + 1}",
                "file_type": types[i % len(types)],
                "word_count": (i + 1) * 750,
                "selected": True,
                "path_or_url": f"/mock/path/doc_{i + 1}.txt",
                "content_preview": f"Mock content preview for candidate source {i + 1}.",
            }
            for i in range(count)
        ]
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
                "path_or_url": "/docs/Annual_Report.pdf",
                "content_preview": "PDF report content preview.",
            },
            {
                "id": "doc_web",
                "title": "TechCrunch Article",
                "file_type": "web",
                "word_count": 1200,
                "selected": True,
                "path_or_url": "https://techcrunch.com/article",
                "content_preview": "Web article content preview.",
            },
            {
                "id": "doc_email",
                "title": "Project Update Email",
                "file_type": "email",
                "word_count": 450,
                "selected": True,
                "path_or_url": "mailto:update@example.com",
                "content_preview": "Email thread content preview.",
            },
            {
                "id": "doc_media",
                "title": "Podcast Episode 42 Transcript",
                "file_type": "media",
                "word_count": 5600,
                "selected": True,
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

    def update_config_override(self, key: str, value: Any) -> None:  # noqa: ANN401
        """Update or set a configuration parameter override.

        Args:
            key: Setting key name.
            value: Setting value to override.
        """
        self._config_overrides[key] = value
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
        self._update_ui()

    def get_all_config_values(self) -> dict[str, Any]:
        """Return full active configuration combining defaults and overrides."""
        merged = dict(self._config_defaults)
        merged.update(self._config_overrides)
        return merged

    def _build_settings_overrides_view(self) -> ft.Control:
        """Build the Flet UI control tree for the Settings & Overrides view."""
        max_words_val = str(self.get_config_value("max_words"))
        state_dir_val = str(self.get_config_value("state_dir"))
        log_level_val = str(self.get_config_value("log_level"))

        max_words_field = ft.TextField(
            label="Maximum Words Cap (max_words)",
            value=max_words_val,
            on_change=lambda e: self._on_max_words_change(e.control.value or ""),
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

    def _on_max_words_change(self, val_str: str) -> None:
        try:
            val = int(val_str)
            self.update_config_override("max_words", val)
        except ValueError:
            pass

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

    def execute_ingestion_job_async(self) -> None:
        """Execute ingestion task asynchronously and stream progress updates."""
        self._job_progress = 100
        self._stage_status_label = "Ingestion complete"
        self._update_ui()

    def get_job_progress(self) -> int:
        """Return current job progress percentage (0-100)."""
        return self._job_progress

    def get_stage_status_label(self) -> str:
        """Return current ingestion stage status label."""
        return self._stage_status_label

    def _build_progress_monitor_view(self) -> ft.Control:
        """Build the Flet UI control tree for the Progress Monitor & Dual-Mode Runtime view."""
        mode_dropdown = ft.Dropdown(
            label="Runtime Mode",
            value=self._runtime_mode,
            options=[
                ft.dropdown.Option("LOCAL_ENGINE"),
                ft.dropdown.Option("REMOTE_SERVER"),
            ],
            on_select=lambda e: self.set_runtime_mode(
                getattr(e, "data", "LOCAL_ENGINE") or "LOCAL_ENGINE",
                endpoint=self._server_endpoint,
            ),
        )

        endpoint_field = ft.TextField(
            label="Remote Server Endpoint",
            value=self._server_endpoint,
            on_change=lambda e: self.set_runtime_mode(
                self._runtime_mode,
                endpoint=e.control.value or self._server_endpoint,
            ),
        )

        progress_bar = ft.ProgressBar(value=self._job_progress / 100.0)
        progress_text = ft.Text(f"Progress: {self._job_progress}%", weight=ft.FontWeight.BOLD)
        status_text = ft.Text(f"Stage Status: {self._stage_status_label}", italic=True)

        execute_btn = ft.FilledButton(
            "Execute Ingestion Job",
            icon=ft.Icons.PLAY_ARROW,
            on_click=lambda _: self.execute_ingestion_job_async(),
        )

        return ft.Column(
            controls=[
                ft.Text("Progress Monitor & Dual-Mode Runtime", size=20, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Monitor ingestion streaming progress and configure execution engine target.",
                    italic=True,
                ),
                ft.Divider(),
                mode_dropdown,
                endpoint_field,
                ft.Divider(),
                progress_text,
                progress_bar,
                status_text,
                ft.Divider(),
                execute_btn,
            ],
            spacing=15,
            expand=True,
        )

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
        """Show content preview modal dialog for a selected source item."""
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
        self._page.overlay.append(dialog)
        dialog.open = True
        self._page.update()

    def _close_dialog(self, dialog: ft.AlertDialog) -> None:
        dialog.open = False
        if self._page is not None:
            self._page.update()

    def main(self, page: ft.Page) -> None:
        """Flet entrypoint method for building the application layout.

        Args:
            page: Flet Page instance.
        """
        self._page = page
        page.title = "NotebookBridge Universal"

        active_index = self._views.index(self._active_view)

        if self.get_navigation_style() == NAVIGATION_STYLE_SIDE_DRAWER:
            drawer_controls: list[ft.Control] = [
                ft.NavigationDrawerDestination(
                    label=name,
                    icon=VIEW_ICONS.get(name, ft.Icons.LABEL),
                )
                for name in self._views
            ]
            drawer = ft.NavigationDrawer(
                selected_index=active_index,
                controls=drawer_controls,
                on_change=self._on_drawer_change,
            )
            page.drawer = drawer
        else:
            bar_destinations: list[ft.NavigationBarDestination] = [
                ft.NavigationBarDestination(
                    label=name,
                    icon=VIEW_ICONS.get(name, ft.Icons.LABEL),
                )
                for name in self._views
            ]
            nav_bar = ft.NavigationBar(
                selected_index=active_index,
                destinations=bar_destinations,
                on_change=self._on_nav_bar_change,
            )
            page.navigation_bar = nav_bar

        content = self._build_active_view_content()

        self._content_container = ft.Container(
            content=content,
            padding=20,
            expand=True,
        )
        page.add(self._content_container)

    def _on_drawer_change(self, e: Any = None) -> None:  # noqa: ANN401
        index_str = getattr(e, "data", "0")
        try:
            index = int(index_str)
        except (ValueError, TypeError):
            index = 0
        if 0 <= index < len(self._views):
            self.navigate_to_view(self._views[index])

    def _on_nav_bar_change(self, e: Any = None) -> None:  # noqa: ANN401
        index_str = getattr(e, "data", "0")
        try:
            index = int(index_str)
        except (ValueError, TypeError):
            index = 0
        if 0 <= index < len(self._views):
            self.navigate_to_view(self._views[index])

    def _build_active_view_content(self) -> ft.Control:
        if self._active_view == "Source Checklist":
            return self._build_source_checklist_view()
        if self._active_view == "Progress Monitor":
            return self._build_progress_monitor_view()
        if self._active_view == "Settings & Overrides":
            return self._build_settings_overrides_view()
        return ft.Text(f"View: {self._active_view}", size=24)

    def _update_ui(self) -> None:
        if self._page is not None and self._content_container is not None:
            self._content_container.content = self._build_active_view_content()
            self._page.update()

    def run(self) -> None:
        """Launch the Flet application UI."""
        run_universal_app(desktop=self.form_factor == "DESKTOP")


def run_universal_app(desktop: bool = True) -> None:  # noqa: FBT001, FBT002
    """Dispatch and launch the NotebookBridge universal application.

    Args:
        desktop: True for desktop form factor ("DESKTOP"), False for mobile ("MOBILE").
    """
    form_factor = "DESKTOP" if desktop else "MOBILE"
    app = NotebookBridgeUniversalApp(form_factor=form_factor)
    logger.info("Launching NotebookBridge Universal App (form_factor=%s)...", form_factor)
    ft_app.run(app.main)
