"""BDD step definitions for Feature 39.1: Fast --onedir Installers & Lazy Imports."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.help_linker import HelpLinker, HelpTopic

FEATURE_FILE = "../../features/packaging_ci/fast_installer_and_system_browser_auth.feature"


# Task 3 binds Scenario 1; Task 2 binds Scenario 2 (merged by coordinator).
@scenario(
    FEATURE_FILE,
    "Launch standalone desktop installer package via lazy imports without single-file extraction",
)
def test_launch_standalone_desktop_installer_package() -> None:
    """Launch standalone desktop installer package via lazy imports."""


@given(
    "a built --onedir NotebookBridge bundle with bundled docs and deferred heavy imports",
    target_fixture="context",
)
def given_onedir_bundle_and_spec(tmp_path: Path, monkeypatch: Any) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[3]
    spec_text = (root / "packaging" / "notebookbridge.spec").read_text(encoding="utf-8")
    ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    release_text = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

    # Verify --onedir spec structure
    assert "exclude_binaries=True" in spec_text
    assert "COLLECT(" in spec_text
    assert 'name="notebookbridge"' in spec_text
    assert "console=True" in spec_text
    assert '"docs"' in spec_text
    for expected_import in (
        "notebookbridge.gui.views.add_sync_wizard",
        "notebookbridge.services.browser_runtime",
        "notebookbridge.services.media_discovery",
        "notebookbridge.services.transcription_waterfall",
        "notebookbridge.utils.cloud_placeholders",
    ):
        assert expected_import in spec_text, f"Missing hiddenimport: {expected_import}"

    # Verify CI and Release workflows use --onedir paths and optional signing hooks
    assert "./dist/notebookbridge/notebookbridge" in ci_text
    assert "notebookbridge.exe" in ci_text
    assert "WINDOWS_SIGNING_CERT_B64" in release_text
    assert "APPLE_DEVELOPER_ID" in release_text

    # Prepare clean working directory and simulated --onedir bundle docs directory
    clean_cwd = tmp_path / "clean_cwd"
    clean_cwd.mkdir(parents=True, exist_ok=True)
    bundle_dir = tmp_path / "dist" / "notebookbridge"
    docs_dir = bundle_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "USER_GUIDE.md").write_text(
        "# User Guide\n\n## Gated Auth\n\nSign in via browser.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)

    return {
        "root": root,
        "clean_cwd": clean_cwd,
        "bundle_dir": bundle_dir,
        "docs_dir": docs_dir,
    }


@when(
    'the user invokes "notebookbridge --help" and "notebookbridge gui --smoke-check" '
    "from a clean directory"
)
def when_invoke_cli_help_and_smoke(context: dict[str, Any]) -> None:
    clean_cwd: Path = context["clean_cwd"]

    t0 = time.perf_counter()
    help_proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "notebookbridge.cli", "--help"],
        cwd=str(clean_cwd),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    help_elapsed = time.perf_counter() - t0

    t1 = time.perf_counter()
    smoke_proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "notebookbridge.cli", "gui", "--smoke-check"],
        cwd=str(clean_cwd),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    smoke_elapsed = time.perf_counter() - t1

    context["help_proc"] = help_proc
    context["help_elapsed"] = help_elapsed
    context["smoke_proc"] = smoke_proc
    context["smoke_elapsed"] = smoke_elapsed


@then("the CLI help exits in under 1.5 seconds and GUI smoke exits in under 3.0 seconds")
def then_verify_cli_startup_budgets(context: dict[str, Any]) -> None:
    help_proc: subprocess.CompletedProcess[str] = context["help_proc"]
    smoke_proc: subprocess.CompletedProcess[str] = context["smoke_proc"]

    assert help_proc.returncode == 0, help_proc.stderr
    assert smoke_proc.returncode == 0, smoke_proc.stderr
    assert "GUI smoke check passed" in smoke_proc.stdout
    assert context["help_elapsed"] < 1.5, f"--help took {context['help_elapsed']:.2f}s"
    assert context["smoke_elapsed"] < 3.0, f"gui --smoke-check took {context['smoke_elapsed']:.2f}s"


@then(
    "HelpLinker resolves local documentation inside the bundled docs directory "
    "without _MEI single-file extraction"
)
def then_verify_help_linker_bundled_docs(context: dict[str, Any]) -> None:
    linker = HelpLinker()
    assert linker.docs_dir == context["docs_dir"]
    assert "_MEI" not in str(linker.docs_dir)
    url = linker.get_documentation_url(HelpTopic.SETUP_GATED_AUTH)
    assert url.startswith("file://")
    assert "USER_GUIDE.md#gated-auth" in url
