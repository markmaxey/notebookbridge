# Gherkin Features: `core_domain`

Core domain models, state aggregates, consolidation, validation, crawl policy, CLI dispatcher, and atomic state store.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["core_domain"]
    Dom --> F0["atomic_state_store.feature"]
    Dom --> F1["cli_dispatcher.feature"]
    Dom --> F2["consolidation.feature"]
    Dom --> F3["domain_models.feature"]
    Dom --> F4["domain_state.feature"]
    Dom --> F5["json_state.feature"]
    Dom --> F6["policy.feature"]
    Dom --> F7["validation.feature"]
    Dom --> F8["zero_pii_config.feature"]
    Dom --> F9["logical_idempotency_and_versioning.feature"]
    Dom --> F10["tech_debt_extractor_wizard_tray_fixes.feature"]
    Dom --> F11["cli_use_case_parity.feature"]
    Dom --> F12["target_agnostic_ledger.feature"]
    Dom --> F13["cap40_flet_api_and_service_boundaries.feature"]
    Dom --> F14["cap41_journey_coverage_gate.feature"]
    Dom --> F15["cap42_domain_state_coverage.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [atomic_state_store.feature](atomic_state_store.feature) | Atomic File Persistence State Store | 6 | Capability 8 (8.1), Capability 8 (8.1) | [test_atomic_state_store.py](../../step_defs/core_domain/test_atomic_state_store.py) |
| [cli_dispatcher.feature](cli_dispatcher.feature) | NotebookLM CLI Dispatcher | 8 | Capability 0 (0.2) | [test_cli_dispatcher.py](../../step_defs/core_domain/test_cli_dispatcher.py) |
| [consolidation.feature](consolidation.feature) | Consolidation Domain Service | 7 | Capability 0 (0.1), Capability 0 (0.1) | [test_consolidation.py](../../step_defs/core_domain/test_consolidation.py) |
| [domain_models.feature](domain_models.feature) | Core Domain Models & Value Objects | 5 | Capability 0 (0.2), Capability 0 (0.2) | [test_domain_models.py](../../step_defs/core_domain/test_domain_models.py) |
| [domain_state.feature](domain_state.feature) | Ingestion State Tracking Aggregate | 2 | Capability 0 (0.1) | [test_domain_state.py](../../step_defs/core_domain/test_domain_state.py) |
| [json_state.feature](json_state.feature) | Atomic State Store JSON Repository | 5 | Capability 0 (0.1), Capability 0 (0.1) | [test_json_state.py](../../step_defs/core_domain/test_json_state.py) |
| [policy.feature](policy.feature) | Ethical Crawling & Rate Throttling Policy | 6 | Capability 0 (0.3), Capability 0 (0.3) | [test_policy.py](../../step_defs/core_domain/test_policy.py) |
| [validation.feature](validation.feature) | Pre-Flight Health & PII Validator | 6 | Capability 0 (0.2), Capability 0 (0.2) | [test_validation.py](../../step_defs/core_domain/test_validation.py) |
| [zero_pii_config.feature](zero_pii_config.feature) | Zero-PII Test Config Automator | 1 | Capability 11 (11.2), Capability 11 (11.2) | [test_zero_pii_config.py](../../step_defs/core_domain/test_zero_pii_config.py) |
| [logical_idempotency_and_versioning.feature](logical_idempotency_and_versioning.feature) | 30.1 Logical Idempotency, Versioned Replacement and State URL Persistence | 5 | Capability 30 (30.1) — Completed | [test_logical_idempotency_and_versioning.py](../../step_defs/core_domain/test_logical_idempotency_and_versioning.py) |
| [tech_debt_extractor_wizard_tray_fixes.feature](tech_debt_extractor_wizard_tray_fixes.feature) | 30.4 Extractor, Zero-PII Wizard and TrayScheduler Hardening | 4 | Capability 30 (30.4) — Completed | [test_tech_debt_extractor_wizard_tray_fixes.py](../../step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py) |
| [cli_use_case_parity.feature](cli_use_case_parity.feature) | 32.4 CLI Use-Case Parity across Setup, Recommend, Merge, Backup, and Chained Consolidate | 2 | Capability 32 (32.4) — Implemented | `Implemented` |
| [target_agnostic_ledger.feature](target_agnostic_ledger.feature) | 36.1 Target-Agnostic Source Library and Generalized Sync Ledger | 3 | Capability 36 (36.1) — Implemented | [test_target_agnostic_ledger.py](../../step_defs/core_domain/test_target_agnostic_ledger.py) |
| [cap40_flet_api_and_service_boundaries.feature](cap40_flet_api_and_service_boundaries.feature) | [Flet](https://flet.dev) 1.1.4 API Compliance, Headless Services, and Static AST Gate Zero | 4 | Capability 40 (40.4) — Planned | *Planned (Stage D)* |
| [cap41_journey_coverage_gate.feature](cap41_journey_coverage_gate.feature) | Canonical Journey Catalog, Glossary Alignment, and Coverage Gate | 3 | Capability 41 (41.1) — Planned | *Planned (Stage D)* |
| [cap42_domain_state_coverage.feature](cap42_domain_state_coverage.feature) | Domain State Coverage and Validation Probe Hygiene | 4 | Capability 42 (42.1) — Planned | *Planned (Stage D)* |
