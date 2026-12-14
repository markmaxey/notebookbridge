"""BDD step definitions and unit tests for Subprocess Execution Guard."""

import io
import sys
import time
from typing import Any
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw
from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.adapters.ocr_engine import OCREngineAdapter, OCRExtractionError
from notebookbridge.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
    SubprocessTimeoutError,
)

FEATURE_FILE = "../../features/security_resilience/subprocess_guard.feature"


def create_sample_image_bytes() -> bytes:
    """Create a simple in-memory image with text rendered."""
    img = Image.new("RGB", (200, 50), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), "Hello World", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(
    parsers.parse("a SubprocessGuard instance with a {timeout:d} second default timeout"),
    target_fixture="context",
)
def given_guard_with_timeout(timeout: int) -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=float(timeout))}


@given("a SubprocessGuard instance with a 0.1 second default timeout", target_fixture="context")
def given_guard_small_timeout() -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=0.1)}


@given("a SubprocessGuard instance", target_fixture="context")
def given_default_guard() -> dict[str, Any]:
    return {"guard": SubprocessGuard()}


@when(parsers.parse('running a fast command "{cmd}"'))
def when_run_fast_command(context: dict[str, Any], cmd: str) -> None:
    guard: SubprocessGuard = context["guard"]
    cmd_args = [sys.executable, "-c", "print('hello')"] if cmd == "echo hello" else cmd.split()
    context["result"] = guard.run(cmd_args, text=True)


@then(
    parsers.parse('the command execution should succeed and return output containing "{expected}"')
)
def then_verify_command_output(context: dict[str, Any], expected: str) -> None:
    result = context["result"]
    assert result.returncode == 0
    assert expected in result.stdout


