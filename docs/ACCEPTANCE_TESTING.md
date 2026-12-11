# NotebookBridge Acceptance Testing Scope & Execution Guide

This document provides a comprehensive review of the acceptance testing framework for **NotebookBridge**, detailing what the tests cover, real-world operational risks for non-technical users, risk mitigation strategies, unmocked real resource usage, the **Hybrid Dual-Mode Smoke Suite**, and instructions for initial configuration and execution.

---

## 1. Scope & Architecture of Acceptance Testing

NotebookBridge employs a Behavior-Driven Development (BDD) acceptance testing architecture powered by `pytest-bdd` and executable Gherkin feature files stored in `[tests/features/](../tests/features/)`.

The acceptance testing framework consists of three complementary tiers:
1. **Offline & System Acceptance Suite**: 50 Gherkin `.feature` specifications and pytest step definitions covering all 15 operational layers of the software factory (domain models, state persistence, document parsing, HTML scrubbing, CLI workflows, resilient retries, cloud scrapers, and target engines).
2. **Zero-PII Live Acceptance Suite**: Specialized unmocked acceptance tests ([tests/features/live_acceptance.feature](../tests/features/live_acceptance.feature) and [tests/step_defs/test_live_acceptance.py](../tests/step_defs/test_live_acceptance.py)) designed to verify end-to-end ingestion pipelines using isolated zero-PII local configurations without risking credential or state file leaks.
3. **Hybrid Dual-Mode Smoke Suite (Approach C)**: A dedicated end-to-end testing suite under `[tests/e2e/smoke/](../tests/e2e/smoke/)` combining a high-coverage offline CLI process runner (Approach A) with a lightweight, opt-in live Google NotebookLM canary probe (Approach B).

---

## 2. What the Acceptance Tests Cover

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

## 3. Real-World Operational Risks & Mitigation Strategies

While dry-runs and offline unit tests pass consistently, running the software in the real world with non-technical users introduces specific operational risks:

| Real-World Operational Risk | Root Cause / Why Dry-Runs Miss It | Architectural Mitigation Strategy |
| :--- | :--- | :--- |
| **Google NotebookLM DOM Drift** | Target web app updates buttons, dialogs, or DOM elements without warning. | • Semantic & accessible Playwright locators (`page.get_by_role(...)`) with fallback selector chains.<br>• Automated screenshot & DOM dump on test failure. |
| **Auth & Cookie Session Expiry** | Non-technical users face Google 2FA prompts, expired cookies, or bot challenges. | • Interactive Auth Helper (`notebookbridge auth`) to capture persistent local browser cookies ONCE.<br>• Preflight diagnostics (`notebookbridge doctor`). |
| **Network & Anti-Bot Scraping Blocks** | Target URLs use Cloudflare challenge screens, rate limits, or IP throttling. | • Exponential backoff retries (`tenacity`) with circuit breakers.<br>• Graceful error logging to `errors.log` quarantine. |
| **Corrupt Files & Machine Path Diversity** | Non-technical users ingest zero-byte files, corrupt PDFs, or paths with special symbols. | • Comprehensive input validation and MIME sniffing.<br>• Non-crashing error quarantine for individual bad files in a batch. |
| **Service Outages or Rejection** | Target AI platform is down or rejects upload payload. | • Automatic fallback export to local Obsidian archives (`~/NotebookLM_Archives/`) or Local RAG targets so zero data is lost. |

---

## 4. Hybrid Dual-Mode Smoke Suite Strategy (Approach C)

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

## 5. Part A Offline CLI Input & Assertion Matrix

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

## 6. Real Resource Verification (Unmocked Execution)

The acceptance test suite executes **without mocks** using real underlying system resources:

- **Real Filesystem Operations**: Interacts directly with the host filesystem using temporary directories (`tmp_path`), creating real files, executing atomic file replace operations (`os.replace`), and validating disk reads/writes.
- **Real Cryptographic Hashing**: Computes standard library SHA-256 content digests (`hashlib.sha256`) against actual document string payloads.
- **Real State Repository Engine**: Instantiates and executes `AtomicJsonStateRepository`, serializing state data structures to disk as actual JSON files and reloading them.
- **Real Subprocess Invocation**: Executes system `git check-ignore` sub-processes via standard library `subprocess.run` to confirm `.gitignore` rule enforcement on disk.
- **Real Application Pipeline**: Runs full instances of `ConsolidationService`, `EthicalCrawlingPolicy`, `PreflightValidator`, and domain objects (`SourceDocument`, `ContentHash`, `IngestionState`) without stubbing or `unittest.mock.MagicMock` wrappers.

---

## 7. Initial Configuration & Acceptance Test Execution

### Step 1: Generate Initial Zero-PII Test Configuration

Before running live acceptance tests, generate a zero-PII test configuration file (`.env.test`) using the automator script:

```bash
# Generate .env.test template configuration file
uv run python scripts/setup_test_config.py --path .env.test

# Dry-run mode (outputs template content without writing to disk)
uv run python scripts/setup_test_config.py --dry-run

# Verify if target configuration file is safely ignored by Git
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

To enable live acceptance tests, set the environment flag in your shell or update `.env.test`:
```bash
export NOTEBOOKLM_LIVE_TEST=true
export NOTEBOOKLM_LIVE_SMOKE=true
```

---

### Step 2: Run Acceptance Test Suites

#### A. Execute Offline Hybrid Smoke Suite (Approach A)
Run fast offline CLI process tests with canned fixtures across Nominal, Edge, and Exceptional cases:

```bash
uv run pytest -m smoke -v
```

#### B. Execute Live Google NotebookLM Canary Probe (Approach B)
Run opt-in live Google canary test using minimal data payload:

```bash
NOTEBOOKLM_LIVE_SMOKE=true uv run pytest -m live_smoke -v
```

#### C. Execute Live Zero-PII Acceptance Test
Run the unmocked live acceptance test suite:

```bash
NOTEBOOKLM_LIVE_TEST=true uv run pytest tests/step_defs/test_live_acceptance.py -v
```

#### D. Execute Zero-PII Configuration Automator Tests
Verify configuration generation and Git ignore protection:

```bash
uv run pytest tests/step_defs/test_zero_pii_config.py -v
```

#### E. Execute All Gherkin Acceptance Step Definitions
Run all BDD feature step definitions across the codebase:

```bash
uv run pytest tests/step_defs/ -v
```

#### F. Run Complete Test Suite
Run the full test suite (290+ tests):

```bash
uv run pytest
```

---

## 8. Related Documentation

- [User Guide](USER_GUIDE.md)
- [Architecture Overview](architecture/1_Project_Overview.md)
- [ADR 0013: Zero-PII Acceptance Testing & Rebranding](adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md)
