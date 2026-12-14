# NotebookBridge Test Suite (`tests/`)

100% Behavior-Driven Development (BDD) test suite powered by [pytest](https://docs.pytest.org) and [pytest-bdd](https://pytest-bdd.readthedocs.io), organized across `9` canonical domains ([ADR 0015](../docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)).

```mermaid
flowchart TB
    Tests["tests/README.md"] --> Features["features/README.md (114 Gherkin .feature Specs)"]
    Tests --> Steps["step_defs/README.md (104 Domain Step Modules)"]
    Tests --> E2E["e2e/README.md (System, GUI & Smoke Runners)"]
    Tests --> Fixtures["fixtures/README.md (Sample Documents)"]
    Features --> Steps
    Features --> E2E
```

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [e2e/README.md](e2e/README.md) | End-to-end system flows, scale benchmarks, [Playwright](https://playwright.dev) browser GUI E2E, and hybrid smoke probes |
| [features/README.md](features/README.md) | Master Capability→Feature→Gherkin traceability atlas and `9` domain `.feature` folders |
| [fixtures/README.md](fixtures/README.md) | Shared offline test fixture documents |
| [step_defs/README.md](step_defs/README.md) | `9` domain folders holding 1:1 `test_<topic>.py` `pytest-bdd` step definitions |

## Root Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Test package marker |
| [conftest.py](conftest.py) | Shared root fixtures including [Flet](https://flet.dev) thread-local `_context_page` reset |
