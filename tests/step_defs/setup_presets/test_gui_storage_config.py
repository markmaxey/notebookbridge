"""Step definitions for Feature 35: Desktop GUI Configurable Storage Workspace."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import GatedRegistrationProfile
from notebookbridge.gui.config import AppConfig
from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep
from notebookbridge.utils.diagnostics import sanitize_pii

scenarios("../../features/setup_presets/gui_storage_config.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a SetupWizardController instance at state storage configuration step")
def given_controller_at_state_storage(context: dict[str, Any]) -> None:
    controller = SetupWizardController()
    controller.current_step = WizardStep.STATE_STORAGE
    context["controller"] = controller


@when(
    parsers.parse(
        'configuring state directory "{state_dir}" and download directory "{download_dir}"'
    )
)
def when_configuring_directories(
    context: dict[str, Any], state_dir: str, download_dir: str
) -> None:
    controller: SetupWizardController = context["controller"]
    controller.update_config(state_dir=state_dir, downloads_dir=download_dir)
    context["state_dir"] = state_dir
    context["download_dir"] = download_dir


@then("the wizard should accept both directory paths and update configuration settings")
def then_wizard_accepts_directories(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    state_dir = context.get("state_dir", "/tmp/custom_state")  # noqa: S108
    download_dir = context.get("download_dir", "/tmp/custom_downloads")  # noqa: S108
    assert controller.state_dir == Path(state_dir)
    assert controller.downloads_dir == Path(download_dir)
    assert controller.state_file_path == Path(state_dir) / "state.json"
    assert controller.workspace_dir == Path(download_dir)


@given("a SetupWizardController instance with configured state and download directories")
def given_controller_with_configured_directories(context: dict[str, Any], tmp_path: Path) -> None:
    controller = SetupWizardController()
    controller.current_step = WizardStep.STATE_STORAGE
    state_dir = tmp_path / "custom_state"
    download_dir = tmp_path / "custom_downloads"
    controller.update_config(state_dir=state_dir, downloads_dir=download_dir)
    context["controller"] = controller
    context["state_dir"] = state_dir
    context["download_dir"] = download_dir


@when("validating state storage step")
def when_validating_state_storage(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    valid, msg = controller.validate_current_step()
    context["validation_result"] = (valid, msg)


@then(
    "write permissions for state directory and download directory should be verified successfully"
)
def then_write_permissions_verified(context: dict[str, Any]) -> None:
    valid, msg = context["validation_result"]
    assert valid, f"Directory validation failed: {msg}"
    controller: SetupWizardController = context["controller"]
    assert controller.state_dir.exists()
    assert controller.downloads_dir.exists()


@given(
    parsers.parse(
        'a completed WizardConfiguration with state file path "{state_file_path}" '
        'and workspace directory "{workspace_dir}"'
    )
)
def given_completed_wizard_config(
    context: dict[str, Any], state_file_path: str, workspace_dir: str
) -> None:
    profile = GatedRegistrationProfile(name="Test User", primary_email="user@example.com")
    config = WizardConfiguration(
        profile=profile,
        state_file_path=Path(state_file_path),
        workspace_dir=Path(workspace_dir),
    )
    context["config"] = config
    context["expected_state_file_path"] = state_file_path
    context["expected_workspace_dir"] = workspace_dir


@when("exporting configuration settings")
def when_exporting_config_settings(context: dict[str, Any]) -> None:
    config: WizardConfiguration = context["config"]
    context["exported"] = config.export_settings()


@then("state file path and download directory settings should match the configured paths")
def then_exported_settings_match(context: dict[str, Any]) -> None:
    exported: dict[str, Any] = context["exported"]
    expected_state_file_path = context["expected_state_file_path"]
    expected_workspace_dir = context["expected_workspace_dir"]
    assert Path(exported["state_file_path"]) == Path(expected_state_file_path)
    assert Path(exported["downloads_dir"]) == Path(expected_workspace_dir)


@given("raw AppConfig payloads with valid and invalid whisper_model_size values")
def given_raw_app_config_payloads(context: dict[str, Any]) -> None:
    context["payloads"] = {
        "invalid_huge": {"whisper_model_size": "huge"},
        "none_val": {"whisper_model_size": None, "gemini_api_key": None},
        "valid_small": {
            "whisper_model_size": "small",
            "gemini_api_key": "AIzaSyTestKey12345678901234",  # pragma: allowlist secret
        },
        "valid_medium_case": {"whisper_model_size": " MEDIUM ", "gemini_api_key": "  key-abc  "},
        "defaults": {},
    }


@when("AppConfig.from_dict is called on each payload")
def when_app_config_from_dict(context: dict[str, Any]) -> None:
    context["configs"] = {
        name: AppConfig.from_dict(payload) for name, payload in context["payloads"].items()
    }


@then('invalid or None whisper_model_size values should normalize to "base"')
def then_invalid_whisper_normalizes_to_base(context: dict[str, Any]) -> None:
    configs: dict[str, AppConfig] = context["configs"]
    assert configs["invalid_huge"].whisper_model_size == "base"
    assert configs["none_val"].whisper_model_size == "base"
    assert configs["none_val"].gemini_api_key == ""
    assert configs["defaults"].whisper_model_size == "base"
    assert configs["defaults"].gemini_api_key == ""


@then("valid whisper_model_size and gemini_api_key values should be preserved")
def then_valid_whisper_and_gemini_preserved(context: dict[str, Any]) -> None:
    configs: dict[str, AppConfig] = context["configs"]
    expected_key = "AIzaSyTestKey12345678901234"  # pragma: allowlist secret
    assert configs["valid_small"].whisper_model_size == "small"
    assert configs["valid_small"].gemini_api_key == expected_key
    assert configs["valid_medium_case"].whisper_model_size == "medium"
    assert configs["valid_medium_case"].gemini_api_key == "key-abc"  # pragma: allowlist secret
    serialized = configs["valid_small"].to_dict()
    assert serialized["whisper_model_size"] == "small"
    assert serialized["gemini_api_key"] == expected_key


@given("a log line containing a gemini_api_key secret")
def given_log_line_with_gemini_key(context: dict[str, Any]) -> None:
    context["sample_a"] = "AIzaSyDummyGeminiValue9876543210000"
    context["sample_b"] = "my-custom-gemini-value"
    context["log_line"] = (
        f'Saving config: "gemini_api_key": "{context["sample_a"]}", '
        f"gemini_api_key={context['sample_b']} and raw token {context['sample_a']}"
    )


@when("sanitize_pii is called on the log line")
def when_sanitize_pii_called(context: dict[str, Any]) -> None:
    context["sanitized"] = sanitize_pii(context["log_line"])


@then("the gemini_api_key secret value should be redacted")
def then_gemini_api_key_redacted(context: dict[str, Any]) -> None:
    sanitized: str = context["sanitized"]
    assert context["sample_a"] not in sanitized
    assert context["sample_b"] not in sanitized
    assert "[REDACTED_SECRET]" in sanitized
