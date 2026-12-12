# NotebookBridge Acceptance Testing Scope & Execution Guide

This document provides a comprehensive review of the acceptance testing framework for **NotebookBridge**, detailing test scope, what live tests do and do not do with live resources, zero-PII security mechanisms, real-world operational risk mitigations, unmocked resource usage, the **Hybrid Dual-Mode Smoke Suite**, and step-by-step execution instructions for developers, testers, and QA engineers.

---

## 1. Scope & Architecture of Acceptance Testing

NotebookBridge employs a Behavior-Driven Development (BDD) acceptance testing architecture powered by `pytest-bdd` and executable Gherkin feature files stored in `[tests/features/](../tests/features/)`.

The acceptance testing framework consists of three complementary tiers:
1. **Offline & System Acceptance Suite**: 50 Gherkin `.feature` specifications and pytest step definitions covering all 15 operational layers of the software factory (domain models, state persistence, document parsing, HTML scrubbing, CLI workflows, resilient retries, cloud scrapers, and target engines).
2. **Zero-PII Live Acceptance Suite**: Specialized unmocked acceptance tests ([tests/features/live_acceptance.feature](../tests/features/live_acceptance.feature) and [tests/step_defs/test_live_acceptance.py](../tests/step_defs/test_live_acceptance.py)) designed to verify end-to-end ingestion pipelines using isolated zero-PII local configurations without risking credential or state file leaks.
3. **Hybrid Dual-Mode Smoke Suite (Approach C)**: A dedicated end-to-end testing suite under `[tests/e2e/smoke/](../tests/e2e/smoke/)` combining a high-coverage offline CLI process runner (Approach A) with a lightweight, opt-in live Google NotebookLM canary probe (Approach B in [tests/e2e/smoke/test_notebooklm_live_probe.py](../tests/e2e/smoke/test_notebooklm_live_probe.py)).

---

## 2. Live Resource Interaction & Scope (What Tests Do vs. Don't Do)

A critical concern for QA engineers and developers is understanding how live acceptance tests interact with external platforms (like Google NotebookLM) and how they differ from running the production software.

### A. How Live Tests Interact Without Credentials or PII in Code/Env
Live acceptance tests interact with live Google NotebookLM resources **without storing passwords, API keys, or OAuth secrets** in `.env` files, environment variables, or test code:
- **Persistent Browser Context**: Playwright Chromium launches with a persistent user data profile (`~/.config/notebooklm/playwright`) outside the Git repository.
- **One-Time Session Cookie Reuse**: The user authenticates **once** via the interactive auth helper (`notebookbridge auth`). During live test runs (`NOTEBOOKLM_LIVE_SMOKE=true`), Playwright reuses the active browser cookies saved in `~/.config/notebooklm/playwright`. No credentials or secret keys are passed into environment variables or test scripts.
- **Scrubbed Config & Redaction**: Test configuration tools ([scripts/setup_test_config.py](../scripts/setup_test_config.py)) generate scrubbed `.env.test` templates. If a live probe fails, `DiagnosticExporter` automatically redacts sensitive keywords, tokens, and home directory paths before creating diagnostic `.zip` bundles.

### B. Functional Scope Comparison Matrix

| Workflow / Capability | Live Acceptance Tests (`pytest -m live_smoke`) | Production Application (`notebookbridge ingest ...`) |
| :--- | :--- | :--- |
| **Authentication** | Reuses local persistent browser profile cookies (`~/.config/notebooklm/playwright`). | Interactive browser login wizard (`notebookbridge auth`) & health diagnostics (`notebookbridge doctor`). |
| **Target Notebook Setup** | Creates/selects a temporary test notebook (`"Canary Smoke Test Notebook"`). | Intelligently clusters & creates production notebooks based on domain tags and volume limits. |
| **Data Payload Scale** | Uploads a single tiny 1-line text fixture (`canary.txt`) & 1 static URL (`https://example.com`). | Processes large batch payloads (100s of PDFs, DOCX, PPTX, XLSX, HTML, audio, OCR images, YouTube transcripts, Gmail attachments). |
| **Teardown & Data Retention** | **Immediate Teardown**: Deletes uploaded test source documents inside `try...finally` blocks to leave zero residual data on Google servers. | **Permanent Storage**: Retains all created notebooks, source documents, and study guides permanently on the target platform for user research. |
| **Multi-Backend Export** | Google NotebookLM canary probe only. | Ingests to **Google NotebookLM**, **AnythingLLM**, **Local RAG vector DBs** (Chroma/Qdrant), and **Obsidian vaults** (`~/NotebookLM_Archives/`). |
| **Background Execution** | Synchronous test execution under `pytest`. | System tray applet schedulers (`TrayScheduler`), dynamic web crawlers, and real-time WebSocket event streams (`/ws/status`). |

