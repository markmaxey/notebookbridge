"""Shared base helpers for Flet 1.1.4 workspace builders."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft
from flet.controls.context import _context_page

from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState, WorkspaceName

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


class BaseWorkspace:
    """Base helper providing state/coordinator access and Flet 1.1.4 Tabs layout."""

    workspace_name: WorkspaceName

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app: Any = app
        self._file_picker: ft.FilePicker | None = None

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
        sync_fn = getattr(self.app, "_sync_error_banner", None)
        if callable(sync_fn):
            sync_fn()
            return
        page = getattr(self.app, "_page", None)
        if page is not None:
            page.update()

    def record_error(self, exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        """Translate exception via FriendlyErrorTranslator, store on state, and update feedback."""
        msg = str(exc).lower()
        if "not authenticated" in msg or "notebookbridge auth" in msg:
            self.state.auth_required = True
        report = FriendlyErrorTranslator.translate(exc)
        self.state.last_error = report
        if feedback_control is not None:
            feedback_control.value = f"{report.title}: {report.user_guidance}"
        self.update_page()

    def _ensure_file_picker(self) -> ft.FilePicker | None:
        """Attach or reuse a shared ft.FilePicker service on the active Flet page."""
        page = getattr(self.app, "_page", None)
        if page is None:
            return None
        services = getattr(page, "services", None)
        if isinstance(services, list):
            existing = next((svc for svc in services if isinstance(svc, ft.FilePicker)), None)
            if existing is not None:
                self._file_picker = existing
                return existing
        if self._file_picker is None:
            token = _context_page.set(page)
            try:
                self._file_picker = ft.FilePicker()
            finally:
                _context_page.reset(token)
        if isinstance(services, list) and self._file_picker not in services:
            services.append(self._file_picker)
        return self._file_picker

    def _open_directory_picker(
        self,
        target_field: ft.TextField,
        dialog_title: str,
        *,
        status_text: ft.Text | None = None,
        on_picked: Callable[[str], None] | None = None,
    ) -> None:
        """Open a directory picker dialog and populate target_field when selected."""
        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            try:
                selected = await picker.get_directory_path(dialog_title=dialog_title)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)
                return
            if selected:
                target_field.value = selected
                target_field.error = None
                if on_picked is not None:
                    on_picked(selected)
                self.update_page()

        page.run_task(_pick)

    def _open_file_picker(
        self,
        target_field: ft.TextField,
        dialog_title: str,
        allowed_extensions: list[str] | None = None,
        *,
        status_text: ft.Text | None = None,
        on_picked: Callable[[str], None] | None = None,
    ) -> None:
        """Open a file picker dialog and populate target_field when selected."""
        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            file_type = (
                ft.FilePickerFileType.CUSTOM if allowed_extensions else ft.FilePickerFileType.ANY
            )
            try:
                files = await picker.pick_files(
                    dialog_title=dialog_title,
                    file_type=file_type,
                    allowed_extensions=allowed_extensions,
                    allow_multiple=False,
                )
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)
                return
            if files and files[0].path:
                picked_path = files[0].path
                target_field.value = picked_path
                target_field.error = None
                if on_picked is not None:
                    on_picked(picked_path)
                self.update_page()

        page.run_task(_pick)

    def _open_save_file_picker(  # noqa: PLR0913
        self,
        target_field: ft.TextField,
        dialog_title: str,
        *,
        file_name: str | None = None,
        allowed_extensions: list[str] | None = None,
        status_text: ft.Text | None = None,
        on_picked: Callable[[str], None] | None = None,
    ) -> None:
        """Open a save-file picker dialog and populate target_field when selected."""
        page = getattr(self.app, "_page", None)
        picker = self._ensure_file_picker()
        if page is None or picker is None:
            return

        async def _pick() -> None:
            file_type = (
                ft.FilePickerFileType.CUSTOM if allowed_extensions else ft.FilePickerFileType.ANY
            )
            try:
                selected = await picker.save_file(
                    dialog_title=dialog_title,
                    file_name=file_name,
                    file_type=file_type,
                    allowed_extensions=allowed_extensions,
                )
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)
                return
            if selected:
                target_field.value = selected
                target_field.error = None
                if on_picked is not None:
                    on_picked(selected)
                self.update_page()

        page.run_task(_pick)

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
