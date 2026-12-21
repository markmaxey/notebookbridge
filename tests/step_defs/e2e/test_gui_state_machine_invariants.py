"""BDD step definitions running a fast Hypothesis RuleBasedStateMachine over the 5 GUI views."""

from __future__ import annotations

from typing import Any

import flet as ft
import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

_ALL_VIEWS: tuple[str, ...] = (
    UseCaseDestination.ADD_SYNC_SOURCES.value,
    UseCaseDestination.SOURCE_LIBRARY.value,
    UseCaseDestination.COMPACT_NOTEBOOK.value,
    UseCaseDestination.MERGE_NOTEBOOKS.value,
    UseCaseDestination.SETTINGS_TOOLS.value,
)
_SOURCE_PANELS: tuple[str, ...] = ("files", "web", "email", "media", "bookmarks", "text")
_NOTEBOOKS: tuple[str, ...] = ("Notebook Alpha", "Notebook Beta", "Research Notes")


def _iter_progress_bars(app: NotebookBridgeUniversalApp) -> list[ft.ProgressBar]:
    bars: list[ft.ProgressBar] = []
    bottom_bar = getattr(app, "_bottom_progress_bar", None)
    if isinstance(bottom_bar, ft.ProgressBar):
        bars.append(bottom_bar)
    for ctrl in app._cached_views.values():  # noqa: SLF001
        for attr in ("_progress_bar", "progress_bar"):
            candidate = getattr(ctrl, attr, None)
            if isinstance(candidate, ft.ProgressBar):
                bars.append(candidate)
    return bars


