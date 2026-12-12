# Capability 20: Advanced Reliability, Content Loss Safety & Interface Anti-Fragility
## Feature 20.5: External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring EGM Technical Specification

---

## 1. Domain Taxonomy & Acceptance Criteria

### Capability 20: Advanced Reliability, Content Loss Safety & Interface Anti-Fragility
- **Capability AC:** System enforces content loss guardrails during pruning, provides interactive and rule-based playlist/podcast item selection for live media acceptance testing, extracts and compacts NotebookLM sources to local disk Markdown archives, expands non-NotebookLM contract test suites, and insulates against external interface/selector drifts.

---

### Feature 20.5: External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring
- **Parent Capability:** Capability 20
- **Feature AC:** Protects ingestion pipeline against Google NotebookLM UI changes using dynamic fallback selector chains, pre-flight DOM verification, and automated CI probe monitoring.
- **Target Feature File:** [tests/features/60_external_interface_insulation.feature](../../tests/features/60_external_interface_insulation.feature)
- **Target Test Files:** [tests/step_defs/test_11_playwright_gateway.py](../../tests/step_defs/test_11_playwright_gateway.py)
- **Target Implementation Files:**
  - [src/notebookbridge/adapters/playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py)
  - [src/notebookbridge/domain/exceptions.py](../../src/notebookbridge/domain/exceptions.py)
- **Traceable Scenarios:**
  1. `Scenario: Falling back to secondary DOM selectors when primary NotebookLM web element changes`
  2. `Scenario: Raising InterfaceDriftError with diagnostic DOM snapshot when all selector fallbacks fail`
  3. `Scenario: Nightly CI probe workflow detects upstream selector drift and dispatches notification`

---

## 2. Technical Design & Component Boundaries

### A. Dynamic Fallback Selector Map Dictionary (`SELECTOR_FALLBACKS`)
`PlaywrightNotebookLMGateway` in [src/notebookbridge/adapters/playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py) defines a centralized `SELECTOR_FALLBACKS` dictionary mapping logical UI actions to prioritized tuples of CSS/XPath selectors.

```python
SELECTOR_FALLBACKS: dict[str, tuple[str, ...]] = {
    "select_notebook": (
        "[data-notebook-id]",
        "div.notebook-card",
        "button[aria-label*='Notebook']",
        ".notebook-title",
    ),
    "upload_source": (
        "input[type='file']",
        "button:has-text('Add source')",
        "button[aria-label*='Add source']",
        "div[role='button']:has-text('Upload')",
    ),
    "delete_source": (
        "button[aria-label*='Delete']",
        "button:has-text('Remove')",
        "i.material-icons:has-text('delete')",
        "div[role='menuitem']:has-text('Delete')",
    ),
    "customize_audio": (
        "textarea[placeholder*='Customize']",
        "textarea[aria-label*='Customize']",
        "button:has-text('Generate')",
        "div[role='textbox'][aria-label*='Prompt']",
    ),
}
```

### B. Pre-flight DOM Verification & Resolution Engine
`PlaywrightNotebookLMGateway` encapsulates element location through pre-flight verification loops:
1. Method `_resolve_selector(page: Any, action_key: str) -> tuple[str, Any]`:
   - Retrieves ordered selectors for `action_key` from `SELECTOR_FALLBACKS`.
   - Iterates through selectors, performing a pre-flight element check via `page.locator(selector)`.
   - If selector returns matching elements (`loc.count() > 0`), logs matching selector and returns `(selector, locator)`.
   - If a primary selector fails, automatically attempts secondary and tertiary selectors in order.
   - If all fallback selectors fail to match, captures current HTML page DOM via `page.content()`, scrubs sensitive PII/tokens, and raises `InterfaceDriftError`.

### C. `InterfaceDriftError` Exception Definition & DOM Scrubbing
`InterfaceDriftError` is declared in [src/notebookbridge/domain/exceptions.py](../../src/notebookbridge/domain/exceptions.py), inheriting from `DomainError`.

```python
class InterfaceDriftError(DomainError):
    """Raised when all primary and fallback selectors fail due to upstream UI drift."""

    def __init__(
        self,
        action_key: str,
        attempted_selectors: list[str] | tuple[str, ...],
        dom_snapshot: str,
        timestamp: str | None = None,
    ) -> None:
        self.action_key = action_key
        self.attempted_selectors = list(attempted_selectors)
        self.dom_snapshot = self._scrub_snapshot(dom_snapshot)
        self.timestamp = timestamp or ""
        msg = (
            f"Interface drift detected for '{action_key}'. "
            f"Attempted {len(self.attempted_selectors)} selectors: {self.attempted_selectors}"
        )
        super().__init__(msg)

    @staticmethod
    def _scrub_snapshot(html: str) -> str:
        """Strip sensitive credentials, authorization tokens, and PII from DOM HTML."""
        import re

        # Mask email addresses
        scrubbed = re.sub(
            r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
            "[SCRUBBED_EMAIL]",
            html,
        )
        # Mask bearer tokens and session keys
        scrubbed = re.sub(
            r"(bearer\s+|token=|[a-zA-Z0-9_-]{32,})",
            "[SCRUBBED_TOKEN]",
            scrubbed,
            flags=re.IGNORECASE,
        )
        return scrubbed
```

