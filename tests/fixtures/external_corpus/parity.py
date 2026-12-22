"""Pure text-parity utilities comparing NotebookBridge output to NotebookLM."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

HIGH_ROI_PARITY_IDS: tuple[str, ...] = (
    "tika_pdf_journal_parser",
    "tika_pdf_ocr",
    "pypdf_latex_multicolumn",
    "pypdf_arabic_habibi",
    "tika_docx_footnotes",
    "tika_pptx_mschart",
    "tika_xlsx_columnar",
)

_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_MAX_SEQ_MATCHER_CHARS = 50_000
_MAX_SNIPPET_CHARS = 60
_PREFERRED_MIN_WORDS = 2
_PREFERRED_MAX_WORDS = 12
_SUBSTANTIVE_MIN_WORDS = 3
_MAX_NOTE_MISSING_PHRASES = 2


@dataclass(frozen=True)
class ParityMetrics:
    """Comparison metrics between NotebookBridge and NotebookLM parsed text."""

    entry_id: str
    filename: str
    nb_words: int
    nlm_words: int
    yield_ratio: float
    jaccard_overlap: float
    containment_overlap: float
    sequence_similarity: float
    missing_phrases: tuple[str, ...]
    status: Literal["PASS", "WARN", "FAIL"]
    note: str = ""


def normalize_text(text: str) -> str:
    """Apply Unicode NFKC normalization and collapse whitespace runs."""
    normalized = unicodedata.normalize("NFKC", text)
    return _WHITESPACE_RE.sub(" ", normalized).strip()


def tokenize(text: str) -> list[str]:
    """Casefold normalized text and extract Unicode word tokens."""
    normalized = normalize_text(text).casefold()
    return _TOKEN_RE.findall(normalized)


def _to_ascii(value: str) -> str:
    return value.encode("ascii", errors="replace").decode("ascii")


def extract_missing_phrases(
    nb_text: str,
    nlm_text: str,
    *,
    max_phrases: int = 5,
) -> tuple[str, ...]:
    """Return heading-like or substantive NLM lines absent from NB text."""
    if max_phrases <= 0:
        return ()

    nb_norm_cf = normalize_text(nb_text).casefold()
    preferred: list[str] = []
    fallback: list[str] = []
    seen: set[str] = set()

    for raw_line in nlm_text.splitlines():
        line = normalize_text(raw_line)
        if not line or not any(ch.isalpha() for ch in line):
            continue

        word_count = len(tokenize(line))
        if word_count == 0:
            continue

        snippet = line[:_MAX_SNIPPET_CHARS].rstrip()
        key = snippet.casefold()
        if key in seen or key in nb_norm_cf:
            continue
        seen.add(key)

        if _PREFERRED_MIN_WORDS <= word_count <= _PREFERRED_MAX_WORDS:
            preferred.append(snippet)
            if len(preferred) >= max_phrases:
                return tuple(preferred)
        elif word_count >= _SUBSTANTIVE_MIN_WORDS:
            fallback.append(snippet)

    combined = preferred + fallback
    return tuple(combined[:max_phrases])


def compute_parity_metrics(
    entry_id: str,
    filename: str,
    nb_text: str,
    nlm_text: str,
    *,
    pass_yield_min: float = 0.70,
    warn_yield_min: float = 0.40,
    pass_containment_min: float = 0.65,
    warn_containment_min: float = 0.40,
    max_missing_phrases: int = 5,
) -> ParityMetrics:
    """Compute word-yield, token-overlap, and sequence-similarity parity metrics."""
    nb_norm = normalize_text(nb_text)
    nlm_norm = normalize_text(nlm_text)
    nb_tokens = tokenize(nb_norm)
    nlm_tokens = tokenize(nlm_norm)
    nb_words = len(nb_tokens)
    nlm_words = len(nlm_tokens)

    if nb_words == 0 and nlm_words == 0:
        return ParityMetrics(
            entry_id=entry_id,
            filename=filename,
            nb_words=0,
            nlm_words=0,
            yield_ratio=1.0,
            jaccard_overlap=1.0,
            containment_overlap=1.0,
            sequence_similarity=1.0,
            missing_phrases=(),
            status="PASS",
            note="both_empty",
        )

    if nlm_words == 0 and nb_words > 0:
        return ParityMetrics(
            entry_id=entry_id,
            filename=filename,
            nb_words=nb_words,
            nlm_words=0,
            yield_ratio=float("inf"),
            jaccard_overlap=0.0,
            containment_overlap=0.0,
            sequence_similarity=0.0,
            missing_phrases=(),
            status="WARN",
            note="nlm_empty",
        )

    if nb_words == 0 and nlm_words > 0:
        missing = extract_missing_phrases(
            nb_text,
            nlm_text,
            max_phrases=max_missing_phrases,
        )
        return ParityMetrics(
            entry_id=entry_id,
            filename=filename,
            nb_words=0,
            nlm_words=nlm_words,
            yield_ratio=0.0,
            jaccard_overlap=0.0,
            containment_overlap=0.0,
            sequence_similarity=0.0,
            missing_phrases=missing,
            status="FAIL",
            note="nb_empty",
        )

    nb_set = set(nb_tokens)
    nlm_set = set(nlm_tokens)
    intersection_size = len(nb_set & nlm_set)
    union_size = len(nb_set | nlm_set)

    yield_ratio = nb_words / nlm_words
    jaccard_overlap = intersection_size / union_size
    containment_overlap = intersection_size / len(nlm_set)
    sequence_similarity = SequenceMatcher(
        None,
        nb_norm[:_MAX_SEQ_MATCHER_CHARS],
        nlm_norm[:_MAX_SEQ_MATCHER_CHARS],
    ).ratio()
    missing_phrases = extract_missing_phrases(
        nb_text,
        nlm_text,
        max_phrases=max_missing_phrases,
    )

    status: Literal["PASS", "WARN", "FAIL"]
    if yield_ratio >= pass_yield_min and containment_overlap >= pass_containment_min:
        status = "PASS"
    elif yield_ratio >= warn_yield_min and containment_overlap >= warn_containment_min:
        status = "WARN"
    else:
        status = "FAIL"

    return ParityMetrics(
        entry_id=entry_id,
        filename=filename,
        nb_words=nb_words,
        nlm_words=nlm_words,
        yield_ratio=yield_ratio,
        jaccard_overlap=jaccard_overlap,
        containment_overlap=containment_overlap,
        sequence_similarity=sequence_similarity,
        missing_phrases=missing_phrases,
        status=status,
    )


def _format_ratio(value: float) -> str:
    if math.isinf(value):
        return "inf"
    return f"{value:.2f}"


def _format_notes(metric: ParityMetrics) -> str:
    parts: list[str] = []
    if metric.note:
        parts.append(metric.note)
    if metric.missing_phrases:
        snippets = ", ".join(metric.missing_phrases[:_MAX_NOTE_MISSING_PHRASES])
        parts.append(f"missing: {snippets}")
    return _to_ascii("; ".join(parts))


def format_parity_table(metrics: Sequence[ParityMetrics]) -> str:
    """Format parity metrics as a strictly ASCII table."""
    headers = ("ID", "NB", "NLM", "Yield", "Jaccard", "Contain", "SeqSim", "Status", "Notes")
    rows = [
        (
            _to_ascii(m.entry_id),
            str(m.nb_words),
            str(m.nlm_words),
            _format_ratio(m.yield_ratio),
            f"{m.jaccard_overlap:.2f}",
            f"{m.containment_overlap:.2f}",
            f"{m.sequence_similarity:.2f}",
            m.status,
            _format_notes(m),
        )
        for m in metrics
    ]

    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def _render_row(cells: Sequence[str]) -> str:
        return " | ".join(
            cell.ljust(widths[idx]) if idx in {0, 7, 8} else cell.rjust(widths[idx])
            for idx, cell in enumerate(cells)
        ).rstrip()

    header_line = _render_row(headers)
    sep_line = "-+-".join("-" * width for width in widths)
    body_lines = [_render_row(row) for row in rows]
    return "\n".join([header_line, sep_line, *body_lines])


def load_high_roi_entries(
    manifest_path: Path,
    cache_dir: Path,
    entry_ids: Sequence[str] = HIGH_ROI_PARITY_IDS,
) -> list[dict[str, Any]]:
    """Load requested corpus manifest entries and attach resolved cache paths."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_id: dict[str, dict[str, Any]] = {str(entry["id"]): entry for entry in manifest["entries"]}

    resolved: list[dict[str, Any]] = []
    for entry_id in entry_ids:
        if entry_id not in by_id:
            msg = f"Entry ID not found in manifest: {entry_id}"
            raise KeyError(msg)
        entry = dict(by_id[entry_id])
        entry["path"] = cache_dir / str(entry["filename"])
        resolved.append(entry)
    return resolved
