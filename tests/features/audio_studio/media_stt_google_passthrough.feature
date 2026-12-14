Feature: 26.6 Real $0.00 Audio/Video STT Fallback & NotebookLM Native Media Passthrough

  Scenario: Transcribing audio without native captions via local faster-whisper fallback at zero API cost
    Given an audio file lacking native captions and a FasterWhisperSTTEngine adapter using local transcription
    When processing the media URL through AudioSTTFallbackPipeline
    Then it should transcribe the audio locally at zero API cost without returning bracketed placeholder text

  Scenario: Delegating YouTube or audio source directly to NotebookLM native transcription when passthrough is enabled
    Given a media URL without native captions and AudioSTTFallbackPipeline configured with NotebookLM native media passthrough
    When processing the media URL with passthrough enabled
    Then PlaywrightNotebookLMGateway.upload_media_source should delegate the media source to NotebookLM native transcription

  Scenario: Reporting actionable error when neither local STT model nor passthrough target is available
    Given an audio URL lacking native captions and no available local STT engine or passthrough gateway
    When processing the media URL through AudioSTTFallbackPipeline
    Then MediaExtractionError should be raised with actionable guidance to install faster-whisper or enable NotebookLM passthrough
