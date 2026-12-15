# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities `0`–`31` (`v1.0.0`–`v3.7.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md).

## Active Capabilities Queue

*No active Capabilities queued. Use `grill-with-docs` to define and prioritize net-new Capabilities (32+).*

## Status
Capabilities `0`–`31` **Done** (`v1.0.0`–`v3.7.0`); active queue cleared pending next intake.
