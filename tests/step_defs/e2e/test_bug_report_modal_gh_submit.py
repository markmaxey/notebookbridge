"""BDD tests for direct gh submission and diagnostic ZIP reveal in bug-report modal (#74)."""
# ruff: noqa: SLF001

from __future__ import annotations

import json
import urllib.parse
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView

if TYPE_CHECKING:
    import pytest

FEATURE_FILE = "../../features/e2e/bug_report_modal_gh_submit.feature"


def _find_buttons_by_label(root: Any, label: str) -> list[Any]:
    found: list[Any] = []

    def _walk(ctrl: Any) -> None:
        if ctrl is None:
            return
        if isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton):
            content = getattr(ctrl, "content", None)
            if (isinstance(content, str) and content == label) or (
                hasattr(content, "value") and content.value == label
            ):
                found.append(ctrl)
        for attr in ("controls", "actions"):
            items = getattr(ctrl, attr, None)
            if isinstance(items, list):
                for item in items:
                    _walk(item)
        child = getattr(ctrl, "content", None)
        if child is not None and not isinstance(child, str):
            _walk(child)

    _walk(root)
    return found


def _collect_texts(root: Any) -> list[str]:
    texts: list[str] = []

    def _walk(ctrl: Any) -> None:
        if ctrl is None:
            return
        val = getattr(ctrl, "value", None)
        if isinstance(val, str) and val:
            texts.append(val)
        for attr in ("controls", "actions"):
            items = getattr(ctrl, attr, None)
            if isinstance(items, list):
                for item in items:
                    _walk(item)
        child = getattr(ctrl, "content", None)
        if isinstance(child, str) and child:
            texts.append(child)
        elif child is not None:
            _walk(child)

    _walk(root)
    return texts


@scenario(
    FEATURE_FILE,
    "Modal offers direct GitHub CLI submit and Reveal Diagnostic ZIP when gh is available",
)
def test_modal_direct_gh_submit_and_reveal_zip() -> None:
    """Issue #74: Direct gh submit + Reveal Diagnostic ZIP when gh is available."""


@scenario(
    FEATURE_FILE,
    "Modal falls back to browser issue URL when gh is unavailable",
)
def test_modal_fallback_without_gh() -> None:
    """Issue #74: Browser fallback + Reveal Diagnostic ZIP when gh is unavailable."""


@scenario(
    FEATURE_FILE,
    (
        "Browser fallback pre-fills scrubbed error details in issue URL and "
        "auto-reveals diagnostic ZIP"
    ),
)
def test_issue84_prefill_url_and_auto_reveal_zip() -> None:
    """Issue #84: Browser fallback pre-fills scrubbed report in URL and reveals ZIP."""


@scenario(
    FEATURE_FILE,
    (
        "SettingsToolsView bug report pre-fills scrubbed report in issue URL "
        "without exporting duplicate ZIPs"
    ),
)
def test_issue84_settings_tools_prefill_single_zip() -> None:
    """Issue #84: SettingsToolsView pre-fills report in URL and exports only one ZIP."""


@scenario(
    FEATURE_FILE,
    "Create GitHub Issue modal avoids oversized scroll spacer whitespace",
)
def test_issue84_modal_avoids_oversized_scroll_spacer() -> None:
    """Issue #84: AlertDialog is scrollable with a tight non-scrolling inner Column."""


@scenario(
    FEATURE_FILE,
    "Bug report modal diagnostic ZIP captures scrubbed exception context and traceback",
)
def test_issue94_modal_zip_captures_exception_context() -> None:
    """Issue #94: Diagnostic ZIP errors.log and error_context.json capture scrubbed exception."""


@scenario(
    FEATURE_FILE,
    "SettingsToolsView diagnostic ZIP captures scrubbed error details and recent activity logs",
)
def test_issue94_settings_tools_zip_captures_logs() -> None:
    """Issue #94: SettingsToolsView ZIP captures scrubbed error details and activity log tail."""


