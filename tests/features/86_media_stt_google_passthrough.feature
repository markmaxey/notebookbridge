Feature: 26.6 Real $0.00 Audio/Video STT Fallback & NotebookLM Native Media Passthrough

  Scenario: Transcribing audio without native captions via local faster-whisper fallback at zero API cost
    Given an audio file lacking native captions and a FasterWhisperSTTEngine adapter using local transcription
    When processing the media URL through AudioSTTFallbackPipeline
    Then it should transcribe the audio locally at zero API cost without returning bracketed placeholder text
