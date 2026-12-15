Feature: 30.3 Cross-Platform, WSL and Windows Resilience Hardening

  Scenario: Selecting OS-native Playwright profile directories with legacy fallback
    Given Windows, macOS, and Linux environment configurations
    When resolve_default_playwright_profile_dir is invoked
    Then each OS resolves its native app data directory while preserving existing legacy profile folders

  Scenario: Falling back to web GUI mode automatically on WSL or headless displays
    Given a Linux or WSL environment without DISPLAY or WAYLAND_DISPLAY set
    When the Universal GUI launcher is invoked in default mode
    Then it automatically switches to web browser view instead of crashing

  Scenario: Terminating child process trees on Windows subprocess timeout
    Given a guarded Windows subprocess invocation that exceeds its timeout
    When SubprocessGuard handles the timeout
    Then it invokes tree termination for the process PID and raises a domain timeout error

  Scenario: Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths
    Given a Windows environment with Tesseract installed in Program Files and backslash source paths
    When OCREngineAdapter and IngestionState initialize
    Then Tesseract is discovered automatically and source_id paths normalize consistently
