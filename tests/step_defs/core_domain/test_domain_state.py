from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.state import IngestionState

scenarios("../../features/core_domain/domain_state.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("an empty IngestionState aggregate")
def given_empty_ingestion_state(context: dict[str, Any]) -> None:
    context["state"] = IngestionState()


@when(
    parsers.parse(
        'a source "{source_id}" is registered with hash "{hash_str}"'
        ' and NotebookLM ID "{notebooklm_id}"'
    )
)
def when_register_source(
    context: dict[str, Any], source_id: str, hash_str: str, notebooklm_id: str
) -> None:
    state: IngestionState = context["state"]
    state.register_source(
        source_id=source_id,
        content_hash=hash_str,
        notebooklm_id=notebooklm_id,
    )


@when(
    parsers.parse(
        'a source "{source_id}" is registered with uppercase hash "{hash_str}"'
        ' and NotebookLM ID "{notebooklm_id}"'
    )
)
def when_register_source_uppercase(
    context: dict[str, Any], source_id: str, hash_str: str, notebooklm_id: str
) -> None:
    state: IngestionState = context["state"]
    state.register_source(
        source_id=source_id,
        content_hash=hash_str,
        notebooklm_id=notebooklm_id,
    )


@then(parsers.parse('the state should record "{source_id}" as present'))
def then_state_record_present(context: dict[str, Any], source_id: str) -> None:
    state: IngestionState = context["state"]
    assert state.is_present(source_id)
    assert state.has_source(source_id)
    assert source_id in state.entries


@then(parsers.parse('the state should confirm "{source_id}" is synced for hash "{hash_str}"'))
def then_state_confirm_synced(context: dict[str, Any], source_id: str, hash_str: str) -> None:
    state: IngestionState = context["state"]
    assert state.is_synced(source_id, hash_str)


@then(
    parsers.parse(
        'the state should confirm "{source_id}" is not synced for modified hash "{modified_hash}"'
    )
)
def then_state_confirm_not_synced(
    context: dict[str, Any], source_id: str, modified_hash: str
) -> None:
    state: IngestionState = context["state"]
    assert not state.is_synced(source_id, modified_hash)
