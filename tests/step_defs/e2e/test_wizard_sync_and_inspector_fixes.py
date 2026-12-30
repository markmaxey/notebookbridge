"""BDD tests for issues #70, #71, and #72 in AddSyncWizardView and BundleInspector."""
# ruff: noqa: SLF001

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.gui.components.bundle_inspector import BundleInspector

FEATURE_FILE = "../../features/e2e/wizard_sync_and_inspector_fixes.feature"


@scenario(FEATURE_FILE, "Sync to Targets runs target export on a background worker thread")
def test_sync_to_targets_runs_on_worker_thread() -> None:
    """Issue #70: Sync to Targets dispatches off Flet's asyncio event loop thread."""


@scenario(
    FEATURE_FILE,
    "Sync to Targets resets progress and re-enables button on background error",
)
def test_sync_to_targets_error_resets_progress() -> None:
    """Issue #70: Background sync errors reset progress bar and re-enable button."""


@scenario(FEATURE_FILE, "Step 2 Inspect Compacted Content button tracks bundle existence")
def test_inspect_button_tracks_bundle_existence() -> None:
    """Issue #71: Inspect Compacted Content button is disabled until bundles exist."""


@scenario(
    FEATURE_FILE,
    "Step 3 embedded Bundle Inspector renders content panes without nested scroll collapse",
)
def test_step3_bundle_inspector_embedded_layout() -> None:
    """Issue #72: Embedded BundleInspector avoids nested scroll collapse and updates in place."""


