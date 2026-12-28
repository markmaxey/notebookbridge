"""BDD step definitions for Issue #64: graceful OCR skip and MRO error translation."""

# ruff: noqa: SLF001

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.gmail_scraper import GmailAuthenticationError
from notebookbridge.adapters.imap_adapter import IMAPConnectionError
from notebookbridge.adapters.ocr_engine import (
    OCREngineAdapter,
    OCREngineUnavailableError,
    OCRExtractionError,
)
from notebookbridge.adapters.webhook_relay import WebhookDispatchError
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import FriendlyErrorReport, FriendlyErrorTranslator
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_PATH = "../../features/sources_discovery/ocr_unavailable_graceful_skip.feature"


def _make_app_and_wizard(tmp_path: Path) -> tuple[NotebookBridgeUniversalApp, AddSyncWizardView]:
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(ws_dir),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "downloads"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store, headless=True)
    wizard = AddSyncWizardView(app)
    return app, wizard


def _write_sample_image(path: Path, fmt: str) -> Path:
    img = Image.new("RGB", (32, 32), color=(240, 240, 240))
    img.save(path, format=fmt)
    return path


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_PATH,
    "Scanning a mixed folder with an image when Tesseract OCR is unavailable "
    "skips the image gracefully",
)
def test_mixed_folder_scan_skips_image_when_ocr_unavailable() -> None:
    """Scanning a mixed folder with an image must skip gracefully when Tesseract is missing."""


@scenario(
    FEATURE_PATH,
    "Mixed browser confirmation on a single image when Tesseract OCR is unavailable "
    "surfaces the skipped banner without crashing",
)
def test_mixed_browser_single_image_skips_when_ocr_unavailable() -> None:
    """Confirming a single image via mixed browser must show skipped banner without error modal."""


@scenario(
    FEATURE_PATH,
    "FriendlyErrorTranslator resolves exception subclasses via MRO "
    "instead of Unexpected Operation Error",
)
def test_friendly_error_translator_resolves_subclasses_via_mro() -> None:
    """FriendlyErrorTranslator must walk MRO so subclasses inherit catalog entries."""


@scenario(
    FEATURE_PATH,
    "Mixed browser confirmation on a folder with supported files, a subfolder, "
    "and an un-OCRable image stages all supported files and skips the image",
)
def test_mixed_browser_folder_with_subfolder_and_unocrable_image() -> None:
    """Issue #68: mixed folder with subfolder + image stages all supported files and skips image."""


@scenario(
    FEATURE_PATH,
    "Mixed browser confirmation respects Include subfolders when disabled",
)
def test_mixed_browser_folder_respects_include_subfolders_disabled() -> None:
    """Disabling Include subfolders in mixed browser limits staging to top-level files."""


# --- Given steps ---


