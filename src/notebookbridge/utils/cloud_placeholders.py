"""OneDrive and cloud-only file placeholder detection and bounded hydration."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable, Iterable
    from pathlib import Path

FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
_CLOUD_ATTRIBUTE_MASK = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)
UF_DATALESS = 0x40000000
_PLACEHOLDER_SUFFIX = ".onedrive_placeholder"


def is_macos_junk_path(path: Path) -> bool:
    """Return True for macOS archive metadata (__MACOSX dirs or ._* AppleDouble files)."""
    return path.name.startswith("._") or "__MACOSX" in path.parts


@dataclass(frozen=True)
class HydrationResult:
    """Structured outcome of attempting to hydrate a cloud-only placeholder."""

    path: Path
    hydrated: bool
    status: str
    message: str = ""
    error: OSError | None = None

    def __bool__(self) -> bool:
        return self.hydrated


@dataclass(frozen=True)
class SkippedFileEntry:
    """Structured plain-English reason describing why a selected file was skipped."""

    path: Path
    category: str
    reason: str
    retryable_placeholder: bool = False


@dataclass(frozen=True)
class FolderScanResult:
    """Result of scanning local paths/folders with cloud-placeholder filtering."""

    candidates: list[dict[str, Any]]
    skipped_placeholders: list[Path]
    skipped_reasons: tuple[SkippedFileEntry, ...] = ()


def format_skip_reason(path: Path, category: str, detail: str = "") -> str:  # noqa: PLR0911
    """Return a plain-English per-file skip reason with zero CLI hints or tracebacks."""
    suffix = path.suffix.lower()
    if category == "cloud_placeholder":
        return (
            "Cloud-only OneDrive placeholder is not downloaded locally. "
            "Download it or click Retry OneDrive downloads."
        )
    if category == "broken_symlink":
        return "Broken symbolic link points to a missing target."
    if category == "empty_file":
        return "File is empty (0 bytes) and contains no extractable text."
    if category == "permission_denied":
        return "Could not read file: permission denied. Check file permissions and try again."
    if category == "ocr_unavailable":
        return "OCR unavailable (install Tesseract OCR to read text from images)."
    if category == "unsupported_extension":
        if suffix == ".doc":
            return "Unsupported legacy Word format (.doc). Save as .docx to include it."
        return (
            f"Unsupported file format ({suffix or 'unknown'}). "
            "Convert to a supported document format to include it."
        )
    cleaned = " ".join(detail.splitlines()).strip()
    if "Traceback" in cleaned or "notebookbridge auth" in cleaned.lower():
        cleaned = ""
    if cleaned:
        return f"Could not read file: {cleaned}. Check the file and try again."
    return "Could not read file. Check the file format and permissions, then try again."


def is_cloud_only_placeholder(path: Path) -> bool:
    """Return True if *path* is an un-hydrated OneDrive/cloud-only placeholder."""
    if path.suffix.lower() == _PLACEHOLDER_SUFFIX:
        return True

    try:
        stat_result = path.stat()
    except (OSError, ValueError):
        return False

    file_attrs = int(getattr(stat_result, "st_file_attributes", 0) or 0)
    if file_attrs & _CLOUD_ATTRIBUTE_MASK:
        return True

    bsd_flags = int(getattr(stat_result, "st_flags", 0) or 0)
    return bool(bsd_flags & UF_DATALESS)


def _read_first_byte(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(1)


def _precheck_placeholder(
    path: Path,
    cancel_event: threading.Event | None,
    batch_deadline: float | None,
) -> HydrationResult | None:
    """Return an early HydrationResult if hydration should not be attempted."""
    if cancel_event is not None and cancel_event.is_set():
        return HydrationResult(
            path=path,
            hydrated=False,
            status="cancelled",
            message=f"Cancelled waiting for {path.name}.",
        )
    if batch_deadline is not None and time.monotonic() >= batch_deadline:
        return HydrationResult(
            path=path,
            hydrated=False,
            status="deadline_exceeded",
            message=f"Batch download deadline reached before {path.name}.",
        )
    if not is_cloud_only_placeholder(path):
        try:
            is_ready = path.is_file()
        except (OSError, ValueError) as exc:
            return HydrationResult(
                path=path,
                hydrated=False,
                status="error",
                message=f"Could not inspect {path.name}: {exc}",
                error=exc if isinstance(exc, OSError) else None,
            )
        return HydrationResult(
            path=path,
            hydrated=is_ready,
            status="hydrated" if is_ready else "missing",
            message="" if is_ready else f"File not found: {path.name}.",
        )
    if path.suffix.lower() == _PLACEHOLDER_SUFFIX:
        return HydrationResult(
            path=path,
            hydrated=False,
            status="placeholder",
            message=f"{path.name} is a cloud-only placeholder that is not downloaded yet.",
        )
    return None


def _run_hydration_read(
    path: Path,
    timeout_s: float,
    *,
    raise_on_error: bool,
) -> HydrationResult | None:
    """Execute a bounded read on a single worker thread; return failure result or None."""
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(_read_first_byte, path)
        future.result(timeout=max(0.01, timeout_s))
    except TimeoutError:
        return HydrationResult(
            path=path,
            hydrated=False,
            status="timeout",
            message=f"Timed out waiting for OneDrive to download {path.name}.",
        )
    except OSError as exc:
        if raise_on_error:
            raise
        return HydrationResult(
            path=path,
            hydrated=False,
            status="error",
            message=f"Could not download {path.name}: {exc}",
            error=exc,
        )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return None


def _verify_hydrated_file(path: Path, *, raise_on_error: bool) -> HydrationResult:
    """Confirm *path* is no longer a cloud placeholder and has non-zero size."""
    if is_cloud_only_placeholder(path):
        return HydrationResult(
            path=path,
            hydrated=False,
            status="timeout",
            message=f"OneDrive did not finish downloading {path.name}.",
        )
    try:
        is_ready = path.is_file() and path.stat().st_size > 0
    except (OSError, ValueError) as exc:
        if raise_on_error:
            raise
        return HydrationResult(
            path=path,
            hydrated=False,
            status="error",
            message=f"Could not verify {path.name} after download: {exc}",
            error=exc if isinstance(exc, OSError) else None,
        )
    return HydrationResult(
        path=path,
        hydrated=is_ready,
        status="hydrated" if is_ready else "incomplete",
        message="" if is_ready else f"{path.name} is still empty after download attempt.",
    )


def hydrate_cloud_placeholder_result(  # noqa: PLR0913
    path: Path,
    *,
    timeout_s: float = 15.0,
    cancel_event: threading.Event | None = None,
    progress_callback: Callable[[str], None] | None = None,
    batch_deadline: float | None = None,
    raise_on_error: bool = False,
) -> HydrationResult:
    """Attempt a bounded, cancellable read to hydrate a cloud placeholder."""
    precheck = _precheck_placeholder(path, cancel_event, batch_deadline)
    if precheck is not None:
        return precheck

    if progress_callback is not None:
        progress_callback(f"Waiting for OneDrive to finish downloading {path.name}...")

    effective_timeout = max(0.01, timeout_s)
    if batch_deadline is not None:
        remaining = batch_deadline - time.monotonic()
        if remaining <= 0:
            return HydrationResult(
                path=path,
                hydrated=False,
                status="deadline_exceeded",
                message=f"Batch download deadline reached before {path.name}.",
            )
        effective_timeout = max(0.01, min(effective_timeout, remaining))

    failure = _run_hydration_read(path, effective_timeout, raise_on_error=raise_on_error)
    if failure is not None:
        return failure

    if cancel_event is not None and cancel_event.is_set():
        return HydrationResult(
            path=path,
            hydrated=False,
            status="cancelled",
            message=f"Cancelled waiting for {path.name}.",
        )

    return _verify_hydrated_file(path, raise_on_error=raise_on_error)


def hydrate_cloud_placeholder(  # noqa: PLR0913
    path: Path,
    timeout_seconds: float = 15.0,
    *,
    timeout_s: float | None = None,
    cancel_event: threading.Event | None = None,
    progress_callback: Callable[[str], None] | None = None,
    batch_deadline: float | None = None,
    raise_on_error: bool = False,
) -> bool:
    """Attempt a bounded read to trigger OS cloud hydration; return True if hydrated."""
    resolved_timeout = timeout_s if timeout_s is not None else timeout_seconds
    result = hydrate_cloud_placeholder_result(
        path,
        timeout_s=resolved_timeout,
        cancel_event=cancel_event,
        progress_callback=progress_callback,
        batch_deadline=batch_deadline,
        raise_on_error=raise_on_error,
    )
    return result.hydrated


def _classify_skipped_entry(  # noqa: C901, PLR0911, PLR0912
    item: Path,
    *,
    attempt_hydration: bool,
    hydration_timeout: float,
) -> tuple[SkippedFileEntry | None, int]:
    """Classify *item* as skippable or return (None, file_size) if ready to import."""
    try:
        if item.is_symlink() and not item.exists():
            return (
                SkippedFileEntry(
                    path=item,
                    category="broken_symlink",
                    reason=format_skip_reason(item, "broken_symlink"),
                ),
                0,
            )
    except PermissionError:
        return (
            SkippedFileEntry(
                path=item,
                category="permission_denied",
                reason=format_skip_reason(item, "permission_denied"),
            ),
            0,
        )
    except (OSError, ValueError):
        return (
            SkippedFileEntry(
                path=item,
                category="unreadable",
                reason=format_skip_reason(item, "unreadable"),
            ),
            0,
        )

    try:
        is_regular_file = item.is_file()
    except PermissionError:
        return (
            SkippedFileEntry(
                path=item,
                category="permission_denied",
                reason=format_skip_reason(item, "permission_denied"),
            ),
            0,
        )
    except (OSError, ValueError):
        return (
            SkippedFileEntry(
                path=item,
                category="unreadable",
                reason=format_skip_reason(item, "unreadable"),
            ),
            0,
        )
    if not is_regular_file:
        return (
            SkippedFileEntry(
                path=item,
                category="not_a_file",
                reason="",
            ),
            0,
        )

    was_hydrated = False
    if is_cloud_only_placeholder(item):
        if attempt_hydration and hydrate_cloud_placeholder(item, timeout_seconds=hydration_timeout):
            was_hydrated = True
        else:
            return (
                SkippedFileEntry(
                    path=item,
                    category="cloud_placeholder",
                    reason=format_skip_reason(item, "cloud_placeholder"),
                    retryable_placeholder=True,
                ),
                0,
            )

    if item.suffix.lower() == ".doc":
        return (
            SkippedFileEntry(
                path=item,
                category="unsupported_extension",
                reason=format_skip_reason(item, "unsupported_extension"),
            ),
            0,
        )

    try:
        size = item.stat().st_size
    except PermissionError:
        return (
            SkippedFileEntry(
                path=item,
                category="permission_denied",
                reason=format_skip_reason(item, "permission_denied"),
            ),
            0,
        )
    except (OSError, ValueError):
        return (
            SkippedFileEntry(
                path=item,
                category="unreadable",
                reason=format_skip_reason(item, "unreadable"),
            ),
            0,
        )

    if size == 0 and not was_hydrated:
        return (
            SkippedFileEntry(
                path=item,
                category="empty_file",
                reason=format_skip_reason(item, "empty_file"),
            ),
            0,
        )

    return None, size


def scan_local_paths(
    paths: Iterable[Path],
    *,
    attempt_hydration: bool = False,
    hydration_timeout: float = 15.0,
) -> FolderScanResult:
    """Classify local files into hydrated candidates vs skipped files with plain-English reasons."""
    candidates: list[dict[str, Any]] = []
    skipped_placeholders: list[Path] = []
    skipped_reasons: list[SkippedFileEntry] = []

    for item in paths:
        if is_macos_junk_path(item):
            continue
        skip_entry, size = _classify_skipped_entry(
            item,
            attempt_hydration=attempt_hydration,
            hydration_timeout=hydration_timeout,
        )
        if skip_entry is not None:
            if skip_entry.category == "not_a_file":
                continue
            skipped_reasons.append(skip_entry)
            if skip_entry.retryable_placeholder:
                skipped_placeholders.append(item)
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
        skipped_reasons=tuple(skipped_reasons),
    )


def _iter_folder_entries(folder: Path, *, recursive: bool) -> list[Path]:
    """Enumerate folder entries while skipping __MACOSX/._* junk and unreadable dirs."""
    if not recursive:
        try:
            return sorted(entry for entry in folder.iterdir() if not is_macos_junk_path(entry))
        except (OSError, ValueError):
            return []

    collected: list[Path] = []
    stack: list[Path] = [folder]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir())
        except (OSError, ValueError):
            continue
        for entry in entries:
            if is_macos_junk_path(entry):
                continue
            collected.append(entry)
            try:
                if entry.is_dir() and not entry.is_symlink():
                    stack.append(entry)
            except (OSError, ValueError):
                continue
    return sorted(collected)


def scan_local_folder(
    folder: Path,
    *,
    recursive: bool = True,
    extensions: set[str] | None = None,
    attempt_hydration: bool = False,
    hydration_timeout: float = 15.0,
) -> FolderScanResult:
    """Scan *folder* for local files while skipping un-hydrated cloud placeholders."""
    try:
        if not folder.is_dir():
            return FolderScanResult(candidates=[], skipped_placeholders=[])
    except (OSError, ValueError):
        return FolderScanResult(candidates=[], skipped_placeholders=[])

    normalized_exts = (
        {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
        if extensions
        else None
    )

    matched_files: list[Path] = []
    for entry in _iter_folder_entries(folder, recursive=recursive):
        try:
            is_broken_link = entry.is_symlink() and not entry.exists()
        except (OSError, ValueError):
            is_broken_link = False
        if is_broken_link:
            matched_files.append(entry)
            continue
        try:
            is_regular_file = entry.is_file()
        except PermissionError:
            matched_files.append(entry)
            continue
        except (OSError, ValueError):
            continue
        if not is_regular_file:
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
