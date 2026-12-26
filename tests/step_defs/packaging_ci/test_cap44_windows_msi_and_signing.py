"""BDD step definitions for Cap 44.1 Windows MSI packaging and Authenticode signing."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.desktop_installer import DesktopInstallerGenerator

FEATURE_FILE = "../../features/packaging_ci/cap44_windows_msi_and_signing.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
RELEASE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Generate per-user WiX .wxs manifest with MajorUpgrade and shortcuts",
)
def test_generate_per_user_wix_manifest() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Enforce signtool verify /pa gate when signing secrets are configured",
)
def test_enforce_signtool_verify_gate() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Skip Authenticode signing gracefully when signing secrets are absent",
)
def test_skip_authenticode_signing_gracefully() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Verify .msi install, upgrade, and uninstall lifecycle in packaging CI",
)
def test_verify_msi_lifecycle_in_packaging_ci() -> None:
    pass


@given("a DesktopInstallerGenerator configured for a per-user Windows release")
def given_generator(ctx: dict[str, Any]) -> None:
    ctx["generator"] = DesktopInstallerGenerator()


@when('generating the WiX .wxs manifest for version "4.0.0"')
def when_generate_wix(ctx: dict[str, Any]) -> None:
    gen: DesktopInstallerGenerator = ctx["generator"]
    ctx["wxs"] = gen.generate_wix_msi_spec(
        version="4.0.0",
        install_scope="perUser",
        include_desktop_shortcut=True,
    )
    ctx["root"] = ET.fromstring(ctx["wxs"])  # noqa: S314


@then(
    'the manifest declares InstallScope "perUser" targeting LocalAppDataFolder '
    "without admin UAC elevation"
)
def then_per_user_install_scope(ctx: dict[str, Any]) -> None:
    wxs: str = ctx["wxs"]
    assert 'InstallScope="perUser"' in wxs
    assert 'Id="LocalAppDataFolder"' in wxs
    assert 'Id="ProgramFilesFolder"' not in wxs


@then("the manifest contains a MajorUpgrade element that rejects downgrades and uses UpgradeCode")
def then_major_upgrade_element(ctx: dict[str, Any]) -> None:
    wxs: str = ctx["wxs"]
    assert "<MajorUpgrade" in wxs
    assert "DowngradeErrorMessage=" in wxs
    assert "UpgradeCode=" in wxs


@then(
    "the manifest includes a Start Menu shortcut and an optional Desktop shortcut "
    'for "notebookbridge-gui.exe"'
)
def then_shortcuts_included(ctx: dict[str, Any]) -> None:
    wxs: str = ctx["wxs"]
    assert 'Directory="ProgramMenuFolder"' in wxs
    assert 'Directory="DesktopFolder"' in wxs
    assert "notebookbridge-gui.exe" in wxs
    wxs_no_desktop = ctx["generator"].generate_wix_msi_spec(
        version="4.0.0",
        install_scope="perUser",
        include_desktop_shortcut=False,
    )
    assert 'Directory="ProgramMenuFolder"' in wxs_no_desktop
    assert 'Id="ApplicationDesktopShortcut"' not in wxs_no_desktop


@given(
    'the release workflow ".github/workflows/release.yml" runs on "windows-latest" '
    "with signing secrets configured"
)
def given_release_workflow_with_signing(ctx: dict[str, Any]) -> None:
    raw = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    ctx["raw"] = raw
    ctx["wf"] = yaml.safe_load(raw)


@when('packaging signs the frozen executable and compiled ".msi" installer')
def when_inspect_windows_signing_step(ctx: dict[str, Any]) -> None:
    steps = ctx["wf"]["jobs"]["build-executables"]["steps"]
    ctx["steps"] = steps
    ctx["sign_step"] = next(s for s in steps if "Sign Windows" in s.get("name", ""))


@then('the workflow executes "signtool verify /pa" against both the signed ".exe" and ".msi"')
def then_signtool_verify_both(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "signtool" in run_text.lower()
    assert "verify /pa" in run_text
    assert ".exe" in run_text
    assert ".msi" in run_text


@then("the release job fails if Authenticode verification returns a non-zero exit code")
def then_verify_fails_on_nonzero(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "$LASTEXITCODE" in run_text or "exit 1" in run_text


@given(
    'the release workflow ".github/workflows/release.yml" runs on "windows-latest" '
    "without signing secrets"
)
def given_release_workflow_without_signing(ctx: dict[str, Any]) -> None:
    raw = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    ctx["wf"] = yaml.safe_load(raw)


@when("the Windows signing step executes")
def when_windows_signing_step(ctx: dict[str, Any]) -> None:
    steps = ctx["wf"]["jobs"]["build-executables"]["steps"]
    ctx["steps"] = steps
    ctx["sign_step"] = next(s for s in steps if "Sign Windows" in s.get("name", ""))


@then("it logs an explicit skip message without failing the build")
def then_explicit_skip_logged(ctx: dict[str, Any]) -> None:
    run_text = ctx["sign_step"]["run"]
    assert "skipping Windows signing" in run_text
    assert "exit 0" in run_text


@then('the unsigned ".msi" packaging step still runs on fork or unconfigured dispatch builds')
def then_unsigned_msi_step_exists(ctx: dict[str, Any]) -> None:
    package_steps = [
        s for s in ctx["steps"] if "Package" in s.get("name", "") or "MSI" in s.get("name", "")
    ]
    joined = "\n".join(s.get("run", "") for s in package_steps)
    assert ".wxs" in joined
    assert ".msi" in joined


@given(
    'the packaging CI lifecycle gate runs on "windows-latest" with built ".msi" artifacts '
    'for versions "4.0.0" and "4.1.0"'
)
def given_lifecycle_gate_workflow(ctx: dict[str, Any]) -> None:
    raw = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    ctx["wf"] = yaml.safe_load(raw)


@when(
    'executing silent per-user install of "4.0.0", in-place MajorUpgrade to "4.1.0", '
    'and uninstall via "msiexec"'
)
def when_inspect_lifecycle_steps(ctx: dict[str, Any]) -> None:
    steps = ctx["wf"]["jobs"]["build-executables"]["steps"]
    ctx["lifecycle_step"] = next(
        (
            s
            for s in steps
            if "MSI Lifecycle" in s.get("name", "") or "lifecycle" in s.get("name", "").lower()
        ),
        None,
    )


@then('the "4.0.0" binary installs under the user profile directory without elevation')
def then_installs_under_user_profile(ctx: dict[str, Any]) -> None:
    step = ctx["lifecycle_step"]
    assert step is not None, "Expected Windows MSI lifecycle verification step in release.yml"
    run_text = step["run"]
    assert "msiexec" in run_text
    assert "/i" in run_text
    assert "/qn" in run_text or "/passive" in run_text


@then('the "4.1.0" upgrade replaces the previous version cleanly with zero duplicate entries')
def then_upgrade_replaces_cleanly(ctx: dict[str, Any]) -> None:
    run_text = ctx["lifecycle_step"]["run"]
    assert "MajorUpgrade" in run_text or "upgrade" in run_text.lower()


@then("uninstall removes the application binary and registered shortcuts cleanly")
def then_uninstall_cleans_up(ctx: dict[str, Any]) -> None:
    run_text = ctx["lifecycle_step"]["run"]
    assert "/x" in run_text
