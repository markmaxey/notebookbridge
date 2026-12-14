"""Step definitions for Feature 27.3 NotebookLM Change Summarization Gateway.

Multi-Channel Alerts via SystemTray and HMAC-signed Webhook Hub.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.tray_scheduler import SystemTrayAdapter, TrayScheduler
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.adapters.webhook_relay import WebhookRelayHub, verify_signature
from notebookbridge.cli import main
from notebookbridge.domain.exceptions import InterfaceDriftError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.watchlist import WatchlistEntry, WatchlistSourceKind
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.workspaces.monitor_extract import MonitorExtractWorkspace
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

scenarios("../../features/processing_targets/notebooklm_change_summarization.feature")


class _MockLocator:
    """Mock Playwright locator for unit testing selector interactions."""

    def __init__(self, selector: str, text: str = "", *, count: int = 1) -> None:
        self.selector = selector
        self.text = text
        self._count = count
        self.filled_value: str | None = None
        self.pressed_key: str | None = None
        self.clicked: bool = False

    def count(self) -> int:
        return self._count

    @property
    def first(self) -> _MockLocator:
        return self

    def fill(self, val: str) -> None:
        self.filled_value = val

    def press(self, key: str) -> None:
        self.pressed_key = key

    def click(self) -> None:
        self.clicked = True

    def inner_text(self) -> str:
        return self.text

    def text_content(self) -> str:
        return self.text


class _MockPage:
    """Mock Playwright page supporting chat input and summary output selectors."""

    def __init__(self) -> None:
        self.chat_loc = _MockLocator("textarea[placeholder*='Ask']")
        self.output_loc = _MockLocator(
            "div.summary-output",
            text="# What's New Summary\n\n- Key updates detected across monitored sources.",
        )

    def locator(self, selector: str) -> _MockLocator:
        if "Ask" in selector:
            return self.chat_loc
        if "summary-output" in selector:
            return self.output_loc
        return _MockLocator(selector, count=0)


class _DriftPage:
    """Mock Playwright page where all fallback selectors fail."""

    def locator(self, selector: str) -> _MockLocator:
        return _MockLocator(selector, count=0)

    def content(self) -> str:
        return "<html><body><div id='root'>Selector Drift Snapshot</div></body></html>"


@pytest.fixture
def scenario_ctx() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenario 1: Requesting NotebookLM summary of new/updated diffs via Playwright
# ---------------------------------------------------------------------------


@given(
    "an authenticated PlaywrightNotebookLMGateway with a mock page exposing "
    "summarize_chat and summary_output selectors"
)
def given_authenticated_gateway_with_mock_page(scenario_ctx: dict[str, Any]) -> None:
    page = _MockPage()
    gateway = PlaywrightNotebookLMGateway(page_factory=lambda: page)
    scenario_ctx["mock_page"] = page
    scenario_ctx["gateway"] = gateway


@when("calling summarize_changes with focused What's New delta SourceDocuments")
def when_calling_summarize_changes(scenario_ctx: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = scenario_ctx["gateway"]
    delta_docs = [
        SourceDocument(
            id="delta_doc_1",
            title="NotebookBridge v3.4.1 Release Notes",
            content="Added watchlist diffing and atomic summary archiving.",
        )
    ]
    scenario_ctx["delta_docs"] = delta_docs
    result = gateway.summarize_changes("nb_test_123", delta_docs)
    scenario_ctx["summary_text"] = result


@then(
    "the gateway should submit the summarization prompt, wait for summary output, "
    "and return non-empty summary text"
)
def then_verify_gateway_summary(scenario_ctx: dict[str, Any]) -> None:
    mock_page: _MockPage = scenario_ctx["mock_page"]
    summary_text: str = scenario_ctx["summary_text"]

    assert mock_page.chat_loc.filled_value is not None
    assert "NotebookBridge v3.4.1 Release Notes" in mock_page.chat_loc.filled_value
    assert mock_page.chat_loc.pressed_key == "Enter"
    assert "What's New Summary" in summary_text
    assert len(summary_text.strip()) > 0


# ---------------------------------------------------------------------------
# Scenario 2: InterfaceDriftError when summary selectors fail
# ---------------------------------------------------------------------------


@given(
    "a PlaywrightNotebookLMGateway whose page exposes none of the summarize_chat fallback selectors"
)
def given_drifted_gateway(scenario_ctx: dict[str, Any]) -> None:
    page = _DriftPage()
    gateway = PlaywrightNotebookLMGateway(page_factory=lambda: page)
    scenario_ctx["gateway"] = gateway


@when("calling summarize_changes for a notebook")
def when_calling_summarize_changes_drift(scenario_ctx: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = scenario_ctx["gateway"]
    try:
        gateway.summarize_changes("nb_drift_123", [])
        scenario_ctx["drift_error"] = None
    except Exception as exc:  # noqa: BLE001
        scenario_ctx["drift_error"] = exc


@then(
    "InterfaceDriftError should be raised containing attempted selectors "
    "and a scrubbed DOM snapshot"
)
def then_verify_drift_error(scenario_ctx: dict[str, Any]) -> None:
    exc = scenario_ctx.get("drift_error")
    assert isinstance(exc, InterfaceDriftError)
    assert exc.action_key == "summarize_chat"
    assert "textarea[placeholder*='Ask']" in exc.attempted_selectors
    assert "Selector Drift Snapshot" in exc.dom_snapshot


# ---------------------------------------------------------------------------
# Scenario 3: Archiving generated What's New Markdown summary & alerts
# ---------------------------------------------------------------------------


@given(
    "a WatchlistMonitorService cycle detecting modified content wired to "
    "SystemTrayAdapter and WebhookRelayHub"
)
def given_service_with_tray_and_webhook(scenario_ctx: dict[str, Any], tmp_path: Path) -> None:
    repo_file = tmp_path / "watchlist.json"
    archive_dir = tmp_path / "summaries"
    repo = AtomicWatchlistRepository(file_path=repo_file)

    entry = WatchlistEntry(
        entry_id="wl_mod_1",
        target_uri="https://example.com/api/v1",
        title="API Reference",
        source_kind=WatchlistSourceKind.WEB_PAGE,
        interval_seconds=3600,
        last_content_hash="old_sha256_hash",
    )
    repo.upsert_entry(entry)
    repo.save_baseline(entry.entry_id, "Initial Baseline Content\n# Section A\nOld Text")

    notified_messages: list[tuple[str, str]] = []
    tray_scheduler = TrayScheduler()
    tray_adapter = SystemTrayAdapter(
        scheduler=tray_scheduler,
        notification_handler=lambda title, msg: notified_messages.append((title, msg)),
    )

    dispatched_requests: list[httpx.Request] = []

    def mock_transport_handler(request: httpx.Request) -> httpx.Response:
        dispatched_requests.append(request)
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(mock_transport_handler)
    http_client = httpx.Client(transport=transport)
    secret_key = "super_secure_webhook_secret_hmac"  # noqa: S105  # pragma: allowlist secret
    webhook_hub = WebhookRelayHub(
        endpoints=["https://hooks.example.com/alerts"],
        secret=secret_key,
        http_client=http_client,
    )

    def mock_http_poll(
        _url: str,
        *,
        headers: dict[str, str] | None = None,  # noqa: ARG001
        timeout: float = 15.0,  # noqa: ARG001
        follow_redirects: bool = True,  # noqa: ARG001
    ) -> httpx.Response:
        return httpx.Response(
            200,
            text="Updated Fresh Content\n# Section A\nNew Body Text\n# Section B\nAdded Section",
            headers={"etag": "etag_fresh_002"},
        )

    service = WatchlistMonitorService(
        repository=repo,
        http_get=mock_http_poll,
        archive_dir=archive_dir,
        tray_adapter=tray_adapter,
        webhook_hub=webhook_hub,
    )

    scenario_ctx["service"] = service
    scenario_ctx["archive_dir"] = archive_dir
    scenario_ctx["notified_messages"] = notified_messages
    scenario_ctx["dispatched_requests"] = dispatched_requests
    scenario_ctx["secret_key"] = secret_key
    scenario_ctx["repo"] = repo


@when("the cycle completes change summarization and archival")
def when_cycle_completes_summarization(scenario_ctx: dict[str, Any]) -> None:
    service: WatchlistMonitorService = scenario_ctx["service"]
    cycle_result = service.run_cycle(force=True)
    scenario_ctx["cycle_result"] = cycle_result


@then(
    "a timestamped What's New Markdown summary file should be written atomically "
    "and both Tray and HMAC-signed Webhook alerts should be dispatched"
)
def then_verify_archival_and_alerts(scenario_ctx: dict[str, Any]) -> None:
    archive_dir: Path = scenario_ctx["archive_dir"]
    notified_messages: list[tuple[str, str]] = scenario_ctx["notified_messages"]
    dispatched_requests: list[httpx.Request] = scenario_ctx["dispatched_requests"]
    secret_key: str = scenario_ctx["secret_key"]
    repo: AtomicWatchlistRepository = scenario_ctx["repo"]

    summary_files = list(archive_dir.glob("whats_new_*.md"))
    assert len(summary_files) >= 1
    summary_path = summary_files[0]
    content = summary_path.read_text(encoding="utf-8")
    assert "What's New Digest" in content or "What's New" in content
    assert "API Reference" in content

    # Verify updated entry in repository has last_summary_path pointing to file
    entry = repo.get_entry("wl_mod_1")
    assert entry is not None
    assert entry.last_summary_path == str(summary_path.resolve())

    # Verify Tray notification dispatched
    assert len(notified_messages) >= 1
    title, msg = notified_messages[0]
    assert "What's New Change Summary" in title
    assert "1 changed source" in msg

    # Verify Webhook dispatched with HMAC signature
    assert len(dispatched_requests) >= 1
    req = dispatched_requests[0]
    body = json.loads(req.content.decode("utf-8"))
    assert body["event_type"] == "summary_generated"
    assert verify_signature(body, secret_key)
    assert req.headers.get("X-Hub-Signature-256", "").startswith("sha256=")
    assert req.headers.get("X-NotebookBridge-Signature", "").startswith("sha256=")


# ---------------------------------------------------------------------------
# Scenario 4: Configuring watchlist monitoring and viewing in GUI and CLI
# ---------------------------------------------------------------------------


@given("the notebookbridge watch CLI subcommand and Universal GUI Sources/Monitor workspaces")
def given_cli_and_gui_environment(scenario_ctx: dict[str, Any], tmp_path: Path) -> None:
    scenario_ctx["cli_watchlist_file"] = tmp_path / "cli_watchlist.json"
    scenario_ctx["cli_archive_dir"] = tmp_path / "cli_summaries"
    scenario_ctx["cli_nosum_archive_dir"] = tmp_path / "cli_nosum_summaries"
    gui_state_dir = tmp_path / "gui_state"
    gui_state_dir.mkdir(parents=True, exist_ok=True)
    app = NotebookBridgeUniversalApp(headless=True)
    app.workspace_state.sync_state_dir(gui_state_dir)
    scenario_ctx["gui_state_dir"] = gui_state_dir
    scenario_ctx["app"] = app


@when("registering a watchlist entry via CLI or GUI and refreshing change summaries")
def when_registering_via_cli_and_gui(scenario_ctx: dict[str, Any], tmp_path: Path) -> None:
    cli_file = str(scenario_ctx["cli_watchlist_file"])
    archive_dir = str(scenario_ctx["cli_archive_dir"])
    nosum_archive_dir = str(scenario_ctx["cli_nosum_archive_dir"])
    local_watch_dir = tmp_path / "cli_local_watch"
    local_watch_dir.mkdir(parents=True, exist_ok=True)
    (local_watch_dir / "notes.md").write_text("# Release\nInitial notes.", encoding="utf-8")

    # 1. Register entry via CLI (and verify --run-once without --summarize skips archival)
    cli_add_local = main(
        [
            "watch",
            "--watchlist-file",
            cli_file,
            "--add",
            str(local_watch_dir),
            "--kind",
            "LOCAL_DIR",
            "--title",
            "Local Notes",
            "--interval",
            "1800",
        ]
    )
    assert cli_add_local == 0
    nosum_exit = main(
        [
            "watch",
            "--watchlist-file",
            cli_file,
            "--archive-dir",
            nosum_archive_dir,
            "--run-once",
        ]
    )
    assert nosum_exit == 0
    assert not list(Path(nosum_archive_dir).glob("whats_new_*.md"))

    cli_exit = main(
        [
            "watch",
            "--watchlist-file",
            cli_file,
            "--add",
            "https://example.com/docs",
            "--title",
            "Documentation Hub",
            "--interval",
            "1800",
        ]
    )
    scenario_ctx["cli_add_exit"] = cli_exit

    # 2. Register entry via GUI app and refresh summaries
    app: NotebookBridgeUniversalApp = scenario_ctx["app"]
    entry_dict = app.register_watchlist_entry(
        "https://example.com/changelog",
        interval_seconds=3600,
        title="Changelog Feed",
    )
    scenario_ctx["gui_entry"] = entry_dict
    summaries = app.refresh_change_summaries()
    scenario_ctx["gui_summaries"] = summaries

    # 3. Execute run-once via CLI with summarize flag
    run_once_exit = main(
        [
            "watch",
            "--watchlist-file",
            cli_file,
            "--archive-dir",
            archive_dir,
            "--run-once",
            "--summarize",
        ]
    )
    scenario_ctx["cli_run_once_exit"] = run_once_exit


@then(
    "the CLI watch subcommand should exit cleanly and the GUI should persist "
    "watchlist entries and display the latest What's New summary"
)
def then_verify_cli_and_gui_results(scenario_ctx: dict[str, Any]) -> None:
    # CLI assertions
    assert scenario_ctx["cli_add_exit"] == 0
    assert scenario_ctx["cli_run_once_exit"] == 0

    list_exit = main(
        [
            "watch",
            "--watchlist-file",
            str(scenario_ctx["cli_watchlist_file"]),
            "--list",
        ]
    )
    assert list_exit == 0

    # GUI assertions (including persistent AtomicWatchlistRepository storage)
    app: NotebookBridgeUniversalApp = scenario_ctx["app"]
    assert len(app.workspace_state.watchlist_entries) >= 1
    persisted_entry = app.workspace_state.watchlist_entries[0]
    assert persisted_entry["target_uri"] == "https://example.com/changelog"
    assert persisted_entry["title"] == "Changelog Feed"

    gui_repo = AtomicWatchlistRepository(file_path=scenario_ctx["gui_state_dir"] / "watchlist.json")
    reloaded_gui_entries = gui_repo.load_entries()
    assert any(e.target_uri == "https://example.com/changelog" for e in reloaded_gui_entries)

    assert len(scenario_ctx["gui_summaries"]) >= 1
    monitor_ws = app._workspaces["Monitor & Extract"]  # noqa: SLF001
    assert isinstance(monitor_ws, MonitorExtractWorkspace)
    assert "What's New" in monitor_ws._latest_summary_text  # noqa: SLF001
