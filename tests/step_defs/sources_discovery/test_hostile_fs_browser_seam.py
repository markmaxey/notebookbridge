"""1:1 pytest-bdd seam smoke test: MixedFilesystemBrowserDialog -> _on_mixed_browser_confirmed."""

# ruff: noqa: SLF001

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

import notebookbridge.gui.universal_app as universal_app_mod
from notebookbridge.adapters.ocr_engine import OCREngineAdapter
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.mixed_file_browser import MixedFilesystemBrowserDialog

FEATURE_FILE = "../../features/sources_discovery/hostile_fs_browser_seam.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "Confirming a hostile filesystem corpus through MixedFilesystemBrowserDialog "
    "stages valid files and skips bad ones gracefully",
)
def test_hostile_fs_browser_to_wizard_seam() -> None:
    """Hostile-FS corpus must flow cleanly through dialog confirm -> wizard callback."""


@given(
    "a hostile filesystem folder containing __MACOSX, ._ junk, a OneDrive placeholder, "
    "an image without Tesseract, a subfolder note, and a valid markdown file"
)
def given_hostile_fs_folder(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus = tmp_path / "hostile_corpus"
    corpus.mkdir(parents=True, exist_ok=True)
    # macOS junk
    macosx_dir = corpus / "__MACOSX"
    macosx_dir.mkdir()
    (macosx_dir / "._hidden.md").write_text("junk", encoding="utf-8")
    (corpus / "._appledouble.md").write_text("junk", encoding="utf-8")
    # Valid files (root + subfolder)
    (corpus / "valid_note.md").write_text("# Valid Note\n\nReal content.\n", encoding="utf-8")
    sub = corpus / "subfolder"
    sub.mkdir()
    (sub / "nested_note.md").write_text("# Nested Note\n\nSubfolder content.\n", encoding="utf-8")
    # OneDrive-style cloud placeholder + unreadable image without Tesseract
    placeholder = corpus / "dehydrated.pdf"
    placeholder.write_text("placeholder", encoding="utf-8")
    (corpus / "scan.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    monkeypatch.setattr(
        universal_app_mod,
        "is_cloud_only_placeholder",
        lambda p: Path(p).name == "dehydrated.pdf",
    )
    monkeypatch.setattr(OCREngineAdapter, "is_available", lambda _self: False)

    context["corpus"] = corpus


@given(
    "a MixedFilesystemBrowserDialog wired directly to AddSyncWizardView._on_mixed_browser_confirmed"
)
def given_dialog_wired_to_wizard(context: dict[str, Any], tmp_path: Path) -> None:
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
    dialog = MixedFilesystemBrowserDialog(
        start_dir=context["corpus"].parent,
        on_confirm=wizard._on_mixed_browser_confirmed,
        run_async=False,
    )
    context["app"] = app
    context["wizard"] = wizard
    context["dialog"] = dialog


@when("the user selects the hostile folder and confirms the browser dialog")
def when_confirm_hostile_folder(context: dict[str, Any]) -> None:
    dialog: MixedFilesystemBrowserDialog = context["dialog"]
    dialog.state.selected_folders.add(context["corpus"])
    context["confirmed_paths"] = dialog.confirm()


@then("the valid files are staged without crashing")
def then_valid_files_staged(context: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = context["wizard"]
    staged_names = {
        str(src.get("path_or_url", "")).replace("\\", "/").rsplit("/", maxsplit=1)[-1]
        for src in wizard.state.candidate_sources
    }
    assert "valid_note.md" in staged_names
    assert "nested_note.md" in staged_names


@then("no __MACOSX or ._ junk files are staged")
def then_no_junk_staged(context: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = context["wizard"]
    for src in wizard.state.candidate_sources:
        path_str = str(src.get("path_or_url", "")).replace("\\", "/")
        assert "__MACOSX" not in path_str
        filename = path_str.rsplit("/", maxsplit=1)[-1]
        assert not filename.startswith("._")


@then("skipped unreadable or placeholder items are reported cleanly without raising")
def then_skipped_items_reported(context: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = context["wizard"]
    skipped_names = {entry.path.name for entry in wizard._skipped_reasons}
    assert "dehydrated.pdf" in skipped_names or any(
        p.name == "dehydrated.pdf" for p in wizard._skipped_placeholders
    )
    assert wizard.state.last_error is None
