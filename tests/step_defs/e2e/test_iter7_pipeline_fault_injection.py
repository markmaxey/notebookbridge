"""Step definitions for Iteration 7 cross-module pipeline fault injection BDD tests."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ConsolidatedSource, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.extractors.recursive_url_crawler import RecursiveUrlCrawler
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.notebook_compaction import (
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.streaming_compactor import StreamingCompactor

FEATURE_FILE = "../../features/e2e/iter7_pipeline_fault_injection.feature"


def _leftover_tmp_files(root: Path) -> list[Path]:
    return list(root.rglob("*.tmp"))


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "End-to-end crawler through Obsidian export recovers from HTTP and redirect faults",
)
def test_e2e_crawler_through_obsidian_fault_recovery() -> None:
    """Scenario 1."""


@scenario(
    FEATURE_FILE,
    "HTML cleaner handles empty, malformed, binary, deeply nested, and script-edge payloads",
)
def test_html_cleaner_fault_resilience() -> None:
    """Scenario 2."""


@scenario(
    FEATURE_FILE,
    "Crawler stops cleanly when fetch is cancelled mid-crawl",
)
def test_crawler_cancellation_mid_crawl() -> None:
    """Scenario 3."""


@scenario(
    FEATURE_FILE,
    "Streaming compactor and bundle optimizer handle zero-byte, giant, duplicate, and emoji titles",
)
def test_compactor_and_bundle_optimizer_edge_cases() -> None:
    """Scenario 4."""


@scenario(
    FEATURE_FILE,
    "Local backup prevents collision overwrites, truncates long IDs, and cleans up on OSError",
)
def test_local_backup_collisions_long_ids_and_oserror() -> None:
    """Scenario 5."""


@scenario(
    FEATURE_FILE,
    "LocalNotebookExporter prevents collision overwrites, truncates long IDs, and writes"
    " atomically",
)
def test_local_notebook_exporter_collisions_long_ids_and_atomic() -> None:
    """Scenario 6."""


@scenario(
    FEATURE_FILE,
    "ObsidianExporter sanitizes unsafe collision suffixes, handles YAML injection, and writes"
    " atomically",
)
def test_obsidian_exporter_sanitization_yaml_and_atomic() -> None:
    """Scenario 7."""


@given(
    "a crawler target graph with partial HTTP errors, blocked redirects, redirect loops, cycles,"
    " and depth limits"
)
def given_crawler_graph(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["tmp_path"] = tmp_path
    ctx["seed_urls"] = [
        "https://example.com/root",
        "https://example.com/http500",
        "https://example.com/redir-js",
        "https://example.com/redir-file",
        "https://example.com/redir-local",
        "https://example.com/redir-loop",
    ]
    ctx["responses"] = {
        "https://example.com/root": httpx.Response(
            200,
            text=(
                "<html><title>Root Page</title><body>"
                "<p>Root body content with useful details.</p>"
                '<a href="https://example.com/child">Child</a>'
                '<a href="https://example.com/root">Cycle</a>'
                "</body></html>"
            ),
        ),
        "https://example.com/child": httpx.Response(
            200,
            text=(
                "<html><title>Child Page</title><body>"
                "<p>Child body content with distinct facts.</p>"
                '<a href="https://example.com/deep">Deep</a>'
                "</body></html>"
            ),
        ),
        "https://example.com/deep": httpx.Response(
            200,
            text="<html><title>Deep Page</title><body><p>Beyond depth limit.</p></body></html>",
        ),
        "https://example.com/http500": httpx.Response(500, text="Internal Server Error"),
        "https://example.com/redir-js": httpx.Response(
            302, headers={"location": "javascript:alert(1)"}
        ),
        "https://example.com/redir-file": httpx.Response(
            302, headers={"location": "file:///etc/passwd"}
        ),
        "https://example.com/redir-local": httpx.Response(
            302, headers={"location": "http://127.0.0.1/admin"}
        ),
        "https://example.com/redir-loop": httpx.Response(
            302, headers={"location": "https://example.com/redir-loop"}
        ),
    }


@when(
    "the documents flow through HTML cleaning, streaming compaction, bundle optimization,"
    " deduplication, source library, and Obsidian export"
)
def when_full_pipeline_runs(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    responses: dict[str, httpx.Response] = ctx["responses"]

    def fake_get(url: str, **_kwargs: Any) -> httpx.Response:
        return responses.get(url, httpx.Response(404, text="Not Found"))

    crawler = RecursiveUrlCrawler(max_pages_per_domain=2, max_depth=1)
    with patch("notebookbridge.extractors.recursive_url_crawler.httpx.get", side_effect=fake_get):
        outcome = crawler.crawl_with_report(ctx["seed_urls"])

    cleaned_docs: list[SourceDocument] = []
    for doc in outcome.documents:
        md = clean_html_to_markdown(doc.content, url=doc.url or "")
        cleaned_docs.append(
            SourceDocument(
                id=doc.id,
                title=doc.title,
                content=md,
                url=doc.url,
                metadata=doc.metadata,
            )
        )

    compactor = StreamingCompactor(chunk_size_bytes=128, memory_budget_bytes=10 * 1024 * 1024)
    compacted_docs, report = compactor.process_stream(cleaned_docs)

    optimizer = BundleOptimizer()
    bundles = optimizer.create_optimal_bundles(compacted_docs, max_words_per_bundle=500)

    dedup = DeduplicationService()
    state = IngestionState()
    statuses = [dedup.classify_source_change(doc, state) for doc in compacted_docs]

    library = SourceLibraryService()
    ws_dir = tmp_path / "library"
    library_paths = [
        library.write_source(doc, ws_dir, relative_subdir="ingested") for doc in compacted_docs
    ]

    vault_dir = tmp_path / "vault"
    exporter = ObsidianExporter()
    vault_paths = exporter.export_vault([*compacted_docs, *bundles], vault_dir)

    ctx["outcome"] = outcome
    ctx["report"] = report
    ctx["bundles"] = bundles
    ctx["statuses"] = statuses
    ctx["library_paths"] = library_paths
    ctx["vault_paths"] = vault_paths


@then(
    "valid pages are exported cleanly with zero leftover temp files and all unsafe redirects are"
    " blocked"
)
def then_full_pipeline_verified(ctx: dict[str, Any]) -> None:
    outcome = ctx["outcome"]
    assert len(outcome.documents) == 2
    assert len(outcome.failures) == 5
    assert all(f.reason in {"http_status", "transport"} for f in outcome.failures)
    assert ctx["report"].boundary_integrity_preserved is True
    assert len(ctx["bundles"]) >= 1
    assert all(s == SourceChangeStatus.NEW for s in ctx["statuses"])
    assert all(p.exists() for p in ctx["library_paths"])
    assert all(p.exists() for p in ctx["vault_paths"])
    assert _leftover_tmp_files(ctx["tmp_path"]) == []


@given(
    "a collection of malformed, empty, binary-noise, deeply nested, and unclosed script or style"
    " HTML payloads"
)
def given_html_payloads(ctx: dict[str, Any]) -> None:
    ctx["html_payloads"] = [
        ("empty", ""),
        ("whitespace", "   \n\t  "),
        ("binary", "\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"),
        ("deep", "<div>" * 2000 + "<p>Deep safe text</p>" + "</div>" * 2000),
        ("unclosed_script", "<p>Visible text</p><script>alert(1)"),
        ("unclosed_style", "<p>Styled text</p><style>body{color:red}"),
        ("script_only", "<script>var leaked = 'secret';</script>"),
        ("ctrl_chars", "<html><body><p>Alpha\x00Beta\x0bGamma\x0cDelta</p></body></html>"),
        (
            "bad_rss",
            (
                '<link rel="alternate" type="application/rss+xml" href="javascript:alert(1)">'
                '<link rel="alternate" type="application/atom+xml" href="/feed.xml">'
            ),
        ),
    ]


@when("each payload is cleaned to Markdown and scanned for RSS feeds")
def when_html_payloads_cleaned(ctx: dict[str, Any]) -> None:
    results: dict[str, tuple[str, list[str]]] = {}
    for name, payload in ctx["html_payloads"]:
        cleaned = clean_html_to_markdown(payload, url="https://example.com")
        base_url = "http://[invalid" if name == "bad_rss" else "https://example.com"
        feeds = discover_rss_feeds(payload, base_url=base_url)
        results[name] = (cleaned, feeds)
    ctx["html_results"] = results


@then("every payload completes without raising and strips unsafe script and style tags")
def then_html_results_valid(ctx: dict[str, Any]) -> None:
    results = ctx["html_results"]
    assert results["empty"][0] == ""
    assert results["whitespace"][0] == ""
    assert "Deep safe text" in results["deep"][0]
    assert "alert(1)" not in results["unclosed_script"][0]
    assert "Visible text" in results["unclosed_script"][0]
    assert "color:red" not in results["unclosed_style"][0]
    assert "Styled text" in results["unclosed_style"][0]
    assert results["script_only"][0] == ""
    assert results["bad_rss"][1] == []


@given("a multi-page crawl graph and a cancellation event triggered after the first page")
def given_cancellable_crawl(ctx: dict[str, Any]) -> None:
    ctx["cancel_event"] = threading.Event()
    ctx["pages"] = {
        "https://example.com/1": '<a href="https://example.com/2">Next</a><p>One</p>',
        "https://example.com/2": '<a href="https://example.com/3">Next</a><p>Two</p>',
        "https://example.com/3": "<p>Three</p>",
    }


@when("crawl_with_report executes")
def when_crawl_with_report_executes(ctx: dict[str, Any]) -> None:
    cancel_event: threading.Event = ctx["cancel_event"]
    pages: dict[str, str] = ctx["pages"]

    def fetcher(url: str) -> str:
        return pages[url]

    def on_progress(_count: int, _url: str) -> None:
        cancel_event.set()

    crawler = RecursiveUrlCrawler(max_pages_per_domain=10, max_depth=3, fetcher=fetcher)
    ctx["cancel_outcome"] = crawler.crawl_with_report(
        "https://example.com/1",
        cancel_event=cancel_event,
        progress_callback=on_progress,
    )


@then("the outcome is marked cancelled with partial results and no exceptions")
def then_crawl_cancelled(ctx: dict[str, Any]) -> None:
    outcome = ctx["cancel_outcome"]
    assert outcome.cancelled is True
    assert len(outcome.documents) == 1
    assert outcome.failures == []


@given(
    "documents containing zero-byte content, a giant document exceeding the word budget,"
    " duplicate titles, and emoji YAML-injection titles"
)
def given_compactor_docs(ctx: dict[str, Any]) -> None:
    ctx["compactor_docs"] = [
        SourceDocument(id="empty", title="Empty Doc", content=""),
        SourceDocument(
            id="emoji1",
            title="Rocket 🚀 Title: # ---\nLine2",
            content="Shared paragraph.\n\nUnique alpha paragraph.",
        ),
        SourceDocument(
            id="emoji2",
            title="Rocket 🚀 Title: # ---\nLine2",
            content="Shared paragraph.\n\nUnique beta paragraph.",
        ),
        SourceDocument(id="giant", title="Giant", content="token " * 1500),
    ]


@when("the documents are processed by StreamingCompactor and BundleOptimizer")
def when_compactor_and_optimizer_run(ctx: dict[str, Any]) -> None:
    compactor = StreamingCompactor(chunk_size_bytes=64, memory_budget_bytes=10 * 1024 * 1024)
    compacted, report = compactor.process_stream(ctx["compactor_docs"])
    optimizer = BundleOptimizer()
    bundles = optimizer.create_optimal_bundles(compacted, max_words_per_bundle=120)
    ctx["compacted"] = compacted
    ctx["compactor_report"] = report
    ctx["opt_bundles"] = bundles


@then("boundary integrity is preserved and the giant document is isolated in its own bundle")
def then_compactor_and_optimizer_verified(ctx: dict[str, Any]) -> None:
    report = ctx["compactor_report"]
    bundles = ctx["opt_bundles"]
    assert report.boundary_integrity_preserved is True
    assert report.paragraphs_deduplicated >= 1
    giant_bundles = [b for b in bundles if "giant" in b.source_ids]
    assert len(giant_bundles) == 1
    assert giant_bundles[0].source_ids == ("giant",)


@given("source documents with colliding IDs and an oversized UTF-8 ID")
def given_colliding_and_long_id_docs(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["tmp_path"] = tmp_path
    ctx["collision_docs"] = [
        SourceDocument(id="doc_3", title="First", content="alpha"),
        SourceDocument(id="doc", title="Second", content="beta"),
        SourceDocument(id="doc", title="Third", content="gamma"),
        SourceDocument(id="z" * 300, title="Long ID", content="delta"),
    ]


@when(
    "SingleNotebookCompactionEngine creates a local backup and also encounters a mid-backup OSError"
)
def when_local_backup_runs(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    engine = SingleNotebookCompactionEngine()
    docs: list[SourceDocument] = ctx["collision_docs"]

    ok_dir = engine.create_local_backup("test-nb", docs, tmp_path / "ok_archives")
    ctx["backup_ok_dir"] = ok_dir

    fail_archive = tmp_path / "fail_archives"
    real_replace = Path.replace
    calls = {"count": 0}

    def flaky_replace(self: Path, target: Path) -> Path:
        calls["count"] += 1
        if calls["count"] == 2:
            msg = "simulated disk full"
            raise OSError(msg)
        return real_replace(self, target)

    with (
        patch.object(Path, "replace", flaky_replace),
        pytest.raises(OSError, match="simulated disk full"),
    ):
        engine.create_local_backup("fail-nb", docs, fail_archive)

    ctx["fail_archive"] = fail_archive


@then(
    "distinct files are preserved without overwrite, long IDs fit filesystem limits,"
    " and failed backups leave zero partial directories or temp files"
)
def then_local_backup_verified(ctx: dict[str, Any]) -> None:
    ok_dir: Path = ctx["backup_ok_dir"]
    contents = [p.read_text(encoding="utf-8") for p in sorted(ok_dir.iterdir())]
    assert len(contents) == 4
    for expected in ("alpha", "beta", "gamma", "delta"):
        assert any(expected in text for text in contents)
    assert all(len(p.name.encode("utf-8")) <= 240 for p in ok_dir.iterdir())

    fail_archive: Path = ctx["fail_archive"]
    assert list(fail_archive.iterdir()) == []
    assert _leftover_tmp_files(ctx["tmp_path"]) == []


@when("LocalNotebookExporter exports sources and also encounters a mid-export OSError")
def when_local_exporter_runs(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    exporter = LocalNotebookExporter()
    docs: list[SourceDocument] = ctx["collision_docs"]

    ok_out = tmp_path / "export_ok"
    ctx["exported_ok_paths"] = exporter.extract_notebook_sources("nb", ok_out, sources=docs)

    fail_out = tmp_path / "export_fail"
    real_replace = Path.replace
    calls = {"count": 0}

    def flaky_replace(self: Path, target: Path) -> Path:
        calls["count"] += 1
        if calls["count"] == 2:
            msg = "simulated export disk error"
            raise OSError(msg)
        return real_replace(self, target)

    with (
        patch.object(Path, "replace", flaky_replace),
        pytest.raises(OSError, match="simulated export disk error"),
    ):
        exporter.extract_notebook_sources("nb", fail_out, sources=docs)

    ctx["export_fail_dir"] = fail_out


@then("all exported documents preserve distinct content and failed exports leave zero temp files")
def then_local_exporter_verified(ctx: dict[str, Any]) -> None:
    paths: list[Path] = ctx["exported_ok_paths"]
    assert len(paths) == 4
    texts = [p.read_text(encoding="utf-8") for p in paths]
    for expected in ("alpha", "beta", "gamma", "delta"):
        assert any(expected in text for text in texts)
    assert all(len(p.name.encode("utf-8")) <= 240 for p in paths)
    assert _leftover_tmp_files(ctx["tmp_path"]) == []


@given(
    "colliding documents with unsafe URL or traversal IDs, forbidden filename characters,"
    " long emoji titles, and YAML injection characters"
)
def given_obsidian_docs(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["tmp_path"] = tmp_path
    c1 = ConsolidatedSource(id="../evil/x", title="Same: <>/\\|?*", content="first body")
    c2 = ConsolidatedSource(id="https://a.example/b", title="Same: <>/\\|?*", content="second body")
    object.__setattr__(c2, "composite_hash", None)

    yaml_doc = SourceDocument(
        id="yaml-doc",
        title="Inject: # ---\nline2 🚀",
        content="yaml safe body",
        metadata=ContextMetadata(author="Author: # ---\nsecond"),
    )
    long_doc = SourceDocument(id="long-emoji", title="Launch 🚀 " * 100, content="long body")
    ctx["obsidian_docs"] = [c1, c2, yaml_doc, long_doc]


@when("ObsidianExporter exports the vault and also encounters a mid-export OSError")
def when_obsidian_exports(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    vault_dir = tmp_path / "obsidian_vault"
    exporter = ObsidianExporter()

    paths = exporter.export_vault(ctx["obsidian_docs"], vault_dir)
    ctx["obsidian_paths"] = paths
    ctx["vault_dir"] = vault_dir

    target_doc = SourceDocument(id="existing", title="Existing Note", content="original content")
    existing_path = exporter.export_document(target_doc, vault_dir)
    ctx["existing_path"] = existing_path
    ctx["existing_before"] = existing_path.read_text(encoding="utf-8")

    mock_replace = MagicMock(side_effect=OSError("simulated vault disk full"))
    updated_doc = SourceDocument(id="existing", title="Existing Note", content="new content")
    with (
        patch.object(Path, "replace", mock_replace),
        pytest.raises(OSError, match="simulated vault disk full"),
    ):
        exporter.export_document(updated_doc, vault_dir)


@then(
    "all files stay inside the vault with valid YAML frontmatter, existing content is preserved"
    " on failure, and zero temp files remain"
)
def then_obsidian_verified(ctx: dict[str, Any]) -> None:
    vault_dir: Path = ctx["vault_dir"].resolve()
    paths: list[Path] = ctx["obsidian_paths"]

    for path in paths:
        assert path.exists()
        assert path.resolve().parent == vault_dir
        assert len(path.name.encode("utf-8")) <= 240
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        fm_raw = text.split("\n---\n", 1)[0].removeprefix("---\n")
        parsed = yaml.safe_load(fm_raw)
        assert isinstance(parsed, dict)
        assert "title" in parsed

    existing_after = ctx["existing_path"].read_text(encoding="utf-8")
    assert existing_after == ctx["existing_before"]
    assert _leftover_tmp_files(ctx["tmp_path"]) == []
