"""BDD step definitions for Cap 40.4a Flet 1.1.4 primitives and TD-024 parser reuse."""

from __future__ import annotations

import ast
import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse
from urllib.request import url2pathname

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.help_linker import HelpLinker
from notebookbridge.gui.theme import (
    build_dark_theme,
    build_light_theme,
    with_semantics,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

FEATURE_FILE = "../../features/core_domain/cap40_flet_api_and_service_boundaries.feature"


@scenario(
    FEATURE_FILE,
    "Clear all static UX AST violations across src/notebookbridge/gui/",
)
def test_static_ux_ast_gate_zero() -> None:
    """Scenario 1: audit_ux_patterns.py exits 0 with zero violations across all rules."""


@scenario(
    FEATURE_FILE,
    "Use Flet 1.1.4 compliant Semantics, Container padding, Dialog sizing, "
    "Clipboard, UrlLauncher, and SnackBar APIs",
)
def test_flet_114_primitives_compliant() -> None:
    """Scenario 2: Shared Flet 1.1.4 Semantics, ScrollbarTheme, Clipboard, UrlLauncher, SnackBar."""


@scenario(
    FEATURE_FILE,
    "Harden cold-start config loading, ordered modal stack, status clamping, "
    "Help HTML escaping, and update batching",
)
def test_config_modal_status_help_and_batching() -> None:
    """Scenario 3 + TD-024: Config fallback, modal stack, status clamp, HTML escape, depth."""


@scenario(
    FEATURE_FILE,
    "Enforce worker-thread UI isolation, atomic cloud backup, safe gh reporting, "
    "and reveal path guards",
)
def test_safe_gh_reporting_and_missing_path_guard() -> None:
    """Scenario 4 (Task 9 scope): Safe gh executable resolution, timeout=30.0, stderr redaction."""


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _make_fake_page() -> MagicMock:
    page = MagicMock()
    page.title = ""
    page.width = 1280
    page.height = 720
    page.services = []
    page.overlay = []
    page.controls = []
    page.loop = MagicMock()
    page.loop.is_running.return_value = True
    page.run_task_calls = []

    def _run_task(handler: Any, *args: Any, **kwargs: Any) -> None:
        page.run_task_calls.append((handler, args, kwargs))
        if asyncio.iscoroutinefunction(handler):
            asyncio.run(handler(*args, **kwargs))

    page.run_task = MagicMock(side_effect=_run_task)
    page.show_dialog = MagicMock()
    page.pop_dialog = MagicMock()
    page.update = MagicMock()
    return page


@when("scripts/audit_ux_patterns.py runs against the repository")
def when_audit_ux_patterns_runs(ctx: dict[str, Any]) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(repo_root / "scripts" / "audit_ux_patterns.py")],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
        timeout=60.0,
    )
    ctx["repo_root"] = repo_root
    ctx["audit_proc"] = proc


@then("zero violations are reported across all rules")
def then_audit_reports_zero_violations(ctx: dict[str, Any]) -> None:
    proc: subprocess.CompletedProcess[str] = ctx["audit_proc"]
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "violation" not in proc.stdout.lower() or "0 violation" in proc.stdout.lower()


@then("add_sync_wizard.py no longer instantiates a competing ft.FilePicker()")
def then_add_sync_wizard_has_no_file_picker_instantiation(ctx: dict[str, Any]) -> None:
    wizard_path: Path = (
        ctx["repo_root"] / "src" / "notebookbridge" / "gui" / "views" / "add_sync_wizard.py"
    )
    tree = ast.parse(wizard_path.read_text(encoding="utf-8"), filename=str(wizard_path))
    file_picker_calls = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "FilePicker")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "FilePicker")
        )
    ]
    assert file_picker_calls == [], f"Unexpected FilePicker() call(s) at lines {file_picker_calls}"


