"""BDD step definitions for WS-A spotted risks matrix."""

from __future__ import annotations

import base64
import errno
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, parsers, scenario, then, when

if TYPE_CHECKING:
    import pytest

from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.utils.cloud_placeholders import scan_local_folder, scan_local_paths

FEATURE = "../../features/sources_discovery/spotted_risks_mime_html_cloud_matrix.feature"


@scenario(FEATURE, "Short HTML paragraph with inline bold text is preserved")
def test_short_html_bold_preserved() -> None:
    pass


@scenario(FEATURE, "Short plain notice Approved is preserved")
def test_short_notice_approved_preserved() -> None:
    pass


@scenario(FEATURE, "Short plain notice See attached is preserved")
def test_short_notice_see_attached_preserved() -> None:
    pass


@scenario(FEATURE, "Single-sentence HTML notice is preserved")
def test_single_sentence_html_notice_preserved() -> None:
    pass


@scenario(
    FEATURE,
    "Capitalized Content-Disposition Attachment without filename is captured as an attachment",
)
def test_capitalized_disposition_attachment_without_filename() -> None:
    pass


@scenario(FEATURE, "RFC 2047 UTF-8 Base64 encoded subject and filename are decoded")
def test_rfc2047_utf8_base64_decoded() -> None:
    pass


@scenario(
    FEATURE,
    "RFC 2047 unknown charset Q-encoded subject and filename degrade gracefully",
)
def test_rfc2047_unknown_charset_q_encoded() -> None:
    pass


@scenario(FEATURE, "Nested message rfc822 forwarded email preserves outer body")
def test_nested_message_rfc822_preserves_outer_body() -> None:
    pass


@scenario(FEATURE, "MIME email missing Content-Type header defaults cleanly to text plain body")
def test_missing_content_type_defaults_to_text_plain() -> None:
    pass


@scenario(FEATURE, "Base64 email body with invalid padding and whitespace is parsed cleanly")
def test_base64_invalid_padding_and_whitespace() -> None:
    pass


@scenario(
    FEATURE,
    "Breadcrumb regex does not rewrite technical comparison prose into wikilinks",
)
def test_breadcrumb_regex_skips_technical_comparisons() -> None:
    pass


@scenario(FEATURE, "Breadcrumb regex does not rewrite content inside fenced code blocks")
def test_breadcrumb_regex_skips_fenced_code_blocks() -> None:
    pass


@scenario(FEATURE, "Breadcrumb regex does not rewrite content inside inline backticks")
def test_breadcrumb_regex_skips_inline_backticks() -> None:
    pass


@scenario(FEATURE, "Genuine breadcrumb syntax is still converted to wikilinks")
def test_genuine_breadcrumb_still_converted() -> None:
    pass


@scenario(FEATURE, "scan_local_paths skips entries when Path.is_file raises PermissionError")
def test_scan_local_paths_is_file_permission_error() -> None:
    pass


@scenario(FEATURE, "scan_local_paths skips entries when Path.is_file raises ENAMETOOLONG")
def test_scan_local_paths_is_file_enametoolong() -> None:
    pass


@scenario(FEATURE, "scan_local_paths skips entries when Path.is_file raises EINVAL")
def test_scan_local_paths_is_file_einval() -> None:
    pass


@scenario(FEATURE, "scan_local_paths skips entries when Path.stat raises OS errors")
def test_scan_local_paths_stat_os_errors() -> None:
    pass


@scenario(FEATURE, "scan_local_folder skips entries when Path.is_file raises OS errors")
def test_scan_local_folder_is_file_os_errors() -> None:
    pass


@scenario(FEATURE, "scan_local_folder skips entries when Path.stat raises OS errors")
def test_scan_local_folder_stat_os_errors() -> None:
    pass


def _make_scraper() -> GmailAttachmentScraper:
    return GmailAttachmentScraper(
        username="tester@example.com",
        password="secret",  # noqa: S106
        host="imap.gmail.com",
    )


# --- HTML cleaner steps ---


@given(
    parsers.parse('a raw HTML email body "{raw_html}"'),
    target_fixture="ctx",
)
def given_raw_html_body(raw_html: str) -> dict[str, Any]:
    return {"raw_html": raw_html, "output": ""}


