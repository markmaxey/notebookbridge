# Pre-Mortem Fragility Audit: Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter

**Date:** 2026-12-10
**Feature:** 14.1 Audio Overview Generation & Custom Host Profile Adapter
**Parent Capability:** Capability 14 (Audio Overview & Multimodal Studio Generation)

---

## 1. System Context & Target Modules
Feature 14.1 introduces programmatic trigger capability for Google NotebookLM's Audio Overview feature with customizable host focus prompts and length parameters.

### Modules Touched & Extended:
- [src/notebooklm/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py) (New Domain Models: `HostProfile`, `AudioOverviewRequest`, `AudioOverviewStatus`)
- [src/notebooklm/services/audio_studio_service.py](../../../src/notebookbridge/services/audio_studio_service.py) (New Domain Service: `AudioStudioService`)
- [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (Gateway Extension: UI selectors for triggering audio generation and setting host prompts)
- [tests/features/layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature) (Gherkin BDD Acceptance Test Suite)
- [tests/step_defs/test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py) (pytest-bdd step definitions)

---

## 2. Identified Fragility Risks & Mitigations

### Risk 1: Playwright Dynamic UI Selector Drift (Severity: High)
- **Risk**: Google NotebookLM UI updates may alter CSS/XPath selectors for the "Generate Audio", "Customize", and "Host Prompt" form elements.
- **Mitigation**: Implement multi-selector fallback strategy in [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) using `page.get_by_role` and `page.get_by_text` combined with `tenacity` retry backoff.

### Risk 2: Unpredictable Asynchronous Audio Generation Durations (Severity: Medium)
- **Risk**: Generating an Audio Overview takes between 30 seconds and several minutes. Fixed timeouts will cause premature pipeline test failures.
- **Mitigation**: Implement configurable polling loop in `AudioStudioService` with `tenacity` exponential retry and integrate with `ResumableSessionCheckpointEngine` ([session_recovery.py](../../../src/notebookbridge/services/session_recovery.py)) to track in-flight audio generation state.

### Risk 3: Zero-PII Prompt Logging Guard (Severity: Medium)
- **Risk**: User-defined `PodcastHostProfile` custom focus prompts might contain sensitive user context or personal notes.
- **Mitigation**: Route log messages through [validation.py](../../../src/notebookbridge/services/validation.py) / `diagnostics.py` sanitization filters to ensure custom prompts are scrubbed before debug log output.

---

## 3. Hardening Checklist for EGM Design Spec
- [x] Multi-selector fallback for Playwright UI interactions
- [x] Exponential backoff polling loop with configurable max wait timeout
- [x] Integration with [session_recovery.py](../../../src/notebookbridge/services/session_recovery.py) for atomic state persistence
- [x] Strict `ty check` type hint compliance on `HostProfile` and `AudioOverviewRequest`
- [x] Full executable Gherkin feature coverage in [tests/features/layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature)