---

## 3. Detailed Acceptance Test Coverage

The acceptance test suite validates the following core capabilities and system behaviors:

### A. Zero-PII Live Pipeline Execution
- **End-to-End Pipeline Verification**: Tests document ingestion through `ConsolidationService` in [src/notebookbridge/services/consolidation.py](../src/notebookbridge/services/consolidation.py), content hash computation via `ContentHash`, and registration in `AtomicJsonStateRepository` in [src/notebookbridge/adapters/atomic_json_state.py](../src/notebookbridge/adapters/atomic_json_state.py).
- **Zero Secret Exposure**: Scans generated state logs (`live_state.json`) to confirm that sensitive credential keywords (`password`, `secret_key`, `api_key_secret`, `bearer_token`) are never exposed or written to disk.

### B. Configuration & Git Safety Automation
- **Scrubbed Template Generation**: Tests the automated test configuration utility in [scripts/setup_test_config.py](../scripts/setup_test_config.py) via [tests/features/zero_pii_config.feature](../tests/features/zero_pii_config.feature) to create scrubbed `.env.test` templates.
- **Git Ignore Verification**: Programmatically verifies via `git check-ignore` and pattern matching that generated configuration files (`.env.test`, `.env.live`, `*.credential.json`) are blocked from Git version control.

### C. Core Domain & State Persistence
- **Atomic Operations**: Tests atomic write-and-replace filesystem behavior to prevent corrupt state files during unexpected process termination.
- **Content Hashing & Deduplication**: Verifies SHA-256 content hashing of payload contents to ensure identical documents are registered idempotently.
- **Multi-Target Consolidation**: Validates bundling of source documents into target-specific NotebookLM, AnythingLLM, and Local RAG notebook structures.

### D. End-to-End System Workflows & Benchmarks
- **System Integration**: Validates end-to-end multi-stage processing from raw document intake -> validation -> metadata extraction -> deduplication -> target state persistence via [tests/features/31_e2e_system_flow.feature](../tests/features/31_e2e_system_flow.feature) and [tests/e2e/test_system_flow.py](../tests/e2e/test_system_flow.py).
- **Performance Benchmarks**: Measures ingestion speed and bundling throughput under simulated workload batches via [tests/features/32_e2e_benchmarks.feature](../tests/features/32_e2e_benchmarks.feature), [tests/features/38_e2e_benchmarks.feature](../tests/features/38_e2e_benchmarks.feature), and [tests/e2e/test_e2e_benchmarks.py](../tests/e2e/test_e2e_benchmarks.py).

---

## 4. Real-World Operational Risks & Mitigation Strategies

While dry-runs and offline unit tests pass consistently, running the software in the real world with non-technical users introduces specific operational risks:

| Real-World Operational Risk | Root Cause / Why Dry-Runs Miss It | Architectural Mitigation Strategy |
| :--- | :--- | :--- |
| **Google NotebookLM DOM Drift** | Target web app updates buttons, dialogs, or DOM elements without warning. | • Semantic & accessible Playwright locators (`page.get_by_role(...)`) with fallback selector chains.<br>• Automated screenshot & DOM dump on test failure. |
| **Auth & Cookie Session Expiry** | Non-technical users face Google 2FA prompts, expired cookies, or bot challenges. | • Interactive Auth Helper (`notebookbridge auth`) to capture persistent local browser cookies ONCE.<br>• Preflight diagnostics (`notebookbridge doctor`). |
| **Network & Anti-Bot Scraping Blocks** | Target URLs use Cloudflare challenge screens, rate limits, or IP throttling. | • Exponential backoff retries (`tenacity`) with circuit breakers.<br>• Graceful error logging to `errors.log` quarantine. |
| **Corrupt Files & Machine Path Diversity** | Non-technical users ingest zero-byte files, corrupt PDFs, or paths with special symbols. | • Comprehensive input validation and MIME sniffing.<br>• Non-crashing error quarantine for individual bad files in a batch. |
| **Service Outages or Rejection** | Target AI platform is down or rejects upload payload. | • Automatic fallback export to local Obsidian archives (`~/NotebookLM_Archives/`) or Local RAG targets so zero data is lost. |

---

## 5. Hybrid Dual-Mode Smoke Suite Strategy (Approach C)

To maximize real-world confidence without making CI runs slow or dependent on live internet connectivity, NotebookBridge implements a **Hybrid Dual-Mode Smoke Suite**:

