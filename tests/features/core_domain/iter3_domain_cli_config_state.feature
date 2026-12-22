Feature: Iteration 3 Domain, CLI, Config, and State Bug Fixes
  Verify fixes for real bugs discovered during WS-3 audit across
  bug_reporter.py, cli/__init__.py, domain/models.py, and domain/watchlist.py.

  Scenario: Truncated GitHub issue URL scrubs secrets and cookies from title and body
    Given a GitHubBugReporter with a title containing PII and an API key and a long body
    When build_github_issue_url truncates the issue URL to fit MAX_ISSUE_URL_CHARS
    Then the resulting URL length does not exceed MAX_ISSUE_URL_CHARS
    And the URL does not leak the raw email or API key from the title

  Scenario: Direct build_github_issue_url call scrubs Cookie headers and session cookies
    Given a GitHubBugReporter with a body containing Set-Cookie and SID session tokens
    When build_github_issue_url constructs a short issue URL
    Then the resulting URL does not leak the cookie token values

  Scenario: CLI setup show redacts gemini_api_key and primary_email
    Given an AppConfig file containing both primary_email and gemini_api_key
    When the user runs CLI setup with --show
    Then stdout contains redacted placeholders for primary_email and gemini_api_key
    And stdout does not contain the raw email or API key

  Scenario: CLI consolidate compact honors dry_run ingestion mode without archiving
    Given a source JSON file and a CLI consolidate compact command with replace-in-place and confirm and dry_run mode
    When handle_consolidate executes
    Then compact_notebook is invoked with dry_run True and archive_dir None
    And the command exits with status 0

  Scenario: SourceDocument preserves all ContextMetadata fields when backfilling source_url
    Given a ContextMetadata instance with email, attachment, cache, and local flags set and no source_url
    When a SourceDocument is created with a url and that ContextMetadata
    Then source_url is backfilled and all email, attachment, cache, and local fields are preserved

  Scenario: WatchlistEntry rejects non-integer and infinite interval_seconds values
    Given raw watchlist entry dictionaries with fractional, NaN, and infinite interval_seconds
    When WatchlistEntry.from_dict parses each dictionary
    Then each parse raises ValidationError
