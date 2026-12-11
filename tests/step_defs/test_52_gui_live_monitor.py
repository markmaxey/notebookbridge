"""Step definitions for Desktop GUI Non-Technical Wizard & System Tray Live Monitor."""

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration

scenarios("../features/52_gui_live_monitor.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a SetupWizardController initialized with default settings")
def given_default_controller(context: dict[str, Any]) -> None:
    progress_calls: list[float] = []

    def on_progress(pct: float) -> None:
        progress_calls.append(pct)

    controller = SetupWizardController()
    if hasattr(controller, "on_progress"):
        controller.on_progress = on_progress

    context["controller"] = controller
    context["progress_calls"] = progress_calls


@when(
    parsers.parse(
        'the user updates configuration with primary email "{email}" '
        'and state directory "{state_dir}"'
    )
)
def when_update_config(context: dict[str, Any], email: str, state_dir: str) -> None:
    controller: SetupWizardController = context["controller"]
    controller.update_config(primary_email=email, state_dir=state_dir)


@when("the user triggers the 1-click zero-PII config generator action")
def when_trigger_zero_pii_generator(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    # This will raise AttributeError or failure before implementation
    config = controller.generate_zero_pii_config()
    context["config"] = config


@then("a zero-PII configuration profile is created with valid paths")
def then_zero_pii_profile_created(context: dict[str, Any]) -> None:
    config: WizardConfiguration = context["config"]
    assert isinstance(config, WizardConfiguration)
    assert config.profile is not None
    assert config.state_dir is not None
    assert str(config.state_dir).endswith("state_test")


@then("the setup wizard reports progress bar completion at 100 percent")
def then_progress_bar_100_percent(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    progress_calls: list[float] = context["progress_calls"]
    assert getattr(controller, "progress_percent", 0.0) == 100.0
    assert 100.0 in progress_calls
