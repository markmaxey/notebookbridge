"""BDD step definitions for Feature 26.1 Production GUI Gateway Wiring and Auth Flow."""

from __future__ import annotations

import asyncio
import contextlib
import gc
import http.server
import importlib
import inspect
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import httpx
from fastapi.testclient import TestClient
from flet.controls.context import _context_page
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from pytest_bdd import given, scenario, then, when

import notebookbridge.adapters.playwright_gateway as gateway_module
import notebookbridge.cli as cli_module
import notebookbridge.gui.pipeline as pipeline_module
import notebookbridge.gui.universal_app as universal_app_module
import notebookbridge.gui.web_dashboard as web_dashboard_module
from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.playwright_gateway import (
    NOTEBOOKLM_BASE_URL,
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.cli import COMMAND_HANDLERS, build_parser, main
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.pipeline import (
    ObsidianTargetProvider,
    PipelineCoordinator,
    build_target_provider,
)
from notebookbridge.gui.state import GuiWorkspaceState, WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp, run_universal_app
from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace
from notebookbridge.presets.virality import ViralityShareEngine
from notebookbridge.services.audio_downloader import (
    AudioDownloaderService,
    AudioDownloadGatewayProtocol,
)
from notebookbridge.utils.packaging import DEFAULT_SPEC_CONTENT

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from notebookbridge.gui.workspaces.monitor_extract import MonitorExtractWorkspace
    from notebookbridge.gui.workspaces.setup_presets import SetupPresetsWorkspace
    from notebookbridge.gui.workspaces.sources_discovery import SourcesDiscoveryWorkspace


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
    "../../features/e2e/gui_production_parity_ux.feature",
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


def _exercise_auth_timeout_and_storage_errors(
    env_dir: Path,
    tmp_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> dict[str, Any]:
    class _TimeoutPage:
        def goto(self, url: str) -> None:
            _ = url

        def wait_for_selector(self, selector: str, *, timeout: int) -> None:
            _ = (selector, timeout)
            msg = "Timeout 5000ms exceeded waiting for selector"
            raise PlaywrightTimeoutError(msg)

    timeout_gw = PlaywrightNotebookLMGateway(
        user_data_dir=env_dir,
        headless=False,
        page_factory=_TimeoutPage,
    )
    timeout_error = ""
    try:
        timeout_gw.authenticate(timeout_ms=5_000)
    except ValidationError as exc:
        timeout_error = str(exc)

    class _FailingStorageContext:
        def storage_state(self, *, path: str) -> None:
            _ = path
            msg = "Permission denied writing storage_state"
            raise OSError(msg)

        def close(self) -> None:
            pass

    class _StorageErrorPage:
        context = _FailingStorageContext()

        def goto(self, url: str) -> None:
            _ = url

    storage_gw = PlaywrightNotebookLMGateway(
        user_data_dir=env_dir,
        headless=True,
        page_factory=_StorageErrorPage,
    )
    storage_error = ""
    try:
        storage_gw.authenticate(timeout_ms=5_000)
    except ValidationError as exc:
        storage_error = str(exc)

    real_gateway_cls = PlaywrightNotebookLMGateway
    monkeypatch.setattr(
        gateway_module,
        "PlaywrightNotebookLMGateway",
        lambda user_data_dir=None, *, headless=True: real_gateway_cls(
            user_data_dir=user_data_dir,
            headless=headless,
            page_factory=_TimeoutPage,
        ),
    )
    capsys.readouterr()
    timeout_cli_code = main(["auth", "--user-data-dir", str(tmp_dir), "--timeout", "5"])
    timeout_cli_captured = capsys.readouterr()

    return {
        "timeout_error": timeout_error,
        "timeout_gw_closed": timeout_gw._page is None,  # noqa: SLF001
        "storage_error": storage_error,
        "timeout_cli_code": timeout_cli_code,
        "timeout_cli_stderr": timeout_cli_captured.err,
    }


@when(
    'executing "notebookbridge auth" and clicking "Authenticate NotebookLM" '
    "with an injected PlaywrightNotebookLMGateway"
)
def when_executing_auth_cli_and_gui_button(
    auth_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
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

    # 5. Verify Playwright timeout and storage_state errors wrap into ValidationError
    #    and main(["auth", ...]) exits cleanly with code 1 and stderr message
    auth_context.update(
        _exercise_auth_timeout_and_storage_errors(env_dir, tmp_dir, monkeypatch, capsys)
    )


@then(
    "PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir "
    "and update session status"
)
def then_verify_auth_cli_gateway_and_gui_status(auth_context: dict[str, Any]) -> None:
    parsed_custom = auth_context["parsed_custom"]
    assert parsed_custom.command == "auth"
    assert Path(parsed_custom.user_data_dir).resolve() == auth_context["tmp_dir"].resolve()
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
    assert cli_gw.user_data_dir.resolve() == auth_context["tmp_dir"].expanduser().resolve()
    assert cli_gw.headless is True
    assert cli_gw.timeouts == [120_000]
    assert cli_gw.closed is True

    assert auth_context["cli_error_code"] == 1
    assert auth_context["cli_error_gateway"].timeouts == [5_000]
    assert auth_context["cli_error_gateway"].closed is True

    # GUI button execution assertions
    gui_gw = auth_context["gui_gateway"]
    assert gui_gw.user_data_dir.resolve() == auth_context["gui_dir"].expanduser().resolve()
    assert gui_gw.headless is False
    assert gui_gw.closed is True

    page_texts = "\n".join(_all_texts(_walk_controls(auth_context["page"])))
    assert (
        str(auth_context["gui_dir"].expanduser()) in page_texts
        or str(auth_context["gui_dir"].expanduser().resolve()) in page_texts
    )

    # Real PlaywrightNotebookLMGateway lifecycle assertions
    real_gw: PlaywrightNotebookLMGateway = auth_context["real_gw"]
    assert isinstance(real_gw, NotebookLMGateway)
    assert real_gw.user_data_dir.resolve() == auth_context["env_dir"].expanduser().resolve()
    assert auth_context["auth_result"] is True
    assert auth_context["navigated"] == [NOTEBOOKLM_BASE_URL]
    assert auth_context["waited"] == [(",".join(SELECTOR_FALLBACKS["select_notebook"]), 15_000)]
    expected_state = str(auth_context["env_dir"].expanduser() / "storage_state.json")
    assert auth_context["saved_states"] == [expected_state]
    assert Path(expected_state).exists()
    assert real_gw._page is None  # noqa: SLF001
    assert real_gw._context is None  # noqa: SLF001
    assert real_gw._playwright is None  # noqa: SLF001

    # Playwright timeout & storage_state wrapping assertions
    assert "Timeout 5000ms exceeded" in auth_context["timeout_error"]
    assert auth_context["timeout_gw_closed"] is True
    assert "Permission denied writing storage_state" in auth_context["storage_error"]
    assert auth_context["timeout_cli_code"] == 1
    assert "Authentication failed:" in auth_context["timeout_cli_stderr"]
    assert "Timeout 5000ms exceeded" in auth_context["timeout_cli_stderr"]


# --- Scenario 2: Default Gateway Auto-Wiring, Session Guard & AudioDownloadGatewayProtocol ---


def _start_audio_http_server(audio_payload: bytes) -> tuple[http.server.ThreadingHTTPServer, int]:
    def _handle_get(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "audio/mpeg")
        handler.send_header("Content-Length", str(len(audio_payload)))
        handler.end_headers()
        handler.wfile.write(audio_payload)

    def _silence_log(
        _handler: http.server.BaseHTTPRequestHandler,
        format: str,  # noqa: A002
        *args: Any,
    ) -> None:
        _ = (format, args)

    handler_cls = cast(
        "type[http.server.BaseHTTPRequestHandler]",
        type(
            "_AudioHandler",
            (http.server.BaseHTTPRequestHandler,),
            {"do_GET": _handle_get, "log_message": _silence_log},
        ),
    )
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


@scenario(
    "../../features/e2e/gui_production_parity_ux.feature",
    "Executing NotebookLM sync and Audio Studio generation with default wired gateways",
)
def test_default_wired_gateways_session_guard_and_audio_download() -> None:
    """BDD Scenario 2: Default gateway auto-wiring, session guards, and audio download."""


@given(
    "a NotebookBridgeUniversalApp launched via run_universal_app or default gateway wiring",
    target_fixture="wiring_context",
)
def given_default_wired_universal_app(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    empty_profile = tmp_path / "empty_pw_profile"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(empty_profile))

    default_app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    explicit_none_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    partial_none_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=None,
    )

    launched_mains: list[Any] = []
    monkeypatch.setattr(
        universal_app_module.ft_app,
        "run",
        lambda target, **_kwargs: launched_mains.append(target),
    )
    run_universal_app(desktop=True, force_desktop=True)
    run_app_instance = getattr(launched_mains[0], "__self__", None)

    return {
        "tmp_path": tmp_path,
        "empty_profile": empty_profile,
        "default_app": default_app,
        "explicit_none_app": explicit_none_app,
        "partial_none_app": partial_none_app,
        "run_app_instance": run_app_instance,
    }


def _exercise_unauthenticated_guards(
    empty_profile: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[bool, bool, dict[str, str]]:
    chromium_launched = False

    def _fail_if_chromium_called() -> Any:
        nonlocal chromium_launched
        chromium_launched = True
        msg = "sync_playwright must not be called when unauthenticated"
        raise AssertionError(msg)

    monkeypatch.setattr(gateway_module, "sync_playwright", _fail_if_chromium_called)

    unauth_gw = PlaywrightNotebookLMGateway(user_data_dir=empty_profile, page_factory=None)
    handle = AudioOverviewArtifactHandle(
        artifact_id="art_unauth",
        notebook_id="nb_unauth",
        host_profile=PodcastHostProfile(focus_prompt="Test unauthenticated guard"),
        state=AudioGenerationState.COMPLETED,
        audio_url="http://127.0.0.1:9/never.mp3",
    )
    sample_doc = SourceDocument(id="doc_unauth", title="Doc", content="Body")
    guard_errors: dict[str, str] = {}
    ops: tuple[tuple[str, Callable[[], Any]], ...] = (
        ("select_notebook", lambda: unauth_gw.select_notebook("My Notebook")),
        ("upload_source", lambda: unauth_gw.upload_source("nb_1", sample_doc)),
        ("delete_source", lambda: unauth_gw.delete_source("nb_1", "src_1")),
        (
            "trigger_audio_overview",
            lambda: unauth_gw.trigger_audio_overview(
                "nb_1", PodcastHostProfile(focus_prompt="Guard check")
            ),
        ),
        (
            "download_audio_and_transcript",
            lambda: unauth_gw.download_audio_and_transcript(handle, tmp_path / "dl_unauth"),
        ),
    )
    for op_name, fn in ops:
        try:
            fn()
        except ValidationError as exc:
            guard_errors[op_name] = str(exc)

    return unauth_gw.has_saved_session(), chromium_launched, guard_errors


class _DualSelectorFakeLocator:
    def __init__(
        self,
        match_count: int,
        *,
        src: str | None = None,
        href: str | None = None,
        on_click: Callable[[], None] | None = None,
    ) -> None:
        self._count = match_count
        self._src = src
        self._href = href
        self._on_click = on_click

    def count(self) -> int:
        return self._count

    def get_attribute(self, name: str) -> str | None:
        if name == "src":
            return self._src
        if name == "href":
            return self._href
        return None

    def click(self) -> None:
        if self._on_click is not None:
            self._on_click()


def _exercise_save_as_error(tmp_path: Path) -> str:
    class _FailingSaveAsDownload:
        def save_as(self, path: str) -> None:
            _ = path
            msg = "Disk full during save_as"
            raise OSError(msg)

    try:
        PlaywrightNotebookLMGateway._read_playwright_download(  # noqa: SLF001
            _FailingSaveAsDownload(),
            tmp_path,
        )
    except ValidationError as exc:
        return str(exc)
    return ""


def _exercise_button_expect_download(empty_profile: Path, tmp_path: Path) -> dict[str, Any]:
    dl_temp_file = tmp_path / "browser_download.mp3"
    dl_temp_file.write_bytes(b"ID3-EXPECT-DOWNLOAD-MP3")

    class _FakeDownload:
        def __init__(self, path_obj: Path) -> None:
            self._path = path_obj

        def path(self) -> Path:
            return self._path

    class _FakeDownloadInfo:
        def __init__(self, path_obj: Path) -> None:
            self.value = _FakeDownload(path_obj)

    class _FakeButtonExpectDownloadPage:
        def __init__(self, dl_file: Path) -> None:
            self._dl_file = dl_file
            self.clicked = False

        def locator(self, selector: str) -> _DualSelectorFakeLocator:
            if selector == "button[aria-label*='Download']":
                return _DualSelectorFakeLocator(1, on_click=self._handle_click)
            return _DualSelectorFakeLocator(0)

        def _handle_click(self) -> None:
            self.clicked = True

        @contextlib.contextmanager
        def expect_download(self) -> Any:
            yield _FakeDownloadInfo(self._dl_file)

    btn_gw = PlaywrightNotebookLMGateway(
        user_data_dir=empty_profile,
        page_factory=lambda: _FakeButtonExpectDownloadPage(dl_temp_file),
    )
    btn_handle = AudioOverviewArtifactHandle(
        artifact_id="art_btn_261",
        notebook_id="nb_261",
        host_profile=PodcastHostProfile(focus_prompt="Button download test"),
        state=AudioGenerationState.COMPLETED,
        audio_url=None,
    )
    btn_audio_p, _, _ = btn_gw.download_audio_and_transcript(btn_handle, tmp_path / "out_btn")

    empty_dl_file = tmp_path / "empty_download.mp3"
    empty_dl_file.write_bytes(b"")
    empty_btn_gw = PlaywrightNotebookLMGateway(
        user_data_dir=empty_profile,
        page_factory=lambda: _FakeButtonExpectDownloadPage(empty_dl_file),
    )
    empty_btn_error = ""
    try:
        empty_btn_gw.download_audio_and_transcript(btn_handle, tmp_path / "out_empty_btn")
    except ValidationError as exc:
        empty_btn_error = str(exc)

    return {
        "btn_audio_path": btn_audio_p,
        "empty_btn_error": empty_btn_error,
        "empty_btn_out_exists": (tmp_path / "out_empty_btn" / "art_btn_261.mp3").exists(),
        "save_as_error": _exercise_save_as_error(tmp_path),
    }


def _exercise_audio_downloads(
    empty_profile: Path,
    tmp_path: Path,
) -> dict[str, Any]:
    audio_bytes = b"ID3-TEST-MP3-PAYLOAD"
    server, port = _start_audio_http_server(audio_bytes)
    try:
        saved_dir = tmp_path / "saved_pw"
        saved_dir.mkdir(parents=True, exist_ok=True)
        (saved_dir / "storage_state.json").write_text('{"cookies": [1]}', encoding="utf-8")

        url_gw = PlaywrightNotebookLMGateway(user_data_dir=saved_dir, page_factory=None)
        url_handle = AudioOverviewArtifactHandle(
            artifact_id="art_url_261",
            notebook_id="nb_261",
            host_profile=PodcastHostProfile(focus_prompt="URL download test"),
            state=AudioGenerationState.COMPLETED,
            audio_url=f"http://127.0.0.1:{port}/overview.mp3",
        )
        dl_service = AudioDownloaderService(gateway=cast("AudioDownloadGatewayProtocol", url_gw))
        url_artifact = dl_service.download(url_handle, tmp_path / "out_url")
    finally:
        server.shutdown()
        server.server_close()

    server2, port2 = _start_audio_http_server(b"ID3-SELECTOR-MP3")
    try:
        downloaded_url = f"http://127.0.0.1:{port2}/selector_audio.mp3"
        button_clicked = False

        def _mark_button_clicked() -> None:
            nonlocal button_clicked
            button_clicked = True

        class _FakeAudioAndButtonPage:
            def __init__(self) -> None:
                self.transcript_segments = [
                    {
                        "speaker": "Host A",
                        "start_time_seconds": 0.0,
                        "end_time_seconds": 4.5,
                        "text": "Welcome to NotebookBridge.",
                    }
                ]

            def locator(self, selector: str) -> _DualSelectorFakeLocator:
                # DOM contains BOTH a Download <button> (no href/src) AND <audio><source src="...">
                if selector == "audio source":
                    return _DualSelectorFakeLocator(1, src=downloaded_url)
                if selector == "button[aria-label*='Download']":
                    return _DualSelectorFakeLocator(1, on_click=_mark_button_clicked)
                return _DualSelectorFakeLocator(0)

        page_gw = PlaywrightNotebookLMGateway(
            user_data_dir=empty_profile,
            page_factory=_FakeAudioAndButtonPage,
        )
        page_handle = AudioOverviewArtifactHandle(
            artifact_id="art_page_261",
            notebook_id="nb_261",
            host_profile=PodcastHostProfile(focus_prompt="Selector download test"),
            state=AudioGenerationState.COMPLETED,
            audio_url=None,
        )
        audio_p, transcript_p, segs = page_gw.download_audio_and_transcript(
            page_handle, tmp_path / "out_page"
        )
    finally:
        server2.shutdown()
        server2.server_close()

    result: dict[str, Any] = {
        "url_artifact": url_artifact,
        "page_audio_path": audio_p,
        "page_transcript_path": transcript_p,
        "page_segments": segs,
        "button_clicked_when_audio_present": button_clicked,
    }
    result.update(_exercise_button_expect_download(empty_profile, tmp_path))
    return result


@when("inspecting the app default target_gateway, audio_gateway, and audio_download_gateway")
def when_inspect_default_wired_gateways(
    wiring_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = wiring_context["tmp_path"]
    empty_profile: Path = wiring_context["empty_profile"]
    default_app: NotebookBridgeUniversalApp = wiring_context["default_app"]

    # 1. Verify page.on_disconnect closes gateways alongside coordinator.shutdown()
    class _ClosableGateway:
        def __init__(self) -> None:
            self.closed = False

        def close(self) -> None:
            self.closed = True

    closable_gw = _ClosableGateway()
    disconnect_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=closable_gw,
        audio_gateway=closable_gw,
        audio_download_gateway=closable_gw,
    )
    _sess, disconnect_page, _conn = _create_real_flet_session()
    disconnect_app.main(disconnect_page)
    assert callable(disconnect_page.on_disconnect)
    disconnect_handler = cast("Callable[[ft.Event[ft.Page]], Any]", disconnect_page.on_disconnect)
    disconnect_handler(ft.Event(name="disconnect", control=disconnect_page))
    wiring_context["closable_gw_closed"] = closable_gw.closed

    # 2. Verify unauthenticated PlaywrightNotebookLMGateway fails fast without launching Chromium
    unauth_has_session, chromium_launched, guard_errors = _exercise_unauthenticated_guards(
        empty_profile, tmp_path, monkeypatch
    )
    wiring_context["unauth_has_session"] = unauth_has_session
    wiring_context["chromium_launched"] = chromium_launched
    wiring_context["guard_errors"] = guard_errors

    # 3. Verify Audio Studio action on default-wired app hits session guard (NOT Unconfigured error)
    sess, page, _conn = _create_real_flet_session()
    default_app.workspace_state.sync_state_dir(tmp_path / "state")
    default_app.workspace_state.downloads_dir = tmp_path / "downloads"
    default_app.main(page)
    default_app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)
    assert sess.get_page_patch() is not None
    _click_button(_walk_controls(page), "Generate Audio Overview")
    wiring_context["audio_studio_error"] = default_app.workspace_state.last_error

    # Verify explicit None on build_target_provider remains intact
    try:
        build_target_provider("NotebookLM", gateway=None)
    except ValidationError as exc:
        wiring_context["explicit_none_target_error"] = str(exc)

    # 4. Verify has_saved_session() detection across cookie artifact filenames
    session_checks: dict[str, bool] = {}
    for idx, rel in enumerate(
        ("storage_state.json", "cookies.json", "Default/Cookies", "Default/Network/Cookies")
    ):
        prof_dir = tmp_path / f"prof_{idx}"
        artifact_file = prof_dir / rel
        artifact_file.parent.mkdir(parents=True, exist_ok=True)
        artifact_file.write_text("", encoding="utf-8")
        empty_check = PlaywrightNotebookLMGateway(user_data_dir=prof_dir).has_saved_session()
        artifact_file.write_text('{"cookies": []}', encoding="utf-8")
        nonempty_check = PlaywrightNotebookLMGateway(user_data_dir=prof_dir).has_saved_session()
        session_checks[rel] = (not empty_check) and nonempty_check
    wiring_context["session_checks"] = session_checks

    # 5-7. Verify download_audio_and_transcript() via handle.audio_url, audio/button DOM,
    # and expect_download()
    wiring_context.update(_exercise_audio_downloads(empty_profile, tmp_path))


@then(
    "all three gateways should resolve to wired PlaywrightNotebookLMGateway instances "
    "without Unconfigured errors"
)
def then_verify_default_wired_gateways_and_guards(wiring_context: dict[str, Any]) -> None:
    default_app: NotebookBridgeUniversalApp = wiring_context["default_app"]
    explicit_none_app: NotebookBridgeUniversalApp = wiring_context["explicit_none_app"]
    partial_none_app: NotebookBridgeUniversalApp = wiring_context["partial_none_app"]
    run_app_instance = wiring_context["run_app_instance"]

    # Default auto-wiring creates shared PlaywrightNotebookLMGateway across all 3 attributes
    assert isinstance(default_app._target_gateway, PlaywrightNotebookLMGateway)  # noqa: SLF001
    assert isinstance(default_app._audio_gateway, PlaywrightNotebookLMGateway)  # noqa: SLF001
    assert isinstance(
        default_app._audio_download_gateway,  # noqa: SLF001
        PlaywrightNotebookLMGateway,
    )
    assert default_app._target_gateway is default_app._audio_gateway  # noqa: SLF001
    assert default_app._audio_gateway is default_app._audio_download_gateway  # noqa: SLF001

    assert isinstance(run_app_instance, NotebookBridgeUniversalApp)
    assert isinstance(run_app_instance._target_gateway, PlaywrightNotebookLMGateway)  # noqa: SLF001
    assert isinstance(run_app_instance._audio_gateway, PlaywrightNotebookLMGateway)  # noqa: SLF001
    assert isinstance(
        run_app_instance._audio_download_gateway,  # noqa: SLF001
        PlaywrightNotebookLMGateway,
    )

    # Explicit None preservation
    assert explicit_none_app._target_gateway is None  # noqa: SLF001
    assert explicit_none_app._audio_gateway is None  # noqa: SLF001
    assert explicit_none_app._audio_download_gateway is None  # noqa: SLF001

    assert partial_none_app._target_gateway is None  # noqa: SLF001
    assert isinstance(partial_none_app._audio_gateway, PlaywrightNotebookLMGateway)  # noqa: SLF001
    assert isinstance(
        partial_none_app._audio_download_gateway,  # noqa: SLF001
        PlaywrightNotebookLMGateway,
    )

    assert wiring_context["closable_gw_closed"] is True

    # Unauthenticated guard assertions
    assert wiring_context["unauth_has_session"] is False
    assert wiring_context["chromium_launched"] is False
    expected_guard = (
        "NotebookLM session is not authenticated. "
        "Run 'notebookbridge auth' or click 'Authenticate NotebookLM'."
    )
    guard_errors = wiring_context["guard_errors"]
    assert set(guard_errors) == {
        "select_notebook",
        "upload_source",
        "delete_source",
        "trigger_audio_overview",
        "download_audio_and_transcript",
    }
    for msg in guard_errors.values():
        assert msg == expected_guard

    # Audio Studio surfaced session guard (NOT "Unconfigured")
    studio_err = wiring_context["audio_studio_error"]
    assert studio_err is not None
    assert "not configured" not in studio_err.technical_summary.lower()
    assert "not authenticated" in studio_err.technical_summary.lower()

    assert (
        "requires an authenticated NotebookLMGateway"
        in wiring_context["explicit_none_target_error"]
    )
    assert all(wiring_context["session_checks"].values())

    # AudioDownloadGatewayProtocol downloads via handle.audio_url
    url_artifact = wiring_context["url_artifact"]
    assert Path(url_artifact.audio_path).name == "art_url_261.mp3"
    assert Path(url_artifact.transcript_path).name == "art_url_261_transcript.json"
    assert Path(url_artifact.audio_path).read_bytes() == b"ID3-TEST-MP3-PAYLOAD"
    loaded_transcript = json.loads(Path(url_artifact.transcript_path).read_text(encoding="utf-8"))
    assert loaded_transcript["segments"] == []

    # AudioDownloadGatewayProtocol selector order & dual audio/button DOM behavior
    dl_selectors = SELECTOR_FALLBACKS["download_audio"]
    assert dl_selectors.index("audio source") < dl_selectors.index("button[aria-label*='Download']")
    assert dl_selectors.index("audio[src]") < dl_selectors.index("button[aria-label*='Download']")
    assert dl_selectors.index("a[download][href]") < dl_selectors.index(
        "button[aria-label*='Download']"
    )
    assert wiring_context["button_clicked_when_audio_present"] is False

    page_audio_path: Path = wiring_context["page_audio_path"]
    page_transcript_path: Path = wiring_context["page_transcript_path"]
    page_segments: list[TranscriptSegment] = wiring_context["page_segments"]
    assert page_audio_path.name == "art_page_261.mp3"
    assert page_transcript_path.name == "art_page_261_transcript.json"
    assert page_audio_path.read_bytes() == b"ID3-SELECTOR-MP3"
    assert len(page_segments) == 1
    assert isinstance(page_segments[0], TranscriptSegment)
    assert page_segments[0].speaker == "Host A"
    assert page_segments[0].text == "Welcome to NotebookBridge."
    transcript_json = json.loads(page_transcript_path.read_text(encoding="utf-8"))
    assert transcript_json["segments"][0]["text"] == "Welcome to NotebookBridge."

    # Button-only expect_download() capture & empty-download rejection
    btn_audio_path: Path = wiring_context["btn_audio_path"]
    assert btn_audio_path.read_bytes() == b"ID3-EXPECT-DOWNLOAD-MP3"
    assert "yielded no audio URL or download bytes" in wiring_context["empty_btn_error"]
    assert wiring_context["empty_btn_out_exists"] is False
    assert "Disk full during save_as" in wiring_context["save_as_error"]


# --- Scenario 3: Decoupled targets.py & Real REMOTE_SERVER Dispatch to WebDashboard ---


@scenario(
    "../../features/e2e/gui_production_parity_ux.feature",
    "Dispatching ingestion jobs and streaming telemetry in REMOTE_SERVER mode",
)
def test_remote_server_dispatch_to_web_dashboard() -> None:
    """BDD Scenario 3: Decoupled targets.py and REMOTE_SERVER dispatch to WebDashboard."""


@given(
    "a running WebDashboard server with a PipelineCoordinator job executor "
    'and NotebookBridgeUniversalApp set to "REMOTE_SERVER"',
    target_fixture="remote_context",
)
def given_running_dashboard_and_remote_app(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    empty_profile = tmp_path / "empty_pw_profile"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(empty_profile))

    # 1. Start in-process WebDashboard backed by server PipelineCoordinator
    server_coordinator = PipelineCoordinator()
    dashboard_url = server_coordinator.start_dashboard_server(host="127.0.0.1", port=0)

    # 2. Prepare local source file and NotebookBridgeUniversalApp in REMOTE_SERVER mode
    source_file = tmp_path / "remote_note.md"
    source_file.write_text(
        "# Remote Ingestion Note\n\nContent dispatched to WebDashboard.",
        encoding="utf-8",
    )

    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    app.workspace_state.sync_state_dir(tmp_path / "client_state")
    app.workspace_state.downloads_dir = tmp_path / "client_downloads"
    app.workspace_state.target_backend = "Obsidian"
    app.load_candidate_sources_from_path(str(source_file), update_ui=False)
    app.set_runtime_mode("REMOTE_SERVER", endpoint=dashboard_url)

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.MONITOR_EXTRACT.value)
    assert sess.get_page_patch() is not None

    ctx: dict[str, Any] = {
        "tmp_path": tmp_path,
        "server_coordinator": server_coordinator,
        "dashboard_url": dashboard_url,
        "app": app,
        "page": page,
        "source_file": source_file,
    }
    try:
        yield ctx
    finally:
        server_coordinator.stop_dashboard_server()


@when("the user executes an ingestion job from Monitor & Extract targeting the remote endpoint")
def when_execute_remote_ingestion_from_monitor(
    remote_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = remote_context["tmp_path"]
    dashboard_url: str = remote_context["dashboard_url"]
    app: NotebookBridgeUniversalApp = remote_context["app"]
    page: ft.Page = remote_context["page"]

    # 1. Verify bare WebDashboard() instantiation with zero constructor arguments
    bare_dashboard = WebDashboard()
    bare_client = TestClient(bare_dashboard.app)
    bare_vault = tmp_path / "bare_obsidian_vault"

    bare_ok_resp = bare_client.post(
        "/api/v1/jobs/ingest",
        json={
            "target_backend": "Obsidian",
            "vault_dir": str(bare_vault),
            "max_words": 500_000,
            "consolidation_mode": "full_sync",
            "documents": [
                {
                    "id": "bare_doc_1",
                    "title": "Bare Endpoint Doc",
                    "content": "Standalone fallback consolidation content.",
                    "source_url": "",
                }
            ],
        },
    )
    bare_invalid_resp = bare_client.post(
        "/api/v1/jobs/ingest",
        json={
            "target_backend": "UnknownBackend",
            "documents": [],
        },
    )
    bare_notebooklm_resp = bare_client.post(
        "/api/v1/jobs/ingest",
        json={
            "target_backend": "NotebookLM",
            "documents": [],
        },
    )
    remote_context["bare_ok_resp"] = bare_ok_resp
    remote_context["bare_vault"] = bare_vault
    remote_context["bare_events"] = bare_dashboard.event_hub.get_recent_events(limit=20)
    remote_context["bare_invalid_resp"] = bare_invalid_resp
    remote_context["bare_notebooklm_resp"] = bare_notebooklm_resp

    # 2. Spy on httpx.post while clicking "Execute Ingestion Job" in Monitor & Extract
    post_calls: list[dict[str, Any]] = []
    real_httpx_post = httpx.post

    def _spy_post(url: str, *args: Any, **kwargs: Any) -> httpx.Response:
        post_calls.append({"url": url, "json": kwargs.get("json")})
        return real_httpx_post(url, *args, **kwargs)

    monkeypatch.setattr(httpx, "post", _spy_post)

    # Also capture coordinator progress events from Monitor & Extract
    ui_progress_steps: list[tuple[int, str]] = []
    app.coordinator.event_hub.subscribe(
        lambda evt: (
            ui_progress_steps.append(
                (int(evt.payload["progress"]), str(evt.payload.get("stage", "")))
            )
            if isinstance(evt.payload.get("progress"), int)
            else None
        )
    )

    _click_button(_walk_controls(page), "Execute Ingestion Job")
    remote_context["gui_post_calls"] = list(post_calls)
    remote_context["ui_progress_steps"] = list(ui_progress_steps)
    remote_context["ui_events_after_success"] = app.coordinator.event_hub.get_recent_events(
        limit=50
    )
    remote_context["gui_job_progress"] = app.get_job_progress()
    remote_context["gui_stage_label"] = app.get_stage_status_label()

    # Verify MonitorExtractWorkspace._on_launch_dashboard passes app._target_gateway
    launch_calls: list[dict[str, Any]] = []
    sentinel_gw = object()
    orig_start_dashboard = app.coordinator.start_dashboard_server
    monkeypatch.setattr(app, "_target_gateway", sentinel_gw)
    monkeypatch.setattr(
        app.coordinator,
        "start_dashboard_server",
        lambda host="127.0.0.1", port=0, *, target_gateway=None: (
            launch_calls.append({"host": host, "port": port, "target_gateway": target_gateway})
            or "http://127.0.0.1:9999"
        ),
    )
    _click_button(_walk_controls(page), "Launch WebDashboard")
    monkeypatch.setattr(app.coordinator, "start_dashboard_server", orig_start_dashboard)
    monkeypatch.setattr(app, "_target_gateway", None)
    remote_context["launch_calls"] = launch_calls

    # 3. Exercise PipelineCoordinator.run_remote_ingestion() directly
    #    for exact 0 -> 25 -> 75 -> 100 progress sequence
    direct_progress: list[tuple[int, str]] = []
    direct_coordinator = PipelineCoordinator()
    direct_state = GuiWorkspaceState(
        state_dir=tmp_path / "direct_state",
        downloads_dir=tmp_path / "direct_downloads",
        target_backend="Obsidian",
        extracted_documents=[
            SourceDocument(
                id="direct_1",
                title="Direct Remote Doc",
                content="Direct remote dispatch document payload.",
            )
        ],
    )
    direct_result = direct_coordinator.run_remote_ingestion(
        direct_state,
        f"{dashboard_url}/",
        progress_callback=lambda pct, stage: direct_progress.append((pct, stage)),
    )
    remote_context["direct_progress"] = direct_progress
    remote_context["direct_result"] = direct_result
    remote_context["direct_events"] = direct_coordinator.event_hub.get_recent_events(limit=50)

    # 4. Exercise HTTP 400 and httpx.HTTPError failure handling -> ValidationError
    bad_backend_state = GuiWorkspaceState(
        state_dir=tmp_path / "bad_state",
        downloads_dir=tmp_path / "bad_downloads",
        target_backend="NotebookLM",
        extracted_documents=[
            SourceDocument(id="bad_1", title="Bad Doc", content="Will fail with 400")
        ],
    )
    http_400_error = ""
    try:
        direct_coordinator.run_remote_ingestion(bad_backend_state, dashboard_url)
    except ValidationError as exc:
        http_400_error = str(exc)

    # Verify NotebookBridgeUniversalApp records friendly error in REMOTE_SERVER mode on HTTP 400
    app.workspace_state.target_backend = "NotebookLM"
    app.execute_ingestion_job_async()
    remote_context["app_remote_error"] = app.workspace_state.last_error

    def _failing_post(url: str, *args: Any, **kwargs: Any) -> httpx.Response:
        _ = (args, kwargs)
        msg = "Connection refused"
        raise httpx.ConnectError(msg, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", _failing_post)
    transport_error = ""
    try:
        direct_coordinator.run_remote_ingestion(direct_state, "http://127.0.0.1:9")
    except ValidationError as exc:
        transport_error = str(exc)

    remote_context["http_400_error"] = http_400_error
    remote_context["transport_error"] = transport_error


@then(
    "NotebookBridgeUniversalApp should POST the job to "
    '"/api/v1/jobs/ingest" and stream 0 to 100 percent progress updates'
)
def then_verify_remote_dispatch_and_targets_decoupling(remote_context: dict[str, Any]) -> None:
    tmp_path: Path = remote_context["tmp_path"]
    dashboard_url: str = remote_context["dashboard_url"]

    # 1. Verify decoupled targets.py & re-exports + zero circular import + hiddenimports
    targets_mod = importlib.import_module("notebookbridge.gui.targets")
    assert targets_mod.ObsidianTargetProvider is ObsidianTargetProvider
    assert targets_mod.build_target_provider is build_target_provider
    assert pipeline_module.ObsidianTargetProvider is targets_mod.ObsidianTargetProvider
    assert pipeline_module.build_target_provider is targets_mod.build_target_provider
    assert ObsidianTargetProvider.__module__ == "notebookbridge.gui.targets"
    assert build_target_provider.__module__ == "notebookbridge.gui.targets"

    web_dash_source = inspect.getsource(web_dashboard_module)
    assert "notebookbridge.gui.pipeline" not in web_dash_source

    spec_text = Path("packaging/notebookbridge.spec").read_text(encoding="utf-8")
    assert '"notebookbridge.gui.targets"' in DEFAULT_SPEC_CONTENT
    assert '"notebookbridge.gui.targets"' in spec_text

    # 2. Verify bare WebDashboard() POST /api/v1/jobs/ingest responses & events
    bare_ok_resp = remote_context["bare_ok_resp"]
    assert bare_ok_resp.status_code == 200
    bare_json = bare_ok_resp.json()
    assert bare_json["status"] == "completed"
    assert bare_json["bundles_count"] >= 1
    bare_vault: Path = remote_context["bare_vault"]
    assert list(bare_vault.rglob("*.md")), "Bare WebDashboard Obsidian bundle was not written"
    bare_event_types = [e.event_type for e in remote_context["bare_events"]]
    assert "pipeline_progress" in bare_event_types
    assert "pipeline_completed" in bare_event_types

    assert remote_context["bare_invalid_resp"].status_code == 400
    assert remote_context["bare_notebooklm_resp"].status_code == 400

    # 3. Verify Monitor & Extract REMOTE_SERVER execution hit POST /api/v1/jobs/ingest
    gui_post_calls = remote_context["gui_post_calls"]
    assert len(gui_post_calls) >= 1
    first_post = gui_post_calls[0]
    assert first_post["url"] == f"{dashboard_url}/api/v1/jobs/ingest"
    posted_json = first_post["json"]
    assert posted_json["target_backend"] == "Obsidian"
    assert len(posted_json["documents"]) == 1
    assert posted_json["documents"][0]["title"]
    assert "Content dispatched to WebDashboard." in posted_json["documents"][0]["content"]

    assert remote_context["gui_job_progress"] == 100
    assert remote_context["gui_stage_label"] == "Ingestion complete"
    ui_progress_pcts = [pct for pct, _ in remote_context["ui_progress_steps"]]
    assert ui_progress_pcts == [0, 25, 75, 100]
    ui_completed_events = [
        e for e in remote_context["ui_events_after_success"] if e.event_type == "pipeline_completed"
    ]
    assert len(ui_completed_events) == 1
    assert len(remote_context["launch_calls"]) == 1
    assert remote_context["launch_calls"][0]["target_gateway"] is not None
    gui_vault = tmp_path / "client_downloads" / "obsidian_vault"
    assert list(gui_vault.rglob("*.md")), "Remote WebDashboard should write Obsidian bundle"

    # 4. Verify direct run_remote_ingestion 0 -> 25 -> 75 -> 100 progress & forwarded events
    direct_progress_pcts = [pct for pct, _ in remote_context["direct_progress"]]
    assert direct_progress_pcts == [0, 25, 75, 100]
    assert remote_context["direct_result"]["status"] == "completed"
    direct_hub_progress_pcts = [
        e.payload["progress"]
        for e in remote_context["direct_events"]
        if isinstance(e.payload.get("progress"), int)
    ]
    assert direct_hub_progress_pcts == [0, 25, 75, 100]
    direct_completed_events = [
        e for e in remote_context["direct_events"] if e.event_type == "pipeline_completed"
    ]
    assert len(direct_completed_events) == 1
    direct_event_types = [e.event_type for e in remote_context["direct_events"]]
    assert "pipeline_progress" in direct_event_types
    assert "pipeline_completed" in direct_event_types
    forwarded_stages = [e.payload.get("stage") for e in remote_context["direct_events"]]
    assert "Consolidating source bundles" in forwarded_stages

    # 5. Verify HTTP 400 and transport errors map to ValidationError and app records last_error
    assert "400" in remote_context["http_400_error"]
    assert "Connection refused" in remote_context["transport_error"]
    app_remote_err = remote_context["app_remote_error"]
    assert app_remote_err is not None
    assert "400" in app_remote_err.technical_summary


# --- Scenario 4: Share Link Import, Inspect Modal & Global Error Banner ---


@scenario(
    "../../features/e2e/gui_production_parity_ux.feature",
    (
        "Importing preset share links, inspecting detailed source tokens, "
        "and viewing global error banner"
    ),
)
def test_share_link_import_inspect_modal_and_global_error_banner() -> None:
    """BDD Scenario 4: Share link import, token inspect modal, and global error banner."""


@given(
    "a mounted NotebookBridgeUniversalApp with a preset share link, synced state entries, "
    "and a failing action",
    target_fixture="ux_context",
)
def given_mounted_app_with_share_link_and_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    empty_profile = tmp_path / "empty_pw_profile"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(empty_profile))

    state_dir = tmp_path / "ux_state"
    downloads_dir = tmp_path / "ux_downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    doc_content = (
        "Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu "
        "detailed inspection preview payload."
    )
    doc_hash = ContentHash.from_payload(doc_content)
    seeded_state = IngestionState()
    seeded_state.register_source("src_inspect_1", doc_hash, "remote_inspect_1")
    AtomicJsonStateRepository(state_dir / "state.json").save(seeded_state)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="src_inspect_1",
            title="Inspectable Document",
            content=doc_content,
            metadata=ContextMetadata(
                title="Inspectable Document",
                file_format=".md",
                is_local=True,
            ),
            content_hash=doc_hash,
        )
    ]

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    assert sess.get_page_patch() is not None

    share_url = ViralityShareEngine().generate_share_link(
        "shared_obsidian_team",
        {
            "name": "shared_obsidian_team",
            "description": "Shared team Obsidian preset",
            "target_provider": "obsidian",
            "boilerplate_clean_level": "aggressive",
        },
    )

    return {
        "tmp_path": tmp_path,
        "app": app,
        "sess": sess,
        "page": page,
        "share_url": share_url,
        "doc_content": doc_content,
        "doc_hash": str(doc_hash),
    }


