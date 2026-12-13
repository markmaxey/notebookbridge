# Pre-Mortem Fragility Audit: Capability 26 — Production GUI Parity, Full BDD/Security Hardening, Transitive SBOM & Affinity Documentation

**Date:** 2026-12-13
**Capability:** Capability 26 (Features 26.1–26.6)
**Target Version:** v3.4.0
**Scope:** [src/notebookbridge/gui/](../../../src/notebookbridge/gui/), [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py), [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [scripts/validate_all.sh](../../../scripts/validate_all.sh), [scripts/sync_version.py](../../../scripts/sync_version.py), and [tests/](../../../tests/)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)

---

## 1. Executive Summary

Deep inspection of the target production and verification files across [src/notebookbridge/gui/](../../../src/notebookbridge/gui/), [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py), [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [scripts/validate_all.sh](../../../scripts/validate_all.sh), [scripts/sync_version.py](../../../scripts/sync_version.py), and [tests/](../../../tests/) uncovered **8 concrete fragility modes** (3 Critical, 4 High, 1 Medium). Every finding below maps directly to a mandatory hardening action in the Capability 26 EGM Technical Specification.

---

## 2. Pre-Mortem Incident Reports

### PM-1: Unwired Default Gateways and No-Op `REMOTE_SERVER` Dispatch Break Out-of-the-Box GUI Workflows

**Severity:** Critical
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`__init__`, `execute_ingestion_job_async`, `run_universal_app`), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`build_target_provider`, `UnconfiguredAudioGateway`, `UnconfiguredAudioDownloadGateway`), [src/notebookbridge/gui/workspaces/audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py), [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)
**Fragility type:** Load-bearing defaults & Coincidental correctness

#### What happened
An end-user installed NotebookBridge, launched `notebookbridge gui`, kept the default `NotebookLM` target backend, queued local documents, and clicked **Execute Ingestion Job** or **Generate Audio Overview**. Both failed immediately with `ValidationError` (*"NotebookLM target requires an authenticated NotebookLMGateway"* / *"Audio Studio gateway is not configured"*), and users had no `notebookbridge auth` command or GUI sign-in button to capture browser credentials. When a user switched `Runtime Mode` to `REMOTE_SERVER` and pointed `Remote Server Endpoint` at a remote `WebDashboard`, clicking **Execute Ingestion Job** ignored the remote endpoint completely and executed locally.

#### The change that caused it
Capability 25 wired the 6 workspaces to `PipelineCoordinator` and `AudioStudioWorkspace` using injectable gateway arguments (`target_gateway=None`, `audio_gateway=None`, `audio_download_gateway=None`), while `run_universal_app()` left all three as `None` and `execute_ingestion_job_async()` never branched on `self._runtime_mode == "REMOTE_SERVER"`.

#### Why it broke
- [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) lines 94–97 and line 936 instantiate `NotebookBridgeUniversalApp(form_factor=form_factor)` with `None` gateways.
- [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) implements `authenticate()`, `select_notebook()`, `upload_source()`, `delete_source()`, and `trigger_audio_overview()`, but does not implement `download_audio_and_transcript()` (`AudioDownloadGatewayProtocol`).
- [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py) has no `auth` subcommand, and [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) exposes `POST /api/v1/events/emit` and `GET /api/v1/status` but no `POST /api/v1/jobs/ingest` endpoint for `REMOTE_SERVER` execution.

#### How it was caught
Inspected `run_universal_app()`, `execute_ingestion_job_async()`, `AudioStudioWorkspace._build_studio_generator_tab()`, `build_target_provider()`, and `WebDashboard` routes directly; existing Tier 1 tests in [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) and [tests/step_defs/test_78_gui_studio_monitor_diagnostics.py](../../../tests/step_defs/test_78_gui_studio_monitor_diagnostics.py) only exercised `Obsidian` or explicitly injected `_MockAudioGateway` / `_MockAudioDownloadGateway`.

