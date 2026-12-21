"""Step definitions for Iteration 5 deterministic fuzzing and boundary BDD tests."""

from __future__ import annotations

import random
import re
from pathlib import Path  # noqa: TC003
from typing import Any

import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.media import (
    MediaTranscriptExtractor,
    _extract_cue_timestamp,
    _html_show_notes_to_text,
)
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.extractors.parsers import HTMLParserStrategy, TextParser, parse_document
from notebookbridge.extractors.recursive_url_crawler import canonicalize_url, extract_anchor_links
from notebookbridge.extractors.tables import MarkdownTableConverter
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.streaming_compactor import StreamingCompactor

FEATURE = "../../features/sources_discovery/iter5_extractor_fuzz_boundaries.feature"
_VIMEO_RE = re.compile(r"(?:www\.|player\.)?vimeo\.com/(?:video/)?(\d+)")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _make_doc(doc_id: str, title: str, content: str, url: str = "") -> SourceDocument:
    return SourceDocument(
        id=doc_id,
        title=title,
        content=content,
        url=url,
        metadata=ContextMetadata(title=title, source_url=url),
    )


def _extract_yaml_block(markdown: str) -> dict[str, Any]:
    assert markdown.startswith("---\n"), f"Missing YAML start fence: {markdown[:80]!r}"
    parts = markdown.split("\n---\n", 1)
    assert len(parts) == 2, f"Missing YAML end fence: {markdown[:120]!r}"
    loaded = yaml.safe_load(parts[0][4:])
    assert isinstance(loaded, dict), f"YAML frontmatter is not a dict: {loaded!r}"
    return loaded


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "Empty, whitespace, null-byte, and control-char inputs across text and HTML helpers",
)
def test_degenerate_inputs() -> None:
    pass


@scenario(
    FEATURE,
    "Deeply nested HTML, unclosed tags, malformed entities, and script payloads",
)
def test_deeply_nested_and_malformed_html() -> None:
    pass


@scenario(
    FEATURE,
    "Malformed and ragged HTML and Markdown tables",
)
def test_ragged_tables() -> None:
    pass


@scenario(
    FEATURE,
    "Adversarial URLs in recursive_url_crawler and media ID extractors",
)
def test_adversarial_urls() -> None:
    pass


@scenario(
    FEATURE,
    "Malformed and non-finite timestamps in media caption parsers",
)
def test_malformed_timestamps() -> None:
    pass


@scenario(
    FEATURE,
    "BundleOptimizer, StreamingCompactor, and RedundancyPruningService boundaries",
)
def test_service_boundaries() -> None:
    pass


@scenario(
    FEATURE,
    "Obsidian filename, frontmatter, wikilink, and duplicate-title edge cases",
)
def test_obsidian_edge_cases() -> None:
    pass


@scenario(
    FEATURE,
    "Deterministic seeded fuzz campaign across extractors and formatters",
)
def test_seeded_fuzz_campaign() -> None:
    pass


@given("a set of degenerate empty, whitespace, null-byte, and control-char payloads")
def given_degenerate_payloads(ctx: dict[str, Any]) -> None:
    ctx["payloads"] = [
        "",
        " ",
        "\t\n\r\n   \u2028\u2029\ufeff",
        "\x00",
        "hello\x00world\x07\x08\x0b\x0c\x1b[31mred\x7f",
        "<p>\x00text\x01</p>",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg== \x00 tail",
        "See Chapter 1\x00 and \x00NB_CODE_0\x00 Section A > Topic B",
    ]


@when("I pass every payload through parsers, cleaners, table extraction, and obsidian helpers")
def when_run_degenerate_payloads(ctx: dict[str, Any]) -> None:
    bp = BoilerplateFilter()
    obs = ObsidianExporter()
    txt_parser = TextParser()
    html_parser = HTMLParserStrategy()
    results: list[str] = []
    for payload in ctx["payloads"]:
        _ = bp.clean_html(payload)
        _ = clean_html_to_markdown(payload)
        _ = discover_rss_feeds(payload, "https://example.com")
        _ = MarkdownTableConverter.extract_html_tables(payload)
        _ = _html_show_notes_to_text(payload)
        _ = obs.sanitize_filename(payload)
        _ = obs.convert_wikilinks(payload)
        doc_txt = txt_parser.parse(payload)
        doc_html = html_parser.parse(payload)
        doc_auto = parse_document(payload)
        results.extend([doc_txt.content, doc_html.content, doc_auto.content])
    ctx["sanitized_outputs"] = results


