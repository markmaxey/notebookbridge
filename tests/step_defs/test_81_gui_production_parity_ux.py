"""BDD step definitions for Feature 26.1 Production GUI Gateway Wiring and Auth Flow."""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import flet as ft
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

import notebookbridge.adapters.playwright_gateway as gateway_module
import notebookbridge.cli as cli_module
from notebookbridge.adapters.playwright_gateway import (
    NOTEBOOKLM_BASE_URL,
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.cli import COMMAND_HANDLERS, build_parser, main
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title"):
            child = getattr(node, attr, None)
            if child is not None and not isinstance(child, str):
                stack.append(child)
    return visited


def _find_textfield(controls: list[ft.Control], label: str) -> ft.TextField:
    return next(c for c in controls if isinstance(c, ft.TextField) and c.label == label)


def _click_button(controls: list[ft.Control], label: str) -> None:
    for ctrl in controls:
        if isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton):
            content = getattr(ctrl, "content", None)
            text = content if isinstance(content, str) else getattr(content, "value", None)
            if text == label:
                assert callable(ctrl.on_click)
                handler = cast("Callable[[ft.Event[Any]], Any]", ctrl.on_click)
                handler(ft.Event(name="click", control=ctrl))
                return
    msg = f"Button {label!r} not found"
    raise AssertionError(msg)


def _all_texts(controls: list[ft.Control]) -> list[str]:
    return [str(c.value) for c in controls if isinstance(c, ft.Text) and c.value is not None]


class _HostAppStub:
    """Minimal host app stub mounting StateDiagnosticsWorkspace."""

    def __init__(self, state_dir: Path, downloads_dir: Path) -> None:
        self.workspace_state = GuiWorkspaceState(
            state_dir=state_dir,
            downloads_dir=downloads_dir,
        )
        self.coordinator = PipelineCoordinator()
        self._page: ft.Page | None = None


@scenario(
    "../features/81_gui_production_parity_ux.feature",
    "Authenticating Google NotebookLM session via notebookbridge auth and GUI button",
)
def test_authenticating_notebooklm_via_cli_and_gui() -> None:
    """BDD Scenario 1: CLI auth subcommand and GUI Authenticate NotebookLM trigger."""


@given(
    'the NotebookBridge CLI parser and mounted "State, Settings & Diagnostics" workspace',
    target_fixture="auth_context",
)
def given_cli_parser_and_diagnostics_workspace(tmp_path: Path) -> dict[str, Any]:
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    app = _HostAppStub(state_dir=state_dir, downloads_dir=downloads_dir)
    sess, page, conn = _create_real_flet_session()
    app._page = page  # noqa: SLF001
    workspace = StateDiagnosticsWorkspace(app)
    root = workspace.build()
    page.add(root)
    assert sess.get_page_patch() is not None

    return {
        "parser": build_parser(),
        "tmp_dir": tmp_path / "auth_profile",
        "gui_dir": tmp_path / "gui_auth_profile",
        "app": app,
        "sess": sess,
        "conn": conn,
        "page": page,
        "root": root,
    }


