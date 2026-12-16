"""BDD step definitions for Feature 25.2 Setup, Bookmarks, Presets, Vault & Multi-Account GUI."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.controls.context import _context_page
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.gui.bookmark_wizard import VisualSetupWizard, VisualStep
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.import_export import ImportExportView
from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep
from notebookbridge.presets.encrypted_vault import EncryptedVault
from notebookbridge.presets.virality import ViralityShareEngine
from notebookbridge.services.validation import PreflightValidator, ValidationResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from notebookbridge.gui.workspaces.setup_presets import SetupPresetsWorkspace

FEATURE_FILE = "../../features/setup_presets/gui_setup_presets_vault.feature"


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a Flet control tree without mocks."""
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations", "items"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


def _find_textfield(page: ft.Page, label: str) -> ft.TextField:
    for ctrl in _walk_controls(page):
        if isinstance(ctrl, ft.TextField) and ctrl.label == label:
            return ctrl
    msg = f"TextField with label {label!r} not found in control tree"
    raise AssertionError(msg)


def _find_dropdown(page: ft.Page, label: str) -> ft.Dropdown:
    for ctrl in _walk_controls(page):
        if isinstance(ctrl, ft.Dropdown) and ctrl.label == label:
            return ctrl
    msg = f"Dropdown with label {label!r} not found in control tree"
    raise AssertionError(msg)


def _click_button(page: ft.Page, label: str) -> ft.Control:
    for ctrl in _walk_controls(page):
        if (
            isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
            and ctrl.content == label
            and callable(ctrl.on_click)
        ):
            handler = cast("Callable[[ft.Event[Any]], Any]", ctrl.on_click)
            handler(ft.Event(name="click", control=ctrl))
            return ctrl
    msg = f"Button with label {label!r} not found in control tree"
    raise AssertionError(msg)


def _select_dropdown(page: ft.Page, label: str, value: str) -> ft.Dropdown:
    dropdown = _find_dropdown(page, label)
    dropdown.value = value
    if callable(dropdown.on_select):
        handler = cast("Callable[[ft.Event[ft.Dropdown]], Any]", dropdown.on_select)
        handler(ft.Event(name="select", control=dropdown, data=value))
    return dropdown


def _set_textfield(page: ft.Page, label: str, value: str) -> ft.TextField:
    field = _find_textfield(page, label)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _all_text_values(page: ft.Page) -> list[str]:
    return [
        ctrl.value
        for ctrl in _walk_controls(page)
        if isinstance(ctrl, ft.Text | ft.TextField) and isinstance(ctrl.value, str) and ctrl.value
    ]


def _get_setup_workspace(app: NotebookBridgeUniversalApp) -> SetupPresetsWorkspace:
    return cast("SetupPresetsWorkspace", app._workspaces[WorkspaceName.SETUP_PRESETS.value])  # noqa: SLF001


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given('a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace')
def given_mounted_setup_workspace(context: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_store = AppConfigStore(config_path=config_path)
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=config_store)
    initial_state = tmp_path / "initial_state"
    initial_dl = tmp_path / "initial_downloads"
    initial_state.mkdir(parents=True, exist_ok=True)
    initial_dl.mkdir(parents=True, exist_ok=True)
    app.workspace_state.sync_state_dir(initial_state)
    app.workspace_state.downloads_dir = initial_dl

    sess, page, _conn = _create_real_flet_session()
    app.main(page)

    ws = cast("SetupPresetsWorkspace", app._workspaces[WorkspaceName.SETUP_PRESETS.value])  # noqa: SLF001
    page.add(ws.build())
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["ws"] = ws
    context["sess"] = sess
    context["page"] = page
    context["conn"] = _conn
    context["tmp_path"] = tmp_path
    context["config_store"] = config_store


# --- Scenario 1 ---


@scenario(
    FEATURE_FILE,
    "Completing step-by-step setup wizard with custom state and download directories",
)
def test_completing_step_by_step_setup_wizard() -> None:
    """Scenario: Completing step-by-step setup wizard."""


