# Implementation Plan: Layer 11.6 1-Click PII-Scrubbed GitHub Bug Reporter

## Overview
Implement `GitHubBugReporter` in [src/notebooklm/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) to generate 1-click PII-scrubbed GitHub bug reports and pre-filled issue creation URLs.

## Requirements & Standards
- BDD standard: executable Gherkin `.feature` file ([tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_layer11_6_bug_reporter.py](../../../tests/step_defs/test_layer11_6_bug_reporter.py)).
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: GitHubBugReporter Core Implementation
- File: [src/notebooklm/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
- Features:
  - `GitHubBugReporter`:
    - `collect_system_context() -> dict[str, Any]` (OS, Python version, NotebookBridge version, system arch)
    - `generate_report_markdown(error_message: str, traceback_str: str, extra_context: dict | None = None) -> str`
      - Scrubs emails, tokens, secrets, user home paths, and IP addresses using `sanitize_pii`.
      - Formats Markdown issue body with system info, sanitized traceback, and reproduction steps.
    - `build_github_issue_url(title: str, body: str, repo: str = "notebooklm/notebookbridge", labels: list[str] | None = None) -> str`
      - Constructs HTTPS URL with encoded query params for `title`, `body`, and `labels`.
    - `export_report_file(file_path: Path, error_message: str, traceback_str: str) -> Path`
  - CLI integration function: `create_bug_report(...)`.

## Task 2: BDD Test Suite
- Feature: [tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature)
- Step Defs: [tests/step_defs/test_layer11_6_bug_reporter.py](../../../tests/step_defs/test_layer11_6_bug_reporter.py)
