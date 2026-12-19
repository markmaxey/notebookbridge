"""Legacy ImportExportView compatibility subclass/proxy over AddSyncWizardView (TD-035)."""

from __future__ import annotations

from typing import Any, Final

import flet as ft

from notebookbridge.gui.views.add_sync_wizard import (
    WIZARD_SOURCE_TYPES,
    AddSyncWizardView,
)

SOURCE_TYPES: Final[list[str]] = list(WIZARD_SOURCE_TYPES)

__all__ = [
    "SOURCE_TYPES",
    "WIZARD_SOURCE_TYPES",
    "AddSyncWizardView",
    "ImportExportView",
    "build_import_export_view",
]


class ImportExportView(AddSyncWizardView):
    """Compatibility wrapper preserving ImportExportView accessors over AddSyncWizardView."""

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.active_notebook_name: str = ""
        super().__init__(app)
        self.active_notebook_name = self.state.active_notebook
        self._notebook_field = ft.TextField(
            label="Active Notebook Name",
            value=self.active_notebook_name,
            hint_text="e.g. Research Sync",
            width=self._input_width(),
            on_change=self._on_notebook_name_changed,
            on_submit=self._on_switch_notebook_clicked,
        )

    def switch_notebook(self, notebook_name: str) -> None:
        """Legacy notebook session switch preserved for compatibility tests."""
        name = notebook_name.strip() or "default"
        self.active_notebook_name = name
        self._notebook_field.value = name
        self.state.switch_notebook(name)
        self._set_status(f"[OK] Switched active notebook to '{name}'")
        self._update_candidate_list()
        self._refresh_diff_view()
        self.update_page()

    def _on_notebook_name_changed(self, e: Any = None) -> None:  # noqa: ANN401
        val = getattr(getattr(e, "control", None), "value", None)
        if val is not None:
            self.active_notebook_name = str(val).strip()

    def _on_switch_notebook_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.switch_notebook(self.active_notebook_name)

    def _on_preview_diff_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.preview_diff()

    def _on_process_local_disk_clicked(self, _e: Any = None) -> None:  # noqa: ANN401
        self.process_to_local_disk()


def build_import_export_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and mounting legacy ImportExportView compatibility control tree."""
    return ImportExportView(app).build()
