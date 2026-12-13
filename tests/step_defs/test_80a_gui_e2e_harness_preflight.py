"""Tier 1 BDD tests for GUI E2E preflight policy and ephemeral subprocess lifecycle."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from _pytest.outcomes import Failed, Skipped
from pytest_bdd import given, parsers, scenarios, then, when

if TYPE_CHECKING:
    from types import ModuleType

scenarios("../features/80a_gui_e2e_harness_preflight.feature")

_CONFTEST_PATH = Path(__file__).resolve().parents[1] / "e2e" / "gui" / "conftest.py"


def _load_gui_conftest() -> ModuleType:
    if not _CONFTEST_PATH.is_file():
        msg = f"Missing GUI E2E conftest module at {_CONFTEST_PATH}"
        raise FileNotFoundError(msg)
    spec = importlib.util.spec_from_file_location("tests_e2e_gui_conftest", _CONFTEST_PATH)
    if spec is None or spec.loader is None:
        msg = f"Unable to create module spec for {_CONFTEST_PATH}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_fake_config(markexpr: str) -> Any:
    return SimpleNamespace(getoption=lambda opt: markexpr if opt == "-m" else None)


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@given("the E2E GUI conftest module and a failing Chromium launch probe")
def given_conftest_and_failing_probe(context: dict[str, Any]) -> None:
    context["conftest"] = _load_gui_conftest()

    def _failing_probe() -> None:
        msg = "Connection closed while reading from the driver (libatomic.so.1 missing)"
        raise RuntimeError(msg)

    context["probe_fn"] = _failing_probe


@given("the E2E GUI conftest module and a succeeding Chromium launch probe")
def given_conftest_and_succeeding_probe(context: dict[str, Any]) -> None:
    context["conftest"] = _load_gui_conftest()
    context["probe_fn"] = lambda: None


@when(
    parsers.re(
        r'^check_chromium_e2e_readiness runs with CI "(?P<ci_val>[^"]*)" '
        r'and marker expression "(?P<markexpr>[^"]*)"$'
    )
)
def when_run_preflight(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    ci_val: str,
    markexpr: str,
) -> None:
    mod: ModuleType = context["conftest"]
    probe_fn = context["probe_fn"]
    if ci_val:
        monkeypatch.setenv("CI", ci_val)
    else:
        monkeypatch.delenv("CI", raising=False)

    fake_cfg = _make_fake_config(markexpr)
    context["outcome"] = "passed"
    context["message"] = ""
    try:
        mod.check_chromium_e2e_readiness(fake_cfg, probe_fn=probe_fn)
    except Failed as exc:
        context["outcome"] = "failed"
        context["message"] = str(exc.msg if hasattr(exc, "msg") else exc)
    except Skipped as exc:
        context["outcome"] = "skipped"
        context["message"] = str(exc.msg if hasattr(exc, "msg") else exc)


@then(
    parsers.parse('preflight should fail pytest with diagnostic mentioning "{text1}" and "{text2}"')
)
def then_preflight_failed(context: dict[str, Any], text1: str, text2: str) -> None:
    assert context["outcome"] == "failed"
    assert text1 in context["message"]
    assert text2 in context["message"]


@then(
    parsers.parse('preflight should skip pytest with diagnostic mentioning "{text1}" and "{text2}"')
)
def then_preflight_skipped(context: dict[str, Any], text1: str, text2: str) -> None:
    assert context["outcome"] == "skipped"
    assert text1 in context["message"]
    assert text2 in context["message"]


@then("preflight should pass without skipping or failing")
def then_preflight_passed(context: dict[str, Any]) -> None:
    assert context["outcome"] == "passed"


@given("the E2E GUI conftest module with ephemeral port allocator")
def given_conftest_with_port_allocator(context: dict[str, Any]) -> None:
    context["conftest"] = _load_gui_conftest()


@when('launching real "gui --web --no-browser" and "web-dashboard --no-browser" subprocesses')
def when_launch_real_subprocesses(context: dict[str, Any]) -> None:
    mod: ModuleType = context["conftest"]
    flet_port: int = mod._allocate_free_port()  # noqa: SLF001
    dash_port: int = mod._allocate_free_port()  # noqa: SLF001
    assert flet_port > 0
    assert dash_port > 0
    assert flet_port != dash_port

    flet_url = f"http://127.0.0.1:{flet_port}"
    dash_url = f"http://127.0.0.1:{dash_port}"

    flet_ctx = mod.managed_server_subprocess(
        [
            "uv",
            "run",
            "notebookbridge",
            "gui",
            "--web",
            "--no-browser",
            "--host",
            "127.0.0.1",
            "--port",
            str(flet_port),
        ],
        ready_url=f"{flet_url}/",
    )
    flet_proc = flet_ctx.__enter__()
    try:
        dash_ctx = mod.managed_server_subprocess(
            [
                "uv",
                "run",
                "notebookbridge",
                "web-dashboard",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(dash_port),
            ],
            ready_url=f"{dash_url}/health",
        )
        dash_proc = dash_ctx.__enter__()
    except Exception:
        flet_ctx.__exit__(None, None, None)
        raise

    context["flet_url"] = flet_url
    context["dash_url"] = dash_url
    context["flet_proc"] = flet_proc
    context["flet_ctx"] = flet_ctx
    context["dash_proc"] = dash_proc
    context["dash_ctx"] = dash_ctx


@then(
    'both subprocesses should serve HTTP 200 on "/" '
    'and WebDashboard should serve HTTP 200 on "/health"'
)
def then_verify_http_200(context: dict[str, Any]) -> None:
    try:
        flet_resp = httpx.get(f"{context['flet_url']}/", timeout=5.0)
        assert flet_resp.status_code == 200
        assert "Flet" in flet_resp.text

        dash_root = httpx.get(f"{context['dash_url']}/", timeout=5.0)
        assert dash_root.status_code == 200
        assert "NotebookBridge Web Dashboard" in dash_root.text

        dash_health = httpx.get(f"{context['dash_url']}/health", timeout=5.0)
        assert dash_health.status_code == 200
        assert dash_health.json()["status"] == "ok"
    except Exception:
        context["dash_ctx"].__exit__(None, None, None)
        context["flet_ctx"].__exit__(None, None, None)
        raise


@then("terminating both subprocesses should stop all child processes cleanly")
def then_terminate_subprocesses_cleanly(context: dict[str, Any]) -> None:
    flet_proc = context["flet_proc"]
    dash_proc = context["dash_proc"]
    context["dash_ctx"].__exit__(None, None, None)
    context["flet_ctx"].__exit__(None, None, None)

    assert flet_proc.poll() is not None
    assert dash_proc.poll() is not None
