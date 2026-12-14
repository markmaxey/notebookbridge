"""BDD step definitions for Google Drive Cloud Storage Scraper feature."""

import json
from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.cloud_storage import GoogleDriveScraper
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument

scenarios("../../features/sources_discovery/gdrive_scraper.feature")


@given(
    "a GoogleDriveScraper initialized with a mock content fetcher",
    target_fixture="context",
)
def given_gdrive_single_file_fetcher() -> dict[str, Any]:
    def mock_fetcher(url: str) -> str:
        if "gdrive_file_123" in url:
            return json.dumps(
                {
                    "id": "gdrive_file_123",
                    "title": "Project Proposal.docx",
                    "content": (
                        "Project Proposal Overview\n\n"
                        "This document describes the cloud storage feature."
                    ),
                    "author": "Alice",
                }
            )
        msg = f"HTTP 404 Not Found: {url}"
        raise ValueError(msg)

    scraper = GoogleDriveScraper(fetcher=mock_fetcher)
    return {"scraper": scraper, "results": [], "error": None}


@given(
    "a GoogleDriveScraper initialized with a mock folder fetcher",
    target_fixture="context",
)
def given_gdrive_folder_fetcher() -> dict[str, Any]:
    def mock_fetcher(url: str) -> str:
        if "folder_xyz_123" in url:
            return json.dumps(
                {
                    "id": "folder_xyz_123",
                    "title": "Shared Folder",
                    "is_folder": True,
                    "items": [
                        {"id": "file1", "title": "Doc1.pdf", "content": "Content of Doc 1"},
                        {"id": "file2", "title": "Doc2.docx", "content": "Content of Doc 2"},
                        {"id": "file3", "title": "Doc3.txt", "content": "Content of Doc 3"},
                    ],
                }
            )
        msg = f"HTTP 404 Not Found: {url}"
        raise ValueError(msg)

    scraper = GoogleDriveScraper(fetcher=mock_fetcher)
    return {"scraper": scraper, "results": [], "error": None}


@given(
    "a GoogleDriveScraper configured for Google Docs, Sheets, and Slides",
    target_fixture="context",
)
def given_gdrive_docs_fetcher() -> dict[str, Any]:
    def mock_fetcher(url: str) -> str:
        if "doc_123" in url:
            return (
                "<!DOCTYPE html><html><head><title>Quarterly Report - Google Docs</title></head>"
                "<body><h1>Quarterly Report</h1><p>Q3 Financial Summary</p></body></html>"
            )
        msg = f"HTTP 404 Not Found: {url}"
        raise ValueError(msg)

    scraper = GoogleDriveScraper(fetcher=mock_fetcher)
    return {"scraper": scraper, "results": [], "error": None}


@given(
    "a GoogleDriveScraper with default policy",
    target_fixture="context",
)
def given_gdrive_default() -> dict[str, Any]:
    def failing_fetcher(url: str) -> str:
        msg = f"Inaccessible resource: {url}"
        raise ValueError(msg)

    scraper = GoogleDriveScraper(fetcher=failing_fetcher)
    return {"scraper": scraper, "results": [], "error": None}


@when(parsers.parse('extracting sources from Google Drive URL "{url}"'))
def extract_gdrive_url(context: dict[str, Any], url: str) -> None:
    context["results"] = context["scraper"].extract_sources(url)


@when(parsers.parse('extracting sources from Google Drive folder URL "{url}"'))
def extract_gdrive_folder_url(context: dict[str, Any], url: str) -> None:
    context["results"] = context["scraper"].extract_sources(url)


@when(parsers.parse('extracting sources from Google Doc URL "{url}"'))
def extract_gdoc_url(context: dict[str, Any], url: str) -> None:
    context["results"] = context["scraper"].extract_sources(url)


@when(parsers.parse('attempting to extract sources from invalid URL "{url}"'))
def attempt_invalid_url(context: dict[str, Any], url: str) -> None:
    try:
        context["results"] = context["scraper"].extract_sources(url)
    except ValidationError as e:
        context["error"] = e


@then(parsers.parse("it should return {count:d} SourceDocument entity"))
@then(parsers.parse("it should return {count:d} SourceDocument entities"))
def verify_document_count(context: dict[str, Any], count: int) -> None:
    assert len(context["results"]) == count
    assert all(isinstance(doc, SourceDocument) for doc in context["results"])


@then(parsers.parse('the extracted document title should be "{expected_title}"'))
def verify_document_title(context: dict[str, Any], expected_title: str) -> None:
    assert len(context["results"]) > 0
    assert context["results"][0].title == expected_title


@then(parsers.parse('the document content should contain "{expected_content}"'))
def verify_document_content(context: dict[str, Any], expected_content: str) -> None:
    assert len(context["results"]) > 0
    assert expected_content in context["results"][0].content


@then(parsers.parse('the document metadata should contain source URL "{expected_url}"'))
def verify_document_metadata_url(context: dict[str, Any], expected_url: str) -> None:
    assert len(context["results"]) > 0
    assert context["results"][0].metadata.source_url == expected_url


@then(
    parsers.parse(
        'all extracted documents should have breadcrumbs containing "{crumb1}" and "{crumb2}"'
    )
)
def verify_breadcrumbs(context: dict[str, Any], crumb1: str, crumb2: str) -> None:
    for doc in context["results"]:
        crumbs = doc.metadata.breadcrumbs
        assert crumb1 in crumbs
        assert crumb2 in crumbs


@then("a ValidationError should be raised")
def verify_validation_error(context: dict[str, Any]) -> None:
    assert context["error"] is not None
    assert isinstance(context["error"], ValidationError)
