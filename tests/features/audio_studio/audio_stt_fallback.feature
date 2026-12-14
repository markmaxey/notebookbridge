Feature: Audio Downloading and Local Speech-to-Text Fallback Engine
  As an audio/video processing pipeline
  I want to download media audio files and transcribe them using local STT when native transcripts are missing
  So that uncaptioned media can still be fully ingested into target notebooks

  Scenario: Triggering audio download and speech-to-text transcription when native transcript is missing
    Given a podcast episode URL without a pre-existing native transcript
    When processing the media item through the audio fallback pipeline
    Then it should download the audio file to downloads directory and generate a text transcript via local STT

  Scenario: Reusing cached transcript when audio file was previously transcribed
    Given a previously downloaded and transcribed audio file in downloads directory
    When processing the media item again
    Then it should reuse the cached transcript without re-downloading or re-transcribing audio

  Scenario: Reporting error when audio download fails or media is unaccessible
    Given an unaccessible audio media URL
    When attempting audio download and transcription fallback
    Then it should report an extraction error and log failure details

  Scenario: Downloading audio cleanly from localhost URL when ephemeral port contains 404
    Given a localhost podcast episode URL on ephemeral port 34043
    When processing the media item through the audio fallback pipeline
    Then it should download the audio file to downloads directory and generate a text transcript via local STT
