Feature: 57.1 Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection

  Scenario: Interactively selecting specific playlist videos via CLI interactive menu
    Given a YouTube playlist URL with multiple videos
    When requesting interactive video selection mode
    Then it should present a selectable item menu and queue only the selected videos

  Scenario: Filtering podcast show episodes using declarative date and episode number rules
    Given a Podcast RSS show feed URL
    When applying episode filtering rules with max_items and date bounds
    Then it should expand only the matching subset of episodes into the ingestion queue

  Scenario: Running live acceptance tests against public YouTube playlist and Podcast RSS feeds
    Given a live acceptance test environment with media feed ingestion enabled
    When running live media acceptance tests against public test feeds
    Then all media items should be expanded, transcribed, and validated cleanly
