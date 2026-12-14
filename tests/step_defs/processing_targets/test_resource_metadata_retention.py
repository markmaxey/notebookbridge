"""pytest-bdd step definitions for Feature 15.5 Enriched Resource Metadata Retention."""

from pathlib import Path
from typing import Any

from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.utils.metadata import extract_file_metadata

FEATURE_FILE = "../../features/processing_targets/resource_metadata_retention.feature"


@scenario(
    FEATURE_FILE,
    "Retaining extended duration and format fields on ContextMetadata domain model",
)
def test_context_metadata_extended_fields() -> None:
    """Scenario: Extended ContextMetadata domain model fields."""


@scenario(
    FEATURE_FILE,
    "Extracting file metadata populates filename, size, local flag, and POSIX location",
)
def test_extract_file_metadata_existing_file() -> None:
    """Scenario: extract_file_metadata on an existing local file."""


@scenario(
    FEATURE_FILE,
    "Formatting consolidation Markdown ends with heading and body after YAML frontmatter",
)
def test_consolidation_formats_yaml_frontmatter() -> None:
    """Scenario: ConsolidationService YAML frontmatter formatting and body suffix."""


@given(
    parsers.parse('a scraped web resource with URL "{url}" and creation date "{creation_date}"'),
    target_fixture="web_resource_context",
)
def given_scraped_web_resource(url: str, creation_date: str) -> dict[str, str]:
    return {"url": url, "creation_date": creation_date}


@when("ContextMetadata is populated during extraction", target_fixture="extracted_metadata")
def when_context_metadata_populated(
    web_resource_context: dict[str, str],
) -> ContextMetadata:
    return ContextMetadata(
        source_url=web_resource_context["url"],
        creation_date=web_resource_context["creation_date"],
        modification_date="2026-01-16T00:00:00Z",
    )


@then(
    "it should record scraped_at timestamp, creation_date, modification_date, "
    "and resource location URL"
)
def then_record_metadata_attributes(extracted_metadata: ContextMetadata) -> None:
    assert extracted_metadata.scraped_at != ""
    assert extracted_metadata.creation_date == "2026-01-15"
    assert extracted_metadata.modification_date == "2026-01-16T00:00:00Z"
    assert extracted_metadata.resource_location == "https://example.com/article"


@given(
    "a SourceDocument with populated ContextMetadata including dates, author, and location",
    target_fixture="doc_with_metadata",
)
def given_doc_with_metadata() -> SourceDocument:
    meta = ContextMetadata(
        source_url="https://example.com/item",
        author="Author Jane",
        creation_date="2026-01-15",
        modification_date="2026-01-16",
        file_format="text/html",
    )
    return SourceDocument(
        id="doc_meta_1",
        title="Sample Document",
        content="Content body",
        metadata=meta,
    )


@when("rendering the source document into Markdown format", target_fixture="rendered_markdown")
def when_rendering_markdown(doc_with_metadata: SourceDocument) -> str:
    service = ConsolidationService()
    return service._format_doc_markdown(doc_with_metadata)  # noqa: SLF001


@then("it should prepend a YAML frontmatter metadata header containing all metadata attributes")
def then_verify_yaml_frontmatter(rendered_markdown: str) -> None:
    assert rendered_markdown.startswith("---\n")
    assert "title: Sample Document" in rendered_markdown
    assert "resource_location: https://example.com/item" in rendered_markdown
    assert "author: Author Jane" in rendered_markdown
    assert "creation_date: 2026-01-15" in rendered_markdown
    assert "file_format: text/html" in rendered_markdown


@given(
    parsers.parse('a local file path "{file_path}" with filesystem timestamps'),
    target_fixture="local_file_path",
)
def given_local_file_path(file_path: str, tmp_path: Any) -> Any:  # noqa: ARG001
    # Use real temporary file path for cross-platform test reliability
    target_file = tmp_path / "report.pdf"
    target_file.write_text("PDF content")
    return target_file


@when("extracting file metadata for ContextMetadata", target_fixture="local_extracted_metadata")
def when_extracting_file_metadata(local_file_path: Any) -> ContextMetadata:
    return extract_file_metadata(local_file_path)


