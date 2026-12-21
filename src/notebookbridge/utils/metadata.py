"""Utility functions for resource metadata extraction."""

from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath

from notebookbridge.domain.models import ContextMetadata

_DRIVE_PREFIX_LEN = 2


def _is_windows_style_path(raw: str) -> bool:
    return (
        raw.startswith("\\\\")
        or (
            len(raw) >= _DRIVE_PREFIX_LEN
            and raw[0].isascii()
            and raw[0].isalpha()
            and raw[1] == ":"
        )
        or "\\" in raw
    )


def extract_file_metadata(path: Path | str) -> ContextMetadata:
    """Extract ContextMetadata from a local file path.

    Populates filename, file_size, creation_date, modification_date, resource_location,
    and sets is_local=True. Returns a clean fallback if file stats cannot be read.
    """
    if isinstance(path, str) and not path.strip():
        return ContextMetadata(
            filename="",
            file_size=0,
            creation_date="",
            modification_date="",
            resource_location="",
            file_format="",
            is_local=True,
        )

    file_path = Path(path)
    if isinstance(path, str) and _is_windows_style_path(path):
        win_path = PureWindowsPath(path)
        filename = win_path.name
        posix_path = win_path.as_posix()
        file_format = win_path.suffix.lower()
    else:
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
    except (OSError, ValueError):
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