def _make_app(tmp_path: Path) -> NotebookBridgeUniversalApp:
    store = AppConfigStore(config_path=tmp_path / "state" / "config.json")
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=store,
    )
    app.workspace_state.state_dir = str(tmp_path / "state")
    app.workspace_state.downloads_dir = str(tmp_path / "downloads")
    app._launch_external_url = lambda _url: True  # type: ignore[method-assign]
    return app


@given("the desktop app is initialized with GitHub CLI available", target_fixture="ctx")
def given_app_with_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    submitted: list[dict[str, Any]] = []
    revealed: list[Path] = []
    app = _make_app(tmp_path)
    app._gh_available_probe = lambda: True  # type: ignore[attr-defined]
    app._reveal_path_handler = revealed.append  # type: ignore[attr-defined]
    app._clipboard_writer = lambda _text: None  # type: ignore[attr-defined]

    def _fake_submit(
        _self: Any,
        title: str,
        body: str,
        repo: str = "markmaxey/notebookbridge",
        labels: list[str] | None = None,
        *,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        submitted.append(
            {
                "title": title,
                "body": body,
                "repo": repo,
                "labels": labels,
                "timeout": timeout,
            }
        )
        return True, "https://github.com/markmaxey/notebookbridge/issues/999"

    monkeypatch.setattr(
        "notebookbridge.cli.bug_reporter.GitHubBugReporter.submit_github_issue",
        _fake_submit,
    )
    return {"app": app, "submitted": submitted, "revealed": revealed}


@given("the desktop app is initialized without GitHub CLI available", target_fixture="ctx")
def given_app_without_gh(tmp_path: Path) -> dict[str, Any]:
    app = _make_app(tmp_path)
    app._gh_available_probe = lambda: False  # type: ignore[attr-defined]
    app._clipboard_writer = lambda _text: None  # type: ignore[attr-defined]
    return {"app": app, "submitted": [], "revealed": []}


@when("the user opens the bug report modal for an unexpected error")
def when_open_bug_report_modal(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.open_bug_report_modal_for_error(
        RuntimeError("Unexpected crash for alice@example.com with long " + ("x" * 2200)),
        view_name="Add & Sync Sources",
    )
    ctx["dlg"] = app._last_bug_report_dialog


@then('the modal includes a "Submit directly via GitHub CLI" button')
def then_has_gh_submit_btn(ctx: dict[str, Any]) -> None:
    btns = _find_buttons_by_label(ctx["dlg"], "Submit directly via GitHub CLI")
    assert btns, "Expected 'Submit directly via GitHub CLI' button in modal"
    ctx["gh_submit_btn"] = btns[0]


@then('the modal does not show a "Submit directly via GitHub CLI" button')
def then_no_gh_submit_btn(ctx: dict[str, Any]) -> None:
    btns = _find_buttons_by_label(ctx["dlg"], "Submit directly via GitHub CLI")
    assert not btns, "Did not expect 'Submit directly via GitHub CLI' button without gh"


@then('the modal includes a "Reveal Diagnostic ZIP" button')
def then_has_reveal_zip_btn(ctx: dict[str, Any]) -> None:
    btns = _find_buttons_by_label(ctx["dlg"], "Reveal Diagnostic ZIP")
    assert btns, "Expected 'Reveal Diagnostic ZIP' button in modal"


@then('the modal still includes "Open GitHub Issue" and "Reveal Diagnostic ZIP" buttons')
def then_has_browser_and_reveal(ctx: dict[str, Any]) -> None:
    assert _find_buttons_by_label(ctx["dlg"], "Open GitHub Issue")
    assert _find_buttons_by_label(ctx["dlg"], "Reveal Diagnostic ZIP")


@then("the modal notes that GitHub cannot attach ZIP files automatically")
def then_notes_zip_drag_drop(ctx: dict[str, Any]) -> None:
    joined = " ".join(_collect_texts(ctx["dlg"])).lower()
    assert "cannot attach" in joined or "drag" in joined
    assert ".zip" in joined or "zip" in joined


@when('the user clicks "Submit directly via GitHub CLI"')
def when_click_gh_submit(ctx: dict[str, Any]) -> None:
    ctx["gh_submit_btn"].on_click(None)


@then("GitHubBugReporter.submit_github_issue is called with the full scrubbed markdown report")
def then_submit_called_with_full_md(ctx: dict[str, Any]) -> None:
    submitted: list[dict[str, Any]] = ctx["submitted"]
    assert len(submitted) == 1
    body = submitted[0]["body"]
    assert len(body) > 1800
    assert "alice@example.com" not in body


def _make_browser_fallback_app(
    tmp_path: Path,
) -> tuple[NotebookBridgeUniversalApp, list[str], list[Path]]:
    app = _make_app(tmp_path)
    launched_urls: list[str] = []
    revealed: list[Path] = []
    app._gh_available_probe = lambda: False  # type: ignore[attr-defined]
    app._reveal_path_handler = revealed.append  # type: ignore[attr-defined]
    app._clipboard_writer = lambda _text: None  # type: ignore[attr-defined]
    app._launch_external_url = lambda url: launched_urls.append(url) or True  # type: ignore[method-assign]
    return app, launched_urls, revealed


@given(
    "the desktop app is initialized without GitHub CLI available and tracks revealed paths",
    target_fixture="ctx",
)
def given_app_without_gh_tracking_reveals(tmp_path: Path) -> dict[str, Any]:
    app, launched_urls, revealed = _make_browser_fallback_app(tmp_path)
    return {"app": app, "launched_urls": launched_urls, "revealed": revealed, "tmp_path": tmp_path}


@when("the user opens the bug report modal for a short unexpected error")
def when_open_bug_report_modal_short_error(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.open_bug_report_modal_for_error(
        RuntimeError("Unsupported format m4a for alice@example.com"),
        view_name="Add & Sync Sources",
    )


@then(
    "the opened GitHub issue URL pre-fills the scrubbed error message, system context, and "
    "diagnostic archive name within MAX_ISSUE_URL_CHARS"
)
def then_opened_url_prefills_scrubbed_report(ctx: dict[str, Any]) -> None:
    launched: list[str] = ctx["launched_urls"]
    assert len(launched) == 1
    url = launched[0]
    assert len(url) <= GitHubBugReporter.MAX_ISSUE_URL_CHARS
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    body = params.get("body", [""])[0]
    assert "Paste the clipboard diagnostic report here" not in body
    assert "## Bug Report" in body
    assert "### Error Message" in body
    assert "Unsupported format m4a" in body
    assert "### System Context" in body
    assert "Add & Sync Sources" in body
    assert "alice@example.com" not in body


@then("the created diagnostic ZIP is automatically revealed once without manual export")
def then_zip_auto_revealed_once(ctx: dict[str, Any]) -> None:
    revealed: list[Path] = ctx["revealed"]
    assert len(revealed) == 1
    assert revealed[0].exists()
    assert revealed[0].suffix == ".zip"


@given(
    "SettingsToolsView is wired to the desktop app without GitHub CLI available",
    target_fixture="ctx",
)
def given_settings_view_without_gh(tmp_path: Path) -> dict[str, Any]:
    app, launched_urls, revealed = _make_browser_fallback_app(tmp_path)
    view = SettingsToolsView(app)
    view.downloads_dir_field.value = str(tmp_path / "downloads")
    return {
        "app": app,
        "view": view,
        "launched_urls": launched_urls,
        "revealed": revealed,
        "downloads_dir": tmp_path / "downloads",
    }


@when("SettingsToolsView prepares a bug report for an error")
def when_settings_view_prepares_bug_report(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["view"]
    md_body, issue_url = view.create_bug_report_action(
        error_message="Failed sync for bob@example.com",
        traceback_str="Traceback:\n  File 'sync.py', line 1\nRuntimeError: boom",
    )
    ctx["md_body"] = md_body
    ctx["issue_url"] = issue_url


@then(
    "the prepared GitHub issue URL pre-fills the scrubbed error details and exports a single "
    "diagnostic ZIP"
)
def then_settings_view_prefills_and_single_zip(ctx: dict[str, Any]) -> None:
    url: str = ctx["issue_url"]
    assert len(url) <= GitHubBugReporter.MAX_ISSUE_URL_CHARS
    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    body = params.get("body", [""])[0]
    assert "Paste the clipboard diagnostic report here" not in body
    assert "## Bug Report" in body
    assert "Failed sync" in body
    assert "bob@example.com" not in body
    dl_dir: Path = ctx["downloads_dir"]
    zips = list(dl_dir.glob("diagnostics-*.zip"))
    assert len(zips) == 1


@then("the bug report AlertDialog is scrollable with a tight non-scrolling inner Column")
def then_alert_dialog_scrollable_tight_column(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    dlg = app._last_bug_report_dialog
    assert isinstance(dlg, ft.AlertDialog)
    assert dlg.scrollable is True
    assert isinstance(dlg.content, ft.Column)
    assert dlg.content.tight is True
    assert dlg.content.scroll is None


@then(
    "the created diagnostic ZIP errors.log and error_context.json contain scrubbed "
    "exception details"
)
def then_modal_zip_contains_exception_details(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    zip_path = app._last_diagnostic_zip_path
    assert isinstance(zip_path, Path)
    assert zip_path.exists()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert "errors.log" in names
        assert "error_context.json" in names
        errors_log = zf.read("errors.log").decode("utf-8")
        assert "No error log file recorded." not in errors_log
        assert "RuntimeError" in errors_log
        assert "Unsupported format m4a" in errors_log
        assert "Add & Sync Sources" in errors_log
        assert "alice@example.com" not in errors_log
        assert "[REDACTED_EMAIL]" in errors_log
        err_ctx = json.loads(zf.read("error_context.json").decode("utf-8"))
        assert err_ctx["exception_type"] == "RuntimeError"
        assert err_ctx["active_view"] == "Add & Sync Sources"
        assert "alice@example.com" not in json.dumps(err_ctx)


@given(
    "SettingsToolsView is wired to the desktop app without GitHub CLI available with activity logs",
    target_fixture="ctx",
)
def given_settings_view_without_gh_and_logs(tmp_path: Path) -> dict[str, Any]:
    ctx = given_settings_view_without_gh(tmp_path)
    view: SettingsToolsView = ctx["view"]
    view.append_log("Starting sync for bob@example.com")
    view.append_log("Encountered transient timeout on source upload")
    return ctx


@then(
    "the SettingsToolsView diagnostic ZIP contains scrubbed error details and recent activity logs"
)
def then_settings_zip_contains_error_and_logs(ctx: dict[str, Any]) -> None:
    dl_dir: Path = ctx["downloads_dir"]
    zips = list(dl_dir.glob("diagnostics-*.zip"))
    assert len(zips) == 1
    with zipfile.ZipFile(zips[0], "r") as zf:
        names = zf.namelist()
        assert "errors.log" in names
        assert "error_context.json" in names
        errors_log = zf.read("errors.log").decode("utf-8")
        assert "No error log file recorded." not in errors_log
        assert "Failed sync" in errors_log
        assert "Settings & Tools" in errors_log
        assert "Encountered transient timeout on source upload" in errors_log
        assert "bob@example.com" not in errors_log
        assert "[REDACTED_EMAIL]" in errors_log
        err_ctx = json.loads(zf.read("error_context.json").decode("utf-8"))
        assert err_ctx["active_view"] == "Settings & Tools"
        assert "bob@example.com" not in json.dumps(err_ctx)
