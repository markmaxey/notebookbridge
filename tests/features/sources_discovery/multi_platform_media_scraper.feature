Feature: Multi-Platform Media Extractor (Apple Podcasts, YouTube, Vimeo)
  As a content processor
  I want to extract media metadata and native transcripts from Apple Podcasts, YouTube, and Vimeo
  So that video and podcast text content can be ingested into target notebooks directly

  Scenario: Extracting episode metadata and transcript from Apple Podcast URL or RSS feed
    Given an Apple Podcast episode URL "https://podcasts.apple.com/us/podcast/example-episode/id123456789"
    When extracting episode details and native transcript
    Then it should return episode title, show name, media URL, and transcript text

  Scenario: Extracting WebVTT caption track from Vimeo video URL
    Given a Vimeo video URL "https://vimeo.com/123456789" with WebVTT caption track
    When extracting captions from Vimeo media provider
    Then it should return the extracted WebVTT transcript text without downloading audio

  Scenario: Extracting WebVTT caption track from Vimeo showcase playlist
    Given a Vimeo showcase URL "https://vimeo.com/showcase/9876543" containing video items
    When extracting captions across the showcase videos
    Then it should return transcripts for all videos with available WebVTT tracks

  Scenario: Extracting native captions from YouTube video URL
    Given a YouTube video URL "https://www.youtube.com/watch?v=dQw4w9WgXcQ" with uploaded captions
    When extracting YouTube video transcript
    Then it should return the YouTube video caption transcript directly
