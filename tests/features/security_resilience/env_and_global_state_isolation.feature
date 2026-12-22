Feature: Process-level environment and global-state isolation
  As a NotebookBridge maintainer
  I want environment variable mutations and global runtime state to be isolated
  So that neither production flows nor pytest runs leak state across boundaries

  Scenario: PLAYWRIGHT_BROWSERS_PATH is restored after resolve_browsers_dir mutation
    Given an initial PLAYWRIGHT_BROWSERS_PATH state outside any _MEIPASS folder
    When the conftest isolation fixture wraps a resolve_browsers_dir call
    Then PLAYWRIGHT_BROWSERS_PATH matches its original state after teardown

  Scenario: install_playwright_chromium passes an isolated environment copy to the command runner
    Given a BrowserRuntimeResolver with a pinned PLAYWRIGHT_BROWSERS_PATH outside _MEIPASS
    When install_playwright_chromium invokes a command runner that mutates its env argument
    Then os.environ retains the pinned PLAYWRIGHT_BROWSERS_PATH unchanged

  Scenario: run_universal_app restores FLET_FORCE_WEB_SERVER on success and failure
    Given a stubbed Flet runner and a headless web launch without open_browser
    When run_universal_app executes both normally and while raising RuntimeError
    Then FLET_FORCE_WEB_SERVER is restored to its prior value or removed

  Scenario: should_fallback_to_web_gui honors injected env without reading or mutating os.environ
    Given an empty injected env mapping on Linux and a populated DISPLAY in os.environ
    When should_fallback_to_web_gui is evaluated with the injected env
    Then it returns True and leaves os.environ unmodified

  Scenario: Production package avoids un-scoped cwd, putenv, unsetenv, and root logging handlers
    Given all Python modules under src/notebookbridge
    When they are scanned for os.chdir, os.putenv, os.unsetenv, and logging addHandler calls
    Then no un-scoped process-global mutation calls exist