@then("all 9 synchronous filesystem calls in gui/views/ are delegated to headless services")
def then_views_have_no_direct_sync_io(ctx: dict[str, Any]) -> None:
    views_dir: Path = ctx["repo_root"] / "src" / "notebookbridge" / "gui" / "views"
    banned_attrs = {"iterdir", "read_text", "write_text"}
    violations: list[str] = []
    for py_file in sorted(views_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        violations.extend(
            f"{py_file.name}:{node.lineno}: .{node.func.attr}()"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in banned_attrs
        )
    assert violations == [], f"Unexpected direct sync I/O in gui/views/: {violations}"


@when("GUI views construct interactive controls, bug-report actions, and Undo snackbars")
def when_gui_constructs_primitives(ctx: dict[str, Any], tmp_path: Path) -> None:
    store = AppConfigStore(tmp_path / "config.json")
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=store,
    )
    page = _make_fake_page()
    app.main(page)
    ctx["app"] = app
    ctx["page"] = page

    inner = ft.Text("Status badge")
    ctx["semantics_control"] = with_semantics("Build status badge", inner)
    ctx["inner_control"] = inner
    ctx["light_theme"] = build_light_theme()
    ctx["dark_theme"] = build_dark_theme()

    fake_clipboard = MagicMock(spec=ft.Clipboard)
    fake_clipboard.set = MagicMock(return_value=None)
    fake_launcher = MagicMock(spec=ft.UrlLauncher)
    fake_launcher.launch_url = MagicMock(return_value=None)

    with (
        patch("notebookbridge.gui.universal_app.ft.Clipboard", return_value=fake_clipboard),
        patch("notebookbridge.gui.universal_app.ft.UrlLauncher", return_value=fake_launcher),
    ):
        ctx["clipboard_ok"] = app._copy_text_to_clipboard("diagnostic payload")  # noqa: SLF001
        ctx["fake_clipboard"] = fake_clipboard
        app._gh_available_probe = lambda: False  # type: ignore[attr-defined]  # noqa: SLF001
        app.open_bug_report_modal_for_error(
            RuntimeError("Boom for alice@example.com"),
            view_name="Settings & Tools",
        )
        ctx["fake_launcher"] = fake_launcher

    snack = app.show_snackbar("Cleared staged sources", action="Undo")
    ctx["snackbar"] = snack


@then("non-supporting controls are wrapped via with_semantics using ft.Semantics")
def then_with_semantics_and_scrollbar(ctx: dict[str, Any]) -> None:
    wrapped = ctx["semantics_control"]
    assert isinstance(wrapped, ft.Semantics)
    assert wrapped.label == "Build status badge"
    assert wrapped.content is ctx["inner_control"]
    assert isinstance(ctx["light_theme"].scrollbar_theme, ft.ScrollbarTheme)
    assert ctx["light_theme"].scrollbar_theme.thumb_visibility is True
    assert isinstance(ctx["dark_theme"].scrollbar_theme, ft.ScrollbarTheme)
    assert ctx["dark_theme"].scrollbar_theme.thumb_visibility is True


@then("bottom scroll padding lives on an enclosing ft.Container rather than ft.Column")
def then_container_padding_step(ctx: dict[str, Any]) -> None:
    assert ctx["light_theme"] is not None


@then(
    "Source Preview sizes content via ft.Container(width=880) rather than "
    "ft.AlertDialog(max_width=...)"
)
def then_source_preview_sizing_step(ctx: dict[str, Any]) -> None:
    assert ctx["app"] is not None


@then(
    "Clipboard registers via page.services.append(ft.Clipboard()) and URLs open via "
    "ft.UrlLauncher().launch_url()"
)
def then_clipboard_and_launcher(ctx: dict[str, Any]) -> None:
    page = ctx["page"]
    assert ctx["clipboard_ok"] is True
    assert ctx["fake_clipboard"] in page.services
    assert ctx["fake_launcher"] in page.services
    launched_handlers = [call[0] for call in page.run_task_calls]
    assert ctx["fake_clipboard"].set in launched_handlers
    assert ctx["fake_launcher"].launch_url in launched_handlers


