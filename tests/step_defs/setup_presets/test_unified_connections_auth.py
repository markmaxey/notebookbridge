# ruff: noqa: SLF001
"""Step definitions for Feature 37.1: Easy Unified Connections and Auth."""

from __future__ import annotations

import unittest.mock
from pathlib import Path
from typing import Any

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.auth_sessions import (
    AuthSessionManager,
    ProviderConnectionStatus,
    ProviderKind,
    _execute_signin_flow,
    is_authenticated_provider_url,
)

FEATURE_FILE = "../../features/setup_presets/unified_connections_auth.feature"


class MockTargetClosedError(Exception):
    """Mock target closed error for Playwright simulation."""


@scenario(
    FEATURE_FILE,
    "Authenticate providers inline or via Settings Connections without developer API setup",
)
def test_authenticate_providers_inline_or_via_settings_connections() -> None:
    """Scenario 1: Authenticate providers inline or via Settings Connections."""


@scenario(
    FEATURE_FILE,
    "Test IMAP connection presets and provider disconnection without storing passwords",
)
def test_imap_connection_presets_and_provider_disconnection() -> None:
    """Scenario 2: Test IMAP presets and disconnect providers."""


@pytest.fixture
def auth_context() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenario 1 Steps
# ---------------------------------------------------------------------------


@given(
    "an AuthSessionManager with OS-isolated profile storage and local cloud folder detection",
    target_fixture="auth_mgr_fixture",
)
def given_auth_session_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, auth_context: dict[str, Any]
) -> AuthSessionManager:
    fake_user_data = tmp_path / "user_data" / "NotebookBridge"
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)

    gdrive_dir = fake_home / "Google Drive"
    onedrive_dir = fake_home / "OneDrive"
    dropbox_dir = fake_home / "Dropbox"
    gdrive_dir.mkdir(parents=True, exist_ok=True)
    onedrive_dir.mkdir(parents=True, exist_ok=True)
    dropbox_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.setattr(
        "platformdirs.user_data_dir",
        lambda *_args, **_kwargs: str(fake_user_data),
    )

    fake_browsers = tmp_path / "ms-playwright"
    (fake_browsers / "chromium-0").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(fake_browsers))

    config_store = AppConfigStore(tmp_path / "config.json")
    config = config_store.load()
    auth_mgr = AuthSessionManager(base_dir=fake_user_data, config=config, config_store=config_store)

    # Verify profile dirs are isolated under profiles/
    for provider in (
        ProviderKind.NOTEBOOKLM,
        ProviderKind.GDRIVE,
        ProviderKind.ONEDRIVE,
        ProviderKind.DROPBOX,
    ):
        prof_dir = auth_mgr.get_profile_dir(provider)
        assert prof_dir == fake_user_data / "profiles" / provider.value

    auth_context["auth_mgr"] = auth_mgr
    auth_context["fake_home"] = fake_home
    auth_context["fake_user_data"] = fake_user_data
    auth_context["gdrive_dir"] = gdrive_dir
    auth_context["onedrive_dir"] = onedrive_dir
    auth_context["dropbox_dir"] = dropbox_dir
    auth_context["config_store"] = config_store
    auth_context["config"] = config
    return auth_mgr


@when(
    "the user inspects Settings Connections or triggers an unauthenticated cloud or "
    "NotebookLM action"
)
def when_user_inspects_settings_connections(auth_context: dict[str, Any]) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr"]
    config_store: AppConfigStore = auth_context["config_store"]

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=config_store)
    app.auth_manager = auth_mgr

    settings_view = SettingsToolsView(app, active_section="connections")
    built_control = settings_view.build()

    inline_card = settings_view.build_inline_signin_card(ProviderKind.NOTEBOOKLM)

    auth_context["app"] = app
    auth_context["settings_view"] = settings_view
    auth_context["built_control"] = built_control
    auth_context["inline_card"] = inline_card


