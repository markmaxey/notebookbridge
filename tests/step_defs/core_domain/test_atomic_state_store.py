from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState, StateRepository

FEATURE_FILE = "../../features/core_domain/atomic_state_store.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(parsers.parse('an AtomicJsonStateRepository targeting "{filename}"'))
def given_atomic_repo(context: dict[str, Any], tmp_path: Path, filename: str) -> None:
    file_path = tmp_path / filename
    context["file_path"] = file_path
    context["repo"] = AtomicJsonStateRepository(file_path=file_path)


@when("state updates are committed to the repository")
def when_commit_state_updates(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    state = IngestionState()
    state.register_source(
        source_id="doc_1",
        content_hash="a" * 64,
        notebooklm_id="nlm_doc_1",
    )
    repo.save(state)
    context["committed_state"] = state


@then(
    parsers.parse(
        'the target file "{filename}" should be created atomically without residual temporary files'
    )
)
def then_target_file_created_atomically(context: dict[str, Any], filename: str) -> None:
    file_path: Path = context["file_path"]
    assert file_path.name == filename
    assert file_path.exists()
    assert file_path.is_file()
    tmp_files = list(file_path.parent.glob("*.tmp.*"))
    assert tmp_files == [], f"Expected zero residual temporary files, found: {tmp_files}"


@then("reading the state back should reflect all committed updates")
def then_read_back_reflects_updates(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    loaded = repo.load()
    assert loaded.is_present("doc_1")
    entry = loaded.get_entry("doc_1")
    assert entry is not None
    assert entry.notebooklm_id == "nlm_doc_1"
    assert str(entry.content_hash) == "a" * 64


# Edge Case BDD Scenarios


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository satisfies StateRepository protocol with default path",
)
def test_atomic_json_state_repository_protocol() -> None:
    """Scenario: Protocol conformance and default state.json path."""


@scenario(
    FEATURE_FILE,
    "Loading from a non-existent state file returns an empty IngestionState",
)
def test_atomic_json_state_repository_load_non_existent() -> None:
    """Scenario: Loading missing file returns empty IngestionState."""


@scenario(
    FEATURE_FILE,
    "Loading from a corrupt JSON state file raises StateError",
)
def test_atomic_json_state_repository_load_corrupt() -> None:
    """Scenario: Loading corrupt JSON raises StateError."""


@scenario(
    FEATURE_FILE,
    "Save failure during fsync cleans up temporary files without creating state file",
)
def test_atomic_json_state_repository_save_cleanup_on_error() -> None:
    """Scenario: fsync OSError cleans up temp files."""


@scenario(
    FEATURE_FILE,
    "Save failure during atomic replace cleans up temporary files without creating state file",
)
def test_atomic_json_state_repository_save_cleanup_on_replace_error() -> None:
    """Scenario: replace OSError cleans up temp files."""


@given("a default AtomicJsonStateRepository instance")
def given_default_atomic_repo(context: dict[str, Any]) -> None:
    context["repo"] = AtomicJsonStateRepository()


@when("checking protocol conformance and default file_path")
def when_checking_protocol_and_default_path(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    context["is_protocol"] = isinstance(repo, StateRepository)
    context["file_path"] = repo.file_path


@then('it should implement StateRepository and default to "state.json"')
def then_verify_protocol_and_default_path(context: dict[str, Any]) -> None:
    assert context["is_protocol"] is True
    assert context["file_path"] == Path("state.json")


@given(parsers.parse('an AtomicJsonStateRepository targeting a non-existent file "{filename}"'))
def given_non_existent_atomic_repo(context: dict[str, Any], tmp_path: Path, filename: str) -> None:
    context["repo"] = AtomicJsonStateRepository(tmp_path / filename)


@when("loading state from the repository")
def when_loading_state(context: dict[str, Any]) -> None:
    context["loaded_state"] = context["repo"].load()


@then("it should return an empty IngestionState with zero entries")
def then_verify_empty_ingestion_state(context: dict[str, Any]) -> None:
    state = context["loaded_state"]
    assert isinstance(state, IngestionState)
    assert len(state.entries) == 0


@given(parsers.parse('a corrupt JSON file "{filename}" targeted by AtomicJsonStateRepository'))
def given_corrupt_json_repo(context: dict[str, Any], tmp_path: Path, filename: str) -> None:
    corrupt_file = tmp_path / filename
    corrupt_file.write_text("{bad json...", encoding="utf-8")
    context["repo"] = AtomicJsonStateRepository(corrupt_file)


@when("attempting to load the corrupt state file")
def when_loading_corrupt_state(context: dict[str, Any]) -> None:
    try:
        context["repo"].load()
    except Exception as exc:  # noqa: BLE001
        context["error"] = exc


@then("it should raise StateError indicating invalid JSON")
def then_verify_state_error(context: dict[str, Any]) -> None:
    err = context.get("error")
    assert isinstance(err, StateError)
    assert "corrupted or invalid JSON" in str(err)


@given(parsers.parse('an AtomicJsonStateRepository targeting "{filename}" with fsync failing'))
def given_fsync_failing_repo(context: dict[str, Any], tmp_path: Path, filename: str) -> None:
    state_file = tmp_path / filename
    context["state_file"] = state_file
    context["tmp_path"] = tmp_path
    context["repo"] = AtomicJsonStateRepository(state_file)
    context["patch_target"] = ("os.fsync", "Disk sync failed")


@given(
    parsers.parse('an AtomicJsonStateRepository targeting "{filename}" with Path.replace failing')
)
def given_replace_failing_repo(context: dict[str, Any], tmp_path: Path, filename: str) -> None:
    state_file = tmp_path / filename
    context["state_file"] = state_file
    context["tmp_path"] = tmp_path
    context["repo"] = AtomicJsonStateRepository(state_file)
    context["patch_target"] = ("Path.replace", "Replace failed")


@when("attempting to save an IngestionState")
def when_attempting_save_with_failure(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    state = IngestionState()
    state.register_source("source1", "a" * 64, "nlm1")
    target, err_msg = context["patch_target"]
    ctx_mgr = (
        patch("os.fsync", side_effect=OSError(err_msg))
        if target == "os.fsync"
        else patch.object(Path, "replace", side_effect=OSError(err_msg))
    )
    with ctx_mgr:
        try:
            repo.save(state)
        except OSError as exc:
            context["error"] = exc


@then("an OSError should be raised and no target or temporary files should remain")
def then_verify_save_cleanup(context: dict[str, Any]) -> None:
    state_file: Path = context["state_file"]
    tmp_path: Path = context["tmp_path"]
    _, err_msg = context["patch_target"]
    err = context.get("error")
    assert isinstance(err, OSError)
    assert err_msg in str(err)
    assert not state_file.exists()
    tmp_files = list(tmp_path.glob("*.tmp.*"))
    assert tmp_files == [], f"Residual temp files found after failure: {tmp_files}"


scenarios(FEATURE_FILE)
