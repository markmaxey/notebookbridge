"""GUI integration adapter for 1-click diagnostic support exporter."""

from datetime import UTC, datetime
from pathlib import Path

from notebookbridge.utils.diagnostics import DiagnosticExporter


def export_diagnostics_gui_action(
    destination_dir: Path,
    timestamp: str | None = None,
    output_name: str | None = None,
) -> Path:
    """GUI action helper to trigger diagnostic bundle export to destination_dir."""
    exporter = DiagnosticExporter()
    if output_name:
        output_zip = destination_dir / output_name
    else:
        ts = timestamp or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        output_zip = destination_dir / f"diagnostics-{ts}.zip"
    return exporter.export_bundle(output_zip_path=output_zip)
