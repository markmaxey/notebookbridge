"""BDD step definitions for Cap 43.2 Desktop File Explorer Master-Detail Split Pane."""
# ruff: noqa: SLF001

from __future__ import annotations

import hashlib
import os
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import SourceLibraryEntry, SourceLibraryService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/cap43_desktop_file_explorer.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _build_explorer_app(ws_dir: Path, state_dir: Path) -> SimpleNamespace:
    service = SourceLibraryService()

    class _ConfigStore:
        def load(self) -> SimpleNamespace:
            return SimpleNamespace(workspace_dir=str(ws_dir), state_dir=str(state_dir))

    class _Coordinator:
        def run_background_task(
            self,
            worker: Any,
            *,
            page: Any = None,  # noqa: ARG002
            on_complete: Any = None,
            on_error: Any = None,
        ) -> None:
            try:
                result = worker()
            except Exception as exc:  # noqa: BLE001
                if on_error is not None:
                    on_error(exc)
            else:
                if on_complete is not None:
                    on_complete(result)

    return SimpleNamespace(
        page=None,
        source_library_service=service,
        config_store=_ConfigStore(),
        coordinator=_Coordinator(),
        _cached_views={},
    )


def _walk_controls(root: ft.Control | None) -> list[ft.Control]:
    if root is None:
        return []
    found: list[ft.Control] = []
    stack: list[ft.Control] = [root]
    while stack:
        ctrl = stack.pop()
        found.append(ctrl)
        content = getattr(ctrl, "content", None)
        if isinstance(content, ft.Control):
            stack.append(content)
        controls = getattr(ctrl, "controls", None)
        if isinstance(controls, list):
            stack.extend(c for c in controls if isinstance(c, ft.Control))
    return found


def _collect_text(root: ft.Control | None) -> str:
    return "\n".join(
        str(getattr(c, "value", ""))
        for c in _walk_controls(root)
        if isinstance(c, ft.Text) and getattr(c, "value", None)
    )


@scenario(
    FEATURE_FILE,
    "Clicking a file row updates Content and Metadata tabs without toggling selection checkbox",
)
def test_row_click_updates_inspector_without_toggle() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Toggling selection checkboxes preserves scroll position and active preview inspector",
)
def test_toggle_checkbox_preserves_preview_and_scroll() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Force Rescan refreshes cache status and updates Metadata SHA-256 via UI action",
)
def test_force_rescan_refreshes_metadata_sha256() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Display low-yield PDF warning and full extracted content in the Content inspector tab",
)
def test_display_low_yield_pdf_warning_and_full_content() -> None:
    pass


