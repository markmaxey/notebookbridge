"""BDD step definitions for iteration 11 domain and utils audit."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import InterfaceDriftError, ValidationError
from notebookbridge.domain.models import ContentHash, GatedRegistrationProfile
from notebookbridge.domain.watchlist import WatchlistEntry

FEATURE = "../../features/core_domain/iter11_domain_and_utils_audit.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "ContentHash rejects SHA-256 hex strings with trailing newline")
def test_content_hash_rejects_trailing_newline() -> None:
    pass


@scenario(FEATURE, "GatedRegistrationProfile rejects email addresses with trailing newline")
def test_profile_rejects_trailing_newline_emails() -> None:
    pass


@scenario(FEATURE, "InterfaceDriftError scrubs short bearer tokens and query tokens")
def test_interface_drift_scrubs_short_tokens() -> None:
    pass


@scenario(
    FEATURE,
    "WatchlistEntry rejects boolean interval_seconds and invalid string source_kind",
)
def test_watchlist_rejects_bool_interval_and_bad_kind() -> None:
    pass


@scenario(
    FEATURE,
    "WatchlistEntry.from_dict defaults null optional string fields and parses string booleans",
)
def test_watchlist_from_dict_null_strings_and_str_bool() -> None:
    pass


@scenario(FEATURE, "WatchlistEntry.from_dict rejects unrecognized enabled string values")
def test_watchlist_from_dict_rejects_bad_enabled_str() -> None:
    pass


# --- Scenario 1: ContentHash trailing newline ---


@given("a valid 64-char SHA-256 hex string with a trailing newline")
def given_newline_hash(ctx: dict[str, Any]) -> None:
    ctx["raw_hash"] = ("a" * 64) + "\n"


@when("ContentHash is constructed directly with the newline-suffixed hash")
def when_construct_content_hash(ctx: dict[str, Any]) -> None:
    try:
        ContentHash(hash_value=ctx["raw_hash"])
        ctx["error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("ValidationError is raised for the ContentHash")
def then_content_hash_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError)


# --- Scenario 2: GatedRegistrationProfile trailing newline ---


@given("a primary and secondary email each with a trailing newline")
def given_newline_emails(ctx: dict[str, Any]) -> None:
    ctx["primary_email"] = "alice@example.com\n"
    ctx["secondary_email"] = "bob@example.com\n"


@when("GatedRegistrationProfile is constructed with those emails")
def when_construct_profile_newline_emails(ctx: dict[str, Any]) -> None:
    errors: list[type[BaseException] | None] = []
    for primary, secondary in (
        (ctx["primary_email"], None),
        ("alice@example.com", ctx["secondary_email"]),
    ):
        try:
            GatedRegistrationProfile(
                name="Alice",
                primary_email=primary,
                secondary_email=secondary,
            )
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc))
    ctx["errors"] = errors


@then("ValidationError is raised for each trailing-newline email")
def then_profile_validation_errors(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == [ValidationError, ValidationError]


# --- Scenario 3: InterfaceDriftError scrubbing ---


@given("a DOM snapshot containing a short bearer token and a short query token")
def given_dom_with_short_tokens(ctx: dict[str, Any]) -> None:
    bearer_val = "short_b_tok_99"  # pragma: allowlist secret
    query_val = "q_secret_42"  # pragma: allowlist secret
    ctx["bearer_val"] = bearer_val
    ctx["query_val"] = query_val
    ctx["html"] = (
        f'<div data-auth="Bearer {bearer_val}">'
        f'<a href="https://example.com?token={query_val}&x=1">link</a>'
        "</div>"
    )


@when("InterfaceDriftError is created with that DOM snapshot")
def when_create_drift_error(ctx: dict[str, Any]) -> None:
    ctx["drift"] = InterfaceDriftError("upload", ["#btn"], ctx["html"])


@then("neither secret token value remains in the scrubbed snapshot")
def then_tokens_scrubbed(ctx: dict[str, Any]) -> None:
    scrubbed = ctx["drift"].dom_snapshot
    assert ctx["bearer_val"] not in scrubbed
    assert ctx["query_val"] not in scrubbed
    assert "[SCRUBBED_TOKEN]" in scrubbed
    assert "&x=1" in scrubbed


# --- Scenario 4: WatchlistEntry direct construction validation ---


@given("a boolean interval_seconds and an unknown string source_kind")
def given_bad_watchlist_ctor_args(ctx: dict[str, Any]) -> None:
    ctx["cases"] = [
        {"interval_seconds": True},
        {"source_kind": "UNKNOWN_KIND"},
    ]


@when("WatchlistEntry is constructed directly with those values")
def when_construct_bad_watchlist(ctx: dict[str, Any]) -> None:
    errors: list[type[BaseException] | None] = []
    for kwargs in ctx["cases"]:
        try:
            WatchlistEntry(
                entry_id="e1",
                target_uri="https://example.com",
                title="Test",
                **kwargs,
            )
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc))
    ctx["errors"] = errors


@then("ValidationError is raised for both invalid constructions")
def then_both_watchlist_validation_errors(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == [ValidationError, ValidationError]


# --- Scenario 5: WatchlistEntry.from_dict null strings and string bool ---


@given('a serialized watchlist dict with null optional strings and string enabled "false"')
def given_null_strings_and_false_str(ctx: dict[str, Any]) -> None:
    ctx["payload"] = {
        "entry_id": "e1",
        "target_uri": "https://example.com",
        "title": None,
        "notebook_name": None,
        "etag": None,
        "last_modified": None,
        "last_content_hash": None,
        "last_checked_at": None,
        "baseline_snapshot_path": None,
        "last_summary_path": None,
        "webhook_url": None,
        "webhook_secret_ref": None,
        "enabled": "false",
    }


@when("WatchlistEntry.from_dict deserializes the dictionary")
def when_deserialize_watchlist(ctx: dict[str, Any]) -> None:
    ctx["entry"] = WatchlistEntry.from_dict(ctx["payload"])


@then("optional string fields default cleanly and enabled is False")
def then_null_defaults_and_false_enabled(ctx: dict[str, Any]) -> None:
    entry: WatchlistEntry = ctx["entry"]
    assert entry.enabled is False
    assert entry.title == ""
    assert entry.notebook_name == "default"
    assert entry.etag == ""
    assert entry.last_modified == ""
    assert entry.last_content_hash == ""
    assert entry.last_checked_at == ""
    assert entry.baseline_snapshot_path == ""
    assert entry.last_summary_path == ""
    assert entry.webhook_url == ""
    assert entry.webhook_secret_ref == ""


# --- Scenario 6: WatchlistEntry.from_dict invalid enabled string ---


@given('a serialized watchlist dict with enabled set to "maybe"')
def given_bad_enabled_string(ctx: dict[str, Any]) -> None:
    ctx["payload"] = {
        "entry_id": "e1",
        "target_uri": "https://example.com",
        "enabled": "maybe",
    }


@when("WatchlistEntry.from_dict attempts to deserialize the dictionary")
def when_deserialize_bad_enabled(ctx: dict[str, Any]) -> None:
    try:
        WatchlistEntry.from_dict(ctx["payload"])
        ctx["error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("ValidationError is raised for the invalid enabled flag")
def then_bad_enabled_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError)