@when("clean_html_to_markdown is called on the raw HTML body")
def when_clean_html_to_markdown(ctx: dict[str, Any]) -> None:
    ctx["output"] = clean_html_to_markdown(ctx["raw_html"])


@then(parsers.parse('the cleaned markdown is non-empty and contains "{expected}"'))
def then_cleaned_contains_single(ctx: dict[str, Any], expected: str) -> None:
    out: str = ctx["output"]
    assert out.strip(), f"Expected non-empty markdown for {ctx['raw_html']!r}, got {out!r}"
    assert expected in out, f"Expected {expected!r} in {out!r}"


@then(parsers.parse('the cleaned markdown is non-empty and contains "{first}" and "{second}"'))
def then_cleaned_contains_two(ctx: dict[str, Any], first: str, second: str) -> None:
    out: str = ctx["output"]
    assert out.strip(), f"Expected non-empty markdown for {ctx['raw_html']!r}, got {out!r}"
    assert first in out, f"Expected {first!r} in {out!r}"
    assert second in out, f"Expected {second!r} in {out!r}"


# --- Gmail MIME steps ---


@given(
    "a raw MIME email with capitalized Content-Disposition Attachment and no filename",
    target_fixture="ctx",
)
def given_capitalized_disposition_mime() -> dict[str, Any]:
    raw_mime = (
        "From: alice@example.com\r\n"
        "Subject: Report attached\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="BOUND"\r\n'
        "\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Please review the attachment.\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "Content-Disposition: Attachment\r\n"
        "\r\n"
        "Quarterly payload body.\r\n"
        "--BOUND--\r\n"
    )
    return {"raw_mime": raw_mime, "docs": []}


@given(
    "a raw MIME email with RFC 2047 UTF-8 Base64 encoded subject and filename",
    target_fixture="ctx",
)
def given_rfc2047_utf8_b64_mime() -> dict[str, Any]:
    expected_subject = "Résumé Q4 Plan"
    expected_filename = "notes-café.txt"
    enc_subject = (
        f"=?utf-8?B?{base64.b64encode(expected_subject.encode('utf-8')).decode('ascii')}?="
    )
    enc_filename = (
        f"=?utf-8?B?{base64.b64encode(expected_filename.encode('utf-8')).decode('ascii')}?="
    )
    raw_mime = (
        "From: alice@example.com\r\n"
        f"Subject: {enc_subject}\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="BOUND"\r\n'
        "\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "See attached notes.\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        f'Content-Disposition: attachment; filename="{enc_filename}"\r\n'
        "\r\n"
        "Hello café!\r\n"
        "--BOUND--\r\n"
    )
    return {
        "raw_mime": raw_mime,
        "docs": [],
        "expected_subject": expected_subject,
        "expected_filename": expected_filename,
    }


@given(
    "a raw MIME email with RFC 2047 x-unknown Q-encoded subject and filename",
    target_fixture="ctx",
)
def given_rfc2047_unknown_q_mime() -> dict[str, Any]:
    raw_mime = (
        "From: alice@example.com\r\n"
        "Subject: =?x-unknown?Q?Unknown_Charset_Subject?=\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="BOUND"\r\n'
        "\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Fallback decoding test.\r\n"
        "--BOUND\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        'Content-Disposition: attachment; filename="=?x-unknown?Q?fallback_name.txt?="\r\n'
        "\r\n"
        "File body.\r\n"
        "--BOUND--\r\n"
    )
    return {"raw_mime": raw_mime, "docs": []}


@given(
    "a raw MIME email containing a nested message/rfc822 forwarded email",
    target_fixture="ctx",
)
def given_nested_rfc822_mime() -> dict[str, Any]:
    raw_mime = (
        "From: outer@example.com\r\n"
        "Subject: Fwd: Inner update\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="OUTER"\r\n'
        "\r\n"
        "--OUTER\r\n"
        "Content-Type: message/rfc822\r\n"
        "\r\n"
        "From: inner@example.com\r\n"
        "Subject: Inner update\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Inner forwarded body text.\r\n"
        "--OUTER\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Outer cover note text.\r\n"
        "--OUTER--\r\n"
    )
    return {"raw_mime": raw_mime, "docs": []}