@then("every call succeeds without unhandled exceptions and preserves sanitized output invariants")
def then_degenerate_invariants(ctx: dict[str, Any]) -> None:
    for out in ctx["sanitized_outputs"]:
        assert isinstance(out, str)
        assert not _CTRL_RE.search(out), f"Control char leaked in sanitized output: {out!r}"


@given("deeply nested HTML documents with 250 divs and tables plus malformed markup")
def given_deep_html(ctx: dict[str, Any]) -> None:
    deep_divs = "<div>" * 250 + "<p>Deep payload</p>" + "</div>" * 250
    deep_tables = "<table><tr><td>" * 250 + "Leaf" + "</td></tr></table>" * 250
    malformed = (
        "<html><head><title>Evil &bogus; &#999999999; &#xZZZZ;</title>"
        '<link rel="alternate" type="application/rss+xml" href="http://[bad">'
        "</head><body>"
        '<script type="text/javascript" data-x=">">alert("xss1")</script>'
        "<style>.a{content:'<p>hi</p>';}</style>"
        "<noscript>enable js</noscript>"
        '<div class="cookie-banner">accept</div>'
        "<div><span>unclosed <b>bold <i>italic"
        "</body></html>"
    )
    ctx["html_docs"] = [deep_divs, deep_tables, malformed]


@when("I clean HTML, strip boilerplate, discover feeds, and extract tables")
def when_process_deep_html(ctx: dict[str, Any]) -> None:
    bp = BoilerplateFilter()
    ctx["cleaned"] = [clean_html_to_markdown(h) for h in ctx["html_docs"]]
    ctx["bp_cleaned"] = [bp.clean_html(h) for h in ctx["html_docs"]]
    ctx["feeds"] = [discover_rss_feeds(h, "https://example.com") for h in ctx["html_docs"]]
    ctx["tables"] = [MarkdownTableConverter.extract_html_tables(h) for h in ctx["html_docs"]]


@then("extraction terminates without recursion errors and omits script and style payloads")
def then_deep_html_ok(ctx: dict[str, Any]) -> None:
    assert "alert(" not in ctx["cleaned"][2]
    assert "alert(" not in ctx["bp_cleaned"][2]
    assert "accept" not in ctx["bp_cleaned"][2]
    assert all(isinstance(t, list) for t in ctx["tables"])


@given("ragged HTML tables with uneven rows, empty headers, pipes, newlines, and span attributes")
def given_ragged_tables(ctx: dict[str, Any]) -> None:
    ctx["table_html"] = """
    <table></table>
    <table><thead></thead><tbody><tr></tr></tbody></table>
    <table>
      <tr><th></th><th>Col|B</th></tr>
      <tr><td>a\nb</td><td>c</td><td>extra1</td><td>extra2</td></tr>
      <tr><td colspan="2">merged</td></tr>
    </table>
    <table>
      <tr><td rowspan="2">r1</td><td>r2</td></tr>
      <tr><td>only_one</td></tr>
    </table>
    """
    ctx["matrix_tables"] = [
        ([], []),
        (["", ""], []),
        ([], [["a|b", "c\nd", "e"]]),
        (["H1"], [["1", "2", "3"], ["4"]]),
    ]


@when("I convert them with MarkdownTableConverter")
def when_convert_tables(ctx: dict[str, Any]) -> None:
    md_tables = MarkdownTableConverter.extract_html_tables(ctx["table_html"])
    for headers, rows in ctx["matrix_tables"]:
        md = MarkdownTableConverter.matrix_to_markdown(headers, rows)
        if md:
            md_tables.append(md)
    ctx["md_tables"] = md_tables


