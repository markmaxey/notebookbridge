"""BDD step definitions for Cap 44.1 Windows MSI packaging and Authenticode signing."""

from __future__ import annotations

import re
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


@scenario(
    FEATURE_FILE,
    "Harvest _internal directory tree into WiX MSI components",
)
def test_harvest_internal_directory_tree() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Release workflow passes dist_dir and smoke-tests installed MSI executable",
)
def test_release_workflow_dist_dir_and_smoke_test() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Dual-binary PyInstaller spec ships windowless GUI launcher alongside CLI",
)
def test_dual_binary_spec_and_windowless_gui_launcher() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Release workflow smoke-checks zip, tar.gz, deb, and dmg artifacts across OSes",
)
def test_release_workflow_smoke_checks_all_artifacts() -> None:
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


WIX_NS = {"w": "http://schemas.microsoft.com/wix/2006/wi"}
WIX_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")


@given('a DesktopInstallerGenerator and a temp onedir bundle with nested "_internal" files')
def given_temp_onedir_bundle(ctx: dict[str, Any], tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist" / "notebookbridge"
    (dist_dir / "_internal" / "pkg-a" / "sub dir").mkdir(parents=True)
    (dist_dir / "_internal" / "empty_dir").mkdir(parents=True)
    (dist_dir / "notebookbridge.exe").write_bytes(b"exe")
    (dist_dir / "_internal" / "python311.dll").write_bytes(b"dll")
    (dist_dir / "_internal" / "pkg-a" / "mod.pyd").write_bytes(b"pyd")
    (dist_dir / "_internal" / "pkg-a" / "sub dir" / "data & cfg.json").write_text(
        "{}", encoding="utf-8"
    )
    ctx["generator"] = DesktopInstallerGenerator()
    ctx["dist_dir"] = dist_dir
    ctx["expected_internal_files"] = {
        r"_internal\python311.dll",
        r"_internal\pkg-a\mod.pyd",
        r"_internal\pkg-a\sub dir\data & cfg.json",
    }


@when('generating the WiX .wxs manifest with dist_dir for both "perUser" and "perMachine" scopes')
def when_generate_with_dist_dir(ctx: dict[str, Any]) -> None:
    gen: DesktopInstallerGenerator = ctx["generator"]
    dist_dir: Path = ctx["dist_dir"]
    ctx["wxs_per_user"] = gen.generate_wix_msi_spec(
        version="4.0.0",
        exec_name="notebookbridge.exe",
        install_scope="perUser",
        dist_dir=dist_dir,
    )
    ctx["wxs_per_user_2"] = gen.generate_wix_msi_spec(
        version="4.0.0",
        exec_name="notebookbridge.exe",
        install_scope="perUser",
        dist_dir=dist_dir,
    )
    ctx["wxs_per_machine"] = gen.generate_wix_msi_spec(
        version="4.0.0",
        exec_name="notebookbridge.exe",
        install_scope="perMachine",
        dist_dir=dist_dir,
    )


@then('every nested "_internal" file is emitted as a unique WiX File component with valid IDs')
def then_all_internal_files_harvested(ctx: dict[str, Any]) -> None:
    for scope_key in ("wxs_per_user", "wxs_per_machine"):
        root = ET.fromstring(ctx[scope_key])  # noqa: S314
        files = root.findall(".//w:File", WIX_NS)
        sources = {f.attrib["Source"] for f in files}
        assert ctx["expected_internal_files"].issubset(sources), (
            f"{scope_key}: missing {ctx['expected_internal_files'] - sources}"
        )

        # Verify every WiX Id across Directory, Component, File, RemoveFolder is unique & valid
        for tag in ("Directory", "Component", "File", "RemoveFolder"):
            ids = [el.attrib["Id"] for el in root.findall(f".//w:{tag}", WIX_NS)]
            assert len(ids) == len(set(ids)), f"{scope_key}: duplicate {tag} Id found"
            for id_val in ids:
                assert WIX_ID_RE.match(id_val), f"{scope_key}: invalid {tag} Id: {id_val}"
                assert len(id_val) <= 72, f"{scope_key}: {tag} Id exceeds 72 chars: {id_val}"

        # Verify one File per Component
        for cmp_el in root.findall(".//w:Component", WIX_NS):
            assert len(cmp_el.findall("w:File", WIX_NS)) <= 1


@then('"perUser" components use HKCU RegistryValue KeyPath and RemoveFolder per subdirectory')
def then_per_user_keypaths_and_remove_folder(ctx: dict[str, Any]) -> None:
    root = ET.fromstring(ctx["wxs_per_user"])  # noqa: S314
    internal_dir = root.find(".//w:Directory[@Id='InternalDir']", WIX_NS)
    assert internal_dir is not None
    sub_dir_ids = {d.attrib["Id"] for d in internal_dir.findall(".//w:Directory", WIX_NS)}
    assert len(sub_dir_ids) == 3  # pkg-a, pkg-a/sub dir, empty_dir

    remove_dir_ids = {r.attrib["Directory"] for r in root.findall(".//w:RemoveFolder", WIX_NS)}
    assert sub_dir_ids.issubset(remove_dir_ids)

    group = root.find(".//w:ComponentGroup[@Id='OnedirBundleComponents']", WIX_NS)
    assert group is not None
    # WiX v3 CNDL0062: child Components cannot declare Directory when ComponentGroup sets it.
    assert "Directory" not in group.attrib
    for cmp_el in group.findall("w:Component", WIX_NS):
        assert cmp_el.attrib.get("Directory")
        reg_keys = cmp_el.findall("w:RegistryValue[@Root='HKCU'][@KeyPath='yes']", WIX_NS)
        assert len(reg_keys) == 1
        assert not cmp_el.findall("w:File[@KeyPath='yes']", WIX_NS)


@then('"perMachine" components use File KeyPath="yes" without HKCU registry keys')
def then_per_machine_keypaths(ctx: dict[str, Any]) -> None:
    root = ET.fromstring(ctx["wxs_per_machine"])  # noqa: S314
    group = root.find(".//w:ComponentGroup[@Id='OnedirBundleComponents']", WIX_NS)
    assert group is not None
    assert not group.findall(".//w:RegistryValue[@Root='HKCU']", WIX_NS)
    file_cmps = [c for c in group.findall("w:Component", WIX_NS) if c.findall("w:File", WIX_NS)]
    assert len(file_cmps) == 3
    for cmp_el in file_cmps:
        file_el = cmp_el.find("w:File", WIX_NS)
        assert file_el is not None
        assert file_el.attrib.get("KeyPath") == "yes"


@then("repeated generation produces byte-identical WiX XML")
def then_deterministic_wix_xml(ctx: dict[str, Any]) -> None:
    assert ctx["wxs_per_user"] == ctx["wxs_per_user_2"]


@given('the release workflow ".github/workflows/release.yml" runs on "windows-latest"')
def given_release_workflow_generic(ctx: dict[str, Any]) -> None:
    raw = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    ctx["wf"] = yaml.safe_load(raw)


@when("inspecting the MSI generation and lifecycle verification steps")
def when_inspect_msi_gen_and_lifecycle(ctx: dict[str, Any]) -> None:
    steps = ctx["wf"]["jobs"]["build-executables"]["steps"]
    ctx["package_step"] = next(s for s in steps if "Package" in s.get("name", ""))
    ctx["lifecycle_step"] = next(s for s in steps if "MSI Lifecycle" in s.get("name", ""))


@then('the WiX generation step passes dist_dir pointing to "dist/notebookbridge"')
def then_package_step_passes_dist_dir(ctx: dict[str, Any]) -> None:
    run_text = ctx["package_step"]["run"]
    assert "dist_dir='dist/notebookbridge'" in run_text or (
        'dist_dir="dist/notebookbridge"' in run_text
    )


@then(
    'the MSI lifecycle step verifies "notebookbridge.exe" and "_internal" files exist after install'
)
def then_lifecycle_verifies_exe_and_internal(ctx: dict[str, Any]) -> None:
    run_text = ctx["lifecycle_step"]["run"]
    assert "notebookbridge.exe" in run_text
    assert "_internal" in run_text
    assert "Test-Path" in run_text


@then(
    'the MSI lifecycle step executes the installed binary with "--help" '
    "and checks exit code before uninstall"
)
def then_lifecycle_smoke_tests_exe(ctx: dict[str, Any]) -> None:
    run_text = ctx["lifecycle_step"]["run"]
    assert "--help" in run_text
    assert "ExitCode" in run_text
    assert run_text.index("--help") < run_text.index('"/x ')


@given('the PyInstaller spec "packaging/notebookbridge.spec" and GUI entrypoint')
def given_spec_and_gui_entrypoint(ctx: dict[str, Any]) -> None:
    ctx["spec_text"] = (REPO_ROOT / "packaging" / "notebookbridge.spec").read_text(encoding="utf-8")
    ctx["gui_entry"] = REPO_ROOT / "packaging" / "gui_entrypoint.py"
    ctx["wf"] = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))
    ctx["generator"] = DesktopInstallerGenerator()


