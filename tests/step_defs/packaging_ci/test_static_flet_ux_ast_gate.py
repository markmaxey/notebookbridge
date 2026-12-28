"""1:1 pytest-bdd steps for static Flet 1.1.4 UX AST gate rules (TD-041 + Cap 38/39)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.audit_ux_patterns import audit_repository

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/packaging_ci/static_flet_ux_ast_gate.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@scenario(
    FEATURE_FILE,
    "Flag Flet layout, progress, threading, FilePicker, sync I/O, and HelpLinker regressions",
)
def test_flag_all_flet_static_antipatterns() -> None:
    """Every expanded static UX/Flet AST rule must report its violation clearly."""


@scenario(
    FEATURE_FILE,
    "Pass a compliant Flet 1.1.4 GUI module set under the latency budget",
)
def test_pass_compliant_flet_gui_under_budget() -> None:
    """A compliant GUI repository must produce zero violations in under 2 seconds."""


@scenario(
    FEATURE_FILE,
    "Flag direct synchronous worker, scan, and discover calls inside _on_* handlers",
)
def test_flag_sync_worker_scan_discover_in_on_handlers() -> None:
    """Direct sync *_worker, scan_*, and discover_* calls inside _on_* must be flagged."""


@scenario(
    FEATURE_FILE,
    "Allow worker, scan, and discover calls dispatched off the UI thread",
)
def test_allow_dispatched_worker_scan_discover_calls() -> None:
    """Calls dispatched via run_background_task, nested _worker, or page.run_task must pass."""


@scenario(
    FEATURE_FILE,
    "Flag transitive UI-thread blocking calls in handlers",
)
def test_flag_transitive_blocking_calls_in_handlers() -> None:
    """Transitive UI-thread paths to blocking sinks must be flagged."""


@scenario(
    FEATURE_FILE,
    "Allow transitive blocking calls crossed via run_background_task",
)
def test_allow_transitive_blocking_calls_via_background_task() -> None:
    """Helpers that cross run_background_task must not trigger transitive blocking violations."""


@scenario(
    FEATURE_FILE,
    "Flag write-only Dropdown, Checkbox, and Switch backing attributes",
)
def test_flag_write_only_control_backing_attrs() -> None:
    """Write-only backing attributes for Dropdown/Checkbox/Switch must be flagged."""


@scenario(
    FEATURE_FILE,
    "Allow Dropdown, Checkbox, and Switch backing attributes read outside UI setup",
)
def test_allow_read_control_backing_attrs() -> None:
    """Control backing attributes read in behavior methods must pass."""


@scenario(
    FEATURE_FILE,
    "Flag nested ListView inside scrollable Column without right-side clearance",
)
def test_flag_nested_listview_without_clearance() -> None:
    """Nested scrollable ListView inside scrollable Column must have right clearance >= 16px."""


@scenario(
    FEATURE_FILE,
    "Allow nested ListView inside scrollable Column with explicit right-side clearance",
)
def test_allow_nested_listview_with_clearance() -> None:
    """Nested scrollable ListView with right padding >= 16px must pass."""


@scenario(
    FEATURE_FILE,
    "Flag bare page.keyboard.type outside tests/e2e/gui/flet_helpers.py",
)
def test_flag_bare_keyboard_type_outside_helpers() -> None:
    """Bare page.keyboard.type() outside flet_helpers.py must be flagged."""


@scenario(
    FEATURE_FILE,
    "Allow page.keyboard.type inside tests/e2e/gui/flet_helpers.py",
)
def test_allow_keyboard_type_inside_helpers() -> None:
    """page.keyboard.type() inside flet_helpers.py must pass."""


@given("a synthetic GUI repository containing every Flet 1.1.4 static anti-pattern")
def given_synthetic_bad_gui_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "bad_repo"
    _write(
        root / "docs" / "HELP_GUI.md",
        "# Help\n\n## Valid Topic\n\nContent.\n",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "help_linker.py",
        """
from enum import Enum, auto

class HelpTopic(Enum):
    VALID = auto()
    BROKEN = auto()

class HelpLinker:
    TOPIC_TARGETS = {
        HelpTopic.VALID: ("HELP_GUI.md", "valid-topic"),
        HelpTopic.BROKEN: ("HELP_GUI.md", "missing-anchor"),
        "valid-topic": ("HELP_GUI.md", "valid-topic"),
    }
""",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "custom_widget.py",
        """
import threading
import flet as ft

