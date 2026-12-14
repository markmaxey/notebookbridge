Feature: Feature 14.2 Multimodal Studio Audio & Transcript Downloader
  As a NotebookBridge user or automated pipeline
  I want to download generated Audio Overviews and transcripts from NotebookLM
  So that I can archive media assets locally and inspect podcast transcripts.

  Scenario: Download generated studio audio and synchronized transcript files
    Given a completed Audio Overview artifact handle for notebook "Bible Research"
    When the system requests audio asset and transcript download to target directory "archive/audio"
    Then the audio file is saved atomically with extension ".mp3"
    And the synchronized transcript is saved as a structured JSON transcript file
    And the download result returns paths to both audio and transcript local files
