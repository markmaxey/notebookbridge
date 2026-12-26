"""BDD step definitions for Cap 44.3 macOS notarization, runner parity & Windows teardown."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from tests.e2e.gui.conftest import _terminate_subprocess

FEATURE_FILE = "../../features/packaging_ci/cap44_macos_notary_and_runner_parity.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
NIGHTLY_WF = REPO_ROOT / ".github" / "workflows" / "ci_macos_nightly.yml"
RELEASE_WF = REPO_ROOT / ".github" / "workflows" / "release.yml"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Promote macos-15-intel as primary runner and isolate arm64 macos-latest best-effort job",
)
def test_promote_intel_and_isolate_arm64() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Skip macOS notarytool submission gracefully when Apple credentials are absent",
)
def test_skip_notarytool_when_absent() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Run notarytool submit and stapler staple strictly when release credentials exist",
)
def test_run_notarytool_and_stapler_strictly() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Enforce concurrency group and artifact verification invariants across macOS workflows",
)
def test_enforce_concurrency_and_artifact_invariants() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Terminate Windows E2E subprocess tree via taskkill during teardown",
)
def test_terminate_windows_subprocess_tree_taskkill() -> None:
    pass


@given(
    'the workflow files ".github/workflows/ci_macos_nightly.yml" '
    'and ".github/workflows/release.yml"'
)
def given_macos_workflows(ctx: dict[str, Any]) -> None:
    ctx["nightly"] = yaml.safe_load(NIGHTLY_WF.read_text(encoding="utf-8"))
    ctx["release"] = yaml.safe_load(RELEASE_WF.read_text(encoding="utf-8"))


@when("inspecting their macOS runner matrix and job gating")
def when_inspect_runner_matrix(ctx: dict[str, Any]) -> None:
    ctx["plan_script"] = ctx["nightly"]["jobs"]["plan-matrix"]["steps"][0]["run"]
    ctx["release_macos"] = ctx["release"]["jobs"]["build-macos-executable"]
    ctx["release_arm64"] = ctx["release"]["jobs"]["build-macos-arm64"]


@then('"macos-15-intel" is configured as the primary macOS runner for nightly and release builds')
def then_intel_primary(ctx: dict[str, Any]) -> None:
    assert "macos-15-intel" in ctx["plan_script"]
    release_os = [item["os"] for item in ctx["release_macos"]["strategy"]["matrix"]["include"]]
    assert release_os == ["macos-15-intel"]


@then('"macos-latest" arm64 is isolated as an optional or scheduled best-effort job')
def then_arm64_isolated(ctx: dict[str, Any]) -> None:
    nightly_arm64 = ctx["nightly"]["jobs"]["macos-arm64-best-effort"]
    assert nightly_arm64["runs-on"] == "macos-latest"
    assert nightly_arm64.get("continue-on-error") is True
    assert ctx["release_arm64"]["runs-on"] == "macos-latest"
    assert ctx["release_arm64"].get("continue-on-error") is True


@then(
    "an arm64 runner-acquisition cancellation cannot mark the overall "
    '"release.yml" workflow conclusion as failure'
)
def then_arm64_gated_off_tag_release(ctx: dict[str, Any]) -> None:
    cond = ctx["release_arm64"].get("if", "")
    assert "workflow_dispatch" in cond
    assert "include_macos_arm64" in cond


@given(
    'the release workflow ".github/workflows/release.yml" runs without '
    "APPLE_DEVELOPER_ID or notarytool credentials"
)
def given_release_without_apple_creds(ctx: dict[str, Any]) -> None:
    ctx["release"] = yaml.safe_load(RELEASE_WF.read_text(encoding="utf-8"))


@when("the macOS signing and notarization steps execute")
def when_inspect_macos_signing(ctx: dict[str, Any]) -> None:
    steps = ctx["release"]["jobs"]["build-macos-executable"]["steps"]
    ctx["sign_step"] = next(s for s in steps if "Sign & Notarize macOS" in s.get("name", ""))
    ctx["steps"] = steps


@then('the workflow logs an explicit skip notice for both codesign and "xcrun notarytool submit"')
def then_skip_notice_for_codesign_and_notary(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "skipping macOS signing" in run_text
    assert "notarytool" in run_text
    assert "skipping" in run_text.lower()


@then("the job proceeds to archive packaging without failing on unsigned forks or PRs")
def then_archive_packaging_follows(ctx: dict[str, Any]) -> None:
    names = [s.get("name", "") for s in ctx["steps"]]
    assert any("Archive & DMG" in n for n in names)


@given(
    'the release workflow ".github/workflows/release.yml" runs with '
    "APPLE_DEVELOPER_ID and notarytool secrets configured"
)
def given_release_with_apple_creds(ctx: dict[str, Any]) -> None:
    ctx["release"] = yaml.safe_load(RELEASE_WF.read_text(encoding="utf-8"))


@when("the macOS release packaging step completes")
def when_macos_packaging_completes(ctx: dict[str, Any]) -> None:
    steps = ctx["release"]["jobs"]["build-macos-executable"]["steps"]
    ctx["sign_step"] = next(s for s in steps if "Sign & Notarize macOS" in s.get("name", ""))


@then('it executes "xcrun notarytool submit --wait" against the signed macOS artifact')
def then_notarytool_submit_wait(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "xcrun notarytool submit" in run_text
    assert "--wait" in run_text


@then(
    'it executes "xcrun stapler staple" and verifies the stapled ticket '
    "strictly without swallowing errors"
)
def then_stapler_staple_strict(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "xcrun stapler staple" in run_text
    assert "|| true" not in run_text


@when("validating workflow YAML parity invariants")
def when_validate_parity_invariants(ctx: dict[str, Any]) -> None:
    ctx["nightly_concurrency"] = ctx["nightly"].get("concurrency", {})
    ctx["release_jobs"] = ctx["release"]["jobs"]


@then('"ci_macos_nightly.yml" defines a concurrency group with cancel-in-progress enabled')
def then_concurrency_enabled(ctx: dict[str, Any]) -> None:
    conc = ctx["nightly_concurrency"]
    assert conc.get("group")
    assert conc.get("cancel-in-progress") is True


@then(
    "release artifact uploads preserve expected Linux, Windows, and macOS asset naming conventions"
)
def then_artifact_naming_preserved() -> None:
    raw = RELEASE_WF.read_text(encoding="utf-8")
    assert "notebookbridge-linux-x86_64" in raw
    assert "notebookbridge-windows-x86_64" in raw
    assert "notebookbridge-macos-x86_64" in raw
    assert "notebookbridge-macos-arm64" in raw


@then("both workflows maintain fail-fast false and startup smoke-probe verification steps")
def then_fail_fast_and_smoke(ctx: dict[str, Any]) -> None:
    assert ctx["nightly"]["jobs"]["macos-nightly"]["strategy"]["fail-fast"] is False
    assert ctx["release_jobs"]["build-executables"]["strategy"]["fail-fast"] is False
    nightly_raw = NIGHTLY_WF.read_text(encoding="utf-8")
    assert "--smoke-check" in nightly_raw


@given(
    'a Windows Playwright E2E session launches a wrapped "uv" subprocess via '
    '"_terminate_subprocess" in "tests/e2e/gui/conftest.py"'
)
def given_windows_subprocess(ctx: dict[str, Any]) -> None:
    proc = MagicMock(spec=subprocess.Popen)
    proc.pid = 42424
    proc.poll.return_value = None
    proc.wait.return_value = 0
    ctx["proc"] = proc
    ctx["calls"] = []


@when('teardown runs on Windows where "os.killpg" is unavailable')
def when_teardown_runs_on_windows(ctx: dict[str, Any]) -> None:
    def fake_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        ctx["calls"].append((cmd, kwargs))
        return MagicMock(returncode=0)

    _terminate_subprocess(ctx["proc"], is_windows=True, subprocess_run=fake_run)


@then('it invokes "taskkill /T /F /PID <pid>" to terminate the process tree')
def then_taskkill_invoked(ctx: dict[str, Any]) -> None:
    assert ctx["calls"]
    cmd, _kwargs = ctx["calls"][0]
    assert cmd == ["taskkill", "/T", "/F", "/PID", "42424"]


@then('no orphaned "notebookbridge.exe" or "msedge.exe" child processes remain after teardown')
def then_process_waited(ctx: dict[str, Any]) -> None:
    ctx["proc"].wait.assert_called_once()
