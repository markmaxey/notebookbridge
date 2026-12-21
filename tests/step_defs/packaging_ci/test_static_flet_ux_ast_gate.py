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


@then("zero violations are reported in under 2 seconds")
def then_zero_violations_fast(context: dict[str, Any]) -> None:
    assert context["violations"] == [], f"Unexpected violations: {context['violations']}"
    assert context["elapsed_s"] < 2.0, f"AST gate too slow: {context['elapsed_s']:.3f}s"
