"""Step definitions for Feature 21.3 Streaming Buffer & Zero-Copy Compaction Pipeline."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.streaming_compactor import (
    StreamingCompactionReport,
    StreamingCompactor,
)

scenarios("../../features/processing_targets/streaming_compaction_pipeline.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Fixture context dictionary for test state."""
    return {}


@given("a high-volume document stream exceeding standard buffer memory caps")
def given_high_volume_document_stream(context: dict[str, Any]) -> None:
    """Create a high-volume document stream with duplicates and boilerplate."""
    docs: list[SourceDocument] = []

    # Boilerplate and duplicate paragraphs repeated across high-volume stream
    duplicate_para = (
        "Quantum computing leverages superposition and entanglement to solve "
        "complex mathematical optimization problems faster than classical supercomputers."
    )
    boilerplate_nav = "<nav>Main Navigation Bar and Menu</nav>"
    boilerplate_cookie = "Cookie Policy: We use tracking cookies on this website."
    boilerplate_footer = "<footer>Copyright 2026. All rights reserved.</footer>"

    for i in range(1, 35):
        content = (
            f"{boilerplate_nav}\n\n"
            f"# Document Header {i}\n\n"
            f"Unique paragraph content for source document number {i}.\n\n"
            f"{duplicate_para}\n\n"
            f"{boilerplate_cookie}\n\n"
            f"{boilerplate_footer}"
        )
        doc = SourceDocument(
            id=f"doc_stream_{i}",
            title=f"High Volume Source {i}",
            content=content,
            metadata=ContextMetadata(
                source_url=f"https://example.com/docs/stream_{i}.html",
                file_format="text/html",
            ),
        )
        docs.append(doc)

    context["stream"] = docs
    # Set small chunk size and standard memory budget
    context["compactor"] = StreamingCompactor(
        chunk_size_bytes=2048,
        memory_budget_bytes=20 * 1024 * 1024,
    )


@given("multiple source documents passing through the streaming compactor")
def given_multiple_source_documents(context: dict[str, Any]) -> None:
    """Create multiple source documents with explicit YAML frontmatter headers."""
    doc1 = SourceDocument(
        id="doc_boundary_1",
        title="Architecture Spec Alpha",
        content=(
            "---\n"
            'title: "Architecture Spec Alpha"\n'
            'id: "doc_boundary_1"\n'
            'resource_location: "https://example.com/alpha.md"\n'
            'file_format: "text/markdown"\n'
            "---\n\n"
            "This is the core specification body for component Alpha.\n\n"
            "Shared cross-module design pattern description."
        ),
        metadata=ContextMetadata(source_url="https://example.com/alpha.md"),
    )
    doc2 = SourceDocument(
        id="doc_boundary_2",
        title="Architecture Spec Beta",
        content=(
            "---\n"
            'title: "Architecture Spec Beta"\n'
            'id: "doc_boundary_2"\n'
            'resource_location: "https://example.com/beta.md"\n'
            'file_format: "text/markdown"\n'
            "---\n\n"
            "This is the core specification body for component Beta.\n\n"
            "Shared cross-module design pattern description."
        ),
        metadata=ContextMetadata(source_url="https://example.com/beta.md"),
    )
    context["stream"] = [doc1, doc2]
    context["compactor"] = StreamingCompactor(chunk_size_bytes=4096)


@when("the zero-copy streaming compactor processes the stream")
def when_process_stream(context: dict[str, Any]) -> None:
    """Process document stream with compactor."""
    compactor: StreamingCompactor = context["compactor"]
    output_docs, report = compactor.process_stream(context["stream"])
    context["output_docs"] = output_docs
    context["report"] = report


@when("content chunks are merged and deduplicated")
def when_chunks_merged_and_deduplicated(context: dict[str, Any]) -> None:
    """Merge content chunks and deduplicate."""
    compactor: StreamingCompactor = context["compactor"]
    output_docs, report = compactor.compact_stream(context["stream"])
    context["output_docs"] = output_docs
    context["report"] = report


@then("paragraph deduplication and boilerplate scrubbing execute in chunked streams")
def then_deduplication_and_scrubbing_execute(context: dict[str, Any]) -> None:
    """Verify chunking, deduplication, and boilerplate removal."""
    report: StreamingCompactionReport = context["report"]
    output_docs: list[SourceDocument] = context["output_docs"]

    assert report.total_documents_processed == len(context["stream"])
    assert report.chunks_processed > 1
    assert report.paragraphs_deduplicated > 0
    assert report.boilerplate_paragraphs_scrubbed > 0

    all_content = "\n\n".join(d.content for d in output_docs)
    assert "<nav>" not in all_content
    assert "<footer>" not in all_content
    assert "Cookie Policy" not in all_content
    assert all_content.count("Quantum computing leverages superposition") == 1


@then("peak memory consumption remains below the configured memory budget")
def then_peak_memory_below_budget(context: dict[str, Any]) -> None:
    """Verify memory footprint stays under configured budget."""
    report: StreamingCompactionReport = context["report"]
    assert report.memory_budget_exceeded is False
    assert report.peak_memory_bytes <= report.memory_budget_bytes


@then("document boundaries and YAML frontmatter metadata tags are preserved intact")
def then_boundaries_and_yaml_preserved(context: dict[str, Any]) -> None:
    """Verify document boundaries and YAML frontmatter headers remain intact."""
    report: StreamingCompactionReport = context["report"]
    output_docs: list[SourceDocument] = context["output_docs"]

    assert report.boundary_integrity_preserved is True
    assert len(output_docs) == len(context["stream"])

    for doc in output_docs:
        assert doc.content.startswith("---")
        assert 'title: "' in doc.content
        assert 'id: "' in doc.content
        assert "---" in doc.content[3:]
