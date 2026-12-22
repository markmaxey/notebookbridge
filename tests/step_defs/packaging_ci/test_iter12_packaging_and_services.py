"""BDD tests for Iteration 12 packaging and services bug fixes."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge import __version__
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.watchlist import (
    SourceChangeStatus,
    WatchlistEntry,
    WatchlistSourceKind,
)
from notebookbridge.packaging.sbom import (
    SPDXSBOMGenerator,
    _extract_dep_entries_with_extras,
)
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService
from notebookbridge.services.validation import _extract_cookies_from_json
from notebookbridge.services.watchlist_monitor import (
    WatchlistMonitorService,
    WatchlistPollOutcome,
)

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/packaging_ci/iter12_packaging_and_services.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "generate_spdx_sbom honors explicit default-valued overrides on a custom generator",
)
def test_sbom_generate_explicit_override() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "export_sbom_json honors explicit default-valued overrides on a custom generator",
)
def test_sbom_export_explicit_override() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SBOM generator handles non-list extra fields in lockfile dependency entries",
)
def test_sbom_non_list_extra_field() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "NotebookSyncCoordinator handles workspace_state with sessions set to None",
)
def test_coordinator_none_sessions() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WatchlistMonitorService preserves fallback notebook ID when select_notebook returns empty",
)
def test_watchlist_empty_select_notebook() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "_extract_cookies_from_json skips blank and null cookie entries",
)
def test_extract_cookies_from_json_filtering() -> None:
    pass


@given('a custom SPDXSBOMGenerator configured with name "custom-app" and version "9.9.9"')
def given_custom_sbom_generator(ctx: dict[str, Any], tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "custom-app"\nversion = "9.9.9"\ndependencies = []\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        'version = 1\n\n[[package]]\nname = "custom-app"\nversion = "9.9.9"\n',
        encoding="utf-8",
    )
    ctx["generator"] = SPDXSBOMGenerator(
        project_name="custom-app",
        version="9.9.9",
        project_root=tmp_path,
    )


@when(
    'generate_spdx_sbom is called with explicit project_name "notebookbridge" '
    "and the package version"
)
def when_generate_spdx_explicit_override(ctx: dict[str, Any]) -> None:
    ctx["sbom"] = ctx["generator"].generate_spdx_sbom(
        project_name="notebookbridge",
        version=__version__,
    )


@then(
    'the generated SBOM document name and root package use "notebookbridge" and the package version'
)
def then_sbom_uses_explicit_override(ctx: dict[str, Any]) -> None:
    sbom = ctx["sbom"]
    assert sbom["name"] == f"notebookbridge-{__version__}"
    root_pkg = sbom["packages"][0]
    assert root_pkg["name"] == "notebookbridge"
    assert root_pkg["versionInfo"] == __version__


@when(
    'export_sbom_json is called with explicit project_name "notebookbridge" and the package version'
)
def when_export_sbom_explicit_override(ctx: dict[str, Any], tmp_path: Path) -> None:
    out_path = tmp_path / "sbom.json"
    ctx["exported_path"] = ctx["generator"].export_sbom_json(
        out_path,
        project_name="notebookbridge",
        version=__version__,
    )


@then('the exported JSON file uses "notebookbridge" and the package version')
def then_exported_sbom_uses_explicit_override(ctx: dict[str, Any]) -> None:
    data = json.loads(ctx["exported_path"].read_text(encoding="utf-8"))
    assert data["name"] == f"notebookbridge-{__version__}"
    assert data["packages"][0]["name"] == "notebookbridge"
    assert data["packages"][0]["versionInfo"] == __version__


@given("a temporary project lockfile containing a dependency entry with a string extra field")
def given_lockfile_with_string_extra(ctx: dict[str, Any], tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.0.0"\ndependencies = ["dep-a"]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        "version = 1\n\n"
        '[[package]]\nname = "demo"\nversion = "1.0.0"\n'
        'dependencies = [{ name = "dep-a", extra = "pdf" }]\n\n'
        '[[package]]\nname = "dep-a"\nversion = "0.1.0"\n'
        'dependencies = [{ name = "dep-b", extra = "xml" }]\n\n'
        '[[package]]\nname = "dep-b"\nversion = "0.2.0"\n',
        encoding="utf-8",
    )
    ctx["project_root"] = tmp_path
    ctx["raw_deps"] = [{"name": "dep-a", "extra": "pdf"}]


@when("the dependency entries are extracted and the SBOM is generated")
def when_extract_and_generate_sbom(ctx: dict[str, Any]) -> None:
    ctx["extracted"] = _extract_dep_entries_with_extras(ctx["raw_deps"])
    gen = SPDXSBOMGenerator(
        project_name="demo",
        version="1.0.0",
        project_root=ctx["project_root"],
    )
    ctx["sbom"] = gen.generate_spdx_sbom()


@then("extraction returns an empty extras tuple and SBOM generation succeeds")
def then_non_list_extra_handled(ctx: dict[str, Any]) -> None:
    assert ctx["extracted"] == [("dep-a", ())]
    names = {pkg["name"] for pkg in ctx["sbom"]["packages"]}
    assert {"demo", "dep-a", "dep-b"}.issubset(names)


@given("a NotebookSyncCoordinator and a workspace_state whose sessions attribute is None")
def given_coordinator_none_sessions(ctx: dict[str, Any], tmp_path: Path) -> None:
    library = SourceLibraryService()
    ledger = SyncLedgerService(tmp_path / "ledger.json")
    ctx["coordinator"] = NotebookSyncCoordinator(library, ledger)
    ctx["workspace_state"] = SimpleNamespace(sessions=None, active_notebook=None)


@when('_resolve_isolated_sources is called for notebook "alpha"')
def when_resolve_isolated_sources(ctx: dict[str, Any]) -> None:
    ctx["resolved_sources"] = ctx["coordinator"]._resolve_isolated_sources(  # noqa: SLF001
        notebook_name="alpha",
        workspace_state=ctx["workspace_state"],
    )


@then("it returns an empty list without raising TypeError")
def then_returns_empty_list(ctx: dict[str, Any]) -> None:
    assert ctx["resolved_sources"] == []


@given("a WatchlistMonitorService with a gateway whose select_notebook returns whitespace")
def given_watchlist_empty_select_notebook(ctx: dict[str, Any], tmp_path: Path) -> None:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist")
    seen_notebook_ids: list[str] = []

    class _Gateway:
        def select_notebook(self, _name: str) -> str:
            return "   "

        def upload_source(self, notebook_id: str, _doc: object) -> None:
            seen_notebook_ids.append(notebook_id)

        def summarize_changes(
            self,
            notebook_id: str,
            _docs: object,
            prompt: str = "",
        ) -> str:
            _ = prompt
            seen_notebook_ids.append(notebook_id)
            return "# Summary\nUpdated."

    entry = WatchlistEntry(
        entry_id="wl_1",
        target_uri="https://example.com/feed",
        title="Example Feed",
        notebook_name="Research",
        source_kind=WatchlistSourceKind.WEB_PAGE,
    )
    repo.upsert_entry(entry)
    ctx["seen_notebook_ids"] = seen_notebook_ids
    ctx["gateway"] = _Gateway()
    ctx["outcome"] = WatchlistPollOutcome(
        entry=entry,
        status=SourceChangeStatus.MODIFIED,
        baseline_content="old line",
        current_content="new line",
    )
    ctx["archive_dir"] = tmp_path / "summaries"
    ctx["service"] = WatchlistMonitorService(repo, archive_dir=ctx["archive_dir"])


@when("summarize_and_notify runs for a modified watchlist outcome")
def when_summarize_and_notify(ctx: dict[str, Any]) -> None:
    ctx["artifacts"] = ctx["service"].summarize_and_notify(
        [ctx["outcome"]],
        notebook_name="Research",
        archive_dir=ctx["archive_dir"],
        gateway=ctx["gateway"],
    )


@then('the artifact and gateway receive a non-empty fallback notebook ID starting with "nb_"')
def then_fallback_notebook_id_used(ctx: dict[str, Any]) -> None:
    artifacts = ctx["artifacts"]
    assert len(artifacts) == 1
    assert artifacts[0].notebook_id.startswith("nb_")
    assert ctx["seen_notebook_ids"]
    assert all(nid == artifacts[0].notebook_id for nid in ctx["seen_notebook_ids"])


@given("a Chromium profile directory with storage_state.json containing valid and invalid cookies")
def given_profile_with_mixed_cookies(ctx: dict[str, Any], tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    profile.mkdir()
    payload = {
        "cookies": [
            {"name": None, "value": "x"},
            {"name": "", "value": "y"},
            {"name": "   ", "value": "z"},
            {"name": "SID", "value": None},
            {"name": "HSID", "value": ""},
            {"name": "SAPISID", "value": "tok_ok"},  # pragma: allowlist secret
            {"name": "FLAG", "value": "0"},
        ]
    }
    (profile / "storage_state.json").write_text(json.dumps(payload), encoding="utf-8")
    ctx["profile_dir"] = profile


@when("_extract_cookies_from_json reads the profile directory")
def when_extract_cookies_from_json(ctx: dict[str, Any]) -> None:
    ctx["cookies"] = _extract_cookies_from_json(ctx["profile_dir"])


@then("only valid cookies including zero-valued cookies are returned")
def then_only_valid_cookies_returned(ctx: dict[str, Any]) -> None:
    assert ctx["cookies"] == {
        "SAPISID": "tok_ok",  # pragma: allowlist secret
        "FLAG": "0",
    }
