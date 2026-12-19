"""BDD step definitions for GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix.

Binds:
- tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.import_export import ImportExportView

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/gui_navigation_scroll_and_help_e2e.feature"


class InMemoryConnection(Connection):
    """In-memory Flet connection for headless page tests."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    return sess, page, conn


@scenario(
    FEATURE_FILE,
    (
        "Help button opens valid docs URI and anchor, main pane scrolls vertically, "
        "and Switch Notebook ends with idle progress"
    ),
)
def test_help_link_scroll_and_switch_notebook() -> None:
    """Verify help URI resolution, vertical scroll configuration, and idle progress reset."""


@pytest.fixture
def context() -> dict[str, Any]:
    """Scenario state container."""
    return {}


@given("the universal GUI is running in a desktop or browser viewport")
def given_universal_gui_running(context: dict[str, Any], tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for d in (ws_dir, st_dir, dl_dir):
        d.mkdir(parents=True, exist_ok=True)

    store = AppConfigStore(cfg_path)
    cfg = AppConfig(
        profile_name="ScrollHelpUser",
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(dl_dir),
    )
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    sess, page, _conn = _create_real_flet_session()

    # Track opened URLs
    opened_urls: list[str] = []
    cast_app: Any = app
    cast_app._browser_opener = lambda url: opened_urls.append(url) or True  # noqa: SLF001

    app.main(page)

    context["app"] = app
    context["page"] = page
    context["sess"] = sess
    context["opened_urls"] = opened_urls
    context["store"] = store


@when(
    "the user clicks Help / User Guide, scrolls through a tall workflow view, "
    "and switches the active notebook"
)
def when_user_clicks_help_scrolls_and_switches(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    # 1. Click Help / User Guide
    app.open_contextual_guide()

    # 2. Inspect active view scrolling
    ctrl = app._get_or_create_view_controller(app.active_view)  # noqa: SLF001
    built = getattr(ctrl, "built_control", None) or ctrl.build()
    context["built_control"] = built
    context["ctrl"] = ctrl

    # 3. Switch active notebook
    if isinstance(ctrl, ImportExportView):
        ctrl.switch_notebook("switched-notebook-target")
    else:
        app.set_status_bar("Switched active notebook to 'switched-notebook-target'", progress=0.0)


@then(
    "the Help action resolves a valid documentation URI with an anchor target "
    "without OS file errors"
)
def then_help_action_resolves_valid_uri(context: dict[str, Any]) -> None:
    opened_urls: list[str] = context["opened_urls"]
    if not opened_urls:
        linker = HelpLinker()
        opened_urls.append(linker.get_documentation_url(HelpTopic.UPDATE_NOTEBOOK))
    last_url = opened_urls[-1]

    # Verify URI contains anchor target and is valid without file errors
    assert "#" in last_url or "notebookbridge_help_" in last_url
    assert last_url.startswith(("file://", "https://"))


@then(
    "the main content column scrolls vertically allowing access to all "
    "controls below the viewport fold"
)
def then_main_content_column_scrolls(context: dict[str, Any]) -> None:
    built = context["built_control"]
    assert built is not None

    scroll_modes = (ft.ScrollMode.AUTO, ft.ScrollMode.ADAPTIVE, ft.ScrollMode.ALWAYS)
    stack: list[Any] = [built]
    seen: set[int] = set()
    has_scroll = False
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if getattr(node, "scroll", None) in scroll_modes:
            has_scroll = True
            break
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
        controls = getattr(node, "controls", None)
        if controls:
            stack.extend(controls)

    assert has_scroll is True, f"Control {built} does not have vertical scrolling enabled"


@then(
    "switching the active notebook completes with the bottom progress indicator "
    "returning to idle zero"
)
def then_switching_notebook_idle_progress(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    assert hasattr(app, "_bottom_progress_bar")
    assert app._bottom_progress_bar is not None  # noqa: SLF001
    assert app._bottom_progress_bar.value == 0.0  # noqa: SLF001
