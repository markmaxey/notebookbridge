"""1:1 pytest-bdd steps for the shared GUI recoverable error classifier."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import OCREngineUnavailableError
from notebookbridge.domain.exceptions import UnsupportedFormatError, ValidationError
from notebookbridge.gui.error_classification import is_recoverable_user_error

FEATURE_FILE = "../../features/setup_presets/error_classification.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "Suppress bug-report escalation for known recoverable user conditions",
)
def test_suppress_bug_report_for_recoverable_conditions() -> None:
    """Recoverable user conditions must suppress global bug-report escalation."""


@scenario(
    FEATURE_FILE,
    "Escalate unexpected runtime exceptions to bug reporting",
)
def test_escalate_unexpected_exceptions() -> None:
    """Unexpected exceptions must still escalate to bug reporting."""


@scenario(
    FEATURE_FILE,
    "Suppress bug-report escalation for unsupported formats",
)
def test_suppress_bug_report_for_unsupported_format_errors() -> None:
    """Unsupported format errors must suppress bug-report escalation."""


@given("representative unsupported format exceptions")
def given_unsupported_format_exceptions(context: dict[str, Any]) -> None:
    context["exceptions"] = [
        UnsupportedFormatError("Unsupported format or extension: m4a"),
        ValidationError("Unsupported format or extension: xyz"),
    ]


@given(
    "representative recoverable user exceptions for OCR, auth redirect, legacy .doc skip, "
    "and cloud placeholders"
)
def given_recoverable_exceptions(context: dict[str, Any]) -> None:
    context["exceptions"] = [
        OCREngineUnavailableError("Tesseract OCR binary not found on PATH"),
        ValidationError("Sign-in cancelled or timed out before completing redirect"),
        ValidationError("Not authenticated: sign in to NotebookLM required"),
        ValidationError("Legacy .doc binary format is not supported; convert to .docx"),
        ValidationError("OneDrive cloud_placeholder file is not downloaded locally"),
        OSError("cloud placeholder dehydrated file"),
    ]


@given("an unexpected runtime exception unrelated to recoverable user conditions")
def given_unexpected_exception(context: dict[str, Any]) -> None:
    context["exceptions"] = [
        RuntimeError("Corrupt internal pipeline invariant at node 42"),
        KeyError("missing_unexpected_key"),
    ]


@when("each exception is classified by the shared error classifier")
@when("the exception is classified by the shared error classifier")
def when_classify_exceptions(context: dict[str, Any]) -> None:
    context["results"] = [(exc, is_recoverable_user_error(exc)) for exc in context["exceptions"]]


@then("every recoverable condition suppresses bug-report escalation")
def then_all_recoverable(context: dict[str, Any]) -> None:
    for exc, recoverable in context["results"]:
        assert recoverable is True, f"Expected recoverable=True for {exc!r}"


@then("bug-report escalation is not suppressed")
def then_not_suppressed(context: dict[str, Any]) -> None:
    for exc, recoverable in context["results"]:
        assert recoverable is False, f"Expected recoverable=False for {exc!r}"
