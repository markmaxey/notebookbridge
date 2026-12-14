# ADR 13: NotebookBridge Rebranding, Multi-Target Provider, Package Matrix, and Zero-PII Acceptance Testing

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement

As the ingestion pipeline matures, user feedback highlighted several growth and accessibility requirements:
1. Supporting auto-creation of missing notebooks in [Google NotebookLM](https://notebooklm.google.com) and extending backend support to alternative target platforms (e.g. [AnythingLLM](https://anythingllm.com), local RAG vector stores).
2. Allowing granular consolidation modes (`consolidate_only`, `fill_capacity`) without forcing redundant remote scrapes.
3. Enabling email attachment parsing, Gmail label filtering, and cloud storage folder ingestion ([Google Drive](https://drive.google.com), OneDrive, [Dropbox](https://www.dropbox.com)).
4. Expanding distribution to non-technical users via OS desktop installers (`.msi`, `.dmg`), Start Menu/Desktop launchers, [Docker](https://www.docker.com) (`ghcr.io`), native `.deb`/`.rpm` Linux packages, `npm` installer wrappers, and publishing an [SPDX](https://spdx.dev) JSON SBOM.
5. Providing unmocked live acceptance tests while strictly enforcing a **Zero-PII / Zero-Secrets in Git** guarantee, supported by automated configuration generators.
6. Rebranding the project from `notebooklm-ingest` to **NotebookBridge** with community preset libraries to drive viral adoption and simplified 1-click GitHub bug reporting.

## Decision Drivers

- **Zero-PII & Zero-Secrets Security Standard**: Absolute prohibition of committing credentials, API keys, or user PII into git repositories under any circumstances.
- **Accessibility for Non-Technical Users**: Command-line tools alienate non-technical researchers; desktop installers and visual wizards eliminate friction.
- **Pluggable Architecture**: decoupled `TargetProvider` interface preventing vendor lock-in to Google NotebookLM.
- **Supply Chain Security**: Standardized SBOM artifacts and automated package matrix builds for enterprise trust.

## Status

Accepted.

## Consequences

- **Positive**:
  - Rebranded bounded context and public identity to **NotebookBridge**.
  - Non-technical users can launch from Desktop/Start Menu icons and follow visual bookmark/credential wizards.
  - Developers can run unmocked live E2E tests using isolated `.env` configurations created by [scripts/setup_test_config.py](../../scripts/setup_test_config.py) without risk of leaking credentials.
  - Enterprise distribution supported via Docker, RPM, DEB, NPM, and SBOM.
  - Multi-target AI knowledge tool integration enabled through `TargetProvider` protocol.

- **Negative**:
  - Broadened CI/CD release pipeline matrix requiring maintenance of [PyInstaller](https://pyinstaller.org), Docker, Linux packaging, and SBOM generators.
