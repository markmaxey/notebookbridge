# EGM Technical Design Spec: Capability 25 — Full-Capability Universal GUI Parity & Automated E2E Verification Suite

**Date:** 2026-12-12
**Capability:** Capability 25 (Features 25.1–25.7)
**Target Version:** v3.3.0 (completed at Capability 25 close via [scripts/sync_version.py](../../../scripts/sync_version.py); [pyproject.toml](../../../pyproject.toml) remains `3.2.0` during Feature execution until release sync)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)
**Pre-Mortem Audit:** [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](2026-12-12-cap25-pre-mortem-audit.md)

---

## 1. Executive Summary, Problem Statement & Capability Overview

- **Capability:** Capability 25: Full-Capability Universal GUI Parity & Automated E2E Verification Suite
- **Capability AC:** *End-users on desktop and mobile can execute 100% of NotebookBridge's functional capabilities (setup, bookmarks, presets, encrypted vault, multi-account switching, multi-format/OCR/web/IMAP/cloud/media ingestion, semantic discovery/recommender, pruning/clustering/consolidation/compaction, multi-target providers & webhooks, Audio Studio & citation lineage, live progress/checkpoint/tray/extractor monitoring, and state inspection/config portability/preflight/diagnostics/help) through the 6-workspace Flet Universal GUI ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py)) and live [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), verified end-to-end by unmocked Flet control-tree BDD tests and Playwright rendered-browser E2E tests (`@pytest.mark.gui_e2e`).*
- **Goals:**
  1. Replace placeholder stub views (`Notebook Extractor`, `State Inspector`, `Diagnostics`) and the no-op `execute_ingestion_job_async()` stub in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) with six fully wired Flet `1.1.4` workspaces.
  2. Upgrade [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) with dynamic `notebookbridge.__version__` reporting, `NotebookBridge Web Dashboard` branding, live WebSocket + REST JavaScript telemetry, localhost-safe CORS, and `web-dashboard` CLI / in-process GUI launching.
  3. Clean up PyInstaller packaging ([packaging.py](../../../src/notebookbridge/utils/packaging.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)) by removing the superseded `desktop_app` hiddenimport and adding `flet_web` (plus data files), `uvicorn` dynamic submodules, and all GUI/web modules.
  4. Verify all end-user workflows via two unmocked BDD tiers: Tier 1 Flet control-tree integration tests (in default `uv run pytest`) and Tier 2 Playwright rendered-UI Chromium tests (`@pytest.mark.gui_e2e`, unconditional in [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)).
- **Non-Goals:**
  - Exposing internal developer/CI build pipeline tools (`CISecurityGate`, `CVEAuditService`, `ASTSecurityService`, `SystemBenchmarkRunner`, `SPDXSBOMGenerator`, `PackageDistributionMatrix`, and release-packaging template generators in [desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py)) in the end-user GUI.
  - Implementing a second desktop toolkit (`CustomTkinter` remains superseded per [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)).
  - Executing live external SaaS network calls (Google NotebookLM, YouTube, Gmail) during offline CI runs; external I/O boundaries use deterministic local HTTP/IMAP/filesystem fixtures.

---

## 2. Feature Breakdown, WSJF Mapping & User Stories

### Feature 25.1: Universal GUI 6-Workspace Shell, Packaging Cleanup & Live `WebDashboard` UI
- **Parent Capability:** Capability 25
- **Feature AC:** Replaces placeholder views with the 6-workspace adaptive shell, removes dead `desktop_app` hiddenimport from [packaging.py](../../../src/notebookbridge/utils/packaging.py), upgrades `WebDashboard` (`GET /`) with live JS WebSocket/metrics rendering and dynamic `NotebookBridge` versioning, and adds `web-dashboard` CLI/GUI launcher support.
- **Target Gherkin File:** `tests/features/74_gui_6workspace_web_dashboard.feature`
- **WSJF Score:** 20.00 (CoD: 40, Job Size: 2)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.1.1** (*Scenarios 1 & 2: 6-Workspace Adaptive Shell & Non-Stub Navigation*): Refactor `NotebookBridgeUniversalApp` navigation shell in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) to render the 6 canonical ADR 0014 workspaces (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) using `SIDE_DRAWER` / `BOTTOM_NAV_BAR`, `VIEW_ALIASES` backwards compatibility, and zero placeholder stubs; align [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature) and [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py).
  - **Story 25.1.2** (*Scenario 4: Live `WebDashboard` UI & Dynamic Versioning*): Upgrade [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) with dynamic `notebookbridge.__version__`, live JS WebSocket clients (`/ws/status`, `/ws/metrics`) + REST event emitter UI, and localhost-safe CORS; update [scripts/sync_version.py](../../../scripts/sync_version.py) and [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature).
  - **Story 25.1.3** (*Scenarios 3 & 5: CLI Launchers, Dependency Sync & PyInstaller Cleanup*): Add `web-dashboard` subcommand (`--host`, `--port`, `--no-browser`) and `gui --mobile --web --no-browser --host --port` flags to [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py); wire in-process `uvicorn.Server` launcher inside **Monitor & Extract** sharing `PipelineCoordinator.event_hub`; add `flet-web` and `uvicorn` via `uv add`; clean up [packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec).

### Feature 25.2: Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace
- **Parent Capability:** Capability 25
- **Feature AC:** Wires [VisualSetupWizard](../../../src/notebookbridge/gui/bookmark_wizard.py), `BookmarkImporter`, [PresetLibrary](../../../src/notebookbridge/presets/library.py) / [ViralityShareEngine](../../../src/notebookbridge/presets/virality.py), [EncryptedVault](../../../src/notebookbridge/presets/encrypted_vault.py), [CloudSyncGateway](../../../src/notebookbridge/adapters/cloud_sync.py) multi-account profiles, custom `state_dir`/`downloads_dir` selection, and 1-Click Zero-PII Config into the **Setup & Presets** workspace.
- **Target Gherkin File:** `tests/features/75_gui_setup_presets_vault.feature`
- **WSJF Score:** 18.00 (CoD: 36, Job Size: 2)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.2.1** (*Scenarios 1 & 2: Setup Wizard & 1-Click Zero-PII Config*): Fix `VisualSetupWizard.advance_visual_step()` validation across `STATE_STORAGE` and `HEALTH_PREFLIGHT`, update copy to `NotebookBridge` (with matching [layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature)), and build **Setup Wizard** sub-tab with custom `state_dir`/`downloads_dir` selection (`ft.FilePicker` service + `ft.TextField` paths) and 1-Click Zero-PII config action synced to `GuiWorkspaceState`.
  - **Story 25.2.2** (*Scenarios 3 & 4: Bookmarks & Presets*): Build **Bookmarks & Presets** sub-tab wiring `BookmarkImporter` (Netscape HTML / Chrome JSON) to `candidate_sources` queue without duplicates, `PresetLibrary` template selector, and `ViralityShareEngine` share URL/badge generator.
  - **Story 25.2.3** (*Scenarios 5 & 6: Team Vault & Multi-Account Profiles*): Build **Team Vault & Accounts** sub-tab wiring `EncryptedVault` (passphrase + RBAC role export/import) and `CloudSyncGateway` multi-account registration, listing, active profile switching, and optional cloud sync toggle.

