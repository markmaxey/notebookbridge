"""BDD full CLI cp1252 sweep and static AST unescaped print audit."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

FEATURE_FILE = "../../features/core_domain/cli_cp1252_full_sweep.feature"

# Combining accent + CJK + emoji + Cyrillic + Greek + curly smart quotes
UNICODE_STRESS_STRING = (
    "cafe\u0301 \u4e2d\u6587 \U0001f680 "
    "\u041f\u0440\u0438\u0432\u0435\u0442 \u03a9 \u201cquoted\u201d"
)

_CLI_DIR = Path(__file__).resolve().parents[3] / "src" / "notebookbridge" / "cli"
_EXCEPTION_VAR_NAMES = frozenset({"exc", "err", "error"})


def _run_cli_cp1252(argv: list[str]) -> subprocess.CompletedProcess[str]:
    """Execute notebookbridge.cli in a subprocess with strict PYTHONIOENCODING=cp1252."""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "cp1252"
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "notebookbridge.cli", *argv],
        env=env,
        capture_output=True,
        text=True,
        encoding="cp1252",
        errors="strict",
        check=False,
        timeout=20,
    )


def _assert_ascii_safe_result(proc: subprocess.CompletedProcess[str]) -> None:
    """Assert zero UnicodeEncodeError and strictly ASCII-safe stdout/stderr."""
    combined = f"{proc.stdout}\n{proc.stderr}"
    assert "UnicodeEncodeError" not in combined, (
        f"UnicodeEncodeError detected (rc={proc.returncode}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    non_ascii = [ch for ch in combined if ord(ch) > 127]
    assert not non_ascii, (
        f"Non-ASCII characters emitted under cp1252 (rc={proc.returncode}): "
        f"{non_ascii[:10]!r}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "CLI health handles Unicode directories safely under cp1252")
def test_cli_health_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI setup saves and displays Unicode paths and profile names safely under cp1252",
)
def test_cli_setup_save_show_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI setup reports non-writable Unicode directories safely under cp1252")
def test_cli_setup_nonwritable_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI setup reports corrupt config.json at Unicode path safely under cp1252",
)
def test_cli_setup_corrupt_config_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI bug-report dry-run prints Unicode message and traceback safely under cp1252",
)
def test_cli_bug_report_dry_run_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI sync-state saves Unicode source ID safely under cp1252")
def test_cli_sync_state_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI recommend reports missing Unicode source file safely under cp1252")
def test_cli_recommend_missing_file_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI recommend handles Unicode topic safely under cp1252")
def test_cli_recommend_topic_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI library reconcile and delete handle Unicode inputs safely under cp1252",
)
def test_cli_library_reconcile_delete_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI merge reports missing Unicode sources safely under cp1252")
def test_cli_merge_missing_sources_unicode_cp1252() -> None:
    pass


@scenario(FEATURE_FILE, "CLI backup reports missing Unicode source file safely under cp1252")
def test_cli_backup_missing_source_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI watch adds, lists, and reports missing Unicode entries safely under cp1252",
)
def test_cli_watch_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI invalid subcommand exits cleanly without UnicodeEncodeError under cp1252",
)
def test_cli_invalid_subcommand_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Static AST audit ensures CLI exception prints use ASCII-safe escaping",
)
def test_static_ast_audit_cli_exception_prints() -> None:
    pass


@given("a temporary Unicode workspace directory")
def given_unicode_workspace(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / f"ws_{UNICODE_STRESS_STRING}"
    ws.mkdir(parents=True, exist_ok=True)
    context["ws_dir"] = ws
    context["tmp_path"] = tmp_path


@given("a regular file at a Unicode path used as a setup directory")
def given_nonwritable_unicode_path(tmp_path: Path, context: dict[str, Any]) -> None:
    blocker = tmp_path / f"notdir_{UNICODE_STRESS_STRING}"
    blocker.write_text("file not dir", encoding="utf-8")
    context["blocker_file"] = blocker
    context["config_path"] = tmp_path / f"cfg_{UNICODE_STRESS_STRING}.json"


@given("a corrupt config.json file at a Unicode path")
def given_corrupt_unicode_config(tmp_path: Path, context: dict[str, Any]) -> None:
    cfg = tmp_path / f"bad_cfg_{UNICODE_STRESS_STRING}.json"
    cfg.write_text("{corrupt json", encoding="utf-8")
    context["config_path"] = cfg


@given("a Unicode stress error message and traceback")
def given_unicode_bug_report_inputs(context: dict[str, Any]) -> None:
    context["error_msg"] = UNICODE_STRESS_STRING
    context["traceback_str"] = f"Traceback (simulated): {UNICODE_STRESS_STRING}"


@given("a state file path containing Unicode characters")
def given_unicode_state_file(tmp_path: Path, context: dict[str, Any]) -> None:
    context["state_file"] = tmp_path / f"state_{UNICODE_STRESS_STRING}.json"


@given("a missing source file path containing Unicode characters")
def given_missing_unicode_source_file(tmp_path: Path, context: dict[str, Any]) -> None:
    context["missing_file"] = tmp_path / f"missing_{UNICODE_STRESS_STRING}.md"


@given("a Unicode stress topic string")
def given_unicode_topic(context: dict[str, Any]) -> None:
    context["topic"] = UNICODE_STRESS_STRING


@given("two missing merge source paths containing Unicode characters")
def given_missing_merge_sources(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / f"merge_ws_{UNICODE_STRESS_STRING}"
    ws.mkdir(parents=True, exist_ok=True)
    context["ws_dir"] = ws
    context["merge_src_1"] = tmp_path / f"m1_{UNICODE_STRESS_STRING}"
    context["merge_src_2"] = tmp_path / f"m2_{UNICODE_STRESS_STRING}"


@given("a missing backup source file path containing Unicode characters")
def given_missing_backup_source(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / f"backup_ws_{UNICODE_STRESS_STRING}"
    ws.mkdir(parents=True, exist_ok=True)
    context["ws_dir"] = ws
    context["backup_src"] = tmp_path / f"b_{UNICODE_STRESS_STRING}.md"


@given("a watchlist file path containing Unicode characters")
def given_unicode_watchlist_file(tmp_path: Path, context: dict[str, Any]) -> None:
    context["watchlist_file"] = tmp_path / f"wl_{UNICODE_STRESS_STRING}.json"


@given("a Unicode stress string as an invalid subcommand")
def given_invalid_unicode_subcommand(context: dict[str, Any]) -> None:
    context["bad_cmd"] = UNICODE_STRESS_STRING


@given('the CLI source files under "src/notebookbridge/cli/"')
def given_cli_source_files(context: dict[str, Any]) -> None:
    context["cli_files"] = sorted(_CLI_DIR.glob("*.py"))


@when('I run the CLI "health" command in both text and JSON modes under cp1252')
def when_run_health_modes(context: dict[str, Any]) -> None:
    ws = str(context["ws_dir"])
    context["procs"] = [
        _run_cli_cp1252(
            ["health", "--workspace-dir", ws, "--state-dir", ws, "--downloads-dir", ws]
        ),
        _run_cli_cp1252(
            ["health", "--json", "--workspace-dir", ws, "--state-dir", ws, "--downloads-dir", ws]
        ),
    ]


@when('I run the CLI "setup" command with Unicode profile and directories under cp1252')
def when_run_setup_save_show(context: dict[str, Any]) -> None:
    ws = str(context["ws_dir"])
    cfg = str(context["tmp_path"] / f"cfg_{UNICODE_STRESS_STRING}.json")
    context["proc"] = _run_cli_cp1252(
        [
            "setup",
            "--config-path",
            cfg,
            "--profile-name",
            UNICODE_STRESS_STRING,
            "--workspace-dir",
            ws,
            "--state-dir",
            ws,
            "--downloads-dir",
            ws,
            "--show",
        ]
    )


@when('I run the CLI "setup" command pointing to the non-writable Unicode path under cp1252')
def when_run_setup_nonwritable(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        [
            "setup",
            "--config-path",
            str(context["config_path"]),
            "--workspace-dir",
            str(context["blocker_file"]),
        ]
    )


@when('I run the CLI "setup --show" command for the corrupt config under cp1252')
def when_run_setup_corrupt_config(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        ["setup", "--config-path", str(context["config_path"]), "--show"]
    )


@when('I run the CLI "bug-report" dry-run command under cp1252')
def when_run_bug_report_dry_run(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        [
            "bug-report",
            "--message",
            str(context["error_msg"]),
            "--traceback",
            str(context["traceback_str"]),
        ]
    )


@when('I run the CLI "sync-state" command with a Unicode source ID under cp1252')
def when_run_sync_state(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        [
            "sync-state",
            "--state-file",
            str(context["state_file"]),
            "--source-id",
            UNICODE_STRESS_STRING,
        ]
    )


@when('I run the CLI "recommend --source-file" command under cp1252')
def when_run_recommend_missing_file(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(["recommend", "--source-file", str(context["missing_file"])])


@when('I run the CLI "recommend --topic" command under cp1252')
def when_run_recommend_topic(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(["recommend", "--topic", str(context["topic"])])


@when('I run CLI "library reconcile" and "library delete" with Unicode source ID under cp1252')
def when_run_library_reconcile_and_delete(context: dict[str, Any]) -> None:
    ws = str(context["ws_dir"])
    context["procs"] = [
        _run_cli_cp1252(["library", "reconcile", "--workspace-dir", ws, "--state-dir", ws]),
        _run_cli_cp1252(
            [
                "library",
                "delete",
                "--source-id",
                UNICODE_STRESS_STRING,
                "--workspace-dir",
                ws,
                "--state-dir",
                ws,
            ]
        ),
    ]


@when('I run the CLI "merge --dry-run" command under cp1252')
def when_run_merge_missing(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        [
            "merge",
            "--source",
            str(context["merge_src_1"]),
            "--source",
            str(context["merge_src_2"]),
            "--dest",
            UNICODE_STRESS_STRING,
            "--workspace-dir",
            str(context["ws_dir"]),
            "--dry-run",
        ]
    )


@when('I run the CLI "backup" command with a Unicode notebook name under cp1252')
def when_run_backup_missing(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252(
        [
            "backup",
            "--notebook",
            UNICODE_STRESS_STRING,
            "--source-file",
            str(context["backup_src"]),
            "--backup-dir",
            str(context["ws_dir"]),
        ]
    )


@when('I run CLI "watch" add, list, and missing remove with Unicode inputs under cp1252')
def when_run_watch_unicode(context: dict[str, Any]) -> None:
    wl = str(context["watchlist_file"])
    context["watch_add"] = _run_cli_cp1252(
        [
            "watch",
            "--watchlist-file",
            wl,
            "--add",
            "https://example.com/feed",
            "--title",
            UNICODE_STRESS_STRING,
        ]
    )
    context["watch_list"] = _run_cli_cp1252(["watch", "--watchlist-file", wl, "--list"])
    context["watch_remove_missing"] = _run_cli_cp1252(
        ["watch", "--watchlist-file", wl, "--remove", UNICODE_STRESS_STRING]
    )


@when("I invoke the CLI with the invalid Unicode subcommand under cp1252")
def when_run_invalid_subcommand(context: dict[str, Any]) -> None:
    context["proc"] = _run_cli_cp1252([str(context["bad_cmd"])])


@when("I inspect all print calls via Python AST for unescaped exception interpolations")
def when_ast_audit_cli_prints(context: dict[str, Any]) -> None:
    offenders: list[str] = []
    for path in context["cli_files"]:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                continue
            for sub in ast.walk(node):
                if isinstance(sub, ast.FormattedValue):
                    # Check if an exception variable is interpolated without _ascii_safe(...)
                    val = sub.value
                    if isinstance(val, ast.Name) and val.id in _EXCEPTION_VAR_NAMES:
                        offenders.append(f"{path.name}:{node.lineno}: unescaped {{{val.id}}}")
                    elif any(
                        isinstance(inner, ast.Name) and inner.id in _EXCEPTION_VAR_NAMES
                        for inner in ast.walk(val)
                    ) and not (
                        isinstance(val, ast.Call)
                        and isinstance(val.func, ast.Name)
                        and val.func.id == "_ascii_safe"
                    ):
                        offenders.append(
                            f"{path.name}:{node.lineno}: unescaped exception expression"
                        )
    context["offenders"] = sorted(set(offenders))


@then("every subprocess exits with code 0")
def then_all_exit_zero(context: dict[str, Any]) -> None:
    for proc in context["procs"]:
        assert proc.returncode == 0, (
            f"Expected exit code 0, got {proc.returncode}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )


@then("every subprocess output contains no UnicodeEncodeError and is strictly ASCII-safe")
def then_all_ascii_safe(context: dict[str, Any]) -> None:
    for proc in context["procs"]:
        _assert_ascii_safe_result(proc)


@then("the subprocess exits with code 0")
def then_exit_zero(context: dict[str, Any]) -> None:
    proc = context["proc"]
    assert proc.returncode == 0, (
        f"Expected exit code 0, got {proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


@then("the subprocess exits with code 1")
def then_exit_one(context: dict[str, Any]) -> None:
    proc = context["proc"]
    assert proc.returncode == 1, (
        f"Expected exit code 1, got {proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


@then("the subprocess exits with code 2")
def then_exit_two(context: dict[str, Any]) -> None:
    proc = context["proc"]
    assert proc.returncode == 2, (
        f"Expected exit code 2, got {proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


@then("stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe")
def then_ascii_safe(context: dict[str, Any]) -> None:
    _assert_ascii_safe_result(context["proc"])


@then("stdout and stderr contain no UnicodeEncodeError")
def then_no_unicode_encode_error(context: dict[str, Any]) -> None:
    proc = context["proc"]
    combined = f"{proc.stdout}\n{proc.stderr}"
    assert "UnicodeEncodeError" not in combined, (
        f"UnicodeEncodeError detected:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


@then("the watch add and list subprocesses exit with code 0 and missing remove exits with code 1")
def then_watch_exit_codes(context: dict[str, Any]) -> None:
    assert context["watch_add"].returncode == 0, context["watch_add"].stderr
    assert context["watch_list"].returncode == 0, context["watch_list"].stderr
    assert context["watch_remove_missing"].returncode == 1, context["watch_remove_missing"].stderr
    context["procs"] = [
        context["watch_add"],
        context["watch_list"],
        context["watch_remove_missing"],
    ]


@then("zero print calls directly interpolate exception variables without _ascii_safe")
def then_zero_unescaped_exception_prints(context: dict[str, Any]) -> None:
    offenders: list[str] = context["offenders"]
    assert not offenders, (
        "Found unescaped exception print() calls in src/notebookbridge/cli/:\n"
        + "\n".join(offenders)
    )
