"""BDD step definitions for resilient list_notebooks selectors and drift warnings (Issue #86)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.domain.exceptions import InterfaceDriftError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfig
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

FEATURE = "../../features/processing_targets/notebooklm_list_notebooks_drift.feature"


class _FakeElement:
    """Deterministic fake Playwright element handle."""

    def __init__(self, *, text: str = "", attrs: dict[str, str] | None = None) -> None:
        self._text = text
        self._attrs = attrs or {}

    def inner_text(self) -> str:
        return self._text

    def text_content(self) -> str:
        return self._text

    def get_attribute(self, name: str) -> str | None:
        return self._attrs.get(name)


class _FakeLocator:
    """Deterministic fake Playwright locator."""

    def __init__(self, elements: list[_FakeElement]) -> None:
        self._elements = elements

    def count(self) -> int:
        return len(self._elements)

    def all(self) -> list[_FakeElement]:
        return list(self._elements)

    @property
    def first(self) -> _FakeLocator:
        return self

    def wait_for(self, **_kwargs: Any) -> None:
        return None


class _FakePage:
    """Deterministic fake Playwright page driven by an explicit selector map."""

    def __init__(
        self,
        *,
        url: str = "https://notebooklm.google.com/",
        selector_map: dict[str, list[_FakeElement]] | None = None,
        title_text: str = "NotebookLM",
    ) -> None:
        self.url = url
        self._selector_map = selector_map or {}
        self._title_text = title_text

    def goto(self, _url: str) -> None:
        return None

    def title(self) -> str:
        return self._title_text

    def wait_for_selector(self, _selector: str, **_kwargs: Any) -> None:
        return None

    def content(self) -> str:
        return "<html><body><div>Modern Angular Material Snapshot</div></body></html>"

    def locator(self, selector: str) -> _FakeLocator:
        if selector in self._selector_map:
            return _FakeLocator(self._selector_map[selector])
        # Support comma-joined waits without falsely matching a single selector
        return _FakeLocator([])


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "list_notebooks resolves modern role-link and data-test-id notebook selectors",
)
def test_list_notebooks_modern_selectors() -> None:
    pass


@scenario(
    FEATURE,
    "list_notebooks falls back to the active notebook URL when already inside a notebook",
)
def test_list_notebooks_active_url_fallback() -> None:
    pass


@scenario(
    FEATURE,
    "InterfaceDriftError defer reason renders plain English without raw Python list syntax",
)
def test_defer_reason_plain_english() -> None:
    pass


@scenario(
    FEATURE,
    "Export warning summary is shown once in the Sync Warning card instead of repeated three times",
)
def test_export_warning_not_triplicated() -> None:
    pass


@given(
    "PlaywrightNotebookLMGateway pages with role-link, data-test-id, and role-button notebook cards"
)
def given_modern_selector_pages(ctx: dict[str, Any], tmp_path: Path) -> None:
    role_link_page = _FakePage(
        selector_map={
            "[role='link'][href*='/notebook/']": [
                _FakeElement(
                    text="test",
                    attrs={"href": "/notebook/abc-123-role-link"},
                )
            ]
        }
    )
    data_test_id_page = _FakePage(
        selector_map={
            "[data-test-id*='notebook']": [
                _FakeElement(
                    text="Research Notes",
                    attrs={"data-test-id": "notebook-card-xyz", "href": "/notebook/xyz-456"},
                )
            ]
        }
    )
    role_button_page = _FakePage(
        selector_map={
            "[role='button'][aria-label*='notebook' i]": [
                _FakeElement(
                    text="",
                    attrs={"aria-label": "Project Alpha notebook"},
                )
            ]
        }
    )
    gws = {}
    for key, page in (
        ("role_link", role_link_page),
        ("data_test_id", data_test_id_page),
        ("role_button", role_button_page),
    ):
        gw = PlaywrightNotebookLMGateway(user_data_dir=tmp_path / key)
        gw._get_page = lambda _p=page, **_kw: _p  # noqa: SLF001
        gws[key] = gw
    ctx["gateways"] = gws


@when("list_notebooks is called on each modern DOM snapshot")
def when_call_list_notebooks_modern(ctx: dict[str, Any]) -> None:
    results: dict[str, list[dict[str, str]]] = {}
    for key, gw in ctx["gateways"].items():
        results[key] = gw.list_notebooks()
    ctx["results"] = results


@then("each snapshot returns the expected notebook entries without raising InterfaceDriftError")
def then_verify_modern_notebooks(ctx: dict[str, Any]) -> None:
    results = ctx["results"]
    assert results["role_link"] == [
        {"id": "abc-123-role-link", "title": "test", "source_count": "0"}
    ]
    assert results["data_test_id"] == [
        {"id": "xyz-456", "title": "Research Notes", "source_count": "0"}
    ]
    assert results["role_button"] == [
        {"id": "nb_1", "title": "Project Alpha notebook", "source_count": "0"}
    ]


@given(
    "a PlaywrightNotebookLMGateway page already open at a notebook detail URL "
    "without dashboard cards"
)
def given_active_notebook_url_page(ctx: dict[str, Any], tmp_path: Path) -> None:
    active_page = _FakePage(
        url="https://notebooklm.google.com/notebook/active-nb-789",
        selector_map={},
        title_text="test - NotebookLM",
    )
    active_gw = PlaywrightNotebookLMGateway(user_data_dir=tmp_path / "active_profile")
    active_gw._get_page = lambda **_kw: active_page  # noqa: SLF001
    ctx["active_gw"] = active_gw


@when("list_notebooks is called on that active notebook page")
def when_call_list_notebooks_active(ctx: dict[str, Any]) -> None:
    ctx["active_result"] = ctx["active_gw"].list_notebooks()


@then("it returns the active notebook entry instead of raising InterfaceDriftError")
def then_verify_active_notebook_entry(ctx: dict[str, Any]) -> None:
    assert ctx["active_result"] == [
        {"id": "active-nb-789", "title": "test - NotebookLM", "source_count": "0"}
    ]


@given("an InterfaceDriftError for list_notebooks with multiple attempted selectors")
def given_drift_error(ctx: dict[str, Any]) -> None:
    ctx["drift_exc"] = InterfaceDriftError(
        action_key="list_notebooks",
        attempted_selectors=(
            "[data-notebook-id]",
            "div.notebook-card",
            "button[aria-label*='Notebook']",
            ".notebook-title",
        ),
        dom_snapshot="<html><body>empty</body></html>",
    )


@when("AddSyncWizardView formats the defer reason for NotebookLM")
def when_format_defer_reason(ctx: dict[str, Any]) -> None:
    ctx["formatted"] = AddSyncWizardView._format_defer_reason(  # noqa: SLF001
        "NotebookLM", ctx["drift_exc"]
    )


@then("the message uses plain English and does not contain raw Python selector list syntax")
def then_verify_plain_english(ctx: dict[str, Any]) -> None:
    msg: str = ctx["formatted"]
    assert msg.startswith("NotebookLM (Deferred:")
    assert "Attempted" not in msg
    assert "[" not in msg
    assert "]" not in msg
    assert "page layout changed" in msg.lower()


@given(
    "an AddSyncWizardView configured to export to Disk Only and NotebookLM "
    "where NotebookLM raises InterfaceDriftError"
)
def given_wizard_with_drift_export(ctx: dict[str, Any], tmp_path: Path) -> None:
    state = GuiWorkspaceState(state_dir=tmp_path / "state")
    state.active_notebook = "test"
    cfg = AppConfig(workspace_dir=str(tmp_path / "ws"))
    Path(cfg.workspace_dir).mkdir(parents=True, exist_ok=True)
    app = MagicMock()
    app.state = state
    app.config_store.load.return_value = cfg
    app.page = None
    app.auth_manager = None
    app.status_text = ft.Text("")
    app.set_status_bar = lambda msg, **_kwargs: setattr(app.status_text, "value", msg)

    view = AddSyncWizardView(app=app)
    view.dest_local_rag = True
    view.dest_notebooklm = True
    view.dest_obsidian = False
    view.dest_cloud_backup = False
    view.dest_anythingllm = False
    view.selected_export_notebooks = {"test"}

    doc = SourceDocument(
        id="doc-1",
        title="Sample Doc",
        content="Hello world content for export testing.",
    )
    view.wizard_state.compacted_bundles = [doc]
    view.collect_documents = lambda: [doc]
    view._prepare_export_docs = lambda _cfg: ([doc], 0)  # noqa: SLF001
    view._export_to_local_rag = lambda _docs, _cfg: "Disk Only"  # noqa: SLF001

    drift_exc = InterfaceDriftError(
        action_key="list_notebooks",
        attempted_selectors=("[data-notebook-id]", "div.notebook-card"),
        dom_snapshot="<html><body>drift</body></html>",
    )
    view._export_to_target_pipeline = (  # noqa: SLF001
        lambda _docs, _cfg, target="NotebookLM": view._format_defer_reason(target, drift_exc)  # noqa: SLF001
    )
    ctx["app"] = app
    ctx["view"] = view


@when("execute_export runs")
def when_execute_export_runs(ctx: dict[str, Any]) -> None:
    ctx["export_results"] = ctx["view"].execute_export()


@then(
    "the amber Sync Warning card displays the full plain-English warning once "
    "while feedback text and status bar show concise pointers"
)
def then_verify_single_warning_card(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    app: MagicMock = ctx["app"]

    alert_container = view._export_alert_container.content  # noqa: SLF001
    assert isinstance(alert_container, ft.Container)
    col = alert_container.content
    assert isinstance(col, ft.Column)
    alert_text = col.controls[1]
    assert isinstance(alert_text, ft.Text)
    full_msg = str(alert_text.value or "")
    assert "page layout changed" in full_msg.lower()
    assert "[" not in full_msg

    feedback_val = str(view._export_feedback_text.value or "")  # noqa: SLF001
    status_val = str(app.status_text.value or "")
    assert feedback_val != full_msg
    assert status_val != full_msg
    assert "warnings" in feedback_val.lower()
    assert "warnings" in status_val.lower()
