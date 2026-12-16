"""Shared pytest fixtures for deterministic cross-test Flet context isolation."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
from flet.controls.context import _context_page

from tests.fixtures.corpus.builders import CorpusArtifacts, build_all_corpus_artifacts

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture(scope="session")
def synthetic_corpus(tmp_path_factory: pytest.TempPathFactory) -> CorpusArtifacts:
    """Build and return session-scoped deterministic multi-format synthetic corpus artifacts."""
    corpus_dir = tmp_path_factory.getbasetemp() / "corpus"
    return build_all_corpus_artifacts(corpus_dir)


@pytest.fixture(autouse=True)
def _isolate_default_config_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prevent tests from reading or mutating the developer's ~/.notebookbridge/config.json."""
    if not os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH"):
        monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(tmp_path / "isolated_config.json"))


@pytest.fixture(autouse=True)
def _reset_flet_context_page() -> Iterator[None]:
    """Reset Flet's thread-local _context_page before and after every test."""
    _context_page.set(None)
    try:
        yield
    finally:
        _context_page.set(None)
