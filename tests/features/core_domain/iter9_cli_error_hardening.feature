@core_domain @iter9 @cli
Feature: Iteration 9 CLI error hardening and input validation
  The CLI dispatcher should return clean ASCII-safe stderr diagnostics and
  non-zero exit codes instead of leaking uncaught tracebacks on invalid paths,
  OS errors, empty required arguments, or non-finite/out-of-range numeric flags.

  Scenario: Library list fails cleanly when workspace-dir is a regular file
    Given a regular file used as a directory path
    When I invoke CLI main with "library list --workspace-dir {file_as_dir} --state-dir {state_dir}"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Failed to index workspace"
    And stdout should be empty

  Scenario: Library list json mode keeps stdout empty on invalid workspace-dir
    Given a regular file used as a directory path
    When I invoke CLI main with "library list --workspace-dir {file_as_dir} --state-dir {state_dir} --json"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Failed to index workspace"
    And stdout should be empty

  Scenario: Library list fails cleanly when sync ledger load raises OSError
    Given a sync ledger service whose load_ledger raises OSError
    When I invoke library list handler directly
    Then the exit code should be 1
    And stderr should contain "[ERROR] Failed to read sync ledger"
    And stdout should be empty

  Scenario: Health fails cleanly when run_health_check raises OSError
    Given a PreflightValidator whose run_health_check raises OSError
    When I invoke CLI main with "health --json"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Health check failed"
    And stdout should be empty

  Scenario: Health fallback fails cleanly when check_environment_health raises ValidationError
    Given a PreflightValidator without run_health_check whose check_environment_health raises ValidationError
    When I invoke CLI main with "health --workspace-dir {state_dir}"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Health check failed"
    And stdout should be empty

  Scenario: Auth rejects NaN timeout without ValueError traceback
    When I invoke CLI main with "auth --timeout nan"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid timeout"

  Scenario: Auth rejects infinite timeout without OverflowError traceback
    When I invoke CLI main with "auth --timeout inf"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid timeout"

  Scenario: Auth rejects zero or negative timeout
    When I invoke CLI main with "auth --timeout -5"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid timeout"

  Scenario: GUI rejects out-of-range TCP port
    When I invoke CLI main with "gui --web --no-browser --port 70000"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid port"

  Scenario: GUI rejects non-finite desktop smoke timeout
    When I invoke CLI main with "gui --desktop-smoke-timeout nan"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid desktop smoke timeout"

  Scenario: Web dashboard rejects out-of-range TCP port
    When I invoke CLI main with "web-dashboard --no-browser --port 0"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Invalid port"

  Scenario: Pull rejects empty source destination before gateway initialization
    When I invoke CLI main with "pull --target notebooklm --source '   '"
    Then the exit code should be 1
    And stderr should contain "[ERROR] Source destination cannot be empty"
    And stdout should be empty
