"""Tier 1 BDD tests for GUI E2E preflight policy and ephemeral subprocess lifecycle."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import httpx
import pytest
from _pytest.outcomes import Failed, Skipped
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

scenarios("../../features/e2e/gui_e2e_harness_preflight.feature")

_CONFTEST_PATH = Path(__file__).resolve().parents[2] / "e2e" / "gui" / "conftest.py"


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for running-loop Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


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
def when_launch_real_subprocesses(
    context: dict[str, Any],
    request: pytest.FixtureRequest,
) -> None:
    mod: ModuleType = context["conftest"]
    flet_port: int = mod._allocate_free_port()  # noqa: SLF001
    dash_port: int = mod._allocate_free_port()  # noqa: SLF001
    assert flet_port > 0
    assert dash_port > 0
    assert flet_port != dash_port

    flet_url = f"http://127.0.0.1:{flet_port}"
    dash_url = f"http://127.0.0.1:{dash_port}"

    active_contexts: list[Any] = []

    def _cleanup_subprocesses() -> None:
        while active_contexts:
            ctx = active_contexts.pop()
            ctx.__exit__(None, None, None)

    request.addfinalizer(_cleanup_subprocesses)

    flet_ctx = mod.managed_server_subprocess(
        [
            sys.executable,
            "-m",
            "notebookbridge.cli",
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
    active_contexts.append(flet_ctx)

    dash_ctx = mod.managed_server_subprocess(
        [
            sys.executable,
            "-m",
            "notebookbridge.cli",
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
    active_contexts.append(dash_ctx)

    context["flet_url"] = flet_url
    context["dash_url"] = dash_url
    context["flet_proc"] = flet_proc
    context["dash_proc"] = dash_proc
    context["cleanup_subprocesses"] = _cleanup_subprocesses


@then(
    'both subprocesses should serve HTTP 200 on "/" '
    'and WebDashboard should serve HTTP 200 on "/health"'
)
def then_verify_http_200(context: dict[str, Any]) -> None:
    flet_resp = httpx.get(f"{context['flet_url']}/", timeout=5.0)
    assert flet_resp.status_code == 200
    assert "Flet" in flet_resp.text

    dash_root = httpx.get(f"{context['dash_url']}/", timeout=5.0)
    assert dash_root.status_code == 200
    assert "NotebookBridge Web Dashboard" in dash_root.text

    dash_health = httpx.get(f"{context['dash_url']}/health", timeout=5.0)
    assert dash_health.status_code == 200
    assert dash_health.json()["status"] == "ok"


@then("terminating both subprocesses should stop all child processes cleanly")
def then_terminate_subprocesses_cleanly(context: dict[str, Any]) -> None:
    flet_proc = context["flet_proc"]
    dash_proc = context["dash_proc"]
    context["cleanup_subprocesses"]()

    assert flet_proc.poll() is not None
    assert dash_proc.poll() is not None


def _find_control_by_type(root: Any, control_type: type[Any]) -> Any:
    stack = [root]
    seen = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, control_type):
            return node
        for attr in ("controls", "destinations", "actions", "tabs"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "navigation_bar", "drawer"):
            child = getattr(node, attr, None)
            if child is not None and not isinstance(child, str):
                stack.append(child)
    return None


@given("a desktop NotebookBridgeUniversalApp mounted on a real running Flet Session loop")
def given_desktop_app_on_running_session_loop(
    context: dict[str, Any],
    request: pytest.FixtureRequest,
    tmp_path: Path,
) -> None:
    ws_dir = tmp_path / "ws"
    state_dir = tmp_path / "state"
    dl_dir = tmp_path / "dl"
    ws_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)
    store = AppConfigStore(config_path=tmp_path / "config.json")
    store.save(
        AppConfig(
            setup_completed=True,
            workspace_dir=str(ws_dir),
            state_dir=str(state_dir),
            downloads_dir=str(dl_dir),
        )
    )
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    conn = _InMemoryConnection()
    sess = Session(conn)
    page = sess.page

    loop_ready = threading.Event()
    loop_holder: list[asyncio.AbstractEventLoop] = []

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        loop_ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert loop_ready.wait(timeout=2.0)

    def _stop_loop() -> None:
        if loop_holder:
            loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)

    request.addfinalizer(_stop_loop)

    app.main(page)

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["conn"] = conn


@when(parsers.parse("the NavigationRail emits a change event to index {index:d}"))
def when_rail_emits_change(context: dict[str, Any], index: int) -> None:
    page: ft.Page = context["page"]
    rail = _find_control_by_type(page, ft.NavigationRail)
    assert rail is not None, "NavigationRail not found in page controls"
    rail.selected_index = index
    assert callable(rail.on_change)
    on_change = cast("Callable[[ft.Event[ft.NavigationRail]], Any]", rail.on_change)
    on_change(ft.Event(name="change", control=rail, data=str(index)))


@then(parsers.parse('the active view should switch to "{view_name}"'))
def then_verify_view_switched(context: dict[str, Any], view_name: str) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert app.get_active_view_title() == view_name
