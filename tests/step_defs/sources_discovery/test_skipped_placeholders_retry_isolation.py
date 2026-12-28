"""BDD step definitions for mixed-type _skipped_placeholders retry isolation."""

# ruff: noqa: SLF001

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft
import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views import add_sync_wizard as add_sync_wizard_mod
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.utils.cloud_placeholders import scan_local_folder
from tests.fixtures.fault_builders import build_ole2_doc, build_onedrive_placeholder
from tests.fixtures.hostile_fs import build_hostile_fs_corpus

FEATURE_PATH = "../../features/sources_discovery/skipped_placeholders_retry_isolation.feature"


def _make_wizard(tmp_path: Path) -> AddSyncWizardView:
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
    return AddSyncWizardView(app)


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_PATH,
    "Mixed folder retries only the OneDrive placeholder and leaves legacy .doc skipped",
)
def test_mixed_folder_retries_only_onedrive_placeholder() -> None:
    """Mixed folder: Retry OneDrive downloads must skip legacy OLE2 .doc files."""


@scenario(
    FEATURE_PATH,
    "Legacy .doc-only folder does not invoke cloud hydration on retry",
)
def test_legacy_doc_only_folder_skips_cloud_hydration() -> None:
    """Legacy .doc-only folder: Retry OneDrive downloads must not call hydrate_cloud_placeholder."""


@scenario(
    FEATURE_PATH,
    "OneDrive placeholder-only folder hydrates and clears skipped placeholders",
)
def test_onedrive_placeholder_only_folder_happy_path() -> None:
    """OneDrive placeholder-only folder: happy-path retry hydrates and clears skipped list."""


@scenario(
    FEATURE_PATH,
    "OneDrive hydration OSError retains placeholder and keeps error feedback visible",
)
def test_onedrive_hydration_oserror_retains_placeholder_and_feedback() -> None:
    """OSError during hydration must retain placeholder and preserve visible error feedback."""


@scenario(
    FEATURE_PATH,
    "OneDrive hydration RuntimeError retains placeholder and surfaces error feedback",
)
def test_onedrive_hydration_runtime_error_retains_placeholder_and_feedback() -> None:
    """RuntimeError during hydration must retain placeholder and surface error feedback."""


@scenario(
    FEATURE_PATH,
    "Legacy .doc-only folder hides Retry OneDrive downloads button and shows .doc skip reason",
)
def test_legacy_doc_only_hides_retry_button_and_shows_doc_reason() -> None:
    """Legacy .doc-only folder: omit Retry button and show .doc skip reason."""


@scenario(
    FEATURE_PATH,
    "Mixed folder shows Retry OneDrive downloads enabled when idle and disabled while hydrating",
)
def test_mixed_folder_shows_retry_button_enabled_then_disabled_while_hydrating() -> None:
    """Mixed folder: Retry button enabled when idle, disabled while hydrating."""


@scenario(
    FEATURE_PATH,
    "Unreadable-only skipped files hide Retry OneDrive downloads button",
)
def test_unreadable_only_hides_retry_button() -> None:
    """Unreadable-only skipped files: omit Retry OneDrive downloads button."""


@scenario(
    FEATURE_PATH,
    "Legacy .doc fallback without skipped_reasons shows .doc reason and hides Retry button",
)
def test_legacy_doc_fallback_without_skipped_reasons() -> None:
    """Fallback reconstruction without _skipped_reasons maps .doc and hides Retry button."""


# --- Given steps ---


@given(
    "a local folder containing a legacy OLE2 .doc file, an OneDrive placeholder stub, "
    "and a valid Markdown file"
)
def given_mixed_folder(ctx: dict[str, Any], tmp_path: Path) -> None:
    folder = tmp_path / "mixed_sources"
    folder.mkdir()
    doc_path = build_ole2_doc(folder / "legacy_notes.doc")
    placeholder_path = build_onedrive_placeholder(
        folder / "cloud_brief.docx.onedrive_placeholder",
        label="cloud_brief",
    )
    md_path = folder / "valid_notes.md"
    md_path.write_text("# Valid Notes\n\nReady for ingestion.\n", encoding="utf-8")

    ctx["wizard"] = _make_wizard(tmp_path)
    ctx["folder"] = folder
    ctx["doc_path"] = doc_path
    ctx["placeholder_path"] = placeholder_path
    ctx["md_path"] = md_path
    ctx["hydrated_calls"] = []


