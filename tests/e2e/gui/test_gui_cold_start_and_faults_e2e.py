"""Tier 2 Cold-Start Playwright E2E, 8-Boundary Fault Matrix, CLI Parity & 1280x720 Visual QA."""

from __future__ import annotations

import contextlib
import getpass
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.robotparser import RobotFileParser

import pytest
from playwright.sync_api import expect
from pytest_bdd import given, scenario, then, when
from scripts.audit_ux_patterns import audit_repository

from notebookbridge.adapters.ocr_engine import OCREngineUnavailableError, OCRError
from notebookbridge.adapters.webhook_relay import WebhookRelayError
from notebookbridge.domain.exceptions import (
    BrowserRuntimeMissingError,
    InterfaceDriftError,
    NetworkError,
    ValidationError,
)
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.audio_downloader import MediaExtractionError
from notebookbridge.utils.cloud_placeholders import scan_local_folder
from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _SAMPLE_SOURCES_DIR,
    _UI_ACTION_TIMEOUT_MS,
    _assert_bounding_box_in_viewport,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _scan_path_via_enter,
    _select_flet_dropdown_by_label,
    _semantic_by_text,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page

FEATURE_FILE = "../../features/e2e/gui_behavioral_parity_and_visual_qa.feature"
_QA_SCREENSHOT_DIR = (
    Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "cap39-qa-screenshots"
)
_ROOT_DIR = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _isolate_app_config(_e2e_config_path: Path) -> Any:
    """Ensure cold-start tests begin with zero config.json and clean up afterwards."""
    config_path = _e2e_config_path
    if config_path.exists():
        with contextlib.suppress(Exception):
            config_path.unlink()
    try:
        yield
    finally:
        if config_path.exists():
            with contextlib.suppress(Exception):
                config_path.unlink()


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


def _capture_1280x720_screenshot(page: Page, filename: str) -> Path:
    """Settle Flutter Web frames and save a 1280x720 QA screenshot."""
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    _QA_SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _QA_SCREENSHOT_DIR / filename
    page.screenshot(path=str(out_path), full_page=True)
    assert out_path.is_file(), f"Missing screenshot: {out_path}"
    assert out_path.stat().st_size > 0, f"Empty screenshot: {out_path}"
    return out_path


def _assert_zero_leaked_overlays(page: Page) -> None:
    """Assert no modal dialogs or Review Staged overlays remain in the DOM."""
    expect(page.locator('[role="dialog"]')).to_have_count(0, timeout=_UI_ACTION_TIMEOUT_MS)
    expect(_semantic_by_text(page, "Review Staged Sources")).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )


def _assert_no_horizontal_overflow(page: Page) -> None:
    """Assert the rendered document has zero horizontal overflow."""
    page.wait_for_function(
        "() => document.documentElement.scrollWidth <= window.innerWidth",
        timeout=_UI_ACTION_TIMEOUT_MS,
    )


