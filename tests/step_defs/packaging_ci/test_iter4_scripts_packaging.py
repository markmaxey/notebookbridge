"""BDD step definitions for Iteration 4 scripts/ and packaging/ bug fixes."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when
from scripts import ci_probe_verify, fetch_external_corpus, setup_test_config, sync_version

if TYPE_CHECKING:
    import subprocess

FEATURE_FILE = "../../features/packaging_ci/iter4_scripts_packaging.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@scenario(
    FEATURE_FILE,
    "sync_version CLI emits strictly ASCII stdout when synchronized",
)
def test_sync_version_ascii_stdout() -> None:
    """Verify sync_version emits ASCII-only stdout for Windows cp1252 parity."""


@scenario(
    FEATURE_FILE,
    "RPM specfile %files matches pyproject.toml scripts and packages",
)
def test_rpm_spec_matches_pyproject() -> None:
    """Verify packaging/notebookbridge-rpm.spec has no retired notebooklm entries."""


@scenario(
    FEATURE_FILE,
    "fetch_external_corpus rejects NaN and infinite timeout values",
)
def test_fetch_external_corpus_rejects_nonfinite_timeout() -> None:
    """Verify fetch_external_corpus rejects NaN and infinite --timeout values."""


@scenario(
    FEATURE_FILE,
    "ci_probe_verify creates missing parent directories for --output",
)
def test_ci_probe_verify_creates_parent_dirs() -> None:
    """Verify ci_probe_verify creates missing parent directories for --output."""


@scenario(
    FEATURE_FILE,
    "setup_test_config passes a finite timeout to git check-ignore",
)
def test_setup_test_config_git_timeout() -> None:
    """Verify setup_test_config bounds git check-ignore with a finite timeout."""


# --- Scenario 1: sync_version ASCII stdout ---


@given("a mocked synchronized repository for sync_version")
def given_mocked_sync_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync_version, "get_canonical_version", lambda: "3.11.0")
    monkeypatch.setattr(sync_version, "audit_or_sync_versions", lambda *_a, **_kw: [])
    monkeypatch.setattr(sys, "argv", ["sync_version.py"])


@when("sync_version main runs without errors")
def when_sync_version_runs(
    context: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    context["exit_code"] = sync_version.main()
    captured = capsys.readouterr()
    context["stdout"] = captured.out


@then("sync_version exits with code 0 and emits strictly ASCII stdout")
def then_sync_version_ascii(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 0
    stdout = context["stdout"]
    assert stdout.isascii(), f"Non-ASCII stdout breaks Windows cp1252: {stdout!r}"
    # Also confirm strict cp1252 encoding does not raise UnicodeEncodeError
    stdout.encode("cp1252")


# --- Scenario 2: RPM specfile %files ---


@given("the RPM specfile at packaging/notebookbridge-rpm.spec")
def given_rpm_spec(context: dict[str, Any]) -> None:
    context["spec_text"] = Path("packaging/notebookbridge-rpm.spec").read_text(encoding="utf-8")


@when("the %files section is inspected against pyproject.toml")
def when_inspect_files_section(context: dict[str, Any]) -> None:
    text = context["spec_text"]
    match = re.search(r"%files\s*(.*?)\s*%changelog", text, flags=re.DOTALL)
    assert match is not None, "Could not locate %files section in RPM spec"
    context["files_section"] = match.group(1)


@then("it lists notebookbridge and notebookbridge-gui without retired notebooklm entries")
def then_rpm_files_match(context: dict[str, Any]) -> None:
    section = context["files_section"]
    assert "/usr/bin/notebookbridge\n" in section or section.strip().endswith(
        "/usr/bin/notebookbridge"
    )
    assert "/usr/bin/notebookbridge-gui" in section
    assert "%{python3_sitelib}/notebookbridge/" in section
    assert "notebooklm" not in section, f"Retired notebooklm entry remains in %files:\n{section}"


# --- Scenario 3: fetch_external_corpus non-finite timeout ---


@given("the fetch_external_corpus CLI parser")
def given_fetch_corpus_cli(context: dict[str, Any]) -> None:
    context["results"] = []


@when('invoked with timeout values "nan" and "inf"')
def when_fetch_corpus_bad_timeouts(
    context: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    for raw in ("nan", "inf"):
        code = fetch_external_corpus.main(["--timeout", raw, "--dry-run"])
        captured = capsys.readouterr()
        context["results"].append((raw, code, captured.err))


@then("each invocation exits with code 1 and reports a timeout error")
def then_fetch_corpus_rejects_timeouts(context: dict[str, Any]) -> None:
    for raw, code, err in context["results"]:
        assert code == 1, f"Expected exit code 1 for --timeout {raw}, got {code}"
        assert "--timeout" in err, f"Expected --timeout error for {raw}, got: {err!r}"


# --- Scenario 4: ci_probe_verify nested --output ---


@given("a non-existent nested output path in a temporary directory")
def given_nested_output_path(context: dict[str, Any], tmp_path: Path) -> None:
    context["output_path"] = tmp_path / "nested" / "dir" / "ci_probe_report.json"
    assert not context["output_path"].parent.exists()


@when("ci_probe_verify main runs with that --output path")
def when_ci_probe_runs(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    output_path: Path = context["output_path"]
    monkeypatch.setattr(sys, "argv", ["ci_probe_verify.py", "--output", str(output_path)])
    with pytest.raises(SystemExit) as exc_info:
        ci_probe_verify.main()
    context["exit_code"] = exc_info.value.code


@then("it exits with code 0 and writes a valid JSON report")
def then_ci_probe_writes_json(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 0
    output_path: Path = context["output_path"]
    assert output_path.is_file()
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["status"] == "PASS"


# --- Scenario 5: setup_test_config subprocess timeout ---


@given("a spy on subprocess.run for setup_test_config")
def given_subprocess_spy(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append({"args": args, "kwargs": kwargs})
        return MagicMock(returncode=0)

    context["calls"] = calls
    monkeypatch.setattr(setup_test_config.subprocess, "run", fake_run)


@when("verify_git_ignored checks a candidate path")
def when_verify_git_ignored(context: dict[str, Any]) -> None:
    context["ignored"] = setup_test_config.verify_git_ignored(".env.test")


@then("subprocess.run is called with a positive finite timeout")
def then_subprocess_has_timeout(context: dict[str, Any]) -> None:
    assert context["ignored"] is True
    assert len(context["calls"]) == 1
    timeout = context["calls"][0]["kwargs"].get("timeout")
    assert isinstance(timeout, int | float)
    assert timeout > 0
