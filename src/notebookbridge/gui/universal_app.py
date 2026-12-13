"""Flet universal cross-platform application and adaptive navigation shell."""

from __future__ import annotations

import logging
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
                on_change=lambda e: self._on_drawer_change(e),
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
                on_change=lambda e: self._on_nav_bar_change(e),
            )
            page.navigation_bar = nav_bar

        self._content_container = ft.Container(
            content=ft.Text(f"View: {self._active_view}", size=24),
            padding=20,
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

    def _update_ui(self) -> None:
        if self._page is not None and self._content_container is not None:
            self._content_container.content = ft.Text(f"View: {self._active_view}", size=24)
            self._page.update()


def run_universal_app(desktop: bool = True) -> None:  # noqa: FBT001, FBT002
    """Dispatch and launch the NotebookBridge universal application.

    Args:
        desktop: True for desktop form factor ("DESKTOP"), False for mobile ("MOBILE").
    """
    form_factor = "DESKTOP" if desktop else "MOBILE"
    app = NotebookBridgeUniversalApp(form_factor=form_factor)
    logger.info("Launching NotebookBridge Universal App (form_factor=%s)...", form_factor)
    ft_app.run(app.main)
