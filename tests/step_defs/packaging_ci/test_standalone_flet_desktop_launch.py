"""BDD step definitions for standalone flet-desktop launch and PyInstaller packaging CI."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    NotebookPathLayout,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.gui import universal_app
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.import_export import SOURCE_TYPES

FEATURE_FILE = "../../features/packaging_ci/standalone_flet_desktop_launch.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Scenario state container."""
    return {}


# -------------------------------------------------------------------------
# Scenario 1: Launch standalone native desktop window
# -------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Launch standalone native desktop window when display is available and "
    "flet-desktop is installed",
)
def test_launch_standalone_native_desktop_window() -> None:
    """Launch standalone native desktop window when display is available."""


@given("flet-desktop is installed and a desktop display environment is active")
def flet_desktop_and_display_active(context: dict[str, Any]) -> None:
    context["flet_desktop_installed"] = True
    context["display_active"] = True


@when('the user invokes "notebookbridge gui" or "notebookbridge-gui" without "--web"')
def invoke_gui_without_web(context: dict[str, Any]) -> None:
    captured: dict[str, Any] = {}

    def fake_run(target: Any, *_args: Any, **kwargs: Any) -> None:
        captured["target"] = target
        captured["view"] = kwargs.get("view")
        captured["kwargs"] = kwargs

    with (
        patch.object(universal_app, "should_fallback_to_web_gui", return_value=False),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
    ):
        universal_app.run_universal_app(desktop=True, web=False)

    context["captured"] = captured

    # Also test desktop_smoke_timeout
    with (
        patch.object(universal_app, "should_fallback_to_web_gui", return_value=False),
        patch("importlib.util.find_spec", return_value=MagicMock()),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
        patch("threading.Timer") as mock_timer,
    ):
        universal_app.run_universal_app(desktop=True, web=False, desktop_smoke_timeout=0.1)
        main_callback = captured.get("target")
        dummy_page = MagicMock()
        if callable(main_callback):
            main_callback(dummy_page)
        context["timer_created"] = mock_timer.called
        context["timer_args"] = mock_timer.call_args


@then(
    "the launcher starts Flet in native desktop window mode using "
    "ft.AppView.FLET_APP without opening a web browser"
)
def verify_launcher_starts_flet_app(context: dict[str, Any]) -> None:
    captured = context["captured"]
    assert captured.get("view") == ft.AppView.FLET_APP
    assert context.get("timer_created") is True


# -------------------------------------------------------------------------
# Scenario 2: Bundle flet_desktop assets in PyInstaller
# -------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Bundle flet_desktop assets in PyInstaller and verify native window startup smoke "
    "on Windows and X11 Linux",
)
def test_bundle_flet_desktop_assets_in_pyinstaller() -> None:
    """Bundle flet_desktop assets in PyInstaller and verify startup smoke in CI."""


@given("pyproject.toml, packaging/notebookbridge.spec, and the CI package-smoke workflow")
def inspect_packaging_and_ci_files(context: dict[str, Any]) -> None:
    root = Path(__file__).resolve().parents[3]
    context["root"] = root
    context["pyproject"] = (root / "pyproject.toml").read_text(encoding="utf-8")
    context["spec"] = (root / "packaging" / "notebookbridge.spec").read_text(encoding="utf-8")
    context["ci"] = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


@when("PyInstaller builds the standalone executable and CI runs platform startup probes")
def check_pyinstaller_spec_and_ci(context: dict[str, Any]) -> None:
    spec_text = context["spec"]
    ci_text = context["ci"]
    pyproject_text = context["pyproject"]

    context["spec_has_flet_desktop_collect"] = (
        'collect_all("flet_desktop")' in spec_text
        and "binaries=flet_desktop_binaries" in spec_text
        and "flet_desktop_datas" in spec_text
    )
    context["ci_has_xvfb_smoke"] = (
        "xvfb-run -a ./dist/notebookbridge/notebookbridge gui --desktop-smoke-timeout 2.0"
        in ci_text
    )
    context["ci_has_win_smoke"] = (
        "./dist/notebookbridge/notebookbridge.exe gui --desktop-smoke-timeout 2.0" in ci_text
    )
    context["ci_has_macos_smoke"] = (
        "./dist/notebookbridge/notebookbridge gui --smoke-check" in ci_text
    )
    context["pyproject_has_flet_desktop"] = "flet-desktop>=" in pyproject_text


