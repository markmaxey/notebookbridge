---
name: notebookbridge-bdd-wsjf
description: Use when editing NotebookBridge ADRs, WSJF matrix (0009), specs, plans, or tests/ under the 9-domain Gherkin BDD taxonomy.
---

# NotebookBridge BDD, WSJF ADR & Test Domain Standards

## Global BDD & Gherkin Mandate

- **100% Gherkin BDD:** ALL tests across all stages and layers MUST use Gherkin `.feature` files (`tests/features/<domain>/<topic>.feature`) paired 1:1 with `pytest-bdd` step definitions (`tests/step_defs/<domain>/test_<topic>.py`).
- **Zero standalone `def test_*` functions:** Never add unstructured `def test_*` functions without `@scenario` (verified via AST check).
- **Shared helpers:** Put shared fixtures/helpers in `conftest.py`; zero cross-file `test_*.py` imports and zero root-level `.feature` or `test_*.py` files.
- **Determinism:** Run `uv run pytest -p randomly --count=5 <touched_tests>` before committing/pushing. Use condition-based waiting instead of fixed `time.sleep(...)` or `wait_for_timeout(...)`.

## Canonical 9-Domain Test & Documentation Layout

Organize `.feature` and `test_*.py` strictly under these 9 domain subfolders (`<snake_case_topic>.feature` + `test_<snake_case_topic>.py`):

1. `core_domain/` — Foundational domain models, state management, policies, CLI dispatcher.
2. `setup_presets/` — Preset vault, GUI storage configuration, setup wizards.
3. `sources_discovery/` — Adapters, scrapers, crawlers, OCR, discovery checklists.
4. `processing_targets/` — Gateways, optimizers, compactors, deduplication, export targets.
5. `audio_studio/` — Audio downloads, speech-to-text fallback, audio studio workflows.
6. `monitoring_diagnostics/` — Dashboards, metrics, log streaming, diagnostic bundles.
7. `security_resilience/` — Rate limiting, secret management, circuit breakers, fault tolerance.
8. `e2e/` — End-to-end integration workflows and live GUI execution suites.
9. `packaging_ci/` — Packaging specs, release integrity, container builds, CI verification gates.

## Two-Tier WSJF & Gherkin Verification Schema

All WSJF ADRs (`docs/adr/`) use:
- **Compact WSJF Table:** `| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |`
- **Gherkin Traceability Matrix:** `#### Gherkin Traceability Matrix` directly below each Capability table, listing each feature's `Feature:` title, file path(s), and bulleted `Scenario:` titles. Leave git tags/SHAs blank until implemented.
- **Lean Active ADR (`0009`):** Keep `docs/adr/0009-wsjf-feature-prioritization-matrix.md` under 100 lines by archiving completed Capabilities into `docs/archive/wsjf/completed-capabilities.md`.
- **Post-Completion Archiving & Hygiene:** Move completed specs (`docs/superpowers/specs/`) and plans (`docs/superpowers/plans/`) to `docs/archive/specs/` and `docs/archive/plans/`. Subagents must never read `docs/archive/` unless performing an explicit historical audit.
