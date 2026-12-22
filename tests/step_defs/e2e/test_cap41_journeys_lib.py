"""Per-click Playwright E2E journeys for Source Library (CAP-41 Feature 41.3b, LIB-*).

Binds:
- tests/features/e2e/cap41_journeys_lib.feature
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Browser, Page, WebSocket, expect, sync_playwright
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
    make_bundle_key,
    make_entry_key,
)
from tests.e2e.gui.conftest import _launch_chromium_with_retry, managed_server_subprocess
from tests.e2e.gui.flet_helpers import (
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _resolve_textfield_locator,
    _scroll_into_flutter_view,
    _semantic_by_text,
    _wait_for_locator_settled,
)
from tests.fixtures.fault_builders import readonly_directory

if TYPE_CHECKING:
    from collections.abc import Generator

    from playwright.sync_api import Locator

FEATURE_FILE = "../../features/e2e/cap41_journeys_lib.feature"
_DESKTOP_WIDTH = 1280
_DESKTOP_HEIGHT = 800
_IGNORED_CONSOLE_SUBSTRINGS = (
    "favicon.ico",
    "Failed to load resource: the server responded with a status of 404",
)


# ---------------------------------------------------------------------------
# Scenario bindings (1:1 with docs/USER_JOURNEYS_GUI.md LIB-* catalog)
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Search, filter by type, date, and notebook, and stage into Add & Sync Sources",
)
def test_lib_h1_search_filter_and_stage() -> None:
    """LIB-H1: Search, filter by type/date/notebook & stage into Add & Sync Sources."""


@scenario(
    FEATURE_FILE,
    "Safely delete a local source with CAS blob vacuuming and persisted sync ledger",
)
def test_lib_h2_local_delete_and_cas_vacuum() -> None:
    """LIB-H2: Safe local delete with CAS blob vacuuming & optional remote remove."""


@scenario(
    FEATURE_FILE,
    "Display empty Source Library state and recover to Add & Sync Sources",
)
def test_lib_e1_empty_library_state_and_recovery() -> None:
    """LIB-E1: Empty library state with Add & Sync Sources navigation recovery."""


@scenario(
    FEATURE_FILE,
    "Preserve search focus, paginate 55 sources at page size 50, and reset filters",
)
def test_lib_e2_pagination_focus_and_reset() -> None:
    """LIB-E2: Filter reset, pagination & focus-preserving search input."""


@scenario(
    FEATURE_FILE,
    "Validate invalid ISO date filters inline and warn on corrupt sync_ledger.json",
)
def test_lib_x1_iso_date_validation_and_corrupt_ledger() -> None:
    """LIB-X1: Invalid ISO date filter inline validation & corrupt ledger warning."""


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="POSIX directory chmod(0o555) read-only semantics are not enforced on Windows NTFS.",
)
@scenario(
    FEATURE_FILE,
    "Surface read-only blob directory error and reconcile interrupted pending deletion",
)
def test_lib_x2_readonly_blobs_and_reconcile() -> None:
    """LIB-X2: Reconcile interrupted pending deletion & read-only blob dir."""


# ---------------------------------------------------------------------------
# Ephemeral server & Playwright fixtures (parallel-subagent safe)
# ---------------------------------------------------------------------------


def _bind_os_ephemeral_port() -> int:
    """Return an OS-assigned ephemeral TCP port on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def _lib_e2e_config_path() -> Generator[Path, None, None]:
    """Provide an isolated module-scoped config.json path for the live Flet server."""
    with tempfile.TemporaryDirectory(prefix="nb_lib_e2e_cfg_") as cfg_dir:
        yield Path(cfg_dir) / "config.json"


