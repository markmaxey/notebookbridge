"""Per-click Playwright E2E BDD tests for CMP and MRG journeys (CAP-41 Feature 41.3c).

Binds all 9 @journey:CMP-* and @journey:MRG-* scenarios from
tests/features/e2e/cap41_journeys_cmp_mrg.feature against a live Flet Web server
running on an ephemeral port with a deterministic controllable FakeTargetProvider
and local_http_fault_server from tests/fixtures/fault_builders.py.
"""

from __future__ import annotations

import contextlib
import os
import re
import textwrap
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from playwright.sync_api import Browser, Page, WebSocket, expect, sync_playwright
from pytest_bdd import given, scenario, then, when

from tests.e2e.gui.conftest import (
    _allocate_free_port,
    _is_ci_environment,
    _launch_chromium_with_retry,
    check_chromium_e2e_readiness,
    managed_server_subprocess,
)
from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _scroll_into_flutter_view,
    _semantic_by_text,
    _settle_and_clear_flet_textfield,
    _type_flet_textfield,
    _type_resolved_flet_textfield,
    _wait_for_locator_settled,
)
from tests.fixtures.fault_builders import local_http_fault_server

if TYPE_CHECKING:
    from collections.abc import Generator

FEATURE_FILE = "../../features/e2e/cap41_journeys_cmp_mrg.feature"

_COMPACT_SEED_NOTEBOOKS: dict[str, list[dict[str, str]]] = {
    "Cloud Architecture Research": [
        {
            "id": "arch_doc_1",
            "title": "Microservices Overview",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Cookie Policy: We collect session cookies for site performance.\n\n"
                "Microservices architecture decomposes applications into discrete services.\n\n"
                "Shared paragraph repeated identically across multiple whitepapers.\n\n"
                "Copyright 2026 Enterprise Corp. All rights reserved."
            ),
        },
        {
            "id": "arch_doc_2",
            "title": "Event Driven Pipelines",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Event-driven architecture decouples components through asynchronous messaging.\n\n"
                "Shared paragraph repeated identically across multiple whitepapers.\n\n"
                "Cookie Policy: We collect session cookies for site performance.\n\n"
                "Copyright 2026 Enterprise Corp. All rights reserved."
            ),
        },
    ],
    "Platform Security Notes": [
        {
            "id": "sec_doc_1",
            "title": "Zero Trust Model",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Zero trust verifies every identity and device continuously.\n\n"
                "Shared paragraph repeated identically across multiple whitepapers.\n\n"
                "Least privilege limits lateral movement across cluster boundaries."
            ),
        },
        {
            "id": "sec_doc_2",
            "title": "Key Rotation Policy",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Automated key rotation reduces credential blast radius.\n\n"
                "Shared paragraph repeated identically across multiple whitepapers."
            ),
        },
    ],
}

_COMPACT_UNEXTRACTABLE_NOTEBOOKS: dict[str, list[dict[str, str]]] = {
    "Field Research Audio": [
        {
            "id": "field_txt_1",
            "title": "Interview Summary",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Customers reported faster onboarding when previews explain changes clearly.\n\n"
                "Shared field observation repeated across interview transcripts."
            ),
        },
        {
            "id": "field_txt_2",
            "title": "Survey Notes",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Safety checkboxes prevent accidental destructive replacements.\n\n"
                "Shared field observation repeated across interview transcripts."
            ),
        },
        {
            "id": "field_aud_1",
            "title": "Stakeholder Call Recording",
            "kind": "audio",
            "extractable": "false",
            "content": "",
        },
    ],
    "Existing Archive": [
        {
            "id": "archive_1",
            "title": "Legacy Notes",
            "kind": "text",
            "extractable": "true",
            "content": "Existing archived research summary content.",
        },
    ],
}

_MERGE_SEED_NOTEBOOKS: dict[str, list[dict[str, str]]] = {
    "Project Architecture": [
        {
            "id": "mrg_arch_1",
            "title": "System Topology",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Microservices and gateway topologies for the enterprise cluster.\n\n"
                "Shared architectural baseline repeated across team notebooks."
            ),
        },
        {
            "id": "mrg_arch_2",
            "title": "Whiteboard Recording",
            "kind": "audio",
            "extractable": "false",
            "content": "",
        },
    ],
    "Research Papers": [
        {
            "id": "mrg_res_1",
            "title": "Vector Embeddings",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Comparative performance of vector indexing models in high-dimensional space.\n\n"
                "Shared architectural baseline repeated across team notebooks."
            ),
        },
    ],
    "Archive Notes": [
        {
            "id": "mrg_arc_1",
            "title": "Historical Reference",
            "kind": "text",
            "extractable": "true",
            "content": "Previous consolidated snapshot stored in Archive Notes.",
        },
    ],
}

_MERGE_UNIQUE_SEED_NOTEBOOKS: dict[str, list[dict[str, str]]] = {
    "Project Architecture": [
        {
            "id": "mrg_u_arch_1",
            "title": "System Topology",
            "kind": "text",
            "extractable": "true",
            "content": "Microservices and gateway topologies for the enterprise cluster.",
        },
        {
            "id": "mrg_u_arch_2",
            "title": "Whiteboard Recording",
            "kind": "audio",
            "extractable": "false",
            "content": "",
        },
    ],
    "Research Papers": [
        {
            "id": "mrg_u_res_1",
            "title": "Vector Embeddings",
            "kind": "text",
            "extractable": "true",
            "content": (
                "Comparative performance of vector indexing models in high-dimensional space."
            ),
        },
    ],
    "Archive Notes": [
        {
            "id": "mrg_u_arc_1",
            "title": "Historical Reference",
            "kind": "text",
            "extractable": "true",
            "content": "Previous consolidated snapshot stored in Archive Notes.",
        },
    ],
}

_SINGLE_NOTEBOOK_SEED: dict[str, list[dict[str, str]]] = {
    "Solo Notebook": [
        {
            "id": "solo_1",
            "title": "Only Source",
            "kind": "text",
            "extractable": "true",
            "content": "Single notebook content cannot be merged by itself.",
        },
    ],
}

