"""Shared candidate dict contract, selection filtering, and cloud URL validation."""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from collections.abc import Sequence

CONTENT_PREVIEW_MAX_CHARS = 280
ALLOWED_CLOUD_SCHEMES: frozenset[str] = frozenset(
    {"https", "http", "gdrive", "onedrive", "dropbox", "s3", "gs", "az"}
)


def _normalize_fidelity_warnings(value: object) -> list[str]:
    """Return a clean list of warning strings from metadata or extra kwargs."""
    if isinstance(value, list | tuple):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def build_candidate_dict(
    *,
    candidate_id: str,
    title: str,
    content: str,
    source_type: str,
    metadata: dict[str, object] | None = None,
    **extra: object,
) -> dict[str, object]:
    """Build a candidate dictionary preserving full content separately from content_preview.

    Guarantees:
    - ``content`` contains the full untruncated text.
    - ``content_preview`` is at most ``CONTENT_PREVIEW_MAX_CHARS`` (280) characters.
    - ``extraction_quality`` defaults to ``"full"`` unless provided in ``extra`` or ``metadata``.
    - ``fidelity_warnings`` is always a ``list[str]``.
    - Caller-supplied ``extra["content"]`` or ``extra["content_preview"]`` cannot overwrite
      the guaranteed full content or bounded preview.
    """
    full_content = str(content)
    meta_copy: dict[str, object] = dict(metadata) if metadata is not None else {}

    raw_quality = extra.get("extraction_quality", meta_copy.get("extraction_quality", "full"))
    extraction_quality = str(raw_quality).strip() if raw_quality is not None else "full"
    if not extraction_quality:
        extraction_quality = "full"

    raw_warnings = extra.get("fidelity_warnings", meta_copy.get("fidelity_warnings"))
    fidelity_warnings = _normalize_fidelity_warnings(raw_warnings)

    result: dict[str, object] = {}
    for key, val in extra.items():
        if key in {
            "candidate_id",
            "title",
            "content",
            "content_preview",
            "source_type",
            "metadata",
        }:
            continue
        result[key] = val

    result["candidate_id"] = candidate_id
    result["title"] = title
    result["source_type"] = source_type
    result["content"] = full_content
    result["content_preview"] = full_content[:CONTENT_PREVIEW_MAX_CHARS]
    result["metadata"] = meta_copy
    result["extraction_quality"] = extraction_quality
    result["fidelity_warnings"] = fidelity_warnings
    return result


def _candidate_id_of(doc: dict[str, object]) -> str:
    """Resolve candidate identifier from candidate_id, id, or source_id keys."""
    for key in ("candidate_id", "id", "source_id"):
        val = doc.get(key)
        if val is not None:
            text = str(val).strip()
            if text:
                return text
    return ""


def filter_selected_candidates(
    extracted_documents: Sequence[dict[str, object]],
    selected_ids: set[str],
    removed_ids: set[str],
) -> list[dict[str, object]]:
    """Return documents whose ID is in selected_ids and not in removed_ids."""
    filtered: list[dict[str, object]] = []
    for doc in extracted_documents:
        cid = _candidate_id_of(doc)
        if cid and cid in selected_ids and cid not in removed_ids:
            filtered.append(doc)
    return filtered


def validate_cloud_storage_url(url: str) -> tuple[bool, str]:
    """Validate a cloud storage URL and return ``(is_valid, error_message)``."""
    raw = (url or "").strip()
    if not raw:
        return False, "Please enter a cloud storage URL."

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if not scheme:
        return (
            False,
            (
                "Invalid URL scheme. Use https://, http://, gdrive://, onedrive://, "
                "dropbox://, or s3://."
            ),
        )
    if scheme not in ALLOWED_CLOUD_SCHEMES:
        msg = (
            f"Invalid URL scheme '{scheme}://'. Use https://, http://, gdrive://, "
            "onedrive://, dropbox://, or s3://."
        )
        return False, msg

    has_target = bool(parsed.netloc.strip() or parsed.path.strip("/"))
    if not has_target:
        return (
            False,
            "Cloud storage URL is incomplete. Include a host, bucket, or file path.",
        )

    return True, ""
