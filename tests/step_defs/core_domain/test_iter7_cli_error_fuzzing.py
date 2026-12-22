"""BDD step definitions for Iteration 7 WS-3 CLI error fuzzing and resilience."""

from __future__ import annotations

import io
import json
import os
import re
import shlex
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge import cli
from notebookbridge.cli.bug_reporter import GitHubBugReporter

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.monkeypatch import MonkeyPatch

FEATURE_FILE = "../../features/core_domain/iter7_cli_error_fuzzing.feature"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    """Per-scenario mutable context with isolated temp directory."""
    return {"tmp_path": tmp_path, "stdout": "", "stderr": "", "rc": None}


def _format_cmd(cmd: str, ctx: dict[str, Any]) -> list[str]:
    formatted = cmd.format(**{k: str(v) for k, v in ctx.items() if isinstance(v, str | object)})
    is_posix = os.name != "nt"
    tokens = shlex.split(formatted, posix=is_posix)
    if not is_posix:
        tokens = [
            tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in {"'", '"'} else tok
            for tok in tokens
        ]
    return tokens


def _run_cli(args: list[str], ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    monkeypatch.setattr("sys.stdout", out_buf)
    monkeypatch.setattr("sys.stderr", err_buf)
    rc = cli.main(args)
    ctx["rc"] = rc
    ctx["stdout"] = out_buf.getvalue()
    ctx["stderr"] = err_buf.getvalue()


@scenario(FEATURE_FILE, "Consolidate rejects deeply nested JSON source file without RecursionError")
def test_consolidate_deep_json_source() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Consolidate rejects deeply nested JSON bookmarks file without RecursionError",
)
def test_consolidate_deep_json_bookmarks() -> None:
    pass


@scenario(FEATURE_FILE, "Consolidate handles non-list skipped_unextractable JSON field safely")
def test_consolidate_bad_unextractable_field() -> None:
    pass


@scenario(FEATURE_FILE, "Consolidate handles zero and negative max-words cleanly")
def test_consolidate_zero_max_words() -> None:
    pass


@scenario(FEATURE_FILE, "Consolidate handles file-as-directory workspace-dir on to-disk export")
def test_consolidate_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "Sync-state rejects deeply nested JSON state file without RecursionError")
def test_sync_state_deep_json() -> None:
    pass


@scenario(FEATURE_FILE, "Watch rejects deeply nested JSON watchlist file without RecursionError")
def test_watch_deep_json() -> None:
    pass


@scenario(FEATURE_FILE, "Test-health rejects NaN min-disk-gb cleanly")
def test_health_nan_min_disk_gb() -> None:
    pass


@scenario(FEATURE_FILE, "Merge handles file-as-directory workspace-dir on to-disk export")
def test_merge_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "Backup handles file-as-directory backup-dir and vault-dir cleanly")
def test_backup_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "Backup handles file-as-directory vault-dir during Obsidian export")
def test_backup_obsidian_file_as_dir() -> None:
    pass


@scenario(FEATURE_FILE, "JIT NotebookLM auth prompt handles stdin EOF cleanly")
def test_prompt_jit_eof() -> None:
    pass


@scenario(FEATURE_FILE, "Main CLI handles BrokenPipeError cleanly without traceback")
def test_main_broken_pipe() -> None:
    pass


@scenario(FEATURE_FILE, "Library list JSON output stays ASCII-only under cp1252")
def test_library_list_ascii_json() -> None:
    pass


@scenario(FEATURE_FILE, "Bug reporter submit rejects invalid repository slugs")
def test_bug_reporter_invalid_repo_slug() -> None:
    pass


@scenario(FEATURE_FILE, "Bug reporter submit decodes subprocess output as UTF-8 with replacement")
def test_bug_reporter_utf8_subprocess() -> None:
    pass


@scenario(FEATURE_FILE, "Bug reporter URL truncation does not leave partial percent-encoding")
def test_bug_reporter_url_percent_truncation() -> None:
    pass


@given("a temporary file containing deeply nested JSON arrays")
def given_deep_json(ctx: dict[str, Any]) -> None:
    p = ctx["tmp_path"] / "deep.json"
    p.write_text("[" * 2000 + "]" * 2000, encoding="utf-8")
    ctx["deep_json"] = str(p)


@given("a source JSON file with an integer skipped_unextractable field")
def given_bad_unext_json(ctx: dict[str, Any]) -> None:
    p = ctx["tmp_path"] / "bad_unext.json"
    payload = {"documents": [], "skipped_unextractable": 123}
    p.write_text(json.dumps(payload), encoding="utf-8")
    ctx["bad_unext_json"] = str(p)


@given("a valid markdown source file")
def given_valid_md(ctx: dict[str, Any]) -> None:
    p = ctx["tmp_path"] / "source.md"
    p.write_text("# Sample\n\nSome content for testing.\n", encoding="utf-8")
    ctx["source_md"] = str(p)
    ctx["backup_dir"] = str(ctx["tmp_path"] / "backup_out")


@given("two valid markdown source files")
def given_two_valid_mds(ctx: dict[str, Any]) -> None:
    p1 = ctx["tmp_path"] / "s1.md"
    p2 = ctx["tmp_path"] / "s2.md"
    p1.write_text("# One\n\nAlpha content.\n", encoding="utf-8")
    p2.write_text("# Two\n\nBeta content.\n", encoding="utf-8")
    ctx["source_md_1"] = str(p1)
    ctx["source_md_2"] = str(p2)


@given("a regular file used as a directory path")
def given_file_as_dir(ctx: dict[str, Any]) -> None:
    p = ctx["tmp_path"] / "not_a_dir"
    p.write_text("blocker", encoding="utf-8")
    ctx["file_as_dir"] = str(p)


