Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture

  Scenario: Nightly macOS CI runs Intel daily and gates arm64 to weekly best-effort with concurrency
    Given the nightly macOS workflow file ".github/workflows/ci_macos_nightly.yml"
    When inspecting the workflow schedule, runner matrix, and quality gate steps
    Then it should schedule daily cron "23 4 * * *" and weekly cron "17 5 * * 0" with workflow_dispatch
    And it should configure a concurrency group with cancel-in-progress true
    And it should plan "macos-15-intel" daily and isolate "macos-latest" to weekly best-effort with fail-fast false and no continue-on-error on Intel
    And it should skip duplicate Ubuntu gates and run pytest with --no-cov plus PyInstaller smoke checks

  Scenario: Release workflow builds Intel macOS by default and isolates optional arm64 builds
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the macOS executable build matrix
    Then it should emit "notebookbridge-macos-x86_64" on "macos-15-intel" and isolate "notebookbridge-macos-arm64" on "macos-latest"

  Scenario: Release publish job runs even if best-effort macOS runner cancels
    Given the release workflow file ".github/workflows/release.yml"
    When inspecting the release publish job dependencies and condition
    Then publish-release should guard against upstream macOS cancellation with always()
    And it should require build-executables and build-package to succeed
