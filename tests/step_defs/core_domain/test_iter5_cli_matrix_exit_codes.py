"""BDD step definitions for Iteration 5 WS-5 CLI matrix and exit-code parity."""

from __future__ import annotations

import io
import json
import shlex
import sys
import urllib.parse
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge import cli
from notebookbridge.cli.bug_reporter import create_bug_report

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.monkeypatch import MonkeyPatch

FEATURE_FILE = "../../features/core_domain/iter5_cli_matrix_exit_codes.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Per-scenario mutable context."""
    return {}


class _StrictCp1252Buffer(io.TextIOWrapper):
    """Text stream enforcing strict cp1252 encoding like Windows default consoles."""

    def __init__(self) -> None:
        self._raw = io.BytesIO()
        super().__init__(self._raw, encoding="cp1252", errors="strict", write_through=True)

    def text(self) -> str:
        self.flush()
        return self._raw.getvalue().decode("cp1252")


def _run_cli(
    args: list[str],
    ctx: dict[str, Any],
    *,
    strict_cp1252: bool = False,
) -> None:
    out_buf: _StrictCp1252Buffer | io.StringIO
    err_buf: _StrictCp1252Buffer | io.StringIO
    if strict_cp1252:
        out_buf = _StrictCp1252Buffer()
        err_buf = _StrictCp1252Buffer()
    else:
        out_buf = io.StringIO()
        err_buf = io.StringIO()

    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out_buf, err_buf
    try:
        try:
            code = cli.main(args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    finally:
        sys.stdout, sys.stderr = old_out, old_err

    ctx["exit_code"] = code
    if isinstance(out_buf, _StrictCp1252Buffer) and isinstance(err_buf, _StrictCp1252Buffer):
        ctx["stdout"] = out_buf.text()
        ctx["stderr"] = err_buf.text()
    elif isinstance(out_buf, io.StringIO) and isinstance(err_buf, io.StringIO):
        ctx["stdout"] = out_buf.getvalue()
        ctx["stderr"] = err_buf.getvalue()


def _assert_ascii_no_traceback(text: str, stream_name: str) -> None:
    assert "Traceback (most recent call last):" not in text, (
        f"Unexpected raw traceback in {stream_name}:\n{text}"
    )
    try:
        text.encode("ascii")
    except UnicodeEncodeError as exc:
        pytest.fail(f"Non-ASCII character in {stream_name}: {exc}\nText: {text!r}")


@scenario(
    FEATURE_FILE,
    "Every subcommand help exits zero with ASCII-only stdout and no traceback",
)
def test_every_subcommand_help() -> None:
    """Every subcommand --help exits 0 with ASCII-only stdout and no traceback."""


@scenario(
    FEATURE_FILE,
    "Unknown commands, unknown flags, and missing required arguments exit non-zero cleanly",
)
def test_invalid_cli_syntax_exits_two() -> None:
    """Unknown commands, unknown flags, and missing required args exit 2 cleanly."""


@scenario(FEATURE_FILE, "Library without subcommand exits non-zero cleanly")
def test_library_without_subcommand() -> None:
    """Library without subcommand exits 1 cleanly."""


@scenario(FEATURE_FILE, "Health JSON output is valid standalone JSON")
def test_health_json_valid() -> None:
    """Health --json emits valid ASCII-only JSON."""


@scenario(FEATURE_FILE, "Library list JSON output is valid standalone JSON")
def test_library_list_json_valid() -> None:
    """Library list --json emits valid ASCII-only JSON."""


@scenario(FEATURE_FILE, "Recommend JSON output is valid standalone JSON")
def test_recommend_json_valid() -> None:
    """Recommend --json emits valid ASCII-only JSON."""


@scenario(FEATURE_FILE, "Consolidate dry-run does not mutate workspace filesystem")
def test_consolidate_dry_run_no_mutation() -> None:
    """Consolidate dry_run does not write files to workspace."""


@scenario(FEATURE_FILE, "Merge dry-run does not mutate workspace filesystem")
def test_merge_dry_run_no_mutation() -> None:
    """Merge --dry-run does not write files to workspace."""


@scenario(FEATURE_FILE, "Sync-state with corrupt JSON file exits 1 cleanly")
def test_sync_state_corrupt_json() -> None:
    """Sync-state with corrupt JSON file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Sync-state with directory path exits 1 cleanly")
def test_sync_state_directory_path() -> None:
    """Sync-state with directory path exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate with missing source file exits 1 cleanly")
def test_consolidate_missing_source_file() -> None:
    """Consolidate with missing source file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate with corrupt JSON source file exits 1 cleanly")
def test_consolidate_corrupt_source_file() -> None:
    """Consolidate with corrupt JSON source file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate with directory passed as source file exits 1 cleanly")
def test_consolidate_directory_source_file() -> None:
    """Consolidate with directory as source file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate with corrupt JSON bookmarks file exits 1 cleanly")
def test_consolidate_corrupt_bookmarks() -> None:
    """Consolidate with corrupt JSON bookmarks file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate replace-in-place without confirm exits 1 cleanly")
def test_consolidate_replace_without_confirm() -> None:
    """Consolidate --replace-in-place without --confirm exits 1 cleanly."""


@scenario(FEATURE_FILE, "Consolidate to-disk with corrupt config.json exits 1 cleanly")
def test_consolidate_to_disk_corrupt_config() -> None:
    """Consolidate --to-disk with corrupt config.json exits 1 cleanly."""


@scenario(FEATURE_FILE, "Recommend with missing arguments exits 1 cleanly")
def test_recommend_missing_args() -> None:
    """Recommend with no topic/source-file/seed-url exits 1 cleanly."""


@scenario(FEATURE_FILE, "Recommend with directory passed as source file exits 1 cleanly")
def test_recommend_directory_source_file() -> None:
    """Recommend with directory as source file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Merge with fewer than two sources exits 1 cleanly")
def test_merge_fewer_than_two_sources() -> None:
    """Merge with <2 sources exits 1 cleanly."""


@scenario(FEATURE_FILE, "Merge with non-existent source exits 1 cleanly")
def test_merge_missing_source() -> None:
    """Merge with non-existent source exits 1 cleanly."""


@scenario(FEATURE_FILE, "Backup with neither source-dir nor source-file exits 1 cleanly")
def test_backup_missing_inputs() -> None:
    """Backup without source-dir or source-file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Backup with file passed as source-dir exits 1 cleanly")
def test_backup_file_as_source_dir() -> None:
    """Backup with file as source-dir exits 1 cleanly."""


@scenario(FEATURE_FILE, "Backup with directory passed as source-file exits 1 cleanly")
def test_backup_dir_as_source_file() -> None:
    """Backup with dir as source-file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Watch with corrupt JSON watchlist file exits 1 cleanly")
def test_watch_corrupt_json() -> None:
    """Watch with corrupt JSON watchlist file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Watch with directory passed as watchlist file exits 1 cleanly")
def test_watch_dir_as_watchlist() -> None:
    """Watch with directory as watchlist file exits 1 cleanly."""


@scenario(FEATURE_FILE, "Setup show with corrupt config.json exits 1 cleanly")
def test_setup_show_corrupt_config() -> None:
    """Setup --show with corrupt config.json exits 1 cleanly."""


@scenario(FEATURE_FILE, "Setup with regular file passed as workspace-dir exits 1 cleanly")
def test_setup_file_as_workspace_dir() -> None:
    """Setup with file as workspace-dir exits 1 cleanly."""


@scenario(FEATURE_FILE, "Bug-report with directory passed as --out exits 1 cleanly")
def test_bug_report_dir_as_out() -> None:
    """Bug-report with directory as --out exits 1 cleanly."""


@scenario(FEATURE_FILE, "Bug-report with directory passed as --output-zip exits 1 cleanly")
def test_bug_report_dir_as_output_zip() -> None:
    """Bug-report with directory as --output-zip exits 1 cleanly."""


@scenario(FEATURE_FILE, "Extract-notebook with regular file passed as output-dir exits 1 cleanly")
def test_extract_notebook_file_as_output_dir() -> None:
    """Extract-notebook with file as output-dir exits 1 cleanly."""


@scenario(FEATURE_FILE, "Pull with unknown backend exits 1 cleanly")
def test_pull_unknown_backend() -> None:
    """Pull with unknown backend exits 1 cleanly."""


@scenario(FEATURE_FILE, "Library prune with unknown target backend exits 1 cleanly")
def test_library_prune_unknown_backend() -> None:
    """Library prune with unknown target backend exits 1 cleanly."""


@scenario(FEATURE_FILE, "Strict cp1252 stdout handles unicode paths across CLI commands")
def test_strict_cp1252_unicode_paths() -> None:
    """Strict cp1252 stdout handles unicode paths without UnicodeEncodeError."""


@scenario(
    FEATURE_FILE,
    "Bug-report CLI defaults cleanly on missing inputs and redacts secrets to --out",
)
def test_bug_report_defaults_and_redaction() -> None:
    """Bug-report defaults cleanly and redacts secrets in exported Markdown."""


@scenario(
    FEATURE_FILE,
    "create_bug_report does not leak a partial API key crossing the 50-char title slice",
)
def test_create_bug_report_no_partial_key_leak() -> None:
    """create_bug_report redacts secrets before slicing title at 50 chars."""


# --- Givens ---


@given(parsers.parse('a corrupt JSON file named "{name}"'))
def given_corrupt_json_file(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("{corrupt json", encoding="utf-8")


@given(parsers.parse('a directory named "{name}"'))
def given_directory(tmp_path: Path, name: str) -> None:
    (tmp_path / name).mkdir(parents=True, exist_ok=True)


@given(parsers.parse('a valid text file named "{name}"'))
def given_text_file(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("hello world\n", encoding="utf-8")


@given("a corrupt JSON config file set via NOTEBOOKBRIDGE_CONFIG_PATH")
def given_corrupt_config_env(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    cfg = tmp_path / "corrupt_config.json"
    cfg.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(cfg))


# --- Whens ---


@when(parsers.parse('I invoke the CLI with "{raw_args}"'))
def when_invoke_cli(raw_args: str, ctx: dict[str, Any]) -> None:
    _run_cli(shlex.split(raw_args), ctx)


@when("I run health CLI with --json in a temporary workspace")
def when_run_health_json(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "st"
    dl = tmp_path / "dl"
    _run_cli(
        [
            "health",
            "--json",
            "--workspace-dir",
            str(ws),
            "--state-dir",
            str(st),
            "--downloads-dir",
            str(dl),
            "--network-timeout",
            "0.05",
        ],
        ctx,
    )


@when("I run library list CLI with --json in a temporary workspace")
def when_run_library_list_json(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "st"
    ws.mkdir()
    st.mkdir()
    _run_cli(
        ["library", "list", "--json", "--workspace-dir", str(ws), "--state-dir", str(st)],
        ctx,
    )


@when('I run recommend CLI with --topic "quantum computing" and --json')
def when_run_recommend_json(ctx: dict[str, Any]) -> None:
    _run_cli(["recommend", "--topic", "quantum computing", "--json"], ctx)


@when("I run consolidate CLI with --ingestion-mode dry_run and --to-disk")
def when_run_consolidate_dry_run(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws_dry"
    ws.mkdir()
    src = tmp_path / "src.md"
    src.write_text("# Doc\n\nDry run content.\n", encoding="utf-8")
    ctx["target_ws"] = ws
    _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "dry_nb",
            "--source-file",
            str(src),
            "--to-disk",
            "--workspace-dir",
            str(ws),
            "--ingestion-mode",
            "dry_run",
        ],
        ctx,
    )


@when("I run merge CLI with --dry-run and --to-disk")
def when_run_merge_dry_run(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws_merge_dry"
    ws.mkdir()
    s1 = tmp_path / "s1.md"
    s2 = tmp_path / "s2.md"
    s1.write_text("# One\n\nAlpha content.\n", encoding="utf-8")
    s2.write_text("# Two\n\nBeta content.\n", encoding="utf-8")
    ctx["target_ws"] = ws
    _run_cli(
        [
            "merge",
            "--source",
            str(s1),
            "--source",
            str(s2),
            "--dest",
            "merged_dry",
            "--dry-run",
            "--to-disk",
            "--workspace-dir",
            str(ws),
        ],
        ctx,
    )


@when(parsers.parse('I run sync-state CLI with --state-file pointing to "{name}"'))
def when_run_sync_state(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["sync-state", "--state-file", str(tmp_path / name)], ctx)


@when(parsers.parse('I run consolidate CLI with --source-file pointing to missing "{name}"'))
def when_run_consolidate_missing_src(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["consolidate", "--source-file", str(tmp_path / name)], ctx)


@when(parsers.parse('I run consolidate CLI with --source-file pointing to "{name}"'))
def when_run_consolidate_src(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["consolidate", "--source-file", str(tmp_path / name)], ctx)


@when(parsers.parse('I run consolidate CLI with --bookmarks pointing to "{name}"'))
def when_run_consolidate_bookmarks(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["consolidate", "--bookmarks", str(tmp_path / name)], ctx)


@when("I run consolidate CLI with --to-disk and a valid source file")
def when_run_consolidate_to_disk(tmp_path: Path, ctx: dict[str, Any]) -> None:
    src = tmp_path / "valid.md"
    src.write_text("# Valid\n\nSome content.\n", encoding="utf-8")
    _run_cli(["consolidate", "--source-file", str(src), "--to-disk"], ctx)


@when(parsers.parse('I run recommend CLI with --source-file pointing to "{name}"'))
def when_run_recommend_src(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["recommend", "--source-file", str(tmp_path / name)], ctx)


@when("I run merge CLI with two missing sources")
def when_run_merge_missing(tmp_path: Path, ctx: dict[str, Any]) -> None:
    _run_cli(
        [
            "merge",
            "--source",
            str(tmp_path / "m1.md"),
            "--source",
            str(tmp_path / "m2.md"),
            "--dest",
            "dest_nb",
        ],
        ctx,
    )


@when(parsers.parse('I run backup CLI with --source-dir pointing to "{name}"'))
def when_run_backup_source_dir(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["backup", "--notebook", "nb1", "--source-dir", str(tmp_path / name)], ctx)


@when(parsers.parse('I run backup CLI with --source-file pointing to "{name}"'))
def when_run_backup_source_file(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["backup", "--notebook", "nb1", "--source-file", str(tmp_path / name)], ctx)


@when(parsers.parse('I run watch CLI with --watchlist-file pointing to "{name}" and --list'))
def when_run_watch_list(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["watch", "--watchlist-file", str(tmp_path / name), "--list"], ctx)


@when(parsers.parse('I run setup CLI with --show and --config-path pointing to "{name}"'))
def when_run_setup_show_cfg(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["setup", "--show", "--config-path", str(tmp_path / name)], ctx)


@when(parsers.parse('I run setup CLI with --workspace-dir pointing to "{name}"'))
def when_run_setup_ws_dir(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    cfg = tmp_path / "setup_cfg.json"
    _run_cli(
        ["setup", "--config-path", str(cfg), "--workspace-dir", str(tmp_path / name)],
        ctx,
    )


@when(parsers.parse('I run bug-report CLI with --out pointing to "{name}"'))
def when_run_bug_report_out(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["bug-report", "--error", "boom", "--out", str(tmp_path / name)], ctx)


@when(parsers.parse('I run bug-report CLI with --output-zip pointing to "{name}"'))
def when_run_bug_report_zip(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["bug-report", "--error", "boom", "--output-zip", str(tmp_path / name)], ctx)


@when(parsers.parse('I run extract-notebook CLI with --output-dir pointing to "{name}"'))
def when_run_extract_notebook_out(tmp_path: Path, name: str, ctx: dict[str, Any]) -> None:
    _run_cli(["extract-notebook", "--output-dir", str(tmp_path / name)], ctx)


@when("I run pull CLI with --target unknown_backend and --source src1")
def when_run_pull_unknown(tmp_path: Path, ctx: dict[str, Any]) -> None:
    _run_cli(
        [
            "pull",
            "--target",
            "unknown_backend",
            "--source",
            "src1",
            "--workspace-dir",
            str(tmp_path),
            "--state-dir",
            str(tmp_path),
        ],
        ctx,
    )


@when("I run library prune CLI with --target-type unknown_backend")
def when_run_library_prune_unknown(tmp_path: Path, ctx: dict[str, Any]) -> None:
    _run_cli(
        [
            "library",
            "prune",
            "--notebook",
            "nb1",
            "--source-id",
            "s1",
            "--target-type",
            "unknown_backend",
            "--workspace-dir",
            str(tmp_path),
            "--state-dir",
            str(tmp_path),
        ],
        ctx,
    )


@when("I run test-health, consolidate dry-run, extract-notebook, and watch under strict cp1252")
def when_run_cp1252_matrix(tmp_path: Path, ctx: dict[str, Any]) -> None:
    unicode_dir = tmp_path / "caf\u00e9_dir_\u4e2d"
    unicode_dir.mkdir(parents=True, exist_ok=True)
    wl_file = tmp_path / "wl_cp1252.json"
    runs: list[tuple[str, list[str]]] = [
        ("test-health", ["test-health", "--path", str(unicode_dir)]),
        (
            "consolidate-dry",
            [
                "consolidate",
                "--notebook-name",
                "caf\u00e9_\u4e2d",
                "--ingestion-mode",
                "dry_run",
            ],
        ),
        ("extract-notebook", ["extract-notebook", "--output-dir", str(unicode_dir)]),
        (
            "watch-add",
            [
                "watch",
                "--watchlist-file",
                str(wl_file),
                "--add",
                "https://example.com/caf\u00e9",
                "--title",
                "Caf\u00e9 \u2014 Notes \u4e2d",
            ],
        ),
    ]
    results: list[tuple[str, str, str]] = []
    errors: list[str] = []
    for label, cmd in runs:
        run_ctx: dict[str, Any] = {}
        try:
            _run_cli(cmd, run_ctx, strict_cp1252=True)
            results.append((label, run_ctx["stdout"], run_ctx["stderr"]))
        except UnicodeEncodeError as exc:
            errors.append(f"{label}: {exc}")
    ctx["cp1252_results"] = results
    ctx["cp1252_errors"] = errors


@when("I run bug-report CLI with empty args and then with secrets and --out")
def when_run_bug_report_defaults_and_redact(tmp_path: Path, ctx: dict[str, Any]) -> None:
    default_ctx: dict[str, Any] = {}
    _run_cli(["bug-report"], default_ctx)
    ctx["default_ctx"] = default_ctx

    out_file = tmp_path / "report.md"
    fake_key = "sk-AbCdEf1234567890XyZ"  # pragma: allowlist secret
    fake_cookie = "SID=secret_cookie_val_999"  # pragma: allowlist secret
    redact_ctx: dict[str, Any] = {}
    _run_cli(
        [
            "bug-report",
            "--error",
            f"Failed for alice@example.com with {fake_key}",
            "--traceback",
            f"Cookie: {fake_cookie}\nTraceback line",
            "--out",
            str(out_file),
        ],
        redact_ctx,
    )
    ctx["redact_ctx"] = redact_ctx
    ctx["report_text"] = out_file.read_text(encoding="utf-8") if out_file.is_file() else ""
    ctx["fake_key"] = fake_key
    ctx["fake_cookie"] = fake_cookie


@when("I call create_bug_report with an API key spanning past character 50 of error_message")
def when_create_bug_report_boundary_key(ctx: dict[str, Any]) -> None:
    prefix = "A" * 43 + " "
    fake_key = "sk-boundarySecret1234567890"  # pragma: allowlist secret
    _, url = create_bug_report(error_message=f"{prefix}{fake_key}", traceback_str="")
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    ctx["issue_url"] = url
    ctx["issue_title"] = qs.get("title", [""])[0]
    ctx["boundary_key_prefix"] = "sk-bou"


# --- Thens ---


@then(parsers.parse("the CLI exits with code {expected:d}"))
def then_exit_code(ctx: dict[str, Any], expected: int) -> None:
    assert ctx["exit_code"] == expected, (
        f"Expected exit code {expected}, got {ctx['exit_code']}.\n"
        f"stdout={ctx['stdout']!r}\nstderr={ctx['stderr']!r}"
    )


@then("the CLI exits with code 0 or 1")
def then_exit_code_zero_or_one(ctx: dict[str, Any]) -> None:
    assert ctx["exit_code"] in (0, 1), (
        f"Expected exit code 0 or 1, got {ctx['exit_code']}.\n"
        f"stdout={ctx['stdout']!r}\nstderr={ctx['stderr']!r}"
    )


@then("stdout is ASCII-only without traceback")
def then_stdout_ascii_no_tb(ctx: dict[str, Any]) -> None:
    _assert_ascii_no_traceback(ctx["stdout"], "stdout")


@then("stderr is ASCII-only without traceback")
def then_stderr_ascii_no_tb(ctx: dict[str, Any]) -> None:
    _assert_ascii_no_traceback(ctx["stderr"], "stderr")


@then("stdout is valid ASCII-only JSON")
def then_stdout_valid_json(ctx: dict[str, Any]) -> None:
    _assert_ascii_no_traceback(ctx["stdout"], "stdout")
    parsed = json.loads(ctx["stdout"])
    assert isinstance(parsed, dict | list)


@then("no files were created in the target workspace")
def then_no_files_created(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["target_ws"]
    assert list(ws.rglob("*")) == [], f"Dry-run mutated workspace: {list(ws.rglob('*'))}"


@then("none of those commands raised UnicodeEncodeError")
def then_no_unicode_encode_error(ctx: dict[str, Any]) -> None:
    assert ctx["cp1252_errors"] == [], f"UnicodeEncodeError(s): {ctx['cp1252_errors']}"


@then("all captured stdout streams are ASCII-only")
def then_all_cp1252_stdout_ascii(ctx: dict[str, Any]) -> None:
    for label, out, err in ctx["cp1252_results"]:
        _assert_ascii_no_traceback(out, f"{label}:stdout")
        _assert_ascii_no_traceback(err, f"{label}:stderr")


@then("the default bug-report exits 0 with ASCII-only stdout")
def then_default_bug_report_ok(ctx: dict[str, Any]) -> None:
    dctx = ctx["default_ctx"]
    assert dctx["exit_code"] == 0
    _assert_ascii_no_traceback(dctx["stdout"], "stdout")


@then("the exported bug-report file redacts API keys, cookies, and emails")
def then_exported_bug_report_redacts(ctx: dict[str, Any]) -> None:
    text = ctx["report_text"]
    assert ctx["redact_ctx"]["exit_code"] == 0
    assert text
    assert ctx["fake_key"] not in text
    assert "secret_cookie_val_999" not in text
    assert "alice@example.com" not in text


@then("the generated GitHub issue URL does not contain any raw key prefix")
def then_issue_url_no_partial_key(ctx: dict[str, Any]) -> None:
    assert ctx["boundary_key_prefix"] not in ctx["issue_title"], (
        f"Partial API key leaked in GitHub issue title: {ctx['issue_title']!r}"
    )
    assert ctx["boundary_key_prefix"] not in ctx["issue_url"], (
        f"Partial API key leaked in GitHub issue URL: {ctx['issue_url']!r}"
    )
