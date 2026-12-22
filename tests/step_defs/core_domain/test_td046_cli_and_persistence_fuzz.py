"""BDD regression and fuzz matrix tests for TD-046 CLI and persistence stores."""

import argparse
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.cli import _handle_library_list
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import _ERROR_CATALOG
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService, SyncMappingLedger

FEATURE_FILE = "../../features/core_domain/td046_cli_and_persistence_fuzz.feature"

_TRUNCATED_AND_EMPTY_PAYLOADS = [
    "",
    "   ",
    "{",
    '{"entries": ',
    '{"schema_version": 2',
]

_NON_OBJECT_ROOT_PAYLOADS = [
    "[]",
    '"just-a-string"',
    "null",
    "123",
    "true",
    "false",
]


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "CLI library list returns exit code 1 with diagnostic stderr on corrupt sync_ledger.json",
)
def test_cli_library_list_handles_corrupt_ledger() -> None:
    pass


@scenario(FEATURE_FILE, "GUI StateError error catalog message references sync_ledger.json")
def test_gui_state_error_catalog_mentions_sync_ledger() -> None:
    pass


@scenario(FEATURE_FILE, "AppConfigStore rejects truncated and empty JSON with StateError")
def test_app_config_store_rejects_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AppConfigStore safely falls back on non-object JSON and malformed field types",
)
def test_app_config_store_handles_non_object_and_malformed_types() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AppConfigStore handles PermissionError on read and write",
)
def test_app_config_store_permission_errors() -> None:
    pass


@scenario(FEATURE_FILE, "SyncLedgerService rejects truncated and empty JSON with StateError")
def test_sync_ledger_rejects_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService handles non-object root JSON without unhandled AttributeError",
)
def test_sync_ledger_non_object_root_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService handles malformed entries and bundles containers",
)
def test_sync_ledger_malformed_containers() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService handles invalid nested numeric and bool types",
)
def test_sync_ledger_invalid_nested_types() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SyncLedgerService handles PermissionError on read and write",
)
def test_sync_ledger_permission_errors() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository rejects truncated and empty JSON with StateError",
)
def test_atomic_state_rejects_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository handles non-object root and entries",
)
def test_atomic_state_non_object_root_and_entries() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository handles PermissionError on read and write",
)
def test_atomic_state_permission_errors() -> None:
    pass


# --- CLI & GUI StateError ---


@given("a workspace with a corrupt sync_ledger.json file")
def given_workspace_with_corrupt_ledger(context: dict[str, Any], tmp_path: Path) -> None:
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    ws_dir.mkdir()
    state_dir.mkdir()
    (state_dir / "sync_ledger.json").write_text("{corrupt json", encoding="utf-8")
    context["ws_dir"] = ws_dir
    context["state_dir"] = state_dir