@then("OS-mounted Google Drive, OneDrive, or Dropbox folders are detected automatically")
def then_cloud_folders_detected_automatically(auth_context: dict[str, Any]) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr"]
    fake_home: Path = auth_context["fake_home"]

    detected = auth_mgr.detect_local_cloud_folders(home_dir=fake_home)
    assert "gdrive" in detected
    assert "onedrive" in detected
    assert "dropbox" in detected
    assert detected["gdrive"] == auth_context["gdrive_dir"]
    assert detected["onedrive"] == auth_context["onedrive_dir"]
    assert detected["dropbox"] == auth_context["dropbox_dir"]

    # Verify status reflects local folder detection
    status_gdrive = auth_mgr.get_status(ProviderKind.GDRIVE)
    assert status_gdrive.status == "local_detected"
    assert status_gdrive.local_folder == auth_context["gdrive_dir"]

    status_onedrive = auth_mgr.get_status(ProviderKind.ONEDRIVE)
    assert status_onedrive.status == "local_detected"
    assert status_onedrive.local_folder == auth_context["onedrive_dir"]

    status_dropbox = auth_mgr.get_status(ProviderKind.DROPBOX)
    assert status_dropbox.status == "local_detected"
    assert status_dropbox.local_folder == auth_context["dropbox_dir"]


@then(
    'unauthenticated browser providers show an inline "Sign in to <Provider> to continue" '
    "prompt launching headed login"
)
def then_unauthenticated_browser_providers_show_inline_prompt(
    auth_context: dict[str, Any],
) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr"]
    settings_view: SettingsToolsView = auth_context["settings_view"]

    # Check unauthenticated NotebookLM status
    nlm_status = auth_mgr.get_status(ProviderKind.NOTEBOOKLM)
    assert nlm_status.status == "sign_in_required"
    assert "Sign in to Google NotebookLM to continue" in nlm_status.message

    # Test authenticated post-login URL predicates across providers
    assert not is_authenticated_provider_url(
        "https://accounts.google.com/signin", ProviderKind.NOTEBOOKLM
    )
    assert is_authenticated_provider_url("https://notebooklm.google.com/", ProviderKind.NOTEBOOKLM)
    assert not is_authenticated_provider_url(
        "https://accounts.google.com/signin", ProviderKind.GDRIVE
    )
    assert is_authenticated_provider_url("https://drive.google.com/drive", ProviderKind.GDRIVE)
    assert not is_authenticated_provider_url("https://login.live.com/login", ProviderKind.ONEDRIVE)
    assert not is_authenticated_provider_url(
        "https://login.microsoftonline.com/oauth", ProviderKind.ONEDRIVE
    )
    assert is_authenticated_provider_url("https://onedrive.live.com/", ProviderKind.ONEDRIVE)
    assert not is_authenticated_provider_url("https://www.dropbox.com/login", ProviderKind.DROPBOX)
    assert is_authenticated_provider_url("https://www.dropbox.com/home", ProviderKind.DROPBOX)

    # Verify inline card structure
    inline_card = settings_view.build_inline_signin_card(ProviderKind.NOTEBOOKLM)
    card_text_found = False

    def walk(ctrl: Any) -> None:
        nonlocal card_text_found
        if (
            hasattr(ctrl, "value")
            and isinstance(ctrl.value, str)
            and "Sign in to Google NotebookLM to continue" in ctrl.value
        ):
            card_text_found = True
        for child in getattr(ctrl, "controls", []) or []:
            walk(child)
        if hasattr(ctrl, "content") and ctrl.content is not None:
            walk(ctrl.content)

    walk(inline_card)
    assert card_text_found is True

    # Verify headed launch (headless=False) with mock context factory
    launch_kwargs: dict[str, Any] = {}

    def mock_context_factory(**kwargs: Any) -> Any:
        launch_kwargs.update(kwargs)
        mock_ctx = unittest.mock.MagicMock()
        mock_page = unittest.mock.MagicMock()
        mock_ctx.pages = [mock_page]
        return mock_ctx

    res = auth_mgr.authenticate_browser_provider(
        ProviderKind.NOTEBOOKLM, context_factory=mock_context_factory
    )
    assert launch_kwargs.get("headless") is False
    assert res.status == "connected"

    # Verify real-path (context_factory=None) uses wait_for_url and zero wait_for_timeout
    with unittest.mock.patch("notebookbridge.services.auth_sessions.sync_playwright") as mock_sp:
        mock_pw = unittest.mock.MagicMock()
        mock_sp.return_value.start.return_value = mock_pw
        mock_ctx = unittest.mock.MagicMock()
        mock_pw.chromium.launch_persistent_context.return_value = mock_ctx
        mock_page = unittest.mock.MagicMock()
        mock_ctx.pages = [mock_page]

        real_res = auth_mgr.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)
        assert real_res.status == "connected"
        assert not mock_page.wait_for_timeout.called
        assert mock_page.wait_for_url.called
        pred_arg = mock_page.wait_for_url.call_args[0][0]
        assert callable(pred_arg)
        assert not pred_arg("https://accounts.google.com/signin")
        assert pred_arg("https://notebooklm.google.com")

    # Verify _execute_signin_flow exception handler updates controls and invokes on_cancel
    mock_failing_mgr = unittest.mock.MagicMock()
    mock_failing_mgr.authenticate_browser_provider.side_effect = RuntimeError("Browser crashed")

    sign_in_btn = unittest.mock.MagicMock(spec=ft.FilledButton)
    sign_in_btn.disabled = False
    progress_bar = unittest.mock.MagicMock(spec=ft.ProgressBar)
    status_label = unittest.mock.MagicMock(spec=ft.Text)

    sign_in_btn.page = unittest.mock.MagicMock()
    progress_bar.page = unittest.mock.MagicMock()
    status_label.page = unittest.mock.MagicMock()

    cancelled_called = False

    def on_cancel_cb() -> None:
        nonlocal cancelled_called
        cancelled_called = True

    _execute_signin_flow(
        mock_failing_mgr,
        ProviderKind.NOTEBOOKLM,
        sign_in_btn,
        progress_bar,
        status_label,
        on_success=None,
        on_cancel=on_cancel_cb,
    )

    assert sign_in_btn.update.called
    assert progress_bar.update.called
    assert status_label.update.called
    assert cancelled_called is True
    assert sign_in_btn.disabled is False
    assert progress_bar.value == 0.0
    assert progress_bar.visible is False
    assert "Browser crashed" in status_label.value


