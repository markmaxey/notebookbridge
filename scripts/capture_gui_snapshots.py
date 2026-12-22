#!/usr/bin/env python3
"""Capture multi-viewport, multi-theme, multi-state GUI snapshots for Vision Goldfish audits."""

from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

# Ensure repo root is importable when invoked directly as a script.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
from tests.e2e.gui.conftest import (  # noqa: E402
    _allocate_free_port,
    _launch_chromium_with_retry,
    managed_server_subprocess,
)
from tests.e2e.gui.flet_helpers import (  # noqa: E402
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _scan_path_via_enter,
    _select_flet_dropdown_by_label,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from playwright.sync_api import ConsoleMessage, Error, Page

_DEFAULT_OUTPUT_DIR = (
    Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "gui-snapshots"
)
_FALLBACK_OUTPUT_DIR = Path("/tmp/opencode/gui-snapshots")  # noqa: S108
_DEFAULT_VIEWPORTS: tuple[tuple[int, int], ...] = ((1280, 720), (960, 640))
_DEFAULT_THEMES: tuple[str, ...] = ("Light", "Dark")


_LONG_DIR_SPLIT_INDEX = 8


def _to_ascii(text: str) -> str:
    """Force ASCII-only output for Windows cp1252 console parity."""
    return text.encode("ascii", errors="replace").decode("ascii")


def _resolve_output_dir(requested: Path | None) -> Path:
    """Resolve a writable snapshot dir, preferring /tmp/opencode-$USER/gui-snapshots."""
    candidates = (
        [requested] if requested is not None else [_DEFAULT_OUTPUT_DIR, _FALLBACK_OUTPUT_DIR]
    )
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError:
            continue
        else:
            return candidate
    msg = f"No writable snapshot directory found among: {[str(c) for c in candidates]}"
    raise PermissionError(msg)


def _build_minimal_multipage_pdf(pages_text: list[str]) -> bytes:
    """Generate a valid minimal multi-page PDF with selectable ASCII text."""
    objects: list[bytes] = []

    def _add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = _add_obj(b"")  # placeholder 1
    pages_id = _add_obj(b"")  # placeholder 2
    font_id = _add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []

    for text in pages_text:
        safe_lines = [
            line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            for line in text.splitlines()
        ]
        stream_parts = ["BT", "/F1 12 Tf", "50 750 Td", "16 TL"]
        for idx, line in enumerate(safe_lines):
            if idx == 0:
                stream_parts.append(f"({line}) Tj")
            else:
                stream_parts.append(f"T* ({line}) Tj")
        stream_parts.append("ET")
        stream_bytes = "\n".join(stream_parts).encode("latin-1", errors="replace")
        content_id = _add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = _add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def _create_stressed_fixtures(base_dir: Path) -> Path:
    """Create 15+ stressed local files including long OneDrive-style paths and multi-page PDF."""
    corpus_dir = base_dir / "stressed_corpus"
    long_dir = (
        corpus_dir
        / "OneDrive - Contoso Corporation"
        / "Shared Research Documents"
        / "Q4 Strategic Architecture"
    )
    long_dir.mkdir(parents=True, exist_ok=True)

    # Multi-page PDF for Source Preview pane stress.
    pdf_path = (
        long_dir
        / "Copy of Enterprise Knowledge Ingestion Specification (Multi-Page Final v3.2).pdf"
    )
    pdf_pages = [
        (
            "Page 1 - Executive Summary\n"
            "NotebookBridge Universal Knowledge Ingestion Software Factory.\n"
            "This multi-page fixture tests Source Preview readability, scrolling,\n"
            "and truncation handling across 1280x720 and 960x640 viewports.\n"
            "Source path simulates a deeply nested Windows OneDrive folder."
        ),
        (
            "Page 2 - Architecture and Guarantees\n"
            "All sources pass through deterministic normalization before compaction.\n"
            "Lossless verification checks content hashes across source bundles.\n"
            "WCAG AA contrast must remain legible in both Light and Dark Material 3 themes."
        ),
        (
            "Page 3 - Verification Checklist\n"
            "1. No grey or collapsed inputs under 48px height.\n"
            "2. No clipped action buttons at 960x640 without visible scrollbar.\n"
            "3. No overlapping modal controls or leaked Python tracebacks.\n"
            "End of multi-page PDF preview fixture."
        ),
    ]
    pdf_path.write_bytes(_build_minimal_multipage_pdf(pdf_pages))

    # Low-yield scanned-like PDF stub.
    low_yield_pdf = long_dir / "Copy of Scanned_Receipt_Low_Yield_Stub_2026-12-20.pdf"
    low_yield_pdf.write_bytes(_build_minimal_multipage_pdf([""]))

    # 15+ additional Markdown/text files with long names for tree/list stress.
    long_names = [
        "Copy of Copy of Board Briefing Notes - Knowledge Ops Roadmap (Draft 4).md",
        "Copy of Customer Interview Transcript - Research Team Sync (2026-11).md",
        "Copy of Migration Runbook - Legacy NotebookLM to NotebookBridge v3.11.md",
        "Copy of Architecture Decision Record - Storage & Deduplication Policy.md",
        "Engineering Postmortem - Long Windows Path Truncation & Scrollbars.md",
        "Product Requirements - Multi-Destination Sync & Conflict Resolution.md",
        "Accessibility Audit Checklist - Material 3 Dark Mode Surface Contrast.md",
        "Quarterly Metrics Summary - Ingestion Throughput and Latency Report.md",
        "Onboarding Guide - First-Time Setup Without Preexisting Config File.md",
        "Compliance Review - PII Scrubbing Before GitHub Bug Report Export.md",
        "Audio Transcription Notes - Whisper Model Selection and Fallback Rules.md",
        "Bookmark Curation Policy - Browser Profile Discovery and Filtering.md",
        "Cloud Storage Integration - OneDrive Placeholder Detection Strategy.md",
        "Release Engineering Notes - Windows cp1252 Parity and Smoke Checks.md",
        "Appendix Z - Glossary of Domain Vocabulary and Canonical Terms.md",
    ]
    for idx, name in enumerate(long_names, start=1):
        body = (
            f"# {name}\n\n"
            f"Simulated OneDrive path: "
            f"C:\\Users\\alex.johnson\\OneDrive - Contoso Corporation\\"
            f"Shared Research Documents\\Q4 Strategic Architecture\\{name}\n\n"
            f"Item {idx} of {len(long_names)} for stressed staged-source visual QA.\n"
        )
        (long_dir / name).write_text(body, encoding="utf-8")

    # Return long_dir directly because scan_local_source_path uses non-recursive iterdir().
    return long_dir


def _dismiss_tooltips(page: Page) -> None:
    """Move pointer to neutral corner so Flutter hover tooltips dismiss before capture."""
    with contextlib.suppress(Exception):
        page.mouse.move(0, 0)


def _settle_frames(page: Page, *, wait_ms: int = 350) -> None:
    """Wait for Flutter Web animation frames and transition fade-ins to settle."""
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => "
        "requestAnimationFrame(() => requestAnimationFrame(r))))"
    )
    if wait_ms > 0:
        page.wait_for_timeout(wait_ms)


