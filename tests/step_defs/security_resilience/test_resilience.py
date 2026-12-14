"""BDD step definitions for ResilientExecutionEngine feature."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.services.resilience import ResilientExecutionEngine

scenarios("../../features/security_resilience/resilience.feature")

ERR_MSG_OS = "Transient disk error"
ERR_MSG_TIMEOUT = "Network timeout"


@given(
    parsers.parse("a resilient execution engine with max attempts {max_attempts:d}"),
    target_fixture="context",
)
def given_resilient_engine(max_attempts: int) -> dict[str, Any]:
    engine = ResilientExecutionEngine(
        max_attempts=max_attempts,
        min_delay=0.01,
        max_delay=0.05,
        retry_exceptions=(OSError, TimeoutError),
    )
    return {"engine": engine, "invocations": 0, "result": None, "exception": None}


@when(parsers.parse("a function fails {fail_count:d} times with OSError before succeeding"))
def when_fails_then_succeeds(context: dict[str, Any], fail_count: int) -> None:
    engine: ResilientExecutionEngine = context["engine"]

    def flaky_func() -> str:
        context["invocations"] += 1
        if context["invocations"] <= fail_count:
            raise OSError(ERR_MSG_OS)
        return "success"

    context["result"] = engine.execute(flaky_func)


@when(parsers.parse("a function fails {fail_count:d} times with TimeoutError"))
def when_fails_persistently(context: dict[str, Any], fail_count: int) -> None:
    engine: ResilientExecutionEngine = context["engine"]
    _ = fail_count

    def persistent_failing_func() -> str:
        context["invocations"] += 1
        raise TimeoutError(ERR_MSG_TIMEOUT)

    try:
        engine.execute(persistent_failing_func)
    except TimeoutError as exc:
        context["exception"] = exc


@then("the resilient execution engine should return the successful result")
def then_return_success(context: dict[str, Any]) -> None:
    assert context["result"] == "success"


@then(parsers.parse("total function invocations should equal {expected_count:d}"))
def then_invocations_equal(context: dict[str, Any], expected_count: int) -> None:
    assert context["invocations"] == expected_count


@then("a TimeoutError should be raised")
def then_timeout_error_raised(context: dict[str, Any]) -> None:
    assert context["exception"] is not None
    assert isinstance(context["exception"], TimeoutError)