@given(
    "a raw MIME email with no Content-Type header",
    target_fixture="ctx",
)
def given_missing_content_type_mime() -> dict[str, Any]:
    raw_mime = (
        "From: sender@example.com\r\n"
        "Subject: Plain notice\r\n"
        "\r\n"
        "Body without any Content-Type header.\r\n"
    )
    return {"raw_mime": raw_mime, "docs": []}


@given(
    "a raw MIME email whose base64 text body has invalid padding and whitespace",
    target_fixture="ctx",
)
def given_invalid_padding_b64_mime() -> dict[str, Any]:
    # Valid base64 for "Hello world" is "SGVsbG8gd29ybGQ=", strip padding and add whitespace
    raw_mime = (
        "From: sender@example.com\r\n"
        "Subject: Broken base64\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "Content-Transfer-Encoding: base64\r\n"
        "\r\n"
        "  SGVsbG8g  \r\n"
        "  d29ybGQ   \r\n"
        "!!!not-b64\r\n"
    )
    return {"raw_mime": raw_mime, "docs": []}


@when("GmailAttachmentScraper parses the raw email")
def when_gmail_parses_raw_email(ctx: dict[str, Any]) -> None:
    scraper = _make_scraper()
    ctx["docs"] = scraper.parse_raw_email(ctx["raw_mime"], message_id="m1")


@then('one attachment document is returned with is_attachment true and default name "attachment"')
def then_capitalized_attachment_captured(ctx: dict[str, Any]) -> None:
    att_docs = [doc for doc in ctx["docs"] if doc.metadata.is_attachment]
    assert len(att_docs) == 1, f"Expected 1 attachment doc, got {len(att_docs)}: {ctx['docs']}"
    assert att_docs[0].metadata.filename == "attachment"
    assert att_docs[0].title == "attachment"


@then("the parsed body subject and attachment filename are decoded UTF-8 text")
def then_rfc2047_utf8_decoded(ctx: dict[str, Any]) -> None:
    body_docs = [doc for doc in ctx["docs"] if not doc.metadata.is_attachment]
    att_docs = [doc for doc in ctx["docs"] if doc.metadata.is_attachment]
    assert len(body_docs) == 1
    assert len(att_docs) == 1
    assert body_docs[0].metadata.subject == ctx["expected_subject"]
    assert att_docs[0].metadata.filename == ctx["expected_filename"]


@then("parsing succeeds with a non-empty subject and attachment filename")
def then_rfc2047_unknown_charset_ok(ctx: dict[str, Any]) -> None:
    body_docs = [doc for doc in ctx["docs"] if not doc.metadata.is_attachment]
    att_docs = [doc for doc in ctx["docs"] if doc.metadata.is_attachment]
    assert len(body_docs) == 1
    assert len(att_docs) == 1
    assert body_docs[0].metadata.subject.strip() != ""
    assert att_docs[0].metadata.filename.strip() != ""


@then("the outer body document contains the outer message text and not only the forwarded text")
def then_nested_rfc822_preserves_outer(ctx: dict[str, Any]) -> None:
    body_docs = [doc for doc in ctx["docs"] if not doc.metadata.is_attachment]
    assert len(body_docs) == 1
    assert "Outer cover note text." in body_docs[0].content, (
        f"Outer body was lost/overwritten by nested message/rfc822: {body_docs[0].content!r}"
    )


@then("the body document contains the plain text email content")
def then_missing_content_type_body_ok(ctx: dict[str, Any]) -> None:
    body_docs = [doc for doc in ctx["docs"] if not doc.metadata.is_attachment]
    assert len(body_docs) == 1
    assert "Body without any Content-Type header." in body_docs[0].content


@then("parsing succeeds and returns a body document without raising")
def then_invalid_b64_returns_body(ctx: dict[str, Any]) -> None:
    body_docs = [doc for doc in ctx["docs"] if not doc.metadata.is_attachment]
    assert len(body_docs) == 1
    assert body_docs[0].content != ""


# --- Obsidian wikilink steps ---


@given(
    "an ObsidianExporter converting technical comparison prose",
    target_fixture="ctx",
)
def given_obsidian_technical_prose() -> dict[str, Any]:
    sample = "Check if latency > 100ms, verify a > b and c > d, and alert when score > 0.8."
    return {"exporter": ObsidianExporter(), "sample": sample, "output": ""}


