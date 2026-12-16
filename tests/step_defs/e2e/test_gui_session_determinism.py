"""Deterministic Flet Web Session Isolation and Wait Hardening step definitions."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any, cast

import httpx
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.tray_scheduler import TrayScheduler
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import (
    NotebookBridgeUniversalApp,
    build_web_session_entrypoint,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    import flet as ft

scenarios("../../features/e2e/gui_session_determinism.feature")


class _InMemoryConnection(Connection):
    """In-memory Flet connection for headless session testing."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, _InMemoryConnection]:
    conn = _InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


@pytest.fixture
def context() -> dict[str, Any]:
    """Scenario state bag."""
    return {}


# --- Scenario 1: Separate Flet web client connections receive isolated sessions ---


@given("a Flet web session factory built for NotebookBridgeUniversalApp")
def given_web_session_factory(context: dict[str, Any]) -> None:
    context["factory"] = build_web_session_entrypoint(form_factor="DESKTOP")


@when(
    "two sequential client pages connect and the first page mutates "
    "active view to Compact a Notebook and disconnects"
)
def when_two_sequential_client_pages(context: dict[str, Any]) -> None:
    factory = context["factory"]

    # First client page connects
    _sess1, page1, _conn1 = _create_real_flet_session()
    factory(page1)
    app1 = getattr(page1, "_session_app", None)
    assert isinstance(app1, NotebookBridgeUniversalApp)
    initial_default_view = app1.active_view
    assert initial_default_view in (
        UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
        UseCaseDestination.SETTINGS_TOOLS.value,
    )

    # First client mutates active view
    app1.navigate_to_view(UseCaseDestination.COMPACT_NOTEBOOK.value, force=True)
    assert app1.active_view == UseCaseDestination.COMPACT_NOTEBOOK.value

    # First client disconnects
    assert callable(page1.on_disconnect)
    disconnect_handler = cast("Callable[[Any], None]", page1.on_disconnect)
    disconnect_handler(None)

    # Second client page connects
    _sess2, page2, _conn2 = _create_real_flet_session()
    factory(page2)
    app2 = getattr(page2, "_session_app", None)
    assert isinstance(app2, NotebookBridgeUniversalApp)

    context["app1"] = app1
    context["page1"] = page1
    context["app2"] = app2
    context["page2"] = page2
    context["expected_default_view"] = initial_default_view


@then(
    "the second client page should initialize on default UseCaseDestination "
    "with an active PipelineCoordinator"
)
def then_second_page_isolated(context: dict[str, Any]) -> None:
    app1: NotebookBridgeUniversalApp = context["app1"]
    app2: NotebookBridgeUniversalApp = context["app2"]

    assert app1 is not app2
    assert app1.workspace_state is not app2.workspace_state
    assert app1.coordinator is not app2.coordinator

    assert app2.active_view == context["expected_default_view"]
    assert app2.active_view != UseCaseDestination.COMPACT_NOTEBOOK.value
    assert isinstance(app2.coordinator, PipelineCoordinator)
    assert app2.coordinator.dashboard_url is None


# --- Scenario 2: Background scheduler and dashboard shutdown verification ---


@given("a TrayScheduler and PipelineCoordinator WebDashboard lifecycle")
def given_scheduler_and_coordinator_lifecycle(context: dict[str, Any]) -> None:
    sync_event = threading.Event()
    counter = {"count": 0}

    def _sync_cb() -> None:
        counter["count"] += 1
        sync_event.set()

    scheduler = TrayScheduler(interval_seconds=0.05, sync_callback=_sync_cb)
    coordinator = PipelineCoordinator()
    coordinator.attach_tray_scheduler(scheduler)

    context["scheduler"] = scheduler
    context["coordinator"] = coordinator
    context["sync_event"] = sync_event
    context["counter"] = counter


@when("background execution completes and coordinator shutdown finishes")
def when_background_exec_and_shutdown(context: dict[str, Any]) -> None:
    scheduler: TrayScheduler = context["scheduler"]
    coordinator: PipelineCoordinator = context["coordinator"]
    sync_event: threading.Event = context["sync_event"]

    url = coordinator.start_dashboard_server(host="127.0.0.1", port=0)
    context["dashboard_url"] = url
    resp = httpx.get(f"{url}/health", timeout=3.0)
    assert resp.status_code == 200

    scheduler.start()
    sync_completed = sync_event.wait(timeout=2.0)
    context["sync_completed"] = sync_completed

    coordinator.shutdown()
    context["shutdown_completed"] = True


@then(
    "condition-based synchronization confirms sync completion "
    "and closed server state without fixed sleeps"
)
def then_confirm_sync_and_closed_server(context: dict[str, Any]) -> None:
    assert context["sync_completed"] is True
    assert context["counter"]["count"] >= 1
    scheduler: TrayScheduler = context["scheduler"]
    assert scheduler.sync_count >= 1

    coordinator: PipelineCoordinator = context["coordinator"]
    assert coordinator.dashboard_url is None

    url: str = context["dashboard_url"]
    with pytest.raises((httpx.TransportError, OSError)):
        httpx.get(f"{url}/health", timeout=0.5)
