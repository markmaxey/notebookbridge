"""Shared base helpers for Flet 1.1.4 workspace builders."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState, WorkspaceName

if TYPE_CHECKING:
    from collections.abc import Sequence


class BaseWorkspace:
    """Base helper providing state/coordinator access and Flet 1.1.4 Tabs layout."""

    workspace_name: WorkspaceName

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app: Any = app

    @property
    def state(self) -> GuiWorkspaceState:
        """Return shared GuiWorkspaceState from app or create a fallback instance."""
        ws_state = getattr(self.app, "workspace_state", None)
        if isinstance(ws_state, GuiWorkspaceState):
            return ws_state
        fallback = GuiWorkspaceState()
        self.app.workspace_state = fallback
        return fallback

    @property
    def coordinator(self) -> PipelineCoordinator:
        """Return shared PipelineCoordinator from app or create a fallback instance."""
        coord = getattr(self.app, "coordinator", None)
        if isinstance(coord, PipelineCoordinator):
            return coord
        fallback = PipelineCoordinator()
        self.app.coordinator = fallback
        return fallback

    def update_page(self) -> None:
        """Refresh mounted Flet page if attached."""
        page = getattr(self.app, "_page", None)
        if page is not None:
            page.update()

    def record_error(self, exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator, store on state, and update feedback."""
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if feedback_control is not None:
            feedback_control.value = f"{report.title}: {report.user_guidance}"
        self.update_page()

    def build_tabs(self, tabs: Sequence[tuple[str, ft.Control]]) -> ft.Tabs:
        """Build a verified Flet 1.1.4 ft.Tabs -> Column[TabBar, TabBarView] container."""
        key = self.workspace_name.value
        selected_idx = self.state.active_subtabs.get(key, 0)
        if selected_idx < 0 or selected_idx >= len(tabs):
            selected_idx = 0

        def _on_tab_change(e: Any) -> None:  # noqa: ANN401
            raw_data = getattr(e, "data", None)
            try:
                idx = int(raw_data) if raw_data is not None else int(e.control.selected_index)
            except (TypeError, ValueError, AttributeError):
                idx = 0
            if 0 <= idx < len(tabs):
                self.state.active_subtabs[key] = idx

        tab_headers: list[ft.Control] = [ft.Tab(label=label) for label, _ in tabs]
        tab_views: list[ft.Control] = [
            ft.Container(content=view, padding=ft.Padding.only(top=12), expand=True)
            for _, view in tabs
        ]
        return ft.Tabs(
            length=len(tabs),
            selected_index=selected_idx,
            on_change=_on_tab_change,
            content=ft.Column(
                controls=[
                    ft.TabBar(tabs=tab_headers),
                    ft.TabBarView(controls=tab_views, expand=True),
                ],
                expand=True,
            ),
            expand=True,
        )
