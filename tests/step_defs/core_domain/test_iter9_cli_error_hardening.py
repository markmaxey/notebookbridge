"""BDD step definitions for Iteration 9 WS-2 CLI error hardening."""

from __future__ import annotations

import argparse
import io
import os
import shlex
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge import cli
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.services.source_library import SourceLibraryService

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.monkeypatch import MonkeyPatch

FEATURE_FILE = "../../features/core_domain/iter9_cli_error_hardening.feature"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    """Per-scenario mutable context with isolated temp directories."""
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    return {
        "tmp_path": tmp_path,
        "state_dir": state_dir,
        "stdout": "",
        "stderr": "",
        "rc": None,
    }


def _run_cli(args: list[str], ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    monkeypatch.setattr("sys.stdout", out_buf)
    monkeypatch.setattr("sys.stderr", err_buf)
    rc = cli.main(args)
    ctx["rc"] = rc
    ctx["stdout"] = out_buf.getvalue()
    ctx["stderr"] = err_buf.getvalue()


@scenario(FEATURE_FILE, "Library list fails cleanly when workspace-dir is a regular file")
def test_library_list_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "Library list json mode keeps stdout empty on invalid workspace-dir")
def test_library_list_json_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "Library list fails cleanly when sync ledger load raises OSError")
def test_library_list_ledger_oserror() -> None:
    pass


@scenario(FEATURE_FILE, "Health fails cleanly when run_health_check raises OSError")
def test_health_run_oserror() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Health fallback fails cleanly when check_environment_health raises ValidationError",
)
def test_health_fallback_validation_error() -> None:
    pass


@scenario(FEATURE_FILE, "Auth rejects NaN timeout without ValueError traceback")
def test_auth_nan_timeout() -> None:
    pass


@scenario(FEATURE_FILE, "Auth rejects infinite timeout without OverflowError traceback")
def test_auth_inf_timeout() -> None:
    pass


@scenario(FEATURE_FILE, "Auth rejects zero or negative timeout")
def test_auth_negative_timeout() -> None:
    pass


@scenario(FEATURE_FILE, "GUI rejects out-of-range TCP port")
def test_gui_invalid_port() -> None:
    pass


@scenario(FEATURE_FILE, "GUI rejects non-finite desktop smoke timeout")
def test_gui_nan_smoke_timeout() -> None:
    pass


@scenario(FEATURE_FILE, "Web dashboard rejects out-of-range TCP port")
def test_web_dashboard_invalid_port() -> None:
    pass


@scenario(FEATURE_FILE, "Pull rejects empty source destination before gateway initialization")
def test_pull_empty_source() -> None:
    pass


@given("a regular file used as a directory path")
def given_file_as_dir(ctx: dict[str, Any]) -> None:
    blocker = ctx["tmp_path"] / "not_a_dir"
    blocker.write_text("blocker", encoding="utf-8")
    ctx["file_as_dir"] = blocker


@given("a sync ledger service whose load_ledger raises OSError")
def given_ledger_oserror(ctx: dict[str, Any]) -> None:
    ledger = MagicMock()
    ledger.load_ledger.side_effect = OSError("permission denied")
    ctx["ledger_service"] = ledger


@given("a PreflightValidator whose run_health_check raises OSError")
def given_health_run_oserror(monkeypatch: MonkeyPatch) -> None:
    class _FakeValidator:
        def run_health_check(self, **_kwargs: Any) -> Any:
            msg = "disk probe failed"
            raise OSError(msg)

    monkeypatch.setattr(
        "notebookbridge.services.validation.PreflightValidator",
        _FakeValidator,
    )


@given(
    "a PreflightValidator without run_health_check whose "
    "check_environment_health raises ValidationError"
)
def given_health_fallback_error(monkeypatch: MonkeyPatch) -> None:
    class _LegacyValidator:
        def check_environment_health(self, **_kwargs: Any) -> Any:
            msg = "invalid path"
            raise ValidationError(msg)

    monkeypatch.setattr(
        "notebookbridge.services.validation.PreflightValidator",
        _LegacyValidator,
    )


@when(parsers.parse('I invoke CLI main with "{cmd}"'))
def when_invoke_cli(cmd: str, ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    formatted = cmd.format(**{k: str(v) for k, v in ctx.items()})
    is_posix = os.name != "nt"
    tokens = shlex.split(formatted, posix=is_posix)
    if not is_posix:
        tokens = [
            tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in {"'", '"'} else tok
            for tok in tokens
        ]
    _run_cli(tokens, ctx, monkeypatch)


@when("I invoke library list handler directly")
def when_invoke_library_list_direct(ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    monkeypatch.setattr("sys.stdout", out_buf)
    monkeypatch.setattr("sys.stderr", err_buf)
    args = argparse.Namespace(query="", location="", type="", notebook="", json=False)
    ctx["rc"] = cli._handle_library_list(  # noqa: SLF001
        args,
        ctx["tmp_path"],
        SourceLibraryService(),
        ctx["ledger_service"],
    )
    ctx["stdout"] = out_buf.getvalue()
    ctx["stderr"] = err_buf.getvalue()


@then(parsers.parse("the exit code should be {code:d}"))
def then_exit_code(code: int, ctx: dict[str, Any]) -> None:
    assert ctx["rc"] == code, f"stdout={ctx['stdout']!r} stderr={ctx['stderr']!r}"


@then(parsers.parse('stderr should contain "{text}"'))
def then_stderr_contains(text: str, ctx: dict[str, Any]) -> None:
    assert text in ctx["stderr"], f"stderr was: {ctx['stderr']!r}"


@then("stdout should be empty")
def then_stdout_empty(ctx: dict[str, Any]) -> None:
    assert ctx["stdout"] == "", f"expected empty stdout, got: {ctx['stdout']!r}"
