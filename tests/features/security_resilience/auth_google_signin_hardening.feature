@fix @security_resilience @auth_google_signin
Feature: Hardened Google NotebookLM Browser Sign-In
  As a NotebookBridge user signing in to Google NotebookLM
  I want interactive authentication to use a normal un-automated browser and clear error reporting
  So that Google Sign-In is not blocked as an insecure automated browser

  Scenario: Harden persistent Playwright context args and fall back to standard cache
    Given a BrowserRuntimeResolver with an empty managed cache and a populated standard ms-playwright cache
    When resolve_browsers_dir and launch_persistent_context are called
    Then resolve_browsers_dir falls back to the standard ms-playwright cache directory
    And launch_persistent_context omits --enable-automation and adds --disable-blink-features=AutomationControlled

  Scenario: Launch an un-automated browser subprocess with dedicated profile directory
    Given a BrowserRuntimeResolver detecting a Chrome executable
    When launch_unautomated_browser is called for NotebookLM
    Then subprocess.Popen receives the browser binary, --user-data-dir, and URL with no automation flags

  Scenario: Surface clean cancellation and redirect errors during authenticate
    Given PlaywrightNotebookLMGateway instances simulating closed page and unauthenticated redirects
    When authenticate is invoked on each gateway
    Then closing the browser yields a clean cancellation ValidationError
    And redirecting to accounts.google.com or trynow yields an unauthenticated ValidationError

  Scenario: Interactive authenticate override launches un-automated browser when gateway defaults to headless
    Given a headless PlaywrightNotebookLMGateway with a runtime resolver spy and stale profile lock
    When authenticate is invoked with headless=False
    Then stale profile locks are cleared and launch_unautomated_browser is invoked

  Scenario: 1-Click Re-Auth requests interactive sign-in and suppresses bug-report banner on incomplete sign-in
    Given a NotebookBridgeUniversalApp mounted with a gateway that rejects headless auth or returns incomplete sign-in
    When the user triggers 1-Click Re-Auth and sign-in is incomplete or cancelled
    Then authenticate receives headless=False, auth_required stays active, last_error stays cleared, and non-auth errors still report