#### Hardening Action
Add `notebookbridge auth` CLI subcommand and GUI auth trigger backed by `PlaywrightNotebookLMGateway`; implement `download_audio_and_transcript()` on `PlaywrightNotebookLMGateway`; auto-wire default `PlaywrightNotebookLMGateway` instances in `run_universal_app()` and `NotebookBridgeUniversalApp` when gateway kwargs are omitted (`_UNSET` sentinel, preserving `ValidationError` when `build_target_provider("NotebookLM", gateway=None)` or `UnconfiguredAudioGateway` is called explicitly); and add `POST /api/v1/jobs/ingest` in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) paired with real `httpx` + WebSocket dispatch when `_runtime_mode == "REMOTE_SERVER"`.

---

### PM-2: `CISecurityGate` No-Op Invocation in `validate_all.sh` and CI, Plus `MagicMock` Short-Circuits in Live Probes

**Severity:** Critical
**Component:** [scripts/validate_all.sh](../../../scripts/validate_all.sh) (lines 28, 36–39), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (line 36), [src/notebookbridge/services/ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py), [src/notebookbridge/services/cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py), [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py), [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py)
**Fragility type:** Coincidental correctness & Load-bearing defaults

#### What happened
A dependency with a high-severity CVE and an unsafe `shell=True` subprocess call slipped past both `./scripts/validate_all.sh` Step 6 and GitHub Actions CI with exit code `0`. Meanwhile, running `./scripts/validate_all.sh --live` reported passing Google NotebookLM canary probes even though the browser session had expired and no live upload occurred, and skipped checking whether published GitHub Release assets for the current version existed.

#### The change that caused it
Wiring `CISecurityGate().evaluate_vulnerabilities()` with zero arguments in [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), and leaving `MagicMock` page factories inside [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py).

#### Why it broke
- In [src/notebookbridge/services/ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py) line 103, `vulns = vulnerabilities or []` evaluates an empty list when called with no arguments, returning `exit_code = 0` without invoking `CVEAuditService` (`pip-audit`) or `ASTSecurityService` (`bandit`).
- In [src/notebookbridge/services/cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py) lines 73–74, `audit_dependencies()` silently returns `[]` on `SubprocessError`, `JSONDecodeError`, or `OSError`, masking offline/tool execution errors as "zero vulnerabilities".
- In [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) lines 70–72 and 225–227, `mock_page = MagicMock()` is unconditionally passed to `PlaywrightNotebookLMGateway(page_factory=lambda: mock_page)` even when `NOTEBOOKLM_LIVE_SMOKE=true`.
- In [scripts/validate_all.sh](../../../scripts/validate_all.sh) line 38, `--live` omits [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py), which itself hardcodes `tag="v3.0.0"` on lines 12, 21, and 27 instead of `f"v{notebookbridge.__version__}"`.

#### How it was caught
Line-by-line inspection of [scripts/validate_all.sh](../../../scripts/validate_all.sh), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py), [cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py), [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py), and [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py).

#### Hardening Action
Add a `run_project_security_scan()` method on `CISecurityGate` that executes `CVEAuditService` (`pip-audit`) and `ASTSecurityService` / `bandit -c pyproject.toml` across [src/](../../../src/) (failing closed if scanner execution errors unless `offline_cve_warn_only=True` is set for air-gapped local runs, while always enforcing strict scans in CI), update Step 6 of [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) to execute real scans, remove `MagicMock()` from [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) so `--live` uses real `PlaywrightNotebookLMGateway()` against persistent Chromium cookies (failing closed if unauthenticated), and include [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) (using `notebookbridge.__version__` with optional `NOTEBOOKLM_RELEASE_TAG` override) in `validate_all.sh --live`.

---

### PM-3: `SPDXSBOMGenerator` Emits Hardcoded 2-Package Toy Stub Instead of Transitive [uv.lock](../../../uv.lock) Inventory

**Severity:** Critical
**Component:** [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) (lines 42–126), [uv.lock](../../../uv.lock), [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py)
**Fragility type:** Assumptions baked into data transformations & Stringly-typed contracts

#### What happened
Security auditors inspecting `sbom.spdx.json` published with a GitHub Release discovered that the SBOM listed only `pytest 8.0.0` and `pydantic 2.6.0` with fabricated SHA-256 hex strings (`01234567...`, `fedcba98...`) and `"Tool: NotebookLM SPDXSBOMGenerator-..."`, completely omitting `flet`, `playwright`, `cryptography`, `fastapi`, `uvicorn`, `trafilatura`, `pillow`, and their transitive dependencies.