@when(
    parsers.parse(
        'the user enters profile name "{name}", email "{email}", '
        "custom state_dir, and custom downloads_dir"
    )
)
def when_enter_setup_details(
    context: dict[str, Any],
    name: str,
    email: str,
) -> None:
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]

    custom_state = tmp_path / "custom_state"
    custom_dl = tmp_path / "custom_downloads"
    custom_ws = tmp_path / "custom_workspace"
    custom_state.mkdir(parents=True, exist_ok=True)
    custom_dl.mkdir(parents=True, exist_ok=True)
    custom_ws.mkdir(parents=True, exist_ok=True)
    context["custom_state_dir"] = custom_state
    context["custom_downloads_dir"] = custom_dl
    context["custom_workspace_dir"] = custom_ws

    # Verify FilePicker service is registered on real page.services (PM-2)
    assert any(isinstance(svc, ft.FilePicker) for svc in page.services)

    # In SettingsToolsView controls:
    _set_textfield(page, "Primary Email (Optional)", email)
    _set_textfield(page, "State Folder", str(custom_state))
    _set_textfield(page, "Downloads Folder", str(custom_dl))
    _set_textfield(page, "Workspace Folder", str(custom_ws))

    # In SetupPresetsWorkspace controls:
    _set_textfield(page, "Primary Email", "invalid-email-format")
    _set_textfield(page, "State Directory", str(custom_state))
    _set_textfield(page, "Downloads Directory", str(custom_dl))

    # Profile Name in both controls:
    for ctrl in _walk_controls(page):
        if isinstance(ctrl, ft.TextField) and ctrl.label == "Profile Name":
            ctrl.value = name
            if callable(ctrl.on_change):
                cast("Callable[[ft.Event[ft.TextField]], Any]", ctrl.on_change)(
                    ft.Event(name="change", control=ctrl, data=name)
                )

    # Advance WELCOME -> ACCOUNT_CREDENTIALS, then confirm invalid email blocks advance
    _click_button(page, "Next")
    _click_button(page, "Next")
    email_field = _find_textfield(page, "Primary Email")
    assert email_field.error is not None

    # Provide valid email so wizard advances cleanly
    _set_textfield(page, "Primary Email", email)


