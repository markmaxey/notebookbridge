Feature: Media Transcript Extraction
  As a NotebookLM content processor
  I want to extract transcripts from YouTube video URLs and podcast RSS feeds
  So that audio/video content can be ingested into the knowledge base

  Scenario: Extracting YouTube video ID from standard YouTube URLs
    Given a YouTube video URL "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    When extracting the YouTube video ID
    Then the video ID should be "dQw4w9WgXcQ"

  Scenario: Extracting YouTube video ID from short YouTube URLs
    Given a YouTube video URL "https://youtu.be/dQw4w9WgXcQ"
    When extracting the YouTube video ID
    Then the video ID should be "dQw4w9WgXcQ"

  Scenario: Handling transcript extraction when YouTube captions are missing or invalid URL
    Given an invalid YouTube video URL "https://example.com/not_youtube"
    When extracting the YouTube transcript
    Then the result should indicate transcript unavailable

  Scenario: Extracting podcast RSS XML feed items with transcripts
    Given a podcast RSS XML feed content with episode details and transcripts
    When extracting transcripts from the podcast RSS feed
    Then it should return a list of episode items containing title, enclosure URL, and transcript text
