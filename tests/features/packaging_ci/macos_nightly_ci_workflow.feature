Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture

  Scenario: Nightly macOS CI triggers at 07:00 UTC on Apple Silicon and Intel without continue-on-error
    Given the nightly macOS workflow file ".github/workflows/ci_macos_nightly.yml"
    When inspecting the workflow schedule, runner matrix, and quality gate steps
    Then it should schedule cron "0 7 * * *" with workflow_dispatch
    And it should target both "macos-latest" and "macos-15-intel" with fail-fast false and no continue-on-error
    And it should execute ruff, ty check, pytest, security gate, and PyInstaller smoke checks

  Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the macOS executable build matrix
    Then it should emit "notebookbridge-macos-arm64" on "macos-latest" and "notebookbridge-macos-x86_64" on "macos-15-intel"

  Scenario: Release publish job runs even if best-effort macOS runner cancels
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the release publish job dependencies and condition
    Then publish-release should guard against upstream macOS cancellation with always()
    And it should require build-executables and build-package to succeed