@when("running a command that sleeps for 2 seconds")
def when_run_slow_command(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    cmd_args = [sys.executable, "-c", "import time; time.sleep(2)"]
    try:
        guard.run(cmd_args, timeout=0.1)
    except Exception as exc:  # noqa: BLE001
        context["exception"] = exc


@then("it should raise a SubprocessTimeoutError indicating the timeout threshold")
def then_verify_timeout_error(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, SubprocessTimeoutError)
    assert exc.timeout == 0.1


@when("running a command that exits with a non-zero exit status")
def when_run_failing_command(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    cmd_args = [sys.executable, "-c", "import sys; sys.exit(1)"]
    try:
        guard.run(cmd_args)
    except Exception as exc:  # noqa: BLE001
        context["exception"] = exc


@then("it should raise a SubprocessExecutionError containing exit status details")
def then_verify_execution_error(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, SubprocessExecutionError)
    assert exc.returncode == 1


@when("attempting to execute a non-existent command binary")
def when_run_non_existent_binary(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    try:
        guard.run(["non_existent_binary_xyz_123"])
    except Exception as exc:  # noqa: BLE001
        context["exception"] = exc


@then("it should raise a SubprocessExecutionError")
def then_verify_non_existent_error(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, SubprocessExecutionError)


@given("an OCREngineAdapter with a 0.1 second timeout budget", target_fixture="context")
def given_ocr_adapter_small_timeout() -> dict[str, Any]:
    guard = SubprocessGuard(default_timeout=0.1)
    adapter = OCREngineAdapter(subprocess_guard=guard, default_timeout=0.1)
    return {"adapter": adapter, "image_bytes": create_sample_image_bytes()}


@when("extract_text is called on a mock OCR operation that hangs for 1 second")
def when_extract_text_hangs(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    image_bytes = context["image_bytes"]

    def slow_ocr(*_args: Any, **_kwargs: Any) -> str:
        time.sleep(1)
        return "slow text"

    with (
        patch.object(adapter, "is_available", return_value=True),
        patch("pytesseract.image_to_string", side_effect=slow_ocr),
    ):
        try:
            adapter.extract_text(image_bytes, timeout=0.1)
        except Exception as exc:  # noqa: BLE001
            context["exception"] = exc


@then("it should raise OCRExtractionError wrapping SubprocessTimeoutError")
def then_verify_ocr_timeout_error(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, OCRExtractionError)
    assert exc.__cause__ is not None
    assert isinstance(exc.__cause__, SubprocessTimeoutError)


# Edge Case BDD Scenarios


@scenario(
    FEATURE_FILE,
    "Rejecting non-positive default_timeout values when constructing SubprocessGuard",
)
def test_subprocess_guard_invalid_timeout() -> None:
    """Scenario: Non-positive default_timeout raises ValueError."""


@scenario(
    FEATURE_FILE,
    "Executing a fast callable via run_func returns its result",
)
def test_subprocess_guard_run_func_success() -> None:
    """Scenario: run_func returns computed result."""


@scenario(
    FEATURE_FILE,
    "Enforcing timeout limits on a slow callable via run_func",
)
def test_subprocess_guard_run_func_timeout() -> None:
    """Scenario: run_func enforces timeout."""


@scenario(
    FEATURE_FILE,
    "Translating failing callable OS errors into SubprocessExecutionError",
)
def test_subprocess_guard_run_func_execution_error() -> None:
    """Scenario: run_func wraps OS errors into SubprocessExecutionError."""


@given("invalid default_timeout values of 0 and -5.0", target_fixture="context")
def given_invalid_timeouts() -> dict[str, Any]:
    return {"invalid_timeouts": [0, -5.0]}


@when("constructing SubprocessGuard with non-positive timeouts")
def when_constructing_with_invalid_timeouts(context: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for val in context["invalid_timeouts"]:
        try:
            SubprocessGuard(default_timeout=val)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    context["errors"] = errors


@then("ValueError should be raised indicating default_timeout must be positive")
def then_verify_invalid_timeout_errors(context: dict[str, Any]) -> None:
    errors: list[Exception] = context["errors"]
    assert len(errors) == 2
    for exc in errors:
        assert isinstance(exc, ValueError)
        assert "default_timeout must be positive" in str(exc)


@given("a SubprocessGuard instance with a 5.0 second timeout", target_fixture="context")
def given_guard_5s() -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=5.0)}


@when("invoking run_func with an addition callable")
def when_invoking_run_func_add(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    context["result"] = guard.run_func(lambda x, y: x + y, 2, 3)


@then("run_func should return the computed sum")
def then_verify_run_func_sum(context: dict[str, Any]) -> None:
    assert context["result"] == 5


@given(
    "a SubprocessGuard instance with a 0.1 second timeout for run_func", target_fixture="context"
)
def given_guard_01s_run_func() -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=0.1)}


@when("invoking run_func on a callable that sleeps for 1 second")
def when_invoking_slow_run_func(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]

    def slow_fn() -> None:
        time.sleep(1)

    try:
        guard.run_func(slow_fn, timeout=0.1)
    except Exception as exc:  # noqa: BLE001
        context["exception"] = exc


@then("SubprocessTimeoutError should be raised with timeout 0.1")
def then_verify_run_func_timeout(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, SubprocessTimeoutError)
    assert exc.timeout == 0.1


@given(
    "a SubprocessGuard instance with a 5.0 second timeout for failing callables",
    target_fixture="context",
)
def given_guard_5s_failing() -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=5.0)}


@when("invoking run_func on a callable that raises OSError")
def when_invoking_failing_run_func(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]

    def failing_fn() -> None:
        msg = "Permission denied"
        raise OSError(msg)

    try:
        guard.run_func(failing_fn)
    except Exception as exc:  # noqa: BLE001
        context["exception"] = exc


@then("SubprocessExecutionError should be raised containing the error message")
def then_verify_run_func_execution_error(context: dict[str, Any]) -> None:
    exc = context.get("exception")
    assert isinstance(exc, SubprocessExecutionError)
    assert "Permission denied" in str(exc)


scenarios(FEATURE_FILE)
