# ADR 1: NotebookLM Ingestion Software Factory Architecture

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Considered Options](#considered-options)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement

NotebookLM does not provide an official REST API for programmatically managing notebooks and uploading sources. Additionally, content extracted from various sources (Bible sources/transcripts, ~100 bookmark websites, iPhone text dumps, AOL sent emails) must be ingested cleanly without exceeding NotebookLM's source limits while avoiding duplicate sources or redundant uploads. Some external web content is gated behind registration forms requiring user contact info and email verification.

## Decision Drivers

- **Idempotency**: Avoid re-uploading unchanged documents to minimize bandwidth and UI manipulation overhead.
- **Source Count Optimization**: Consolidate smaller documents into composite Markdown sources to maximize information per notebook without exceeding per-source size caps.
- **Zero/Minimal Human-in-the-Loop**: Automate login, gated registrations, and IMAP email verification.
- **Diagnostics & Safety**: Provide non-destructive `--dry-run` and component diagnostic subcommands (`test auth`, `test gated`, `test imap`, `test consolidate`) saving screenshots to `.scratch/dry_run_screenshots/`.
- **Maintainability & Clean Architecture**: Apply Domain-Driven Design (DDD) to decouple extractors, consolidation logic, state tracking, and UI automation adapters.

## Considered Options

1. Direct reverse-engineered HTTP API endpoints vs [Playwright](https://playwright.dev) Browser Automation.
2. SQLite database vs JSON File State Store.
3. Monolithic script vs DDD Layered Architecture (Entities, Value Objects, Domain Services, Infrastructure Adapters).

## Decision Outcome

Chosen Options:

1. **Playwright Browser Automation with Persistent Profile Context**: Reuses Google session credentials, supports headed mode for initial auth/CAPTCHAs, and automates UI interactions reliably.
2. **JSON File State Store (`state.json`)**: Simple, human-readable, zero-dependency persistence tracking hashes, source relationships, and NotebookLM IDs.
3. **Domain-Driven Design (DDD)**:
   - **Entities & Aggregates**: `Notebook`, `SourceDocument`, `ConsolidatedSource`, `IngestionState`.
   - **Value Objects**: `ContentHash`, `GatedRegistrationProfile`.
   - **Domain Services**: `ExtractorService`, `ConsolidationService`, `DeltaSyncService`.
   - **Infrastructure Adapters**: `PlaywrightNotebookLMGateway`, `AolImapVerificationAdapter`, `JsonStateRepository`.

## Status

Accepted.

## Consequences

- **Positive**:
  - Fully decoupled architecture; extractors can be tested independently of browser automation.
  - Transparent state tracking in readable JSON.
  - Clean DDD boundaries make TDD and future skill integration straightforward.
- **Negative / Risks**:
  - UI automation via Playwright can break if Google changes NotebookLM's DOM layout (mitigated by isolating Playwright selectors inside a single Gateway Adapter).
