"""Step definitions for Iteration 13 utility, preset, metadata, and packaging fault audit."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.presets.library import PresetLibrary
from notebookbridge.utils.cloud_placeholders import (
    hydrate_cloud_placeholder_result,
    is_cloud_only_placeholder,
    scan_local_folder,
    scan_local_paths,
)
from notebookbridge.utils.diagnostics import DiagnosticExporter
from notebookbridge.utils.metadata import _is_windows_style_path, extract_file_metadata
from notebookbridge.utils.packaging import DEFAULT_SPEC_CONTENT, generate_pyinstaller_spec

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch

FEATURE_FILE = "../../features/packaging_ci/iter13_utils_cli_fault_audit.feature"


@scenario(
    FEATURE_FILE,
    "Cloud placeholder helpers handle embedded null-byte paths without raising ValueError",
)
def test_cloud_placeholder_null_byte_paths() -> None:
    """Embedded null-byte paths must not crash cloud placeholder helpers."""


@scenario(
    FEATURE_FILE,
    "DiagnosticExporter handles a log path containing an embedded null byte",
)
def test_diagnostic_exporter_null_byte_log_path() -> None:
    """Embedded null-byte log paths must fall back cleanly in export_bundle."""


@scenario(
    FEATURE_FILE,
    "PresetLibrary imports a JSON preset saved with a UTF-8 BOM",
)
def test_preset_library_imports_utf8_bom_json() -> None:
    """Preset JSON saved with a UTF-8 BOM must import cleanly."""


@scenario(
    FEATURE_FILE,
    "PresetLibrary trims surrounding whitespace from preset names",
)
def test_preset_library_trims_preset_names() -> None:
    """Preset names with surrounding whitespace must be normalized on registration/import."""


@scenario(
    FEATURE_FILE,
    "PresetLibrary rejects non-dict preset configs with ValueError",
)
def test_preset_library_rejects_non_dict_config() -> None:
    """register_preset must reject non-dict config values with ValueError."""


@scenario(
    FEATURE_FILE,
    "PresetLibrary rejects empty or whitespace-only export paths",
)
def test_preset_library_rejects_blank_export_paths() -> None:
    """export_preset_json must reject empty or whitespace-only paths."""


@scenario(
    FEATURE_FILE,
    "Metadata Windows-style path detection rejects non-ASCII drive letters",
)
def test_metadata_rejects_non_ascii_drive_letters() -> None:
    """Only ASCII letters qualify as Windows drive letters."""


@scenario(
    FEATURE_FILE,
    "generate_pyinstaller_spec skips writing when output_path is whitespace-only",
)
def test_generate_spec_skips_whitespace_output_path() -> None:
    """Whitespace-only output_path must not write a literal whitespace file."""


# --- Cloud placeholders ---


@given("a path containing an embedded null byte", target_fixture="ctx")
def given_null_byte_path() -> dict[str, Any]:
    return {"bad_path": Path("bad\x00file.txt")}


@when("cloud placeholder inspection, hydration, and scanning run on it")
def when_run_cloud_placeholder_ops(ctx: dict[str, Any]) -> None:
    bad = ctx["bad_path"]
    ctx["is_placeholder"] = is_cloud_only_placeholder(bad)
    ctx["hydration"] = hydrate_cloud_placeholder_result(bad)
    ctx["scan_paths"] = scan_local_paths([bad])
    ctx["scan_folder"] = scan_local_folder(bad)


@then("inspection returns False, hydration returns unhydrated, and scans skip it")
def then_cloud_placeholder_ops_safe(ctx: dict[str, Any]) -> None:
    assert ctx["is_placeholder"] is False
    assert ctx["hydration"].hydrated is False
    assert ctx["hydration"].status in {"error", "missing"}
    assert ctx["hydration"].error is None
    assert ctx["scan_paths"].candidates == []
    assert ctx["scan_paths"].skipped_placeholders == []
    assert ctx["scan_folder"].candidates == []
    assert ctx["scan_folder"].skipped_placeholders == []


# --- Diagnostics ---


@given(
    "a DiagnosticExporter and a log path containing an embedded null byte",
    target_fixture="ctx",
)
def given_diag_exporter_and_null_log(tmp_path: Path) -> dict[str, Any]:
    return {
        "exporter": DiagnosticExporter(),
        "out_zip": tmp_path / "diag.zip",
        "bad_log": Path("bad\x00error.log"),
    }


@when("export_bundle writes the diagnostic zip archive")
def when_export_bundle_null_log(ctx: dict[str, Any]) -> None:
    ctx["zip_path"] = ctx["exporter"].export_bundle(ctx["out_zip"], log_file_path=ctx["bad_log"])


@then("the archive contains system_info.json and the fallback errors.log message")
def then_diag_archive_has_fallback(ctx: dict[str, Any]) -> None:
    with zipfile.ZipFile(ctx["zip_path"], "r") as zf:
        names = set(zf.namelist())
        assert "system_info.json" in names
        assert "errors.log" in names
        assert zf.read("errors.log").decode("utf-8") == "No error log file recorded.\n"


# --- Presets ---


@given("a preset JSON file encoded with a UTF-8 byte order mark", target_fixture="ctx")
def given_bom_preset_file(tmp_path: Path) -> dict[str, Any]:
    preset_path = tmp_path / "bom_preset.json"
    payload = json.dumps({"name": "bom_sample", "description": "UTF-8 BOM preset"})
    preset_path.write_text(payload, encoding="utf-8-sig")
    return {"lib": PresetLibrary(), "path": preset_path}


@when("PresetLibrary imports the preset file")
def when_import_bom_preset(ctx: dict[str, Any]) -> None:
    ctx["imported"] = ctx["lib"].import_preset_json(ctx["path"])


@then("the preset is parsed, registered, and returned cleanly")
def then_bom_preset_imported(ctx: dict[str, Any]) -> None:
    assert ctx["imported"]["name"] == "bom_sample"
    assert ctx["lib"].get_preset("bom_sample")["description"] == "UTF-8 BOM preset"


@given("a fresh PresetLibrary", target_fixture="ctx")
def given_fresh_preset_library(tmp_path: Path) -> dict[str, Any]:
    return {"lib": PresetLibrary(), "tmp_path": tmp_path}


@when("a preset is registered and imported with surrounding whitespace in its name")
def when_register_and_import_padded_names(ctx: dict[str, Any]) -> None:
    lib: PresetLibrary = ctx["lib"]
    lib.register_preset("  trimmed_reg  ", {"description": "registered"})
    padded_json = ctx["tmp_path"] / "padded.json"
    padded_json.write_text(
        json.dumps({"name": "  trimmed_imp  ", "description": "imported"}),
        encoding="utf-8",
    )
    ctx["imported"] = lib.import_preset_json(padded_json)


@then("the preset is stored and retrievable under the stripped name")
def then_padded_names_stripped(ctx: dict[str, Any]) -> None:
    lib: PresetLibrary = ctx["lib"]
    assert lib.get_preset("trimmed_reg")["name"] == "trimmed_reg"
    assert "  trimmed_reg  " not in lib.list_presets()
    assert ctx["imported"]["name"] == "trimmed_imp"
    assert lib.get_preset("trimmed_imp")["description"] == "imported"


@when("register_preset is called with None, a list, or a string config")
def when_register_non_dict_configs(ctx: dict[str, Any]) -> None:
    lib: PresetLibrary = ctx["lib"]
    errors: list[ValueError] = []
    bad_configs: tuple[Any, ...] = (None, [1, 2], "not_a_dict")
    for bad_cfg in bad_configs:
        with pytest.raises(ValueError, match="Preset config must be a dict") as exc_info:
            lib.register_preset("bad_cfg", bad_cfg)
        errors.append(exc_info.value)
    ctx["errors"] = errors


@then("each call raises ValueError")
def then_each_call_raises_value_error(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == 3


@when("export_preset_json is called with an empty or whitespace-only path")
def when_export_blank_paths(ctx: dict[str, Any], monkeypatch: MonkeyPatch) -> None:
    monkeypatch.chdir(ctx["tmp_path"])
    lib: PresetLibrary = ctx["lib"]
    errors: list[ValueError] = []
    for bad_path in ("", "   "):
        with pytest.raises(ValueError, match="must not be empty") as exc_info:
            lib.export_preset_json("academic_research", bad_path)
        errors.append(exc_info.value)
    ctx["errors"] = errors


@then("each call raises ValueError without creating temp files")
def then_blank_export_no_temp_files(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == 2
    assert list(ctx["tmp_path"].iterdir()) == []


# --- Metadata ---


@given(
    "a non-ASCII letter followed by a colon and backslash path",
    target_fixture="ctx",
)
def given_non_ascii_drive_path() -> dict[str, Any]:
    return {"drive_only": "\u00e9:notes.md", "full_path": "\u00e9:\\notes.md"}


@when("_is_windows_style_path inspects the path and extract_file_metadata runs")
def when_inspect_non_ascii_drive(ctx: dict[str, Any]) -> None:
    ctx["drive_only_flag"] = _is_windows_style_path(ctx["drive_only"])
    ctx["meta"] = extract_file_metadata(ctx["drive_only"])


@then("the drive prefix alone is not treated as a Windows drive letter")
def then_non_ascii_drive_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["drive_only_flag"] is False
    assert ctx["meta"].filename == "\u00e9:notes.md"


# --- Packaging ---


@given("an empty temporary working directory", target_fixture="ctx")
def given_empty_workdir(tmp_path: Path, monkeypatch: MonkeyPatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    return {"workdir": tmp_path}


@when("generate_pyinstaller_spec is called with a whitespace-only output_path")
def when_generate_spec_whitespace(ctx: dict[str, Any]) -> None:
    ctx["content"] = generate_pyinstaller_spec(output_path="   ")


@then("it returns the spec content without creating any file in the directory")
def then_no_whitespace_spec_file(ctx: dict[str, Any]) -> None:
    assert ctx["content"] == DEFAULT_SPEC_CONTENT
    assert list(ctx["workdir"].iterdir()) == []
