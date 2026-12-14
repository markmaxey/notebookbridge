# Implementation Plan: Capability 29 — Documentation Navigation, Gherkin Domain Organization & Pre-Implementation PR Review Gate

## Table of Contents

- [Overview & Prerequisite Documents](#overview--prerequisite-documents)
- [Story 1: Offline Documentation & Structural Integrity Engine (`verify_docs_integrity.py`)](#story-1-offline-documentation--structural-integrity-engine-verify_docs_integritypy)
- [Story 2: 9-Domain Gherkin & Step-Definition Reorganization](#story-2-9-domain-gherkin--step-definition-reorganization)
- [Story 3: Archive Hygiene, Folder `README.md` Hierarchy, TOCs, 3rd-Party Links & Traceability Atlas](#story-3-archive-hygiene-folder-readmemd-hierarchy-tocs-3rd-party-links--traceability-atlas)
- [Story 4: Docs-Only PR Review Gate (`AGENTS.md`, `ci.yml`, `validate_all.sh`) & Global Skill Sync](#story-4-docs-only-pr-review-gate-agentsmd-ciyml-validate_allsh--global-skill-sync)

---

## Overview & Prerequisite Documents

- **Specification:** [Capability 29 EGM Spec](../specs/2026-12-14-cap29-docs-nav-gherkin-review-gate-spec.md)
- **Architecture Views:** [6_Development_View.md](../../architecture/6_Development_View.md), [3_Workflow_Overview.md](../../architecture/3_Workflow_Overview.md), [8_Scenarios_View.md](../../architecture/8_Scenarios_View.md)
- **ADRs:** [ADR 0009](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 0015](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)
- **Gate Note:** Per ADR 0015, Stage D execution begins **only after** the Docs-Only Review PR containing Stage A–C artifacts is approved and merged on GitHub.

---

## Story 1: Offline Documentation & Structural Integrity Engine (`verify_docs_integrity.py`)

- **Advances:** Features 29.1, 29.2, 29.3
- **Gherkin Scenarios Covered:**
  - [docs_navigation_and_toc_gate.feature](../../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature) (all 4 scenarios)
  - [gherkin_domain_organization_guard.feature](../../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) (all 4 scenarios)
  - [requirements_gherkin_traceability.feature](../../../tests/features/packaging_ci/requirements_gherkin_traceability.feature) (all 3 scenarios)
- **Target Files:**
  - Create `scripts/verify_docs_integrity.py`
  - Create `tests/step_defs/packaging_ci/test_docs_navigation_and_toc_gate.py`
  - Create `tests/step_defs/packaging_ci/test_gherkin_domain_organization_guard.py`
  - Create `tests/step_defs/packaging_ci/test_requirements_gherkin_traceability.py`
- **Implementation Steps:**
  1. Write Red BDD step definitions for Features 29.1, 29.2, and 29.3 using temporary repo fixtures (`tmp_path`) to test missing folder `README.md`, missing parent-to-child links, missing TOCs, missing 3rd-party homepage links, flat `.feature`/`test_*.py` root violations, cross-file test imports, `Planned` WSJF exemptions, stale traceability references, and invalid [Mermaid](https://mermaid.js.org) syntax.
  2. Implement `scripts/verify_docs_integrity.py` with strictly typed pure-Python functions (`audit_folder_readmes`, `audit_tables_of_contents`, `audit_third_party_links`, `audit_gherkin_organization`, `audit_traceability_atlas`, `audit_mermaid_syntax`, `run_all_checks`) plus CLI entrypoint (`--root`, `--json`, `--check ...`).
  3. Ensure `audit_third_party_links` ignores code fences, inline backticks, headings, table headers, and existing Markdown links; ensure `audit_traceability_atlas` & `audit_gherkin_organization` respect `Status == Planned` in [ADR 0009](../../adr/0009-wsjf-feature-prioritization-matrix.md) and the `tests/e2e/gui/test_gui_full_matrix_e2e.py` binding rule.
- **Verification Gate:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_docs_navigation_and_toc_gate.py tests/step_defs/packaging_ci/test_gherkin_domain_organization_guard.py tests/step_defs/packaging_ci/test_requirements_gherkin_traceability.py -q --tb=short --no-cov`
  - `uv run ty check`
  - `uv run ruff check --quiet . && uv run ruff format --check .`

---

## Story 2: 9-Domain Gherkin & Step-Definition Reorganization

- **Advances:** Feature 29.2
- **Gherkin Scenarios Covered:**
  - [gherkin_domain_organization_guard.feature](../../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) (Scenarios 1 & 2)
- **Target Files:**
  - Relocate all `110` `.feature` files per Section 5 of the [Capability 29 EGM Spec](../specs/2026-12-14-cap29-docs-nav-gherkin-review-gate-spec.md) into `tests/features/<domain>/<topic>.feature`
  - Relocate/split all `100` step files into `tests/step_defs/<domain>/test_<topic>.py` (`104` files after splitting `test_pruning_service.py`, `test_50_notebook_compaction.py`, `test_54_multi_backend_contracts.py`, and `test_11_playwright_gateway.py`, plus aligning `test_resource_metadata.py` -> `test_resource_metadata_retention.py`)
  - Rename `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py` -> `test_gui_playwright_browser_e2e.py` and `test_82_gui_full_matrix_e2e.py` -> `test_gui_full_matrix_e2e.py`
  - Update `FEATURE_FILE` / `scenarios(...)` paths in all relocated test files, increment `parents[...]` depth in `test_gui_e2e_harness_preflight.py`, `test_bdd_compliance_cross_platform_gui_e2e.py`, `test_transitive_sbom_generator.py`, and `test_media_stt_google_passthrough.py`
  - Refactor dynamic cross-file test imports in `test_validate_all_security_live_gates.py` into shared helper module / `conftest.py`
  - Update hardcoded paths in [scripts/sync_version.py](../../../scripts/sync_version.py) and [scripts/validate_all.sh](../../../scripts/validate_all.sh)
- **Verification Gate:**
  - `uv run pytest -q --tb=short --no-cov` (full suite passes with 100% collected scenarios)
  - `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_validate_all_security_live_gates.py tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py -q --tb=short --no-cov`
  - `uv run ty check`
  - `uv run ruff check --quiet . && uv run ruff format --check .`

---

## Story 3: Archive Hygiene, Folder `README.md` Hierarchy, TOCs, 3rd-Party Links & Traceability Atlas

- **Advances:** Features 29.1, 29.3
- **Gherkin Scenarios Covered:**
  - [docs_navigation_and_toc_gate.feature](../../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature)
  - [requirements_gherkin_traceability.feature](../../../tests/features/packaging_ci/requirements_gherkin_traceability.feature)
- **Target Files:**
  - Move completed Cap 0–26 specs/plans from `docs/superpowers/` and `docs/specs/` into `docs/archive/specs/` and `docs/archive/plans/`
  - Create `docs/archive/README.md` + `README.md` files across all `38` non-archive functional folders (with parent-to-child links, descriptions, and purposeful Mermaid diagrams on architectural hubs)
  - Update [docs/architecture/8_Scenarios_View.md](../../architecture/8_Scenarios_View.md), `tests/features/README.md`, and `tests/features/<domain>/README.md` with Capability 0–29 -> Feature -> Gherkin traceability tables and Mermaid diagrams (disambiguating repeated headings with Feature IDs)
  - Add `## Table of Contents` to all qualifying active Markdown docs (`>= 80` lines or `>= 4` headings), preserving canonical `WorkspaceName` ordering in [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../USER_GUIDE.md) plus `#overview--core-v...-capabilities` and `<a id="...">` tags
  - Hyperlink first prose mentions of registered 3rd-party products to official homepages across active docs
- **Verification Gate:**
  - `uv run python scripts/verify_docs_integrity.py`
  - `uv run python scripts/sync_version.py`
  - `validate-mermaid docs/architecture/*.md docs/README.md tests/features/README.md`
  - `uv run pytest -q --tb=short --no-cov`

---

## Story 4: Docs-Only PR Review Gate (`AGENTS.md`, `ci.yml`, `validate_all.sh`) & Global Skill Sync

- **Advances:** Feature 29.4
- **Gherkin Scenarios Covered:**
  - [docs_pr_review_gate_workflow.feature](../../../tests/features/packaging_ci/docs_pr_review_gate_workflow.feature) (all 3 scenarios)
- **Target Files:**
  - Create `tests/step_defs/packaging_ci/test_docs_pr_review_gate_workflow.py`
  - Update [AGENTS.md](../../../AGENTS.md) with Stage C Docs-Only PR Review Gate, 9-domain Gherkin/step-def placement rules, TOC, and 3rd-party link standards
  - Update [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) to run `uv run python scripts/verify_docs_integrity.py`
  - Upon completion/merge, apply matching Stage C/D updates to `~/.config/opencode/AGENTS.md` and relevant global `SKILL.md` files (`smart-docs`, `egm-review-loop`)
- **Verification Gate:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_docs_pr_review_gate_workflow.py -q --tb=short --no-cov`
  - `./scripts/validate_all.sh`
  - `uv run ty check && uv run ruff check . && uv run ruff format --check .`