@when(
    'the user imports the share link, clicks "Inspect" on a state entry, '
    "and triggers a validation error in another workspace"
)
def when_import_share_link_inspect_entry_and_trigger_error(ux_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ux_context["app"]
    page: ft.Page = ux_context["page"]
    share_url: str = ux_context["share_url"]

    # 1. Malformed share link triggers friendly error + global banner (Clear Error)
    app.navigate_to_view(WorkspaceName.SETUP_PRESETS.value)
    controls = _walk_controls(page)
    import_field = _find_textfield(controls, "Import Shared Preset URL")
    import_field.value = "https://notebookbridge.com/share?invalid=1"
    _click_button(controls, "Import Share Link")

    ux_context["malformed_error"] = app.workspace_state.last_error
    banner_after_malformed = app._error_banner_container  # noqa: SLF001
    ux_context["banner_visible_after_malformed"] = bool(
        banner_after_malformed is not None and banner_after_malformed.visible
    )
    ux_context["banner_texts_after_malformed"] = _all_texts(_walk_controls(banner_after_malformed))

    _click_button(_walk_controls(banner_after_malformed), "Clear Error")
    ux_context["error_after_clear"] = app.workspace_state.last_error
    ux_context["banner_visible_after_clear"] = bool(
        banner_after_malformed is not None and banner_after_malformed.visible
    )

    # 2. Valid share link registers preset and updates dropdown + target_backend
    controls = _walk_controls(page)
    import_field = _find_textfield(controls, "Import Shared Preset URL")
    import_field.value = share_url
    _click_button(controls, "Import Share Link")

    setup_ws = cast(
        "SetupPresetsWorkspace",
        app._workspaces[WorkspaceName.SETUP_PRESETS.value],  # noqa: SLF001
    )
    ux_context["imported_preset"] = setup_ws._presets.get_preset("shared_obsidian_team")  # noqa: SLF001
    ux_context["dropdown_value"] = (
        setup_ws._preset_dropdown_ref.value  # noqa: SLF001
        if setup_ws._preset_dropdown_ref is not None  # noqa: SLF001
        else None
    )
    dropdown_opts = (
        setup_ws._preset_dropdown_ref.options  # noqa: SLF001
        if setup_ws._preset_dropdown_ref is not None  # noqa: SLF001
        else []
    )
    ux_context["dropdown_options"] = [opt.key for opt in dropdown_opts]

    # 3. State Inspector: click "Inspect" on src_inspect_1 -> opens AlertDialog
    app.navigate_to_view("State Inspector")
    _click_button(_walk_controls(page), "Inspect")
    inspect_dialog = page.pop_dialog()
    ux_context["inspect_dialog"] = inspect_dialog
    ux_context["inspect_dialog_texts"] = "\n".join(_all_texts(_walk_controls(inspect_dialog)))
    assert isinstance(inspect_dialog, ft.AlertDialog)
    assert any(
        isinstance(act, ft.TextButton) and act.content == "Close"
        for act in (inspect_dialog.actions or [])
    )

    # 4. Trigger validation error in Audio Studio and verify _content_container identity
    app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)
    orig_content_container = app._content_container  # noqa: SLF001
    orig_controls = _walk_controls(orig_content_container)
    orig_nb_field = _find_textfield(orig_controls, "Notebook ID")

    _click_button(orig_controls, "Generate Audio Overview")
    ux_context["content_container_same"] = (
        app._content_container is orig_content_container  # noqa: SLF001
    )
    ux_context["inner_control_identity_same"] = orig_nb_field in _walk_controls(
        app._content_container  # noqa: SLF001
    )

    banner_across_workspaces: dict[str, bool] = {}
    for ws_name in app.get_view_names():
        app.navigate_to_view(ws_name)
        banner = app._error_banner_container  # noqa: SLF001
        banner_across_workspaces[ws_name] = bool(banner is not None and banner.visible)
    ux_context["banner_across_workspaces"] = banner_across_workspaces

    # 5. Minimal host stub without _sync_error_banner must never raise AttributeError
    stub = _HostAppStub(
        state_dir=ux_context["tmp_path"] / "stub_state",
        downloads_dir=ux_context["tmp_path"] / "stub_downloads",
    )
    _stub_sess, stub_page, _stub_conn = _create_real_flet_session()
    stub._page = stub_page  # noqa: SLF001
    stub_ws = StateDiagnosticsWorkspace(stub)
    stub_ws.record_error(ValidationError("Stub error without _sync_error_banner"))
    stub_ws.update_page()
    ux_context["stub_last_error"] = stub.workspace_state.last_error


