"""BDD step definitions for Obsidian Exporter feature."""

from pathlib import Path
from typing import Any

import yaml
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.obsidian import ObsidianExporter

scenarios("../../features/processing_targets/obsidian_exporter.feature")


@given(
    'a SourceDocument with title "AI & Safety / Alignment", author "Alice", '
    'URL "https://example.com/doc", and tags "ai, safety"',
    target_fixture="context",
)
def given_source_document_with_metadata(tmp_path: Path) -> dict[str, Any]:
    metadata = ContextMetadata(
        title="AI & Safety / Alignment",
        author="Alice",
        source_url="https://example.com/doc",
        breadcrumbs=("AI", "Safety"),
    )
    doc = SourceDocument(
        id="doc_1",
        title="AI & Safety / Alignment",
        content="This is content for AI safety and alignment.",
        metadata=metadata,
    )
    return {
        "doc": doc,
        "vault_dir": tmp_path / "vault",
        "exported_file": None,
        "tags": ["ai", "safety"],
    }


@when("exported using ObsidianExporter to a vault directory")
def when_exported_using_obsidian_exporter(context: dict[str, Any]) -> None:
    exporter = ObsidianExporter()
    vault_dir = context["vault_dir"]
    exported = exporter.export_document(context["doc"], vault_dir)
    context["exported_file"] = exported


@then(
    "the created Markdown file should contain valid YAML front matter and "
    'sanitized filename "ai_safety_alignment.md"'
)
def then_check_created_markdown_file(context: dict[str, Any]) -> None:
    exported_file: Path = context["exported_file"]
    assert exported_file.name == "ai_safety_alignment.md"
    assert exported_file.exists()

    content = exported_file.read_text(encoding="utf-8")
    assert content.startswith("---\n")
    parts = content.split("---\n", 2)
    assert len(parts) >= 3

    front_matter = yaml.safe_load(parts[1])
    assert front_matter["title"] == "AI & Safety / Alignment"
    assert front_matter["author"] == "Alice"
    assert front_matter["source_url"] == "https://example.com/doc"


@given(
    'a SourceDocument containing text referencing "See Chapter 1" '
    'and breadcrumb "Section A > Topic B"',
    target_fixture="context",
)
def given_source_document_with_references() -> dict[str, Any]:
    metadata = ContextMetadata(
        title="Chapter Overview",
        breadcrumbs=("Section A", "Topic B"),
    )
    doc = SourceDocument(
        id="doc_2",
        title="Chapter Overview",
        content="Overview text. See Chapter 1 for more details. Breadcrumb: Section A > Topic B.",
        metadata=metadata,
    )
    return {"doc": doc, "formatted_text": ""}


@when("formatted with ObsidianExporter wikilink conversion enabled")
def when_formatted_with_wikilink_conversion(context: dict[str, Any]) -> None:
    exporter = ObsidianExporter(sanitize_wikilinks=True)
    context["formatted_text"] = exporter.format_document(context["doc"])


@then('internal references should be transformed into Obsidian "[[Chapter 1]]" wikilinks')
def then_check_wikilinks_transformation(context: dict[str, Any]) -> None:
    formatted = context["formatted_text"]
    assert "[[Chapter 1]]" in formatted
    assert "[[Section A]] > [[Topic B]]" in formatted


@given(
    "a collection of 3 SourceDocument objects with distinct titles",
    target_fixture="context",
)
def given_collection_of_documents(tmp_path: Path) -> dict[str, Any]:
    docs = [
        SourceDocument(
            id=f"doc_{i}",
            title=f"Document Title {i}",
            content=f"Content for document {i}.",
            metadata=ContextMetadata(title=f"Document Title {i}"),
        )
        for i in range(1, 4)
    ]
    return {"docs": docs, "vault_dir": tmp_path / "batch_vault", "exported_files": []}


@when("exported as a vault with index generation enabled")
def when_exported_as_vault_with_index(context: dict[str, Any]) -> None:
    exporter = ObsidianExporter()
    exported_files = exporter.export_vault(
        documents=context["docs"],
        vault_dir=context["vault_dir"],
        generate_index=True,
    )
    context["exported_files"] = exported_files


@then('the vault directory should contain an "_Vault_Index.md" file linking all exported documents')
def then_check_vault_index(context: dict[str, Any]) -> None:
    vault_dir: Path = context["vault_dir"]
    index_file = vault_dir / "_Vault_Index.md"
    assert index_file.exists()

    content = index_file.read_text(encoding="utf-8")
    for doc in context["docs"]:
        assert doc.title in content


@given(
    'two documents titled "AI Safety & Alignment" and "AI Safety / Alignment"',
    target_fixture="context",
)
def given_two_colliding_documents() -> dict[str, Any]:
    doc1 = SourceDocument(
        id="doc_a",
        title="AI Safety & Alignment",
        content="Content A",
    )
    doc2 = SourceDocument(
        id="doc_b",
        title="AI Safety / Alignment",
        content="Content B",
    )
    return {"doc1": doc1, "doc2": doc2}


@when("sanitizing filenames with hash disambiguation")
def when_sanitizing_filenames_with_hash(context: dict[str, Any]) -> None:
    exporter = ObsidianExporter()
    fn1 = exporter.sanitize_filename(
        context["doc1"].title, hash_prefix=context["doc1"].content_hash.hash_value
    )
    fn2 = exporter.sanitize_filename(
        context["doc2"].title, hash_prefix=context["doc2"].content_hash.hash_value
    )
    context["filename1"] = fn1
    context["filename2"] = fn2


@then("the resulting filenames should be distinct and contain content hash prefixes")
def then_check_unique_sanitized_filenames(context: dict[str, Any]) -> None:
    fn1: str = context["filename1"]
    fn2: str = context["filename2"]
    assert fn1 != fn2
    assert fn1.endswith(".md")
    assert fn2.endswith(".md")
    assert context["doc1"].content_hash.hash_value[:8] in fn1
    assert context["doc2"].content_hash.hash_value[:8] in fn2
