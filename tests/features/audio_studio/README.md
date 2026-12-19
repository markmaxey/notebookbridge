# Gherkin Features: `audio_studio`

Audio overview generation, local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) STT fallback, Google passthrough, audio downloading, and citation lineage.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["audio_studio"]
    Dom --> F0["audio_downloader.feature"]
    Dom --> F1["audio_stt_fallback.feature"]
    Dom --> F2["audio_studio.feature"]
    Dom --> F3["citation_lineage.feature"]
    Dom --> F4["media_stt_google_passthrough.feature"]
    Dom --> F5["media_transcripts.feature"]
    Dom --> F6["media_browse_and_transcription_waterfall.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [audio_downloader.feature](audio_downloader.feature) | Feature 14.2 Multimodal Studio Audio & Transcript Downloader | 1 | Capability 14 (14.2), Capability 14 (14.2) | [test_audio_downloader.py](../../step_defs/audio_studio/test_audio_downloader.py) |
| [audio_stt_fallback.feature](audio_stt_fallback.feature) | Audio Downloading and Local Speech-to-Text Fallback Engine | 4 | Capability 15 (15.4), Capability 15 (15.4) | [test_audio_stt_fallback.py](../../step_defs/audio_studio/test_audio_stt_fallback.py) |
| [audio_studio.feature](audio_studio.feature) | Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter | 2 | Capability 14 (14.1), Capability 14 (14.1) | [test_audio_studio.py](../../step_defs/audio_studio/test_audio_studio.py) |
| [citation_lineage.feature](citation_lineage.feature) | Feature 14.3 Source Lineage & Citation Verification Graph | 1 | Capability 14 (14.3), Capability 14 (14.3) | [test_citation_lineage.py](../../step_defs/audio_studio/test_citation_lineage.py) |
| [media_stt_google_passthrough.feature](media_stt_google_passthrough.feature) | 26.6 Real $0.00 Audio/Video STT Fallback & NotebookLM Native Media Passthrough | 3 | Capability 26 (26.6), Capability 26 (26.6) | [test_media_stt_google_passthrough.py](../../step_defs/audio_studio/test_media_stt_google_passthrough.py) |
| [media_transcripts.feature](media_transcripts.feature) | Media Transcript Extraction | 4 | Capability 6 (6.x) | [test_media_transcripts.py](../../step_defs/audio_studio/test_media_transcripts.py) |
| [media_browse_and_transcription_waterfall.feature](media_browse_and_transcription_waterfall.feature) | Zero-Key Media Browse, Playlist Expansion & Google-Preferred Transcription Waterfall | 2 | Capability 39 (39.3) — Planned | *Planned (Stage D)* |
