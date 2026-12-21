Feature: Persistence error handling, watchlist filename isolation, and browser env scoping

  Scenario: resolve_browsers_dir does not mutate PLAYWRIGHT_BROWSERS_PATH globally
    Given PLAYWRIGHT_BROWSERS_PATH is unset, blank, or inside _MEIPASS
    When resolve_browsers_dir is invoked for each case
    Then PLAYWRIGHT_BROWSERS_PATH remains unchanged in os.environ
    And each resolved path points to the persistent cache directory outside _MEIPASS

  Scenario: launch_persistent_context scopes PLAYWRIGHT_BROWSERS_PATH and restores it
    Given a BrowserRuntimeResolver with a cached Chromium directory
    When launch_persistent_context succeeds and also fails with a prior unset or custom env
    Then PLAYWRIGHT_BROWSERS_PATH equals the resolved cache dir during launch
    And PLAYWRIGHT_BROWSERS_PATH is restored to its prior value or absent after launch

  Scenario: AtomicJsonStateRepository.load distinguishes missing files from I/O and encoding errors
    Given an AtomicJsonStateRepository targeting a temp state file
    When loading missing, PermissionError, EIO, and binary-garbage state files
    Then missing returns an empty IngestionState
    And PermissionError, EIO, and binary garbage each raise StateError

  Scenario: JsonStateRepository.load distinguishes missing files from I/O and encoding errors
    Given a JsonStateRepository targeting a temp state file
    When loading missing, PermissionError, EIO, and binary-garbage state files
    Then missing returns an empty IngestionState
    And PermissionError, EIO, and binary garbage each raise StateError

  Scenario: JsonStateRepository.save calls flush and fsync and suppresses cleanup OSError
    Given a JsonStateRepository targeting a temp state file
    When saving succeeds and when replace fails alongside a failing temp unlink
    Then successful save flushes and fsyncs the temp file before replace
    And failing save still propagates the replace error despite temp unlink OSError

  Scenario: AtomicWatchlistRepository avoids snapshot filename collisions for punctuation variants
    Given an AtomicWatchlistRepository targeting a temp directory
    When distinct baselines are saved for "a/b", "a:b", "a b", and "a_b"
    Then each entry maps to a distinct snapshot file on disk
    And loading each baseline returns its own exact content

  Scenario: AtomicWatchlistRepository uses atomic_replace_with_retry for entries and baselines
    Given an AtomicWatchlistRepository targeting a temp directory
    When Path.replace fails once with PermissionError during save_entries and save_baseline
    Then both operations retry and succeed cleanly