@then("it should populate creation_date and modification_date from filesystem metadata")
def then_verify_filesystem_timestamps(local_extracted_metadata: ContextMetadata) -> None:
    assert local_extracted_metadata.creation_date != ""
    assert local_extracted_metadata.modification_date != ""
    assert local_extracted_metadata.is_local is True


@given(
    "extended ContextMetadata attributes including duration and format",
    target_fixture="extended_meta_kwargs",
)
def given_extended_meta_kwargs() -> dict[str, Any]:
    return {
        "source_url": "https://example.com/article",
        "scraped_at": "2026-12-11T12:00:00+00:00",
        "creation_date": "2026-01-15T08:30:00Z",
        "modification_date": "2026-01-16T10:00:00Z",
        "resource_location": "https://example.com/article",
        "duration_seconds": 120,
        "file_format": "text/html",
    }


@when(
    "constructing the ContextMetadata domain model instance",
    target_fixture="extended_meta_instance",
)
def when_constructing_extended_meta(extended_meta_kwargs: dict[str, Any]) -> ContextMetadata:
    return ContextMetadata(**extended_meta_kwargs)


@then("all extended fields including duration_seconds and file_format should be preserved")
def then_verify_extended_meta(extended_meta_instance: ContextMetadata) -> None:
    assert extended_meta_instance.scraped_at == "2026-12-11T12:00:00+00:00"
    assert extended_meta_instance.creation_date == "2026-01-15T08:30:00Z"
    assert extended_meta_instance.modification_date == "2026-01-16T10:00:00Z"
    assert extended_meta_instance.resource_location == "https://example.com/article"
    assert extended_meta_instance.duration_seconds == 120
    assert extended_meta_instance.file_format == "text/html"


@given(
    parsers.parse('an existing local text file "{filename}" with content "{content}"'),
    target_fixture="existing_local_file",
)
def given_existing_local_text_file(tmp_path: Path, filename: str, content: str) -> Path:
    test_file = tmp_path / filename
    test_file.write_text(content, encoding="utf-8")
    return test_file


@when(
    "extract_file_metadata inspects the existing local file",
    target_fixture="existing_file_meta",
)
def when_extract_file_metadata_existing(existing_local_file: Path) -> ContextMetadata:
    return extract_file_metadata(existing_local_file)


@then(
    "the metadata should record filename, positive file_size, timestamps, "
    "is_local True, and POSIX resource_location"
)
def then_verify_existing_file_meta(
    existing_file_meta: ContextMetadata,
    existing_local_file: Path,
) -> None:
    assert existing_file_meta.filename == existing_local_file.name
    assert existing_file_meta.file_size > 0
    assert existing_file_meta.creation_date != ""
    assert existing_file_meta.modification_date != ""
    assert existing_file_meta.is_local is True
    assert existing_file_meta.resource_location == existing_local_file.as_posix()


@given(
    "a SourceDocument with Sample Item ContextMetadata and Body text",
    target_fixture="sample_item_doc",
)
def given_sample_item_doc() -> SourceDocument:
    meta = ContextMetadata(
        source_url="https://example.com/item",
        title="Sample Item",
        author="Jane Author",
        creation_date="2026-01-10",
        file_format="text/html",
    )
    return SourceDocument(id="doc1", title="Sample Item", content="Body text", metadata=meta)


@when(
    "ConsolidationService formats the document Markdown",
    target_fixture="sample_item_formatted",
)
def when_consolidation_formats_sample_item(sample_item_doc: SourceDocument) -> str:
    service = ConsolidationService()
    return service._format_doc_markdown(sample_item_doc)  # noqa: SLF001


@then(
    "the formatted Markdown should include YAML frontmatter fields and end with the "
    "Sample Item body"
)
def then_verify_sample_item_formatted(sample_item_formatted: str) -> None:
    assert sample_item_formatted.startswith("---\n")
    assert "title: Sample Item" in sample_item_formatted
    assert "resource_location: https://example.com/item" in sample_item_formatted
    assert "author: Jane Author" in sample_item_formatted
    assert "creation_date: 2026-01-10" in sample_item_formatted
    assert "file_format: text/html" in sample_item_formatted
    assert sample_item_formatted.endswith("# Sample Item\n\nBody text")


scenarios(FEATURE_FILE)