@when("inspecting the executable and COLLECT definitions")
def when_inspect_dual_binary_spec(ctx: dict[str, Any]) -> None:
    ctx["wxs_default"] = ctx["generator"].generate_wix_msi_spec(
        version="4.0.0",
        install_scope="perUser",
        include_desktop_shortcut=True,
    )
    ctx["wxs_machine"] = ctx["generator"].generate_wix_msi_spec(
        version="4.0.0",
        install_scope="perMachine",
        include_desktop_shortcut=True,
    )


@then(
    'the spec defines "notebookbridge" with console=True and '
    '"notebookbridge-gui" with console=False in the same COLLECT'
)
def then_spec_has_both_exes(ctx: dict[str, Any]) -> None:
    spec_text: str = ctx["spec_text"]
    assert 'name="notebookbridge"' in spec_text
    assert "console=True" in spec_text
    assert 'name="notebookbridge-gui"' in spec_text
    assert "console=False" in spec_text
    assert "exe_gui" in spec_text
    collect_block = spec_text.split("COLLECT(", 1)[1]
    assert "exe," in collect_block
    assert "exe_gui," in collect_block
    assert ctx["gui_entry"].exists()
    entry_text = ctx["gui_entry"].read_text(encoding="utf-8")
    assert 'cli_main(["gui"' in entry_text