@when("I invoke the CLI library list handler")
def when_invoke_cli_library_list(
    context: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    args = argparse.Namespace(query="", location="", type="", notebook="", json=False)
    lib_service = SourceLibraryService()
    ledger_service = SyncLedgerService(context["state_dir"])
    exit_code = _handle_library_list(args, context["ws_dir"], lib_service, ledger_service)
    captured = capsys.readouterr()
    context["exit_code"] = exit_code
    context["stderr"] = captured.err


@then("the CLI exit code should be 1")
def then_cli_exit_code_is_1(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 1


@then("stderr should mention sync ledger corruption")
def then_stderr_mentions_ledger_corruption(context: dict[str, Any]) -> None:
    stderr = context["stderr"].lower()
    assert "ledger" in stderr
    assert "corrupt" in stderr or "invalid json" in stderr


@given("the GUI error catalog entry for StateError")
def given_gui_state_error_catalog(context: dict[str, Any]) -> None:
    assert "StateError" in _ERROR_CATALOG
    context["error_entry"] = _ERROR_CATALOG["StateError"]


@when("I inspect its user guidance message")
def when_inspect_error_guidance(context: dict[str, Any]) -> None:
    _title, guidance = context["error_entry"]
    context["guidance"] = guidance


@then(parsers.parse('the guidance message should mention "{token}"'))
def then_guidance_mentions_token(context: dict[str, Any], token: str) -> None:
    assert token in context["guidance"]


# --- AppConfigStore ---


@given("an AppConfigStore targeting a temporary config.json")
def given_app_config_store(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    context["config_path"] = config_path
    context["store"] = AppConfigStore(config_path=config_path)


@when("loading truncated JSON or empty file payloads")
def when_config_load_truncated_and_empty(context: dict[str, Any]) -> None:
    config_path: Path = context["config_path"]
    store: AppConfigStore = context["store"]
    results: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        config_path.write_text(payload, encoding="utf-8")
        try:
            store.load()
            results.append((payload, "NO_ERROR"))
        except StateError:
            results.append((payload, "StateError"))
    context["results"] = results


@then("every payload should raise StateError")
def then_every_payload_raises_state_error(context: dict[str, Any]) -> None:
    failures = [item for item in context["results"] if item[1] != "StateError"]
    assert failures == [], f"Payloads did not raise StateError: {failures}"


@when("loading non-object JSON roots and wrong field types including bool for int")
def when_config_load_malformed_types(context: dict[str, Any]) -> None:
    config_path: Path = context["config_path"]
    store: AppConfigStore = context["store"]
    payloads = [
        *_NON_OBJECT_ROOT_PAYLOADS,
        json.dumps({"schema_version": True}),
        json.dumps({"schema_version": False}),
        json.dumps({"schema_version": "not-an-int"}),
        json.dumps({"schema_version": None}),
        json.dumps({"schema_version": []}),
        json.dumps(
            {
                "workspace_dir": 123,
                "theme_mode": ["dark"],
                "preferred_browser": {"bad": True},
                "gemini_api_key": ["k1"],
                "whisper_model_size": 99,
            }
        ),
    ]
    loaded: list[AppConfig] = []
    for raw in payloads:
        config_path.write_text(raw, encoding="utf-8")
        loaded.append(store.load())
    context["loaded_configs"] = loaded


@then("every payload should return a valid AppConfig without unhandled errors")
def then_all_valid_app_configs(context: dict[str, Any]) -> None:
    configs: list[AppConfig] = context["loaded_configs"]
    assert len(configs) > 0
    for cfg in configs:
        assert isinstance(cfg, AppConfig)
        assert isinstance(cfg.schema_version, int)
        assert not isinstance(cfg.schema_version, bool)


@when("PermissionError occurs during read or write operations")
def when_config_permission_errors(context: dict[str, Any]) -> None:
    config_path: Path = context["config_path"]
    store: AppConfigStore = context["store"]
    config_path.write_text("{}", encoding="utf-8")

    with patch.object(Path, "open", side_effect=PermissionError("denied read")):
        context["read_result"] = store.load()

    with patch(
        "notebookbridge.gui.config._replace_with_retry",
        side_effect=PermissionError("denied write"),
    ):
        try:
            store.save(AppConfig())
            context["write_exc"] = None
        except PermissionError as exc:
            context["write_exc"] = exc

    context["leftover_tmp"] = list(config_path.parent.glob("*.tmp.*"))


@then("config read returns default and write raises PermissionError cleanly")
def then_config_permission_errors_handled(context: dict[str, Any]) -> None:
    assert isinstance(context["read_result"], AppConfig)
    assert isinstance(context["write_exc"], PermissionError)
    assert context["leftover_tmp"] == []


# --- SyncLedgerService ---


@given("a SyncLedgerService targeting a temporary state directory")
def given_sync_ledger_service(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "ledger_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    context["state_dir"] = state_dir
    context["ledger_file"] = state_dir / "sync_ledger.json"
    context["service"] = SyncLedgerService(state_dir)


@when("loading truncated JSON or empty file payloads in sync_ledger.json")
def when_ledger_load_truncated_and_empty(context: dict[str, Any]) -> None:
    ledger_file: Path = context["ledger_file"]
    service: SyncLedgerService = context["service"]
    results: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        ledger_file.write_text(payload, encoding="utf-8")
        try:
            service.load_ledger()
            results.append((payload, "NO_ERROR"))
        except StateError:
            results.append((payload, "StateError"))
    context["results"] = results


@when("loading non-object JSON roots in sync_ledger.json")
def when_ledger_load_non_object_roots(context: dict[str, Any]) -> None:
    ledger_file: Path = context["ledger_file"]
    service: SyncLedgerService = context["service"]
    outcomes: list[tuple[str, str]] = []
    for payload in _NON_OBJECT_ROOT_PAYLOADS:
        ledger_file.write_text(payload, encoding="utf-8")
        try:
            ledger = service.load_ledger()
            outcomes.append((payload, f"OK:{len(ledger.entries)}"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            outcomes.append((payload, f"UNHANDLED:{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every payload should raise StateError or return an empty ledger without AttributeError")
def then_ledger_no_attribute_error(context: dict[str, Any]) -> None:
    bad = [item for item in context["outcomes"] if item[1].startswith("UNHANDLED:")]
    assert bad == [], f"Unhandled exceptions for sync_ledger.json: {bad}"


@when("loading sync_ledger.json with non-object entries or bundles containers")
def when_ledger_load_malformed_containers(context: dict[str, Any]) -> None:
    ledger_file: Path = context["ledger_file"]
    service: SyncLedgerService = context["service"]
    payloads = [
        json.dumps({"schema_version": 2, "entries": [], "bundles": {}}),
        json.dumps({"schema_version": 2, "entries": None, "bundles": {}}),
        json.dumps({"schema_version": 2, "entries": "bad", "bundles": {}}),
        json.dumps({"schema_version": 2, "entries": {}, "bundles": []}),
        json.dumps({"schema_version": 2, "entries": {}, "bundles": None}),
        json.dumps({"schema_version": 2, "entries": {}, "bundles": "bad"}),
    ]
    outcomes: list[tuple[str, str]] = []
    for payload in payloads:
        ledger_file.write_text(payload, encoding="utf-8")
        try:
            ledger = service.load_ledger()
            outcomes.append((payload, f"OK:{len(ledger.entries)}"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            outcomes.append((payload, f"UNHANDLED:{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@when("loading sync_ledger.json with invalid nested field types")
def when_ledger_load_invalid_nested_types(context: dict[str, Any]) -> None:
    ledger_file: Path = context["ledger_file"]
    service: SyncLedgerService = context["service"]
    payloads = [
        json.dumps({"schema_version": "not-an-int", "entries": {}, "bundles": {}}),
        json.dumps({"schema_version": None, "entries": {}, "bundles": {}}),
        json.dumps(
            {
                "schema_version": 2,
                "entries": {"k1": {"source_id": "s1", "part_index": "bad"}},
                "bundles": {},
            }
        ),
        json.dumps(
            {
                "schema_version": 2,
                "entries": {},
                "bundles": {"b1": {"bundle_id": "b1", "generation": "bad"}},
            }
        ),
        json.dumps(
            {
                "schema_version": 2,
                "entries": {},
                "bundles": {"b1": {"bundle_id": "b1", "word_count": "bad"}},
            }
        ),
        json.dumps(
            {
                "schema_version": 2,
                "entries": {},
                "bundles": {"b1": {"bundle_id": "b1", "member_source_ids": 123}},
            }
        ),
        json.dumps(
            {
                "schema_version": 2,
                "entries": {},
                "bundles": {"b1": {"bundle_id": "b1", "member_content_hashes": "bad"}},
            }
        ),
    ]
    outcomes: list[tuple[str, str]] = []
    for payload in payloads:
        ledger_file.write_text(payload, encoding="utf-8")
        try:
            service.load_ledger()
            outcomes.append((payload, "OK"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            outcomes.append((payload, f"UNHANDLED:{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every payload should raise StateError or coerce safely without TypeError or ValueError")
def then_ledger_no_type_or_value_error(context: dict[str, Any]) -> None:
    bad = [item for item in context["outcomes"] if item[1].startswith("UNHANDLED:")]
    assert bad == [], f"Unhandled exceptions for nested sync_ledger.json types: {bad}"


@when("PermissionError occurs during ledger read or write operations")
def when_ledger_permission_errors(context: dict[str, Any]) -> None:
    ledger_file: Path = context["ledger_file"]
    service: SyncLedgerService = context["service"]
    ledger_file.write_text("{}", encoding="utf-8")

    with patch.object(Path, "open", side_effect=PermissionError("denied read")):
        context["read_result"] = service.load_ledger()

    with patch(
        "notebookbridge.services.sync_ledger.atomic_replace_with_retry",
        side_effect=PermissionError("denied write"),
    ):
        try:
            service.save_ledger(SyncMappingLedger())
            context["write_exc"] = None
        except PermissionError as exc:
            context["write_exc"] = exc

    context["leftover_tmp"] = list(ledger_file.parent.glob("*.tmp.*"))


@then("ledger read returns empty and write raises PermissionError cleanly")
def then_ledger_permission_errors_handled(context: dict[str, Any]) -> None:
    assert isinstance(context["read_result"], SyncMappingLedger)
    assert context["read_result"].entries == {}
    assert isinstance(context["write_exc"], PermissionError)
    assert context["leftover_tmp"] == []


# --- AtomicJsonStateRepository ---


@given("an AtomicJsonStateRepository targeting a temporary state.json")
def given_atomic_state_repo(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["state_file"] = state_file
    context["repo"] = AtomicJsonStateRepository(file_path=state_file)


@when("loading truncated JSON or empty file payloads in state.json")
def when_state_load_truncated_and_empty(context: dict[str, Any]) -> None:
    state_file: Path = context["state_file"]
    repo: AtomicJsonStateRepository = context["repo"]
    results: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        state_file.write_text(payload, encoding="utf-8")
        try:
            repo.load()
            results.append((payload, "NO_ERROR"))
        except StateError:
            results.append((payload, "StateError"))
    context["results"] = results


@when("loading non-object root JSON or non-object entries in state.json")
def when_state_load_non_object_root_and_entries(context: dict[str, Any]) -> None:
    state_file: Path = context["state_file"]
    repo: AtomicJsonStateRepository = context["repo"]
    payloads = [
        *_NON_OBJECT_ROOT_PAYLOADS,
        json.dumps({"entries": []}),
        json.dumps({"entries": None}),
        json.dumps({"entries": "bad"}),
        json.dumps({"entries": 42}),
    ]
    outcomes: list[tuple[str, str]] = []
    for payload in payloads:
        state_file.write_text(payload, encoding="utf-8")
        try:
            state = repo.load()
            outcomes.append((payload, f"OK:{len(state.entries)}"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            outcomes.append((payload, f"UNHANDLED:{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every payload should raise StateError or return an empty state without AttributeError")
def then_state_no_attribute_error(context: dict[str, Any]) -> None:
    bad = [item for item in context["outcomes"] if item[1].startswith("UNHANDLED:")]
    assert bad == [], f"Unhandled exceptions for state.json: {bad}"


@when("PermissionError occurs during state read or write operations")
def when_state_permission_errors(context: dict[str, Any]) -> None:
    state_file: Path = context["state_file"]
    repo: AtomicJsonStateRepository = context["repo"]
    state_file.write_text("{}", encoding="utf-8")

    with patch.object(Path, "open", side_effect=PermissionError("denied read")):
        try:
            repo.load()
            context["read_exc"] = None
        except StateError as exc:
            context["read_exc"] = exc

    with patch(
        "notebookbridge.adapters.atomic_json_state._replace_with_retry",
        side_effect=PermissionError("denied write"),
    ):
        try:
            repo.save(IngestionState())
            context["write_exc"] = None
        except PermissionError as exc:
            context["write_exc"] = exc

    context["leftover_tmp"] = list(state_file.parent.glob("*.tmp.*"))


@then("state read raises StateError and write raises PermissionError cleanly")
def then_state_permission_errors_handled(context: dict[str, Any]) -> None:
    assert isinstance(context["read_exc"], StateError)
    assert isinstance(context["write_exc"], PermissionError)
    assert context["leftover_tmp"] == []