@then("every emitted Markdown table has consistent column counts and escaped cell separators")
def then_tables_consistent(ctx: dict[str, Any]) -> None:
    assert ctx["md_tables"], "Expected at least one non-empty markdown table"
    for md in ctx["md_tables"]:
        lines = md.splitlines()
        assert len(lines) >= 2
        col_counts = [len(re.split(r"(?<!\\)\|", line)) - 2 for line in lines]
        assert len(set(col_counts)) == 1, f"Ragged columns in table:\n{md}"


@given("a list of adversarial URLs including malformed IPv6, schemes, fragments, and long paths")
def given_adversarial_urls(ctx: dict[str, Any]) -> None:
    ctx["urls"] = [
        "",
        "   ",
        "#section-only",
        "javascript:alert(1)",
        "data:text/html,<script>x</script>",
        "mailto:user@example.com",
        "ftp://example.com/file",
        "/relative/path/?b=2&a=1&a=0",
        "https://EXAMPLE.COM:443/path///",
        "http://example.com:80/foo/?x=1#frag",
        "http://[::1]:80/v6/",
        "http://[invalid-ipv6",
        "https://münchen.de/über/" + ("a" * 2050),
        "https://example.com/path\nwith\rcontrol\x00chars",
    ]


@when("I canonicalize URLs, extract anchor links, and parse YouTube and Vimeo IDs")
def when_process_urls(ctx: dict[str, Any]) -> None:
    extractor = MediaTranscriptExtractor()
    canon_results: list[str] = []
    yt_ids: list[str | None] = []
    vimeo_ids: list[str | None] = []
    for url in ctx["urls"]:
        canon_results.append(canonicalize_url(url, base_url="https://example.com/base/"))
        yt_ids.append(extractor.extract_youtube_id(url))
        vimeo_ids.append(extractor._extract_vimeo_id(url, _VIMEO_RE))  # noqa: SLF001
    html_links = " ".join(f'<a href="{u}">x</a>' for u in ctx["urls"])
    ctx["canon_results"] = canon_results
    ctx["yt_ids"] = yt_ids
    ctx["vimeo_ids"] = vimeo_ids
    ctx["extracted_links"] = extract_anchor_links(html_links, base_url="https://example.com/base/")


@then("no URL helper raises unexpected exceptions and unsafe schemes are rejected")
def then_urls_safe(ctx: dict[str, Any]) -> None:
    for link in ctx["extracted_links"] + [c for c in ctx["canon_results"] if c]:
        assert link.startswith(("http://", "https://")), f"Unsafe URL survived: {link!r}"


@given("VTT, SRT, timedtext XML, and Podcasting 2.0 JSON payloads with NaN, Inf, and bool times")
def given_bad_timestamps(ctx: dict[str, Any]) -> None:
    ctx["cue_lines"] = [
        "00:00:nan --> 00:00:05.000",
        "00:00:inf --> 00:00:05.000",
        "-01:02:03.500 --> 00:01:00.000",
        "00:inf --> 01:00",
        "not-a-timestamp",
    ]
    ctx["json_payloads"] = [
        '{"segments": [{"startTime": NaN, "body": "hello nan"}]}',
        '{"segments": [{"startTime": Infinity, "body": "hello inf"}]}',
        '{"segments": [{"startTime": -Infinity, "body": "hello ninf"}]}',
        '{"segments": [{"startTime": true, "body": "hello bool"}]}',
        '{"segments": [{"startTime": -5.5, "body": "hello neg"}]}',
    ]
    ctx["xml_payloads"] = [
        '<transcript><text start="nan" dur="1">hi</text></transcript>',
        '<transcript><text start="inf" dur="nan">hi</text></transcript>',
        '<transcript><text start="1.5" dur="inf">hi</text></transcript>',
    ]


@when("I parse each caption payload with timestamps enabled")
def when_parse_bad_timestamps(ctx: dict[str, Any]) -> None:
    ext = MediaTranscriptExtractor()
    ctx["cue_out"] = [_extract_cue_timestamp(line) for line in ctx["cue_lines"]]
    ctx["json_out"] = [
        ext._parse_caption_payload(p, include_timestamps=True)  # noqa: SLF001
        for p in ctx["json_payloads"]
    ]
    ctx["xml_out"] = [
        ext._parse_caption_payload(p, include_timestamps=True)  # noqa: SLF001
        for p in ctx["xml_payloads"]
    ]


