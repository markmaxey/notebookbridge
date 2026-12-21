"""BDD step definitions for Cap 40.1 legacy .doc routing, parser guards, and OneDrive hydration."""

from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import docx
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.domain.exceptions import (
    DocumentCorruptedError,
    LegacyDocumentFormatError,
    UnsupportedFormatError,
)
from notebookbridge.extractors import parsers as parsers_mod
from notebookbridge.extractors.parsers import (
    DocxParser,
    _format_markdown_table,
    _read_source_content,
)
from notebookbridge.utils.cloud_placeholders import (
    FILE_ATTRIBUTE_OFFLINE,
    HydrationResult,
    hydrate_cloud_placeholder,
    hydrate_cloud_placeholder_result,
)

if TYPE_CHECKING:
    import pytest

FEATURE_PATH = "../../features/sources_discovery/cap40_doc_and_onedrive_hydration.feature"
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _make_valid_docx_bytes(text: str = "Valid Word content") -> bytes:
    doc = docx.Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@scenario(
    FEATURE_PATH,
    "Route legacy OLE2 .doc files away from python-docx by magic bytes",
)
def test_route_legacy_ole2_doc_by_magic_bytes() -> None:
    """Scenario 1: Route OLE2 .doc files (even renamed to .docx) away from python-docx."""


@scenario(
    FEATURE_PATH,
    "Distinguish empty and truncated .docx streams from legacy .doc files",
)
def test_distinguish_empty_and_truncated_docx_streams() -> None:
    """Scenario 2: Empty and truncated .docx streams are distinct from legacy .doc."""


@scenario(
    FEATURE_PATH,
    "Hydrate OneDrive cloud-only placeholders off the UI thread with bounded cancellation",
)
def test_hydrate_onedrive_placeholders_bounded_cancellation() -> None:
    """Scenario 3: Backend OneDrive hydration contract (GUI assertions verified in Task 14)."""


@scenario(
    FEATURE_PATH,
    "Reject non-existent string paths instead of echoing them as text payload (TD-007)",
)
def test_read_source_content_rejects_missing_path() -> None:
    """TD-007: Non-existent path strings raise FileNotFoundError."""


@scenario(
    FEATURE_PATH,
    "Escape literal pipe characters inside Markdown table cells (TD-008)",
)
def test_format_markdown_table_escapes_pipes() -> None:
    """TD-008: Literal pipes in table cells are escaped as backslash-pipe."""


# --- Scenario 1 ---


@given(
    "a file containing OLE2 Compound File Binary magic bytes D0 CF 11 E0 A1 B1 1A E1",
    target_fixture="ole2_ctx",
)
def given_ole2_doc_file(tmp_path: Path) -> dict[str, Any]:
    doc_path = tmp_path / "legacy_report.doc"
    doc_path.write_bytes(OLE2_MAGIC + b"\x00" * 64)
    valid_docx = tmp_path / "valid_report.docx"
    valid_docx.write_bytes(_make_valid_docx_bytes("Hello from valid DOCX"))
    return {
        "doc_path": doc_path,
        "renamed_docx_path": None,
        "valid_docx_path": valid_docx,
        "docx_calls": 0,
        "doc_error": None,
        "renamed_error": None,
        "valid_doc": None,
    }


@given("a sibling file containing OLE2 magic bytes renamed with a .docx extension")
def given_ole2_renamed_docx(ole2_ctx: dict[str, Any], tmp_path: Path) -> None:
    renamed_path = tmp_path / "disguised_legacy.docx"
    renamed_path.write_bytes(OLE2_MAGIC + b"\x00" * 64)
    ole2_ctx["renamed_docx_path"] = renamed_path