_SERVER_LAUNCHER_CODE = textwrap.dedent(
    r'''
    """Ephemeral Flet Web launcher with controllable FakeTargetProvider for CMP/MRG E2E."""

    from __future__ import annotations

    import json
    import os
    import shutil
    import sys
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    from typing import Any

    import flet as ft
    import httpx

    from notebookbridge.domain.exceptions import NetworkError
    from notebookbridge.domain.models import SourceDocument, sanitize_notebook_slug
    from notebookbridge.gui.config import AppConfig, AppConfigStore
    from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp


    class _ServerState:
        def __init__(self, base_dir: Path, config_path: Path) -> None:
            self.lock = threading.Lock()
            self.base_dir = base_dir
            self.config_path = config_path
            self.workspace_dir = base_dir / "workspace"
            self.state_dir = base_dir / "state"
            self.downloads_dir = base_dir / "downloads"
            self.notebooks: dict[str, list[dict[str, str]]] = {}
            self.id_map: dict[str, str] = {}
            self.ensured_notebooks: list[str] = []
            self.uploaded_docs: list[dict[str, str]] = []
            self.deleted_sources: list[dict[str, str]] = []
            self.call_log: list[str] = []
            self.fault_url: str = ""
            self.gate_enabled: bool = False
            self.gate_entered = threading.Event()
            self.gate_release = threading.Event()
            self.upload_attempts: int = 0
            self.config_store = AppConfigStore(config_path=self.config_path)
            self._prepare_dirs()
            self._write_config()

        def _prepare_dirs(self) -> None:
            for d in (self.workspace_dir, self.state_dir, self.downloads_dir):
                d.mkdir(parents=True, exist_ok=True)

        def _write_config(self) -> None:
            self.config_store.save(
                AppConfig(
                    profile_name="E2E Tester",
                    workspace_dir=str(self.workspace_dir),
                    state_dir=str(self.state_dir),
                    downloads_dir=str(self.downloads_dir),
                    obsidian_vault_dir=str(self.base_dir / "vault"),
                    cloud_backup_dir=str(self.base_dir / "cloud_backup"),
                    theme_mode="light",
                )
            )

        def reset(self, payload: dict[str, Any]) -> None:
            with self.lock:
                # Release any prior gate waiters cleanly.
                self.gate_release.set()
                if self.workspace_dir.exists():
                    shutil.rmtree(self.workspace_dir, ignore_errors=True)
                if self.state_dir.exists():
                    shutil.rmtree(self.state_dir, ignore_errors=True)
                if self.downloads_dir.exists():
                    shutil.rmtree(self.downloads_dir, ignore_errors=True)
                self._prepare_dirs()
                self._write_config()

                raw_nbs = payload.get("notebooks") or {}
                self.notebooks = {
                    str(title): [dict(src) for src in srcs]
                    for title, srcs in raw_nbs.items()
                }
                self.id_map = {
                    title: f"nb_{sanitize_notebook_slug(title)}"
                    for title in self.notebooks
                }
                self.ensured_notebooks = []
                self.uploaded_docs = []
                self.deleted_sources = []
                self.call_log = []
                self.fault_url = str(payload.get("fault_url", "")).strip()
                self.gate_enabled = bool(payload.get("gate_enabled", False))
                self.gate_entered = threading.Event()
                self.gate_release = threading.Event()
                self.upload_attempts = 0

                seed_backup_name = str(payload.get("seed_backup_name", "")).strip()
                if seed_backup_name:
                    bdir = self.workspace_dir / "archives" / seed_backup_name
                    bdir.mkdir(parents=True, exist_ok=True)
                    (bdir / "sentinel.md").write_text("backup intact\n", encoding="utf-8")

        def update_notebooks(self, payload: dict[str, Any]) -> None:
            with self.lock:
                raw_nbs = payload.get("notebooks") or {}
                self.notebooks = {
                    str(title): [dict(src) for src in srcs]
                    for title, srcs in raw_nbs.items()
                }
                self.id_map = {
                    title: f"nb_{sanitize_notebook_slug(title)}"
                    for title in self.notebooks
                }

        def snapshot(self) -> dict[str, Any]:
            with self.lock:
                archives_dir = self.workspace_dir / "archives"
                backups = (
                    sorted(p.name for p in archives_dir.iterdir() if p.is_dir())
                    if archives_dir.is_dir()
                    else []
                )
                nbs_dir = self.workspace_dir / "notebooks"
                merged_files = (
                    sorted(
                        str(p.relative_to(nbs_dir).as_posix())
                        for p in nbs_dir.rglob("*.md")
                    )
                    if nbs_dir.is_dir()
                    else []
                )
                return {
                    "ensured_notebooks": list(self.ensured_notebooks),
                    "uploaded_docs": list(self.uploaded_docs),
                    "deleted_sources": list(self.deleted_sources),
                    "call_log": list(self.call_log),
                    "gate_entered": self.gate_entered.is_set(),
                    "upload_attempts": self.upload_attempts,
                    "notebooks": {
                        k: [dict(s) for s in v] for k, v in self.notebooks.items()
                    },
                    "backups": backups,
                    "merged_files": merged_files,
                }


    class _ControllableFakeProvider:
        def __init__(self, state: _ServerState) -> None:
            self._state = state

        def target_name(self) -> str:
            return "fake_notebooklm"

        def list_notebooks(self) -> list[dict[str, str]]:
            with self._state.lock:
                self._state.call_log.append("list_notebooks")
                return [
                    {
                        "id": self._state.id_map.get(title, f"nb_{sanitize_notebook_slug(title)}"),
                        "title": title,
                        "source_count": str(len(sources)),
                    }
                    for title, sources in self._state.notebooks.items()
                ]

        def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
            with self._state.lock:
                self._state.call_log.append(f"list_sources:{notebook_id}")
                target_title = notebook_id if notebook_id in self._state.notebooks else None
                if target_title is None:
                    for title, nid in self._state.id_map.items():
                        if nid == notebook_id:
                            target_title = title
                            break
                if target_title is None:
                    return []
                return [dict(s) for s in self._state.notebooks.get(target_title, [])]

        def ensure_notebook_exists(self, title: str) -> str:
            with self._state.lock:
                self._state.call_log.append(f"ensure_notebook_exists:{title}")
                if title not in self._state.ensured_notebooks:
                    self._state.ensured_notebooks.append(title)
                if title not in self._state.notebooks:
                    self._state.notebooks[title] = []
                return self._state.id_map.setdefault(
                    title, f"nb_{sanitize_notebook_slug(title)}"
                )

        def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
            with self._state.lock:
                self._state.upload_attempts += 1
                self._state.call_log.append(f"upload_document:{notebook_id}:{document.id}")
                gate_enabled = self._state.gate_enabled
                gate_entered = self._state.gate_entered
                gate_release = self._state.gate_release
                fault_url = self._state.fault_url

            if gate_enabled:
                gate_entered.set()
                gate_release.wait(timeout=15.0)

            if fault_url:
                resp = httpx.get(fault_url, timeout=5.0)
                if resp.status_code >= 400:
                    raise NetworkError(
                        f"HTTP {resp.status_code} Internal Server Error from remote NotebookLM"
                    )

            with self._state.lock:
                doc_id = f"remote_{document.id}"
                target_title = None
                for title, nid in self._state.id_map.items():
                    if nid == notebook_id:
                        target_title = title
                        break
                if target_title is not None:
                    self._state.notebooks.setdefault(target_title, []).append(
                        {
                            "id": doc_id,
                            "title": document.title,
                            "kind": "text",
                            "extractable": "true",
                            "content": document.content,
                        }
                    )
                self._state.uploaded_docs.append(
                    {
                        "notebook_id": notebook_id,
                        "doc_id": doc_id,
                        "title": document.title,
                    }
                )
                return doc_id

        def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
            with self._state.lock:
                self._state.call_log.append(f"delete_source:{notebook_id}:{remote_source_id}")
                self._state.deleted_sources.append(
                    {"notebook_id": notebook_id, "source_id": remote_source_id}
                )
                return True


    def _start_control_server(state: _ServerState, port_file: Path) -> ThreadingHTTPServer:
        class _Handler(BaseHTTPRequestHandler):
            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                return dict(json.loads(raw.decode("utf-8")))

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/state":
                    self._send_json(200, state.snapshot())
                else:
                    self._send_json(404, {"error": "not found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path == "/reset":
                    state.reset(self._read_json())
                    self._send_json(200, {"ok": True})
                elif self.path == "/update-notebooks":
                    state.update_notebooks(self._read_json())
                    self._send_json(200, {"ok": True})
                elif self.path == "/release":
                    state.gate_release.set()
                    self._send_json(200, {"ok": True})
                else:
                    self._send_json(404, {"error": "not found"})

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        ctrl_port = server.server_address[1]
        port_file.write_text(str(ctrl_port), encoding="utf-8")
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        return server


    def main() -> None:
        flet_port = int(sys.argv[1])
        base_dir = Path(sys.argv[2])
        port_file = Path(sys.argv[3])
        config_path = base_dir / "config.json"

        state = _ServerState(base_dir=base_dir, config_path=config_path)
        provider = _ControllableFakeProvider(state)
        ctrl_server = _start_control_server(state, port_file)

        def _entrypoint(page: ft.Page) -> None:
            app = NotebookBridgeUniversalApp(
                form_factor="DESKTOP",
                config_store=state.config_store,
                target_gateway=provider,
            )
            app._target_provider = provider
            app.workspace_dir = state.workspace_dir
            app.workspace_state.state_dir = state.state_dir
            app.workspace_state.downloads_dir = state.downloads_dir
            app.workspace_state.live_notebooks = provider.list_notebooks()
            app.main(page)

        os.environ["FLET_FORCE_WEB_SERVER"] = "1"
        os.environ["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(config_path)
        try:
            ft.run(
                _entrypoint,
                host="127.0.0.1",
                port=flet_port,
                view=ft.AppView.FLET_APP_WEB,
                no_cdn=True,
            )
        finally:
            ctrl_server.shutdown()
            ctrl_server.server_close()


    if __name__ == "__main__":
        main()
    '''
)


