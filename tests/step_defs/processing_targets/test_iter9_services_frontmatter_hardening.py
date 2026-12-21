"""Step definitions for iter9_services_frontmatter_hardening.feature."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.services.diff_analyzer import ContentDiffAnalyzer
from notebookbridge.services.metadata_audit import MetadataAuditService
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.streaming_compactor import StreamingCompactor
from notebookbridge.services.sync_ledger import SyncMappingLedger

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/processing_targets/iter9_services_frontmatter_hardening.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "SystemMetricsCollector sanitizes non-finite and out-of-range manual overrides",
)
def test_metrics_manual_overrides_sanitized() -> None:
    """Verify manual CPU/RAM overrides reject NaN/Inf and clamp bounds."""


@scenario(
    FEATURE_FILE,
    "MetadataAuditService parses frontmatter with UTF-8 BOM, empty block, and embedded delimiters",
)
def test_metadata_audit_frontmatter_edge_cases() -> None:
    """Verify MetadataAuditService delegates frontmatter parsing accurately."""


@scenario(
    FEATURE_FILE,
    "StreamingCompactor handles UTF-8 BOM, empty frontmatter, inline delimiters, "
    "and embedded YAML delimiters",
)
def test_streaming_compactor_frontmatter_edge_cases() -> None:
    """Verify StreamingCompactor handles tricky frontmatter without corruption."""


@scenario(
    FEATURE_FILE,
    "PayloadCache rejects path-traversal digests in invalidate_digest and disk operations",
)
def test_payload_cache_path_traversal_blocked() -> None:
    """Verify non-hex/traversal digests cannot escape cache_dir."""


@scenario(
    FEATURE_FILE,
    "PayloadCache tracks doc_id when process hits an already-cached shared digest",
)
def test_payload_cache_tracks_doc_id_on_shared_hit() -> None:
    """Verify process registers doc_id on cache hit for shared digests."""


@scenario(
    FEATURE_FILE,
    "ContentDiffAnalyzer ignores single-line triple-backtick inline code when parsing headings",
)
def test_diff_analyzer_inline_triple_backticks() -> None:
    """Verify single-line triple-backtick inline code does not open a fence."""


# --- SystemMetricsCollector ---


@given("a fresh SystemMetricsCollector for manual override testing")
def given_metrics_collector(ctx: dict[str, Any]) -> None:
    ctx["collector"] = SystemMetricsCollector()


@when("manual CPU and RAM overrides are set to NaN, Infinity, negative, and out-of-range values")
def when_set_adversarial_overrides(ctx: dict[str, Any]) -> None:
    collector: SystemMetricsCollector = ctx["collector"]
    cases = [
        (float("nan"), float("nan"), 0.0, 0.0),
        (float("inf"), float("inf"), 0.0, 0.0),
        (float("-inf"), float("-inf"), 0.0, 0.0),
        (-12.5, -64.0, 0.0, 0.0),
        (142.0, 256.5, 100.0, 256.5),
    ]
    results = []
    for cpu_in, ram_in, cpu_exp, ram_exp in cases:
        collector.set_cpu_percent(cpu_in)
        collector.set_ram_usage_mb(ram_in)
        snap = collector.collect_metrics()
        results.append((snap.cpu_percent, snap.ram_usage_mb, cpu_exp, ram_exp))
    ctx["metrics_results"] = results


@then("collected metrics remain finite and within valid CPU and RAM bounds")
def then_metrics_valid(ctx: dict[str, Any]) -> None:
    for cpu_got, ram_got, cpu_exp, ram_exp in ctx["metrics_results"]:
        assert math.isfinite(cpu_got)
        assert math.isfinite(ram_got)
        assert cpu_got == cpu_exp
        assert ram_got == ram_exp


# --- MetadataAuditService ---


@given(
    "source documents with UTF-8 BOM, empty frontmatter, CRLF line endings, "
    "and embedded YAML delimiters"
)
def given_audit_docs(ctx: dict[str, Any]) -> None:
    ts = "2026-01-15T10:00:00+00:00"
    bom_body = "BOM body text"
    bom_content = f"\ufeff---\ntitle: BOM Doc\noriginal_timestamp: {ts}\n---\n{bom_body}"

    empty_body = "Empty FM body"
    empty_content = f"---\n---\n{empty_body}"

    crlf_body = "\r\nCRLF body after blank line"
    crlf_content = f"---\r\ntitle: CRLF Doc\r\noriginal_timestamp: {ts}\r\n---\r\n{crlf_body}"

    embed_body = "Embedded delimiter body"
    embed_content = (
        f"---\n"
        f"title: Embed Doc\n"
        f"note: |\n"
        f"  line1\n"
        f"  ---\n"
        f"  line2\n"
        f"original_timestamp: {ts}\n"
        f"---\n{embed_body}"
    )

    def _make(doc_id: str, title: str, content: str, body: str) -> SourceDocument:
        return SourceDocument(
            id=doc_id,
            title=title,
            content=content,
            content_hash=ContentHash.from_payload(body),
            url=f"https://example.com/{doc_id}",
            metadata=ContextMetadata(
                source_url=f"https://example.com/{doc_id}",
                resource_location=f"https://example.com/{doc_id}",
                content_type="text/markdown",
                creation_date=ts,
                modification_date=ts,
            ),
        )

    ctx["audit_docs"] = [
        _make("d_bom", "", bom_content, bom_body),
        _make("d_empty", "Empty FM", empty_content, empty_body),
        _make("d_crlf", "CRLF Doc", crlf_content, crlf_body),
        _make("d_embed", "", embed_content, embed_body),
    ]


@when("MetadataAuditService audits the documents against an empty ledger")
def when_audit_docs(ctx: dict[str, Any]) -> None:
    svc = MetadataAuditService()
    ledger = SyncMappingLedger()
    ctx["audit_report"] = svc.audit(
        docs=ctx["audit_docs"],
        ledger=ledger,
        target_type="notebooklm",
        target_destination_id="nb-iter9",
    )


@then("frontmatter metadata is preserved and content hashes match the exact document bodies")
def then_audit_passed(ctx: dict[str, Any]) -> None:
    report = ctx["audit_report"]
    assert report.issues == [], f"Unexpected audit issues: {report.issues}"
    assert report.passed is True


# --- StreamingCompactor ---


@given(
    "streaming documents with UTF-8 BOM, empty frontmatter, inline triple dashes, "
    "embedded YAML delimiters, and unclosed frontmatter"
)
def given_streaming_docs(ctx: dict[str, Any]) -> None:
    ctx["stream_docs"] = [
        SourceDocument(
            id="s_bom",
            title="BOM",
            content="\ufeff---\ntitle: Original BOM\nauthor: Alice\n---\nUnique BOM paragraph.",
        ),
        SourceDocument(
            id="s_empty",
            title="Empty FM",
            content="---\n---\nUnique empty frontmatter paragraph.",
        ),
        SourceDocument(
            id="s_inline",
            title="Inline",
            content="---foo---bar unique inline paragraph.",
        ),
        SourceDocument(
            id="s_embed",
            title="Embed",
            content=(
                "---\ntitle: Embed\nsummary: |\n  alpha\n  ---\n  beta\n---\n"
                "Unique embed paragraph."
            ),
        ),
        SourceDocument(
            id="s_unclosed",
            title="Unclosed",
            content="---\ntitle: Unclosed\nUnique unclosed paragraph.",
        ),
    ]


@when("StreamingCompactor processes the document stream")
def when_compactor_runs(ctx: dict[str, Any]) -> None:
    compactor = StreamingCompactor(chunk_size_bytes=128)
    docs, report = compactor.process_stream(ctx["stream_docs"])
    ctx["compacted_docs"] = {d.id: d for d in docs}
    ctx["compaction_report"] = report


@then("each compacted document has a single valid YAML frontmatter block and preserved body text")
def then_compacted_valid(ctx: dict[str, Any]) -> None:
    assert ctx["compaction_report"].boundary_integrity_preserved is True
    by_id = ctx["compacted_docs"]

    fm_bom, body_bom = SourceLibraryService.split_frontmatter(by_id["s_bom"].content)
    assert fm_bom.get("title") == "Original BOM"
    assert fm_bom.get("author") == "Alice"
    assert "Unique BOM paragraph." in body_bom
    assert "---" not in body_bom

    fm_empty, body_empty = SourceLibraryService.split_frontmatter(by_id["s_empty"].content)
    assert fm_empty.get("title") == "Empty FM"
    assert "Unique empty frontmatter paragraph." in body_empty

    fm_inline, body_inline = SourceLibraryService.split_frontmatter(by_id["s_inline"].content)
    assert fm_inline.get("title") == "Inline"
    assert "---foo---bar unique inline paragraph." in body_inline

    fm_embed, body_embed = SourceLibraryService.split_frontmatter(by_id["s_embed"].content)
    assert fm_embed.get("title") == "Embed"
    assert fm_embed.get("summary") == "alpha\n---\nbeta\n"
    assert body_embed.strip() == "Unique embed paragraph."

    fm_unclosed, body_unclosed = SourceLibraryService.split_frontmatter(by_id["s_unclosed"].content)
    assert fm_unclosed.get("title") == "Unclosed"
    assert "Unique unclosed paragraph." in body_unclosed


# --- PayloadCache ---


@given("a PayloadCache alongside a sibling JSON and binary file outside cache_dir")
def given_cache_and_siblings(ctx: dict[str, Any], tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    cache = PayloadCache(cache_dir=cache_dir)
    sibling_json = tmp_path / "sibling.json"
    sibling_bin = tmp_path / "sibling.bin"
    sibling_json.write_text('{"payload": "secret"}', encoding="utf-8")
    sibling_bin.write_bytes(b"secret-bin")
    ctx["cache"] = cache
    ctx["sibling_json"] = sibling_json
    ctx["sibling_bin"] = sibling_bin


@when("path-traversal digests are passed to invalidate_digest, _load_from_disk, and _save_to_disk")
def when_traversal_attempts(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    traversal = "../sibling"
    ctx["inv_result"] = cache.invalidate_digest(traversal)
    ctx["load_result"] = cache._load_from_disk(traversal)  # noqa: SLF001
    cache._save_to_disk(traversal, {"payload": "overwritten"})  # noqa: SLF001
    ctx["save_short_result"] = cache.invalidate_digest("not-a-digest")


@then("the sibling files remain untouched and no data leaks outside cache_dir")
def then_siblings_untouched(ctx: dict[str, Any]) -> None:
    assert ctx["inv_result"] is False
    assert ctx["load_result"] is None
    assert ctx["save_short_result"] is False
    assert ctx["sibling_json"].exists()
    assert ctx["sibling_json"].read_text(encoding="utf-8") == '{"payload": "secret"}'
    assert ctx["sibling_bin"].exists()
    assert ctx["sibling_bin"].read_bytes() == b"secret-bin"


@given("a PayloadCache populated with a shared payload under doc_id d1")
def given_shared_cache(ctx: dict[str, Any], tmp_path: Path) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "shared_cache")
    first = cache.process("shared content", lambda: {"v": 1}, doc_id="d1")
    ctx["shared_cache"] = cache
    ctx["shared_digest"] = first.digest


@when("process is called for doc_id d2 with the same payload and then updated to new content")
def when_d2_hits_and_updates(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["shared_cache"]
    hit_d2 = cache.process("shared content", lambda: {"v": 999}, doc_id="d2")
    upd_d2 = cache.process("new d2 content", lambda: {"v": 2}, doc_id="d2")
    ctx["hit_d2"] = hit_d2
    ctx["upd_d2"] = upd_d2
    ctx["d1_still_cached"] = cache.get("shared content")


@then("the second update invalidates doc_id d2 while preserving the shared digest for d1")
def then_d2_tracked_and_d1_kept(ctx: dict[str, Any]) -> None:
    assert ctx["hit_d2"].hit is True
    assert ctx["hit_d2"].cached_result == {"v": 1}
    assert ctx["upd_d2"].invalidated is True
    assert ctx["upd_d2"].reparsed is True
    assert ctx["d1_still_cached"].hit is True
    assert ctx["d1_still_cached"].digest == ctx["shared_digest"]


# --- ContentDiffAnalyzer ---


@given("a Markdown document containing single-line triple-backtick inline code before a heading")
def given_inline_fence_doc(ctx: dict[str, Any]) -> None:
    ctx["md_doc"] = (
        "# Intro\n```inline code```\n## Details\nImportant details here.\n## Conclusion\nDone.\n"
    )


@when("ContentDiffAnalyzer computes a delta against an empty baseline")
def when_diff_inline_fence(ctx: dict[str, Any]) -> None:
    analyzer = ContentDiffAnalyzer()
    ctx["delta"] = analyzer.compute_delta(
        entry_id="e1",
        target_uri="https://example.com/doc",
        title="Doc",
        baseline_text=None,
        current_text=ctx["md_doc"],
    )


@then("headings after the inline code line are detected as distinct sections")
def then_headings_detected(ctx: dict[str, Any]) -> None:
    headings = [s.heading for s in ctx["delta"].added_sections]
    assert headings == ["Intro", "Details", "Conclusion"]
