"""Shared fixtures, port allocation, and Chromium preflight for Tier 2 GUI E2E tests."""

from __future__ import annotations

import contextlib
import os
import re
import signal
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

import httpx
import pytest
from playwright.sync_api import Browser, Page, WebSocket, sync_playwright

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

_DEFAULT_READY_TIMEOUT_SECONDS = 60.0
_DEFAULT_TERMINATE_TIMEOUT_SECONDS = 5.0
_POLL_INTERVAL_SECONDS = 0.2
_ALLOCATED_PORTS: set[int] = set()


def _allocate_free_port() -> int:
    """Bind an ephemeral localhost TCP socket and return the assigned port."""
    worker_str = os.environ.get("PYTEST_XDIST_WORKER", "")
    worker_offset = 0
    if worker_str.startswith("gw"):
        with contextlib.suppress(ValueError):
            worker_offset = (int(worker_str.replace("gw", "")) + 1) * 1000

    start_port = 40000 + worker_offset
    for offset in range(900):
        candidate_port = start_port + offset
        if candidate_port in _ALLOCATED_PORTS:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", candidate_port))
            except OSError:
                continue
            else:
                _ALLOCATED_PORTS.add(candidate_port)
                return candidate_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
        _ALLOCATED_PORTS.add(port)
        return port


def _release_port(port: int) -> None:
    """Release an allocated port back to the pool."""
    _ALLOCATED_PORTS.discard(port)


def _read_log_tail(log_file: IO[str] | None, max_chars: int = 2000) -> str:
    """Read tail of a temporary server log file without raising."""
    if log_file is None:
        return ""
    try:
        log_file.flush()
        log_file.seek(0)
        content = log_file.read()
    except OSError:
        return ""
    else:
        return content[-max_chars:]


def _terminate_subprocess(
    process: subprocess.Popen[str],
    *,
    timeout: float = _DEFAULT_TERMINATE_TIMEOUT_SECONDS,
    is_windows: bool | None = None,
    subprocess_run: Callable[..., Any] | None = None,
) -> None:
    """Terminate a subprocess (and its process tree) cleanly, escalating to kill on timeout."""
    if process.poll() is not None:
        return

    on_windows = (os.name == "nt") if is_windows is None else is_windows
    runner = subprocess.run if subprocess_run is None else subprocess_run

    getpgid_fn = getattr(os, "getpgid", None)
    killpg_fn = getattr(os, "killpg", None)
    pgid: int | None = None
    if not on_windows and getpgid_fn is not None:
        with contextlib.suppress(OSError):
            pgid = getpgid_fn(process.pid)

    if on_windows:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            runner(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                check=False,
                capture_output=True,
                text=True,
            )
    elif pgid is not None and killpg_fn is not None:
        with contextlib.suppress(ProcessLookupError, OSError):
            killpg_fn(pgid, signal.SIGTERM)
    else:
        with contextlib.suppress(OSError):
            process.terminate()

    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if on_windows:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                runner(
                    ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                    check=False,
                    capture_output=True,
                    text=True,
                )
        elif pgid is not None and killpg_fn is not None:
            with contextlib.suppress(ProcessLookupError, OSError):
                killpg_fn(pgid, signal.SIGKILL)
        else:
            with contextlib.suppress(OSError):
                process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            process.wait(timeout=timeout)


def _wait_for_http_ready(
    url: str,
    *,
    process: subprocess.Popen[str] | None = None,
    log_file: IO[str] | None = None,
    timeout: float = _DEFAULT_READY_TIMEOUT_SECONDS,
) -> None:
    """Poll an HTTP endpoint until it returns 200 or raise if the process exits/times out."""
    deadline = time.monotonic() + timeout
    last_error: str = ""
    while time.monotonic() < deadline:
        if process is not None:
            exit_code = process.poll()
            if exit_code is not None:
                logs = _read_log_tail(log_file)
                msg = (
                    f"Server process exited prematurely with code {exit_code} "
                    f"while waiting for {url}. Logs:\n{logs}"
                )
                raise RuntimeError(msg)

        try:
            response = httpx.get(url, timeout=1.0, follow_redirects=True)
            if response.status_code < 400:
                return
            last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            last_error = str(exc)

        threading.Event().wait(_POLL_INTERVAL_SECONDS)

    logs = _read_log_tail(log_file)
    msg = f"Timed out after {timeout:.1f}s waiting for {url} ({last_error}). Logs:\n{logs}"
    raise TimeoutError(msg)


