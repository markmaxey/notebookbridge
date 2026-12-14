from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep

scenarios("../../features/setup_presets/gui_wizard.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a new SetupWizardController instance")
def given_new_controller(context: dict[str, Any]) -> None:
    controller = SetupWizardController()
    context["controller"] = controller


@when(parsers.parse('setting primary account "{primary}" and secondary account "{secondary}"'))
def when_setting_accounts(context: dict[str, Any], primary: str, secondary: str) -> None:
    controller: SetupWizardController = context["controller"]
    controller.next_step()  # Move from WELCOME to ACCOUNT_CREDENTIALS
    controller.update_config(primary_email=primary, secondary_email=secondary, name="Test User")


@then("the current step validation should succeed and allow advancing to state directory setup")
def then_advancing_to_state_setup(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    valid, err = controller.validate_current_step()
    assert valid, f"Validation failed: {err}"
    advanced = controller.next_step()
    assert advanced
    assert controller.current_step == WizardStep.STATE_STORAGE


@given("a SetupWizardController instance at user registration step")
def given_controller_at_registration(context: dict[str, Any]) -> None:
    controller = SetupWizardController()
    controller.current_step = WizardStep.ACCOUNT_CREDENTIALS
    context["controller"] = controller


@when(parsers.parse('setting primary account "{primary}"'))
def when_setting_primary_email(context: dict[str, Any], primary: str) -> None:
    controller: SetupWizardController = context["controller"]
    controller.update_config(primary_email=primary, name="Test User")


@then("validating current step should fail with an invalid email error message")
def then_validation_fails_email(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    valid, err = controller.validate_current_step()
    assert not valid
    assert "email" in err.lower()


@given("a fully configured SetupWizardController with valid state path and credentials")
def given_fully_configured_controller(context: dict[str, Any], tmp_path: Path) -> None:
    controller = SetupWizardController()
    state_file = tmp_path / "state.json"
    controller.update_config(
        name="Test User",
        primary_email="user@example.com",
        secondary_email="user2@example.com",
        state_file_path=state_file,
        workspace_dir=tmp_path,
    )
    context["controller"] = controller


@when("setup is completed")
def when_setup_completed(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    context["config"] = controller.complete_setup()


@then("it should return a valid WizardConfiguration object and report setup finished")
def then_returns_valid_wizard_config(context: dict[str, Any]) -> None:
    config: WizardConfiguration = context["config"]
    controller: SetupWizardController = context["controller"]
    assert isinstance(config, WizardConfiguration)
    assert config.profile.primary_email == "user@example.com"
    assert controller.current_step == WizardStep.COMPLETE
