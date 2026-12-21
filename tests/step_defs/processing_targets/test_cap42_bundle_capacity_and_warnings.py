"""BDD step definitions for Cap 42 bundle capacity, warnings, and wikilink precision."""

import logging
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.services.bundle_optimizer import BundleOptimizer

scenarios("../../features/processing_targets/cap42_bundle_capacity_and_warnings.feature")


@given(
    "multiple SourceDocument items whose body words fit under max_words_per_bundle",
    target_fixture="context",
)
def given_docs_body_fits_limit() -> dict[str, Any]:
    # Each formatted header: "# Doc N\nSource URL: https://example.com/n" -> 6 words
    # Separator between two entries: "---" -> 1 word
    # Two docs of 8 body words each: body sum = 16 <= 20
    # Combined formatted: 6 + 8 + 1 + 6 + 8 = 29 > 20
    # Single formatted: 6 + 8 = 14 <= 20
    docs = [
        SourceDocument(
            source_id=f"doc_{i}",
            title=f"Doc {i}",
            content=" ".join(f"word{i}_{j}" for j in range(8)),
            url=f"https://example.com/{i}",
        )
        for i in range(1, 3)
    ]
    return {"docs": docs, "max_words": 20, "bundles": []}


@given("whose combined body plus header and separator words exceed max_words_per_bundle")
def given_combined_overhead_exceeds_limit(context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = context["docs"]
    max_words: int = context["max_words"]
    body_words = sum(len(doc.content.split()) for doc in docs)
    assert body_words <= max_words
    formatted_combined = "\n\n---\n\n".join(
        f"# {d.title}\nSource URL: {d.url or 'N/A'}\n\n{d.content}" for d in docs
    )
    assert len(formatted_combined.split()) > max_words


@when("BundleOptimizer.create_optimal_bundles packs the documents")
def when_pack_documents(context: dict[str, Any]) -> None:
    optimizer = BundleOptimizer()
    context["bundles"] = optimizer.create_optimal_bundles(
        context["docs"],
        max_words_per_bundle=context["max_words"],
    )


@then(
    "each generated bundle respects max_words_per_bundle including formatted headers and separators"
)
def then_bundles_respect_max_words(context: dict[str, Any]) -> None:
    bundles: list[ConsolidatedSource] = context["bundles"]
    max_words: int = context["max_words"]
    assert len(bundles) == 2
    for bundle in bundles:
        assert len(bundle.content.split()) <= max_words


@given(
    "a single SourceDocument whose formatted entry exceeds max_words_per_bundle",
    target_fixture="context",
)
def given_oversize_document() -> dict[str, Any]:
    doc = SourceDocument(
        source_id="oversize_doc_42",
        title="Oversize Report",
        content=" ".join(f"token{i}" for i in range(25)),
        url="https://example.com/oversize",
    )
    return {"docs": [doc], "max_words": 15, "bundles": [], "log_records": []}


@when("BundleOptimizer.create_optimal_bundles packs the document")
def when_pack_oversize_document(context: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    optimizer = BundleOptimizer()
    with caplog.at_level(logging.WARNING, logger="notebookbridge.services.bundle_optimizer"):
        context["bundles"] = optimizer.create_optimal_bundles(
            context["docs"],
            max_words_per_bundle=context["max_words"],
        )
    context["log_records"] = list(caplog.records)


@then("the document is placed into its own isolated bundle")
def then_isolated_bundle(context: dict[str, Any]) -> None:
    bundles: list[ConsolidatedSource] = context["bundles"]
    doc: SourceDocument = context["docs"][0]
    assert len(bundles) == 1
    assert bundles[0].source_ids == (doc.source_id,)


@then("a WARNING log is emitted referencing the source identifier and word counts")
def then_warning_log_emitted(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["docs"][0]
    max_words: int = context["max_words"]
    formatted = f"# {doc.title}\nSource URL: {doc.url or 'N/A'}\n\n{doc.content}"
    doc_words = len(formatted.split())
    records: list[logging.LogRecord] = context["log_records"]
    warning_messages = [r.getMessage() for r in records if r.levelno == logging.WARNING]
    assert warning_messages
    assert any(
        doc.source_id in msg and str(doc_words) in msg and str(max_words) in msg
        for msg in warning_messages
    )


@given(
    "SourceDocument items containing Markdown tables, headings, footnotes, "
    "speaker notes, and structured media transcripts",
    target_fixture="context",
)
def given_rich_markdown_documents() -> dict[str, Any]:
    body_one = (
        "## Quarterly Summary\n\n"
        "| Metric | Q1 | Q2 |\n"
        "| --- | ---: | ---: |\n"
        "| Adoption | 42% | 68% |\n\n"
        "Paragraph with a footnote reference[^fn1].\n\n"
        "[^fn1]: Footnote body preserved verbatim."
    )
    body_two = (
        "### Slide 1 Speaker Notes\n\n"
        "Speaker notes: Emphasize zero truncation during bundling.\n\n"
        "### Media Transcript\n\n"
        "[00:00:01] Alice: Welcome to the session.\n\n"
        "[00:00:08] Bob: Every paragraph break stays intact."
    )
    docs = [
        SourceDocument(
            source_id="rich_1",
            title="Rich Doc One",
            content=body_one,
            url="https://example.com/rich-1",
        ),
        SourceDocument(
            source_id="rich_2",
            title="Rich Doc Two",
            content=body_two,
            url="https://example.com/rich-2",
        ),
    ]
    return {"docs": docs, "bundles": []}


@when("BundleOptimizer.create_optimal_bundles packs the documents into output bundles")
def when_pack_rich_documents(context: dict[str, Any]) -> None:
    optimizer = BundleOptimizer()
    context["bundles"] = optimizer.create_optimal_bundles(
        context["docs"],
        max_words_per_bundle=5000,
    )


@then(
    "every document body is preserved byte-for-byte without truncating tables, "
    "notes, or paragraph breaks"
)
def then_bodies_preserved_byte_for_byte(context: dict[str, Any]) -> None:
    bundles: list[ConsolidatedSource] = context["bundles"]
    docs: list[SourceDocument] = context["docs"]
    assert len(bundles) == 1
    combined = bundles[0].content
    for doc in docs:
        expected_entry = f"# {doc.title}\nSource URL: {doc.url or 'N/A'}\n\n{doc.content}"
        assert expected_entry.encode("utf-8") in combined.encode("utf-8")
        assert doc.content.encode("utf-8") in combined.encode("utf-8")


@given(
    "an ObsidianExporter with default phrase auto-linking disabled",
    target_fixture="context",
)
def given_default_obsidian_exporter() -> dict[str, Any]:
    return {"exporter": ObsidianExporter()}


@when(
    'convert_wikilinks processes prose containing "See Chapter 2" and "See Example Note"',
)
def when_convert_wikilinks_prose(context: dict[str, Any]) -> None:
    exporter: ObsidianExporter = context["exporter"]
    sample = "For details, See Chapter 2 or See Example Note in the appendix."
    context["sample"] = sample
    context["default_output"] = exporter.convert_wikilinks(sample)
    context["auto_link_output"] = exporter.convert_wikilinks(sample, auto_link_phrases=True)


@then('"See [[Chapter 2]]" is linked while "See Example Note" remains plain text')
def then_default_wikilinks_precise(context: dict[str, Any]) -> None:
    default_output: str = context["default_output"]
    assert "See [[Chapter 2]]" in default_output
    assert "See Example Note" in default_output
    assert "[[Example Note]]" not in default_output


@then('enabling auto_link_phrases links "See [[Example Note]]" explicitly')
def then_auto_link_phrases_links_example_note(context: dict[str, Any]) -> None:
    auto_link_output: str = context["auto_link_output"]
    assert "See [[Chapter 2]]" in auto_link_output
    assert "See [[Example Note]]" in auto_link_output
