from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.exceptions import (
    BrowserRuntimeMissingError,
    DomainError,
    NetworkError,
    ValidationError,
)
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


# Scenario 6: ContextMetadata provenance and fallback defaults
@when("a default ContextMetadata is created")
def when_default_context_metadata_created(context: dict[str, Any]) -> None:
    context["meta"] = ContextMetadata()


@then(parsers.parse('origin_group should be "{expected}"'))
@then('origin_group should be ""')
def then_origin_group_default(context: dict[str, Any], expected: str = "") -> None:
    meta: ContextMetadata = context["meta"]
    assert meta.origin_group == expected


@then("ocr_applied should be False")
def then_ocr_applied_default(context: dict[str, Any]) -> None:
    meta: ContextMetadata = context["meta"]
    assert meta.ocr_applied is False


@then('transcription_tier should be ""')
def then_transcription_tier_default(context: dict[str, Any]) -> None:
    meta: ContextMetadata = context["meta"]
    assert meta.transcription_tier == ""


@then('jit_fallback_notice should be ""')
def then_jit_fallback_notice_default(context: dict[str, Any]) -> None:
    meta: ContextMetadata = context["meta"]
    assert meta.jit_fallback_notice == ""


# Scenario 7: BrowserRuntimeMissingError and NetworkError
@given(parsers.parse('a missing browser runtime directory "{dir_path}"'))
def given_missing_browsers_dir(context: dict[str, Any], dir_path: str) -> None:
    context["browsers_dir"] = Path(dir_path)


@when("BrowserRuntimeMissingError and NetworkError are instantiated")
def when_instantiate_new_exceptions(context: dict[str, Any]) -> None:
    context["browser_err"] = BrowserRuntimeMissingError(browsers_dir=context["browsers_dir"])
    context["network_err"] = NetworkError("Connection timed out")


@then("both exceptions should inherit from DomainError")
def then_both_inherit_domain_error(context: dict[str, Any]) -> None:
    assert isinstance(context["browser_err"], DomainError)
    assert isinstance(context["network_err"], DomainError)


@then(
    parsers.parse('BrowserRuntimeMissingError should expose browsers_dir as Path "{expected_dir}"')
)
def then_browser_err_exposes_dir(context: dict[str, Any], expected_dir: str) -> None:
    err: BrowserRuntimeMissingError = context["browser_err"]
    assert isinstance(err.browsers_dir, Path)
    assert err.browsers_dir == Path(expected_dir)