def _navigate_and_wait(
    page: Page,
    nav_label: str,
    signature: str,
    *,
    previous_signature: str | None = None,
) -> None:
    """Navigate to a destination and wait for old view detach + new view settle."""
    _dismiss_tooltips(page)
    _click_nav_destination(page, nav_label)
    if previous_signature and previous_signature != signature:
        with contextlib.suppress(Exception):
            _semantic_by_text(page, previous_signature).first.wait_for(
                state="detached", timeout=5000
            )
    _semantic_by_text(page, signature).first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _settle_frames(page, wait_ms=650)


def _capture(  # noqa: PLR0913
    page: Page,
    output_dir: Path,
    manifest: list[dict[str, Any]],
    *,
    name: str,
    viewport: tuple[int, int],
    theme: str,
    state: str,
    destination: str,
    notes: str = "",
    page_errors: list[str] | None = None,
    console_errors: list[str] | None = None,
) -> None:
    """Capture one viewport-sized PNG and record metadata in the manifest."""
    _dismiss_tooltips(page)
    _settle_frames(page, wait_ms=250)
    w, h = viewport
    filename = f"{name}__{state}__{theme.lower()}__{w}x{h}.png"
    out_path = output_dir / filename
    page.screenshot(path=str(out_path), full_page=False)
    overflow = bool(page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth"))
    size_bytes = out_path.stat().st_size if out_path.is_file() else 0
    recorded_page_errors = list(page_errors) if page_errors is not None else []
    recorded_console_errors = list(console_errors) if console_errors is not None else []
    manifest.append(
        {
            "filename": filename,
            "path": str(out_path),
            "viewport": f"{w}x{h}",
            "width": w,
            "height": h,
            "theme": theme,
            "state": state,
            "destination": destination,
            "size_bytes": size_bytes,
            "horizontal_overflow": overflow,
            "notes": notes,
            "page_errors": recorded_page_errors,
            "console_errors": recorded_console_errors,
        }
    )
    print(_to_ascii(f"[CAPTURE] {filename} ({size_bytes} bytes, overflow={overflow})"))


def _set_theme(page: Page, theme: str) -> None:
    """Switch Material 3 Theme Mode via Settings & Tools dropdown."""
    _click_nav_destination(page, "Settings & Tools")
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _select_flet_dropdown_by_label(page, "Theme Mode", theme)
    _settle_frames(page)


def _try_click_button(page: Page, pattern: str) -> bool:
    """Best-effort click on a matching semantic button if visible/attached."""
    loc = page.get_by_role("button", name=re.compile(pattern, re.IGNORECASE))
    if loc.count() == 0:
        return False
    with contextlib.suppress(Exception):
        loc.first.scroll_into_view_if_needed(timeout=2000)
        loc.first.click(timeout=5000)
        _settle_frames(page)
        return True
    return False


def _capture_empty_matrix(  # noqa: PLR0913
    page: Page,
    output_dir: Path,
    manifest: list[dict[str, Any]],
    *,
    viewport: tuple[int, int],
    theme: str,
    capture_failures: list[str],
    page_errors: list[str],
    console_errors: list[str],
) -> None:
    """Capture all 5 destinations plus Connections & Health panels in empty state."""
    w, h = viewport
    destinations = [
        ("view1_add_sync", "Add & Sync Sources", "Step 1 of 3: Choose Sources"),
        ("view2_source_library", "Source Library", "Stage Selected Sources"),
        ("view3_compact", "Compact a Notebook", "Local Backup & Optional Exports"),
        ("view4_merge", "Merge Notebooks", "NotebookLM Notebooks (Select"),
        ("view5_settings", "Settings & Tools", "Setup & Preferences"),
    ]
    prev_signature: str | None = None
    for slug, nav_label, signature in destinations:
        _navigate_and_wait(page, nav_label, signature, previous_signature=prev_signature)
        prev_signature = signature
        _capture(
            page,
            output_dir,
            manifest,
            name=slug,
            viewport=viewport,
            theme=theme,
            state="empty",
            destination=nav_label,
            page_errors=page_errors,
            console_errors=console_errors,
        )

    # Settings & Tools: Connections & Auth panel
    if _try_click_button(page, r"Connections & Auth"):
        try:
            _semantic_by_text(page, "Connections & Authentication").first.wait_for(
                state="visible", timeout=10_000
            )
        except Exception as exc:  # noqa: BLE001
            msg = _to_ascii(
                f"empty_matrix [{theme} {w}x{h}]: Connections & Auth panel wait failed: {exc}"
            )
            capture_failures.append(msg)
            print(f"[WARN] {msg}")
        _capture(
            page,
            output_dir,
            manifest,
            name="panel_connections",
            viewport=viewport,
            theme=theme,
            state="empty",
            destination="Settings & Tools -> Connections & Auth",
            page_errors=page_errors,
            console_errors=console_errors,
        )
    else:
        msg = _to_ascii(f"empty_matrix [{theme} {w}x{h}]: Connections & Auth button not found")
        capture_failures.append(msg)
        print(f"[WARN] {msg}")

    # Settings & Tools: Diagnostics / System Health Check panel
    if _try_click_button(page, r"Diagnostics & Bug Report"):
        try:
            _semantic_by_text(page, "System Health Check").first.wait_for(
                state="visible", timeout=10_000
            )
        except Exception as exc:  # noqa: BLE001
            msg = _to_ascii(
                f"empty_matrix [{theme} {w}x{h}]: System Health Check panel wait failed: {exc}"
            )
            capture_failures.append(msg)
            print(f"[WARN] {msg}")
        _capture(
            page,
            output_dir,
            manifest,
            name="panel_health_check",
            viewport=viewport,
            theme=theme,
            state="empty",
            destination="Settings & Tools -> System Health Check",
            page_errors=page_errors,
            console_errors=console_errors,
        )
    else:
        msg = _to_ascii(
            f"empty_matrix [{theme} {w}x{h}]: Diagnostics & Bug Report button not found"
        )
        capture_failures.append(msg)
        print(f"[WARN] {msg}")


def _capture_error_banner(  # noqa: PLR0913
    page: Page,
    output_dir: Path,
    manifest: list[dict[str, Any]],
    *,
    viewport: tuple[int, int],
    theme: str,
    capture_failures: list[str],
    page_errors: list[str],
    console_errors: list[str],
) -> None:
    """Trigger and capture the active error banner on Step 1."""
    w, h = viewport
    bad_path = (
        r"C:\Users\alex.johnson\OneDrive - Contoso Corporation"
        r"\Shared Research Documents\Copy of Missing_Folder_404"
    )
    _scan_path_via_enter(page, bad_path)
    try:
        _semantic_by_text(page, "Input or Configuration Validation Failed").first.wait_for(
            state="visible", timeout=15_000
        )
        page.get_by_role("button", name=re.compile(r"Create GitHub Issue|Dismiss")).first.wait_for(
            state="visible", timeout=10_000
        )
        _settle_frames(page, wait_ms=350)
    except Exception as exc:  # noqa: BLE001
        msg = _to_ascii(
            f"error_banner [{theme} {w}x{h}]: Error banner did not appear before capture: {exc}"
        )
        capture_failures.append(msg)
        print(f"[WARN] {msg}")
    _capture(
        page,
        output_dir,
        manifest,
        name="wizard_step1_error_banner",
        viewport=viewport,
        theme=theme,
        state="error",
        destination="Add & Sync Sources -> Error Banner + 1-Click GitHub Bug Report",
        notes="Active plain-English error banner triggered by missing OneDrive path",
        page_errors=page_errors,
        console_errors=console_errors,
    )
    _try_click_button(page, r"^Dismiss$")


def _capture_source_preview_dialog(  # noqa: PLR0913
    page: Page,
    output_dir: Path,
    manifest: list[dict[str, Any]],
    *,
    viewport: tuple[int, int],
    theme: str,
    capture_failures: list[str],
    page_errors: list[str],
    console_errors: list[str],
) -> None:
    """Open Source Preview modal for the multi-page PDF, capture it, and close it."""
    w, h = viewport
    preview_btn = page.get_by_role(
        "button",
        name=re.compile(r"Preview.*Enterprise Knowledge Ingestion Specification", re.IGNORECASE),
    ).first
    preview_opened = False
    try:
        if preview_btn.count() == 0:
            preview_btn = page.get_by_role(
                "button",
                name=re.compile(r"Preview", re.IGNORECASE),
            ).first
        if preview_btn.count() == 0:
            preview_btn = page.locator('[aria-label*="Preview"]').first
        if preview_btn.count() == 0:
            # Scroll down Step 1 list to bring virtualized candidate rows into semantics tree
            for _ in range(8):
                page.mouse.move(w // 2, h // 2)
                page.mouse.wheel(0, 400)
                _settle_frames(page, wait_ms=250)
                preview_btn = page.locator('[aria-label*="Preview"]').first
                if preview_btn.count() > 0:
                    break
        preview_btn.click(timeout=10_000)
        _semantic_by_text(page, "Source Preview").first.wait_for(state="visible", timeout=10_000)
        _settle_frames(page, wait_ms=700)
        preview_opened = True
    except Exception as exc:  # noqa: BLE001
        msg = _to_ascii(
            f"stressed_matrix [{theme} {w}x{h}]: Source Preview dialog open failed: {exc}"
        )
        capture_failures.append(msg)
        print(f"[WARN] {msg}")
    _capture(
        page,
        output_dir,
        manifest,
        name="source_preview_pdf",
        viewport=viewport,
        theme=theme,
        state="stressed",
        destination="Add & Sync Sources -> Source Preview (Multi-Page PDF)",
        page_errors=page_errors,
        console_errors=console_errors,
    )
    if preview_opened:
        _click_flet_button(page, "Close")
        _semantic_by_text(page, "Source Preview").first.wait_for(state="detached", timeout=10_000)
        _settle_frames(page, wait_ms=500)


def _capture_stressed_matrix(  # noqa: PLR0913
    page: Page,
    output_dir: Path,
    manifest: list[dict[str, Any]],
    *,
    viewport: tuple[int, int],
    theme: str,
    corpus_dir: Path,
    capture_failures: list[str],
    page_errors: list[str],
    console_errors: list[str],
) -> None:
    """Capture wizard steps 1-3, Review Staged modal, Source Preview, and error banner."""
    w, h = viewport
    _click_nav_destination(page, "Add & Sync Sources")
    _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    # Scan 15+ stressed items including long OneDrive paths & multi-page PDF.
    _scan_path_via_enter(page, str(corpus_dir))
    page.get_by_role("button", name=re.compile(r"Review Staged \([1-9]\d*\)")).first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _settle_frames(page, wait_ms=600)
    _capture(
        page,
        output_dir,
        manifest,
        name="wizard_step1_sources",
        viewport=viewport,
        theme=theme,
        state="stressed",
        destination="Add & Sync Sources -> Step 1",
        notes="15+ staged items, long OneDrive-style filenames, multi-page + low-yield PDFs",
        page_errors=page_errors,
        console_errors=console_errors,
    )

    # Open Review Staged Sources modal (Preview & Confirm style dialog).
    review_btn = page.get_by_role("button", name=re.compile(r"Review Staged \([1-9]\d*\)")).first
    review_btn.scroll_into_view_if_needed(timeout=5000)
    review_btn.click(timeout=10_000)
    _semantic_by_text(page, "Review Staged Sources").first.wait_for(state="visible", timeout=10_000)
    _settle_frames(page, wait_ms=700)
    _capture(
        page,
        output_dir,
        manifest,
        name="modal_review_staged",
        viewport=viewport,
        theme=theme,
        state="stressed",
        destination="Modal -> Review Staged Sources",
        page_errors=page_errors,
        console_errors=console_errors,
    )
    _click_flet_button(page, "Done")
    _semantic_by_text(page, "Review Staged Sources").first.wait_for(
        state="detached", timeout=10_000
    )
    _settle_frames(page, wait_ms=500)

    _capture_source_preview_dialog(
        page,
        output_dir,
        manifest,
        viewport=viewport,
        theme=theme,
        capture_failures=capture_failures,
        page_errors=page_errors,
        console_errors=console_errors,
    )

    # Step 2: Clean, Compact & Inspect
    try:
        _click_flet_button(page, "Next: Clean & Inspect")
        _semantic_by_text(page, "Step 2 of 3: Clean, Compact & Inspect").first.wait_for(
            state="visible", timeout=20_000
        )
        _settle_frames(page, wait_ms=600)
        _capture(
            page,
            output_dir,
            manifest,
            name="wizard_step2_clean",
            viewport=viewport,
            theme=theme,
            state="stressed",
            destination="Add & Sync Sources -> Step 2",
            page_errors=page_errors,
            console_errors=console_errors,
        )

        # Build & verify bundles before advancing to Step 3.
        _click_flet_button(page, "Build & Verify Bundles")
        _semantic_by_text(page, "Lossless verification passed").first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        _settle_frames(page, wait_ms=400)

        # Step 3: Choose Destinations & Sync
        _click_flet_button(page, "Next: Choose Destinations & Sync")
        _semantic_by_text(page, "Step 3 of 3: Choose Destinations & Sync").first.wait_for(
            state="visible", timeout=20_000
        )
        _settle_frames(page, wait_ms=600)
        _capture(
            page,
            output_dir,
            manifest,
            name="wizard_step3_sync",
            viewport=viewport,
            theme=theme,
            state="stressed",
            destination="Add & Sync Sources -> Step 3",
            page_errors=page_errors,
            console_errors=console_errors,
        )

        # Return to Step 1 to trigger active plain-English error + GitHub Bug Report CTA
        _click_flet_button(page, "Back: Clean & Inspect")
        _click_flet_button(page, "Back: Choose Sources")
        _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
            state="visible", timeout=20_000
        )
    except Exception as exc:  # noqa: BLE001
        msg = _to_ascii(
            f"stressed_matrix [{theme} {w}x{h}]: Wizard Steps 2/3 capture skipped: {exc}"
        )
        capture_failures.append(msg)
        print(f"[WARN] {msg}")

    # Trigger active error banner via nonexistent Windows OneDrive-style path.
    _capture_error_banner(
        page,
        output_dir,
        manifest,
        viewport=viewport,
        theme=theme,
        capture_failures=capture_failures,
        page_errors=page_errors,
        console_errors=console_errors,
    )


def _attach_error_listeners(  # noqa: PLR0913
    page: Page,
    *,
    theme: str,
    viewport: tuple[int, int],
    strict: bool,
    page_errors: list[str],
    console_errors: list[str],
    capture_failures: list[str],
) -> None:
    """Attach Playwright pageerror and console.error listeners for one page context."""
    w, h = viewport

    def _on_pageerror(err: Error) -> None:
        msg = _to_ascii(f"pageerror [{theme} {w}x{h}]: {err}")
        page_errors.append(msg)
        if strict:
            capture_failures.append(msg)
        print(f"[PAGEERROR] {msg}")

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            text = _to_ascii(f"console.error [{theme} {w}x{h}]: {msg.text}")
            console_errors.append(text)
            if strict:
                capture_failures.append(text)
            print(f"[CONSOLE_ERROR] {text}")

    page.on("pageerror", _on_pageerror)
    page.on("console", _on_console)


def run_capture(
    *,
    output_dir: Path,
    viewports: list[tuple[int, int]],
    themes: list[str],
    states: list[str],
    strict: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Launch an ephemeral Flet web server and capture the snapshot matrix."""
    manifest: list[dict[str, Any]] = []
    capture_failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="nb_vision_snap_") as tmp_root:
        tmp_path = Path(tmp_root)
        corpus_dir = _create_stressed_fixtures(tmp_path)
        cfg_path = tmp_path / "config.json"
        user_data_dir = tmp_path / "user_data"
        user_data_dir.mkdir(parents=True, exist_ok=True)

        port = _allocate_free_port()
        base_url = f"http://127.0.0.1:{port}"
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(user_data_dir)
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(cfg_path)

        with (
            managed_server_subprocess(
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
            ),
            sync_playwright() as playwright,
        ):
            browser = _launch_chromium_with_retry(playwright)
            try:
                for viewport in viewports:
                    w, h = viewport
                    for theme in themes:
                        ctx = browser.new_context(viewport={"width": w, "height": h})
                        page = ctx.new_page()
                        context_page_errors: list[str] = []
                        context_console_errors: list[str] = []
                        _attach_error_listeners(
                            page,
                            theme=theme,
                            viewport=viewport,
                            strict=strict,
                            page_errors=context_page_errors,
                            console_errors=context_console_errors,
                            capture_failures=capture_failures,
                        )
                        try:
                            _enable_flet_accessibility(page, base_url, width=w, height=h)
                            _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
                                state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
                            )
                            _set_theme(page, theme)

                            if "empty" in states:
                                _capture_empty_matrix(
                                    page,
                                    output_dir,
                                    manifest,
                                    viewport=viewport,
                                    theme=theme,
                                    capture_failures=capture_failures,
                                    page_errors=context_page_errors,
                                    console_errors=context_console_errors,
                                )
                            if "stressed" in states:
                                _capture_stressed_matrix(
                                    page,
                                    output_dir,
                                    manifest,
                                    viewport=viewport,
                                    theme=theme,
                                    corpus_dir=corpus_dir,
                                    capture_failures=capture_failures,
                                    page_errors=context_page_errors,
                                    console_errors=context_console_errors,
                                )
                        finally:
                            with contextlib.suppress(Exception):
                                page.close()
                            with contextlib.suppress(Exception):
                                ctx.close()
            finally:
                browser.close()

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(_to_ascii(f"[DONE] Captured {len(manifest)} snapshot(s) to {output_dir}"))
    print(_to_ascii(f"[MANIFEST] {manifest_path}"))
    if capture_failures:
        print(_to_ascii(f"[FAILURES] Recorded {len(capture_failures)} capture failure(s)"))
    return manifest, capture_failures


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Capture NotebookBridge Flet GUI snapshot matrix for Vision Goldfish audits."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Destination directory for PNGs "
            f"(defaults to {_DEFAULT_OUTPUT_DIR}, falling back to {_FALLBACK_OUTPUT_DIR})."
        ),
    )
    parser.add_argument(
        "--viewports",
        nargs="+",
        default=["1280x720", "960x640"],
        help="Viewports as WxH (default: 1280x720 960x640).",
    )
    parser.add_argument(
        "--themes",
        nargs="+",
        choices=["Light", "Dark"],
        default=list(_DEFAULT_THEMES),
        help="Material 3 themes to capture.",
    )
    parser.add_argument(
        "--states",
        nargs="+",
        choices=["empty", "stressed"],
        default=["empty", "stressed"],
        help="UI states to capture.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        default=False,
        help=(
            "Fail with exit code 1 if any capture step, panel wait, error banner check, "
            "uncaught pageerror, or console.error occurs."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    output_dir = _resolve_output_dir(args.output_dir)
    viewports: list[tuple[int, int]] = []
    for raw in args.viewports:
        w_str, h_str = raw.lower().split("x", maxsplit=1)
        viewports.append((int(w_str), int(h_str)))

    manifest, capture_failures = run_capture(
        output_dir=output_dir,
        viewports=viewports,
        themes=list(args.themes),
        states=list(args.states),
        strict=args.strict,
    )
    if args.strict and capture_failures:
        print(
            _to_ascii(f"[STRICT] Failing run due to {len(capture_failures)} recorded failure(s):"),
            file=sys.stderr,
        )
        for idx, failure in enumerate(capture_failures, start=1):
            print(_to_ascii(f"  {idx}. {failure}"), file=sys.stderr)
        return 1
    return 0 if manifest else 1


if __name__ == "__main__":
    raise SystemExit(main())
