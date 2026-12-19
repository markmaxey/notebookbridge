Feature: Fast --onedir Installers, Lazy Imports & System-Browser JIT Auth
  As a non-technical desktop user
  I want NotebookBridge to launch rapidly from a standalone --onedir installer without single-file extraction or missing browser binary crashes
  So that I can start gathering sources immediately and sign into Google or cloud providers smoothly

  Scenario: Launch standalone desktop installer package via lazy imports without single-file extraction
    Given a built --onedir NotebookBridge bundle with bundled docs and deferred heavy imports
    When the user invokes "notebookbridge --help" and "notebookbridge gui --smoke-check" from a clean directory
    Then the CLI help exits in under 1.5 seconds and GUI smoke exits in under 3.0 seconds
    And HelpLinker resolves local documentation inside the bundled docs directory without _MEI single-file extraction

  Scenario: Authenticate Google and cloud providers JIT using system Edge or Chrome with persistent Chromium cache fallback
    Given a fresh environment without pre-installed Playwright browsers inside _MEIPASS
    When BrowserRuntimeResolver detects an installed system Edge or Chrome channel or downloads Playwright Chromium to platformdirs cache
    Then AuthSessionManager launches a headed persistent context outside temporary extraction folders
    And canceling or closing the login window retains staged inputs and surfaces a JIT fallback notice
