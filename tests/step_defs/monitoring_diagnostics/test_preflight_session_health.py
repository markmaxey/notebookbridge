"""BDD step definitions for Fast Preflight Session Health Checker & System Tray Warning."""

import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.tray_scheduler import SystemTrayAdapter, TrayScheduler
from notebookbridge.services.validation import PreflightValidator

scenarios("../../features/monitoring_diagnostics/preflight_session_health.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a PreflightValidator instance and a user data directory with valid session credentials")
def validator_valid_session(
    context: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context["validator"] = PreflightValidator()
    user_data_dir = tmp_path / "playwright_user_data"
    user_data_dir.mkdir(parents=True, exist_ok=True)
    cookies_file = user_data_dir / "cookies.json"
    cookies_file.write_text('[{"name": "SID", "value": "valid_session_cookie"}]', encoding="utf-8")
    context["user_data_dir"] = str(user_data_dir)

    def mock_get(self: Any, url: str, **kwargs: Any) -> httpx.Response:
        _ = self
        cookies = kwargs.get("cookies")
        assert cookies == {"SID": "valid_session_cookie"}
        return httpx.Response(status_code=200, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", mock_get)


@given(
    "a PreflightValidator instance and a user data directory with expired credentials returning"
    " 302 login redirect"
)
def validator_expired_session(
    context: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context["validator"] = PreflightValidator()
    user_data_dir = tmp_path / "playwright_user_data"
    user_data_dir.mkdir(parents=True, exist_ok=True)
    context["user_data_dir"] = str(user_data_dir)

    def mock_get(self: Any, url: str, **kwargs: Any) -> httpx.Response:
        _ = (self, kwargs)
        headers = {"location": "https://accounts.google.com/ServiceLogin"}
        return httpx.Response(status_code=302, headers=headers, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", mock_get)


@when("check_google_session is invoked with a timeout threshold of 0.5 seconds")
def invoke_check_google_session(context: dict[str, Any]) -> None:
    validator: PreflightValidator = context["validator"]
    user_dir = context["user_data_dir"]
    start_time = time.perf_counter()
    result = validator.check_google_session(user_data_dir=user_dir, timeout=0.5)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    context["result"] = result
    context["elapsed_ms"] = elapsed_ms


@then("the preflight check returns True within less than 500 milliseconds")
def verify_preflight_returns_true(context: dict[str, Any]) -> None:
    assert context["result"] is True
    assert context["elapsed_ms"] < 500.0


@then("the preflight check returns False")
def verify_preflight_returns_false(context: dict[str, Any]) -> None:
    assert context["result"] is False


@given("a SystemTrayAdapter with a registered desktop notification handler")
def system_tray_with_handler(context: dict[str, Any]) -> None:
    notifications: list[tuple[str, str]] = []

    def notification_handler(title: str, message: str) -> None:
        notifications.append((title, message))

    scheduler = TrayScheduler()
    tray_adapter = SystemTrayAdapter(scheduler=scheduler, notification_handler=notification_handler)
    context["tray_adapter"] = tray_adapter
    context["notifications"] = notifications


@when("notify_session_expired is called after detecting an expired Google session")
def call_notify_session_expired(context: dict[str, Any]) -> None:
    tray_adapter: SystemTrayAdapter = context["tray_adapter"]
    tray_adapter.notify_session_expired()


@then("the system tray notification handler receives a session expired warning title and message")
def verify_notification_received(context: dict[str, Any]) -> None:
    notifications: list[tuple[str, str]] = context["notifications"]
    assert len(notifications) == 1
    title, message = notifications[0]
    assert "Session Expired" in title
    assert "auth" in message or "expired" in message.lower()
