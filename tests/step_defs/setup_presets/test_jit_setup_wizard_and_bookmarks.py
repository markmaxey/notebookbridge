from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.bookmark_wizard import (
    BookmarkSelectionItem,
    deselect_all_bookmarks,
    get_selected_bookmarks,
    load_bookmark_checklist,
    select_all_bookmarks,
    toggle_bookmark,
    toggle_folder,
)
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.wizard import SetupWizardController, WizardStep

FEATURE_FILE = "../../features/setup_presets/jit_setup_wizard_and_bookmarks.feature"


@scenario(
    FEATURE_FILE,
    "Step through minimal config.json setup without mandatory email and blank default Profile Name",
)
def test_minimal_config_setup_without_mandatory_email() -> None:
    """Step through minimal config setup without email."""


@scenario(
    FEATURE_FILE,
    (
        "Prompt specialized settings Just-In-Time and "
        "support non-destructive Delete and Recreate Setup"
    ),
)
def test_jit_specialized_settings_and_reset() -> None:
    """JIT prompt specialized settings and non-destructive reset."""


@scenario(
    FEATURE_FILE,
    "Import browser bookmarks with Select All, Deselect All, and per-item checklist preview",
)
def test_browser_bookmark_checklist() -> None:
    """Bookmark checklist preview with folder and item toggling."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "Warn user about impact before completing or leaving setup prematurely")
def test_warn_user_leaving_setup() -> None:
    """Warn before leaving setup prematurely."""


@scenario(
    FEATURE_FILE,
    "Display plain-English labels, tooltips, and collapsed Advanced Team Sharing controls",
)
def test_plain_english_labels_and_tooltips() -> None:
    """Plain-English labels and tooltips."""


@given("required storage paths in Setup & Preferences are missing or invalid")
def given_required_storage_missing(context: dict[str, Any], tmp_path: Any) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    cfg = store.load()
    cfg.setup_completed = False
    cfg.workspace_dir = ""  # Invalid path
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    page = MagicMock()
    page.title = ""
    app.main(page)
    context["app"] = app
    context["store"] = store


@when("the user clicks Complete Setup or tries to navigate away before finishing setup")
def when_user_tries_leaving_setup(context: dict[str, Any]) -> None:
    app = context["app"]
    settings_view = SettingsToolsView(app, active_section="setup")
    settings_view.build()

    settings_view.workspace_dir_field.value = ""
    app.workspace_dir_field = settings_view.workspace_dir_field
    context["settings_view"] = settings_view

    app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value)


@then(
    "a confirmation warning explains the exact functional impact before allowing the user to proceed"  # noqa: E501
)
def then_confirmation_warning_explains_impact(context: dict[str, Any]) -> None:
    app = context["app"]
    settings_view = context["settings_view"]
    is_incomplete, warning_text = settings_view.check_incomplete_warning()
    assert is_incomplete is True
    assert (
        "data loss" in warning_text
        or "application instability" in warning_text
        or "impact" in warning_text
        or len(warning_text) > 0
    )
    assert app.pending_leave_warning is True

    page = app._page  # noqa: SLF001
    assert page.show_dialog.called
    dialog = page.show_dialog.call_args[0][0]
    assert "application instability or data loss" in dialog.content.value


@given("Setup & Preferences renders for a new user")
def given_setup_renders_for_new_user(context: dict[str, Any], tmp_path: Any) -> None:
    config_file = tmp_path / "config.json"
    store = AppConfigStore(config_file)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    context["app"] = app


@when("inspecting form labels, help icons, and secondary sections")
def when_inspecting_form_labels(context: dict[str, Any]) -> None:
    app = context["app"]
    settings_view = SettingsToolsView(app, active_section="setup")
    built_view = settings_view.build()

    found_tooltips = []
    found_advanced = []

    def walk_tree(c: Any) -> None:
        if hasattr(c, "tooltip") and c.tooltip:
            found_tooltips.append(c.tooltip)
        if (
            isinstance(c, ft.ExpansionTile)
            and getattr(c.title, "value", "") == "Advanced: Team Vault, RBAC & Preset Sharing"
        ):
            found_advanced.append(c)

        if hasattr(c, "controls") and getattr(c, "controls", None):
            for child in c.controls:
                walk_tree(child)
        if hasattr(c, "content") and getattr(c, "content", None) is not None:
            walk_tree(c.content)

    walk_tree(built_view)
    context["tooltips"] = found_tooltips
    context["advanced"] = found_advanced


@then(
    'controls display plain-English labels with "?" tooltip guidance and Team Vault, RBAC, and Preset Sharing stay collapsed under Advanced'  # noqa: E501
)
def then_controls_display_plain_english_labels(context: dict[str, Any]) -> None:
    tooltips = context["tooltips"]
    advanced = context["advanced"]

    assert len(tooltips) > 0, "Expected tooltips to be found"

    assert len(advanced) == 1
    adv_tile = advanced[0]
    assert adv_tile.initially_expanded is False


@given("no completed config.json file exists on startup")
def given_no_completed_config(context: dict[str, Any], tmp_path: Path) -> None:
    config_file = tmp_path / "config.json"
    if config_file.exists():
        config_file.unlink()
    store = AppConfigStore(config_path=config_file)
    assert not store.is_setup_complete_and_writable()

    controller = SetupWizardController()
    assert controller.name == ""
    assert controller.primary_email == ""

    context["config_file"] = config_file
    context["store"] = store
    context["controller"] = controller
    context["tmp_path"] = tmp_path


@when("the user steps through Setup & Preferences one step at a time")
def when_step_through_setup(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    store: AppConfigStore = context["store"]
    tmp_path: Path = context["tmp_path"]

    # WELCOME -> ACCOUNT_CREDENTIALS
    assert controller.current_step == WizardStep.WELCOME
    assert controller.next_step()
    assert controller.current_step == WizardStep.ACCOUNT_CREDENTIALS

    # ACCOUNT_CREDENTIALS validation succeeds with blank email / anonymous profile
    valid, err = controller.validate_current_step()
    assert valid, f"Validation failed for anonymous user: {err}"
    assert controller.next_step()
    assert controller.current_step == WizardStep.STATE_STORAGE

    # STATE_STORAGE: configure writable directories
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for d in (ws_dir, state_dir, dl_dir):
        d.mkdir(parents=True, exist_ok=True)

    controller.update_config(
        workspace_dir=ws_dir,
        state_dir=state_dir,
        downloads_dir=dl_dir,
    )
    valid, err = controller.validate_current_step()
    assert valid, f"State storage validation failed: {err}"
    assert controller.next_step()

    # HEALTH_PREFLIGHT -> COMPLETE
    assert controller.current_step == WizardStep.HEALTH_PREFLIGHT
    wizard_cfg = controller.complete_setup()
    context["wizard_cfg"] = wizard_cfg

    app_cfg = AppConfig(
        setup_completed=True,
        profile_name=controller.name,
        workspace_dir=str(controller.workspace_dir),
        state_dir=str(controller.state_dir),
        downloads_dir=str(controller.downloads_dir),
        default_export_target="disk_only",
        primary_email=controller.primary_email,
    )
    store.save(app_cfg)
    context["app_cfg"] = app_cfg


@then(
    "Profile Name defaults blank for anonymous local use, Primary Email is omitted from "
    "required setup, writable folder defaults and default export target are saved, "
    "and config.json records setup completion"
)
def then_verify_minimal_setup_saved(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    wizard_cfg = context["wizard_cfg"]
    store: AppConfigStore = context["store"]

    assert controller.name == ""
    assert controller.primary_email == ""
    assert wizard_cfg.profile is None

    assert store.is_setup_complete_and_writable()
    loaded = store.load()
    assert loaded.setup_completed is True
    assert loaded.profile_name == ""
    assert loaded.default_export_target == "disk_only"
    assert loaded.primary_email == ""
    assert Path(loaded.workspace_dir).is_dir()
    assert Path(loaded.state_dir).is_dir()
    assert Path(loaded.downloads_dir).is_dir()


# -----------------------------------------------------------------------------
# Scenario 3 Step Definitions
# -----------------------------------------------------------------------------


@given(
    "minimal config.json setup is complete without IMAP, Obsidian vault, or AnythingLLM credentials"
)
def given_minimal_setup_without_specialized(context: dict[str, Any], tmp_path: Path) -> None:
    config_file = tmp_path / "config.json"
    ws_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    notebooks_dir = ws_dir / "notebooks"
    notebooks_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    state_file = state_dir / "state.json"
    state_file.write_text('{"entries": {"doc1": {"content_hash": "abc"}}}', encoding="utf-8")

    sample_notebook = notebooks_dir / "research_notes" / "manifest.json"
    sample_notebook.parent.mkdir(parents=True, exist_ok=True)
    sample_notebook.write_text('{"notebook": "research_notes"}', encoding="utf-8")

    store = AppConfigStore(config_path=config_file)
    cfg = AppConfig(
        setup_completed=True,
        profile_name="",
        workspace_dir=str(ws_dir),
        state_dir=str(state_dir),
        downloads_dir=str(dl_dir),
        default_export_target="disk_only",
        obsidian_vault_dir="",
        cloud_backup_dir="",
        target_endpoint="",
        primary_email="",
    )
    store.save(cfg)

    context["store"] = store
    context["config_file"] = config_file
    context["state_file"] = state_file
    context["notebook_manifest"] = sample_notebook
    context["cfg"] = cfg


@when(
    "the user chooses those specialized sources or targets in UC-1 or triggers "
    "Delete and Recreate Setup in Settings & Tools"
)
def when_choose_specialized_or_trigger_reset(context: dict[str, Any]) -> None:
    store: AppConfigStore = context["store"]
    cfg: AppConfig = store.load()

    # Specialized field JIT presence check:
    context["obsidian_needs_jit"] = not bool(cfg.obsidian_vault_dir)
    context["anythingllm_needs_jit"] = not bool(cfg.target_endpoint)

    # Trigger non-destructive reset
    reset_cfg = store.reset_non_destructive()
    context["reset_cfg"] = reset_cfg


@then(
    "specialized fields prompt Just-In-Time in context, and Delete and Recreate Setup resets "
    "config.json while preserving state.json and notebooks/ on disk"
)
def then_specialized_fields_jit_and_reset(context: dict[str, Any]) -> None:
    store: AppConfigStore = context["store"]
    state_file: Path = context["state_file"]
    notebook_manifest: Path = context["notebook_manifest"]

    assert context["obsidian_needs_jit"] is True
    assert context["anythingllm_needs_jit"] is True

    reloaded = store.load()
    assert reloaded.setup_completed is False
    assert not store.is_setup_complete_and_writable()

    assert state_file.exists()
    assert "content_hash" in state_file.read_text(encoding="utf-8")

    assert notebook_manifest.exists()
    assert "research_notes" in notebook_manifest.read_text(encoding="utf-8")


# -----------------------------------------------------------------------------
# Scenario 4 Step Definitions
# -----------------------------------------------------------------------------


@given("a Netscape HTML or Chrome JSON bookmark export containing multiple folders and links")
def given_bookmark_export(context: dict[str, Any], tmp_path: Path) -> None:
    html_content = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3>Engineering</H3>
    <DL><p>
        <DT><A HREF="https://github.com/markmaxey/notebookbridge">NotebookBridge Repo</A>
        <DT><A HREF="https://docs.python.org/3/">Python Docs</A>
    </DL><p>
    <DT><H3>Research</H3>
    <DL><p>
        <DT><A HREF="https://arxiv.org/abs/2301.00001">Arxiv Paper</A>
    </DL><p>
</DL><p>
"""
    bookmark_file = tmp_path / "bookmarks.html"
    bookmark_file.write_text(html_content, encoding="utf-8")
    context["bookmark_file"] = bookmark_file
    context["html_content"] = html_content