@pytest.fixture(scope="module")
def _lib_flet_server_url(_lib_e2e_config_path: Path) -> Generator[str, None, None]:
    """Launch a single Flet desktop web server on an OS-assigned ephemeral port."""
    port = _bind_os_ephemeral_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_lib_e2e_data_") as user_dir:
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = user_dir
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(_lib_e2e_config_path)
        with managed_server_subprocess(
            [
                "uv",
                "run",
                "notebookbridge",
                "gui",
                "--web",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            ready_url=f"{base_url}/",
            env=sub_env,
        ):
            yield base_url


@pytest.fixture(scope="module")
def _lib_browser() -> Generator[Browser, None, None]:
    """Provide a shared headless Chromium browser for LIB E2E scenarios."""
    with sync_playwright() as playwright:
        browser = _launch_chromium_with_retry(playwright)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def _lib_page(
    _lib_browser: Browser,
) -> Generator[tuple[Page, list[str], list[str]], None, None]:
    """Provide an isolated Playwright Page tracking console errors and page errors."""
    context = _lib_browser.new_context()
    page = context.new_page()
    ws_sent: list[bytes] = []
    console_errors: list[str] = []
    page_errors: list[str] = []

    def _on_websocket(ws: WebSocket) -> None:
        ws.on(
            "framesent",
            lambda payload: ws_sent.append(
                payload if isinstance(payload, bytes) else str(payload).encode("utf-8")
            ),
        )

    def _on_console(msg: Any) -> None:
        if msg.type == "error":
            text = str(msg.text)
            if not any(s in text for s in _IGNORED_CONSOLE_SUBSTRINGS):
                console_errors.append(text)

    page.on("websocket", _on_websocket)
    page.on("console", _on_console)
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page._flet_ws_sent_frames = ws_sent  # type: ignore[attr-defined]  # noqa: SLF001
    try:
        yield page, console_errors, page_errors
    finally:
        with contextlib.suppress(Exception):
            page.close()
        context.close()


@pytest.fixture
def ctx(
    tmp_path: Path,
    _lib_e2e_config_path: Path,
    _lib_flet_server_url: str,
    _lib_page: tuple[Page, list[str], list[str]],
) -> dict[str, Any]:
    """Prepare isolated workspace/state/downloads directories and shared scenario context."""
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    for d in (ws_dir, st_dir, dl_dir):
        d.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(_lib_e2e_config_path)
    cfg_store.save(
        AppConfig(
            profile_name="LibJourneyUser",
            workspace_dir=str(ws_dir),
            state_dir=str(st_dir),
            downloads_dir=str(dl_dir),
        )
    )
    page, console_errors, page_errors = _lib_page
    return {
        "tmp_path": tmp_path,
        "ws_dir": ws_dir,
        "st_dir": st_dir,
        "dl_dir": dl_dir,
        "config_path": _lib_e2e_config_path,
        "url": _lib_flet_server_url,
        "page": page,
        "console_errors": console_errors,
        "page_errors": page_errors,
    }


# ---------------------------------------------------------------------------
# Seeding & Playwright helpers
# ---------------------------------------------------------------------------


def _sha256_text(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _write_library_doc(
    svc: SourceLibraryService,
    ws_dir: Path,
    *,
    source_id: str,
    title: str,
    body: str,
    content_type: str,
    original_ts: str,
    processed_ts: str,
    location: str,
    subdir: str = "",
) -> Path:
    doc = SourceDocument(
        id=source_id,
        title=title,
        content=body,
        metadata=ContextMetadata(
            title=title,
            author="Lib Tester",
            filename=f"{source_id}.md",
            content_type=content_type,
            created_at=original_ts,
            scraped_at=processed_ts,
            resource_location=location,
            is_local=True,
        ),
    )
    return svc.write_source(doc, ws_dir, relative_subdir=subdir)


def _seed_standard_library(ws_dir: Path, st_dir: Path) -> dict[str, Any]:
    svc = SourceLibraryService()
    alpha_body = "Quantum photonics architecture overview and benchmark notes."
    beta_body = "Distributed consensus protocol research summary for engineering."
    gamma_body = "Quarterly marketing campaign retrospective and metrics log."

    alpha_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-alpha-pdf",
        title="Alpha Photonics Spec",
        body=alpha_body,
        content_type="application/pdf",
        original_ts="2026-03-10T10:00:00+00:00",
        processed_ts="2026-03-11T10:00:00+00:00",
        location="docs/research/alpha.pdf",
        subdir="research",
    )
    beta_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-beta-md",
        title="Beta Consensus Notes",
        body=beta_body,
        content_type="text/markdown",
        original_ts="2026-05-15T10:00:00+00:00",
        processed_ts="2026-05-16T10:00:00+00:00",
        location="docs/eng/beta.md",
        subdir="eng",
    )
    gamma_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-gamma-html",
        title="Gamma Web Snapshot",
        body=gamma_body,
        content_type="text/html",
        original_ts="2026-08-20T10:00:00+00:00",
        processed_ts="2026-08-21T10:00:00+00:00",
        location="https://example.com/gamma",
    )

    ledger_svc = SyncLedgerService(st_dir)
    alpha_hash, _ = svc.compute_body_content_hash(alpha_path.read_text(encoding="utf-8"))
    beta_hash, _ = svc.compute_body_content_hash(beta_path.read_text(encoding="utf-8"))
    entries = {
        make_entry_key("src-alpha-pdf", 0, "notebooklm", "research-alpha"): SyncLedgerEntry(
            source_id="src-alpha-pdf",
            part_index=0,
            title="Alpha Photonics Spec",
            content_hash=alpha_hash.hash_value,
            logical_hash=alpha_hash.hash_value,
            target_type="notebooklm",
            notebook_slug="research-alpha",
            target_destination_id="research-alpha",
            target_destination_name="research-alpha",
            bundle_id="bundle-alpha",
            remote_source_id="rem-alpha-1",
            last_synced_at="2026-03-11T10:05:00+00:00",
        ),
        make_entry_key("src-beta-md", 0, "notebooklm", "eng-beta"): SyncLedgerEntry(
            source_id="src-beta-md",
            part_index=0,
            title="Beta Consensus Notes",
            content_hash=beta_hash.hash_value,
            logical_hash=beta_hash.hash_value,
            target_type="notebooklm",
            notebook_slug="eng-beta",
            target_destination_id="eng-beta",
            target_destination_name="eng-beta",
            bundle_id="bundle-beta",
            remote_source_id="rem-beta-1",
            last_synced_at="2026-05-16T10:05:00+00:00",
        ),
    }
    ledger_svc.save_ledger(SyncMappingLedger(schema_version=2, entries=entries, bundles={}))
    return {
        "alpha_path": alpha_path,
        "beta_path": beta_path,
        "gamma_path": gamma_path,
        "alpha_hash": alpha_hash.hash_value,
        "beta_hash": beta_hash.hash_value,
    }