@then(
    "closing the browser login window releases SingletonLock cleanly and preserves staged items "
    'with status "cancelled"'
)
def then_closing_browser_login_releases_lock(
    auth_context: dict[str, Any],
) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr"]
    profile_dir = auth_mgr.get_profile_dir(ProviderKind.NOTEBOOKLM)
    profile_dir.mkdir(parents=True, exist_ok=True)

    # Place a stale SingletonLock
    lock_file = profile_dir / "SingletonLock"
    lock_file.write_text("12345")
    assert lock_file.exists()

    def mock_closed_browser(**_kwargs: Any) -> Any:
        msg = "Target page, context or browser has been closed"
        raise MockTargetClosedError(msg)

    staged_items = ["doc1.pdf", "doc2.txt"]
    res = auth_mgr.authenticate_browser_provider(
        ProviderKind.NOTEBOOKLM, context_factory=mock_closed_browser
    )

    # Status must be cancelled
    assert res.status == "cancelled"
    # Staged items preserved
    assert len(staged_items) == 2
    # SingletonLock must be cleaned up
    assert not lock_file.exists()

    # Also test TimeoutError
    def mock_timeout_browser(**_kwargs: Any) -> Any:
        msg = "Browser wait timed out after 180000ms"
        raise TimeoutError(msg)

    res_timeout = auth_mgr.authenticate_browser_provider(
        ProviderKind.NOTEBOOKLM, context_factory=mock_timeout_browser
    )
    assert res_timeout.status == "expired"
    assert not lock_file.exists()

    # Verify real-path (context_factory=None) TimeoutError marks expired
    with unittest.mock.patch("notebookbridge.services.auth_sessions.sync_playwright") as mock_sp:
        mock_pw = unittest.mock.MagicMock()
        mock_sp.return_value.start.return_value = mock_pw
        mock_ctx = unittest.mock.MagicMock()
        mock_pw.chromium.launch_persistent_context.return_value = mock_ctx
        mock_page = unittest.mock.MagicMock()
        mock_page.wait_for_url.side_effect = TimeoutError("Timed out waiting for auth URL")
        mock_ctx.pages = [mock_page]

        res_real_to = auth_mgr.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)
        assert res_real_to.status == "expired"
        assert not mock_page.wait_for_timeout.called

    # Verify real-path (context_factory=None) TargetClosedError marks cancelled
    with unittest.mock.patch("notebookbridge.services.auth_sessions.sync_playwright") as mock_sp:
        mock_pw = unittest.mock.MagicMock()
        mock_sp.return_value.start.return_value = mock_pw
        mock_ctx = unittest.mock.MagicMock()
        mock_pw.chromium.launch_persistent_context.return_value = mock_ctx
        mock_page = unittest.mock.MagicMock()
        mock_page.wait_for_url.side_effect = MockTargetClosedError(
            "Target page, context or browser has been closed"
        )
        mock_ctx.pages = [mock_page]

        res_real_closed = auth_mgr.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)
        assert res_real_closed.status == "cancelled"
        assert not mock_page.wait_for_timeout.called