@when("advances through all wizard steps to completion")
def when_advance_all_wizard_steps(context: dict[str, Any]) -> None:  # noqa: C901
    page: ft.Page = context["page"]
    app: NotebookBridgeUniversalApp = context["app"]
    ws = _get_setup_workspace(app)
    wizard = ws.wizard
    assert isinstance(wizard, VisualSetupWizard)

    # Verify Back navigation works from ACCOUNT_CREDENTIALS -> WELCOME -> ACCOUNT_CREDENTIALS
    _click_button(page, "Back")
    assert wizard.current_visual_step == VisualStep.WELCOME
    _click_button(page, "Next")
    assert wizard.current_visual_step == VisualStep.ACCOUNT_CREDENTIALS

    # ACCOUNT_CREDENTIALS -> BOOKMARK_IMPORT -> STATE_STORAGE -> HEALTH_PREFLIGHT -> COMPLETE
    while wizard.current_visual_step != VisualStep.COMPLETE:
        prev_step = wizard.current_visual_step
        if prev_step == VisualStep.STATE_STORAGE:
            tmp_path: Path = context["tmp_path"]
            blocking_file = tmp_path / "not_a_dir_blocker"
            blocking_file.write_text("blocker", encoding="utf-8")
            _set_textfield(page, "State Directory", str(blocking_file / "nested_state"))
            _click_button(page, "Next")
            assert wizard.current_visual_step == VisualStep.STATE_STORAGE
            assert wizard.current_step == WizardStep.STATE_STORAGE
            state_field = _find_textfield(page, "State Directory")
            assert state_field.error is not None
            _set_textfield(page, "State Directory", str(context["custom_state_dir"]))

        if prev_step == VisualStep.HEALTH_PREFLIGHT:
            orig_validator = wizard.validator

            class _FailingPreflight(PreflightValidator):
                def check_environment_health(
                    self,
                    path: str | Path = ".",
                    min_disk_gb: float | None = None,
                ) -> ValidationResult:
                    _ = (path, min_disk_gb)
                    return ValidationResult(is_valid=False, errors=("Insufficient disk space",))

            wizard.validator = _FailingPreflight()
            _click_button(page, "Next")
            assert wizard.current_visual_step == VisualStep.HEALTH_PREFLIGHT
            assert wizard.current_step == WizardStep.HEALTH_PREFLIGHT
            assert "Insufficient disk space" in wizard.last_validation_error
            wizard.validator = orig_validator

        _click_button(page, "Next")
        assert wizard.current_visual_step != prev_step, (
            f"Wizard failed to advance from {prev_step}: {wizard.last_validation_error}"
        )

    # Ensure SettingsToolsView fields are populated before completing setup
    for ctrl in _walk_controls(page):
        if isinstance(ctrl, ft.TextField) and ctrl.label == "Profile Name":
            ctrl.value = "Researcher"
        elif isinstance(ctrl, ft.TextField) and ctrl.label == "Primary Email (Optional)":
            ctrl.value = "researcher@example.com"
        elif isinstance(ctrl, ft.TextField) and ctrl.label == "State Folder":
            ctrl.value = str(context["custom_state_dir"])
        elif isinstance(ctrl, ft.TextField) and ctrl.label == "Downloads Folder":
            ctrl.value = str(context["custom_downloads_dir"])
        elif isinstance(ctrl, ft.TextField) and ctrl.label == "Workspace Folder":
            ctrl.value = str(context["custom_workspace_dir"])

    # Click Complete Setup on all controls
    for ctrl in _walk_controls(page):
        if (
            isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
            and ctrl.content == "Complete Setup"
            and callable(ctrl.on_click)
        ):
            cast("Callable[[ft.Event[Any]], Any]", ctrl.on_click)(
                ft.Event(name="click", control=ctrl)
            )


