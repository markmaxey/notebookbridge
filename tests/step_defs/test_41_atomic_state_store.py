from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState, StateRepository

scenarios("../features/41_atomic_state_store.feature")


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


# Edge Case Unit Tests


def test_atomic_json_state_repository_protocol() -> None:
    repo = AtomicJsonStateRepository()
    assert isinstance(repo, StateRepository)
    assert repo.file_path == Path("state.json")


def test_atomic_json_state_repository_load_non_existent(tmp_path: Path) -> None:
    repo = AtomicJsonStateRepository(tmp_path / "missing.json")
    state = repo.load()
    assert isinstance(state, IngestionState)
    assert len(state.entries) == 0


def test_atomic_json_state_repository_load_corrupt(tmp_path: Path) -> None:
    corrupt_file = tmp_path / "corrupt.json"
    corrupt_file.write_text("{bad json...", encoding="utf-8")
    repo = AtomicJsonStateRepository(corrupt_file)
    with pytest.raises(StateError, match="corrupted or invalid JSON"):
        repo.load()


def test_atomic_json_state_repository_save_cleanup_on_error(tmp_path: Path) -> None:
    state_file = tmp_path / "fail_state.json"
    repo = AtomicJsonStateRepository(state_file)
    state = IngestionState()
    state.register_source("source1", "a" * 64, "nlm1")

    with (
        patch("os.fsync", side_effect=OSError("Disk sync failed")),
        pytest.raises(OSError, match="Disk sync failed"),
    ):
        repo.save(state)

    assert not state_file.exists()
    tmp_files = list(tmp_path.glob("*.tmp.*"))
    assert tmp_files == [], f"Residual temp files found after save failure: {tmp_files}"


def test_atomic_json_state_repository_save_cleanup_on_replace_error(tmp_path: Path) -> None:
    state_file = tmp_path / "fail_replace.json"
    repo = AtomicJsonStateRepository(state_file)
    state = IngestionState()
    state.register_source("source1", "a" * 64, "nlm1")

    with (
        patch.object(Path, "replace", side_effect=OSError("Replace failed")),
        pytest.raises(OSError, match="Replace failed"),
    ):
        repo.save(state)

    assert not state_file.exists()
    tmp_files = list(tmp_path.glob("*.tmp.*"))
    assert tmp_files == [], f"Residual temp files found after replace failure: {tmp_files}"
