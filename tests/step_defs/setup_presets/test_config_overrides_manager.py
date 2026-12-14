from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

scenarios("../../features/setup_presets/config_overrides_manager.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a NotebookBridgeUniversalApp instance")
def given_universal_app(context: dict[str, Any]) -> None:
    context["app"] = NotebookBridgeUniversalApp(headless=True)


@when(parsers.parse('the user overrides the "{setting_key}" setting to {setting_value:d}'))
def when_override_int(context: dict[str, Any], setting_key: str, setting_value: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.update_config_override(setting_key, setting_value)


@when(parsers.parse('the user overrides the "{setting_key}" setting to "{setting_value}"'))
def when_override_str(context: dict[str, Any], setting_key: str, setting_value: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.update_config_override(setting_key, setting_value)


@then(parsers.parse('the active configuration should return "{setting_key}" as {expected_val:d}'))
def then_check_int_val(context: dict[str, Any], setting_key: str, expected_val: int) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value(setting_key) == expected_val


@then(parsers.parse('the active configuration should return "{setting_key}" as "{expected_val}"'))
def then_check_str_val(context: dict[str, Any], setting_key: str, expected_val: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value(setting_key) == expected_val


@given("a NotebookBridgeUniversalApp instance with custom settings overrides")
def given_app_custom_overrides(context: dict[str, Any]) -> None:
    app = NotebookBridgeUniversalApp(headless=True)
    app.update_config_override("max_words", 100000)
    context["app"] = app


@when('the user clicks "Reset to Defaults"')
def when_reset_defaults(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    app.reset_config_to_defaults()


@then("the active configuration should match system default parameters")
def then_check_defaults_restored(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_config_value("max_words") == 500000
