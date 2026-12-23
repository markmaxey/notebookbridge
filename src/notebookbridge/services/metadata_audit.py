"""MetadataAuditService: Pre-update metadata audit gate and discrepancy repair (Feature 36.3)."""

from __future__ import annotations

import logging
import mimetypes
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from notebookbridge.domain.exceptions import MetadataAuditError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.state import normalize_source_id_key
from notebookbridge.services.source_library import SourceLibraryService

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.services.sync_ledger import (
        SyncLedgerService,
        SyncMappingLedger,
    )

logger = logging.getLogger(__name__)

__all__ = [
    "MetadataAuditReport",
    "MetadataAuditService",
    "MetadataIssue",
]


@dataclass(frozen=True)
class MetadataIssue:
    """Discrepancy surfaced during pre-update metadata audit."""

    source_id: str
    field_name: str
    expected_value: Any
    actual_value: Any
    severity: str  # "warning" | "error"
    can_auto_fix: bool = False


@dataclass(frozen=True)
class MetadataAuditReport:
    """Pre-update metadata audit report summarizing blocking errors and repairable issues."""

    passed: bool
    issues: list[MetadataIssue] = field(default_factory=list)
    auto_fixable_count: int = 0
    blocking_count: int = 0


def _split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Split raw markdown text into YAML frontmatter dict and body text."""
    return SourceLibraryService.split_frontmatter(raw_text)


def _is_valid_iso_timestamp(val: str) -> bool:
    """Check if value is a valid ISO-8601 timestamp string."""
    if not val or not isinstance(val, str):
        return False
    clean = val.strip()
    if clean.endswith(("Z", "z")):
        clean = clean[:-1] + "+00:00"
    try:
        datetime.fromisoformat(clean)
    except (ValueError, TypeError):
        return False
    else:
        return True


def _audit_identity_and_title(
    sid: str,
    title: str,
    target_destination_id: str,
    seen_source_ids: set[str],
    seen_titles: set[str],
) -> list[MetadataIssue]:
    """Validate document source_id and title uniqueness against candidate set."""
    issues: list[MetadataIssue] = []
    if not sid or not sid.strip():
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="source_id",
                expected_value="non-empty source_id",
                actual_value=sid,
                severity="error",
                can_auto_fix=False,
            )
        )
    else:
        norm_sid = normalize_source_id_key(sid)
        if norm_sid in seen_source_ids:
            issues.append(
                MetadataIssue(
                    source_id=sid,
                    field_name="target_destination_id",
                    expected_value="unique candidate source_id",
                    actual_value=f"duplicate source_id {sid} targeting {target_destination_id}",
                    severity="error",
                    can_auto_fix=False,
                )
            )
        seen_source_ids.add(norm_sid)

    if not title or not title.strip():
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="title",
                expected_value="non-empty title",
                actual_value=title,
                severity="warning",
                can_auto_fix=True,
            )
        )
    else:
        title_lower = title.strip().lower()
        if title_lower in seen_titles:
            issues.append(
                MetadataIssue(
                    source_id=sid,
                    field_name="target_destination_id",
                    expected_value="unique candidate title",
                    actual_value=f"duplicate title '{title}' targeting {target_destination_id}",
                    severity="warning",
                    can_auto_fix=False,
                )
            )
        seen_titles.add(title_lower)
    return issues


def _audit_timestamps_and_location(
    sid: str,
    doc: SourceDocument,
    fm: dict[str, Any],
) -> list[MetadataIssue]:
    """Validate location, content type, and timestamp metadata fields."""
    issues: list[MetadataIssue] = []
    loc = (
        (doc.metadata.resource_location if doc.metadata else "")
        or (doc.metadata.source_url if doc.metadata else "")
        or str(fm.get("original_source_location") or "")
        or str(fm.get("resource_location") or "")
        or doc.url
        or (doc.metadata.filename if doc.metadata else "")
    )
    if not loc or not loc.strip():
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="original_source_location",
                expected_value="non-empty original_source_location",
                actual_value=loc,
                severity="warning",
                can_auto_fix=True,
            )
        )

    raw_ct = (
        (doc.metadata.content_type if doc.metadata else "")
        or str(fm.get("original_content_type") or "")
        or str(fm.get("content_type") or "")
        or doc.content_type
    )
    if not raw_ct or not raw_ct.strip() or "/" not in raw_ct:
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="original_content_type",
                expected_value="valid MIME type (e.g. text/markdown)",
                actual_value=raw_ct,
                severity="warning",
                can_auto_fix=True,
            )
        )

    orig_ts = (
        str(fm.get("original_timestamp") or "")
        or (doc.metadata.creation_date if doc.metadata else "")
        or (doc.metadata.created_at if doc.metadata else "")
        or (doc.metadata.date if doc.metadata else "")
    )
    if not _is_valid_iso_timestamp(orig_ts):
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="original_timestamp",
                expected_value="ISO-8601 timestamp",
                actual_value=orig_ts,
                severity="error",
                can_auto_fix=True,
            )
        )

    proc_ts = (
        str(fm.get("processed_timestamp") or "")
        or (doc.metadata.modification_date if doc.metadata else "")
        or (doc.metadata.scraped_at if doc.metadata else "")
    )
    if not _is_valid_iso_timestamp(proc_ts):
        issues.append(
            MetadataIssue(
                source_id=sid,
                field_name="processed_timestamp",
                expected_value="ISO-8601 timestamp",
                actual_value=proc_ts,
                severity="warning",
                can_auto_fix=True,
            )
        )
    return issues


def _audit_content_hash(
    sid: str,
    doc: SourceDocument,
    body: str,
) -> list[MetadataIssue]:
    """Validate SHA-256 content_hash against body and full document payloads."""
    expected_body_hash = ContentHash.from_payload(body).hash_value
    expected_full_hash = ContentHash.from_payload(doc.content).hash_value
    actual_h = doc.content_hash.hash_value if doc.content_hash else ""
    if not actual_h or actual_h not in {expected_body_hash, expected_full_hash}:
        return [
            MetadataIssue(
                source_id=sid,
                field_name="content_hash",
                expected_value=expected_body_hash,
                actual_value=actual_h,
                severity="error",
                can_auto_fix=True,
            )
        ]
    return []


def _audit_single_document(
    doc: SourceDocument,
    target_destination_id: str,
    seen_source_ids: set[str],
    seen_titles: set[str],
) -> list[MetadataIssue]:
    """Perform metadata checks across a single candidate document."""
    fm, body = _split_frontmatter(doc.content)
    sid = doc.id or doc.source_id or str(fm.get("source_id") or "")
    doc_title = doc.title.strip() if doc.title else ""
    meta_title = doc.metadata.title.strip() if doc.metadata and doc.metadata.title else ""
    fm_title_raw = fm.get("title")
    fm_title = str(fm_title_raw).strip() if fm_title_raw is not None else ""
    title = doc_title or meta_title or fm_title

    issues = _audit_identity_and_title(
        sid=sid,
        title=title,
        target_destination_id=target_destination_id,
        seen_source_ids=seen_source_ids,
        seen_titles=seen_titles,
    )
    issues.extend(_audit_timestamps_and_location(sid, doc, fm))
    issues.extend(_audit_content_hash(sid, doc, body))
    return issues


def _audit_ledger_consistency(
    docs: Sequence[SourceDocument],
    ledger: SyncMappingLedger,
    target_type: str,
    target_destination_id: str,
    seen_source_ids: set[str],
) -> list[MetadataIssue]:
    """Verify consistency between candidate docs and ledger mappings."""
    issues: list[MetadataIssue] = []

    # Check stale ledger content hashes
    for doc in docs:
        fm, body = _split_frontmatter(doc.content)
        sid = doc.id or doc.source_id or str(fm.get("source_id") or "")
        if not sid or not sid.strip():
            continue
        expected_body_hash = ContentHash.from_payload(body).hash_value
        norm_sid = normalize_source_id_key(sid)

        for entry in ledger.entries.values():
            entry_norm = normalize_source_id_key(entry.source_id)
            if (
                (entry_norm == norm_sid or entry.source_id == sid)
                and entry.target_type == target_type
                and target_destination_id in {entry.notebook_slug, entry.target_destination_id}
                and entry.content_hash
                and entry.content_hash != expected_body_hash
            ):
                issues.append(
                    MetadataIssue(
                        source_id=sid,
                        field_name="ledger.content_hash",
                        expected_value=expected_body_hash,
                        actual_value=entry.content_hash,
                        severity="warning",
                        can_auto_fix=True,
                    )
                )

    # Orphaned remote_source_id in ledger
    bundle_prefix = (
        f"{urllib.parse.quote(str(target_type), safe='')}::"
        f"{urllib.parse.quote(str(target_destination_id), safe='')}::"
    )
    for bk, bundle in ledger.bundles.items():
        if bk.startswith(bundle_prefix) and bundle.remote_source_id:
            has_active_members = any(
                m in seen_source_ids or normalize_source_id_key(m) in seen_source_ids
                for m in bundle.member_source_ids
            )
            has_entry_ref = any(e.bundle_id == bundle.bundle_id for e in ledger.entries.values())
            if not has_active_members and not has_entry_ref:
                issues.append(
                    MetadataIssue(
                        source_id=bundle.bundle_id,
                        field_name="ledger.remote_source_id",
                        expected_value="active candidate or ledger member",
                        actual_value=bundle.remote_source_id,
                        severity="warning",
                        can_auto_fix=False,
                    )
                )

    return issues


_EXTENSION_MIME_FALLBACKS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
    ".html": "text/html",
    ".htm": "text/html",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _detect_content_type(doc: SourceDocument, fm: dict[str, Any]) -> str:
    """Detect a valid MIME type from existing metadata, filename, URL, or source ID."""
    raw_ct = (
        (doc.metadata.content_type if doc.metadata else "")
        or str(fm.get("original_content_type") or "")
        or str(fm.get("content_type") or "")
        or doc.content_type
    ).strip()
    if raw_ct and "/" in raw_ct:
        return raw_ct

    candidates = [
        doc.metadata.filename if doc.metadata else "",
        doc.metadata.resource_location if doc.metadata else "",
        doc.metadata.source_url if doc.metadata else "",
        str(fm.get("original_source_location") or ""),
        str(fm.get("resource_location") or ""),
        doc.url,
        doc.id,
        doc.source_id,
    ]
    for candidate in candidates:
        cleaned = str(candidate or "").strip()
        if not cleaned:
            continue
        path_part = urllib.parse.urlparse(cleaned).path or cleaned
        ext = Path(path_part).suffix.lower()
        if ext in _EXTENSION_MIME_FALLBACKS:
            return _EXTENSION_MIME_FALLBACKS[ext]
        guessed, _ = mimetypes.guess_type(path_part)
        if guessed and "/" in guessed:
            return guessed
    return "text/markdown"


def _repair_single_document(
    doc: SourceDocument,
    now_iso: str,
) -> SourceDocument:
    """Repair auto-fixable metadata fields for a single document."""
    sid = doc.id or doc.source_id
    fm, body = _split_frontmatter(doc.content)
    has_fm = bool(fm)
    new_fm = dict(fm) if has_fm else {}

    fm_title_raw = new_fm.get("title") if has_fm else None
    fm_title = str(fm_title_raw).strip() if fm_title_raw is not None else ""
    meta_title = doc.metadata.title.strip() if doc.metadata and doc.metadata.title else ""
    raw_filename = doc.metadata.filename.strip() if doc.metadata and doc.metadata.filename else ""
    filename_stem = Path(raw_filename).stem if raw_filename else ""
    repaired_title = (
        (doc.title.strip() if doc.title else "") or fm_title or meta_title or filename_stem or sid
    )
    if has_fm:
        new_fm["title"] = repaired_title

    new_hash = ContentHash.from_payload(body)

    repaired_ct = _detect_content_type(doc, new_fm)
    if has_fm:
        new_fm["original_content_type"] = repaired_ct
        new_fm["content_type"] = repaired_ct

    raw_loc = (
        (doc.metadata.resource_location if doc.metadata else "")
        or (doc.metadata.source_url if doc.metadata else "")
        or str(new_fm.get("original_source_location") or "")
        or str(new_fm.get("resource_location") or "")
        or doc.url
        or (doc.metadata.filename if doc.metadata else "")
    )
    repaired_loc = raw_loc or doc.url or (f"{sid}.md" if not sid.endswith(".md") else sid)
    if has_fm:
        new_fm["original_source_location"] = repaired_loc
        new_fm["resource_location"] = repaired_loc

    raw_ot = (
        str(new_fm.get("original_timestamp") or "")
        or (doc.metadata.creation_date if doc.metadata else "")
        or (doc.metadata.created_at if doc.metadata else "")
        or (doc.metadata.date if doc.metadata else "")
    )
    repaired_ot = raw_ot if _is_valid_iso_timestamp(raw_ot) else now_iso
    if has_fm:
        new_fm["original_timestamp"] = repaired_ot

    raw_pt = (
        str(new_fm.get("processed_timestamp") or "")
        or (doc.metadata.modification_date if doc.metadata else "")
        or (doc.metadata.scraped_at if doc.metadata else "")
    )
    repaired_pt = raw_pt if _is_valid_iso_timestamp(raw_pt) else now_iso
    if has_fm:
        new_fm["processed_timestamp"] = repaired_pt

    if has_fm:
        dumped_fm = yaml.safe_dump(new_fm, sort_keys=False, allow_unicode=True)
        new_content = f"---\n{dumped_fm}---\n{body}"
    else:
        new_content = doc.content

    filename = (
        doc.metadata.filename
        if doc.metadata and doc.metadata.filename
        else (f"{sid}.md" if not sid.endswith(".md") else sid)
    )
    new_metadata = ContextMetadata(
        source_url=(
            repaired_loc
            if repaired_loc.startswith(("http://", "https://"))
            else (doc.metadata.source_url if doc.metadata else "")
        ),
        title=repaired_title,
        author=doc.metadata.author if doc.metadata else "",
        created_at=repaired_ot,
        breadcrumbs=doc.metadata.breadcrumbs if doc.metadata else (),
        filename=filename,
        content_type=repaired_ct,
        file_size=len(new_content.encode("utf-8")),
        sender=doc.metadata.sender if doc.metadata else "",
        subject=doc.metadata.subject if doc.metadata else "",
        date=doc.metadata.date if doc.metadata else "",
        is_attachment=doc.metadata.is_attachment if doc.metadata else False,
        is_cached=doc.metadata.is_cached if doc.metadata else False,
        is_local=doc.metadata.is_local if doc.metadata else False,
        resource_location=repaired_loc,
        scraped_at=repaired_pt,
        creation_date=repaired_ot,
        modification_date=repaired_pt,
        duration_seconds=doc.metadata.duration_seconds if doc.metadata else 0,
        file_format=doc.metadata.file_format if doc.metadata else repaired_ct,
        origin_provider=doc.metadata.origin_provider if doc.metadata else "",
        origin_uri=doc.metadata.origin_uri if doc.metadata else "",
        tags=doc.metadata.tags if doc.metadata else (),
    )

    return SourceDocument(
        id=sid,
        title=repaired_title,
        content=new_content,
        metadata=new_metadata,
        content_hash=new_hash,
        url=doc.url,
        part_index=doc.part_index,
    )


def _update_ledger_hashes(
    repaired_docs: Sequence[SourceDocument],
    ledger_service: SyncLedgerService,
) -> None:
    """Update stale ledger entries with hashes from repaired documents."""
    ledger = ledger_service.load_ledger()
    repaired_map = {d.id: d for d in repaired_docs}
    repaired_map_norm = {normalize_source_id_key(d.id): d for d in repaired_docs}
    ledger_changed = False

    for entry in ledger.entries.values():
        matched_doc = repaired_map.get(entry.source_id) or repaired_map_norm.get(
            normalize_source_id_key(entry.source_id)
        )
        if matched_doc and matched_doc.content_hash:
            new_h = matched_doc.content_hash.hash_value
            if entry.content_hash != new_h:
                entry.content_hash = new_h
                entry.logical_hash = new_h
                ledger_changed = True

    if ledger_changed:
        ledger_service.save_ledger(ledger)


class MetadataAuditService:
    """Audit service validating document and ledger consistency before destination updates."""

    def audit(
        self,
        docs: Sequence[SourceDocument],
        ledger: SyncMappingLedger,
        target_type: str,
        target_destination_id: str,
    ) -> MetadataAuditReport:
        """Validate candidate SourceDocuments and existing ledger consistency."""
        issues: list[MetadataIssue] = []
        seen_source_ids: set[str] = set()
        seen_titles: set[str] = set()

        for doc in docs:
            doc_issues = _audit_single_document(
                doc=doc,
                target_destination_id=target_destination_id,
                seen_source_ids=seen_source_ids,
                seen_titles=seen_titles,
            )
            issues.extend(doc_issues)

        ledger_issues = _audit_ledger_consistency(
            docs=docs,
            ledger=ledger,
            target_type=target_type,
            target_destination_id=target_destination_id,
            seen_source_ids=seen_source_ids,
        )
        issues.extend(ledger_issues)

        auto_fixable_count = sum(1 for i in issues if i.can_auto_fix)
        blocking_count = sum(1 for i in issues if i.severity == "error")
        passed = len(issues) == 0

        return MetadataAuditReport(
            passed=passed,
            issues=issues,
            auto_fixable_count=auto_fixable_count,
            blocking_count=blocking_count,
        )

    def apply_audit_fixes(
        self,
        docs: Sequence[SourceDocument],
        report: MetadataAuditReport,
        ledger_service: SyncLedgerService | None = None,
        *,
        fix_approved: bool = False,
    ) -> list[SourceDocument]:
        """Repair auto-fixable fields across documents and sync ledger upon explicit confirmation.

        Raises MetadataAuditError if fix_approved is not True.
        """
        if not fix_approved:
            msg = "Metadata audit fixes require explicit user confirmation (fix_approved=True)."
            raise MetadataAuditError(msg)

        fixable_by_id: dict[str, list[MetadataIssue]] = {}
        for issue in report.issues:
            if issue.can_auto_fix and issue.source_id:
                fixable_by_id.setdefault(normalize_source_id_key(issue.source_id), []).append(issue)

        repaired_docs: list[SourceDocument] = []
        now_iso = datetime.now(UTC).isoformat()

        for doc in docs:
            sid = doc.id or doc.source_id
            doc_issues = fixable_by_id.get(normalize_source_id_key(sid), [])
            if not doc_issues and doc.content_hash:
                repaired_docs.append(doc)
            else:
                repaired_docs.append(_repair_single_document(doc, now_iso))

        if ledger_service is not None:
            _update_ledger_hashes(repaired_docs, ledger_service)

        return repaired_docs
