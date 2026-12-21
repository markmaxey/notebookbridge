"""BDD malformed-persistence and OS-fault fuzz matrix for remaining JSON stores."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import DomainError, StateError
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.services.auth_sessions import AuthSessionManager
from notebookbridge.services.checkpoint import CheckpointService
from notebookbridge.services.payload_cache import CacheLookupResult, PayloadCache
from notebookbridge.services.session_recovery import SessionCheckpoint, SessionRecoveryEngine

FEATURE_FILE = "../../features/core_domain/remaining_stores_persistence_fuzz.feature"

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

_WRONG_CONTAINER_VALUES: list[Any] = [
    [],
    None,
    "bad",
    42,
    True,
]


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# --- Scenario bindings ---


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository rejects truncated and empty JSON with StateError",
)
def test_watchlist_rejects_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository handles non-object root JSON without unhandled errors",
)
def test_watchlist_non_object_root_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository handles wrong entries container types without unhandled errors",
)
def test_watchlist_wrong_entries_container() -> None:
    pass


@scenario(
    FEATURE_FILE,
    (
        "AtomicWatchlistRepository rejects invalid nested entry types "
        "without unhandled errors or bool coercion"
    ),
)
def test_watchlist_invalid_nested_entry_types() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository handles PermissionError on read",
)
def test_watchlist_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "JsonStateRepository rejects truncated and empty JSON with StateError",
)
def test_json_state_rejects_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "JsonStateRepository handles non-object root JSON without unhandled errors",
)
def test_json_state_non_object_root_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "JsonStateRepository handles wrong entries container types without unhandled errors",
)
def test_json_state_wrong_entries_container() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "JsonStateRepository handles PermissionError on read",
)
def test_json_state_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CheckpointService propagates StateError on truncated state.json",
)
def test_checkpoint_service_truncated_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    (
        "CheckpointService handles non-object root and wrong entries "
        "containers without unhandled errors"
    ),
)
def test_checkpoint_service_non_object_and_wrong_containers() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CheckpointService handles PermissionError on state.json read",
)
def test_checkpoint_service_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SessionRecoveryEngine handles truncated and empty JSON checkpoint files",
)
def test_session_recovery_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SessionRecoveryEngine handles non-object root JSON without unhandled errors",
)
def test_session_recovery_non_object_root_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SessionRecoveryEngine handles missing required keys without unhandled KeyError",
)
def test_session_recovery_missing_required_keys() -> None:
    pass


@scenario(
    FEATURE_FILE,
    (
        "SessionRecoveryEngine handles invalid nested numeric and bool types "
        "without unhandled errors or bool coercion"
    ),
)
def test_session_recovery_invalid_nested_types() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SessionRecoveryEngine handles PermissionError on read",
)
def test_session_recovery_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PayloadCache handles truncated and empty JSON disk cache files",
)
def test_payload_cache_truncated_and_empty_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PayloadCache handles non-object root JSON and wrong envelope shapes",
)
def test_payload_cache_non_object_root_json() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "PayloadCache handles PermissionError on disk cache read",
)
def test_payload_cache_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AuthSessionManager config propagates StateError on truncated config.json",
)
def test_auth_session_manager_truncated_config() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AuthSessionManager config handles non-object root JSON and malformed field types",
)
def test_auth_session_manager_non_object_and_malformed_config() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AuthSessionManager config handles PermissionError on read",
)
def test_auth_session_manager_permission_error() -> None:
    pass


# --- Helpers ---


def _make_sample_doc() -> SourceDocument:
    body = "Sample body content"
    return SourceDocument(
        id="doc-1",
        title="Doc 1",
        content=body,
        url="file:///tmp/doc1.md",
        content_hash=ContentHash.from_payload(body),
    )


# --- AtomicWatchlistRepository ---


@given("an AtomicWatchlistRepository targeting a temporary watchlist.json")
def given_watchlist_repo(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "watchlist.json"
    context["watchlist_path"] = file_path
    context["watchlist_repo"] = AtomicWatchlistRepository(file_path=file_path)


@when("loading truncated JSON or empty file payloads from watchlist.json")
def when_watchlist_load_truncated(context: dict[str, Any]) -> None:
    file_path: Path = context["watchlist_path"]
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    outcomes: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            repo.load_entries()
            outcomes.append((payload, "NO_ERROR"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except Exception as exc:  # noqa: BLE001
            outcomes.append((payload, f"{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every watchlist payload should raise StateError")
def then_watchlist_raises_state_error(context: dict[str, Any]) -> None:
    failures = [item for item in context["outcomes"] if item[1] != "StateError"]
    assert failures == [], f"Unexpected watchlist truncated/empty outcomes: {failures}"


@when("loading non-object root JSON payloads from watchlist.json")
def when_watchlist_load_non_object_root(context: dict[str, Any]) -> None:
    file_path: Path = context["watchlist_path"]
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    failures: list[tuple[str, str]] = []
    for payload in _NON_OBJECT_ROOT_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            result = repo.load_entries()
            if result != []:
                failures.append((payload, f"non-empty result: {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@when("loading wrong entries container types from watchlist.json")
def when_watchlist_load_wrong_entries_container(context: dict[str, Any]) -> None:
    file_path: Path = context["watchlist_path"]
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    failures: list[tuple[str, str]] = []
    for container in _WRONG_CONTAINER_VALUES:
        payload = json.dumps({"entries": container})
        file_path.write_text(payload, encoding="utf-8")
        try:
            result = repo.load_entries()
            if result != []:
                failures.append((payload, f"non-empty result: {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every watchlist payload should raise DomainError or return an empty list")
def then_watchlist_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"Watchlist fuzz failures: {context['failures']}"


@when("loading watchlist entries with invalid nested numeric boolean enum or missing fields")
def when_watchlist_load_invalid_nested(context: dict[str, Any]) -> None:
    file_path: Path = context["watchlist_path"]
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    base = {"entry_id": "e1", "target_uri": "https://example.com", "title": "Example"}
    payloads = [
        {"entries": [{**base, "interval_seconds": True}]},
        {"entries": [{**base, "interval_seconds": False}]},
        {"entries": [{**base, "interval_seconds": "not-an-int"}]},
        {"entries": [{**base, "interval_seconds": None}]},
        {"entries": [{**base, "source_kind": "NOT_A_REAL_KIND"}]},
        {"entries": [{"title": "Missing required keys"}]},
        {"entries": [{"entry_id": "only-id"}]},
    ]
    failures: list[tuple[str, str]] = []
    for data in payloads:
        raw = json.dumps(data)
        file_path.write_text(raw, encoding="utf-8")
        try:
            entries = repo.load_entries()
            failures.extend(
                (raw, f"bool coerced as int: {entry.interval_seconds!r}")
                for entry in entries
                if isinstance(entry.interval_seconds, bool)
            )
            if data["entries"][0].get("interval_seconds") is True and entries:
                failures.append(
                    (raw, f"bool True accepted as interval_seconds={entries[0].interval_seconds!r}")
                )
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((raw, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then(
    "every watchlist payload should raise DomainError or return safe entries without bool coercion"
)
def then_watchlist_nested_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"Watchlist nested fuzz failures: {context['failures']}"


@when("PermissionError occurs while reading watchlist.json")
def when_watchlist_permission_error(context: dict[str, Any]) -> None:
    file_path: Path = context["watchlist_path"]
    repo: AtomicWatchlistRepository = context["watchlist_repo"]
    file_path.write_text('{"entries": []}', encoding="utf-8")
    with patch.object(Path, "open", side_effect=PermissionError("denied")):
        try:
            repo.load_entries()
            context["watchlist_perm_error"] = None
        except StateError as exc:
            context["watchlist_perm_error"] = exc


@then("watchlist load should raise StateError instead of returning empty list")
def then_watchlist_perm_raises_state_error(context: dict[str, Any]) -> None:
    assert isinstance(context["watchlist_perm_error"], StateError)


# --- JsonStateRepository ---


@given("a JsonStateRepository targeting a temporary state.json")
def given_json_state_repo(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "state.json"
    context["state_path"] = file_path
    context["state_repo"] = JsonStateRepository(file_path=file_path)


@when("loading truncated JSON or empty file payloads from JsonStateRepository state.json")
def when_json_state_load_truncated(context: dict[str, Any]) -> None:
    file_path: Path = context["state_path"]
    repo: JsonStateRepository = context["state_repo"]
    outcomes: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            repo.load()
            outcomes.append((payload, "NO_ERROR"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except Exception as exc:  # noqa: BLE001
            outcomes.append((payload, f"{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every json state payload should raise StateError")
def then_json_state_raises_state_error(context: dict[str, Any]) -> None:
    failures = [item for item in context["outcomes"] if item[1] != "StateError"]
    assert failures == [], f"Unexpected JsonStateRepository truncated/empty outcomes: {failures}"


@when("loading non-object root JSON payloads from JsonStateRepository state.json")
def when_json_state_load_non_object_root(context: dict[str, Any]) -> None:
    file_path: Path = context["state_path"]
    repo: JsonStateRepository = context["state_repo"]
    failures: list[tuple[str, str]] = []
    for payload in _NON_OBJECT_ROOT_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            state = repo.load()
            if not isinstance(state, IngestionState) or state.entries:
                failures.append((payload, f"unexpected state: {state!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@when("loading wrong entries container types from JsonStateRepository state.json")
def when_json_state_load_wrong_entries_container(context: dict[str, Any]) -> None:
    file_path: Path = context["state_path"]
    repo: JsonStateRepository = context["state_repo"]
    failures: list[tuple[str, str]] = []
    for container in _WRONG_CONTAINER_VALUES:
        payload = json.dumps({"entries": container})
        file_path.write_text(payload, encoding="utf-8")
        try:
            state = repo.load()
            if not isinstance(state, IngestionState) or state.entries:
                failures.append((payload, f"unexpected state: {state!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every json state payload should raise DomainError or return an empty IngestionState")
def then_json_state_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"JsonStateRepository fuzz failures: {context['failures']}"


@when("PermissionError occurs while reading JsonStateRepository state.json")
def when_json_state_permission_error(context: dict[str, Any]) -> None:
    file_path: Path = context["state_path"]
    repo: JsonStateRepository = context["state_repo"]
    file_path.write_text('{"entries": {}}', encoding="utf-8")
    with patch.object(Path, "open", side_effect=PermissionError("denied")):
        try:
            repo.load()
            context["read_exc"] = None
        except StateError as exc:
            context["read_exc"] = exc


@then("json state load should raise StateError instead of returning empty state")
def then_json_state_returns_empty(context: dict[str, Any]) -> None:
    assert isinstance(context["read_exc"], StateError)


# --- CheckpointService ---


@given("a CheckpointService backed by JsonStateRepository on a temporary state.json")
def given_checkpoint_service(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "state.json"
    repo = JsonStateRepository(file_path=file_path)
    context["checkpoint_path"] = file_path
    context["checkpoint_service"] = CheckpointService(repo=repo)


@when("processing a batch with truncated or empty JSON in state.json")
def when_checkpoint_truncated_json(context: dict[str, Any]) -> None:
    file_path: Path = context["checkpoint_path"]
    service: CheckpointService = context["checkpoint_service"]
    doc = _make_sample_doc()
    outcomes: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            service.process_batch([doc], lambda _d: "remote-1")
            outcomes.append((payload, "NO_ERROR"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except Exception as exc:  # noqa: BLE001
            outcomes.append((payload, f"{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every checkpoint batch payload should raise StateError")
def then_checkpoint_raises_state_error(context: dict[str, Any]) -> None:
    failures = [item for item in context["outcomes"] if item[1] != "StateError"]
    assert failures == [], f"Unexpected CheckpointService truncated/empty outcomes: {failures}"


@when("processing a batch with non-object root JSON or wrong entries containers in state.json")
def when_checkpoint_non_object_and_wrong_containers(context: dict[str, Any]) -> None:
    file_path: Path = context["checkpoint_path"]
    service: CheckpointService = context["checkpoint_service"]
    doc = _make_sample_doc()
    payloads = [
        *_NON_OBJECT_ROOT_PAYLOADS,
        *[json.dumps({"entries": container}) for container in _WRONG_CONTAINER_VALUES],
    ]
    failures: list[tuple[str, str]] = []
    for payload in payloads:
        file_path.write_text(payload, encoding="utf-8")
        try:
            result = service.process_batch([doc], lambda _d: "remote-1")
            if result["success_count"] != 1:
                failures.append((payload, f"unexpected batch result: {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every checkpoint batch payload should raise DomainError or complete cleanly")
def then_checkpoint_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"CheckpointService fuzz failures: {context['failures']}"


@when("PermissionError occurs while CheckpointService reads state.json")
def when_checkpoint_permission_error(context: dict[str, Any]) -> None:
    file_path: Path = context["checkpoint_path"]
    service: CheckpointService = context["checkpoint_service"]
    file_path.write_text('{"entries": {}}', encoding="utf-8")
    doc = _make_sample_doc()
    real_open = Path.open

    def fail_on_read(self: Path, *args: Any, **kwargs: Any) -> Any:
        mode = args[0] if args else kwargs.get("mode", "r")
        if self == file_path and "w" not in str(mode):
            msg = "denied"
            raise PermissionError(msg)
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", new=fail_on_read):
        try:
            service.process_batch([doc], lambda _d: "remote-1")
            context["batch_exc"] = None
        except StateError as exc:
            context["batch_exc"] = exc


@then("the checkpoint batch should raise StateError instead of overwriting state")
def then_checkpoint_proceeds_cleanly(context: dict[str, Any]) -> None:
    assert isinstance(context["batch_exc"], StateError)


# --- SessionRecoveryEngine ---


@given("a SessionRecoveryEngine targeting a temporary session checkpoint file")
def given_session_recovery_engine(context: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "session_checkpoint.json"
    context["session_path"] = file_path
    context["session_engine"] = SessionRecoveryEngine(file_path=file_path)


@when("loading truncated JSON or empty file payloads from the session checkpoint")
def when_session_load_truncated(context: dict[str, Any]) -> None:
    file_path: Path = context["session_path"]
    engine: SessionRecoveryEngine = context["session_engine"]
    failures: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            result = engine.load_checkpoint()
            if result is not None:
                failures.append((payload, f"expected None, got {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@when("loading non-object root JSON payloads from the session checkpoint")
def when_session_load_non_object_root(context: dict[str, Any]) -> None:
    file_path: Path = context["session_path"]
    engine: SessionRecoveryEngine = context["session_engine"]
    failures: list[tuple[str, str]] = []
    for payload in _NON_OBJECT_ROOT_PAYLOADS:
        file_path.write_text(payload, encoding="utf-8")
        try:
            result = engine.load_checkpoint()
            if result is not None:
                failures.append((payload, f"expected None, got {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@when("loading session checkpoint objects missing required keys")
def when_session_load_missing_keys(context: dict[str, Any]) -> None:
    file_path: Path = context["session_path"]
    engine: SessionRecoveryEngine = context["session_engine"]
    payloads = [
        {},
        {"session_id": "s1"},
        {"current_step": "parsed"},
    ]
    failures: list[tuple[str, str]] = []
    for data in payloads:
        raw = json.dumps(data)
        file_path.write_text(raw, encoding="utf-8")
        try:
            result = engine.load_checkpoint()
            if result is not None:
                failures.append((raw, f"expected None, got {result!r}"))
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((raw, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every session checkpoint payload should raise DomainError or return None")
def then_session_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"SessionRecoveryEngine fuzz failures: {context['failures']}"


@when("loading session checkpoints with invalid started_at or ttl_timestamp types")
def when_session_load_invalid_nested(context: dict[str, Any]) -> None:
    file_path: Path = context["session_path"]
    engine: SessionRecoveryEngine = context["session_engine"]
    base = {"session_id": "s1", "current_step": "parsed"}
    payloads = [
        {**base, "started_at": "not-a-float", "ttl_timestamp": None},
        {**base, "started_at": None, "ttl_timestamp": None},
        {**base, "started_at": [], "ttl_timestamp": 0},
        {**base, "started_at": True, "ttl_timestamp": None},
        {**base, "started_at": 100.0, "ttl_timestamp": "not-a-float"},
        {**base, "started_at": 100.0, "ttl_timestamp": []},
        {**base, "started_at": 100.0, "ttl_timestamp": True},
    ]
    failures: list[tuple[str, str]] = []
    for data in payloads:
        raw = json.dumps(data)
        file_path.write_text(raw, encoding="utf-8")
        try:
            result = engine.load_checkpoint()
            if isinstance(result, SessionCheckpoint):
                if isinstance(result.started_at, bool):
                    failures.append((raw, f"bool coerced for started_at: {result.started_at!r}"))
                if isinstance(result.ttl_timestamp, bool):
                    failures.append(
                        (raw, f"bool coerced for ttl_timestamp: {result.ttl_timestamp!r}")
                    )
        except DomainError:
            pass
        except Exception as exc:  # noqa: BLE001
            failures.append((raw, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then(
    "every session checkpoint payload should raise DomainError or return None without bool coercion"
)
def then_session_nested_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], (
        f"SessionRecoveryEngine nested fuzz failures: {context['failures']}"
    )


@when("PermissionError occurs while reading the session checkpoint")
def when_session_permission_error(context: dict[str, Any]) -> None:
    file_path: Path = context["session_path"]
    engine: SessionRecoveryEngine = context["session_engine"]
    file_path.write_text('{"session_id": "s1", "current_step": "parsed"}', encoding="utf-8")
    with (
        patch.object(Path, "open", side_effect=PermissionError("denied")),
        patch("notebookbridge.services.session_recovery.time.sleep"),
    ):
        context["session_result"] = engine.load_checkpoint()


@then("session checkpoint load should return None cleanly")
def then_session_returns_none(context: dict[str, Any]) -> None:
    assert context["session_result"] is None


# --- PayloadCache ---


@given("a PayloadCache targeting a temporary cache directory")
def given_payload_cache(context: dict[str, Any], tmp_path: Path) -> None:
    cache_dir = tmp_path / "payload_cache"
    context["cache_dir"] = cache_dir
    context["payload_cache"] = PayloadCache(cache_dir=cache_dir)


@when("loading truncated JSON or empty file payloads from disk cache")
def when_payload_cache_truncated(context: dict[str, Any]) -> None:
    cache: PayloadCache = context["payload_cache"]
    cache_dir: Path = context["cache_dir"]
    content = "payload-truncated-test"
    digest = cache.compute_digest(content)
    json_path = cache_dir / f"{digest}.json"
    failures: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        fresh_cache = PayloadCache(cache_dir=cache_dir)
        json_path.write_text(payload, encoding="utf-8")
        try:
            lookup = fresh_cache.get(content)
            if not isinstance(lookup, CacheLookupResult) or lookup.hit:
                failures.append((payload, f"expected cache miss, got {lookup!r}"))
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every payload cache fault should return a cache miss safely")
def then_payload_cache_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"PayloadCache fuzz failures: {context['failures']}"


@when("loading non-object root JSON payloads from disk cache")
def when_payload_cache_non_object_root(context: dict[str, Any]) -> None:
    cache: PayloadCache = context["payload_cache"]
    cache_dir: Path = context["cache_dir"]
    content = "payload-root-test"
    digest = cache.compute_digest(content)
    json_path = cache_dir / f"{digest}.json"
    payloads = [
        *_NON_OBJECT_ROOT_PAYLOADS,
        json.dumps({"payload": None}),
        json.dumps({"digest": 123}),
        json.dumps({"digest": "abc", "payload": []}),
    ]
    failures: list[tuple[str, str]] = []
    for payload in payloads:
        fresh_cache = PayloadCache(cache_dir=cache_dir)
        json_path.write_text(payload, encoding="utf-8")
        try:
            lookup = fresh_cache.get(content)
            if not isinstance(lookup, CacheLookupResult):
                failures.append((payload, f"unexpected type: {type(lookup).__name__}"))
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every payload cache root fault should return safely without unhandled errors")
def then_payload_cache_root_failures_empty(context: dict[str, Any]) -> None:
    assert context["failures"] == [], f"PayloadCache root fuzz failures: {context['failures']}"


@when("PermissionError occurs while reading a disk cache file")
def when_payload_cache_permission_error(context: dict[str, Any]) -> None:
    cache: PayloadCache = context["payload_cache"]
    cache_dir: Path = context["cache_dir"]
    content = "payload-perm-test"
    digest = cache.compute_digest(content)
    json_path = cache_dir / f"{digest}.json"
    json_path.write_text('{"digest": "x", "payload": {"ok": true}}', encoding="utf-8")
    with patch.object(Path, "read_text", side_effect=PermissionError("denied")):
        context["cache_lookup"] = cache.get(content)


@then("payload cache lookup should return a cache miss safely")
def then_payload_cache_miss(context: dict[str, Any]) -> None:
    lookup: CacheLookupResult = context["cache_lookup"]
    assert isinstance(lookup, CacheLookupResult)
    assert lookup.hit is False


# --- AuthSessionManager ---


@given("an AuthSessionManager backed by an AppConfigStore on a temporary config.json")
def given_auth_session_manager(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    store = AppConfigStore(config_path=config_path)
    context["auth_config_path"] = config_path
    context["auth_manager"] = AuthSessionManager(base_dir=tmp_path, config_store=store)


@when("reading AuthSessionManager config with truncated or empty JSON in config.json")
def when_auth_config_truncated(context: dict[str, Any]) -> None:
    config_path: Path = context["auth_config_path"]
    manager: AuthSessionManager = context["auth_manager"]
    outcomes: list[tuple[str, str]] = []
    for payload in _TRUNCATED_AND_EMPTY_PAYLOADS:
        config_path.write_text(payload, encoding="utf-8")
        try:
            _ = manager.config
            outcomes.append((payload, "NO_ERROR"))
        except StateError:
            outcomes.append((payload, "StateError"))
        except Exception as exc:  # noqa: BLE001
            outcomes.append((payload, f"{type(exc).__name__}: {exc}"))
    context["outcomes"] = outcomes


@then("every auth config payload should raise StateError")
def then_auth_config_raises_state_error(context: dict[str, Any]) -> None:
    failures = [item for item in context["outcomes"] if item[1] != "StateError"]
    assert failures == [], f"Unexpected AuthSessionManager config outcomes: {failures}"


@when("reading AuthSessionManager config with non-object root JSON or malformed field types")
def when_auth_config_malformed(context: dict[str, Any]) -> None:
    config_path: Path = context["auth_config_path"]
    manager: AuthSessionManager = context["auth_manager"]
    payloads = [
        *_NON_OBJECT_ROOT_PAYLOADS,
        json.dumps({"schema_version": True}),
        json.dumps({"schema_version": "not-an-int"}),
        json.dumps({"workspace_dir": 123, "preferred_browser": ["bad"]}),
    ]
    failures: list[tuple[str, str]] = []
    for payload in payloads:
        config_path.write_text(payload, encoding="utf-8")
        try:
            cfg = manager.config
            if not isinstance(cfg, AppConfig):
                failures.append((payload, f"unexpected type: {type(cfg).__name__}"))
        except Exception as exc:  # noqa: BLE001
            failures.append((payload, f"{type(exc).__name__}: {exc}"))
    context["failures"] = failures


@then("every auth config payload should return a valid AppConfig safely")
def then_auth_config_valid(context: dict[str, Any]) -> None:
    assert context["failures"] == [], (
        f"AuthSessionManager config fuzz failures: {context['failures']}"
    )


@when("PermissionError occurs while reading AuthSessionManager backing config.json")
def when_auth_config_permission_error(context: dict[str, Any]) -> None:
    config_path: Path = context["auth_config_path"]
    manager: AuthSessionManager = context["auth_manager"]
    config_path.write_text('{"schema_version": 1}', encoding="utf-8")
    with patch.object(Path, "open", side_effect=PermissionError("denied")):
        context["auth_config"] = manager.config


@then("AuthSessionManager config should return a default AppConfig cleanly")
def then_auth_config_default(context: dict[str, Any]) -> None:
    assert isinstance(context["auth_config"], AppConfig)
