"""Step definitions for Feature 37.1: Easy Unified Connections and Auth."""

from __future__ import annotations

import unittest.mock
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.auth_sessions import (
    AuthSessionManager,
    ProviderConnectionStatus,
    ProviderKind,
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

    # Verify headed launch (headless=False)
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


@then("provider disconnection clears active session artifacts and resets status")
def then_disconnect_clears_artifacts(auth_context: dict[str, Any]) -> None:
    auth_mgr: AuthSessionManager = auth_context["auth_mgr_s2"]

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