### Feature 25.3: Sources, Discovery, Media & Recommender GUI Workspace
- **Parent Capability:** Capability 25
- **Feature AC:** Wires multi-format/OCR file parsing ([parsers.py](../../../src/notebookbridge/extractors/parsers.py), [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py)), [DynamicWebScraper](../../../src/notebookbridge/adapters/dynamic_scraper.py) & [RecursiveUrlCrawler](../../../src/notebookbridge/extractors/recursive_url_crawler.py), [CloudStorageFactory](../../../src/notebookbridge/adapters/cloud_storage.py), [IMAPEmailAdapter](../../../src/notebookbridge/adapters/imap_adapter.py) / [GmailAttachmentScraper](../../../src/notebookbridge/adapters/gmail_scraper.py), multi-platform [MediaTranscriptExtractor](../../../src/notebookbridge/extractors/media.py) + [AudioSTTFallbackPipeline](../../../src/notebookbridge/services/audio_downloader.py), [ResourceRecommendationEngine](../../../src/notebookbridge/services/resource_recommender.py), and real `SourceChecklist` into the **Sources & Discovery** workspace.
- **Target Gherkin File:** `tests/features/76_gui_sources_discovery_media.feature`
- **WSJF Score:** 12.67 (CoD: 38, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.3.1** (*Scenarios 1 & 3a: Real Local Multi-Format/OCR Scan & Cloud URLs*): Replace mock fallback in `load_candidate_sources_from_path()` with real `CompositeDocumentParser` + `OCREngineAdapter` + `extract_file_metadata` scanning (creating **exactly 3** sample files in `tests/fixtures/sample_sources/` for [71_source_discovery_checklist.feature](../../../tests/features/71_source_discovery_checklist.feature)) and wire **Local & Cloud** sub-tab (`CloudStorageFactory`, `WebClipperEndpoint`).
  - **Story 25.3.2** (*Scenarios 2 & 3b: Web Crawl & IMAP Email Ingestion*): Build **Web Crawl & IMAP** sub-tab wiring `EthicalCrawlingPolicy` (`robots.txt` check), `DynamicWebScraper` / `RecursiveUrlCrawler`, and `IMAPEmailAdapter` / `GmailAttachmentScraper` folder/attachment ingestion through `PipelineCoordinator.run_background_task`.
  - **Story 25.3.3** (*Scenarios 4 & 5: Media/STT Fallback, Recommender & Checklist*): Build **Media & Recommender** sub-tab wiring `MediaTranscriptExtractor` (YouTube, Vimeo, Apple Podcasts, playlist/series expansion + `ItemSelectionFilter`), `AudioSTTFallbackPipeline`, and `ResourceRecommendationEngine` + `WebResourceDiscoveryService` into the deduplicated **Source Checklist** sub-tab.

### Feature 25.4: Processing, Consolidation, Compaction & Multi-Target GUI Workspace
- **Parent Capability:** Capability 25
- **Feature AC:** Wires [BoilerplateFilter](../../../src/notebookbridge/extractors/boilerplate_filter.py), [SourcePruningEngine](../../../src/notebookbridge/services/pruning_service.py) + `ContentLossGuardrail`, [SemanticClusteringEngine](../../../src/notebookbridge/services/semantic_clustering.py), consolidation modes (`full_sync`, `consolidate_only`, `fill_capacity`), multi-notebook consolidation, single-notebook compaction + dry-run preview, `TargetProvider` (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), and [WebhookRelayHub](../../../src/notebookbridge/adapters/webhook_relay.py) into **Process & Targets**.
- **Target Gherkin File:** `tests/features/77_gui_processing_targets.feature`
- **WSJF Score:** 12.67 (CoD: 38, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.4.1** (*Scenarios 1 & 2: Clean, Prune, Guardrail & Cluster*): Build **Clean, Prune & Cluster** sub-tab wiring `BoilerplateFilter`, `DeduplicationService`, `RedundancyPruningService`, `SourcePruningEngine` + `ContentLossGuardrail` (with explicit force-prune override), `SemanticClusteringEngine`, and `ConsolidationMode` (`full_sync`, `consolidate_only`, `fill_capacity`) + `BundleOptimizer` / `StreamingCompactor`.
  - **Story 25.4.2** (*Scenario 3: Single & Multi-Notebook Compaction Preview*): Build **Compact & Merge** sub-tab wiring `SingleNotebookCompactionEngine` (dry-run preview + local backup + execute) and `MultiNotebookConsolidationEngine` (2+ source notebooks -> new/existing destination notebook).
  - **Story 25.4.3** (*Scenarios 4 & 5: TargetProvider Backends & Webhook Relay*): Build **Targets & Webhooks** sub-tab wiring `build_target_provider` + `TargetProviderRegistry` (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `ObsidianTargetProvider`), `WebhookRelayHub` (register endpoint, HMAC secret, test dispatch), and `PipelineCoordinator` sync trigger.

### Feature 25.5: Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace
- **Parent Capability:** Capability 25
- **Feature AC:** Wires [AudioStudioService](../../../src/notebookbridge/services/audio_studio_service.py) + [AudioDownloaderService](../../../src/notebookbridge/services/audio_downloader.py) + [CitationVerificationService](../../../src/notebookbridge/services/citation_service.py), [SessionRecoveryEngine](../../../src/notebookbridge/services/session_recovery.py), [TrayScheduler](../../../src/notebookbridge/adapters/tray_scheduler.py) / `SystemTrayAdapter`, [LocalNotebookExporter](../../../src/notebookbridge/services/notebook_compaction.py), [SourceInspectorDashboard](../../../src/notebookbridge/gui/dashboard.py) + retry/history export, PII-scrubbed config import/export, [PreflightValidator](../../../src/notebookbridge/services/validation.py) + session health, [DiagnosticExporter](../../../src/notebookbridge/utils/diagnostics.py) + [GitHubBugReporter](../../../src/notebookbridge/cli/bug_reporter.py), and [HelpLinker](../../../src/notebookbridge/gui/help_linker.py) across **Audio Studio**, **Monitor & Extract**, and **State, Settings & Diagnostics**.
- **Target Gherkin File:** `tests/features/78_gui_studio_monitor_diagnostics.feature`
- **WSJF Score:** 12.00 (CoD: 36, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.5.1** (*Scenario 1: Audio Studio & Citation Lineage*): Build **Audio Studio** workspace wiring `PodcastHostProfile`, `AudioStudioService` (with injectable `AudioGatewayProtocol` + concrete fallback), `AudioDownloaderService` (with injectable `AudioDownloadGatewayProtocol` + local HTTP/Playwright fallback), and `CitationVerificationService` (`SourceLineageGraph`) inspection.
  - **Story 25.5.2** (*Scenarios 2 & 3: Live Monitor, Tray, Checkpoints & Notebook Extractor*): Build **Monitor & Extract** workspace replacing stub `execute_ingestion_job_async()` with `PipelineCoordinator` + thread-safe `HardenedEventHub` (`0–100%` progress & live event feed), `SessionRecoveryEngine` resume/purge controls, `TrayScheduler` + `SystemTrayAdapter` start/pause/trigger-now controls, in-process `WebDashboard` launcher, and `LocalNotebookExporter` (`--compact` option).
  - **Story 25.5.3** (*Scenarios 4, 5 & 6: State Inspector, Config Portability, Preflight & Diagnostics*): Build **State, Settings & Diagnostics** workspace wiring `SourceInspectorDashboard` (backed by `AtomicJsonStateRepository` + optional real `TargetProvider` retry handler + JSON history export), Config Overrides (with positive-integer `field.error` validation + PII-scrubbed JSON export/import), `PreflightValidator.check_environment_health` + new `check_session_health`, `DiagnosticExporter` + `GitHubBugReporter` (`markmaxey/notebookbridge`, updating [layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature)) + `FriendlyErrorTranslator`, and `HelpLinker` modal (`page.show_dialog`) / browser launcher (`ft.UrlLauncher`).

### Feature 25.6: Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix
- **Parent Capability:** Capability 25
- **Feature AC:** Instantiates real Flet control trees across all 6 workspaces and invokes real widget callbacks wired to real `notebookbridge` services (using deterministic local I/O boundaries only for external SaaS/network gateways) to verify every end-user Capability & Feature in `uv run pytest`.
- **Target Gherkin File:** `tests/features/79_gui_control_tree_e2e_matrix.feature`
- **WSJF Score:** 13.33 (CoD: 40, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.6.1** (*Scenario 1: Setup -> Sources -> Process -> LocalRAG/Obsidian Control-Tree Flow*): Implement Flet control-tree traversal/interaction test harness (`find_control_by_label`, `find_button`, `invoke_control_callback` without `MagicMock` `Page`) and write BDD steps driving Setup, local document scanning, consolidation, and LocalRAG/Obsidian export.
  - **Story 25.6.2** (*Scenario 2: Media/STT, Pruning Guardrail, Compaction & Audio Studio Control-Tree Flow*): Write unmocked control-tree BDD steps covering media playlist + STT fallback, pruning guardrail override, dry-run compaction, and Audio Studio + citation lineage using local HTTP/filesystem boundary doubles.
  - **Story 25.6.3** (*Scenario 3: Checkpoint Recovery, State Retry & Diagnostics Control-Tree Flow*): Write unmocked control-tree BDD steps covering `SessionRecoveryEngine` checkpoint resume, `SourceInspectorDashboard` state retry + JSON export, PII-scrubbed config portability, and `DiagnosticExporter` + `HelpLinker` modal.

### Feature 25.7: Playwright Rendered-UI E2E Verification Suite (`@pytest.mark.gui_e2e`)
- **Parent Capability:** Capability 25
- **Feature AC:** Drives rendered `Flet --web` (`AppView.WEB_BROWSER` / `AppView.FLET_APP_WEB`) and `WebDashboard` UI in headless Chromium via Playwright across desktop and mobile viewports end-to-end, executed unconditionally in CI.
- **Target Gherkin File:** `tests/features/80_gui_playwright_browser_e2e.feature`
- **WSJF Score:** 12.67 (CoD: 38, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 25.7.1** (*Shared Tier 2 E2E Infrastructure + Scenario 1: Desktop Browser Navigation & Forms*): Register `gui_e2e` marker in [pyproject.toml](../../../pyproject.toml), create ephemeral-port `Flet --web` (`AppView.FLET_APP_WEB`) and `WebDashboard` Playwright subprocess fixtures in `tests/e2e/gui/conftest.py` with CI/`-m gui_e2e` fail-fast `libatomic.so.1` preflight diagnostics, and implement Playwright desktop-viewport (1280x800) rendered Flet web UI tests in `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py`.
  - **Story 25.7.2** (*Scenario 2: Mobile Viewport Adaptive Navigation & Checklist*): Implement Playwright mobile-viewport (390x844) rendered Flet web UI tests verifying `NavigationBar` workspace switching and candidate checklist toggling.
  - **Story 25.7.3** (*Scenario 3: Rendered `WebDashboard` Live WebSocket & Metrics Verification*): Implement Playwright rendered `WebDashboard` browser tests verifying live WebSocket `/ws/status` event delivery, `/ws/metrics` updates, and REST event emission in real Chromium DOM.

---

## 3. Executable Gherkin Scenarios Specification

### 3.1 File: `tests/features/74_gui_6workspace_web_dashboard.feature`
```gherkin
Feature: 25.1 Universal GUI 6-Workspace Shell and Live WebDashboard UI

  Scenario: Rendering 6-workspace adaptive navigation shell on desktop and mobile form factors
    Given a NotebookBridgeUniversalApp instance configured for "DESKTOP" form factor
    When the Flet page layout is mounted on a real control tree
    Then the navigation shell should expose "SIDE_DRAWER" with 6 canonical workspaces
    When the form factor is configured as "MOBILE" and mounted
    Then the navigation shell should expose "BOTTOM_NAV_BAR" with 6 canonical workspaces

  Scenario: Navigating across all 6 workspaces without placeholder stub views
    Given a mounted NotebookBridgeUniversalApp instance with real Flet control trees
    When the user navigates sequentially across "Setup & Presets", "Sources & Discovery", "Process & Targets", "Audio Studio", "Monitor & Extract", and "State, Settings & Diagnostics"
    Then each workspace should render interactive controls and zero placeholder "View:" stubs

  Scenario: Launching WebDashboard via CLI subcommand and GUI Monitor button
    Given the NotebookBridge CLI parser and mounted Monitor & Extract workspace
    When inspecting CLI subcommands for "web-dashboard" and "gui" web flags
    Then the CLI parser should accept "web-dashboard" with host and port options and "gui --web"
    And clicking the WebDashboard launcher button in Monitor & Extract should start or report the active dashboard URL

  Scenario: WebDashboard HTML page renders live WebSocket status, metrics, and NotebookBridge version
    Given a running WebDashboard ASGI application with EventHub and SystemMetricsCollector
    When requesting "GET" "/" and "GET" "/api/v1/status"
    Then the HTML response should contain "NotebookBridge Web Dashboard", the live package version, and WebSocket scripts for "/ws/status" and "/ws/metrics"

  Scenario: PyInstaller packaging hiddenimports exclude superseded desktop_app module
    Given the PyInstaller spec generator in packaging utilities and repository spec file
    When generating the PyInstaller spec content
    Then hiddenimports should exclude "notebookbridge.gui.desktop_app"
    And hiddenimports should include "notebookbridge.gui.universal_app", "notebookbridge.gui.web_dashboard", "uvicorn", and "flet_web"
```

### 3.2 File: `tests/features/75_gui_setup_presets_vault.feature`
```gherkin
Feature: 25.2 Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace

  Scenario: Completing step-by-step setup wizard with custom state and download directories
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user enters profile name "Researcher", email "researcher@example.com", custom state_dir, and custom downloads_dir
    And advances through all wizard steps to completion
    Then SetupWizardController should produce a valid WizardConfiguration with matching state_dir and downloads_dir
    And GuiWorkspaceState should synchronize state_dir and downloads_dir across all workspaces

  Scenario: Generating 1-click zero-PII configuration profile from Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user clicks the "1-Click Zero-PII Config" action button
    Then a zero-PII profile "zero-pii-user@example.com" is generated with 100 percent wizard completion

  Scenario: Importing Netscape HTML and Chrome JSON bookmarks into queued sources
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user imports a Netscape HTML bookmark file and a Chrome JSON bookmark file
    Then BookmarkImporter should queue all extracted HTTP/HTTPS bookmark URLs into candidate sources without duplicates

  Scenario: Selecting preset pipeline templates and generating share links
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user selects a built-in preset from PresetLibrary and invokes share link generation
    Then ViralityShareEngine should render a decodable share URL and Markdown badge snippet

  Scenario: Exporting and importing encrypted team vault bundles with passphrase and RBAC role
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user exports an encrypted team vault file with passphrase and RBAC role "editor"
    And imports the vault file back with the same passphrase
    Then EncryptedVault should decrypt the preset configuration and enforce RBAC role metadata

  Scenario: Registering and switching active multi-account profiles in Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user registers "personal" and "work" account profiles and switches the active profile to "work"
    Then CloudSyncGateway should report "work" as the active profile
```

### 3.3 File: `tests/features/76_gui_sources_discovery_media.feature`
```gherkin
Feature: 25.3 Sources, Discovery, Media & Recommender GUI Workspace

  Scenario: Scanning real local files (TXT, HTML, PDF, DOCX, XLSX, PPTX, OCR image) into candidate checklist
    Given a temporary folder containing real TXT, HTML, PDF, DOCX, XLSX, PPTX, and PNG image files
    When the user scans that folder from the "Sources & Discovery" workspace
    Then CompositeDocumentParser and OCREngineAdapter should extract real text and metadata into the candidate checklist

  Scenario: Crawling web URLs dynamically and recursively while enforcing robots.txt ethical policy
    Given a local HTTP fixture server serving robots.txt and linked HTML pages
    When the user runs dynamic and recursive web crawling from the "Sources & Discovery" workspace
    Then EthicalCrawlingPolicy should skip disallowed paths and RecursiveUrlCrawler should add allowed pages to candidate sources

  Scenario: Ingesting sources from IMAP email attachments and cloud storage URLs
    Given a mock IMAP mailbox adapter with attachments and a local HTTP cloud storage fixture
    When the user triggers IMAP attachment ingestion and CloudStorageFactory URL ingestion in "Sources & Discovery"
    Then extracted email documents, attachments, and cloud documents should appear in the candidate checklist

  Scenario: Expanding media playlists (YouTube, Vimeo, Apple Podcasts) and triggering STT fallback
    Given deterministic local media feed fixtures with captions and an audio-only episode lacking native captions
    When the user expands the playlist with item selection rules and enables Audio STT fallback in "Sources & Discovery"
    Then MediaTranscriptExtractor should expand selected episodes and AudioSTTFallbackPipeline should produce a fallback transcript

  Scenario: Running contextual resource recommender and toggling discovered candidate checklist items
    Given existing source documents and a local web discovery search endpoint
    When the user enters a topic description and clicks "Recommend Resources" in "Sources & Discovery"
    Then ResourceRecommendationEngine should populate ranked candidate items that can be filtered, toggled, and previewed
```

### 3.4 File: `tests/features/77_gui_processing_targets.feature`
```gherkin
Feature: 25.4 Processing, Consolidation, Compaction & Multi-Target GUI Workspace

  Scenario: Configuring boilerplate scrubbing, content pruning rules, and content loss guardrail override
    Given extracted SourceDocuments containing HTML navigation boilerplate and unique named entities in "Process & Targets"
    When the user enables BoilerplateFilter, configures SourcePruningEngine rules, and runs pruning without force-prune
    Then ContentLossGuardrail should flag non-redundant entity loss unless explicit force-prune override is enabled

  Scenario: Clustering extracted sources semantically and selecting consolidation mode
    Given multiple extracted SourceDocuments across two distinct topics in "Process & Targets"
    When the user runs SemanticClusteringEngine and selects consolidation mode "fill_capacity"
    Then sources should group into topic clusters and consolidate under the configured max_words cap

  Scenario: Previewing dry-run single-notebook compaction and multi-notebook consolidation statistics
    Given a TargetProvider populated with redundant paragraphs across single and multiple notebooks
    When the user runs Dry-Run Single-Notebook Compaction and Dry-Run Multi-Notebook Consolidation in "Process & Targets"
    Then the workspace should display projected word savings and bundle reduction without mutating remote target state

  Scenario: Selecting TargetProvider backend (NotebookLM, AnythingLLM, LocalRAG, Obsidian) and executing sync
    Given consolidated bundles and configured local targets for AnythingLLM HTTP mock, LocalRAG directory, and Obsidian vault
    When the user selects each TargetProvider backend in "Process & Targets" and runs sync
    Then TargetProviderRegistry or ObsidianExporter should persist or upload consolidated artifacts to the selected target

  Scenario: Configuring and testing HMAC-signed webhook relay endpoints from GUI
    Given a local HTTP webhook receiver endpoint in "Process & Targets"
    When the user registers the webhook URL with an HMAC secret and clicks "Test Webhook Relay"
    Then WebhookRelayHub should dispatch a signed JSON payload passing HMAC-SHA256 verification
```

### 3.5 File: `tests/features/78_gui_studio_monitor_diagnostics.feature`
```gherkin
Feature: 25.5 Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace

  Scenario: Triggering Audio Overview generation with custom host profile and inspecting citation lineage
    Given a mock AudioGateway and source documents in the "Audio Studio" workspace
    When the user configures a PodcastHostProfile, triggers Audio Overview generation, downloads artifacts, and runs citation verification
    Then AudioStudioService, AudioDownloaderService, and CitationVerificationService should display artifact paths and verified lineage edges

  Scenario: Streaming real ingestion progress (0-100%), resuming session checkpoint, and controlling tray scheduler
    Given a configured pipeline with SessionRecoveryEngine checkpoint data and TrayScheduler in "Monitor & Extract"
    When the user inspects checkpoint state, resumes or runs an ingestion job, and toggles TrayScheduler
    Then HardenedEventHub should stream 0 to 100 percent progress updates and SystemTrayAdapter should reflect status transitions

  Scenario: Extracting remote notebook sources to local Markdown archive with inline compaction
    Given a TargetProvider containing remote notebook sources and a target output directory
    When the user executes notebook extraction with inline compaction enabled from "Monitor & Extract"
    Then LocalNotebookExporter should write YAML-enriched compacted Markdown files to disk

  Scenario: Filtering State Inspector entries, retrying failed sources, and exporting sync history JSON
    Given an IngestionState with synced and failed entries loaded into "State, Settings & Diagnostics"
    When the user filters by "FAILED", retries failed entries, and exports sync history JSON
    Then SourceInspectorDashboard should update state entries via AtomicJsonStateRepository and export valid JSON history

  Scenario: Exporting/importing PII-scrubbed config overrides and running preflight session health check
    Given custom configuration overrides and a local HTTP session health fixture in "State, Settings & Diagnostics"
    When the user exports PII-scrubbed config JSON, resets defaults, re-imports the config, and runs PreflightValidator session health check
    Then exported config should contain zero raw PII, overrides should restore cleanly, and preflight metrics should render

  Scenario: Generating 1-click PII-scrubbed diagnostic bundle, GitHub bug report, and context help modal
    Given a simulated error message with PII email/path strings in "State, Settings & Diagnostics"
    When the user generates a diagnostic zip bundle, triggers 1-click GitHub bug report, and opens a HelpTopic modal
    Then DiagnosticExporter should create a PII-scrubbed zip, GitHubBugReporter should build a markmaxey/notebookbridge issue URL, and HelpLinker should display guide content
```

### 3.6 File: `tests/features/79_gui_control_tree_e2e_matrix.feature`
```gherkin
Feature: 25.6 Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix

  Scenario: Driving Flet control-tree widgets end-to-end from Setup through LocalRAG/Obsidian export
    Given an unmocked NotebookBridgeUniversalApp mounted on a real Flet control tree
    When tests traverse real Flet widgets to complete Setup, scan local documents, consolidate, and export to LocalRAG and Obsidian
    Then real ConsolidatedSource bundles and Obsidian Markdown notes should exist on disk with updated state.json

  Scenario: Driving Flet control-tree widgets through media, pruning, compaction, and Audio Studio flows
    Given an unmocked NotebookBridgeUniversalApp with local media, pruning, and mock studio gateway boundaries
    When tests invoke real Flet widget callbacks for media STT fallback, pruning guardrail override, dry-run compaction, and Audio Studio
    Then extracted transcripts, compacted bundle metrics, and verified citation lineage results should render in the control tree

  Scenario: Driving Flet control-tree widgets through checkpoint recovery, state retry, and diagnostics export
    Given an unmocked NotebookBridgeUniversalApp with an interrupted session checkpoint and failed state entry
    When tests invoke real Flet widget callbacks to resume the checkpoint, retry the failed state entry, and export diagnostics
    Then checkpoint should purge on completion, state.json should record the synced entry, and diagnostics.zip should pass PII scrubbing
```

### 3.7 File: `tests/features/80_gui_playwright_browser_e2e.feature`
```gherkin
Feature: 25.7 Playwright Rendered-UI E2E Verification Suite

  @gui_e2e
  Scenario: Navigating all 6 workspaces and submitting interactive forms in rendered Flet web UI (desktop viewport)
    Given a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port
    When a Playwright Chromium browser at 1280x800 viewport navigates all 6 workspaces and submits Setup and Settings forms
    Then all 6 workspaces should render in the live browser DOM and reflect updated form state

  @gui_e2e
  Scenario: Navigating adaptive bottom navigation bar and toggling source checklist in rendered Flet web UI (mobile viewport)
    Given a live Flet web server running NotebookBridgeUniversalApp in mobile layout on an ephemeral localhost port
    When a Playwright Chromium browser at 390x844 mobile viewport taps bottom navigation items and toggles a candidate checklist item
    Then the rendered DOM should update active workspace content and selected candidate count

  @gui_e2e
  Scenario: Verifying live WebSocket status, metrics, and event feed updates in rendered WebDashboard browser UI
    Given a live uvicorn WebDashboard server on an ephemeral localhost port
    When a Playwright Chromium browser loads the WebDashboard root page and emits a pipeline event
    Then the live DOM should display "NotebookBridge Web Dashboard", active WebSocket metrics, and the emitted event in the event feed
```

---

## 4. Architecture & Technical Design (`modern-python` & Flet `1.1.4`)

### 4.1 High-Level Workspace & Service Wiring Topology

```mermaid
flowchart TB
    subgraph Entrypoints ["Entrypoints (CLI & Packaging)"]
        CLI["src/notebookbridge/cli/__init__.py<br/>gui [--web] | web-dashboard"]
        SPEC["utils/packaging.py &<br/>packaging/notebookbridge.spec"]
    end

    subgraph GUIShell ["Flet 1.1.4 Universal App Shell (src/notebookbridge/gui/)"]
        UAPP["universal_app.py<br/>NotebookBridgeUniversalApp"]
        GSTATE["state.py<br/>GuiWorkspaceState & FriendlyErrorTranslator"]
        PCOORD["pipeline.py<br/>PipelineCoordinator + HardenedEventHub"]
        WS1["workspaces/setup_presets.py<br/>Setup & Presets"]
        WS2["workspaces/sources_discovery.py<br/>Sources & Discovery"]
        WS3["workspaces/process_targets.py<br/>Process & Targets"]
        WS4["workspaces/audio_studio.py<br/>Audio Studio"]
        WS5["workspaces/monitor_extract.py<br/>Monitor & Extract"]
        WS6["workspaces/state_diagnostics.py<br/>State, Settings & Diagnostics"]
    end

    subgraph RemoteWeb ["Remote Monitoring UI"]
        WEBDASH["web_dashboard.py<br/>WebDashboard (FastAPI + uvicorn + JS WS)"]
    end

    subgraph Backend ["Core Domain, Services, Extractors & Adapters"]
        DOM["domain/ (models, state, audio_studio, citation_lineage, target)"]
        SVC["services/ (consolidation, pruning, clustering, recovery, validation, etc.)"]
        EXT["extractors/ (parsers, media, crawler, obsidian, boilerplate)"]
        ADP["adapters/ (target_provider, imap, cloud_storage, tray, webhook, ocr)"]
        PRE["presets/ (library, virality, encrypted_vault)"]
        UTL["utils/ (diagnostics, metadata) & cli/bug_reporter.py"]
    end

    CLI --> UAPP
    CLI --> WEBDASH
    SPEC -.-> UAPP
    SPEC -.-> WEBDASH
    UAPP --> GSTATE
    UAPP --> PCOORD
    UAPP --> WS1
    UAPP --> WS2
    UAPP --> WS3
    UAPP --> WS4
    UAPP --> WS5
    UAPP --> WS6
    WS5 -->|In-process Server & Shared Hub| WEBDASH
    PCOORD --> SVC
    PCOORD --> ADP
    WS1 --> PRE
    WS2 --> EXT
    WS2 --> ADP
    WS3 --> SVC
    WS3 --> ADP
    WS4 --> DOM
    WS4 --> SVC
    WS5 --> SVC
    WS5 --> ADP
    WS6 --> SVC
    WS6 --> UTL
```

### 4.2 Module Boundaries & Typed Interfaces ([src/notebookbridge/gui/](../../../src/notebookbridge/gui/) & [src/notebookbridge/cli/](../../../src/notebookbridge/cli/))

#### A. Shared State & Decoupled Error Translation (`src/notebookbridge/gui/state.py` — New)
- `WorkspaceName(StrEnum)`:
  - `SETUP_PRESETS = "Setup & Presets"`
  - `SOURCES_DISCOVERY = "Sources & Discovery"`
  - `PROCESS_TARGETS = "Process & Targets"`
  - `AUDIO_STUDIO = "Audio Studio"`
  - `MONITOR_EXTRACT = "Monitor & Extract"`
  - `STATE_SETTINGS_DIAGNOSTICS = "State, Settings & Diagnostics"`
- `VIEW_ALIASES: Final[dict[str, tuple[str, int]]]`: Maps legacy Capability 24 view titles to `(WorkspaceName, default_subtab_index)` (`"Source Checklist"` -> `(SOURCES_DISCOVERY, 0)`, `"Progress Monitor"` -> `(MONITOR_EXTRACT, 0)`, `"Notebook Extractor"` -> `(MONITOR_EXTRACT, 1)`, `"State Inspector"` -> `(STATE_SETTINGS_DIAGNOSTICS, 0)`, `"Settings & Overrides"` -> `(STATE_SETTINGS_DIAGNOSTICS, 1)`, `"Diagnostics"` -> `(STATE_SETTINGS_DIAGNOSTICS, 2)`).
- `FriendlyErrorReport` dataclass (`title: str`, `user_guidance: str`, `technical_summary: str`, `traceback_text: str`).
- `FriendlyErrorTranslator.translate(exc: BaseException) -> FriendlyErrorReport`: Decoupled via exception class-name / `DomainError` base-class lookup (no direct imports of `adapters/` or `extractors/`) covering `ValidationError`, `StateError`, `ConsolidationError`, `ContentLossBlockedError`, `InterfaceDriftError`, `IMAPAdapterError`, `GmailScraperError`, `ParserError`, `DocumentCorruptedError`, `OCRError`, `WebhookRelayError`, `MediaExtractionError`, `TimeoutError`, and generic `Exception`, scrubbing all messages via [sanitize_pii](../../../src/notebookbridge/utils/diagnostics.py).
- `GuiWorkspaceState` dataclass: Single source of truth synchronized across all 6 workspaces (`state_dir: Path`, `downloads_dir: Path`, `active_profile: GatedRegistrationProfile | None = None`, `target_backend: str`, `target_endpoint: str`, `target_api_key: str`, `consolidation_mode: ConsolidationMode`, `max_words: int`, `candidate_sources: list[dict[str, Any]]`, `extracted_documents: list[SourceDocument]`, `consolidated_bundles: list[ConsolidatedSource]`, `ingestion_state: IngestionState`, `audio_artifacts: list[AudioDownloadArtifact]`, `last_error: FriendlyErrorReport | None = None`, `active_subtabs: dict[str, int]`). Changing `state_dir` automatically reloads `ingestion_state` from `AtomicJsonStateRepository(state_dir / "state.json")`.

#### B. Event-Loop-Safe Execution Coordinator, Factories & Thread-Safe Hub (`src/notebookbridge/gui/pipeline.py` & [hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py))
- `HardenedEventHub` ([src/notebookbridge/services/hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py)) enhancement: Track optional subscriber event loops `(loop, queue)` on `subscribe` / `subscribe_async` so `publish_sync()` dispatches to `asyncio.Queue` subscribers safely via `loop.call_soon_threadsafe(queue.put_nowait, event)` when invoked from worker threads.
- `ObsidianTargetProvider(TargetProvider)`: Adapter wrapping [ObsidianExporter](../../../src/notebookbridge/extractors/obsidian.py) behind the `TargetProvider` protocol (`ensure_notebook_exists`, `upload_document`) for uniform multi-backend execution.
- `build_target_provider(backend: str, *, base_url: str = "", api_key: str = "", vault_dir: Path | None = None, gateway: NotebookLMGateway | None = None) -> TargetProvider`: Factory registering `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, or `ObsidianTargetProvider` into `TargetProviderRegistry`.
- `UnconfiguredAudioGateway` / `UnconfiguredAudioDownloadGateway`: Explicit default adapters satisfying `AudioGatewayProtocol` and `AudioDownloadGatewayProtocol` when no live Playwright/HTTP studio gateway is injected—raising actionable `ValidationError` messages formatted by `FriendlyErrorTranslator` instead of crashing at workspace construction; overridable via `NotebookBridgeUniversalApp(audio_gateway=..., audio_download_gateway=...)`.
- `PipelineCoordinator`:
  - Owns `HardenedEventHub` and `SystemMetricsCollector`.
  - `run_background_task(fn: Callable[..., T], *args: Any, on_complete: Callable[[T], None] | None = None, on_error: Callable[[BaseException], None] | None = None) -> T | None`: Universal event-loop-safe runner for **all** blocking / sync-Playwright workspace callbacks (`DynamicWebScraper`, `RecursiveUrlCrawler`, `IMAPEmailAdapter`, `CompositeDocumentParser`, `OCREngineAdapter`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `AudioStudioService`, `PreflightValidator`, `DiagnosticExporter`). When inside an active Flet event loop (`page` attached), schedules `asyncio.to_thread` via `page.run_task(...)`; when called synchronously in `headless=True` / Tier 1 control-tree tests, runs inline deterministically.
  - `run_ingestion(...) -> dict[str, Any]`: Executes real stages (`PreflightValidator` -> selected non-mock candidates -> `BoilerplateFilter` / `SourcePruningEngine` -> `SemanticClusteringEngine` -> `ConsolidationService` -> `TargetProviderRegistry` -> `AtomicJsonStateRepository` -> `WebhookRelayHub` -> `SessionRecoveryEngine` checkpoint create/record/purge), emitting `0–100%` `PipelineEvent` updates.
  - Manages in-process `WebDashboard` `uvicorn.Server` handle (`server.install_signal_handlers = lambda: None`, `server.should_exit = True` on disconnect) and `TrayScheduler` shutdown hooks.

#### C. Modular Workspace Builders (`src/notebookbridge/gui/workspaces/` — New Package)
Every workspace builds verified Flet `1.1.4` controls (`ft.Tabs(length=N, content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `field.error` on `ft.TextField`, `page.show_dialog()` / `page.pop_dialog()` for modals, and `ft.FilePicker` / `ft.UrlLauncher` registered via `page.services` with `async` handlers when `page` is attached, always paired with `ft.TextField` path inputs for synchronous Tier 1 control-tree and Playwright automation):
1. `workspaces/setup_presets.py` (`SetupPresetsWorkspace`):
   - **Setup Wizard**: `VisualSetupWizard` (all steps validated including `STATE_STORAGE` & `HEALTH_PREFLIGHT`), `state_dir` & `downloads_dir` inputs, `1-Click Zero-PII Config` button.
   - **Bookmarks & Presets**: Netscape HTML / Chrome JSON import via `BookmarkImporter` (merged & deduplicated into `candidate_sources`), `PresetLibrary` selector, `ViralityShareEngine` share URL & Markdown badge output.
   - **Team Vault & Accounts**: `EncryptedVault` passphrase + RBAC role export/import, `CloudSyncGateway` multi-account add/switch & cloud sync mirror toggle.
2. `workspaces/sources_discovery.py` (`SourcesDiscoveryWorkspace`):
   - **Source Checklist**: Search field, category chips (`All`, `Web`, `PDF`, `Media`, `Email`), `Select All` / `Deselect All`, checkboxes, and content preview modal (`page.show_dialog`).
   - **Local & Cloud**: Directory scan invoking `CompositeDocumentParser` + `OCREngineAdapter` + `extract_file_metadata`, `CloudStorageFactory` URL ingestion, and `WebClipperEndpoint` local queue control.
   - **Web Crawl & IMAP**: `EthicalCrawlingPolicy` (`robots.txt`) + `DynamicWebScraper` / `RecursiveUrlCrawler` controls (`max_depth`, `max_pages_per_domain`), and `IMAPEmailAdapter` / `GmailAttachmentScraper` inbox & attachment fetch controls (via `run_background_task` and injectable adapter factory).
   - **Media & Recommender**: `MediaTranscriptExtractor` (YouTube, Vimeo, Apple Podcasts, playlist/series expansion + `ItemSelectionFilter`) + `AudioSTTFallbackPipeline`, plus `ResourceRecommendationEngine` / `WebResourceDiscoveryService` checklist generator.
3. `workspaces/process_targets.py` (`ProcessTargetsWorkspace`):
   - **Clean, Prune & Cluster**: `BoilerplateFilter` toggle, `DeduplicationService` / `RedundancyPruningService`, `SourcePruningEngine` rules + `ContentLossGuardrail` check + explicit `force_prune` checkbox, `SemanticClusteringEngine`, and `ConsolidationMode` (`full_sync`, `consolidate_only`, `fill_capacity`) + `BundleOptimizer` / `StreamingCompactor`.
   - **Compact & Merge**: `SingleNotebookCompactionEngine` (dry-run preview & live execution with backup dir) and `MultiNotebookConsolidationEngine` (source notebooks list, destination notebook, dry-run & execute).
   - **Targets & Webhooks**: `TargetProviderRegistry` selector (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`) via `build_target_provider`, `WebhookRelayHub` endpoint registration + HMAC secret + `Test Webhook Relay` action, and `Execute Sync Pipeline` trigger.
4. `workspaces/audio_studio.py` (`AudioStudioWorkspace`):
   - **Studio Generator**: `PodcastHostProfile` form, `AudioStudioService` generation trigger & status monitor, and `AudioDownloaderService` MP3/WAV + transcript download trigger.
   - **Citation Lineage**: `CitationVerificationService` / `SourceLineageGraph` runner displaying verified source-to-transcript citation edges and confidence scores.
5. `workspaces/monitor_extract.py` (`MonitorExtractWorkspace`):
   - **Live Monitor & Tray**: `LOCAL_ENGINE` / `REMOTE_SERVER` mode selector, `0–100%` `ft.ProgressBar`, stage status label, live event log list from `HardenedEventHub`, `SessionRecoveryEngine` checkpoint status + Resume/Purge actions, `TrayScheduler` + `SystemTrayAdapter` Start/Pause/Trigger Now controls + live tooltip display, and `Launch WebDashboard` button (starting in-process `uvicorn.Server` with `event_hub=coordinator.event_hub`).
   - **Notebook Extractor**: `LocalNotebookExporter` inputs (notebook name/ID, output dir, `--compact` toggle, `max_words`) passing `sources=self.workspace_state.extracted_documents` (or registered notebook cache) to write YAML-enriched Markdown files.
6. `workspaces/state_diagnostics.py` (`StateDiagnosticsWorkspace`):
   - **State Inspector**: `SourceInspectorDashboard` status filter (`ALL`, `SYNCED`, `PENDING`, `FAILED`), search bar, `AtomicJsonStateRepository` load/save binding, single/batch retry wired to optional real `TargetProvider` callback, token/word details view, and Sync History JSON export.
   - **Settings & Overrides**: Positive-integer `max_words` validation with `field.error`, `state_dir`, `downloads_dir`, `log_level`, `auto_compaction`, `target_backend`, `Reset to Defaults`, and PII-scrubbed Config JSON Export/Import (`sanitize_pii`).
   - **Preflight & Diagnostics**: `PreflightValidator.check_environment_health` + new `PreflightValidator.check_session_health(endpoint=..., user_data_dir=..., timeout=...) -> ValidationResult`, `DiagnosticExporter` 1-click `diagnostics.zip`, `GitHubBugReporter` (`repo="markmaxey/notebookbridge"`) 1-click issue link + markdown preview, `FriendlyErrorTranslator` banner, and `HelpLinker` (`HelpTopic` selector + modal Markdown viewer via `page.show_dialog` & `ft.UrlLauncher` / browser opener).

#### D. Upgraded `NotebookBridgeUniversalApp` ([src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py))
- Preserves ALL existing public methods (`get_navigation_style`, `get_view_names`, `navigate_to_view`, `get_active_view_title`, `load_candidate_sources_from_path`, `populate_mock_candidate_sources`, `populate_typed_candidate_sources`, `get_candidate_sources`, `get_selected_candidate_count`, `select_all_candidates`, `deselect_all_candidates`, `toggle_candidate_selection`, `apply_category_filter`, `set_search_filter`, `get_visible_candidate_sources`, `update_config_override`, `get_config_value`, `reset_config_to_defaults`, `get_all_config_values`, `set_runtime_mode`, `get_runtime_mode`, `get_server_endpoint`, `execute_ingestion_job_async`, `get_job_progress`, `get_stage_status_label`, `main`, `run`, `run_universal_app`).
- Constructor accepts optional injectable gateways (`audio_gateway`, `audio_download_gateway`, `target_gateway`, `imap_factory`) for deterministic testing and production wiring.
- Legacy fields (`_candidate_sources`, `_config_overrides`, `_config_defaults`) delegate directly to `self.workspace_state` (single source of truth).
- `populate_mock_candidate_sources()` tags generated mock items with `is_mock=True`; `execute_ingestion_job_async()` executes real `PipelineCoordinator.run_ingestion()` when non-mock selected sources or active target providers exist, while preserving instant `100%` / `"Ingestion complete"` behavior when only mock candidates exist (preserving [test_73_dual_mode_runtime_progress.py](../../../tests/step_defs/test_73_dual_mode_runtime_progress.py)).
- Keeps `import flet.app as ft_app` and `ft_app.run(...)` (preserving [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) patch target), updating signature to `run_universal_app(desktop: bool = True, *, web: bool = False, host: str = "127.0.0.1", port: int = 8550, open_browser: bool = True) -> None` (`# noqa: FBT001, FBT002` on `desktop`), mapping `web=True, open_browser=False` to `ft.AppView.FLET_APP_WEB` and `web=True, open_browser=True` to `ft.AppView.WEB_BROWSER`.
- Registers `page.on_disconnect` to shut down active `TrayScheduler` and embedded `WebDashboard` `uvicorn.Server` instances.

#### E. Upgraded `WebDashboard` ([src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)) & `PreflightValidator` ([src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py))
- [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py):
  - Imports `notebookbridge.__version__` dynamically for FastAPI `version`, `/health`, `/api/v1/status`, and `GET /` HTML.
  - Configures `CORSMiddleware` with `allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"` by default (setting `allow_credentials=False` if `"*"` is explicitly passed).
  - Upgrades `GET /` HTML with `NotebookBridge Web Dashboard` heading, dynamic `v{__version__}`, live status badge, CPU/RAM metrics panel populated via `WebSocket("/ws/metrics")` (`/api/v1/metrics` fallback), live event feed populated via `WebSocket("/ws/status")` (`/api/v1/events` hydration), and interactive event emit form (`POST /api/v1/events/emit`).
  - Adds `create_dashboard_server(host: str = "127.0.0.1", port: int = 8000, dashboard: WebDashboard | None = None, *, install_signals: bool = True) -> uvicorn.Server` and `serve_web_dashboard(...) -> None`.
- [validation.py](../../../src/notebookbridge/services/validation.py):
  - Adds `PreflightValidator.check_session_health(self, endpoint: str = "https://notebooklm.google.com", user_data_dir: str | Path = "~/.config/notebooklm/playwright", timeout: float = 0.5) -> ValidationResult` measuring latency, HTTP status code, and redirect detection while keeping `check_google_session` backward-compatible.

#### F. CLI & Packaging Updates ([src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py), [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py), [utils/packaging.py](../../../src/notebookbridge/utils/packaging.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec))
- [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py):
  - Extend `gui` parser with `--mobile`, `--web`, `--no-browser`, `--host` (`127.0.0.1`), `--port` (`8550`).
  - Add `web-dashboard` subcommand (`--host` default `127.0.0.1`, `--port` default `8000`, `--no-browser` default `False` / optional browser open via `webbrowser.open` when omitted).
- [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py):
  - Update default `repo` parameter in `GitHubBugReporter.build_github_issue_url()` to `"markmaxey/notebookbridge"`.
- [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) & [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec):
  - Remove `"notebookbridge.gui.desktop_app"` and legacy `src/notebooklm/cli.py` paths.
  - Add hiddenimports: `notebookbridge.gui.state`, `notebookbridge.gui.pipeline`, `notebookbridge.gui.workspaces`, `notebookbridge.gui.workspaces.setup_presets`, `notebookbridge.gui.workspaces.sources_discovery`, `notebookbridge.gui.workspaces.process_targets`, `notebookbridge.gui.workspaces.audio_studio`, `notebookbridge.gui.workspaces.monitor_extract`, `notebookbridge.gui.workspaces.state_diagnostics`, `notebookbridge.gui.web_dashboard`, `notebookbridge.gui.bookmark_wizard`, `notebookbridge.gui.desktop_installer`, `notebookbridge.adapters.web`, `notebookbridge.adapters.web.routers`, `notebookbridge.adapters.web.routers.ws`, `notebookbridge.adapters.web.routers.metrics`, `notebookbridge.presets`, `notebookbridge.packaging`, `uvicorn`, `uvicorn.logging`, `uvicorn.loops.auto`, `uvicorn.protocols.http.auto`, `uvicorn.protocols.websockets.auto`, `uvicorn.lifespan.on`, `flet_web`.
  - Include `collect_data_files("flet_web")` in `datas` (guarded cleanly when imported inside spec execution) and set `EXE(..., name="notebookbridge")` in `DEFAULT_SPEC_CONTENT` inside [packaging.py](../../../src/notebookbridge/utils/packaging.py).

### 4.3 Dependency & Pytest Configuration Changes ([pyproject.toml](../../../pyproject.toml))
- Add via `uv add`:
  - `flet-web>=1.1.4`
  - `uvicorn>=0.34.0`
- Register `"gui_e2e: Playwright rendered-UI end-to-end verification tests"` in `[tool.pytest].markers`.
- Run `uv sync --all-groups` to refresh [uv.lock](../../../uv.lock).
- Tier 2 `@pytest.mark.gui_e2e` execution policy per [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md):
  - CI ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml)) runs `uv run playwright install --with-deps chromium` and executes `uv run pytest` unconditionally (both Tier 1 and Tier 2).
  - `tests/e2e/gui/conftest.py` (co-located with `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py`) binds ephemeral `127.0.0.1:0` free ports for `Flet --web` (`AppView.FLET_APP_WEB`) and `WebDashboard`, checks Chromium shared library readiness, fails **unconditionally** whenever `os.environ.get("CI")` is truthy OR `-m gui_e2e` is explicitly requested, and skips only `@pytest.mark.gui_e2e` browser tests with an explicit missing-`libatomic.so.1` diagnostic when run locally without `-m gui_e2e` so Tier 1 suites always run locally.

---

## 5. Alternatives Considered

1. **Monolithic Single-File `universal_app.py` vs. Modular `gui/workspaces/` Package**
   - *Rejected by design:* Keeping all 6 workspaces, state synchronization, and pipeline execution inside [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) would exceed 2,500 lines in one file, violate single-responsibility boundaries, and block parallel subagent implementation across Features 25.2–25.5.
   - *Chosen:* Modular `gui/state.py`, `gui/pipeline.py`, and six `gui/workspaces/*.py` builders composed by `NotebookBridgeUniversalApp`, preserving every existing Capability 24 public method.

2. **In-Process `uvicorn.Server` vs. Subprocess `notebookbridge web-dashboard` for GUI Monitor Launcher**
   - *Rejected by design:* Spawning `notebookbridge web-dashboard` as an external subprocess fails when running from frozen PyInstaller GUI builds or ephemeral test runners and cannot share the in-memory `HardenedEventHub` stream from active GUI ingestion runs.
   - *Chosen:* In-process `uvicorn.Server` on a daemon thread (with signal handlers disabled and `server.should_exit = True` on `page.on_disconnect`) sharing `PipelineCoordinator.event_hub`, while preserving standalone `notebookbridge web-dashboard` CLI execution.

3. **Ingestion-Only Thread Offloading vs. Universal `PipelineCoordinator.run_background_task`**
   - *Rejected by design:* Offloading only `run_ingestion()` leaves `DynamicWebScraper` and `PlaywrightNotebookLMGateway` (`sync_playwright()`) crashing inside Flet's `asyncio` loop when invoked from individual workspace buttons, and leaves `HardenedEventHub.publish_sync()` pushing onto `asyncio.Queue`s from worker threads unsafely.
   - *Chosen:* Universal `PipelineCoordinator.run_background_task` for all blocking/sync-Playwright workspace callbacks combined with `loop.call_soon_threadsafe` bridging in `HardenedEventHub`.

4. **Flet 0.x `Tabs(tabs=[...])` vs. Flet 1.1.4 `Tabs(length=..., content=Column([TabBar, TabBarView]))`**
   - *Rejected by design:* Flet 0.x `Tabs(tabs=...)` throws `TypeError` on the installed `flet==1.1.4` runtime.
   - *Chosen:* Verified Flet `1.1.4` APIs (`TabBar`, `TabBarView`, `field.error`, `page.show_dialog`, `FilePicker`/`UrlLauncher` on `page.services` paired with `TextField` path controls).

5. **Mocked Unit Tests vs. Two-Tier Unmocked Control-Tree + Playwright E2E**
   - *Rejected by design:* Continuing `headless=True` + `MagicMock` `Page` testing (as in Capability 24) fails to detect stubbed views, Flet constructor mismatches, or broken browser WebSocket scripts.
   - *Chosen:* Tier 1 real control-tree + real backend BDD matrix (`uv run pytest`) + Tier 2 Playwright Chromium rendered-UI E2E (`@pytest.mark.gui_e2e`), per [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md).

---

## 6. Detailed Implementation File Manifest

| Action | File Path | Rationale & Key Changes |
| :--- | :--- | :--- |
| Modify | [pyproject.toml](../../../pyproject.toml) & [uv.lock](../../../uv.lock) | Add `flet-web>=1.1.4`, `uvicorn>=0.34.0` via `uv add`; register `gui_e2e` marker. |
| Create | `src/notebookbridge/gui/state.py` | Define `WorkspaceName`, `VIEW_ALIASES`, `GuiWorkspaceState`, `FriendlyErrorReport`, `FriendlyErrorTranslator`. |
| Create | `src/notebookbridge/gui/pipeline.py` | Implement `PipelineCoordinator` (`run_background_task`, `run_ingestion`), `ObsidianTargetProvider`, `build_target_provider`, `UnconfiguredAudioGateway`, `UnconfiguredAudioDownloadGateway`, and `uvicorn.Server` lifecycle hooks. |
| Modify | [src/notebookbridge/services/hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py) | Add loop-aware `call_soon_threadsafe` dispatch for `asyncio.Queue` subscribers in `publish_sync()`. |
| Modify | [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py) | Add `PreflightValidator.check_session_health(endpoint=..., user_data_dir=..., timeout=...) -> ValidationResult`. |
| Create | `src/notebookbridge/gui/workspaces/__init__.py` | Package exports for the 6 workspace builders. |
| Create | `src/notebookbridge/gui/workspaces/setup_presets.py` | Feature 25.2 workspace UI (`VisualSetupWizard`, `BookmarkImporter`, `PresetLibrary`, `ViralityShareEngine`, `EncryptedVault`, `CloudSyncGateway`). |
| Create | `src/notebookbridge/gui/workspaces/sources_discovery.py` | Feature 25.3 workspace UI (real parser/OCR scan, `DynamicWebScraper`, `RecursiveUrlCrawler`, `CloudStorageFactory`, `IMAPEmailAdapter`, `GmailAttachmentScraper`, `MediaTranscriptExtractor`, `AudioSTTFallbackPipeline`, `ResourceRecommendationEngine`, checklist). |
| Create | `src/notebookbridge/gui/workspaces/process_targets.py` | Feature 25.4 workspace UI (`BoilerplateFilter`, `SourcePruningEngine`, `ContentLossGuardrail`, `SemanticClusteringEngine`, `ConsolidationMode`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `TargetProviderRegistry`, `ObsidianTargetProvider`, `WebhookRelayHub`). |
| Create | `src/notebookbridge/gui/workspaces/audio_studio.py` | Feature 25.5 Audio Studio workspace UI (`PodcastHostProfile`, `AudioStudioService`, `AudioDownloaderService`, `CitationVerificationService`). |
| Create | `src/notebookbridge/gui/workspaces/monitor_extract.py` | Feature 25.5 Monitor & Extract workspace UI (`HardenedEventHub` progress, `SessionRecoveryEngine`, `TrayScheduler`, `SystemTrayAdapter`, in-process `WebDashboard` launcher, `LocalNotebookExporter`). |
| Create | `src/notebookbridge/gui/workspaces/state_diagnostics.py` | Feature 25.5 State, Settings & Diagnostics workspace UI (`SourceInspectorDashboard`, `AtomicJsonStateRepository`, config overrides + `field.error` + PII-scrubbed export/import, `PreflightValidator`, `DiagnosticExporter`, `GitHubBugReporter`, `HelpLinker`). |
| Modify | [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) | Wire 6 workspaces, `GuiWorkspaceState`, `PipelineCoordinator`, `VIEW_ALIASES`, Flet `1.1.4` real control-tree builders, `load_candidate_sources_from_path()` real parser/OCR path, `execute_ingestion_job_async()` real/compat path, and `--web` launcher (`ft_app.run`). |
| Modify | [src/notebookbridge/gui/\_\_init\_\_.py](../../../src/notebookbridge/gui/__init__.py) | Export `WorkspaceName`, `GuiWorkspaceState`, `FriendlyErrorTranslator`, `serve_web_dashboard`, `create_dashboard_server`. |
| Modify | [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) | Dynamic `__version__`, live JS WebSocket/REST dashboard HTML (`NotebookBridge Web Dashboard`), localhost-safe CORS, `create_dashboard_server()`, `serve_web_dashboard()`. |
| Modify | [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py) | Validate `STATE_STORAGE` and `HEALTH_PREFLIGHT` in `advance_visual_step()`; update copy from `NotebookLM` to `NotebookBridge`. |
| Modify | [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py) | Add optional `retry_handler` and `state_repo` hooks to `SourceInspectorDashboard` while keeping existing API compatibility. |
| Modify | [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py) | Add `web-dashboard` subcommand (`--host`, `--port`, `--no-browser`) and `gui --mobile --web --no-browser --host --port`. |
| Modify | [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) | Update default `repo="markmaxey/notebookbridge"` in `build_github_issue_url()`. |
| Modify | [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) & [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) | Remove `desktop_app` and dead `notebooklm/cli.py` paths; add all live GUI/web/`uvicorn`/`flet_web` hiddenimports + `flet_web` data files; unify `name="notebookbridge"`. |
| Modify | [scripts/sync_version.py](../../../scripts/sync_version.py) | Support dynamic `__version__` in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) without false-positive regex failures. |
| Create | `tests/fixtures/sample_sources/` | **Exactly 3** real parseable files (`sample.txt`, `sample.html`, `sample.md`) so `load_candidate_sources_from_path("tests/fixtures/sample_sources")` passes [71_source_discovery_checklist.feature](../../../tests/features/71_source_discovery_checklist.feature); richer multi-format fixtures in `tests/features/76_*` use `tmp_path`. |
| Modify | [tests/features/70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature), [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py), [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature), [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature), [tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature) | Align Feature 24.1 view names with ADR 0014 6-workspace taxonomy + test `VIEW_ALIASES`; align Feature 5.1 HTML title assertion with `NotebookBridge Web Dashboard`; update bookmark wizard welcome copy and bug reporter default repo assertions. |
| Create | `tests/features/74_*.feature` – `80_*.feature` | 7 executable Gherkin feature files covering all 33 scenarios of Features 25.1–25.7. |
| Create | `tests/step_defs/test_74_*.py` – `test_79_*.py` & `tests/e2e/gui/conftest.py`, `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py` | Unmocked Flet control-tree test helpers, deterministic I/O boundary fixtures, and Playwright Tier 2 `@pytest.mark.gui_e2e` suite. |

---

## 7. Verification & Quality Gates

All Capability 25 implementation stories must pass:
1. [scripts/validate_all.sh](../../../scripts/validate_all.sh) (`uv sync --all-groups`, [sync_version.py](../../../scripts/sync_version.py), `ruff check .`, `ruff format --check .`, `ty check`, `uv run pytest`, `CISecurityGate`, `validate-mermaid`, [verify_published_packages.py](../../../scripts/verify_published_packages.py) `--mock`).
2. `uv run pytest -m gui_e2e` unconditionally in [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (with Playwright Chromium installed via `uv run playwright install --with-deps chromium`).
3. Zero broken document-relative file hyperlinks across all Markdown files.
