"""Desktop GUI layer package for NotebookLM."""

from notebooklm.gui.dashboard import (
    DashboardStats,
    SourceInspectorDashboard,
    SourceItemViewModel,
)
from notebooklm.gui.help_linker import HelpLinker, HelpTopic
from notebooklm.gui.web_dashboard import WebDashboard, create_app
from notebooklm.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep

__all__ = [
    "DashboardStats",
    "HelpLinker",
    "HelpTopic",
    "SetupWizardController",
    "SourceInspectorDashboard",
    "SourceItemViewModel",
    "WebDashboard",
    "WizardConfiguration",
    "WizardStep",
    "create_app",
]
