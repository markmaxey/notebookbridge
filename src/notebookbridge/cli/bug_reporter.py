"""1-Click PII-Scrubbed GitHub Bug Reporter module for NotebookLM CLI."""

import platform
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from notebookbridge import __version__
from notebookbridge.utils.diagnostics import sanitize_pii


class GitHubBugReporter:
    """Reporter for packaging PII-scrubbed system context and tracebacks into GitHub issues."""

    def collect_system_context(self) -> dict[str, Any]:
        """Collect non-PII system runtime information."""
        return {
            "os": platform.platform(),
            "python_version": sys.version.split()[0],
            "package_version": __version__,
            "architecture": platform.architecture()[0],
        }

    def generate_report_markdown(
        self,
        error_message: str,
        traceback_str: str,
        extra_context: dict[str, Any] | None = None,
    ) -> str:
        """Generate sanitized Markdown report content."""
        sanitized_error = sanitize_pii(error_message)
        sanitized_traceback = sanitize_pii(traceback_str)
        sys_info = self.collect_system_context()

        lines = [
            "## Bug Report",
            "",
            "### Error Message",
            sanitized_error,
            "",
            "### System Context",
            f"- **OS**: {sys_info['os']}",
            f"- **Python Version**: {sys_info['python_version']}",
            f"- **Package Version**: {sys_info['package_version']}",
            f"- **Architecture**: {sys_info['architecture']}",
        ]

        if extra_context:
            for key, value in extra_context.items():
                sanitized_val = sanitize_pii(str(value))
                lines.append(f"- **{key}**: {sanitized_val}")

        lines.extend(
            [
                "",
                "### Traceback",
                "```",
                sanitized_traceback,
                "```",
                "",
                "### Steps to Reproduce",
                "1. [Describe step-by-step actions leading to the issue]",
                "2. ",
            ]
        )

        return "\n".join(lines)

    def build_github_issue_url(
        self,
        title: str,
        body: str,
        repo: str = "notebooklm/notebookbridge",
        labels: list[str] | None = None,
    ) -> str:
        """Construct GitHub new issue creation URL with encoded parameters."""
        if labels is None:
            labels = ["bug", "needs-triage"]

        params = {
            "title": title,
            "body": body,
            "labels": ",".join(labels),
        }
        query_string = urllib.parse.urlencode(params)
        return f"https://github.com/{repo}/issues/new?{query_string}"

    def export_report_file(
        self,
        file_path: Path,
        error_message: str,
        traceback_str: str,
    ) -> Path:
        """Write sanitized Markdown report to a file path."""
        report_content = self.generate_report_markdown(error_message, traceback_str)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(report_content, encoding="utf-8")
        return file_path


def create_bug_report(
    error_message: str,
    traceback_str: str,
    output_path: Path | None = None,
) -> tuple[str, str]:
    """Helper function to generate bug report markdown and GitHub URL, optionally saving to disk."""
    reporter = GitHubBugReporter()
    markdown_body = reporter.generate_report_markdown(error_message, traceback_str)
    sanitized_title_msg = sanitize_pii(error_message)
    title = f"Bug: {sanitized_title_msg[:50]}"
    github_url = reporter.build_github_issue_url(title=title, body=markdown_body)

    if output_path is not None:
        reporter.export_report_file(output_path, error_message, traceback_str)

    return markdown_body, github_url
