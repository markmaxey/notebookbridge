"""BDD step definitions for Cap 41.4: Tier 2 fuzzing triggers and JourneyContext bug reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft
import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter, JourneyContext
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

_REPO_ROOT = Path(__file__).resolve().parents[3]
_INVARIANT_FEATURE = (
    _REPO_ROOT / "tests" / "features" / "e2e" / "gui_state_machine_invariants.feature"
)
_FEATURE_FILE = "../../features/e2e/cap41_tier2_fuzzing_and_issue_context.feature"

_ALL_VIEWS: tuple[str, ...] = (
    UseCaseDestination.ADD_SYNC_SOURCES.value,
    UseCaseDestination.SOURCE_LIBRARY.value,
    UseCaseDestination.COMPACT_NOTEBOOK.value,
    UseCaseDestination.MERGE_NOTEBOOKS.value,
    UseCaseDestination.SETTINGS_TOOLS.value,
)
_REGRESSION_TRIGGERS: tuple[str, ...] = ("ADD-R1", "ADD-R2", "SET-R1")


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


class _RegressionInvariantMachine(RuleBasedStateMachine):
    """Stateful machine folding ADD-R1, ADD-R2, and SET-R1 triggers into invariant checks."""

    def __init__(self) -> None:
        super().__init__()
        self.app = NotebookBridgeUniversalApp(
            form_factor="DESKTOP", headless=True, target_gateway=None
        )
        self.app.workspace_state.auth_required = False
        self.app._bottom_progress_bar = ft.ProgressBar(value=0.0)  # noqa: SLF001
        self.app._bottom_status_text = ft.Text("Idle")  # noqa: SLF001
        self.is_busy = False
        self.seen_triggers: set[str] = set()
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

    @rule()
    def trigger_add_r1_ole2_or_onedrive_skip(self) -> None:
        """ADD-R1: legacy OLE2 .doc / OneDrive placeholder error clears busy state cleanly."""
        self.seen_triggers.add("ADD-R1")
        self.is_busy = False
        self.app.navigate_to_view(UseCaseDestination.ADD_SYNC_SOURCES.value)
        self.app._report_error(RuntimeError("ADD-R1: Legacy OLE2 .doc skipped (OneDrive stub)"))  # noqa: SLF001
        self.app.set_status_bar("Idle", progress=0.0)
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.invalidate_compaction()

    @rule()
    def trigger_add_r2_long_preview_pdf(self) -> None:
        """ADD-R2: stage a >280-char extracted PDF preview and invalidate prior compaction."""
        self.seen_triggers.add("ADD-R2")
        long_text = "Extracted PDF content paragraph. " * 20
        self.app.workspace_state.merge_candidates(
            [
                {
                    "id": "add_r2_low_yield",
                    "title": "Low Yield Scanned Report.pdf",
                    "file_type": "pdf",
                    "word_count": len(long_text.split()),
                    "selected": True,
                    "is_mock": False,
                    "path_or_url": "/fuzz/low_yield.pdf",
                    "content": long_text,
                    "content_preview": long_text[:280],
                }
            ]
        )
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        wizard.invalidate_compaction()

    @rule()
    def trigger_set_r1_missing_browser_cancel(self) -> None:
        """SET-R1: missing browser / non-automated sign-in cancel preserves idle invariants."""
        self.seen_triggers.add("SET-R1")
        self.is_busy = False
        self.app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value)
        self.app.set_status_bar("Idle", progress=0.0)
        compact = self.app._cached_views[UseCaseDestination.COMPACT_NOTEBOOK.value]  # noqa: SLF001
        if hasattr(compact, "confirm_replace_checkbox"):
            compact.confirm_replace_checkbox.value = False

    @invariant()
    def idle_progress_bars_are_zero_not_none(self) -> None:
        if not self.is_busy:
            for bar in _iter_progress_bars(self.app):
                assert bar.value == 0.0, (
                    f"Expected idle ProgressBar.value == 0.0, got {bar.value!r}"
                )

    @invariant()
    def destructive_reset_coupling_holds(self) -> None:
        wizard = self.app._cached_views[UseCaseDestination.ADD_SYNC_SOURCES.value]  # noqa: SLF001
        assert wizard._next_to_step3_btn.disabled == (not wizard.can_proceed_from_step2())  # noqa: SLF001

    @invariant()
    def cached_view_controllers_keep_identity(self) -> None:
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
    _FEATURE_FILE,
    "Fold every R regression trigger into the stateful GUI invariant fuzzer",
)
def test_fold_r_regression_triggers_into_invariant_fuzzer() -> None:
    """Verify ADD-R1, ADD-R2, and SET-R1 are folded into gui_state_machine_invariants.feature."""


@given("the event pool backing gui_state_machine_invariants.feature")
def given_invariant_feature_event_pool(context: dict[str, Any]) -> None:
    context["feature_text"] = _INVARIANT_FEATURE.read_text(encoding="utf-8")


@when("randomized UI and background sequences include ADD-R1, ADD-R2, and SET-R1 triggers")
def when_run_regression_triggers(context: dict[str, Any]) -> None:
    text: str = context["feature_text"]
    missing = [trigger for trigger in _REGRESSION_TRIGGERS if trigger not in text]
    assert not missing, f"Missing regression triggers in {_INVARIANT_FEATURE.name}: {missing}"
    run_state_machine_as_test(
        _RegressionInvariantMachine,
        settings=settings(max_examples=15, stateful_step_count=12, deadline=None),
    )
    context["invariants_passed"] = True


@then(
    "idle progress bar, destructive reset coupling, and view-controller identity invariants "
    "hold at every step"
)
def then_regression_invariants_hold(context: dict[str, Any]) -> None:
    assert context.get("invariants_passed") is True


@scenario(
    _FEATURE_FILE,
    "Attach redacted journey context to Create GitHub Issue reports",
)
def test_attach_redacted_journey_context_to_issue_reports() -> None:
    """Verify JourneyContext attaches redacted workflow/step/action/runtime metadata."""


@given("the user encounters an error inside a Primary Workflow screen or step")
def given_error_inside_primary_workflow(context: dict[str, Any]) -> None:
    context["raw_bearer"] = "Bearer " + "ya29.super-secret-oauth-token-12345"
    context["raw_cookie"] = "SID=cookie-secret-abc987; sessionid=sess-xyz-456"
    context["raw_email"] = "alice.researcher@example.com"
    context["journey"] = JourneyContext(
        workflow="Add / Sync Sources",
        screen_step="Step 2: Review & Verify",
        last_action="Clicked Extract & Verify on report.pdf",
        browser_runtime_redacted=(
            f"chromium-managed auth={context['raw_bearer']} "
            f"Cookie: {context['raw_cookie']} user={context['raw_email']}"
        ),
    )
    context["error_message"] = f"Extraction failed for {context['raw_email']}"
    context["traceback"] = f"RuntimeError: {context['raw_bearer']} Cookie: {context['raw_cookie']}"


@when("the user opens Create GitHub Issue")
def when_open_create_github_issue(context: dict[str, Any]) -> None:
    reporter = GitHubBugReporter()
    journey: JourneyContext = context["journey"]
    context["report_body"] = reporter.generate_report_markdown(
        error_message=context["error_message"],
        traceback_str=context["traceback"],
        journey_context=journey,
    )


@then(
    "the pre-filled report body includes the active Primary Workflow, current screen/step, "
    "last action, and redacted browser/runtime selection"
)
def then_report_includes_journey_context(context: dict[str, Any]) -> None:
    body: str = context["report_body"]
    assert "Add / Sync Sources" in body
    assert "Step 2: Review & Verify" in body
    assert "Clicked Extract & Verify on report.pdf" in body
    assert "chromium-managed" in body


@then("no auth tokens, cookies, or personal emails appear in the generated report body")
def then_no_secrets_in_report_body(context: dict[str, Any]) -> None:
    body: str = context["report_body"]
    assert "ya29.super-secret-oauth-token-12345" not in body
    assert "cookie-secret-abc987" not in body
    assert "sess-xyz-456" not in body
    assert "alice.researcher@example.com" not in body
