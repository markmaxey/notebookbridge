"""Modular 3-use-case and Settings & Tools Flet 1.1.4 UI builders for NotebookBridge."""

from notebookbridge.gui.views.add_sync_wizard import (
    AddSyncWizardView,
    build_add_sync_wizard_view,
)
from notebookbridge.gui.views.compact_notebook import (
    CompactNotebookView,
    build_compact_notebook_view,
)
from notebookbridge.gui.views.import_export import (
    ImportExportView,
    build_import_export_view,
)
from notebookbridge.gui.views.merge_notebooks import (
    MergeNotebooksView,
    build_merge_notebooks_view,
)
from notebookbridge.gui.views.settings_tools import (
    SettingsToolsView,
    build_settings_tools_view,
)

__all__ = [
    "AddSyncWizardView",
    "CompactNotebookView",
    "ImportExportView",
    "MergeNotebooksView",
    "SettingsToolsView",
    "build_add_sync_wizard_view",
    "build_compact_notebook_view",
    "build_import_export_view",
    "build_merge_notebooks_view",
    "build_settings_tools_view",
]
