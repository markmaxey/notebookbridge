"""BDD tests for Iteration 12 WS-5 CLI, services, and web dashboard bug fixes."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.cli import (
    _format_browser_url,
    _load_documents_from_file,
    _validate_writable_dir,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.redundancy_pruning import RedundancyPruningService

FEATURE_FILE = "../../features/setup_presets/iter12_cli_services_dashboard.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@scenario(
    FEATURE_FILE,
    "_validate_writable_dir returns None for paths containing embedded null bytes",
)
def test_validate_writable_dir_null_byte() -> None:
    """Verify _validate_writable_dir rejects null-byte paths cleanly."""


@scenario(
    FEATURE_FILE,
    "_load_documents_from_file raises ValidationError for null-byte paths",
)
def test_load_documents_from_file_null_byte() -> None:
    """Verify _load_documents_from_file wraps null-byte ValueError as ValidationError."""


@scenario(
    FEATURE_FILE,
    "_format_browser_url brackets IPv6 literals and maps unspecified addresses",
)
def test_format_browser_url_ipv6() -> None:
    """Verify _format_browser_url produces valid URLs for IPv4, IPv6, and unspecified hosts."""


@scenario(
    FEATURE_FILE,
    "RedundancyPruningService rejects non-finite, boolean, and out-of-range thresholds",
)
def test_redundancy_pruning_threshold_validation() -> None:
    """Verify RedundancyPruningService rejects NaN, Inf, -Inf, bool, and out-of-range thresholds."""


@scenario(
    FEATURE_FILE,
    "ConsolidationService._is_local_or_cached strips leading whitespace before scheme checks",
)
def test_is_local_or_cached_strips_whitespace() -> None:
    """Verify _is_local_or_cached recognizes remote URLs with leading whitespace."""


@when("_validate_writable_dir is called with a path containing a null byte")
def when_validate_writable_dir_null(ctx: dict[str, Any]) -> None:
    ctx["dir_result"] = _validate_writable_dir("invalid\x00dir")


@then("it returns None without raising ValueError")
def then_dir_result_is_none(ctx: dict[str, Any]) -> None:
    assert ctx["dir_result"] is None


@when("_load_documents_from_file is called with a json path containing a null byte")
def when_load_json_null(ctx: dict[str, Any]) -> None:
    try:
        _load_documents_from_file(Path("bad\x00input.json"))
    except ValidationError as exc:
        ctx["json_err"] = exc
    else:
        ctx["json_err"] = None


@then("a ValidationError is raised for the json path")
def then_json_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["json_err"], ValidationError)


@when("_load_documents_from_file is called with a markdown path containing a null byte")
def when_load_md_null(ctx: dict[str, Any]) -> None:
    try:
        _load_documents_from_file(Path("bad\x00input.md"))
    except ValidationError as exc:
        ctx["md_err"] = exc
    else:
        ctx["md_err"] = None


@then("a ValidationError is raised for the markdown path")
def then_md_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["md_err"], ValidationError)


@when(parsers.parse('_format_browser_url formats host "{host}" and port {port:d}'))
def when_format_browser_url(ctx: dict[str, Any], host: str, port: int) -> None:
    ctx["browser_url"] = _format_browser_url(host, port)


@then(parsers.parse('the browser URL is "{expected}"'))
def then_browser_url_matches(ctx: dict[str, Any], expected: str) -> None:
    assert ctx["browser_url"] == expected


@given("two distinct sample documents for redundancy pruning")
def given_sample_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(id="d1", title="Alpha", content="alpha beta gamma delta epsilon"),
        SourceDocument(id="d2", title="Beta", content="zeta eta theta iota kappa"),
    ]


@when("RedundancyPruningService is initialized with invalid thresholds")
def when_init_invalid_thresholds(ctx: dict[str, Any]) -> None:
    invalid_values: list[Any] = [
        math.nan,
        math.inf,
        -math.inf,
        -0.1,
        1.1,
        True,
        False,
    ]
    errors: list[bool] = []
    for val in invalid_values:
        try:
            RedundancyPruningService(max_doc_similarity=val)
        except ValidationError:
            errors.append(True)
        else:
            errors.append(False)
    ctx["init_errors"] = errors


@then("each invalid initialization raises ValidationError")
def then_init_errors(ctx: dict[str, Any]) -> None:
    assert ctx["init_errors"]
    assert all(ctx["init_errors"])


@when("prune_near_duplicates is called with invalid override thresholds")
def when_prune_invalid_thresholds(ctx: dict[str, Any]) -> None:
    service = RedundancyPruningService()
    invalid_values: list[Any] = [
        math.nan,
        math.inf,
        -math.inf,
        -0.01,
        1.5,
        True,
        False,
    ]
    errors: list[bool] = []
    for val in invalid_values:
        try:
            service.prune_near_duplicates(ctx["docs"], max_similarity=val)
        except ValidationError:
            errors.append(True)
        else:
            errors.append(False)
    ctx["override_errors"] = errors


@then("each invalid override raises ValidationError")
def then_override_errors(ctx: dict[str, Any]) -> None:
    assert ctx["override_errors"]
    assert all(ctx["override_errors"])


@given('a document whose URL has leading whitespace before "https://"')
def given_whitespace_url_doc(ctx: dict[str, Any]) -> None:
    ctx["doc"] = SourceDocument(
        id="remote1",
        title="Remote",
        content="body text",
        url="  https://example.com/resource",
    )


@when("_is_local_or_cached evaluates the document")
def when_eval_is_local(ctx: dict[str, Any]) -> None:
    ctx["is_local"] = ConsolidationService._is_local_or_cached(ctx["doc"])  # noqa: SLF001


@then("it returns False")
def then_returns_false(ctx: dict[str, Any]) -> None:
    assert ctx["is_local"] is False