@then(
    'the default WiX MSI manifest targets "notebookbridge-gui.exe" for shortcuts '
    'while installing "notebookbridge.exe"'
)
def then_wix_targets_gui_and_ships_cli(ctx: dict[str, Any]) -> None:
    for scope_name, wxs in (
        ("perUser", ctx["wxs_default"]),
        ("perMachine", ctx["wxs_machine"]),
    ):
        root = ET.fromstring(wxs)  # noqa: S314
        group = root.find(".//w:ComponentGroup[@Id='OnedirBundleComponents']", WIX_NS)
        assert group is not None
        assert "Directory" not in group.attrib, f"{scope_name}: CNDL0062 violation"

        shortcuts = root.findall(".//w:Shortcut", WIX_NS)
        assert len(shortcuts) == 2
        for sc in shortcuts:
            assert sc.attrib["Target"] == "[INSTALLFOLDER]notebookbridge-gui.exe"

        file_sources = {f.attrib["Source"] for f in root.findall(".//w:File", WIX_NS)}
        assert "notebookbridge-gui.exe" in file_sources
        assert "notebookbridge.exe" in file_sources

        cli_cmp = root.find(".//w:Component[@Id='CliExecutable']", WIX_NS)
        assert cli_cmp is not None
        if scope_name == "perUser":
            assert cli_cmp.attrib["Guid"] != "*"
            assert cli_cmp.findall("w:RegistryValue[@Root='HKCU'][@KeyPath='yes']", WIX_NS)
            assert not cli_cmp.findall("w:File[@KeyPath='yes']", WIX_NS)
        else:
            assert cli_cmp.findall("w:File[@KeyPath='yes']", WIX_NS)
            assert not cli_cmp.findall("w:RegistryValue[@Root='HKCU']", WIX_NS)

        refs = {r.attrib["Id"] for r in root.findall(".//w:ComponentRef", WIX_NS)}
        assert "MainExecutable" in refs
        assert "CliExecutable" in refs


