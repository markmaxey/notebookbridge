"""Tier 1 BDD step definitions for Feature 38.3 Preview & Confirm and 1-Click GitHub Issue."""

from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument, sanitize_notebook_slug
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.services.notebook_compaction import CompactionTargetMode

FEATURE_FILE = "../../features/e2e/gui_notebooklm_preview_and_issues.feature"


class _InMemoryConnection(Connection):
    """Minimal in-memory Flet Connection for real Session/Page mounting."""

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


def _walk_controls(root: Any) -> list[Any]:
    visited: list[Any] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        cur = stack.pop()
        if cur is None or id(cur) in seen_ids:
            continue
        seen_ids.add(id(cur))
        visited.append(cur)
        for attr in ("content", "leading", "trailing", "title", "subtitle"):
            child = getattr(cur, attr, None)
            if child is not None:
                stack.append(child)
        for attr in ("controls", "actions"):
            children = getattr(cur, attr, None)
            if isinstance(children, list):
                stack.extend(children)
    return visited


def _collect_all_text(root: Any) -> list[str]:
    texts: list[str] = []
    for ctrl in _walk_controls(root):
        for attr in ("value", "label", "hint_text", "tooltip"):
            val = getattr(ctrl, attr, None)
            if isinstance(val, str) and val.strip():
                texts.append(val)
        content = getattr(ctrl, "content", None)
        if isinstance(content, str) and content.strip():
            texts.append(content)
    return texts


def _find_buttons(root: Any, label: str) -> list[ft.Control]:
    matches: list[ft.Control] = []
    for ctrl in _walk_controls(root):
        if isinstance(ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton):
            btn_text = ctrl.content if isinstance(ctrl.content, str) else getattr(ctrl, "text", "")
            if btn_text == label:
                matches.append(ctrl)
    return matches


def _assert_no_expand_in_scrollables(root: Any) -> None:
    """Assert zero expand=True on children inside scrollable Columns or Row(wrap=True)."""
    for ctrl in _walk_controls(root):
        if isinstance(ctrl, ft.Column) and getattr(ctrl, "scroll", None) is not None:
            for child in getattr(ctrl, "controls", []) or []:
                assert not getattr(child, "expand", False), (
                    f"Child {type(child).__name__} inside scrollable Column has expand=True"
                )
        if isinstance(ctrl, ft.Row) and getattr(ctrl, "wrap", False):
            for child in getattr(ctrl, "controls", []) or []:
                assert not getattr(child, "expand", False), (
                    f"Child {type(child).__name__} inside Row(wrap=True) has expand=True"
                )


class _FakeNotebookProvider:
    """Deterministic TargetProvider simulating live NotebookLM inventory & mutations."""

    def __init__(self, notebooks: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.notebooks: dict[str, list[dict[str, Any]]] = (
            {k: list(v) for k, v in notebooks.items()} if notebooks else {}
        )
        self.id_map: dict[str, str] = {
            title: f"nb_{sanitize_notebook_slug(title)}" for title in self.notebooks
        }
        self.ensure_calls: list[str] = []
        self.upload_calls: list[tuple[str, str]] = []
        self.delete_calls: list[tuple[str, str]] = []

    def target_name(self) -> str:
        return "notebooklm"

    def list_notebooks(self) -> list[dict[str, str]]:
        return [
            {
                "id": self.id_map.setdefault(title, f"nb_{sanitize_notebook_slug(title)}"),
                "title": title,
                "source_count": str(len(sources)),
            }
            for title, sources in self.notebooks.items()
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, Any]]:
        for title, nid in self.id_map.items():
            if notebook_id in (nid, title):
                return list(self.notebooks.get(title, []))
        return []

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensure_calls.append(title)
        if title not in self.notebooks:
            self.notebooks[title] = []
        return self.id_map.setdefault(title, f"nb_{sanitize_notebook_slug(title)}")

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.upload_calls.append((notebook_id, document.id))
        return f"remote_{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.delete_calls.append((notebook_id, remote_source_id))
        return True


