"""Step definitions for Feature 28.3 Cross-Platform Linux Parity Suite."""

from __future__ import annotations

import importlib
import json
import os
import platform
import re
import sys
import types
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.check_case_collisions import find_case_collisions

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.desktop_installer import DesktopInstallerGenerator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.universal_app import should_fallback_to_web_gui
from notebookbridge.gui.views import settings_tools as st
from notebookbridge.services import metrics_service as ms
from notebookbridge.services.parallel_extractor import (
    BatchExtractionResult,
    ParallelExtractor,
)
from notebookbridge.utils.diagnostics import DiagnosticExporter

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE_PATH = "../../features/e2e/cross_platform_linux_parity.feature"


@scenario(
    _FEATURE_PATH,
    "ParallelExtractor executes batch parsing cleanly under multiprocessing spawn context",
)
def test_parallel_extractor_spawn_context() -> None:
    """Scenario 1: spawn context batch parsing and validation error."""


@scenario(
    _FEATURE_PATH,
    "Symlinked temporary directory paths simulate macOS /private/var resolution parity",
)
def test_symlinked_tmp_paths_macos_parity() -> None:
    """Scenario 2: symlinked tmp paths simulate macOS /var -> /private/var."""


@scenario(
    _FEATURE_PATH,
    (
        "Mocked darwin and win32 platform branches produce "
        "valid diagnostics, regex, and installer outputs"
    ),
)
def test_mocked_darwin_win32_platform_branches() -> None:
    """Scenario 3: darwin and win32 platform branch verification."""


