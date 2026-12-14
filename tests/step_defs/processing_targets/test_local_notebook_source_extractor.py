"""BDD step definitions for Feature 58: Local Notebook Source Extractor."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.notebook_compaction import (
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)

scenarios("../../features/processing_targets/local_notebook_source_extractor.feature")


@pytest.fixture
def context(compaction_context: dict[str, Any]) -> dict[str, Any]:
    return compaction_context


# Given steps for Feature 58
@given("a target NotebookLM notebook containing multiple remote sources")
def given_target_notebook_with_multiple_sources(context: dict[str, Any]) -> None:
    context["notebook_name"] = "Remote Research Notebook"
    doc1 = SourceDocument(
        id="remote_doc_1",
        title="Remote Paper 1",
        content="Unique analysis of distributed consensus systems.",
        url="https://example.com/paper1.pdf",
        metadata=ContextMetadata(
            resource_location="https://example.com/paper1.pdf",
            scraped_at="2026-12-11T12:00:00+00:00",
            creation_date="2026-01-01",
            modification_date="2026-01-02",
            file_format="application/pdf",
        ),
    )
    doc2 = SourceDocument(
        id="remote_doc_2",
        title="Remote Paper 2",
        content="Deep dive into Byzantine fault tolerance.",
        url="https://example.com/paper2.pdf",
        metadata=ContextMetadata(
            resource_location="https://example.com/paper2.pdf",
            scraped_at="2026-12-11T12:00:00+00:00",
            creation_date="2026-01-03",
            modification_date="2026-01-04",
            file_format="application/pdf",
        ),
    )
    docs = [doc1, doc2]
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook("Remote Research Notebook", docs)


@given("a target notebook with repetitive paragraph content across sources")
def given_target_notebook_with_repetitive_content(context: dict[str, Any]) -> None:
    context["notebook_name"] = "Repetitive Content Notebook"
    doc1 = SourceDocument(
        id="source_a",
        title="Source Alpha",
        content=(
            "Quantum computing uses qubits and entanglement.\n\n"
            "Common repeated paragraph across sources.\n\n"
            "Alpha specific paragraph."
        ),
    )
    doc2 = SourceDocument(
        id="source_b",
        title="Source Beta",
        content=("Common repeated paragraph across sources.\n\nBeta specific paragraph."),
    )
    docs = [doc1, doc2]
    context["documents"] = docs
    engine: SingleNotebookCompactionEngine = context["engine"]
    engine.register_notebook("Repetitive Content Notebook", docs)


@given("a notebook ID that contains no sources or does not exist")
def given_missing_or_empty_notebook(context: dict[str, Any]) -> None:
    context["notebook_name"] = "non_existent_notebook_123"


# When steps for Feature 58
@when("running the local notebook source extractor to a target local directory")
def when_run_local_extractor(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    exporter = LocalNotebookExporter(compaction_engine=engine)
    out_dir = tmp_path / "extracted_normal"
    written = exporter.extract_notebook_sources(
        notebook_name_or_id=context["notebook_name"],
        output_dir=out_dir,
        compact=False,
    )
    context["written_files"] = written
    context["output_dir"] = out_dir


@when("running local notebook source extraction with the compact option enabled")
def when_run_local_extractor_compact(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    exporter = LocalNotebookExporter(compaction_engine=engine)
    out_dir = tmp_path / "extracted_compact"
    written = exporter.extract_notebook_sources(
        notebook_name_or_id=context["notebook_name"],
        output_dir=out_dir,
        compact=True,
    )
    context["written_files"] = written
    context["output_dir"] = out_dir


@when("attempting local notebook source extraction")
def when_attempt_local_extraction(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    exporter = LocalNotebookExporter(compaction_engine=engine)
    out_dir = tmp_path / "extracted_empty"
    try:
        written = exporter.extract_notebook_sources(
            notebook_name_or_id=context["notebook_name"],
            output_dir=out_dir,
            compact=False,
        )
        context["written_files"] = written
        context["extraction_error"] = None
    except ValidationError as exc:
        context["extraction_error"] = exc


# Then steps for Feature 58
@then(
    "it should download and save each source document as a structured Markdown file "
    "with YAML frontmatter"
)
def then_save_as_markdown_with_yaml_frontmatter(context: dict[str, Any]) -> None:
    written: list[Path] = context["written_files"]
    assert len(written) == len(context["documents"])
    for p in written:
        assert p.exists()
        text = p.read_text(encoding="utf-8")
        assert text.startswith("---")
        assert "title:" in text
        assert "id:" in text
        assert "resource_location:" in text
        assert "file_format:" in text


@then("it should deduplicate paragraphs and write compacted Markdown bundles to local disk")
def then_deduplicate_and_write_compacted(context: dict[str, Any]) -> None:
    written: list[Path] = context["written_files"]
    assert len(written) > 0
    all_text = "\n\n".join(p.read_text(encoding="utf-8") for p in written)
    assert all_text.count("Common repeated paragraph across sources.") <= 1
    for p in written:
        assert p.exists()
        text = p.read_text(encoding="utf-8")
        assert text.startswith("---")


@then("it should raise an appropriate validation exception or handle empty extraction gracefully")
def then_raise_validation_exception_or_handle_gracefully(context: dict[str, Any]) -> None:
    err = context.get("extraction_error")
    assert err is not None
    assert isinstance(err, ValidationError)
    assert "contains no source documents or does not exist" in str(err)