@contextlib.contextmanager
def managed_server_subprocess(
    cmd: list[str],
    *,
    ready_url: str,
    timeout: float = _DEFAULT_READY_TIMEOUT_SECONDS,
    env: dict[str, str] | None = None,
) -> Generator[subprocess.Popen[str], None, None]:
    """Launch a server subprocess in its own session, wait for readiness, and terminate on exit."""
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log_file:
        process = subprocess.Popen(  # noqa: S603
            cmd,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
            env=env,
        )
        try:
            _wait_for_http_ready(ready_url, process=process, log_file=log_file, timeout=timeout)
            yield process
        finally:
            _terminate_subprocess(process)
            with contextlib.suppress(Exception):
                parsed_port = urllib.parse.urlparse(ready_url).port
                if parsed_port is not None:
                    _release_port(parsed_port)


def _launch_chromium_with_retry(
    playwright: Any,
    *,
    max_attempts: int = 3,
) -> Browser:
    """Launch headless Chromium, retrying on transient failure without fixed sleep."""
    args = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]
    last_exc: Exception | None = None
    for _ in range(max_attempts):
        try:
            return playwright.chromium.launch(headless=True, args=args)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
    if last_exc is not None:
        raise last_exc
    msg = "Failed to launch Chromium browser"
    raise RuntimeError(msg)


def _probe_playwright_chromium() -> None:
    """Launch and close headless Chromium via Playwright to verify driver and shared libs."""
    with sync_playwright() as playwright:
        browser = _launch_chromium_with_retry(playwright)
        browser.close()


def _is_ci_environment() -> bool:
    ci_raw = os.environ.get("CI", "").strip()
    return bool(ci_raw) and ci_raw.lower() not in {"0", "false", "no"}


def _is_explicit_gui_e2e_requested(pytest_config: pytest.Config) -> bool:
    try:
        raw_markexpr = pytest_config.getoption("-m")
    except ValueError:
        raw_markexpr = ""
    markexpr = str(raw_markexpr or "")
    has_marker = bool(re.search(r"\bgui_e2e\b", markexpr))
    is_negated = bool(re.search(r"\bnot\s+gui_e2e\b", markexpr))
    return has_marker and not is_negated


def check_chromium_e2e_readiness(
    pytest_config: pytest.Config,
    *,
    probe_fn: Callable[[], None] | None = None,
) -> None:
    """Verify Playwright Chromium launches cleanly; fail in CI/-m gui_e2e, skip only locally."""
    probe = probe_fn if probe_fn is not None else _probe_playwright_chromium
    try:
        probe()
    except Exception as exc:  # noqa: BLE001
        diagnostic = (
            f"Playwright Chromium E2E preflight failed: {exc}. "
            "Missing system shared libraries such as libatomic.so.1? "
            "Run: uv run playwright install --with-deps chromium"
        )
        if _is_explicit_gui_e2e_requested(pytest_config):
            pytest.fail(diagnostic, pytrace=False)
        pytest.skip(diagnostic)


@pytest.fixture(scope="session")
def chromium_e2e_ready(request: pytest.FixtureRequest) -> None:
    """Enforce ADR 0014 Decision 4 Chromium readiness once per session."""
    check_chromium_e2e_readiness(request.config)


