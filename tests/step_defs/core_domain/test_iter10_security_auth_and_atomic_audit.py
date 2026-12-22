"""Step definitions for Iteration 10 security, auth, and atomic replace audit tests."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any, Self
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.services.audio_downloader import AudioSTTFallbackPipeline
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
from notebookbridge.services.notebook_compaction import _write_text_atomic
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.session_recovery import SessionCheckpoint, SessionRecoveryEngine
from notebookbridge.services.watchlist_monitor import _atomic_write_text as watchlist_atomic_write

FEATURE = "../../features/core_domain/iter10_security_auth_and_atomic_audit.feature"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path}


@scenario(FEATURE, "Compaction atomic text write retries on transient PermissionError")
def test_compaction_atomic_write_retries() -> None:
    pass


@scenario(FEATURE, "Payload cache atomic byte write retries on transient PermissionError")
def test_payload_cache_atomic_write_retries() -> None:
    pass


@scenario(FEATURE, "Watchlist monitor atomic text write retries on transient PermissionError")
def test_watchlist_monitor_atomic_write_retries() -> None:
    pass


@scenario(
    FEATURE,
    "Session recovery persist retries on transient PermissionError and cleans up on failure",
)
def test_session_recovery_persist_retries_and_cleans_up() -> None:
    pass


@scenario(FEATURE, "Audio downloader urllib download uses atomic replace with retry")
def test_audio_downloader_atomic_replace_retries() -> None:
    pass


@scenario(FEATURE, "Auth session storage state file uses owner-only permissions on POSIX")
def test_auth_storage_state_owner_only_permissions() -> None:
    pass


@scenario(FEATURE, "Auth exception messages redact tokens and PII")
def test_auth_exception_redacts_tokens_and_pii() -> None:
    pass


@scenario(FEATURE, "IMAP failure messages redact password and embedded tokens")
def test_imap_failure_redacts_password_and_key() -> None:
    pass


def _make_flaky_replace() -> tuple[Any, list[int]]:
    orig_replace = Path.replace
    calls: list[int] = [0]

    def _flaky(self: Path, target: Path) -> Path:
        calls[0] += 1
        if calls[0] == 1:
            msg = "simulated transient Windows lock"
            raise PermissionError(msg)
        return orig_replace(self, target)

    return _flaky, calls


@given("a temporary directory for atomic file writes")
def given_temp_dir(ctx: dict[str, Any]) -> None:
    assert ctx["tmp_path"].is_dir()


@when("compaction writes text atomically with one transient PermissionError")
def when_compaction_writes(ctx: dict[str, Any]) -> None:
    target = ctx["tmp_path"] / "compacted.md"
    ctx["target"] = target
    ctx["expected_text"] = "compacted content"
    flaky, calls = _make_flaky_replace()
    with patch.object(Path, "replace", flaky):
        _write_text_atomic(target, ctx["expected_text"])
    assert calls[0] == 2


@when("payload cache writes bytes atomically with one transient PermissionError")
def when_payload_cache_writes(ctx: dict[str, Any]) -> None:
    target = ctx["tmp_path"] / "payload.bin"
    ctx["target"] = target
    ctx["expected_bytes"] = b"binary payload"
    flaky, calls = _make_flaky_replace()
    with patch.object(Path, "replace", flaky):
        PayloadCache._atomic_write_bytes(target, ctx["expected_bytes"])  # noqa: SLF001
    assert calls[0] == 2


@when("watchlist monitor writes text atomically with one transient PermissionError")
def when_watchlist_writes(ctx: dict[str, Any]) -> None:
    target = ctx["tmp_path"] / "watchlist.md"
    ctx["target"] = target
    ctx["expected_text"] = "watchlist summary"
    flaky, calls = _make_flaky_replace()
    with patch.object(Path, "replace", flaky):
        watchlist_atomic_write(target, ctx["expected_text"])
    assert calls[0] == 2


@when("session recovery persists a checkpoint with one transient PermissionError")
def when_session_recovery_persists(ctx: dict[str, Any]) -> None:
    target = ctx["tmp_path"] / "checkpoint.json"
    ctx["target"] = target
    engine = SessionRecoveryEngine(target)
    ctx["engine"] = engine
    checkpoint = SessionCheckpoint(
        session_id="sess-1",
        config_hash="abc123",
        started_at=1.0,
        current_step="parsed",
        completed_source_ids=["src-1"],
    )
    ctx["checkpoint"] = checkpoint
    flaky, calls = _make_flaky_replace()
    with patch.object(Path, "replace", flaky):
        engine.persist(checkpoint)
    assert calls[0] == 2


@when("audio downloader downloads bytes with one transient PermissionError")
def when_audio_downloader_downloads(ctx: dict[str, Any]) -> None:
    target = ctx["tmp_path"] / "episode.mp3"
    ctx["target"] = target
    ctx["expected_bytes"] = b"fake-mp3-bytes"
    service = AudioSTTFallbackPipeline()

    class _FakeResp:
        def read(self) -> bytes:
            return ctx["expected_bytes"]

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    flaky, calls = _make_flaky_replace()
    with (
        patch("urllib.request.urlopen", return_value=_FakeResp()),
        patch.object(Path, "replace", flaky),
    ):
        service._download_with_urllib("https://example.com/episode.mp3", target)  # noqa: SLF001
    assert calls[0] == 2


@then("the target file contains the expected text")
def then_target_has_text(ctx: dict[str, Any]) -> None:
    assert ctx["target"].read_text(encoding="utf-8") == ctx["expected_text"]


@then("the target binary file contains the expected bytes")
def then_target_has_bytes(ctx: dict[str, Any]) -> None:
    assert ctx["target"].read_bytes() == ctx["expected_bytes"]


@then("no leftover temp files remain")
def then_no_leftover_temps(ctx: dict[str, Any]) -> None:
    extras = [p for p in ctx["tmp_path"].iterdir() if p != ctx["target"]]
    assert extras == []


@then("the checkpoint file is written and readable")
def then_checkpoint_readable(ctx: dict[str, Any]) -> None:
    data = json.loads(ctx["target"].read_text(encoding="utf-8"))
    assert data["session_id"] == "sess-1"
    assert data["completed_source_ids"] == ["src-1"]


@then("when session recovery persists and write fails it leaves no temp files")
def then_session_recovery_cleans_up(ctx: dict[str, Any]) -> None:
    engine: SessionRecoveryEngine = ctx["engine"]
    checkpoint: SessionCheckpoint = ctx["checkpoint"]
    with (
        patch("notebookbridge.services.session_recovery.json.dump", side_effect=OSError("disk")),
        pytest.raises(OSError, match="disk"),
    ):
        engine.persist(checkpoint)
    extras = [p for p in ctx["tmp_path"].iterdir() if p != ctx["target"]]
    assert extras == []


@given("an auth session manager with a temporary base directory")
def given_auth_manager(ctx: dict[str, Any]) -> None:
    ctx["auth_mgr"] = AuthSessionManager(base_dir=ctx["tmp_path"])


@when("authenticated navigation writes storage_state.json")
def when_auth_writes_storage_state(ctx: dict[str, Any]) -> None:
    profile_dir = ctx["tmp_path"] / "profiles" / "notebooklm"
    profile_dir.mkdir(parents=True, exist_ok=True)
    ctx["state_path"] = profile_dir / "storage_state.json"

    class _FakePage:
        def goto(self, _url: str, timeout: int = 0) -> None:  # noqa: ARG002
            return None

        def wait_for_url(self, _pred: Any, timeout: int = 0) -> None:  # noqa: ARG002
            return None

    class _FakeContext:
        pages = [_FakePage()]  # noqa: RUF012

        def storage_state(self, path: str) -> None:
            Path(path).write_text('{"cookies": []}', encoding="utf-8")
            if os.name != "nt":
                Path(path).chmod(0o644)

    mgr: AuthSessionManager = ctx["auth_mgr"]
    mgr._run_authenticated_navigation(  # noqa: SLF001
        _FakeContext(),
        ProviderKind.NOTEBOOKLM,
        profile_dir,
        "https://notebooklm.google.com",
        1000,
    )


@then("the saved storage_state.json has owner-only permissions on POSIX")
def then_storage_state_mode(ctx: dict[str, Any]) -> None:
    state_path: Path = ctx["state_path"]
    assert state_path.exists()
    if os.name != "nt":
        mode = stat.S_IMODE(state_path.stat().st_mode)
        assert mode == 0o600


@when("an authentication exception contains a bearer token and email")
def when_auth_exception_with_secrets(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["auth_mgr"]
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.synthetic"  # noqa: S105 # pragma: allowlist secret
    email = "alice@example.org"
    ctx["leak_token"] = token
    ctx["leak_email"] = email
    exc = RuntimeError(f"Login failed for {email} with Bearer {token}")
    ctx["auth_status"] = mgr._handle_auth_exception(  # noqa: SLF001
        exc,
        ProviderKind.NOTEBOOKLM,
        ctx["tmp_path"],
    )


@then("the returned status message redacts the token and email")
def then_auth_status_redacted(ctx: dict[str, Any]) -> None:
    msg = ctx["auth_status"].message
    assert ctx["leak_token"] not in msg
    assert ctx["leak_email"] not in msg


@when("IMAP login fails with the password and an embedded API key")
def when_imap_login_fails(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["auth_mgr"]
    password = "my-super-secret-imap-pass"  # noqa: S105 # pragma: allowlist secret
    api_key = "sk-1234567890abcdef1234"  # pragma: allowlist secret
    ctx["imap_password"] = password
    ctx["imap_api_key"] = api_key

    class _FakeImap:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        def login(self, _user: str, _pw: str) -> None:
            msg = f"AUTH FAILED password={password} key={api_key}"
            raise RuntimeError(msg)

    ctx["imap_status"] = mgr.test_imap_connection(
        "imap.example.org",
        "alice@example.org",
        password,
        client_factory=_FakeImap,
    )


@then("the returned status message redacts the password and API key")
def then_imap_status_redacted(ctx: dict[str, Any]) -> None:
    msg = ctx["imap_status"].message
    assert ctx["imap_password"] not in msg
    assert ctx["imap_api_key"] not in msg
