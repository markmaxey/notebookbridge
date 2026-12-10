"""Desktop GUI layer package for NotebookLM."""

from notebooklm.gui.dashboard import (
    DashboardStats,
    SourceInspectorDashboard,
    SourceItemViewModel,
)
from notebooklm.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep

__all__ = [
    "DashboardStats",
    "SetupWizardController",
    "SourceInspectorDashboard",
    "SourceItemViewModel",
    "WizardConfiguration",
    "WizardStep",
]