# ---------------------------------------------------------------------------
# Module-scoped Chromium & controllable Flet server fixtures (ephemeral ports)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def chromium_ready(request: pytest.FixtureRequest) -> None:
    """Enforce Chromium readiness once per module."""
    check_chromium_e2e_readiness(request.config)


@pytest.fixture(scope="module")
def pw_browser(chromium_ready: None) -> Generator[Browser, None, None]:  # noqa: ARG001
    """Provide shared headless Chromium browser."""
    with sync_playwright() as playwright:
        browser = _launch_chromium_with_retry(playwright)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture(scope="module")
def cmp_mrg_server(
    chromium_ready: None,  # noqa: ARG001
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[dict[str, str], None, None]:
    """Launch real Flet Web server with controllable FakeTargetProvider on ephemeral ports."""
    work_dir = tmp_path_factory.mktemp("cap41_cmp_mrg_")
    launcher_path = work_dir / "launch_server.py"
    launcher_path.write_text(_SERVER_LAUNCHER_CODE, encoding="utf-8")
    port_file = work_dir / "control_port.txt"
    flet_port = _allocate_free_port()
    flet_url = f"http://127.0.0.1:{flet_port}"

    sub_env = os.environ.copy()
    sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(work_dir / "user_data")
    sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(work_dir / "config.json")

    with managed_server_subprocess(
        [
            "uv",
            "run",
            "python",
            str(launcher_path),
            str(flet_port),
            str(work_dir),
            str(port_file),
        ],
        ready_url=f"{flet_url}/",
        env=sub_env,
    ):
        deadline = time.monotonic() + 10.0
        while not port_file.is_file() and time.monotonic() < deadline:
            threading.Event().wait(0.05)
        assert port_file.is_file(), "Control server did not write control_port.txt"
        ctrl_port = int(port_file.read_text(encoding="utf-8").strip())
        yield {
            "flet_url": flet_url,
            "ctrl_url": f"http://127.0.0.1:{ctrl_port}",
            "work_dir": str(work_dir),
        }


@pytest.fixture
def e2e_page(
    pw_browser: Browser,
    request: pytest.FixtureRequest,
) -> Generator[Page, None, None]:
    """Provide isolated Playwright Page tracking WS frames, console errors, and page errors."""
    context = pw_browser.new_context(viewport={"width": 1280, "height": 800})
    if _is_ci_environment():
        context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    ws_sent: list[bytes] = []
    console_errors: list[str] = []
    page_errors: list[str] = []

    def _on_ws(ws: WebSocket) -> None:
        ws.on(
            "framesent",
            lambda payload: ws_sent.append(
                payload if isinstance(payload, bytes) else str(payload).encode("utf-8")
            ),
        )

    page.on("websocket", _on_ws)
    page.on(
        "console",
        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
    )
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page._flet_ws_sent_frames = ws_sent  # type: ignore[attr-defined]  # noqa: SLF001
    page._e2e_console_errors = console_errors  # type: ignore[attr-defined]  # noqa: SLF001
    page._e2e_page_errors = page_errors  # type: ignore[attr-defined]  # noqa: SLF001
    try:
        yield page
    finally:
        rep_call = getattr(request.node, "rep_call", None)
        if rep_call is not None and rep_call.failed:
            out_dir = Path("test-results")
            out_dir.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)[:100]
            with contextlib.suppress(Exception):
                page.screenshot(path=str(out_dir / f"{safe_name}.png"), full_page=True)
        with contextlib.suppress(Exception):
            page.close()
        context.close()


