from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService


def test_consolidation_formats_yaml_frontmatter():
    meta = ContextMetadata(
        source_url="https://example.com/item",
        title="Sample Item",
        author="Jane Author",
        creation_date="2026-01-10",
        file_format="text/html",
    )
    doc = SourceDocument(id="doc1", title="Sample Item", content="Body text", metadata=meta)
    service = ConsolidationService()
    formatted = service._format_doc_markdown(doc)  # noqa: SLF001
    assert formatted.startswith("---\n")
    assert "title: Sample Item" in formatted
    assert "resource_location: https://example.com/item" in formatted
    assert "author: Jane Author" in formatted
    assert "creation_date: 2026-01-10" in formatted
    assert "file_format: text/html" in formatted
    assert formatted.endswith("# Sample Item\n\nBody text")