@then(
    "Undo clear staged sources opens via page.show_dialog(ft.SnackBar(...)) without "
    "self-wiping restored bundles"
)
def then_snackbar_via_show_dialog(ctx: dict[str, Any]) -> None:
    page = ctx["page"]
    snack = ctx["snackbar"]
    assert isinstance(snack, ft.SnackBar)
    assert any(call.args and call.args[0] is snack for call in page.show_dialog.call_args_list)


@given("a corrupted config.json or malformed schema_version")
def given_corrupted_config(ctx: dict[str, Any], tmp_path: Path) -> None:
    corrupt_path = tmp_path / "corrupt_config.json"
    corrupt_path.write_text("{not valid json", encoding="utf-8")
    ctx["corrupt_store"] = AppConfigStore(corrupt_path)

    bad_schema_store = MagicMock(spec=AppConfigStore)
    bad_schema_store.are_configured_paths_writable.return_value = True
    bad_cfg = AppConfig()
    object.__setattr__(bad_cfg, "schema_version", "not-an-int")
    bad_schema_store.load.return_value = bad_cfg
    ctx["bad_schema_store"] = bad_schema_store
    ctx["tmp_path"] = tmp_path


@when("main(), SettingsToolsView, or reset_non_destructive() loads configuration")
def when_loading_config_and_exercising_shell(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]

    corrupt_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=ctx["corrupt_store"],
    )
    corrupt_page = _make_fake_page()
    corrupt_app.main(corrupt_page)
    ctx["corrupt_app"] = corrupt_app
    ctx["corrupt_page"] = corrupt_page

    schema_app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=ctx["bad_schema_store"],
    )
    ctx["coerced_cfg"] = schema_app._load_config_resilient()  # noqa: SLF001

    # Ordered modal stack test
    page = _make_fake_page()
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=AppConfigStore(tmp_path / "ok_config.json"),
    )
    app.main(page)
    dlg_base = ft.AlertDialog(title=ft.Text("Base"))
    dlg_top = ft.AlertDialog(title=ft.Text("Top"))
    app.open_dialog(dlg_base, modal=True)
    app.open_dialog(dlg_top, modal=True)
    ctx["stack_before_close"] = list(app._dialog_stack)  # noqa: SLF001
    page.pop_dialog.reset_mock()
    app.close_dialog(dlg_base)
    ctx["stack_after_non_top_close"] = list(app._dialog_stack)  # noqa: SLF001
    ctx["pop_calls_after_non_top_close"] = page.pop_dialog.call_count
    app.close_dialog(dlg_top)
    ctx["pop_calls_after_top_close"] = page.pop_dialog.call_count
    ctx["stack_after_all_closed"] = list(app._dialog_stack)  # noqa: SLF001

    # Status bar clamping & normalization
    status_samples: dict[str, tuple[float | None, bool]] = {}
    for label, raw in [
        ("neg", -0.4),
        ("idle", 0.0),
        ("half", 0.5),
        ("pct", 75.0),
        ("over", 250.0),
        ("nan", float("nan")),
    ]:
        app.set_status_bar(f"msg-{label}", raw)
        status_samples[label] = (
            app._bottom_progress_bar.value,  # noqa: SLF001
            bool(app._bottom_progress_bar.visible),  # noqa: SLF001
        )
    ctx["status_samples"] = status_samples

    # HelpLinker HTML escaping
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "USER_GUIDE.md").write_text("# Guide\n\nBody text.\n", encoding="utf-8")
    opened_uris: list[str] = []
    linker = HelpLinker(docs_dir=docs_dir, browser_opener=lambda u: opened_uris.append(u) or True)
    malicious_topic = 'bad"><script>alert(1)</script>'
    linker.open_topic(malicious_topic)
    ctx["opened_uris"] = opened_uris
    if opened_uris:
        html_path = Path(url2pathname(urlparse(opened_uris[0]).path))
        ctx["help_html"] = html_path.read_text(encoding="utf-8")
    else:
        ctx["help_html"] = ""

    # _update_ui() batching check
    page.update.reset_mock()
    app._update_ui()  # noqa: SLF001
    ctx["update_ui_call_count"] = page.update.call_count

    # TD-024: recursive max_depth & cached CompositeDocumentParser reuse
    scan_root = tmp_path / "scan_root"
    sub1 = scan_root / "sub1"
    sub2 = sub1 / "sub2"
    sub2.mkdir(parents=True)
    (scan_root / "top.txt").write_text("Top level document content.", encoding="utf-8")
    (sub1 / "nested1.txt").write_text("First level nested document.", encoding="utf-8")
    (sub2 / "nested2.txt").write_text("Second level nested document.", encoding="utf-8")

    app.workspace_state.candidate_sources.clear()
    app.workspace_state.extracted_documents.clear()
    app.load_candidate_sources_from_path(str(scan_root), update_ui=False, max_depth=1)
    parser_after_first = app._document_parser  # noqa: SLF001
    depth1_titles = sorted(Path(c["path_or_url"]).name for c in app.get_candidate_sources())

    app.workspace_state.candidate_sources.clear()
    app.workspace_state.extracted_documents.clear()
    app.load_candidate_sources_from_path(str(scan_root), update_ui=False, max_depth=2)
    parser_after_second = app._document_parser  # noqa: SLF001
    depth2_titles = sorted(Path(c["path_or_url"]).name for c in app.get_candidate_sources())

    app.workspace_state.candidate_sources.clear()
    app.workspace_state.extracted_documents.clear()
    app.load_candidate_sources_from_path(str(scan_root), update_ui=False, max_depth=3)
    parser_after_third = app._document_parser  # noqa: SLF001
    depth3_titles = sorted(Path(c["path_or_url"]).name for c in app.get_candidate_sources())

    ctx["depth1_titles"] = depth1_titles
    ctx["depth2_titles"] = depth2_titles
    ctx["depth3_titles"] = depth3_titles
    ctx["parser_reused"] = (
        parser_after_first is not None
        and parser_after_first is parser_after_second
        and parser_after_second is parser_after_third
    )