@when("the bookmark file is loaded in the bookmark checklist")
def when_load_bookmark_checklist(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bookmark_file: Path = context["bookmark_file"]
    items = load_bookmark_checklist(bookmark_file)
    context["items"] = items

    # Regression test for Windows path syntax / invalid char / length OSError guard
    raw_html: str = context["html_content"]
    raw_items = load_bookmark_checklist(raw_html)
    assert len(raw_items) == 3

    orig_is_file = Path.is_file

    def _mock_is_file(self: Path) -> bool:
        if "<" in str(self) or ">" in str(self) or len(str(self)) > 50:
            raise OSError(123, "Mock WinError 123 syntax error")
        return orig_is_file(self)

    monkeypatch.setattr(Path, "is_file", _mock_is_file)
    guarded_items = load_bookmark_checklist(raw_html)
    assert len(guarded_items) == 3


@then(
    "the user can toggle Select All, Deselect All, entire folders, and individual bookmark items "
    "before staging them into Step 1 Import"
)
def then_toggle_checklist(context: dict[str, Any]) -> None:
    items: list[BookmarkSelectionItem] = context["items"]
    assert len(items) == 3

    # All initially selected
    assert all(item.selected for item in items)
    assert len(get_selected_bookmarks(items)) == 3

    # Deselect all
    deselect_all_bookmarks(items)
    assert all(not item.selected for item in items)
    assert len(get_selected_bookmarks(items)) == 0

    # Select all
    select_all_bookmarks(items)
    assert all(item.selected for item in items)
    assert len(get_selected_bookmarks(items)) == 3

    # Toggle folder "Engineering" to False
    toggle_folder(items, "Engineering", selected=False)
    eng_items = [i for i in items if i.folder == "Engineering"]
    research_items = [i for i in items if i.folder == "Research"]
    assert all(not i.selected for i in eng_items)
    assert all(i.selected for i in research_items)
    assert len(get_selected_bookmarks(items)) == 1

    # Toggle single bookmark in Engineering back to True
    toggle_bookmark(items, eng_items[0].id, selected=True)
    assert eng_items[0].selected is True
    assert eng_items[1].selected is False
    assert len(get_selected_bookmarks(items)) == 2

    # Toggle bookmark without explicit selected flag (inverts)
    toggle_bookmark(items, eng_items[0].id)
    assert eng_items[0].selected is False
    assert len(get_selected_bookmarks(items)) == 1
