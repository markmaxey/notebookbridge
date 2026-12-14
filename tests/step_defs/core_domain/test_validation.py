import shutil
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import GatedRegistrationProfile
from notebookbridge.services.validation import PreflightValidator, ValidationResult

scenarios("../../features/core_domain/validation.feature")


class Usage(NamedTuple):
    total: int
    used: int
    free: int


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(parsers.parse('a GatedRegistrationProfile with email "{email}"'))
def given_profile_with_email(context: dict[str, Any], email: str) -> None:
    context["profile"] = GatedRegistrationProfile(
        name="Demo User",
        primary_email=email,
        secondary_email="user2@example.com",
    )


@when("PreflightValidator validates the profile")
def when_validate_profile(context: dict[str, Any]) -> None:
    validator = PreflightValidator()
    context["result"] = validator.validate_profile(context["profile"])


@then("the validation result should be successful")
def then_result_successful(context: dict[str, Any]) -> None:
    result: ValidationResult = context["result"]
    assert result.is_valid
    assert result.success
    assert len(result.errors) == 0


@given("disk space is less than 1.0 GB free")
def given_disk_space_low(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    context["disk_state"] = "low"
    mock_usage = Usage(total=100 * (1024**3), used=99 * (1024**3), free=int(0.5 * (1024**3)))
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: mock_usage)


@given("disk space is at least 1.0 GB free")
def given_disk_space_sufficient(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    context["disk_state"] = "sufficient"
    mock_usage = Usage(total=100 * (1024**3), used=50 * (1024**3), free=50 * (1024**3))
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: mock_usage)


@when("PreflightValidator checks environment health")
def when_check_environment_health(context: dict[str, Any]) -> None:
    validator = PreflightValidator()
    context["result"] = validator.check_environment_health()


@then("the validation result should fail with disk space error")
def then_result_fails_disk_space(context: dict[str, Any]) -> None:
    result: ValidationResult = context["result"]
    assert not result.is_valid
    assert not result.success
    assert len(result.errors) > 0
    assert any("disk space" in err.lower() for err in result.errors)


@when("PreflightValidator validates all system components")
def when_validate_all(context: dict[str, Any]) -> None:
    validator = PreflightValidator()
    context["result"] = validator.validate_all(profile=context.get("profile"))


@given(parsers.parse("an invalid minimum disk space threshold {threshold:f} GB"))
def given_invalid_disk_threshold(context: dict[str, Any], threshold: float) -> None:
    context["invalid_threshold"] = threshold


@when("PreflightValidator is initialized with the invalid threshold")
def when_init_invalid_threshold(context: dict[str, Any]) -> None:
    try:
        context["validator"] = PreflightValidator(min_disk_gb=context["invalid_threshold"])
    except ValidationError as exc:
        context["exception"] = exc


@then("a ValidationError should be raised for invalid disk space")
def then_validation_error_raised(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], ValidationError)


@given("a not-yet-created target state directory path")
def given_nonexistent_target_dir(context: dict[str, Any], tmp_path: Path) -> None:
    context["target_dir"] = tmp_path / "fresh_install" / "nested" / "state"


@when("PreflightValidator checks environment health for the target directory")
def when_check_environment_health_for_target(context: dict[str, Any]) -> None:
    validator = PreflightValidator(min_disk_gb=0.001)
    context["result"] = validator.check_environment_health(path=context["target_dir"])
