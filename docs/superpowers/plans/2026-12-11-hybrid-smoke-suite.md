# Hybrid Dual-Mode E2E Smoke Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a hybrid smoke test suite (`tests/e2e/smoke/`) combining high-coverage offline CLI process execution (Approach A) across nominal, edge, and exceptional input matrices with an opt-in live Google NotebookLM canary probe (Approach B).

**Architecture:** Approach A runs the CLI binary in a subprocess against local canned fixtures and a local HTTP server, verifying exit codes, state persistence, content hash deduplication, UTF-8 paths, and error quarantining without network access. Approach B runs an opt-in live Playwright probe (`NOTEBOOKLM_LIVE_SMOKE=true`) with a minimal data payload (`canary.txt` + static URL), generating zero-PII diagnostic bundles on failure.

**Tech Stack:** Python 3.11+, `pytest`, `pytest-bdd`, `subprocess`, `PlaywrightGatewayAdapter`, `AtomicJsonStateRepository`.

**Spec:** [docs/superpowers/specs/2026-12-11-layer17-1-hybrid-smoke-suite-design.md](../specs/2026-12-11-layer17-1-hybrid-smoke-suite-design.md)

## Global Constraints

- Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- BDD step definitions implementing [tests/features/51_hybrid_smoke_suite.feature](../../features/51_hybrid_smoke_suite.feature).
- Document-relative GitHub Markdown hyperlinks for all file paths.
- Code span formatting (backticks) for runtime state files (`state.json`, `.env.test`, `canary.txt`, `errors.log`, `diagnostics.zip`).

## Review Focus

1. **Uncaught Exceptions on Corrupt Inputs**: Invalid PDFs or zero-byte files must be logged to `errors.log` quarantine without causing non-zero exit codes or process crashes.
2. **Path Encoding Failures**: Special characters and spaces in file paths (`/tmp/Test 📄 File #1.md`) must resolve cleanly across Linux, macOS, and Windows.
3. **Duplicate File Ingestion**: Identical file payloads ingested in a single batch must be deduplicated via SHA-256 without double-bundling.
4. **Live Probe Cleanup**: Live Playwright canary probes must clean up created test notebooks and close browser contexts gracefully.
5. **PII Sanitization on Failure**: Failure diagnostics (`diagnostics.zip`) must scrub sensitive credential keywords before writing to disk.

---

### Task 1: Canned Test Fixtures & Local Mock HTTP Test Server Setup

**Files:**
- Create: `tests/e2e/smoke/fixtures/sample_doc.txt`
- Create: `tests/e2e/smoke/fixtures/sample_page.html`
- Create: `tests/e2e/smoke/fixtures/sample_bookmark.html`
- Create: `tests/e2e/smoke/fixtures/empty.txt`
- Create: `tests/e2e/smoke/fixtures/invalid.pdf`
- Create: `tests/e2e/smoke/fixtures/canary.txt`
- Create: `tests/e2e/smoke/conftest.py`
- Test: `tests/e2e/smoke/test_fixtures.py`

**Interfaces:**
- Consumes: Python `http.server` standard library, `pathlib.Path`, `pytest.fixture`.
- Produces: `local_http_server` fixture yielding local base URL (e.g., `http://127.0.0.1:8888`), fixture paths helper.

- [ ] **Step 1: Write the failing test for test fixtures and local HTTP server**

```python
def test_local_http_server_and_fixtures(local_http_server: str, fixtures_dir: Path) -> None:
    assert (fixtures_dir / "canary.txt").exists()
    assert (fixtures_dir / "invalid.pdf").exists()
    assert local_http_server.startswith("http://")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/e2e/smoke/test_fixtures.py -v`
Expected: FAIL with missing fixture / module error.

- [ ] **Step 3: Implement fixtures and `local_http_server` fixture in `tests/e2e/smoke/conftest.py`**

Create sample text, HTML, bookmark, zero-byte, corrupt PDF, and canary files under `tests/e2e/smoke/fixtures/`. Implement threaded `http.server` fixture serving `fixtures/` on a free local port.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/e2e/smoke/test_fixtures.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/e2e/smoke/
git commit -m "feat(smoke): add canned test fixtures and local HTTP test server"
```

---

### Task 2: Offline CLI Process Runner (Approach A)

**Files:**
- Create: `tests/e2e/smoke/test_cli_offline_smoke.py`
- Test: `tests/e2e/smoke/test_cli_offline_smoke.py`

**Interfaces:**
- Consumes: [tests/features/51_hybrid_smoke_suite.feature](../../features/51_hybrid_smoke_suite.feature), `subprocess.run`, `notebookbridge.cli`.
- Produces: `@pytest.mark.smoke` BDD step definitions for Scenario 1 (Nominal, Edge, Exceptional offline CLI smoke test).

- [ ] **Step 1: Write BDD scenario step definitions in `tests/e2e/smoke/test_cli_offline_smoke.py`**

```python
from pytest_bdd import given, scenarios, then, when

