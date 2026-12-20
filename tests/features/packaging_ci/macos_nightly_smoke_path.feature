Feature: macOS Nightly PyInstaller Smoke Probe Path
  As a NotebookBridge release maintainer
  I want every PyInstaller smoke probe in GitHub Actions workflows to invoke the --onedir executable path
  So that nightly macOS builds never fail with exit code 126 ("is a directory")

  Scenario: Every workflow smoke probe targets the --onedir executable instead of dist/notebookbridge directory
    Given all GitHub Actions workflow files under .github/workflows
    When the PyInstaller smoke probe commands are inspected
    Then no command invokes bare ./dist/notebookbridge without the executable filename
    And the macOS nightly workflow runs both --help and gui --smoke-check on ./dist/notebookbridge/notebookbridge
