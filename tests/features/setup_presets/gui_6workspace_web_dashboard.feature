Feature: 25.1 Universal GUI Use-Case Shell and Live WebDashboard UI

  Scenario: Rendering use-case adaptive navigation shell on desktop and mobile form factors
    Given a NotebookBridgeUniversalApp instance configured for "DESKTOP" form factor
    When the Flet page layout is mounted on a real control tree
    Then the navigation shell should expose "SIDE_DRAWER" with 3 primary use cases and Settings & Tools menu
    When the form factor is configured as "MOBILE" and mounted
    Then the navigation shell should expose "BOTTOM_NAV_BAR" with 3 primary use cases and Settings & Tools menu

  Scenario: Navigating across primary use-case destinations and Settings & Tools views
    Given a mounted NotebookBridgeUniversalApp instance with real Flet control trees
    When the user navigates sequentially across "Import, Process & Export", "Compact a Notebook", "Merge Notebooks", and "Settings & Tools"
    Then each view should render interactive controls and zero placeholder "View:" stubs
    And navigating to retired "Audio Studio" should raise ValueError

  Scenario: Launching WebDashboard via CLI subcommand and Settings & Tools view
    Given the NotebookBridge CLI parser and mounted Settings & Tools view
    When inspecting CLI subcommands for "web-dashboard" and "gui" web flags
    Then the CLI parser should accept "web-dashboard" with host and port options and "gui --web"
    And clicking the WebDashboard launcher button in Settings & Tools should start or report the active dashboard URL

  Scenario: WebDashboard HTML page renders live WebSocket status, metrics, and NotebookBridge version
    Given a running WebDashboard ASGI application with EventHub and SystemMetricsCollector
    When requesting "GET" "/" and "GET" "/api/v1/status"
    Then the HTML response should contain "NotebookBridge Web Dashboard", the live package version, and WebSocket scripts for "/ws/status" and "/ws/metrics"

  Scenario: PyInstaller packaging hiddenimports exclude superseded desktop_app module and retired audio_studio
    Given the PyInstaller spec generator in packaging utilities and repository spec file
    When generating the PyInstaller spec content
    Then hiddenimports should exclude "notebookbridge.gui.desktop_app" and "notebookbridge.gui.workspaces.audio_studio"
    And hiddenimports should include "notebookbridge.gui.universal_app", "notebookbridge.gui.web_dashboard", "uvicorn", and "flet_web"