@scenario(
    _FEATURE_PATH,
    (
        "Simulated darwin branches cover RAM units, file manager reveal, "
        "headless guard, and APFS collisions"
    ),
)
def test_simulated_darwin_branches_and_apfs_collisions() -> None:
    """Scenario 4: uncovered darwin runtime branches and APFS collision detection."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# --- Scenario 1: ParallelExtractor spawn context ---


@given('a ParallelExtractor configured with use_process_pool True and mp_start_method "spawn"')
def given_parallel_extractor_spawn(context: dict[str, Any]) -> None:
    extractor = ParallelExtractor(use_process_pool=True, mp_start_method="spawn", max_workers=2)
    context["extractor"] = extractor


@when("processing a mixed valid and malformed payload batch")
def when_processing_mixed_batch(context: dict[str, Any]) -> None:
    extractor: ParallelExtractor = context["extractor"]
    payloads = [
        {"id": "doc1", "title": "Doc 1", "content": "Valid body 1", "format": "text/plain"},
        {"id": "doc2", "title": "Doc 2", "is_malformed": True},
        {"id": "doc3", "title": "Doc 3", "content": "Valid body 3", "format": "text/markdown"},
        {"id": "doc4", "title": "Doc 4", "corrupted": True},
    ]
    result = extractor.process_batch(payloads)
    context["result"] = result


@then(
    "all valid payloads parse cleanly and malformed payloads "
    "are quarantined without pickling errors"
)
def then_verify_batch_parsing_no_pickling_errors(context: dict[str, Any]) -> None:
    result: BatchExtractionResult = context["result"]
    assert result.success_count == 2
    assert result.failure_count == 2
    assert [d.id for d in result.successful_documents] == ["doc1", "doc3"]
    assert sorted(str(q["item_id"]) for q in result.quarantined_errors) == ["doc2", "doc4"]
    for q in result.quarantined_errors:
        err_msg = str(q.get("error", ""))
        exc_type = str(q.get("exception_type", ""))
        assert "PicklingError" not in exc_type
        assert "pickle" not in err_msg.lower()
        assert "malformed or corrupted" in err_msg


@then("configuring an unsupported mp_start_method raises ValidationError")
def then_unsupported_mp_start_method_raises() -> None:
    with pytest.raises(ValidationError, match="Unsupported mp_start_method"):
        ParallelExtractor(mp_start_method="invalid_context_name_xyz")


# --- Scenario 2: Symlinked temporary directory paths ---


@given("a symlinked temporary root simulating macOS /var to /private/var resolution")
def given_symlinked_temporary_root(tmp_path: Path, context: dict[str, Any]) -> None:
    canonical_root = tmp_path / "private_var"
    canonical_root.mkdir(parents=True, exist_ok=True)
    symlink_root = tmp_path / "var"
    symlink_root.symlink_to(canonical_root, target_is_directory=True)
    context["canonical_root"] = canonical_root
    context["symlink_root"] = symlink_root


@when(
    "initializing GuiWorkspaceState, AtomicJsonStateRepository, "
    "and PlaywrightNotebookLMGateway across the symlink"
)
def when_initializing_across_symlink(context: dict[str, Any]) -> None:
    symlink_root: Path = context["symlink_root"]
    state_dir = symlink_root / "test_state"
    dl_dir = symlink_root / "test_downloads"
    profile_dir = symlink_root / "pw_profile"

    ws_state = GuiWorkspaceState(state_dir=state_dir, downloads_dir=dl_dir)
    ws_state.sync_state_dir(state_dir)

    state_file = state_dir / "state.json"
    repo = AtomicJsonStateRepository(state_file)
    test_state = IngestionState()
    repo.save(test_state)

    gateway = PlaywrightNotebookLMGateway(user_data_dir=profile_dir)

    context.update(
        {
            "ws_state": ws_state,
            "repo": repo,
            "gateway": gateway,
        }
    )


@then("resolved state and profile paths match their canonical targets consistently")
def then_resolved_paths_match_canonical(context: dict[str, Any]) -> None:
    canonical_root: Path = context["canonical_root"]
    ws_state: GuiWorkspaceState = context["ws_state"]
    repo: AtomicJsonStateRepository = context["repo"]
    gateway: PlaywrightNotebookLMGateway = context["gateway"]

    expected_state_dir = (canonical_root / "test_state").resolve()
    expected_file_path = (canonical_root / "test_state" / "state.json").resolve()
    expected_profile_dir = (canonical_root / "pw_profile").resolve()

    assert ws_state.state_dir.resolve() == expected_state_dir
    assert repo.file_path.resolve() == expected_file_path
    assert gateway.user_data_dir.resolve() == expected_profile_dir
    loaded_state = repo.load()
    assert isinstance(loaded_state, IngestionState)


# --- Scenario 3: Mocked darwin and win32 platform branches ---


def _path_to_regex(val: str, os_name: str) -> re.Pattern[str]:
    parts = [p for p in re.split(r"[/\\]+", val) if p]
    escaped_parts = [re.escape(p) for p in parts]
    pattern_str = r"[/\\]+".join(escaped_parts)
    if val.startswith(("/", "\\")):
        pattern_str = r"[/\\]+" + pattern_str
    flags = re.IGNORECASE if os_name == "nt" else 0
    return re.compile(f"^{pattern_str}$", flags)


@given("mocked sys.platform and os.name values for darwin and win32")
def given_mocked_platforms(context: dict[str, Any]) -> None:
    context["target_platforms"] = [
        {"platform": "darwin", "os_name": "posix", "system": "Darwin"},
        {"platform": "win32", "os_name": "nt", "system": "Windows"},
    ]


@when("generating desktop installer configs, platform regex matchers, and environment diagnostics")
def when_generating_installer_and_diagnostics(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    generator = DesktopInstallerGenerator()
    results: list[dict[str, Any]] = []

    for item in context["target_platforms"]:
        plat = item["platform"]
        os_name = item["os_name"]
        system_val = item["system"]

        monkeypatch.setattr(sys, "platform", plat)
        monkeypatch.setattr(os, "name", os_name)
        monkeypatch.setattr(platform, "system", lambda sys_val=system_val: sys_val)

        # 1. Desktop installer generator outputs
        dmg_spec = generator.generate_dmg_spec(title="NotebookBridge macOS")
        wix_spec = generator.generate_wix_msi_spec(app_name="NotebookBridge Windows")
        desktop_entry = generator.generate_desktop_shortcut(app_name="NotebookBridge Linux")

        # 2. Path to regex matcher
        test_path = "C:/users/markm/downloads" if os_name == "nt" else "/Users/markm/downloads"
        matcher = _path_to_regex(test_path, os_name)

        # 3. Environment diagnostics & bug reporter
        exporter = DiagnosticExporter()
        sys_info = exporter.collect_system_info()
        diag_zip = tmp_path / f"diagnostics_{plat}.zip"
        exporter.export_bundle(diag_zip)

        bug_reporter = GitHubBugReporter()
        sys_context = bug_reporter.collect_system_context()
        report_md = bug_reporter.generate_report_markdown("Test error", "Traceback line 1")

        results.append(
            {
                "platform": plat,
                "os_name": os_name,
                "dmg_spec": dmg_spec,
                "wix_spec": wix_spec,
                "desktop_entry": desktop_entry,
                "matcher": matcher,
                "test_path": test_path,
                "sys_info": sys_info,
                "diag_zip": diag_zip,
                "sys_context": sys_context,
                "report_md": report_md,
            }
        )

    context["platform_results"] = results


@then("each platform branch produces valid target artifacts without raising platform errors")
def then_verify_platform_artifacts(context: dict[str, Any]) -> None:
    results: list[dict[str, Any]] = context["platform_results"]
    assert len(results) == 2

    for res in results:
        # Verify DMG spec is valid JSON with expected properties
        dmg_data = json.loads(res["dmg_spec"])
        assert dmg_data["title"] == "NotebookBridge macOS"
        assert len(dmg_data["contents"]) == 2

        # Verify WiX spec is valid XML with expected root and product
        wix_root = ET.fromstring(res["wix_spec"])  # noqa: S314
        assert "Wix" in wix_root.tag
        assert "NotebookBridge Windows" in res["wix_spec"]

        # Verify Desktop Entry contains [Desktop Entry]
        assert "[Desktop Entry]" in res["desktop_entry"]

        # Verify regex matcher matches the input path
        assert res["matcher"].match(res["test_path"]) is not None
        if res["os_name"] == "nt":
            # On Windows (nt), case-insensitivity and backslash match
            win_backslashes = res["test_path"].replace("/", "\\").upper()
            assert res["matcher"].match(win_backslashes) is not None

        # Verify diagnostics zip and collected metadata
        assert res["diag_zip"].is_file()
        assert res["sys_info"]["system"] in {"Darwin", "Windows"}
        assert "## Bug Report" in res["report_md"]
        assert "### System Context" in res["report_md"]


# --- Scenario 4: Uncovered darwin branches & APFS collision detection ---


@given("a mocked darwin runtime environment without psutil")
def given_mocked_darwin_no_psutil(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")

    real_import = importlib.import_module

    def fake_import(name: str, package: str | None = None) -> Any:
        if name == "psutil":
            msg = "psutil disabled"
            raise ImportError(msg)
        return real_import(name, package)

    monkeypatch.setattr(ms.importlib, "import_module", fake_import)
    fake_resource = types.SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _who: types.SimpleNamespace(ru_maxrss=64 * 1024 * 1024),
    )
    monkeypatch.setattr(ms, "resource", fake_resource)
    context["metrics_module"] = ms


@when(
    "invoking RAM metrics fallback, file manager reveal, headless fallback detection, "
    "and case collision check"
)
def when_invoking_darwin_branches(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metrics_mod = context["metrics_module"]
    ram_mb = metrics_mod.SystemMetricsCollector()._get_ram_usage_mb()  # noqa: SLF001

    popen_calls: list[list[str]] = []
    monkeypatch.setattr(st.subprocess, "Popen", lambda cmd: popen_calls.append(list(cmd)))
    st._reveal_in_os_file_manager(tmp_path)  # noqa: SLF001

    fallback = should_fallback_to_web_gui(env={}, platform_name="darwin")
    collisions = find_case_collisions(["src/Foo.py", "src/foo.py", "README.md"])

    context["darwin_ram_mb"] = ram_mb
    context["darwin_popen_calls"] = popen_calls
    context["darwin_expected_path"] = str(tmp_path.resolve())
    context["darwin_headless_fallback"] = fallback
    context["apfs_collisions"] = collisions


@then(
    "darwin uses byte divisor for ru_maxrss, invokes open, skips Linux headless fallback, "
    "and flags case collisions"
)
def then_verify_darwin_branches_and_collisions(context: dict[str, Any]) -> None:
    assert context["darwin_ram_mb"] == 64.0
    assert context["darwin_popen_calls"] == [["open", context["darwin_expected_path"]]]
    assert context["darwin_headless_fallback"] is False
    assert context["apfs_collisions"] == [("src/foo.py", ["src/Foo.py", "src/foo.py"])]