class _StubAsyncPage:
    """Minimal page stub that schedules coroutines onto an asyncio loop."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.session = SimpleNamespace(connection=SimpleNamespace(loop=loop))
        self.tasks: list[asyncio.Task[Any]] = []
        self.overlay: list[Any] = []
        self.controls: list[Any] = []
        self.theme_mode = ft.ThemeMode.LIGHT
        self.width = 1280
        self.height = 720

    def run_task(self, handler: Any, *args: Any, **kwargs: Any) -> asyncio.Task[Any]:
        task = self.loop.create_task(handler(*args, **kwargs))
        self.tasks.append(task)
        return task

    def update(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def open(self, dlg: Any) -> None:
        self.overlay.append(dlg)

    def close(self, _dlg: Any) -> None:
        pass


class _StubApp:
    def __init__(self, tmp_path: Path, page: ft.Page | _StubAsyncPage | None = None) -> None:
        self._page = page
        self.page = page
        self.workspace_state = GuiWorkspaceState(
            state_dir=str(tmp_path / "state"),
            active_notebook="TestNotebook",
        )
        self.state = self.workspace_state
        self.coordinator = PipelineCoordinator()
        self.coordinator.workspace_state = self.workspace_state
        self.config_store = AppConfigStore(config_path=tmp_path / "state" / "config.json")
        cfg = self.config_store.load()
        cfg.workspace_dir = str(tmp_path / "workspace")
        self.config_store.save(cfg)
        self.form_factor = "DESKTOP"
        self.source_library_service: Any = None
        self.status_messages: list[str] = []

    def set_status(self, message: str, *, is_error: bool = False, severity: str = "") -> None:
        _ = (is_error, severity)
        self.status_messages.append(message)

    def set_active_view(self, *_args: Any, **_kwargs: Any) -> None:
        pass


def _make_source_doc(
    tmp_path: Path,
    name: str = "note.md",
    content: str = "# Sample Note\n\nBody text for testing bundle preview.",
) -> SourceDocument:
    doc_path = tmp_path / name
    doc_path.write_text(content, encoding="utf-8")
    return SourceDocument(
        id=f"src_{name}",
        title=name,
        content=content,
        url=str(doc_path),
    )


def _seed_verified_bundles(view: AddSyncWizardView, tmp_path: Path) -> None:
    doc = _make_source_doc(tmp_path)
    doc2 = _make_source_doc(
        tmp_path,
        name="note2.md",
        content="# Bundle Two\n\nSecond bundle markdown body.",
    )
    view.state.extracted_documents = [doc, doc2]
    view.state.candidate_sources = [
        {"title": doc.title, "path_or_url": doc.url, "selected": True, "origin": "local"},
        {"title": doc2.title, "path_or_url": doc2.url, "selected": True, "origin": "local"},
    ]
    bundle1 = ConsolidatedSource(
        id="bundle_1",
        title="Bundle One",
        content="# Bundle One\n\nFirst bundle markdown body.",
        source_ids=(doc.id,),
    )
    bundle2 = ConsolidatedSource(
        id="bundle_2",
        title="Bundle Two",
        content="# Bundle Two\n\nSecond bundle markdown body.",
        source_ids=(doc2.id,),
    )
    view.build_and_verify_bundles()
    if len(view.wizard_state.compacted_bundles) < 2:
        view.wizard_state.compacted_bundles = [bundle1, bundle2]
        view.state.consolidated_bundles = [bundle1, bundle2]


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("an Add & Sync Wizard view on Step 3 with verified bundles and a live asyncio page loop")
def given_step3_live_loop(ctx: dict[str, Any], tmp_path: Path) -> None:
    loop = asyncio.new_event_loop()
    page = _StubAsyncPage(loop)
    app = _StubApp(tmp_path, page=page)
    view = AddSyncWizardView(app)
    _seed_verified_bundles(view, tmp_path)
    view.dest_disk_only = True
    view.dest_notebooklm = False
    view.dest_obsidian = False
    view.dest_anythingllm = False
    view.dest_local_rag = False
    view.dest_cloud_backup = False
    view.go_to_step(3)
    ctx.update({"loop": loop, "page": page, "app": app, "view": view})


@when("the user triggers Sync to Targets")
def when_trigger_sync_to_targets(ctx: dict[str, Any]) -> None:
    loop: asyncio.AbstractEventLoop = ctx["loop"]
    page: _StubAsyncPage = ctx["page"]
    view: AddSyncWizardView = ctx["view"]
    worker_threads: list[int] = []

    class _RecordingSourceLib:
        def write_source(self, doc: SourceDocument, ws_dir: Path, **_kwargs: Any) -> Path:
            worker_threads.append(threading.get_ident())
            out = ws_dir / "written.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(doc.content, encoding="utf-8")
            return out

    view.app.source_library_service = _RecordingSourceLib()

    async def _run() -> None:
        loop_thread = threading.get_ident()
        ctx["loop_thread"] = loop_thread
        view.sync_to_targets()
        if page.tasks:
            await asyncio.gather(*page.tasks)

    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()
    ctx["worker_threads"] = worker_threads


@then("target export work is dispatched through run_background_task onto a worker thread")
def then_worker_thread_used(ctx: dict[str, Any]) -> None:
    assert ctx["worker_threads"], "Expected source library write to run"
    assert all(tid != ctx["loop_thread"] for tid in ctx["worker_threads"]), (
        "Expected sync_to_targets work to run off the asyncio event loop thread"
    )


@then("the Step 3 progress bar resets to 0.0 and is hidden on completion")
def then_progress_reset_on_completion(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._step3_progress.value == 0.0
    assert view._step3_progress.visible is False
    assert view._sync_to_targets_btn.disabled is False


@when("the background sync worker raises an unexpected error")
def when_sync_worker_raises(ctx: dict[str, Any]) -> None:
    loop: asyncio.AbstractEventLoop = ctx["loop"]
    page: _StubAsyncPage = ctx["page"]
    view: AddSyncWizardView = ctx["view"]

    class _FailingSourceLib:
        def write_source(self, *_args: Any, **_kwargs: Any) -> Path:
            msg = "Simulated background sync failure"
            raise OSError(msg)

    view.app.source_library_service = _FailingSourceLib()

    async def _run() -> None:
        view.sync_to_targets()
        if page.tasks:
            await asyncio.gather(*page.tasks)

    try:
        loop.run_until_complete(_run())
    finally:
        loop.close()


@then(
    "the error is recorded and the Step 3 progress bar resets to 0.0 and the Sync button re-enables"
)
def then_error_recorded_and_reset(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view.state.last_error is not None
    assert view._step3_progress.value == 0.0
    assert view._step3_progress.visible is False
    assert view._sync_to_targets_btn.disabled is False


@given("a freshly initialized Add & Sync Wizard view with zero compacted bundles")
def given_fresh_wizard(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _StubApp(tmp_path)
    view = AddSyncWizardView(app)
    ctx.update({"app": app, "view": view, "tmp_path": tmp_path})


@then("the Step 2 Inspect Compacted Content button is disabled")
def then_inspect_btn_disabled(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._inspect_bundles_btn.disabled is True


@when("bundles are built and verified on Step 2")
def when_bundles_built(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    doc = _make_source_doc(ctx["tmp_path"])
    view.state.extracted_documents = [doc]
    view.state.candidate_sources = [
        {"title": doc.title, "path_or_url": doc.url, "selected": True, "origin": "local"}
    ]
    view.build_and_verify_bundles()


@then("the Step 2 Inspect Compacted Content button is enabled")
def then_inspect_btn_enabled(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._inspect_bundles_btn.disabled is False


@when("staged sources change and compaction is invalidated")
def when_compaction_invalidated(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view.invalidate_compaction()


@then("the Step 2 Inspect Compacted Content button is disabled again")
def then_inspect_btn_disabled_again(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._inspect_bundles_btn.disabled is True


@given("an Add & Sync Wizard view with verified compacted bundles containing markdown content")
def given_wizard_with_markdown_bundles(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _StubApp(tmp_path)
    view = AddSyncWizardView(app)
    _seed_verified_bundles(view, tmp_path)
    ctx.update({"app": app, "view": view})


@when("Step 3 builds the embedded Bundle Inspector")
def when_step3_builds_inspector(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    control = view._build_preview_bundle_inspector()
    ctx["inspector"] = view._preview_bundle_inspector
    ctx["control"] = control


@then(
    "the embedded master and detail columns do not use nested AUTO scroll "
    "and the detail pane expands horizontally"
)
def then_no_nested_scroll_and_detail_expands(ctx: dict[str, Any]) -> None:
    inspector: BundleInspector = ctx["inspector"]
    assert inspector._master_column.scroll is None
    assert inspector._detail_column.scroll is None
    row = inspector._body_container.content
    assert isinstance(row, ft.Row)
    detail_pane = row.controls[1]
    assert isinstance(detail_pane, ft.Container)
    assert detail_pane.expand is True


@then("the active bundle SHA-256 metadata is populated from composite_hash")
def then_sha256_populated(ctx: dict[str, Any]) -> None:
    inspector: BundleInspector = ctx["inspector"]
    assert inspector.active_file is not None
    assert inspector.active_file.sha256 != ""


@then(
    "selecting a bundle updates master and detail panes in place without replacing the root content"
)
def then_select_bundle_updates_in_place(ctx: dict[str, Any]) -> None:
    inspector: BundleInspector = ctx["inspector"]
    original_root_content = inspector._root.content
    inspector.select_bundle("bundle_2")
    assert inspector._root.content is original_root_content
    assert inspector.active_bundle is not None
    assert inspector.active_bundle.bundle_id == "bundle_2"
    assert inspector.active_file is not None
    assert "Second bundle markdown body." in inspector.active_file.markdown_content
