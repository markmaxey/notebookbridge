Feature: 25.7a GUI E2E Harness Preflight Policy and Ephemeral Subprocess Lifecycle

  Scenario: Preflight fails explicitly when -m gui_e2e is requested and Chromium launch fails
    Given the E2E GUI conftest module and a failing Chromium launch probe
    When check_chromium_e2e_readiness runs with CI "true" and marker expression "gui_e2e"
    Then preflight should fail pytest with diagnostic mentioning "libatomic.so.1" and "uv run playwright install --with-deps chromium"

  Scenario: Preflight fails explicitly when -m gui_e2e is requested and Chromium launch fails
    Given the E2E GUI conftest module and a failing Chromium launch probe
    When check_chromium_e2e_readiness runs with CI "" and marker expression "gui_e2e"
    Then preflight should fail pytest with diagnostic mentioning "libatomic.so.1" and "uv run playwright install --with-deps chromium"

  Scenario: Preflight skips cleanly locally when non-gui_e2e and Chromium launch fails
    Given the E2E GUI conftest module and a failing Chromium launch probe
    When check_chromium_e2e_readiness runs with CI "" and marker expression ""
    Then preflight should skip pytest with diagnostic mentioning "libatomic.so.1" and "uv run playwright install --with-deps chromium"
    When check_chromium_e2e_readiness runs with CI "" and marker expression "not gui_e2e"
    Then preflight should skip pytest with diagnostic mentioning "libatomic.so.1" and "uv run playwright install --with-deps chromium"

  Scenario: Preflight succeeds when Chromium launch probe passes
    Given the E2E GUI conftest module and a succeeding Chromium launch probe
    When check_chromium_e2e_readiness runs with CI "true" and marker expression "gui_e2e"
    Then preflight should pass without skipping or failing

  Scenario: Ephemeral Flet web and WebDashboard CLI subprocesses serve HTTP 200 and terminate cleanly
    Given the E2E GUI conftest module with ephemeral port allocator
    When launching real "gui --web --no-browser" and "web-dashboard --no-browser" subprocesses
    Then both subprocesses should serve HTTP 200 on "/" and WebDashboard should serve HTTP 200 on "/health"
    And terminating both subprocesses should stop all child processes cleanly

  Scenario: Desktop NavigationDrawer selection closes the drawer on a running Session loop
    Given a desktop NotebookBridgeUniversalApp mounted on a real running Flet Session loop
    When the NavigationDrawer emits a change event to index 1
    Then the active view should switch to "Sources & Discovery" and close_drawer should run
