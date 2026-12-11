# Technical Design Spec: Feature 17.1 Hybrid Dual-Mode E2E Smoke Test Suite

- **Date:** 2026-12-11
- **Capability:** Capability 17: Hybrid Dual-Mode Smoke Suite & Real-World Resilience Engine (v2.6.0)
- **Feature:** Feature 17.1: Hybrid Dual-Mode E2E Smoke Test Suite & Input Assertion Matrix
- **Status:** Approved / Draft Spec

---

## 1. Intent & Purpose

Non-technical users running NotebookBridge in production encounter real-world operational challenges: target UI DOM updates, session cookie expirations, network anti-bot blocks, corrupt input files, and complex OS path encodings. Standard unit tests and dry-run flags validate internal business logic syntactically but do not test the full end-to-end CLI binary process against real disk files, HTTP servers, or live target endpoints.

Feature 17.1 introduces a **Hybrid Dual-Mode Smoke Suite (Approach C)**:
1. **Approach A (Maximized Offline CLI Process Runner)**: Runs the actual CLI process (`notebookbridge ingest --target mock ...`) against a comprehensive set of local canned fixtures (PDF, DOCX, XLSX, PPTX, HTML, URLs) and a local HTTP test server. Exercises Nominal, Edge, and Exceptional cases, asserting exit code `0`, JSON state file updates (`state.json`), content hashing deduplication, and non-crashing error logging (`errors.log`).
2. **Approach B (Minimal Live Google NotebookLM Canary Probe)**: An opt-in live test (`NOTEBOOKLM_LIVE_SMOKE=true` / `pytest -m live_smoke`) that uploads a single tiny 1-page document (`canary.txt`) and 1 static public URL (`https://example.com`) to verify live authentication, notebook creation, and source attachment against Google NotebookLM.

---

## 2. Capability & Feature Acceptance Criteria

### Capability 17 AC
Guarantees real-world reliability for non-technical users by running high-coverage offline CLI process smoke tests against nominal, edge, and exceptional input matrices, combined with an opt-in live Google NotebookLM canary probe.

### Feature 17.1 AC
Executes unmocked offline CLI process smoke tests (`pytest -m smoke`) covering nominal, edge, and exceptional input categories, paired with an opt-in live Google NotebookLM canary probe (`pytest -m live_smoke`).

---

## 3. Gherkin Scenarios & Traceability

Mapped to [tests/features/51_hybrid_smoke_suite.feature](../../../tests/features/51_hybrid_smoke_suite.feature):

- **Scenario 1**: `Execute offline CLI smoke suite across nominal, edge, and exceptional input matrix`
- **Scenario 2**: `Execute live Google NotebookLM canary probe with small data payload`
- **Scenario 3**: `Capture scrubbed diagnostic bundle on live probe failure`

---

## 4. Input & Assertion Specification (Approach A)

| Input Category | Fixture File / Source | Specific Test Condition | Expected Assertion |
| :--- | :--- | :--- | :--- |
| **Nominal** | Multi-Format Files | Clean PDF, DOCX, PPTX, XLSX, TXT, MD | Exit code `0`, all docs parsed into bundles, registered in `state.json`. |
| **Nominal** | Static Web URL | Local HTML page on local HTTP server | Boilerplate stripped, text content extracted into bundle. |
| **Nominal** | Bookmark Export | Chrome/Firefox Netscape HTML file | Bookmarks extracted into individual source items. |
| **Edge** | Duplicate File Payloads | Two files with identical content SHA-256 | First doc ingested; second doc flagged as duplicate without double-bundling. |
| **Edge** | Special Paths & Encodings | Path with spaces & Unicode (`/tmp/Test 📄 File #1.md`) | Resolves across OS platforms; UTF-8 non-ASCII characters preserved. |
| **Edge** | Dirty Web Page | HTML with script tags, sidebars, cookie banners | Boilerplate filter strips scripts/banners; clean text retained. |
| **Exceptional** | Zero-Byte Empty File | `empty.txt` (0 bytes) | Exit code `0`, skipped gracefully with warning in log. |
| **Exceptional** | Corrupt / Fake PDF | Plain text file renamed as `invalid.pdf` | Header parse error caught, error quarantined in `errors.log`, process completes cleanly. |
| **Exceptional** | Network 404 / Refused | `http://localhost:9999/404` | Retries exhaust via `tenacity`, error quarantined in `errors.log`, remaining batch items succeed. |

---

## 5. Architecture & File Boundaries

```
tests/e2e/smoke/
├── __init__.py
├── fixtures/
│   ├── sample_doc.pdf
│   ├── sample_table.xlsx
│   ├── sample_page.html
│   └── canary.txt
├── test_cli_offline_smoke.py      # Approach A step defs & runner
└── test_notebooklm_live_probe.py  # Approach B step defs & runner
```

- **Pytest Configuration**: Register `@pytest.mark.smoke` and `@pytest.mark.live_smoke` in `[pyproject.toml](../../../pyproject.toml)`.
- **Quality Gates**: Every step implementation must pass `uv run pytest`, `uv run ty check`, and `uv run ruff check .`.
