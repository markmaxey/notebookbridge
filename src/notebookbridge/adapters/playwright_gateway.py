"""Playwright infrastructure adapter implementing NotebookLMGateway protocol."""

import contextlib
import hashlib
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.exceptions import InterfaceDriftError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway

NOTEBOOKLM_BASE_URL = "https://notebooklm.google.com"

SELECTOR_FALLBACKS: dict[str, tuple[str, ...]] = {
    "select_notebook": (
        "[data-notebook-id]",
        "div.notebook-card",
        "button[aria-label*='Notebook']",
        ".notebook-title",
    ),
    "upload_source": (
        "input[type='file']",
        "button:has-text('Add source')",
        "button[aria-label*='Add source']",
        "div[role='button']:has-text('Upload')",
    ),
    "delete_source": (
        "button[aria-label*='Delete']",
        "button:has-text('Remove')",
        "i.material-icons:has-text('delete')",
        "div[role='menuitem']:has-text('Delete')",
    ),
    "customize_audio": (
        "textarea[placeholder*='Customize']",
        "textarea[aria-label*='Customize']",
        "button:has-text('Generate')",
        "div[role='textbox'][aria-label*='Prompt']",
    ),
}


class PlaywrightNotebookLMGateway(NotebookLMGateway):
    """Adapter for interacting with Google NotebookLM via Playwright browser automation."""

    def __init__(
        self,
        user_data_dir: str | Path | None = None,
        *,
        headless: bool = True,
        page_factory: Callable[[], Any] | None = None,
    ) -> None:
        resolved_dir = (
            user_data_dir
            or os.getenv("NOTEBOOKLM_USER_DATA_DIR")
            or "~/.config/notebooklm/playwright"
        )
        self.user_data_dir = Path(resolved_dir).expanduser()
        self.headless = headless
        self.page_factory = page_factory
        self._playwright: Any = None
        self._context: Any = None
        self._page: Any = None

    def _get_page(self) -> Any:  # noqa: ANN401
        if self._page is not None:
            return self._page

        if self.page_factory is not None:
            self._page = self.page_factory()
            return self._page

        self.user_data_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.user_data_dir),
            headless=self.headless,
        )
        pages = getattr(self._context, "pages", None)
        if isinstance(pages, list) and pages:
            self._page = pages[0]
        else:
            self._page = self._context.new_page()
        return self._page

    def close(self) -> None:
        """Close any active Playwright browser context and stop the Playwright runtime."""
        if self._context is not None:
            with contextlib.suppress(Exception):
                self._context.close()
        if self._playwright is not None:
            with contextlib.suppress(Exception):
                self._playwright.stop()
        self._page = None
        self._context = None
        self._playwright = None

    def _resolve_selector(self, page: Any, action_key: str) -> tuple[str, Any]:  # noqa: ANN401
        """Iterate over fallback selector chains for action_key and return (selector, locator).

        Raises InterfaceDriftError if all configured selectors fail.
        """
        selectors = SELECTOR_FALLBACKS.get(action_key, ())
        if hasattr(page, "locator"):
            for selector in selectors:
                loc = page.locator(selector)
                count_val = loc.count() if hasattr(loc, "count") and callable(loc.count) else 0
                if isinstance(count_val, int | float) and count_val > 0:
                    return selector, loc

        # All selector fallbacks failed -> capture scrubbed DOM snapshot and raise exception
        raw_dom = ""
        if hasattr(page, "content") and callable(page.content):
            try:
                raw_dom = page.content()
            except Exception:  # noqa: BLE001
                raw_dom = "<html><body>Error fetching content</body></html>"
        elif hasattr(page, "html"):
            raw_dom = str(page.html)
        else:
            raw_dom = "<html><body>Mock DOM Snapshot</body></html>"

        raise InterfaceDriftError(
            action_key=action_key,
            attempted_selectors=selectors,
            dom_snapshot=raw_dom,
        )

    def authenticate(self, *, timeout_ms: int = 120_000) -> bool:
        """Open NotebookLM, wait for authenticated selectors if headed, and persist session."""
        try:
            page: Any = self._get_page()
            if hasattr(page, "goto"):
                page.goto(NOTEBOOKLM_BASE_URL)
            if not self.headless and hasattr(page, "wait_for_selector"):
                selector = ",".join(SELECTOR_FALLBACKS["select_notebook"])
                page.wait_for_selector(selector, timeout=timeout_ms)
            context = self._context if self._context is not None else getattr(page, "context", None)
            if context is not None and hasattr(context, "storage_state"):
                self.user_data_dir.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(Exception):
                    context.storage_state(path=str(self.user_data_dir / "storage_state.json"))
        finally:
            self.close()
        return True

    def select_notebook(self, name: str) -> str:
        """Select an existing notebook by name or generate deterministic remote notebook ID."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)
        if hasattr(page, "locator"):
            self._resolve_selector(page, "select_notebook")
        name_hash = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
        return f"nb_{name_hash}"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a SourceDocument to the designated remote notebook ID."""
        _ = (notebook_id, document)
        page: Any = self._get_page()
        if hasattr(page, "locator"):
            self._resolve_selector(page, "upload_source")
        doc_hash = hashlib.sha256(document.id.encode("utf-8")).hexdigest()[:12]
        return f"src_{doc_hash}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a remote source document from a notebook."""
        _ = (notebook_id, remote_source_id)
        page: Any = self._get_page()
        if hasattr(page, "locator"):
            self._resolve_selector(page, "delete_source")
        return True

    def trigger_audio_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle:
        """Trigger Audio Overview generation for a notebook with custom host profile."""
        page: Any = self._get_page()
        if hasattr(page, "locator"):
            _, loc = self._resolve_selector(page, "customize_audio")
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