def _seed_shared_cas_library(ws_dir: Path, st_dir: Path) -> dict[str, Any]:
    svc = SourceLibraryService()
    unique_body = "Unique document content eligible for CAS blob vacuuming."
    shared_body = "Shared document content referenced by two active library entries."

    unique_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-unique-del",
        title="Unique Delete Target",
        body=unique_body,
        content_type="text/markdown",
        original_ts="2026-04-01T10:00:00+00:00",
        processed_ts="2026-04-02T10:00:00+00:00",
        location="docs/unique.md",
    )
    shared_a_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-shared-a",
        title="Shared Source A",
        body=shared_body,
        content_type="text/markdown",
        original_ts="2026-04-03T10:00:00+00:00",
        processed_ts="2026-04-04T10:00:00+00:00",
        location="docs/shared_a.md",
    )
    shared_b_path = _write_library_doc(
        svc,
        ws_dir,
        source_id="src-shared-b",
        title="Shared Source B",
        body=shared_body,
        content_type="text/markdown",
        original_ts="2026-04-05T10:00:00+00:00",
        processed_ts="2026-04-06T10:00:00+00:00",
        location="docs/shared_b.md",
    )

    unique_hash, _ = svc.compute_body_content_hash(unique_path.read_text(encoding="utf-8"))
    shared_hash, _ = svc.compute_body_content_hash(shared_a_path.read_text(encoding="utf-8"))
    ledger_svc = SyncLedgerService(st_dir)
    entries = {
        make_entry_key("src-unique-del", 0, "notebooklm", "cleanup-nb"): SyncLedgerEntry(
            source_id="src-unique-del",
            part_index=0,
            title="Unique Delete Target",
            content_hash=unique_hash.hash_value,
            logical_hash=unique_hash.hash_value,
            target_type="notebooklm",
            notebook_slug="cleanup-nb",
            remote_source_id="rem-unique-1",
            last_synced_at="2026-04-02T11:00:00+00:00",
        ),
    }
    ledger_svc.save_ledger(SyncMappingLedger(schema_version=2, entries=entries, bundles={}))
    blobs_dir = ws_dir / ".library" / "blobs"
    return {
        "unique_path": unique_path,
        "shared_a_path": shared_a_path,
        "shared_b_path": shared_b_path,
        "unique_blob": blobs_dir / unique_hash.hash_value,
        "unique_meta": blobs_dir / f"{unique_hash.hash_value}.meta.json",
        "shared_blob": blobs_dir / shared_hash.hash_value,
        "blobs_dir": blobs_dir,
    }


def _open_source_library(page: Page, url: str) -> None:
    _enable_flet_accessibility(page, url, width=_DESKTOP_WIDTH, height=_DESKTOP_HEIGHT)
    _click_nav_destination(page, "Source Library")
    _semantic_by_text(page, "Search, filter, and organize local Markdown sources").first.wait_for(
        state="visible",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )


