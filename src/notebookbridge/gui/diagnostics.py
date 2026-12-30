"""GUI integration adapter for 1-click diagnostic support exporter."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.utils.diagnostics import DiagnosticExporter

_ASCII_SPACE = 32
_ASCII_DEL = 127


def _validate_output_filename(destination_dir: Path, filename: str) -> Path:
    """Validate filename stays strictly inside destination_dir and return resolved path."""
    if (
        "\x00" in filename
        or "/" in filename
        or "\\" in filename
        or ".." in filename
        or any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in filename)
    ):
        msg = f"Invalid diagnostic output filename '{filename}': escapes destination."
        raise ValidationError(msg)
    dest_root = destination_dir.resolve()
    output_zip = (dest_root / filename).resolve()
    if (
        output_zip == dest_root
        or output_zip.parent != dest_root
        or not output_zip.is_relative_to(dest_root)
    ):
        msg = f"Invalid diagnostic output filename '{filename}': escapes destination."
        raise ValidationError(msg)
    return output_zip


def export_diagnostics_gui_action(
    destination_dir: Path,
    timestamp: str | None = None,
    output_name: str | None = None,
    *,
    log_file_path: Path | None = None,
    error_context: dict[str, Any] | None = None,
) -> Path:
    """GUI action helper to trigger diagnostic bundle export to destination_dir."""
    exporter = DiagnosticExporter()
    if output_name:
        output_zip = _validate_output_filename(destination_dir, output_name)
    else:
        ts = timestamp if timestamp is not None else datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        output_zip = _validate_output_filename(destination_dir, f"diagnostics-{ts}.zip")
    return exporter.export_bundle(
        output_zip_path=output_zip,
        log_file_path=log_file_path,
        error_context=error_context,
    )