```
tests/e2e/smoke/
├── fixtures/
│   ├── sample_doc.pdf
│   ├── sample_table.xlsx
│   ├── sample_page.html
│   └── canary.txt
├── test_cli_offline_smoke.py      # Approach A: Maximize offline CLI process testing
└── test_notebooklm_live_probe.py  # Approach B: Minimal opt-in live Google canary probe
```

### Approach A: Maximized Offline CLI Process Runner
Tests 95%+ of the heavy software factory pipeline by invoking the actual CLI entrypoint (`notebookbridge ingest --target mock ...`) against a rich set of local canned fixtures and a local HTTP test server.

### Approach B: Minimal Live Google NotebookLM Canary Probe
An opt-in live test (`NOTEBOOKLM_LIVE_SMOKE=true` / `pytest -m live_smoke`) that uploads a single tiny 1-page document (`canary.txt`) and 1 static public URL (`https://example.com`) to verify that Google NotebookLM login, notebook creation, and source attachment succeed against live Google servers.

---

## 6. Part A Offline CLI Input & Assertion Matrix

Approach A tests the CLI process against three distinct input categories to guarantee robustness:

| Category | Input Fixture Type | Input Description & Scenario | Expected System Behavior & Assertions |
| :--- | :--- | :--- | :--- |
| **Nominal** | Standard Multi-Format Files | Clean PDF, DOCX, PPTX, XLSX, TXT, MD | • Process Exit Code: `0`<br>• Source documents parsed cleanly into bundles<br>• Correctly registered in `state.json`<br>• Preserves document titles and metadata tags |
| **Nominal** | Static Web URL | Local HTML article served via local HTTP server | • Strips cookie banners, headers, and footers<br>• Extracts main body content into bundle |
| **Nominal** | Bookmark Export File | Chrome/Firefox exported bookmarks HTML file | • Parses individual bookmark links<br>• Ingests bookmarks as separate source documents |
| **Edge** | Content Hashing / Duplicates | Two identical file payloads in the same ingestion batch | • First document registered cleanly<br>• Second document detected as duplicate via SHA-256 hash<br>• Deduplicated without duplicate bundle creation |
| **Edge** | Special Paths & Encodings | Path containing spaces, symbols & Unicode (`/tmp/Test 📄 File #1.md`) | • Path resolves cleanly across Linux, macOS, and Windows<br>• Non-ASCII UTF-8 characters preserved in content |
| **Edge** | Dirty HTML Page | Web page with scripts, sidebars, and cookie popups | • `trafilatura` and BeautifulSoup4 filter out script tags & banners<br>• Clean article text retained |
| **Exceptional** | Zero-Byte Empty File | Completely empty file (`empty.txt`, 0 bytes) | • Process Exit Code: `0`<br>• Skipped gracefully with warning in log<br>• No corrupt zero-length bundle created |
| **Exceptional** | Corrupt / Fake PDF | Plain text file renamed as `invalid.pdf` | • PDF parser catches header parse error<br>• Error quarantined in `errors.log`<br>• Process completes without unhandled exception |
| **Exceptional** | Network 404 / Refused | Request to invalid URL (`http://localhost:9999/404`) | • Retries exhaust cleanly via `tenacity`<br>• Error quarantined in `errors.log`<br>• Other valid files in batch still ingest successfully |

---

## 7. Real Resource Verification (Unmocked Execution)

The acceptance test suite executes **without mocks** using real underlying system resources:

- **Real Filesystem Operations**: Interacts directly with the host filesystem using temporary directories (`tmp_path`), creating real files, executing atomic file replace operations (`os.replace`), and validating disk reads/writes.
- **Real Cryptographic Hashing**: Computes standard library SHA-256 content digests (`hashlib.sha256`) against actual document string payloads.
- **Real State Repository Engine**: Instantiates and executes `AtomicJsonStateRepository`, serializing state data structures to disk as actual JSON files and reloading them.
- **Real Subprocess Invocation**: Executes system `git check-ignore` sub-processes via standard library `subprocess.run` to confirm `.gitignore` rule enforcement on disk.
- **Real Application Pipeline**: Runs full instances of `ConsolidationService`, `EthicalCrawlingPolicy`, `PreflightValidator`, and domain objects (`SourceDocument`, `ContentHash`, `IngestionState`) without stubbing or `unittest.mock.MagicMock` wrappers.

---

## 8. Initial Configuration & Acceptance Test Execution Guide

### Quick Reference: One-Line Commands