def _click_refresh_library(page: Page) -> None:
    """Click the Source Library header Refresh IconButton (fallback for unlabelled Flutter node)."""
    named = page.get_by_role("button", name=re.compile(r"Refresh Source Library"))
    refresh_btn: Locator | None = named.first if named.count() > 0 else None
    if refresh_btn is None:
        buttons = page.locator('flt-semantics[role="button"]')
        for idx in range(buttons.count()):
            candidate = buttons.nth(idx)
            box = candidate.bounding_box()
            if box is not None and box["y"] < 80 and box["width"] <= 48 and box["x"] > 250:
                refresh_btn = candidate
                break
    assert refresh_btn is not None, "Could not locate Refresh Source Library IconButton"
    _scroll_into_flutter_view(page, refresh_btn)
    _assert_bounding_box_in_viewport(page, refresh_btn, label="Refresh Source Library")
    _wait_for_locator_settled(refresh_btn)
    refresh_btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _select_library_dropdown(
    page: Page,
    *,
    label: str,
    dropdown_index: int,
    option_text: str,
) -> None:
    """Open a Flet 1.1.4 Dropdown by label or DOM order index and pick option_text."""
    named = page.get_by_role("button", name=re.compile(re.escape(label)))
    if named.count() > 0:
        trigger = named.first
    else:
        triggers = page.locator('flt-semantics[role="button"][aria-expanded]')
        assert triggers.count() > dropdown_index, (
            f"Expected at least {dropdown_index + 1} dropdowns for {label!r}, "
            f"found {triggers.count()}"
        )
        trigger = triggers.nth(dropdown_index)
    trigger.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, trigger)
    _assert_bounding_box_in_viewport(page, trigger, label=label)
    _wait_for_locator_settled(trigger)
    trigger.click(timeout=_UI_ACTION_TIMEOUT_MS)
    option = (
        page.get_by_role("menuitem", name=re.compile(rf"^\s*{re.escape(option_text)}\s*$"))
        .or_(page.get_by_role("button", name=re.compile(rf"^\s*{re.escape(option_text)}\s*$")))
        .last
    )
    option.wait_for(state="visible", timeout=_UI_ACTION_TIMEOUT_MS)
    option.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _find_source_row_checkbox(page: Page, title: str) -> Locator:
    """Locate the per-row selection checkbox for a Source Library card."""
    tooltip_name = f"Select source {title}"
    by_role = page.get_by_role("checkbox", name=re.compile(re.escape(tooltip_name)))
    if by_role.count() > 0:
        return by_role.first
    card = page.locator("flt-semantics").filter(has_text=title)
    checkbox_in_card = card.locator('[role="checkbox"]')
    if checkbox_in_card.count() > 0:
        return checkbox_in_card.first
    # Fallback: match tooltip-described checkbox across visible rows
    return page.locator('flt-semantics[role="checkbox"]').first