@when("DocxParser parses each stream after inspecting and rewinding the header bytes")
def when_docx_parser_parses_ole2_and_valid(
    ole2_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_document = parsers_mod.docx.Document

    def spying_document(stream: Any, *args: Any, **kwargs: Any) -> Any:
        ole2_ctx["docx_calls"] += 1
        assert stream.tell() == 0, "Stream must be rewound to offset 0 before python-docx"
        return real_document(stream, *args, **kwargs)

    monkeypatch.setattr(parsers_mod.docx, "Document", spying_document)
    parser = DocxParser()

    try:
        parser.parse(ole2_ctx["doc_path"])
    except Exception as exc:  # noqa: BLE001
        ole2_ctx["doc_error"] = exc

    try:
        parser.parse(ole2_ctx["renamed_docx_path"])
    except Exception as exc:  # noqa: BLE001
        ole2_ctx["renamed_error"] = exc

    ole2_ctx["valid_doc"] = parser.parse(ole2_ctx["valid_docx_path"])


@then("python-docx is never invoked for either OLE2 file")
def then_python_docx_not_called_for_ole2(ole2_ctx: dict[str, Any]) -> None:
    # Only the single valid sibling .docx should have reached python-docx.
    assert ole2_ctx["docx_calls"] == 1


@then("LegacyDocumentFormatError is raised with plain-English save-as-.docx guidance")
def then_legacy_format_error_raised(ole2_ctx: dict[str, Any]) -> None:
    for key in ("doc_error", "renamed_error"):
        err = ole2_ctx[key]
        assert isinstance(err, LegacyDocumentFormatError)
        assert isinstance(err, UnsupportedFormatError)
        msg = str(err).lower()
        assert ".docx" in msg
        assert "save" in msg or "convert" in msg


@then("valid sibling .docx ZIP files containing 50 4B 03 04 still parse normally")
def then_valid_docx_parses(ole2_ctx: dict[str, Any]) -> None:
    doc = ole2_ctx["valid_doc"]
    assert doc is not None
    assert "Hello from valid DOCX" in doc.content


# --- Scenario 2 ---


@given(
    "a 0-byte hydrating .docx stream and a truncated invalid ZIP .docx stream",
    target_fixture="stream_ctx",
)
def given_empty_and_truncated_streams() -> dict[str, Any]:
    valid_bytes = _make_valid_docx_bytes("Partial content")
    return {
        "empty_bytes": b"",
        "truncated_bytes": valid_bytes[:24],
        "invalid_header_bytes": b"not a zip stream at all",
        "empty_error": None,
        "truncated_error": None,
        "invalid_header_error": None,
    }


@when("DocxParser parses each stream")
def when_docx_parser_parses_edge_streams(stream_ctx: dict[str, Any]) -> None:
    parser = DocxParser()
    for src_key, err_key in (
        ("empty_bytes", "empty_error"),
        ("truncated_bytes", "truncated_error"),
        ("invalid_header_bytes", "invalid_header_error"),
    ):
        try:
            parser.parse(stream_ctx[src_key])
        except Exception as exc:  # noqa: BLE001
            stream_ctx[err_key] = exc


@then("the 0-byte stream is reported as retryable incomplete rather than legacy .doc")
def then_empty_stream_is_retryable_incomplete(stream_ctx: dict[str, Any]) -> None:
    err = stream_ctx["empty_error"]
    assert isinstance(err, DocumentCorruptedError)
    assert not isinstance(err, LegacyDocumentFormatError)
    msg = str(err).lower()
    assert "retryable" in msg
    assert "empty" in msg or "incomplete" in msg or "downloading" in msg


@then("the truncated ZIP stream raises DocumentCorruptedError with plain-English damage copy")
def then_truncated_zip_raises_plain_english(stream_ctx: dict[str, Any]) -> None:
    for key in ("truncated_error", "invalid_header_error"):
        err = stream_ctx[key]
        assert isinstance(err, DocumentCorruptedError)
        assert not isinstance(err, LegacyDocumentFormatError)
        msg = str(err).lower()
        assert "damaged" in msg or "incomplete" in msg or "corrupt" in msg


# --- Scenario 3 (backend contract; GUI ExpansionTile/coordinator assertions in Task 14) ---


@given(
    "a local folder containing OneDrive cloud-only placeholders and a valid PDF",
    target_fixture="hydration_ctx",
)
def given_cloud_folder(tmp_path: Path) -> dict[str, Any]:
    folder = tmp_path / "onedrive_folder"
    folder.mkdir()
    valid_pdf = folder / "notes.pdf"
    valid_pdf.write_bytes(b"%PDF-1.4\n%valid")
    placeholder_attr = folder / "cloud_report.docx"
    placeholder_attr.write_bytes(b"placeholder")
    error_file = folder / "permission_denied.docx"
    error_file.write_bytes(b"placeholder")
    return {
        "folder": folder,
        "valid_pdf": valid_pdf,
        "placeholder_attr": placeholder_attr,
        "error_file": error_file,
        "messages": [],
        "timeout_result": None,
        "cancelled_result": None,
        "deadline_result": None,
        "error_result": None,
        "raised_os_error": None,
        "bool_compat_result": None,
    }


@given("an offline placeholder that does not hydrate within the per-file timeout")
def given_offline_placeholder(hydration_ctx: dict[str, Any]) -> None:
    hydration_ctx["offline_path"] = hydration_ctx["placeholder_attr"]


@when("the user runs Scan Files in Add & Sync Sources")
def when_backend_hydration_executes(
    hydration_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offline_path: Path = hydration_ctx["offline_path"]
    error_file: Path = hydration_ctx["error_file"]
    real_stat = Path.stat

    def fake_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        result = real_stat(self, *args, **kwargs)
        p_str = str(self)
        if p_str in {str(offline_path), str(error_file)}:
            # Simulate Windows FILE_ATTRIBUTE_OFFLINE on POSIX tests.
            class _FakeStat:
                st_file_attributes = FILE_ATTRIBUTE_OFFLINE
                st_flags = 0
                st_size = result.st_size
                st_mode = result.st_mode

            return _FakeStat()
        return result

    monkeypatch.setattr(Path, "stat", fake_stat)

    def slow_read(_path: Path) -> bytes:
        time.sleep(0.3)
        return b"x"

    def failing_read(_path: Path) -> bytes:
        msg = "OneDrive access denied"
        raise PermissionError(msg)

    messages: list[str] = hydration_ctx["messages"]

    monkeypatch.setattr(
        "notebookbridge.utils.cloud_placeholders._read_first_byte",
        slow_read,
    )
    hydration_ctx["timeout_result"] = hydrate_cloud_placeholder_result(
        offline_path,
        timeout_s=0.05,
        progress_callback=messages.append,
    )
    hydration_ctx["bool_compat_result"] = hydrate_cloud_placeholder(
        offline_path,
        timeout_seconds=0.05,
    )

    cancel_event = threading.Event()
    cancel_event.set()
    hydration_ctx["cancelled_result"] = hydrate_cloud_placeholder_result(
        offline_path,
        timeout_s=1.0,
        cancel_event=cancel_event,
        progress_callback=messages.append,
    )

    hydration_ctx["deadline_result"] = hydrate_cloud_placeholder_result(
        offline_path,
        timeout_s=1.0,
        batch_deadline=time.monotonic() - 0.1,
        progress_callback=messages.append,
    )

    monkeypatch.setattr(
        "notebookbridge.utils.cloud_placeholders._read_first_byte",
        failing_read,
    )
    hydration_ctx["error_result"] = hydrate_cloud_placeholder_result(
        error_file,
        timeout_s=0.5,
        progress_callback=messages.append,
    )
    try:
        hydrate_cloud_placeholder_result(
            error_file,
            timeout_s=0.5,
            raise_on_error=True,
        )
    except OSError as exc:
        hydration_ctx["raised_os_error"] = exc


@then("hydration executes via coordinator.run_background_task off the UI thread")
def then_hydration_returns_structured_result(hydration_ctx: dict[str, Any]) -> None:
    # Full coordinator.run_background_task GUI wiring is verified in Task 14.
    assert isinstance(hydration_ctx["timeout_result"], HydrationResult)
    assert hydration_ctx["bool_compat_result"] is False


@then('inline status shows "Waiting for OneDrive to finish downloading <filename>..."')
def then_inline_progress_reported(hydration_ctx: dict[str, Any]) -> None:
    expected = f"Waiting for OneDrive to finish downloading {hydration_ctx['offline_path'].name}..."
    assert expected in hydration_ctx["messages"]


@then("cooperative cancellation and a batch deadline prevent hung ThreadPoolExecutor threads")
def then_cancellation_and_deadline_enforced(hydration_ctx: dict[str, Any]) -> None:
    cancelled: HydrationResult = hydration_ctx["cancelled_result"]
    deadline: HydrationResult = hydration_ctx["deadline_result"]
    assert cancelled.hydrated is False
    assert cancelled.status == "cancelled"
    assert deadline.hydrated is False
    assert deadline.status == "deadline_exceeded"


@then(
    "timed-out placeholders appear under the collapsed Skipped files ExpansionTile "
    "with a Retry button"
)
def then_timed_out_placeholder_status(hydration_ctx: dict[str, Any]) -> None:
    # Full Skipped files ExpansionTile rendering is verified in Task 14.
    timeout_res: HydrationResult = hydration_ctx["timeout_result"]
    assert timeout_res.hydrated is False
    assert timeout_res.status == "timeout"


@then("retrying failed downloads never swallows OSError silently")
def then_os_error_not_swallowed(hydration_ctx: dict[str, Any]) -> None:
    err_res: HydrationResult = hydration_ctx["error_result"]
    assert err_res.hydrated is False
    assert err_res.status == "error"
    assert isinstance(err_res.error, PermissionError)
    assert "OneDrive access denied" in err_res.message
    assert isinstance(hydration_ctx["raised_os_error"], PermissionError)


# --- Scenario 4 (TD-007) ---


@given(
    parsers.parse('a non-existent file path string "{missing_path}"'),
    target_fixture="td007_ctx",
)
def given_missing_path_string(missing_path: str) -> dict[str, Any]:
    return {
        "missing_path": missing_path,
        "inline_text": "",
        "missing_error": None,
        "inline_result": None,
    }


@given(parsers.parse('an inline text string without newlines "{inline_text}"'))
def given_inline_text_string(td007_ctx: dict[str, Any], inline_text: str) -> None:
    td007_ctx["inline_text"] = inline_text


@when("_read_source_content reads each input")
def when_read_source_content_runs(td007_ctx: dict[str, Any]) -> None:
    try:
        _read_source_content(td007_ctx["missing_path"])
    except Exception as exc:  # noqa: BLE001
        td007_ctx["missing_error"] = exc

    td007_ctx["inline_result"] = _read_source_content(td007_ctx["inline_text"])


@then("the missing file path raises FileNotFoundError")
def then_missing_path_raises(td007_ctx: dict[str, Any]) -> None:
    assert isinstance(td007_ctx["missing_error"], FileNotFoundError)


@then("the inline text string is returned unchanged as payload")
def then_inline_text_returned(td007_ctx: dict[str, Any]) -> None:
    assert td007_ctx["inline_result"] == (td007_ctx["inline_text"], None)


# --- Scenario 5 (TD-008) ---


@given(
    "table rows containing literal pipe characters inside cell values",
    target_fixture="td008_ctx",
)
def given_table_rows_with_pipes() -> dict[str, Any]:
    return {
        "rows": [
            ["Expression", "Meaning"],
            ["a | b", "logical OR | pipe"],
        ],
        "markdown": "",
    }


@when("_format_markdown_table formats the rows")
def when_format_markdown_table_runs(td008_ctx: dict[str, Any]) -> None:
    td008_ctx["markdown"] = _format_markdown_table(td008_ctx["rows"])


@then("every literal pipe inside cell text is escaped as backslash-pipe")
def then_pipes_escaped(td008_ctx: dict[str, Any]) -> None:
    md = td008_ctx["markdown"]
    assert r"a \| b" in md
    assert r"logical OR \| pipe" in md


@then("table column delimiter pipes remain intact")
def then_delimiter_pipes_intact(td008_ctx: dict[str, Any]) -> None:
    lines = td008_ctx["markdown"].splitlines()
    assert lines[0] == "| Expression | Meaning |"
    assert lines[1] == "| --- | --- |"
    assert lines[2] == r"| a \| b | logical OR \| pipe |"