@then(
    "ViralityShareEngine.decode_share_link should apply the preset, "
    "the inspect modal should show char/word/token stats, "
    "and the global error banner should render on every workspace"
)
def then_verify_share_inspect_and_error_banner(ux_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ux_context["app"]
    page: ft.Page = ux_context["page"]

    # Share link error + recovery + valid preset registration
    assert ux_context["malformed_error"] is not None
    assert ux_context["banner_visible_after_malformed"] is True
    malformed_banner_text = "\n".join(ux_context["banner_texts_after_malformed"])
    assert "invalid" in malformed_banner_text.lower() or "data" in malformed_banner_text.lower()
    assert ux_context["error_after_clear"] is None
    assert ux_context["banner_visible_after_clear"] is False

    assert ux_context["imported_preset"]["name"] == "shared_obsidian_team"
    assert ux_context["dropdown_value"] == "shared_obsidian_team"
    assert "shared_obsidian_team" in ux_context["dropdown_options"]
    assert app.workspace_state.target_backend == "Obsidian"
    assert app.get_config_value("target_backend") == "Obsidian"

    # Detailed source inspection modal
    dialog = ux_context["inspect_dialog"]
    assert isinstance(dialog, ft.AlertDialog)
    doc_content: str = ux_context["doc_content"]
    dialog_text: str = ux_context["inspect_dialog_texts"]
    assert str(len(doc_content)) in dialog_text
    assert str(len(doc_content.split())) in dialog_text
    assert str(len(doc_content) // 4) in dialog_text
    assert ux_context["doc_hash"] in dialog_text
    assert "sync_attempts" in dialog_text.lower() or "0" in dialog_text
    assert "file_type" in dialog_text.lower() or "txt" in dialog_text.lower()
    assert "detailed inspection preview payload." in dialog_text

    # Global error banner layout, non-destructive update, and cross-workspace visibility
    root_col = page.controls[0]
    assert isinstance(root_col, ft.Column)
    assert root_col.controls[0] is app._error_banner_container  # noqa: SLF001
    assert root_col.controls[1] is app._content_container  # noqa: SLF001
    assert ux_context["content_container_same"] is True
    assert ux_context["inner_control_identity_same"] is True
    assert len(ux_context["banner_across_workspaces"]) == 6
    assert all(ux_context["banner_across_workspaces"].values())

    banner_buttons = [
        c.content
        for c in _walk_controls(app._error_banner_container)  # noqa: SLF001
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
    ]
    assert "Clear Error" in banner_buttons
    assert "Dismiss" not in banner_buttons

    # Minimal stub without _sync_error_banner succeeded cleanly
    assert ux_context["stub_last_error"] is not None

    # Verify Playwright E2E drawer locator tightened to exact ^Dismiss$
    e2e_src = (
        Path("tests/e2e/gui/test_gui_playwright_browser_e2e.py").read_text(encoding="utf-8")
        + "\n"
        + Path("tests/e2e/gui/flet_helpers.py").read_text(encoding="utf-8")
    )
    assert 're.compile(r"^Dismiss$")' in e2e_src


# --- Scenario 5: Shared FilePicker Helpers Across Workspaces ---


@scenario(
    "../../features/e2e/gui_production_parity_ux.feature",
    "Selecting paths with FilePicker browse buttons on Local Scan, Config, and Extractor tabs",
)
def test_file_picker_browse_buttons_across_workspaces() -> None:
    """BDD Scenario 5: Shared FilePicker browse controls on Scan, Extractor, Inspector, Config."""


@given(
    "a mounted NotebookBridgeUniversalApp on a real Flet Session with FilePicker services",
    target_fixture="picker_context",
)
def given_mounted_app_with_file_picker_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    empty_profile = tmp_path / "empty_pw_profile"
    empty_profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(empty_profile))

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    state_dir = tmp_path / "fp_state"
    downloads_dir = tmp_path / "fp_downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir

    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page

    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)

    try:
        app.main(page)
        assert sess.get_page_patch() is not None
        yield {
            "tmp_path": tmp_path,
            "app": app,
            "sess": sess,
            "page": page,
            "conn": conn,
        }
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)
        conn.loop = None  # type: ignore[assignment]