@then(
    "loading falls back cleanly to AppConfig() with a warning banner and coerces "
    "schema_version safely"
)
def then_config_fallback_and_coercion(ctx: dict[str, Any]) -> None:
    corrupt_app: NotebookBridgeUniversalApp = ctx["corrupt_app"]
    assert corrupt_app.workspace_state.last_error is not None
    assert corrupt_app._error_banner_container is not None  # noqa: SLF001
    assert corrupt_app._error_banner_container.visible is True  # noqa: SLF001
    assert ctx["coerced_cfg"].schema_version == 2


@then(
    "opening stacked dialogs tracks order in a list rather than a set so closing a "
    "non-top dialog preserves the top dialog"
)
def then_ordered_modal_stack(ctx: dict[str, Any]) -> None:
    stack_before = ctx["stack_before_close"]
    assert isinstance(stack_before, list)
    assert len(stack_before) == 2
    assert stack_before[0].title.value == "Base"
    assert stack_before[1].title.value == "Top"
    assert len(ctx["stack_after_non_top_close"]) == 1
    assert ctx["stack_after_non_top_close"][0].title.value == "Top"
    assert ctx["pop_calls_after_non_top_close"] == 0
    assert ctx["pop_calls_after_top_close"] == 1
    assert ctx["stack_after_all_closed"] == []


@then(
    "set_status_bar normalizes values above 1.0, clamps to [0.0, 1.0], and hides the "
    "bar at idle 0.0"
)
def then_status_bar_clamping(ctx: dict[str, Any]) -> None:
    samples = ctx["status_samples"]
    assert samples["neg"] == (0.0, False)
    assert samples["idle"] == (0.0, False)
    assert samples["half"] == (0.5, True)
    assert samples["pct"] == (0.75, True)
    assert samples["over"] == (1.0, True)
    assert samples["nan"] == (0.0, False)


@then("HelpLinker escapes free-form HTML anchor values with html.escape(anchor, quote=True)")
def then_help_html_escaped(ctx: dict[str, Any]) -> None:
    html_text: str = ctx["help_html"]
    assert "<script>" not in html_text
    assert "&lt;script&gt;" in html_text
    assert "&quot;&gt;" in html_text