scenarios("../../features/51_hybrid_smoke_suite.feature")
# Implement step defs matching Scenario 1: Execute offline CLI smoke suite across nominal, edge, and exceptional input matrix
```

- [ ] **Step 2: Run test to verify step definitions execute**

Run: `uv run pytest tests/e2e/smoke/test_cli_offline_smoke.py -v`
Expected: FAIL or Step definitions executed.

- [ ] **Step 3: Implement CLI subprocess execution and assertion steps**

Implement step functions:
- `given_local_smoke_fixtures`: Loads paths for nominal, edge, and exceptional fixtures.
- `when_running_cli_offline_smoke`: Invokes `python -m notebookbridge.cli ingest --target mock ...` via `subprocess.run` with `--state-file` in temporary directory.
- `then_nominal_inputs_parsed`: Asserts exit code `0`, `state.json` created, source documents registered.
- `then_edge_inputs_handled`: Asserts duplicate file SHA-256 deduplicated and special characters in paths handled cleanly.
- `then_exceptional_inputs_quarantined`: Asserts zero-byte file skipped, corrupt PDF logged to `errors.log`, process completed without unhandled exception.

- [ ] **Step 4: Run test to verify offline smoke suite passes**

Run: `uv run pytest tests/e2e/smoke/test_cli_offline_smoke.py -v -m smoke`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/e2e/smoke/test_cli_offline_smoke.py
git commit -m "feat(smoke): implement offline CLI process runner and input matrix assertions"
```

---

### Task 3: Opt-In Live Google NotebookLM Canary Probe & Diagnostic Exporter (Approach B)

**Files:**
- Create: `tests/e2e/smoke/test_notebooklm_live_probe.py`
- Test: `tests/e2e/smoke/test_notebooklm_live_probe.py`

**Interfaces:**
- Consumes: [tests/features/51_hybrid_smoke_suite.feature](../../features/51_hybrid_smoke_suite.feature), `PlaywrightGatewayAdapter`, `notebookbridge.utils.diagnostics`.
- Produces: `@pytest.mark.live_smoke` BDD step definitions for Scenarios 2 & 3 (Live canary probe & diagnostic export).

- [ ] **Step 1: Write BDD scenario step definitions in `tests/e2e/smoke/test_notebooklm_live_probe.py`**

```python
from pytest_bdd import given, scenarios, then, when

scenarios("../../features/51_hybrid_smoke_suite.feature")
# Implement step defs matching Scenario 2 & 3
```

- [ ] **Step 2: Run test to verify skip when `NOTEBOOKLM_LIVE_SMOKE` is not set**

Run: `uv run pytest tests/e2e/smoke/test_notebooklm_live_probe.py -v`
Expected: SKIPPED (Live smoke test environment not enabled)

- [ ] **Step 3: Implement live canary probe and failure diagnostic steps**

Implement step functions:
- `given_live_env_credentials`: Checks `os.getenv("NOTEBOOKLM_LIVE_SMOKE")`, skipping if false.
- `when_executing_live_canary_probe`: Invokes `PlaywrightGatewayAdapter` with `canary.txt` and static URL `https://example.com`.
- `then_probe_succeeds`: Asserts notebook created and source attached.
- `then_scrubbed_diagnostics_captured`: On failure, catches exception, captures screenshot and calls `create_bug_report()` / diagnostic exporter to create anonymized `diagnostics.zip`.

- [ ] **Step 4: Run test to verify execution**

Run: `uv run pytest tests/e2e/smoke/test_notebooklm_live_probe.py -v -m live_smoke`
Expected: SKIPPED (or PASS if live smoke flag set)

- [ ] **Step 5: Commit**

```bash
git add tests/e2e/smoke/test_notebooklm_live_probe.py
git commit -m "feat(smoke): implement opt-in live Google NotebookLM canary probe and failure diagnostics"
```
