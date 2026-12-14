# Step Definitions: `audio_studio`

Audio overview generation, local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) STT fallback, Google passthrough, audio downloading, and citation lineage.

## Files

| File | Bound Gherkin Feature |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [test_audio_downloader.py](test_audio_downloader.py) | [audio_downloader.feature](../../features/audio_studio/audio_downloader.feature) |
| [test_audio_stt_fallback.py](test_audio_stt_fallback.py) | [audio_stt_fallback.feature](../../features/audio_studio/audio_stt_fallback.feature) |
| [test_audio_studio.py](test_audio_studio.py) | [audio_studio.feature](../../features/audio_studio/audio_studio.feature) |
| [test_citation_lineage.py](test_citation_lineage.py) | [citation_lineage.feature](../../features/audio_studio/citation_lineage.feature) |
| [test_media_stt_google_passthrough.py](test_media_stt_google_passthrough.py) | [media_stt_google_passthrough.feature](../../features/audio_studio/media_stt_google_passthrough.feature) |
| [test_media_transcripts.py](test_media_transcripts.py) | [media_transcripts.feature](../../features/audio_studio/media_transcripts.feature) |