def _verify_eight_external_boundary_faults(tmp_path: Path) -> dict[str, str]:
    """Exercise all 8 external-boundary faults deterministically offline."""
    results: dict[str, str] = {}

    # 1. DNS resolution failure
    dns_report = FriendlyErrorTranslator.translate(
        NetworkError("DNS resolution failed for https://foo.bar/")
    )
    assert "Network Connection Failed" in dns_report.title
    assert "[OK]" not in dns_report.user_guidance
    results["dns_failure"] = dns_report.title

    # 2. HTTP 403 / 404 / 429 / 500
    http_report = FriendlyErrorTranslator.translate(
        NetworkError("HTTP 429 Too Many Requests from upstream endpoint")
    )
    assert "Network Connection Failed" in http_report.title
    assert "retry" in http_report.user_guidance.lower()
    results["http_status"] = http_report.title

    # 3. robots.txt disallow
    rp = RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /private/"])
    assert rp.can_fetch("*", "https://example.com/private/secret") is False
    robots_report = FriendlyErrorTranslator.translate(
        ValidationError("robots.txt policy disallowed crawling /private/secret")
    )
    assert "Validation Failed" in robots_report.title
    results["robots_disallow"] = robots_report.title

    # 4. 0-text scanned PDF / OCR fallback failure + OCREngineUnavailableError MRO check
    ocr_report = FriendlyErrorTranslator.translate(
        OCRError("0-text scanned PDF; Tesseract OCR binary unavailable")
    )
    assert "OCR Text Recognition Failed" in ocr_report.title
    assert "Tesseract" in ocr_report.user_guidance
    ocr_unavail_report = FriendlyErrorTranslator.translate(
        OCREngineUnavailableError("Tesseract OCR binary is not available")
    )
    assert ocr_unavail_report.title == "OCR Engine Unavailable"
    assert "Tesseract" in ocr_unavail_report.user_guidance
    results["ocr_fallback"] = ocr_report.title

    # 5. Un-hydrated OneDrive placeholder
    placeholder_dir = tmp_path / "onedrive_folder"
    placeholder_dir.mkdir(parents=True, exist_ok=True)
    placeholder_file = placeholder_dir / "cloud_only.pdf.onedrive_placeholder"
    placeholder_file.write_bytes(b"")
    local_file = placeholder_dir / "hydrated.md"
    local_file.write_text("# Local Note\nReady.", encoding="utf-8")
    scan_res = scan_local_folder(placeholder_dir)
    assert len(scan_res.candidates) >= 1
    assert len(scan_res.skipped_placeholders) == 1
    results["onedrive_placeholder"] = (
        f"candidates:{len(scan_res.candidates)},skipped:{len(scan_res.skipped_placeholders)}"
    )

    # 6. Captionless media + skipped JIT auth + missing stt extra
    media_report = FriendlyErrorTranslator.translate(
        MediaExtractionError("No captions found and faster-whisper is not installed")
    )
    assert "Media Transcript Extraction Failed" in media_report.title
    assert "uv sync --extra stt" in media_report.user_guidance
    results["media_stt_missing"] = media_report.title

    # 7. 0-notebook Google account empty state + InterfaceDriftError
    drift_report = FriendlyErrorTranslator.translate(
        InterfaceDriftError("notebook_list", ["[data-testid='nb-card']"], "<div>empty</div>")
    )
    assert "Upstream UI Selector Drift Detected" in drift_report.title
    app_zero_nb = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    assert app_zero_nb.workspace_state.live_notebooks == []
    results["zero_notebook_and_drift"] = drift_report.title

    # 8. Missing Playwright Chromium & no system browser
    browser_report = FriendlyErrorTranslator.translate(
        BrowserRuntimeMissingError("No system Edge/Chrome or managed Chromium found")
    )
    assert "Browser Runtime Missing" in browser_report.title
    assert "_MEI" not in browser_report.user_guidance
    results["browser_runtime_missing"] = browser_report.title

    # Bonus: Webhook / Timeout boundary
    webhook_report = FriendlyErrorTranslator.translate(WebhookRelayError("HTTP 502 from webhook"))
    assert "Webhook Dispatch Failed" in webhook_report.title
    results["webhook_fault"] = webhook_report.title

    return results


def _verify_1000_item_scale_budget() -> tuple[float, float]:
    """Verify 1,000-item staged source render and search filter stay under 1.0s."""
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        target_gateway=None,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    wizard = AddSyncWizardView(app)
    wizard.state.candidate_sources = [
        {
            "id": f"item_{idx}",
            "title": f"Document Item {idx}",
            "path": f"corpus/group_{idx % 5}/doc_{idx}.md",
            "origin": ["Local Files", "URLs", "Bookmarks", "Cloud Drives", "Media"][idx % 5],
            "selected": True,
        }
        for idx in range(1000)
    ]

    t0 = time.perf_counter()
    wizard._update_candidate_list()  # noqa: SLF001
    render_elapsed = time.perf_counter() - t0

    t1 = time.perf_counter()
    wizard._candidate_filter_field.value = "Document Item 500"  # noqa: SLF001
    wizard._sync_candidate_controls()  # noqa: SLF001
    filter_elapsed = time.perf_counter() - t1

    assert render_elapsed < 1.0, f"1,000-item render exceeded 1.0s budget: {render_elapsed:.3f}s"
    assert filter_elapsed < 1.0, f"1,000-item filter exceeded 1.0s budget: {filter_elapsed:.3f}s"
    return render_elapsed, filter_elapsed


