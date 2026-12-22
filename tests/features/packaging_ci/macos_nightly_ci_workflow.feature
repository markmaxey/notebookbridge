Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture

  Scenario: Nightly macOS CI staggers arm64 daily and Intel weekly without duplicate Ubuntu gates
    Given the nightly macOS workflow file ".github/workflows/ci_macos_nightly.yml"
    When inspecting the workflow schedule, runner matrix, and quality gate steps
    Then it should schedule daily cron "23 4 * * *" and weekly cron "17 5 * * 0" with workflow_dispatch
    And it should plan "macos-latest" daily and add "macos-15-intel" weekly with fail-fast false and no continue-on-error
    And it should skip duplicate Ubuntu gates and run pytest with --no-cov plus PyInstaller smoke checks

  Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the macOS executable build matrix
    Then it should emit "notebookbridge-macos-arm64" on "macos-latest" and "notebookbridge-macos-x86_64" on "macos-15-intel"

  Scenario: Release publish job runs even if best-effort macOS runner cancels
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the release publish job dependencies and condition
    Then publish-release should guard against upstream macOS cancellation with always()
    And it should require build-executables and build-package to succeed