### D. Automated CI Probe Verification Script & Workflow
1. Verification Script `scripts/ci_probe_verify.py`:
   - Command-line tool executed by CI pipelines.
   - Instantiates `PlaywrightNotebookLMGateway` against live or mock NotebookLM interface.
   - Verifies that all primary selectors in `SELECTOR_FALLBACKS` resolve cleanly.
   - If any primary selector requires fallback or fails completely, generates a JSON drift report (`ci_probe_report.json`) and exits with non-zero status code (1).
2. GitHub Actions Nightly Workflow `.github/workflows/ci_nightly_probe.yml`:
   - Triggers on schedule (`cron: '0 2 * * *'`) and manual `workflow_dispatch`.
   - Runs `python scripts/ci_probe_verify.py`.
   - On failure, uploads diagnostic DOM snapshot artifact and dispatches failure notification via alert issue/webhook.

---

## 3. Data Flow & Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Pipeline as Ingestion Pipeline
    participant Gateway as PlaywrightGateway
    participant Page as Playwright Page DOM
    participant Diagnostic as Diagnostic Engine

    Pipeline->>Gateway: execute_action(action_key)
    Gateway->>Gateway: Lookup SELECTOR_FALLBACKS[action_key]
    loop For each selector in fallback chain
        Gateway->>Page: locator(selector).count()
        alt Selector matches DOM element
            Page-->>Gateway: count > 0 (Success)
            Gateway-->>Pipeline: return element locator
        else Selector fails
            Page-->>Gateway: count == 0
            Gateway->>Gateway: Log fallback attempt & try next selector
        end
    end
    opt All selectors fail
        Gateway->>Page: content() [Fetch raw HTML]
        Page-->>Gateway: raw DOM HTML
        Gateway->>Diagnostic: _scrub_snapshot(raw HTML)
        Diagnostic-->>Gateway: scrubbed DOM snapshot
        Gateway-->>Pipeline: raise InterfaceDriftError(action_key, attempted_selectors, dom_snapshot)
    end
```

---

## 4. Verification & Quality Gates

Every implementation step for Feature 20.5 must satisfy the following quality gates:

1. **BDD Scenario Tests:**
   ```bash
   uv run pytest tests/step_defs/test_11_playwright_gateway.py
   ```
2. **Type Checking Gate:**
   ```bash
   uv run ty check
   ```
3. **Linting & Formatting Gate:**
   ```bash
   uv run ruff check . && uv run ruff format --check .
   ```
4. **Mermaid Validation Gate:**
   ```bash
   validate-mermaid docs/specs/60_external_interface_insulation.md
   ```

---

## 5. Zero-Context Goldfish Review

### Axis 1: Document & Repo Standards Audit
- **Python Toolchain:** Uses modern Python 3.11+ type hints (`str | Path`, `tuple[str, ...]`, `dict[str, Any]`), PEP 735 `uv` workflow compatibility.
- **File Link Verification:** All repo references use valid relative Markdown links (`[src/notebookbridge/adapters/playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py)`).
- **Artifact Span Standard:** Ephemeral output files (`ci_probe_report.json`) are backticked spans, avoiding broken hyperlinks.
- **Mermaid Syntax:** Validated with clean edge labels (`-->`) and valid diagram structure.

### Axis 2: Functional Specification & Requirements Audit
- **Feature AC Completeness:** Fully defines fallback chains, DOM pre-flight checks, `InterfaceDriftError` with PII-scrubbed DOM snapshots, and CI probe verification script.
- **Gherkin Traceability:** Maps all 3 scenarios from [tests/features/60_external_interface_insulation.feature](../../tests/features/60_external_interface_insulation.feature):
  1. Fallback to secondary selectors verified via `_resolve_selector`.
  2. `InterfaceDriftError` exception with scrubbed snapshot when fallbacks fail.
  3. Nightly CI probe verification script (`scripts/ci_probe_verify.py`) and GitHub Actions workflow defined.

### Review Verdict: APPROVED
The specification is complete, robust, and ready for TDD implementation planning.
