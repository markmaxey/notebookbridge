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


@given(
    "an error context containing exception type, PII message, traceback, active view, "
    "and recent logs",
    target_fixture="context",
)
def create_error_context() -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    return {
        "temp_dir": temp_dir,
        "zip_path": None,
        "error_context": {
            "exception_type": "RuntimeError",
            "error_message": "Upload failed for alice@example.com with Bearer tok123",
            "traceback": (
                "Traceback (most recent call last):\n"
                '  File "/home/alice/app.py", line 42, in run\n'
                "RuntimeError: boom"
            ),
            "active_view": "Add & Sync Sources",
            "recent_logs": "[12:00:01] Starting batch\n[12:00:02] Failed for alice@example.com",
        },
    }


@when("I export a diagnostic support bundle with that error context")
def export_bundle_with_error_context(context: dict) -> None:
    output_zip = context["temp_dir"] / "diagnostics-err.zip"
    DiagnosticExporter().export_bundle(
        output_zip_path=output_zip,
        error_context=context["error_context"],
    )
    context["zip_path"] = output_zip


@then("errors.log should contain the scrubbed exception details without the empty fallback text")
def verify_errors_log_has_exception_details(context: dict) -> None:
    with zipfile.ZipFile(context["zip_path"], "r") as zf:
        assert "errors.log" in zf.namelist()
        content = zf.read("errors.log").decode("utf-8")
        assert "No error log file recorded." not in content
        assert "RuntimeError" in content
        assert "Upload failed for" in content
        assert "Add & Sync Sources" in content
        assert "Starting batch" in content
        assert "alice@example.com" not in content
        assert "[REDACTED_EMAIL]" in content
        assert "tok123" not in content
        assert "[REDACTED_TOKEN]" in content
        assert "/home/alice/app.py" not in content
        assert "[REDACTED_PATH]" in content


@then("error_context.json inside the archive should contain scrubbed structured error fields")
def verify_error_context_json(context: dict) -> None:
    with zipfile.ZipFile(context["zip_path"], "r") as zf:
        assert "error_context.json" in zf.namelist()
        raw = zf.read("error_context.json").decode("utf-8")
        assert "alice@example.com" not in raw
        assert "tok123" not in raw
        assert "/home/alice/app.py" not in raw
        data = json.loads(raw)
        assert data["exception_type"] == "RuntimeError"
        assert data["active_view"] == "Add & Sync Sources"
        assert "[REDACTED_EMAIL]" in data["error_message"]