@given("a TTY stdin that raises EOFError")
def given_tty_eof(ctx: dict[str, Any]) -> None:
    ctx["pw_dir"] = ctx["tmp_path"] / "playwright"


@given("a CLI handler that raises BrokenPipeError on stdout write")
def given_broken_pipe_handler(monkeypatch: MonkeyPatch) -> None:
    def _boom(_args: Any) -> int:
        msg = "broken pipe"
        raise BrokenPipeError(msg)

    monkeypatch.setitem(cli.COMMAND_HANDLERS, "bug-report", _boom)


@given("a workspace containing a markdown file with a non-ASCII title")
def given_non_ascii_workspace(ctx: dict[str, Any]) -> None:
    ws = ctx["tmp_path"] / "ws"
    st = ctx["tmp_path"] / "st"
    ws.mkdir()
    st.mkdir()
    (ws / "caf\u00e9_notes.md").write_text(
        "# Caf\u00e9 Notes\n\nR\u00e9sum\u00e9.\n",
        encoding="utf-8",
    )
    ctx["ws_dir"] = str(ws)
    ctx["state_dir"] = str(st)


@when(parsers.parse('I run CLI "{cmd}"'))
def when_run_cli(cmd: str, ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    _run_cli(_format_cmd(cmd, ctx), ctx, monkeypatch)


@when("I invoke the JIT NotebookLM auth prompt")
def when_invoke_jit_auth(ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    err_buf = io.StringIO()
    monkeypatch.setattr("sys.stderr", err_buf)
    with (
        patch("sys.stdin.isatty", return_value=True),
        patch("builtins.input", side_effect=EOFError),
    ):
        ctx["prompt_result"] = cli._prompt_jit_notebooklm_auth(ctx["pw_dir"])  # noqa: SLF001
    ctx["stderr"] = err_buf.getvalue()


@when(parsers.parse('I call submit_github_issue with repo "{repo}"'))
def when_submit_invalid_repo(repo: str, ctx: dict[str, Any]) -> None:
    mock_run = MagicMock()
    with (
        patch("shutil.which", return_value="/usr/bin/gh"),
        patch("subprocess.run", mock_run),
    ):
        ok, msg = GitHubBugReporter().submit_github_issue("title", "body", repo=repo)
    ctx["submit_ok"] = ok
    ctx["submit_msg"] = msg
    ctx["subprocess_called"] = mock_run.called


@when("I call submit_github_issue with a mocked gh runner")
def when_submit_mocked_gh(ctx: dict[str, Any]) -> None:
    mock_proc = MagicMock(returncode=0, stdout="https://github.com/o/r/issues/1", stderr="")
    mock_run = MagicMock(return_value=mock_proc)
    with (
        patch("shutil.which", return_value="/usr/bin/gh"),
        patch("subprocess.run", mock_run),
    ):
        ok, _ = GitHubBugReporter().submit_github_issue(
            "title", "body", repo="markmaxey/notebookbridge"
        )
    ctx["submit_ok"] = ok
    ctx["subprocess_kwargs"] = mock_run.call_args.kwargs


@when("I build a GitHub issue URL with a long non-ASCII title")
def when_build_long_non_ascii_url(ctx: dict[str, Any]) -> None:
    reporter = GitHubBugReporter()
    ctx["max_url_chars"] = reporter.MAX_ISSUE_URL_CHARS
    ctx["issue_url"] = reporter.build_github_issue_url(
        title="\u00e9" * 400,
        body="hello world",
    )


@then(parsers.parse("the CLI exits with code {code:d}"))
def then_exit_code(code: int, ctx: dict[str, Any]) -> None:
    assert ctx["rc"] == code, f"expected rc={code}, got {ctx['rc']}, stderr={ctx['stderr']!r}"


@then(parsers.parse('stderr contains "{text}"'))
def then_stderr_contains(text: str, ctx: dict[str, Any]) -> None:
    assert text in ctx["stderr"], f"expected {text!r} in stderr {ctx['stderr']!r}"


@then("the prompt returns False")
def then_prompt_false(ctx: dict[str, Any]) -> None:
    assert ctx["prompt_result"] is False


@then("stdout is strictly ASCII JSON")
def then_stdout_ascii_json(ctx: dict[str, Any]) -> None:
    raw = ctx["stdout"]
    raw.encode("ascii")
    parsed = json.loads(raw)
    assert isinstance(parsed, list)


@then("submission returns failure mentioning invalid repository slug")
def then_submit_invalid_repo(ctx: dict[str, Any]) -> None:
    assert ctx["submit_ok"] is False
    assert "Invalid GitHub repository slug" in ctx["submit_msg"]


@then("gh subprocess is not invoked")
def then_subprocess_not_called(ctx: dict[str, Any]) -> None:
    assert ctx["subprocess_called"] is False


@then("subprocess is invoked with UTF-8 replace decoding")
def then_subprocess_utf8(ctx: dict[str, Any]) -> None:
    assert ctx["submit_ok"] is True
    kwargs = ctx["subprocess_kwargs"]
    assert kwargs.get("encoding") == "utf-8"
    assert kwargs.get("errors") == "replace"


@then("the URL length is at most MAX_ISSUE_URL_CHARS")
def then_url_len_bounded(ctx: dict[str, Any]) -> None:
    assert len(ctx["issue_url"]) <= ctx["max_url_chars"]


@then("the URL does not end with a truncated percent sequence")
def then_url_no_truncated_pct(ctx: dict[str, Any]) -> None:
    assert not re.search(r"%(?:[0-9A-Fa-f])?$", ctx["issue_url"]), ctx["issue_url"][-16:]