@then(
    "SetupWizardController and AppConfigStore should produce valid configurations with "
    "matching paths"
)
def then_verify_wizard_configuration(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    ws = _get_setup_workspace(app)
    wizard: SetupWizardController = ws.wizard
    cfg = ws.last_wizard_config

    assert isinstance(wizard, SetupWizardController)
    assert isinstance(cfg, WizardConfiguration)
    assert cfg.profile.name == "Researcher"
    assert cfg.profile.primary_email == "researcher@example.com"
    assert cfg.state_dir is not None
    assert cfg.downloads_dir is not None
    assert cfg.state_dir.resolve() == context["custom_state_dir"].resolve()
    assert cfg.downloads_dir.resolve() == context["custom_downloads_dir"].resolve()
    assert wizard.progress_percent == 100.0

    config_store: AppConfigStore = context["config_store"]
    app_cfg = config_store.load()
    assert app_cfg.profile_name == "Researcher"
    assert app_cfg.primary_email == "researcher@example.com"
    assert Path(app_cfg.state_dir).resolve() == context["custom_state_dir"].resolve()
    assert Path(app_cfg.downloads_dir).resolve() == context["custom_downloads_dir"].resolve()
    assert app_cfg.setup_completed is True


@then("GuiWorkspaceState should synchronize state_dir and downloads_dir across all workspaces")
def then_verify_state_sync_across_workspaces(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    custom_state: Path = context["custom_state_dir"]
    custom_dl: Path = context["custom_downloads_dir"]

    assert app.workspace_state.state_dir.resolve() == custom_state.resolve()
    assert app.workspace_state.downloads_dir.resolve() == custom_dl.resolve()
    assert Path(str(app.get_config_value("state_dir"))).resolve() == custom_state.resolve()

    page: ft.Page = context["page"]
    texts = _all_text_values(page)
    assert any(str(custom_state) in t or str(custom_state.resolve()) in t for t in texts)


# --- Scenario 2 ---


@scenario(
    FEATURE_FILE,
    "Generating 1-click zero-PII configuration profile from Setup workspace",
)
def test_generating_zero_pii_configuration_profile() -> None:
    """Scenario: Generating 1-click zero-PII configuration profile."""


@when('the user clicks the "1-Click Zero-PII Config" action button')
def when_click_zero_pii_button(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    _click_button(page, "1-Click Zero-PII Config")


@then(parsers.parse('a zero-PII profile "{email}" is generated with 100 percent wizard completion'))
def then_verify_zero_pii_profile(context: dict[str, Any], email: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    ws = _get_setup_workspace(app)
    page: ft.Page = context["page"]

    assert app.workspace_state.active_profile is not None
    assert app.workspace_state.active_profile.primary_email == email
    assert ws.wizard.progress_percent == 100.0
    assert any("100%" in text and email in text for text in _all_text_values(page))


# --- Scenario 3 ---


@scenario(
    FEATURE_FILE,
    "Importing Netscape HTML and Chrome JSON bookmarks into queued sources",
)
def test_importing_bookmarks_into_queued_sources() -> None:
    """Scenario: Importing Netscape HTML and Chrome JSON bookmarks."""


@when("the user imports a Netscape HTML bookmark file and a Chrome JSON bookmark file")
def when_import_html_and_json_bookmarks(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]

    html_file = tmp_path / "bookmarks.html"
    html_file.write_text(
        """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
    <DT><H3>Research</H3>
    <DL><p>
        <DT><A HREF="https://arxiv.org/abs/2106.00001">ArXiv Paper</A>
        <DT><A HREF="http://example.org/notes">HTTP Notes</A>
        <DT><A HREF="javascript:void(0)">Ignored JS</A>
    </DL><p>
</DL><p>
""",
        encoding="utf-8",
    )

    json_file = tmp_path / "Bookmarks.json"
    json_payload = {
        "roots": {
            "bookmark_bar": {
                "name": "Bookmarks Bar",
                "children": [
                    {
                        "name": "ArXiv Paper Duplicate",
                        "type": "url",
                        "url": "https://arxiv.org/abs/2106.00001",
                    },
                    {
                        "name": "Python Docs",
                        "type": "url",
                        "url": "https://docs.python.org/3/",
                    },
                    {
                        "name": "Local File Ignored",
                        "type": "url",
                        "url": "file:///etc/passwd",
                    },
                ],
            }
        }
    }
    json_file.write_text(json.dumps(json_payload), encoding="utf-8")

    # In SetupPresetsWorkspace:
    _set_textfield(page, "Bookmark File Path (HTML or JSON)", str(html_file))
    _click_button(page, "Queue Bookmark File")

    _set_textfield(page, "Bookmark File Path (HTML or JSON)", str(json_file))
    _click_button(page, "Queue Bookmark File")

    # Also test ImportExportView bookmark loading directly:
    app: NotebookBridgeUniversalApp = context["app"]
    ie_view = ImportExportView(app)
    loaded_html = ie_view.load_bookmarks(html_file)
    assert len(loaded_html) >= 2
    loaded_json = ie_view.load_bookmarks(json_file)
    assert len(loaded_json) >= 2
    context["loaded_bookmarks_count"] = len(loaded_json)


@then(
    "BookmarkImporter and ImportExportView should queue extracted bookmark URLs without duplicates"
)
def then_verify_bookmarks_queued_without_duplicates(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    conn: InMemoryConnection = context["conn"]
    ws = _get_setup_workspace(app)
    urls = [item.get("path_or_url") for item in app.workspace_state.candidate_sources]
    assert urls == [
        "https://arxiv.org/abs/2106.00001",
        "http://example.org/notes",
        "https://docs.python.org/3/",
    ]
    assert len(urls) == len(set(urls))
    assert context["loaded_bookmarks_count"] >= 2

    # Verify FilePicker uses FilePickerFileType.CUSTOM, syncs backing attribute, and guards errors
    picker = next(svc for svc in page.services if isinstance(svc, ft.FilePicker))
    picked_file = context["tmp_path"] / "picked_bookmarks.html"
    picked_file.write_text("", encoding="utf-8")
    recorded_pick_calls: list[dict[str, Any]] = []
    done_pick = threading.Event()
    done_err = threading.Event()

    orig_update_page = ws.update_page
    orig_record_error = ws.record_error

    def _wrapped_update_page() -> None:
        orig_update_page()
        done_pick.set()

    def _wrapped_record_error(exc: BaseException, feedback_control: ft.Text | None = None) -> None:
        orig_record_error(exc, feedback_control)
        done_err.set()

    async def _fake_pick_files(**kwargs: Any) -> list[Any]:
        recorded_pick_calls.append(kwargs)
        return [SimpleNamespace(path=str(picked_file))]

    async def _failing_dir_picker(**_kwargs: Any) -> str | None:
        msg = "Directory picker unsupported in web browser"
        raise ft.FletUnsupportedPlatformException(msg)

    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)
    try:
        monkeypatch.setattr(ws, "update_page", _wrapped_update_page)
        monkeypatch.setattr(ws, "record_error", _wrapped_record_error)
        monkeypatch.setattr(picker, "pick_files", _fake_pick_files)
        _click_button(page, "Browse Bookmark File")
        assert done_pick.wait(timeout=2.0)
        assert recorded_pick_calls[0]["file_type"] == ft.FilePickerFileType.CUSTOM
        assert recorded_pick_calls[0]["allowed_extensions"] == ["html", "htm", "json"]
        assert (
            Path(str(_find_textfield(page, "Bookmark File Path (HTML or JSON)").value)).resolve()
            == picked_file.resolve()
        )
        assert Path(str(ws._bookmark_path_value)).resolve() == picked_file.resolve()  # noqa: SLF001

        monkeypatch.setattr(picker, "get_directory_path", _failing_dir_picker)
        _click_button(page, "Browse State Dir")
        assert done_err.wait(timeout=2.0)
        assert app.workspace_state.last_error is not None
        assert (
            "FletUnsupportedPlatformException" in app.workspace_state.last_error.technical_summary
        )
    finally:
        _context_page.set(None)
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)
        conn.loop = None  # type: ignore[assignment]


# --- Scenario 4 ---


@scenario(
    FEATURE_FILE,
    "Selecting preset pipeline templates and generating share links",
)
def test_selecting_preset_pipeline_templates_and_generating_share_links() -> None:
    """Scenario: Selecting preset pipeline templates and generating share links."""


@when("the user selects a built-in preset from PresetLibrary and invokes share link generation")
def when_select_preset_and_generate_share(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    _select_dropdown(page, "Pipeline Preset Template", "tech_doc_digest")
    _click_button(page, "Generate Share Link")


@then("ViralityShareEngine should render a decodable share URL and Markdown badge snippet")
def then_verify_share_url_and_badge(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    share_field = _find_textfield(page, "Shareable Preset URL")
    badge_field = _find_textfield(page, "Markdown Badge Snippet")

    share_url = share_field.value or ""
    badge_snippet = badge_field.value or ""
    assert share_url.startswith("https://notebookbridge.com/share?data=")

    decoded = ViralityShareEngine().decode_share_link(share_url)
    assert decoded["name"] == "tech_doc_digest"
    assert decoded["boilerplate_clean_level"] == "aggressive"
    assert "[![Powered by NotebookBridge]" in badge_snippet
    assert share_url in badge_snippet


# --- Scenario 5 ---


@scenario(
    FEATURE_FILE,
    "Exporting and importing encrypted team vault bundles with passphrase and RBAC role",
)
def test_exporting_and_importing_encrypted_team_vault_bundles() -> None:
    """Scenario: Exporting and importing encrypted team vault bundles."""


@when(
    parsers.parse(
        'the user exports an encrypted team vault file with passphrase and RBAC role "{role}"'
    )
)
def when_export_encrypted_vault(context: dict[str, Any], role: str) -> None:
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]
    vault_file = tmp_path / "team_vault.json"
    context["vault_file"] = vault_file
    context["vault_passphrase"] = f"vault-secret-{tmp_path.name}"
    context["vault_role"] = role

    _select_dropdown(page, "Pipeline Preset Template", "academic_research")
    _set_textfield(page, "Vault File Path", str(vault_file))
    _set_textfield(page, "Team Vault Passphrase", context["vault_passphrase"])
    _set_textfield(page, "Vault Owner", "lead@example.com")
    _select_dropdown(page, "RBAC Role", role)
    _click_button(page, "Export Encrypted Vault")

    assert vault_file.is_file()


@when("imports the vault file back with the same passphrase")
def when_import_encrypted_vault(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    vault_file: Path = context["vault_file"]

    # First verify wrong passphrase fails cleanly and reports error
    _set_textfield(page, "Team Vault Passphrase", "wrong-vault-key")
    _click_button(page, "Import Encrypted Vault")
    pass_field = _find_textfield(page, "Team Vault Passphrase")
    assert pass_field.error is not None

    # Verify RBAC enforcement denies unauthorized outsider with viewer role
    _set_textfield(page, "Team Vault Passphrase", context["vault_passphrase"])
    _set_textfield(page, "Vault Owner", "outsider@example.com")
    _select_dropdown(page, "RBAC Role", "viewer")
    _click_button(page, "Import Encrypted Vault")
    app: NotebookBridgeUniversalApp = context["app"]
    ws = _get_setup_workspace(app)
    assert ws.last_decrypted_vault_payload is None

    # Now import with authorized role and matching passphrase
    _set_textfield(page, "Vault File Path", str(vault_file))
    _set_textfield(page, "Team Vault Passphrase", context["vault_passphrase"])
    _select_dropdown(page, "RBAC Role", context["vault_role"])
    _click_button(page, "Import Encrypted Vault")


@then("EncryptedVault should decrypt the preset configuration and enforce RBAC role metadata")
def then_verify_vault_decrypted_and_rbac(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    ws = _get_setup_workspace(app)
    vault_file: Path = context["vault_file"]

    envelope = json.loads(vault_file.read_text(encoding="utf-8"))
    assert "ciphertext" in envelope
    assert envelope["rbac"]["owner"] == "lead@example.com"
    assert envelope["rbac"]["roles"] == [context["vault_role"]]

    assert ws.last_decrypted_vault_payload is not None
    assert ws.last_decrypted_vault_payload["name"] == "academic_research"
    assert ws.last_vault_rbac == envelope["rbac"]

    # Verify custom preset + target_backend sync on vault import
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]
    custom_vault = tmp_path / "custom_obsidian_vault.json"
    custom_payload = {
        "name": "vault_custom_obsidian",
        "description": "Imported from team vault",
        "target_backend": "Obsidian",
    }
    EncryptedVault().export_vault_file(
        file_path=custom_vault,
        payload=custom_payload,
        passphrase=context["vault_passphrase"],
        owner="lead@example.com",
        roles=[context["vault_role"]],
    )
    _set_textfield(page, "Vault File Path", str(custom_vault))
    _set_textfield(page, "Team Vault Passphrase", context["vault_passphrase"])
    _set_textfield(page, "Vault Owner", "lead@example.com")
    _select_dropdown(page, "RBAC Role", context["vault_role"])
    _click_button(page, "Import Encrypted Vault")

    assert app.workspace_state.target_backend == "Obsidian"
    assert app.get_config_value("target_backend") == "Obsidian"
    preset_dropdown = _find_dropdown(page, "Pipeline Preset Template")
    option_keys = [opt.key for opt in (preset_dropdown.options or [])]
    assert "vault_custom_obsidian" in option_keys
    assert preset_dropdown.value == "vault_custom_obsidian"


# --- Scenario 6 ---


@scenario(
    FEATURE_FILE,
    "Registering and switching active multi-account profiles in Setup workspace",
)
def test_registering_and_switching_active_multi_account_profiles() -> None:
    """Scenario: Registering and switching active multi-account profiles."""


def _find_switch(page: ft.Page, label: str) -> ft.Switch:
    for ctrl in _walk_controls(page):
        if isinstance(ctrl, ft.Switch) and ctrl.label == label:
            return ctrl
    msg = f"Switch with label {label!r} not found in control tree"
    raise AssertionError(msg)


def _set_switch(page: ft.Page, label: str, *, value: bool) -> ft.Switch:
    switch = _find_switch(page, label)
    switch.value = value
    if callable(switch.on_change):
        handler = cast("Callable[[ft.Event[ft.Switch]], Any]", switch.on_change)
        handler(ft.Event(name="change", control=switch, data=str(value).lower()))
    return switch


@when(
    parsers.parse(
        'the user registers "{first}" and "{second}" account profiles and '
        'switches the active profile to "{target}"'
    )
)
def when_register_and_switch_profiles(
    context: dict[str, Any],
    first: str,
    second: str,
    target: str,
) -> None:
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]

    _set_textfield(page, "Account Profile Alias", first)
    _set_textfield(page, "Account Display Name", "Personal Workspace")
    _set_textfield(page, "Cloud Sync Target Directory (Optional)", "")
    _set_switch(page, "Enable Opt-In Cloud Archive Sync", value=False)
    _click_button(page, "Register Account Profile")

    cloud_mirror = tmp_path / "cloud_mirror"
    context["cloud_mirror"] = cloud_mirror
    _set_textfield(page, "Account Profile Alias", second)
    _set_textfield(page, "Account Display Name", "Work Workspace")
    _set_textfield(page, "Cloud Sync Target Directory (Optional)", str(cloud_mirror))
    _set_switch(page, "Enable Opt-In Cloud Archive Sync", value=True)
    _click_button(page, "Register Account Profile")

    # Switch to personal via dropdown and verify form fields refresh
    _select_dropdown(page, "Registered Profiles", first)
    assert _find_textfield(page, "Account Display Name").value == "Personal Workspace"
    assert _find_textfield(page, "Cloud Sync Target Directory (Optional)").value == ""
    assert _find_switch(page, "Enable Opt-In Cloud Archive Sync").value is False

    # Explicitly switch to target ("work") and verify fields + cloud archive sync
    _set_textfield(page, "Account Profile Alias", target)
    _click_button(page, "Activate Account Profile")
    assert _find_textfield(page, "Account Display Name").value == "Work Workspace"
    assert (
        Path(str(_find_textfield(page, "Cloud Sync Target Directory (Optional)").value)).resolve()
        == cloud_mirror.resolve()
    )
    assert _find_switch(page, "Enable Opt-In Cloud Archive Sync").value is True


@then(parsers.parse('CloudSyncGateway should report "{target}" as the active profile'))
def then_verify_active_cloud_sync_profile(context: dict[str, Any], target: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    ws = _get_setup_workspace(app)
    gateway = ws.cloud_sync

    ids = [profile.account_id for profile in gateway.list_profiles()]
    assert "personal" in ids
    assert "work" in ids
    assert gateway.active_profile is not None
    assert gateway.active_profile.account_id == target

    # Exercise Sync Archive to Cloud button
    gateway.active_profile.archive_dir.mkdir(parents=True, exist_ok=True)
    (gateway.active_profile.archive_dir / "synced_note.md").write_text(
        "# Synced Archive Note",
        encoding="utf-8",
    )
    _click_button(page, "Sync Archive to Cloud")
    cloud_mirror: Path = context["cloud_mirror"]
    assert (cloud_mirror / "synced_note.md").is_file()
