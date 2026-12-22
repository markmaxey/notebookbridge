"""Step definitions for Iteration 11 GUI modules and dashboard bug-hunt hardening."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import StateError, ValidationError
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.bookmark_wizard import (
    BookmarkImporter,
    VisualSetupWizard,
    load_bookmark_checklist,
)
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.wizard import SetupWizardController, WizardStep

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/setup_presets/iter11_gui_modules_and_dashboard.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "Diagnostics export rejects path traversal in timestamp parameter")
def test_diagnostics_rejects_traversal_timestamp() -> None:
    pass


@scenario(FEATURE, "Diagnostics export rejects subdirectory slash in timestamp parameter")
def test_diagnostics_rejects_slash_timestamp() -> None:
    pass


@scenario(FEATURE, "Bookmark JSON parser returns empty list for deeply nested JSON")
def test_bookmark_json_deep_nesting() -> None:
    pass


@scenario(FEATURE, "Bookmark JSON file loader supports UTF-8 BOM and strips URL whitespace")
def test_bookmark_json_bom_and_strip() -> None:
    pass


@scenario(FEATURE, "sync_state_dir preserves previous state when target state.json is corrupt")
def test_sync_state_dir_atomic_on_corrupt() -> None:
    pass


@scenario(FEATURE, "Dashboard treats whitespace-padded pending remote ID as unsynced")
def test_dashboard_whitespace_pending_unsynced() -> None:
    pass


@scenario(FEATURE, "Setup wizard rejects writable regular file as state storage directory")
def test_wizard_rejects_regular_file_as_dir() -> None:
    pass


@given("a temporary diagnostics destination directory")
def given_diag_dest(tmp_path: Path, ctx: dict[str, Any]) -> None:
    dest = tmp_path / "diag_out"
    dest.mkdir()
    ctx["diag_dest"] = dest


@when('I export diagnostics with timestamp "../../evil"')
def when_export_traversal(ctx: dict[str, Any]) -> None:
    try:
        export_diagnostics_gui_action(ctx["diag_dest"], timestamp="../../evil")
        ctx["error"] = None
    except ValidationError as exc:
        ctx["error"] = exc


@when('I export diagnostics with timestamp "sub/dir"')
def when_export_slash(ctx: dict[str, Any]) -> None:
    try:
        export_diagnostics_gui_action(ctx["diag_dest"], timestamp="sub/dir")
        ctx["error"] = None
    except ValidationError as exc:
        ctx["error"] = exc


@then("a ValidationError is raised for the diagnostic export")
def then_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError)


@given("deeply nested bookmark JSON exceeding Python recursion depth")
def given_deep_json(ctx: dict[str, Any]) -> None:
    depth = 1500
    ctx["raw_json"] = "[" * depth + "]" * depth


@when("I parse the JSON bookmarks")
def when_parse_json(ctx: dict[str, Any]) -> None:
    ctx["parsed"] = BookmarkImporter().parse_json_bookmarks(ctx["raw_json"])


@then("the parsed bookmark list is empty")
def then_parsed_empty(ctx: dict[str, Any]) -> None:
    assert ctx["parsed"] == []


@given("a UTF-8 BOM JSON bookmark file containing a whitespace-padded URL")
def given_bom_json_file(tmp_path: Path, ctx: dict[str, Any]) -> None:
    bm_path = tmp_path / "bookmarks.json"
    payload = {
        "roots": {
            "bookmark_bar": {
                "name": "Bookmarks Bar",
                "type": "folder",
                "children": [
                    {
                        "type": "url",
                        "name": "Example",
                        "url": "  https://example.com/page  ",
                    }
                ],
            }
        }
    }
    bm_path.write_text(json.dumps(payload), encoding="utf-8-sig")
    ctx["bm_path"] = bm_path


@when("I load the bookmarks via import_bookmarks_file and load_bookmark_checklist")
def when_load_bom_bookmarks(ctx: dict[str, Any]) -> None:
    wizard = VisualSetupWizard()
    ctx["imported"] = wizard.import_bookmarks_file(ctx["bm_path"])
    ctx["checklist"] = load_bookmark_checklist(ctx["bm_path"])


@then("both loaders return the stripped bookmark URL")
def then_stripped_url(ctx: dict[str, Any]) -> None:
    assert len(ctx["imported"]) == 1
    assert ctx["imported"][0]["url"] == "https://example.com/page"
    assert len(ctx["checklist"]) == 1
    assert ctx["checklist"][0].url == "https://example.com/page"


@given("a GuiWorkspaceState pointing to a valid initial state directory")
def given_initial_workspace_state(tmp_path: Path, ctx: dict[str, Any]) -> None:
    dir_a = tmp_path / "state_a"
    dir_a.mkdir()
    ws = GuiWorkspaceState(state_dir=dir_a, downloads_dir=tmp_path / "downloads")
    ws.ingestion_state.register_source(
        source_id="src_alpha",
        content_hash=ContentHash.from_payload("alpha content"),
        notebooklm_id="remote_alpha",
    )
    ws.save_active_session_state()
    ctx["ws"] = ws
    ctx["dir_a"] = dir_a.resolve()


@given("a second state directory containing a corrupt state.json file")
def given_corrupt_state_dir(tmp_path: Path, ctx: dict[str, Any]) -> None:
    dir_b = tmp_path / "state_b"
    dir_b.mkdir()
    (dir_b / "state.json").write_text("{corrupt json", encoding="utf-8")
    ctx["dir_b"] = dir_b


@when("I call sync_state_dir on the corrupt directory")
def when_sync_corrupt_dir(ctx: dict[str, Any]) -> None:
    try:
        ctx["ws"].sync_state_dir(ctx["dir_b"])
        ctx["sync_error"] = None
    except StateError as exc:
        ctx["sync_error"] = exc


@then("StateError is raised and the original state_dir and ingestion_state are preserved")
def then_state_preserved(ctx: dict[str, Any]) -> None:
    ws: GuiWorkspaceState = ctx["ws"]
    assert isinstance(ctx["sync_error"], StateError)
    assert ws.state_dir.resolve() == ctx["dir_a"]
    assert ws.ingestion_state.has_source("src_alpha")


@given('a SourceInspectorDashboard with an entry whose notebooklm_id is "  pending  "')
def given_dashboard_pending(ctx: dict[str, Any]) -> None:
    state = IngestionState()
    state.register_source(
        source_id="doc_pending",
        content_hash=ContentHash.from_payload("pending body"),
        notebooklm_id="  pending  ",
    )
    ctx["dashboard"] = SourceInspectorDashboard(state=state)


@when("I inspect dashboard statistics and source view models")
def when_inspect_dashboard(ctx: dict[str, Any]) -> None:
    dash: SourceInspectorDashboard = ctx["dashboard"]
    ctx["stats"] = dash.get_stats()
    ctx["sources"] = dash.get_sources()


@then("the entry is reported as pending and not synced")
def then_pending_not_synced(ctx: dict[str, Any]) -> None:
    stats = ctx["stats"]
    sources = ctx["sources"]
    assert stats.total_sources == 1
    assert stats.synced_sources == 0
    assert stats.pending_sources == 1
    assert len(sources) == 1
    assert sources[0].is_synced is False
    assert sources[0].notebooklm_source_id is None


@given("a SetupWizardController on the STATE_STORAGE step")
def given_wizard_state_storage(ctx: dict[str, Any]) -> None:
    ctrl = SetupWizardController()
    ctrl.current_step = WizardStep.STATE_STORAGE
    ctx["ctrl"] = ctrl


@given("a writable regular file is configured as state_dir")
def given_regular_file_state_dir(tmp_path: Path, ctx: dict[str, Any]) -> None:
    reg_file = tmp_path / "not_a_dir"
    reg_file.write_text("file content", encoding="utf-8")
    dl_dir = tmp_path / "downloads"
    dl_dir.mkdir()
    ctx["ctrl"].update_config(state_dir=reg_file, downloads_dir=dl_dir)


@when("I validate the current wizard step")
def when_validate_wizard_step(ctx: dict[str, Any]) -> None:
    ctx["wizard_result"] = ctx["ctrl"].validate_current_step()


@then("validation fails because the path is not a directory")
def then_wizard_validation_fails(ctx: dict[str, Any]) -> None:
    valid, msg = ctx["wizard_result"]
    assert valid is False
    assert "not a directory" in msg.lower()
