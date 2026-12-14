# ADR 15: Repository Documentation Navigation, Gherkin Domain Taxonomy, and Pre-Implementation Docs-Only PR Review Gate

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision](#decision)
- [Considered Options](#considered-options)
- [Consequences](#consequences)
- [Status](#status)

## Context and Problem Statement

As NotebookBridge scaled across 26+ completed Capabilities (`v1.0.0`–`v3.4.0`), three structural friction points emerged:

1. **Documentation Discoverability & Link Gaps:** Across `41` non-archive directories, only the root [README.md](../../README.md) exists (`38` functional directories lack a `README.md`), `128` of `129` active Markdown documents lack a Table of Contents, and third-party tool mentions do not consistently link to their official homepages on first mention.
2. **Unbounded Flat Test Layout:** All `110` Gherkin files in [tests/features/](../../tests/features/) and `100` step-definition files in [tests/step_defs/](../../tests/step_defs/) reside in flat directories with three incompatible naming schemes (`01_`–`86_` with collisions at `42_*` and `43_*`, `layer11_*`–`layer14_*`, and unnumbered names), `4` multi-feature step-definition files (`test_pruning_service.py`, `test_50_notebook_compaction.py`, `test_54_multi_backend_contracts.py`, `test_11_playwright_gateway.py`), `1` mismatched stem (`47_resource_metadata_retention.feature` vs. `test_resource_metadata.py`), and no automated guardrails preventing future drift when Capabilities add, rename, or delete tests.
3. **Inadequate Console-Only Design Reviews:** Reviewing large EGM specs, architecture diagrams, implementation plans, and Gherkin scenarios inside the OpenCode terminal console before coding is difficult to scan and lacks line-level comments or rendered [Mermaid](https://mermaid.js.org) previews.

## Decision

1. **Hierarchical Folder Navigation & Documentation Standards:**
   - Every tracked functional directory (`docs/`, `src/`, `tests/`, `scripts/`, `packaging/`, `.github/`, and their subdirectories, excluding IDE metadata `.idea/`) MUST provide a `README.md` describing its purpose, listing its files, and linking to every child folder `README.md` (with purposeful Mermaid diagrams on architectural hubs and a lightweight index at `docs/archive/README.md`).
   - Every active Markdown document (outside `docs/archive/`) with `>= 80` lines or `>= 4` headings MUST include a `## Table of Contents` (short folder indexes `< 80` lines excluded).
   - Every active document MUST hyperlink the first mention of registered third-party products to their official homepages (verified offline against a canonical URL registry).
2. **Gherkin & Step-Definition Domain Taxonomy (9 Canonical Domains):**
   - Organize [tests/features/](../../tests/features/) and [tests/step_defs/](../../tests/step_defs/) into `9` canonical domain subfolders aligned with [docs/architecture/8_Scenarios_View.md](../architecture/8_Scenarios_View.md):
     - `core_domain/`
     - `setup_presets/`
     - `sources_discovery/`
     - `processing_targets/`
     - `audio_studio/`
     - `monitoring_diagnostics/`
     - `security_resilience/`
     - `e2e/` (feature files under `tests/features/e2e/`; execution runners stay under [tests/e2e/](../../tests/e2e/) with `tests/e2e/gui/` legacy numeric prefixes removed)
     - `packaging_ci/`
   - Inside each domain folder, normalize filenames to semantic `<snake_case_topic>.feature` and strict 1:1 `test_<snake_case_topic>.py` parity (splitting multi-feature step files and placing shared domain helpers in `tests/step_defs/<domain>/conftest.py` without cross-file test imports).
   - Enforce structural invariants automatically in both [scripts/validate_all.sh](../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../.github/workflows/ci.yml), exempting only `.feature` files whose parent Feature is explicitly `Planned` in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](0009-wsjf-feature-prioritization-matrix.md).
3. **Capability -> Feature -> Gherkin Traceability Atlas:**
   - Maintain explicit traceability linking Capabilities, Features, Feature ACs, `.feature` files, and `test_*.py` / E2E runners in [docs/architecture/8_Scenarios_View.md](../architecture/8_Scenarios_View.md) and `tests/features/README.md` (plus per-domain `README.md` Mermaid diagrams), verified offline in CI.
4. **Pre-Implementation Docs-Only GitHub PR Review Gate:**
   - At the end of Stage C (after `grill-with-docs`, EGM Goldfish review, `smart-docs`, planned `.feature` files, and `writing-plans`), push a dedicated `docs/<slug>-review` branch and open a Docs-Only Review PR targeting `master` via `gh pr create`.
   - Halt Stage D (`subagent-driven-development`) until the human reviewer manually approves and merges the Docs-Only Review PR on GitHub. Small `fix/<slug>` bugfixes and isolated chores that do not modify `docs/architecture/` or introduce new Capabilities/Features are exempt.
   - Keep [GLOSSARY.md](../../GLOSSARY.md) strictly focused on the NotebookBridge product domain rather than repository workflow mechanics.

## Considered Options

- **Keep Flat `tests/features/` + Numeric Prefixes:** Rejected because prefix collisions (`42_*`, `43_*`), legacy `layer11_*` naming, and unnumbered files already cause confusion and fail to scale past 100+ features.
- **Combine Docs & Implementation in a Single Long-Lived PR:** Rejected because implementation diffs dilute architectural review and GitHub stale-review semantics make pre-code sign-off ambiguous.
- **Console-Only Spec Review:** Rejected because terminal output cannot render Mermaid diagrams or support line-level review threads.

## Consequences

- **Positive:** Immediate folder-by-folder discoverability, rendered Mermaid/Markdown/Gherkin human review in GitHub UI prior to coding, 1:1 feature-to-test traceability, and deterministic CI prevention of future test/doc drift.
- **Negative:** One-time migration effort to relocate `110` `.feature` files, split/move `100` step-definition files (expanding to `104` + `4` new Capability 29 files), update `scenarios(...)` / `Path(__file__).parents[...]` / [scripts/sync_version.py](../../scripts/sync_version.py) / [scripts/validate_all.sh](../../scripts/validate_all.sh) references, and enforce an extra PR round-trip per Capability/Feature before Stage D implementation.

## Status

Accepted (Pending Capability 29 implementation).
