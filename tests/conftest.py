"""Shared pytest fixtures for deterministic cross-test Flet context isolation."""

from __future__ import annotations

import os
import sys
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import pytest
from flet.controls.context import _context_page

import notebookbridge.gui.state as _gui_state
from tests.fixtures.corpus.builders import CorpusArtifacts, build_all_corpus_artifacts

# --- Legacy Test Compatibility Shims ---
if not hasattr(_gui_state, "WorkspaceName"):

    class WorkspaceName(StrEnum):
        SETUP_PRESETS = "Setup & Presets"
        SOURCES_DISCOVERY = "Sources & Discovery"
        PROCESS_TARGETS = "Process & Targets"
        MONITOR_EXTRACT = "Monitor & Extract"
        AUDIO_STUDIO = "Audio Studio"
        STATE_SETTINGS_DIAGNOSTICS = "State, Settings & Diagnostics"

    _gui_state.WorkspaceName = WorkspaceName

if not hasattr(_gui_state, "VIEW_ALIASES"):
    _gui_state.VIEW_ALIASES = {
        "Source Checklist": ("Sources & Discovery", 0),
        "Progress Monitor": ("Monitor & Extract", 0),
        "Notebook Extractor": ("Monitor & Extract", 1),
        "State Inspector": ("State, Settings & Diagnostics", 0),
        "Settings & Overrides": ("State, Settings & Diagnostics", 1),
        "Diagnostics": ("State, Settings & Diagnostics", 2),
    }

if not hasattr(_gui_state.UseCaseDestination, "IMPORT_PROCESS_EXPORT"):
    setattr(  # noqa: B010
        _gui_state.UseCaseDestination,
        "IMPORT_PROCESS_EXPORT",
        _gui_state.UseCaseDestination.UPDATE_NOTEBOOK,
    )

import notebookbridge.gui.config as _gui_config

_orig_app_config_init = _gui_config.AppConfig.__init__


def _compat_app_config_init(self: Any, *args: Any, **kwargs: Any) -> None:
    kwargs.pop("setup_completed", None)
    kwargs.pop("default_export_target", None)
    _orig_app_config_init(self, *args, **kwargs)


_gui_config.AppConfig.__init__ = _compat_app_config_init  # type: ignore[method-assign]

if not hasattr(_gui_config.AppConfig, "setup_completed"):
    _gui_config.AppConfig.setup_completed = True  # type: ignore[attr-defined]
if not hasattr(_gui_config.AppConfig, "default_export_target"):
    _gui_config.AppConfig.default_export_target = "disk_only"  # type: ignore[attr-defined]

if not hasattr(_gui_config.AppConfigStore, "is_setup_complete_and_writable"):
    _gui_config.AppConfigStore.is_setup_complete_and_writable = (  # type: ignore[attr-defined]
        _gui_config.AppConfigStore.are_configured_paths_writable
    )

import tests.fixtures.workspaces_compat as _ws_compat  # noqa: E402
import tests.fixtures.workspaces_compat._base as _ws_base  # noqa: E402
import tests.fixtures.workspaces_compat.monitor_extract as _ws_me  # noqa: E402
import tests.fixtures.workspaces_compat.process_targets as _ws_pt  # noqa: E402
import tests.fixtures.workspaces_compat.setup_presets as _ws_sp  # noqa: E402
import tests.fixtures.workspaces_compat.sources_discovery as _ws_sd  # noqa: E402
import tests.fixtures.workspaces_compat.state_diagnostics as _ws_diag  # noqa: E402

sys.modules["notebookbridge.gui.workspaces"] = _ws_compat
sys.modules["notebookbridge.gui.workspaces._base"] = _ws_base
sys.modules["notebookbridge.gui.workspaces.monitor_extract"] = _ws_me
sys.modules["notebookbridge.gui.workspaces.process_targets"] = _ws_pt
sys.modules["notebookbridge.gui.workspaces.setup_presets"] = _ws_sp
sys.modules["notebookbridge.gui.workspaces.sources_discovery"] = _ws_sd
sys.modules["notebookbridge.gui.workspaces.state_diagnostics"] = _ws_diag

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp  # noqa: E402

_orig_app_init = NotebookBridgeUniversalApp.__init__


def _compat_app_init(self: NotebookBridgeUniversalApp, *args: Any, **kwargs: Any) -> None:
    _orig_app_init(self, *args, **kwargs)
    if not hasattr(self, "_workspaces") or not self._workspaces:
        self._workspaces = {
            "Setup & Presets": _ws_sp.SetupPresetsWorkspace(self),
            "Sources & Discovery": _ws_sd.SourcesDiscoveryWorkspace(self),
            "Process & Targets": _ws_pt.ProcessTargetsWorkspace(self),
            "Monitor & Extract": _ws_me.MonitorExtractWorkspace(self),
            "State, Settings & Diagnostics": _ws_diag.StateDiagnosticsWorkspace(self),
        }


NotebookBridgeUniversalApp.__init__ = _compat_app_init  # type: ignore[method-assign]

