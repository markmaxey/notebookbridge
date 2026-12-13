# EGM Technical Design Spec: Capability 26 — Production GUI Parity, Full BDD/Security Hardening, Transitive SBOM & Affinity Documentation

**Date:** 2026-12-13
**Capability:** Capability 26 (Features 26.1–26.6)
**Target Version:** v3.4.0 (synchronized at Capability 26 close via [scripts/sync_version.py](../../../scripts/sync_version.py); [pyproject.toml](../../../pyproject.toml) remains `3.3.0` during Feature execution until release sync)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)
**Pre-Mortem Audit:** [docs/superpowers/specs/2026-12-13-cap26-pre-mortem-audit.md](2026-12-13-cap26-pre-mortem-audit.md)

---

## 1. Executive Summary, Problem Statement & Capability Overview

- **Capability:** Capability 26: Production GUI Parity, Full BDD/Security Hardening, Transitive SBOM & Affinity Documentation
- **Capability AC:** *End-users on Windows, macOS, Linux, and mobile viewports can authenticate and operate 100% of NotebookBridge workflows out of the box (including production `PlaywrightNotebookLMGateway`, Audio Studio gateways, `REMOTE_SERVER` dispatch, real `$0.00` `faster-whisper` / NotebookLM native media STT fallback, and UX enhancements); 100% of automated tests strictly use executable Gherkin BDD and pass a 3-OS CI matrix + real offline/live security & package probes in [scripts/validate_all.sh](../../../scripts/validate_all.sh); [sbom.py](../../../src/notebookbridge/packaging/sbom.py) emits the full transitive Python dependency closure from [uv.lock](../../../uv.lock); SemVer 2.0.0 is enforced; and affinity-organized documentation with validated Mermaid diagrams accurately documents every CLI command, GUI workspace, 3rd-party dependency, and consuming tool.*

### The Problem
Capability 25 wired the 6-workspace Flet `1.1.4` GUI and two-tier E2E harness, but deep inspection (recorded in [2026-12-13-cap26-pre-mortem-audit.md](2026-12-13-cap26-pre-mortem-audit.md)) revealed eight production, verification, supply-chain, and documentation gaps:
1. Launching `notebookbridge gui` leaves `target_gateway`, `audio_gateway`, and `audio_download_gateway` unwired (`None`), lacks a `notebookbridge auth` login workflow, ignores `REMOTE_SERVER` mode during ingestion dispatch, and omits cross-workspace error banners, `FilePicker` browse buttons on key path inputs, preset share-link import, and detailed source token inspection modals.
2. Fifty-three plain `def test_*` functions across 23 files (14 standalone files and 9 mixed [tests/step_defs/](../../../tests/step_defs/) files) bypass `pytest-bdd` Gherkin traceability; Tier 2 Playwright E2E covers only 3 scenarios across Workspaces 1, 2, 5, and 6 Settings; and CI runs solely on `ubuntu-latest` without a packaged binary startup probe.
3. [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) invoke `CISecurityGate().evaluate_vulnerabilities()` with no vulnerability input (a no-op exit 0), [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) still injects `MagicMock()` under `--live`, and `validate_all.sh --live` skips [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py).
4. [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) emits a hardcoded 2-package stub (`pytest 8.0.0`, `pydantic 2.6.0`) instead of the transitive dependency closure from [uv.lock](../../../uv.lock).
5. [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md), [CHANGELOG.md](../../../CHANGELOG.md), and [docs/architecture/](../../architecture/) contain phantom CLI commands (`notebooklm sync`, `notebookbridge ingest`, `notebookbridge doctor`), legacy `src/notebooklm/` and `OpenCV` references, missing changelog releases (`1.1.0`–`2.6.0`), and no SemVer 2.0.0 enforcement in [scripts/sync_version.py](../../../scripts/sync_version.py).
6. [AudioSTTFallbackPipeline](../../../src/notebookbridge/services/audio_downloader.py) returns a bracketed placeholder string when `stt_engine` is `None` rather than running `$0.00` local `faster-whisper` transcription or NotebookLM native media passthrough.

### Goals & Non-Goals
- **Goals:**
  1. Deliver out-of-the-box NotebookLM authentication (`notebookbridge auth` + GUI sign-in), default gateway wiring with explicit unauthenticated session guards, functional `REMOTE_SERVER` HTTP/WS execution, global error/toast banner, `FilePicker` browse controls, share-link import, and detailed source inspection modal.
  2. Achieve 100% Gherkin BDD compliance (`0` non-`@scenario` `test_*` functions across all [tests/](../../../tests/)), expand Tier 2 Playwright E2E across all 6 workspaces and error/dialog states, and run a 3-OS CI matrix (`ubuntu`, `windows`, `macos`) with PyInstaller startup smoke tests.
  3. Enforce real `pip-audit` + `bandit` security scanning in `CISecurityGate` / [validate_all.sh](../../../scripts/validate_all.sh) / [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) and unmocked `--live` canary & published-package probes.
  4. Generate standards-compliant SPDX 2.3 JSON SBOMs directly from [uv.lock](../../../uv.lock) + [pyproject.toml](../../../pyproject.toml) + `importlib.metadata`, excluding external SaaS endpoints.
  5. Reorganize [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) by functional affinity with verified CLI/GUI examples, accurate 3rd-party dependency disclosures (`Pillow`), preserved [HelpLinker](../../../src/notebookbridge/gui/help_linker.py) anchors, SemVer 2.0.0 + [CHANGELOG.md](../../../CHANGELOG.md) auditing, and `validate-mermaid`-clean Capability→Feature affinity diagrams.
  6. Replace the STT placeholder stub with `$0.00` `faster-whisper` local transcription + optional NotebookLM native media passthrough.
- **Non-Goals:**
  - Integrating paid cloud transcription or LLM APIs (Gemini API cost remains strictly `$0.00`).
  - Implementing Capability 27 periodic source watchlist monitoring or change diff summarization (deferred to Capability 27).
  - Bundling multi-hundred-megabyte Whisper neural model weights inside the base PyInstaller binary (users install optional `[stt]` / `faster-whisper` or enable NotebookLM native media passthrough).

---

## 2. Feature Breakdown, WSJF Mapping & User Stories

### Feature 26.1: Production GUI Gateway Wiring, `auth` Flow, `REMOTE_SERVER` Dispatch & UX Parity
- **Parent Capability:** Capability 26
- **Feature AC:** Adds `notebookbridge auth` CLI/GUI login flow, auto-wires `PlaywrightNotebookLMGateway` & Audio Studio gateways in `run_universal_app()`, implements real `REMOTE_SERVER` dispatch to `WebDashboard`, exposes `decode_share_link` preset import and `get_detailed_source_inspection()` modal, adds `FilePicker` browse buttons on Local Scan/Config/Extractor paths, and surfaces a global error/toast banner across all 6 workspaces.
- **Target Gherkin File:** `tests/features/81_gui_production_parity_ux.feature`
- **WSJF Score:** 13.33 (CoD: 40, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.1.1** (*Scenario 1: `notebookbridge auth` CLI & GUI Authentication*): Add lazy-imported `auth` subcommand (`--user-data-dir`, `--headless`, `--timeout`) to [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py), update [NotebookLMGateway](../../../src/notebookbridge/domain/protocols.py) `authenticate()` return compatibility, add `close()` lifecycle on [PlaywrightNotebookLMGateway](../../../src/notebookbridge/adapters/playwright_gateway.py), and add interactive (`headless=False`) sign-in trigger in [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).
  - **Story 26.1.2** (*Scenario 2: Default Gateway Auto-Wiring in GUI & Audio Studio*): Implement `AudioDownloadGatewayProtocol` (`download_audio_and_transcript()`) and explicit `has_saved_session()` unauthenticated guards on [PlaywrightNotebookLMGateway](../../../src/notebookbridge/adapters/playwright_gateway.py), and auto-wire default `PlaywrightNotebookLMGateway` instances in `run_universal_app()` and `NotebookBridgeUniversalApp` ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py)) using an `_UNSET` sentinel so explicit `None` and `UnconfiguredAudioGateway` / `build_target_provider(..., gateway=None)` unit contracts remain intact.
  - **Story 26.1.3** (*Scenario 3: Real `REMOTE_SERVER` Dispatch to `WebDashboard`*): Extract `ObsidianTargetProvider` and `build_target_provider` to `src/notebookbridge/gui/targets.py` (re-exported in [pipeline.py](../../../src/notebookbridge/gui/pipeline.py)) to prevent circular imports (`PM-8`), add `RemoteIngestRequest` + `POST /api/v1/jobs/ingest` on [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) using an injectable `job_executor` and clean HTTP `400` `DomainError` handling, and update `NotebookBridgeUniversalApp.execute_ingestion_job_async()` + `PipelineCoordinator.run_remote_ingestion()` to post jobs via `httpx` and subscribe/poll `/api/v1/events` & `/api/v1/status` when `_runtime_mode == "REMOTE_SERVER"`.
  - **Story 26.1.4** (*Scenarios 4 & 5: Preset Share Import, Detailed Token Modal, `FilePicker` Buttons & Global Error Banner*): Add `ViralityShareEngine.decode_share_link` import panel in [setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py); add **Inspect** modal backed by `SourceInspectorDashboard.get_detailed_source_inspection()` in [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py); centralize reusable `FilePicker` (`get_directory_path`, `pick_files`, `save_file`) helpers on `BaseWorkspace` ([_base.py](../../../src/notebookbridge/gui/workspaces/_base.py)) and wire browse buttons in [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), and [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py); and mount a dedicated `_error_banner_container` (with `"Clear Error"` button avoiding Flutter Web drawer `"Dismiss"` substring collisions) updated via defensive `getattr(self.app, "_sync_error_banner", None)` from both `_update_ui()` and `BaseWorkspace.record_error()`.