@then("no caption parser raises ValueError or OverflowError")
def then_bad_timestamps_ok(ctx: dict[str, Any]) -> None:
    assert all(isinstance(x, str) for x in ctx["cue_out"])
    assert all(isinstance(x, str) for x in ctx["json_out"])
    assert all(isinstance(x, str) for x in ctx["xml_out"])
    # Bool True should not be formatted as [00:01] timestamp
    assert not ctx["json_out"][3].startswith("[00:01]"), (
        f"Bool startTime formatted as timestamp: {ctx['json_out'][3]!r}"
    )


@given("boundary document lists with empty input, huge items, duplicates, unicode, and YAML chars")
def given_service_boundary_docs(ctx: dict[str, Any]) -> None:
    huge_content = " ".join(["word"] * 500)
    yaml_title = 'Title: "quoted" \\ backslash\nsecond line'
    ctx["docs"] = [
        _make_doc("d1", yaml_title, "Alpha beta gamma delta.\n\n   \n\nAlpha beta gamma delta."),
        _make_doc("d2", "Unicode", "日本語のテスト 😀😀😀\n\n日本語のテスト 😀😀😀"),
        _make_doc("d3", "Huge", huge_content),
        _make_doc("d4", "Dup", huge_content),
        _make_doc("d5", "Empty", "   \n\t\n   "),
    ]


@when("I run bundling, streaming compaction, and redundancy pruning")
def when_run_services(ctx: dict[str, Any]) -> None:
    opt = BundleOptimizer()
    ctx["bundles_empty"] = opt.create_optimal_bundles([], max_words_per_bundle=100)
    ctx["bundles_small"] = opt.create_optimal_bundles(ctx["docs"], max_words_per_bundle=5)
    ctx["bundles_zero"] = opt.create_optimal_bundles(ctx["docs"], max_words_per_bundle=0)

    compactor = StreamingCompactor(chunk_size_bytes=64, memory_budget_bytes=1024 * 1024)
    ctx["compacted"], ctx["report"] = compactor.process_stream(ctx["docs"])
    ctx["compacted_empty"], ctx["report_empty"] = compactor.process_stream([])

    pruner = RedundancyPruningService(max_doc_similarity=0.85)
    ctx["pruned_empty"] = pruner.prune_near_duplicates([])
    ctx["pruned"] = pruner.prune_near_duplicates(ctx["docs"])
    ctx["deduped_doc"] = pruner.deduplicate_paragraphs(ctx["docs"][0])
    ctx["deduped_empty_ws"] = pruner.deduplicate_paragraphs(ctx["docs"][4])
    ctx["deduped_across"] = pruner.deduplicate_paragraphs_across_documents(ctx["docs"])


@then("outputs satisfy word, boundary, valid YAML frontmatter, and deduplication invariants")
def then_services_ok(ctx: dict[str, Any]) -> None:
    assert ctx["bundles_empty"] == []
    assert len(ctx["bundles_small"]) >= 4
    assert len(ctx["bundles_zero"]) == len(ctx["docs"])
    assert ctx["report_empty"].total_documents_processed == 0
    assert ctx["report"].boundary_integrity_preserved is True
    assert ctx["pruned_empty"] == []
    assert len(ctx["pruned"]) < len(ctx["docs"])
    # Compactor YAML frontmatter for quoted/backslash/multiline title must be valid YAML
    fm = _extract_yaml_block(ctx["compacted"][0].content)
    assert "quoted" in str(fm.get("title", ""))


@given("Obsidian documents with empty, reserved, multiline, duplicate, and overlong titles")
def given_obsidian_docs(ctx: dict[str, Any]) -> None:
    long_title = "a" * 300
    long_unicode_title = "日" * 120
    ctx["obs_docs"] = [
        _make_doc("o1", "", "Body empty title"),
        _make_doc("o2", "CON", "Windows reserved CON"),
        _make_doc("o3", "nul", "Windows reserved nul"),
        _make_doc("o4", 'Bad: "title"\nwith newline', "Body multiline"),
        _make_doc("o5", "Duplicate Title", "Same content A"),
        _make_doc("o6", "Duplicate Title", "Same content A"),
        _make_doc("o7", "Duplicate Title", "Same content A"),
        _make_doc("o8", long_title, "Body long ascii"),
        _make_doc("o9", long_unicode_title, "Body long unicode"),
    ]


