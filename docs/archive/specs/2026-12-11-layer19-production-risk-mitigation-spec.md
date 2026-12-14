# Capability 19: Production Operational Risk Mitigation Suite EGM Specification

## 1. Domain Taxonomy & Acceptance Criteria

### Capability 19: Production Operational Risk Mitigation Suite
- **Capability AC:** *Mitigates real-world production operational risks across scale ingestion, multi-backend API contract drift, browser session expiry, and live multi-file target uploads via high-capacity offline synthetic batch tests, multi-target mock contract suites, fast preflight session health checking with desktop system tray warnings, and opt-in multi-source live canary probes.*

---

### Feature 19.1: Synthetic Multi-Format Offline Batch Scale Test Suite
- **Parent Capability:** Capability 19
- **Feature AC:** Generates 50+ synthetic multi-format documents (PDF, DOCX, XLSX, HTML, audio stubs) to validate pipeline throughput, memory management, SHA-256 deduplication, and non-crashing error quarantining within a strict <5 second performance budget.
- **Target Feature File:** [tests/features/53_synthetic_batch_scale.feature](../../../tests/features/53_synthetic_batch_scale.feature)
- **Target Test File:** [tests/e2e/test_batch_scale.py](../../../tests/e2e/test_batch_scale.py)
- **Scenarios:**
  - `Scenario: Processing high-capacity multi-format synthetic document batch`
  - `Scenario: Enforcing batch performance budget under 5 seconds`

---

### Feature 19.2: Multi-Backend Gateway Offline Contract Test Suite
- **Parent Capability:** Capability 19
- **Feature AC:** Verifies REST/WebSocket API schema contracts and local filesystem vault structures for AnythingLLM, Local RAG, and Obsidian exporters against offline FastAPI mock endpoints.
- **Target Feature File:** [tests/features/54_multi_backend_contracts.feature](../../../tests/features/54_multi_backend_contracts.feature)
- **Target Test File:** [tests/step_defs/test_54_multi_backend_contracts.py](../../../tests/step_defs/test_54_multi_backend_contracts.py)
- **Scenarios:**
  - `Scenario: Validating AnythingLLM REST API contract and workspace ingestion`
  - `Scenario: Validating Local RAG vector DB ingestion contract`
  - `Scenario: Validating Obsidian knowledge vault formatting and front-matter integrity`

---

### Feature 19.3: Fast Preflight Session Health Checker & System Tray Warning
- **Parent Capability:** Capability 19
- **Feature AC:** Performs a fast HTTP HEAD/GET preflight request (<500ms) against Google NotebookLM using persistent Chromium profile cookies to detect 302 login redirects before batch jobs start, notifying desktop users via OS system tray popups if session re-authentication is needed.
- **Target Code Files:**
  - [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)
  - [src/notebookbridge/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)
- **Target Feature File:** [tests/features/55_preflight_session_health.feature](../../../tests/features/55_preflight_session_health.feature)
- **Target Test File:** [tests/step_defs/test_55_preflight_session_health.py](../../../tests/step_defs/test_55_preflight_session_health.py)
- **Scenarios:**
  - `Scenario: Fast HTTP preflight check confirms active Google NotebookLM session`
  - `Scenario: Expired session triggers system tray alert popup`

---

### Feature 19.4: Opt-In Multi-Source Live Canary Probe Scenario
- **Parent Capability:** Capability 19
- **Feature AC:** Uploads a 3-file multi-format payload (PDF, HTML, TXT) to Google NotebookLM under `NOTEBOOKLM_LIVE_MULTI_SOURCE=true` to verify live multi-source upload and context metadata tag preservation before executing immediate `finally:` teardown.
- **Target Test File:** [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py)
- **Scenarios:**
  - `Scenario: Execute live multi-source Google NotebookLM canary probe with metadata tag assertions`

---

## 2. Technical Design & Architecture

### A. Preflight Health Checker Extension (`PreflightValidator`)
Extends `PreflightValidator` in [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py):
```python
class PreflightValidator:
    def check_google_session(
        self,
        user_data_dir: str | Path = "~/.config/notebooklm/playwright",
        timeout: float = 0.5,
    ) -> bool:
        """Perform fast HTTP preflight check (<500ms) for Google NotebookLM session validity."""
```

### B. System Tray Alert Adapter Integration
Extends `SystemTrayAdapter` in [src/notebookbridge/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py):
```python
class SystemTrayAdapter:
    def notify_session_expired(self) -> None:
        """Display desktop system tray warning popup prompting user to run notebookbridge auth."""
```

### C. Synthetic Batch Generator (`tests/e2e/test_batch_scale.py`)
Uses standard library `io.BytesIO` and `Path` temp writers to generate synthetic PDF, DOCX, XLSX, HTML, and TXT fixtures without external heavy network calls or binary bloat.

---

## 3. Verification & Quality Gates

1. `uv run pytest -m batch_scale`
2. `uv run pytest tests/step_defs/test_54_multi_backend_contracts.py --no-cov`
3. `uv run pytest tests/step_defs/test_55_preflight_session_health.py --no-cov`
4. `uv run ty check`
5. `uv run ruff check .`
