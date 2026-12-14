# Pre-Mortem Fragility Audit: Feature 14.2 Multimodal Studio Audio & Transcript Downloader

**Date:** 2026-12-10
**Feature:** 14.2 Multimodal Studio Audio & Transcript Downloader
**Parent Capability:** Capability 14 (Audio Overview & Multimodal Studio Generation)

---

## 1. System Context & Target Modules
Feature 14.2 downloads generated audio overview assets (MP3/WAV) and synchronized transcript text files from Google NotebookLM into structured local archives.

### Modules Touched & Extended:
- [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py) (Extended with `AudioDownloadArtifact`, `TranscriptSegment` dataclasses)
- [src/notebooklm/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) (New Service: `AudioDownloaderService`)
- [tests/features/layer14_2_audio_downloader.feature](../../../tests/features/layer14_2_audio_downloader.feature) (Gherkin BDD Acceptance Test Suite)
- [tests/step_defs/test_layer14_2_audio_downloader.py](../../../tests/step_defs/test_layer14_2_audio_downloader.py) (pytest-bdd step definitions)

---

## 2. Identified Fragility Risks & Mitigations

### Risk 1: Interrupted Audio Downloads & Partial Asset Corruption (Severity: High)
- **Risk**: Large MP3/WAV downloads may be interrupted due to network drops or browser download timeouts.
- **Mitigation**: Use atomic file write patterns (`.part` temporary files) and verify content length before renaming to target filenames.

### Risk 2: Transcript Format Schema Variations (Severity: Medium)
- **Risk**: NotebookLM transcript exports may provide JSON, VTT, or plain text formats.
- **Mitigation**: Implement flexible transcript parser supporting time-coded JSON, VTT, and raw text formats.

### Risk 3: Archive Path Traversal & File Overwrite Safeguards (Severity: Medium)
- **Risk**: Malicious or malformed notebook IDs could attempt path traversal when saving files.
- **Mitigation**: Sanitize target directory paths using `pathlib` and [validation.py](../../../src/notebookbridge/services/validation.py) file path sanitizers.

---

## 3. Hardening Checklist for EGM Design Spec
- [x] Atomic file writes for audio asset downloads (`.part` -> `.mp3`)
- [x] Multi-format transcript parsing (JSON/VTT/Text)
- [x] Path sanitization and traversal prevention
- [x] Strict `ty check` type hint compliance
- [x] Executable Gherkin feature coverage in [tests/features/layer14_2_audio_downloader.feature](../../../tests/features/layer14_2_audio_downloader.feature)
