import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.cli import main
from notebookbridge.domain.exceptions import BrowserRuntimeMissingError

scenarios("../../features/core_domain/cli_dispatcher.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given('the CLI arguments ["--help"]')
def given_args_help(context: dict[str, Any]) -> None:
    context["args"] = ["--help"]


@given("the CLI arguments []")
def given_args_empty(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    launched_form_factors: list[str] = []
    universal_app = pytest.importorskip("notebookbridge.gui.universal_app")

    def _fake_run(self: Any) -> None:
        launched_form_factors.append(self.form_factor)

    monkeypatch.setattr(universal_app.NotebookBridgeUniversalApp, "run", _fake_run)
    context["args"] = []
    context["launched_form_factors"] = launched_form_factors


@given('the CLI arguments ["test-health", "--path", ".", "--min-disk-gb", "0.001"]')
def given_args_test_health_pass(context: dict[str, Any]) -> None:
    context["args"] = ["test-health", "--path", ".", "--min-disk-gb", "0.001"]


@given('the CLI arguments ["test-health", "--min-disk-gb", "999999999.0"]')
def given_args_test_health_fail(context: dict[str, Any]) -> None:
    context["args"] = ["test-health", "--min-disk-gb", "999999999.0"]


@given('the CLI arguments ["consolidate"]')
def given_args_consolidate_default(context: dict[str, Any]) -> None:
    context["args"] = ["consolidate"]


@given("a source file containing valid document JSON")
def given_source_file_json(context: dict[str, Any], tmp_path: Path) -> None:
    source_file = tmp_path / "docs.json"
    docs_data = [
        {
            "id": "doc1",
            "title": "Title 1",
            "content": "Content line 1",
        }
    ]
    source_file.write_text(json.dumps(docs_data), encoding="utf-8")
    context["source_file"] = source_file


@given("the CLI arguments for consolidate with that source file")
def given_args_consolidate_file(context: dict[str, Any]) -> None:
    source_file: Path = context["source_file"]
    context["args"] = ["consolidate", "--source-file", str(source_file)]


@given("the CLI arguments for sync-state targeting a temporary state file")
def given_args_sync_state_inspect(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["args"] = ["sync-state", "--state-file", str(state_file)]


@given('the CLI arguments to register source "doc1" in a temporary state file')
def given_args_sync_state_register(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["args"] = [
        "sync-state",
        "--state-file",
        str(state_file),
        "--source-id",
        "doc1",
        "--notebooklm-id",
        "nlm_doc1",
    ]


@when("main() is executed")
def when_main_executed(
    context: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    args: list[str] = context.get("args", [])
    exit_code = main(args)
    captured = capsys.readouterr()
    context["exit_code"] = exit_code
    context["stdout"] = captured.out
    context["stderr"] = captured.err


@then("the return exit code should be 0")
def then_exit_code_zero(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 0
    if "launched_form_factors" in context:
        assert context["launched_form_factors"] == ["DESKTOP"]


@then("the return exit code should be 1")
def then_exit_code_one(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 1


@given("a fresh Python subprocess importing notebookbridge.cli")
def given_fresh_subprocess_importing_cli(context: dict[str, Any]) -> None:
    context["probe_modules"] = ("httpx", "bs4", "playwright", "flet")


@when("sys.modules is inspected before running subcommands")
def when_sys_modules_inspected(context: dict[str, Any]) -> None:
    mods = context["probe_modules"]
    code = (
        "import json, sys; "
        "import notebookbridge.cli; "
        f"loaded = [m for m in {mods!r} "
        "if any(k == m or k.startswith(m + '.') for k in sys.modules)]; "
        "print(json.dumps(loaded))"
    )
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    context["loaded_heavy_modules"] = json.loads(proc.stdout.strip())


@then("heavy modules httpx, bs4, playwright, and flet are not loaded")
def then_heavy_modules_not_loaded(context: dict[str, Any]) -> None:
    assert context["loaded_heavy_modules"] == []


@given("the CLI arguments for consolidate with --ingestion-mode dry_run")
def given_args_consolidate_ingestion_mode_dry_run(context: dict[str, Any]) -> None:
    source_file: Path = context["source_file"]
    context["args"] = [
        "consolidate",
        "--source-file",
        str(source_file),
        "--ingestion-mode",
        "dry_run",
    ]


@given("a non-TTY stdin and unauthenticated NotebookLM profile")
def given_non_tty_unauth_profile(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_profile = tmp_path / "empty_pw_profile"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    context["user_data_dir"] = empty_profile


@given("a TTY stdin and unauthenticated NotebookLM profile where user declines JIT sign-in")
def given_tty_unauth_profile_declined(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_profile = tmp_path / "empty_pw_profile_tty"
    empty_profile.mkdir(parents=True, exist_ok=True)
    prompts: list[str] = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def _fake_input(prompt: str = "") -> str:
        prompts.append(prompt)
        return "n"

    monkeypatch.setattr("builtins.input", _fake_input)
    context["user_data_dir"] = empty_profile
    context["jit_prompts"] = prompts


@given("the CLI arguments for pull targeting notebooklm")
def given_args_pull_notebooklm(context: dict[str, Any], tmp_path: Path) -> None:
    user_data_dir: Path = context["user_data_dir"]
    context["args"] = [
        "pull",
        "--target",
        "notebooklm",
        "--source",
        "nb-test",
        "--user-data-dir",
        str(user_data_dir),
        "--workspace-dir",
        str(tmp_path / "ws"),
        "--state-dir",
        str(tmp_path / "st"),
    ]


@then(
    'stderr should contain "[ERROR] Google NotebookLM session not authenticated." '
    "and \"[NEXT STEP] Run 'notebookbridge auth' to sign in.\""
)
def then_stderr_contains_auth_error(context: dict[str, Any]) -> None:
    stderr: str = context.get("stderr", "")
    assert "[ERROR] Google NotebookLM session not authenticated." in stderr
    assert "[NEXT STEP] Run 'notebookbridge auth' to sign in." in stderr


@then("the interactive JIT sign-in prompt was shown")
def then_jit_prompt_shown(context: dict[str, Any]) -> None:
    prompts: list[str] = context.get("jit_prompts", [])
    assert prompts
    assert any("sign in" in p.lower() or "authenticate" in p.lower() for p in prompts)


@given(
    "a TTY stdin and unauthenticated NotebookLM profile where user accepts JIT sign-in "
    "with missing browser runtime"
)
def given_tty_unauth_profile_accept_missing_browser(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_profile = tmp_path / "empty_pw_profile_missing_rt"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": "y")

    def _raise_missing(*_args: Any, **_kwargs: Any) -> Any:
        raise BrowserRuntimeMissingError(browsers_dir=tmp_path / "ms-playwright")

    monkeypatch.setattr(
        "notebookbridge.services.auth_sessions.AuthSessionManager.authenticate_browser_provider",
        _raise_missing,
    )
    context["user_data_dir"] = empty_profile


@then(
    'stderr should contain "[ERROR]" and "[NEXT STEP] Install Microsoft Edge, Google Chrome, '
    "or run 'playwright install chromium'.\""
)
def then_stderr_contains_missing_browser_next_step(context: dict[str, Any]) -> None:
    stderr: str = context.get("stderr", "")
    assert "[ERROR]" in stderr
    assert (
        "[NEXT STEP] Install Microsoft Edge, Google Chrome, or run 'playwright install chromium'."
        in stderr
    )
