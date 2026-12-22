"""BDD tests for expanded secret-redaction corpus and exporter/reporter coverage."""

from __future__ import annotations

import subprocess
import urllib.parse
import zipfile
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/monitoring_diagnostics/extended_secret_redaction_corpus.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "Sanitizer redacts GitHub fine-grained personal access tokens")
def test_sanitizer_redacts_github_fine_grained_pat() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts GitLab personal access tokens")
def test_sanitizer_redacts_gitlab_pat() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts Slack bot and user tokens")
def test_sanitizer_redacts_slack_tokens() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts AWS access key IDs")
def test_sanitizer_redacts_aws_access_key_id() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts Hugging Face tokens")
def test_sanitizer_redacts_huggingface_token() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts npm access tokens")
def test_sanitizer_redacts_npm_token() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts Anthropic API keys")
def test_sanitizer_redacts_anthropic_api_key() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Sanitizer redacts credentialed URLs with percent-encoded special characters",
)
def test_sanitizer_redacts_percent_encoded_credentialed_url() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts token query-string parameter")
def test_sanitizer_redacts_token_query_param() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts api_key query-string parameter")
def test_sanitizer_redacts_api_key_query_param() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts access_token query-string parameter")
def test_sanitizer_redacts_access_token_query_param() -> None:
    pass


@scenario(FEATURE_FILE, "Sanitizer redacts chained secret query-string parameter")
def test_sanitizer_redacts_chained_secret_query_param() -> None:
    pass


@scenario(FEATURE_FILE, "DiagnosticExporter scrubs secrets inside exported log content")
def test_diagnostic_exporter_scrubs_log_content() -> None:
    pass


@scenario(FEATURE_FILE, "DiagnosticExporter scrubs secrets inside exported system metadata")
def test_diagnostic_exporter_scrubs_system_metadata() -> None:
    pass


@scenario(FEATURE_FILE, "GitHubBugReporter scrubs secrets inside markdown report fields")
def test_bug_reporter_scrubs_markdown_fields() -> None:
    pass


@scenario(FEATURE_FILE, "create_bug_report scrubs secrets inside generated GitHub issue URL")
def test_create_bug_report_scrubs_issue_url() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "GitHubBugReporter build_github_issue_url scrubs secrets passed directly",
)
def test_build_github_issue_url_scrubs_direct_secrets() -> None:
    pass


@scenario(FEATURE_FILE, "GitHubBugReporter submit_github_issue scrubs secrets inside mocked stderr")
def test_submit_github_issue_scrubs_stderr() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Sanitizer preserves ordinary words, filenames, version numbers, and benign query parameters",
)
def test_sanitizer_preserves_benign_text_and_query_params() -> None:
    pass


@given(parsers.parse('raw diagnostics text containing bare secret "{secret}"'))
def given_bare_secret(ctx: dict[str, Any], secret: str) -> None:
    ctx["raw"] = f"Provider authentication failed using {secret} during sync"


@given(parsers.parse('raw diagnostics text containing bare secrets "{secret1}" and "{secret2}"'))
def given_two_bare_secrets(ctx: dict[str, Any], secret1: str, secret2: str) -> None:
    ctx["raw"] = f"Bot token {secret1} and user token {secret2} rejected"


@given(parsers.parse('raw diagnostics text containing URL "{url}"'))
def given_url(ctx: dict[str, Any], url: str) -> None:
    ctx["raw"] = f"HTTP request failed for {url}"