@scenario(
    FEATURE_FILE,
    "Browse NotebookLM, inspect Preview & Confirm with overwrite prompt, "
    "and report errors to GitHub",
)
def test_live_notebooklm_preview_confirm_and_github_issue() -> None:
    """Feature 38.3 end-to-end Tier 1 verification."""


@pytest.fixture
def preview_ctx(tmp_path: Path) -> dict[str, Any]:
    cfg_store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg = cfg_store.load()
    cfg.setup_completed = True
    cfg.workspace_dir = str(tmp_path / "workspace")
    cfg_store.save(cfg)

    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        config_store=cfg_store,
        target_gateway=None,
    )
    app.workspace_state.state_dir = tmp_path / "state"
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    setattr(app, "workspace_dir", tmp_path / "workspace")  # noqa: B010

    sess, page, conn = _create_real_flet_session()
    opened_urls: list[str] = []
    setattr(page, "launch_url", lambda url: opened_urls.append(str(url)))  # noqa: B010
    app.main(page)

    return {
        "tmp_path": tmp_path,
        "app": app,
        "sess": sess,
        "conn": conn,
        "page": page,
        "opened_urls": opened_urls,
    }


@given(
    "Compact a Notebook, Merge Notebooks, and the global error banner in NotebookBridgeUniversalApp"
)
def given_views_and_global_banner(preview_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = preview_ctx["app"]
    compact_view = CompactNotebookView(app)
    merge_view = MergeNotebooksView(app)
    preview_ctx["compact_view"] = compact_view
    preview_ctx["merge_view"] = merge_view


@when(
    "the user browses live NotebookLM notebooks, opens Preview & Confirm, "
    "and triggers an unexpected error banner"
)
def when_browse_preview_confirm_and_trigger_error(preview_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = preview_ctx["app"]
    compact_view: CompactNotebookView = preview_ctx["compact_view"]
    merge_view: MergeNotebooksView = preview_ctx["merge_view"]

    # 1. Empty state in Compact (0 notebooks) + inline Sign-In prompt when unauthenticated
    empty_provider = _FakeNotebookProvider({})
    compact_view.target_provider = empty_provider
    compact_view.refresh_live_notebooks()
    compact_empty_root = compact_view.build()
    _assert_no_expand_in_scrollables(compact_empty_root)
    preview_ctx["compact_empty_texts"] = _collect_all_text(compact_empty_root)

    # Unauthenticated check via AuthSessionManager
    compact_view.target_provider = None
    compact_view.state.auth_required = True
    compact_view._sync_auth_prompt()  # noqa: SLF001
    preview_ctx["compact_signin_visible"] = compact_view.sign_in_prompt_container.visible

    # 2. Insufficient state in Merge (< 2 notebooks)
    one_nb_provider = _FakeNotebookProvider(
        {
            "Solo Notebook": [
                {"id": "s1", "title": "Solo Doc", "content": "One doc.", "extractable": "true"}
            ]
        }
    )
    merge_view.attach_target_provider(one_nb_provider)
    merge_view.refresh_notebooks()
    merge_insufficient_root = merge_view.build()
    _assert_no_expand_in_scrollables(merge_insufficient_root)
    preview_ctx["merge_insufficient_texts"] = _collect_all_text(merge_insufficient_root)
    preview_ctx["merge_insufficient_cta_disabled"] = merge_view._execute_merge_button.disabled  # noqa: SLF001

    # 3. Populate 3 live notebooks and test Preview & Confirm before remote mutation
    live_data = {
        "Alpha Notebook": [
            {
                "id": "a1",
                "title": "Alpha One",
                "content": (
                    "Shared overview block repeated across documents.\n\n"
                    "Alpha specific architectural insights and telemetry notes."
                ),
                "extractable": "true",
            },
            {
                "id": "a2",
                "title": "Alpha Two",
                "content": "Alpha retention schedule and compliance checkpoints.",
                "extractable": "true",
            },
        ],
        "Beta Notebook": [
            {
                "id": "b1",
                "title": "Beta One",
                "content": "Beta deployment guidelines and scaling thresholds.",
                "extractable": "true",
            },
            {
                "id": "b2",
                "title": "Alpha One Duplicate",
                "content": (
                    "Shared overview block repeated across documents.\n\n"
                    "Alpha specific architectural insights and telemetry notes."
                ),
                "extractable": "true",
            },
        ],
        "Existing Destination": [
            {
                "id": "e1",
                "title": "Legacy Content",
                "content": "Existing remote source content.",
                "extractable": "true",
            },
        ],
    }
    live_provider = _FakeNotebookProvider(live_data)
    compact_view.state.auth_required = False
    compact_view.target_provider = live_provider
    compact_view.refresh_live_notebooks()
    compact_root = compact_view.build()
    preview_ctx["compact_live_texts"] = _collect_all_text(compact_root)

    # Select Alpha Notebook and Replace in Place, then click Compact Notebook -> Preview & Confirm
    compact_view.set_selected_notebook("Alpha Notebook")
    compact_view.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
    compact_view._on_target_mode_radio_changed()  # noqa: SLF001
    compact_view._on_compact_clicked()  # noqa: SLF001

    assert compact_view.preview_confirm_container.visible, (
        f"Expected preview visible, got status={compact_view.status_text.value!r}, "
        f"last_error={compact_view.state.last_error!r}"
    )
    preview_ctx["compact_preview_visible"] = compact_view.preview_confirm_container.visible
    preview_ctx["compact_preview_texts"] = _collect_all_text(compact_view.preview_confirm_container)
    preview_ctx["compact_destructive_bgcolor"] = compact_view.destructive_warning_container.bgcolor
    preview_ctx["compact_destructive_visible"] = compact_view.destructive_warning_container.visible
    preview_ctx["compact_pre_confirm_uploads"] = list(live_provider.upload_calls)
    preview_ctx["compact_pre_confirm_deletes"] = list(live_provider.delete_calls)

    # Confirm & Compact -> executes remote mutation and resets progress bar
    compact_view.confirm_replace_checkbox.value = True
    compact_view._on_confirm_compact_clicked()  # noqa: SLF001
    preview_ctx["compact_post_confirm_uploads"] = list(live_provider.upload_calls)
    preview_ctx["compact_progress_reset"] = (
        compact_view.progress_bar.visible is False and compact_view.progress_bar.value == 0.0
    )

    # 4. Merge live browser + Preview & Confirm + JIT collision warning
    merge_live_provider = _FakeNotebookProvider(live_data)
    merge_view.attach_target_provider(merge_live_provider)
    merge_view.refresh_notebooks()
    merge_view.selected_source_ids.clear()
    merge_view.select_source_notebook(merge_live_provider.id_map["Alpha Notebook"], selected=True)
    merge_view.select_source_notebook(merge_live_provider.id_map["Beta Notebook"], selected=True)
    merge_view.set_destination_name("Existing Destination")
    merge_root = merge_view.build()
    preview_ctx["merge_live_texts"] = _collect_all_text(merge_root)

    # Click Merge Notebooks -> Preview & Confirm with JIT warning, zero remote mutation yet
    merge_view._on_merge_preview_clicked()  # noqa: SLF001
    preview_ctx["merge_preview_visible"] = merge_view._preview_confirm_container.visible  # noqa: SLF001
    preview_ctx["merge_preview_texts"] = _collect_all_text(merge_view._preview_confirm_container)  # noqa: SLF001
    preview_ctx["merge_pre_confirm_uploads"] = list(merge_live_provider.upload_calls)

    # Confirm overwrite in JIT warning and click Confirm & Merge
    merge_view._jit_overwrite_confirm_checkbox.value = True  # noqa: SLF001
    merge_view._on_confirm_merge_clicked()  # noqa: SLF001
    assert merge_live_provider.upload_calls, (
        f"Expected uploads after confirm_merge, status={merge_view.status_message!r}, "
        f"err={getattr(merge_view.state.last_error, 'technical_summary', None)!r}"
    )
    preview_ctx["merge_post_confirm_uploads"] = list(merge_live_provider.upload_calls)
    preview_ctx["merge_progress_reset"] = (
        merge_view._progress_bar.visible is False and merge_view._progress_bar.value == 0.0  # noqa: SLF001
    )

    # 5. Global error banner + 1-click Create GitHub Issue + Technical Details + Clipboard Fallback
    clipboard_captures: list[str] = []

    def _working_clipboard(text: str) -> None:
        clipboard_captures.append(text)

    setattr(app, "_clipboard_writer", _working_clipboard)  # noqa: B010
    app._report_error(RuntimeError("Crash for alice@example.com at /home/alice/secret.txt"))  # noqa: SLF001

    banner = app._error_banner_container  # noqa: SLF001
    preview_ctx["banner_visible"] = bool(banner is not None and banner.visible)
    preview_ctx["banner_texts_collapsed"] = _collect_all_text(banner)
    preview_ctx["banner_buttons"] = [
        btn.content if isinstance(btn.content, str) else getattr(btn, "text", "")
        for btn in _walk_controls(banner)
        if isinstance(btn, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
    ]

    # Toggle Technical Details
    tech_btns = _find_buttons(banner, "Technical Details")
    assert tech_btns
    tech_btns[0].on_click(None)  # type: ignore[misc]
    preview_ctx["banner_texts_expanded"] = _collect_all_text(banner)

    # Click Create GitHub Issue
    issue_btns = _find_buttons(banner, "Create GitHub Issue")
    assert issue_btns
    assert isinstance(issue_btns[0], ft.FilledButton)
    issue_btns[0].on_click(None)  # type: ignore[misc]

    preview_ctx["clipboard_captures"] = list(clipboard_captures)
    preview_ctx["concise_url"] = getattr(app, "_last_bug_report_url", "")
    preview_ctx["diag_zip"] = getattr(app, "_last_diagnostic_zip_path", None)

    # Test clipboard failure fallback notice + copyable textbox (EC-38-04)
    def _failing_clipboard(_text: str) -> None:
        err_msg = "Clipboard unavailable in sandbox"
        raise RuntimeError(err_msg)

    setattr(app, "_clipboard_writer", _failing_clipboard)  # noqa: B010
    app.open_bug_report_modal_for_error(
        RuntimeError("Fallback test for bob@example.com"),
        view_name="Compact a Notebook",
    )
    fallback_dlg = getattr(app, "_last_bug_report_dialog", None)
    preview_ctx["fallback_dlg_texts"] = _collect_all_text(fallback_dlg)


@then(
    "Compact a Notebook and Merge Notebooks show live notebook pickers, explicit empty states, "
    "and Preview & Confirm before mutating remote data"
)
def then_verify_pickers_empty_states_and_preview_gate(preview_ctx: dict[str, Any]) -> None:
    compact_empty_blob = "\n".join(preview_ctx["compact_empty_texts"])
    expected_compact_empty = (
        "No notebooks found in Google NotebookLM. Click 'Create New Notebook' to create one."
    )
    assert expected_compact_empty in compact_empty_blob
    assert "UC-2" not in compact_empty_blob
    assert "Dry-Run" not in compact_empty_blob
    assert preview_ctx["compact_signin_visible"] is True

    merge_insuff_blob = "\n".join(preview_ctx["merge_insufficient_texts"])
    expected_merge_empty = "At least 2 notebooks in NotebookLM are required to merge. Found: 1."
    assert expected_merge_empty in merge_insuff_blob
    assert preview_ctx["merge_insufficient_cta_disabled"] is True
    assert "Simultaneous Export Targets" not in merge_insuff_blob
    assert "Dry-Run" not in merge_insuff_blob
    assert "Allow overwrite" not in merge_insuff_blob

    compact_live_blob = "\n".join(preview_ctx["compact_live_texts"])
    assert "Alpha Notebook" in compact_live_blob
    assert "Beta Notebook" in compact_live_blob

    assert preview_ctx["compact_preview_visible"] is True
    assert preview_ctx["compact_pre_confirm_uploads"] == []
    assert preview_ctx["compact_pre_confirm_deletes"] == []
    assert len(preview_ctx["compact_post_confirm_uploads"]) > 0
    assert preview_ctx["compact_progress_reset"] is True

    assert preview_ctx["merge_preview_visible"] is True
    assert preview_ctx["merge_pre_confirm_uploads"] == []
    assert len(preview_ctx["merge_post_confirm_uploads"]) > 0
    assert preview_ctx["merge_progress_reset"] is True


@then(
    "Replace in Place or destination name collisions show explicit destructive "
    "confirmation warnings"
)
def then_verify_destructive_confirmation_warnings(preview_ctx: dict[str, Any]) -> None:
    assert preview_ctx["compact_destructive_visible"] is True
    assert preview_ctx["compact_destructive_bgcolor"] == ft.Colors.ERROR_CONTAINER

    merge_preview_blob = "\n".join(preview_ctx["merge_preview_texts"])
    expected_collision = "Notebook 'Existing Destination' already exists—overwrite all sources?"
    assert expected_collision in merge_preview_blob


@then(
    'the unexpected error banner provides a 1-click "Create GitHub Issue" button copying '
    "scrubbed markdown to clipboard and opening a pre-filled issue URL"
)
def then_verify_error_banner_and_github_issue(preview_ctx: dict[str, Any]) -> None:
    assert preview_ctx["banner_visible"] is True
    collapsed_blob = "\n".join(preview_ctx["banner_texts_collapsed"])
    assert "Unexpected Operation Error" in collapsed_blob
    assert "Create GitHub Issue" in preview_ctx["banner_buttons"]
    assert "Technical Details" in preview_ctx["banner_buttons"]
    assert "Dismiss" in preview_ctx["banner_buttons"]

    expanded_blob = "\n".join(preview_ctx["banner_texts_expanded"])
    assert "RuntimeError" in expanded_blob
    assert "alice@example.com" not in expanded_blob
    assert "/home/alice/secret.txt" not in expanded_blob

    captures: list[str] = preview_ctx["clipboard_captures"]
    assert len(captures) == 1
    assert "alice@example.com" not in captures[0]
    assert "/home/alice/secret.txt" not in captures[0]
    assert "[REDACTED_EMAIL]" in captures[0]

    url: str = preview_ctx["concise_url"]
    assert url.startswith("https://github.com/markmaxey/notebookbridge/issues/new?")
    assert len(url) <= GitHubBugReporter.MAX_ISSUE_URL_CHARS
    decoded_body = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("body", [""])[0]
    assert "## Bug Report" in decoded_body
    assert "### Error Message" in decoded_body
    assert "alice@example.com" not in decoded_body

    diag_zip = preview_ctx["diag_zip"]
    assert isinstance(diag_zip, Path)
    assert diag_zip.exists()

    fallback_blob = "\n".join(preview_ctx["fallback_dlg_texts"])
    assert "Clipboard" in fallback_blob
    assert "bob@example.com" not in fallback_blob


@scenario(
    FEATURE_FILE,
    "Merge view errors sync global error banner without stale prior exception",
)
def test_merge_error_banner_sync_and_no_stale_last_error_exc() -> None:
    """Verify MergeNotebooksView errors sync _sync_error_banner and clear stale _last_error_exc."""


@given("an earlier reported error on NotebookBridgeUniversalApp")
def given_earlier_reported_error(preview_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = preview_ctx["app"]
    clipboard_captures: list[str] = []
    setattr(app, "_clipboard_writer", clipboard_captures.append)  # noqa: B010
    preview_ctx["stale_captures"] = clipboard_captures

    app._report_error(RuntimeError("old stale error"))  # noqa: SLF001
    assert app._last_error_exc is not None  # noqa: SLF001


@when("Merge Notebooks fails after the earlier error and a subsequent view error updates state")
def when_merge_fails_and_view_updates_error(preview_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = preview_ctx["app"]
    clipboard_captures: list[str] = preview_ctx["stale_captures"]

    class _FailingMergeProvider(_FakeNotebookProvider):
        def ensure_notebook_exists(self, title: str) -> str:
            err_msg = f"new merge failure in provider: {title}"
            raise RuntimeError(err_msg)

    failing_provider = _FailingMergeProvider(
        {
            "Source A": [{"id": "a1", "title": "Doc A", "content": "Alpha", "extractable": "true"}],
            "Source B": [{"id": "b1", "title": "Doc B", "content": "Beta", "extractable": "true"}],
        }
    )
    merge_view = MergeNotebooksView(app)
    merge_view.attach_target_provider(failing_provider)
    merge_view.refresh_notebooks()
    merge_view.select_source_notebook(failing_provider.id_map["Source A"], selected=True)
    merge_view.select_source_notebook(failing_provider.id_map["Source B"], selected=True)
    merge_view.set_destination_name("Fresh Merge Target")
    merge_view.build()

    merge_view._on_confirm_merge_clicked()  # noqa: SLF001

    banner = app._error_banner_container  # noqa: SLF001
    preview_ctx["merge_err_banner_visible"] = bool(banner is not None and banner.visible)
    preview_ctx["merge_err_banner_buttons"] = [
        btn.content if isinstance(btn.content, str) else getattr(btn, "text", "")
        for btn in _walk_controls(banner)
        if isinstance(btn, ft.FilledButton | ft.OutlinedButton | ft.TextButton)
    ]

    issue_btns = _find_buttons(banner, "Create GitHub Issue")
    assert issue_btns
    issue_btns[0].on_click(None)  # type: ignore[misc]
    preview_ctx["merge_issue_markdown"] = clipboard_captures[-1]

    # Also verify CompactNotebookView.record_error overwrites an earlier _report_error
    app._report_error(RuntimeError("old stale error"))  # noqa: SLF001
    compact_view = CompactNotebookView(app)
    compact_view.record_error(RuntimeError("new compact view error"))
    issue_btns_compact = _find_buttons(banner, "Create GitHub Issue")
    assert issue_btns_compact
    issue_btns_compact[0].on_click(None)  # type: ignore[misc]
    preview_ctx["compact_issue_markdown"] = clipboard_captures[-1]

    # Verify _clear_error_banner clears _last_error_exc and direct state fallback works
    app._clear_error_banner()  # noqa: SLF001
    preview_ctx["cleared_last_exc"] = app._last_error_exc  # noqa: SLF001

    app._report_error(RuntimeError("old stale error"))  # noqa: SLF001
    app.workspace_state.last_error = FriendlyErrorTranslator.translate(
        RuntimeError("direct workspace state error")
    )
    app._sync_error_banner()  # noqa: SLF001
    preview_ctx["direct_state_cleared_exc"] = app._last_error_exc  # noqa: SLF001
    issue_btns_direct = _find_buttons(banner, "Create GitHub Issue")
    assert issue_btns_direct
    issue_btns_direct[0].on_click(None)  # type: ignore[misc]
    preview_ctx["direct_state_markdown"] = clipboard_captures[-1]


@then(
    'the global error banner displays "Create GitHub Issue" for the latest view error '
    "without the stale error"
)
def then_verify_merge_error_banner_and_no_stale_exc(preview_ctx: dict[str, Any]) -> None:
    assert preview_ctx["merge_err_banner_visible"] is True
    assert "Create GitHub Issue" in preview_ctx["merge_err_banner_buttons"]

    merge_md: str = preview_ctx["merge_issue_markdown"]
    assert "new merge failure in provider" in merge_md
    assert "old stale error" not in merge_md

    compact_md: str = preview_ctx["compact_issue_markdown"]
    assert "new compact view error" in compact_md
    assert "old stale error" not in compact_md

    assert preview_ctx["cleared_last_exc"] is None
    assert preview_ctx["direct_state_cleared_exc"] is None

    direct_md: str = preview_ctx["direct_state_markdown"]
    assert "direct workspace state error" in direct_md
    assert "old stale error" not in direct_md


@scenario(
    FEATURE_FILE,
    "Switching notebooks in Compact a Notebook clears replace confirmation and stale mode",
)
def test_compact_notebook_switch_clears_replace_confirmation() -> None:
    """Verify switching notebooks resets confirm_replace_checkbox and avoids stale mode."""


@given("Compact a Notebook is mounted with Alpha Notebook and Beta Notebook")
def given_compact_mounted_with_two_notebooks(preview_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = preview_ctx["app"]
    page: ft.Page = preview_ctx["page"]
    live_provider = _FakeNotebookProvider(
        {
            "Alpha Notebook": [
                {
                    "id": "a1",
                    "title": "Alpha One",
                    "content": "Alpha body content for compaction.",
                    "extractable": "true",
                }
            ],
            "Beta Notebook": [
                {
                    "id": "b1",
                    "title": "Beta One",
                    "content": "Beta body content for compaction.",
                    "extractable": "true",
                }
            ],
        }
    )
    compact_view = CompactNotebookView(app, target_provider=live_provider)
    compact_view.state.auth_required = False
    compact_view.refresh_live_notebooks()
    root = compact_view.build()
    page.add(root)
    preview_ctx["switch_compact_view"] = compact_view


@when("the user checks confirm_replace_checkbox on Alpha Notebook and switches to Beta Notebook")
def when_confirm_replace_on_alpha_then_switch_to_beta(preview_ctx: dict[str, Any]) -> None:
    compact_view: CompactNotebookView = preview_ctx["switch_compact_view"]
    compact_view.set_selected_notebook("Alpha Notebook")
    compact_view.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
    compact_view._on_target_mode_radio_changed()  # noqa: SLF001
    compact_view._on_compact_clicked()  # noqa: SLF001
    assert compact_view.preview_confirm_container.visible is True

    compact_view.confirm_replace_checkbox.value = True
    compact_view._on_confirm_replace_changed()  # noqa: SLF001
    assert compact_view.confirm_replace_checkbox.value is True

    compact_view.set_selected_notebook("Beta Notebook")


@then(
    "confirm_replace_checkbox is reset to False and get_target_mode respects target_mode_radio "
    "without stale replace arming"
)
def then_confirm_replace_cleared_and_mode_safe(preview_ctx: dict[str, Any]) -> None:
    compact_view: CompactNotebookView = preview_ctx["switch_compact_view"]
    assert compact_view.confirm_replace_checkbox.value is False
    assert compact_view.preview_confirm_container.visible is False
    assert compact_view.destructive_warning_container.visible is False

    compact_view.target_mode_radio.value = CompactionTargetMode.CREATE_NEW_NOTEBOOK.value
    assert compact_view.get_target_mode() == CompactionTargetMode.CREATE_NEW_NOTEBOOK

    compact_view.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
    compact_view._on_target_mode_radio_changed()  # noqa: SLF001
    with pytest.raises(ValidationError, match="Confirmation required"):
        compact_view.run_compaction()
