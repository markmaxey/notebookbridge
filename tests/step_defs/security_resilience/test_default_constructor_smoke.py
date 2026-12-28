"""1:1 pytest-bdd smoke tests for real default adapter constructors and missing binaries."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import OCREngineAdapter, OCREngineUnavailableError
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.gui.error_classification import is_recoverable_user_error

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/security_resilience/default_constructor_smoke.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "Real default PlaywrightNotebookLMGateway handles unauthenticated redirect cleanly",
)
def test_default_playwright_gateway_redirect() -> None:
    """Default PlaywrightNotebookLMGateway must construct and handle login redirects cleanly."""


@scenario(
    FEATURE_FILE,
    "Real default OCREngineAdapter degrades cleanly when Tesseract binary is unavailable",
)
def test_default_ocr_adapter_missing_binary() -> None:
    """Default OCREngineAdapter with missing Tesseract must raise recoverable error."""


class _FakeRedirectPage:
    """Minimal page stub simulating an unauthenticated Google login redirect."""

    def __init__(self) -> None:
        self.url = "https://accounts.google.com/v3/signin/identifier"

    def goto(self, _url: str, **_kwargs: Any) -> None:
        self.url = "https://accounts.google.com/v3/signin/identifier"

    def wait_for_load_state(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def wait_for_timeout(self, _ms: int) -> None:
        return None

    def is_closed(self) -> bool:
        return False

    def title(self) -> str:
        return "Sign in - Google Accounts"


@given("a real PlaywrightNotebookLMGateway constructed with default arguments")
def given_default_playwright_gateway(context: dict[str, Any]) -> None:
    gateway = PlaywrightNotebookLMGateway()
    context["gateway"] = gateway


@when("authenticate encounters a redirected unauthenticated Google login page")
def when_authenticate_hits_redirect(context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    gateway._page = _FakeRedirectPage()  # noqa: SLF001
    try:
        context["auth_result"] = gateway.authenticate(timeout_ms=50, headless=True)
        context["auth_exc"] = None
    except Exception as exc:  # noqa: BLE001
        context["auth_result"] = None
        context["auth_exc"] = exc


@then("authenticate returns False or raises a recoverable auth error without crashing")
def then_auth_redirect_handled_cleanly(context: dict[str, Any]) -> None:
    exc = context["auth_exc"]
    if exc is not None:
        assert is_recoverable_user_error(exc), f"Non-recoverable auth redirect error: {exc!r}"
    else:
        assert context["auth_result"] is False


@given("a real OCREngineAdapter constructed with default arguments where is_available is False")
def given_default_ocr_adapter_unavailable(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    adapter = OCREngineAdapter()
    monkeypatch.setattr(adapter, "is_available", lambda: False)
    sample = tmp_path / "sample.png"
    sample.write_bytes(b"\x89PNG\r\n\x1a\n")
    context["ocr_adapter"] = adapter
    context["sample_image"] = sample


@when("extract_text is called on a sample image file")
def when_extract_text_called(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["ocr_adapter"]
    try:
        adapter.extract_text(context["sample_image"])
        context["ocr_exc"] = None
    except OCREngineUnavailableError as exc:
        context["ocr_exc"] = exc


@then("OCREngineUnavailableError is raised and classified as recoverable")
def then_ocr_unavailable_is_recoverable(context: dict[str, Any]) -> None:
    exc = context["ocr_exc"]
    assert isinstance(exc, OCREngineUnavailableError)
    assert is_recoverable_user_error(exc) is True