@given("the Desktop File Explorer is open on a workspace populated with messy corpus fixtures")
def given_explorer_open_with_corpus(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "state"
    ws.mkdir()
    st.mkdir()
    (ws / "alpha.md").write_text(
        "---\ntitle: Alpha Note\n---\n# Alpha\n\nAlpha body content.\n",
        encoding="utf-8",
    )
    (ws / "beta.md").write_text(
        "---\ntitle: Beta Note\n---\n# Beta\n\nBeta body content.\n",
        encoding="utf-8",
    )
    app = _build_explorer_app(ws, st)
    view = SourceLibraryView(app)
    entries = app.source_library_service.index_workspace(ws)
    view.build()
    view.set_entries(entries)
    ctx["app"] = app
    ctx["view"] = view
    ctx["ws"] = ws
    ctx["entries"] = entries


@given("a target file row has an unchecked selection checkbox")
def given_target_row_unchecked(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    target = next(e for e in ctx["entries"] if e.title == "Beta Note")
    assert target.source_id not in view._selected_entry_ids
    ctx["target"] = target


@when("the user clicks the file row or filename via its stable UI selector")
def when_user_clicks_file_row(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    target: SourceLibraryEntry = ctx["target"]
    matches = [
        c
        for c in _walk_controls(view._table_column)
        if getattr(c, "semantics_label", None) == f"Preview {target.title}"
        and callable(getattr(c, "on_click", None))
    ]
    assert matches, f"Expected clickable preview row for {target.title}"
    matches[0].on_click(None)


@then("the right-hand Content and Metadata inspector tabs update to show that file")
def then_inspector_tabs_updated(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    target: SourceLibraryEntry = ctx["target"]
    assert view._active_preview_entry is not None
    assert view._active_preview_entry.source_id == target.source_id
    content_text = _collect_text(view._inspector_content_tab)
    metadata_text = _collect_text(view._inspector_metadata_tab)
    assert "Beta body content." in content_text
    assert target.file_sha256 in metadata_text


@then("the file row selection checkbox remains unchecked")
def then_checkbox_remains_unchecked(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    target: SourceLibraryEntry = ctx["target"]
    assert target.source_id not in view._selected_entry_ids


@given("the Desktop File Explorer displays a scrollable file list with an active previewed file")
def given_explorer_with_active_preview(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "state"
    ws.mkdir()
    st.mkdir()
    for idx in range(6):
        (ws / f"note_{idx}.md").write_text(
            f"---\ntitle: Note {idx}\n---\nUnique body for note {idx}.\n",
            encoding="utf-8",
        )
    app = _build_explorer_app(ws, st)
    view = SourceLibraryView(app)
    entries = app.source_library_service.index_workspace(ws)
    view.build()
    view.set_entries(entries)
    view.select_preview_entry(entries[0])
    ctx["view"] = view
    ctx["entries"] = entries
    ctx["active_entry"] = entries[0]


@when("the user scrolls down and toggles selection checkboxes on other rows via UI controls")
def when_toggle_other_checkboxes(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    others = ctx["entries"][1:3]
    ctx["before_list_column_id"] = id(view._table_column)
    for other in others:
        chk = next(
            c
            for c in _walk_controls(view._table_column)
            if isinstance(c, ft.Checkbox) and c.tooltip == f"Select source {other.title}"
        )
        assert callable(chk.on_change)
        chk.on_change(None)
    ctx["toggled_ids"] = {e.source_id for e in others}


@then("the active preview inspector continues displaying the original previewed file")
def then_active_preview_preserved(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    active: SourceLibraryEntry = ctx["active_entry"]
    assert view._active_preview_entry is not None
    assert view._active_preview_entry.source_id == active.source_id
    assert view._selected_entry_ids == ctx["toggled_ids"]


@then("the file list preserves its current scroll position")
def then_scroll_position_preserved(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    # Toggling checkboxes must not rebuild the scrollable list container itself.
    assert id(view._table_column) == ctx["before_list_column_id"]
    assert view._explorer_list_column.scroll in (ft.ScrollMode.AUTO, ft.ScrollMode.ALWAYS)


@given(
    "the Desktop File Explorer displays a cached file whose bytes were overwritten "
    "with the same mtime_ns and size"
)
def given_cached_file_same_mtime_overwrite(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "state"
    ws.mkdir()
    st.mkdir()
    target = ws / "same.md"
    orig_text = "---\ntitle: Original\n---\nHello world alpha!\n"
    target.write_text(orig_text, encoding="utf-8", newline="\n")
    orig_stat = target.stat()

    app = _build_explorer_app(ws, st)
    app.source_library_service.index_workspace(ws)
    # New service instance reads persisted scan_cache.json -> cache_status="hit"
    fresh_service = SourceLibraryService()
    app.source_library_service = fresh_service
    entries = fresh_service.index_workspace(ws)

    view = SourceLibraryView(app)
    view.build()
    view.set_entries(entries)
    view.select_preview_entry(entries[0])

    # Overwrite with identical byte length & mtime_ns
    new_text = "---\ntitle: Overwrit\n---\nHello world bravo!\n"
    assert len(new_text.encode("utf-8")) == orig_stat.st_size
    target.write_bytes(new_text.encode("utf-8"))
    os.utime(target, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))

    ctx["view"] = view
    ctx["orig_sha256"] = entries[0].file_sha256
    ctx["expected_sha256"] = hashlib.sha256(new_text.encode("utf-8")).hexdigest()


@given("the Metadata tab currently shows the stale cached SHA-256 and a cache hit status")
def given_metadata_shows_stale_hit(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    metadata_text = _collect_text(view._inspector_metadata_tab)
    assert ctx["orig_sha256"] in metadata_text
    assert "hit" in metadata_text.lower()


@when("the user triggers the Force Rescan action in the File Explorer UI")
def when_user_clicks_force_rescan(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    matches = [
        c
        for c in _walk_controls(view.built_control)
        if getattr(c, "semantics_label", None) == "Force Rescan"
        and callable(getattr(c, "on_click", None))
    ]
    assert matches, "Expected Force Rescan button with semantics_label='Force Rescan'"
    matches[0].on_click(None)


@then("the service performs a scan with force_rescan enabled")
def then_service_scanned_with_force(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._active_preview_entry is not None
    assert view._active_preview_entry.cache_status == "forced"


@then("the Metadata tab updates with the new SHA-256 digest and refreshed cache status")
def then_metadata_updated_with_new_sha(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    metadata_text = _collect_text(view._inspector_metadata_tab)
    assert ctx["expected_sha256"] in metadata_text
    assert "forced" in metadata_text.lower()


@given(
    "the Desktop File Explorer contains a low-yield PDF source and a multi-section Markdown note"
)
def given_low_yield_pdf_and_markdown(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "ws"
    st = tmp_path / "state"
    ws.mkdir()
    st.mkdir()
    pdf_md = ws / "scanned_report.md"
    pdf_md.write_text(
        "---\n"
        "title: Scanned Report PDF\n"
        "original_content_type: application/pdf\n"
        "extraction_quality: low\n"
        "fidelity_warnings:\n"
        "  - Low text yield detected from scanned PDF\n"
        "---\n"
        "Sparse extracted text line.\n",
        encoding="utf-8",
    )
    note_md = ws / "guide.md"
    note_md.write_text(
        "---\ntitle: Complete Guide\n---\n"
        "# Section One\n\nFirst part.\n\n# Section Two\n\nSecond part.\n",
        encoding="utf-8",
    )
    app = _build_explorer_app(ws, st)
    entries = app.source_library_service.index_workspace(ws)
    view = SourceLibraryView(app)
    view.build()
    view.set_entries(entries)
    ctx["view"] = view
    ctx["pdf_entry"] = next(e for e in entries if e.title == "Scanned Report PDF")
    ctx["note_entry"] = next(e for e in entries if e.title == "Complete Guide")


@when("the user selects the low-yield PDF row and opens the Content inspector tab")
def when_select_pdf_row(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    view.select_preview_entry(ctx["pdf_entry"])


@then(
    "the Content tab displays a low-yield PDF extraction warning alongside available extracted text"
)
def then_content_shows_low_yield_warning(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    content_text = _collect_text(view._inspector_content_tab)
    assert "low" in content_text.lower()
    assert "Low text yield detected from scanned PDF" in content_text
    assert "Sparse extracted text line." in content_text


@when("the user selects the multi-section Markdown note row")
def when_select_markdown_row(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    view.select_preview_entry(ctx["note_entry"])


@then("the Content tab displays the full extracted content for that note")
def then_content_shows_full_markdown(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    content_text = _collect_text(view._inspector_content_tab)
    assert "Section One" in content_text
    assert "First part." in content_text
    assert "Section Two" in content_text
    assert "Second part." in content_text