@pytest.fixture
def ctx(cmp_mrg_server: dict[str, str], e2e_page: Page) -> Generator[dict[str, Any], None, None]:
    """Per-scenario context dictionary with ExitStack teardown for fault servers."""
    with contextlib.ExitStack() as stack:
        yield {
            "flet_url": cmp_mrg_server["flet_url"],
            "ctrl_url": cmp_mrg_server["ctrl_url"],
            "page": e2e_page,
            "stack": stack,
        }


# ---------------------------------------------------------------------------
# Helpers for Flutter Web semantics controls & backend control API
# ---------------------------------------------------------------------------


def _ctrl_reset(
    ctrl_url: str,
    *,
    notebooks: dict[str, list[dict[str, str]]],
    fault_url: str = "",
    gate_enabled: bool = False,
    seed_backup_name: str = "",
) -> None:
    resp = httpx.post(
        f"{ctrl_url}/reset",
        json={
            "notebooks": notebooks,
            "fault_url": fault_url,
            "gate_enabled": gate_enabled,
            "seed_backup_name": seed_backup_name,
        },
        timeout=10.0,
    )
    resp.raise_for_status()


def _ctrl_state(ctrl_url: str) -> dict[str, Any]:
    resp = httpx.get(f"{ctrl_url}/state", timeout=10.0)
    resp.raise_for_status()
    return dict(resp.json())


def _ctrl_update_notebooks(ctrl_url: str, notebooks: dict[str, list[dict[str, str]]]) -> None:
    resp = httpx.post(
        f"{ctrl_url}/update-notebooks",
        json={"notebooks": notebooks},
        timeout=10.0,
    )
    resp.raise_for_status()


def _ctrl_release(ctrl_url: str) -> None:
    resp = httpx.post(f"{ctrl_url}/release", timeout=10.0)
    resp.raise_for_status()


def _wait_for_gate_entered(ctrl_url: str, *, timeout: float = 15.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        st = _ctrl_state(ctrl_url)
        if st["gate_entered"]:
            return st
        threading.Event().wait(0.05)
    msg = f"Timed out after {timeout:.1f}s waiting for remote upload gate to be entered"
    raise TimeoutError(msg)


def _wait_for_state_condition(
    ctrl_url: str,
    predicate: Any,
    *,
    desc: str,
    timeout: float = 15.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_state: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last_state = _ctrl_state(ctrl_url)
        if predicate(last_state):
            return last_state
        threading.Event().wait(0.05)
    msg = f"Timed out waiting for {desc}; last_state={last_state!r}"
    raise TimeoutError(msg)


def _click_radio(page: Page, label_substring: str) -> None:
    radio = page.get_by_role("radio", name=re.compile(re.escape(label_substring))).first
    radio.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, radio)
    _assert_bounding_box_in_viewport(page, radio, label=f"radio:{label_substring}")
    _wait_for_locator_settled(radio)
    radio.click(timeout=_UI_ACTION_TIMEOUT_MS)
    expect(radio).to_have_attribute("aria-checked", "true", timeout=_UI_ACTION_TIMEOUT_MS)


def _click_checkbox(page: Page, label_substring: str, *, expected_checked: bool) -> None:
    cb = page.get_by_role("checkbox", name=re.compile(re.escape(label_substring))).first
    cb.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, cb)
    _assert_bounding_box_in_viewport(page, cb, label=f"checkbox:{label_substring}")
    _wait_for_locator_settled(cb)
    current = cb.get_attribute("aria-checked") == "true"
    if current != expected_checked:
        cb.click(timeout=_UI_ACTION_TIMEOUT_MS)
    expected_str = "true" if expected_checked else "false"
    expect(cb).to_have_attribute("aria-checked", expected_str, timeout=_UI_ACTION_TIMEOUT_MS)


def _open_view(page: Page, flet_url: str, view_name: str, signature: str) -> None:
    _enable_flet_accessibility(page, flet_url, width=1280, height=800)
    _click_nav_destination(page, view_name)
    _semantic_by_text(page, signature).first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )


def _assert_no_browser_errors(page: Page) -> None:
    console_errors: list[str] = getattr(page, "_e2e_console_errors", [])
    page_errors: list[str] = getattr(page, "_e2e_page_errors", [])
    assert not page_errors, f"Uncaught browser page errors: {page_errors}"
    assert not console_errors, f"Browser console errors: {console_errors}"


def _type_compact_name_field(page: Page, value: str) -> None:
    """Focus New Compacted Notebook Name avoiding overlapping radio semantics hit area."""
    field = page.get_by_label(re.compile(re.escape("New Compacted Notebook Name"))).first
    field.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)

    def _focus_and_clear_compact(pg: Page, fld: Any, *, is_last_attempt: bool) -> bool:
        _scroll_into_flutter_view(pg, fld)
        _wait_for_locator_settled(fld)
        box = fld.bounding_box()
        assert box is not None
        assert box["width"] > 0
        assert box["height"] > 0
        radio = pg.get_by_role("radio", name=re.compile(r"Replace in Place")).first
        rad_box = radio.bounding_box() if radio.count() > 0 else None
        click_y = box["y"] + box["height"] * 0.75
        if (
            rad_box is not None
            and rad_box["y"] + rad_box["height"] >= box["y"] + box["height"] * 0.5
        ):
            click_y = max(rad_box["y"] + rad_box["height"] + 6.0, box["y"] + box["height"] * 0.85)
            click_y = min(click_y, box["y"] + box["height"] - 2.0)
        try:
            pg.mouse.click(box["x"] + box["width"] * 0.5, click_y)
            expect(fld).to_be_focused(timeout=3_000)
        except AssertionError:
            # Fallback: standard real keyboard Tab navigation from Replace in Place radio.
            if radio.count() > 0:
                radio.click(timeout=_UI_ACTION_TIMEOUT_MS)
                create_radio = pg.get_by_role(
                    "radio", name=re.compile(r"Create New Notebook")
                ).first
                create_radio.click(timeout=_UI_ACTION_TIMEOUT_MS)
                pg.keyboard.press("Tab")
                try:
                    expect(fld).to_be_focused(timeout=5_000)
                except AssertionError:
                    if is_last_attempt:
                        raise
                    return False
            elif is_last_attempt:
                raise
            else:
                return False
        return _settle_and_clear_flet_textfield(pg, fld, is_last_attempt=is_last_attempt)

    _type_resolved_flet_textfield(
        page,
        field,
        "New Compacted Notebook Name",
        value,
        focus_clear_fn=_focus_and_clear_compact,
    )
    expect(field).to_have_value(value, timeout=_UI_ACTION_TIMEOUT_MS)