@pytest.fixture(scope="module")
def playwright_browser(chromium_e2e_ready: None) -> Generator[Browser, None, None]:  # noqa: ARG001
    """Provide a shared headless Chromium Browser instance for Tier 2 E2E tests."""
    with sync_playwright() as playwright:
        browser = _launch_chromium_with_retry(playwright)
        try:
            yield browser
        finally:
            browser.close()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
    call: pytest.CallInfo[Any],  # noqa: ARG001
) -> Generator[None, Any, None]:
    """Attach phase execution report to test item so fixtures detect failures."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture
def browser_page(
    playwright_browser: Browser,
    request: pytest.FixtureRequest,
) -> Generator[Page, None, None]:
    """Provide an isolated Playwright Page with WebSocket frame tracking and failure artifacts."""
    context = playwright_browser.new_context()
    trace_enabled = _is_ci_environment()
    if trace_enabled:
        context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    ws_sent: list[bytes] = []

    def _on_websocket(ws: WebSocket) -> None:
        ws.on(
            "framesent",
            lambda payload: ws_sent.append(
                payload if isinstance(payload, bytes) else str(payload).encode("utf-8")
            ),
        )

    page.on("websocket", _on_websocket)
    page._flet_ws_sent_frames = ws_sent  # type: ignore[attr-defined]  # noqa: SLF001
    try:
        yield page
    finally:
        rep_call = getattr(request.node, "rep_call", None)
        failed = bool(rep_call is not None and rep_call.failed)
        if failed:
            out_dir = Path("test-results")
            out_dir.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)[:100]
            with contextlib.suppress(Exception):
                page.screenshot(path=str(out_dir / f"{safe_name}.png"), full_page=True)
            if trace_enabled:
                with contextlib.suppress(Exception):
                    context.tracing.stop(path=str(out_dir / f"{safe_name}-trace.zip"))
        elif trace_enabled:
            with contextlib.suppress(Exception):
                context.tracing.stop()
        with contextlib.suppress(Exception):
            page.close()
        context.close()


@pytest.fixture(scope="module", autouse=True)
def _e2e_config_path() -> Generator[Path, None, None]:
    """Provide a shared module-scoped ephemeral config.json path for Flet E2E servers."""
    with tempfile.TemporaryDirectory(prefix="nb_e2e_cfg_") as cfg_dir:
        temp_cfg = Path(cfg_dir) / "config.json"
        old_cfg = os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH")
        os.environ["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(temp_cfg)
        try:
            yield temp_cfg
        finally:
            if old_cfg is None:
                os.environ.pop("NOTEBOOKBRIDGE_CONFIG_PATH", None)
            else:
                os.environ["NOTEBOOKBRIDGE_CONFIG_PATH"] = old_cfg


@pytest.fixture(scope="module")
def flet_desktop_server_url(
    chromium_e2e_ready: None,  # noqa: ARG001
    _e2e_config_path: Path,
) -> Generator[str, None, None]:
    """Launch Flet Universal App in desktop web mode on an ephemeral port."""
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_e2e_pw_desktop_") as pw_dir:
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = pw_dir
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(_e2e_config_path)

        with managed_server_subprocess(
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
                str(port),
            ],
            ready_url=f"{base_url}/",
            env=sub_env,
        ):
            yield base_url


@pytest.fixture(scope="module")
def flet_mobile_server_url(
    chromium_e2e_ready: None,  # noqa: ARG001
    _e2e_config_path: Path,
) -> Generator[str, None, None]:
    """Launch Flet Universal App in mobile web mode on an ephemeral port."""
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_e2e_pw_mobile_") as pw_dir:
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = pw_dir
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(_e2e_config_path)

        with managed_server_subprocess(
            [
                "uv",
                "run",
                "notebookbridge",
                "gui",
                "--mobile",
                "--web",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            ready_url=f"{base_url}/",
            env=sub_env,
        ):
            yield base_url


@pytest.fixture(scope="module")
def web_dashboard_server_url(
    chromium_e2e_ready: None,  # noqa: ARG001
) -> Generator[str, None, None]:
    """Launch FastAPI WebDashboard on an ephemeral port."""
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with managed_server_subprocess(
        [
            "uv",
            "run",
            "notebookbridge",
            "web-dashboard",
            "--no-browser",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        ready_url=f"{base_url}/health",
    ):
        yield base_url