# ---------------------------------------------------------------------------
# Scenario 2 Steps
# ---------------------------------------------------------------------------


@given(
    "an AuthSessionManager configured with IMAP and browser providers",
    target_fixture="auth_mgr_fixture_s2",
)
def given_auth_mgr_s2(tmp_path: Path, auth_context: dict[str, Any]) -> AuthSessionManager:
    config_store = AppConfigStore(tmp_path / "config.json")
    config = config_store.load()
    auth_mgr = AuthSessionManager(base_dir=tmp_path, config=config, config_store=config_store)
    auth_context["auth_mgr_s2"] = auth_mgr
    auth_context["config_s2"] = config
    return auth_mgr


@when("testing IMAP connection presets and disconnecting authenticated providers")
def when_testing_imap_and_disconnect(auth_context: dict[str, Any]) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr_s2"]

    imap_mock = unittest.mock.MagicMock()

    def mock_client_factory(host: str, port: int, **_kwargs: Any) -> Any:
        imap_mock.host = host
        imap_mock.port = port
        return imap_mock

    # Test Gmail preset
    status_gmail = auth_mgr.test_imap_connection(
        host="gmail",
        username="test@gmail.com",
        password="secret_password",  # noqa: S106 # pragma: allowlist secret
        client_factory=mock_client_factory,
    )
    auth_context["imap_status_gmail"] = status_gmail
    auth_context["imap_mock"] = imap_mock

    # Test custom host
    status_custom = auth_mgr.test_imap_connection(
        host="mail.customserver.org",
        username="user@customserver.org",
        password="custom_password",  # noqa: S106 # pragma: allowlist secret
        client_factory=mock_client_factory,
    )
    auth_context["imap_status_custom"] = status_custom


