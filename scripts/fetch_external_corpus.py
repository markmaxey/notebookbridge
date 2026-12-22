#!/usr/bin/env python3
"""Fetch and verify external golden corpus fixtures from a pinned manifest.

This script uses only the Python standard library and enforces:
- HTTPS-only URLs (including redirect targets)
- Safe relative filenames with no path traversal
- Streaming downloads bounded by per-file and total byte caps
- Atomic writes via temp file + Path.replace (os.replace)
- SHA-256 verification when hashes are pinned in the manifest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from http.client import HTTPMessage
    from typing import IO

SCHEMA_VERSION = 1
DEFAULT_MANIFEST_PATH = Path("tests/fixtures/external_corpus/manifest.json")
DEFAULT_CACHE_DIR_ENV = "NOTEBOOKBRIDGE_EXTERNAL_CORPUS_DIR"
DEFAULT_CACHE_DIR = ".cache/external_corpus"
DEFAULT_MAX_FILE_BYTES = 10_485_760
DEFAULT_MAX_TOTAL_BYTES = 157_286_400
DEFAULT_TIMEOUT_SECONDS = 30.0
VALID_CATEGORIES: tuple[str, ...] = ("nominal", "edge", "exceptional")
REQUIRED_ENTRY_KEYS: tuple[str, ...] = (
    "id",
    "source",
    "category",
    "format",
    "filename",
    "url",
    "license",
    "sha256",
    "size_bytes",
    "bug_class",
    "expectations",
)
CHUNK_SIZE = 65_536
SHA256_HEX_LENGTH = 64


@dataclass(frozen=True)
class FetchResult:
    """Summary of a fetch_entries execution."""

    downloaded: list[str] = field(default_factory=list)
    reused: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    total_bytes: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _DownloadOptions:
    """Per-request bounds and verification options."""

    max_file_bytes: int
    remaining_total_bytes: int
    timeout: float
    verify_pinned_hash: bool


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects that downgrade or leave HTTPS."""

    def redirect_request(  # noqa: PLR0913
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        url_error = _validate_https_url(newurl)
        if url_error is not None:
            reason = f"Blocked redirect target: {url_error}"
            raise urllib.error.URLError(reason)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _is_int(value: object) -> bool:
    """Return True if value is an int and not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_sha256(value: str) -> bool:
    """Return True if value is a 64-character hexadecimal string."""
    if len(value) != SHA256_HEX_LENGTH:
        return False
    return all(ch in "0123456789abcdefABCDEF" for ch in value)


def _validate_https_url(url: str) -> str | None:
    """Return an error message if url is not a valid HTTPS URL, else None."""
    if not isinstance(url, str) or not url.strip():
        return "URL must be a non-empty string"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https":
        return f"URL must use https scheme: {url}"
    if not parsed.netloc:
        return f"URL must include a hostname: {url}"
    return None


def _validate_safe_filename(filename: str) -> str | None:
    """Return an error message if filename is unsafe or escapes cache_dir."""
    error: str | None = None
    if not isinstance(filename, str) or not filename.strip():
        error = "filename must be a non-empty string"
    elif "\x00" in filename:
        error = f"filename contains null byte: {filename!r}"
    elif "\\" in filename:
        error = f"filename must use forward slashes only: {filename}"
    else:
        path = Path(filename)
        if path.is_absolute():
            error = f"filename must be relative: {filename}"
        elif not path.parts or filename == ".":
            error = f"filename must reference a file path: {filename}"
        elif ".." in path.parts:
            error = f"filename must not contain '..': {filename}"
    return error


def _normalize_format(ext: str) -> str:
    """Normalize a file format extension to lowercase with a leading dot."""
    cleaned = ext.strip().lower()
    if cleaned and not cleaned.startswith("."):
        return f".{cleaned}"
    return cleaned


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    """Load and parse a manifest JSON file."""
    raw = manifest_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        msg = f"Manifest root must be a JSON object: {manifest_path}"
        raise TypeError(msg)
    return data


def _validate_entry_metadata(entry: dict[str, Any], prefix: str) -> list[str]:
    """Validate string, category, format, filename, and URL fields of an entry."""
    errors = [
        f"{prefix}: {str_key} must be a string"
        for str_key in ("source", "license", "bug_class")
        if not isinstance(entry[str_key], str)
    ]

    category = entry["category"]
    if category not in VALID_CATEGORIES:
        allowed = ", ".join(VALID_CATEGORIES)
        errors.append(f"{prefix}: invalid category {category!r}; expected one of {allowed}")

    fmt = entry["format"]
    if not isinstance(fmt, str) or not fmt.strip():
        errors.append(f"{prefix}: format must be a non-empty string")

    filename_error = _validate_safe_filename(entry["filename"])
    if filename_error is not None:
        errors.append(f"{prefix}: {filename_error}")

    url_error = _validate_https_url(entry["url"])
    if url_error is not None:
        errors.append(f"{prefix}: {url_error}")

    return errors


def _validate_entry_integrity(
    entry: dict[str, Any],
    prefix: str,
    max_file_bytes: int | None,
) -> list[str]:
    """Validate optional sha256 and size_bytes fields of an entry."""
    errors: list[str] = []
    sha256 = entry["sha256"]
    if sha256 is not None and (not isinstance(sha256, str) or not _is_valid_sha256(sha256)):
        errors.append(f"{prefix}: sha256 must be null or a 64-character hex string")

    size_bytes = entry["size_bytes"]
    if size_bytes is not None:
        if not _is_int(size_bytes) or size_bytes < 0:
            errors.append(f"{prefix}: size_bytes must be null or a non-negative integer")
        elif max_file_bytes is not None and size_bytes > max_file_bytes:
            errors.append(
                f"{prefix}: size_bytes ({size_bytes}) exceeds max_file_bytes ({max_file_bytes})"
            )
    return errors


def _validate_entry(
    entry: object,
    index: int,
    seen_ids: set[str],
    max_file_bytes: int | None,
) -> list[str]:
    """Validate a single manifest entry dict and return error messages."""
    prefix = f"entries[{index}]"
    if not isinstance(entry, dict):
        return [f"{prefix}: entry must be an object"]

    missing = [key for key in REQUIRED_ENTRY_KEYS if key not in entry]
    if missing:
        return [f"{prefix}: missing required keys: {', '.join(missing)}"]

    errors: list[str] = []
    entry_id = entry["id"]
    if not isinstance(entry_id, str) or not entry_id.strip():
        errors.append(f"{prefix}: id must be a non-empty string")
    elif entry_id in seen_ids:
        errors.append(f"{prefix}: duplicate id '{entry_id}'")
    else:
        seen_ids.add(entry_id)
        prefix = f"entries[{index}] ({entry_id})"

    errors.extend(_validate_entry_metadata(entry, prefix))
    errors.extend(_validate_entry_integrity(entry, prefix, max_file_bytes))
    return errors


def _validate_manifest_limits(manifest: dict[str, Any]) -> tuple[list[str], int | None]:
    """Validate top-level byte limit fields and return (errors, max_file_bytes)."""
    errors: list[str] = []
    max_file_bytes: int | None = DEFAULT_MAX_FILE_BYTES

    if "max_file_bytes" in manifest:
        value = manifest["max_file_bytes"]
        if not _is_int(value) or value <= 0:
            errors.append("max_file_bytes must be a positive integer")
            max_file_bytes = None
        else:
            max_file_bytes = value

    if "max_total_bytes" in manifest:
        value = manifest["max_total_bytes"]
        if not _is_int(value) or value <= 0:
            errors.append("max_total_bytes must be a positive integer")

    return errors, max_file_bytes


def validate_manifest(manifest: dict[str, Any]) -> list[str]:
    """Validate manifest schema, unique IDs, safe filenames, and HTTPS URLs."""
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest must be a JSON object"]

    schema_version = manifest.get("schema_version")
    if not _is_int(schema_version) or schema_version != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}, got {schema_version!r}")

    for env_key in ("cache_dir_env", "default_cache_dir"):
        if env_key in manifest:
            value = manifest[env_key]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{env_key} must be a non-empty string")

    limit_errors, max_file_bytes = _validate_manifest_limits(manifest)
    errors.extend(limit_errors)

    entries = manifest.get("entries")
    if not isinstance(entries, list):
        errors.append("entries must be a list")
        return errors

    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        errors.extend(_validate_entry(entry, index, seen_ids, max_file_bytes))

    return errors


def resolve_cache_dir(manifest: dict[str, Any], override: Path | None = None) -> Path:
    """Resolve the cache directory from CLI override, env var, or manifest default."""
    if override is not None:
        return override
    env_var = str(manifest.get("cache_dir_env", DEFAULT_CACHE_DIR_ENV))
    env_value = os.environ.get(env_var)
    if env_value:
        return Path(env_value)
    return Path(str(manifest.get("default_cache_dir", DEFAULT_CACHE_DIR)))


def resolve_entry_path(cache_dir: Path, filename: str) -> Path:
    """Resolve a manifest entry filename safely inside cache_dir."""
    filename_error = _validate_safe_filename(filename)
    if filename_error is not None:
        raise ValueError(filename_error)

    cache_root = cache_dir.resolve()
    candidate = (cache_root / filename).resolve()
    if candidate == cache_root or not candidate.is_relative_to(cache_root):
        msg = f"filename escapes cache directory: {filename}"
        raise ValueError(msg)
    return candidate


def _hash_and_measure_file(path: Path) -> tuple[str, int]:
    """Stream a file to compute its lowercase SHA-256 hex digest and byte size."""
    hasher = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
            total += len(chunk)
    return hasher.hexdigest(), total


def compute_sha256(path: Path) -> str:
    """Compute the lowercase SHA-256 hex digest of a file."""
    digest, _ = _hash_and_measure_file(path)
    return digest


def _filter_entries(
    entries: list[dict[str, Any]],
    categories: list[str] | None,
    formats: list[str] | None,
) -> list[dict[str, Any]]:
    """Filter manifest entries by optional category and format lists."""
    category_set = set(categories) if categories else None
    format_set = {_normalize_format(fmt) for fmt in formats} if formats else None

    selected: list[dict[str, Any]] = []
    for entry in entries:
        if category_set is not None and entry["category"] not in category_set:
            continue
        if format_set is not None and _normalize_format(entry["format"]) not in format_set:
            continue
        selected.append(entry)
    return selected


def verify_cached_entries(
    entries: list[dict[str, Any]],
    cache_dir: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
) -> list[str]:
    """Verify cached files exist, respect size caps, and match pinned SHA-256."""
    errors: list[str] = []
    total_bytes = 0

    for entry in entries:
        entry_id = str(entry["id"])
        try:
            target = resolve_entry_path(cache_dir, entry["filename"])
        except ValueError as exc:
            errors.append(f"{entry_id}: {exc}")
            continue

        if not target.is_file():
            errors.append(f"{entry_id}: missing cached file: {target}")
            continue

        digest, size_bytes = _hash_and_measure_file(target)
        if size_bytes > max_file_bytes:
            errors.append(
                f"{entry_id}: size {size_bytes} exceeds max_file_bytes {max_file_bytes}: {target}"
            )
            continue

        total_bytes += size_bytes
        if total_bytes > max_total_bytes:
            errors.append(
                f"{entry_id}: cumulative size {total_bytes} exceeds "
                f"max_total_bytes {max_total_bytes}"
            )

        expected_sha256 = entry.get("sha256")
        if expected_sha256 is not None and digest != expected_sha256.lower():
            errors.append(
                f"{entry_id}: sha256 mismatch (expected {expected_sha256.lower()}, got {digest})"
            )

    return errors


def _download_entry_atomic(
    entry: dict[str, Any],
    target: Path,
    options: _DownloadOptions,
) -> tuple[str, int]:
    """Download one HTTPS entry to a temp file and atomically replace target."""
    url = str(entry["url"])
    url_error = _validate_https_url(url)
    if url_error is not None:
        raise ValueError(url_error)

    target.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(_HttpsOnlyRedirectHandler())
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "notebookbridge-external-corpus-fetcher/1.0"},
    )

    temp_path: Path | None = None
    hasher = hashlib.sha256()
    bytes_written = 0
    try:
        with opener.open(request, timeout=options.timeout) as response:
            final_url = response.geturl()
            final_error = _validate_https_url(final_url)
            if final_error is not None:
                msg = f"Non-HTTPS final URL: {final_error}"
                raise ValueError(msg)

            with tempfile.NamedTemporaryFile(
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                temp_path = Path(tmp_file.name)
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    bytes_written += len(chunk)
                    if bytes_written > options.max_file_bytes:
                        msg = (
                            f"download exceeds max_file_bytes ({options.max_file_bytes}) "
                            f"for {entry['id']}"
                        )
                        raise ValueError(msg)
                    if bytes_written > options.remaining_total_bytes:
                        msg = (
                            f"download exceeds max_total_bytes budget "
                            f"({options.remaining_total_bytes} bytes left) for {entry['id']}"
                        )
                        raise ValueError(msg)
                    hasher.update(chunk)
                    tmp_file.write(chunk)

        digest = hasher.hexdigest()
        expected_sha256 = entry.get("sha256")
        if (
            options.verify_pinned_hash
            and expected_sha256 is not None
            and digest != expected_sha256.lower()
        ):
            msg = f"sha256 mismatch (expected {expected_sha256.lower()}, got {digest})"
            raise ValueError(msg)

        temp_path.replace(target)
        temp_path = None
        return digest, bytes_written
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _write_manifest_atomic(manifest_path: Path, manifest: dict[str, Any]) -> None:
    """Atomically write updated manifest JSON to disk."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(manifest, indent=2) + "\n"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=manifest_path.parent,
            prefix=f".{manifest_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            temp_path = Path(tmp_file.name)
            tmp_file.write(serialized)
        temp_path.replace(manifest_path)
        temp_path = None
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _maybe_update_entry_hash(
    entry: dict[str, Any],
    digest: str,
    size_bytes: int,
    *,
    update_hashes: bool,
) -> bool:
    """Update entry sha256 and size_bytes in place when update_hashes is enabled."""
    if not update_hashes:
        return False
    if entry.get("sha256") == digest and entry.get("size_bytes") == size_bytes:
        return False
    entry["sha256"] = digest
    entry["size_bytes"] = size_bytes
    return True


def _validate_cached_entry(
    entry: dict[str, Any],
    target: Path,
    options: _DownloadOptions,
) -> tuple[str | None, int, str | None]:
    """Check a cached file against size and hash constraints.

    Returns (digest, size_bytes, error_message).
    """
    entry_id = str(entry["id"])
    digest, size_bytes = _hash_and_measure_file(target)
    if size_bytes > options.max_file_bytes:
        msg = (
            f"{entry_id}: cached file size {size_bytes} exceeds "
            f"max_file_bytes {options.max_file_bytes}"
        )
        return None, 0, msg
    if size_bytes > options.remaining_total_bytes:
        msg = (
            f"{entry_id}: cached file size {size_bytes} exceeds "
            f"remaining max_total_bytes budget ({options.remaining_total_bytes})"
        )
        return None, 0, msg
    expected_sha256 = entry.get("sha256")
    if (
        options.verify_pinned_hash
        and expected_sha256 is not None
        and digest != expected_sha256.lower()
    ):
        msg = (
            f"{entry_id}: cached sha256 mismatch (expected {expected_sha256.lower()}, got {digest})"
        )
        return None, 0, msg
    return digest, size_bytes, None


def fetch_entries(  # noqa: PLR0913
    entries: list[dict[str, Any]],
    cache_dir: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    update_hashes: bool = False,
) -> FetchResult:
    """Fetch missing entries, verify cached entries, and optionally update hashes."""
    downloaded: list[str] = []
    reused: list[str] = []
    updated: list[str] = []
    errors: list[str] = []
    total_bytes = 0

    for entry in entries:
        entry_id = str(entry["id"])
        try:
            target = resolve_entry_path(cache_dir, entry["filename"])
        except ValueError as exc:
            errors.append(f"{entry_id}: {exc}")
            continue

        options = _DownloadOptions(
            max_file_bytes=max_file_bytes,
            remaining_total_bytes=max_total_bytes - total_bytes,
            timeout=timeout,
            verify_pinned_hash=not update_hashes,
        )

        if target.is_file():
            digest, size_bytes, error = _validate_cached_entry(entry, target, options)
            if error is not None or digest is None:
                errors.append(error or f"{entry_id}: cached validation failed")
                continue
            reused.append(entry_id)
        else:
            try:
                digest, size_bytes = _download_entry_atomic(entry, target, options)
            except (OSError, ValueError, urllib.error.URLError) as exc:
                errors.append(f"{entry_id}: download failed: {exc}")
                continue
            downloaded.append(entry_id)

        total_bytes += size_bytes
        if _maybe_update_entry_hash(entry, digest, size_bytes, update_hashes=update_hashes):
            updated.append(entry_id)

    return FetchResult(
        downloaded=downloaded,
        reused=reused,
        updated=updated,
        total_bytes=total_bytes,
        errors=errors,
    )


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Fetch and verify external golden corpus fixtures from manifest.json."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help=f"Path to manifest.json (default: {DEFAULT_MANIFEST_PATH})",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help=(
            "Directory for cached corpus files "
            f"(default: env {DEFAULT_CACHE_DIR_ENV} or {DEFAULT_CACHE_DIR})"
        ),
    )
    parser.add_argument(
        "--category",
        action="append",
        choices=VALID_CATEGORIES,
        default=None,
        help="Filter by category (repeatable; default: all)",
    )
    parser.add_argument(
        "--format",
        dest="formats",
        action="append",
        default=None,
        help="Filter by file extension, e.g. .pdf (repeatable; default: all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate manifest and print summary without network access",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify cached files exist, fit size caps, and match pinned sha256",
    )
    parser.add_argument(
        "--update-hashes",
        action="store_true",
        help="Download missing/selected files and write computed sha256/size_bytes to manifest",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Per-request timeout in seconds (default: {int(DEFAULT_TIMEOUT_SECONDS)})",
    )
    return parser