@given(
    "an ObsidianExporter converting markdown with a fenced code block "
    "containing greater-than syntax",
    target_fixture="ctx",
)
def given_obsidian_fenced_code() -> dict[str, Any]:
    sample = "Intro text.\n\n```python\nif latency > 100:\n    print(a > b)\n```\n\nDone."
    return {"exporter": ObsidianExporter(), "sample": sample, "output": ""}


@given(
    "an ObsidianExporter converting markdown with inline backticks containing greater-than syntax",
    target_fixture="ctx",
)
def given_obsidian_inline_backticks() -> dict[str, Any]:
    sample = "Use `a > b` and `score > 0.8` as thresholds."
    return {"exporter": ObsidianExporter(), "sample": sample, "output": ""}


@given(
    parsers.parse('an ObsidianExporter converting genuine breadcrumb prose "{sample}"'),
    target_fixture="ctx",
)
def given_obsidian_genuine_breadcrumb(sample: str) -> dict[str, Any]:
    return {"exporter": ObsidianExporter(), "sample": sample, "output": ""}


@when("convert_wikilinks is called on the technical comparison prose")
@when("convert_wikilinks is called on the fenced code block markdown")
@when("convert_wikilinks is called on the inline backtick markdown")
@when("convert_wikilinks is called on the genuine breadcrumb prose")
def when_convert_wikilinks(ctx: dict[str, Any]) -> None:
    exporter: ObsidianExporter = ctx["exporter"]
    ctx["output"] = exporter.convert_wikilinks(ctx["sample"])


@then(
    'none of "if latency > 100ms", "a > b and c > d", or "score > 0.8" are rewritten with wikilinks'
)
def then_technical_prose_not_rewritten(ctx: dict[str, Any]) -> None:
    out: str = ctx["output"]
    assert "if latency > 100ms" in out, f"Technical prose rewritten: {out!r}"
    assert "a > b and c > d" in out, f"Technical prose rewritten: {out!r}"
    assert "score > 0.8" in out, f"Technical prose rewritten: {out!r}"
    assert "[[" not in out, f"Unexpected wikilinks in technical prose: {out!r}"


@then("the content inside the fenced code block is preserved verbatim")
def then_fenced_code_verbatim(ctx: dict[str, Any]) -> None:
    out: str = ctx["output"]
    expected_block = "```python\nif latency > 100:\n    print(a > b)\n```"
    assert expected_block in out, f"Fenced code block rewritten: {out!r}"


@then("the content inside inline backticks is preserved verbatim")
def then_inline_backticks_verbatim(ctx: dict[str, Any]) -> None:
    out: str = ctx["output"]
    assert "`a > b`" in out, f"Inline backticks rewritten: {out!r}"
    assert "`score > 0.8`" in out, f"Inline backticks rewritten: {out!r}"


@then(parsers.parse('the output contains "{expected}"'))
def then_output_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["output"], f"Expected {expected!r} in {ctx['output']!r}"


# --- Cloud placeholder OS error steps ---


def _os_error_for(name: str) -> OSError:
    if name == "PermissionError":
        return PermissionError(errno.EACCES, "Permission denied")
    if name == "ENAMETOOLONG":
        return OSError(errno.ENAMETOOLONG, "File name too long")
    if name == "EINVAL":
        return OSError(errno.EINVAL, "Invalid argument")
    msg = f"Unknown error name: {name}"
    raise ValueError(msg)


@given(
    parsers.parse(
        "a temporary folder with a regular file and a probe file whose is_file raises {err_name}"
    ),
    target_fixture="ctx",
)
def given_paths_is_file_error(tmp_path: Path, err_name: str) -> dict[str, Any]:
    healthy = tmp_path / "healthy.txt"
    healthy.write_text("ok", encoding="utf-8")
    probe = tmp_path / "probe.txt"
    probe.write_text("probe", encoding="utf-8")
    return {
        "folder": tmp_path,
        "healthy": healthy,
        "probe": probe,
        "errors": [err_name],
        "results": [],
    }


@given(
    "a temporary folder with a regular file and a probe file whose stat raises "
    "PermissionError, ENAMETOOLONG, or EINVAL",
    target_fixture="ctx",
)
def given_paths_stat_errors(tmp_path: Path) -> dict[str, Any]:
    healthy = tmp_path / "healthy.txt"
    healthy.write_text("ok", encoding="utf-8")
    probe = tmp_path / "probe.txt"
    probe.write_text("probe", encoding="utf-8")
    return {
        "folder": tmp_path,
        "healthy": healthy,
        "probe": probe,
        "errors": ["PermissionError", "ENAMETOOLONG", "EINVAL"],
        "results": [],
    }