### Feature 26.2: 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification
- **Parent Capability:** Capability 26
- **Feature AC:** Converts all 14 standalone non-BDD test files and 36 plain `def test_*` functions (total 53 plain functions across 23 files per AST audit `PM-5`) to Gherkin `.feature` + `pytest-bdd` scenarios, expands Tier 1 & Tier 2 Playwright browser E2E across all 6 workspaces, dialogs, error branches, and GUI-launched `WebDashboard`, and adds a 3-OS CI matrix (`ubuntu`, `windows`, `macos`) with PyInstaller binary startup smoke verification.
- **Target Gherkin File:** `tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature`
- **WSJF Score:** 12.67 (CoD: 38, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.2.1** (*Scenario 1: 100% AST Gherkin BDD Compliance Migration*): Convert all 14 standalone non-BDD test files and all 36 plain `def test_*` functions across the 9 mixed [tests/step_defs/](../../../tests/step_defs/) files into Gherkin `.feature` files + `@scenario` step definitions, update [scripts/sync_version.py](../../../scripts/sync_version.py) and [AGENTS.md](../../../AGENTS.md) so version-sync targets the migrated BDD version test rather than deleted `tests/test_version.py`, update the migrated README rebranding test to check `notebookbridge.__version__`, and verify via AST scan that zero non-`@scenario` `test_*` functions exist anywhere under [tests/](../../../tests/).
  - **Story 26.2.2** (*Scenarios 2, 3 & 4: Full 6-Workspace Playwright Browser E2E Coverage*): Expand [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) + `82_bdd_compliance_cross_platform_gui_e2e.feature` to drive **Process & Targets**, **Audio Studio** (input validation + unauthenticated error banner), **Monitor & Extract** (including GUI-launched `WebDashboard` URL health + live DOM verification), **State, Settings & Diagnostics** (including unconfigured error banners, `HelpLinker` modal `"Close"` button, and detailed source inspection modal), and any untested Tier 1 callbacks.
  - **Story 26.2.3** (*Scenario 5: 3-OS CI Matrix & PyInstaller Startup Probe*): Upgrade [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) to run quality gates across `[ubuntu-latest, windows-latest, macos-latest]` (running `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`, and real `CISecurityGate`) and execute a PyInstaller build + `--help` startup smoke probe for the compiled `notebookbridge` executable.

### Feature 26.3: Real Security Gates (`pip-audit`/`bandit`) & Unmocked Live Probes
- **Parent Capability:** Capability 26
- **Feature AC:** Wires real `CVEAuditService` (`pip-audit`) + `ASTSecurityService` (`bandit`) execution into [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 6 via `CISecurityGate`, removes `MagicMock` shortcuts from [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) under `--live`, and includes `test_published_packages_probe_live` in `--live` verification.
- **Target Gherkin File:** `tests/features/83_validate_all_security_live_gates.feature`
- **WSJF Score:** 18.00 (CoD: 36, Job Size: 2)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.3.1** (*Scenario 1: Real `pip-audit` + `bandit` Execution in `CISecurityGate` & `validate_all.sh`*): Add `run_project_security_scan()` on `CISecurityGate` ([ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py)) normalizing `CVEAuditService` (`pip-audit`), `ASTSecurityService` (respecting [ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py) detector exclusions), and `uv run bandit -c pyproject.toml -r src -f json -q` findings into `CISecurityGate` schema; surface strict execution errors in [cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py); and wire `CISecurityGate().run_project_security_scan()` into [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 6 (`offline_cve_warn_only=True` only when offline and `CI` is unset) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (strict `offline_cve_warn_only=False`).
  - **Story 26.3.2** (*Scenarios 2 & 3: Unmocked Live Canary Probes & Published Package Probe in `--live`*): Remove `MagicMock` page factories from [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) so `NOTEBOOKLM_LIVE_SMOKE=true` uses real `PlaywrightNotebookLMGateway(user_data_dir=...)` against persistent Chromium session cookies and fails closed (never `pytest.skip`) when unauthenticated; update [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) to use `NOTEBOOKLM_RELEASE_TAG` or `f"v{notebookbridge.__version__}"`; and include [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) (`NOTEBOOKLM_CHECK_PUBLISHED=true`) in [scripts/validate_all.sh](../../../scripts/validate_all.sh) `--live` Step 9.

### Feature 26.4: Transitive Python Dependency SPDX 2.3 SBOM Generator
- **Parent Capability:** Capability 26
- **Feature AC:** Rewrites `SPDXSBOMGenerator` to resolve the full transitive closure of Python runtime and `dev`/`test`/`lint`/`audit` dependencies from [uv.lock](../../../uv.lock) and `importlib.metadata` (real pinned versions, SHA-256 checksums, PURLs, SPDX licenses, and `DEPENDS_ON`/`TEST_DEPENDENCY_OF` edges), strictly excluding external SaaS web interfaces.
- **Target Gherkin File:** `tests/features/84_transitive_sbom_generator.feature`
- **WSJF Score:** 17.00 (CoD: 34, Job Size: 2)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.4.1** (*Scenarios 1 & 2: Lockfile Transitive Closure, PURLs, Checksums & Licenses*): Rewrite `SPDXSBOMGenerator` in [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) to parse [uv.lock](../../../uv.lock) + [pyproject.toml](../../../pyproject.toml) via `tomllib` (keying `(norm_name, version)` to handle multi-version entries like `soupsieve` and parsing `dev-dependencies` tables), resolve the full transitive dependency graph for runtime and `dev`/`test`/`lint`/`audit` groups, extract wheel/sdist SHA-256 checksums, emit `pkg:pypi/<name>@<version>` PURL `externalRefs`, safely resolve SPDX licenses via `importlib.metadata` (catching `PackageNotFoundError` and mapping non-SPDX headers to `"NOASSERTION"`), sanitize `SPDXID` identifiers, and emit `DEPENDS_ON` and `TEST_DEPENDENCY_OF` relationships.
  - **Story 26.4.2** (*Scenario 3: SaaS Exclusion & Backward-Compatible Export*): Enforce explicit exclusion of external SaaS web interfaces (`notebooklm.google.com`, `AnythingLLM`, `LocalRAG` servers, IMAP hosts) from SBOM `packages`, update `"Tool: NotebookBridge SPDXSBOMGenerator-<version>"`, and preserve explicit `version` overrides and all existing [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py) API contracts.

### Feature 26.5: Affinity Documentation, Complete CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas
- **Parent Capability:** Capability 26
- **Feature AC:** Replaces phantom CLI commands, aligns [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [GLOSSARY.md](../../../GLOSSARY.md), and [docs/architecture/](../../architecture/) to real CLI + 6-workspace GUI workflows organized by functional affinity with complete CLI+GUI examples, documents all 3rd-party deps (`Pillow` vs `OpenCV`) & consuming tools, enforces SemVer 2.0.0 + [CHANGELOG.md](../../../CHANGELOG.md) backfill via [scripts/sync_version.py](../../../scripts/sync_version.py), and adds `validate-mermaid`-verified Capability→Feature diagrams.
- **Target Gherkin File:** `tests/features/85_affinity_docs_semver_mermaid.feature`
- **WSJF Score:** 12.00 (CoD: 36, Job Size: 3)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.5.1** (*Scenarios 1 & 2: Affinity-Organized Docs, Real CLI/GUI Examples & `HelpLinker` Anchor Integrity*): Reorganize [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), and [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md) by functional affinity covering all 8 real CLI subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`) and all 6 GUI workspaces with end-to-end CLI+GUI examples; eliminate phantom commands (`notebooklm sync`, `notebooklm test auth`, `notebookbridge ingest`, `notebookbridge doctor`); harden [HelpLinker](../../../src/notebookbridge/gui/help_linker.py) anchor/subsection matching against affinity headings.
  - **Story 26.5.2** (*Scenarios 3 & 4: 3rd-Party Dependency Matrix, `Pillow` Fix, SemVer 2.0.0 & `CHANGELOG.md` Backfill*): Document every runtime/optional 3rd-party dependency and consuming AI tool (`Google NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`) accurately; replace legacy `OpenCV` claims with `Pillow` across [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) / [docs/architecture/](../../architecture/); backfill missing release sections (`1.1.0`–`2.6.0`) in [CHANGELOG.md](../../../CHANGELOG.md); and upgrade [scripts/sync_version.py](../../../scripts/sync_version.py) to validate SemVer 2.0.0, [CHANGELOG.md](../../../CHANGELOG.md) completeness, affinity headings, and zero phantom CLI / broken relative links across active docs (excluding historical [CHANGELOG.md](../../../CHANGELOG.md)).
  - **Story 26.5.3** (*Scenario 5: Validated Mermaid Capability→Feature Atlas & `src/notebookbridge/` Architecture Sync*): Update [docs/architecture/](../../architecture/) ([1_Project_Overview.md](../../architecture/1_Project_Overview.md)–[8_Scenarios_View.md](../../architecture/8_Scenarios_View.md)) replacing all remaining `src/notebooklm/` / `notebooklm` CLI references with `src/notebookbridge/` / `notebookbridge`, add a comprehensive Capability→Feature affinity Mermaid atlas, and verify every diagram via `validate-mermaid`.

### Feature 26.6: Real `$0.00` Audio/Video STT Fallback & NotebookLM Native Media Passthrough
- **Parent Capability:** Capability 26
- **Feature AC:** Replaces the `AudioSTTFallbackPipeline` placeholder stub with a real pluggable `$0.00` local `faster-whisper` transcription fallback (keeping native captions Tier 1 for multi-target portability) plus an optional `$0.00` NotebookLM native YouTube/audio upload passthrough mode without paid Google Cloud APIs.
- **Target Gherkin File:** `tests/features/86_media_stt_google_passthrough.feature`
- **WSJF Score:** 16.00 (CoD: 32, Job Size: 2)
- **User Stories (1:1 Scenario Mapping):**
  - **Story 26.6.1** (*Scenario 1: `$0.00` Local `faster-whisper` Transcription Fallback*): Define `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]` in [pyproject.toml](../../../pyproject.toml) (synced to [uv.lock](../../../uv.lock) via `uv sync --all-groups`), implement `FasterWhisperSTTEngine` in [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) using `importlib.import_module("faster_whisper")` lazy loading (injectable `model_factory` for deterministic offline testing, keeping `ty check` clean without `--extra stt`), and wire `AudioSTTFallbackPipeline` to transcribe downloaded audio locally at `$0.00` API cost while keeping native captions Tier 1.
  - **Story 26.6.2** (*Scenarios 2 & 3: NotebookLM Native Media Passthrough & Actionable Error Reporting*): Add `upload_media_source(notebook_id, media_url, ...)` with fallback selector chains on [PlaywrightNotebookLMGateway](../../../src/notebookbridge/adapters/playwright_gateway.py); update `AudioSTTFallbackPipeline.process_audio_fallback()` to delegate to `passthrough_gateway` **before** `_download_audio()` without poisoning `transcript_path` cache; wire `passthrough_gateway` through `_MediaParams` + checkbox in [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py); and raise `MediaExtractionError` with actionable remediation steps when neither local STT nor NotebookLM passthrough is available.

---

## 3. Executable Gherkin Scenarios Specification

### 3.1 File: `tests/features/81_gui_production_parity_ux.feature`
```gherkin
Feature: 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity

  Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button
    Given the NotebookBridge CLI parser and mounted "State, Settings & Diagnostics" workspace
    When executing "notebookbridge auth" and clicking "Authenticate NotebookLM" with an injected PlaywrightNotebookLMGateway
    Then PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir and update session status

  Scenario: Executing NotebookLM sync and Audio Studio generation with default wired gateways
    Given a NotebookBridgeUniversalApp launched via run_universal_app or default gateway wiring
    When inspecting the app default target_gateway, audio_gateway, and audio_download_gateway
    Then all three gateways should resolve to wired PlaywrightNotebookLMGateway instances without Unconfigured errors

  Scenario: Dispatching ingestion jobs and streaming telemetry in REMOTE_SERVER mode
    Given a running WebDashboard server with a PipelineCoordinator job executor and NotebookBridgeUniversalApp set to "REMOTE_SERVER"
    When the user executes an ingestion job from Monitor & Extract targeting the remote endpoint
    Then NotebookBridgeUniversalApp should POST the job to "/api/v1/jobs/ingest" and stream 0 to 100 percent progress updates

  Scenario: Importing preset share links, inspecting detailed source tokens, and viewing global error banner
    Given a mounted NotebookBridgeUniversalApp with a preset share link, synced state entries, and a failing action
    When the user imports the share link, clicks "Inspect" on a state entry, and triggers a validation error in another workspace
    Then ViralityShareEngine.decode_share_link should apply the preset, the inspect modal should show char/word/token stats, and the global error banner should render on every workspace

  Scenario: Selecting paths with FilePicker browse buttons on Local Scan, Config, and Extractor tabs
    Given a mounted NotebookBridgeUniversalApp on a real Flet Session with FilePicker services
    When inspecting controls on Local & Cloud, Notebook Extractor, State Inspector, and Settings & Overrides
    Then FilePicker browse buttons should populate Local Directory Path, Export Output Directory, Sync History Export Path, and Config Export/Import Path
```

### 3.2 File: `tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature`
```gherkin
Feature: 26.2 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification

  Scenario: Auditing repository test suite confirms 100 percent Gherkin BDD compliance with zero unstructured tests
    Given all Python test modules under the tests directory
    When scanning the AST of every test module for functions named test_*
    Then zero plain test_* functions should exist without a pytest-bdd @scenario decorator

  Scenario: Driving Process & Targets, Audio Studio, Checkpoint, Tray, Extractor, and Diagnostics in Playwright browser E2E
    Given a live Flet web server running NotebookBridgeUniversalApp on an ephemeral localhost port
    When a Playwright Chromium browser interacts with Process & Targets, Audio Studio, Monitor & Extract, and State, Settings & Diagnostics
    Then all workspace forms, tabs, and state updates should succeed cleanly in the live Chromium DOM

  Scenario: Launching WebDashboard from Flet Monitor workspace and verifying live browser telemetry
    Given a live Flet web server running NotebookBridgeUniversalApp in Monitor & Extract
    When clicking "Launch WebDashboard" in the rendered Chromium UI and opening the reported dashboard URL
    Then WebDashboard should render "NotebookBridge Web Dashboard" with active WebSocket telemetry in Chromium

  Scenario: Verifying unconfigured error banners, Help dialog Close button, and untested Tier 1 widget callbacks
    Given a mounted Flet web UI and Tier 1 control trees for error, dialog, and FilePicker edge cases
    When triggering unconfigured validation errors and opening and closing the Help modal dialog
    Then the global error banner should display actionable guidance and clicking "Close" should dismiss the dialog

  Scenario: Verifying packaged PyInstaller binary startup smoke probe across target OS builds
    Given the GitHub Actions CI workflow definition and PyInstaller spec
    When inspecting CI jobs and invoking the startup smoke check
    Then CI should define ubuntu-latest, windows-latest, and macos-latest matrix jobs with PyInstaller binary startup verification
```

### 3.3 File: `tests/features/83_validate_all_security_live_gates.feature`
```gherkin
Feature: 26.3 Real Security Gates & Unmocked Live Probes in validate_all.sh

  Scenario: Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate
    Given CISecurityGate integrated with CVEAuditService and ASTSecurityService plus scripts/validate_all.sh
    When executing CISecurityGate.run_project_security_scan against src/ and inspecting validate_all.sh Step 6
    Then real pip-audit and bandit evaluations should execute and return non-zero exit codes whenever un-remediated high vulnerabilities or AST flaws exist

  Scenario: Executing validate_all.sh --live runs unmocked Google NotebookLM canary probes without MagicMock
    Given the live probe module tests/e2e/smoke/test_notebooklm_live_probe.py and scripts/validate_all.sh
    When inspecting live probe execution under NOTEBOOKLM_LIVE_SMOKE=true
    Then test_notebooklm_live_probe.py should instantiate real PlaywrightNotebookLMGateway without MagicMock page factories

  Scenario: Executing validate_all.sh --live includes published release package availability verification
    Given scripts/validate_all.sh and tests/e2e/smoke/test_published_packages_probe.py
    When inspecting --live execution and version resolution in test_published_packages_probe.py
    Then validate_all.sh --live should execute test_published_packages_probe.py using the live package version instead of hardcoded v3.0.0
```

### 3.4 File: `tests/features/84_transitive_sbom_generator.feature`
```gherkin
Feature: 26.4 Transitive Python Dependency SPDX 2.3 SBOM Generator

  Scenario: Generating SPDX 2.3 SBOM from uv.lock includes full transitive closure of runtime and test dependencies
    Given an SPDXSBOMGenerator configured with the repository pyproject.toml and uv.lock
    When generating an SPDX 2.3 SBOM for project "notebookbridge"
    Then the packages list should contain the full transitive closure of runtime and dev/test/lint/audit dependencies with DEPENDS_ON and TEST_DEPENDENCY_OF relationships

  Scenario: SBOM packages include real pinned versions, SHA-256 checksums, PURLs, and SPDX license identifiers
    Given an SPDX 2.3 SBOM generated from uv.lock and installed package metadata
    When inspecting dependency package entries such as flet, playwright, cryptography, and pytest
    Then every dependency entry should contain its real locked version, 64-char SHA-256 checksum, pkg:pypi PURL externalRef, and SPDX license string

  Scenario: SBOM strictly excludes external SaaS web interfaces such as NotebookLM and IMAP hosts
    Given an SPDX 2.3 SBOM generated by SPDXSBOMGenerator
    When inspecting all package names, download locations, and externalRefs
    Then no external SaaS web interface such as Google NotebookLM, AnythingLLM, or IMAP servers should appear as SBOM packages
```

### 3.5 File: `tests/features/85_affinity_docs_semver_mermaid.feature`
```gherkin
Feature: 26.5 Affinity Documentation, CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas

  Scenario: Verifying CLI and GUI documentation covers all real subcommands and 6 workspaces with examples
    Given README.md, docs/USER_GUIDE.md, and docs/ACCEPTANCE_TESTING.md
    When auditing documented CLI commands and GUI workspaces against src/notebookbridge/cli/__init__.py and WorkspaceName
    Then all 8 real CLI subcommands and all 6 GUI workspaces should be documented by functional affinity with zero phantom commands

  Scenario: Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md sections
    Given HelpLinker configured against the repository docs directory
    When retrieving Markdown content and URLs for every HelpTopic enum member
    Then every HelpTopic should resolve to a non-empty affinity section in docs/USER_GUIDE.md

  Scenario: Validating all 3rd-party dependencies and consuming target tools are documented accurately
    Given README.md, docs/USER_GUIDE.md, pyproject.toml, and src/notebookbridge/adapters/ocr_engine.py
    When auditing runtime dependencies, OCR preprocessing library references, and consuming target tools
    Then Pillow should be documented accurately without false OpenCV claims and all consuming tools and key dependencies should be listed

  Scenario: Enforcing SemVer 2.0.0 rules and CHANGELOG completeness in sync_version audit
    Given scripts/sync_version.py and CHANGELOG.md
    When running SemVer 2.0.0 validation and historical changelog completeness checks
    Then sync_version.py should accept valid SemVer 2.0.0 strings, reject malformed versions, and verify all release milestones exist in CHANGELOG.md

  Scenario: Validating Capability and Feature affinity Mermaid diagrams with validate-mermaid
    Given docs/architecture/*.md including the Capability-to-Feature affinity Mermaid atlas
    When running validate-mermaid across all architecture Markdown files
    Then every Mermaid diagram should parse with zero syntax errors and zero legacy src/notebooklm references
```

### 3.6 File: `tests/features/86_media_stt_google_passthrough.feature`
```gherkin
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
```

---

## 4. Technical Architecture, Interfaces & Pre-Mortem Hardening

### 4.1 Feature 26.1: Production GUI Gateway Wiring, `auth`, `REMOTE_SERVER` & UX Parity (`PM-1`, `PM-7`, `PM-8`)
1. **Protocol & Gateway Extensions ([protocols.py](../../../src/notebookbridge/domain/protocols.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)):**
   - Update `NotebookLMGateway.authenticate` in [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) to `def authenticate(self) -> bool | None: ...` (preserving backward compatibility with existing dummy test gateways returning `None` while allowing `PlaywrightNotebookLMGateway.authenticate(...) -> bool`).
   - On `PlaywrightNotebookLMGateway`:
     - Default `user_data_dir: str | Path | None = None` resolves `Path(user_data_dir or os.getenv("NOTEBOOKLM_USER_DATA_DIR") or "~/.config/notebooklm/playwright").expanduser()`, allowing offline tests to isolate sessions cleanly via `NOTEBOOKLM_USER_DATA_DIR`.
     - Store `self._playwright: Any = None` and `self._context: Any = None` alongside `self._page: Any = None`, and implement `close(self) -> None` to close context/stop Playwright and reset `self._page = self._context = self._playwright = None`.
     - Implement `has_saved_session(self) -> bool` inspecting `self.user_data_dir` for persisted Chromium cookies/storage files (`storage_state.json`, `cookies.json`, `Default/Cookies`, `Default/Network/Cookies`). When `self.page_factory is None` and `not self.has_saved_session()`, `select_notebook()`, `upload_source()`, `trigger_audio_overview()`, and `download_audio_and_transcript()` fail fast with `ValidationError("NotebookLM session is not authenticated. Run 'notebookbridge auth' or click 'Authenticate NotebookLM'.")` instead of launching headless Chromium on `about:blank` (preventing offline E2E hangs and allowing Tier 2 E2E to test the unauthenticated Audio Studio error banner cleanly).
     - Implement `authenticate(self, *, timeout_ms: int = 120_000) -> bool`: opens `NOTEBOOKLM_BASE_URL` with `self.user_data_dir`, waits up to `timeout_ms` for authenticated notebook selector resolution when interactive (`not self.headless`), persists context state, calls `self.close()`, and returns `True`.
     - Implement `AudioDownloadGatewayProtocol`:
       ```python
       def download_audio_and_transcript(
           self, handle: AudioOverviewArtifactHandle, target_dir: Path
       ) -> tuple[Path, Path, list[TranscriptSegment]]: ...
       ```
       Resolves `"download_audio"` fallback selectors or downloads `handle.audio_url` via `httpx`, writing `.mp3` and `_transcript.json` atomically into `target_dir`.
     - Implement `upload_media_source(self, notebook_id: str, media_url: str, *, title: str = "") -> str` using `"upload_media"` fallback selectors (`input[placeholder*='YouTube']`, `input[aria-label*='Paste URL']`, `button:has-text('YouTube')`, `button:has-text('Website')`) for Feature 26.6.
2. **`notebookbridge auth` CLI Subcommand ([src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)):**
   - Add `auth` subcommand with `--user-data-dir` (default `"~/.config/notebooklm/playwright"`), `--headless` (`action="store_true"`), and `--timeout` (`type=float, default=120.0`).
   - Handler `handle_auth(args)` lazy-imports `PlaywrightNotebookLMGateway` inside `handle_auth` (so `notebookbridge --help` and other commands never import `playwright.sync_api` eagerly), runs `.authenticate(timeout_ms=int(args.timeout * 1000))` in a `try/finally: gateway.close()`, prints status, and returns `0` (or `1` on `DomainError`).
3. **Default Gateway Auto-Wiring & Lifecycle Isolation ([src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Define `_UNSET: Final[Any] = object()` sentinel for `target_gateway`, `audio_gateway`, and `audio_download_gateway` in `NotebookBridgeUniversalApp.__init__`.
   - When omitted (`is _UNSET`), create a shared `PlaywrightNotebookLMGateway()` assigned to `self._target_gateway`, `self._audio_gateway`, and `self._audio_download_gateway`. When explicitly passed `None`, retain `None` so unit tests that intentionally pass `None` or test `UnconfiguredAudioGateway` directly remain 100% compatible.
   - Close any auto-wired gateway inside `page.on_disconnect` / `coordinator.shutdown()` (via `close()` if callable) so Playwright contexts/handles are never leaked.
   - `run_universal_app()` instantiates `NotebookBridgeUniversalApp(form_factor=form_factor)` so `notebookbridge gui` and `notebookbridge-gui` start with all 3 gateways wired.
   - Isolate `NOTEBOOKLM_USER_DATA_DIR` to an empty temporary directory in [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) (`flet_desktop_server_url` / `flet_mobile_server_url`) and offline Tier 1 GUI tests ([test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py)) so developer cookies at `~/.config/notebooklm/playwright` never trigger live Chromium in offline tests.
4. **Decoupled Target Factory & Real `REMOTE_SERVER` Dispatch (`src/notebookbridge/gui/targets.py`, [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Extract `ObsidianTargetProvider` and `build_target_provider` from [pipeline.py](../../../src/notebookbridge/gui/pipeline.py) into `src/notebookbridge/gui/targets.py` and re-export them from [pipeline.py](../../../src/notebookbridge/gui/pipeline.py) for full backward compatibility (`PM-8` zero circular import).
   - In [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), define `RemoteIngestRequest(BaseModel)` with fields: `target_backend: str`, `target_endpoint: str = ""`, `target_api_key: str = ""`, `vault_dir: str | None = None`, `max_words: int = 500_000`, `consolidation_mode: str = "full_sync"`, and `documents: list[dict[str, str]]`. Add `POST /api/v1/jobs/ingest`.
   - Inject optional `job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None` on `WebDashboard` / `create_app()` (wired by `PipelineCoordinator.start_dashboard_server()`). When `job_executor is None`, `POST /api/v1/jobs/ingest` invokes `ConsolidationService` + `build_target_provider` (imported from `targets.py`), publishes events via `await hub.publish_event(...)`, and catches `DomainError` / `ValidationError` returning `HTTPException(status_code=400, detail=str(exc))` rather than `500`.
   - Add `PipelineCoordinator.run_remote_ingestion(workspace_state, endpoint, progress_callback=...)` in [pipeline.py](../../../src/notebookbridge/gui/pipeline.py): serializes selected non-mock documents (`_collect_documents`), posts to `f"{endpoint.rstrip('/')}/api/v1/jobs/ingest"` via `httpx.post`, polls `GET /api/v1/events` (and updates local `HardenedEventHub` + progress `0 -> 25 -> 75 -> 100`), and raises `ValidationError` on HTTP 4xx/5xx or transport errors.
   - Update `NotebookBridgeUniversalApp.execute_ingestion_job_async()` to branch on `self._runtime_mode == "REMOTE_SERVER"` and invoke `coordinator.run_remote_ingestion(...)`.
5. **UX Parity Enhancements (`PM-7`):**
   - **Global Error / Toast Banner ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py)):** Mount a persistent `_error_banner_container = ft.Container(visible=False)` above `_content_container` inside `page.add(ft.Column([self._error_banner_container, self._content_container], expand=True))`. Add `NotebookBridgeUniversalApp._sync_error_banner()` updating only `_error_banner_container` (with button text `"Clear Error"` — strictly avoiding `"Dismiss"`, preventing substring collisions with Playwright's `has_text="Dismiss"` on Flutter Web `NavigationDrawer` scrims in [test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), while also tightening `_wait_for_drawer_closed` / `_click_open_navigation` to `re.compile(r"^Dismiss$")`) and calling `page.update()`, without rebuilding `_content_container` (preserving control-identity assertions in [test_78_gui_studio_monitor_diagnostics.py](../../../tests/step_defs/test_78_gui_studio_monitor_diagnostics.py)). Call `sync_fn = getattr(self.app, "_sync_error_banner", None); if callable(sync_fn): sync_fn()` defensively from both `_update_ui()` and `BaseWorkspace.record_error()` / `BaseWorkspace.update_page()` so minimal test host stubs (`_HostAppStub`, `_MinimalHost`, `_FallbackHost`) never fail.
   - **Shared `FilePicker` Helpers ([_base.py](../../../src/notebookbridge/gui/workspaces/_base.py)):** Move `_ensure_file_picker`, `_open_directory_picker`, `_open_file_picker`, and add `_open_save_file_picker` (`FilePicker.save_file()`) onto `BaseWorkspace`, reusing any existing `ft.FilePicker` in `page.services` (while `SetupPresetsWorkspace.build()` continues registering `ft.FilePicker` eagerly for [test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py)). Wire browse buttons onto:
     - [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py): `"Browse Scan Dir"` (`get_directory_path`) next to `"Local Directory Path"`
     - [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py): `"Browse Export Dir"` (`get_directory_path`) next to `"Export Output Directory"`
     - [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py): `"Browse History Export"` (`save_file`) next to `"Sync History Export Path"`, `"Browse Import Config"` (`pick_files`) next to `"Config Export/Import Path"`, and `"Browse Export Config"` (`save_file`) for new config export paths.
   - **Share Link Import ([setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py)):** Add `"Import Shared Preset URL"` `ft.TextField` + `"Import Share Link"` `ft.OutlinedButton` calling `self._virality.decode_share_link(url)`, registering the decoded preset in `self._presets`, updating dropdown options & active `target_backend`, and reporting `FriendlyErrorTranslator` on invalid links.
   - **Detailed Source Token Inspection Modal & Auth Button ([state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py)):** Add `"Inspect"` `ft.TextButton` on every State Inspector entry row calling `inspector.get_detailed_source_inspection(vm.source_id)` and opening `ft.AlertDialog` displaying `char_count`, `word_count`, `estimated_tokens`, `content_hash`, `file_type`, `sync_attempts`, and `content_preview` with `"Close"`. Add `"Authenticate NotebookLM"` button in **Preflight & Diagnostics** constructing `PlaywrightNotebookLMGateway(user_data_dir=session_dir_field.value, headless=False)` and running `.authenticate()` via `PipelineCoordinator.run_background_task`.

### 4.2 Feature 26.2: 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI (`PM-5`)
1. **Complete AST-Verified Gherkin BDD Migration (53 plain functions across 23 files):**
   - **14 Standalone Non-BDD Files (17 functions):**
     - Migrate [tests/test_ci_workflow.py](../../../tests/test_ci_workflow.py) (1), [tests/test_dockerfile.py](../../../tests/test_dockerfile.py) (1), [tests/test_package_build.py](../../../tests/test_package_build.py) (1), [tests/test_verify_packages_unit.py](../../../tests/test_verify_packages_unit.py) (1), [tests/test_version.py](../../../tests/test_version.py) (1), [tests/test_init.py](../../../tests/test_init.py) (1), [tests/test_readme_rebranding.py](../../../tests/test_readme_rebranding.py) (1), [tests/test_quickstart_docs.py](../../../tests/test_quickstart_docs.py) (2), and [tests/test_package_probe_docs.py](../../../tests/test_package_probe_docs.py) (2) into `tests/features/82a_packaging_ci_version_bdd.feature` + `tests/step_defs/test_82a_packaging_ci_version_bdd.py` (updating the rebranding assertion to check `notebookbridge.__version__` rather than `"2.3.0"`, and retiring the 9 plain standalone files).
     - Co-update [scripts/sync_version.py](../../../scripts/sync_version.py) (lines 70–79) and [AGENTS.md](../../../AGENTS.md) line 53 inside **Feature 26.2** so `sync_version.py` checks `tests/features/82a_packaging_ci_version_bdd.feature` and `tests/step_defs/test_82a_packaging_ci_version_bdd.py` rather than the retired `tests/test_version.py`.
     - Migrate [tests/test_domain_models_metadata.py](../../../tests/test_domain_models_metadata.py) (1), [tests/test_metadata_utils.py](../../../tests/test_metadata_utils.py) (1), and [tests/test_consolidation_yaml_metadata.py](../../../tests/test_consolidation_yaml_metadata.py) (1) into [tests/features/47_resource_metadata_retention.feature](../../../tests/features/47_resource_metadata_retention.feature) + [tests/step_defs/test_resource_metadata.py](../../../tests/step_defs/test_resource_metadata.py) (retiring the 3 standalone files).
     - Migrate [tests/e2e/smoke/test_fixtures.py](../../../tests/e2e/smoke/test_fixtures.py) (1) and [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) (2) into `tests/features/82b_smoke_fixtures_and_package_probes.feature` + `pytest-bdd` `@scenario` bindings in those two files (preserving `@pytest.mark.smoke` and `@pytest.mark.live_smoke`).
   - **9 Mixed `tests/step_defs/*.py` Files (36 plain functions):**
     - Convert embedded `def test_*` functions into `@scenario` bindings inside their matching `.feature` files:
       - [test_16_composite_pdf_parsers.py](../../../tests/step_defs/test_16_composite_pdf_parsers.py) (2) -> [16_composite_pdf_parsers.feature](../../../tests/features/16_composite_pdf_parsers.feature)
       - [test_40_hardened_event_hub.py](../../../tests/step_defs/test_40_hardened_event_hub.py) (3) -> [40_hardened_event_hub.feature](../../../tests/features/40_hardened_event_hub.feature)
       - [test_41_atomic_state_store.py](../../../tests/step_defs/test_41_atomic_state_store.py) (5) -> [41_atomic_state_store.feature](../../../tests/features/41_atomic_state_store.feature)
       - [test_42_subprocess_guard.py](../../../tests/step_defs/test_42_subprocess_guard.py) (4) -> [42_subprocess_guard.feature](../../../tests/features/42_subprocess_guard.feature)
       - [test_62_payload_cache_index.py](../../../tests/step_defs/test_62_payload_cache_index.py) (2) -> [62_payload_cache_index.feature](../../../tests/features/62_payload_cache_index.feature)
       - [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) (10) -> [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature)
       - [test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) (2) -> [74a_gui_state_pipeline.feature](../../../tests/features/74a_gui_state_pipeline.feature)
       - [test_layer14_1_audio_studio.py](../../../tests/step_defs/test_layer14_1_audio_studio.py) (1) -> [layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature)
       - [test_webhook_relay.py](../../../tests/step_defs/test_webhook_relay.py) (7) -> [webhook_relay.feature](../../../tests/features/webhook_relay.feature)
   - Implement Scenario 1 of `tests/step_defs/test_82_bdd_compliance_cross_platform_gui_e2e.py` (backed by `tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature`) to parse every `.py` file under [tests/](../../../tests/) via `ast.walk()` and assert zero `FunctionDef` / `AsyncFunctionDef` named `test_*` lack a `@scenario` decorator. Update [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) Gherkin Traceability Matrix where existing features gain scenarios.
2. **Expanded Tier 2 Playwright Rendered-UI E2E (`@pytest.mark.gui_e2e`):**
   - Expand [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) (adding `scenarios("../../features/82_bdd_compliance_cross_platform_gui_e2e.feature")` or dedicated Tier 2 E2E step file `tests/e2e/gui/test_82_gui_full_matrix_e2e.py`) to test:
     - **Process & Targets**: Scrub & Deduplicate, Consolidation Mode selection, Dry-Run Compaction preview, and Obsidian sync.
     - **Audio Studio**: Positive-integer `Target Length` validation error + `Generate Audio Overview` unauthenticated error banner (triggered by `PlaywrightNotebookLMGateway.has_saved_session() == False`).
     - **Monitor & Extract**: Clicking `"Launch WebDashboard"`, opening the live returned URL in a second Playwright page, and asserting `"NotebookBridge Web Dashboard"` + WebSocket `"Connected"`.
     - **State, Settings & Diagnostics**: Opening Help dialog (`"View Help"`), clicking `"Close"`, verifying global error banner + `"Clear Error"`.
3. **3-OS CI Matrix + PyInstaller Binary Smoke ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml)):**
   - Convert `test` job to `strategy.matrix.os: [ubuntu-latest, windows-latest, macos-latest]` (`fail-fast: false`), running `uv sync --all-groups`, OS-appropriate Playwright browser install (`--with-deps chromium` on Linux, `chromium` on Windows/macOS), `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `uv run pytest`, and real `CISecurityGate`.
   - Add `package-smoke` job (matrix across `[ubuntu-latest, windows-latest, macos-latest]`) building `uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean` and invoking `./dist/notebookbridge --help` (`dist\notebookbridge.exe --help` on Windows) to verify exit code `0`.

### 4.3 Feature 26.3: Real Security Gates & Unmocked Live Probes (`PM-2`)
1. **Real Scanner Integration in `CISecurityGate` ([ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py), [cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py), [ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py)):**
   - Add `strict: bool = False` option on `CVEAuditService.audit_dependencies()` so `strict=True` returns an explicit `{"name": "pip-audit", "version": "0.0.0", "id": "AUDIT_EXECUTION_ERROR", "error": ...}` entry on tool/network failure instead of silently returning `[]`.
   - In [ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py), honor `# nosec` / `# nosec B108` inline suppression comments (using `# nosec B108` on line 174 `"/tmp/"`, `"/var/tmp/"` — never `# noqa: S108` which triggers `RUF100` under [pyproject.toml](../../../pyproject.toml) rules) so detector pattern strings do not self-flag.
   - Add `run_project_security_scan(self, target_dir: Path | str = "src", *, run_cve_audit: bool = True, run_ast_scan: bool = True, run_bandit: bool = True, offline_cve_warn_only: bool = False) -> CISecurityReport` on `CISecurityGate`:
     - Normalizes every `CVEAuditService` finding (`{"name", "version", "id", "fix_versions"}`) into `{"cve_id": vul["id"], "package": vul["name"], "severity": "HIGH", "remediated": False, "details": ...}` (or records a warning without failing when `id == "AUDIT_EXECUTION_ERROR"` and `offline_cve_warn_only=True`).
     - Normalizes `ASTSecurityService` findings (`severity.upper()`, `rule_id`, `filename:line_number`).
     - Runs `uv run bandit -c pyproject.toml -r src -f json -q` and normalizes any `results` entries (`issue_severity`, `test_id`, `filename:line_number`, `issue_text`).
     - Calls `self.evaluate_vulnerabilities(normalized_vulns, raw_log=...)`.
   - Update [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 6 (`offline_cve_warn_only=True` when `CI` is unset, `False` when `CI=true`) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (`offline_cve_warn_only=False`) to run `CISecurityGate().run_project_security_scan()`.
2. **Unmocked `--live` Probes ([test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py), [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py), [scripts/validate_all.sh](../../../scripts/validate_all.sh)):**
   - Remove `MagicMock` from `when_executing_live_probe` and `when_uploading_multi_source_payload` in [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py); instantiate real `PlaywrightNotebookLMGateway(user_data_dir=Path(os.getenv("NOTEBOOKLM_USER_DATA_DIR", "~/.config/notebooklm/playwright")), headless=True)`. When `NOTEBOOKLM_LIVE_SMOKE=true`, missing or expired credentials **must fail** (never `pytest.skip`) with actionable `notebookbridge auth` guidance (`pytest.skip` is allowed only when `NOTEBOOKLM_LIVE_SMOKE` is not enabled).
   - Replace hardcoded `tag="v3.0.0"` in [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) with `os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"` (keeping `v3.0.0` only in unit tests that explicitly pass a mock tag).
   - Update [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 9 (`--live`) to set `NOTEBOOKLM_CHECK_PUBLISHED=true` and include [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) alongside [test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py) and [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py).

### 4.4 Feature 26.4: Transitive Python Dependency SPDX 2.3 SBOM Generator (`PM-3`)
1. **`uv.lock` + `pyproject.toml` + `importlib.metadata` Resolver ([src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py)):**
   - Parse [uv.lock](../../../uv.lock) using Python stdlib `tomllib`:
     - Index every `[[package]]` record by `(norm_name, version)` (because platform-split packages such as `soupsieve` appear with multiple versions: `2.10` and `4.1.4`), plus a lookup table `by_name[norm_name]`.
     - Parse both list-shaped `package.dependencies` and dict-shaped `package.dev-dependencies` (`{"dev": [...], "lint": [...], "test": [...], "audit": [...]}` on the root `notebookbridge` package).
     - Extract best available `sha256` from `wheels[0].hash` or `sdist.hash` (`"sha256:<hex>"`).
   - Walk transitive closure from `[project].dependencies` (runtime -> `DEPENDS_ON`) and `[dependency-groups]` (`dev`, `test`, `lint`, `audit` -> `TEST_DEPENDENCY_OF` targeting `SPDXRef-Package-<project_name>`), plus inter-package `DEPENDS_ON` edges.
   - Enrich each package with:
     - Unique sanitized `SPDXID`: `SPDXRef-Package-<sanitized-name>` (appending `-{version}` whenever `len(by_name[norm_name]) > 1` to guarantee SPDX 2.3 uniqueness).
     - `externalRefs`: `[{"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": f"pkg:pypi/{norm_name}@{pkg_version}"}]`.
     - `licenseConcluded` / `licenseDeclared`: resolved via `importlib.metadata.metadata(pkg_name)` (`PackageNotFoundError` caught cleanly for non-Linux platform packages such as `colorama`, `macholib`, `pefile`, `pywin32-ctypes`, `httpx2-jsfetch` -> `"NOASSERTION"`), checking `License-Expression` (PEP 639) first, then mapping standard OSI `Classifier` entries (`MIT License` -> `MIT`, `Apache Software License` -> `Apache-2.0`, `BSD License` -> `BSD-3-Clause`, `Mozilla Public License 2.0` -> `MPL-2.0`, `ISC License` -> `ISC`) and falling back to `"NOASSERTION"` for raw non-SPDX headers.
     - `checksums`: `[{"algorithm": "SHA256", "checksumValue": hex_digest}]` from [uv.lock](../../../uv.lock) (root package computes SHA-256 over [pyproject.toml](../../../pyproject.toml) + [uv.lock](../../../uv.lock); `"0"*64` fallback applies only to non-root editable/VCS packages lacking lockfile hashes).
     - `filesAnalyzed: False`, `downloadLocation: "NOASSERTION"`, and honoring explicit `version` argument passed to `generate_spdx_sbom(project_name=..., version=...)`.
   - Set `"Tool: NotebookBridge SPDXSBOMGenerator-<version>"` and strictly exclude external SaaS web interfaces (`notebooklm.google.com`, `AnythingLLM`, `LocalRAG` hosts, IMAP servers).

### 4.5 Feature 26.5: Affinity Documentation, Complete CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas (`PM-6`)
1. **Functional-Affinity Documentation & `HelpLinker` Hardening ([README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [GLOSSARY.md](../../../GLOSSARY.md)):**
   - Organize user workflows around the 6 functional affinities matching `WorkspaceName`:
     1. *Setup, Accounts, Bookmarks & Presets*
     2. *Source Discovery, Crawling, Email, Cloud & Media*
     3. *Cleaning, Pruning, Clustering, Compaction & Multi-Target Sync*
     4. *Audio Studio & Citation Lineage*
     5. *Monitoring, Checkpoints, System Tray & Local Extraction*
     6. *State Inspection, Config Portability, Auth & Diagnostics*
   - Provide complete copy-pasteable CLI + GUI examples covering all 8 real CLI subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`) and all 6 GUI workspaces; eliminate every phantom command (`notebooklm sync`, `notebooklm test auth`, `notebookbridge ingest`, `notebookbridge doctor`).
   - Add a **3rd-Party Dependencies & Consuming Target Tools Matrix** accurately documenting `flet` / `flet-web`, `playwright`, `fastapi` / `uvicorn`, `trafilatura` / `beautifulsoup4`, `pdfplumber` / `python-docx` / `python-pptx` / `openpyxl`, `pytesseract` + `Pillow` (removing all false `OpenCV` / `cv2` claims from [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), and [docs/architecture/](../../architecture/)), `cryptography`, `tenacity`, `faster-whisper` (optional), and consuming targets (`Google NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian` / `Logseq`).
   - Update `HelpLinker.get_help_markdown()` in [help_linker.py](../../../src/notebookbridge/gui/help_linker.py) to match explicit `<a id="...">` anchors or exact slugified headings first, then full-token-subset matches (`anchor_tokens <= header_tokens`), before partial-token fallback, and capture subsections until a heading of equal or higher level (`level <= matched_level`), ensuring both affinity headings in [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) and existing [test_20_gui_help_linker.py](../../../tests/step_defs/test_20_gui_help_linker.py) fixtures pass cleanly.
2. **SemVer 2.0.0 & [CHANGELOG.md](../../../CHANGELOG.md) Backfill ([scripts/sync_version.py](../../../scripts/sync_version.py), [CHANGELOG.md](../../../CHANGELOG.md)):**
   - Add `validate_semver(version: str) -> bool` using strict SemVer 2.0.0 regex (`^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$`).
   - Backfill missing historical release sections in [CHANGELOG.md](../../../CHANGELOG.md) (`1.1.0`, `1.2.0`, `1.3.0`, `1.4.0`, `2.0.0`, `2.1.0`, `2.2.0`, `2.3.0`, `2.4.0`, `2.5.0`, `2.6.0`) aligned to Capabilities 4–17 in ADR 0009, and audit milestone completeness (`1.0.0`–`3.3.0` + canonical version) in `sync_version.py`.
   - Update `sync_version.py` target patterns to match the affinity-structured [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) and scan active docs ([README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md), [docs/architecture/](../../architecture/))—explicitly excluding historical [CHANGELOG.md](../../../CHANGELOG.md)—for phantom CLI commands and broken document-relative Markdown links.
3. **Architecture Sync & Mermaid Atlas ([docs/architecture/](../../architecture/)):**
   - Update [1_Project_Overview.md](../../architecture/1_Project_Overview.md)–[8_Scenarios_View.md](../../architecture/8_Scenarios_View.md) replacing all stale `src/notebooklm/` and `notebooklm` CLI strings with `src/notebookbridge/` / `notebookbridge`, add a validated Capability→Feature affinity Mermaid diagram atlas, and run `validate-mermaid docs/architecture/*.md`.

### 4.6 Feature 26.6: Real `$0.00` Audio/Video STT Fallback & NotebookLM Native Media Passthrough (`PM-4`)
1. **`FasterWhisperSTTEngine` ([pyproject.toml](../../../pyproject.toml), [audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py)):**
   - Declare optional dependency group `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]` in [pyproject.toml](../../../pyproject.toml) (synced via `uv sync --all-groups`) so base installs stay lightweight and `uv add --optional stt` / `--extra stt` works cleanly.
   - Define `STTEngineProtocol` (`def transcribe(self, audio_path: str) -> str | dict[str, Any]: ...`) and `FasterWhisperSTTEngine(model_size: str = "base", device: str = "cpu", compute_type: str = "int8", model_factory: Callable[..., Any] | None = None)` with `is_available() -> bool` lazy-loading via `importlib.import_module("faster_whisper")` (never a static `from faster_whisper import ...`, keeping `uv run ty check` green without `--extra stt`).
   - Keep native captions (YouTube captions, Vimeo VTT, Apple Podcast RSS transcripts) as **Tier 1** for multi-target portability.
2. **NotebookLM Native Media Passthrough ([playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py), [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), [test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py)):**
   - Update `AudioSTTFallbackPipeline.process_audio_fallback(media_url, downloads_dir, stt_engine=None, *, passthrough_gateway=None, notebook_id="default")`:
     1. Check local cached transcript (`transcript_path.exists()` and non-empty) -> return cached result.
     2. Resolve local STT engine (`stt_engine` or `self.stt_engine`, else `FasterWhisperSTTEngine()` if `is_available()`). If an available local engine exists, call `_download_audio()` + `_transcribe()` and write `transcript_path`.
     3. Else if `passthrough_gateway` is provided (with `upload_media_source`), delegate **before** `_download_audio()` via `passthrough_gateway.upload_media_source(notebook_id, media_url)`, returning `AudioFallbackResult(audio_path="", transcript_path="", transcript=f"[Delegated to NotebookLM native media transcription ({remote_id}): {media_url}]", cached=False, status="passthrough_notebooklm")` without writing to `transcript_path` (preventing cache poisoning).
     4. Else raise `MediaExtractionError("No local STT engine (install 'faster-whisper') and no NotebookLM passthrough gateway configured.")` — **never** returning the legacy bracketed placeholder string.
   - Update Scenario 3 in [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) (`when_attempting_audio_download_fallback`) to pass `stt_engine=MockSTTEngine()` so the unaccessible-URL download failure scenario continues exercising `_download_audio()` cleanly in standard `uv sync --all-groups` environments without `faster-whisper`.
   - Wire `"NotebookLM Native Media Passthrough"` checkbox + `_MediaParams.passthrough_enabled` in [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) passing `passthrough_gateway=getattr(self.app, "_target_gateway", None)` when enabled.

---

## 5. Alternatives Considered

1. **Alternative 1: Keep `stt_engine=None` returning placeholder text or require OpenAI Whisper Cloud API**
   - *Rejected by author:* Returning placeholder text silently corrupts user notebooks with fake strings, and paid cloud transcription violates the project's `$0.00` API cost guarantee. Lazy-loaded local `faster-whisper` plus optional NotebookLM native media passthrough delivers real transcription at `$0.00`.
2. **Alternative 2: Use `syft` / external CLI binary for SPDX SBOM generation**
   - *Rejected by author:* Requiring an external Go binary breaks offline `uv run pytest` and [scripts/build_packages.sh](../../../scripts/build_packages.sh) portability across Linux/macOS/Windows CI runners. Parsing [uv.lock](../../../uv.lock) + [pyproject.toml](../../../pyproject.toml) + `importlib.metadata` with Python's stdlib `tomllib` requires zero new external tools and produces deterministic, testable SPDX 2.3 JSON.
3. **Alternative 3: Only migrate the 14 standalone `tests/test_*.py` files to Gherkin BDD**
   - *Rejected by author:* Static AST auditing (`PM-5`) proved 36 plain `def test_*` functions are embedded inside 9 [tests/step_defs/](../../../tests/step_defs/) files. Leaving them untouched would violate the global 100% Gherkin BDD standard in [AGENTS.md](../../../AGENTS.md).
4. **Alternative 4: Import `PipelineCoordinator` directly inside `web_dashboard.py` for `REMOTE_SERVER` mode**
   - *Rejected by author:* [pipeline.py](../../../src/notebookbridge/gui/pipeline.py) already imports `WebDashboard` and `create_dashboard_server` from [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py); a reverse top-level import creates a circular dependency and breaks bare `WebDashboard()` instantiation. Relocating `build_target_provider` to `src/notebookbridge/gui/targets.py` and injecting an optional `job_executor` callable decouples both cleanly.

---

## 6. Detailed Implementation File Manifest

| File | Action | Feature | Rationale |
| :--- | :--- | :--- | :--- |
| [pyproject.toml](../../../pyproject.toml) & [uv.lock](../../../uv.lock) | Modify | 26.6 | Add `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]` and sync lockfile via `uv sync --all-groups`. |
| [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) | Modify | 26.1 | Align `NotebookLMGateway.authenticate() -> bool \| None` protocol signature. |
| [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) | Modify | 26.1, 26.6 | Add `NOTEBOOKLM_USER_DATA_DIR` default resolution, `has_saved_session()`, `close()`, `authenticate() -> bool`, `download_audio_and_transcript()` (`AudioDownloadGatewayProtocol`), and `upload_media_source()`. |
| [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py) | Modify | 26.1 | Add lazy-imported `auth` subcommand (`--user-data-dir`, `--headless`, `--timeout`) and `handle_auth`. |
| `src/notebookbridge/gui/targets.py` | Create | 26.1 | Shared `ObsidianTargetProvider` & `build_target_provider` module preventing `pipeline.py` <-> `web_dashboard.py` circular imports. |
| [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) & [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) | Modify | 26.1, 26.2 | Add `"notebookbridge.gui.targets"` to PyInstaller `hiddenimports`. |
| [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) | Modify | 26.1 | Auto-wire default gateways (`_UNSET` sentinel), close gateways on disconnect/shutdown, route `REMOTE_SERVER` mode in `execute_ingestion_job_async()`, mount global `_error_banner_container` (`"Clear Error"`) + `_sync_error_banner()`. |
| [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) | Modify | 26.1 | Re-export `ObsidianTargetProvider` / `build_target_provider`, add `run_remote_ingestion()` via `httpx`, and inject `job_executor` into `start_dashboard_server()`. |
| [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) | Modify | 26.1 | Add `RemoteIngestRequest`, `POST /api/v1/jobs/ingest` (with HTTP `400` `DomainError` handling), and optional `job_executor`. |
| [src/notebookbridge/gui/workspaces/\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py) | Modify | 26.1 | Centralize reusable `FilePicker` (`get_directory_path`, `pick_files`, `save_file`) helpers and call defensive `getattr(self.app, "_sync_error_banner", None)` on `record_error()` / `update_page()`. |
| [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) | Modify | 26.1 | Add `"Import Share Link"` input + button calling `ViralityShareEngine.decode_share_link()`. |
| [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) | Modify | 26.1, 26.6 | Add `"Browse Scan Dir"` `FilePicker` button and `"NotebookLM Native Media Passthrough"` option in Media & Recommender. |
| [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) | Modify | 26.1 | Add `"Browse Export Dir"` `FilePicker` button and dispatch `REMOTE_SERVER` mode via `execute_ingestion_job_async()`. |
| [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py) | Modify | 26.1 | Add `"Inspect"` modal (`get_detailed_source_inspection()`), `"Browse History Export"` / `"Browse Import Config"` / `"Browse Export Config"` `FilePicker` buttons, and interactive `"Authenticate NotebookLM"` button. |
| [src/notebookbridge/services/ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py) | Modify | 26.3 | Add `run_project_security_scan()` normalizing `CVEAuditService`, `ASTSecurityService`, and `bandit -c pyproject.toml` results. |
| [src/notebookbridge/services/cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py) | Modify | 26.3 | Add `strict` mode surfacing tool/network failures instead of returning `[]`. |
| [src/notebookbridge/services/ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py) | Modify | 26.3 | Respect `# nosec` / `# nosec B108` comments on detector constant lines. |
| [scripts/validate_all.sh](../../../scripts/validate_all.sh) | Modify | 26.3 | Wire `CISecurityGate().run_project_security_scan()` in Step 6 and include [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) in `--live` Step 9. |
| [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) | Modify | 26.2, 26.3 | Expand to 3-OS matrix (`ubuntu-latest`, `windows-latest`, `macos-latest`), wire strict `CISecurityGate`, and add PyInstaller startup smoke job. |
| [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) | Modify | 26.4 | Rewrite `SPDXSBOMGenerator` to emit full transitive closure from [uv.lock](../../../uv.lock), [pyproject.toml](../../../pyproject.toml), and `importlib.metadata` with PURLs, real SHA-256 digests, SPDX licenses, and SaaS exclusion. |
| [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) & [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) | Modify | 26.6 | Add `FasterWhisperSTTEngine` (`importlib.import_module`), pre-download NotebookLM native media passthrough without cache poisoning, strict `MediaExtractionError`, and pass `MockSTTEngine()` in Scenario 3 download failure step. |
| [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) | Modify | 26.5 | Replace legacy `OpenCV` docstring reference with `Pillow`. |
| [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) | Modify | 26.5 | Harden anchor/slug/subset matching and heading-level subsection extraction for affinity-organized headings. |
| [scripts/sync_version.py](../../../scripts/sync_version.py) & [AGENTS.md](../../../AGENTS.md) | Modify | 26.2, 26.5 | Retarget retired `tests/test_version.py` reference to `tests/step_defs/test_82a_packaging_ci_version_bdd.py` in Feature 26.2; add SemVer 2.0.0 validation, [CHANGELOG.md](../../../CHANGELOG.md) audit, affinity heading patterns, and active-doc phantom-CLI/link checks in Feature 26.5. |
| [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md), [CHANGELOG.md](../../../CHANGELOG.md), [GLOSSARY.md](../../../GLOSSARY.md) | Modify | 26.5 | Reorganize by 6 functional affinities, document all 8 CLI commands + 6 GUI workspaces + 3rd-party deps (`Pillow`) + consuming tools, backfill [CHANGELOG.md](../../../CHANGELOG.md) (`1.1.0`–`2.6.0`). |
| [docs/architecture/](../../architecture/) | Modify | 26.5 | Purge `src/notebooklm/` strings, update C4 + 4+1 views, add Capability→Feature affinity Mermaid atlas, validate with `validate-mermaid`. |
| [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py), [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) | Modify | 26.2, 26.3 | Remove `MagicMock` in `--live` probes (fail closed when unauthenticated), use `NOTEBOOKLM_RELEASE_TAG` / `notebookbridge.__version__`, and convert smoke tests to `@scenario` BDD. |
| [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py), [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py), & [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py) | Modify | 26.2 | Isolate `NOTEBOOKLM_USER_DATA_DIR` to temp dirs for offline tests, scope drawer `"Dismiss"` locator to `^Dismiss$`, and expand Playwright rendered-UI E2E across Workspaces 3–6, GUI-launched `WebDashboard`, dialogs, and error banners (`"Clear Error"`). |
| 14 standalone files ([tests/test\_\*.py](../../../tests/), [test_fixtures.py](../../../tests/e2e/smoke/test_fixtures.py), [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py)) & 9 mixed [tests/step_defs/](../../../tests/step_defs/) files ([test_16](../../../tests/step_defs/test_16_composite_pdf_parsers.py), [test_40](../../../tests/step_defs/test_40_hardened_event_hub.py), [test_41](../../../tests/step_defs/test_41_atomic_state_store.py), [test_42](../../../tests/step_defs/test_42_subprocess_guard.py), [test_62](../../../tests/step_defs/test_62_payload_cache_index.py), [test_70](../../../tests/step_defs/test_70_universal_cross_platform_gui.py), [test_74a](../../../tests/step_defs/test_74a_gui_state_pipeline.py), [test_layer14_1](../../../tests/step_defs/test_layer14_1_audio_studio.py), [test_webhook_relay](../../../tests/step_defs/test_webhook_relay.py)) | Migrate/Modify | 26.2 | Convert all 53 plain `def test_*` functions to Gherkin `.feature` + `@scenario` step definitions (linking [16_composite_pdf_parsers.feature](../../../tests/features/16_composite_pdf_parsers.feature), [40_hardened_event_hub.feature](../../../tests/features/40_hardened_event_hub.feature), [41_atomic_state_store.feature](../../../tests/features/41_atomic_state_store.feature), [42_subprocess_guard.feature](../../../tests/features/42_subprocess_guard.feature), [47_resource_metadata_retention.feature](../../../tests/features/47_resource_metadata_retention.feature), [62_payload_cache_index.feature](../../../tests/features/62_payload_cache_index.feature), [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature), [74a_gui_state_pipeline.feature](../../../tests/features/74a_gui_state_pipeline.feature), [layer14_1_audio_studio.feature](../../../tests/features/layer14_1_audio_studio.feature), [webhook_relay.feature](../../../tests/features/webhook_relay.feature)) and retire plain standalone files. |
| `tests/features/81_*.feature`–`86_*.feature` (`82a`, `82b`) & `tests/step_defs/test_81_*.py`–`test_86_*.py` (`test_82a`) | Create | 26.1–26.6 | Executable Gherkin BDD specs and `pytest-bdd` step definitions for Features 26.1–26.6 and migrated standalone suites. |
