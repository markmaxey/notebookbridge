Feature: 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps

  Scenario: ParallelExtractor executes batch parsing cleanly under multiprocessing spawn context
    Given a ParallelExtractor configured with use_process_pool True and mp_start_method "spawn"
    When processing a mixed valid and malformed payload batch
    Then all valid payloads parse cleanly and malformed payloads are quarantined without pickling errors
    And configuring an unsupported mp_start_method raises ValidationError

  Scenario: Symlinked temporary directory paths simulate macOS /private/var resolution parity
    Given a symlinked temporary root simulating macOS /var to /private/var resolution
    When initializing GuiWorkspaceState, AtomicJsonStateRepository, and PlaywrightNotebookLMGateway across the symlink
    Then resolved state and profile paths match their canonical targets consistently

  Scenario: Mocked darwin and win32 platform branches produce valid diagnostics, regex, and installer outputs
    Given mocked sys.platform and os.name values for darwin and win32
    When generating desktop installer configs, platform regex matchers, and environment diagnostics
    Then each platform branch produces valid target artifacts without raising platform errors

  Scenario: Simulated darwin branches cover RAM units, file manager reveal, headless guard, and APFS collisions
    Given a mocked darwin runtime environment without psutil
    When invoking RAM metrics fallback, file manager reveal, headless fallback detection, and case collision check
    Then darwin uses byte divisor for ru_maxrss, invokes open, skips Linux headless fallback, and flags case collisions

  @gui_e2e
  Scenario: Playwright Chromium renders all desktop and mobile viewports without horizontal overflow
    Given a live Flet web server running NotebookBridgeUniversalApp for viewport sweeps
    When Playwright Chromium opens desktop viewports 1280x800 and 1440x900 and mobile viewports 375x667, 390x844, and 412x915
    Then each viewport renders Setup & Preferences with visible navigation controls and zero horizontal overflow
