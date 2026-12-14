Feature: 26.2 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification

  Scenario: Auditing repository test suite confirms 100 percent Gherkin BDD compliance with zero unstructured tests
    Given all Python test modules under the tests directory
    When scanning the AST of every test module for functions named test_*
    Then zero plain test_* functions should exist without a pytest-bdd @scenario decorator

  @gui_e2e
  Scenario: Driving Process & Targets, Audio Studio, Checkpoint, Tray, Extractor, and Diagnostics in Playwright browser E2E
    Given a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port
    When a Playwright Chromium browser interacts with Process & Targets, Audio Studio, Monitor & Extract, and State, Settings & Diagnostics
    Then all workspace forms, tabs, and state updates should succeed cleanly in the live Chromium DOM

  @gui_e2e
  Scenario: Launching WebDashboard from Flet Monitor workspace and verifying live browser telemetry
    Given a live Flet web server running NotebookBridgeUniversalApp in Monitor & Extract
    When clicking "Launch WebDashboard" in the rendered Chromium UI and opening the reported dashboard URL
    Then WebDashboard should render "NotebookBridge Web Dashboard" with active WebSocket telemetry in Chromium

  @gui_e2e
  Scenario: Verifying unconfigured error banners, Help dialog Close button, and untested Tier 1 widget callbacks
    Given a mounted Flet web UI and Tier 1 control trees for error, dialog, and FilePicker edge cases
    When triggering unconfigured validation errors and opening and closing the Help modal dialog
    Then the global error banner should display actionable guidance and clicking "Close" should dismiss the dialog

  Scenario: Verifying packaged PyInstaller binary startup smoke probe across target OS builds
    Given the GitHub Actions CI workflow definition and PyInstaller packaging specification
    When inspecting the 3-OS matrix configuration and compiling the standalone binary for help smoke verification
    Then the CI workflow should target ubuntu-latest, windows-latest, and macos-latest and the PyInstaller executable should respond to help flags