@then(
    "the Windows signing and MSI lifecycle steps cover both "
    '"notebookbridge.exe" and "notebookbridge-gui.exe"'
)
def then_windows_steps_cover_both_exes(ctx: dict[str, Any]) -> None:
    steps = ctx["wf"]["jobs"]["build-executables"]["steps"]
    package_step = next(s for s in steps if "Package" in s.get("name", ""))
    sign_step = next(s for s in steps if "Sign Windows" in s.get("name", ""))
    lifecycle_step = next(s for s in steps if "MSI Lifecycle" in s.get("name", ""))

    assert "exec_name='notebookbridge-gui.exe'" in package_step["run"]
    assert "cli_exec_name='notebookbridge.exe'" in package_step["run"]
    assert "notebookbridge.exe" in sign_step["run"]
    assert "notebookbridge-gui.exe" in sign_step["run"]
    assert "notebookbridge.exe" in lifecycle_step["run"]
    assert "notebookbridge-gui.exe" in lifecycle_step["run"]


@given('the release workflow ".github/workflows/release.yml"')
def given_release_workflow_root(ctx: dict[str, Any]) -> None:
    ctx["wf"] = yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))


@when("inspecting artifact smoke-check steps across Windows, Linux, and macOS jobs")
def when_inspect_all_smoke_steps(ctx: dict[str, Any]) -> None:
    jobs = ctx["wf"]["jobs"]
    ctx["build_steps"] = jobs["build-executables"]["steps"]
    ctx["macos_intel_steps"] = jobs["build-macos-executable"]["steps"]
    ctx["macos_arm64_steps"] = jobs["build-macos-arm64"]["steps"]


@then('Windows verifies the extracted ".zip" payload and runs bounded "--help" with cleanup')
def then_windows_zip_smoke_checked(ctx: dict[str, Any]) -> None:
    step = next(s for s in ctx["build_steps"] if "Windows ZIP" in s.get("name", ""))
    run_text = step["run"]
    assert "notebookbridge-windows-x86_64.zip" in run_text
    assert "Expand-Archive" in run_text
    assert "notebookbridge.exe" in run_text
    assert "notebookbridge-gui.exe" in run_text
    assert "_internal" in run_text
    assert "--help" in run_text
    assert "WaitForExit(30000)" in run_text
    assert "finally" in run_text


@then(
    'Linux verifies both the extracted ".tar.gz" and "dpkg-deb -x" ".deb" payloads '
    'with timeout "--help"'
)
def then_linux_tar_and_deb_smoke_checked(ctx: dict[str, Any]) -> None:
    step = next(s for s in ctx["build_steps"] if "Linux Tarball and DEB" in s.get("name", ""))
    run_text = step["run"]
    assert "notebookbridge-linux-x86_64.tar.gz" in run_text
    assert "tar -xzf" in run_text
    assert "notebookbridge-linux-x86_64.deb" in run_text
    assert "dpkg-deb -x" in run_text
    assert "/opt/notebookbridge/notebookbridge" in run_text
    assert "/opt/notebookbridge/notebookbridge-gui" in run_text
    assert "/opt/notebookbridge/_internal" in run_text
    assert "timeout 30" in run_text
    assert "--help" in run_text
    assert "trap " in run_text


@then(
    'both macOS Intel and arm64 jobs verify ".tar.gz" and mounted ".dmg" payloads '
    'with trap "hdiutil detach"'
)
def then_macos_intel_and_arm64_smoke_checked(ctx: dict[str, Any]) -> None:
    for label, steps in (
        ("macos-15-intel", ctx["macos_intel_steps"]),
        ("macos-latest arm64", ctx["macos_arm64_steps"]),
    ):
        step = next(
            (s for s in steps if "macOS Tarball and DMG" in s.get("name", "")),
            None,
        )
        assert step is not None, f"Missing macOS smoke step for {label}"
        run_text = step["run"]
        assert "tar -xzf" in run_text
        assert "hdiutil attach -nobrowse -readonly" in run_text
        assert "hdiutil detach" in run_text
        assert "trap " in run_text
        assert "notebookbridge-gui" in run_text
        assert "_internal" in run_text
        assert "--help" in run_text
        assert "timeout=30" in run_text
