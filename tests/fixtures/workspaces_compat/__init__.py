"""Modular legacy Flet 1.1.4 workspace UI builders for NotebookBridge (Audio Studio retired)."""

from .monitor_extract import MonitorExtractWorkspace
from .process_targets import ProcessTargetsWorkspace
from .setup_presets import SetupPresetsWorkspace
from .sources_discovery import SourcesDiscoveryWorkspace
from .state_diagnostics import StateDiagnosticsWorkspace

__all__ = [
    "MonitorExtractWorkspace",
    "ProcessTargetsWorkspace",
    "SetupPresetsWorkspace",
    "SourcesDiscoveryWorkspace",
    "StateDiagnosticsWorkspace",
]
