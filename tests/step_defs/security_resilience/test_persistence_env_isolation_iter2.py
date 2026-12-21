"""pytest-bdd step definitions for persistence_env_isolation_iter2.feature."""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry
from notebookbridge.services.browser_runtime import BrowserRuntimeResolver

FEATURE_FILE = "../../features/security_resilience/persistence_env_isolation_iter2.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "resolve_browsers_dir does not mutate PLAYWRIGHT_BROWSERS_PATH globally",
)
def test_resolve_browsers_dir_does_not_mutate_env() -> None:
    """Scenario 1: resolve_browsers_dir leaves PLAYWRIGHT_BROWSERS_PATH untouched."""


@scenario(
    FEATURE_FILE,
    "launch_persistent_context scopes PLAYWRIGHT_BROWSERS_PATH and restores it",
)
def test_launch_persistent_context_scopes_and_restores_env() -> None:
    """Scenario 2: launch_persistent_context scopes PLAYWRIGHT_BROWSERS_PATH via try/finally."""


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository.load distinguishes missing files from I/O and encoding errors",
)
def test_atomic_json_state_load_errors() -> None:
    """Scenario 3: AtomicJsonStateRepository.load raises StateError for non-ENOENT/binary faults."""


@scenario(
    FEATURE_FILE,
    "JsonStateRepository.load distinguishes missing files from I/O and encoding errors",
)
def test_json_state_load_errors() -> None:
    """Scenario 4: JsonStateRepository.load raises StateError for non-ENOENT/binary faults."""


@scenario(
    FEATURE_FILE,
    "JsonStateRepository.save calls flush and fsync and suppresses cleanup OSError",
)
def test_json_state_save_fsync_and_guarded_cleanup() -> None:
    """Scenario 5: JsonStateRepository.save flushes/fsyncs and guards temp unlink errors."""


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository avoids snapshot filename collisions for punctuation variants",
)
def test_watchlist_snapshot_filename_collision_free() -> None:
    """Scenario 6: Distinct punctuation entry IDs map to distinct snapshot filenames."""


@scenario(
    FEATURE_FILE,
    "AtomicWatchlistRepository uses atomic_replace_with_retry for entries and baselines",
)
def test_watchlist_uses_atomic_replace_with_retry() -> None:
    """Scenario 7: Watchlist save_entries and save_baseline retry transient PermissionError."""


# ---------------------------------------------------------------------------
# BrowserRuntimeResolver steps
# ---------------------------------------------------------------------------


@given("PLAYWRIGHT_BROWSERS_PATH is unset, blank, or inside _MEIPASS")
def given_pw_env_cases(
    ctx: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_meipass = tmp_path / "_MEI99999"
    fake_meipass.mkdir()
    persistent_root = tmp_path / "persistent_cache"
    monkeypatch.setattr(sys, "_MEIPASS", str(fake_meipass), raising=False)
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime.platformdirs.user_cache_dir",
        lambda _app: str(persistent_root),
    )
    ctx["fake_meipass"] = fake_meipass
    ctx["expected_dir"] = persistent_root / "ms-playwright"
    ctx["cases"] = [None, "   ", str(fake_meipass / "ms-playwright")]


@when("resolve_browsers_dir is invoked for each case")
def when_resolve_each_case(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    resolver = BrowserRuntimeResolver(platform_name="linux")
    results: list[tuple[str | None, str | None, Path]] = []
    for initial in ctx["cases"]:
        if initial is None:
            monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
        else:
            monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", initial)
        resolved = resolver.resolve_browsers_dir()
        after = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
        results.append((initial, after, resolved))
    ctx["results"] = results


@then("PLAYWRIGHT_BROWSERS_PATH remains unchanged in os.environ")
def then_env_unchanged(ctx: dict[str, Any]) -> None:
    for initial, after, _resolved in ctx["results"]:
        assert after == initial


@then("each resolved path points to the persistent cache directory outside _MEIPASS")
def then_resolved_outside_meipass(ctx: dict[str, Any]) -> None:
    for _initial, _after, resolved in ctx["results"]:
        assert resolved == ctx["expected_dir"]
        assert not str(resolved).startswith(str(ctx["fake_meipass"]))


@given("a BrowserRuntimeResolver with a cached Chromium directory")
def given_resolver_with_cached_chromium(
    ctx: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    persistent_root = tmp_path / "cache"
    browsers_dir = persistent_root / "ms-playwright"
    (browsers_dir / "chromium-1234").mkdir(parents=True)
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime.platformdirs.user_cache_dir",
        lambda _app: str(persistent_root),
    )
    ctx["browsers_dir"] = browsers_dir
    ctx["user_data_dir"] = tmp_path / "profile"
    ctx["resolver"] = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _name: None,
    )


