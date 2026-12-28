# NotebookBridge Acceptance Testing Scope & Execution Guide

This document describes the acceptance testing framework for **NotebookBridge**, detailing test scope, live resource handling, zero-PII security mechanisms, operational risk mitigations, the **Hybrid Dual-Mode Smoke Suite**, GUI end-to-end verification, and step-by-step execution instructions.

---

## Table of Contents

- [1. Scope & Architecture of Acceptance Testing](#1-scope--architecture-of-acceptance-testing)
- [2. Live Resource Interaction & Scope (What Tests Do vs. Don't Do)](#2-live-resource-interaction--scope-what-tests-do-vs-dont-do)
- [3. Detailed Acceptance Test Coverage](#3-detailed-acceptance-test-coverage)
- [4. Real-World Operational Risks & Mitigation Strategies](#4-real-world-operational-risks--mitigation-strategies)
- [5. Hybrid Dual-Mode Smoke Suite Strategy (Approach C)](#5-hybrid-dual-mode-smoke-suite-strategy-approach-c)
- [6. Part A Offline CLI Input & Assertion Matrix](#6-part-a-offline-cli-input--assertion-matrix)
- [7. Real Resource Verification (Unmocked Execution)](#7-real-resource-verification-unmocked-execution)
- [8. Initial Configuration & Acceptance Test Execution Guide](#8-initial-configuration--acceptance-test-execution-guide)
- [9. Pre-Release Windows `--onedir` Smoke Checklist](#9-pre-release-windows---onedir-smoke-checklist)
- [10. Related Documentation](#10-related-documentation)

---

## 1. Scope & Architecture of Acceptance Testing

NotebookBridge uses a Behavior-Driven Development (BDD) acceptance testing architecture powered by `pytest-bdd` and executable Gherkin feature files stored in [tests/features/](../tests/features/).

The acceptance testing framework spans four complementary tiers:
1. **Offline & System Acceptance Suite**: Executable Gherkin `.feature` specifications and pytest step definitions under [tests/step_defs/](../tests/step_defs/) covering domain models, atomic state persistence, document parsing, HTML scrubbing, CLI workflows, resilience, cloud scrapers, and target providers.
2. **Universal GUI Control-Tree & Browser E2E Suite**: Tier 1 [Flet](https://flet.dev) session control-tree integration tests and Tier 2 [Playwright](https://playwright.dev) Chromium rendered-UI tests ([tests/e2e/gui/test_gui_playwright_browser_e2e.py](../tests/e2e/gui/test_gui_playwright_browser_e2e.py), `@pytest.mark.gui_e2e`) driving the 3 Primary Use Cases (`UC-1`–`UC-3`) + `Settings & Tools` (`UseCaseDestination`). (See also [tests/e2e/gui/test_uc_gui_playwright_e2e.py](../tests/e2e/gui/test_uc_gui_playwright_e2e.py)).
3. **Zero-PII Live Acceptance Suite**: Specialized unmocked acceptance tests ([tests/features/e2e/live_acceptance.feature](../tests/features/e2e/live_acceptance.feature) and [tests/step_defs/e2e/test_live_acceptance.py](../tests/step_defs/e2e/test_live_acceptance.py)) verifying end-to-end pipelines with isolated zero-PII local configurations.
4. **Hybrid Dual-Mode Smoke Suite (Approach C)**: A dedicated end-to-end suite under [tests/e2e/smoke/](../tests/e2e/smoke/) combining an offline CLI process runner (Approach A) with an opt-in live [Google NotebookLM](https://notebooklm.google.com) canary probe (Approach B in [tests/e2e/smoke/test_notebooklm_live_probe.py](../tests/e2e/smoke/test_notebooklm_live_probe.py)) and published release probe ([tests/e2e/smoke/test_published_packages_probe.py](../tests/e2e/smoke/test_published_packages_probe.py)).

---

## 2. Live Resource Interaction & Scope (What Tests Do vs. Don't Do)

### A. How Live Tests Interact Without Credentials or PII in Code/Env
Live acceptance tests interact with Google NotebookLM **without storing passwords, API keys, or OAuth secrets** in `.env` files, environment variables, or test code:
- **Persistent Browser Context**: Playwright Chromium launches with a persistent user data profile (`~/.config/notebooklm/playwright`) outside the Git repository.
- **One-Time Session Cookie Reuse**: Authenticate **once** via the interactive CLI (`uv run notebookbridge auth`) or the GUI **Authenticate NotebookLM** action. During live runs (`NOTEBOOKLM_LIVE_SMOKE=true`), Playwright reuses cookies from `~/.config/notebooklm/playwright`.
- **Scrubbed Config & Redaction**: Configuration helper [scripts/setup_test_config.py](../scripts/setup_test_config.py) generates scrubbed `.env.test` templates, and `DiagnosticExporter` scrubs sensitive keywords, tokens, and paths before writing `diagnostics.zip`.

### B. Functional Scope Comparison Matrix

| Workflow / Capability | Live Acceptance Tests (`pytest -m live_smoke`) | Production Application (`notebookbridge gui` / CLI) |
| :--- | :--- | :--- |
| **Authentication** | Reuses persistent browser profile cookies (`~/.config/notebooklm/playwright`). | Interactive browser login (`notebookbridge auth`) & preflight health diagnostics (`notebookbridge test-health`). |
| **Target Notebook Setup** | Creates/selects a temporary test notebook (`"Canary Smoke Test Notebook"`). | Clusters & creates production notebooks based on domain tags and `max_words` limits (`notebookbridge consolidate`). |
| **Data Payload Scale** | Uploads a single tiny 1-line text fixture (`canary.txt`) & 1 static URL (`https://example.com`). | Processes large batch payloads (PDF, DOCX, PPTX, XLSX, HTML, OCR images, audio transcripts, Gmail/IMAP). |
| **Teardown & Data Retention** | **Immediate Teardown**: Deletes uploaded test source documents inside `try...finally` blocks. | **Permanent Storage**: Retains notebooks, source documents, state (`state.json`), and extracted vaults (`notebookbridge extract-notebook`). |
| **Multi-Backend Export** | Google NotebookLM canary probe only. | Delivers to **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG**, and **[Obsidian](https://obsidian.md)** vaults (`~/NotebookLM_Archives/`). |
| **Background Execution** | Synchronous test execution under [pytest](https://docs.pytest.org). | `TrayScheduler`, `WebDashboard` (`notebookbridge web-dashboard`), and `REMOTE_SERVER` WebSocket telemetry (`/api/v1/events`). |

---

## 3. Detailed Acceptance Test Coverage

### A. Zero-PII Live Pipeline Execution
- **End-to-End Pipeline Verification**: Tests document ingestion through `ConsolidationService` in [src/notebookbridge/services/consolidation.py](../src/notebookbridge/services/consolidation.py), SHA-256 `ContentHash`, and `AtomicJsonStateRepository` in [src/notebookbridge/adapters/atomic_json_state.py](../src/notebookbridge/adapters/atomic_json_state.py).
- **Zero Secret Exposure**: Scans generated state logs (`live_state.json`) to confirm sensitive credential keywords (`password`, `secret_key`, `api_key_secret`, `bearer_token`) are never written to disk.

### B. Configuration & Git Safety Automation
- **Scrubbed Template Generation**: Tests [scripts/setup_test_config.py](../scripts/setup_test_config.py) via [tests/features/core_domain/zero_pii_config.feature](../tests/features/core_domain/zero_pii_config.feature).
- **Git Ignore Verification**: Verifies via `git check-ignore` that `.env.test`, `.env.live`, and `*.credential.json` are blocked from Git commits.

### C. Core Domain & State Persistence
- **Atomic Operations**: Tests atomic write-and-replace filesystem behavior (`os.replace`) for `state.json`.
- **Content Hashing & Deduplication**: Verifies SHA-256 content hashing for idempotent registration (`notebookbridge sync-state`).
- **Multi-Target Consolidation**: Validates bundling for Google NotebookLM, AnythingLLM, LocalRAG, and Obsidian targets.

### D. End-to-End System Workflows & Benchmarks
- **System Integration**: Validates multi-stage processing via [tests/features/e2e/e2e_system_flow.feature](../tests/features/e2e/e2e_system_flow.feature) and [tests/e2e/test_system_flow.py](../tests/e2e/test_system_flow.py).
- **Performance Benchmarks**: Measures ingestion speed and bundling throughput via [tests/features/e2e/e2e_benchmarks.feature](../tests/features/e2e/e2e_benchmarks.feature), [tests/features/monitoring_diagnostics/system_benchmarks_audit.feature](../tests/features/monitoring_diagnostics/system_benchmarks_audit.feature), and [tests/e2e/test_e2e_benchmarks.py](../tests/e2e/test_e2e_benchmarks.py).

---

## 4. Real-World Operational Risks & Mitigation Strategies

| Real-World Operational Risk | Root Cause / Why Dry-Runs Miss It | Architectural Mitigation Strategy |
| :--- | :--- | :--- |
| **Google NotebookLM DOM Drift** | Target web app updates buttons or dialogs without notice. | • Accessible Playwright locators (`page.get_by_role(...)`) with fallback selector chains.<br>• Automated screenshot & DOM capture on failure. |
| **Auth & Cookie Session Expiry** | Google 2FA prompts, expired cookies, or bot challenges. | • Interactive Auth Helper (`notebookbridge auth`) to capture persistent local browser cookies once.<br>• Preflight environment & session check (`notebookbridge test-health`). |
| **Network & Anti-Bot Scraping Blocks** | Cloudflare challenges, rate limits, or IP throttling. | • Exponential backoff retries (`tenacity`) with circuit breakers.<br>• Error quarantine logging (`errors.log`). |
| **Corrupt Files & Machine Path Diversity** | Zero-byte files, invalid PDFs, or Unicode/special path symbols. | • Input validation and MIME sniffing.<br>• Non-crashing per-file error quarantine. |
| **Service Outages or Rejection** | Remote target unavailable or rejects upload payload. | • Local Obsidian Markdown archive export (`notebookbridge extract-notebook` -> `~/NotebookLM_Archives/`) and LocalRAG targets. |

---

## 5. Hybrid Dual-Mode Smoke Suite Strategy (Approach C)

```
tests/e2e/smoke/
├── fixtures/
│   ├── sample_doc.txt
│   ├── sample_bookmark.html
│   ├── sample_page.html
│   ├── canary.txt
│   ├── empty.txt
│   └── invalid.pdf
├── test_fixtures.py                  # Smoke fixture presence & integrity verification
├── test_cli_offline_smoke.py         # Approach A: Offline CLI process & pipeline runner
├── test_notebooklm_live_probe.py     # Approach B: Opt-in live Google canary probe
└── test_published_packages_probe.py  # Opt-in live GitHub Releases & GHCR asset probe
```

### Approach A: Maximized Offline CLI Process Runner
Exercises real CLI dispatchers (`notebookbridge test-health`, `notebookbridge consolidate`, `notebookbridge sync-state`, `notebookbridge extract-notebook`, `notebookbridge bug-report`) and document extractors against local fixtures in [tests/e2e/smoke/fixtures/](../tests/e2e/smoke/fixtures/) and a local HTTP server.

### Approach B: Minimal Live Google NotebookLM Canary Probe & Published Package Probe
- **Canary Probe** (`NOTEBOOKLM_LIVE_SMOKE=true` / `pytest -m live_smoke`): Uploads a single 1-line document (`canary.txt`) and static URL (`https://example.com`) via real `PlaywrightNotebookLMGateway` (failing closed if unauthenticated—never mocked under `--live`).
- **Published Package Probe** (`NOTEBOOKLM_CHECK_PUBLISHED=true`): Runs [tests/e2e/smoke/test_published_packages_probe.py](../tests/e2e/smoke/test_published_packages_probe.py) and [scripts/verify_published_packages.py](../scripts/verify_published_packages.py) to confirm release assets exist on GitHub Releases and GHCR.

---

## 6. Part A Offline CLI Input & Assertion Matrix

| Category | Input Fixture Type | Input Description & Scenario | Expected System Behavior & Assertions |
| :--- | :--- | :--- | :--- |
| **Nominal** | Standard Text & Docs | Clean `sample_doc.txt` and document payloads | • Exit code `0`<br>• Parsed cleanly into bundles<br>• Registered in `state.json`<br>• Preserves titles and metadata |
| **Nominal** | Static Web URL | Local HTML article (`sample_page.html`) via local HTTP server | • Strips cookie banners, headers, and footers<br>• Extracts clean body content |
| **Nominal** | Bookmark Export File | Browser exported bookmarks HTML (`sample_bookmark.html`) | • Parses individual bookmark links into separate documents |
| **Edge** | Content Hashing / Duplicates | Two identical payloads in the same batch | • First document registered cleanly<br>• Second detected via SHA-256 hash and deduplicated |
| **Edge** | Special Paths & Encodings | Path containing spaces, symbols & Unicode (`Test 📄 File #1.md`) | • Resolves cleanly cross-platform<br>• Preserves UTF-8 characters |
| **Edge** | Dirty HTML Page | Web page with scripts, sidebars, and cookie popups | • `trafilatura` and BeautifulSoup4 strip script tags & banners |
| **Exceptional** | Zero-Byte Empty File | Completely empty file (`empty.txt`, 0 bytes) | • Exit code `0`<br>• Skipped gracefully without creating corrupt bundles |
| **Exceptional** | Corrupt / Fake PDF | Plain text file renamed as `invalid.pdf` | • PDF parser catches header parse error<br>• Error quarantined in `errors.log` |
| **Exceptional** | Network 404 / Refused | Request to invalid URL | • Retries exhaust cleanly via `tenacity`<br>• Valid batch files continue ingesting |

---

## 7. Real Resource Verification (Unmocked Execution)

The acceptance suite exercises real underlying system resources:
- **Real Filesystem Operations**: Creates temporary directories (`tmp_path`), executes atomic `os.replace` writes, and verifies disk reads/writes.
- **Real Cryptographic Hashing**: Computes SHA-256 digests (`hashlib.sha256`).
- **Real State Repository Engine**: Reads/writes JSON state files with `AtomicJsonStateRepository`.
- **Real Subprocess Invocation**: Runs `git check-ignore` and real `notebookbridge` CLI processes via `subprocess.run`.
- **Real Application Pipeline**: Executes `ConsolidationService`, `EthicalCrawlingPolicy`, `PreflightValidator`, and domain entities directly.

---

## 8. Initial Configuration & Acceptance Test Execution Guide

### Quick Reference: Installation & Execution Matrix

| Installation / Scope | One-Line Command | Description |
| :--- | :--- | :--- |
| **APT (Debian / Ubuntu)** | `sudo apt install ./notebookbridge_3.16.0-1_all.deb` | Native DEB package installation. |
| **YUM / DNF (RHEL / Fedora / Rocky)** | `sudo dnf localinstall notebookbridge-3.16.0-1.x86_64.rpm` | Native RPM package installation. |
| **Pip Wheel (PyPI / Wheel)** | `pip install notebookbridge-3.16.0-py3-none-any.whl` | Direct Python wheel installation via `pip`. |
| **Docker Container** | `docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` | Zero-installation [Docker](https://www.docker.com) container runtime. |
| **Podman Container** | `podman run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` | Container runtime via Podman. |
| **SPDX 2.3 JSON SBOM Metadata** | Download `sbom.spdx.json` from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) | Machine-readable [SPDX](https://spdx.dev) 2.3 Software Bill of Materials published with every release. |
| **Published Package Availability Probe** | `NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/e2e/smoke/test_published_packages_probe.py -v --no-cov` | Verifies published release assets (`.deb`, `.rpm`, `.whl`, binaries, `ghcr.io`) exist via HTTP HEAD. |
| **Standalone Package Probe Script** | `uv run python scripts/verify_published_packages.py --tag v3.16.0` | CLI probe script verifying release asset availability without full binary downloads. |
| **All Offline / Mock Tests (Default)** | `uv run pytest` | Runs all offline unit, integration, and BDD tests with 80%+ coverage gate. |
| **All Local Pre-Commit Gates (Offline)** | `./scripts/validate_all.sh` | Orchestrated by [scripts/validate_all.sh](../scripts/validate_all.sh): executes dependency sync, [scripts/sync_version.py](../scripts/sync_version.py), `ruff`, `ty check`, `pytest`, security gate, `validate-mermaid`, and mock package probe. |
| **All Validation Gates + Live Probes** | `./scripts/validate_all.sh --live` | Executes all offline gates plus Step 9 zero-PII live acceptance, Google canary probe, and [test_published_packages_probe.py](../tests/e2e/smoke/test_published_packages_probe.py). |
| **Playwright Browser GUI E2E** | `uv run pytest tests/e2e/gui/test_gui_playwright_browser_e2e.py -m gui_e2e -v --no-cov` | Drives live Flet desktop/mobile web UI inside headless Chromium. |
| **All Live Tests (Acceptance + Probes)** | `NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/step_defs/e2e/test_live_acceptance.py tests/e2e/smoke/test_notebooklm_live_probe.py tests/e2e/smoke/test_published_packages_probe.py -v --no-cov` | Executes unmocked live acceptance, Google NotebookLM canary probes, and published package probes. |

---

### Step 1: Environment & Dependency Preparation

```bash
uv sync --all-groups
```

### Step 2: Generate & Verify Zero-PII Test Configuration

```bash
# 1. Generate .env.test template configuration file
uv run python scripts/setup_test_config.py --path .env.test

# 2. Dry-run mode (outputs template content without writing to disk)
uv run python scripts/setup_test_config.py --dry-run

# 3. Verify if target configuration file is safely ignored by Git
uv run python scripts/setup_test_config.py --verify-only --path .env.test
```

### Step 3: Export Live Test Flags in Terminal Session

```bash
export NOTEBOOKLM_LIVE_TEST=true
export NOTEBOOKLM_LIVE_SMOKE=true
export NOTEBOOKLM_LIVE_MULTI_SOURCE=true
export NOTEBOOKLM_CHECK_PUBLISHED=true
```

### Step 4: Detailed Test Execution Commands

> **Note on Coverage (`--no-cov`)**: The project enforces an 80% code coverage threshold ([../pyproject.toml](../pyproject.toml)) across [../src/notebookbridge/](../src/notebookbridge/). Pass `--no-cov` when running targeted single test files, and omit `--no-cov` when running the full suite (`uv run pytest`).

#### Part 1: Running All Offline & Mock Test Suites

1. **Run Complete Pre-Commit Local Validation Gate**:
   ```bash
   ./scripts/validate_all.sh
   ```
2. **Run All Offline/Mock Tests (Standard CI Mode with Coverage Gate)**:
   ```bash
   uv run pytest
   ```
3. **Run All Offline/Mock Tests (Fast Mode, Bypassing Coverage)**:
   ```bash
   uv run pytest --no-cov
   ```
4. **Run Offline Hybrid Smoke Suite Only (Approach A)**:
   ```bash
   uv run pytest -m smoke -v --no-cov
   ```
5. **Run Tier 2 Playwright Rendered-UI Browser E2E**:
   ```bash
   uv run pytest tests/e2e/gui/test_gui_playwright_browser_e2e.py -m gui_e2e -v --no-cov
   ```
6. **Run All Gherkin BDD Step Definitions**:
   ```bash
   uv run pytest tests/step_defs/ -v --no-cov
   ```

#### Part 2: Running All Live Test Suites (Opt-In)

1. **Run Full Validation Suite Including Live Acceptance & Canary Probes**:
   ```bash
   ./scripts/validate_all.sh --live
   ```
2. **Run ALL Live Acceptance, Canary, and Published Package Probes**:
   ```bash
   NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/step_defs/e2e/test_live_acceptance.py tests/e2e/smoke/test_notebooklm_live_probe.py tests/e2e/smoke/test_published_packages_probe.py -v --no-cov
   ```
3. **Run Live Google NotebookLM Canary Probes Only**:
   ```bash
   NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest tests/e2e/smoke/test_notebooklm_live_probe.py -v --no-cov
   ```
4. **Run Published Release Asset Probe Only**:
   ```bash
   NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/e2e/smoke/test_published_packages_probe.py -v --no-cov
   ```

---

## 9. Pre-Release Windows `--onedir` Smoke Checklist

Run on a clean Windows `--onedir` bundle before promoting a `vX.Y.Z` release:

1. **Unauthenticated 1-click sign-in:** Launch `notebookbridge-gui.exe` with no saved session and confirm 1-click sign-in opens cleanly off the UI loop.
2. **Mixed folder + subfolder + image without [Tesseract](https://github.com/tesseract-ocr/tesseract):** Stage a mixed folder containing valid notes, a subfolder, `__MACOSX/` / `._*` junk, and an image without Tesseract installed; confirm valid files stage and junk/OCR gaps skip gracefully.
3. **Build bundles & inspect Step 2 + Step 3:** Generate bundles and inspect them in both Step 2 and Step 3 `BundleInspector` with non-overlapping scrollbars.
4. **Sync to [Google NotebookLM](https://notebooklm.google.com):** Trigger target sync and confirm progress updates smoothly without blocking the Flet UI loop.
5. **Clean error recovery:** Cancel/timeout auth or trigger a recoverable skip (legacy `.doc`, cloud placeholder) and confirm zero global bug-report modal escalation.
6. **Exit cleanly:** Close the window and verify no orphaned `notebookbridge-gui.exe` or browser processes remain.

---

## 10. Related Documentation

- [User Guide](USER_GUIDE.md)
- [Architecture Overview](architecture/1_Project_Overview.md)
- [ADR 0013: Zero-PII Acceptance Testing & Rebranding](adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md)
- [ADR 0014: Unified Flet GUI & E2E Verification Architecture](adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)