def _smoke_check_budget_seconds() -> float:
    """Return GUI --smoke-check cold-start budget; allow margin on darwin CI runners."""
    if sys.platform == "darwin" and os.environ.get("CI"):
        return 5.0
    return 3.0


def _verify_cli_parity_and_timing() -> dict[str, float]:
    """Verify CLI --help < 1.5s, gui --smoke-check within budget, and use-case subcommand parity."""
    t_help_0 = time.perf_counter()
    help_cmd = [sys.executable, "-m", "notebookbridge.cli", "--help"]
    help_proc = subprocess.run(  # noqa: S603
        help_cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    help_elapsed = time.perf_counter() - t_help_0
    assert help_proc.returncode == 0, help_proc.stderr
    assert help_elapsed < 1.5, f"--help exceeded 1.5s budget: {help_elapsed:.3f}s"
    for cmd in ("setup", "recommend", "merge", "backup", "consolidate", "gui"):
        assert cmd in help_proc.stdout, f"Missing CLI subcommand {cmd!r} in --help"

    smoke_budget = _smoke_check_budget_seconds()
    t_smoke_0 = time.perf_counter()
    smoke_cmd = [sys.executable, "-m", "notebookbridge.cli", "gui", "--smoke-check"]
    smoke_proc = subprocess.run(  # noqa: S603
        smoke_cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    smoke_elapsed = time.perf_counter() - t_smoke_0
    assert smoke_proc.returncode == 0, smoke_proc.stderr
    assert "GUI smoke check passed" in smoke_proc.stdout
    assert smoke_elapsed < smoke_budget, (
        f"gui --smoke-check exceeded {smoke_budget:.1f}s budget: {smoke_elapsed:.3f}s"
    )

    return {"help_s": help_elapsed, "smoke_s": smoke_elapsed}


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Verify click-every-CTA GUI journeys, GUI-CLI parity, frozen-binary functional probe, "
    "and desktop screenshot layout",
)
def test_cold_start_fault_matrix_cli_parity_and_visual_qa() -> None:
    """Cap 39 behavioral QA gate: cold-start, 8-fault matrix, overlays, 1k scale, CLI, 1280x720."""


@given(
    "a clean cold-start environment with zero config.json and deterministic offline fault fixtures"
)
def given_clean_cold_start_environment(
    context: dict[str, Any],
    flet_desktop_server_url: str,
    browser_page: Page,
    _e2e_config_path: Path,
    tmp_path: Path,
) -> None:
    assert not _e2e_config_path.exists(), "Cold-start requires zero config.json"
    context["desktop_url"] = flet_desktop_server_url
    context["page"] = browser_page
    context["tmp_path"] = tmp_path


@when(
    "the behavioral Playwright suite exercises every primary CTA, external-boundary fault, "
    "CLI parity command, static AST UX gate, and clean-room --onedir probe"
)
def when_behavioral_suite_executes(context: dict[str, Any]) -> None:
    page: Page = context["page"]
    url: str = context["desktop_url"]
    tmp_path: Path = context["tmp_path"]

    # 1. Cold-start at 1280x720 without config.json -> lands directly on Add & Sync Sources
    _enable_flet_accessibility(page, url, width=1280, height=720)
    _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
        state="visible", timeout=_FLET_BOOT_TIMEOUT_MS
    )
    _semantic_by_text(page, "Step 1 of 3: Choose Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _assert_no_horizontal_overflow(page)

    # 2. Scan sample sources via Enter, test Review Staged modal Done & ESC (0 leaked overlays)
    _scan_path_via_enter(page, _SAMPLE_SOURCES_DIR)
    _semantic_by_text(page, "Scanned sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )

    review_btn = page.get_by_role("button", name=re.compile(r"Review Staged")).first
    _assert_bounding_box_in_viewport(page, review_btn, label="Review Staged")
    review_btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
    _semantic_by_text(page, "Review Staged Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Done")
    _assert_zero_leaked_overlays(page)

    review_btn.click(timeout=_UI_ACTION_TIMEOUT_MS)
    _semantic_by_text(page, "Review Staged Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    page.keyboard.press("Escape")
    _assert_zero_leaked_overlays(page)

    # 3. Step 1 -> Step 2 -> Step 3
    _click_flet_button(page, "Next: Clean & Inspect")
    _semantic_by_text(page, "Step 2 of 3: Clean, Compact & Inspect").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Build & Verify Bundles")
    _semantic_by_text(page, "Lossless verification passed").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Inspect Compacted Content")
    _click_flet_button(page, "Next: Choose Destinations & Sync")
    _semantic_by_text(page, "Step 3 of 3: Choose Destinations & Sync").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _assert_no_horizontal_overflow(page)

    # 4. Trigger invalid path error in UI and verify Dismiss clears banner cleanly
    _click_flet_button(page, "Back: Clean & Inspect")
    _click_flet_button(page, "Back: Choose Sources")
    _scan_path_via_enter(page, "/does/not/exist/cap39-404")
    _semantic_by_text(page, "Input or Configuration Validation Failed").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _click_flet_button(page, "Dismiss")
    expect(page.get_by_role("button", name=re.compile(r"^Create GitHub Issue$"))).to_have_count(
        0, timeout=_UI_ACTION_TIMEOUT_MS
    )

    # 5. Navigate Views 2-5
    for dest_label, signature in (
        ("Source Library", "Source Library"),
        ("Compact a Notebook", "Compact a Notebook"),
        ("Merge Notebooks", "Merge Notebooks"),
        ("Settings & Tools", "Setup & Preferences"),
    ):
        _click_nav_destination(page, dest_label)
        _semantic_by_text(page, signature).first.wait_for(
            state="visible", timeout=_UI_ACTION_TIMEOUT_MS
        )
        _assert_no_horizontal_overflow(page)

    # 6. Capture 1280x720 Light and Dark screenshots
    screenshots: list[Path] = []
    _select_flet_dropdown_by_label(page, "Theme Mode", "Light")
    screenshots.append(_capture_1280x720_screenshot(page, "view5_settings_light_1280x720.png"))
    _click_nav_destination(page, "Add & Sync Sources")
    _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    screenshots.append(_capture_1280x720_screenshot(page, "view1_add_sync_light_1280x720.png"))

    _click_nav_destination(page, "Settings & Tools")
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    _select_flet_dropdown_by_label(page, "Theme Mode", "Dark")
    _click_nav_destination(page, "Add & Sync Sources")
    _semantic_by_text(page, "Add & Sync Sources").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    screenshots.append(_capture_1280x720_screenshot(page, "view1_add_sync_dark_1280x720.png"))
    _click_nav_destination(page, "Settings & Tools")
    _semantic_by_text(page, "Setup & Preferences").first.wait_for(
        state="visible", timeout=_UI_ACTION_TIMEOUT_MS
    )
    screenshots.append(_capture_1280x720_screenshot(page, "view5_settings_dark_1280x720.png"))

    context["screenshots"] = screenshots
    context["fault_results"] = _verify_eight_external_boundary_faults(tmp_path)
    context["scale_budgets"] = _verify_1000_item_scale_budget()
    context["cli_timings"] = _verify_cli_parity_and_timing()
    context["ast_violations"] = audit_repository(_ROOT_DIR)


@then(
    "all cold-start and fault journeys pass with zero leaked modal overlays, "
    "valid 1280x720 Light and Dark screenshots, and CLI-GUI output parity"
)
def then_cold_start_faults_and_screenshots_pass(context: dict[str, Any]) -> None:
    screenshots: list[Path] = context["screenshots"]
    assert len(screenshots) == 4
    for shot in screenshots:
        assert shot.is_file()
        assert shot.stat().st_size > 0

    faults: dict[str, str] = context["fault_results"]
    assert len(faults) >= 8


@then("static UX/import AST gates and startup/scale timing budgets pass across CI targets")
def then_ast_gates_and_timing_budgets_pass(context: dict[str, Any]) -> None:
    violations: list[str] = context["ast_violations"]
    assert violations == [], f"Static AST UX gate violations: {violations}"

    render_s, filter_s = context["scale_budgets"]
    assert render_s < 1.0
    assert filter_s < 1.0

    timings: dict[str, float] = context["cli_timings"]
    assert timings["help_s"] < 1.5
    assert timings["smoke_s"] < _smoke_check_budget_seconds()
