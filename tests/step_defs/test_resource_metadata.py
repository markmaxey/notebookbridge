"""pytest-bdd step definitions for Feature 15.5 Enriched Resource Metadata Retention."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.utils.metadata import extract_file_metadata

scenarios("../features/47_resource_metadata_retention.feature")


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
