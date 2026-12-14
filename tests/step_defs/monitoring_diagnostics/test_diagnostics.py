"""BDD step definitions for Epic 3.1 PII-Free Diagnostic Exporter."""

import json
import tempfile
import zipfile
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii

scenarios("../../features/monitoring_diagnostics/diagnostics.feature")


@given(
    parsers.parse(
        'a log file containing sensitive emails "{email}", home path "{path}", and token "{token}"'
    ),
    target_fixture="context",
)
def create_test_log_file(email: str, path: str, token: str) -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    log_file = temp_dir / "errors.log"
    log_content = (
        f"2026-12-09 ERROR Failed login for {email} with auth token {token} at path {path}\n"
    )
    log_file.write_text(log_content, encoding="utf-8")
    return {"temp_dir": temp_dir, "log_file": log_file, "zip_path": None}


@when("I export a diagnostic support bundle")
def export_bundle(context: dict) -> None:
    # Also verify direct sanitize_pii call and GUI helper call
    sample = "User info: admin@test.com"
    assert "[REDACTED_EMAIL]" in sanitize_pii(sample)

    gui_export = export_diagnostics_gui_action(context["temp_dir"])
    assert gui_export.exists()

    exporter = DiagnosticExporter()
    output_zip = context["temp_dir"] / "diagnostics.zip"
    exporter.export_bundle(output_zip_path=output_zip, log_file_path=context["log_file"])
    context["zip_path"] = output_zip


@then("the output zip archive should exist")
def verify_zip_exists(context: dict) -> None:
    zip_path = context["zip_path"]
    assert zip_path is not None
    assert zip_path.exists()
    assert zipfile.is_zipfile(zip_path)


@then("system_info.json inside the archive should contain valid system metadata")
def verify_system_info(context: dict) -> None:
    with zipfile.ZipFile(context["zip_path"], "r") as zf:
        assert "system_info.json" in zf.namelist()
        data = json.loads(zf.read("system_info.json").decode("utf-8"))
        assert "python_version" in data
        assert "platform" in data
        assert "package" in data


@then(
    parsers.parse(
        'errors.log inside the archive should have "{original}" replaced with "{redacted}"'
    )
)
def verify_redacted_text(context: dict, original: str, redacted: str) -> None:
    with zipfile.ZipFile(context["zip_path"], "r") as zf:
        assert "errors.log" in zf.namelist()
        content = zf.read("errors.log").decode("utf-8")
        assert original not in content
        assert redacted in content


@given(
    parsers.parse(
        "raw log text containing quoted credential '{pass_text}', macOS path '{mac_path}', "
        "tagged email '{tagged_email}', and base64 token '{token_text}'"
    ),
    target_fixture="context",
)
def create_raw_log_text(pass_text: str, mac_path: str, tagged_email: str, token_text: str) -> dict:
    raw = f"Log entry: {pass_text}, location: {mac_path}, user: {tagged_email}, auth: {token_text}"
    return {"raw": raw, "sanitized": None}


@when("I sanitize the raw log text")
def sanitize_log_text(context: dict) -> None:
    context["sanitized"] = sanitize_pii(context["raw"])


@given(
    parsers.parse(
        "raw log text containing passphrase '{pass_phrase}', "
        "pin '{pin_num}', and private key '{priv_key}'"
    ),
    target_fixture="context",
)
def create_passphrase_pin_log_text(pass_phrase: str, pin_num: str, priv_key: str) -> dict:
    raw = f"Log entry: {pass_phrase}, code: {pin_num}, key_data: {priv_key}"
    return {"raw": raw, "sanitized": None}


@then(parsers.parse('the sanitized text should not contain "{text}"'))
def verify_text_not_present(context: dict, text: str) -> None:
    assert text not in context["sanitized"]
