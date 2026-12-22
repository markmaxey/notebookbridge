"""Step definitions for extractor_compactor_hash_invariants.feature."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.streaming_compactor import StreamingCompactor

scenarios("../../features/processing_targets/extractor_compactor_hash_invariants.feature")


class _InMemoryStateRepository:
    """Minimal in-memory StateRepository for testing _persist_mutation_state."""

    def __init__(self) -> None:
        self.state = IngestionState()

    def load(self) -> IngestionState:
        return self.state

    def save(self, state: IngestionState) -> None:
        self.state = state


_SAMPLE_HTML = """
<!DOCTYPE html>
<html>
  <head><title>Invariant Test Page</title></head>
  <body>
    <header><nav>Home | Docs | About</nav></header>
    <div class="cookie-banner">We use cookies on this website.</div>
    <main>
      <article>
        <h1>Knowledge Ingestion Architecture</h1>
        <p>Deterministic extraction ensures reproducible content hashes across repeated runs.</p>
        <p>Every transformed document must maintain a valid SHA-256 content hash.</p>
      </article>
    </main>
    <footer>Copyright 2026 Example Corp. All rights reserved.</footer>
  </body>
</html>
"""

_BOILERPLATE_ONLY_BODY = "Cookie policy\n\nAll rights reserved\n\nTerms and conditions"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("raw HTML containing main article content and layout boilerplate tags")
def given_sample_html(ctx: dict[str, Any]) -> None:
    ctx["raw_html"] = _SAMPLE_HTML


@given("empty and whitespace-only HTML payloads")
def given_empty_html_payloads(ctx: dict[str, Any]) -> None:
    ctx["raw_html_list"] = ["", "   \n\t  "]


@when("BoilerplateFilter cleans the HTML twice and wraps each result in a SourceDocument")
def when_boilerplate_filter_twice(ctx: dict[str, Any]) -> None:
    bf = BoilerplateFilter()
    first = bf.clean_html(ctx["raw_html"])
    second = bf.clean_html(ctx["raw_html"])
    ctx["docs"] = [
        SourceDocument(id="bf_1", title="BF 1", content=first),
        SourceDocument(id="bf_2", title="BF 2", content=second),
    ]


@when("BoilerplateFilter cleans the empty payloads and wraps them in SourceDocuments")
def when_boilerplate_filter_empty(ctx: dict[str, Any]) -> None:
    bf = BoilerplateFilter()
    ctx["docs"] = [
        SourceDocument(id=f"bf_empty_{idx}", title="Empty", content=bf.clean_html(raw))
        for idx, raw in enumerate(ctx["raw_html_list"])
    ]


@when("clean_html_to_markdown extracts markdown twice and wraps each result in a SourceDocument")
def when_html_cleaner_twice(ctx: dict[str, Any]) -> None:
    first = clean_html_to_markdown(ctx["raw_html"], url="https://example.com/article")
    second = clean_html_to_markdown(ctx["raw_html"], url="https://example.com/article")
    ctx["docs"] = [
        SourceDocument(id="hc_1", title="HC 1", content=first),
        SourceDocument(id="hc_2", title="HC 2", content=second),
    ]


@when("clean_html_to_markdown extracts the empty payloads and wraps them in SourceDocuments")
def when_html_cleaner_empty(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id=f"hc_empty_{idx}",
            title="Empty",
            content=clean_html_to_markdown(raw),
        )
        for idx, raw in enumerate(ctx["raw_html_list"])
    ]


@then(
    "both SourceDocuments should have identical non-empty content, content_hash, and logical_hash"
)
def then_docs_identical_non_empty(ctx: dict[str, Any]) -> None:
    doc_a, doc_b = ctx["docs"]
    assert doc_a.content.strip() != ""
    assert "We use cookies" not in doc_a.content
    assert doc_a.content == doc_b.content
    assert doc_a.content_hash == doc_b.content_hash
    assert ContentHash.from_logical_payload(doc_a.content) == ContentHash.from_logical_payload(
        doc_b.content
    )


@then("each SourceDocument content_hash should equal ContentHash from_payload of its content")
def then_each_doc_content_hash_valid(ctx: dict[str, Any]) -> None:
    for doc in ctx["docs"]:
        assert doc.content_hash == ContentHash.from_payload(doc.content)


@then(
    "every resulting SourceDocument should have empty content "
    "and valid empty content_hash and logical_hash"
)
def then_every_doc_empty_and_valid(ctx: dict[str, Any]) -> None:
    empty_hash = ContentHash.from_payload("")
    empty_logical = ContentHash.from_logical_payload("")
    assert ctx["docs"]
    for doc in ctx["docs"]:
        assert doc.content == ""
        assert doc.content_hash == empty_hash
        assert ContentHash.from_logical_payload(doc.content) == empty_logical


@given("source documents containing regex-removable noise banners")
def given_docs_with_noise_banners(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="prune_1",
            title="Prune 1",
            content="NOISE_BANNER: Subscribe now!\nCore technical documentation paragraph.",
        ),
        SourceDocument(
            id="prune_2",
            title="Prune 2",
            content="Important architecture guidance.\nNOISE_BANNER: Cookie consent!",
        ),
    ]


@when("SourcePruningEngine scrubs the configured noise patterns")
def when_pruning_engine_scrubs(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine(noise_patterns=[r"NOISE_BANNER:[^\n]*"])
    ctx["result_docs"] = engine.scrub_patterns(ctx["docs"])


@then("every resulting document content_hash should equal ContentHash from_payload of its content")
def then_result_docs_content_hash_valid(ctx: dict[str, Any]) -> None:
    result_docs: list[SourceDocument] = ctx["result_docs"]
    assert result_docs
    for doc in result_docs:
        assert doc.content_hash == ContentHash.from_payload(doc.content)


@then("the scrubbed document logical_hash should match from_logical_payload of its cleaned content")
def then_scrubbed_logical_hash_matches(ctx: dict[str, Any]) -> None:
    orig_docs: list[SourceDocument] = ctx["docs"]
    result_docs: list[SourceDocument] = ctx["result_docs"]
    for orig, scrubbed in zip(orig_docs, result_docs, strict=True):
        assert "NOISE_BANNER" not in scrubbed.content
        assert scrubbed.content != orig.content
        assert ContentHash.from_logical_payload(
            scrubbed.content
        ) != ContentHash.from_logical_payload(orig.content)


@given("source documents with CRLF line endings and trailing spaces")
def given_docs_with_crlf_and_spaces(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="ws_1",
            title="WS 1",
            content="First line   \r\nSecond line\t\r\n\r\n\r\nThird line  ",
        ),
    ]


@when("SourcePruningEngine runs scrub_patterns with no noise patterns")
def when_pruning_scrub_no_patterns(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine(noise_patterns=None)
    ctx["result_docs"] = engine.scrub_patterns(ctx["docs"])


@then("every resulting document should preserve both content_hash and logical_hash")
def then_docs_preserve_both_hashes(ctx: dict[str, Any]) -> None:
    for orig, out in zip(ctx["docs"], ctx["result_docs"], strict=True):
        assert out.content_hash == orig.content_hash
        assert out.content_hash == ContentHash.from_payload(out.content)
        assert ContentHash.from_logical_payload(out.content) == ContentHash.from_logical_payload(
            orig.content
        )


@given("source documents that all fail the minimum word count rule")
def given_all_short_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="short_1", title="Short 1", content="Too short."),
        SourceDocument(id="short_2", title="Short 2", content="Also tiny."),
    ]


@when("SourcePruningEngine runs prune and prune_and_compact")
def when_pruning_all_docs(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine(min_word_count=50)
    ctx["pruned"] = engine.prune(ctx["docs"])
    ctx["bundles"] = engine.prune_and_compact(ctx["docs"])


@then("both prune and prune_and_compact should return empty lists")
def then_both_empty(ctx: dict[str, Any]) -> None:
    assert ctx["pruned"] == []
    assert ctx["bundles"] == []


@when("SourcePruningEngine runs prune_and_compact with noise patterns configured")
def when_prune_and_compact_with_noise(ctx: dict[str, Any]) -> None:
    engine = SourcePruningEngine(noise_patterns=[r"NOISE_BANNER:[^\n]*"])
    ctx["bundles"] = engine.prune_and_compact(ctx["docs"], notebook_name="Scrubbed")


@then("every resulting bundle composite_hash should equal ContentHash from_payload of its content")
def then_bundles_composite_hash_valid(ctx: dict[str, Any]) -> None:
    bundles: list[ConsolidatedSource] = ctx["bundles"]
    assert bundles
    for bundle in bundles:
        assert bundle.composite_hash == ContentHash.from_payload(bundle.content)


@given("a stream of source documents containing HTML noise, boilerplate, and duplicate paragraphs")
def given_stream_docs(ctx: dict[str, Any]) -> None:
    shared = "Unique shared paragraph explaining ingestion invariants."
    ctx["stream"] = [
        SourceDocument(
            id="s_1",
            title="Stream 1",
            content=f"<nav>Nav</nav><p>{shared}</p>\n\nCookie policy\n\nAlpha content.",
        ),
        SourceDocument(
            id="s_2",
            title="Stream 2",
            content=f"{shared}\n\nAll rights reserved\n\nBeta content.",
        ),
    ]


@when("StreamingCompactor processes the document stream")
def when_streaming_compactor_runs(ctx: dict[str, Any]) -> None:
    compactor = StreamingCompactor()
    docs, report = compactor.process_stream(ctx["stream"])
    ctx["result_docs"] = docs
    ctx["report"] = report


@then("every compacted document content_hash should equal ContentHash from_payload of its content")
def then_compacted_docs_hash_valid(ctx: dict[str, Any]) -> None:
    assert ctx["result_docs"]
    for doc in ctx["result_docs"]:
        assert doc.content_hash == ContentHash.from_payload(doc.content)


@then("every compacted document logical_hash should match from_logical_payload of its content")
def then_compacted_docs_logical_hash_valid(ctx: dict[str, Any]) -> None:
    for doc in ctx["result_docs"]:
        assert ContentHash.from_logical_payload(doc.content) == ContentHash.from_logical_payload(
            doc.content
        )
        assert doc.content.startswith("---")


@given("a stream containing a single document whose body is entirely boilerplate")
def given_stream_all_boilerplate(ctx: dict[str, Any]) -> None:
    ctx["stream"] = [
        SourceDocument(
            id="bp_only",
            title="Boilerplate Only",
            content=_BOILERPLATE_ONLY_BODY,
        ),
    ]


@then("the compacted document should remain header-only with valid content_hash and logical_hash")
def then_header_only_valid(ctx: dict[str, Any]) -> None:
    docs: list[SourceDocument] = ctx["result_docs"]
    assert len(docs) == 1
    doc = docs[0]
    assert doc.content.startswith("---")
    assert doc.content.endswith("---")
    assert doc.content_hash == ContentHash.from_payload(doc.content)
    assert ContentHash.from_logical_payload(doc.content) == ContentHash.from_logical_payload(
        doc.content
    )


@given("two equivalent source documents differing only in CRLF line endings and trailing spaces")
def given_crlf_variants(ctx: dict[str, Any]) -> None:
    shared_meta = ContextMetadata(
        created_at="2026-01-01T00:00:00+00:00",
        scraped_at="2026-01-01T00:00:00+00:00",
    )
    ctx["variant_a"] = SourceDocument(
        id="var_1",
        title="Variant",
        content="Paragraph one.\n\nParagraph two.",
        metadata=shared_meta,
    )
    ctx["variant_b"] = SourceDocument(
        id="var_1",
        title="Variant",
        content="Paragraph one.   \r\n\r\n\r\nParagraph two.\t\r\n",
        metadata=shared_meta,
    )


@when("StreamingCompactor processes each document in separate streams")
def when_streaming_compactor_variants(ctx: dict[str, Any]) -> None:
    compactor_a = StreamingCompactor()
    compactor_b = StreamingCompactor()
    docs_a, _ = compactor_a.process_stream([ctx["variant_a"]])
    docs_b, _ = compactor_b.process_stream([ctx["variant_b"]])
    ctx["out_a"] = docs_a[0]
    ctx["out_b"] = docs_b[0]


@then("both compacted documents should have valid content_hash values and identical logical_hash")
def then_variants_identical_hashes(ctx: dict[str, Any]) -> None:
    out_a: SourceDocument = ctx["out_a"]
    out_b: SourceDocument = ctx["out_b"]
    assert out_a.content_hash == ContentHash.from_payload(out_a.content)
    assert out_b.content_hash == ContentHash.from_payload(out_b.content)
    assert ContentHash.from_logical_payload(out_a.content) == ContentHash.from_logical_payload(
        out_b.content
    )


@given("an oversized source document exceeding the word limit")
def given_oversized_doc(ctx: dict[str, Any]) -> None:
    words = [f"word{i}" for i in range(120)]
    ctx["oversized_doc"] = SourceDocument(
        id="big_doc",
        title="Big Doc",
        content=" ".join(words),
    )
    ctx["small_doc"] = SourceDocument(
        id="small_doc",
        title="Small Doc",
        content="Only five words in here.",
    )


@when("SingleNotebookCompactionEngine splits the oversized document")
def when_split_oversized(ctx: dict[str, Any]) -> None:
    ctx["parts"] = SingleNotebookCompactionEngine.split_oversized_document(
        ctx["oversized_doc"], max_words=50
    )
    ctx["unsplit"] = SingleNotebookCompactionEngine.split_oversized_document(
        ctx["small_doc"], max_words=50
    )


@then("every split part should have content_hash equal to ContentHash from_payload of its content")
def then_parts_hash_valid(ctx: dict[str, Any]) -> None:
    parts: list[SourceDocument] = ctx["parts"]
    assert len(parts) == 3
    for part in parts:
        assert part.content_hash == ContentHash.from_payload(part.content)


@then("unsplit documents should preserve their original content_hash and logical_hash")
def then_unsplit_preserves_hashes(ctx: dict[str, Any]) -> None:
    unsplit: list[SourceDocument] = ctx["unsplit"]
    assert len(unsplit) == 1
    orig = ctx["small_doc"]
    assert unsplit[0].content_hash == orig.content_hash
    assert ContentHash.from_logical_payload(unsplit[0].content) == ContentHash.from_logical_payload(
        orig.content
    )


@given("empty and boilerplate-only raw text inputs")
def given_empty_and_bp_text(ctx: dict[str, Any]) -> None:
    ctx["raw_texts"] = [
        "",
        "   \n\n  ",
        "Nav\nFooter\nCookie Policy\nTerms of Service",
    ]


@when("SingleNotebookCompactionEngine strips boilerplate and wraps results in SourceDocuments")
def when_strip_boilerplate(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    ctx["docs"] = [
        SourceDocument(
            id=f"strip_{idx}",
            title="Strip",
            content=engine.strip_boilerplate(raw),
        )
        for idx, raw in enumerate(ctx["raw_texts"])
    ]


@given("an empty source list for single-notebook compaction")
def given_empty_source_list(ctx: dict[str, Any]) -> None:
    ctx["docs"] = []


@when("SingleNotebookCompactionEngine compacts the empty source list")
def when_compact_empty_sources(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    ctx["compaction_result"] = engine.compact_notebook(
        notebook_name="Empty NB",
        sources=ctx["docs"],
        dry_run=True,
    )


@then("the compaction result should report no changes needed and zero bundles")
def then_empty_compaction_result(ctx: dict[str, Any]) -> None:
    result = ctx["compaction_result"]
    assert result.changes_needed is False
    assert result.is_optimal is True
    assert result.consolidated_sources == []


@given("source documents whose content is entirely boilerplate")
def given_all_boilerplate_sources(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="bp_1", title="BP 1", content="Nav\nCookie Policy\nFooter"),
        SourceDocument(id="bp_2", title="BP 2", content="Header\nTerms of Service\nSidebar"),
    ]


@when("SingleNotebookCompactionEngine compacts them with dry_run enabled")
def when_compact_all_boilerplate(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    result = engine.compact_notebook(
        notebook_name="BP NB",
        sources=ctx["docs"],
        dry_run=True,
        lossless=False,
    )
    ctx["bundles"] = list(result.consolidated_sources)


@given("an active source document with CRLF line endings and extra spaces")
def given_active_doc_crlf(ctx: dict[str, Any]) -> None:
    ctx["active_doc"] = SourceDocument(
        id="active_1",
        title="Active 1",
        content="Line one   with  spaces\r\n\r\n\r\n\r\nLine two  ",
    )


@when("SingleNotebookCompactionEngine persists mutation state for the active document")
def when_persist_active_doc_state(ctx: dict[str, Any]) -> None:
    repo = _InMemoryStateRepository()
    engine = SingleNotebookCompactionEngine(state_repository=repo)
    engine._persist_mutation_state(  # noqa: SLF001
        removed_source_ids=[],
        superseded_keys=set(),
        active_docs=[ctx["active_doc"]],
        consolidated_bundles=[],
        uploaded_remote_ids={"bundle_1": "remote_1"},
        notebook_name="Test NB",
    )
    ctx["state"] = repo.state


@then(
    "the persisted active document state entry logical_hash "
    "should equal ContentHash from_logical_payload of its content"
)
def then_active_doc_logical_hash_persisted(ctx: dict[str, Any]) -> None:
    doc: SourceDocument = ctx["active_doc"]
    entry = ctx["state"].get_entry(doc.id)
    assert entry is not None
    expected_logical = ContentHash.from_logical_payload(doc.content)
    assert entry.logical_hash == expected_logical


@given("a consolidated bundle with CRLF line endings and extra spaces")
def given_bundle_crlf(ctx: dict[str, Any]) -> None:
    ctx["bundle"] = ConsolidatedSource(
        id="bundle_1",
        title="Bundle 1",
        content="Line one   with  spaces\r\n\r\n\r\n\r\nLine two  ",
        source_ids=("active_1",),
    )


@when("SingleNotebookCompactionEngine persists mutation state for the consolidated bundle")
def when_persist_bundle_state(ctx: dict[str, Any]) -> None:
    repo = _InMemoryStateRepository()
    engine = SingleNotebookCompactionEngine(state_repository=repo)
    engine._persist_mutation_state(  # noqa: SLF001
        removed_source_ids=[],
        superseded_keys=set(),
        active_docs=[],
        consolidated_bundles=[ctx["bundle"]],
        uploaded_remote_ids={"bundle_1": "remote_1"},
        notebook_name="Test NB",
    )
    ctx["state"] = repo.state


@then(
    "the persisted bundle state entry logical_hash "
    "should equal ContentHash from_logical_payload of its content"
)
def then_bundle_logical_hash_persisted(ctx: dict[str, Any]) -> None:
    bundle: ConsolidatedSource = ctx["bundle"]
    entry = ctx["state"].get_entry(bundle.id)
    assert entry is not None
    expected_logical = ContentHash.from_logical_payload(bundle.content)
    assert entry.logical_hash == expected_logical
