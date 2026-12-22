Feature: Iteration 4 scripts and packaging bug fixes
  Ensure automation scripts and packaging specs handle Windows cp1252 stdout,
  retired namespace removal, invalid CLI timeouts, missing output directories,
  and bounded subprocess invocations.

  Scenario: sync_version CLI emits strictly ASCII stdout when synchronized
    Given a mocked synchronized repository for sync_version
    When sync_version main runs without errors
    Then sync_version exits with code 0 and emits strictly ASCII stdout

  Scenario: RPM specfile %files matches pyproject.toml scripts and packages
    Given the RPM specfile at packaging/notebookbridge-rpm.spec
    When the %files section is inspected against pyproject.toml
    Then it lists notebookbridge and notebookbridge-gui without retired notebooklm entries

  Scenario: fetch_external_corpus rejects NaN and infinite timeout values
    Given the fetch_external_corpus CLI parser
    When invoked with timeout values "nan" and "inf"
    Then each invocation exits with code 1 and reports a timeout error

  Scenario: ci_probe_verify creates missing parent directories for --output
    Given a non-existent nested output path in a temporary directory
    When ci_probe_verify main runs with that --output path
    Then it exits with code 0 and writes a valid JSON report

  Scenario: setup_test_config passes a finite timeout to git check-ignore
    Given a spy on subprocess.run for setup_test_config
    When verify_git_ignored checks a candidate path
    Then subprocess.run is called with a positive finite timeout
