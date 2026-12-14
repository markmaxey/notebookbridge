"""Shared pytest fixtures for deterministic cross-test Flet context isolation."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from flet.controls.context import _context_page

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _reset_flet_context_page() -> Iterator[None]:
    """Reset Flet's thread-local _context_page before and after every test."""
    _context_page.set(None)
    try:
        yield
    finally:
        _context_page.set(None)
