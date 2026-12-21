"""Utility functions for resource metadata extraction."""

from datetime import UTC, datetime
from pathlib import Path

from notebookbridge.domain.models import ContextMetadata


def extract_file_metadata(path: Path | str) -> ContextMetadata:
    """Extract ContextMetadata from a local file path.

    Populates filename, file_size, creation_date, modification_date, resource_location,
    and sets is_local=True. Returns a clean fallback if file stats cannot be read.
    """
    file_path = Path(path)
    filename = file_path.name
    posix_path = file_path.as_posix()
    file_format = file_path.suffix.lower()

    file_size = 0
    creation_date = ""
    modification_date = ""

    try:
        stat = file_path.stat()
        file_size = stat.st_size
        try:
            creation_date = datetime.fromtimestamp(stat.st_ctime, tz=UTC).isoformat()
        except (OSError, ValueError, OverflowError):
            creation_date = ""
        try:
            modification_date = datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()
        except (OSError, ValueError, OverflowError):
            modification_date = ""
    except OSError:
        pass

    return ContextMetadata(
        filename=filename,
        file_size=file_size,
        creation_date=creation_date,
        modification_date=modification_date,
        resource_location=posix_path,
        file_format=file_format,
        is_local=True,
    )