class CustomWidget:
    def build(self, page):
        row_wrapped = ft.Row([ft.TextField(label="A", expand=True)], wrap=True)
        row_collapsed = ft.Row([ft.Dropdown(label="B", width=80)])
        col_scroll = ft.Column([ft.Container(expand=True)], scroll=ft.ScrollMode.AUTO)
        bar = ft.ProgressBar()
        picker = ft.FilePicker()
        return [row_wrapped, row_collapsed, col_scroll, bar, picker]

    def _set_status(self, message: str, progress: float | None = None) -> None:
        self._msg = message

    def _spawn(self) -> None:
        threading.Thread(target=self._worker).start()

    def _worker(self) -> None:
        self.page.update()

    def _on_click_io(self, path) -> str:
        return path.read_text(encoding="utf-8")

    def open_missing(self, linker) -> None:
        linker.open_topic("unknown-topic")
""",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "bad_view.py",
        """
from pathlib import Path
from notebookbridge.extractors.parsers import CompositeDocumentParser

def load(folder: Path):
    items = list(folder.iterdir())
    text = (folder / "a.md").read_text(encoding="utf-8")
    (folder / "b.md").write_text(text, encoding="utf-8")
    parser = CompositeDocumentParser()
    return items, parser
""",
    )
    context["root"] = root


@given("a synthetic GUI repository following all Flet 1.1.4 static guardrails")
def given_synthetic_clean_gui_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "clean_repo"
    _write(
        root / "docs" / "HELP_GUI.md",
        "# Help\n\n## Valid Topic\n\nContent.\n",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "help_linker.py",
        """
from enum import Enum, auto

class HelpTopic(Enum):
    VALID = auto()

class HelpLinker:
    TOPIC_TARGETS = {
        HelpTopic.VALID: ("HELP_GUI.md", "valid-topic"),
        "valid-topic": ("HELP_GUI.md", "valid-topic"),
    }
""",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "universal_app.py",
        """
import flet as ft

class App:
    def ensure_picker(self):
        return ft.FilePicker()

    def build(self):
        row_wrap = ft.Row([ft.TextField(label="A", width=220)], wrap=True)
        row_nowarp = ft.Row([ft.Dropdown(label="B", width=160)])
        col_scroll = ft.Column([ft.Container()], scroll=ft.ScrollMode.AUTO)
        bar = ft.ProgressBar(value=0.0)
        return [row_wrap, row_nowarp, col_scroll, bar]

    def _set_status(self, message: str, progress: float = 0.0) -> None:
        self._msg = message

    def _apply_mounted_update(self, ctrl) -> None:
        if getattr(ctrl, "page", None) is not None:
            ctrl.update()
""",
    )
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "clean_view.py",
        """
import flet as ft

def build_view(linker) -> ft.Column:
    linker.open_topic("valid-topic")
    return ft.Column([ft.ProgressBar(value=0)], scroll=ft.ScrollMode.AUTO)
""",
    )
    context["root"] = root


@when("the static UX AST gate audits the synthetic repository")
def when_audit_runs(context: dict[str, Any]) -> None:
    t0 = time.perf_counter()
    context["violations"] = audit_repository(context["root"])
    context["elapsed_s"] = time.perf_counter() - t0


@then("every anti-pattern rule reports an explicit violation with file and line number")
def then_every_rule_reported(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    expected_fragments = (
        "expand=True on ft.TextField inside ft.Row(wrap=True)",
        "ft.Dropdown inside non-wrapping ft.Row requires expand=True or explicit width>=120",
        "expand=True on child inside scrollable ft.Column",
        "ft.ProgressBar() must specify explicit value=0 or value=0.0",
        "status helper '_set_status' defaults progress=None",
        "ft.FilePicker() must only be instantiated in universal_app.py",
        "direct 'self.page.update()' in threaded context '_worker'",
        "synchronous 'read_text()' I/O banned in UI-thread handler '_on_click_io'",
        "synchronous 'iterdir()' I/O banned in gui/views/",
        "synchronous 'write_text()' I/O banned in gui/views/",
        "CompositeDocumentParser",
        "anchor '#missing-anchor' not found in 'docs/HELP_GUI.md'",
        "HelpLinker topic 'unknown-topic' not registered in HelpLinker.TOPIC_TARGETS",
    )
    for fragment in expected_fragments:
        assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"


@given(
    "a synthetic GUI repository with direct sync worker, scan, and discover calls in _on_* handlers"
)
def given_synthetic_sync_handler_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "sync_handler_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "bad_handlers.py",
        """
