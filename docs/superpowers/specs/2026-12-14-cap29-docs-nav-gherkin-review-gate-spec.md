# EGM Technical Design Spec: Capability 29 — Repository Documentation Navigation, Gherkin Domain Organization & Pre-Implementation PR Review Gate

## Table of Contents

- [1. Capability & Acceptance Criteria](#1-capability--acceptance-criteria)
- [2. Stage B Pre-Mortem Hardening Integration](#2-stage-b-pre-mortem-hardening-integration)
- [3. Architecture & Module Boundaries](#3-architecture--module-boundaries)
- [4. Features, Feature ACs & Full Gherkin Scenarios](#4-features-feature-acs--full-gherkin-scenarios)
  - [Feature 29.1: Folder README Hierarchy, TOCs & Third-Party Product Hyperlinks](#feature-291-folder-readme-hierarchy-tocs--third-party-product-hyperlinks)
  - [Feature 29.2: Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails](#feature-292-gherkin-feature--step-definition-domain-reorganization--drift-guardrails)
  - [Feature 29.3: Capability-to-Feature-to-Gherkin Traceability Atlas & Verification](#feature-293-capability-to-feature-to-gherkin-traceability-atlas--verification)
  - [Feature 29.4: Pre-Implementation Docs-Only GitHub PR Review Gate](#feature-294-pre-implementation-docs-only-github-pr-review-gate)
- [5. Complete 110-Feature & Step-Definition Migration Map](#5-complete-110-feature--step-definition-migration-map)
- [6. Canonical Third-Party Product Homepage Registry](#6-canonical-third-party-product-homepage-registry)
- [7. User Story Decomposition](#7-user-story-decomposition)

---

## 1. Capability & Acceptance Criteria

- **Capability:** Capability 29 — Repository Documentation Navigation, Gherkin Domain Organization & Pre-Implementation PR Review Gate
- **Related ADRs:** [ADR 0009](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 0015](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)
- **Capability Acceptance Criteria (AC):**
  *Developers and AI agents can navigate every tracked functional directory via parent-linked `README.md` indexes and purposeful [Mermaid](https://mermaid.js.org) diagrams, jump inside any non-trivial active Markdown document (`>= 80` lines or `>= 4` headings) via a Table of Contents, reach official 3rd-party product homepages from first-mention hyperlinks, trace every Capability and Feature directly to domain-organized Gherkin `.feature` files and 1:1 `pytest-bdd` step definitions protected by CI guardrails, and review/approve all architecture, spec, plan, and Gherkin test design artifacts via a dedicated Docs-Only GitHub PR before Stage D implementation begins.*

---

## 2. Stage B Pre-Mortem Hardening Integration

All 9 findings from the Stage B Pre-Mortem Audit are resolved directly in this design (no Critical/High risks deferred):

1. **[CRITICAL-1] Offline Python Mermaid Validator for CI Parity:** `validate-mermaid` is a workstation-local binary wrapping `npx @probelabs/maid`, absent from [GitHub Actions](https://github.com/features/actions) (`ubuntu-latest` / `windows-latest`). `scripts/verify_docs_integrity.py` implements a deterministic pure-Python Mermaid structural validator (`validate_mermaid_blocks`) checking diagram headers, unquoted pipe edge labels (`-->|"..."|`), unquoted multi-word `subgraph` IDs, and balanced code fences in both [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml). Local `validate_all.sh` continues invoking `validate-mermaid` when present (skipping gracefully if absent).
2. **[CRITICAL-2] `scripts/sync_version.py` Path Sync:** Lines 204–228 of [scripts/sync_version.py](../../../scripts/sync_version.py) are updated atomically with the Feature 29.2 file moves to reference `tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py`, `tests/features/packaging_ci/packaging_ci_version_bdd.feature`, and `tests/features/monitoring_diagnostics/web_dashboard.feature`.
3. **[CRITICAL-3] `pytest-bdd` Relative `FEATURE_FILE` & `Path(__file__).parents[...]` Depth:** Every relocated `tests/step_defs/<domain>/test_<topic>.py` rewrites `../features/...` to `../../features/<domain>/<topic>.feature` (or `Path(__file__).resolve().parents[2] / "features" / "<domain>" / "<topic>.feature"`). In addition, all 4 step modules that compute `tests/` or repo root via `Path(__file__).resolve().parents[...]` increment their parent index by `+1`:
   - `test_80a_gui_e2e_harness_preflight.py` (`parents[1] -> parents[2]`)
   - `test_82_bdd_compliance_cross_platform_gui_e2e.py` (`parents[1] -> parents[2]`)
   - `test_84_transitive_sbom_generator.py` (`parents[2] -> parents[3]`)
   - `test_86_media_stt_google_passthrough.py` (`parents[2] -> parents[3]`)
   Relocated `tests/e2e/` runners update `scenarios(...)` to point to `tests/features/e2e/<topic>.feature`, with one explicit cross-domain exception: `tests/e2e/gui/test_gui_full_matrix_e2e.py` (renamed from `test_82_gui_full_matrix_e2e.py`) binds live GUI scenarios (`2`, `3`, `4`) from `tests/features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature`, while `tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py` binds scenarios `1` and `5`.
4. **[HIGH-4] Live Gate & Dynamic Import Sync:** `scripts/validate_all.sh` line 38 and `tests/step_defs/packaging_ci/test_validate_all_security_live_gates.py` (originally `test_83_...`) are updated in lockstep to point to `tests/step_defs/e2e/test_live_acceptance.py` (or `tests/step_defs/security_resilience/test_live_acceptance.py` — standardized below under `e2e/`). Cross-file dynamic imports in `test_validate_all_security_live_gates.py` are replaced with shared helper functions under `tests/e2e/smoke/conftest.py` or `src/notebookbridge/services/` so `test_*.py` modules never import sibling `test_*.py` files.
5. **[HIGH-5] Canonical Workspace Order Under TOCs:** TOCs inserted into [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../USER_GUIDE.md) strictly list the six `WorkspaceName` workspaces in canonical affinity order (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) so `test_affinity_docs_semver_mermaid.py` (`test_85`) continues to pass.
6. **[HIGH-6] GitHub Slug & `HelpLinker` Protection:** TOCs are strictly bulleted Markdown lists (`- [Title](#slug)`), never subheadings (`###`), preserving [HelpLinker](../../../src/notebookbridge/gui/help_linker.py) heading matching, explicit `<a id="...">` tags in [docs/USER_GUIDE.md](../../USER_GUIDE.md), and the `#overview--core-v...-capabilities` double-hyphen anchor expected by [scripts/sync_version.py](../../../scripts/sync_version.py).
7. **[MEDIUM-7] `Planned`-Aware Traceability & Capability 27 Alignment:** The traceability verifier parses `Status` (`Planned` vs `Completed`) in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) so `Planned` features (including Capability 27's planned `.feature` targets and Docs-Only Review PR stubs) do not fail missing-step-def checks prior to Stage D implementation.
8. **[MEDIUM-8] Link & Artifact Guardrails on Generated `README.md`s:** `scripts/verify_docs_integrity.py` validates every relative link in all generated `README.md` files and rejects hyperlinked runtime/virtual artifacts (`state.json`, `config.json`, `requirements.txt`, `diagnostics.zip`, `robots.txt`).
9. **[LOW-9] Unique Feature-ID-Prefixed Headings:** Aggregated traceability views (`docs/architecture/8_Scenarios_View.md` and `tests/features/**/README.md`) prefix repeated subsection headings with Feature IDs (`### Feature 29.1: ...`) to eliminate duplicate GitHub slug collisions.

---

## 3. Architecture & Module Boundaries

### Python Toolchain & Dependency Groups (`modern-python`)
- **Zero new external PyPI dependencies** required (`pyproject.toml` dependency groups unchanged; verified with `uv run ruff`, `uv run ty check`, `uv run pytest`, Python 3.11+ `pathlib`, `re`, `ast`, `tomllib`).
- **New Verification Script:** `scripts/verify_docs_integrity.py` (strictly typed Python 3.11+ CLI module with `ty check` clean signatures and importable public functions tested by Capability 29 BDD scenarios).

### Public Interfaces in `scripts/verify_docs_integrity.py`
```python
from dataclasses import dataclass
from pathlib import Path

APPROVED_TEST_DOMAINS: tuple[str, ...] = (
    "core_domain",
    "setup_presets",
    "sources_discovery",
    "processing_targets",
    "audio_studio",
    "monitoring_diagnostics",
    "security_resilience",
    "e2e",
    "packaging_ci",
)


@dataclass(frozen=True)
class DocsIntegrityReport:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    checked_dirs: int
    checked_docs: int
    checked_features: int

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0


def audit_folder_readmes(root_dir: Path) -> list[str]: ...
def audit_tables_of_contents(root_dir: Path) -> list[str]: ...
def audit_third_party_links(root_dir: Path) -> list[str]: ...
def audit_gherkin_organization(root_dir: Path) -> list[str]: ...
def audit_traceability_atlas(root_dir: Path) -> list[str]: ...
def audit_mermaid_syntax(root_dir: Path) -> list[str]: ...
def run_all_checks(root_dir: Path) -> DocsIntegrityReport: ...
```

### Archive, Historical Specs & TOC Eligibility Rules
- **Excluded Directories for Folder `README.md` Rule:** `.git`, `.venv`, `.idea`, `.pytest_cache`, `.ruff_cache`, `__pycache__`, `dist`, `build`, `htmlcov`, `node_modules`, `test-results`, `.scratch`.
- **Archive & Completed Specs/Plans Hygiene:** `docs/archive/README.md` provides a lightweight index linking to `completed-capabilities.md`, `future-backlog.md`, `removed-capabilities.md`, `specs/README.md`, and `plans/README.md`. Per `AGENTS.md`, completed historical Capability 0–26 specs and plans currently remaining under `docs/superpowers/` and `docs/specs/` are moved into `docs/archive/specs/` and `docs/archive/plans/` during Story 3 (retaining only active/planned Capabilities 27+ specs/plans in `docs/superpowers/`). Historical docs inside `docs/archive/` are excluded from TOC, 3rd-party link, and relative-link rewrites.
- **TOC Eligibility Rule:** Any active `.md` file outside `docs/archive/` with `>= 80` lines **OR** `>= 4` Markdown headings (`## ` / `### `) requires a `## Table of Contents` (or `## Contents`) bulleted list placed before the first major body section. Short directory index `README.md` files (`< 80` lines and `< 4` headings) are exempt.
- **Cross-Domain E2E Runner Rule (`audit_gherkin_organization`):** Every `.feature` file outside `tests/features/e2e/` binds 1:1 to `tests/step_defs/<domain>/test_<topic>.py`, with the single approved cross-domain E2E integration exception for `tests/e2e/gui/test_gui_full_matrix_e2e.py` binding browser-matrix scenarios from `tests/features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature`.

---

## 4. Features, Feature ACs & Full Gherkin Scenarios

### Feature 29.1: Folder README Hierarchy, TOCs & Third-Party Product Hyperlinks
- **Feature AC:** Generates parent-linked `README.md` indexes (with purposeful Mermaid diagrams on architectural hubs) across all `38` non-archive functional folders plus `docs/archive/README.md`, adds `## Table of Contents` to all non-trivial active Markdown docs (`>= 80` lines or `>= 4` headings), and enforces first-mention homepage hyperlinks for registered 3rd-party products.
- **Target Feature File:** `tests/features/packaging_ci/docs_navigation_and_toc_gate.feature`

```gherkin
Feature: 29.1 Folder README Hierarchy, Table of Contents & Third-Party Product Hyperlinks

  Scenario: Every tracked functional directory has a README.md linked from its parent README
    Given the repository workspace root and tracked functional directories excluding IDE metadata
    When running audit_folder_readmes across the repository
    Then every functional directory should contain a README.md file
    And every parent folder README.md should hyperlink to each child folder README.md with a description

  Scenario: Every non-trivial active Markdown document includes a Table of Contents
    Given all active Markdown documents outside docs/archive/ with at least 80 lines or 4 headings
    When running audit_tables_of_contents across the repository
    Then every qualifying active document should include a bulleted Table of Contents section
    And every Table of Contents anchor link should resolve to a heading in that document

  Scenario: First mentions of registered third-party products hyperlink to official homepages
    Given the canonical third-party product homepage registry and active documentation files
    When running audit_third_party_links across active documentation
    Then the first mention of each registered third-party product in an active document should link to its official homepage

  Scenario: Verification script fails cleanly when a folder README, TOC, or relative link is missing
    Given a temporary repository copy missing a folder README.md, missing a TOC on a long document, or containing a broken relative link
    When executing run_all_checks against the temporary repository
    Then the integrity report should fail with descriptive errors identifying each violation
```

---

### Feature 29.2: Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails
- **Feature AC:** Reorganizes all `110` `.feature` files and `tests/step_defs/` into `9` canonical domain subfolders using `<snake_case_topic>.feature` and strict 1:1 `test_<snake_case_topic>.py` parity (splitting 4 multi-feature step files, normalizing `tests/e2e/gui/` filenames, supporting `conftest.py` per domain), and enforces zero root-level test files plus `Planned`-aware binding checks in [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml).
- **Target Feature File:** `tests/features/packaging_ci/gherkin_domain_organization_guard.feature`

```gherkin
Feature: 29.2 Gherkin Domain Organization & Structural Drift Guardrails

  Scenario: All Gherkin feature files and step definitions reside in approved domain subfolders with canonical names
    Given tests/features/, tests/step_defs/, and tests/e2e/ in the repository
    When running audit_gherkin_organization across the test suite
    Then zero .feature files should reside directly under tests/features/ and zero test_*.py files directly under tests/step_defs/
    And every .feature file should reside in one of the 9 approved domain subfolders using canonical snake_case naming

  Scenario: Every non-E2E domain feature file has a strict 1-to-1 step definition module without cross-file test imports
    Given all domain feature files outside tests/features/e2e/ and all modules under tests/step_defs/
    When inspecting [pytest-bdd](https://pytest-bdd.readthedocs.io) scenarios() bindings and AST imports across tests/step_defs/
    Then each non-E2E feature file should bind to exactly one tests/step_defs/<domain>/test_<topic>.py module
    And no test_*.py module should import another test_*.py module

  Scenario: Adding or deleting a test file without updating traceability or placing files at root fails CI guardrails
    Given a temporary repository where a new unorganized tests/features/foo.feature or unbound test file is added or a mapped feature is deleted
    When executing run_all_checks against the temporary repository
    Then the structural guardrail check should fail with non-zero errors explaining how to restore domain parity

  Scenario: Planned WSJF feature files pass Docs-Only Review PR checks before step definitions exist
    Given a temporary repository with a Feature marked Planned in docs/adr/0009-wsjf-feature-prioritization-matrix.md and a matching .feature file without a step definition yet
    When executing audit_gherkin_organization against the temporary repository
    Then the Planned feature file should be exempted from requiring a bound step definition module until implementation
```

---

### Feature 29.3: Capability-to-Feature-to-Gherkin Traceability Atlas & Verification
- **Feature AC:** Links every Capability (0–29) and Feature AC directly to its domain `.feature` file(s), `Scenario:` titles, and `test_*.py` / E2E runners via [docs/architecture/8_Scenarios_View.md](../../architecture/8_Scenarios_View.md) and `tests/features/README.md` (+ per-domain `README.md` Mermaid diagrams), verified automatically in [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml).
- **Target Feature File:** `tests/features/packaging_ci/requirements_gherkin_traceability.feature`

```gherkin
Feature: 29.3 Capability, Feature & Gherkin Traceability Verification

  Scenario: Every Capability and Feature in active and archived WSJF ADRs maps to documented Gherkin feature files
    Given docs/adr/0009-wsjf-feature-prioritization-matrix.md, docs/archive/wsjf/completed-capabilities.md, and tests/features/README.md
    When running audit_traceability_atlas across the repository
    Then every active and completed Feature with BDD coverage should resolve to existing domain .feature and test_*.py paths in tests/features/README.md

  Scenario: Traceability diagrams in Scenarios View and tests/features/README.md validate with validate-mermaid
    Given docs/architecture/8_Scenarios_View.md and all domain README.md Mermaid diagrams under tests/features/
    When running audit_mermaid_syntax across active documentation
    Then every Mermaid diagram block should pass structural syntax checks without parse errors

  Scenario: Removing or renaming a mapped feature file without updating traceability fails verification
    Given a temporary repository where a mapped .feature file is deleted without updating tests/features/README.md
    When executing audit_traceability_atlas against the temporary repository
    Then the audit should fail identifying the stale traceability reference
```

---

### Feature 29.4: Pre-Implementation Docs-Only GitHub PR Review Gate
- **Feature AC:** Updates repo [AGENTS.md](../../../AGENTS.md) (and global `~/.config/opencode/AGENTS.md` + workflow skills upon merge) to mandate a dedicated Docs-Only Review PR (`docs/<slug>-review` → `master`) at the end of Stage C containing specs, ADRs, C4+4+1 diagrams, planned `.feature` files, and plans, halting Stage D coding until manual GitHub PR approval and merge (exempting small `fix/<slug>` bugfixes).
- **Target Feature File:** `tests/features/packaging_ci/docs_pr_review_gate_workflow.feature`

```gherkin
Feature: 29.4 Pre-Implementation Docs-Only GitHub PR Review Gate

  Scenario: Stage C workflow documentation mandates a Docs-Only Review PR before Stage D implementation
    Given AGENTS.md and docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md
    When auditing Stage C and Stage D workflow documentation
    Then the workflow should require opening a Docs-Only Review PR containing specs, architecture diagrams, plans, and planned .feature files
    And the workflow should mandate halting Stage D implementation until human GitHub PR approval and merge

  Scenario: Docs-Only Review PR artifact bundle passes offline CI doc, TOC, Mermaid, and Planned-feature checks
    Given .github/workflows/ci.yml and scripts/validate_all.sh
    When inspecting CI and local validation steps for docs-only and feature branches
    Then both scripts/validate_all.sh and .github/workflows/ci.yml should execute verify_docs_integrity.py offline without external Node.js dependencies

  Scenario: Small fix branches without architecture or new feature additions are exempt from Docs-Only PR gating
    Given AGENTS.md Stage C Docs-Only PR rules and ADR 0015 exemption clauses
    When evaluating workflow requirements for small fix/<slug> bugfixes that do not modify docs/architecture/ or add new Capabilities or Features
    Then small fix branches should be explicitly exempted from requiring a separate Docs-Only Review PR
```

---

## 5. Complete 110-Feature & Step-Definition Migration Map

Every existing `.feature` file in [tests/features/](../../../tests/features/) maps deterministically into one of the `9` domain subfolders below (plus the `4` new `Planned` Feature 29.* `.feature` files under `packaging_ci/`):

### 5.1 `core_domain/` (9 Features)
| Legacy `.feature` | New `.feature` (`tests/features/core_domain/`) | New Step Def (`tests/step_defs/core_domain/`) |
|---|---|---|
| `01_domain_models.feature` | `domain_models.feature` | `test_domain_models.py` |
| `02_domain_state.feature` | `domain_state.feature` | `test_domain_state.py` |
| `03_consolidation.feature` | `consolidation.feature` | `test_consolidation.py` |
| `04_validation.feature` | `validation.feature` | `test_validation.py` |
| `05_policy.feature` | `policy.feature` | `test_policy.py` |
| `06_json_state.feature` | `json_state.feature` | `test_json_state.py` |
| `07_cli.feature` | `cli_dispatcher.feature` | `test_cli_dispatcher.py` |
| `41_atomic_state_store.feature` | `atomic_state_store.feature` | `test_atomic_state_store.py` |
| `zero_pii_config.feature` | `zero_pii_config.feature` | `test_zero_pii_config.py` |

### 5.2 `setup_presets/` (10 Features)
| Legacy `.feature` | New `.feature` (`tests/features/setup_presets/`) | New Step Def (`tests/step_defs/setup_presets/`) |
|---|---|---|
| `18_gui_wizard.feature` | `gui_wizard.feature` | `test_gui_wizard.py` |
| `20_gui_help_linker.feature` | `gui_help_linker.feature` | `test_gui_help_linker.py` |
| `35_gui_storage_config.feature` | `gui_storage_config.feature` | `test_gui_storage_config.py` |
| `70_universal_cross_platform_gui.feature` | `universal_cross_platform_gui.feature` | `test_universal_cross_platform_gui.py` |
| `72_config_overrides_manager.feature` | `config_overrides_manager.feature` | `test_config_overrides_manager.py` |
| `74_gui_6workspace_web_dashboard.feature` | `gui_6workspace_web_dashboard.feature` | `test_gui_6workspace_web_dashboard.py` |
| `74a_gui_state_pipeline.feature` | `gui_state_pipeline.feature` | `test_gui_state_pipeline.py` |
| `75_gui_setup_presets_vault.feature` | `gui_setup_presets_vault.feature` | `test_gui_setup_presets_vault.py` |
| `layer11_4_bookmark_wizard.feature` | `bookmark_wizard.feature` | `test_bookmark_wizard.py` |
| `layer11_8_presets_virality.feature` | `presets_virality.feature` | `test_presets_virality.py` |

### 5.3 `sources_discovery/` (19 Features)
| Legacy `.feature` | New `.feature` (`tests/features/sources_discovery/`) | New Step Def (`tests/step_defs/sources_discovery/`) |
|---|---|---|
| `12_html_cleaner.feature` | `html_cleaner.feature` | `test_html_cleaner.py` |
| `13_dynamic_scraper.feature` | `dynamic_scraper.feature` | `test_dynamic_scraper.py` |
| `14_base_parsers.feature` | `base_parsers.feature` | `test_base_parsers.py` |
| `15_office_parsers.feature` | `office_parsers.feature` | `test_office_parsers.py` |
| `16_composite_pdf_parsers.feature` | `composite_pdf_parsers.feature` | `test_composite_pdf_parsers.py` |
| `21_imap_adapter.feature` | `imap_adapter.feature` | `test_imap_adapter.py` |
| `22_ocr_engine.feature` | `ocr_engine.feature` | `test_ocr_engine.py` |
| `28_web_clipper.feature` | `web_clipper.feature` | `test_web_clipper.py` |
| `30_table_extractor.feature` | `table_extractor.feature` | `test_table_extractor.py` |
| `36_multi_platform_media_scraper.feature` | `multi_platform_media_scraper.feature` | `test_multi_platform_media_scraper.py` |
| `45_playlist_series_expansion.feature` | `playlist_series_expansion.feature` | `test_playlist_series_expansion.py` |
| `57_playlist_podcast_item_selection.feature` | `playlist_podcast_item_selection.feature` | `test_playlist_podcast_item_selection.py` |
| `71_source_discovery_checklist.feature` | `source_discovery_checklist.feature` | `test_source_discovery_checklist.py` |
| `76_gui_sources_discovery_media.feature` | `gui_sources_discovery_media.feature` | `test_gui_sources_discovery_media.py` |
| `layer11_3_gmail_attachments.feature` | `gmail_attachments.feature` | `test_gmail_attachments.py` |
| `layer11_5_gdrive_scraper.feature` | `gdrive_scraper.feature` | `test_gdrive_scraper.py` |
| `layer11_5_onedrive_dropbox.feature` | `onedrive_dropbox.feature` | `test_onedrive_dropbox.py` |
| `layer13_web_discovery_pruning.feature` | `web_discovery_pruning.feature` | `test_web_discovery_pruning.py` |
| `recursive_url_crawler.feature` | `recursive_url_crawler.feature` | `test_recursive_url_crawler.py` |

### 5.4 `processing_targets/` (24 Features)
| Legacy `.feature` | New `.feature` (`tests/features/processing_targets/`) | New Step Def (`tests/step_defs/processing_targets/`) |
|---|---|---|
| `10_gateway_protocol.feature` | `gateway_protocol.feature` | `test_gateway_protocol.py` |
| `11_playwright_gateway.feature` | `playwright_gateway.feature` | `test_playwright_gateway.py` (split from multi-feature) |
| `17_obsidian_exporter.feature` | `obsidian_exporter.feature` | `test_obsidian_exporter.py` |
| `42_boilerplate_filter.feature` | `boilerplate_filter.feature` | `test_boilerplate_filter.py` |
| `43_deduplication_service.feature` | `deduplication_service.feature` | `test_deduplication_service.py` |
| `44_bundle_optimizer.feature` | `bundle_optimizer.feature` | `test_bundle_optimizer.py` |
| `47_resource_metadata_retention.feature` | `resource_metadata_retention.feature` | `test_resource_metadata_retention.py` (aligned stem) |
| `48_notebook_consolidation.feature` | `notebook_consolidation.feature` | `test_notebook_consolidation.py` |
| `49_resource_recommender.feature` | `resource_recommender.feature` | `test_resource_recommender.py` |
| `50_notebook_compaction.feature` | `notebook_compaction.feature` | `test_notebook_compaction.py` (split from multi-feature) |
| `54_multi_backend_contracts.feature` | `multi_backend_contracts.feature` | `test_multi_backend_contracts.py` (split from multi-feature) |
| `56_pruning_content_loss_guardrail.feature` | `pruning_content_loss_guardrail.feature` | `test_pruning_content_loss_guardrail.py` (split from `test_pruning_service.py`) |
| `58_local_notebook_source_extractor.feature` | `local_notebook_source_extractor.feature` | `test_local_notebook_source_extractor.py` (split from `test_50_notebook_compaction.py`) |
| `59_non_notebooklm_contract_mocks.feature` | `non_notebooklm_contract_mocks.feature` | `test_non_notebooklm_contract_mocks.py` (split from `test_54_multi_backend_contracts.py`) |
| `60_external_interface_insulation.feature` | `external_interface_insulation.feature` | `test_external_interface_insulation.py` (split from `test_11_playwright_gateway.py`) |
| `61_parallel_extraction_engine.feature` | `parallel_extraction_engine.feature` | `test_parallel_extraction_engine.py` |
| `62_payload_cache_index.feature` | `payload_cache_index.feature` | `test_payload_cache_index.py` |
| `63_streaming_compaction_pipeline.feature` | `streaming_compaction_pipeline.feature` | `test_streaming_compaction_pipeline.py` |
| `77_gui_processing_targets.feature` | `gui_processing_targets.feature` | `test_gui_processing_targets.py` |
| `layer11_3_consolidation_modes.feature` | `consolidation_modes.feature` | `test_consolidation_modes.py` |
| `pruning_service.feature` | `pruning_service.feature` | `test_pruning_service.py` (split from multi-feature) |
| `semantic_clustering.feature` | `semantic_clustering.feature` | `test_semantic_clustering.py` |
| `target_engine.feature` | `target_engine.feature` | `test_target_engine.py` |
| `target_provider_domain.feature` | `target_provider_domain.feature` | `test_target_provider_domain.py` |

### 5.5 `audio_studio/` (6 Features)
| Legacy `.feature` | New `.feature` (`tests/features/audio_studio/`) | New Step Def (`tests/step_defs/audio_studio/`) |
|---|---|---|
| `29_media_transcripts.feature` | `media_transcripts.feature` | `test_media_transcripts.py` |
| `46_audio_stt_fallback.feature` | `audio_stt_fallback.feature` | `test_audio_stt_fallback.py` |
| `86_media_stt_google_passthrough.feature` | `media_stt_google_passthrough.feature` | `test_media_stt_google_passthrough.py` |
| `layer14_1_audio_studio.feature` | `audio_studio.feature` | `test_audio_studio.py` |
| `layer14_2_audio_downloader.feature` | `audio_downloader.feature` | `test_audio_downloader.py` |
| `layer14_3_citation_lineage.feature` | `citation_lineage.feature` | `test_citation_lineage.py` |

### 5.6 `monitoring_diagnostics/` (16 Features)
| Legacy `.feature` | New `.feature` (`tests/features/monitoring_diagnostics/`) | New Step Def (`tests/step_defs/monitoring_diagnostics/`) |
|---|---|---|
| `19_gui_dashboard.feature` | `gui_dashboard.feature` | `test_gui_dashboard.py` |
| `23_diagnostics.feature` | `diagnostics.feature` | `test_diagnostics.py` |
| `24_tray_scheduler.feature` | `tray_scheduler.feature` | `test_tray_scheduler.py` |
| `25_cloud_sync.feature` | `cloud_sync.feature` | `test_cloud_sync.py` |
| `27_source_inspector_dashboard.feature` | `source_inspector_dashboard.feature` | `test_source_inspector_dashboard.py` |
| `34_web_dashboard.feature` | `web_dashboard.feature` | `test_web_dashboard.py` |
| `37_web_sockets_event_stream.feature` | `web_sockets_event_stream.feature` | `test_web_sockets_event_stream.py` |
| `38_e2e_benchmarks.feature` | `system_benchmarks_audit.feature` | `test_system_benchmarks_audit.py` |
| `40_hardened_event_hub.feature` | `hardened_event_hub.feature` | `test_hardened_event_hub.py` |
| `43_system_metrics.feature` | `system_metrics.feature` | `test_system_metrics.py` |
| `52_gui_live_monitor.feature` | `gui_live_monitor.feature` | `test_gui_live_monitor.py` |
| `55_preflight_session_health.feature` | `preflight_session_health.feature` | `test_preflight_session_health.py` |
| `73_dual_mode_runtime_progress.feature` | `dual_mode_runtime_progress.feature` | `test_dual_mode_runtime_progress.py` |
| `78_gui_studio_monitor_diagnostics.feature` | `gui_studio_monitor_diagnostics.feature` | `test_gui_studio_monitor_diagnostics.py` |
| `layer11_6_bug_reporter.feature` | `bug_reporter.feature` | `test_bug_reporter.py` |
| `webhook_relay.feature` | `webhook_relay.feature` | `test_webhook_relay.py` |

### 5.7 `security_resilience/` (8 Features)
| Legacy `.feature` | New `.feature` (`tests/features/security_resilience/`) | New Step Def (`tests/step_defs/security_resilience/`) |
|---|---|---|
| `08_resilience.feature` | `resilience.feature` | `test_resilience.py` |
| `09_checkpoint.feature` | `checkpoint.feature` | `test_checkpoint.py` |
| `42_subprocess_guard.feature` | `subprocess_guard.feature` | `test_subprocess_guard.py` |
| `64_cve_audit_auto_upgrade.feature` | `cve_audit_auto_upgrade.feature` | `test_cve_audit_auto_upgrade.py` |
| `65_ast_security_analysis.feature` | `ast_security_analysis.feature` | `test_ast_security_analysis.py` |
| `66_ci_security_vulnerability_gate.feature` | `ci_security_vulnerability_gate.feature` | `test_ci_security_vulnerability_gate.py` |
| `encrypted_vault.feature` | `encrypted_vault.feature` | `test_encrypted_vault.py` |
| `session_recovery.feature` | `session_recovery.feature` | `test_session_recovery.py` |

### 5.8 `e2e/` (10 Features — 6 bound in `tests/e2e/`, 4 in `tests/step_defs/e2e/`)
| Legacy `.feature` | New `.feature` (`tests/features/e2e/`) | Bound Test Runner(s) |
|---|---|---|
| `31_e2e_system_flow.feature` | `e2e_system_flow.feature` | `tests/e2e/test_system_flow.py` |
| `32_e2e_benchmarks.feature` | `e2e_benchmarks.feature` | `tests/e2e/test_e2e_benchmarks.py` |
| `51_hybrid_smoke_suite.feature` | `hybrid_smoke_suite.feature` | `tests/e2e/smoke/test_notebooklm_live_probe.py`, `tests/e2e/smoke/test_cli_offline_smoke.py` |
| `53_synthetic_batch_scale.feature` | `synthetic_batch_scale.feature` | `tests/e2e/test_batch_scale.py` |
| `79_gui_control_tree_e2e_matrix.feature` | `gui_control_tree_e2e_matrix.feature` | `tests/step_defs/e2e/test_gui_control_tree_e2e_matrix.py` |
| `80_gui_playwright_browser_e2e.feature` | `gui_playwright_browser_e2e.feature` | `tests/e2e/gui/test_gui_playwright_browser_e2e.py` |
| `80a_gui_e2e_harness_preflight.feature` | `gui_e2e_harness_preflight.feature` | `tests/step_defs/e2e/test_gui_e2e_harness_preflight.py` |
| `81_gui_production_parity_ux.feature` | `gui_production_parity_ux.feature` | `tests/step_defs/e2e/test_gui_production_parity_ux.py` |
| `82b_smoke_fixtures_and_package_probes.feature` | `smoke_fixtures_and_package_probes.feature` | `tests/e2e/smoke/test_fixtures.py`, `tests/e2e/smoke/test_published_packages_probe.py` |
| `live_acceptance.feature` | `live_acceptance.feature` | `tests/step_defs/e2e/test_live_acceptance.py` |

*(Plus `tests/e2e/gui/test_82_gui_full_matrix_e2e.py` renamed to `tests/e2e/gui/test_gui_full_matrix_e2e.py`, which serves as the approved E2E browser-matrix runner for scenarios 2–4 of `tests/features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature`.)*

### 5.9 `packaging_ci/` (8 Existing + 4 Capability 29 Features = 12 Features)
| Legacy / Planned `.feature` | New `.feature` (`tests/features/packaging_ci/`) | New Step Def (`tests/step_defs/packaging_ci/`) |
|---|---|---|
| `26_ci_pyinstaller.feature` | `ci_pyinstaller.feature` | `test_ci_pyinstaller.py` |
| `82_bdd_compliance_cross_platform_gui_e2e.feature` | `bdd_compliance_cross_platform_gui_e2e.feature` | `test_bdd_compliance_cross_platform_gui_e2e.py` |
| `82a_packaging_ci_version_bdd.feature` | `packaging_ci_version_bdd.feature` | `test_packaging_ci_version_bdd.py` |
| `83_validate_all_security_live_gates.feature` | `validate_all_security_live_gates.feature` | `test_validate_all_security_live_gates.py` |
| `84_transitive_sbom_generator.feature` | `transitive_sbom_generator.feature` | `test_transitive_sbom_generator.py` |
| `85_affinity_docs_semver_mermaid.feature` | `affinity_docs_semver_mermaid.feature` | `test_affinity_docs_semver_mermaid.py` |
| `layer11_4_desktop_installer.feature` | `desktop_installer.feature` | `test_desktop_installer.py` |
| `layer11_7_package_matrix_sbom.feature` | `package_matrix_sbom.feature` | `test_package_matrix_sbom.py` |
| *(New Cap 29.1)* | `docs_navigation_and_toc_gate.feature` | `test_docs_navigation_and_toc_gate.py` *(Stage D)* |
| *(New Cap 29.2)* | `gherkin_domain_organization_guard.feature` | `test_gherkin_domain_organization_guard.py` *(Stage D)* |
| *(New Cap 29.3)* | `requirements_gherkin_traceability.feature` | `test_requirements_gherkin_traceability.py` *(Stage D)* |
| *(New Cap 29.4)* | `docs_pr_review_gate_workflow.feature` | `test_docs_pr_review_gate_workflow.py` *(Stage D)* |

*(Migration total check: `9 + 10 + 19 + 24 + 6 + 16 + 8 + 10 + 8 = 110` existing `.feature` files, plus `4` new Capability 29 `.feature` files under `packaging_ci/`. Planned Capability 27 files in ADR 0009 align to `sources_discovery/source_watchlist_change_detection.feature`, `processing_targets/content_diff_delta_packaging.feature`, and `processing_targets/notebooklm_change_summarization.feature`.)*

---

## 6. Canonical Third-Party Product Homepage Registry

`scripts/verify_docs_integrity.py` maintains an offline dictionary mapping registered third-party product names to their canonical official homepage URLs, verifying that the first prose mention in any active document uses a Markdown link to that URL. To avoid breaking heading slugs or code snippets, `audit_third_party_links` evaluates only paragraph and list-item prose outside fenced code blocks (` ``` `), inline backticks, Markdown headings (`#`–`######`), table header rows, and existing `[label](url)` Markdown links, matching whole product names on word boundaries:

- **[Google NotebookLM](https://notebooklm.google.com):** `https://notebooklm.google.com`
- **[AnythingLLM](https://anythingllm.com):** `https://anythingllm.com`
- **[Obsidian](https://obsidian.md):** `https://obsidian.md`
- **[Logseq](https://logseq.com):** `https://logseq.com`
- **[Flet](https://flet.dev):** `https://flet.dev`
- **[Playwright](https://playwright.dev):** `https://playwright.dev`
- **[FastAPI](https://fastapi.tiangolo.com):** `https://fastapi.tiangolo.com`
- **[PyInstaller](https://pyinstaller.org):** `https://pyinstaller.org`
- **[uv](https://docs.astral.sh/uv/):** `https://docs.astral.sh/uv/`
- **[Ruff](https://docs.astral.sh/ruff/):** `https://docs.astral.sh/ruff/`
- **[ty](https://docs.astral.sh/ty/):** `https://docs.astral.sh/ty/`
- **[pytest](https://docs.pytest.org):** `https://docs.pytest.org`
- **[pytest-bdd](https://pytest-bdd.readthedocs.io):** `https://pytest-bdd.readthedocs.io`
- **[Mermaid](https://mermaid.js.org):** `https://mermaid.js.org`
- **[Tesseract](https://github.com/tesseract-ocr/tesseract):** `https://github.com/tesseract-ocr/tesseract`
- **[Pillow](https://python-pillow.org):** `https://python-pillow.org`
- **[Whisper](https://github.com/SYSTRAN/faster-whisper) / [faster-whisper](https://github.com/SYSTRAN/faster-whisper):** `https://github.com/SYSTRAN/faster-whisper`
- **[BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/):** `https://www.crummy.com/software/BeautifulSoup/`
- **[Google Drive](https://drive.google.com):** `https://drive.google.com`
- **[Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage):** `https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage`
- **[Dropbox](https://www.dropbox.com):** `https://www.dropbox.com`
- **[CycloneDX](https://cyclonedx.org) / [SPDX](https://spdx.dev):** `https://spdx.dev`
- **[GitHub Actions](https://github.com/features/actions):** `https://github.com/features/actions`
- **[Docker](https://www.docker.com):** `https://www.docker.com`

---

## 7. User Story Decomposition

1. **Story 1 (`verify_docs_integrity.py` Core Engine — Features 29.1, 29.2, 29.3):** Implement `scripts/verify_docs_integrity.py` with `audit_folder_readmes`, `audit_tables_of_contents`, `audit_third_party_links`, `audit_gherkin_organization`, `audit_traceability_atlas`, and pure-Python `audit_mermaid_syntax`, plus BDD tests for Features 29.1–29.3.
2. **Story 2 (9-Domain Gherkin & Step-Definition Reorganization — Feature 29.2):** Relocate all `110` `.feature` files and `100` step files (splitting the 4 multi-feature step files to produce `104` domain step files, normalizing `tests/e2e/gui/` names, updating `Path(__file__).parents[...]` depths on `test_80a`/`test_82`/`test_84`/`test_86`, updating `scripts/sync_version.py`, `scripts/validate_all.sh`, and `test_validate_all_security_live_gates.py`), verifying `uv run pytest`, `ty check`, and `ruff check`.
3. **Story 3 (Folder `README.md` Hierarchy, Mermaid Diagrams, Archive Cleanup & Traceability Atlas — Features 29.1, 29.3):** Archive completed Capability 0–26 specs/plans from `docs/superpowers/` and `docs/specs/` into `docs/archive/specs/` and `docs/archive/plans/`, generate parent-linked `README.md` indexes across all `38` non-archive functional folders + `docs/archive/README.md`, build the Capability 0–29 -> Feature -> Gherkin traceability atlas in [docs/architecture/8_Scenarios_View.md](../../architecture/8_Scenarios_View.md) and `tests/features/README.md` (+ domain `README.md`s), and add TOCs + 3rd-party homepage links across all active Markdown docs.
4. **Story 4 (Pre-Implementation Docs-Only PR Review Gate & CI Integration — Feature 29.4):** Update repo [AGENTS.md](../../../AGENTS.md), wire `verify_docs_integrity.py` into [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), add Feature 29.4 BDD tests, and apply the matching Stage C/D updates to `~/.config/opencode/AGENTS.md` + `SKILL.md` upon completion/merge.