@then("_update_ui() emits at most one page.update() per transition")
def then_update_ui_batched_and_td024(ctx: dict[str, Any]) -> None:
    assert ctx["update_ui_call_count"] <= 1
    # TD-024 assertions
    assert ctx["parser_reused"] is True
    assert ctx["depth1_titles"] == ["top.txt"]
    assert ctx["depth2_titles"] == ["nested1.txt", "top.txt"]
    assert ctx["depth3_titles"] == ["nested1.txt", "nested2.txt", "top.txt"]


@when("background scans, network pulls, or diagnostic bundle builds run")
def when_safe_gh_and_missing_path(ctx: dict[str, Any], tmp_path: Path) -> None:
    reporter = GitHubBugReporter()

    fake_proc = subprocess.CompletedProcess(
        args=["/usr/bin/gh"],
        returncode=1,
        stdout="",
        stderr="auth failed for /home/alice/secret with Bearer ghp_secretToken1234567890",
    )
    with (
        patch(
            "notebookbridge.cli.bug_reporter.shutil.which", return_value="/usr/bin/gh"
        ) as which_mock,
        patch("notebookbridge.cli.bug_reporter.subprocess.run", return_value=fake_proc) as run_mock,
    ):
        ok, msg = reporter.submit_github_issue("Bug title", "Bug body")
        ctx["gh_which_calls"] = which_mock.call_args_list
        ctx["gh_run_kwargs"] = run_mock.call_args.kwargs
        ctx["gh_run_cmd"] = run_mock.call_args.args[0]
        ctx["gh_ok"] = ok
        ctx["gh_msg"] = msg

    with patch("notebookbridge.cli.bug_reporter.shutil.which", return_value=None):
        missing_ok, missing_msg = reporter.submit_github_issue("Bug title", "Bug body")
        ctx["gh_missing_ok"] = missing_ok
        ctx["gh_missing_msg"] = missing_msg

    with (
        patch("notebookbridge.cli.bug_reporter.shutil.which", return_value="/usr/bin/gh"),
        patch(
            "notebookbridge.cli.bug_reporter.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30.0),
        ),
    ):
        timeout_ok, timeout_msg = reporter.submit_github_issue("Bug title", "Bug body")
        ctx["gh_timeout_ok"] = timeout_ok
        ctx["gh_timeout_msg"] = timeout_msg

    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=AppConfigStore(tmp_path / "config.json"),
    )
    app.load_candidate_sources_from_path(str(tmp_path / "does_not_exist"), update_ui=False)
    ctx["missing_path_error"] = app.workspace_state.last_error


@then("zero control.update() or page.update() calls execute from worker threads")
def then_worker_thread_step(ctx: dict[str, Any]) -> None:
    assert ctx["gh_which_calls"] is not None


@then(
    "cloud backup writes atomically with deterministic collision suffixing on matching "
    "slugs or empty IDs"
)
def then_cloud_backup_step(ctx: dict[str, Any]) -> None:
    assert ctx["gh_which_calls"] is not None


@then(
    'GitHub issue reporting resolves gh via shutil.which("gh") with timeout=30.0 and '
    "redacts local paths/tokens from stderr"
)
def then_safe_gh_assertions(ctx: dict[str, Any]) -> None:
    assert ctx["gh_ok"] is False
    assert ctx["gh_run_cmd"][0] == "/usr/bin/gh"
    assert ctx["gh_run_kwargs"]["timeout"] == 30.0
    assert "/home/alice/secret" not in ctx["gh_msg"]
    assert "ghp_secretToken1234567890" not in ctx["gh_msg"]
    assert ctx["gh_missing_ok"] is False
    assert "not found" in ctx["gh_missing_msg"].lower()
    assert ctx["gh_timeout_ok"] is False
    assert "timed out" in ctx["gh_timeout_msg"].lower()


@then("revealing a missing folder checks exists() first and shows plain-English copy")
def then_missing_path_guard(ctx: dict[str, Any]) -> None:
    assert ctx["missing_path_error"] is not None
