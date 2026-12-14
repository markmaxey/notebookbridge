# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities `0`–`29` (`v1.0.0`–`v3.5.0`, including Capability 27) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

---

## Active Capabilities Queue

All registered Capabilities (`0`–`29`) are completed and archived. Net-new Capabilities or Features (including periodic Tech Debt Capabilities promoted from [docs/backlog/tech-debt-register.md](../backlog/tech-debt-register.md)) enter through Stage A (`grill-with-docs` -> WSJF ADR registration -> Stage C Docs-Only PR Review Gate).

## Status
Accepted (Updated through Capability 27 `v3.5.0`; aligned with Domain Taxonomy, ADR 14, ADR 15, and Requirements Hierarchy).
