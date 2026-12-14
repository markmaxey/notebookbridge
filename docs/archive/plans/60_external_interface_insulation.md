# Feature 20.5: External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring Implementation Plan

This plan details the step-by-step TDD implementation tasks for Feature 20.5 based on the approved EGM spec [docs/specs/60_external_interface_insulation.md](../../specs/60_external_interface_insulation.md).

## Target Files

- Implementation:
  - [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py)
  - [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)
  - `scripts/ci_probe_verify.py`
  - `.github/workflows/ci_nightly_probe.yml`
- Step Definitions & Tests:
  - [tests/step_defs/test_11_playwright_gateway.py](../../../tests/step_defs/test_11_playwright_gateway.py)
  - [tests/features/60_external_interface_insulation.feature](../../../tests/features/60_external_interface_insulation.feature)

---

## User Stories / Implementation Tasks

### User Story 1: `InterfaceDriftError` Exception & Diagnostic DOM Scrubbing
- **Goal:** Declare `InterfaceDriftError` in [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py) inheriting from `DomainError`.
- **Details:**
  - Store `action_key`, `attempted_selectors`, `dom_snapshot`, and `timestamp`.
  - Provide static method `_scrub_snapshot(html: str) -> str` to scrub emails (`[SCRUBBED_EMAIL]`) and bearer/session tokens (`[SCRUBBED_TOKEN]`).

### User Story 2: Dynamic Fallback Selectors & Pre-flight DOM Resolution
- **Goal:** Implement `SELECTOR_FALLBACKS` dictionary and `_resolve_selector` method in [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py).
- **Details:**
  - `SELECTOR_FALLBACKS` maps keys (`select_notebook`, `upload_source`, `delete_source`, `customize_audio`) to selector tuples.
  - `_resolve_selector(page: Any, action_key: str) -> tuple[str, Any]`:
    - Loops over selectors, checking `loc.count() > 0`.
    - Returns matching `(selector, locator)` on first match.
    - If all fail, calls `page.content()`, scrubs HTML via `InterfaceDriftError._scrub_snapshot`, and raises `InterfaceDriftError`.
  - Update gateway methods (`select_notebook`, `upload_source`, `delete_source`, `trigger_audio_overview`) to leverage `_resolve_selector`.

### User Story 3: BDD Step Definitions for Feature 60
- **Goal:** Add BDD step definitions in [tests/step_defs/test_11_playwright_gateway.py](../../../tests/step_defs/test_11_playwright_gateway.py) implementing [tests/features/60_external_interface_insulation.feature](../../../tests/features/60_external_interface_insulation.feature).
- **Details:**
  - Implement Given/When/Then steps for:
    - Primary selector failure leading to secondary fallback resolution.
    - Total fallback failure raising `InterfaceDriftError` with scrubbed DOM snapshot.
    - CI probe script execution detecting drift.

### User Story 4: Automated CI Probe Verification Script & Nightly Workflow
- **Goal:** Create `scripts/ci_probe_verify.py` and `.github/workflows/ci_nightly_probe.yml`.
- **Details:**
  - `scripts/ci_probe_verify.py` verifies selector integrity against live or mock DOM. Returns 0 on success, 1 on drift.
  - `.github/workflows/ci_nightly_probe.yml` configures scheduled nightly run (`cron: '0 2 * * *'`).

---

## Verification Protocol

1. `uv run pytest tests/step_defs/test_11_playwright_gateway.py`
2. `uv run ty check`
3. `uv run ruff check . && uv run ruff format --check .`
