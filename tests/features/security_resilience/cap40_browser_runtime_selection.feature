@planned @cap40 @feature_40_3 @security_resilience
Feature: Windows Default Browser Detection and Non-Automated Sign-In
  As a NotebookBridge user signing in to Google NotebookLM or cloud providers
  I want the app to launch my default OS browser without Playwright automation flags
  So that Google Sign-In succeeds reliably and cancelling leaves no orphaned browser locks

  Scenario: Detect Windows UserChoice default HTTPS browser with preferred_browser override
    Given mocked Windows HKCU UserChoice ProgId values for ChromeHTML, MSEdgeHTM, and FirefoxURL
    When detect_os_default_browser resolves the channel order with preferred_browser set to auto
    Then ChromeHTML selects chrome before msedge
    And MSEdgeHTM selects msedge before chrome
    And unknown or non-Chromium ProgIds fall back safely to chrome then msedge
    And setting preferred_browser to chrome or msedge overrides the OS default and persists to config.json

  Scenario: Strip Linux-only sandbox launch flags on Windows and macOS
    Given build_default_launch_args is called for win32, darwin, and linux platforms
    Then win32 and darwin exclude --disable-setuid-sandbox and --no-sandbox
    And linux retains the Linux sandbox compatibility flags in both browser_runtime and dynamic_scraper

  Scenario: Launch non-automated system browser subprocess with single-flight guard and clean cleanup
    Given the user clicks Sign In in Settings -> Connections
    When a second Sign In click occurs across Settings, Compact, or Merge while authentication is active
    Then the duplicate launch is blocked by the single-flight _is_authenticating guard
    And interactive sign-in uses subprocess.Popen with a dedicated --user-data-dir and no automation flags
    And clicking Cancel, hitting Timeout, or shutting down terminates the browser process and cleans stale locks
    And clicking Disconnect prompts for confirmation before clearing provider auth state

  Scenario: Validate destination preferences and label AnythingLLM API keys accurately
    Given the user edits vault or backup paths and AnythingLLM endpoint URL in Step 3 preferences
    When the user clicks Save destination preferences with blank or malformed values
    Then inline validation errors prevent saving invalid URLs or paths
    And the UI clearly labels the AnythingLLM API key as session-only unless stored in the OS keyring

  Scenario: Windows fallback order prefers chrome over msedge when UserChoice detection misses
    Given a win32 host with both Chrome and Edge installed and missing UserChoice ProgId
    When detect_available_runtime resolves the fallback runtime
    Then chrome is selected before msedge and Edge is used only when Chrome is absent

  Scenario: BrowserRuntimeResolver honors UserChoice default browser and GUI sign-in launches un-automated browser
    Given a win32 BrowserRuntimeResolver with both Chrome and Edge installed and UserChoice ProgId values
    When detect_available_runtime resolves channels and SettingsToolsView triggers provider sign-in
    Then ChromeHTML selects system_chrome and MSEdgeHTM selects system_edge with preferred_browser override
    And GUI provider sign-in invokes launch_system_browser_signin instead of Playwright authenticate_browser_provider