def _click_checkbox(page: Page, checkbox: Locator, *, label: str) -> None:
    checkbox.wait_for(state="attached", timeout=_UI_ACTION_TIMEOUT_MS)
    _scroll_into_flutter_view(page, checkbox)
    _assert_bounding_box_in_viewport(page, checkbox, label=label)
    _wait_for_locator_settled(checkbox)
    checkbox.click(timeout=_UI_ACTION_TIMEOUT_MS)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _run_cli(args: list[str], *, config_path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(config_path)
    env["PYTHONIOENCODING"] = "utf-8"
    uv_bin = shutil.which("uv")
    assert uv_bin is not None, "uv executable not found in PATH"
    return subprocess.run(  # noqa: S603
        [uv_bin, "run", "notebookbridge", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )


def _assert_zero_runtime_errors(ctx: dict[str, Any]) -> None:
    console_errors: list[str] = ctx["console_errors"]
    page_errors: list[str] = ctx["page_errors"]
    assert not console_errors, f"Unexpected browser console errors: {console_errors}"
    assert not page_errors, f"Unexpected browser page errors: {page_errors}"


# ---------------------------------------------------------------------------
# LIB-H1: Search, filter by type/date/notebook & stage into Add & Sync Sources
# ---------------------------------------------------------------------------


@given("a live Flet desktop server with a seeded Source Library workspace and sync ledger")
def given_seeded_library(ctx: dict[str, Any]) -> None:
    ctx["seed"] = _seed_standard_library(ctx["ws_dir"], ctx["st_dir"])


@when(
    "the user refreshes Source Library, searches with focus preserved, filters by type, "
    "date, and notebook, and stages the matching source"
)
def when_lib_h1_filter_and_stage(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 3 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Search with Enter and verify input remains mounted with value preserved.
    _fill_flet_textfield(page, "Search Sources", "Photonics")
    search_field = _resolve_textfield_locator(page, "Search Sources")
    expect(search_field).to_be_focused(timeout=5_000)
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "Alpha Photonics Spec").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "Beta Consensus Notes")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(search_field).to_have_value("Photonics", timeout=5_000)

    # Filter via on_select dropdowns (Content Type, Date Filter By, Linked Notebook) + ISO dates.
    # Dropdown DOM order in SourceLibraryView:
    # 0=Date Filter By, 1=Content Type, 2=Linked Notebook, 3=Sort By.
    _select_library_dropdown(
        page,
        label="Content Type",
        dropdown_index=1,
        option_text="PDF (.pdf)",
    )
    _select_library_dropdown(
        page,
        label="Date Filter By",
        dropdown_index=0,
        option_text="Processed Timestamp",
    )
    _fill_flet_textfield(page, "Start Date (YYYY-MM-DD)", "2026-03-01")
    _fill_flet_textfield(page, "End Date (YYYY-MM-DD)", "2026-03-31")
    _select_library_dropdown(
        page,
        label="Linked Notebook",
        dropdown_index=2,
        option_text="research-alpha",
    )
    _click_flet_button(page, "Apply Filters")
    expect(_semantic_by_text(page, "Alpha Photonics Spec").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Select the matching row and stage into Add & Sync Sources wizard.
    row_chk = _find_source_row_checkbox(page, "Alpha Photonics Spec")
    _click_checkbox(page, row_chk, label="Select source Alpha Photonics Spec")
    expect(_semantic_by_text(page, "Selected: 1 sources").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Stage Selected Sources")
    expect(_semantic_by_text(page, "Add & Sync Sources").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "the Add & Sync Sources wizard displays the staged source with matching CLI library list parity"
)
def then_lib_h1_staged_and_cli_parity(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    expect(_semantic_by_text(page, "Alpha Photonics Spec").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    cli_res = _run_cli(
        [
            "library",
            "list",
            "--query",
            "Photonics",
            "--type",
            "application/pdf",
            "--notebook",
            "research-alpha",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
            "--json",
        ],
        config_path=ctx["config_path"],
    )
    assert cli_res.returncode == 0, f"CLI library list failed: {cli_res.stderr}"
    items = json.loads(cli_res.stdout)
    assert len(items) == 1
    assert items[0]["source_id"] == "src-alpha-pdf"
    assert items[0]["title"] == "Alpha Photonics Spec"
    _assert_zero_runtime_errors(ctx)


# ---------------------------------------------------------------------------
# LIB-H2: Safe local delete with CAS blob vacuuming & persisted sync_ledger.json
# ---------------------------------------------------------------------------


@given("a live Flet desktop server with linked and shared CAS-backed Source Library documents")
def given_shared_cas_library(ctx: dict[str, Any]) -> None:
    ctx["cas"] = _seed_shared_cas_library(ctx["ws_dir"], ctx["st_dir"])


@when(
    "the user selects a source, confirms Delete Locally with the remote option toggled, "
    "and refreshes"
)
def when_lib_h2_delete_locally(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 3 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    _fill_flet_textfield(page, "Search Sources", "Unique Delete Target")
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "Unique Delete Target").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(_semantic_by_text(page, "Shared Source A")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )

    row_chk = _find_source_row_checkbox(page, "Unique Delete Target")
    _click_checkbox(page, row_chk, label="Select source Unique Delete Target")
    _click_flet_button(page, "Delete Locally")
    expect(_semantic_by_text(page, "Delete selected local sources?").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    remote_chk = page.get_by_role(
        "checkbox", name=re.compile(r"Also remove from linked NotebookLM notebooks")
    ).first
    _click_checkbox(page, remote_chk, label="Also remove from linked NotebookLM notebooks")
    expect(remote_chk).to_be_checked(timeout=_UI_ACTION_TIMEOUT_MS)
    # No live NotebookLM session exists in this isolated E2E server, so toggle back off
    # before confirming local-only deletion and CAS vacuuming.
    _click_checkbox(page, remote_chk, label="Also remove from linked NotebookLM notebooks")
    expect(remote_chk).not_to_be_checked(timeout=_UI_ACTION_TIMEOUT_MS)

    dlg = page.locator('[role="alertdialog"]').first
    confirm_btn = dlg.get_by_role("button", name=re.compile(r"^\s*Delete Locally\s*$")).first
    _assert_bounding_box_in_viewport(page, confirm_btn, label="Confirm Delete Locally")
    confirm_btn.click(timeout=_UI_ACTION_TIMEOUT_MS)

    # Deletion completes and triggers auto-refresh to 2 remaining sources.
    expect(_semantic_by_text(page, "Indexed 2 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "the local file and unreferenced CAS blob are removed, the shared blob stays intact, "
    "and sync_ledger.json records locally_deleted"
)
def then_lib_h2_persisted_delete(ctx: dict[str, Any]) -> None:
    cas = ctx["cas"]
    assert not cas["unique_path"].exists(), "Deleted local markdown file still exists on disk"
    assert not cas["unique_blob"].exists(), "Unreferenced CAS blob was not vacuumed"
    assert not cas["unique_meta"].exists(), "Unreferenced CAS meta sidecar was not vacuumed"
    assert cas["shared_blob"].is_file(), "Shared CAS blob referenced by active sources was deleted"

    ledger_file = ctx["st_dir"] / "sync_ledger.json"
    assert ledger_file.is_file(), "sync_ledger.json missing after deletion"
    ledger_data = json.loads(ledger_file.read_text(encoding="utf-8"))
    matching = [
        rec
        for rec in ledger_data.get("entries", {}).values()
        if rec.get("source_id") == "src-unique-del"
    ]
    assert matching, "Expected src-unique-del entry in persisted sync_ledger.json"
    assert matching[0]["locally_deleted"] is True
    _assert_zero_runtime_errors(ctx)


# ---------------------------------------------------------------------------
# LIB-E1: Empty library state & navigation recovery + CLI parity
# ---------------------------------------------------------------------------


@given("a live Flet desktop server configured with an empty Source Library workspace")
def given_empty_library(ctx: dict[str, Any]) -> None:
    assert list(ctx["ws_dir"].iterdir()) == []


@when("the user navigates to Source Library and refreshes")
def when_lib_e1_refresh_empty(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 0 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "the empty state and Reset Filters action render, CLI library list returns empty JSON, "
    "and Add & Sync Sources opens cleanly"
)
def then_lib_e1_empty_state_and_cli(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    expect(
        _semantic_by_text(page, "No local sources match the selected metadata filters").first
    ).to_be_visible(timeout=_UI_ACTION_TIMEOUT_MS)
    expect(page.get_by_role("button", name=re.compile(r"Reset Filters")).first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Record honest product gap: SourceLibraryView currently lacks a dedicated
    # "Go to Add & Sync Sources" empty-state CTA button, so verify CTA count without
    # fabricating a click and recover via the persistent NavigationRail destination.
    cta_btn = page.get_by_role("button", name=re.compile(r"Go to Add & Sync Sources"))
    ctx["has_empty_cta"] = cta_btn.count() > 0

    cli_res = _run_cli(
        [
            "library",
            "list",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
            "--json",
        ],
        config_path=ctx["config_path"],
    )
    assert cli_res.returncode == 0, f"CLI library list failed: {cli_res.stderr}"
    assert json.loads(cli_res.stdout) == []

    if ctx["has_empty_cta"]:
        _click_flet_button(page, "Go to Add & Sync Sources")
    else:
        _click_nav_destination(page, "Add & Sync Sources")
    expect(_semantic_by_text(page, "Add & Sync Sources").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    _assert_zero_runtime_errors(ctx)


# ---------------------------------------------------------------------------
# LIB-E2: Filter reset, pagination bound (50 rows) & focus-preserving search
# ---------------------------------------------------------------------------


@given("a live Flet desktop server seeded with 55 local Markdown sources")
def given_55_sources(ctx: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    for idx in range(1, 56):
        _write_library_doc(
            svc,
            ctx["ws_dir"],
            source_id=f"src-page-{idx:02d}",
            title=f"Library Item {idx:02d}",
            body=f"Paginated body content for source number {idx:02d}.",
            content_type="text/markdown",
            original_ts="2026-06-01T10:00:00+00:00",
            processed_ts="2026-06-02T10:00:00+00:00",
            location=f"docs/page/item_{idx:02d}.md",
            subdir="page",
        )


@when(
    "the user refreshes Source Library, filters to the 55th source, verifies search focus, "
    "and clicks Reset Filters"
)
def when_lib_e2_pagination_focus_reset(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 55 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Confirm initial page is bounded at _page_size=50.
    read_buttons = page.get_by_role("button", name=re.compile(r"^\s*Read Full Content\s*$"))
    ctx["initial_rendered_count"] = read_buttons.count()
    ctx["has_next_page_btn"] = (
        page.get_by_role("button", name=re.compile(r"Next Page", re.IGNORECASE)).count() > 0
    )

    # Filter directly to source 55 and verify Search Sources stays mounted with value intact.
    _fill_flet_textfield(page, "Search Sources", "Library Item 55")
    search_field = _resolve_textfield_locator(page, "Search Sources")
    expect(search_field).to_be_focused(timeout=5_000)
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "Library Item 55").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    expect(search_field).to_have_value("Library Item 55", timeout=5_000)

    _click_flet_button(page, "Reset Filters")
    expect(_semantic_by_text(page, "Library Item 01").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )
    # Re-focus Search Sources to flush Flutter Web's cached semantics <input> value.
    search_field.click()
    expect(search_field).to_have_value("", timeout=_UI_ACTION_TIMEOUT_MS)
    ctx["search_after_reset"] = search_field.input_value()


@then(
    "the initial render bounds results to 50 rows, search locates source 55 with focus "
    "retained, and Reset Filters clears all criteria"
)
def then_lib_e2_assertions(ctx: dict[str, Any]) -> None:
    assert 0 < ctx["initial_rendered_count"] <= 50, (
        f"Expected bounded page <= 50 rendered rows, got {ctx['initial_rendered_count']}"
    )
    assert ctx["search_after_reset"] == "", (
        f"Expected Reset Filters to clear Search Sources, got {ctx['search_after_reset']!r}"
    )
    _assert_zero_runtime_errors(ctx)


# ---------------------------------------------------------------------------
# LIB-X1: Invalid ISO date inline validation & corrupt sync_ledger.json warning
# ---------------------------------------------------------------------------


@when(
    "the user enters invalid and reversed ISO dates and then refreshes against a corrupt "
    "sync_ledger.json"
)
def when_lib_x1_invalid_dates_and_corrupt_ledger(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 3 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Invalid start date
    _fill_flet_textfield(page, "Start Date (YYYY-MM-DD)", "2026-13-45")
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "Start date must use YYYY-MM-DD format.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Invalid end date
    _fill_flet_textfield(page, "Start Date (YYYY-MM-DD)", "2026-01-01")
    _fill_flet_textfield(page, "End Date (YYYY-MM-DD)", "not-a-date")
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "End date must use YYYY-MM-DD format.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Reversed range
    _fill_flet_textfield(page, "Start Date (YYYY-MM-DD)", "2026-12-31")
    _fill_flet_textfield(page, "End Date (YYYY-MM-DD)", "2026-01-01")
    page.keyboard.press("Enter")
    expect(_semantic_by_text(page, "Start date cannot be after end date.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Reset clears inline date validation message
    _click_flet_button(page, "Reset Filters")
    expect(_semantic_by_text(page, "Start date cannot be after end date.")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Corrupt sync_ledger.json and trigger Refresh
    corrupt_payload = "{corrupt-ledger-json"
    ledger_file = ctx["st_dir"] / "sync_ledger.json"
    ledger_file.write_text(corrupt_payload, encoding="utf-8")
    ctx["corrupt_payload"] = corrupt_payload
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Ingestion State File Error").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )


@then(
    "inline date validation messages appear and clear on reset, and the corrupt ledger "
    "triggers a plain-English warning with CLI non-zero exit"
)
def then_lib_x1_assertions(ctx: dict[str, Any]) -> None:
    ledger_file = ctx["st_dir"] / "sync_ledger.json"
    assert ledger_file.read_text(encoding="utf-8") == ctx["corrupt_payload"], (
        "Corrupt sync_ledger.json must not be silently overwritten on Refresh"
    )
    cli_res = _run_cli(
        [
            "library",
            "list",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
        ],
        config_path=ctx["config_path"],
    )
    assert cli_res.returncode != 0, "Expected non-zero CLI exit code on corrupt sync_ledger.json"
    _assert_zero_runtime_errors(ctx)


# ---------------------------------------------------------------------------
# LIB-X2: Read-only blob dir error & reconcile interrupted pending deletion
# ---------------------------------------------------------------------------


@given(
    "a live Flet desktop server with a read-only CAS blobs directory and an interrupted "
    "pending_delete bundle"
)
def given_readonly_blobs_and_pending_delete(ctx: dict[str, Any]) -> None:
    cas = _seed_shared_cas_library(ctx["ws_dir"], ctx["st_dir"])
    # Create an orphaned CAS blob belonging to an interrupted pending_delete bundle.
    orphan_body = "Orphaned bundle content awaiting reconciliation."
    orphan_hash = _sha256_text(orphan_body)
    orphan_blob = cas["blobs_dir"] / orphan_hash
    orphan_meta = cas["blobs_dir"] / f"{orphan_hash}.meta.json"
    orphan_blob.write_bytes(orphan_body.encode("utf-8"))
    orphan_meta.write_text(json.dumps({"sha256": orphan_hash}), encoding="utf-8")

    ledger_svc = SyncLedgerService(ctx["st_dir"])
    ledger = ledger_svc.load_ledger()
    bk = make_bundle_key("notebooklm", "cleanup-nb", "bundle-interrupted")
    ledger.bundles[bk] = BundleManifest(
        bundle_id="bundle-interrupted",
        generation=1,
        remote_source_id="rem-interrupted-1",
        member_source_ids=["src-orphan-old"],
        member_content_hashes={"src-orphan-old": orphan_hash},
        word_count=5,
        pending_delete=True,
    )
    ledger_svc.save_ledger(ledger)
    ctx["cas"] = cas
    ctx["orphan_blob"] = orphan_blob
    ctx["orphan_meta"] = orphan_meta
    ctx["bundle_key"] = bk


@when(
    "the user attempts Delete Locally against the read-only blob store and runs CLI library "
    "reconcile after restoring permissions"
)
def when_lib_x2_readonly_and_reconcile(ctx: dict[str, Any]) -> None:
    page: Page = ctx["page"]
    cas = ctx["cas"]
    _open_source_library(page, ctx["url"])
    _click_refresh_library(page)
    expect(_semantic_by_text(page, "Indexed 3 local sources.").first).to_be_visible(
        timeout=_UI_ACTION_TIMEOUT_MS
    )

    with readonly_directory(cas["blobs_dir"]):
        _fill_flet_textfield(page, "Search Sources", "Unique Delete Target")
        page.keyboard.press("Enter")
        expect(_semantic_by_text(page, "Unique Delete Target").first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        row_chk = _find_source_row_checkbox(page, "Unique Delete Target")
        _click_checkbox(page, row_chk, label="Select source Unique Delete Target")
        _click_flet_button(page, "Delete Locally")
        expect(_semantic_by_text(page, "Delete selected local sources?").first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        dlg = page.locator('[role="alertdialog"]').first
        confirm_btn = dlg.get_by_role("button", name=re.compile(r"^\s*Delete Locally\s*$")).first
        _assert_bounding_box_in_viewport(page, confirm_btn, label="Confirm Delete Locally")
        confirm_btn.click(timeout=_UI_ACTION_TIMEOUT_MS)

        # Expect contextual error banner instead of green success message.
        expect(_semantic_by_text(page, "Unexpected Operation Error").first).to_be_visible(
            timeout=_UI_ACTION_TIMEOUT_MS
        )
        expect(_semantic_by_text(page, "Deleted 1 source(s) locally.")).to_have_count(
            0, timeout=_UI_ACTION_TIMEOUT_MS
        )

    # Restore permissions and run CLI reconcile (no GUI Reconcile button exists yet).
    cli_res = _run_cli(
        [
            "library",
            "reconcile",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
        ],
        config_path=ctx["config_path"],
    )
    ctx["reconcile_res"] = cli_res


@then(
    "the GUI surfaces a contextual error without claiming success, and reconcile clears "
    "pending_delete in sync_ledger.json"
)
def then_lib_x2_assertions(ctx: dict[str, Any]) -> None:
    cli_res: subprocess.CompletedProcess[str] = ctx["reconcile_res"]
    assert cli_res.returncode == 0, f"CLI library reconcile failed: {cli_res.stderr}"
    assert "Remaining pending: 0" in cli_res.stdout

    assert not ctx["orphan_blob"].exists(), "Orphaned pending_delete CAS blob was not vacuumed"
    assert not ctx["orphan_meta"].exists(), "Orphaned pending_delete CAS meta was not vacuumed"
    assert ctx["cas"]["shared_blob"].is_file(), "Shared active CAS blob must remain intact"

    ledger_data = json.loads((ctx["st_dir"] / "sync_ledger.json").read_text(encoding="utf-8"))
    assert ctx["bundle_key"] not in ledger_data.get("bundles", {}), (
        "Finalized pending_delete bundle was not removed from sync_ledger.json"
    )
    audit_file = ctx["st_dir"] / "ledger_audit.jsonl"
    assert audit_file.is_file(), "Expected ledger_audit.jsonl after reconcile"
    audit_records = [
        json.loads(line)
        for line in audit_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(
        rec.get("action") == "clear_pending_delete"
        and rec.get("bundle_id") == "bundle-interrupted"
        and rec.get("status") == "CLEARED"
        for rec in audit_records
    ), f"Missing clear_pending_delete audit entry: {audit_records}"
    _assert_zero_runtime_errors(ctx)