class BadView:
    def _on_scan_clicked(self, path) -> None:
        self._scan_files_worker(path)

    def _on_folder_picked(self, path) -> None:
        scan_local_folder(path)

    def _on_discover_clicked(self) -> None:
        discover_resources()

    def _on_eager_dispatch(self, path) -> None:
        self.coordinator.run_background_task(self._scan_files_worker(path))

    async def _on_async_sync_call(self) -> None:
        self.discover_items()
""",
    )
    context["root"] = root


@given(
    "a synthetic GUI repository dispatching worker, scan, and discover calls via background helpers"
)
def given_synthetic_dispatched_handler_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "dispatched_handler_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "good_handlers.py",
        """
class GoodView:
    def _on_scan_clicked(self, path) -> None:
        self.coordinator.run_background_task(self._scan_files_worker, path)

    def _on_nested_worker_clicked(self, path) -> None:
        def _worker():
            self._scan_files_worker(path)
            scan_local_folder(path)
            discover_resources()

        self.coordinator.run_background_task(_worker)

    def _on_page_run_task_clicked(self, path) -> None:
        self.page.run_task(self._scan_files_worker, path)

    def _on_lambda_dispatch_clicked(self) -> None:
        self.coordinator.run_background_task(lambda: discover_resources())

    def _scan_files_worker(self, path) -> None:
        scan_local_folder(path)
""",
    )
    context["root"] = root


@then("every direct sync worker, scan, and discover call in _on_* handlers is flagged")
def then_sync_handler_calls_flagged(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    expected_fragments = (
        "synchronous '_scan_files_worker()' call in UI-thread handler '_on_scan_clicked'",
        "synchronous 'scan_local_folder()' call in UI-thread handler '_on_folder_picked'",
        "synchronous 'discover_resources()' call in UI-thread handler '_on_discover_clicked'",
        "synchronous '_scan_files_worker()' call in UI-thread handler '_on_eager_dispatch'",
        "synchronous 'discover_items()' call in UI-thread handler '_on_async_sync_call'",
    )
    for fragment in expected_fragments:
        assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"


@then("zero violations are reported in under 2 seconds")
def then_zero_violations_fast(context: dict[str, Any]) -> None:
    assert context["violations"] == [], f"Unexpected violations: {context['violations']}"
    assert context["elapsed_s"] < 2.0, f"AST gate too slow: {context['elapsed_s']:.3f}s"


@given("a synthetic GUI repository where _on_* handlers transitively reach blocking calls")
def given_synthetic_transitive_blocking_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "transitive_blocking_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "bad_transitive.py",
        """
class BadTransitiveView:
    def _on_login_clicked(self) -> None:
        self._start_login()

    def _start_login(self) -> None:
        self._open_browser()

    def _open_browser(self) -> None:
        sync_playwright().start()

    def _on_run_clicked(self) -> None:
        self._launch_pipeline()

    def _launch_pipeline(self) -> None:
        execute_target_pipeline()

    def _on_sync_clicked(self) -> None:
        self._delegate_sync()

    def _delegate_sync(self) -> None:
        self._sync_worker()

    def _sync_worker(self) -> None:
        pass
""",
    )
    context["root"] = root


@given("a synthetic GUI repository dispatching blocking calls via run_background_task")
def given_synthetic_transitive_safe_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "transitive_safe_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "good_transitive.py",
        """
class GoodTransitiveView:
    def _on_login_clicked(self) -> None:
        self._start_login()

    def _start_login(self) -> None:
        self.coordinator.run_background_task(self._open_browser)

    def _open_browser(self) -> None:
        sync_playwright().start()

    def _on_run_clicked(self) -> None:
        self._launch_pipeline()

    def _launch_pipeline(self) -> None:
        self.coordinator.run_background_task(execute_target_pipeline)

    def _on_sync_clicked(self) -> None:
        self._delegate_sync()

    def _delegate_sync(self) -> None:
        self.coordinator.run_background_task(self._sync_worker)

    def _sync_worker(self) -> None:
        pass
""",
    )
    context["root"] = root


@then("every transitive blocking call chain from _on_* handlers is flagged")
def then_transitive_blocking_flagged(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    expected_fragments = (
        (
            "transitive blocking call 'sync_playwright()' reached from UI-thread handler "
            "'_on_login_clicked'"
        ),
        (
            "transitive blocking call 'execute_target_pipeline()' reached from UI-thread handler "
            "'_on_run_clicked'"
        ),
        (
            "transitive blocking call '_sync_worker()' reached from UI-thread handler "
            "'_on_sync_clicked'"
        ),
    )
    for fragment in expected_fragments:
        assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"


@given(
    "a synthetic GUI repository with write-only Dropdown, Checkbox, and Switch backing attributes"
)
def given_synthetic_write_only_controls_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "write_only_controls_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "write_only_view.py",
        """
