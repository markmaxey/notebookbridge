"""GUI integration adapter for 1-click diagnostic support exporter."""

from datetime import UTC, datetime
from pathlib import Path

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.utils.diagnostics import DiagnosticExporter

_ASCII_SPACE = 32
_ASCII_DEL = 127


def export_diagnostics_gui_action(
    destination_dir: Path,
    timestamp: str | None = None,
    output_name: str | None = None,
) -> Path:
    """GUI action helper to trigger diagnostic bundle export to destination_dir."""
    exporter = DiagnosticExporter()
    if output_name:
        if (
            "\x00" in output_name
            or "/" in output_name
            or "\\" in output_name
            or ".." in output_name
            or any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in output_name)
        ):
            msg = f"Invalid diagnostic output filename '{output_name}': escapes destination."
            raise ValidationError(msg)
        dest_root = destination_dir.resolve()
        output_zip = (dest_root / output_name).resolve()
        if (
            output_zip == dest_root
            or output_zip.parent != dest_root
            or not output_zip.is_relative_to(dest_root)
        ):
            msg = f"Invalid diagnostic output filename '{output_name}': escapes destination."
            raise ValidationError(msg)
    else:
        ts = timestamp or datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        output_zip = destination_dir / f"diagnostics-{ts}.zip"
    return exporter.export_bundle(output_zip_path=output_zip)
