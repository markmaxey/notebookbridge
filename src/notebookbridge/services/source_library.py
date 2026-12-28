"""SourceLibraryService: Uncompacted Source Library indexer, YAML frontmatter, and CAS blobs."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import threading
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import yaml

from notebookbridge.adapters.atomic_json_state import (
    _open_read_with_retry,
    atomic_replace_with_retry,
    get_path_lock,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    HASH_HEX_REGEX,
    BlobMetadataRecord,
    ContentHash,
    ContextMetadata,
    SourceDocument,
    sanitize_notebook_slug,
)
from notebookbridge.domain.models import (
    SourceLibraryEntry as _BaseSourceLibraryEntry,
)
from notebookbridge.domain.state import normalize_source_id_key
from notebookbridge.services.sync_ledger import SyncLedgerEntry
from notebookbridge.utils.cloud_placeholders import is_macos_junk_path

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.services.sync_ledger import SyncLedgerService, SyncMappingLedger

__all__ = [
    "SCAN_CACHE_SCHEMA_VERSION",
    "BlobMetadataRecord",
    "BlobRefcountRecord",
    "SourceFilterCriteria",
    "SourceLibraryEntry",
    "SourceLibraryService",
    "classify_entry_content_type",
    "classify_entry_origin",
    "validate_library_folder_name",
]

logger = logging.getLogger(__name__)

SCAN_CACHE_SCHEMA_VERSION = 1
SCAN_CACHE_FILENAME = "scan_cache.json"
FORBIDDEN_FOLDER_CHARS = frozenset('<>:"|?*')
SHA256_HEX_LENGTH = 64
ISO_DATE_ONLY_LENGTH = 10
FRONTMATTER_OPEN_RE = re.compile(r"^---[ \t]*\r?\n")
FRONTMATTER_CLOSE_RE = re.compile(r"^(?:---|\.\.\.)[ \t]*\r?$", re.MULTILINE)


@dataclass(frozen=True)
class SourceLibraryEntry(_BaseSourceLibraryEntry):
    """SourceLibraryEntry extended with extraction fidelity and scan-cache metadata."""

    extraction_quality: str = ""
    fidelity_warnings: tuple[str, ...] = ()
    cache_status: str = ""
    file_sha256: str = ""
    file_size: int = 0
    file_mtime_ns: int = 0

    def __post_init__(self) -> None:
        super().__post_init__()
        if isinstance(self.fidelity_warnings, list):
            object.__setattr__(self, "fidelity_warnings", tuple(self.fidelity_warnings))


def _extract_fidelity_warnings(val: object) -> tuple[str, ...]:
    """Safely extract normalized fidelity warning strings from frontmatter metadata."""
    if isinstance(val, list | tuple):
        return tuple(str(item).strip() for item in val if str(item).strip())
    if isinstance(val, str) and val.strip():
        return (val.strip(),)
    return ()


def validate_library_folder_name(name: str) -> str:
    """Validate relative library folder name, rejecting traversal and invalid characters."""
    if not name or not name.strip():
        return ""
    cleaned = name.strip()
    if "\x00" in cleaned or any(c in FORBIDDEN_FOLDER_CHARS for c in cleaned):
        msg = "Folder name contains unsupported characters"
        raise ValidationError(msg)
    norm = cleaned.replace("\\", "/")
    segments = [s for s in norm.split("/") if s]
    if any(s == ".." for s in segments):
        msg = "Folder name contains unsupported characters"
        raise ValidationError(msg)
    return "/".join(segments)


def _extract_tags(val: object) -> list[str]:
    """Safely extract list of string tags from unknown object."""
    if isinstance(val, list | tuple):
        return [str(item) for item in val]
    return []


def _extract_int(val: object) -> int:
    """Safely extract integer value from unknown object."""
    if isinstance(val, bool):
        return 0
    if isinstance(val, int):
        return val
    if isinstance(val, str) and val.isascii() and val.isdigit():
        return int(val)
    return 0


def _strip_single_newline(text: str) -> str:
    """Strip a single leading CRLF or LF if present."""
    if text.startswith("\r\n"):
        return text[2:]
    if text.startswith("\n"):
        return text[1:]
    return text


def _split_frontmatter(raw_text: str) -> tuple[dict[str, object], str]:
    """Split raw markdown text into frontmatter dict and body text.

    Handles leading UTF-8 BOM, empty frontmatter blocks, and YAML quoted or
    block scalars containing '---' or '...' lines.
    """
    text = raw_text.lstrip("\ufeff")
    open_match = FRONTMATTER_OPEN_RE.match(text)
    if not open_match:
        return {}, raw_text

    rest = text[open_match.end() :]
    first_body: str | None = None

    for close_match in FRONTMATTER_CLOSE_RE.finditer(rest):
        fm_raw = rest[: close_match.start()]
        body = _strip_single_newline(rest[close_match.end() :])
        if first_body is None:
            first_body = body

        if not fm_raw.strip():
            return {}, body

        try:
            data = yaml.safe_load(fm_raw)
        except (yaml.YAMLError, ValueError, TypeError):
            continue

        if isinstance(data, dict):
            return data, body
        return {}, raw_text if isinstance(data, str) else body

    if first_body is not None:
        return {}, first_body
    return {}, raw_text


def _parse_iso_datetime(value: str) -> datetime | None:
    """Parse an ISO-8601 date or datetime string safely; return None if unparseable."""
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    with suppress(ValueError):
        return datetime.fromisoformat(cleaned)
    return None


def _align_tz(dt_a: datetime, dt_b: datetime) -> tuple[datetime, datetime]:
    """Ensure both datetimes are comparable (promote naive to UTC when paired with aware)."""
    if (dt_a.tzinfo is None) != (dt_b.tzinfo is None):
        if dt_a.tzinfo is None:
            dt_a = dt_a.replace(tzinfo=UTC)
        if dt_b.tzinfo is None:
            dt_b = dt_b.replace(tzinfo=UTC)
    return dt_a, dt_b


def _is_before(ts: str, start: str) -> bool:
    """Return True if timestamp ts is strictly before start boundary."""
    if not ts:
        return True
    ts_dt = _parse_iso_datetime(ts)
    start_dt = _parse_iso_datetime(start)
    if ts_dt is not None and start_dt is not None:
        ts_dt, start_dt = _align_tz(ts_dt, start_dt)
        return ts_dt < start_dt
    return ts[: len(start)] < start


def _is_after(ts: str, end: str) -> bool:
    """Return True if timestamp ts is strictly after end boundary."""
    if not ts:
        return True
    ts_dt = _parse_iso_datetime(ts)
    end_dt = _parse_iso_datetime(end)
    if ts_dt is not None and end_dt is not None:
        if len(end.strip()) == ISO_DATE_ONLY_LENGTH:
            end_dt = end_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        ts_dt, end_dt = _align_tz(ts_dt, end_dt)
        return ts_dt > end_dt
    return ts[: len(end)] > end


@dataclass(frozen=True)
class SourceFilterCriteria:
    """Filter and sort criteria for querying SourceLibraryEntry records."""

    query: str = ""
    original_start: str | None = None
    original_end: str | None = None
    processed_start: str | None = None
    processed_end: str | None = None
    location_prefix: str = ""
    content_type: str = ""
    origins: tuple[str, ...] = ()
    content_types: tuple[str, ...] = ()
    linked_notebook: str = ""
    sort_by: Literal[
        "title",
        "original_timestamp",
        "processed_timestamp",
        "word_count",
        "original_content_type",
    ] = "processed_timestamp"
    descending: bool = True


@dataclass(frozen=True)
class BlobRefcountRecord:
    """Active reference count and lifecycle record for a CAS body blob."""

    sha256: str
    refcount: int
    tombstoned: bool
    blob_path: Path
    meta_path: Path


def _collect_vacuum_target_hashes(
    blobs_dir: Path,
    source_ids: Sequence[str],
    active_ledger: SyncMappingLedger,
) -> set[str]:
    """Collect candidate sha256 blob hashes for vacuuming."""
    target_hashes: set[str] = set()
    if source_ids:
        source_id_set = set(source_ids)
        for entry in active_ledger.entries.values():
            if entry.source_id in source_id_set and HASH_HEX_REGEX.match(entry.content_hash):
                target_hashes.add(entry.content_hash)

        for f in blobs_dir.glob("*.meta.json"):
            sha256 = f.name[:-10]
            with suppress(json.JSONDecodeError, UnicodeDecodeError, OSError, ValueError):
                meta_raw = json.loads(_open_read_with_retry(f, encoding="utf-8"))
                if not isinstance(meta_raw, dict):
                    continue
                raw_meta = meta_raw.get("metadata")
                meta = raw_meta if isinstance(raw_meta, dict) else {}
                if (
                    meta.get("source_id") in source_id_set
                    or meta_raw.get("title") in source_id_set
                    or sha256 in source_id_set
                ):
                    target_hashes.add(sha256)
    else:
        for f in blobs_dir.iterdir():
            if (
                f.is_file()
                and not f.name.endswith(".meta.json")
                and len(f.name) == SHA256_HEX_LENGTH
            ):
                target_hashes.add(f.name)
    return target_hashes


def _is_range_inverted(start: str, end: str) -> bool:
    """Return True if start boundary represents a strictly later instant than end boundary."""
    start_dt = _parse_iso_datetime(start)
    end_dt = _parse_iso_datetime(end)
    if start_dt is not None and end_dt is not None:
        if len(end.strip()) == ISO_DATE_ONLY_LENGTH:
            end_dt = end_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        start_dt, end_dt = _align_tz(start_dt, end_dt)
        return start_dt > end_dt
    return start > end


def _validate_date_ranges(criteria: SourceFilterCriteria) -> None:
    """Validate that filter start boundaries do not exceed end boundaries."""
    if (
        criteria.original_start
        and criteria.original_end
        and _is_range_inverted(criteria.original_start, criteria.original_end)
    ):
        msg = (
            f"original_start ({criteria.original_start}) cannot be greater than "
            f"original_end ({criteria.original_end})"
        )
        raise ValidationError(msg)

    if (
        criteria.processed_start
        and criteria.processed_end
        and _is_range_inverted(criteria.processed_start, criteria.processed_end)
    ):
        msg = (
            f"processed_start ({criteria.processed_start}) cannot be greater than "
            f"processed_end ({criteria.processed_end})"
        )
        raise ValidationError(msg)


def _matches_query(entry: SourceLibraryEntry, query_str: str) -> bool:
    """Check literal case-insensitive substring match across entry metadata and content."""
    if (
        query_str in entry.title.lower()
        or query_str in entry.source_id.lower()
        or query_str in entry.author.lower()
        or any(query_str in t.lower() for t in entry.tags)
        or query_str in entry.original_source_location.lower()
    ):
        return True
    try:
        return query_str in _open_read_with_retry(entry.path, encoding="utf-8").lower()
    except (OSError, UnicodeDecodeError):
        return False


def _matches_timestamps(entry: SourceLibraryEntry, criteria: SourceFilterCriteria) -> bool:
    """Check if entry timestamps fall within criteria boundaries."""
    if criteria.original_start and _is_before(entry.original_timestamp, criteria.original_start):
        return False
    if criteria.original_end and _is_after(entry.original_timestamp, criteria.original_end):
        return False
    if criteria.processed_start and _is_before(entry.processed_timestamp, criteria.processed_start):
        return False
    return not (
        criteria.processed_end and _is_after(entry.processed_timestamp, criteria.processed_end)
    )


def classify_entry_origin(entry: SourceLibraryEntry) -> str:
    """Classify a SourceLibraryEntry into a canonical origin category."""
    loc = entry.original_source_location.lower().strip()
    if any(token in loc for token in ("imap://", "mailto:", "email:", "@")):
        return "email"
    if any(
        token in loc
        for token in ("onedrive", "gdrive", "google drive", "dropbox", "icloud", "cloud://")
    ):
        return "cloud_drive"
    if any(
        token in loc
        for token in ("youtube.com", "youtu.be", "spotify.com", "podcast", "media://", "audio://")
    ):
        return "media"
    if loc.startswith(("http://", "https://")):
        return "web"
    return "local_folder"


def classify_entry_content_type(entry: SourceLibraryEntry) -> str:  # noqa: PLR0911
    """Classify a SourceLibraryEntry into a canonical content-type bucket."""
    ct = entry.original_content_type.lower().strip()
    if "mixed" in ct or "bundle" in ct:
        return "mixed_bundle"
    if "pdf" in ct:
        return "pdf"
    if any(token in ct for token in ("markdown", ".md", "md")):
        return "markdown"
    if any(token in ct for token in ("office", "doc", "docx", "pptx", "xlsx", "word", "excel")):
        return "office"
    if any(token in ct for token in ("html", "web", "url", "article", "webpage")):
        return "web_html"
    if any(token in ct for token in ("audio", "transcript", "mp3", "wav", "m4a", "mp4", "media")):
        return "audio_transcript"
    return ct or "markdown"


def _matches_facets(entry: SourceLibraryEntry, criteria: SourceFilterCriteria) -> bool:
    """Check location prefix, content type, origins, content_types, and linked notebook."""
    loc = criteria.location_prefix.lower().strip()
    if loc:
        loc_match = (
            entry.original_source_location.lower().startswith(loc)
            or loc in entry.original_source_location.lower()
            or loc in str(entry.path).lower()
        )
        if not loc_match:
            return False

    ct = criteria.content_type.lower().strip()
    if ct and (
        ct != entry.original_content_type.lower() and ct not in entry.original_content_type.lower()
    ):
        return False

    if criteria.origins:
        allowed_origins = {o.lower().strip() for o in criteria.origins if o.strip()}
        if allowed_origins and classify_entry_origin(entry) not in allowed_origins:
            return False

    if criteria.content_types:
        allowed_types = {t.lower().strip() for t in criteria.content_types if t.strip()}
        if allowed_types:
            entry_bucket = classify_entry_content_type(entry)
            raw_ct = entry.original_content_type.lower().strip()
            if entry_bucket not in allowed_types and raw_ct not in allowed_types:
                return False

    nb = criteria.linked_notebook.lower().strip()
    return not (nb and not any(nb == n.lower() or nb in n.lower() for n in entry.linked_notebooks))


def _matches_criteria(entry: SourceLibraryEntry, criteria: SourceFilterCriteria) -> bool:
    """Return True if entry satisfies all active filter criteria."""
    query_str = criteria.query.lower().strip()
    if query_str and not _matches_query(entry, query_str):
        return False
    return _matches_timestamps(entry, criteria) and _matches_facets(entry, criteria)


class SourceLibraryService:
    """Service managing uncompacted Markdown documents, YAML frontmatter, and CAS blobs."""

    def __init__(self) -> None:
        self._index_cache: dict[str, tuple[int, int, SourceLibraryEntry]] = {}
        self._cache_lock = threading.RLock()
        self._persisted_cache_state: dict[str, tuple[int, int, dict[str, dict[str, object]]]] = {}

    @staticmethod
    def split_frontmatter(raw_text: str) -> tuple[dict[str, object], str]:
        """Split raw Markdown text into YAML frontmatter dict and body string."""
        return _split_frontmatter(raw_text)

    @staticmethod
    def list_directory_entries(
        directory: Path | str,
        *,
        pattern: str = "*",
        dirs_only: bool = False,
        files_only: bool = False,
        include_hidden: bool = False,
    ) -> list[Path]:
        """Safely list entries in a directory without raising on missing/unreadable paths."""
        target = Path(directory)
        if not target.is_dir():
            return []
        results: list[Path] = []
        with suppress(OSError):
            for entry in sorted(target.glob(pattern)):
                if is_macos_junk_path(entry):
                    continue
                if not include_hidden and entry.name.startswith("."):
                    continue
                if dirs_only and not entry.is_dir():
                    continue
                if files_only and not entry.is_file():
                    continue
                results.append(entry)
        return results

    @staticmethod
    def read_text_file(
        path: Path | str,
        *,
        encoding: str = "utf-8",
        errors: str = "strict",
    ) -> str:
        """Read text content from a file path via the service layer."""
        return Path(path).read_text(encoding=encoding, errors=errors)

    @staticmethod
    def _write_bytes_file_atomic(target: Path, data: bytes) -> Path:
        """Atomically write bytes to target via a sibling temp file and os.replace."""
        tmp_path: Path | None = None
        replaced = False
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target.parent,
                delete=False,
                suffix=".tmp",
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(data)
                tmp_file.flush()
            atomic_replace_with_retry(tmp_path, target)
            replaced = True
        finally:
            if not replaced and tmp_path is not None:
                with suppress(OSError):
                    tmp_path.unlink()
        return target

    @staticmethod
    def write_text_file_atomic(
        path: Path | str,
        content: str,
        *,
        encoding: str = "utf-8",
    ) -> Path:
        """Atomically write text content to path via a sibling temp file and os.replace."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path: Path | None = None
        replaced = False
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding=encoding,
                dir=target.parent,
                delete=False,
                suffix=".tmp",
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(content)
                tmp_file.flush()
            atomic_replace_with_retry(tmp_path, target)
            replaced = True
        finally:
            if not replaced and tmp_path is not None:
                with suppress(OSError):
                    tmp_path.unlink()
        return target

    def compute_body_content_hash(self, raw_markdown: str) -> tuple[ContentHash, ContentHash]:
        """Compute content hash and logical hash strictly over document body bytes.

        Excludes YAML frontmatter so mutable metadata (tags, title) never invalidates
        the content-addressed payload identifier.
        """
        _, body = _split_frontmatter(raw_markdown)
        raw_hash = ContentHash.from_payload(body)
        logical_hash = ContentHash.from_logical_payload(body)
        return raw_hash, logical_hash

    def _ensure_cas_blob(self, blob_path: Path, body_bytes: bytes) -> None:
        """Persist immutable CAS body blob if missing or size-mismatched."""
        with get_path_lock(blob_path):
            try:
                blob_exists = blob_path.is_file() and blob_path.stat().st_size == len(body_bytes)
            except OSError:
                blob_exists = False
            if not blob_exists:
                self._write_bytes_file_atomic(blob_path, body_bytes)

    def write_source(
        self,
        doc: SourceDocument,
        workspace_dir: Path | str,
        *,
        tags: Sequence[str] = (),
        relative_subdir: str = "",
    ) -> Path:
        """Serialize document with YAML frontmatter to disk and store content-addressed CAS blob."""
        ws_path = Path(workspace_dir).resolve()
        clean_subdir = validate_library_folder_name(relative_subdir)
        target_dir = (ws_path / clean_subdir).resolve() if clean_subdir else ws_path
        if not target_dir.is_relative_to(ws_path):
            msg = f"Target directory {target_dir} escapes workspace {ws_path}"
            raise ValidationError(msg)
        target_dir.mkdir(parents=True, exist_ok=True)

        meta = doc.metadata or ContextMetadata()
        if meta.filename:
            raw_fn = meta.filename
            if (
                not raw_fn.strip()
                or "\x00" in raw_fn
                or "/" in raw_fn
                or "\\" in raw_fn
                or raw_fn.strip() in {".", ".."}
                or any(c in FORBIDDEN_FOLDER_CHARS for c in raw_fn)
            ):
                msg = f"Invalid source filename: {raw_fn!r}"
                raise ValidationError(msg)
            filename = raw_fn if raw_fn.endswith(".md") else f"{raw_fn}.md"
        else:
            base = doc.title or doc.id or doc.source_id or "source"
            filename = f"{sanitize_notebook_slug(base)}.md"

        md_path = (target_dir / filename).resolve()
        if not md_path.is_relative_to(target_dir):
            msg = f"Source path {md_path} escapes target directory {target_dir}"
            raise ValidationError(msg)

        existing_fm, body = _split_frontmatter(doc.content)

        source_id = doc.id or doc.source_id or str(existing_fm.get("source_id") or "") or filename
        title = doc.title or str(existing_fm.get("title") or "") or source_id
        author = meta.author or str(existing_fm.get("author") or "")
        created_at = meta.created_at or str(existing_fm.get("created_at") or "")
        original_ts = str(existing_fm.get("original_timestamp") or created_at or meta.date)
        processed_ts = str(
            existing_fm.get("processed_timestamp")
            or meta.scraped_at
            or datetime.now(UTC).isoformat()
        )
        res_loc = str(
            meta.resource_location
            or meta.source_url
            or existing_fm.get("original_source_location")
            or str(md_path.relative_to(ws_path))
        )
        content_type = str(
            meta.content_type
            or doc.content_type
            or existing_fm.get("original_content_type")
            or "text/markdown"
        )
        origin_prov = meta.origin_provider or str(existing_fm.get("origin_provider") or "")
        origin_uri = meta.origin_uri or str(existing_fm.get("origin_uri") or "")
        resolved_tags = (
            list(tags)
            if tags
            else (list(meta.tags) if meta.tags else _extract_tags(existing_fm.get("tags")))
        )

        frontmatter: dict[str, object] = {
            "source_id": source_id,
            "title": title,
            "author": author,
            "created_at": created_at,
            "original_timestamp": original_ts,
            "processed_timestamp": processed_ts,
            "original_source_location": res_loc,
            "original_content_type": content_type,
            "source_url": meta.source_url,
            "filename": meta.filename or filename,
            "content_type": content_type,
            "resource_location": res_loc,
            "scraped_at": meta.scraped_at or processed_ts,
            "duration_seconds": meta.duration_seconds,
            "file_format": meta.file_format,
            "tags": resolved_tags,
            "origin_provider": origin_prov,
            "origin_uri": origin_uri,
        }

        yaml_str = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)
        full_text = f"---\n{yaml_str}---\n{body}"
        self.write_text_file_atomic(md_path, full_text, encoding="utf-8")

        # Write CAS body blob and metadata sidecar atomically
        body_hash, _ = self.compute_body_content_hash(full_text)
        sha256 = body_hash.hash_value
        blobs_dir = ws_path / ".library" / "blobs"
        blobs_dir.mkdir(parents=True, exist_ok=True)

        blob_path = blobs_dir / sha256
        self._ensure_cas_blob(blob_path, body.encode("utf-8"))

        meta_payload: dict[str, object] = {
            "source_id": source_id,
            "source_url": meta.source_url,
            "title": title,
            "author": author,
            "created_at": created_at,
            "original_timestamp": original_ts,
            "processed_timestamp": processed_ts,
            "filename": meta.filename or filename,
            "relative_path": str(md_path.relative_to(ws_path)),
            "content_type": content_type,
            "resource_location": res_loc,
            "scraped_at": meta.scraped_at or processed_ts,
            "duration_seconds": meta.duration_seconds,
            "file_format": meta.file_format,
            "tags": resolved_tags,
            "origin_provider": origin_prov,
            "origin_uri": origin_uri,
        }
        meta_record = BlobMetadataRecord(sha256=sha256, title=title, metadata=meta_payload)
        meta_path = blobs_dir / f"{sha256}.meta.json"
        self.write_text_file_atomic(
            meta_path,
            json.dumps(
                {
                    "sha256": meta_record.sha256,
                    "title": meta_record.title,
                    "metadata": meta_record.metadata,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return md_path

    def list_library_folders(self, workspace_dir: Path | str) -> list[str]:
        """Enumerate relative subdirectories excluding .library, .git, and legacy notebooks/."""
        ws_path = Path(workspace_dir).resolve()
        if ws_path.exists() and not ws_path.is_dir():
            msg = f"Workspace path is not a directory: {ws_path}"
            raise ValidationError(msg)
        if not ws_path.is_dir():
            return []

        folders: list[str] = []
        for root, dirs, _ in os.walk(ws_path):
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".") and d != "__MACOSX" and d.lower() != "notebooks"
            ]
            for d in sorted(dirs):
                full_dir = Path(root) / d
                rel_path = full_dir.relative_to(ws_path).as_posix()
                folders.append(rel_path)

        return sorted(set(folders))

    def migrate_legacy_notebook_dirs(
        self,
        workspace_dir: Path | str,
        ledger_service: SyncLedgerService,
    ) -> int:
        """Perform one-way migration of legacy notebooks/<slug>/*.md files into imported/<slug>/."""
        ws_path = Path(workspace_dir).resolve()
        notebooks_dir = ws_path / "notebooks"
        if not notebooks_dir.is_dir():
            return 0

        migrated_count = 0
        for slug_dir in sorted(notebooks_dir.iterdir()):
            if slug_dir.is_symlink() or not slug_dir.is_dir():
                continue
            slug = slug_dir.name
            slug_resolved = slug_dir.resolve()
            imported_dir = ws_path / "imported" / slug

            for file in sorted(slug_dir.glob("**/*.md")):
                if (
                    file.is_symlink()
                    or not file.is_file()
                    or not file.resolve().is_relative_to(slug_resolved)
                ):
                    continue

                rel_under_slug = file.relative_to(slug_dir)
                dest_file = imported_dir / rel_under_slug
                dest_file.parent.mkdir(parents=True, exist_ok=True)

                raw_source_text = _open_read_with_retry(file, encoding="utf-8")
                src_hash, _ = self.compute_body_content_hash(raw_source_text)

                if dest_file.exists():
                    dest_hash, _ = self.compute_body_content_hash(
                        _open_read_with_retry(dest_file, encoding="utf-8")
                    )
                    if dest_hash.hash_value == src_hash.hash_value:
                        file.unlink()
                        continue

                shutil.move(str(file), str(dest_file))
                migrated_count += 1

                fm_data, _ = _split_frontmatter(raw_source_text)
                body_hash, logical_hash = self.compute_body_content_hash(raw_source_text)
                source_id = str(fm_data.get("source_id") or fm_data.get("id") or dest_file.stem)
                title = str(fm_data.get("title", dest_file.stem))
                origin_prov = str(fm_data.get("origin_provider", "local"))
                origin_u = str(fm_data.get("origin_uri", ""))

                entry = SyncLedgerEntry(
                    source_id=source_id,
                    part_index=0,
                    title=title,
                    content_hash=body_hash.hash_value,
                    logical_hash=logical_hash.hash_value,
                    target_type="notebooklm",
                    notebook_slug=slug,
                    target_destination_id=slug,
                    target_destination_name=slug,
                    origin_provider=origin_prov,
                    origin_uri=origin_u,
                    sync_direction="push",
                    last_synced_at=datetime.now(UTC).isoformat(),
                )
                ledger_service.commit_export_mapping(
                    notebook_slug=slug,
                    target_type="notebooklm",
                    entries=[entry],
                )

            with suppress(OSError):
                if slug_dir.exists() and not any(slug_dir.iterdir()):
                    slug_dir.rmdir()

        with suppress(OSError):
            if notebooks_dir.exists() and not any(notebooks_dir.iterdir()):
                notebooks_dir.rmdir()

        return migrated_count

    def resolve_blob_document(
        self, sha256: str, workspace_dir: Path | str
    ) -> SourceDocument | None:
        """Reconstruct a SourceDocument from CAS body blob and metadata sidecar."""
        if not HASH_HEX_REGEX.match(sha256):
            return None
        blobs_dir = Path(workspace_dir).resolve() / ".library" / "blobs"
        blob_path = blobs_dir / sha256
        meta_path = blobs_dir / f"{sha256}.meta.json"

        if not blob_path.is_file() or not meta_path.is_file():
            return None

        try:
            content = _open_read_with_retry(blob_path, encoding="utf-8")
            meta_json = json.loads(_open_read_with_retry(meta_path, encoding="utf-8"))
            if not isinstance(meta_json, dict):
                return None
            title = str(meta_json.get("title", ""))
            raw_meta = meta_json.get("metadata")
            meta_dict: dict[str, object] = raw_meta if isinstance(raw_meta, dict) else {}

            context_meta = ContextMetadata(
                source_url=str(meta_dict.get("source_url", "")),
                title=title,
                author=str(meta_dict.get("author", "")),
                created_at=str(meta_dict.get("created_at", "")),
                filename=str(meta_dict.get("filename", "")),
                content_type=str(meta_dict.get("content_type", "")),
                resource_location=str(meta_dict.get("resource_location", "")),
                scraped_at=str(meta_dict.get("scraped_at", "")),
                duration_seconds=_extract_int(meta_dict.get("duration_seconds", 0)),
                file_format=str(meta_dict.get("file_format", "")),
                origin_provider=str(meta_dict.get("origin_provider", "")),
                origin_uri=str(meta_dict.get("origin_uri", "")),
            )
            return SourceDocument(
                id=str(meta_dict.get("source_id", sha256)),
                title=title,
                content=content,
                metadata=context_meta,
                content_hash=ContentHash.from_string(sha256),
            )
        except (json.JSONDecodeError, OSError, ValueError, KeyError):
            return None

    def _resolve_linked_notebooks(
        self,
        source_id: str,
        ledger: SyncMappingLedger | None,
    ) -> tuple[str, ...]:
        """Compute linked notebook slugs freshly from the active sync ledger."""
        if ledger is None:
            return ()
        norm_id = normalize_source_id_key(source_id)
        found: set[str] = set()
        for entry in ledger.entries.values():
            if (
                not entry.locally_deleted
                and entry.notebook_slug
                and (
                    entry.source_id == source_id
                    or normalize_source_id_key(entry.source_id) == norm_id
                )
            ):
                found.add(entry.notebook_slug)
        return tuple(sorted(found))

    def _parse_library_entry(self, file_path: Path, ws_path: Path) -> SourceLibraryEntry | None:
        """Read and parse a single Markdown file into a base SourceLibraryEntry."""
        try:
            raw_text = _open_read_with_retry(file_path, encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

        fm_data, body = _split_frontmatter(raw_text)
        body_hash, logical_hash = self.compute_body_content_hash(raw_text)

        source_id = (
            str(fm_data.get("source_id"))
            if fm_data.get("source_id")
            else str(fm_data.get("id"))
            if fm_data.get("id")
            else file_path.stem
        )
        raw_title = fm_data.get("title")
        title = str(raw_title) if raw_title is not None else file_path.stem
        author = str(fm_data.get("author") or "")
        original_ts = str(fm_data.get("original_timestamp") or fm_data.get("created_at") or "")
        processed_ts = str(fm_data.get("processed_timestamp") or fm_data.get("scraped_at") or "")
        orig_loc = str(
            fm_data.get("original_source_location")
            or fm_data.get("resource_location")
            or str(file_path.relative_to(ws_path))
        )
        orig_ct = str(
            fm_data.get("original_content_type") or fm_data.get("content_type") or "text/markdown"
        )
        raw_tags = fm_data.get("tags")
        tags = tuple(str(t) for t in raw_tags) if isinstance(raw_tags, list) else ()
        word_count = len(body.split())
        origin_prov = str(fm_data.get("origin_provider") or "")
        origin_uri = str(fm_data.get("origin_uri") or "")
        extraction_quality = str(fm_data.get("extraction_quality") or "").strip()
        fidelity_warnings = _extract_fidelity_warnings(fm_data.get("fidelity_warnings"))

        return SourceLibraryEntry(
            source_id=source_id,
            title=title,
            path=file_path,
            content_hash=body_hash.hash_value,
            logical_hash=logical_hash.hash_value,
            original_timestamp=original_ts,
            processed_timestamp=processed_ts,
            original_source_location=orig_loc,
            original_content_type=orig_ct,
            author=author,
            tags=tags,
            linked_notebooks=(),
            word_count=word_count,
            origin_provider=origin_prov,
            origin_uri=origin_uri,
            extraction_quality=extraction_quality,
            fidelity_warnings=fidelity_warnings,
        )

    def _evict_stale_cache_entries(self, ws_path: Path, seen_keys: set[str]) -> None:
        """Evict cached entries under ws_path that are no longer present on disk."""
        ws_str = str(ws_path)
        ws_prefix = ws_str if ws_str.endswith(os.sep) else f"{ws_str}{os.sep}"
        with self._cache_lock:
            stale_keys = [
                k for k in self._index_cache if k.startswith(ws_prefix) and k not in seen_keys
            ]
            for key in stale_keys:
                self._index_cache.pop(key, None)

    @staticmethod
    def _scan_cache_path(ws_path: Path) -> Path:
        return ws_path / ".library" / SCAN_CACHE_FILENAME

    @staticmethod
    def _compute_file_sha256(file_path: Path) -> str:
        digest = hashlib.sha256()
        with get_path_lock(file_path), file_path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _serialize_entry_metadata(entry: SourceLibraryEntry) -> dict[str, object]:
        return {
            "source_id": entry.source_id,
            "title": entry.title,
            "content_hash": entry.content_hash,
            "logical_hash": entry.logical_hash,
            "original_timestamp": entry.original_timestamp,
            "processed_timestamp": entry.processed_timestamp,
            "original_source_location": entry.original_source_location,
            "original_content_type": entry.original_content_type,
            "author": entry.author,
            "tags": list(entry.tags),
            "word_count": entry.word_count,
            "origin_provider": entry.origin_provider,
            "origin_uri": entry.origin_uri,
            "extraction_quality": entry.extraction_quality,
            "fidelity_warnings": list(entry.fidelity_warnings),
        }

    @staticmethod
    def _deserialize_cached_entry(
        file_path: Path,
        record: dict[str, object],
        *,
        cache_status: str = "hit",
    ) -> SourceLibraryEntry | None:
        meta = record.get("metadata")
        if not isinstance(meta, dict):
            return None
        sha256_val = record.get("sha256")
        mtime_ns = record.get("mtime_ns")
        size = record.get("size")
        if (
            not isinstance(sha256_val, str)
            or len(sha256_val) != SHA256_HEX_LENGTH
            or not isinstance(mtime_ns, int)
            or not isinstance(size, int)
        ):
            return None
        required = (
            "source_id",
            "title",
            "content_hash",
            "logical_hash",
            "original_timestamp",
            "processed_timestamp",
            "original_source_location",
            "original_content_type",
        )
        if not all(isinstance(meta.get(k), str) for k in required):
            return None
        raw_tags = meta.get("tags")
        tags = tuple(str(t) for t in raw_tags) if isinstance(raw_tags, list) else ()
        return SourceLibraryEntry(
            source_id=str(meta["source_id"]),
            title=str(meta["title"]),
            path=file_path,
            content_hash=str(meta["content_hash"]),
            logical_hash=str(meta["logical_hash"]),
            original_timestamp=str(meta["original_timestamp"]),
            processed_timestamp=str(meta["processed_timestamp"]),
            original_source_location=str(meta["original_source_location"]),
            original_content_type=str(meta["original_content_type"]),
            author=str(meta.get("author") or ""),
            tags=tags,
            linked_notebooks=(),
            word_count=_extract_int(meta.get("word_count")),
            origin_provider=str(meta.get("origin_provider") or ""),
            origin_uri=str(meta.get("origin_uri") or ""),
            extraction_quality=str(meta.get("extraction_quality") or "").strip(),
            fidelity_warnings=_extract_fidelity_warnings(meta.get("fidelity_warnings")),
            cache_status=cache_status,
            file_sha256=sha256_val,
            file_size=size,
            file_mtime_ns=mtime_ns,
        )

    def _load_persisted_scan_cache(  # noqa: PLR0911
        self, ws_path: Path
    ) -> tuple[dict[str, dict[str, object]], bool]:
        cache_path = self._scan_cache_path(ws_path)
        ws_key = str(ws_path)
        try:
            cache_stat = cache_path.stat()
        except OSError:
            with self._cache_lock:
                self._persisted_cache_state.pop(ws_key, None)
            return {}, False
        with self._cache_lock:
            memo = self._persisted_cache_state.get(ws_key)
        if memo is not None and memo[0] == cache_stat.st_mtime_ns and memo[1] == cache_stat.st_size:
            return memo[2], False
        try:
            raw = _open_read_with_retry(cache_path, encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.warning(
                "Scan cache at %s is unreadable (%s); performing fresh scan.",
                cache_path,
                type(exc).__name__,
            )
            return {}, True
        if not isinstance(payload, dict):
            logger.warning(
                "Scan cache at %s has invalid payload type; performing fresh scan.",
                cache_path,
            )
            return {}, True
        if payload.get("schema_version") != SCAN_CACHE_SCHEMA_VERSION:
            logger.warning(
                "Scan cache schema_version mismatch at %s (found %r, expected %d); "
                "performing fresh scan.",
                cache_path,
                payload.get("schema_version"),
                SCAN_CACHE_SCHEMA_VERSION,
            )
            return {}, True
        raw_entries = payload.get("entries")
        if not isinstance(raw_entries, dict):
            logger.warning(
                "Scan cache entries map at %s is invalid; performing fresh scan.",
                cache_path,
            )
            return {}, True
        valid: dict[str, dict[str, object]] = {
            key: rec
            for key, rec in raw_entries.items()
            if isinstance(key, str) and isinstance(rec, dict)
        }
        with self._cache_lock:
            self._persisted_cache_state[ws_key] = (
                cache_stat.st_mtime_ns,
                cache_stat.st_size,
                valid,
            )
        return valid, False

    def _save_persisted_scan_cache(
        self, ws_path: Path, records: dict[str, dict[str, object]]
    ) -> None:
        cache_path = self._scan_cache_path(ws_path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": SCAN_CACHE_SCHEMA_VERSION,
            "entries": records,
        }
        data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True).encode("utf-8")
        try:
            with get_path_lock(cache_path):
                self._write_bytes_file_atomic(cache_path, data)
                with suppress(OSError):
                    cache_stat = cache_path.stat()
                    with self._cache_lock:
                        self._persisted_cache_state[str(ws_path)] = (
                            cache_stat.st_mtime_ns,
                            cache_stat.st_size,
                            dict(records),
                        )
        except PermissionError as exc:
            logger.warning(
                "Scan cache at %s is temporarily locked (%s); continuing without updated cache.",
                cache_path,
                type(exc).__name__,
            )

    def index_workspace(  # noqa: C901
        self,
        workspace_dir: Path | str,
        ledger: SyncMappingLedger | None = None,
        *,
        force_rescan: bool = False,
    ) -> list[SourceLibraryEntry]:
        """Recursively scan workspace directory for uncompacted Markdown documents.

        Uses a persisted two-tier scan cache keyed by normalized resolved path
        and (st_mtime_ns, st_size), with SHA-256 verification and atomic persistence.
        Explicitly skips dot-directories such as .library/ and .git/, skips symlinks,
        prunes deleted files, and always enriches linked_notebooks freshly.
        """
        entries: list[SourceLibraryEntry] = []
        ws_path = Path(workspace_dir).resolve()
        if ws_path.exists() and not ws_path.is_dir():
            msg = f"Workspace path is not a directory: {ws_path}"
            raise ValidationError(msg)
        if not ws_path.is_dir():
            self._evict_stale_cache_entries(ws_path, set())
            return entries

        persisted_records, cache_dirty = self._load_persisted_scan_cache(ws_path)
        updated_records: dict[str, dict[str, object]] = {}
        seen_keys: set[str] = set()

        for root, dirs, files in os.walk(ws_path):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__MACOSX"]
            for file in sorted(files):
                if not file.endswith(".md"):
                    continue
                file_path = Path(root) / file
                if is_macos_junk_path(file_path) or file_path.is_symlink():
                    continue
                abs_key = str(file_path.resolve())
                try:
                    stat = file_path.stat()
                except OSError:
                    continue

                base_entry, entry_changed = self._get_or_parse_entry(
                    file_path,
                    ws_path,
                    abs_key,
                    stat,
                    persisted_records=persisted_records,
                    force_rescan=force_rescan,
                )
                if base_entry is None:
                    continue
                if entry_changed:
                    cache_dirty = True
                seen_keys.add(abs_key)
                updated_records[abs_key] = {
                    "mtime_ns": stat.st_mtime_ns,
                    "size": stat.st_size,
                    "sha256": base_entry.file_sha256,
                    "metadata": self._serialize_entry_metadata(base_entry),
                    "schema_version": SCAN_CACHE_SCHEMA_VERSION,
                }

                linked_notebooks = self._resolve_linked_notebooks(base_entry.source_id, ledger)
                entries.append(
                    replace(base_entry, linked_notebooks=linked_notebooks)
                    if linked_notebooks != base_entry.linked_notebooks
                    else base_entry
                )

        if set(persisted_records.keys()) != seen_keys:
            cache_dirty = True
        cache_path = self._scan_cache_path(ws_path)
        if cache_dirty or not cache_path.exists():
            self._save_persisted_scan_cache(ws_path, updated_records)

        self._evict_stale_cache_entries(ws_path, seen_keys)
        return entries

    def _get_or_parse_entry(  # noqa: PLR0913
        self,
        file_path: Path,
        ws_path: Path,
        abs_key: str,
        stat: os.stat_result,
        *,
        persisted_records: dict[str, dict[str, object]] | None = None,
        force_rescan: bool = False,
    ) -> tuple[SourceLibraryEntry | None, bool]:
        """Return cached entry when mtime_ns and size match; otherwise parse from disk."""
        if not force_rescan:
            with self._cache_lock:
                cached = self._index_cache.get(abs_key)
            if (
                cached is not None
                and cached[0] == stat.st_mtime_ns
                and cached[1] == stat.st_size
                and cached[2].file_sha256
            ):
                return replace(cached[2], cache_status="hit"), False

            persisted = (persisted_records or {}).get(abs_key)
            if (
                persisted is not None
                and persisted.get("schema_version") == SCAN_CACHE_SCHEMA_VERSION
                and persisted.get("mtime_ns") == stat.st_mtime_ns
                and persisted.get("size") == stat.st_size
            ):
                hydrated = self._deserialize_cached_entry(file_path, persisted, cache_status="hit")
                if hydrated is not None:
                    with self._cache_lock:
                        self._index_cache[abs_key] = (stat.st_mtime_ns, stat.st_size, hydrated)
                    return hydrated, False

        parsed = self._parse_library_entry(file_path, ws_path)
        if parsed is None:
            return None, False
        try:
            file_sha256 = self._compute_file_sha256(file_path)
        except OSError:
            return None, False
        status = "forced" if force_rescan else "miss"
        enriched = replace(
            parsed,
            cache_status=status,
            file_sha256=file_sha256,
            file_size=stat.st_size,
            file_mtime_ns=stat.st_mtime_ns,
        )
        with self._cache_lock:
            self._index_cache[abs_key] = (stat.st_mtime_ns, stat.st_size, enriched)
        return enriched, True

    def inspect_blob_refcounts(
        self,
        workspace_dir: Path | str,
        active_ledger: SyncMappingLedger,
    ) -> list[BlobRefcountRecord]:
        """Inspect all CAS blobs and derive active bundle refcounts and tombstone states."""
        ws_path = Path(workspace_dir).resolve()
        blobs_dir = ws_path / ".library" / "blobs"
        if not blobs_dir.is_dir():
            return []

        entries = self.index_workspace(ws_path)
        active_hashes = {e.content_hash for e in entries}
        refcounts: Counter[str] = Counter()
        for bundle in active_ledger.bundles.values():
            for member_hash in set(bundle.member_content_hashes.values()):
                refcounts[member_hash] += 1

        records: list[BlobRefcountRecord] = []
        for file in sorted(blobs_dir.iterdir()):
            if (
                file.is_file()
                and not file.name.endswith(".meta.json")
                and len(file.name) == SHA256_HEX_LENGTH
            ):
                sha256 = file.name
                meta_path = blobs_dir / f"{sha256}.meta.json"
                refcount = refcounts.get(sha256, 0)
                tombstoned = (sha256 not in active_hashes) and file.exists()
                records.append(
                    BlobRefcountRecord(
                        sha256=sha256,
                        refcount=refcount,
                        tombstoned=tombstoned,
                        blob_path=file,
                        meta_path=meta_path,
                    )
                )

        return records

    def tombstone_and_vacuum(
        self,
        source_ids: Sequence[str],
        active_ledger: SyncMappingLedger,
        workspace_dir: Path | str,
    ) -> list[Path]:
        """Delete tombstoned blobs and sidecars only when active bundle refcount reaches 0

        and the blob is not referenced by any remaining active .md file in the workspace.
        """
        ws_path = Path(workspace_dir).resolve()
        blobs_dir = ws_path / ".library" / "blobs"
        deleted_paths: list[Path] = []
        if not blobs_dir.is_dir():
            return deleted_paths

        active_entries = self.index_workspace(ws_path)
        active_hashes = {e.content_hash for e in active_entries}
        refcounts: Counter[str] = Counter()
        for bundle in active_ledger.bundles.values():
            for member_hash in set(bundle.member_content_hashes.values()):
                refcounts[member_hash] += 1

        target_hashes = _collect_vacuum_target_hashes(blobs_dir, source_ids, active_ledger)

        for sha256 in sorted(target_hashes):
            if not HASH_HEX_REGEX.match(sha256) or sha256 in active_hashes:
                continue

            blob_path = blobs_dir / sha256
            meta_path = blobs_dir / f"{sha256}.meta.json"
            if refcounts.get(sha256, 0) == 0:
                try:
                    with get_path_lock(blob_path):
                        blob_path.unlink()
                    deleted_paths.append(blob_path)
                except FileNotFoundError:
                    pass
                try:
                    with get_path_lock(meta_path):
                        meta_path.unlink()
                    deleted_paths.append(meta_path)
                except FileNotFoundError:
                    pass

        return deleted_paths

    def filter_and_sort(
        self,
        entries: Sequence[SourceLibraryEntry],
        criteria: SourceFilterCriteria,
    ) -> list[SourceLibraryEntry]:
        """Filter and sort SourceLibraryEntry records with literal matching and date validation."""
        _validate_date_ranges(criteria)

        filtered = [e for e in entries if _matches_criteria(e, criteria)]

        def _timestamp_sort_key(raw: str) -> tuple[int, float, str]:
            parsed = _parse_iso_datetime(raw)
            if parsed is None:
                return (0, 0.0, raw)
            try:
                aware = (
                    parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
                )
                return (1, aware.timestamp(), raw)
            except (OverflowError, OSError, ValueError):
                return (0, 0.0, raw)

        def _sort_key(item: SourceLibraryEntry) -> str | int | tuple[int, float, str]:
            if criteria.sort_by == "title":
                return item.title.lower()
            if criteria.sort_by == "original_timestamp":
                return _timestamp_sort_key(item.original_timestamp)
            if criteria.sort_by == "processed_timestamp":
                return _timestamp_sort_key(item.processed_timestamp)
            if criteria.sort_by == "word_count":
                return item.word_count
            if criteria.sort_by == "original_content_type":
                return item.original_content_type.lower()
            return _timestamp_sort_key(item.processed_timestamp)

        filtered.sort(key=_sort_key, reverse=criteria.descending)
        return filtered
