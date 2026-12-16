Feature: 25.7 Playwright Rendered-UI E2E Verification Suite

  @gui_e2e
  Scenario: Navigating all primary destinations and submitting interactive forms in rendered Flet web UI (desktop viewport)
    Given a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port
    When a Playwright Chromium browser at 1280x800 viewport navigates all primary destinations and submits Setup forms
    Then all primary destinations should render in the live browser DOM and reflect updated form state

  @gui_e2e
  Scenario: Navigating adaptive bottom navigation bar and toggling source checklist in rendered Flet web UI (mobile viewport)
    Given a live Flet web server running NotebookBridgeUniversalApp in mobile layout on an ephemeral localhost port
    When a Playwright Chromium browser at 390x844 mobile viewport taps bottom navigation items and toggles a candidate checklist item
    Then the rendered DOM should update active destination content and selected candidate count

  @gui_e2e
  Scenario: Verifying live WebSocket status, metrics, and event feed updates in rendered WebDashboard browser UI
    Given a live uvicorn WebDashboard server on an ephemeral localhost port
    When a Playwright Chromium browser loads the WebDashboard root page and emits a pipeline event
    Then the live DOM should display "NotebookBridge Web Dashboard", active WebSocket metrics, and the emitted event in the event feed
