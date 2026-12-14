from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.exceptions import DomainError, ValidationError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    GatedRegistrationProfile,
    Notebook,
    SourceDocument,
)

scenarios("../../features/core_domain/domain_models.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1: SHA-256 ContentHash
@given(
    parsers.parse('a raw document payload "{payload}"'),
    target_fixture="payload",
)
def given_payload(payload: str) -> str:
    return payload


@when("the content hash is generated", target_fixture="hash_result")
def when_generate_hash(payload: str) -> ContentHash:
    return ContentHash.from_payload(payload)


@then("the hash value should be 64 hexadecimal characters long")
def then_hash_length(hash_result: ContentHash) -> None:
    assert len(hash_result.hash_value) == 64
    assert all(c in "0123456789abcdef" for c in hash_result.hash_value)


@then("identical payloads should yield identical content hashes")
def then_identical_hashes(payload: str, hash_result: ContentHash) -> None:
    second_hash = ContentHash.from_payload(payload)
    assert hash_result == second_hash


# Scenario 2: Invalid Email Validation
@given(parsers.parse('a profile with name "{name}" and invalid email "{email}"'))
def given_invalid_profile(context: dict[str, Any], name: str, email: str) -> None:
    context["name"] = name
    context["email"] = email


@when("the GatedRegistrationProfile is instantiated")
def when_instantiate_profile(context: dict[str, Any]) -> None:
    try:
        context["profile"] = GatedRegistrationProfile(
            name=context["name"],
            primary_email=context["email"],
        )
    except (ValidationError, DomainError) as exc:
        context["exception"] = exc


@then("a ValidationError should be raised")
def then_validation_error(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], ValidationError)


# Scenario 3: Valid Email Profile
@given(parsers.parse('a profile with name "{name}" and valid email "{email}"'))
def given_valid_profile(context: dict[str, Any], name: str, email: str) -> None:
    context["name"] = name
    context["email"] = email


@then(parsers.parse('the profile name should be "{expected_name}"'))
def then_profile_name(context: dict[str, Any], expected_name: str) -> None:
    profile: GatedRegistrationProfile = context["profile"]
    assert profile.name == expected_name


@then(parsers.parse('the profile email should be "{expected_email}"'))
def then_profile_email(context: dict[str, Any], expected_email: str) -> None:
    profile: GatedRegistrationProfile = context["profile"]
    assert profile.primary_email == expected_email


# Scenario 4: SourceDocument Creation
@given(parsers.parse('a source document titled "{title}" with content "{content}"'))
def given_source_doc_params(context: dict[str, Any], title: str, content: str) -> None:
    context["title"] = title
    context["content"] = content


@when("the source document is created")
def when_create_source_doc(context: dict[str, Any]) -> None:
    meta = ContextMetadata(title=context["title"])
    doc = SourceDocument(
        id="doc_1",
        title=context["title"],
        content=context["content"],
        metadata=meta,
    )
    context["doc"] = doc


@then("it should have a non-empty content hash")
def then_non_empty_content_hash(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["doc"]
    assert doc.content_hash is not None
    assert len(doc.content_hash.hash_value) == 64


@then(parsers.parse("the word count should be {count:d}"))
def then_word_count(context: dict[str, Any], count: int) -> None:
    doc: SourceDocument = context["doc"]
    assert doc.word_count == count


# Scenario 5: ConsolidatedSource and Notebook
@given(parsers.parse('a consolidated source titled "{title}" with content "{content}"'))
def given_consolidated_source(context: dict[str, Any], title: str, content: str) -> None:
    cs = ConsolidatedSource(
        id="cs_1",
        title=title,
        content=content,
        source_ids=("doc_1",),
    )
    context["consolidated_source"] = cs


@given(parsers.parse('a notebook titled "{name}" containing that consolidated source'))
def given_notebook(context: dict[str, Any], name: str) -> None:
    cs: ConsolidatedSource = context["consolidated_source"]
    nb = Notebook(
        id="nb_1",
        name=name,
        sources=(cs,),
    )
    context["notebook"] = nb


@when("the notebook is accessed")
def when_notebook_accessed(context: dict[str, Any]) -> None:
    pass


@then(parsers.parse('the notebook name should be "{expected_name}"'))
def then_notebook_name(context: dict[str, Any], expected_name: str) -> None:
    nb: Notebook = context["notebook"]
    assert nb.name == expected_name


@then(parsers.parse("the notebook should contain {count:d} source"))
def then_notebook_sources_count(context: dict[str, Any], count: int) -> None:
    nb: Notebook = context["notebook"]
    assert len(nb.sources) == count