@then(
    "flet_desktop assets and binaries are bundled cleanly, Windows and xvfb-run Linux native "
    "startup smoke checks pass, and macOS bundle smoke passes"
)
def verify_spec_and_ci_results(context: dict[str, Any]) -> None:
    assert context["pyproject_has_flet_desktop"], "pyproject.toml missing flet-desktop dependency"
    assert context["spec_has_flet_desktop_collect"], (
        "packaging/notebookbridge.spec must call collect_all('flet_desktop') with "
        "binaries=flet_desktop_binaries"
    )
    assert context["ci_has_xvfb_smoke"], "CI package-smoke missing xvfb-run desktop smoke probe"
    assert context["ci_has_win_smoke"], "CI package-smoke missing Windows desktop smoke probe"
    assert context["ci_has_macos_smoke"], "macOS workflow missing smoke check"


# -------------------------------------------------------------------------
# Scenario 3: Sanitize notebooks/<slug>/ paths across Windows and POSIX
# -------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Sanitize notebooks/<slug>/ paths across Windows and POSIX",
)
def test_sanitize_notebook_slug_paths_across_windows_and_posix() -> None:
    """Sanitize notebooks/<slug>/ paths across Windows and POSIX."""


@given(
    "notebook names containing spaces, colons, slashes, trailing dots, "
    "or Windows reserved names such as CON or NUL"
)
def notebook_names_sample_inputs(context: dict[str, Any]) -> None:
    context["test_cases"] = [
        ("Distributed Systems: Notes", "distributed_systems_notes"),
        ("CON", "nb_con"),
        ("nul", "nb_nul"),
        ("my.notebook. ", "my.notebook"),
        ("../../escape", "escape"),
        ("", "default_notebook"),
    ]
    context["traversal_cases"] = [
        "../../escape",
        "../escape",
        "..",
        "escape/../../root",
    ]


@when(
    "sanitize_notebook_slug resolves per-notebook directory paths under notebooks/<notebook_slug>/"
)
def sanitize_and_resolve_paths(context: dict[str, Any], tmp_path: Path) -> None:
    results: list[tuple[str, str, Path | None, NotebookPathLayout | None]] = []
    for raw_name, _expected_slug in context["test_cases"]:
        slug = sanitize_notebook_slug(raw_name)
        resolved_dir: Path | None = None
        layout: NotebookPathLayout | None = None
        if raw_name not in context["traversal_cases"]:
            resolved_dir = resolve_notebook_dir(tmp_path, raw_name)
            layout = NotebookPathLayout.from_workspace(
                raw_name,
                workspace_dir=tmp_path,
                state_dir=tmp_path / "state",
                vault_root=tmp_path / "vault",
            )
        results.append((raw_name, slug, resolved_dir, layout))

    context["results"] = results
    context["tmp_path"] = tmp_path

    # Check default parameters (state_dir=None, vault_root=None)
    default_layout = NotebookPathLayout.from_workspace("CON", workspace_dir=tmp_path)
    context["default_layout"] = default_layout

    # Verify traversal raises ValidationError on resolve_notebook_dir and from_workspace
    traversal_errors: list[bool] = []
    for traversal_name in context["traversal_cases"]:
        with pytest.raises(ValidationError):
            resolve_notebook_dir(tmp_path, traversal_name)
        with pytest.raises(ValidationError):
            NotebookPathLayout.from_workspace(traversal_name, workspace_dir=tmp_path)
        traversal_errors.append(True)
    context["traversal_errors"] = traversal_errors


