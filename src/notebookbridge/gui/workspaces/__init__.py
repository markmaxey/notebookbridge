"""Modular 6-workspace Flet 1.1.4 UI builders for NotebookBridge."""

from notebookbridge.gui.workspaces.audio_studio import AudioStudioWorkspace
from notebookbridge.gui.workspaces.monitor_extract import MonitorExtractWorkspace
from notebookbridge.gui.workspaces.process_targets import ProcessTargetsWorkspace
from notebookbridge.gui.workspaces.setup_presets import SetupPresetsWorkspace
from notebookbridge.gui.workspaces.sources_discovery import SourcesDiscoveryWorkspace
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace

__all__ = [
    "AudioStudioWorkspace",
    "MonitorExtractWorkspace",
    "ProcessTargetsWorkspace",
    "SetupPresetsWorkspace",
    "SourcesDiscoveryWorkspace",
    "StateDiagnosticsWorkspace",
]
