"""Shared fixtures for processing_targets step definitions."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine

if TYPE_CHECKING:
    from notebookbridge.domain.models import SourceDocument


class MockTargetProvider:
    """Mock TargetProvider for tracking calls and uploaded documents."""

    def __init__(self, call_log: list[str] | None = None) -> None:
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.ensured_notebooks: list[str] = []
        self.call_log: list[str] = call_log if call_log is not None else []

    def target_name(self) -> str:
        return "mock_provider"

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensured_notebooks.append(title)
        self.call_log.append(f"ensure_notebook_exists:{title}")
        return f"remote_id_{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        self.call_log.append(f"upload_document:{document.id}")
        return f"remote_doc_{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": n, "title": n} for n in self.ensured_notebooks]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.call_log.append(f"delete_source:{notebook_id}:{remote_source_id}")
        return True


@pytest.fixture
def compaction_context() -> dict[str, object]:
    call_log: list[str] = []
    engine = SingleNotebookCompactionEngine(call_log=call_log)
    provider = MockTargetProvider(call_log=call_log)
    return {
        "engine": engine,
        "target_provider": provider,
        "call_log": call_log,
    }
