"""Step definitions for logical idempotency, versioning, and state URL persistence."""

import json
import time
import unicodedata
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import (
    AtomicJsonStateRepository,
    _replace_with_retry,
)
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import SourceState, normalize_source_id_key
from notebookbridge.domain.watchlist import SourceChangeStatus

FEATURE_FILE = "../../features/core_domain/logical_idempotency_and_versioning.feature"


@scenario(
    FEATURE_FILE,
    "Persisting StateEntry url and backfilling logical_hash across state.json round-trips",
)
def test_state_entry_url_and_logical_hash_persistence() -> None:
    """Persisting StateEntry url and backfilling logical_hash across state.json round-trips."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a legacy state.json entry missing logical_hash and a new StateEntry with a source URL")
def given_legacy_and_new_entries(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    legacy_content_hash = "a" * 64
    legacy_json_content = {
        "entries": {
            "legacy_doc": {
                "source_id": "legacy_doc",
                "content_hash": legacy_content_hash,
                "notebooklm_id": "nlm_legacy_1",
                "last_synced_at": "2026-01-01T00:00:00Z",
            }
        }
    }
    state_file.write_text(json.dumps(legacy_json_content), encoding="utf-8")
    context["state_file"] = state_file
    context["repo"] = AtomicJsonStateRepository(file_path=state_file)
    context["legacy_content_hash"] = legacy_content_hash


@when("AtomicJsonStateRepository loads and re-saves state.json")
def when_load_and_resave_state(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    loaded_state = repo.load()

    # Verify legacy entry loaded and backfilled
    legacy_entry = loaded_state.get_entry("legacy_doc")
    assert legacy_entry is not None
    assert legacy_entry.url == ""
    assert legacy_entry.logical_hash == legacy_entry.content_hash

    # Cross-OS normalization checks
    assert normalize_source_id_key("C:\\docs\\spec.md") == "C:/docs/spec.md"
    assert normalize_source_id_key("https://a.com/x\\y") == "https://a.com/x\\y"

    # Register new entry with url and logical_hash
    new_logical_hash = ContentHash.from_string("b" * 64)
    new_content_hash = ContentHash.from_string("c" * 64)
    loaded_state.register_source(
        source_id="https://example.com/spec",
        content_hash=new_content_hash,
        notebooklm_id="nlm_spec_1",
        url="https://example.com/spec",
        logical_hash=new_logical_hash,
    )

    # Test Windows PermissionError retry behavior
    real_replace = Path.replace
    call_count = 0
    lock_err = "Simulated Windows file lock"

    def mock_replace(self: Path, target: Path) -> None:
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise PermissionError(lock_err)
        real_replace(self, target)

    start_time = time.monotonic()
    with patch.object(Path, "replace", autospec=True, side_effect=mock_replace):
        repo.save(loaded_state)
    elapsed = time.monotonic() - start_time

    assert call_count == 3
    assert elapsed <= 0.50

    context["saved_new_logical_hash"] = new_logical_hash
    context["saved_new_content_hash"] = new_content_hash


@then(
    "StateEntry.url survives round-trip persistence "
    "and legacy entries backfill logical_hash cleanly"
)
def then_survives_round_trip(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    state_file: Path = context["state_file"]

    # Inspect raw JSON on disk
    raw_json = json.loads(state_file.read_text(encoding="utf-8"))
    assert "entries" in raw_json
    raw_entries = raw_json["entries"]

    assert "legacy_doc" in raw_entries
    assert raw_entries["legacy_doc"]["url"] == ""
    assert raw_entries["legacy_doc"]["logical_hash"] == context["legacy_content_hash"]

    assert "https://example.com/spec" in raw_entries
    assert raw_entries["https://example.com/spec"]["url"] == "https://example.com/spec"
    assert raw_entries["https://example.com/spec"]["logical_hash"] == str(
        context["saved_new_logical_hash"]
    )

    # Re-read through repository
    reloaded_state = repo.load()
    legacy_entry = reloaded_state.get_entry("legacy_doc")
    assert legacy_entry is not None
    assert legacy_entry.url == ""
    assert legacy_entry.logical_hash == legacy_entry.content_hash

    new_entry = reloaded_state.get_entry("https://example.com/spec")
    assert new_entry is not None
    assert new_entry.url == "https://example.com/spec"
    assert new_entry.logical_hash == context["saved_new_logical_hash"]
    assert new_entry.content_hash == context["saved_new_content_hash"]

    # Verify SourceChangeStatus extensions exist
    assert SourceChangeStatus.VERSION_UPGRADE == "VERSION_UPGRADE"
    assert SourceChangeStatus.SUPERSEDED_OLDER == "SUPERSEDED_OLDER"

    # Verify ContentHash.from_logical_payload normalization
    ch1 = ContentHash.from_logical_payload("hello\r\nworld  ")
    ch2 = ContentHash.from_logical_payload("hello\nworld")
    assert ch1 == ch2

    # Unicode NFC normalization
    nfd_text = unicodedata.normalize("NFD", "café")
    nfc_text = unicodedata.normalize("NFC", "café")
    assert ContentHash.from_logical_payload(nfd_text) == ContentHash.from_logical_payload(nfc_text)

    # 3+ blank lines collapse outside code fences
    multi_blank = "line 1\n\n\n\n\nline 2"
    single_blank = "line 1\n\nline 2"
    assert ContentHash.from_logical_payload(multi_blank) == ContentHash.from_logical_payload(
        single_blank
    )

    # Inside fences indentation preserved
    fenced_4_spaces = "```python\n    def foo(): pass\n```"
    fenced_2_spaces = "```python\n  def foo(): pass\n```"
    assert ContentHash.from_logical_payload(fenced_4_spaces) != ContentHash.from_logical_payload(
        fenced_2_spaces
    )

    # Case sensitivity preserved
    assert ContentHash.from_logical_payload("Hello World") != ContentHash.from_logical_payload(
        "hello world"
    )

    # SourceState logical_hash coercion
    src_state = SourceState(
        source_id="src_1",
        payload_hash="d" * 64,
        logical_hash="e" * 64,
    )
    assert str(src_state.logical_hash) == "e" * 64
    assert str(src_state.content_hash) == "d" * 64

    # Exhaustion on replace retry raises PermissionError
    fail_temp = state_file.parent / "fail.tmp"
    fail_temp.write_text("temp", encoding="utf-8")
    with (
        patch.object(Path, "replace", side_effect=PermissionError("Locked")),
        pytest.raises(PermissionError, match="Locked"),
    ):
        _replace_with_retry(fail_temp, state_file, backoff_delays=(0.001,))
    if fail_temp.exists():
        fail_temp.unlink()
