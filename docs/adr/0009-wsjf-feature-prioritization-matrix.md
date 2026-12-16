# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities `0`–`32` (`v1.0.0`–`v3.8.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [Use-Case Traceability](../USE_CASE_TRACEABILITY.md) and [ADR 16](0016-use-case-driven-desktop-gui-and-cli-parity.md).

## Active Capabilities Queue

*(No active Capabilities queued; all defined Capabilities `0`–`32` are complete and archived under [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). Add net-new Capabilities here via Stage A `grill-with-docs`.)*

## Status
Capabilities `0`–`32` **Done** (`v1.0.0`–`v3.8.0`). Capability `32` (`32.1`–`32.6`) delivered standalone `flet-desktop` launch, 3-use-case GUI shell + `Settings & Tools`, per-notebook isolation, minimal `config.json` + JIT setup, CLI parity, diagrammed docs, and Tier 1 E2E suites (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`).
