# Product

<!-- impeccable:product-schema 1 -->

## Table of Contents

- [Platform](#platform)
- [Users](#users)
- [Product Purpose](#product-purpose)
- [Positioning](#positioning)
- [Operating Context](#operating-context)
- [Golden Journeys (Functional Priority Order)](#golden-journeys-functional-priority-order)
- [Capabilities and Constraints](#capabilities-and-constraints)
- [Product Principles](#product-principles)
- [Accessibility & Inclusion](#accessibility--inclusion)

## Platform

adaptive

NotebookBridge ships as a cross-platform desktop application (Windows, macOS, Linux) and browser UI (`--web`) built with [Flet](https://flet.dev) `1.1.4` Material 3, paired with a full CLI.

## Users

- **Primary (Desktop GUI priority):** Researchers and knowledge workers who want guided, zero-CLI setup, plain-English copy, and safe defaults to collect, clean, compact, and organize sources before importing them into downstream AI tools. When desktop UX trades off simplicity against power-user density, the guided researcher workflow wins.
- **Secondary (CLI & automation):** Technical power users and analysts who run headless workflows, schedulers, and batch flags via `notebookbridge <cmd>` (documented in [docs/USE_CASES_CLI.md](docs/USE_CASES_CLI.md)).

## Product Purpose

Turn scattered files, links, podcasts, emails, and bookmarks into clean, AI-ready Markdown knowledge without copy-paste chaos or paid LLM API bills. Success means a researcher can go from raw sources to a verified, lossless Source Library and synced target destinations with zero silent failures and clear recovery paths.

## Positioning

NotebookBridge complements—and never duplicates or proxies—[Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [Logseq](https://logseq.com), [AnythingLLM](https://anythingllm.com), and Local RAG. It bridges the ingestion gap *before* and *around* those tools at `$0.00` LLM token cost using local processing and OS-native integrations.

## Operating Context

- **5 Primary Destinations** inside the Material 3 shell: **Add & Sync Sources** (3-screen wizard), **Source Library**, **Compact a Notebook**, **Merge Notebooks**, and **Settings & Tools**.
- **Runtime Artifacts:** Local uncompacted Markdown sources and sync tracking via `sync_ledger.json`, local preferences in `config.json`, and diagnostic exports in `diagnostics.zip`.
- **Verification & Support:** Guided GUI flows backed by [Playwright](https://playwright.dev) E2E suites under [tests/e2e/gui/](tests/e2e/gui/) and 1-click GitHub issue diagnostics.

## Golden Journeys (Functional Priority Order)

1. **Tier 1 (Must work 100% end-to-end with persisted state before lower-tier polish):**
   - Local Folder / Files → Stage → Clean & Bundle → Lossless Verify → Sync to NotebookLM / Obsidian / Local Disk
   - Source Library → Inspect / Filter / Re-sync / Delete with ledger integrity
   - First-Run Setup & Auth (default OS browser / `preferred_browser`, connection check, 1-click diagnostics)
2. **Tier 2:** Web Crawl (+ cancel), Bookmarks import, Compact a Notebook, Merge Notebooks
3. **Tier 3:** Cloud Browser, Media Search/Extract, IMAP Scan, Resource Discovery, Secondary Settings & Theme toggles

## Capabilities and Constraints

- **GUI/CLI Parity:** All desktop views under [src/notebookbridge/gui/views/](src/notebookbridge/gui/views/) are passive presentation adapters calling headless services (`SourceLibraryService`, `SyncLedgerService`, `PipelineCoordinator`), preserving full CLI parity (see [ADR 0016](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)).
- **Operate Mode Only:** Every NotebookBridge desktop surface is a task-completion utility (**Operate** mode), never marketing or persuasive flair.
- **Zero-Telemetry / Local-First:** Preferences and ledgers stay local; bug report bundles redact PII before upload.
- **Windows & macOS Native Parity:** Browser selection respects OS defaults (`UserChoice` on Windows), stdout remains ASCII-safe for `cp1252`, and frozen `--onedir` desktop packages must boot cleanly.
- **Toolchain:** Managed exclusively with [uv](https://docs.astral.sh/uv/) and verified via [pytest-bdd](https://pytest-bdd.readthedocs.io) Gherkin specs.

## Product Principles

1. **Plain English over internal jargon.** Never expose `UC-*`, `ST-*`, class names, or raw stack traces in user-facing UI copy or tooltips.
2. **Preview before commit, recover without blame.** Destructive or lossy operations show lossless content/word-count previews first; errors explain what failed, why, how to fix it, and offer 1-click diagnostics.
3. **Preserve user context and focus.** State changes update targeted controls without rebuilding mounted views or discarding typing focus.
4. **Refinement preserves identity.** Incremental UX changes keep existing layout identity, working copy, and out-of-scope controls intact unless a full redesign is explicitly requested.

## Accessibility & Inclusion

- **Standard:** WCAG AA (`4.5:1` minimum text contrast) across both Light and Dark Material 3 themes.
- **Keyboard & Focus:** Complete keyboard-only navigation, visible focus indicators, and `on_submit` support on single-line inputs.
- **Screen Readers & E2E Semantics:** Every new or modified interactive control carries a unique Flutter `semantics_label` (no duplicate labels between sibling inputs and buttons) and explicit `tooltip` where icons stand alone.
