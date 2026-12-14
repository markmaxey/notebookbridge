"""Step definitions for Layer 11.6 GitHub Bug Reporter feature."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report

scenarios("../../features/monitoring_diagnostics/bug_reporter.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a GitHub bug reporter instance")
def given_github_bug_reporter(context: dict[str, Any]) -> None:
    context["reporter"] = GitHubBugReporter()


@given(parsers.parse('an error message "{error_msg}"'))
def given_error_message(context: dict[str, Any], error_msg: str) -> None:
    context["error_message"] = error_msg


@given(parsers.parse('a traceback string "{traceback_str}"'))
def given_traceback_str(context: dict[str, Any], traceback_str: str) -> None:
    context["traceback_str"] = traceback_str


@when("system context is collected")
def when_collect_system_context(context: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = context["reporter"]
    context["system_context"] = reporter.collect_system_context()


@then(parsers.parse('system context should contain "{k1}", "{k2}", "{k3}", and "{k4}"'))
def then_check_system_context(context: dict[str, Any], k1: str, k2: str, k3: str, k4: str) -> None:
    sys_ctx: dict[str, Any] = context["system_context"]
    assert k1 in sys_ctx
    assert k2 in sys_ctx
    assert k3 in sys_ctx
    assert k4 in sys_ctx


@when("generating report markdown")
def when_generate_report_markdown(context: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = context["reporter"]
    error_msg: str = context["error_message"]
    tb_str: str = context["traceback_str"]
    context["report_md"] = reporter.generate_report_markdown(error_msg, tb_str)


@then(parsers.parse('the generated report should contain "{text}"'))
def then_generated_report_contains(context: dict[str, Any], text: str) -> None:
    assert text in context["report_md"]


@then(parsers.parse('the generated report should not contain "{text}"'))
def then_generated_report_not_contains(context: dict[str, Any], text: str) -> None:
    assert text not in context["report_md"]


@when(parsers.parse('building GitHub issue URL with title "{title}" and body "{body}"'))
def when_building_github_issue_url(context: dict[str, Any], title: str, body: str) -> None:
    reporter: GitHubBugReporter = context["reporter"]
    context["github_url"] = reporter.build_github_issue_url(title=title, body=body)


@then(parsers.parse('the GitHub URL should start with "{prefix}"'))
def then_github_url_starts_with(context: dict[str, Any], prefix: str) -> None:
    url: str = context["github_url"]
    assert url.startswith(prefix)


@then("the GitHub URL query string should contain encoded title and body")
def then_github_url_encoded(context: dict[str, Any]) -> None:
    url: str = context["github_url"]
    assert "title=Bug" in url
    assert "body=Error" in url
    assert "labels=bug%2Cneeds-triage" in url


@when("exporting report file to temporary path")
def when_exporting_report_file(context: dict[str, Any], tmp_path: Path) -> None:
    reporter: GitHubBugReporter = context["reporter"]
    error_msg: str = context["error_message"]
    tb_str: str = context["traceback_str"]
    file_path = tmp_path / "reports" / "bug_report.md"
    result_path = reporter.export_report_file(file_path, error_msg, tb_str)
    context["exported_path"] = result_path


@then("the exported file should exist")
def then_exported_file_exists(context: dict[str, Any]) -> None:
    exported_path: Path = context["exported_path"]
    assert exported_path.exists()
    assert exported_path.is_file()


@then(parsers.parse('the exported file content should contain "{text}"'))
def then_exported_file_contains(context: dict[str, Any], text: str) -> None:
    exported_path: Path = context["exported_path"]
    content = exported_path.read_text(encoding="utf-8")
    assert text in content


@when(
    parsers.parse(
        'calling create_bug_report helper with error "{error_msg}" and traceback "{tb_str}"'
    )
)
def when_calling_create_bug_report_helper(
    context: dict[str, Any], error_msg: str, tb_str: str
) -> None:
    md_body, url = create_bug_report(error_msg, tb_str)
    context["helper_md"] = md_body
    context["helper_url"] = url


@then("it should return a tuple of markdown body and github url")
def then_helper_returns_tuple(context: dict[str, Any]) -> None:
    assert isinstance(context["helper_md"], str)
    assert isinstance(context["helper_url"], str)


@then(parsers.parse('the markdown body should contain "{text}"'))
def then_markdown_body_contains(context: dict[str, Any], text: str) -> None:
    assert text in context["helper_md"]


@then(parsers.parse('the github url should contain "{text}"'))
def then_github_url_contains(context: dict[str, Any], text: str) -> None:
    assert text in context["helper_url"]
