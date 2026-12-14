# ADR 3: Fault-Tolerance, Dynamic JS Scraping, and Configuration Simplicity

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
The NotebookLM ingestion software factory must be usable by any non-technical user while remaining robust against real-world failures (network drops, site timeouts, dynamic JS rendering, broken files). Users need to input local directory paths, HTML bookmark exports, seed URLs, and personal contact info effortlessly. Execution must be resilient, fault-tolerant, and idempotent with a minimal state footprint.

## Decision Drivers
- **Ease of Configuration**: Non-technical users should be able to run and configure the tool without writing code or editing raw JSON files.
- **Dynamic Web Support**: Modern web pages rely heavily on client-side JavaScript rendering (SPAs).
- **Fault Tolerance & Resiliency**: Crashes or network failures must not lose progress or corrupt state.
- **Minimal State Overhead**: Retain only essential metadata for delta sync idempotency.

## Decision Outcome
Chosen Options:
1. **Interactive Configuration Wizard & External `config.json`**:
   - GUI First-Run Wizard allows users to configure inputs (directories, bookmark HTML files, seed URLs, personal profile).
   - Initial defaults pre-populated with baseline profile template (`user@example.com`).
2. **[Playwright](https://playwright.dev) Dynamic JS/CSS Scraper**:
   - Headless Playwright browser loads pages, executes JavaScript, waits for DOM rendering/network idle, and extracts fully rendered content.
3. **Atomic Checkpointing & Resiliency Pipeline**:
   - State written atomically to `state.json` after every document block.
   - Per-request exponential backoff (`tenacity`).
   - Unhandled file/URL errors quarantined in `errors.log` without breaking pipeline execution.
   - Interrupted runs resume seamlessly from the last saved checkpoint.
4. **Minimal Metadata State Schema**:
   - State schema restricted strictly to `source_uri`, `content_hash`, `notebooklm_source_id`, and `last_synced_at`.

## Status
Accepted.

## Consequences
- **Positive**:
  - Non-technical users get a simple GUI configuration setup.
  - 100% accurate text extraction from dynamic React/Vue web applications.
  - Zero work lost on network drops or application crashes.
  - Minimal state file footprint over long-term usage.
- **Negative / Risks**:
  - Headless Playwright browser scraping uses more CPU/memory than plain HTTP requests (mitigated by concurrency limits).