@when(
    "inspecting controls on Local & Cloud, Notebook Extractor, "
    "State Inspector, and Settings & Overrides"
)
def when_trigger_file_picker_browse_buttons(
    picker_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app: NotebookBridgeUniversalApp = picker_context["app"]
    page: ft.Page = picker_context["page"]
    tmp_path: Path = picker_context["tmp_path"]

    # Setup & Presets registers the shared FilePicker on page.services eagerly
    pickers = [svc for svc in page.services if isinstance(svc, ft.FilePicker)]
    assert len(pickers) == 1
    picker = pickers[0]

    scan_dir = tmp_path / "picked_scan_dir"
    export_dir = tmp_path / "picked_export_dir"
    history_file = tmp_path / "picked_sync_history.json"
    import_cfg_file = tmp_path / "picked_import_config.json"
    export_cfg_file = tmp_path / "picked_export_config.json"

    dir_queue: list[str] = [str(scan_dir), str(export_dir)]
    save_queue: list[str] = [str(history_file), str(export_cfg_file)]
    dir_calls: list[dict[str, Any]] = []
    pick_calls: list[dict[str, Any]] = []
    save_calls: list[dict[str, Any]] = []

    sources_ws = cast(
        "SourcesDiscoveryWorkspace",
        app._workspaces[WorkspaceName.SOURCES_DISCOVERY.value],  # noqa: SLF001
    )
    monitor_ws = cast(
        "MonitorExtractWorkspace",
        app._workspaces[WorkspaceName.MONITOR_EXTRACT.value],  # noqa: SLF001
    )
    diag_ws = cast(
        "StateDiagnosticsWorkspace",
        app._workspaces[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value],  # noqa: SLF001
    )

    done_event = threading.Event()
    for ws_obj in (sources_ws, monitor_ws, diag_ws):
        orig_update = ws_obj.update_page
        orig_record = ws_obj.record_error

        def _make_wrapped_update(fn: Callable[[], None]) -> Callable[[], None]:
            def _wrapped() -> None:
                fn()
                done_event.set()

            return _wrapped

        def _make_wrapped_record(
            fn: Callable[[BaseException, ft.Text | None], None],
        ) -> Callable[[BaseException, ft.Text | None], None]:
            def _wrapped(exc: BaseException, feedback_control: ft.Text | None = None) -> None:
                fn(exc, feedback_control)
                done_event.set()

            return _wrapped

        monkeypatch.setattr(ws_obj, "update_page", _make_wrapped_update(orig_update))
        monkeypatch.setattr(ws_obj, "record_error", _make_wrapped_record(orig_record))

    async def _fake_get_directory_path(**kwargs: Any) -> str | None:
        dir_calls.append(kwargs)
        return dir_queue.pop(0)

    async def _fake_pick_files(**kwargs: Any) -> list[Any]:
        pick_calls.append(kwargs)
        return [SimpleNamespace(path=str(import_cfg_file))]

    async def _fake_save_file(**kwargs: Any) -> str | None:
        save_calls.append(kwargs)
        return save_queue.pop(0)

    monkeypatch.setattr(picker, "get_directory_path", _fake_get_directory_path)
    monkeypatch.setattr(picker, "pick_files", _fake_pick_files)
    monkeypatch.setattr(picker, "save_file", _fake_save_file)

    # 1. Sources & Discovery -> Browse Scan Dir
    app.navigate_to_view(WorkspaceName.SOURCES_DISCOVERY.value)
    done_event.clear()
    _click_button(_walk_controls(page), "Browse Scan Dir")
    assert done_event.wait(timeout=2.0)
    picker_context["local_dir_field_value"] = _find_textfield(
        _walk_controls(page), "Local Directory Path"
    ).value
    picker_context["sources_local_dir_attr"] = sources_ws._local_dir_value  # noqa: SLF001

    # 2. Monitor & Extract -> Browse Export Dir
    app.navigate_to_view(WorkspaceName.MONITOR_EXTRACT.value)
    done_event.clear()
    _click_button(_walk_controls(page), "Browse Export Dir")
    assert done_event.wait(timeout=2.0)
    picker_context["export_dir_field_value"] = _find_textfield(
        _walk_controls(page), "Export Output Directory"
    ).value

    # 3. State Inspector -> Browse History Export
    app.navigate_to_view("State Inspector")
    done_event.clear()
    _click_button(_walk_controls(page), "Browse History Export")
    assert done_event.wait(timeout=2.0)
    picker_context["history_path_value"] = _find_textfield(
        _walk_controls(page), "Sync History Export Path"
    ).value

    # 4. Settings & Overrides -> Browse Import Config & Browse Export Config
    app.navigate_to_view("Settings & Overrides")
    done_event.clear()
    _click_button(_walk_controls(page), "Browse Import Config")
    assert done_event.wait(timeout=2.0)
    picker_context["import_config_path_value"] = _find_textfield(
        _walk_controls(page), "Config Export/Import Path"
    ).value

    done_event.clear()
    _click_button(_walk_controls(page), "Browse Export Config")
    assert done_event.wait(timeout=2.0)
    picker_context["export_config_path_value"] = _find_textfield(
        _walk_controls(page), "Config Export/Import Path"
    ).value

    # 5. Unsupported platform error on save_file surfaces global error banner
    async def _failing_save_file(**_kwargs: Any) -> str | None:
        msg = "Save dialog unsupported in web mode"
        raise ft.FletUnsupportedPlatformException(msg)

    monkeypatch.setattr(picker, "save_file", _failing_save_file)
    done_event.clear()
    _click_button(_walk_controls(page), "Browse Export Config")
    assert done_event.wait(timeout=2.0)

    picker_context.update(
        {
            "scan_dir": str(scan_dir),
            "export_dir": str(export_dir),
            "history_file": str(history_file),
            "import_cfg_file": str(import_cfg_file),
            "export_cfg_file": str(export_cfg_file),
            "dir_calls": dir_calls,
            "pick_calls": pick_calls,
            "save_calls": save_calls,
            "picker_count": len([svc for svc in page.services if isinstance(svc, ft.FilePicker)]),
        }
    )


@then(
    "FilePicker browse buttons should populate Local Directory Path, "
    "Export Output Directory, Sync History Export Path, and Config Export/Import Path"
)
def then_verify_file_picker_populated_paths(picker_context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = picker_context["app"]

    assert picker_context["picker_count"] == 1
    assert (
        Path(str(picker_context["local_dir_field_value"])).resolve()
        == Path(str(picker_context["scan_dir"])).resolve()
    )
    assert (
        Path(str(picker_context["sources_local_dir_attr"])).resolve()
        == Path(str(picker_context["scan_dir"])).resolve()
    )
    assert (
        Path(str(picker_context["export_dir_field_value"])).resolve()
        == Path(str(picker_context["export_dir"])).resolve()
    )
    assert (
        Path(str(picker_context["history_path_value"])).resolve()
        == Path(str(picker_context["history_file"])).resolve()
    )
    assert (
        Path(str(picker_context["import_config_path_value"])).resolve()
        == Path(str(picker_context["import_cfg_file"])).resolve()
    )
    assert (
        Path(str(picker_context["export_config_path_value"])).resolve()
        == Path(str(picker_context["export_cfg_file"])).resolve()
    )

    assert len(picker_context["dir_calls"]) == 2
    assert len(picker_context["pick_calls"]) == 1
    assert picker_context["pick_calls"][0]["allowed_extensions"] == ["json"]
    assert len(picker_context["save_calls"]) == 2
    assert picker_context["save_calls"][0]["allowed_extensions"] == ["json"]
    assert picker_context["save_calls"][1]["allowed_extensions"] == ["json"]

    assert app.workspace_state.last_error is not None
    assert "FletUnsupportedPlatformException" in app.workspace_state.last_error.technical_summary
    assert app._error_banner_container is not None  # noqa: SLF001
    assert app._error_banner_container.visible is True  # noqa: SLF001


# --- Scenario 6: UrlLauncher Context Isolation Against Destroyed Sessions ---


@scenario(
    "../../features/e2e/gui_production_parity_ux.feature",
    "Binding UrlLauncher service safely when Flet context holds a destroyed session page",
)
def test_url_launcher_isolates_from_destroyed_context_session() -> None:
    """BDD Scenario 6: UrlLauncher service binds to the target page despite stale _context_page."""


@given(
    "Flet context_page still references a garbage-collected destroyed Session page",
    target_fixture="stale_context_state",
)
def given_stale_destroyed_flet_context_page(tmp_path: Path) -> Any:
    def _create_and_destroy_page() -> ft.Page:
        sess, stale_page, _conn = _create_real_flet_session()
        assert sess.get_page_patch() is not None
        return stale_page

    stale_page = _create_and_destroy_page()
    gc.collect()
    token = _context_page.set(stale_page)
    try:
        yield {"tmp_path": tmp_path, "stale_page": stale_page}
    finally:
        _context_page.reset(token)


@when("building StateDiagnosticsWorkspace on a fresh active Flet Session page")
def when_building_state_diagnostics_with_stale_context(
    stale_context_state: dict[str, Any],
) -> None:
    tmp_path: Path = stale_context_state["tmp_path"]
    state_dir = tmp_path / "fresh_state"
    downloads_dir = tmp_path / "fresh_downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    app = _HostAppStub(state_dir=state_dir, downloads_dir=downloads_dir)
    sess, fresh_page, _conn = _create_real_flet_session()
    app._page = fresh_page  # noqa: SLF001
    workspace = StateDiagnosticsWorkspace(app)
    root = workspace.build()

    stale_context_state["sess"] = sess
    stale_context_state["fresh_page"] = fresh_page
    stale_context_state["root"] = root


@then(
    "UrlLauncher should attach to the fresh active page without raising "
    "a destroyed session RuntimeError"
)
def then_url_launcher_attached_to_fresh_page(stale_context_state: dict[str, Any]) -> None:
    fresh_page: ft.Page = stale_context_state["fresh_page"]
    stale_page: ft.Page = stale_context_state["stale_page"]
    assert stale_context_state["root"] is not None
    launchers = [svc for svc in fresh_page.services if isinstance(svc, ft.UrlLauncher)]
    assert len(launchers) == 1
    assert _context_page.get() is stale_page
