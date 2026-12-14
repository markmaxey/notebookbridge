from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.services.policy import EthicalCrawlingPolicy

scenarios("../../features/core_domain/policy.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(parsers.parse("an EthicalCrawlingPolicy configured with default delay {delay:f} seconds"))
def given_policy_with_delay(context: dict[str, Any], delay: float) -> None:
    context["policy"] = EthicalCrawlingPolicy(default_delay_seconds=delay)


@when(parsers.parse('querying the crawl delay for target URL "{url}"'))
def when_query_delay(context: dict[str, Any], url: str) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    context["delay"] = policy.get_crawl_delay(url)


@when(parsers.parse('querying the crawl delay for invalid URL "{url}"'))
def when_query_delay_invalid_url(context: dict[str, Any], url: str) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    try:
        context["delay"] = policy.get_crawl_delay(url)
    except ValidationError as exc:
        context["exception"] = exc


@then("a ValidationError should be raised for invalid URL")
def then_validation_error_raised_for_invalid_url(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], ValidationError)


@then(parsers.parse("the delay returned should be at least {min_delay:f} seconds"))
def then_delay_at_least(context: dict[str, Any], min_delay: float) -> None:
    delay: float = context["delay"]
    assert delay >= min_delay


@given(parsers.parse('an EthicalCrawlingPolicy with user agent "{user_agent}"'))
def given_policy_with_user_agent(context: dict[str, Any], user_agent: str) -> None:
    context["policy"] = EthicalCrawlingPolicy(user_agent=user_agent)


@when("headers are requested from the policy")
def when_get_headers(context: dict[str, Any]) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    context["headers"] = policy.get_headers()


@then(parsers.parse('the headers should include User-Agent "{user_agent}"'))
def then_headers_contain_user_agent(context: dict[str, Any], user_agent: str) -> None:
    headers: dict[str, str] = context["headers"]
    assert headers.get("User-Agent") == user_agent


@given(parsers.parse("an invalid default crawl delay {delay:f} seconds"))
def given_invalid_delay(context: dict[str, Any], delay: float) -> None:
    context["invalid_delay"] = delay


@when("an EthicalCrawlingPolicy is initialized with the invalid delay")
def when_init_policy_invalid_delay(context: dict[str, Any]) -> None:
    try:
        context["policy"] = EthicalCrawlingPolicy(default_delay_seconds=context["invalid_delay"])
    except ValidationError as exc:
        context["exception"] = exc


@then("a ValidationError should be raised for invalid crawl delay")
def then_validation_error_raised(context: dict[str, Any]) -> None:
    assert "exception" in context
    assert isinstance(context["exception"], ValidationError)


@when(parsers.parse('checking fetch permission for target URL "{url}"'))
def when_check_fetch_permission(context: dict[str, Any], url: str) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    context["can_fetch"] = policy.can_fetch(url)


@then("the fetch permission should be true")
def then_fetch_permission_true(context: dict[str, Any]) -> None:
    assert context["can_fetch"] is True


@then("the fetch permission should be false")
def then_fetch_permission_false(context: dict[str, Any]) -> None:
    assert context["can_fetch"] is False
