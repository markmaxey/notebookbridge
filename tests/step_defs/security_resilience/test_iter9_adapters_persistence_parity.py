"""Step definitions for Iteration 9 adapter atomic replace retry, BOM, and webhook parity."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.cloud_storage import CloudDriveBrowserService
from notebookbridge.adapters.cloud_sync import CloudSyncGateway
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.adapters.webhook_relay import (
    RetryPolicy,
    WebhookEndpoint,
    WebhookEvent,
    WebhookRelayHub,
    compute_signature,
)
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState, StateEntry

FEATURE = "../../features/security_resilience/iter9_adapters_persistence_parity.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "JsonStateRepository retries transient PermissionError during atomic save")
def test_json_state_retries_permission_error() -> None:
    """Verify JsonStateRepository.save retries transient PermissionError."""


@scenario(FEATURE, "JsonStateRepository cleans up temp files when PermissionError persists")
def test_json_state_cleans_temp_on_persistent_error() -> None:
    """Verify JsonStateRepository.save removes temp files after exhausted retries."""


@scenario(
    FEATURE,
    "CloudSyncGateway atomic copy retries transient PermissionError and cleans up on failure",
)
def test_cloud_sync_atomic_copy_retries() -> None:
    """Verify CloudSyncGateway._atomic_copy_file retries transient PermissionError."""


@scenario(FEATURE, "CloudDriveBrowserService atomic write retries transient PermissionError")
def test_cloud_storage_atomic_write_retries() -> None:
    """Verify CloudDriveBrowserService._atomic_write_bytes retries transient PermissionError."""


@scenario(FEATURE, "CloudDriveBrowserService atomic copy retries transient PermissionError")
def test_cloud_storage_atomic_copy_retries() -> None:
    """Verify CloudDriveBrowserService._atomic_copy_file retries transient PermissionError."""


@scenario(FEATURE, "AtomicWatchlistRepository load_entries reads UTF-8 JSON with BOM")
def test_watchlist_loads_utf8_bom() -> None:
    """Verify AtomicWatchlistRepository.load_entries accepts UTF-8 BOM files."""


@scenario(FEATURE, "WebhookRelayHub rejects NaN and Infinity payloads before HTTP dispatch")
def test_webhook_rejects_nan_infinity_before_http() -> None:
    """Verify WebhookRelayHub rejects NaN/Infinity payloads with attempts=0."""


def _make_flaky_replace(fail_count: int | None) -> tuple[Any, dict[str, int]]:
    real_replace = Path.replace
    counter = {"calls": 0}

    def flaky_replace(self: Path, target: Path | str) -> Path:
        counter["calls"] += 1
        if fail_count is None or counter["calls"] <= fail_count:
            msg = "Access denied"
            raise PermissionError(msg)
        return real_replace(self, target)

    return flaky_replace, counter


def _build_sample_state() -> IngestionState:
    entry = StateEntry(
        source_id="src-1",
        content_hash=ContentHash("a" * 64),
        notebooklm_id="nb-1",
        last_synced_at="2026-12-21T00:00:00+00:00",
    )
    return IngestionState(entries={"src-1": entry})


@given("a temporary JsonStateRepository configured to fail twice with PermissionError on replace")
def given_flaky_json_state_repo(tmp_path: Path, context: dict[str, Any]) -> None:
    context["dir"] = tmp_path
    context["repo"] = JsonStateRepository(tmp_path / "state.json")
    context["fail_count"] = 2


@given("a temporary JsonStateRepository configured to always fail with PermissionError on replace")
def given_always_failing_json_state_repo(tmp_path: Path, context: dict[str, Any]) -> None:
    context["dir"] = tmp_path
    context["repo"] = JsonStateRepository(tmp_path / "state.json")
    context["fail_count"] = None


@when("save is called with valid IngestionState")
def when_save_json_state(context: dict[str, Any]) -> None:
    flaky_replace, counter = _make_flaky_replace(context["fail_count"])
    context["counter"] = counter
    context["error"] = None
    with patch.object(Path, "replace", flaky_replace):
        try:
            context["repo"].save(_build_sample_state())
        except PermissionError as exc:
            context["error"] = exc


@then("the state file is saved cleanly after retries with zero stray temp files")
def then_state_saved_after_retries(context: dict[str, Any]) -> None:
    assert context["error"] is None
    assert context["counter"]["calls"] == 3
    loaded = context["repo"].load()
    assert "src-1" in loaded.entries
    assert list(context["dir"].glob("*.tmp.*")) == []


@then("PermissionError is raised and zero stray temp files remain")
def then_permission_error_and_no_temps(context: dict[str, Any]) -> None:
    assert isinstance(context["error"], PermissionError)
    assert context["counter"]["calls"] > 1
    assert list(context["dir"].glob("*.tmp.*")) == []


@given("a source file and destination path for CloudSyncGateway atomic copy")
def given_cloud_sync_paths(tmp_path: Path, context: dict[str, Any]) -> None:
    src = tmp_path / "source.bin"
    src.write_bytes(b"cloud-sync-payload")
    context["dir"] = tmp_path
    context["src"] = src
    context["dest"] = tmp_path / "dest.bin"


@when("_atomic_copy_file encounters two transient PermissionError failures")
def when_cloud_sync_or_storage_copy(context: dict[str, Any]) -> None:
    flaky_replace, counter = _make_flaky_replace(2)
    context["counter"] = counter
    with patch.object(Path, "replace", flaky_replace):
        if "dest" in context:
            CloudSyncGateway._atomic_copy_file(context["src"], context["dest"])  # noqa: SLF001
        else:
            CloudDriveBrowserService._atomic_copy_file(context["src"], context["target"])  # noqa: SLF001


@then("the destination file matches the source bytes with zero stray temp files")
def then_cloud_sync_dest_matches(context: dict[str, Any]) -> None:
    assert context["counter"]["calls"] == 3
    assert context["dest"].read_bytes() == b"cloud-sync-payload"
    assert list(context["dir"].glob("*.tmp.*")) == []


@given("a target path for CloudDriveBrowserService atomic byte write")
def given_cloud_storage_write_target(tmp_path: Path, context: dict[str, Any]) -> None:
    context["dir"] = tmp_path
    context["target"] = tmp_path / "download.bin"


@when("_atomic_write_bytes encounters two transient PermissionError failures")
def when_cloud_storage_write_retries(context: dict[str, Any]) -> None:
    flaky_replace, counter = _make_flaky_replace(2)
    context["counter"] = counter
    with patch.object(Path, "replace", flaky_replace):
        CloudDriveBrowserService._atomic_write_bytes(context["target"], b"drive-bytes")  # noqa: SLF001


@then("the target file contains the expected bytes with zero stray temp files")
def then_cloud_storage_write_matches(context: dict[str, Any]) -> None:
    assert context["counter"]["calls"] == 3
    assert context["target"].read_bytes() == b"drive-bytes"
    assert list(context["dir"].glob("*.tmp.*")) == []


@given("a source file and target path for CloudDriveBrowserService atomic copy")
def given_cloud_storage_copy_paths(tmp_path: Path, context: dict[str, Any]) -> None:
    src = tmp_path / "local.bin"
    src.write_bytes(b"drive-copy-bytes")
    context["dir"] = tmp_path
    context["src"] = src
    context["target"] = tmp_path / "copied.bin"


@then("the target file matches the source bytes with zero stray temp files")
def then_cloud_storage_copy_matches(context: dict[str, Any]) -> None:
    assert context["counter"]["calls"] == 3
    assert context["target"].read_bytes() == b"drive-copy-bytes"
    assert list(context["dir"].glob("*.tmp.*")) == []


@given("an AtomicWatchlistRepository whose JSON file starts with a UTF-8 BOM")
def given_watchlist_with_bom(tmp_path: Path, context: dict[str, Any]) -> None:
    wl_path = tmp_path / "watchlist.json"
    payload = {
        "entries": [
            {
                "entry_id": "bom-entry-1",
                "target_uri": "https://example.com/doc",
                "notebook_id": "nb-bom",
                "enabled": True,
            }
        ]
    }
    wl_path.write_text(json.dumps(payload), encoding="utf-8-sig")
    context["repo"] = AtomicWatchlistRepository(wl_path)


@when("load_entries is called on the AtomicWatchlistRepository")
def when_load_watchlist_entries(context: dict[str, Any]) -> None:
    context["entries"] = context["repo"].load_entries()


@then("the watchlist entry is loaded without StateError")
def then_watchlist_entry_loaded(context: dict[str, Any]) -> None:
    assert len(context["entries"]) == 1
    assert context["entries"][0].entry_id == "bom-entry-1"


@given("a WebhookRelayHub with a mock HTTP client and a non-standard float payload")
def given_webhook_hub_nan_payload(context: dict[str, Any]) -> None:
    client = MagicMock()
    hub = WebhookRelayHub(
        secret="unit-test-secret",  # pragma: allowlist secret  # noqa: S106
        retry_policy=RetryPolicy(max_retries=3, backoff_factor=0.0),
        http_client=client,
    )
    context["client"] = client
    context["hub"] = hub
    context["endpoint"] = WebhookEndpoint(url="https://example.com/webhook")
    context["bad_values"] = [math.nan, math.inf, -math.inf]


@when("dispatch_to_endpoint is called with the payload")
def when_dispatch_bad_float_payloads(context: dict[str, Any]) -> None:
    results = []
    sig_errors = []
    for bad_val in context["bad_values"]:
        event = WebhookEvent(event_type="sync.completed", payload={"metric": bad_val})
        results.append(context["hub"].dispatch_to_endpoint(context["endpoint"], event))
        try:
            sig_payload = {"payload": {"metric": bad_val}}
            compute_signature(sig_payload, "unit-test-secret")  # pragma: allowlist secret
        except ValueError as exc:
            sig_errors.append(exc)
    context["results"] = results
    context["sig_errors"] = sig_errors


@then("dispatch fails fast with zero attempts and no HTTP call is made")
def then_webhook_fails_fast(context: dict[str, Any]) -> None:
    assert len(context["sig_errors"]) == 3
    for result in context["results"]:
        assert result.success is False
        assert result.attempts == 0
        assert result.error is not None
        assert "Payload serialization failed" in result.error
    context["client"].post.assert_not_called()