@given("a local folder containing only a legacy OLE2 .doc file")
def given_legacy_doc_only_folder(ctx: dict[str, Any], tmp_path: Path) -> None:
    folder = tmp_path / "doc_only"
    folder.mkdir()
    doc_path = build_ole2_doc(folder / "legacy_only.doc")

    ctx["wizard"] = _make_wizard(tmp_path)
    ctx["folder"] = folder
    ctx["doc_path"] = doc_path
    ctx["hydrated_calls"] = []


@given("a local folder containing only an OneDrive placeholder stub")
def given_placeholder_only_folder(ctx: dict[str, Any], tmp_path: Path) -> None:
    folder = tmp_path / "placeholder_only"
    folder.mkdir()
    placeholder_path = build_onedrive_placeholder(
        folder / "cloud_report.docx.onedrive_placeholder",
        label="cloud_report",
    )

    ctx["wizard"] = _make_wizard(tmp_path)
    ctx["folder"] = folder
    ctx["placeholder_path"] = placeholder_path
    ctx["hydrated_calls"] = []


@given("the wizard scans that local folder into skipped placeholders")
def given_wizard_scans_folder(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    folder: Path = ctx["folder"]
    wizard._file_path_field.value = str(folder)
    wizard._on_scan_files_clicked()
    assert wizard._skipped_placeholders, "Expected scan to populate _skipped_placeholders"


# --- When steps ---


@when("the user triggers Retry OneDrive downloads with hydration stubbed to record calls")
def when_retry_with_recording_stub(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    calls: list[Path] = ctx["hydrated_calls"]

    def _recording_hydrate(path: Path, **_kwargs: Any) -> bool:
        calls.append(path)
        return False

    monkeypatch.setattr(add_sync_wizard_mod, "hydrate_cloud_placeholder", _recording_hydrate)
    wizard._on_retry_onedrive_placeholders_clicked()


@when(
    "the user triggers Retry OneDrive downloads with hydration succeeding and materializing "
    "the file"
)
def when_retry_with_success_stub(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    calls: list[Path] = ctx["hydrated_calls"]
    folder: Path = ctx["folder"]

    def _succeeding_hydrate(path: Path, **_kwargs: Any) -> bool:
        calls.append(path)
        materialized = folder / "cloud_report.md"
        materialized.write_text("# Cloud Report\n\nDownloaded from OneDrive.\n", encoding="utf-8")
        if path.exists():
            path.unlink()
        ctx["materialized_path"] = materialized
        return True

    monkeypatch.setattr(add_sync_wizard_mod, "hydrate_cloud_placeholder", _succeeding_hydrate)
    wizard._on_retry_onedrive_placeholders_clicked()


@when("the user triggers Retry OneDrive downloads and hydration raises an OSError")
def when_retry_raises_oserror(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    calls: list[Path] = ctx["hydrated_calls"]

    def _failing_hydrate(path: Path, **_kwargs: Any) -> bool:
        calls.append(path)
        msg = "network unreachable"
        raise OSError(msg)

    monkeypatch.setattr(add_sync_wizard_mod, "hydrate_cloud_placeholder", _failing_hydrate)
    wizard._on_retry_onedrive_placeholders_clicked()


@when("the user triggers Retry OneDrive downloads and hydration raises a RuntimeError")
def when_retry_raises_runtime_error(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    calls: list[Path] = ctx["hydrated_calls"]

    def _crashing_hydrate(path: Path, **_kwargs: Any) -> bool:
        calls.append(path)
        msg = "provider crashed"
        raise RuntimeError(msg)

    monkeypatch.setattr(add_sync_wizard_mod, "hydrate_cloud_placeholder", _crashing_hydrate)
    wizard._on_retry_onedrive_placeholders_clicked()


# --- Then steps ---


@then("hydrate_cloud_placeholder is called only for the OneDrive placeholder stub")
def then_called_only_for_placeholder(ctx: dict[str, Any]) -> None:
    calls: list[Path] = ctx["hydrated_calls"]
    placeholder_path: Path = ctx["placeholder_path"]
    assert calls == [placeholder_path], (
        f"Expected hydrate_cloud_placeholder only for {[placeholder_path.name]}, "
        f"got {[p.name for p in calls]}"
    )


@then("hydrate_cloud_placeholder is never called for the legacy .doc file")
def then_never_called_for_legacy_doc(ctx: dict[str, Any]) -> None:
    calls: list[Path] = ctx["hydrated_calls"]
    doc_path: Path = ctx["doc_path"]
    assert doc_path not in calls, (
        f"hydrate_cloud_placeholder must never be called for legacy .doc file {doc_path.name}"
    )


@then("the legacy .doc file remains in the skipped placeholders list")
def then_legacy_doc_remains_skipped(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    doc_path: Path = ctx["doc_path"]
    assert doc_path in wizard._skipped_placeholders


@then("hydrate_cloud_placeholder is never called for any file")
def then_never_called_for_any_file(ctx: dict[str, Any]) -> None:
    calls: list[Path] = ctx["hydrated_calls"]
    assert calls == [], (
        f"Expected no hydrate_cloud_placeholder calls for .doc-only folder, "
        f"got {[p.name for p in calls]}"
    )


@then("the retry attempt does not crash or report bogus hydration failures")
def then_no_crash_or_bogus_failure(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard._is_hydrating_placeholders is False
    assert wizard.state.last_error is None
    assert "could not download" not in (wizard.status_message or "").lower()


@then("hydrate_cloud_placeholder is called for the OneDrive placeholder stub")
def then_called_for_placeholder(ctx: dict[str, Any]) -> None:
    calls: list[Path] = ctx["hydrated_calls"]
    placeholder_path: Path = ctx["placeholder_path"]
    assert calls == [placeholder_path]


@then("the skipped placeholders list is cleared")
def then_skipped_list_cleared(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard._skipped_placeholders == []
    assert wizard._onedrive_placeholder_banner.visible is False


@then("the hydrated file is staged as a candidate source")
def then_hydrated_file_staged(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    materialized: Path = ctx["materialized_path"]
    titles = [str(c.get("title", "")) for c in wizard.state.candidate_sources]
    assert materialized.name in titles or any(
        "cloud report" in str(c.get("title", "")).lower()
        or str(materialized) == str(c.get("path_or_url", ""))
        for c in wizard.state.candidate_sources
    )


@then("the OneDrive placeholder stub remains in the skipped placeholders list")
def then_placeholder_remains_skipped(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    placeholder_path: Path = ctx["placeholder_path"]
    assert placeholder_path in wizard._skipped_placeholders


@then("clear download error feedback remains visible to the user")
def then_download_error_feedback_visible(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    combined = f"{wizard.status_message or ''} | {wizard._file_scan_status.value or ''}".lower()
    assert "could not download" in combined or "network unreachable" in combined, (
        f"Expected download error feedback to remain visible after retry, got: {combined!r}"
    )


@then("clear error feedback is recorded on the wizard status control")
def then_error_feedback_recorded(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard.state.last_error is not None
    assert wizard._file_scan_status.value
    summary = wizard.state.last_error.technical_summary or ""
    assert "provider crashed" in f"{wizard._file_scan_status.value} {summary}".lower()


@then("the hydration in-progress flag is reset")
def then_hydration_flag_reset(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    assert wizard._is_hydrating_placeholders is False


@given("a hostile filesystem corpus for cloud placeholder scanning")
def given_hostile_fs_for_placeholders(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["corpus"] = build_hostile_fs_corpus(
        tmp_path / "placeholder_hostile",
        outside_dir=tmp_path / "placeholder_outside",
    )


@when("scan_local_folder scans the hostile filesystem corpus recursively")
def when_scan_local_folder_hostile_fs(ctx: dict[str, Any]) -> None:
    corpus = ctx["corpus"]
    ctx["scan_result"] = scan_local_folder(corpus.root, recursive=True)


@then(
    "valid control documents are returned as candidates and macOS junk is absent "
    "from candidates and skipped reasons"
)
def then_valid_docs_retained_and_macos_junk_absent(ctx: dict[str, Any]) -> None:
    corpus = ctx["corpus"]
    scan = ctx["scan_result"]
    candidate_names = {c["name"] for c in scan.candidates}
    assert "notes.md" in candidate_names
    assert "report.pdf" in candidate_names
    assert "guide.md" in candidate_names
    assert corpus.unicode_file.name in candidate_names
    assert all(not n.startswith("._") for n in candidate_names)
    assert all("__MACOSX" not in Path(c["path"]).parts for c in scan.candidates)
    assert all(
        not s.path.name.startswith("._") and "__MACOSX" not in s.path.parts
        for s in scan.skipped_reasons
    )


@then("cloud placeholder and empty stubs are recorded in skipped reasons")
def then_placeholders_and_empty_recorded(ctx: dict[str, Any]) -> None:
    scan = ctx["scan_result"]
    skipped_by_name = {s.path.name: s.category for s in scan.skipped_reasons}
    assert skipped_by_name.get("cloud_only.onedrive_placeholder") == "cloud_placeholder"
    assert skipped_by_name.get("empty_stub.md") == "empty_file"


def _find_retry_buttons(wizard: AddSyncWizardView) -> list[ft.FilledButton]:
    return [
        ctrl
        for ctrl in wizard._skipped_files_tile.controls
        if isinstance(ctrl, ft.FilledButton) and ctrl.content == "Retry OneDrive downloads"
    ]


@given("the wizard has only an unreadable non-placeholder skipped file")
def given_unreadable_only_skipped_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    wizard = _make_wizard(tmp_path)
    broken_pdf = tmp_path / "broken_scan.pdf"
    broken_pdf.write_bytes(b"%PDF-corrupt")
    wizard._skipped_placeholders = [broken_pdf]
    wizard._skipped_reasons = []
    ctx["wizard"] = wizard
    ctx["broken_pdf"] = broken_pdf


@given("the wizard has only a legacy .doc path in skipped placeholders without skipped reasons")
def given_legacy_doc_fallback_only(ctx: dict[str, Any], tmp_path: Path) -> None:
    wizard = _make_wizard(tmp_path)
    doc_path = build_ole2_doc(tmp_path / "fallback_legacy.doc")
    wizard._skipped_placeholders = [doc_path]
    wizard._skipped_reasons = []
    ctx["wizard"] = wizard
    ctx["doc_path"] = doc_path


@when("the wizard syncs the skipped files banner")
def when_wizard_syncs_skipped_banner(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard._sync_onedrive_placeholder_banner()


@when("hydration is in progress and the wizard syncs the skipped files banner")
def when_hydrating_and_sync_banner(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard._is_hydrating_placeholders = True
    wizard._sync_onedrive_placeholder_banner()


@then(
    parsers.parse('the skipped files banner lists "{filename}" with the legacy Word format reason')
)
def then_banner_lists_legacy_doc_reason(ctx: dict[str, Any], filename: str) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    texts = [
        str(ctrl.value or "")
        for ctrl in wizard._skipped_files_tile.controls
        if isinstance(ctrl, ft.Text)
    ]
    matching = [line for line in texts if filename in line]
    assert matching, f"Expected {filename!r} in skipped banner rows, got {texts!r}"
    assert "Unsupported legacy Word format (.doc). Save as .docx to include it." in matching[0], (
        f"Expected legacy .doc skip reason, got {matching[0]!r}"
    )


@then("the Retry OneDrive downloads button is absent from the skipped files banner")
def then_retry_button_absent(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    buttons = _find_retry_buttons(wizard)
    assert buttons == [], f"Expected Retry OneDrive downloads button to be hidden, got {buttons!r}"


@then("the Retry OneDrive downloads button is visible and enabled in the skipped files banner")
def then_retry_button_visible_and_enabled(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    buttons = _find_retry_buttons(wizard)
    assert len(buttons) == 1
    assert buttons[0].disabled is False


@then("the Retry OneDrive downloads button is visible and disabled in the skipped files banner")
def then_retry_button_visible_and_disabled(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    buttons = _find_retry_buttons(wizard)
    assert len(buttons) == 1
    assert buttons[0].disabled is True
