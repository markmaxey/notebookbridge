# ADR 4: Boilerplate Removal, Anonymized Templates, Local Markdown Archives, and GitHub Auto-Update

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
To maximize the value of the NotebookLM ingestion tool for the open-source community, the software must strip noisy web page clutter (navigation bars, ads, cookie banners), provide reusable ingestion templates without exposing Personally Identifiable Information (PII), offer local offline knowledge base exports, and notify non-technical users of software updates on GitHub.

## Decision Drivers
- **PII Protection & Security**: Zero PII (names, personal email addresses, API credentials) committed to git or published releases.
- **High Information Density**: Clean web content before consolidation so NotebookLM source limits are filled with meaningful text rather than site navigation/ads.
- **Offline Value**: Provide users with a local Markdown archive on disk as a secondary knowledge base.
- **User Experience**: Keep non-technical users up-to-date with new binary releases automatically.

## Decision Outcome
Chosen Options:
1. **Intelligent Web Boilerplate Cleaning (`trafilatura` / `readability`)**:
   - Integrates `trafilatura` into the extraction pipeline to remove cookie banners, site headers, sidebars, and ads before passing text to `ConsolidationService`.
2. **Anonymized Example Templates in Git (`examples/`)**:
   - Commit sanitized example configurations (`examples/bible_ingest.json`, `examples/bookmarks_ingest.json`, `examples/personal_docs.json`) using placeholders (`YOUR_NAME`, `YOUR_EMAIL`).
   - Store real user configuration locally in `.env` / `config.json` (gitignored).
3. **Local Markdown Knowledge Base Archive**:
   - Save clean, metadata-enriched Markdown files to a local export directory (`~/NotebookLM_Archives/`) and optional `.zip` archives.
4. **GitHub Release Auto-Updater**:
   - Desktop GUI periodically queries `https://github.com/markmaxey/notebooklm-ingest/releases` and prompts the user when a new version is available.
5. **Background Task Scheduler**:
   - Desktop GUI offers configurable automated sync schedules (daily/weekly) integrated with native OS schedulers.

## Status
Accepted.

## Consequences
- **Positive**:
  - Open-source repository is safe from accidental PII leaks.
  - Up to 40% reduction in source bloat due to removing web noise/ads.
  - Users retain full local ownership of their extracted knowledge base.
  - Seamless update path for non-technical users.
- **Negative / Risks**:
  - Boilerplate cleaning might occasionally strip subtle main content if heuristics misclassify text (mitigated by fallback raw extraction options).
