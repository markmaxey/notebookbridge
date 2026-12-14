"""BDD step definitions for OneDrive and Dropbox Cloud Storage Scrapers and Factory."""

import json
from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.cloud_storage import CloudStorageFactory
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument

scenarios("../../features/sources_discovery/onedrive_dropbox.feature")


@given(
    "an uninitialized factory context",
    target_fixture="context",
)
def given_uninitialized_context() -> dict[str, Any]:
    return {"scraper": None, "results": [], "error": None}


@given(
    parsers.parse('a CloudStorageFactory routing a URL "{url}"'),
    target_fixture="context",
)
def given_factory_routing(url: str) -> dict[str, Any]:
    def mock_fetcher(target_url: str) -> str:
        if "1drv.ms" in target_url:
            return json.dumps(
                {
                    "id": "onedrive_1",
                    "title": "OneDrive Spec.pdf",
                    "content": "OneDrive cloud content for NotebookLM integration.",
                    "author": "Microsoft User",
                }
            )
        if "dropbox.com" in target_url:
            return json.dumps(
                {
                    "id": "dropbox_folder_1",
                    "title": "Shared",
                    "is_folder": True,
                    "items": [
                        {"id": "db1", "title": "Dropbox File 1.md", "content": "Dropbox note 1"},
                        {"id": "db2", "title": "Dropbox File 2.md", "content": "Dropbox note 2"},
                    ],
                }
            )
        msg = f"HTTP 404 Not Found: {target_url}"
        raise ValueError(msg)

    scraper = CloudStorageFactory.get_scraper(url, fetcher=mock_fetcher)
    return {"scraper": scraper, "url": url, "results": [], "error": None}


@when("extracting sources using the routed scraper")
def extract_sources_routed(context: dict[str, Any]) -> None:
    context["results"] = context["scraper"].extract_sources(context["url"])


@when(parsers.parse('requesting a scraper for unsupported URL "{url}"'))
def request_unsupported_url(context: dict[str, Any], url: str) -> None:
    try:
        context["scraper"] = CloudStorageFactory.get_scraper(url)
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


@then("a ValidationError should be raised for factory")
def verify_factory_validation_error(context: dict[str, Any]) -> None:
    assert context["error"] is not None
    assert isinstance(context["error"], ValidationError)
