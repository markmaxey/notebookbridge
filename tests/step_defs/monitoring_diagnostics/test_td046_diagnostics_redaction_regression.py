"""BDD regression tests for TD-046 prefix-free secret redaction in diagnostics."""

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.utils.diagnostics import sanitize_pii

FEATURE_FILE = (
    "../../features/monitoring_diagnostics/td046_diagnostics_redaction_regression.feature"
)


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "Sanitizer redacts prefix-free OpenAI API keys")
def test_sanitizer_redacts_prefix_free_openai_keys() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts prefix-free Gemini API keys")
def test_sanitizer_redacts_prefix_free_gemini_keys() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts prefix-free GitHub personal access tokens")
def test_sanitizer_redacts_prefix_free_github_tokens() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts Authorization Bearer headers")
def test_sanitizer_redacts_authorization_bearer_headers() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts credentialed URLs without leaking credentials")
def test_sanitizer_redacts_credentialed_urls() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer preserves benign identifiers, metrics, and plain URLs")
def test_sanitizer_preserves_benign_text() -> None:
    pass


@given(parsers.parse('raw diagnostics text containing bare OpenAI keys "{key1}" and "{key2}"'))
def given_bare_openai_keys(context: dict[str, Any], key1: str, key2: str) -> None:
    context["raw"] = f"Provider failed with {key1} and fallback {key2}"


@given(parsers.parse('raw diagnostics text containing bare Gemini key "{key}"'))
def given_bare_gemini_key(context: dict[str, Any], key: str) -> None:
    context["raw"] = f"Gemini error referencing {key} in request trace"


@given(parsers.parse('raw diagnostics text containing bare GitHub token "{token}"'))
def given_bare_github_token(context: dict[str, Any], token: str) -> None:
    context["raw"] = f"GitHub clone error using {token}"


@given(parsers.parse('raw diagnostics text containing header "{header}"'))
def given_authorization_header(context: dict[str, Any], header: str) -> None:
    context["raw"] = f"HTTP request failed with header {header}"


@given(parsers.parse('raw diagnostics text containing credentialed URLs "{url1}" and "{url2}"'))
def given_credentialed_urls(context: dict[str, Any], url1: str, url2: str) -> None:
    context["raw"] = f"Failed to fetch {url1} and mirror {url2}"


@given(parsers.parse('raw diagnostics text containing "{part1}", "{part2}", and "{part3}"'))
def given_benign_text(context: dict[str, Any], part1: str, part2: str, part3: str) -> None:
    context["raw"] = f"Worker {part1} reported normal {part2} from {part3}"


@when("I run sanitize_pii on the diagnostics text")
def when_run_sanitize_pii(context: dict[str, Any]) -> None:
    context["sanitized"] = sanitize_pii(context["raw"])


@then(parsers.parse('the sanitized output should not contain "{secret}"'))
def then_output_excludes(context: dict[str, Any], secret: str) -> None:
    assert secret not in context["sanitized"], f"Secret leaked in output: {context['sanitized']!r}"


@then(parsers.parse('the sanitized output should contain "{expected}"'))
def then_output_contains(context: dict[str, Any], expected: str) -> None:
    assert expected in context["sanitized"], (
        f"Expected {expected!r} in output: {context['sanitized']!r}"
    )