| Scope | One-Line Command | Description |
| :--- | :--- | :--- |
| **All Offline / Mock Tests** (Default) | `uv run pytest` | Runs all 320+ offline unit, integration, and CLI mock tests with 80%+ coverage gate. Live tests skip automatically. |
| **All Offline / Mock Tests** (Fast, No Cov) | `uv run pytest --no-cov` | Fast offline test execution bypassing coverage checks. |
| **All Live Tests** (Acceptance + Probes) | `NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest tests/step_defs/test_live_acceptance.py tests/e2e/smoke/test_notebooklm_live_probe.py -v --no-cov` | Executes all unmocked live acceptance workflows and Google NotebookLM canary probes. |
| **Entire Test Suite** (Offline + Live All-In-One) | `NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest -v --no-cov` | Executes every single test (all 323+ offline and live tests combined). |

---

### Step 1: Environment & Dependency Preparation

Ensure the `uv` toolchain is installed and all project dependency groups are synchronized:

```bash
# Install and synchronize all dependency groups
uv sync --all-groups
```

### Step 2: Generate & Verify Zero-PII Test Configuration

Before running live acceptance tests, generate a zero-PII test configuration file (`.env.test`) using the automator script:

```bash
# 1. Generate .env.test template configuration file
uv run python scripts/setup_test_config.py --path .env.test

# 2. Dry-run mode (outputs template content without writing to disk)
uv run python scripts/setup_test_config.py --dry-run

# 3. Verify if target configuration file is safely ignored by Git
uv run python scripts/setup_test_config.py --verify-only --path .env.test
```

The script generates a scrubbed template:
```ini
# Zero-PII Live Acceptance Testing Configuration
# DO NOT COMMIT REAL CREDENTIALS OR PII TO REPOSITORY
NOTEBOOKLM_LIVE_TEST=false
NOTEBOOKLM_TEST_API_KEY=YOUR_API_KEY_HERE
NOTEBOOKLM_TEST_ENDPOINT=https://localhost:8080
```

### Step 3: Export Live Test Flags in Terminal Session

Live acceptance tests and live canary probes are opt-in to ensure standard CI builds remain fast and offline. Enable live execution flags in your shell:

```bash
export NOTEBOOKLM_LIVE_TEST=true
export NOTEBOOKLM_LIVE_SMOKE=true
export NOTEBOOKLM_LIVE_MULTI_SOURCE=true
```

### Step 4: Detailed Test Execution Commands

> **Note on Coverage (`--no-cov`)**: The project enforces an 80% code coverage threshold ([pyproject.toml](../pyproject.toml)) across `src/notebookbridge/`. When running targeted single test files or test subsets that do not import every package module, pass `--no-cov` to bypass coverage checks for isolated runs. Omit `--no-cov` when executing the full test suite (`uv run pytest`).

#### Part 1: Running All Offline & Mock Test Suites

1. **Run All Offline/Mock Tests (Standard CI Mode with Coverage Gate)**:
   ```bash
   uv run pytest
   ```
   *Runs all 320+ unit tests, domain integration tests, BDD step definitions, and offline CLI smoke tests. Live tests skip automatically.*

2. **Run All Offline/Mock Tests (Fast Mode, Bypassing Coverage)**:
   ```bash
   uv run pytest --no-cov
   ```

3. **Run Offline Hybrid Smoke Suite Only (Approach A)**:
   ```bash
   uv run pytest -m smoke -v
   ```
   *Executes fast CLI process tests with canned local fixtures across Nominal, Edge, and Exceptional cases.*

4. **Run All Gherkin BDD Acceptance Step Definitions**:
   ```bash
   uv run pytest tests/step_defs/ -v --no-cov
   ```

5. **Run Zero-PII Configuration Automator Tests**:
   ```bash
   uv run pytest tests/step_defs/test_zero_pii_config.py -v --no-cov
   ```

---

#### Part 2: Running All Live Test Suites (Opt-In)

1. **Run ALL Live Acceptance & Canary Probe Tests Combined**:
   ```bash
   NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest tests/step_defs/test_live_acceptance.py tests/e2e/smoke/test_notebooklm_live_probe.py -v --no-cov
   ```
   *Executes zero-PII live ingestion acceptance workflows and Google NotebookLM single-source & multi-source canary probes.*

2. **Run Live Google NotebookLM Canary Probes Only**:
   ```bash
   NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest tests/e2e/smoke/test_notebooklm_live_probe.py -v --no-cov
   ```

3. **Run Zero-PII Live Acceptance Workflows Only**:
   ```bash
   NOTEBOOKLM_LIVE_TEST=true uv run pytest tests/step_defs/test_live_acceptance.py -v --no-cov
   ```

4. **Run Entire Repository Suite (Offline + Live Combined)**:
   ```bash
   NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest -v --no-cov
   ```

---

## 9. Related Documentation

- [User Guide](USER_GUIDE.md)
- [Architecture Overview](architecture/1_Project_Overview.md)
- [ADR 0013: Zero-PII Acceptance Testing & Rebranding](adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md)