import flet as ft

class WriteOnlyView:
    def __init__(self) -> None:
        self.unused_mode = "fast"
        self.unused_enabled = False
        self.unused_toggle = True
        self._mode_dd = ft.Dropdown(value=self.unused_mode, on_change=self._on_mode_changed)
        self._enabled_chk = ft.Checkbox(
            value=self.unused_enabled,
            on_change=self._on_enabled_changed,
        )
        self._toggle_sw = ft.Switch(value=self.unused_toggle, on_change=self._on_toggle_changed)

    def _on_mode_changed(self, e) -> None:
        self.unused_mode = str(e.control.value or "fast")

    def _on_enabled_changed(self, e) -> None:
        self.unused_enabled = bool(e.control.value)

    def _on_toggle_changed(self, e) -> None:
        self.unused_toggle = bool(e.control.value)
""",
    )
    context["root"] = root


@given("a synthetic GUI repository where control backing attributes are read in behavior methods")
def given_synthetic_read_controls_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "read_controls_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "read_controls_view.py",
        """
import flet as ft

class ReadControlsView:
    def __init__(self) -> None:
        self.mode = "fast"
        self.enabled = False
        self._mode_dd = ft.Dropdown(value=self.mode, on_change=self._on_mode_changed)
        self._enabled_chk = ft.Checkbox(value=self.enabled, on_change=self._on_enabled_changed)

    def _on_mode_changed(self, e) -> None:
        self.mode = str(e.control.value or "fast")

    def _on_enabled_changed(self, e) -> None:
        self.enabled = bool(e.control.value)

    def run_export(self) -> tuple[str, bool]:
        return self.mode, self.enabled
""",
    )
    context["root"] = root


@then("every write-only control backing attribute is flagged")
def then_write_only_controls_flagged(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    for attr in ("unused_mode", "unused_enabled", "unused_toggle"):
        fragment = f"write-only control backing attribute 'self.{attr}'"
        assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"


@given(
    "a synthetic GUI repository with a scrollable ListView inside a scrollable Column "
    "lacking right margin"
)
def given_synthetic_nested_scroll_bad_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "nested_scroll_bad_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "nested_bad.py",
        """
import flet as ft

def build() -> ft.Column:
    return ft.Column(
        controls=[
            ft.ListView(scroll=ft.ScrollMode.AUTO, controls=[]),
        ],
        scroll=ft.ScrollMode.AUTO,
    )
""",
    )
    context["root"] = root


@given(
    "a synthetic GUI repository with a scrollable ListView inside a scrollable Column "
    "having right padding"
)
def given_synthetic_nested_scroll_good_repo(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "nested_scroll_good_repo"
    _write(
        root / "src" / "notebookbridge" / "gui" / "views" / "nested_good.py",
        """
import flet as ft

def build() -> ft.Column:
    return ft.Column(
        controls=[
            ft.ListView(
                scroll=ft.ScrollMode.AUTO,
                padding=ft.Padding.only(right=16),
                controls=[],
            ),
        ],
        scroll=ft.ScrollMode.AUTO,
    )
""",
    )
    context["root"] = root


@then("the nested ListView clearance violation is flagged")
def then_nested_listview_clearance_flagged(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    fragment = "nested ft.ListView inside scrollable ft.Column lacks right-side clearance"
    assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"


@given("a synthetic E2E repository calling page.keyboard.type outside flet_helpers.py")
def given_synthetic_e2e_bad_keyboard_type(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "e2e_bad_keyboard_repo"
    _write(
        root / "tests" / "e2e" / "gui" / "test_bad_typing.py",
        """
def fill_field(page) -> None:
    page.keyboard.type("hello")
""",
    )
    context["root"] = root


@given("a synthetic E2E repository calling page.keyboard.type only inside flet_helpers.py")
def given_synthetic_e2e_good_keyboard_type(context: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "e2e_good_keyboard_repo"
    _write(
        root / "tests" / "e2e" / "gui" / "flet_helpers.py",
        """
def fill_field(page, value: str) -> None:
    page.keyboard.type(value, delay=10)
""",
    )
    context["root"] = root


@then("the bare page.keyboard.type violation is flagged")
def then_bare_keyboard_type_flagged(context: dict[str, Any]) -> None:
    joined = "\n".join(context["violations"])
    fragment = "banned bare 'page.keyboard.type()' outside tests/e2e/gui/flet_helpers.py"
    assert fragment in joined, f"Missing expected violation fragment {fragment!r} in:\n{joined}"