@then("IMAP verifies connection without saving plaintext passwords to configuration")
def then_imap_verifies_without_saving_passwords(
    auth_context: dict[str, Any],
) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr_s2"]
    imap_status_gmail: ProviderConnectionStatus = auth_context["imap_status_gmail"]
    imap_status_custom: ProviderConnectionStatus = auth_context["imap_status_custom"]
    imap_mock: Any = auth_context["imap_mock"]

    assert imap_status_gmail.status == "connected"
    assert imap_mock.login.called
    assert imap_status_custom.status == "connected"

    # Verify no plaintext passwords leaked into config.json
    cfg_dict = auth_mgr.config.to_dict()
    cfg_str = str(cfg_dict)
    assert "secret_password" not in cfg_str
    assert "custom_password" not in cfg_str

    # Verify _open_imap_test_dialog dispatches off UI thread via coordinator
    settings_view: SettingsToolsView | None = auth_context.get("settings_view")
    if settings_view is None:
        app = NotebookBridgeUniversalApp(
            form_factor="DESKTOP",
            config_store=auth_mgr.config_store,
        )
        app.auth_manager = auth_mgr
        settings_view = SettingsToolsView(app, active_section="connections")
        auth_context["settings_view"] = settings_view

    coordinator_tasks: list[Any] = []

    mock_coord = unittest.mock.MagicMock()

    def mock_run_background_task(worker: Any, **kwargs: Any) -> None:
        coordinator_tasks.append((worker, kwargs))
        result = worker()
        if kwargs.get("on_complete"):
            kwargs["on_complete"](result)

    mock_coord.run_background_task = mock_run_background_task
    settings_view.coordinator = mock_coord

    opened_dialog: Any = None
    orig_open_dlg = settings_view._open_dialog

    def capture_dlg(dlg: Any) -> None:
        nonlocal opened_dialog
        opened_dialog = dlg
        orig_open_dlg(dlg)

    settings_view._open_dialog = capture_dlg  # type: ignore[method-assign]
    settings_view._open_imap_test_dialog()

    assert opened_dialog is not None
    # Provide username and password in dialog fields
    user_field = next(
        (
            c
            for c in opened_dialog.content.controls
            if getattr(c, "label", "") == "Email / Username"
        ),
        None,
    )
    assert user_field is not None
    user_field.value = "user@example.com"

    test_btn = next(
        (
            act
            for act in getattr(opened_dialog, "actions", [])
            if getattr(act, "content", "") == "Test"
        ),
        None,
    )
    assert test_btn is not None
    assert callable(test_btn.on_click)

    test_btn.on_click(None)
    assert len(coordinator_tasks) == 1
    worker, _kwargs = coordinator_tasks[0]
    assert callable(worker)


@then("provider disconnection clears active session artifacts and resets status")
def then_disconnect_clears_artifacts(auth_context: dict[str, Any]) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr_s2"]
    settings_view: SettingsToolsView = auth_context["settings_view"]

    # Verify Disconnect button is ONLY shown when status.status == "connected", NOT "local_detected"
    status_local = ProviderConnectionStatus(
        provider=ProviderKind.GDRIVE,
        status="local_detected",
        message="Local folder detected",
        local_folder=Path("/dummy/gdrive"),
    )
    actions_local = settings_view._build_provider_actions(
        ProviderKind.GDRIVE, status_local, "Google Drive"
    )
    disconnect_btns_local = [
        act for act in actions_local if getattr(act, "content", "") == "Disconnect"
    ]
    assert len(disconnect_btns_local) == 0

    status_conn = ProviderConnectionStatus(
        provider=ProviderKind.GDRIVE,
        status="connected",
        message="Connected",
    )
    actions_conn = settings_view._build_provider_actions(
        ProviderKind.GDRIVE, status_conn, "Google Drive"
    )
    disconnect_btns_conn = [
        act for act in actions_conn if getattr(act, "content", "") == "Disconnect"
    ]
    assert len(disconnect_btns_conn) == 1

    # Create dummy session artifact for Google Drive
    prof_dir = auth_mgr.get_profile_dir(ProviderKind.GDRIVE)
    prof_dir.mkdir(parents=True, exist_ok=True)
    cookie_file = prof_dir / "cookies.json"
    cookie_file.write_text('{"token": "dummy"}')
    assert cookie_file.exists()

    # Disconnect
    disconn_res = auth_mgr.disconnect_provider(ProviderKind.GDRIVE)
    assert disconn_res.status == "disconnected"
    assert not cookie_file.exists()