#### The change that caused it
Capability 11.7 implemented `SPDXSBOMGenerator` as a static dictionary template and [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py) only asserted `spdxVersion == "SPDX-2.3"`, root package presence, and at least one `DESCRIBES` / `DEPENDS_ON` edge.

#### Why it broke
- [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) lines 59–91 hardcode two static dependencies rather than parsing [uv.lock](../../../uv.lock) (`[[package]]` entries, `dependencies`, wheel/sdist SHA-256 hashes) and `importlib.metadata` (license classifiers / `License-Expression`).
- Updating `SPDXSBOMGenerator` without sanitizing `SPDXID` characters (SPDX 2.3 only permits `[A-Za-z0-9.-]+`, whereas PyPI names contain underscores or extras) or preserving `DEPENDS_ON` edges for direct runtime deps and `TEST_DEPENDENCY_OF` / `DEV_DEPENDENCY_OF` for `dev`/`test`/`lint`/`audit` groups would break SPDX schema validators or [test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py).

#### How it was caught
Inspected [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) alongside [uv.lock](../../../uv.lock) and [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py).

#### Hardening Action
Rewrite `SPDXSBOMGenerator` to parse [uv.lock](../../../uv.lock) with stdlib `tomllib` (plus [pyproject.toml](../../../pyproject.toml) dependency-group classification and `importlib.metadata` license lookup), resolve the full transitive closure of runtime and `dev`/`test`/`lint`/`audit` packages with real pinned versions, SHA-256 checksums, `pkg:pypi/<name>@<version>` PURL `externalRefs`, sanitized `SPDXRef-Package-...` IDs, `Tool: NotebookBridge SPDXSBOMGenerator-<version>`, `DEPENDS_ON` / `TEST_DEPENDENCY_OF` edges, and explicit exclusion of external SaaS web interfaces (`notebooklm.google.com`, `AnythingLLM`, IMAP hosts).

---

### PM-4: `AudioSTTFallbackPipeline` Returns Fake Bracketed String When `stt_engine=None`

**Severity:** High
**Component:** [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) (lines 127–145), [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) (lines 975–978), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py)
**Fragility type:** Coincidental correctness & Load-bearing defaults

#### What happened
When a user extracted an Apple Podcast or YouTube video lacking native captions in **Sources & Discovery** with **Enable Local Audio STT Fallback** checked, the pipeline downloaded the MP3 file and wrote `"[Local STT transcript for episode.mp3]"` into the consolidated bundle instead of real transcribed speech or delegating the media URL to NotebookLM's native `$0.00` transcription.

#### The change that caused it
[src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) line 137 returned a literal placeholder string whenever `engine is None`, and [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) line 975 passed `stt_engine=getattr(self.app, "_stt_engine", None)` (which is `None` in production).

#### Why it broke
- Existing test [tests/step_defs/test_46_audio_stt_fallback.py](../../../tests/step_defs/test_46_audio_stt_fallback.py) always injected `MockSTTEngine()` in Scenarios 1–2 and triggered a download error in Scenario 3 before `_transcribe()` ran, so the `engine is None` placeholder branch was never caught.
- Simply raising `MediaExtractionError` when `faster-whisper` is absent without supporting NotebookLM native media passthrough would leave users on machines without `faster-whisper` unable to transcribe YouTube/audio URLs at `$0.00` API cost.

#### How it was caught
Inspected `_transcribe()` in [audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py) and `_execute_media_job()` in [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py).

#### Hardening Action
Implement a real `$0.00` `FasterWhisperSTTEngine` adapter (lazy-importing `faster_whisper` when installed/configured so base installs remain lightweight) plus optional `NotebookLM` native media passthrough in [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`upload_media_source`) and `AudioSTTFallbackPipeline`, and raise an actionable `MediaExtractionError` when `stt_engine is None`, `faster-whisper` is unavailable, and passthrough is disabled or unavailable.

---

### PM-5: Hidden Plain `def test_*` Functions Inside [tests/step_defs/](../../../tests/step_defs/) Defeat Standalone-Only BDD Migration