@when("I sanitize filenames, format documents, and export a vault to a temporary directory")
def when_export_obsidian(ctx: dict[str, Any], tmp_path: Path) -> None:
    exporter = ObsidianExporter()
    ctx["exporter"] = exporter
    ctx["filenames"] = [exporter.sanitize_filename(d.title) for d in ctx["obs_docs"]]
    ctx["formatted"] = [exporter.format_document(d) for d in ctx["obs_docs"]]
    ctx["exported"] = exporter.export_vault(ctx["obs_docs"], tmp_path, generate_index=True)


@then("all filenames are filesystem-safe, under 255 bytes, valid YAML, and collision-free")
def then_obsidian_ok(ctx: dict[str, Any]) -> None:
    for name in ctx["filenames"]:
        assert name.endswith(".md")
        assert len(name.encode("utf-8")) <= 255, f"Filename exceeds 255 bytes: {len(name)}"
        stem = name[:-3].upper()
        assert stem not in {"CON", "PRN", "AUX", "NUL", "COM1", "LPT1"}, (
            f"Windows reserved filename not sanitized: {name}"
        )
    for formatted in ctx["formatted"]:
        _ = _extract_yaml_block(formatted)
    # 9 docs + 1 _Vault_Index.md = 10 unique exported files
    exported_names = {p.name for p in ctx["exported"]}
    assert len(exported_names) == len(ctx["obs_docs"]) + 1, (
        f"Duplicate titles collided: {len(exported_names)} unique for {len(ctx['obs_docs'])} docs"
    )


@given("a deterministic random generator seeded with 20261221")
def given_rng(ctx: dict[str, Any]) -> None:
    ctx["rng"] = random.Random(20261221)  # noqa: S311


@when("I execute 80 randomized fuzz iterations across HTML, tables, URLs, captions, and Obsidian")
def when_run_fuzz(ctx: dict[str, Any]) -> None:
    rng: random.Random = ctx["rng"]
    alphabet = "abcXYZ0123<>\"'&/:?#[]\\|\n\r\t \x00\x07\x1bé日😀"
    bp = BoilerplateFilter()
    obs = ObsidianExporter()
    ext = MediaTranscriptExtractor()
    comp = StreamingCompactor(chunk_size_bytes=32, memory_budget_bytes=1024 * 1024)
    pruner = RedundancyPruningService()
    errors: list[str] = []

    for i in range(80):
        raw = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 120)))
        try:
            _ = bp.clean_html(raw)
            _ = clean_html_to_markdown(raw)
            _ = discover_rss_feeds(raw, "https://example.com")
            _ = MarkdownTableConverter.extract_html_tables(
                f"<table><tr><td>{raw}</td></tr></table>"
            )
            _ = canonicalize_url(raw, base_url="https://example.com")
            _ = extract_anchor_links(raw, base_url="https://example.com")
            _ = ext.extract_youtube_id(raw)
            _ = ext._extract_vimeo_id(raw, _VIMEO_RE)  # noqa: SLF001
            _ = ext._parse_caption_payload(raw, include_timestamps=True)  # noqa: SLF001
            _ = _extract_cue_timestamp(raw)
            _ = _html_show_notes_to_text(raw)
            fname = obs.sanitize_filename(raw)
            assert len(fname.encode("utf-8")) <= 255
            doc = _make_doc(f"f{i}", raw, raw)
            _ = _extract_yaml_block(obs.format_document(doc))
            comp_docs, _ = comp.process_stream([doc])
            _ = _extract_yaml_block(comp_docs[0].content)
            _ = pruner.deduplicate_paragraphs(doc)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"iter {i}: {type(exc).__name__}: {exc}")
    ctx["fuzz_errors"] = errors


@then("zero unexpected exceptions or broken invariants occur")
def then_fuzz_clean(ctx: dict[str, Any]) -> None:
    assert not ctx["fuzz_errors"], "Fuzz errors:\n" + "\n".join(ctx["fuzz_errors"][:15])
