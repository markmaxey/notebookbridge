Feature: 25.1 Universal GUI 6-Workspace Shell and Live WebDashboard UI

  Scenario: Rendering 6-workspace adaptive navigation shell on desktop and mobile form factors
    Given a NotebookBridgeUniversalApp instance configured for "DESKTOP" form factor
    When the Flet page layout is mounted on a real control tree
    Then the navigation shell should expose "SIDE_DRAWER" with 6 canonical workspaces
    When the form factor is configured as "MOBILE" and mounted
    Then the navigation shell should expose "BOTTOM_NAV_BAR" with 6 canonical workspaces

  Scenario: Navigating across all 6 workspaces without placeholder stub views
    Given a mounted NotebookBridgeUniversalApp instance with real Flet control trees
    When the user navigates sequentially across "Setup & Presets", "Sources & Discovery", "Process & Targets", "Audio Studio", "Monitor & Extract", and "State, Settings & Diagnostics"
    Then each workspace should render interactive controls and zero placeholder "View:" stubs

  Scenario: Launching WebDashboard via CLI subcommand and GUI Monitor button
    Given the NotebookBridge CLI parser and mounted Monitor & Extract workspace
    When inspecting CLI subcommands for "web-dashboard" and "gui" web flags
    Then the CLI parser should accept "web-dashboard" with host and port options and "gui --web"
    And clicking the WebDashboard launcher button in Monitor & Extract should start or report the active dashboard URL

  Scenario: WebDashboard HTML page renders live WebSocket status, metrics, and NotebookBridge version
    Given a running WebDashboard ASGI application with EventHub and SystemMetricsCollector
    When requesting "GET" "/" and "GET" "/api/v1/status"
    Then the HTML response should contain "NotebookBridge Web Dashboard", the live package version, and WebSocket scripts for "/ws/status" and "/ws/metrics"

  Scenario: PyInstaller packaging hiddenimports exclude superseded desktop_app module
    Given the PyInstaller spec generator in packaging utilities and repository spec file
    When generating the PyInstaller spec content
    Then hiddenimports should exclude "notebookbridge.gui.desktop_app"
    And hiddenimports should include "notebookbridge.gui.universal_app", "notebookbridge.gui.web_dashboard", "uvicorn", and "flet_web"
