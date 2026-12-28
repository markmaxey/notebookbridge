"""BDD step definitions for Step 2 graphical two-column BundleInspector (#73)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.components.bundle_inspector import BundleInspector
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/step2_graphical_bundle_inspector.feature"


def _make_wizard(tmp_path: Path) -> AddSyncWizardView:
    state = GuiWorkspaceState(
        state_dir=str(tmp_path / "state"),
        active_notebook="TestNotebook",
    )
    config_store = AppConfigStore(config_path=tmp_path / "state" / "config.json")
    cfg = config_store.load()
    cfg.workspace_dir = str(tmp_path / "workspace")
    config_store.save(cfg)
    coordinator = PipelineCoordinator()
    coordinator.workspace_state = state
    app = SimpleNamespace(
        _page=None,
        page=None,
        workspace_state=state,
        state=state,
        coordinator=coordinator,
        config_store=config_store,
        source_library_service=None,
        _target_gateway=None,
        form_factor="DESKTOP",
        palette=None,
    )
    return AddSyncWizardView(app)


@scenario(
    FEATURE_FILE,
    "Opening Step 2 inspector renders the graphical two-column BundleInspector",
)
def test_step2_inspector_renders_graphical_component() -> None:
    """Issue #73: Step 2 inspector reuses the two-column BundleInspector."""


@given("the Add & Sync wizard has two compacted bundles built", target_fixture="ctx")
def step_two_compacted_bundles(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    bundle_1 = SimpleNamespace(
        id="b1",
        title="Alpha Notes",
        content="# Alpha Notes\n\nAlpha body content for inspection.",
        members=["alpha.md"],
        source_ids=["alpha.md"],
        composite_hash=SimpleNamespace(hash_value="aaa111"),
        url="file:///alpha.md",
    )
    bundle_2 = SimpleNamespace(
        id="b2",
        title="Beta Guide",
        content="# Beta Guide\n\nBeta body content for inspection.",
        members=["beta.md"],
        source_ids=["beta.md"],
        composite_hash=SimpleNamespace(hash_value="bbb222"),
        url="file:///beta.md",
    )
    wizard.wizard_state.compacted_bundles = [bundle_1, bundle_2]
    return {"wizard": wizard}


@when("the user opens the Step 2 Compacted Bundle Inspector")
def step_open_step2_inspector(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard.open_bundle_inspector()


@then("the inspector container displays a BundleInspector control with both bundles")
def step_assert_inspector_has_both_bundles(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    inspector = getattr(wizard, "_step2_bundle_inspector", None)
    assert isinstance(inspector, BundleInspector)
    titles = [b.title for b in inspector.bundles]
    assert titles == ["Alpha Notes", "Beta Guide"]
    assert wizard._inspector_container.visible is True  # noqa: SLF001


@then("the inspector shows file metadata and Expand or Collapse support")
def step_assert_metadata_and_expand(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    inspector: BundleInspector = wizard._step2_bundle_inspector  # noqa: SLF001
    assert inspector.bundles[0].files[0].sha256 == "aaa111"
    assert inspector.bundles[1].files[0].sha256 == "bbb222"
    # Verify built control contains the Expand button tooltip/text
    texts: list[str] = []

    def _walk(ctrl: Any) -> None:
        if ctrl is None:
            return
        for attr in ("value", "content", "tooltip"):
            v = getattr(ctrl, attr, None)
            if isinstance(v, str):
                texts.append(v)
        for child_attr in ("content", "controls"):
            c = getattr(ctrl, child_attr, None)
            if isinstance(c, list):
                for item in c:
                    _walk(item)
            elif c is not None and not isinstance(c, str):
                _walk(c)

    _walk(wizard._inspector_container)  # noqa: SLF001
    joined = " | ".join(texts)
    assert "Alpha Notes" in joined
    assert "Beta Guide" in joined
    assert "Expand" in joined


@then("the legacy bundle reader state remains populated")
def step_assert_legacy_state_populated(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert "Alpha Notes" in (wizard._bundle_reader_text.value or "")  # noqa: SLF001