@given("a local folder containing a valid Markdown document and a PNG image with OCR unavailable")
def given_mixed_folder_with_png_and_no_ocr(
    ctx: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "mixed_images"
    folder.mkdir(parents=True, exist_ok=True)
    md_path = folder / "readme.md"
    md_path.write_text("# Project Notes\n\nValid sibling Markdown content.\n", encoding="utf-8")
    png_path = _write_sample_image(folder / "diagram.png", "PNG")

    monkeypatch.setattr(OCREngineAdapter, "is_available", lambda _self: False)
    app, wizard = _make_app_and_wizard(tmp_path)
    ctx["app"] = app
    ctx["wizard"] = wizard
    ctx["folder"] = folder
    ctx["md_path"] = md_path
    ctx["image_path"] = png_path


@given("a Screen 1 wizard with a JPEG image selected and OCR unavailable")
def given_single_jpeg_and_no_ocr(
    ctx: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "images_only"
    folder.mkdir(parents=True, exist_ok=True)
    jpg_path = _write_sample_image(folder / "receipt.jpg", "JPEG")

    monkeypatch.setattr(OCREngineAdapter, "is_available", lambda _self: False)
    app, wizard = _make_app_and_wizard(tmp_path)
    ctx["app"] = app
    ctx["wizard"] = wizard
    ctx["image_path"] = jpg_path


@given(
    "exception subclasses including OCREngineUnavailableError, OCRExtractionError, "
    "WebhookDispatchError, GmailAuthenticationError, and IMAPConnectionError"
)
def given_exception_subclasses(ctx: dict[str, Any]) -> None:
    ctx["exceptions"] = {
        "ocr_unavailable": OCREngineUnavailableError(
            "Tesseract OCR binary or pytesseract library is not available on this system."
        ),
        "ocr_extraction": OCRExtractionError("Corrupt image bytes"),
        "webhook_dispatch": WebhookDispatchError("Webhook returned HTTP 503"),
        "gmail_auth": GmailAuthenticationError("OAuth token expired"),
        "imap_conn": IMAPConnectionError("IMAP TLS handshake failed"),
    }


@given(
    "a local folder containing a supported Markdown file, a subfolder with supported documents, "
    "and a PNG image with OCR unavailable"
)
def given_mixed_folder_with_subfolder_and_png(
    ctx: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "webinar_metrics"
    subfolder = folder / "slides"
    subfolder.mkdir(parents=True, exist_ok=True)
    top_md = folder / "overview.md"
    top_md.write_text("# Webinar Overview\n\nTop-level supported document.\n", encoding="utf-8")
    sub_md = subfolder / "metrics.md"
    sub_md.write_text("# Metrics\n\nSubfolder markdown content.\n", encoding="utf-8")
    sub_txt = subfolder / "transcript.txt"
    sub_txt.write_text("Subfolder plain text transcript.", encoding="utf-8")
    png_path = _write_sample_image(folder / "chart.png", "PNG")

    monkeypatch.setattr(OCREngineAdapter, "is_available", lambda _self: False)
    app, wizard = _make_app_and_wizard(tmp_path)
    ctx["app"] = app
    ctx["wizard"] = wizard
    ctx["folder"] = folder
    ctx["top_md"] = top_md
    ctx["sub_files"] = [sub_md, sub_txt]
    ctx["image_path"] = png_path


# --- When steps ---


@when("the user scans the local folder in Add and Sync Sources")
def when_user_scans_folder(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    folder: Path = ctx["folder"]
    wizard._file_path_field.value = str(folder)
    wizard._on_scan_files_clicked()


@when("the user confirms the JPEG image via the mixed browser callback")
def when_user_confirms_jpeg_via_mixed_browser(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    image_path: Path = ctx["image_path"]
    wizard._on_mixed_browser_confirmed([image_path])


@when("FriendlyErrorTranslator translates each exception subclass")
def when_translator_translates_subclasses(ctx: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = {}
    for key, exc in ctx["exceptions"].items():
        reports[key] = FriendlyErrorTranslator.translate(exc)
    ctx["reports"] = reports


@when("the user confirms the folder via the mixed browser with Include subfolders enabled")
def when_user_confirms_folder_include_subfolders_on(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    folder: Path = ctx["folder"]
    dialog = wizard.open_mixed_file_browser(start_dir=folder.parent, run_async=False)
    dialog.set_include_subfolders(True)
    dialog.state.selected_folders.add(folder)
    dialog.confirm()


@when("the user confirms the folder via the mixed browser with Include subfolders disabled")
def when_user_confirms_folder_include_subfolders_off(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    folder: Path = ctx["folder"]
    dialog = wizard.open_mixed_file_browser(start_dir=folder.parent, run_async=False)
    dialog.set_include_subfolders(False)
    dialog.state.selected_folders.add(folder)
    dialog.confirm()


# --- Then steps ---


@then("the valid Markdown document is staged as a candidate source")
def then_valid_md_staged(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    md_path: Path = ctx["md_path"]
    staged_paths = {str(c.get("path_or_url", "")) for c in wizard.state.candidate_sources}
    assert str(md_path) in staged_paths


@then("no global error banner is recorded on workspace state")
def then_no_global_error_banner(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert app.workspace_state.last_error is None, (
        f"Expected no global error banner, got: {app.workspace_state.last_error!r}"
    )


@then(
    "the Screen 1 skipped files banner displays a plain-English OCR unavailable reason "
    "with retry disabled"
)
def then_skipped_banner_shows_ocr_reason(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    image_path: Path = ctx["image_path"]
    assert image_path in wizard._skipped_placeholders
    assert wizard._onedrive_placeholder_banner.visible is True
    assert wizard._skipped_files_tile.visible is True

    controls = list(wizard._skipped_files_tile.controls or [])
    row_texts = [str(getattr(ctrl, "value", "") or "") for ctrl in controls]
    combined = " | ".join(row_texts).lower()
    assert image_path.name.lower() in combined
    assert "ocr" in combined
    assert "tesseract" in combined
    assert "unexpected operation error" not in combined
    assert "traceback" not in combined
    assert "uv " not in combined

    retry_buttons = [
        ctrl
        for ctrl in controls
        if getattr(ctrl, "text", None) == "Retry OneDrive downloads"
        or getattr(ctrl, "content", None) == "Retry OneDrive downloads"
    ]
    assert retry_buttons, "Expected Retry OneDrive downloads button in skipped tile controls"
    assert retry_buttons[0].disabled is True


@then("none of the translated reports should fall back to Unexpected Operation Error")
def then_no_unexpected_operation_error_fallback(ctx: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = ctx["reports"]
    for key, report in reports.items():
        assert report.title != "Unexpected Operation Error", (
            f"Subclass {key} unexpectedly fell back to 'Unexpected Operation Error'"
        )


@then("OCREngineUnavailableError should provide plain-English OCR guidance without CLI hints")
def then_ocr_unavailable_guidance_plain_english(ctx: dict[str, Any]) -> None:
    report: FriendlyErrorReport = ctx["reports"]["ocr_unavailable"]
    assert "OCR" in report.title
    assert "Tesseract" in report.user_guidance
    assert "uv " not in report.user_guidance.lower()
    assert "notebookbridge " not in report.user_guidance.lower()


@then("each adapter subclass should inherit its parent catalog title")
def then_subclasses_inherit_parent_titles(ctx: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = ctx["reports"]
    assert reports["ocr_extraction"].title == "OCR Text Recognition Failed"
    assert reports["webhook_dispatch"].title == "Webhook Dispatch Failed"
    assert reports["gmail_auth"].title == "Gmail Attachment Extraction Failed"
    assert reports["imap_conn"].title == "IMAP Mailbox Connection Failed"


@then("all supported files including those inside the subfolder are staged as candidate sources")
def then_all_supported_files_including_subfolder_staged(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    top_md: Path = ctx["top_md"]
    sub_files: list[Path] = ctx["sub_files"]
    staged_paths = {str(c.get("path_or_url", "")) for c in wizard.state.candidate_sources}
    assert str(top_md) in staged_paths
    for sub_file in sub_files:
        assert str(sub_file) in staged_paths, (
            f"Missing subfolder file in staged sources: {sub_file}"
        )


@then("only top-level supported files are staged as candidate sources")
def then_only_top_level_supported_files_staged(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    top_md: Path = ctx["top_md"]
    sub_files: list[Path] = ctx["sub_files"]
    staged_paths = {str(c.get("path_or_url", "")) for c in wizard.state.candidate_sources}
    assert str(top_md) in staged_paths
    for sub_file in sub_files:
        assert str(sub_file) not in staged_paths, (
            f"Unexpected subfolder file staged with Include subfolders disabled: {sub_file}"
        )