def _execute_mode(
    args: argparse.Namespace,
    manifest: dict[str, Any],
    selected: list[dict[str, Any]],
    cache_dir: Path,
) -> int:
    """Execute dry-run, verify-only, or fetch mode on a validated manifest."""
    max_file_bytes = int(manifest.get("max_file_bytes", DEFAULT_MAX_FILE_BYTES))
    max_total_bytes = int(manifest.get("max_total_bytes", DEFAULT_MAX_TOTAL_BYTES))

    if args.dry_run:
        pinned = sum(1 for entry in selected if entry.get("sha256") is not None)
        print(
            f"OK: manifest valid; {len(selected)}/{len(manifest['entries'])} entries selected "
            f"({pinned} pinned); cache_dir={cache_dir}; "
            f"max_file_bytes={max_file_bytes}; max_total_bytes={max_total_bytes}"
        )
        return 0

    if args.verify_only:
        verify_errors = verify_cached_entries(
            selected,
            cache_dir,
            max_file_bytes=max_file_bytes,
            max_total_bytes=max_total_bytes,
        )
        if verify_errors:
            print(f"ERROR: verification failed ({len(verify_errors)}):", file=sys.stderr)
            for error in verify_errors:
                print(f"  - {error}", file=sys.stderr)
            return 1
        print(f"OK: verified {len(selected)} cached entries in {cache_dir}")
        return 0

    result = fetch_entries(
        selected,
        cache_dir,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
        timeout=args.timeout,
        update_hashes=args.update_hashes,
    )
    if args.update_hashes and result.updated:
        _write_manifest_atomic(args.manifest, manifest)

    if result.errors:
        print(f"ERROR: fetch completed with {len(result.errors)} error(s):", file=sys.stderr)
        for error in result.errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(
        f"OK: downloaded={len(result.downloaded)} reused={len(result.reused)} "
        f"updated={len(result.updated)} total_bytes={result.total_bytes} "
        f"cache_dir={cache_dir}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for fetching and verifying external corpus fixtures."""
    args = _build_parser().parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        print("ERROR: --timeout must be a finite number greater than 0", file=sys.stderr)
        return 1

    try:
        manifest = load_manifest(args.manifest)
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        print(f"ERROR: failed to load manifest {args.manifest}: {exc}", file=sys.stderr)
        return 1

    validation_errors = validate_manifest(manifest)
    if validation_errors:
        print(f"ERROR: manifest validation failed ({len(validation_errors)}):", file=sys.stderr)
        for error in validation_errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    cache_dir = resolve_cache_dir(manifest, args.cache_dir)
    selected = _filter_entries(manifest["entries"], args.category, args.formats)
    return _execute_mode(args, manifest, selected, cache_dir)


if __name__ == "__main__":
    raise SystemExit(main())