**Severity:** High
**Component:** [tests/](../../../tests/) (14 standalone files + 9 mixed `tests/step_defs/*.py` files), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py)
**Fragility type:** Invisible invariants & Assumptions baked into data transformations

#### What happened
After migrating the 14 standalone `tests/test_*.py` and `tests/e2e/smoke/test_*.py` files to `pytest-bdd` scenarios, a repository-wide AST BDD compliance audit still failed because **36 additional plain `def test_*` functions** remained embedded inside 9 `tests/step_defs/*.py` files (`test_16`, `test_40`, `test_41`, `test_42`, `test_62`, `test_70`, `test_74a`, `test_layer14_1`, `test_webhook_relay`). Meanwhile, Windows/macOS PyInstaller regressions and Playwright browser regressions in Workspaces 3–6 went undetected because [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) only ran on `ubuntu-latest` and Tier 2 Playwright E2E only clicked through Workspaces 1, 2, 5, and 6 Settings.

#### The change that caused it
Assuming non-BDD tests only existed in standalone files outside `tests/step_defs/`, and keeping CI single-OS without a packaged binary startup probe.

#### Why it broke
AST inspection of `tests/**/*.py` confirmed **53** undecorated `def test_*` functions across **23** files:
- 17 functions across 14 standalone files ([tests/test\_\*.py](../../../tests/), [tests/e2e/smoke/test_fixtures.py](../../../tests/e2e/smoke/test_fixtures.py), [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py)).
- 36 functions across 9 `tests/step_defs/*.py` files (`test_70_universal_cross_platform_gui.py` [10], `test_webhook_relay.py` [7], `test_41_atomic_state_store.py` [5], `test_42_subprocess_guard.py` [4], `test_40_hardened_event_hub.py` [3], `test_16_composite_pdf_parsers.py` [2], `test_62_payload_cache_index.py` [2], `test_74a_gui_state_pipeline.py` [2], `test_layer14_1_audio_studio.py` [1]).

#### How it was caught
Executed an `ast.walk()` audit across all `.py` files under `tests/` counting every `FunctionDef` / `AsyncFunctionDef` named `test_*` lacking a `@scenario` decorator.

#### Hardening Action
Convert **all 53** plain `def test_*` functions across all 23 files into Gherkin `.feature` scenarios + `@scenario` step definitions (preserving every test assertion and ≥80% branch coverage), add a programmatic AST BDD-compliance verification scenario (`82_bdd_compliance_cross_platform_gui_e2e.feature`) that fails if any non-`@scenario` `test_*` function exists anywhere in `tests/`, expand [test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) across Workspaces 3–6 and error/dialog flows, and expand [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) with a 3-OS (`ubuntu-latest`, `windows-latest`, `macos-latest`) matrix + PyInstaller startup smoke verification.

---

### PM-6: Brittle Regex Coupling in [scripts/sync_version.py](../../../scripts/sync_version.py) Breaks Affinity Documentation Refactoring & Masks Drift