@given(
    "a temporary folder with a healthy file and a probe file whose is_file raises "
    "PermissionError, ENAMETOOLONG, or EINVAL",
    target_fixture="ctx",
)
def given_folder_is_file_errors(tmp_path: Path) -> dict[str, Any]:
    healthy = tmp_path / "healthy.txt"
    healthy.write_text("ok", encoding="utf-8")
    probe = tmp_path / "probe.txt"
    probe.write_text("probe", encoding="utf-8")
    return {
        "folder": tmp_path,
        "healthy": healthy,
        "probe": probe,
        "errors": ["PermissionError", "ENAMETOOLONG", "EINVAL"],
        "results": [],
    }


@given(
    "a temporary folder with a healthy file and a probe file whose stat raises "
    "PermissionError, ENAMETOOLONG, or EINVAL",
    target_fixture="ctx",
)
def given_folder_stat_errors(tmp_path: Path) -> dict[str, Any]:
    healthy = tmp_path / "healthy.txt"
    healthy.write_text("ok", encoding="utf-8")
    probe = tmp_path / "probe.txt"
    probe.write_text("probe", encoding="utf-8")
    return {
        "folder": tmp_path,
        "healthy": healthy,
        "probe": probe,
        "errors": ["PermissionError", "ENAMETOOLONG", "EINVAL"],
        "results": [],
    }


@when("scan_local_paths scans the paths")
def when_scan_local_paths_single(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    probe: Path = ctx["probe"]
    err = _os_error_for(ctx["errors"][0])
    real_is_file = Path.is_file

    def patched_is_file(self: Path, *args: Any, **kwargs: Any) -> bool:
        if self == probe:
            raise err
        return real_is_file(self, *args, **kwargs)

    monkeypatch.setattr(Path, "is_file", patched_is_file)
    ctx["results"].append(scan_local_paths([ctx["healthy"], probe]))


@when("scan_local_paths scans the paths across all stat errors")
def when_scan_local_paths_stat_errors(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    probe: Path = ctx["probe"]
    real_stat = Path.stat

    for err_name in ctx["errors"]:
        err = _os_error_for(err_name)

        def patched_stat(
            self: Path,
            *args: Any,
            _err: OSError = err,
            **kwargs: Any,
        ) -> Any:
            if self == probe:
                raise _err
            return real_stat(self, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", patched_stat)
        ctx["results"].append(scan_local_paths([ctx["healthy"], probe]))


@when("scan_local_folder scans the folder across all is_file errors")
def when_scan_local_folder_is_file_errors(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    probe: Path = ctx["probe"]
    real_is_file = Path.is_file

    for err_name in ctx["errors"]:
        err = _os_error_for(err_name)

        def patched_is_file(
            self: Path,
            *args: Any,
            _err: OSError = err,
            **kwargs: Any,
        ) -> bool:
            if self == probe:
                raise _err
            return real_is_file(self, *args, **kwargs)

        monkeypatch.setattr(Path, "is_file", patched_is_file)
        ctx["results"].append(scan_local_folder(ctx["folder"]))


@when("scan_local_folder scans the folder across all stat errors")
def when_scan_local_folder_stat_errors(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    probe: Path = ctx["probe"]
    real_stat = Path.stat

    for err_name in ctx["errors"]:
        err = _os_error_for(err_name)

        def patched_stat(
            self: Path,
            *args: Any,
            _err: OSError = err,
            **kwargs: Any,
        ) -> Any:
            if self == probe:
                raise _err
            return real_stat(self, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", patched_stat)
        ctx["results"].append(scan_local_folder(ctx["folder"]))


@then("no exception is raised and only the healthy file is returned as a candidate")
def then_only_healthy_candidate(ctx: dict[str, Any]) -> None:
    healthy_str = str(ctx["healthy"])
    assert ctx["results"]
    for res in ctx["results"]:
        names = [c["path"] for c in res.candidates]
        assert names == [healthy_str], f"Expected [{healthy_str!r}], got {names!r}"
