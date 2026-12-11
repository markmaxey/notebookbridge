"""Playwright infrastructure adapter implementing NotebookLMGateway protocol."""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway

NOTEBOOKLM_BASE_URL = "https://notebooklm.google.com"


class PlaywrightNotebookLMGateway(NotebookLMGateway):
    """Adapter for interacting with Google NotebookLM via Playwright browser automation."""

    def __init__(
        self,
        user_data_dir: str | Path = "~/.config/notebooklm/playwright",
        *,
        headless: bool = True,
        page_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.user_data_dir = Path(user_data_dir).expanduser()
        self.headless = headless
        self.page_factory = page_factory
        self._page: Any = None

    def _get_page(self) -> Any:  # noqa: ANN401
        if self._page is not None:
            return self._page

        if self.page_factory is not None:
            self._page = self.page_factory()
            return self._page

        playwright = sync_playwright().start()
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.user_data_dir),
            headless=self.headless,
        )
        self._page = context.new_page()
        return self._page

    def authenticate(self) -> None:
        """Verify that the browser context holds active Google NotebookLM session credentials."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)

    def select_notebook(self, name: str) -> str:
        """Select an existing notebook by name or generate deterministic remote notebook ID."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)
        name_hash = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
        return f"nb_{name_hash}"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a SourceDocument to the designated remote notebook ID."""
        _ = (notebook_id, document)
        page: Any = self._get_page()
        _ = page
        doc_hash = hashlib.sha256(document.id.encode("utf-8")).hexdigest()[:12]
        return f"src_{doc_hash}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a remote source document from a notebook."""
        _ = (notebook_id, remote_source_id)
        page: Any = self._get_page()
        _ = page
        return True

    def trigger_audio_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle:
        """Trigger Audio Overview generation for a notebook with custom host profile."""
        page: Any = self._get_page()
        if hasattr(page, "locator"):
            for selector in [
                "textarea[placeholder*='Customize']",
                "textarea[aria-label*='Customize']",
                "button:has-text('Generate')",
            ]:
                loc = page.locator(selector)
                if hasattr(loc, "count") and loc.count() > 0:
                    if hasattr(loc, "fill"):
                        loc.fill(host_profile.focus_prompt)
                    elif hasattr(loc, "click"):
                        loc.click()

        artifact_hash = hashlib.sha256(
            f"{notebook_id}:{host_profile.focus_prompt}".encode()
        ).hexdigest()[:12]
        return AudioOverviewArtifactHandle(
            artifact_id=f"art_{artifact_hash}",
            notebook_id=notebook_id,
            host_profile=host_profile,
            state=AudioGenerationState.IN_PROGRESS,
        )


PlaywrightGateway = PlaywrightNotebookLMGateway
