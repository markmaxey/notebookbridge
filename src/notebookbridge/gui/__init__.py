"""Desktop GUI layer package for NotebookLM."""

from notebookbridge.gui.dashboard import (
    DashboardStats,
    SourceInspectorDashboard,
    SourceItemViewModel,
)
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import (
    FriendlyErrorTranslator,
    GuiWorkspaceState,
    UseCaseDestination,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp, run_universal_app
from notebookbridge.gui.web_dashboard import (
    WebDashboard,
    create_app,
    create_dashboard_server,
    serve_web_dashboard,
)
from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep

__all__ = [
    "DashboardStats",
    "FriendlyErrorTranslator",
    "GuiWorkspaceState",
    "HelpLinker",
    "HelpTopic",
    "NotebookBridgeUniversalApp",
    "SetupWizardController",
    "SourceInspectorDashboard",
    "SourceItemViewModel",
    "UseCaseDestination",
    "WebDashboard",
    "WizardConfiguration",
    "WizardStep",
    "create_app",
    "create_dashboard_server",
    "run_universal_app",
    "serve_web_dashboard",
]
