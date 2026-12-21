# Gherkin Features: `packaging_ci`

[PyInstaller](https://pyinstaller.org) packaging, desktop installers, SBOM generation, SemVer sync, 100% BDD compliance, doc governance, and PR review gates.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["packaging_ci"]
    Dom --> F0["affinity_docs_semver_mermaid.feature"]
    Dom --> F1["bdd_compliance_cross_platform_gui_e2e.feature"]
    Dom --> F2["ci_pyinstaller.feature"]
    Dom --> F3["desktop_installer.feature"]
    Dom --> F4["docs_navigation_and_toc_gate.feature"]
    Dom --> F5["docs_pr_review_gate_workflow.feature"]
    Dom --> F6["gherkin_domain_organization_guard.feature"]
    Dom --> F7["macos_nightly_ci_workflow.feature"]
    Dom --> F8["macos_nightly_smoke_path.feature"]
    Dom --> F9["package_matrix_sbom.feature"]
    Dom --> F10["packaging_ci_version_bdd.feature"]
    Dom --> F11["requirements_gherkin_traceability.feature"]
    Dom --> F12["transitive_sbom_generator.feature"]
    Dom --> F13["validate_all_security_live_gates.feature"]
    Dom --> F14["quickstart_docs_and_lloc_telemetry.feature"]
    Dom --> F15["standalone_flet_desktop_launch.feature"]
    Dom --> F16["use_case_docs_and_diagrams.feature"]
    Dom --> F17["git_optimal_test_corpus.feature"]
    Dom --> F18["docs_guides_and_real_e2e.feature"]
    Dom --> F19["fast_installer_and_system_browser_auth.feature"]
    Dom --> F20["cap41_ci_evidence_and_snapshot_gate.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [affinity_docs_semver_mermaid.feature](affinity_docs_semver_mermaid.feature) | 26.5 Affinity Documentation, CLI/GUI Examples, SemVer 2.0.0 & [Mermaid](https://mermaid.js.org) Atlas | 5 | Capability 26 (26.5), Capability 26 (26.5) | [test_affinity_docs_semver_mermaid.py](../../step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) |
| [bdd_compliance_cross_platform_gui_e2e.feature](bdd_compliance_cross_platform_gui_e2e.feature) | 26.2 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification | 5 | Capability 26 (26.2), Capability 26 (26.2) | [test_bdd_compliance_cross_platform_gui_e2e.py](../../step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py), [test_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_gui_full_matrix_e2e.py) |
| [ci_pyinstaller.feature](ci_pyinstaller.feature) | PyInstaller Packaging and [GitHub Actions](https://github.com/features/actions) Release Workflow | 5 | Capability 3 (3.3), Capability 3 (3.3) | [test_ci_pyinstaller.py](../../step_defs/packaging_ci/test_ci_pyinstaller.py) |
| [desktop_installer.feature](desktop_installer.feature) | Layer 11.4 OS Desktop Installer & Shortcut Generator | 3 | Capability 11 (11.4), Capability 11 (11.4) | [test_desktop_installer.py](../../step_defs/packaging_ci/test_desktop_installer.py) |
| [docs_navigation_and_toc_gate.feature](docs_navigation_and_toc_gate.feature) | 29.1 Folder README Hierarchy, Table of Contents & Third-Party Product Hyperlinks | 4 | Capability 29 (29.1), Capability 29 (29.1) | [test_docs_navigation_and_toc_gate.py](../../step_defs/packaging_ci/test_docs_navigation_and_toc_gate.py) |
| [docs_pr_review_gate_workflow.feature](docs_pr_review_gate_workflow.feature) | 29.4 Pre-Implementation Docs-Only GitHub PR Review Gate | 3 | Capability 29 (29.4), Capability 29 (29.4) | [test_docs_pr_review_gate_workflow.py](../../step_defs/packaging_ci/test_docs_pr_review_gate_workflow.py) |
| [gherkin_domain_organization_guard.feature](gherkin_domain_organization_guard.feature) | 29.2 Gherkin Domain Organization & Structural Drift Guardrails | 4 | Capability 29 (29.2), Capability 29 (29.2) | [test_gherkin_domain_organization_guard.py](../../step_defs/packaging_ci/test_gherkin_domain_organization_guard.py) |
| [macos_nightly_ci_workflow.feature](macos_nightly_ci_workflow.feature) | 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture | 3 | Capability 28 (28.1) | [test_macos_nightly_ci_workflow.py](../../step_defs/packaging_ci/test_macos_nightly_ci_workflow.py) |
| [macos_nightly_smoke_path.feature](macos_nightly_smoke_path.feature) | macOS Nightly PyInstaller Smoke Probe Path | 1 | Capability 28 (28.1) | [test_macos_nightly_smoke_path.py](../../step_defs/packaging_ci/test_macos_nightly_smoke_path.py) |
| [package_matrix_sbom.feature](package_matrix_sbom.feature) | Layer 11.7 Package Distribution Matrix and [SPDX](https://spdx.dev) SBOM Generator | 4 | Capability 11 (11.7), Capability 11 (11.7) | [test_package_matrix_sbom.py](../../step_defs/packaging_ci/test_package_matrix_sbom.py) |
| [packaging_ci_version_bdd.feature](packaging_ci_version_bdd.feature) | 26.2a Packaging, CI Workflow, Documentation, CLI Init, and Version Synchronization | 11 | Capability 26 (26.2), Capability 26 (26.2) | [test_packaging_ci_version_bdd.py](../../step_defs/packaging_ci/test_packaging_ci_version_bdd.py) |
| [requirements_gherkin_traceability.feature](requirements_gherkin_traceability.feature) | 29.3 Capability, Feature & Gherkin Traceability Verification | 3 | Capability 29 (29.3), Capability 29 (29.3) | [test_requirements_gherkin_traceability.py](../../step_defs/packaging_ci/test_requirements_gherkin_traceability.py) |
| [transitive_sbom_generator.feature](transitive_sbom_generator.feature) | 26.4 Transitive Python Dependency SPDX 2.3 SBOM Generator | 3 | Capability 26 (26.4), Capability 26 (26.4) | [test_transitive_sbom_generator.py](../../step_defs/packaging_ci/test_transitive_sbom_generator.py) |
| [validate_all_security_live_gates.feature](validate_all_security_live_gates.feature) | 26.3 Real Security Gates & Unmocked Live Probes in validate_all.sh | 3 | Capability 26 (26.3), Capability 26 (26.3) | [test_validate_all_security_live_gates.py](../../step_defs/packaging_ci/test_validate_all_security_live_gates.py) |
| [quickstart_docs_and_lloc_telemetry.feature](quickstart_docs_and_lloc_telemetry.feature) | 31.3 User-First README, GUI and CLI Quick Starts and LLOC Telemetry | 2 | Capability 31 (31.3) — Completed | [test_quickstart_docs_and_lloc_telemetry.py](../../step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py) |
| [standalone_flet_desktop_launch.feature](standalone_flet_desktop_launch.feature) | 32.1 Standalone flet-desktop Window Launch and GUI Audio Studio Removal | 5 | Capability 32 (32.1) — Implemented | [test_standalone_flet_desktop_launch.py](../../step_defs/packaging_ci/test_standalone_flet_desktop_launch.py) |
| [use_case_docs_and_diagrams.feature](use_case_docs_and_diagrams.feature) | 32.5 High-Level README and Separate Diagrammed GUI and CLI Use-Case Guides | 2 | Capability 32 (32.5) — Implemented | [test_use_case_docs_and_diagrams.py](../../step_defs/packaging_ci/test_use_case_docs_and_diagrams.py) |
| [git_optimal_test_corpus.feature](git_optimal_test_corpus.feature) | Git-Optimal Multi-Format Test Corpus | 1 | Capability 34 (34.5) — Completed | [test_git_optimal_test_corpus.py](../../step_defs/packaging_ci/test_git_optimal_test_corpus.py) |
| [docs_guides_and_real_e2e.feature](docs_guides_and_real_e2e.feature) | 38.4 Real-Input [Playwright](https://playwright.dev) E2E Gates and Documentation Refresh | 1 | Capability 38 (38.4) — Implemented | [test_docs_guides_and_real_e2e.py](../../step_defs/packaging_ci/test_docs_guides_and_real_e2e.py) |
| [fast_installer_and_system_browser_auth.feature](fast_installer_and_system_browser_auth.feature) | Fast --onedir Installers, Lazy Imports & System-Browser JIT Auth | 2 | Capability 39 (39.1) — Planned | *Planned (Stage D)* |
| [static_flet_ux_ast_gate.feature](static_flet_ux_ast_gate.feature) | Static [Flet](https://flet.dev) 1.1.4 UX AST Gate | 2 | TD-041 / Cap 38–39 Guardrails | [test_static_flet_ux_ast_gate.py](../../step_defs/packaging_ci/test_static_flet_ux_ast_gate.py) |
| [cap41_ci_evidence_and_snapshot_gate.feature](cap41_ci_evidence_and_snapshot_gate.feature) | CI Failure Evidence Bundles, Strict Visual Snapshots, and cp1252 Encoding Gate | 3 | Capability 41 (41.5) — Planned | *Planned (Stage D)* |