class _GuiInvariantStateMachine(RuleBasedStateMachine):
    """Randomized state-machine exercising NotebookBridge's 5 views and 3-screen wizard."""

    def __init__(self) -> None:
        super().__init__()
        self.app = NotebookBridgeUniversalApp(
            form_factor="DESKTOP", headless=True, target_gateway=None
        )
        self.app.workspace_state.auth_required = False
        self.app._bottom_progress_bar = ft.ProgressBar(value=0.0)  # noqa: SLF001
        self.app._bottom_status_text = ft.Text("Idle")  # noqa: SLF001
        self.is_busy = False
        self.controller_ids: dict[str, int] = {}
        for view_name in _ALL_VIEWS:
            ctrl = self.app._get_or_create_view_controller(view_name)  # noqa: SLF001
            self.controller_ids[view_name] = id(ctrl)
            self.app._active_view = view_name  # noqa: SLF001
            _ = self.app._build_active_view_content()  # noqa: SLF001
        self.app._active_view = UseCaseDestination.ADD_SYNC_SOURCES.value  # noqa: SLF001

    @rule(view_name=st.sampled_from(_ALL_VIEWS))
    def switch_view(self, view_name: str) -> None:
        self.app.navigate_to_view(view_name)

    @rule(panel=st.sampled_from(_SOURCE_PANELS))
    def switch_source_panel(self, panel: str) -> None:
        self.app.workspace_state.active_source_panel = panel
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.invalidate_compaction()

    @rule(
        text=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "Zs")),
            min_size=1,
            max_size=24,
        )
    )
    def type_inline_text(self, text: str) -> None:
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        if hasattr(wizard, "_text_input_field"):
            wizard._text_input_field.value = text  # noqa: SLF001

    @rule(count=st.integers(min_value=1, max_value=3))
    def stage_candidate_files(self, count: int) -> None:
        items = [
            {
                "id": f"fuzz_{i}",
                "title": f"Fuzz Source {i}",
                "file_type": "text",
                "word_count": 20 * (i + 1),
                "selected": True,
                "is_mock": False,
                "path_or_url": f"/fuzz/source_{i}.md",
                "content": f"Full content for fuzz source {i}.",
                "content_preview": f"Full content for fuzz source {i}.",
            }
            for i in range(count)
        ]
        self.app.workspace_state.merge_candidates(items)
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.invalidate_compaction()

    @rule(progress=st.floats(min_value=0.05, max_value=0.95, allow_nan=False, allow_infinity=False))
    def trigger_background_tick(self, progress: float) -> None:
        self.is_busy = True
        self.app.set_status_bar("Crawling sources...", progress=progress)

    @rule()
    def finish_or_cancel_background(self) -> None:
        self.is_busy = False
        self.app.set_status_bar("Idle", progress=0.0)

    @rule(step=st.integers(min_value=1, max_value=3))
    def switch_wizard_step(self, step: int) -> None:
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.go_to_step(step)

    @rule(notebook=st.sampled_from(_NOTEBOOKS))
    def switch_target_notebook(self, notebook: str) -> None:
        self.app.workspace_state.switch_notebook(notebook)
        self.app.set_active_notebook(notebook)
        compact = self.app._cached_views[UseCaseDestination.COMPACT_NOTEBOOK.value]  # noqa: SLF001
        if hasattr(compact, "confirm_replace_checkbox"):
            compact.confirm_replace_checkbox.value = False
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.invalidate_compaction()

    @rule(checked=st.booleans())
    def toggle_overwrite_confirmation(self, *, checked: bool) -> None:
        compact = self.app._cached_views[UseCaseDestination.COMPACT_NOTEBOOK.value]  # noqa: SLF001
        if hasattr(compact, "confirm_replace_checkbox"):
            compact.confirm_replace_checkbox.value = checked

    @rule(message=st.sampled_from(["Simulated timeout", "Missing path", "Rate limit"]))
    def simulate_error(self, message: str) -> None:
        self.is_busy = False
        self.app._report_error(RuntimeError(message))  # noqa: SLF001
        self.app.set_status_bar(f"Error: {message}", progress=0.0)

    @rule()
    def clear_error(self) -> None:
        self.app._clear_error_banner()  # noqa: SLF001

    @rule(theme=st.sampled_from(["Light", "Dark"]))
    def switch_theme_mode(self, theme: str) -> None:
        self.app.apply_theme_mode(theme)

    @invariant()
    def idle_progress_bars_are_zero_not_none(self) -> None:
        if not self.is_busy:
            for bar in _iter_progress_bars(self.app):
                assert bar.value == 0.0, (
                    f"Expected idle ProgressBar.value == 0.0, got {bar.value!r}"
                )

    @invariant()
    def wizard_step2_next_button_matches_verification_guard(self) -> None:
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        assert wizard._next_to_step3_btn.disabled == (not wizard.can_proceed_from_step2())  # noqa: SLF001

    @invariant()
    def cached_view_controllers_are_never_reconstructed(self) -> None:
        for view_name, original_id in self.controller_ids.items():
            current = self.app._cached_views.get(view_name)  # noqa: SLF001
            assert current is not None, f"Cached view missing: {view_name}"
            assert id(current) == original_id, (
                f"View controller reconstructed for {view_name}: {original_id} -> {id(current)}"
            )


@pytest.fixture
def context() -> dict[str, Any]:
    """Provide isolated per-scenario state dictionary."""
    return {}


@scenario(
    "../../features/e2e/gui_state_machine_invariants.feature",
    "Randomized event sequences across all 5 views preserve idle, reset, and focus invariants",
)
def test_gui_state_machine_invariants() -> None:
    """Run fast offline Hypothesis stateful fuzzing over all 5 GUI views."""


@given("a headless NotebookBridgeUniversalApp mounted with all 5 primary views")
def given_headless_app(context: dict[str, Any]) -> None:
    context["state_machine_cls"] = _GuiInvariantStateMachine


@when("a Hypothesis RuleBasedStateMachine fires randomized user and background events")
def when_run_state_machine(context: dict[str, Any]) -> None:
    cls = context["state_machine_cls"]
    run_state_machine_as_test(
        cls,
        settings=settings(max_examples=20, stateful_step_count=15, deadline=None),
    )
    context["passed"] = True


@then("every step preserves idle progress bar, reset coupling, and cached view identity invariants")
def then_invariants_preserved(context: dict[str, Any]) -> None:
    assert context.get("passed") is True
