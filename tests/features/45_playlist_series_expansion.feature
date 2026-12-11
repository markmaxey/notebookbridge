Feature: Playlist and Series Bulk Ingestion Expansion
  As a content ingestion pipeline
  I want to expand YouTube playlists, Apple Podcast feeds, and Vimeo showcases into queued episode items
  So that entire series can be ingested in bulk automatically

  Scenario: Expanding YouTube playlist URL into queued video batch
    Given a YouTube playlist URL "https://www.youtube.com/playlist?list=PL123456789"
    When expanding the playlist into individual video URLs
    Then it should return a queued list of video URLs contained in the playlist

  Scenario: Expanding Apple Podcast show feed into episode batch queue
    Given an Apple Podcast show URL "https://podcasts.apple.com/us/podcast/example-show/id987654321"
    When expanding the podcast show feed into episode items
    Then it should return a list of episode items for all published show episodes

  Scenario: Expanding Vimeo showcase URL into video list queue
    Given a Vimeo showcase URL "https://vimeo.com/showcase/12345"
    When expanding the showcase into individual video items
    Then it should return a queued list of video URLs for all videos in the showcase

  Scenario: Enforcing maximum episode cap during series expansion
    Given a podcast show feed containing 100 episodes and max episode cap set to 10
    When expanding the series feed with the max episode cap
    Then the resulting queue should contain exactly 10 episodes
