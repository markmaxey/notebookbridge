"""OneDrive and cloud-only file placeholder detection and bounded hydration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
_CLOUD_ATTRIBUTE_MASK = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)
UF_DATALESS = 0x40000000
_PLACEHOLDER_SUFFIX = ".onedrive_placeholder"


@dataclass(frozen=True)
class FolderScanResult:
    """Result of scanning local paths/folders with cloud-placeholder filtering."""

    candidates: list[dict[str, Any]]
    skipped_placeholders: list[Path]


def is_cloud_only_placeholder(path: Path) -> bool:
    """Return True if *path* is an un-hydrated OneDrive/cloud-only placeholder."""
    if path.suffix.lower() == _PLACEHOLDER_SUFFIX:
        return True

    try:
        stat_result = path.stat()
    except OSError:
        return False

    file_attrs = int(getattr(stat_result, "st_file_attributes", 0) or 0)
    if file_attrs & _CLOUD_ATTRIBUTE_MASK:
        return True

    bsd_flags = int(getattr(stat_result, "st_flags", 0) or 0)
    return bool(bsd_flags & UF_DATALESS)


def _read_first_byte(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(1)


def hydrate_cloud_placeholder(path: Path, timeout_seconds: float = 15.0) -> bool:
    """Attempt a bounded read to trigger OS cloud hydration; return True if hydrated."""
    if not is_cloud_only_placeholder(path):
        return path.is_file()

    if path.suffix.lower() == _PLACEHOLDER_SUFFIX:
        return False

    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(_read_first_byte, path)
        future.result(timeout=max(0.01, timeout_seconds))
    except (TimeoutError, OSError):
        return False
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    if is_cloud_only_placeholder(path):
        return False

    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def scan_local_paths(
    paths: Iterable[Path],
    *,
    attempt_hydration: bool = False,
    hydration_timeout: float = 15.0,
) -> FolderScanResult:
    """Classify local files into hydrated candidates vs skipped cloud placeholders."""
    candidates: list[dict[str, Any]] = []
    skipped_placeholders: list[Path] = []

    for item in paths:
        if not item.is_file():
            continue

        if is_cloud_only_placeholder(item):
            if attempt_hydration and hydrate_cloud_placeholder(
                item, timeout_seconds=hydration_timeout
            ):
                pass
            else:
                skipped_placeholders.append(item)
                continue

        try:
            size = item.stat().st_size
        except OSError:
            continue

        candidates.append(
            {
                "path": str(item),
                "name": item.name,
                "size": size,
                "origin_group": "local",
                "is_local": True,
            }
        )

    return FolderScanResult(
        candidates=candidates,
        skipped_placeholders=skipped_placeholders,
    )


def scan_local_folder(
    folder: Path,
    *,
    recursive: bool = True,
    extensions: set[str] | None = None,
    attempt_hydration: bool = False,
    hydration_timeout: float = 15.0,
) -> FolderScanResult:
    """Scan *folder* for local files while skipping un-hydrated cloud placeholders."""
    if not folder.is_dir():
        return FolderScanResult(candidates=[], skipped_placeholders=[])

    normalized_exts = (
        {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
        if extensions
        else None
    )

    iterator = folder.rglob("*") if recursive else folder.iterdir()
    matched_files: list[Path] = []
    for entry in sorted(iterator):
        if not entry.is_file():
            continue
        if (
            normalized_exts is not None
            and entry.suffix.lower() not in normalized_exts
            and not is_cloud_only_placeholder(entry)
        ):
            continue
        matched_files.append(entry)

    return scan_local_paths(
        matched_files,
        attempt_hydration=attempt_hydration,
        hydration_timeout=hydration_timeout,
    )