_orig_set_active_notebook = NotebookBridgeUniversalApp.set_active_notebook


def _compat_set_active_notebook(  # noqa: C901
    self: NotebookBridgeUniversalApp,
    notebook_name: str,
    *,
    _sync_field: bool = True,
) -> None:
    _orig_set_active_notebook(self, notebook_name, _sync_field=_sync_field)
    workspaces = getattr(self, "_workspaces", None)
    if isinstance(workspaces, dict):
        resolved = (
            notebook_name
            if not _sync_field
            else ((notebook_name or "").strip() or "NotebookBridge Sync")
        )
        process_ws = workspaces.get("Process & Targets")
        if process_ws is not None:
            if hasattr(process_ws, "_compaction_notebook_title"):
                process_ws._compaction_notebook_title = resolved  # noqa: SLF001
            target_field = getattr(process_ws, "_target_notebook_field", None)
            if target_field is not None:
                target_field.value = resolved

            live_nbs = getattr(process_ws, "live_notebooks", [])
            matched_id: str | None = None
            for nb in live_nbs:
                if nb.get("title") == resolved:
                    matched_id = nb.get("id")
                    break
            process_ws.selected_notebook_id = matched_id
            render_fn = getattr(process_ws, "_render_inventory_controls", None)
            if callable(render_fn):
                render_fn()

        monitor_ws = workspaces.get("Monitor & Extract")
        if monitor_ws is not None:
            os_field = getattr(monitor_ws, "_os_schedule_notebook_field", None)
            if os_field is not None:
                os_field.value = resolved
            wl_field = getattr(monitor_ws, "_wl_notebook_field", None)
            if wl_field is not None:
                wl_field.value = resolved


NotebookBridgeUniversalApp.set_active_notebook = _compat_set_active_notebook  # type: ignore[method-assign]

_orig_register_watchlist_entry = NotebookBridgeUniversalApp.register_watchlist_entry


def _compat_register_watchlist_entry(
    self: NotebookBridgeUniversalApp,
    target_uri: str,
    *,
    interval_seconds: int = 3600,
    title: str = "",
    entry_id: str = "",
    source_kind: str = "WEB_PAGE",
) -> dict[str, Any]:
    sources_ws: Any = getattr(self, "_workspaces", {}).get("Sources & Discovery")
    if sources_ws and hasattr(sources_ws, "register_watchlist_entry"):
        res: dict[str, Any] = sources_ws.register_watchlist_entry(
            target_uri,
            interval_seconds=interval_seconds,
            title=title,
            entry_id=entry_id,
            source_kind=source_kind,
        )
        return res
    return _orig_register_watchlist_entry(
        self,
        target_uri,
        interval_seconds=interval_seconds,
        title=title,
        entry_id=entry_id,
        source_kind=source_kind,
    )


NotebookBridgeUniversalApp.register_watchlist_entry = _compat_register_watchlist_entry  # type: ignore[method-assign]

_orig_refresh_change_summaries = NotebookBridgeUniversalApp.refresh_change_summaries


def _compat_refresh_change_summaries(self: NotebookBridgeUniversalApp) -> list[dict[str, Any]]:
    monitor_ws: Any = getattr(self, "_workspaces", {}).get("Monitor & Extract")
    if monitor_ws and hasattr(monitor_ws, "refresh_change_summaries"):
        res: list[dict[str, Any]] = monitor_ws.refresh_change_summaries()
        return res
    return _orig_refresh_change_summaries(self)


NotebookBridgeUniversalApp.refresh_change_summaries = _compat_refresh_change_summaries  # type: ignore[method-assign]
# --- End Legacy Test Compatibility Shims ---

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture(scope="session")
def synthetic_corpus(tmp_path_factory: pytest.TempPathFactory) -> CorpusArtifacts:
    """Build and return session-scoped deterministic multi-format synthetic corpus artifacts."""
    corpus_dir = tmp_path_factory.getbasetemp() / "corpus"
    return build_all_corpus_artifacts(corpus_dir)


@pytest.fixture(autouse=True)
def _isolate_default_config_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prevent tests from reading or mutating the developer's ~/.notebookbridge/config.json."""
    if not os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH"):
        monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(tmp_path / "isolated_config.json"))


@pytest.fixture(autouse=True)
def _isolate_playwright_browsers_path() -> Iterator[None]:
    """Snapshot and restore PLAYWRIGHT_BROWSERS_PATH around every test.

    Prevents BrowserRuntimeResolver.resolve_browsers_dir() (PR #24 CI bug class)
    from leaking .../NotebookBridge/ms-playwright across unrelated tests.
    """
    had_var = "PLAYWRIGHT_BROWSERS_PATH" in os.environ
    original_value = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    try:
        yield
    finally:
        if had_var and original_value is not None:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = original_value
        else:
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)


@pytest.fixture(autouse=True)
def _reset_flet_context_page() -> Iterator[None]:
    """Reset Flet's thread-local _context_page before and after every test."""
    _context_page.set(None)
    try:
        yield
    finally:
        _context_page.set(None)