**Severity:** High
**Component:** [scripts/sync_version.py](../../../scripts/sync_version.py) (lines 29–164), [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md), [CHANGELOG.md](../../../CHANGELOG.md), [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [docs/architecture/](../../../docs/architecture/)
**Fragility type:** Stringly-typed contracts & Invisible invariants

#### What happened
Reorganizing [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) by functional affinity, replacing phantom CLI commands (`notebooklm sync`, `notebooklm test auth`, `notebookbridge ingest`, `notebookbridge doctor`) with real subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`), and correcting `OpenCV` claims to `Pillow` caused [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 1.5 ([scripts/sync_version.py](../../../scripts/sync_version.py)) and [tests/test_readme_rebranding.py](../../../tests/test_readme_rebranding.py) to fail. Concurrently, `HelpLinker.get_help_markdown()` stopped matching sections in [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) when heading titles were renamed, and [CHANGELOG.md](../../../CHANGELOG.md) lacked entries for historical releases (`1.1.0`–`2.6.0`).

#### The change that caused it
Updating documentation structure and content without co-updating [scripts/sync_version.py](../../../scripts/sync_version.py) regex expectations, [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) anchor resolution, and legacy test assertions.

#### Why it broke
- [scripts/sync_version.py](../../../scripts/sync_version.py) lines 85–135 fail if [README.md](../../../README.md) lacks exact strings `Key Features (vX.Y.Z)` / `Changelog (vX.Y.Z)` or [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) lacks `vX.Y.Z Capabilities`, yet does not validate SemVer 2.0.0 syntax, `CHANGELOG.md` historical completeness, phantom `notebooklm` CLI commands, or broken Markdown file links.
- [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) lines 78–83 match Markdown headings by splitting `TOPIC_ANCHORS` strings on `-` and testing `any(token in header_text for token in anchor_tokens)`—generic words like `state` or `auth` can match unintended earlier headings if headings are reordered.
- [docs/architecture/](../../../docs/architecture/) files (`2_Architecture_Overview.md`–`8_Scenarios_View.md`) still contain legacy `src/notebooklm/` and `notebooklm` CLI strings.

#### How it was caught
Cross-checked [scripts/sync_version.py](../../../scripts/sync_version.py), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [CHANGELOG.md](../../../CHANGELOG.md), and [docs/architecture/](../../../docs/architecture/).

#### Hardening Action
Upgrade [scripts/sync_version.py](../../../scripts/sync_version.py) to enforce canonical SemVer 2.0.0 format (`^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$`), audit [CHANGELOG.md](../../../CHANGELOG.md) completeness across all released ADR milestones (`1.0.0`–`3.3.0`), synchronize version checks to affinity-organized headings in [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), and verify zero phantom CLI references; preserve and test explicit [HelpLinker](../../../src/notebookbridge/gui/help_linker.py) topic headings/anchors in [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md); fix `OpenCV` references in [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [README.md](../../../README.md), [USER_GUIDE.md](../../../docs/USER_GUIDE.md), and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) / [docs/architecture/](../../architecture/); and add validated Capability→Feature Mermaid affinity diagrams.

---

### PM-7: Missing Cross-Workspace Error Banner, `FilePicker` Browse Buttons, Share Link Import, and Token Inspection Modal

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/workspaces/\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py), [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py), [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py)
**Fragility type:** Semantic coupling through shared mutable state

#### What happened
When an action failed in **Sources & Discovery**, **Process & Targets**, or **Audio Studio**, `BaseWorkspace.record_error()` saved `self.state.last_error`, but users on those workspaces only saw a brief inline status string (or nothing if an exception occurred elsewhere) without the full actionable `FriendlyErrorReport` banner unless they navigated to **State, Settings & Diagnostics**. Users also lacked `FilePicker` browse buttons on **Sources & Discovery** (`Local Directory Path`), **Monitor & Extract** (`Export Output Directory`), and **State, Settings & Diagnostics** (`Config Export/Import Path`, `Sync History Export Path`), could not import a received `ViralityShareEngine` share URL in **Setup & Presets**, and could not open a detailed token/content modal (`get_detailed_source_inspection()`) from **State Inspector**.

#### The change that caused it
Capability 25 added `FilePicker` only inside [setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) and placed the `last_error` banner only in [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).

#### Why it broke
- [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) line 876 mounts only `_content_container` inside `page.add(...)`, with no shared global error/toast banner container.
- [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) only calls `self._virality.generate_share_link(...)` and never `decode_share_link(...)`.
- [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py) lines 182–193 render a `Retry` button per row without an `Inspect` button calling `inspector.get_detailed_source_inspection(vm.source_id)`.

#### How it was caught
Audited all 6 workspace builders against existing backend capabilities (`ViralityShareEngine.decode_share_link`, `SourceInspectorDashboard.get_detailed_source_inspection`) and `GuiWorkspaceState.last_error`.

#### Hardening Action
Move reusable `FilePicker` helpers onto `BaseWorkspace` in [\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py) and wire browse buttons on Local Scan, Export Output, Config JSON, and Sync History path fields; mount a dismissible global `FriendlyErrorReport` banner + toast notification in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) visible across all 6 workspaces whenever `workspace_state.last_error` is non-None; add a **Share Link Import** input + button calling `ViralityShareEngine.decode_share_link` in [setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py); and add an **Inspect** button + modal dialog powered by `SourceInspectorDashboard.get_detailed_source_inspection()` in [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).

---

### PM-8: `WebDashboard` Bare Instantiation & `REMOTE_SERVER` Job State Coupling

**Severity:** Medium
**Component:** [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [tests/step_defs/test_34_web_dashboard.py](../../../tests/step_defs/test_34_web_dashboard.py)
**Fragility type:** Implicit resource lifecycle & Semantic coupling through shared mutable state

#### What happened
Adding `POST /api/v1/jobs/ingest` to [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) for `REMOTE_SERVER` dispatch caused circular imports between `pipeline.py` and `web_dashboard.py`, or crashed when `WebDashboard()` was constructed without a `PipelineCoordinator` in standalone API/test mode.

#### The change that caused it
`pipeline.py` already imports `WebDashboard` and `create_dashboard_server` from `web_dashboard.py` (line 27). Having `web_dashboard.py` import `PipelineCoordinator` at top level would create an import cycle.

#### Why it broke
Top-level cross-imports between `gui/pipeline.py` and `gui/web_dashboard.py` fail on module initialization order, and `TestClient(WebDashboard().app)` expects zero required constructor arguments.

#### How it was caught
Checked imports at top of [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) and [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py).

#### Hardening Action
Define an optional `job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None` (or `PipelineCoordinator` protocol) parameter on `WebDashboard` and `create_app()`, injected by `PipelineCoordinator.start_dashboard_server()` and `serve_web_dashboard()` without introducing a top-level import of `pipeline.py` inside `web_dashboard.py`. When `job_executor` is omitted in standalone `WebDashboard()` tests, execute a lightweight `ConsolidationService` + `build_target_provider` fallback cleanly and publish `pipeline_progress` / `pipeline_completed` events to `self.event_hub`.

---

## 3. Hardening Checklist for Capability 26 EGM Design Spec

- [ ] **PM-1:** Add `notebookbridge auth` CLI/GUI login flow, `PlaywrightNotebookLMGateway.download_audio_and_transcript()`, default gateway auto-wiring in `run_universal_app()` / `NotebookBridgeUniversalApp`, and `REMOTE_SERVER` `POST /api/v1/jobs/ingest` + WS telemetry dispatch.
- [ ] **PM-2:** Wire real `CVEAuditService` (`pip-audit`) + `ASTSecurityService` (`bandit`) execution into `CISecurityGate`, [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 6, and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml); remove `MagicMock` from [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py); include dynamic-version [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) in `--live`.
- [ ] **PM-3:** Rewrite `SPDXSBOMGenerator` in [sbom.py](../../../src/notebookbridge/packaging/sbom.py) to emit full transitive dependency closure from [uv.lock](../../../uv.lock) + `importlib.metadata` with PURLs, real SHA-256 digests, SPDX ID sanitization, and SaaS exclusion.
- [ ] **PM-4:** Replace placeholder string in `AudioSTTFallbackPipeline._transcribe()` with pluggable `$0.00` `faster-whisper` adapter + optional `NotebookLM` native media passthrough in [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), raising `MediaExtractionError` when neither is available.
- [ ] **PM-5:** Convert **all 53** plain `def test_*` functions across all **23** test files (14 standalone + 9 mixed `step_defs`) to Gherkin `.feature` + `pytest-bdd` scenarios, expand Playwright Tier 2 GUI E2E across Workspaces 3–6 & error/dialog flows, and add 3-OS CI matrix + PyInstaller binary startup probe.
- [ ] **PM-6:** Enforce SemVer 2.0.0 + full [CHANGELOG.md](../../../CHANGELOG.md) audit in [scripts/sync_version.py](../../../scripts/sync_version.py), restructure [README.md](../../../README.md) & [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) by affinity with real CLI/GUI examples and `Pillow` accuracy, preserve `HelpLinker` anchors, and add validated Mermaid Capability→Feature diagrams.
- [ ] **PM-7:** Add shared `BaseWorkspace` `FilePicker` browse buttons across Local Scan, Export Output, Config JSON, and Sync History; global error/toast banner across all 6 workspaces; `decode_share_link` preset import; and `get_detailed_source_inspection()` modal in State Inspector.
- [ ] **PM-8:** Decouple `WebDashboard` `POST /api/v1/jobs/ingest` via injectable `job_executor` / protocol to avoid circular imports with `pipeline.py` and keep bare `WebDashboard()` instantiation working.
