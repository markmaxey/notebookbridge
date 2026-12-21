"""1-Click PII-Scrubbed GitHub Bug Reporter module for NotebookLM CLI."""

import platform
import re
import shutil
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from notebookbridge import __version__
from notebookbridge.utils.diagnostics import sanitize_pii

_COOKIE_HEADER_REGEX = re.compile(
    r"((?:Set-Cookie|Cookie)\s*:\s*)[^\r\n]+",
    re.IGNORECASE,
)
_COOKIE_KV_REGEX = re.compile(
    r"(\b(?:SID|HSID|SSID|APISID|SAPISID|__Secure-[A-Za-z0-9_.-]+|sessionid|session_id|csrf(?:token)?)\s*=\s*)[^\s;,'\"]+",
    re.IGNORECASE,
)
_REPO_SLUG_REGEX = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+$")
_EMBEDDED_KEY_REGEX = re.compile(
    r"(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
)


def _redact_journey_text(value: str) -> str:
    """Scrub PII, auth tokens, and cookies from bug-report text."""
    redacted = _COOKIE_HEADER_REGEX.sub(r"\1[REDACTED_COOKIE]", value)
    redacted = _COOKIE_KV_REGEX.sub(r"\1[REDACTED_COOKIE]", redacted)
    redacted = sanitize_pii(redacted)
    return _EMBEDDED_KEY_REGEX.sub("[REDACTED_SECRET]", redacted)


@dataclass(frozen=True)
class JourneyContext:
    """Typed Primary Workflow context attached to Create GitHub Issue reports."""

    workflow: str
    screen_step: str
    last_action: str
    browser_runtime_redacted: str = ""

    def redacted(self) -> "JourneyContext":
        """Return a copy with PII, auth tokens, and cookies scrubbed from all fields."""
        return JourneyContext(
            workflow=_redact_journey_text(self.workflow.strip()),
            screen_step=_redact_journey_text(self.screen_step.strip()),
            last_action=_redact_journey_text(self.last_action.strip()),
            browser_runtime_redacted=_redact_journey_text(self.browser_runtime_redacted.strip()),
        )


