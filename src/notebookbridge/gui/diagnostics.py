"""GUI integration adapter for 1-click diagnostic support exporter."""

from pathlib import Path

from notebookbridge.utils.diagnostics import DiagnosticExporter


def export_diagnostics_gui_action(destination_dir: Path) -> Path:
    """GUI action helper to trigger diagnostic bundle export to destination_dir."""
    exporter = DiagnosticExporter()
    output_zip = destination_dir / "diagnostics.zip"
    return exporter.export_bundle(output_zip_path=output_zip)