@when(
    'executing "notebookbridge auth" and clicking "Authenticate NotebookLM" '
    "with an injected PlaywrightNotebookLMGateway"
)
def when_executing_auth_cli_and_gui_button(
    auth_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = auth_context["parser"]
    tmp_dir: Path = auth_context["tmp_dir"]
    gui_dir: Path = auth_context["gui_dir"]
    page: ft.Page = auth_context["page"]

    # 1. Verify CLI parser handles auth flags and defaults
    auth_context["parsed_custom"] = parser.parse_args(
        ["auth", "--user-data-dir", str(tmp_dir), "--headless", "--timeout", "15"]
    )
    auth_context["parsed_default"] = parser.parse_args(["auth"])

    # Verify cli module does not eagerly import playwright_gateway / playwright.sync_api
    cli_source = inspect.getsource(cli_module)
    assert "from notebookbridge.adapters.playwright_gateway" not in cli_source
    assert "from playwright" not in cli_source

    # 2. Patch PlaywrightNotebookLMGateway and test main(["auth", ...]) + close() in finally
    recorded_calls: list[dict[str, Any]] = []

    class _FakeGateway:
        def __init__(
            self,
            user_data_dir: str | Path | None = None,
            *,
            headless: bool = True,
        ) -> None:
            resolved = user_data_dir or "~/.config/notebooklm/playwright"
            self.user_data_dir = Path(resolved).expanduser()
            self.headless = headless
            self.closed = False
            self.timeouts: list[int] = []
            self._raise_on_auth = False
            recorded_calls.append({"instance": self})

        def authenticate(self, *, timeout_ms: int = 120_000) -> bool:
            self.timeouts.append(timeout_ms)
            if self._raise_on_auth:
                msg = "Simulated auth failure"
                raise ValidationError(msg)
            return True

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(gateway_module, "PlaywrightNotebookLMGateway", _FakeGateway)

    cli_exit_code = main(["auth", "--user-data-dir", str(tmp_dir), "--headless"])
    auth_context["cli_exit_code"] = cli_exit_code
    auth_context["cli_gateway"] = recorded_calls[0]["instance"]

    # Also verify DomainError handling returns exit code 1 and still closes gateway
    def _failing_init(
        user_data_dir: str | Path | None = None,
        *,
        headless: bool = True,
    ) -> _FakeGateway:
        gw = _FakeGateway(user_data_dir=user_data_dir, headless=headless)
        gw._raise_on_auth = True  # noqa: SLF001
        return gw

    monkeypatch.setattr(gateway_module, "PlaywrightNotebookLMGateway", _failing_init)
    auth_context["cli_error_code"] = main(
        ["auth", "--user-data-dir", str(tmp_dir), "--timeout", "5"]
    )
    auth_context["cli_error_gateway"] = recorded_calls[1]["instance"]

    # Restore fake class for GUI button click
    monkeypatch.setattr(gateway_module, "PlaywrightNotebookLMGateway", _FakeGateway)

    # 3. Click "Authenticate NotebookLM" in Preflight & Diagnostics tab
    controls = _walk_controls(page)
    session_field = _find_textfield(controls, "Playwright User Data Dir")
    session_field.value = str(gui_dir)
    _click_button(controls, "Authenticate NotebookLM")
    auth_context["gui_gateway"] = recorded_calls[-1]["instance"]

    # 4. Exercise real PlaywrightNotebookLMGateway.authenticate() and close() with page_factory
    navigated: list[str] = []
    waited: list[tuple[str, int]] = []
    saved_states: list[str] = []

    class _FakeContext:
        def storage_state(self, *, path: str) -> None:
            saved_states.append(path)
            Path(path).write_text("{}", encoding="utf-8")

        def close(self) -> None:
            pass

    class _FakePage:
        context = _FakeContext()

        def goto(self, url: str) -> None:
            navigated.append(url)

        def wait_for_selector(self, selector: str, *, timeout: int) -> None:
            waited.append((selector, timeout))

    env_dir = tmp_dir.parent / "env_profile"
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(env_dir))
    real_gw = PlaywrightNotebookLMGateway(
        headless=False,
        page_factory=_FakePage,
    )
    auth_result = real_gw.authenticate(timeout_ms=15_000)

    auth_context["real_gw"] = real_gw
    auth_context["env_dir"] = env_dir
    auth_context["auth_result"] = auth_result
    auth_context["navigated"] = navigated
    auth_context["waited"] = waited
    auth_context["saved_states"] = saved_states


@then(
    "PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir "
    "and update session status"
)
def then_verify_auth_cli_gateway_and_gui_status(auth_context: dict[str, Any]) -> None:
    parsed_custom = auth_context["parsed_custom"]
    assert parsed_custom.command == "auth"
    assert parsed_custom.user_data_dir == str(auth_context["tmp_dir"])
    assert parsed_custom.headless is True
    assert parsed_custom.timeout == 15.0

    parsed_default = auth_context["parsed_default"]
    assert parsed_default.command == "auth"
    assert parsed_default.user_data_dir == "~/.config/notebooklm/playwright"
    assert parsed_default.headless is False
    assert parsed_default.timeout == 120.0
    assert "auth" in COMMAND_HANDLERS

    # CLI execution assertions
    assert auth_context["cli_exit_code"] == 0
    cli_gw = auth_context["cli_gateway"]
    assert cli_gw.user_data_dir == auth_context["tmp_dir"].expanduser()
    assert cli_gw.headless is True
    assert cli_gw.timeouts == [120_000]
    assert cli_gw.closed is True

    assert auth_context["cli_error_code"] == 1
    assert auth_context["cli_error_gateway"].timeouts == [5_000]
    assert auth_context["cli_error_gateway"].closed is True

    # GUI button execution assertions
    gui_gw = auth_context["gui_gateway"]
    assert gui_gw.user_data_dir == auth_context["gui_dir"].expanduser()
    assert gui_gw.headless is False
    assert gui_gw.closed is True

    page_texts = "\n".join(_all_texts(_walk_controls(auth_context["page"])))
    assert str(auth_context["gui_dir"].expanduser()) in page_texts

    # Real PlaywrightNotebookLMGateway lifecycle assertions
    real_gw: PlaywrightNotebookLMGateway = auth_context["real_gw"]
    assert isinstance(real_gw, NotebookLMGateway)
    assert real_gw.user_data_dir == auth_context["env_dir"].expanduser()
    assert auth_context["auth_result"] is True
    assert auth_context["navigated"] == [NOTEBOOKLM_BASE_URL]
    assert auth_context["waited"] == [(",".join(SELECTOR_FALLBACKS["select_notebook"]), 15_000)]
    expected_state = str(auth_context["env_dir"].expanduser() / "storage_state.json")
    assert auth_context["saved_states"] == [expected_state]
    assert Path(expected_state).exists()
    assert real_gw._page is None  # noqa: SLF001
    assert real_gw._context is None  # noqa: SLF001
    assert real_gw._playwright is None  # noqa: SLF001
