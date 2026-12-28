"""BDD tests for direct gh submission and diagnostic ZIP reveal in bug-report modal (#74)."""
# ruff: noqa: SLF001

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

if TYPE_CHECKING:
    from pathlib import Path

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
