# EGM Design Specification: Capability 41 — Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates

**Date:** 2026-12-20
**Status:** Stage C Draft (Docs-Only Review PR on `docs/cap41-review`)
**Canonical Catalog:** [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md)
**Predecessor:** [Capability 40 Spec](2026-12-20-cap40-windows-ingestion-gui-hardening-design.md) *(Capabilities 40 & 41 will enter `writing-plans` jointly after Stage C approval)*
**Backfilled Issues:** `#16` (`ADD-R1`), `#18` (`ADD-R2`), `#19` (`SET-R1`)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & WSJF Breakdown](#features--wsjf-breakdown)
- [Settled Decisions Traceability (Q1–Q10 & Recommendations)](#settled-decisions-traceability-q1q10--recommendations)
- [Module Boundaries & Tooling Contracts](#module-boundaries--tooling-contracts)
- [Joint Execution Readiness with Capability 40](#joint-execution-readiness-with-capability-40)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 41:** *Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates*
- **Capability AC:** *Every [NotebookBridge](../../../README.md) desktop workflow is enumerated in [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md) using [GLOSSARY.md](../../../GLOSSARY.md) **Primary Workflow** names and stable `<WORKFLOW>-<CLASS><N>` IDs, mapped 1:1 to offline `@journey:*` [pytest-bdd](https://pytest-bdd.readthedocs.io) / [Playwright](https://playwright.dev) tests enforced by `scripts/verify_journey_coverage.py`, backed by a shared fault-injection fixture library and GUI↔CLI parity corpus, reinforced with stateful fuzzing and journey-aware bug reporting, and protected in [GitHub Actions](https://github.com/features/actions) with failure evidence bundles, path-filtered strict snapshots, and `cp1252` encoding checks.*

## Features & WSJF Breakdown

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **41.1** Canonical Journey Catalog, Glossary Alignment & Coverage Gate | Maintain `docs/USER_JOURNEYS_GUI.md`, retire stale `UC-*`/`ST-*`/`Update Notebook` labels in `USE_CASE_TRACEABILITY.md`, and enforce 1:1 `@journey:<ID>` mapping via `scripts/verify_journey_coverage.py` in `scripts/validate_all.sh` Step 1.5 (`cp1252`) | [cap41_journey_coverage_gate.feature](../../../tests/features/core_domain/cap41_journey_coverage_gate.feature) | 10 | 2 | **5.00** | Planned |
| 2 | **41.2** Shared Fault & Source-Fidelity Golden Corpus + GUI↔CLI Parity | Centralize deterministic bad inputs/faults (corrupt PDF, 0-byte DOCX, OLE2 `.doc`, non-UTF8, low-yield PDF, OneDrive stub, expired auth, missing runtime, read-only dir, HTTP 429/500, Unicode/long paths) plus NotebookLM-parity golden source fixtures (PDF with tables/images, DOCX with headers/footers/footnotes/lists/links, PPTX with speaker notes/grouped shapes, XLSX with comments/uncalculated formulas, podcast RSS with `<podcast:transcript>`, video captions with speakers/paragraphs); assert zero silent loss, explicit `extraction_quality`/`fidelity_warnings`, and identical full extracted content, `config.json`, `sync_ledger.json`, and Markdown across CLI and GUI | [cap41_fault_fixtures_and_parity_corpus.feature](../../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature) | 9 | 2 | **4.50** | Planned |
| 3 | **41.3** Tier 1 `@journey:*` Click-Through & Regression Backfill | Execute offline Tier 1 Playwright click-through + persistence tests across all 5 Primary Workflows and `NAV` using the 5-dimension checklist, backfilling `ADD-R1` (`#16`), `ADD-R2` (`#18`), and `SET-R1` (`#19`) | [cap41_tier1_gui_journeys_and_regressions.feature](../../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Planned |
| 4 | **41.4** Tier 2 Matrix, Stateful Fuzzing & Journey-Aware Bug Reports | Run parameterized adapter/fault matrix, fold every `R` regression trigger into `gui_state_machine_invariants.feature`, and include active Primary Workflow, screen/step, last action, and redacted runtime in `Create GitHub Issue` | [cap41_tier2_fuzzing_and_issue_context.feature](../../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature) | 8 | 3 | **2.67** | Planned |
| 5 | **41.5** CI Failure Evidence Bundles, Strict Snapshots & Cross-OS Encoding | Upload Playwright `trace.zip`, screenshot, console log, and server stderr on `@pytest.mark.gui_e2e` CI failure; add path-filtered `capture_gui_snapshots.py --strict` job; enforce `PYTHONIOENCODING=cp1252` on coverage gate and CLI smoke journeys | [cap41_ci_evidence_and_snapshot_gate.feature](../../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature) | 8 | 3 | **2.67** | Planned |

## Settled Decisions Traceability (Q1–Q10 & Recommendations)

| Decision / Recommendation | Summary | Feature |
| :--- | :--- | :---: |
| **Q1** | Canonical `docs/USER_JOURNEYS_GUI.md` keyed by [GLOSSARY.md](../../../GLOSSARY.md) Primary Workflows; retire stale `UC-*`/`ST-*`/`Update Notebook` in [USE_CASE_TRACEABILITY.md](../../USE_CASE_TRACEABILITY.md) | **41.1** |
| **Q2** | Tier 1 (full Playwright + persistence) on core flows; Tier 2 (matrix, faults, fuzzing) on secondary adapters & rare toggles | **41.3**, **41.4** |
| **Q3** | Deterministic local HTTP fixtures + fault-injectable contract mocks; live external auth/service checks strictly opt-in canaries | **41.2**, **41.3** |
| **Q4 & Q6** | `<WORKFLOW>-<CLASS><N>` schema mapped 1:1 to `@journey:<ID>` and enforced by `scripts/verify_journey_coverage.py` in Step 1.5 (`cp1252`) | **41.1** |
| **Q7** | Uniform 5-Dimension Edge/Exception Checklist across all 5 Primary Workflows + `NAV` | **41.1**, **41.3** |
| **Q8** | Many-to-one mapping from Journey IDs to `scripts/capture_gui_snapshots.py --strict` visual states | **41.1**, **41.5** |
| **Q9** | Local runs targeted `@journey:*` + `@issue:*`; CI runs full offline Tier 1 + Tier 2 + coverage gate | **41.3**, **41.5** |
| **Q10** | Mandatory Bug-to-Journey `R` regression rule; backfill `#16` (`ADD-R1`), `#18` (`ADD-R2`), `#19` (`SET-R1`) | **41.3** |
| **Rec 1** | Shared GUI↔CLI parity corpus asserting identical `config.json`, `sync_ledger.json`, and compacted Markdown | **41.2** |
| **Rec 2** | Reusable fault-injection fixture library shared across CLI, unit, and GUI E2E | **41.2** |
| **Rec 3** | CI failure evidence bundles (`trace.zip`, screenshot, console log, server stderr) on `@pytest.mark.gui_e2e` failure | **41.5** |
| **Rec 4** | Path-filtered CI `capture_gui_snapshots.py --strict` job on `src/notebookbridge/gui/**` & `tests/e2e/gui/**` | **41.5** |
| **Rec 5** | Cross-OS `PYTHONIOENCODING=cp1252` checks & fixtures with spaces/Unicode/long Windows-style paths | **41.1**, **41.2**, **41.5** |
| **Rec 6** | Fold every `R` regression trigger into `gui_state_machine_invariants.feature` event pool | **41.4** |
| **Rec 7** | Journey-aware `Create GitHub Issue` body (active Primary Workflow, screen/step, last action, redacted browser/runtime) | **41.4** |

## Module Boundaries & Tooling Contracts

All new scripts and helpers follow `modern-python` typing ([ty](https://docs.astral.sh/ty/) / [Ruff](https://docs.astral.sh/ruff/)) and emit ASCII-only stdout on Windows `cp1252`:

- **`scripts/verify_journey_coverage.py` *(planned, Feature 41.1)*:**
  - Parses journey rows matching `^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$` from [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md).
  - Scans `tests/features/**/*.feature` for `@journey:<ID>` tags and `tests/e2e/gui/` / `tests/step_defs/` for matching `@scenario` bindings.
  - Fails non-zero with ASCII-only diagnostics on: (a) duplicate or malformed IDs, (b) catalog journeys missing a `@journey:<ID>` scenario, (c) orphan `@journey:<ID>` tags absent from the catalog, or (d) `R` regression rows missing `@issue:<N>`.
  - Wired into [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 1.5 with `PYTHONIOENCODING=cp1252` parity.
- **Shared Fault-Injection & Source-Fidelity Golden Fixture Library *(planned, Feature 41.2)*:**
  - Lives under `tests/fixtures/faults/` and `tests/fixtures/fidelity/` (with Python builder helpers in `tests/fixtures/fault_builders.py` for binary/stream fixtures so no large opaque binaries pollute git).
  - Covers golden extraction quality checks across PDF (text + Markdown tables + scanned OCR), DOCX (headings, lists, tables, footnotes, headers/footers, links, image captions), PPTX (slides, speaker notes, tables, grouped shapes, charts), XLSX (sheets, notes, uncalculated-formula warnings), podcast RSS (`<podcast:transcript>` VTT/SRT/JSON/TXT vs rich HTML show notes), and video captions (speaker labels & paragraph breaks without wall-of-text collapse).
  - Provides deterministic HTTP 429/500 local server fixture and injectable auth/runtime/OneDrive stubs reusable across unit, CLI, and Playwright E2E tests.
- **Journey-Aware Bug Report Context *(planned, Feature 41.4)*:**
  - Extends the bug report payload builder with a typed `JourneyContext(workflow, screen_step, last_action, browser_runtime_redacted)` attached by the [Flet](https://flet.dev) shell and scrubbed of PII/tokens before composing the GitHub issue body.
- **CI Workflow Updates ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml), *planned, Feature 41.5*):**
  - Upload Playwright `trace.zip`, screenshot, console log, and server stderr artifacts on `@pytest.mark.gui_e2e` failure.
  - Add a path-filtered job running `uv run python scripts/capture_gui_snapshots.py --strict` when `src/notebookbridge/gui/**` or `tests/e2e/gui/**` changes.
  - Run `PYTHONIOENCODING=cp1252` on `verify_journey_coverage.py` and CLI smoke journeys.

## Joint Execution Readiness with Capability 40

- **No `src/` modifications in this Stage C PR:** Only docs, WSJF ADR, architecture sync, and planned `.feature` files are included.
- **Baseline AST violations:** `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py::test_cold_start_fault_matrix_cli_parity_and_visual_qa` currently reports 11 expected baseline AST violations in [src/notebookbridge/gui/views/](../../../src/notebookbridge/gui/views/) scheduled for **Feature 40.4** Stage D implementation.
- **Joint Plan Order:** Once `docs/cap41-review` is approved and merged, `writing-plans` will plan Capabilities **40 and 41** together so `40.4` clears the AST gate while `41.1`/`41.2` land the coverage gate and fault corpus in parallel across disjoint files.

## Automated Verification & Testing Mandate

- **100% Gherkin BDD:** Zero standalone `def test_*` functions; every scenario paired 1:1 with `@scenario`.
- **Determinism:** `uv run pytest -p randomly --count=5 <touched_tests>` on all created/modified tests.
- **Static Gates:** `uv run python scripts/verify_docs_integrity.py`, `uv run python scripts/verify_journey_coverage.py` (once implemented), `uv run ty check src`, `uv run ruff check . && uv run ruff format --check .`.
