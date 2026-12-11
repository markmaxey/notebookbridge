"""Desktop GUI layer package for NotebookLM."""

from notebookbridge.gui.dashboard import (
    DashboardStats,
    SourceInspectorDashboard,
    SourceItemViewModel,
)
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.web_dashboard import WebDashboard, create_app
from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep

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