@then(
    "every generated path is valid, non-traversing, and consistent across "
    "Windows NTFS and POSIX filesystems"
)
def verify_generated_paths(context: dict[str, Any]) -> None:
    results = context["results"]
    tmp_path = context["tmp_path"]
    expected_dict = dict(context["test_cases"])

    for raw_name, slug, resolved_dir, layout in results:
        expected_slug = expected_dict[raw_name]
        assert slug == expected_slug

        if resolved_dir is not None and layout is not None:
            expected_dir = tmp_path.resolve() / "notebooks" / expected_slug
            assert resolved_dir == expected_dir
            assert resolved_dir.is_relative_to(tmp_path.resolve() / "notebooks")

            assert layout.notebook_slug == expected_slug
            assert layout.workspace_dir == tmp_path.resolve()
            assert layout.notebook_dir == expected_dir
            assert layout.state_file == (
                tmp_path.resolve() / "state" / "notebooks" / expected_slug / "state.json"
            )
            assert layout.vault_dir == (tmp_path.resolve() / "vault" / expected_slug)

    default_layout: NotebookPathLayout = context["default_layout"]
    assert default_layout.notebook_slug == "nb_con"
    assert default_layout.state_file == tmp_path.resolve() / "notebooks" / "nb_con" / "state.json"
    assert default_layout.vault_dir is None
    assert len(context["traversal_errors"]) == len(context["traversal_cases"])


# -------------------------------------------------------------------------
# Scenario 4: Fall back to web mode only on headless environments or explicit --web flag
# -------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Fall back to web mode only on headless environments or explicit --web flag",
)
def test_fallback_to_web_mode() -> None:
    """Fall back to web mode only on headless environments or explicit --web flag."""


@given('a headless Linux or WSL environment without a display or an explicit "--web" CLI flag')
def headless_or_explicit_web(context: dict[str, Any]) -> None:
    context["headless_tested"] = True


@when('the user invokes "notebookbridge gui"')
def invoke_gui_headless(context: dict[str, Any]) -> None:
    captured_runs: list[dict[str, Any]] = []

    def fake_run(_target: Any, *_args: Any, **kwargs: Any) -> None:
        captured_runs.append({"kwargs": kwargs})

    # Test 1: headless fallback
    with (
        patch.object(universal_app, "should_fallback_to_web_gui", return_value=True),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
        patch.object(universal_app.logger, "info") as mock_logger,
    ):
        universal_app.run_universal_app(desktop=True, web=False, open_browser=True)
        headless_log = any(
            "falling back to web browser GUI mode" in str(c) for c in mock_logger.call_args_list
        )

    # Test 2: explicit web=True
    with (
        patch.object(universal_app, "should_fallback_to_web_gui", return_value=False),
        patch("notebookbridge.gui.universal_app.ft_app.run", side_effect=fake_run),
        patch.object(universal_app.logger, "info"),
    ):
        universal_app.run_universal_app(desktop=True, web=True, open_browser=True)

    context["captured_runs"] = captured_runs
    context["headless_log"] = headless_log


@then("the launcher falls back cleanly to Flet web mode and logs the fallback reason")
def verify_web_fallback(context: dict[str, Any]) -> None:
    assert context["headless_log"], "Launcher did not log fallback reason when headless"
    runs = context["captured_runs"]
    assert len(runs) == 2
    for r in runs:
        assert r["kwargs"].get("view") == ft.AppView.WEB_BROWSER


@scenario(
    FEATURE_FILE,
    "Remove Audio Studio from GUI navigation while keeping media ingestion in Import, Process and Export",  # noqa: E501
)
def test_remove_audio_studio() -> None:
    """Remove Audio Studio from GUI navigation while keeping media ingestion in Import, Process and Export."""  # noqa: E501


@given("the desktop GUI navigation shell is initialized")
def gui_initialized(context: dict[str, Any], tmp_path: Any) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock(spec=ft.Page)
    page.title = ""
    app.main(page)
    context["app"] = app


@when("inspecting all sidebar destinations, menus, and PyInstaller hidden imports")
def inspect_destinations(context: dict[str, Any]) -> None:
    app = context["app"]

    # 1. Navigation Shell logic
    views = app.get_view_names()
    context["views"] = views


@then(
    "Audio Studio is absent from the GUI while YouTube and podcast media ingestion "
    "remains available in Import, Process and Export"
)
def verify_audio_studio_removed(context: dict[str, Any]) -> None:
    views = context["views"]

    # Audio Studio absent
    assert "Audio Studio" not in views

    # Import/Export is present and contains media
    app = context["app"]
    app.navigate_to_view(UseCaseDestination.UPDATE_NOTEBOOK.value)

    # Check media ingestion availability
    media_present = False

    if "YouTube & Podcasts" in SOURCE_TYPES:
        media_present = True

    assert media_present is True
