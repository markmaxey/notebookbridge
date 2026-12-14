# ADR 8: Pre-Flight Health Check, PII Validation, Sync History, and Config Portability

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
Non-technical users need confidence that their environment, credentials, and configuration are properly set up before running an ingestion job. They also require visibility into past execution history and a safe method to import/export pipeline setups between machines without leaking PII.

## Decision Drivers
- **User Confidence & Error Prevention**: Fail fast with clear diagnostic feedback before launching long background syncs.
- **PII Format & Credential Validation**: Ensure email addresses, IMAP settings, and profile details are well-formed before attempting automated registration or login.
- **Observability**: Provide visual metrics and execution history over time.
- **Portability**: Allow users to share or transfer pipeline setups cleanly across devices.

## Decision Outcome
Chosen Options:
1. **Pre-Flight Health & PII Validator (`PreFlightValidator`)**:
   - Performs automated pre-checks for internet access, disk space, [Playwright](https://playwright.dev) browser status, [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR initialization, and IMAP server ping.
   - Validates user PII configuration formats (valid email regex for `user@example.com` / `user2@example.com`, required name fields, IMAP credentials) before pipeline start.
2. **Sync History & Activity Dashboard (`SyncHistoryRepository`)**:
   - Persists execution metrics (`history.json`) and displays run history, document counts, word totals, and scheduled run times in the GUI.
3. **PII-Scrubbed Config Exporter & Importer**:
   - Provides 1-click export/import of pipeline setups (`.json`), stripping all personal info (`Name`, `Email`, passwords) on export to ensure safe sharing.

## Status
Accepted.

## Consequences
- **Positive**:
  - Prevents runtime failures due to misconfigured emails, missing dependencies, or full disks.
  - Gives users full visibility into historical sync performance.
  - Safe, friction-free setup sharing across computers.
- **Negative / Risks**:
  - Minor addition to GUI codebase (isolated cleanly in dedicated dashboard tabs).