@given(
    "a log file containing an OpenAI key, a credentialed URL, "
    "a query-string secret, and a GitHub fine-grained PAT"
)
def given_secret_log_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    secrets = [
        "sk-proj-ExportLogSecret1234567890",
        "p%40ss%3Aword",
        "export_qs_secret_98765",
        "github_pat_11EXPORTLOG0123456789abc_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    ]
    log_path = tmp_path / "app.log"
    log_path.write_text(
        "\n".join(
            [
                f"ERROR openai failed with {secrets[0]}",
                f"ERROR connect https://svc:{secrets[1]}@internal.local:8443/api",
                f"ERROR request https://api.example.com/v1?api_key={secrets[2]}",
                f"ERROR github auth {secrets[3]}",
            ]
        ),
        encoding="utf-8",
    )
    ctx["log_path"] = log_path
    ctx["secrets"] = secrets


@given("system metadata containing a secret token in the platform description")
def given_secret_system_info(ctx: dict[str, Any]) -> None:
    ctx["sys_info_secret"] = "sk-ant-api03-SysInfoLeak9876543210abcdef"  # noqa: S105


@given("a bug report error message, traceback, and extra context containing secrets")
def given_bug_report_inputs(ctx: dict[str, Any]) -> None:
    ctx["error_message"] = "Upload failed with sk-ant-api03-BugTitleLeak1234567890abcd"
    ctx["traceback_str"] = (
        "Traceback (most recent call last):\n"
        "  Request: https://user:p%40ss%3Aword@internal.local:8443/api?token=tb_tok_12345\n"
        "  Header: Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig\n"
    )
    ctx["extra_context"] = {
        "endpoint": "https://api.example.com/v2?access_token=ctx_at_67890&page=2",
    }
    ctx["bug_secrets"] = [
        "sk-ant-api03-BugTitleLeak1234567890abcd",
        "p%40ss%3Aword",
        "tb_tok_12345",
        "eyJhbGciOiJIUzI1NiJ9.payload.sig",
        "ctx_at_67890",
    ]


@given("a bug report error message and traceback containing secrets")
def given_create_bug_report_inputs(ctx: dict[str, Any]) -> None:
    ctx["error_message"] = "Auth error sk-ant-api03-CreateBugLeak1234567890abcd"
    ctx["traceback_str"] = "URL https://api.example.com/v1?api_key=url_leak_secret_55555"
    ctx["bug_secrets"] = [
        "sk-ant-api03-CreateBugLeak1234567890abcd",
        "url_leak_secret_55555",
    ]


@given("a direct issue title and body containing secrets")
def given_direct_issue_url_inputs(ctx: dict[str, Any]) -> None:
    ctx["direct_title"] = "Crash using sk-ant-api03-DirectUrlTitle1234567890"
    ctx["direct_body"] = "See https://user:direct%40pass@internal.local:8443/api?token=dir_tok_999"
    ctx["direct_secrets"] = [
        "sk-ant-api03-DirectUrlTitle1234567890",
        "direct%40pass",
        "dir_tok_999",
    ]


@given("a mocked gh CLI that fails with secrets in stderr")
def given_mocked_gh_stderr(ctx: dict[str, Any]) -> None:
    ctx["stderr_secrets"] = [
        "sk-ant-api03-StderrLeak1234567890abcdef",
        "stderr_qs_tok_77777",
    ]
    ctx["mock_stderr"] = (
        f"gh: auth failed for {ctx['stderr_secrets'][0]} "
        f"at https://api.example.com/hooks?token={ctx['stderr_secrets'][1]}"
    )


@given(
    parsers.parse(
        'raw diagnostics text containing benign words, filenames, versions, and query URL "{url}"'
    )
)
def given_benign_corpus(ctx: dict[str, Any], url: str) -> None:
    ctx["benign_tokens"] = [
        "synchronization",
        "report_2026_summary.json",
        "v1.4.2",
        "3.12.7",
        url,
        "page=2",
        "sort=asc",
    ]
    ctx["raw"] = (
        "Completed synchronization for report_2026_summary.json "
        f"running v1.4.2 on Python 3.12.7 via {url}"
    )


@when("I run sanitize_pii on the raw diagnostics text")
def when_run_sanitize_pii(ctx: dict[str, Any]) -> None:
    ctx["sanitized"] = sanitize_pii(ctx["raw"])


@when("I export a diagnostic zip bundle from that log file")
def when_export_zip_with_log(ctx: dict[str, Any], tmp_path: Path) -> None:
    zip_path = tmp_path / "diagnostics.zip"
    DiagnosticExporter().export_bundle(zip_path, log_file_path=ctx["log_path"])
    ctx["zip_path"] = zip_path


@when("I export a diagnostic zip bundle without a log file")
def when_export_zip_without_log(ctx: dict[str, Any], tmp_path: Path) -> None:
    zip_path = tmp_path / "diagnostics_sysinfo.zip"
    exporter = DiagnosticExporter()
    fake_sys_info = {
        "python_version": "3.12.7",
        "platform": f"Linux-custom-{ctx['sys_info_secret']}",
        "architecture": "64bit",
        "system": "Linux",
        "package": "notebookbridge",
        "version": "1.0.0",
    }
    with patch.object(exporter, "collect_system_info", return_value=fake_sys_info):
        exporter.export_bundle(zip_path, log_file_path=None)
    ctx["zip_path"] = zip_path


@when("I generate the bug report markdown")
def when_generate_bug_report_markdown(ctx: dict[str, Any]) -> None:
    reporter = GitHubBugReporter()
    ctx["markdown"] = reporter.generate_report_markdown(
        error_message=ctx["error_message"],
        traceback_str=ctx["traceback_str"],
        extra_context=ctx["extra_context"],
    )


@when("I call create_bug_report")
def when_call_create_bug_report(ctx: dict[str, Any]) -> None:
    markdown_body, issue_url = create_bug_report(
        error_message=ctx["error_message"],
        traceback_str=ctx["traceback_str"],
    )
    ctx["markdown"] = markdown_body
    ctx["issue_url"] = issue_url


@when("I call build_github_issue_url directly")
def when_call_build_github_issue_url(ctx: dict[str, Any]) -> None:
    ctx["issue_url"] = GitHubBugReporter().build_github_issue_url(
        title=ctx["direct_title"],
        body=ctx["direct_body"],
    )


@when("I call submit_github_issue")
def when_call_submit_github_issue(ctx: dict[str, Any]) -> None:
    fake_proc = subprocess.CompletedProcess(
        args=["gh", "issue", "create"],
        returncode=1,
        stdout="",
        stderr=ctx["mock_stderr"],
    )
    with (
        patch("notebookbridge.cli.bug_reporter.shutil.which", return_value="/usr/bin/gh"),
        patch("notebookbridge.cli.bug_reporter.subprocess.run", return_value=fake_proc),
    ):
        ok, message = GitHubBugReporter().submit_github_issue(
            title="Bug report",
            body="Body text",
        )
    ctx["submit_ok"] = ok
    ctx["submit_message"] = message


@then(parsers.parse('the sanitized result should not contain "{secret}"'))
def then_sanitized_excludes(ctx: dict[str, Any], secret: str) -> None:
    assert secret not in ctx["sanitized"], f"Secret leaked verbatim: {ctx['sanitized']!r}"


@then(parsers.parse('the sanitized result should contain "{expected}"'))
def then_sanitized_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["sanitized"], f"Expected {expected!r} in {ctx['sanitized']!r}"


@then("the exported errors.log should not contain any of the fixture secrets")
def then_exported_log_excludes_secrets(ctx: dict[str, Any]) -> None:
    with zipfile.ZipFile(ctx["zip_path"], "r") as zf:
        content = zf.read("errors.log").decode("utf-8")
    ctx["errors_log"] = content
    for secret in ctx["secrets"]:
        assert secret not in content, f"Secret {secret!r} leaked in errors.log: {content!r}"


@then(parsers.parse('the exported errors.log should contain "{expected}"'))
def then_exported_log_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["errors_log"], f"Expected {expected!r} in {ctx['errors_log']!r}"


@then(parsers.parse('the exported system_info.json should not contain "{secret}"'))
def then_exported_sys_info_excludes(ctx: dict[str, Any], secret: str) -> None:
    with zipfile.ZipFile(ctx["zip_path"], "r") as zf:
        content = zf.read("system_info.json").decode("utf-8")
    ctx["system_info_json"] = content
    assert secret not in content, f"Secret {secret!r} leaked in system_info.json: {content!r}"


@then(parsers.parse('the exported system_info.json should contain "{expected}"'))
def then_exported_sys_info_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["system_info_json"], (
        f"Expected {expected!r} in {ctx['system_info_json']!r}"
    )


@then("the generated markdown should not contain any of the bug report secrets")
def then_markdown_excludes_secrets(ctx: dict[str, Any]) -> None:
    md = ctx["markdown"]
    for secret in ctx["bug_secrets"]:
        assert secret not in md, f"Secret {secret!r} leaked in bug report markdown: {md!r}"


@then(parsers.parse('the generated markdown should contain "{expected}"'))
def then_markdown_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["markdown"], f"Expected {expected!r} in {ctx['markdown']!r}"


@then(
    "the decoded GitHub issue URL query parameters should not contain any of the bug report secrets"
)
def then_issue_url_excludes_bug_secrets(ctx: dict[str, Any]) -> None:
    parsed = urllib.parse.urlparse(ctx["issue_url"])
    decoded = urllib.parse.unquote_plus(parsed.query)
    for secret in ctx["bug_secrets"]:
        assert secret not in decoded, f"Secret {secret!r} leaked in issue URL query: {decoded!r}"


@then(
    "the decoded GitHub issue URL query parameters should not contain any of the direct URL secrets"
)
def then_issue_url_excludes_direct_secrets(ctx: dict[str, Any]) -> None:
    parsed = urllib.parse.urlparse(ctx["issue_url"])
    decoded = urllib.parse.unquote_plus(parsed.query)
    for secret in ctx["direct_secrets"]:
        assert secret not in decoded, (
            f"Secret {secret!r} leaked in direct issue URL query: {decoded!r}"
        )


@then("the submission should fail with a message that does not contain any of the stderr secrets")
def then_submission_message_excludes_stderr_secrets(ctx: dict[str, Any]) -> None:
    assert ctx["submit_ok"] is False
    msg = ctx["submit_message"]
    for secret in ctx["stderr_secrets"]:
        assert secret not in msg, f"Secret {secret!r} leaked in submit stderr message: {msg!r}"


@then(parsers.parse('the submission message should contain "{expected}"'))
def then_submission_message_contains(ctx: dict[str, Any], expected: str) -> None:
    assert expected in ctx["submit_message"], f"Expected {expected!r} in {ctx['submit_message']!r}"


@then("the sanitized result should preserve all benign tokens and query parameters")
def then_preserves_benign_tokens(ctx: dict[str, Any]) -> None:
    sanitized = ctx["sanitized"]
    for token in ctx["benign_tokens"]:
        assert token in sanitized, f"Benign token {token!r} was mangled: {sanitized!r}"
