"""BDD step definitions for Feature 36.4 Real Playwright NotebookLM Gateway."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.target_provider import NotebookLMTargetProvider
from notebookbridge.domain.exceptions import InterfaceDriftError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway

scenarios("../../features/processing_targets/notebooklm_real_gateway.feature")


class DummyGateway:
    """Mock gateway implementation for protocol compliance checking."""

    def authenticate(self) -> None:
        pass

    def create_notebook(self, name: str) -> str:
        _ = name
        return "notebook_123"

    def select_notebook(self, name: str) -> str:
        _ = name
        return "notebook_123"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        _ = (notebook_id, document)
        return "remote_src_456"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        _ = (notebook_id, remote_source_id)
        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        _ = (notebook_id, remote_source_id)
        return {
            "id": remote_source_id,
            "title": "Mock Source",
            "kind": "text",
            "extractable": "true",
            "content": "Mock Content",
        }


class FakeLocator:
    """Stateful fake Playwright Locator simulating real DOM elements."""

    def __init__(
        self,
        page: FakePlaywrightPage,
        selector: str,
        *,
        text: str = "",
        attributes: dict[str, str] | None = None,
        exists: bool = True,
        element_list: list[FakeLocator] | None = None,
    ) -> None:
        self.page = page
        self.selector = selector
        self._text = text
        self._attributes = attributes or {}
        self._exists = exists
        self._element_list = element_list

    def count(self) -> int:
        self.page.call_log.append("count")
        if self._element_list is not None:
            return len(self._element_list)
        return 1 if self._exists else 0

    @property
    def first(self) -> FakeLocator:
        if self._element_list is not None and self._element_list:
            return self._element_list[0]
        return self

    def all(self) -> list[FakeLocator]:
        self.page.call_log.append("all")
        if self._element_list is not None:
            return list(self._element_list)
        return [self] if self._exists else []

    def inner_text(self) -> str:
        self.page.call_log.append("inner_text")
        return self._text

    def text_content(self) -> str:
        self.page.call_log.append("text_content")
        return self._text

    def get_attribute(self, name: str) -> str | None:
        self.page.call_log.append(f"get_attribute:{name}")
        return self._attributes.get(name)

    def click(self) -> None:
        self.page.call_log.append("click")
        if "New notebook" in self.selector or "create-notebook" in self.selector:
            nb_id = f"real_nb_{len(self.page.notebooks) + 1:03d}"
            title = self.page.pending_title or "Untitled Notebook"
            self.page.notebooks.append({"id": nb_id, "title": title, "source_count": "0"})
            self.page.current_url = f"https://notebooklm.google.com/notebook/{nb_id}"
        elif (
            "Delete" in self.selector
            or "confirm-delete" in self.selector
            or "Confirm" in self.selector
        ) and self.page.pending_deleted_source:
            for nb_sources in self.page.sources.values():
                nb_sources[:] = [
                    s for s in nb_sources if s["id"] != self.page.pending_deleted_source
                ]
            self.page.pending_deleted_source = None

    def fill(self, value: str) -> None:
        self.page.call_log.append("fill")
        self._text = value
        if "title" in self.selector.lower():
            self.page.pending_title = value
            if self.page.notebooks:
                self.page.notebooks[-1]["title"] = value

    def press(self, key: str) -> None:
        self.page.call_log.append(f"press:{key}")

    def set_input_files(self, files: str | list[str] | Path) -> None:
        self.page.call_log.append("set_input_files")
        current_nb_id = self.page.current_notebook_id
        file_path = Path(files if isinstance(files, str | Path) else files[0])
        content = file_path.read_text(encoding="utf-8") if file_path.exists() else ""
        source_id = f"real_src_{len(self.page.sources.setdefault(current_nb_id, [])) + 1:03d}"
        title = file_path.stem or "Uploaded Document"
        new_source = {
            "id": source_id,
            "title": title,
            "kind": "text",
            "extractable": "true",
            "content": content,
            "source_url": "https://example.com/source/qft-bundle",
            "author": "Dr. Quantum",
            "remote_updated_at": "2026-12-18T12:00:00Z",
        }
        self.page.sources.setdefault(current_nb_id, []).append(new_source)

    def wait_for(self, state: str | None = None, timeout: int | None = None) -> None:
        _ = (state, timeout)
        if self._element_list is not None and len(self._element_list) > 1:
            msg = (
                f"strict mode violation: locator('{self.selector}') resolved to "
                f"{len(self._element_list)} elements"
            )
            raise RuntimeError(msg)
        self.page.call_log.append("wait_for")

    def locator(self, sub_selector: str) -> FakeLocator:
        return self.page.locator(f"{self.selector} {sub_selector}".strip())


class FakePlaywrightPage:
    """Stateful fake Playwright Page simulating Google NotebookLM browser DOM."""

    def __init__(self) -> None:
        self.call_log: list[str] = []
        self.current_url = "https://notebooklm.google.com"
        self.pending_title = ""
        self.pending_deleted_source: str | None = None
        self.notebooks: list[dict[str, str]] = [
            {"id": "real_nb_001", "title": "Existing Research", "source_count": "2"},
        ]
        self.sources: dict[str, list[dict[str, str]]] = {
            "real_nb_001": [
                {
                    "id": "real_src_100",
                    "title": "Quantum Paper",
                    "kind": "pdf",
                    "extractable": "true",
                    "content": "Quantum Paper Content",
                }
            ]
        }

    @property
    def url(self) -> str:
        return self.current_url

    @property
    def current_notebook_id(self) -> str:
        match = re.search(r"/notebook/([^/?]+)", self.current_url)
        return match.group(1) if match else "real_nb_001"

    def goto(self, url: str) -> None:
        self.call_log.append("goto")
        self.current_url = url

    def content(self) -> str:
        self.call_log.append("content")
        return f"<html><body>Mock NotebookLM DOM at {self.current_url}</body></html>"

    def wait_for_selector(self, selector: str, timeout: int | None = None) -> None:
        _ = (selector, timeout)
        self.call_log.append("wait_for_selector")

    def wait_for_url(self, pattern: Any, timeout: int | None = None) -> None:
        _ = (pattern, timeout)
        self.call_log.append("wait_for_url")

    def locator(self, selector: str) -> FakeLocator:
        self.call_log.append("locator")
        res_loc: FakeLocator | None = None

        if "New notebook" in selector or "create-notebook" in selector:
            res_loc = FakeLocator(self, selector, text="New notebook", exists=True)
        elif any(
            t in selector for t in ("Confirm delete", "confirm-delete", "button:has-text('Delete')")
        ):
            res_loc = FakeLocator(self, selector, text="Delete", exists=True)
        elif "input[type='file']" in selector:
            res_loc = FakeLocator(self, selector, exists=True)
        elif any(
            sel in selector
            for sel in ("[data-notebook-id]", "div.notebook-card", ".notebook-title")
        ):
            elements = [
                FakeLocator(
                    self,
                    selector,
                    text=nb["title"],
                    attributes={"data-notebook-id": nb["id"], "href": f"/notebook/{nb['id']}"},
                    exists=True,
                )
                for nb in self.notebooks
            ]
            res_loc = FakeLocator(self, selector, element_list=elements, exists=bool(elements))
        elif any(
            sel in selector for sel in ("[data-source-id]", "div.source-card", "div.source-item")
        ):
            nb_id = self.current_notebook_id
            curr_sources = self.sources.get(nb_id, [])
            elements = [
                FakeLocator(
                    self,
                    selector,
                    text=src["title"],
                    attributes={
                        "data-source-id": src["id"],
                        "data-source-kind": src["kind"],
                        "data-extractable": src["extractable"],
                        "data-content": src["content"],
                        "data-source-url": src.get("source_url", ""),
                        "data-author": src.get("author", ""),
                        "data-updated-at": src.get("remote_updated_at", ""),
                    },
                    exists=True,
                )
                for src in curr_sources
            ]
            res_loc = FakeLocator(self, selector, element_list=elements, exists=bool(elements))
        else:
            src_match = re.search(r"\[data-source-id=['\"]([^'\"]+)['\"]\]", selector)
            if src_match:
                target_src_id = src_match.group(1)
                nb_id = self.current_notebook_id
                found_src = next(
                    (s for s in self.sources.get(nb_id, []) if s["id"] == target_src_id),
                    None,
                )
                if found_src:
                    self.pending_deleted_source = target_src_id
                    res_loc = FakeLocator(
                        self,
                        selector,
                        text=found_src["title"],
                        attributes={
                            "data-source-id": found_src["id"],
                            "data-source-kind": found_src["kind"],
                            "data-extractable": found_src["extractable"],
                            "data-content": found_src["content"],
                            "data-source-url": found_src.get("source_url", ""),
                            "data-author": found_src.get("author", ""),
                            "data-updated-at": found_src.get("remote_updated_at", ""),
                        },
                        exists=True,
                    )
                else:
                    res_loc = FakeLocator(self, selector, exists=False)

        return res_loc if res_loc is not None else FakeLocator(self, selector, exists=True)


@given(
    "a PlaywrightNotebookLMGateway connected to a stateful Playwright page factory",
    target_fixture="context",
)
def given_playwright_gateway_stateful(tmp_path: Path) -> dict[str, Any]:
    fake_page = FakePlaywrightPage()
    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "playwright_state",
        headless=True,
        page_factory=lambda: fake_page,
    )
    provider = NotebookLMTargetProvider(gateway)
    return {
        "gateway": gateway,
        "fake_page": fake_page,
        "provider": provider,
        "tmp_path": tmp_path,
        "listed_notebooks": [],
        "created_notebook_id": None,
        "selected_notebook_id": None,
        "uploaded_source_id": None,
        "fetched_content": None,
        "deleted_success": None,
    }


@when("the gateway lists notebooks, creates a new notebook, selects it, and uploads a bundle")
def when_gateway_lists_creates_selects_uploads(context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = context["gateway"]

    # 1. List notebooks
    context["listed_notebooks"] = gateway.list_notebooks()

    # 2. Create notebook
    created_id = gateway.create_notebook("Quantum Field Theory")
    context["created_notebook_id"] = created_id

    # 3. Select notebook
    selected_id = gateway.select_notebook("Quantum Field Theory")
    context["selected_notebook_id"] = selected_id

    # 4. Upload bundle source document
    doc = SourceDocument(
        id="doc_bundle_qft",
        title="QFT Lecture Notes",
        content="# Quantum Field Theory Lecture Notes\n\nElectroweak symmetry breaking.",
    )
    context["uploaded_source_id"] = gateway.upload_source(created_id, doc)


@then(
    "it executes real locator, click, fill, and set_input_files DOM calls "
    "instead of deterministic stub hashes"
)
def then_executes_real_dom_calls_no_stubs(context: dict[str, Any]) -> None:
    fake_page: FakePlaywrightPage = context["fake_page"]
    created_id: str = context["created_notebook_id"]
    selected_id: str = context["selected_notebook_id"]
    source_id: str = context["uploaded_source_id"]

    # Assert real DOM calls occurred
    assert "goto" in fake_page.call_log
    assert "locator" in fake_page.call_log
    assert "click" in fake_page.call_log
    assert "fill" in fake_page.call_log
    assert "set_input_files" in fake_page.call_log

    # Assert IDs are real DOM IDs and not stub hashes (e.g. no sha256 stub pattern)
    sha256_pattern = re.compile(r"^(nb|src)_[0-9a-f]{12}$")
    msg_created = f"Created notebook ID '{created_id}' should not be a sha256 stub"
    msg_selected = f"Selected notebook ID '{selected_id}' should not be a sha256 stub"
    msg_source = f"Source ID '{source_id}' should not be a sha256 stub"
    assert not sha256_pattern.match(created_id), msg_created
    assert not sha256_pattern.match(selected_id), msg_selected
    assert not sha256_pattern.match(source_id), msg_source

    # Both IDs should correspond to the stateful DOM entity IDs
    assert created_id == "real_nb_002"
    assert selected_id == "real_nb_002"
    assert source_id == "real_src_001"


@then("upload_source waits for and returns the verified remote source ID from list_sources")
def then_upload_source_waits_and_returns_verified_id(context: dict[str, Any]) -> None:
    fake_page: FakePlaywrightPage = context["fake_page"]
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    created_id: str = context["created_notebook_id"]
    source_id: str = context["uploaded_source_id"]

    # Verify condition wait was executed
    assert "wait_for" in fake_page.call_log

    # Verify remote source ID is present in list_sources
    sources = gateway.list_sources(created_id)
    source_ids = [s["id"] for s in sources]
    assert source_id in source_ids


@then(
    "fetch_source_content and delete_source interact with the remote source "
    "list and confirmation modal"
)
def then_fetch_and_delete_source(context: dict[str, Any]) -> None:
    fake_page: FakePlaywrightPage = context["fake_page"]
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    created_id: str = context["created_notebook_id"]
    source_id: str = context["uploaded_source_id"]
    tmp_path: Path = context["tmp_path"]

    # 1. fetch_source_content
    content_data = gateway.fetch_source_content(created_id, source_id)
    assert content_data["id"] == source_id
    assert content_data["title"] == "QFT Lecture Notes"
    assert content_data["extractable"] == "true"
    assert "Electroweak" in content_data["content"]
    assert content_data["source_url"] == "https://example.com/source/qft-bundle"
    assert content_data["author"] == "Dr. Quantum"
    assert content_data["remote_updated_at"] == "2026-12-18T12:00:00Z"

    # 2. delete_source with confirmation modal interaction
    initial_sources_len = len(fake_page.sources.get(created_id, []))
    assert initial_sources_len == 1

    delete_result = gateway.delete_source(created_id, source_id)
    assert delete_result is True
    assert len(fake_page.sources.get(created_id, [])) == 0

    # 3. Protocol check for Gateway and DummyGateway
    assert isinstance(gateway, NotebookLMGateway)
    assert isinstance(DummyGateway(), NotebookLMGateway)

    # 4. InterfaceDriftError verification when fallback selectors fail
    drift_page = FakePlaywrightPage()
    drift_page.locator = (  # type: ignore[assignment]
        lambda selector: FakeLocator(drift_page, selector, exists=False)
    )
    drift_gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "drift_test",
        page_factory=lambda: drift_page,
    )
    with pytest.raises(InterfaceDriftError):
        drift_gateway.create_notebook("Drifted Notebook")


@given(
    "a PlaywrightNotebookLMGateway connected to a notebook containing existing sources",
    target_fixture="multi_source_context",
)
def given_playwright_gateway_with_existing_sources(tmp_path: Path) -> dict[str, Any]:
    fake_page = FakePlaywrightPage()
    # Confirm existing research notebook has at least one source
    assert len(fake_page.sources["real_nb_001"]) >= 1
    fake_page.current_url = "https://notebooklm.google.com/notebook/real_nb_001"
    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "playwright_state_multi",
        headless=True,
        page_factory=lambda: fake_page,
    )
    return {
        "gateway": gateway,
        "fake_page": fake_page,
        "notebook_id": "real_nb_001",
        "uploaded_source_id": None,
    }


@when("uploading a new source document into the notebook")
def when_uploading_new_source_into_existing_sources(
    multi_source_context: dict[str, Any],
) -> None:
    gateway: PlaywrightNotebookLMGateway = multi_source_context["gateway"]
    nb_id: str = multi_source_context["notebook_id"]
    fake_page: FakePlaywrightPage = multi_source_context["fake_page"]

    # Clear call log before upload to specifically isolate upload_source calls
    fake_page.call_log.clear()

    doc = SourceDocument(
        id="doc_second_source",
        title="Second Research Paper",
        content="# Second Research Paper\n\nAdditional findings on quantum gravity.",
    )
    multi_source_context["uploaded_source_id"] = gateway.upload_source(nb_id, doc)


@then("the wait condition targets the first element without strict mode error")
def then_wait_condition_targets_first_element_without_strict_mode(
    multi_source_context: dict[str, Any],
) -> None:
    fake_page: FakePlaywrightPage = multi_source_context["fake_page"]
    # If strict mode violation occurred in upload_source condition wait, wait_for
    # would raise and get suppressed, meaning upload_source would abort its condition
    # wait and only list_sources would call wait_for. When correctly using target_loc.first,
    # wait_for is called both in upload_source condition wait and in list_sources verification.
    assert fake_page.call_log.count("wait_for") >= 2


@then("the new source is verified in the remote source list")
def then_new_source_verified_in_remote_source_list(
    multi_source_context: dict[str, Any],
) -> None:
    gateway: PlaywrightNotebookLMGateway = multi_source_context["gateway"]
    nb_id: str = multi_source_context["notebook_id"]
    uploaded_id: str = multi_source_context["uploaded_source_id"]
    sources = gateway.list_sources(nb_id)
    # The notebook now contains both the original source and the new source
    assert len(sources) >= 2
    assert any(s["id"] == uploaded_id for s in sources)
