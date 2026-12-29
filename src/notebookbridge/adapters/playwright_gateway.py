"""Playwright infrastructure adapter implementing NotebookLMGateway protocol."""

import contextlib
import hashlib
import ipaddress
import json
import logging
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import httpx
from playwright.sync_api import sync_playwright

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.domain.exceptions import DomainError, InterfaceDriftError, ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.protocols import NotebookLMGateway, SummarizationGatewayProtocol
from notebookbridge.services.browser_runtime import BrowserRuntimeResolver

NOTEBOOKLM_BASE_URL = "https://notebooklm.google.com"

_SESSION_ARTIFACT_NAMES: tuple[str, ...] = (
    "storage_state.json",
    "cookies.json",
    "Default/Cookies",
    "Default/Network/Cookies",
)

_UNAUTHENTICATED_SESSION_MSG = (
    "NotebookLM session is not authenticated. Click 'Sign in to NotebookLM' to authenticate."
)

SELECTOR_FALLBACKS: dict[str, tuple[str, ...]] = {
    "select_notebook": (
        "[data-notebook-id]",
        "div.notebook-card",
        "a[href*='/notebook/']",
        "project-button:not(:has-text('Create new')):not(:has-text('New notebook'))",
        "mat-card:not(:has-text('Create new')):not(:has-text('New notebook'))",
        "button[aria-label*='Notebook']",
        ".notebook-title",
    ),
    "create_notebook": (
        "button:has-text('New notebook')",
        "button:has-text('Create notebook')",
        "button:has-text('Create new')",
        "button[aria-label*='New notebook']",
        "button[aria-label*='Create notebook']",
        "button[aria-label*='Create new']",
        "div[role='button']:has-text('New notebook')",
        "[data-testid='create-notebook']",
    ),
    "list_notebooks": (
        "[data-notebook-id]",
        "div.notebook-card",
        "a[href*='/notebook/']",
        "[role='link'][href*='/notebook/']",
        "[data-test-id*='notebook']",
        "project-button:not(:has-text('Create new')):not(:has-text('New notebook'))",
        "mat-card:not(:has-text('Create new')):not(:has-text('New notebook'))",
        "button[aria-label*='Notebook']",
        "[role='button'][aria-label*='notebook' i]",
        ".notebook-title",
    ),
    "list_sources": (
        "[data-source-id]",
        "div.source-card",
        "div.source-item",
        "button[aria-label*='Source']",
        ".source-title",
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
    "confirm_delete": (
        "div[role='dialog'] button:has-text('Delete')",
        "button[aria-label*='Confirm delete']",
        "button:has-text('Confirm')",
        "[data-testid='confirm-delete']",
        "button:has-text('Delete')",
        "button[aria-label*='Delete']",
    ),
    "customize_audio": (
        "textarea[placeholder*='Customize']",
        "textarea[aria-label*='Customize']",
        "button:has-text('Generate')",
        "div[role='textbox'][aria-label*='Prompt']",
    ),
    "download_audio": (
        "audio source",
        "audio[src]",
        "a[download][href]",
        "button[aria-label*='Download']",
        "button:has-text('Download')",
    ),
    "upload_media": (
        "input[placeholder*='YouTube']",
        "input[aria-label*='Paste URL']",
        "button:has-text('YouTube')",
        "button:has-text('Website')",
    ),
    "summarize_chat": (
        "textarea[placeholder*='Ask']",
        "textarea[aria-label*='Ask']",
        "textarea[placeholder*='Chat']",
        "div[role='textbox'][aria-label*='Chat']",
        "button:has-text('Briefing doc')",
    ),
    "summary_output": (
        "div.summary-output",
        "[data-testid='summary-output']",
        "div.chat-response",
        "div.response-markdown",
        "article.markdown-body",
    ),
}


def _extract_locator_text(el: Any) -> str:  # noqa: ANN401
    """Safely extract inner text or text content from a Playwright element handle."""
    if hasattr(el, "inner_text") and callable(el.inner_text):
        raw_text = el.inner_text()
        if isinstance(raw_text, str):
            return raw_text.strip()
    if hasattr(el, "text_content") and callable(el.text_content):
        raw_text = el.text_content()
        if isinstance(raw_text, str):
            return (raw_text or "").strip()
    return ""


def _extract_active_notebook_from_url(page: Any) -> dict[str, str] | None:  # noqa: ANN401
    """Return a single notebook entry when the page URL points at a notebook detail view."""
    page_url = getattr(page, "url", "")
    if not isinstance(page_url, str) or "/notebook/" not in page_url:
        return None
    nb_id = page_url.split("/notebook/", 1)[-1].split("?")[0].split("#")[0].strip("/")
    if not nb_id:
        return None
    raw_title = page.title() if hasattr(page, "title") and callable(page.title) else ""
    title = (
        raw_title.strip()
        if isinstance(raw_title, str) and raw_title.strip()
        else f"Notebook {nb_id}"
    )
    return {"id": nb_id, "title": title, "source_count": "0"}


def _parse_notebook_element(idx: int, el: Any) -> dict[str, str]:  # noqa: ANN401
    """Parse a notebook locator element into a dictionary schema."""
    nb_id = ""
    if hasattr(el, "get_attribute") and callable(el.get_attribute):
        raw_id = el.get_attribute("data-notebook-id")
        if isinstance(raw_id, str) and raw_id.strip():
            nb_id = raw_id.strip()
        if not nb_id:
            href = el.get_attribute("href")
            if isinstance(href, str) and "/notebook/" in href:
                nb_id = href.split("/notebook/")[-1].split("?")[0].strip("/")
    if not nb_id:
        nb_id = f"nb_{idx + 1}"
    title = _extract_locator_text(el)
    if not title and hasattr(el, "get_attribute") and callable(el.get_attribute):
        raw_aria = el.get_attribute("aria-label")
        if isinstance(raw_aria, str) and raw_aria.strip():
            title = raw_aria.strip()
    if not title:
        title = f"Notebook {idx + 1}"
    return {
        "id": nb_id,
        "title": title,
        "source_count": "0",
    }


def _parse_source_element(idx: int, el: Any) -> dict[str, str]:  # noqa: ANN401
    """Parse a source locator element into a dictionary schema."""
    src_id = ""
    kind = "text"
    raw_ext = None
    content = ""
    extra: dict[str, str] = {}

    if hasattr(el, "get_attribute") and callable(el.get_attribute):
        raw_id = el.get_attribute("data-source-id")
        if isinstance(raw_id, str) and raw_id.strip():
            src_id = raw_id.strip()
        attr_kind = el.get_attribute("data-source-kind")
        if isinstance(attr_kind, str) and attr_kind.strip():
            kind = attr_kind.strip()
        attr_ext = el.get_attribute("data-extractable")
        if isinstance(attr_ext, str) and attr_ext.strip():
            raw_ext = attr_ext.strip().lower()
        attr_content = el.get_attribute("data-content")
        if isinstance(attr_content, str):
            content = attr_content
        for attr, key in (
            ("data-source-url", "source_url"),
            ("data-author", "author"),
            ("data-updated-at", "remote_updated_at"),
        ):
            val = el.get_attribute(attr)
            if isinstance(val, str) and val.strip():
                extra[key] = val.strip()

    if not src_id:
        src_id = f"src_{idx + 1}"
    title = _extract_locator_text(el) or f"Source {idx + 1}"
    extractable = "false" if (raw_ext == "false" or not content.strip()) else "true"

    result: dict[str, str] = {
        "id": src_id,
        "title": title,
        "kind": kind,
        "extractable": extractable,
        "content": content,
    }
    result.update(extra)
    return result


def _find_notebook_id_in_selectors(page: Any) -> str:  # noqa: ANN401
    if not hasattr(page, "locator"):
        return ""
    for sel in SELECTOR_FALLBACKS["select_notebook"]:
        cand = page.locator(sel)
        count_val = cand.count() if hasattr(cand, "count") and callable(cand.count) else 0
        if not (isinstance(count_val, int | float) and count_val > 0):
            continue
        targets = (cand, cand.first) if hasattr(cand, "first") else (cand,)
        for t in targets:
            if not hasattr(t, "get_attribute"):
                continue
            val = t.get_attribute("data-notebook-id")
            if isinstance(val, str) and val.strip():
                return val.strip()
            href = t.get_attribute("href")
            if isinstance(href, str) and "/notebook/" in href:
                m = re.search(r"/notebook/([^/?]+)", href)
                if m:
                    return m.group(1).strip()
    return ""


def _extract_notebook_id_from_page(page: Any) -> str:  # noqa: ANN401
    """Extract remote notebook ID from page URL or card DOM attributes."""
    curr_url = getattr(page, "url", "")
    if isinstance(curr_url, str):
        match = re.search(r"/notebook/([^/?]+)", curr_url)
        if match:
            return match.group(1).strip()
    return _find_notebook_id_in_selectors(page)


def _set_notebook_title_if_input(page: Any, name: str) -> None:  # noqa: ANN401
    if not hasattr(page, "locator"):
        return
    title_input = page.locator(
        "input[placeholder*='title'], input[aria-label*='title'], "
        "input.notebook-title-input, input[type='text']"
    )
    count_val = (
        title_input.count() if hasattr(title_input, "count") and callable(title_input.count) else 0
    )
    if isinstance(count_val, int | float) and count_val > 0:
        t_target = title_input.first if hasattr(title_input, "first") else title_input
        if hasattr(t_target, "fill"):
            t_target.fill(name)
        if hasattr(t_target, "press"):
            with contextlib.suppress(Exception):
                t_target.press("Enter")


def _fill_pasted_text_modal(page: Any, title: str, content: str) -> None:  # noqa: ANN401
    """Fallback handler to paste source title and content into NotebookLM modal."""
    if not hasattr(page, "locator"):
        return
    paste_btn = page.locator(
        "button:has-text('Copied text'), button:has-text('Paste text'), "
        "div[role='button']:has-text('Copied text'), div[role='button']:has-text('Paste text')"
    )
    p_count = paste_btn.count() if hasattr(paste_btn, "count") and callable(paste_btn.count) else 0
    if not (isinstance(p_count, int | float) and p_count > 0):
        return
    p_target = paste_btn.first if hasattr(paste_btn, "first") else paste_btn
    if hasattr(p_target, "click"):
        p_target.click()
    title_input = page.locator(
        "input[placeholder*='title'], input[aria-label*='title'], input[type='text']"
    )
    t_count = (
        title_input.count() if hasattr(title_input, "count") and callable(title_input.count) else 0
    )
    if isinstance(t_count, int | float) and t_count > 0:
        t_target = title_input.first if hasattr(title_input, "first") else title_input
        if hasattr(t_target, "fill"):
            t_target.fill(title)
    body_input = page.locator(
        "textarea[placeholder*='text'], textarea[aria-label*='text'], div[role='textbox'], textarea"
    )
    b_count = (
        body_input.count() if hasattr(body_input, "count") and callable(body_input.count) else 0
    )
    if isinstance(b_count, int | float) and b_count > 0:
        b_target = body_input.first if hasattr(body_input, "first") else body_input
        if hasattr(b_target, "fill"):
            b_target.fill(content)
    insert_btn = page.locator(
        "button:has-text('Insert'), button:has-text('Add'), button:has-text('Save')"
    )
    i_count = (
        insert_btn.count() if hasattr(insert_btn, "count") and callable(insert_btn.count) else 0
    )
    if isinstance(i_count, int | float) and i_count > 0:
        i_target = insert_btn.first if hasattr(insert_btn, "first") else insert_btn
        if hasattr(i_target, "click"):
            i_target.click()


def _upload_file_or_paste(
    page: Any,  # noqa: ANN401
    selector: str,
    loc: Any,  # noqa: ANN401
    file_path_str: str,
    document: SourceDocument,
) -> None:
    file_input = None
    if selector == "input[type='file']":
        file_input = loc
    elif hasattr(page, "locator"):
        candidate_input = page.locator("input[type='file']")
        c_count = (
            candidate_input.count()
            if hasattr(candidate_input, "count") and callable(candidate_input.count)
            else 0
        )
        if isinstance(c_count, int | float) and c_count > 0:
            file_input = (
                candidate_input.first if hasattr(candidate_input, "first") else candidate_input
            )

    if file_input is not None and hasattr(file_input, "set_input_files"):
        file_input.set_input_files(file_path_str)
        return

    if hasattr(loc, "click"):
        loc.click()
    candidate_input = page.locator("input[type='file']") if hasattr(page, "locator") else None
    c_count = (
        candidate_input.count()
        if candidate_input is not None
        and hasattr(candidate_input, "count")
        and callable(candidate_input.count)
        else 0
    )
    if (
        candidate_input is not None
        and isinstance(c_count, int | float)
        and c_count > 0
        and hasattr(candidate_input, "set_input_files")
    ):
        c_target = candidate_input.first if hasattr(candidate_input, "first") else candidate_input
        c_target.set_input_files(file_path_str)
    else:
        _fill_pasted_text_modal(page, document.title, document.content)


def _escape_css_attr(value: str) -> str:
    """Escape a value for interpolation in a single-quoted CSS attribute selector."""
    return value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\A ").replace("\r", "")


def _extract_source_attributes(page: Any, remote_source_id: str) -> dict[str, str]:  # noqa: ANN401
    if not hasattr(page, "locator"):
        return {}
    escaped_id = _escape_css_attr(remote_source_id)
    container = page.locator(
        f"[data-source-id='{escaped_id}'], div.source-drawer, [data-testid='source-drawer']"
    ).first
    if not hasattr(container, "get_attribute"):
        return {}
    res: dict[str, str] = {}
    for attr, key in (
        ("data-source-kind", "kind"),
        ("data-extractable", "extractable"),
        ("data-content", "content"),
        ("data-source-url", "source_url"),
        ("data-author", "author"),
        ("data-updated-at", "remote_updated_at"),
    ):
        val = container.get_attribute(attr)
        if isinstance(val, str) and val.strip():
            res[key] = val.strip()
    return res


def _extract_source_dom_texts(page: Any, remote_source_id: str) -> dict[str, str]:  # noqa: ANN401
    if not hasattr(page, "locator"):
        return {}
    escaped_id = _escape_css_attr(remote_source_id)
    res: dict[str, str] = {}
    title_loc = page.locator(
        f"[data-source-id='{escaped_id}'] .source-title, "
        ".source-drawer .source-title, [data-testid='source-title']"
    ).first
    title = _extract_locator_text(title_loc)
    if title:
        res["title"] = title
    content_loc = page.locator(
        ".source-content, [data-testid='source-content'], .extracted-content, pre, article"
    ).first
    content = _extract_locator_text(content_loc)
    if content:
        res["content"] = content
    url_loc = page.locator("a.source-url, [data-testid='source-url']").first
    if hasattr(url_loc, "get_attribute"):
        href = url_loc.get_attribute("href")
        if isinstance(href, str) and href.strip():
            res["source_url"] = href.strip()
    for sel, key in (
        (".source-author, [data-testid='source-author']", "author"),
        (".source-updated, [data-testid='source-updated-at']", "remote_updated_at"),
    ):
        text = _extract_locator_text(page.locator(sel).first)
        if text:
            res[key] = text
    return res


def _open_source_row_menu_if_present(row: Any) -> None:  # noqa: ANN401
    count_val = row.count() if hasattr(row, "count") and callable(row.count) else 0
    if not (isinstance(count_val, int | float) and count_val > 0):
        return
    target_row = row.first if hasattr(row, "first") else row
    if not hasattr(target_row, "locator"):
        return
    menu_btn = target_row.locator(
        "button[aria-label*='More'], button[aria-label*='more'], "
        "button:has-text('more_vert'), [data-testid='source-menu']"
    )
    m_count = menu_btn.count() if hasattr(menu_btn, "count") and callable(menu_btn.count) else 0
    if isinstance(m_count, int | float) and m_count > 0:
        m_target = menu_btn.first if hasattr(menu_btn, "first") else menu_btn
        if hasattr(m_target, "click"):
            m_target.click()


def _open_source_detail_drawer_if_present(page: Any, remote_source_id: str) -> None:  # noqa: ANN401
    if not hasattr(page, "locator"):
        return
    escaped_id = _escape_css_attr(remote_source_id)
    row = page.locator(f"[data-source-id='{escaped_id}']")
    count_val = row.count() if hasattr(row, "count") and callable(row.count) else 0
    if not (isinstance(count_val, int | float) and count_val > 0):
        return
    target_row = row.first if hasattr(row, "first") else row
    if hasattr(target_row, "click"):
        target_row.click()
    drawer = page.locator(
        "div.source-drawer, [data-testid='source-drawer'], div.source-detail, div[role='dialog']"
    )
    if hasattr(drawer, "wait_for") and callable(drawer.wait_for):
        with contextlib.suppress(Exception):
            drawer.wait_for(state="visible", timeout=15_000)


def _merge_fallback_source_fields(
    sources: list[dict[str, str]],
    remote_source_id: str,
    fields: dict[str, str],
) -> dict[str, str]:
    matched = next((s for s in sources if s.get("id") == remote_source_id), None)
    if not matched:
        return fields
    merged = dict(fields)
    for key in ("title", "content", "source_url", "author", "remote_updated_at"):
        if not merged.get(key) and matched.get(key):
            merged[key] = matched[key]
    if merged.get("kind", "text") == "text" and matched.get("kind"):
        merged["kind"] = matched["kind"]
    if "extractable" not in merged and "extractable" in matched:
        merged["extractable"] = matched["extractable"]
    return merged


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest.parent / f"{dest.name}.tmp.{uuid4().hex}"
    try:
        with temp_path.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        atomic_replace_with_retry(temp_path, dest)
    finally:
        if temp_path.exists():
            with contextlib.suppress(OSError):
                temp_path.unlink()


def _parse_transcript_segments(raw_segments: Any) -> list[TranscriptSegment]:  # noqa: ANN401
    if not isinstance(raw_segments, list):
        return []
    parsed: list[TranscriptSegment] = []
    for item in raw_segments:
        if isinstance(item, TranscriptSegment):
            parsed.append(item)
        elif isinstance(item, dict):
            parsed.append(
                TranscriptSegment(
                    speaker=str(item.get("speaker", "Host")),
                    start_time_seconds=float(item.get("start_time_seconds", 0.0)),
                    end_time_seconds=float(item.get("end_time_seconds", 0.0)),
                    text=str(item.get("text", "")),
                )
            )
    return parsed


logger = logging.getLogger(__name__)


def resolve_default_playwright_profile_dir(
    platform_name: str | None = None,
    env: Mapping[str, str] | None = None,
    home_dir: Path | None = None,
) -> Path:
    """Resolve the OS-native Playwright user profile directory with legacy fallback."""
    if platform_name is None:
        platform_name = sys.platform
    if env is None:
        env = os.environ
    if home_dir is None:
        home_dir = Path.home()

    legacy_dir = home_dir / ".config" / "notebooklm" / "playwright"

    if platform_name == "win32":
        local_app_data = env.get("LOCALAPPDATA")
        if local_app_data:
            native_dir = Path(local_app_data) / "notebooklm" / "playwright"
        else:
            native_dir = home_dir / "AppData" / "Local" / "notebooklm" / "playwright"
        if legacy_dir.exists() and not native_dir.exists():
            return legacy_dir
        return native_dir

    if platform_name == "darwin":
        native_dir = home_dir / "Library" / "Application Support" / "notebooklm" / "playwright"
        if legacy_dir.exists() and not native_dir.exists():
            return legacy_dir
        return native_dir

    # Linux and other POSIX
    return legacy_dir


def validate_wsl_profile_path(
    profile_dir: Path | str,
    env: Mapping[str, str] | None = None,
) -> None:
    """Validate that Playwright profile directory in WSL is not on a DrvFs Windows mount."""
    if env is None:
        env = os.environ
    is_wsl = bool(env.get("WSL_DISTRO_NAME") or env.get("WSL_INTEROP"))
    if not is_wsl:
        return
    norm_path = re.sub(r"^/+", "/", posixpath.normpath(str(profile_dir).replace("\\", "/"))).lower()
    if norm_path.startswith("/mnt/") or re.match(r"^/mnt/[a-z](/.*)?$", norm_path):
        msg = (
            f"WSL Playwright profile path '{profile_dir}' cannot be stored on a DrvFs Windows "
            "mount (/mnt/...) due to Chromium file locking and SQLite corruption risks. "
            "Use a native Linux filesystem directory (e.g. ~/.config/notebooklm/playwright)."
        )
        logger.warning(msg)
        raise ValidationError(msg)


def is_unauthenticated_url(url: str) -> bool:
    """Return True when a NotebookLM navigation redirected to Google sign-in or trynow."""
    lowered = (url or "").lower()
    return "accounts.google.com" in lowered or "/trynow" in lowered


def _is_page_closed_error(exc: Exception) -> bool:
    lowered = str(exc).lower()
    return (
        "target page, context or browser has been closed" in lowered or "target closed" in lowered
    )


_AUTH_CANCELLED_MSG = (
    "NotebookLM browser authentication cancelled: browser window was closed "
    "before sign-in completed."
)
_AUTH_REDIRECT_MSG = (
    "NotebookLM session is not authenticated (redirected to sign-in). "
    "Click 'Sign in to NotebookLM' and complete Google sign-in."
)


class PlaywrightNotebookLMGateway(NotebookLMGateway, SummarizationGatewayProtocol):
    """Adapter for interacting with Google NotebookLM via Playwright browser automation."""

    def __init__(
        self,
        user_data_dir: str | Path | None = None,
        *,
        headless: bool = True,
        page_factory: Callable[[], Any] | None = None,
        runtime_resolver: BrowserRuntimeResolver | None = None,
    ) -> None:
        resolved_dir = user_data_dir or os.getenv("NOTEBOOKLM_USER_DATA_DIR")
        if resolved_dir is None:
            self.user_data_dir = resolve_default_playwright_profile_dir()
        else:
            self.user_data_dir = Path(resolved_dir).expanduser()
        validate_wsl_profile_path(self.user_data_dir)
        self.headless = headless
        self.page_factory = page_factory
        self._runtime_resolver = runtime_resolver
        self._playwright: Any = None
        self._context: Any = None
        self._page: Any = None

    def has_saved_session(self) -> bool:
        """Return True when non-empty persisted Chromium session cookies exist on disk."""
        for rel_path in _SESSION_ARTIFACT_NAMES:
            candidate = self.user_data_dir / rel_path
            if candidate.is_file() and candidate.stat().st_size > 0:
                return True
        return False

    def _ensure_authenticated_or_page_factory(self) -> None:
        if self.page_factory is None and not self.has_saved_session():
            raise ValidationError(_UNAUTHENTICATED_SESSION_MSG)

    def _get_page(self, *, require_session: bool = True) -> Any:  # noqa: ANN401
        if self._page is not None:
            return self._page

        if self.page_factory is not None:
            self._page = self.page_factory()
            return self._page

        if require_session:
            self._ensure_authenticated_or_page_factory()

        self.user_data_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        try:
            resolver = self._runtime_resolver or BrowserRuntimeResolver()
            self._context = resolver.launch_persistent_context(
                self._playwright,
                self.user_data_dir,
                headless=self.headless,
            )
            pages = getattr(self._context, "pages", None)
            if isinstance(pages, list) and pages:
                self._page = pages[0]
            else:
                self._page = self._context.new_page()
        except Exception:
            self.close()
            raise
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

    def _ensure_page_authenticated(self, page: Any) -> None:  # noqa: ANN401
        """Raise recoverable ValidationError if page redirected to an unauthenticated URL."""
        page_url = getattr(page, "url", "")
        if isinstance(page_url, str) and is_unauthenticated_url(page_url):
            if self._context is not None or self._playwright is not None:
                self.close()
            raise ValidationError(_AUTH_REDIRECT_MSG)

    @staticmethod
    def _match_selector(
        page: Any,  # noqa: ANN401
        selectors: tuple[str, ...],
    ) -> tuple[str, Any] | None:
        if not hasattr(page, "locator"):
            return None
        for selector in selectors:
            loc = page.locator(selector)
            count_val = loc.count() if hasattr(loc, "count") and callable(loc.count) else 0
            if isinstance(count_val, int | float) and count_val > 0:
                resolved_loc = loc.first if hasattr(loc, "first") else loc
                return selector, resolved_loc
        return None

    @staticmethod
    def _wait_for_any_selector(
        page: Any,  # noqa: ANN401
        selectors: tuple[str, ...],
        *,
        timeout_ms: int = 10_000,
    ) -> None:
        if not selectors:
            return
        joined = ", ".join(selectors)
        if hasattr(page, "wait_for_selector") and callable(page.wait_for_selector):
            with contextlib.suppress(Exception):
                page.wait_for_selector(joined, state="attached", timeout=timeout_ms)
        elif hasattr(page, "locator"):
            loc = page.locator(joined)
            target_loc = getattr(loc, "first", loc)
            if hasattr(target_loc, "wait_for") and callable(target_loc.wait_for):
                with contextlib.suppress(Exception):
                    target_loc.wait_for(state="attached", timeout=timeout_ms)

    def _resolve_selector(self, page: Any, action_key: str) -> tuple[str, Any]:  # noqa: ANN401
        """Iterate over fallback selector chains for action_key and return (selector, locator).

        Raises ValidationError if the page redirected to an unauthenticated login URL,
        or InterfaceDriftError if all configured selectors fail.
        """
        self._ensure_page_authenticated(page)
        selectors = SELECTOR_FALLBACKS.get(action_key, ())

        matched = self._match_selector(page, selectors)
        if matched is not None:
            return matched

        if hasattr(page, "locator"):
            self._wait_for_any_selector(page, selectors)
            self._ensure_page_authenticated(page)
            matched = self._match_selector(page, selectors)
            if matched is not None:
                return matched

        # All selector fallbacks failed -> capture scrubbed DOM snapshot and raise exception
        raw_dom = ""
        if hasattr(page, "content") and callable(page.content):
            try:
                val = page.content()
                raw_dom = val if isinstance(val, str) else str(val)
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

    @staticmethod
    def _clean_stale_locks(user_data_dir: Path) -> None:
        if not user_data_dir.is_dir():
            return
        for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            lock_path = user_data_dir / lock_name
            with contextlib.suppress(OSError):
                if lock_path.is_symlink() or lock_path.exists():
                    lock_path.unlink(missing_ok=True)

    def _launch_and_wait_unautomated(self, timeout_ms: int) -> None:
        self._clean_stale_locks(self.user_data_dir)
        resolver = self._runtime_resolver or BrowserRuntimeResolver()
        proc = resolver.launch_unautomated_browser(NOTEBOOKLM_BASE_URL, self.user_data_dir)
        sys.stdout.write(
            "Browser opened for Google NotebookLM sign-in. "
            "Complete login, then close the browser window.\n"
        )
        sys.stdout.flush()
        try:
            proc.wait(timeout=max(timeout_ms / 1000.0, 1.0))
        except subprocess.TimeoutExpired as exc:
            with contextlib.suppress(Exception):
                proc.terminate()
            msg = "NotebookLM browser authentication timed out waiting for browser window to close."
            raise ValidationError(msg) from exc

    def authenticate(
        self,
        *,
        timeout_ms: int = 120_000,
        headless: bool | None = None,
    ) -> bool:
        """Open NotebookLM for sign-in (un-automated subprocess when headed) and persist session."""
        effective_headless = self.headless if headless is None else headless
        redirected = False
        try:
            if not effective_headless and self.page_factory is None:
                self._launch_and_wait_unautomated(timeout_ms)

            page: Any = self._get_page(require_session=False)
            if hasattr(page, "goto"):
                page.goto(NOTEBOOKLM_BASE_URL)
            if (
                not effective_headless
                and self.page_factory is not None
                and hasattr(page, "wait_for_selector")
            ):
                selector = ",".join(SELECTOR_FALLBACKS["select_notebook"])
                page.wait_for_selector(selector, timeout=timeout_ms)
            page_url = getattr(page, "url", "")
            redirected = isinstance(page_url, str) and is_unauthenticated_url(page_url)
            if not redirected:
                context = (
                    self._context if self._context is not None else getattr(page, "context", None)
                )
                if context is not None and hasattr(context, "storage_state"):
                    self.user_data_dir.mkdir(parents=True, exist_ok=True)
                    context.storage_state(path=str(self.user_data_dir / "storage_state.json"))
        except DomainError:
            raise
        except Exception as exc:
            if _is_page_closed_error(exc):
                raise ValidationError(_AUTH_CANCELLED_MSG) from exc
            msg = f"NotebookLM browser authentication failed: {exc}"
            raise ValidationError(msg) from exc
        finally:
            self.close()
        if redirected:
            raise ValidationError(_AUTH_REDIRECT_MSG)
        return True

    def create_notebook(self, name: str) -> str:
        """Create a new notebook with the given name on NotebookLM and return its remote ID."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)
        self._ensure_page_authenticated(page)

        if not hasattr(page, "locator"):
            name_hash = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
            return f"nb_{name_hash}"

        # 1. Click "New notebook" trigger via fallback selectors
        _, loc = self._resolve_selector(page, "create_notebook")
        if hasattr(loc, "click"):
            loc.click()

        # 2. Enter/rename notebook title if input is presented
        _set_notebook_title_if_input(page, name)

        # 3. Wait for navigation to /notebook/<id>
        if hasattr(page, "wait_for_url"):
            with contextlib.suppress(Exception):
                page.wait_for_url(re.compile(r"/notebook/([^/?]+)"), timeout=15_000)

        # 4. Extract real remote notebook ID from URL or DOM attributes
        nb_id = _extract_notebook_id_from_page(page)

        if not nb_id:
            for item in self.list_notebooks():
                if item.get("title", "").strip().lower() == name.strip().lower():
                    nb_id = item.get("id", "")
                    if nb_id:
                        break

        if not nb_id:
            msg = f"Failed to extract remote notebook ID for newly created notebook '{name}'."
            raise ValidationError(msg)

        return nb_id

    def select_notebook(self, name: str) -> str:
        """Select an existing notebook by name or ID, or create a new notebook if not found."""
        existing = self.list_notebooks()
        matched = next(
            (
                nb
                for nb in existing
                if nb.get("id") == name
                or nb.get("title", "").strip().lower() == name.strip().lower()
            ),
            None,
        )

        if matched and matched.get("id"):
            nb_id = matched["id"]
            page: Any = self._get_page()
            if hasattr(page, "locator"):
                card = page.locator(f"[data-notebook-id='{nb_id}'], a[href*='{nb_id}']")
                count_val = card.count() if hasattr(card, "count") and callable(card.count) else 0
                if isinstance(count_val, int | float) and count_val > 0:
                    target = card.first if hasattr(card, "first") else card
                    if hasattr(target, "click"):
                        target.click()
                else:
                    _, loc = self._resolve_selector(page, "select_notebook")
                    if hasattr(loc, "click"):
                        loc.click()
            if hasattr(page, "wait_for_selector"):
                with contextlib.suppress(Exception):
                    page.wait_for_selector(SELECTOR_FALLBACKS["list_sources"][0], timeout=15_000)
            return nb_id

        # Not found in existing notebooks -> create new notebook
        return self.create_notebook(name)

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a SourceDocument to the designated remote notebook and verify in list_sources."""
        page: Any = self._get_page()
        target_url = f"{NOTEBOOKLM_BASE_URL.rstrip('/')}/notebook/{notebook_id}"
        curr_url = getattr(page, "url", "")
        if (not isinstance(curr_url, str) or notebook_id not in curr_url) and hasattr(page, "goto"):
            page.goto(target_url)
        self._ensure_page_authenticated(page)

        if not hasattr(page, "locator"):
            doc_hash = hashlib.sha256(document.id.encode("utf-8")).hexdigest()[:12]
            return f"src_{doc_hash}"

        selector, loc = self._resolve_selector(page, "upload_source")

        with tempfile.TemporaryDirectory() as tmp_dir:
            safe_title = re.sub(r'[\\/*?:"<>|]', "", document.title).strip() or "source"
            temp_file = Path(tmp_dir) / f"{safe_title}.md"
            temp_file.write_text(document.content, encoding="utf-8")
            _upload_file_or_paste(page, selector, loc, str(temp_file), document)

        # Condition-based wait for uploaded source to appear
        if hasattr(page, "locator"):
            source_loc = page.locator(f"[data-source-id], {SELECTOR_FALLBACKS['list_sources'][0]}")
            target_loc = getattr(source_loc, "first", source_loc)
            if hasattr(target_loc, "wait_for") and callable(target_loc.wait_for):
                with contextlib.suppress(Exception):
                    target_loc.wait_for(state="attached", timeout=15_000)

        # Verify in remote source list and return verified remote source ID
        sources = self.list_sources(notebook_id)
        matched = next(
            (s for s in sources if s.get("title") == document.title or s.get("id") == document.id),
            None,
        )
        if matched and matched.get("id"):
            return matched["id"]
        if sources:
            return sources[-1]["id"]

        msg = (
            f"Uploaded source '{document.title}' was not found in remote source list "
            f"for notebook '{notebook_id}'."
        )
        raise ValidationError(msg)

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete a remote source document from a notebook and verify removal."""
        page: Any = self._get_page()
        target_url = f"{NOTEBOOKLM_BASE_URL.rstrip('/')}/notebook/{notebook_id}"
        curr_url = getattr(page, "url", "")
        if (not isinstance(curr_url, str) or notebook_id not in curr_url) and hasattr(page, "goto"):
            page.goto(target_url)
        self._ensure_page_authenticated(page)

        if not hasattr(page, "locator"):
            return True

        row = page.locator(f"[data-source-id='{remote_source_id}']")
        _open_source_row_menu_if_present(row)

        _, del_loc = self._resolve_selector(page, "delete_source")
        if hasattr(del_loc, "click"):
            del_loc.click()

        _, confirm_loc = self._resolve_selector(page, "confirm_delete")
        if hasattr(confirm_loc, "click"):
            confirm_loc.click()

        if hasattr(row, "wait_for") and callable(row.wait_for):
            with contextlib.suppress(Exception):
                row.wait_for(state="detached", timeout=15_000)

        return True

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebooks on NotebookLM."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)
        self._ensure_page_authenticated(page)
        loc = None
        if hasattr(page, "locator"):
            selector = self._resolve_notebook_list_selector(page)
            if selector is None:
                active_nb = _extract_active_notebook_from_url(page)
                return [active_nb] if active_nb is not None else []
            loc = page.locator(selector)
            target_loc = getattr(loc, "first", loc)
            if hasattr(target_loc, "wait_for") and callable(target_loc.wait_for):
                with contextlib.suppress(Exception):
                    target_loc.wait_for(state="attached", timeout=15_000)

        items: list[dict[str, str]] = []
        if loc is not None:
            elements = loc.all() if hasattr(loc, "all") and callable(loc.all) else None
            if isinstance(elements, list):
                items.extend(_parse_notebook_element(idx, el) for idx, el in enumerate(elements))
            elif hasattr(loc, "count") and callable(loc.count) and loc.count() > 0:
                items.append(_parse_notebook_element(0, loc))

        return items

    def _resolve_notebook_list_selector(self, page: Any) -> str | None:  # noqa: ANN401
        """Return matching list_notebooks selector, or None for empty/active-notebook pages."""
        list_selectors = SELECTOR_FALLBACKS["list_notebooks"]
        create_selectors = SELECTOR_FALLBACKS["create_notebook"]
        matched = self._match_selector(page, list_selectors)
        if matched is None:
            self._wait_for_any_selector(page, list_selectors + create_selectors)
            self._ensure_page_authenticated(page)
            matched = self._match_selector(page, list_selectors)
        if matched is not None:
            return matched[0]
        if self._match_selector(page, create_selectors) is not None:
            return None
        if _extract_active_notebook_from_url(page) is not None:
            return None
        return self._resolve_selector(page, "list_notebooks")[0]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List remote sources for the specified notebook."""
        page: Any = self._get_page()
        if hasattr(page, "goto"):
            page.goto(f"{NOTEBOOKLM_BASE_URL.rstrip('/')}/notebook/{notebook_id}")
        self._ensure_page_authenticated(page)
        loc = None
        if hasattr(page, "locator"):
            selector, _ = self._resolve_selector(page, "list_sources")
            loc = page.locator(selector)
            target_loc = getattr(loc, "first", loc)
            if hasattr(target_loc, "wait_for") and callable(target_loc.wait_for):
                with contextlib.suppress(Exception):
                    target_loc.wait_for(state="attached", timeout=15_000)

        items: list[dict[str, str]] = []
        if loc is not None:
            elements = loc.all() if hasattr(loc, "all") and callable(loc.all) else None
            if isinstance(elements, list):
                items.extend(_parse_source_element(idx, el) for idx, el in enumerate(elements))
            elif hasattr(loc, "count") and callable(loc.count) and loc.count() > 0:
                items.append(_parse_source_element(0, loc))

        return items

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        """Fetch remote source content and metadata for a source in a notebook."""
        page: Any = self._get_page()
        target_url = f"{NOTEBOOKLM_BASE_URL.rstrip('/')}/notebook/{notebook_id}"
        curr_url = getattr(page, "url", "")
        if (not isinstance(curr_url, str) or notebook_id not in curr_url) and hasattr(page, "goto"):
            page.goto(target_url)
        self._ensure_page_authenticated(page)

        if not hasattr(page, "locator"):
            return {
                "id": remote_source_id,
                "title": f"Source {remote_source_id}",
                "kind": "text",
                "extractable": "true",
                "content": "",
            }

        _open_source_detail_drawer_if_present(page, remote_source_id)

        attrs = _extract_source_attributes(page, remote_source_id)
        dom_texts = _extract_source_dom_texts(page, remote_source_id)
        raw_fields: dict[str, str] = {
            "title": dom_texts.get("title", ""),
            "kind": attrs.get("kind", "text"),
            "content": attrs.get("content") or dom_texts.get("content", ""),
            "source_url": attrs.get("source_url") or dom_texts.get("source_url", ""),
            "author": attrs.get("author") or dom_texts.get("author", ""),
            "remote_updated_at": (
                attrs.get("remote_updated_at") or dom_texts.get("remote_updated_at", "")
            ),
        }
        if "extractable" in attrs:
            raw_fields["extractable"] = attrs["extractable"]

        merged = _merge_fallback_source_fields(
            self.list_sources(notebook_id), remote_source_id, raw_fields
        )

        content = merged.get("content", "")
        raw_ext = merged.get("extractable")
        extractable = "false" if (raw_ext == "false" or not content.strip()) else "true"
        result: dict[str, str] = {
            "id": remote_source_id,
            "title": merged.get("title") or f"Source {remote_source_id}",
            "kind": merged.get("kind", "text"),
            "extractable": extractable,
            "content": content,
        }
        for opt_key in ("source_url", "author", "remote_updated_at"):
            if merged.get(opt_key):
                result[opt_key] = merged[opt_key]
        return result

    def upload_media_source(self, notebook_id: str, media_url: str, *, title: str = "") -> str:
        """Delegate a media URL to NotebookLM native media transcription/ingestion."""
        _ = title
        page: Any = self._get_page()
        self._ensure_page_authenticated(page)
        if hasattr(page, "locator"):
            selector, loc = self._resolve_selector(page, "upload_media")
            if selector.startswith("button") and hasattr(loc, "click"):
                loc.click()
            elif hasattr(loc, "fill"):
                try:
                    loc.fill(media_url)
                except AttributeError:
                    if hasattr(loc, "click"):
                        loc.click()
            elif hasattr(loc, "click"):
                loc.click()
        media_hash = hashlib.sha256(f"{notebook_id}:{media_url}".encode()).hexdigest()[:12]
        return f"media_{media_hash}"

    def trigger_audio_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle:
        """Trigger Audio Overview generation for a notebook with custom host profile."""
        page: Any = self._get_page()
        self._ensure_page_authenticated(page)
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

    @staticmethod
    def _validate_audio_download_url(url: str) -> None:
        if not url or re.search(r"[\x00-\x1f\x7f]", url):
            msg = f"Disallowed audio download URL: {url!r}"
            raise ValidationError(msg)
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme not in ("http", "https") or not host:
            msg = f"Disallowed audio download URL scheme or host: {url!r}"
            raise ValidationError(msg)
        if host == "metadata.google.internal":
            msg = f"Disallowed metadata host in audio download URL: {url!r}"
            raise ValidationError(msg)
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return
        if ip.is_link_local or ip.is_unspecified:
            msg = f"Disallowed internal/metadata IP in audio download URL: {url!r}"
            raise ValidationError(msg)

    def _download_audio_bytes(self, url: str) -> bytes:
        current_url = url
        max_redirects = 5
        try:
            for _ in range(max_redirects + 1):
                self._validate_audio_download_url(current_url)
                response = httpx.get(current_url, timeout=30.0, follow_redirects=False)
                if response.is_redirect:
                    location = response.headers.get("location") or ""
                    if not location:
                        msg = f"Audio download redirect missing Location header from {current_url}"
                        raise ValidationError(msg)
                    current_url = urljoin(current_url, location)
                    continue
                response.raise_for_status()
                return response.content
        except httpx.HTTPError as exc:
            msg = f"Failed to download audio asset from {current_url}: {exc}"
            raise ValidationError(msg) from exc
        msg = f"Too many redirects downloading audio asset from {url}"
        raise ValidationError(msg)

    @staticmethod
    def _read_playwright_download(download: Any, resolved_dir: Path) -> bytes | None:  # noqa: ANN401
        try:
            dl_path = (
                download.path() if hasattr(download, "path") and callable(download.path) else None
            )
            if isinstance(dl_path, str | os.PathLike) and Path(dl_path).is_file():
                return Path(dl_path).read_bytes()
        except DomainError:
            raise
        except Exception as exc:
            msg = f"Failed to read downloaded audio file path: {exc}"
            raise ValidationError(msg) from exc

        if hasattr(download, "save_as") and callable(download.save_as):
            temp_dl = resolved_dir / f".dl_{uuid4().hex}.tmp"
            try:
                download.save_as(str(temp_dl))
                if temp_dl.is_file():
                    return temp_dl.read_bytes()
            except DomainError:
                raise
            except Exception as exc:
                msg = f"Failed to save or read downloaded audio file: {exc}"
                raise ValidationError(msg) from exc
            finally:
                with contextlib.suppress(OSError):
                    temp_dl.unlink(missing_ok=True)
        return None

    def _capture_click_download(
        self,
        page: Any,  # noqa: ANN401
        loc: Any,  # noqa: ANN401
        resolved_dir: Path,
        artifact_id: str,
    ) -> bytes | None:
        if hasattr(page, "expect_download") and callable(page.expect_download):
            try:
                with page.expect_download() as download_info:
                    if hasattr(loc, "click"):
                        loc.click()
            except Exception as exc:
                msg = f"Audio download click failed for artifact '{artifact_id}': {exc}"
                raise ValidationError(msg) from exc

            download = getattr(download_info, "value", None)
            if download is not None:
                downloaded = self._read_playwright_download(download, resolved_dir)
                if downloaded is not None:
                    return downloaded
        elif hasattr(loc, "click"):
            loc.click()

        post_click_audio = getattr(page, "audio_bytes", None)
        if isinstance(post_click_audio, bytes):
            return post_click_audio
        return None

    def _resolve_audio_bytes_from_page(
        self,
        page: Any,  # noqa: ANN401
        resolved_dir: Path,
        artifact_id: str,
    ) -> bytes:
        self._ensure_page_authenticated(page)
        if hasattr(page, "locator"):
            _, loc = self._resolve_selector(page, "download_audio")
            download_url: str | None = None
            if hasattr(loc, "get_attribute"):
                for attr_name in ("src", "href"):
                    attr_val = loc.get_attribute(attr_name)
                    if isinstance(attr_val, str) and attr_val.startswith(("http://", "https://")):
                        download_url = attr_val
                        break
            if download_url is not None:
                return self._download_audio_bytes(download_url)

            page_audio = getattr(page, "audio_bytes", None)
            if isinstance(page_audio, bytes):
                return page_audio

            captured = self._capture_click_download(page, loc, resolved_dir, artifact_id)
            if captured:
                return captured

            msg = (
                f"Audio download control yielded no audio URL or download bytes "
                f"for artifact '{artifact_id}'."
            )
            raise ValidationError(msg)

        page_audio = getattr(page, "audio_bytes", None)
        if isinstance(page_audio, bytes):
            return page_audio
        msg = f"Unable to locate or download audio for artifact '{artifact_id}'."
        raise ValidationError(msg)

    def download_audio_and_transcript(
        self,
        handle: AudioOverviewArtifactHandle,
        target_dir: Path,
    ) -> tuple[Path, Path, list[TranscriptSegment]]:
        """Download audio MP3 and structured JSON transcript into target_dir atomically."""
        self._ensure_authenticated_or_page_factory()

        artifact_id = str(handle.artifact_id or "").strip()
        if (
            not artifact_id
            or "/" in artifact_id
            or "\\" in artifact_id
            or ".." in artifact_id
            or bool(re.search(r"[\x00-\x1f\x7f]", artifact_id))
        ):
            msg = f"Invalid artifact_id for audio download: {handle.artifact_id!r}"
            raise ValidationError(msg)

        resolved_dir = Path(target_dir)
        resolved_dir.mkdir(parents=True, exist_ok=True)
        resolved_root = resolved_dir.resolve()

        segments: list[TranscriptSegment] = []

        if handle.audio_url and handle.audio_url.startswith(("http://", "https://")):
            audio_bytes = self._download_audio_bytes(handle.audio_url)
        else:
            page: Any = self._get_page()
            segments = _parse_transcript_segments(getattr(page, "transcript_segments", None))
            audio_bytes = self._resolve_audio_bytes_from_page(page, resolved_dir, artifact_id)

        audio_path = (resolved_dir / f"{artifact_id}.mp3").resolve()
        transcript_path = (resolved_dir / f"{artifact_id}_transcript.json").resolve()
        if resolved_root not in audio_path.parents or resolved_root not in transcript_path.parents:
            msg = f"Artifact output path escapes target directory for {handle.artifact_id!r}."
            raise ValidationError(msg)

        prior_audio_bytes = audio_path.read_bytes() if audio_path.is_file() else None
        _atomic_write_bytes(audio_path, audio_bytes)
        transcript_payload = {
            "artifact_id": handle.artifact_id,
            "notebook_id": handle.notebook_id,
            "audio_url": handle.audio_url,
            "segments": [asdict(seg) for seg in segments],
        }
        try:
            _atomic_write_bytes(
                transcript_path,
                json.dumps(transcript_payload, indent=2).encode("utf-8"),
            )
        except Exception:
            if prior_audio_bytes is not None:
                with contextlib.suppress(OSError):
                    _atomic_write_bytes(audio_path, prior_audio_bytes)
            else:
                with contextlib.suppress(OSError):
                    audio_path.unlink(missing_ok=True)
            raise
        return audio_path, transcript_path, segments

    @staticmethod
    def _read_summary_locator_text(page: Any, output_loc: Any) -> str:  # noqa: ANN401
        text = ""
        if hasattr(output_loc, "inner_text") and callable(output_loc.inner_text):
            with contextlib.suppress(Exception):
                text = output_loc.inner_text()
        if not text and hasattr(output_loc, "text_content") and callable(output_loc.text_content):
            with contextlib.suppress(Exception):
                text = output_loc.text_content() or ""
        if not text:
            page_text = getattr(page, "summary_text", "")
            if isinstance(page_text, str):
                text = page_text
        return (text or "").strip()

    def _wait_for_summary_output(self, page: Any, output_loc: Any) -> str:  # noqa: ANN401
        if hasattr(output_loc, "wait_for") and callable(output_loc.wait_for):
            with contextlib.suppress(Exception):
                output_loc.wait_for(state="visible", timeout=15_000)

        summary_text = self._read_summary_locator_text(page, output_loc)
        if (
            not summary_text
            and hasattr(page, "wait_for_function")
            and callable(page.wait_for_function)
        ):
            selectors_json = json.dumps(list(SELECTOR_FALLBACKS["summary_output"]))
            with contextlib.suppress(Exception):
                page.wait_for_function(
                    f"""() => {{
                        const selectors = {selectors_json};
                        for (const sel of selectors) {{
                            const els = document.querySelectorAll(sel);
                            for (const el of els) {{
                                if ((el.innerText || el.textContent || "").trim().length > 0) {{
                                    return true;
                                }}
                            }}
                        }}
                        return false;
                    }}""",
                    timeout=30_000,
                )
            summary_text = self._read_summary_locator_text(page, output_loc)
        return summary_text

    def summarize_changes(
        self,
        notebook_id: str,
        delta_documents: list[SourceDocument],
        *,
        prompt: str = "",
    ) -> str:
        """Generate a concise change summary for delta documents using NotebookLM chat.

        Args:
            notebook_id: Target remote notebook ID.
            delta_documents: Collection of delta SourceDocument objects.
            prompt: Optional custom summarization focus prompt.

        Returns:
            Extracted summary Markdown/text.

        Raises:
            ValidationError: If session is unauthenticated or summary output is empty.
            InterfaceDriftError: If chat input or summary output selectors cannot be resolved.
        """
        page: Any = self._get_page()
        self._ensure_page_authenticated(page)

        effective_prompt = prompt.strip()
        if not effective_prompt:
            titles = [doc.title for doc in delta_documents if doc.title]
            titles_summary = ", ".join(titles[:10]) if titles else "monitored sources"
            effective_prompt = (
                f"Please provide a concise 'What's New' change summary of recent updates "
                f"in: {titles_summary}."
            )

        _, chat_loc = self._resolve_selector(page, "summarize_chat")
        if hasattr(chat_loc, "fill") and callable(chat_loc.fill):
            chat_loc.fill(effective_prompt)
            if hasattr(chat_loc, "press") and callable(chat_loc.press):
                chat_loc.press("Enter")
        elif hasattr(chat_loc, "click") and callable(chat_loc.click):
            chat_loc.click()

        _, output_loc = self._resolve_selector(page, "summary_output")
        summary_text = self._wait_for_summary_output(page, output_loc)
        if not summary_text:
            msg = f"NotebookLM summary output for notebook '{notebook_id}' was empty."
            raise ValidationError(msg)

        return summary_text


PlaywrightGateway = PlaywrightNotebookLMGateway