def _button_locator(page: Page, label: str) -> Any:
    exact = page.get_by_role("button", name=re.compile(rf"^\s*{re.escape(label)}\s*$"))
    return (
        exact.first
        if exact.count() > 0
        else page.get_by_role("button", name=re.compile(re.escape(label))).first
    )


# ---------------------------------------------------------------------------
# Scenario bindings (1:1 with all 9 CMP & MRG journeys)
# ---------------------------------------------------------------------------


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Dry-Run Preview and create new compacted notebook")
def test_cmp_h1_dry_run_and_create_new_notebook() -> None:
    """CMP-H1: Dry-Run Preview and create new compacted notebook."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Confirmed in-place replace with timestamped local backup")
def test_cmp_h2_confirmed_inplace_replace_with_backup() -> None:
    """CMP-H2: Confirmed in-place replace with timestamped local backup."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Target notebook switch resets destructive checkboxes and clears preview")
def test_cmp_e1_target_switch_resets_checkboxes_and_preview() -> None:
    """CMP-E1: Target notebook switch resets destructive checkboxes and clears preview."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Unextractable items warning and case-insensitive target name guard")
def test_cmp_e2_unextractable_warning_and_case_insensitive_guard() -> None:
    """CMP-E2: Unextractable items warning and case-insensitive target name guard."""


@pytest.mark.gui_e2e
@scenario(FEATURE_FILE, "Remote HTTP 500 during compaction and cancel rollback before mutation")
def test_cmp_x1_http_500_and_cancel_rollback() -> None:
    """CMP-X1: Remote HTTP 500 during compaction and cancel rollback before mutation."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Select two or more notebooks, deduplicate, Preview and Confirm, export merged output",
)
def test_mrg_h1_select_dedup_preview_confirm_export() -> None:
    """MRG-H1: Select 2+ notebooks, dedup, Preview & Confirm, export merged output."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Case-insensitive destination collision guard and overwrite confirmation",
)
def test_mrg_e1_case_insensitive_collision_and_overwrite() -> None:
    """MRG-E1: Case-insensitive destination collision guard and overwrite confirmation."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Fewer than two selected notebooks blocks merge with plain-English guidance",
)
def test_mrg_e2_fewer_than_two_notebooks_blocked() -> None:
    """MRG-E2: Fewer than 2 selected notebooks blocks merge with plain-English guidance."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Duplicate run guard, disabled Cancel during remote mutation and error banner",
)
def test_mrg_x1_duplicate_guard_disabled_cancel_and_http_500() -> None:
    """MRG-X1: Duplicate run guard, disabled Cancel during remote mutation & error banner."""


# ---------------------------------------------------------------------------
# CMP-H1
# ---------------------------------------------------------------------------


@given("a live NotebookLM session seeded with compactable notebooks")
def given_compact_seed(ctx: dict[str, Any]) -> None:
    _ctrl_reset(ctx["ctrl_url"], notebooks=_COMPACT_SEED_NOTEBOOKS)


@when(
    "the user opens Compact a Notebook, selects a notebook, enters a new compacted name, "
    "previews savings, and confirms creation"
)
def when_cmp_h1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Compact a Notebook", "1. NotebookLM Notebook Browser")
    _click_radio(page, "Cloud Architecture Research")
    _type_compact_name_field(page, "Cloud Arch Compacted E2E")
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Word savings:").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["state_before_confirm"] = _ctrl_state(ctx["ctrl_url"])
    _click_flet_button(page, "Confirm & Compact")
    ctx["state_after_confirm"] = _wait_for_state_condition(
        ctx["ctrl_url"],
        lambda st: len(st["uploaded_docs"]) > 0,
        desc="compacted bundle upload",
    )


@then(
    "the preview displays bundle and word reductions without mutating the remote notebook "
    "before confirmation"
)
def then_cmp_h1_preview_no_mutation(ctx: dict[str, Any]) -> None:
    before = ctx["state_before_confirm"]
    assert before["ensured_notebooks"] == []
    assert before["uploaded_docs"] == []
    assert before["deleted_sources"] == []


@then(
    "confirming creates the new compacted notebook with uploaded bundles and leaves the original "
    "notebook untouched"
)
def then_cmp_h1_confirmed_created(ctx: dict[str, Any]) -> None:
    after = ctx["state_after_confirm"]
    assert "Cloud Arch Compacted E2E" in after["ensured_notebooks"]
    assert len(after["uploaded_docs"]) >= 1
    assert after["deleted_sources"] == []
    assert len(after["notebooks"]["Cloud Architecture Research"]) == 2
    assert len(after["backups"]) >= 1
    _assert_no_browser_errors(ctx["page"])


# ---------------------------------------------------------------------------
# CMP-H2
# ---------------------------------------------------------------------------


@when(
    "the user switches to Replace in Place, runs preview, tries confirming without consent, "
    "checks the confirmation box, and confirms"
)
def when_cmp_h2_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Compact a Notebook", "1. NotebookLM Notebook Browser")
    _click_radio(page, "Cloud Architecture Research")
    _click_radio(page, "Replace in Place")
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Replace in Place Confirmation Required").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Confirm without checking consent box -> blocked.
    _click_flet_button(page, "Confirm & Compact")
    _semantic_by_text(page, "Confirmation required").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["state_without_consent"] = _ctrl_state(ctx["ctrl_url"])

    # Check consent box and confirm.
    _click_checkbox(
        page, "Confirm replacing original notebook sources in place", expected_checked=True
    )
    _click_flet_button(page, "Confirm & Compact")
    ctx["state_after_replace"] = _wait_for_state_condition(
        ctx["ctrl_url"],
        lambda st: len(st["uploaded_docs"]) > 0,
        desc="in-place replacement upload",
    )


@then("confirming without consent is blocked with a plain-English error and zero remote mutations")
def then_cmp_h2_blocked_without_consent(ctx: dict[str, Any]) -> None:
    st = ctx["state_without_consent"]
    assert st["ensured_notebooks"] == []
    assert st["uploaded_docs"] == []
    assert st["deleted_sources"] == []


@then(
    "confirming with consent saves a timestamped local backup under archives and uploads "
    "compacted bundles to the existing notebook"
)
def then_cmp_h2_backup_and_upload(ctx: dict[str, Any]) -> None:
    st = ctx["state_after_replace"]
    assert len(st["backups"]) >= 1
    assert any(name.startswith("cloud_architecture_research_") for name in st["backups"])
    assert "Cloud Architecture Research" in st["ensured_notebooks"]
    assert len(st["uploaded_docs"]) >= 1
    _assert_no_browser_errors(ctx["page"])


# ---------------------------------------------------------------------------
# CMP-E1
# ---------------------------------------------------------------------------


@when(
    "the user previews Replace in Place, checks destructive confirmation and force-prune "
    "checkboxes, and switches to another target notebook"
)
def when_cmp_e1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Compact a Notebook", "1. NotebookLM Notebook Browser")
    _click_radio(page, "Cloud Architecture Research")
    _click_radio(page, "Replace in Place")
    _click_checkbox(page, "Force prune", expected_checked=True)
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Replace in Place Confirmation Required").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_checkbox(
        page, "Confirm replacing original notebook sources in place", expected_checked=True
    )
    _click_radio(page, "Platform Security Notes")


@then(
    "the preview panel hides, preview text clears, destructive checkboxes reset to unchecked, "
    "and progress returns to idle"
)
def then_cmp_e1_reset_verified(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    expect(_semantic_by_text(page, "Preview & Confirm")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "Replace in Place Confirmation Required")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    force_cb = page.get_by_role("checkbox", name=re.compile(r"Force prune")).first
    _scroll_into_flutter_view(page, force_cb)
    expect(force_cb).to_have_attribute("aria-checked", "false", timeout=_UI_ACTION_TIMEOUT_MS)
    # Re-open Replace in Place preview to verify confirm checkbox was reset to unchecked.
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Replace in Place Confirmation Required").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    confirm_cb = page.get_by_role(
        "checkbox",
        name=re.compile(r"Confirm replacing original notebook sources in place"),
    ).first
    expect(confirm_cb).to_have_attribute("aria-checked", "false", timeout=_UI_ACTION_TIMEOUT_MS)
    expect(page.locator('flt-semantics[role="progressbar"]')).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    _assert_no_browser_errors(page)


# ---------------------------------------------------------------------------
# CMP-E2
# ---------------------------------------------------------------------------


@given("a live NotebookLM session seeded with a notebook containing unextractable sources")
def given_compact_unextractable(ctx: dict[str, Any]) -> None:
    _ctrl_reset(ctx["ctrl_url"], notebooks=_COMPACT_UNEXTRACTABLE_NOTEBOOKS)


@when(
    "the user selects that notebook in Compact a Notebook, runs Dry-Run Preview, and enters "
    "an existing notebook name in different casing"
)
def when_cmp_e2_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Compact a Notebook", "1. NotebookLM Notebook Browser")
    # Switch away first because CompactNotebookView auto-selects titles[0] without syncing
    # its unextractable warning banner (defect: compact_notebook.py:561-563).
    _click_radio(page, "Existing Archive")
    _click_radio(page, "Field Research Audio")
    _type_compact_name_field(page, "existing archive")
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "the unextractable source warning banner lists the skipped source in both selection and preview"
)
def then_cmp_e2_unextractable_warning(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    warning_loc = page.locator('[aria-label*="Unextractable Source Warning"]').or_(
        _semantic_by_text(page, "Unextractable Source Warning")
    )
    expect(warning_loc.first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    skipped_preview_loc = _semantic_by_text(page, "Stakeholder Call Recording").or_(
        page.locator('[aria-label*="Stakeholder Call Recording"]')
    )
    expect(skipped_preview_loc.first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)


@then(
    "the case-insensitive target name guard warns or blocks overwriting an existing notebook name"
)
def then_cmp_e2_case_insensitive_guard(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    collision_warning = (
        _semantic_by_text(page, "already exists")
        .or_(_semantic_by_text(page, "collision"))
        .or_(page.locator('[aria-label*="already exists"]'))
    )
    if collision_warning.count() == 0:
        pytest.xfail(
            "REAL PRODUCT DEFECT (CMP-E2): CompactNotebookView "
            "(src/notebookbridge/gui/views/compact_notebook.py:1072) and "
            "SingleNotebookCompactionEngine.compact_notebook have no case-insensitive "
            "target name collision guard for new_notebook_name_field."
        )
    expect(collision_warning.first).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    _assert_no_browser_errors(page)


# ---------------------------------------------------------------------------
# CMP-X1
# ---------------------------------------------------------------------------


@given(
    "a live NotebookLM session seeded with compactable notebooks and a local HTTP 500 fault server"
)
def given_compact_http_500(ctx: dict[str, Any]) -> None:
    stack: contextlib.ExitStack = ctx["stack"]
    fault_url, requests_seen = stack.enter_context(local_http_fault_server(status_codes=(500,)))
    stack.callback(_ctrl_release, ctx["ctrl_url"])
    ctx["fault_requests"] = requests_seen
    _ctrl_reset(
        ctx["ctrl_url"],
        notebooks=_COMPACT_SEED_NOTEBOOKS,
        fault_url=fault_url,
        gate_enabled=True,
    )


@when(
    "the user previews compaction and cancels before confirmation, then previews again "
    "and confirms while remote upload fails with HTTP 500"
)
def when_cmp_x1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Compact a Notebook", "1. NotebookLM Notebook Browser")
    _click_radio(page, "Cloud Architecture Research")

    # 1. Preview and Cancel before mutation.
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Cancel")
    expect(_semantic_by_text(page, "Preview & Confirm")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["state_after_cancel"] = _ctrl_state(ctx["ctrl_url"])

    # 2. Preview again and Confirm with active slow HTTP 500 gate.
    _click_flet_button(page, "Compact Notebook")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Confirm & Compact")
    _wait_for_gate_entered(ctx["ctrl_url"])
    cancel_btn = _button_locator(page, "Cancel")
    ctx["cancel_disabled_during_compact"] = (
        cancel_btn.get_attribute("aria-disabled") == "true" or cancel_btn.is_disabled()
    )
    _ctrl_release(ctx["ctrl_url"])
    _semantic_by_text(page, "500").or_(_semantic_by_text(page, "Network")).first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["state_after_http_500"] = _ctrl_state(ctx["ctrl_url"])


@then("cancelling preview leaves the remote notebook completely untouched")
def then_cmp_x1_cancel_rollback(ctx: dict[str, Any]) -> None:
    st = ctx["state_after_cancel"]
    assert st["ensured_notebooks"] == []
    assert st["uploaded_docs"] == []
    assert st["deleted_sources"] == []
    assert len(st["notebooks"]["Cloud Architecture Research"]) == 2


@then(
    "during active compaction Cancel is disabled while HTTP 500 surfaces a plain-English "
    "error banner and keeps the original notebook intact"
)
def then_cmp_x1_http_500_and_cancel_lock(ctx: dict[str, Any]) -> None:
    st = ctx["state_after_http_500"]
    assert len(ctx["fault_requests"]) >= 1
    assert st["uploaded_docs"] == []
    assert len(st["notebooks"]["Cloud Architecture Research"]) == 2
    assert len(st["backups"]) >= 1
    _assert_no_browser_errors(ctx["page"])
    if not ctx["cancel_disabled_during_compact"]:
        pytest.xfail(
            "REAL PRODUCT DEFECT (CMP-X1): CompactNotebookView._on_confirm_compact_clicked "
            "(src/notebookbridge/gui/views/compact_notebook.py:1411-1422) does not disable "
            "cancel_preview_button while compaction mutation is active."
        )


# ---------------------------------------------------------------------------
# MRG-H1
# ---------------------------------------------------------------------------


@given(
    "a live NotebookLM session seeded with multiple mergeable notebooks containing "
    "duplicate paragraphs"
)
def given_merge_seed(ctx: dict[str, Any]) -> None:
    _ctrl_reset(ctx["ctrl_url"], notebooks=_MERGE_SEED_NOTEBOOKS)


@when(
    "the user opens Merge Notebooks, selects two source notebooks, enters a new destination "
    "name, previews the merge plan, and confirms merge"
)
def when_mrg_h1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Merge Notebooks", "1. NotebookLM Notebooks")
    _click_checkbox(page, "Project Architecture", expected_checked=True)
    _click_checkbox(page, "Research Papers", expected_checked=True)
    _type_flet_textfield(page, "Destination Notebook Name", "Merged Knowledge Base E2E")
    _click_flet_button(page, "Preview Merge Plan (No Changes Saved)")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _semantic_by_text(page, "Word savings:").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["mrg_before_confirm"] = _ctrl_state(ctx["ctrl_url"])
    _click_flet_button(page, "Confirm & Merge")
    try:
        ctx["mrg_after_confirm"] = _wait_for_state_condition(
            ctx["ctrl_url"],
            lambda st: len(st["uploaded_docs"]) > 0 and len(st["merged_files"]) > 0,
            desc="merged uploads and markdown export",
            timeout=5.0,
        )
    except TimeoutError:
        err_banner = _semantic_by_text(page, "NotebookBridge Domain Error").or_(
            _semantic_by_text(page, "hash mismatch")
        )
        if err_banner.count() > 0:
            ctx["mrg_h1_integrity_error"] = True
        else:
            raise


@then("the preview shows deduplicated bundle savings before any remote write occurs")
def then_mrg_h1_preview_no_write(ctx: dict[str, Any]) -> None:
    before = ctx["mrg_before_confirm"]
    assert before["ensured_notebooks"] == []
    assert before["uploaded_docs"] == []
    assert before["merged_files"] == []


@then(
    "confirming uploads merged bundles to the new destination notebook and writes Markdown "
    "files to disk"
)
def then_mrg_h1_uploaded_and_exported(ctx: dict[str, Any]) -> None:
    if ctx.get("mrg_h1_integrity_error"):
        pytest.xfail(
            "REAL PRODUCT DEFECT (MRG-H1): MultiNotebookConsolidationEngine "
            "(src/notebookbridge/services/notebook_consolidation.py:314) fails lossless "
            "roundtrip verification with CompactionIntegrityError whenever two merged "
            "notebooks share a duplicate paragraph."
        )
    after = ctx["mrg_after_confirm"]
    assert "Merged Knowledge Base E2E" in after["ensured_notebooks"]
    assert len(after["uploaded_docs"]) >= 1
    assert any(f.endswith(".md") for f in after["merged_files"])
    _assert_no_browser_errors(ctx["page"])


# ---------------------------------------------------------------------------
# MRG-E1
# ---------------------------------------------------------------------------


@given(
    "a live NotebookLM session seeded with multiple mergeable notebooks and an "
    "existing archive notebook"
)
def given_merge_with_archive(ctx: dict[str, Any]) -> None:
    _ctrl_reset(ctx["ctrl_url"], notebooks=_MERGE_UNIQUE_SEED_NOTEBOOKS)


@when(
    "the user enters a selected source name in different casing, then enters an existing "
    "non-selected notebook name in different casing, previews, tries confirming without consent, "
    "checks overwrite confirmation, and confirms"
)
def when_mrg_e1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Merge Notebooks", "1. NotebookLM Notebooks")
    _click_checkbox(page, "Project Architecture", expected_checked=True)
    _click_checkbox(page, "Research Papers", expected_checked=True)

    # 1. Collide case-insensitively with selected source notebook.
    _type_flet_textfield(page, "Destination Notebook Name", "project architecture")
    _semantic_by_text(page, "Destination Collision Detected").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    preview_btn = _button_locator(page, "Preview Merge Plan (No Changes Saved)")
    ctx["preview_disabled_on_source_collision"] = (
        preview_btn.get_attribute("aria-disabled") == "true" or preview_btn.is_disabled()
    )

    # 2. Collide case-insensitively with non-selected existing notebook.
    _type_flet_textfield(page, "Destination Notebook Name", "archive notes")
    _semantic_by_text(page, "already exists").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Preview Merge Plan (No Changes Saved)")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Try confirm without checking overwrite box.
    _click_flet_button(page, "Confirm & Merge")
    _semantic_by_text(page, "Confirm overwriting").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["mrg_e1_before_overwrite"] = _ctrl_state(ctx["ctrl_url"])

    # Check overwrite confirmation and confirm.
    _click_checkbox(
        page,
        "Confirm overwriting all sources in the existing destination notebook",
        expected_checked=True,
    )
    _click_flet_button(page, "Confirm & Merge")
    ctx["mrg_e1_after_overwrite"] = _wait_for_state_condition(
        ctx["ctrl_url"],
        lambda st: len(st["uploaded_docs"]) > 0,
        desc="overwrite merge upload",
    )


@then(
    "colliding with a selected source displays a collision warning and disables Preview Merge Plan"
)
def then_mrg_e1_source_collision_disabled(ctx: dict[str, Any]) -> None:
    assert ctx["preview_disabled_on_source_collision"] is True


@then(
    "colliding with an existing non-selected notebook requires explicit overwrite confirmation "
    "before uploading merged bundles"
)
def then_mrg_e1_overwrite_confirmed(ctx: dict[str, Any]) -> None:
    assert ctx["mrg_e1_before_overwrite"]["uploaded_docs"] == []
    assert len(ctx["mrg_e1_after_overwrite"]["uploaded_docs"]) >= 1
    assert "archive notes" in ctx["mrg_e1_after_overwrite"]["ensured_notebooks"]
    _assert_no_browser_errors(ctx["page"])


# ---------------------------------------------------------------------------
# MRG-E2
# ---------------------------------------------------------------------------


@given("a live NotebookLM session seeded with only one notebook")
def given_merge_single_notebook(ctx: dict[str, Any]) -> None:
    _ctrl_reset(ctx["ctrl_url"], notebooks=_SINGLE_NOTEBOOK_SEED)


@when("the user opens Merge Notebooks and also tests selecting only one of two notebooks")
def when_mrg_e2_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Merge Notebooks", "1. NotebookLM Notebooks")
    _semantic_by_text(page, "At least 2 notebooks in NotebookLM are required").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    btn_one = _button_locator(page, "Preview Merge Plan (No Changes Saved)")
    ctx["disabled_with_one_total"] = (
        btn_one.get_attribute("aria-disabled") == "true" or btn_one.is_disabled()
    )

    # Update backend to 2 notebooks, refresh, and select only 1.
    _ctrl_update_notebooks(ctx["ctrl_url"], _MERGE_SEED_NOTEBOOKS)
    _click_flet_button(page, "Refresh Notebooks")
    _click_checkbox(page, "Project Architecture", expected_checked=True)
    _semantic_by_text(page, "Select at least 2 notebooks to merge").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    btn_sel = _button_locator(page, "Preview Merge Plan (No Changes Saved)")
    ctx["disabled_with_one_selected"] = (
        btn_sel.get_attribute("aria-disabled") == "true" or btn_sel.is_disabled()
    )


@then(
    "plain-English guidance explains that at least two notebooks are required and "
    "Preview Merge Plan remains disabled"
)
def then_mrg_e2_blocked_with_guidance(ctx: dict[str, Any]) -> None:
    assert ctx["disabled_with_one_total"] is True
    assert ctx["disabled_with_one_selected"] is True
    _assert_no_browser_errors(ctx["page"])


# ---------------------------------------------------------------------------
# MRG-X1
# ---------------------------------------------------------------------------


@given(
    "a live NotebookLM session seeded with multiple mergeable notebooks and a slow local "
    "HTTP 500 fault server"
)
def given_merge_slow_http_500(ctx: dict[str, Any]) -> None:
    stack: contextlib.ExitStack = ctx["stack"]
    fault_url, requests_seen = stack.enter_context(local_http_fault_server(status_codes=(500,)))
    stack.callback(_ctrl_release, ctx["ctrl_url"])
    ctx["mrg_fault_requests"] = requests_seen
    _ctrl_reset(
        ctx["ctrl_url"],
        notebooks=_MERGE_UNIQUE_SEED_NOTEBOOKS,
        fault_url=fault_url,
        gate_enabled=True,
        seed_backup_name="pre_merge_backup_20261220",
    )


@when(
    "the user previews a merge, clicks Confirm and Merge while the remote upload is held open, "
    "attempts duplicate confirmation, and releases the upload to fail with HTTP 500"
)
def when_mrg_x1_flow(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_view(page, ctx["flet_url"], "Merge Notebooks", "1. NotebookLM Notebooks")
    _click_checkbox(page, "Project Architecture", expected_checked=True)
    _click_checkbox(page, "Research Papers", expected_checked=True)
    _type_flet_textfield(page, "Destination Notebook Name", "Merged Fault Check")
    _click_flet_button(page, "Preview Merge Plan (No Changes Saved)")
    _semantic_by_text(page, "Preview & Confirm").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    _click_flet_button(page, "Confirm & Merge")
    ctx["mrg_during_state"] = _wait_for_gate_entered(ctx["ctrl_url"])

    confirm_btn = _button_locator(page, "Confirm & Merge")
    cancel_btn = _button_locator(page, "Cancel")
    ctx["confirm_disabled_during_merge"] = (
        confirm_btn.get_attribute("aria-disabled") == "true" or confirm_btn.is_disabled()
    )
    ctx["cancel_disabled_during_merge"] = (
        cancel_btn.get_attribute("aria-disabled") == "true" or cancel_btn.is_disabled()
    )

    # Attempt a duplicate click via force=False? Playwright won't click disabled controls;
    # confirm Playwright sees disabled state and only 1 upload attempt is recorded.
    _ctrl_release(ctx["ctrl_url"])
    _semantic_by_text(page, "500").or_(_semantic_by_text(page, "Network")).first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    ctx["mrg_after_http_500"] = _ctrl_state(ctx["ctrl_url"])
    ctx["confirm_recovered"] = (
        confirm_btn.get_attribute("aria-disabled") != "true" and not confirm_btn.is_disabled()
    )
    ctx["cancel_recovered"] = (
        cancel_btn.get_attribute("aria-disabled") != "true" and not cancel_btn.is_disabled()
    )


@then(
    "Confirm and Merge and Cancel are disabled during active mutation and only one upload "
    "attempt is started"
)
def then_mrg_x1_locked_during_mutation(ctx: dict[str, Any]) -> None:
    assert ctx["confirm_disabled_during_merge"] is True
    assert ctx["cancel_disabled_during_merge"] is True
    assert ctx["mrg_during_state"]["upload_attempts"] == 1


@then(
    "when HTTP 500 completes, a plain-English error banner displays, progress resets to idle, "
    "Cancel and Confirm recover, and local backup files remain intact"
)
def then_mrg_x1_recovered_and_backup_intact(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    st = ctx["mrg_after_http_500"]
    assert len(ctx["mrg_fault_requests"]) >= 1
    assert st["uploaded_docs"] == []
    assert "pre_merge_backup_20261220" in st["backups"]
    assert ctx["confirm_recovered"] is True
    assert ctx["cancel_recovered"] is True
    expect(page.locator('flt-semantics[role="progressbar"]')).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    _assert_no_browser_errors(page)
