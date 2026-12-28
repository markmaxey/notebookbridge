Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine

  Scenario: Registering monitored sources with polling schedule in persistent watchlist
    Given an AtomicWatchlistRepository backed by a temporary watchlist file
    When registering a web URL and a local directory with polling intervals in WatchlistMonitorService
    Then both watchlist entries should persist across repository reloads with valid intervals and default enabled state

  Scenario: Detecting modified content at an existing URL instead of skipping as duplicate
    Given an IngestionState containing a previously synced source URL with an older content hash
    When DeduplicationService checks a SourceDocument from the same URL with updated content under allow_url_update=True
    Then classify_source_change should return MODIFIED and is_duplicate with allow_url_update=True should return False
    And legacy is_duplicate without allow_url_update should preserve backward-compatible True behavior

  Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks
    Given a registered watchlist URL with stored ETag and baseline SHA-256 content hash
    When WatchlistMonitorService polls the URL and receives HTTP 304 Not Modified or matching payload hash
    Then the source should be classified as UNCHANGED and skipped without generating delta uploads

  Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources
    Given a WatchlistMonitorService wired to TrayScheduler with a changed monitored source
    When TrayScheduler triggers a monitoring cycle via trigger_now or scheduled tick
    Then WatchlistMonitorService should update the entry baseline hash and record the change cycle without blocking

  Scenario: Local watchlist collector ignores hostile filesystem junk and symlink escapes
    Given a hostile filesystem corpus directory for watchlist monitoring
    When watchlist local file collection scans the hostile filesystem corpus
    Then __MACOSX, AppleDouble files, and external symlink targets are excluded while valid control files remain
