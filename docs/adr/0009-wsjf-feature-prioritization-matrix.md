# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`38` (`v1.0.0`–`v3.10.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

### Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA (Implemented)
*Depends on Cap 38.*
- **Capability AC:** *Non-technical users launch the standalone app in ~2–3s without missing-browser errors, gather/preview local, OneDrive, bookmark, URL, media, and connected-app sources through single-select JIT flows with transparent fallback notices, operate all 5 views without stuck modals or jargon, and verify every workflow via click-every-action GUI/CLI parity and visual QA gates.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **39.5** Behavioral GUI/CLI Parity & Visual QA Gate | Click-every-CTA [Playwright](https://playwright.dev) journeys, negative/modal invariants, frozen-binary probe & `1280x720` AI visual audit | [gui_behavioral_parity_and_visual_qa.feature](../../tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature) | 9 | 2 | **4.50** | Implemented |
| 2 | **39.1** Fast Installer & System-Browser JIT Auth | `--onedir` installers, lazy imports, system Edge/Chrome `channel=` + persistent Chromium cache & unblock docs | [fast_installer_and_system_browser_auth.feature](../../tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature) | 10 | 3 | **3.33** | Implemented |
| 3 | **39.2** Single-Select Sources, OneDrive & Crawls | Single-select panel, `Select Files`/auto-scan, OneDrive/OCR, hierarchical Depth-0 bookmarks & background `URL` crawls | [wizard_source_gathering_and_crawls.feature](../../tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature) | 10 | 3 | **3.33** | Implemented |
| 4 | **39.4** Origin-Tree Preview, All-View Polish & Help | Collapsible origin tree + preview pane, unified modals, Step 2 cleanup, 5-view async locks, `(i)` tips & `Help` docs | [gui_staged_tree_and_all_view_polish.feature](../../tests/features/e2e/gui_staged_tree_and_all_view_polish.feature) | 10 | 3 | **3.33** | Implemented |
| 5 | **39.3** Media Search, Playlists & Transcription Waterfall | Zero-key YouTube/Vimeo/Podcast browse, 1 source/video, description+transcript, Google-preferred waterfall & JIT notices | [media_browse_and_transcription_waterfall.feature](../../tests/features/audio_studio/media_browse_and_transcription_waterfall.feature) | 9 | 3 | **3.00** | Implemented |

#### Gherkin Traceability Matrix
- **Feature 39.1:** [fast_installer_and_system_browser_auth.feature](../../tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature)
  - `Scenario: Launch standalone desktop installer package via lazy imports without single-file extraction`
  - `Scenario: Authenticate Google and cloud providers JIT using system Edge or Chrome with persistent Chromium cache fallback`
- **Feature 39.2:** [wizard_source_gathering_and_crawls.feature](../../tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature)
  - `Scenario: Switch single-select source panels while staging local files, OneDrive placeholders, and OCR PDFs with progress`
  - `Scenario: Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners`
  - `Scenario: Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0`
- **Feature 39.3:** [media_browse_and_transcription_waterfall.feature](../../tests/features/audio_studio/media_browse_and_transcription_waterfall.feature)
  - `Scenario: Search public YouTube, Vimeo, and Podcast feeds without API keys and expand playlists per video`
  - `Scenario: Unify media description and transcript via Google-preferred waterfall with explicit JIT fallback notice`
- **Feature 39.4:** [gui_staged_tree_and_all_view_polish.feature](../../tests/features/e2e/gui_staged_tree_and_all_view_polish.feature)
  - `Scenario: Browse origin-grouped staged tree with content preview, reliable modal Done/Cancel/ESC close, and Step 2 multi-bundle reader`
  - `Scenario: Enforce empty/in-flight button guards, JIT notebook picker, plain-English error recovery, and Help/(i) guidance across all 5 views`
- **Feature 39.5:** [gui_behavioral_parity_and_visual_qa.feature](../../tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature)
  - `Scenario: Verify click-every-CTA GUI journeys, GUI-CLI parity, frozen-binary functional probe, and desktop screenshot layout`

## Status
Capabilities `0`–`38` **Completed** (`v1.0.0`–`v3.10.0`). Capability `39` **Implemented** (`feat/cap39-impl`).