@when("launch_persistent_context succeeds and also fails with a prior unset or custom env")
def when_launch_scoped_env(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    resolver: BrowserRuntimeResolver = ctx["resolver"]
    user_data_dir: Path = ctx["user_data_dir"]
    seen_during: list[str | None] = []
    after_values: list[str | None] = []

    class _OkChromium:
        def launch_persistent_context(self, **_kwargs: Any) -> str:
            seen_during.append(os.environ.get("PLAYWRIGHT_BROWSERS_PATH"))
            return "ok-context"

    class _FailChromium:
        def launch_persistent_context(self, **_kwargs: Any) -> str:
            seen_during.append(os.environ.get("PLAYWRIGHT_BROWSERS_PATH"))
            msg = "launch boom"
            raise RuntimeError(msg)

    class _Pw:
        def __init__(self, chromium: Any) -> None:
            self.chromium = chromium

    # Case 1: previously unset, succeeds
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    resolver.launch_persistent_context(_Pw(_OkChromium()), user_data_dir, headless=True)
    after_values.append(os.environ.get("PLAYWRIGHT_BROWSERS_PATH"))

    # Case 2: previously unset, fails
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    with pytest.raises(RuntimeError, match="launch boom"):
        resolver.launch_persistent_context(_Pw(_FailChromium()), user_data_dir, headless=True)
    after_values.append(os.environ.get("PLAYWRIGHT_BROWSERS_PATH"))

    # Case 3: previously set to a custom value inside _MEIPASS, fails
    fake_meipass = user_data_dir.parent / "_MEI_scoped"
    fake_meipass.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(fake_meipass), raising=False)
    sentinel = str(fake_meipass / "old-browsers")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", sentinel)
    with pytest.raises(RuntimeError, match="launch boom"):
        resolver.launch_persistent_context(_Pw(_FailChromium()), user_data_dir, headless=True)
    after_values.append(os.environ.get("PLAYWRIGHT_BROWSERS_PATH"))

    ctx["seen_during"] = seen_during
    ctx["after_values"] = after_values
    ctx["sentinel"] = sentinel


@then("PLAYWRIGHT_BROWSERS_PATH equals the resolved cache dir during launch")
def then_env_during_launch(ctx: dict[str, Any]) -> None:
    expected = str(ctx["browsers_dir"])
    assert ctx["seen_during"] == [expected, expected, expected]


@then("PLAYWRIGHT_BROWSERS_PATH is restored to its prior value or absent after launch")
def then_env_restored_after_launch(ctx: dict[str, Any]) -> None:
    assert ctx["after_values"] == [None, None, ctx["sentinel"]]


# ---------------------------------------------------------------------------
# State repository error-handling steps
# ---------------------------------------------------------------------------