class GitHubBugReporter:
    """Reporter for packaging PII-scrubbed system context and tracebacks into GitHub issues."""

    MAX_ISSUE_URL_CHARS: ClassVar[int] = 1800

    def collect_system_context(self) -> dict[str, Any]:
        """Collect non-PII system runtime information."""
        return {
            "os": platform.platform(),
            "python_version": sys.version.split()[0],
            "package_version": __version__,
            "architecture": platform.architecture()[0],
        }

    def generate_report_markdown(  # noqa: PLR0913
        self,
        error_message: str,
        traceback_str: str,
        extra_context: dict[str, Any] | None = None,
        *,
        active_view: str = "",
        attachment_path: Path | str | None = None,
        journey_context: JourneyContext | None = None,
    ) -> str:
        """Generate sanitized Markdown report content."""
        sanitized_error = _redact_journey_text(error_message)
        sanitized_traceback = _redact_journey_text(traceback_str)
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
        if active_view.strip():
            lines.append(f"- **Active View**: {_redact_journey_text(active_view.strip())}")
        if journey_context is not None:
            redacted_ctx = journey_context.redacted()
            lines.extend(
                [
                    "",
                    "### Journey Context",
                    f"- **Primary Workflow**: {redacted_ctx.workflow}",
                    f"- **Screen / Step**: {redacted_ctx.screen_step}",
                    f"- **Last Action**: {redacted_ctx.last_action}",
                ]
            )
            if redacted_ctx.browser_runtime_redacted:
                lines.append(f"- **Browser / Runtime**: {redacted_ctx.browser_runtime_redacted}")
        if attachment_path is not None and str(attachment_path).strip():
            att_name = Path(str(attachment_path)).name or _redact_journey_text(str(attachment_path))
            lines.append(
                f"- **Diagnostic Archive**: `{_redact_journey_text(att_name)}` "
                "(attach PII-scrubbed ZIP to this issue)"
            )

        if extra_context:
            for key, value in extra_context.items():
                sanitized_key = _redact_journey_text(str(key))
                sanitized_val = _redact_journey_text(str(value))
                lines.append(f"- **{sanitized_key}**: {sanitized_val}")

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
        repo: str = "markmaxey/notebookbridge",
        labels: list[str] | None = None,
    ) -> str:
        """Construct GitHub new issue creation URL, capping length <= MAX_ISSUE_URL_CHARS."""
        if labels is None:
            labels = ["bug", "needs-triage"]

        if not _REPO_SLUG_REGEX.fullmatch(repo) or ".." in repo:
            msg = f"Invalid GitHub repository slug: {repo!r}"
            raise ValueError(msg)

        safe_title = _redact_journey_text(title)
        safe_body = _redact_journey_text(body)
        safe_labels = [_redact_journey_text(str(label)) for label in labels]
        params = {
            "title": safe_title,
            "body": safe_body,
            "labels": ",".join(safe_labels),
        }
        query_string = urllib.parse.urlencode(params)
        url = f"https://github.com/{repo}/issues/new?{query_string}"
        if len(url) <= self.MAX_ISSUE_URL_CHARS:
            return url

        # Binary search for body slice length that fits within MAX_ISSUE_URL_CHARS
        notice = "\n\n[Full details copied to clipboard - paste below]"
        low = 0
        high = len(safe_body)
        best_body = ""
        while low <= high:
            mid = (low + high) // 2
            candidate_body = safe_body[:mid] + notice
            test_params = {
                "title": safe_title,
                "body": candidate_body,
                "labels": ",".join(safe_labels),
            }
            test_url = f"https://github.com/{repo}/issues/new?{urllib.parse.urlencode(test_params)}"
            if len(test_url) <= self.MAX_ISSUE_URL_CHARS:
                best_body = candidate_body
                low = mid + 1
            else:
                high = mid - 1

        if not best_body:
            base_params = {"title": safe_title, "labels": ",".join(safe_labels)}
            base_url = (
                f"https://github.com/{repo}/issues/new?{urllib.parse.urlencode(base_params)}&body="
            )
            budget = max(0, self.MAX_ISSUE_URL_CHARS - len(base_url))
            best_body = notice[:budget]

        final_params = {"title": safe_title, "body": best_body, "labels": ",".join(safe_labels)}
        final_url = f"https://github.com/{repo}/issues/new?{urllib.parse.urlencode(final_params)}"
        if len(final_url) > self.MAX_ISSUE_URL_CHARS:
            final_url = final_url[: self.MAX_ISSUE_URL_CHARS]
            # Avoid leaving a truncated percent-encoding sequence (% or %X) at the end.
            pct_idx = final_url.rfind("%", max(0, len(final_url) - 2))
            if pct_idx != -1:
                final_url = final_url[:pct_idx]
        return final_url

    def build_concise_issue_url(
        self,
        title: str,
        repo: str = "markmaxey/notebookbridge",
        labels: list[str] | None = None,
        *,
        active_view: str = "",
        attachment_name: str = "",
    ) -> str:
        """Build short GitHub issues/new URL (< 1800 chars) with clipboard paste placeholder."""
        clean_title = _redact_journey_text(title).strip()[:100] or "Bug: Unexpected Operation Error"
        body_lines = ["<!-- Paste the clipboard diagnostic report here -->"]
        if active_view.strip():
            body_lines.append(f"Active View: {_redact_journey_text(active_view.strip())}")
        if attachment_name.strip():
            att_name = Path(attachment_name.strip()).name
            body_lines.append(f"Diagnostic Bundle: {_redact_journey_text(att_name)}")
        return self.build_github_issue_url(
            title=clean_title,
            body="\n".join(body_lines),
            repo=repo,
            labels=labels,
        )

    def submit_github_issue(
        self,
        title: str,
        body: str,
        repo: str = "markmaxey/notebookbridge",
        labels: list[str] | None = None,
        *,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        """Submit a GitHub issue via gh CLI using shutil.which, timeout, and redacted stderr."""
        if not _REPO_SLUG_REGEX.fullmatch(repo) or ".." in repo:
            return False, f"Invalid GitHub repository slug: {repo!r}"

        gh_path = shutil.which("gh")
        if not gh_path:
            return False, "GitHub CLI (gh) was not found on PATH."

        safe_title = _redact_journey_text(title)
        safe_body = _redact_journey_text(body)
        cmd = [
            gh_path,
            "issue",
            "create",
            "--repo",
            repo,
            "--title",
            safe_title,
            "--body",
            safe_body,
        ]
        if labels:
            safe_labels = [_redact_journey_text(str(label)) for label in labels]
            cmd.extend(["--label", ",".join(safe_labels)])

        try:
            proc = subprocess.run(  # nosec B603 # noqa: S603
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False, f"GitHub CLI timed out after {timeout:.0f}s."
        except (OSError, ValueError) as exc:
            return False, _redact_journey_text(f"Failed to run GitHub CLI: {exc}")

        if proc.returncode == 0:
            return True, _redact_journey_text((proc.stdout or "").strip())

        redacted_err = _redact_journey_text((proc.stderr or proc.stdout or "").strip())
        if not redacted_err:
            redacted_err = "unknown error"
        return False, f"GitHub CLI exited with code {proc.returncode}: {redacted_err}"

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
    sanitized_title_msg = _redact_journey_text(error_message)
    title = f"Bug: {sanitized_title_msg[:50]}"
    github_url = reporter.build_github_issue_url(title=title, body=markdown_body)

    if output_path is not None:
        reporter.export_report_file(output_path, error_message, traceback_str)

    return markdown_body, github_url
