from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState, StateRepository

scenarios("../../features/core_domain/json_state.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a JsonStateRepository targeting a temporary state file")
def given_repository_temp_file(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["file_path"] = state_file
    context["repo"] = JsonStateRepository(state_file)


@given("a JsonStateRepository targeting a non-existent file")
def given_repository_non_existent_file(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "nested" / "non_existent_state.json"
    context["file_path"] = state_file
    context["repo"] = JsonStateRepository(state_file)


@given("a JsonStateRepository targeting a corrupted state file")
def given_repository_corrupted_file(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "corrupted_state.json"
    state_file.write_text("{ invalid json payload: [", encoding="utf-8")
    context["file_path"] = state_file
    context["repo"] = JsonStateRepository(state_file)


@given("a JsonStateRepository created with default settings")
def given_repository_default_settings(context: dict[str, Any]) -> None:
    context["repo"] = JsonStateRepository()


@when(parsers.parse('an IngestionState with entry "{source_id}" is saved'))
def when_save_state_with_entry(context: dict[str, Any], source_id: str) -> None:
    repo: JsonStateRepository = context["repo"]
    state = IngestionState()
    state.register_source(
        source_id=source_id,
        content_hash="a" * 64,
        notebooklm_id=f"nlm_{source_id}",
    )
    repo.save(state)
    context["state"] = state


@when(
    parsers.parse(
        'an updated IngestionState with entries "{source_id1}" and "{source_id2}" is saved'
    )
)
def when_save_updated_state_with_two_entries(
    context: dict[str, Any], source_id1: str, source_id2: str
) -> None:
    repo: JsonStateRepository = context["repo"]
    state = repo.load()
    state.register_source(
        source_id=source_id1,
        content_hash="a" * 64,
        notebooklm_id=f"nlm_{source_id1}",
    )
    state.register_source(
        source_id=source_id2,
        content_hash="b" * 64,
        notebooklm_id=f"nlm_{source_id2}",
    )
    repo.save(state)
    context["state"] = state


@when("loading the repository")
def when_loading_repository(context: dict[str, Any]) -> None:
    repo: JsonStateRepository = context["repo"]
    try:
        context["loaded_state"] = repo.load()
    except StateError as exc:
        context["exception"] = exc


@then("the state file should exist on disk")
def then_file_exists(context: dict[str, Any]) -> None:
    file_path: Path = context["file_path"]
    assert file_path.exists()
    assert file_path.is_file()


@then(parsers.parse('loading the repository should restore entry "{source_id}"'))
def then_restore_entry(context: dict[str, Any], source_id: str) -> None:
    repo: JsonStateRepository = context["repo"]
    loaded = repo.load()
    assert loaded.is_present(source_id)
    entry = loaded.get_entry(source_id)
    assert entry is not None
    assert entry.source_id == source_id
    assert entry.notebooklm_id == f"nlm_{source_id}"


@then(
    parsers.parse('loading the repository should preserve the content hash for entry "{source_id}"')
)
def then_preserve_content_hash(context: dict[str, Any], source_id: str) -> None:
    repo: JsonStateRepository = context["repo"]
    loaded = repo.load()
    entry = loaded.get_entry(source_id)
    assert entry is not None
    assert str(entry.content_hash) == "a" * 64
    assert loaded.is_synced(source_id, "a" * 64)


@then("an empty IngestionState aggregate should be returned")
def then_empty_ingestion_state(context: dict[str, Any]) -> None:
    loaded_state: IngestionState = context["loaded_state"]
    assert isinstance(loaded_state, IngestionState)
    assert len(loaded_state.entries) == 0


@then("a StateError should be raised")
def then_state_error(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], StateError)


@then("it should satisfy the StateRepository protocol")
def then_satisfy_protocol(context: dict[str, Any]) -> None:
    repo: JsonStateRepository = context["repo"]
    assert isinstance(repo, StateRepository)


@then('target the default "state.json" file path')
def then_target_default_path(context: dict[str, Any]) -> None:
    repo: JsonStateRepository = context["repo"]
    assert repo.file_path == Path("state.json")