@given("an AtomicJsonStateRepository targeting a temp state file")
def given_atomic_state_repo(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "atomic_state.json"
    ctx["state_file"] = state_file
    ctx["repo"] = AtomicJsonStateRepository(state_file)


@given("a JsonStateRepository targeting a temp state file")
def given_json_state_repo(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "json_state.json"
    ctx["state_file"] = state_file
    ctx["repo"] = JsonStateRepository(state_file)


@when("loading missing, PermissionError, EIO, and binary-garbage state files")
def when_loading_faulty_state_files(ctx: dict[str, Any]) -> None:
    repo = ctx["repo"]
    state_file: Path = ctx["state_file"]

    ctx["missing_state"] = repo.load()

    state_file.write_text('{"entries": {}}', encoding="utf-8")
    errors: dict[str, Exception | None] = {}

    with patch.object(Path, "open", side_effect=PermissionError(errno.EACCES, "denied")):
        try:
            repo.load()
            errors["permission"] = None
        except Exception as exc:  # noqa: BLE001
            errors["permission"] = exc

    with patch.object(Path, "open", side_effect=OSError(errno.EIO, "i/o error")):
        try:
            repo.load()
            errors["eio"] = None
        except Exception as exc:  # noqa: BLE001
            errors["eio"] = exc

    state_file.write_bytes(b"\xff\xfe\x00\x80invalid")
    try:
        repo.load()
        errors["binary"] = None
    except Exception as exc:  # noqa: BLE001
        errors["binary"] = exc

    ctx["errors"] = errors


@then("missing returns an empty IngestionState")
def then_missing_returns_empty(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["missing_state"], IngestionState)
    assert ctx["missing_state"].entries == {}


@then("PermissionError, EIO, and binary garbage each raise StateError")
def then_faults_raise_state_error(ctx: dict[str, Any]) -> None:
    errors: dict[str, Exception | None] = ctx["errors"]
    assert isinstance(errors["permission"], StateError)
    assert isinstance(errors["eio"], StateError)
    assert isinstance(errors["binary"], StateError)


@when("saving succeeds and when replace fails alongside a failing temp unlink")
def when_json_save_and_cleanup_fail(ctx: dict[str, Any]) -> None:
    repo: JsonStateRepository = ctx["repo"]
    state = IngestionState()
    state.register_source("doc_1", "a" * 64, "nlm_1")

    fsync_calls: list[int] = []
    orig_fsync = os.fsync

    def _spy_fsync(fd: int) -> None:
        fsync_calls.append(fd)
        orig_fsync(fd)

    with patch("notebookbridge.adapters.json_state.os.fsync", side_effect=_spy_fsync):
        repo.save(state)
    ctx["fsync_calls"] = fsync_calls

    with (
        patch.object(Path, "replace", side_effect=OSError(errno.EIO, "replace boom")),
        patch.object(Path, "unlink", side_effect=PermissionError(errno.EACCES, "unlink denied")),
    ):
        try:
            repo.save(state)
            ctx["save_exc"] = None
        except OSError as exc:
            ctx["save_exc"] = exc


@then("successful save flushes and fsyncs the temp file before replace")
def then_save_flushes_and_fsyncs(ctx: dict[str, Any]) -> None:
    assert len(ctx["fsync_calls"]) == 1


@then("failing save still propagates the replace error despite temp unlink OSError")
def then_save_propagates_replace_error(ctx: dict[str, Any]) -> None:
    exc = ctx["save_exc"]
    assert isinstance(exc, OSError)
    assert "replace boom" in str(exc)


# ---------------------------------------------------------------------------
# Watchlist store steps
# ---------------------------------------------------------------------------


@given("an AtomicWatchlistRepository targeting a temp directory")
def given_watchlist_repo(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["repo"] = AtomicWatchlistRepository(file_path=tmp_path / "watchlist.json")


@when('distinct baselines are saved for "a/b", "a:b", "a b", and "a_b"')
def when_save_collision_variants(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    variants = ["a/b", "a:b", "a b", "a_b"]
    paths: dict[str, Path] = {}
    for entry_id in variants:
        paths[entry_id] = repo.save_baseline(entry_id, f"content-for-{entry_id}")
    ctx["variants"] = variants
    ctx["paths"] = paths


@then("each entry maps to a distinct snapshot file on disk")
def then_distinct_snapshot_files(ctx: dict[str, Any]) -> None:
    paths: dict[str, Path] = ctx["paths"]
    unique_paths = set(paths.values())
    assert len(unique_paths) == len(ctx["variants"])
    for path in unique_paths:
        assert path.exists()


@then("loading each baseline returns its own exact content")
def then_baselines_round_trip(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    for entry_id in ctx["variants"]:
        assert repo.load_baseline(entry_id) == f"content-for-{entry_id}"


@when("Path.replace fails once with PermissionError during save_entries and save_baseline")
def when_watchlist_replace_retries(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    orig_replace = Path.replace
    attempts = {"entries": 0, "baseline": 0}
    active = {"kind": "entries"}

    def _flaky_replace(self: Path, target: Path | str) -> Path:
        kind = active["kind"]
        attempts[kind] += 1
        if attempts[kind] == 1:
            raise PermissionError(errno.EACCES, "transient lock")
        return orig_replace(self, target)

    entry = WatchlistEntry(
        entry_id="retry/doc",
        target_uri="https://example.com/retry",
        title="Retry Doc",
        last_content_hash="b" * 64,
        last_checked_at="2026-12-21T00:00:00Z",
    )
    with patch.object(Path, "replace", _flaky_replace):
        active["kind"] = "entries"
        repo.save_entries([entry])
        active["kind"] = "baseline"
        repo.save_baseline("retry/doc", "retry baseline body")

    ctx["attempts"] = attempts


@then("both operations retry and succeed cleanly")
def then_watchlist_retry_succeeded(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    assert ctx["attempts"] == {"entries": 2, "baseline": 2}
    assert len(repo.load_entries()) == 1
    assert repo.load_baseline("retry/doc") == "retry baseline body"
