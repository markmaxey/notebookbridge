# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`44` are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

No active `Planned` capabilities remain in the queue. Capabilities `43` and `44` have been marked **Implemented** and archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

## Status
Capabilities `0`–`44` **Completed / Implemented** (`0`–`42`: `v1.0.0`–`v3.12.1`; `43`–`44`: implemented on `feat/cap43-44`; all archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)).

<!-- Retained superseded Feature 41.3 stub tracked here because scripts/verify_docs_integrity.py only parses Planned rows from this file. -->
| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| - | **41.3** Tier 1 `@journey:*` & Regression Backfill (Archived) | Superseded umbrella stub retained for traceability; actual journeys live in `41.3a`–`41.3e` ([completed-capabilities.md](../archive/wsjf/completed-capabilities.md)) | [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Planned (superseded by `41.3a`–`41.3e`) |
