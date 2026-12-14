# ADR 7: RSS Feed Ingestion, Obsidian Vault Compatibility, and Diagnostic Support Bundles

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
To make the tool useful for personal knowledge management enthusiasts and open-source contributors, the application needs zero-cost RSS/Atom feed tracking, out-of-the-box compatibility with local knowledge vault apps ([Obsidian](https://obsidian.md), [Logseq](https://logseq.com)), and a simple diagnostic bundle exporter for non-technical users reporting bugs on GitHub (`https://github.com/markmaxey`).

## Decision Drivers
- **Zero Incurred Costs**: Features must operate locally without requiring paid third-party APIs or subscription fees.
- **Interoperability**: Local Markdown archives should be immediately usable in Obsidian and Logseq.
- **Native AI Alignment**: Avoid local LLM pre-summarization to preserve full raw document fidelity for NotebookLM's native Gemini AI.
- **Supportability**: Provide non-technical users with a 1-click PII-free diagnostic bundle for GitHub issue reporting.

## Decision Outcome
Chosen Options:
1. **Zero-Cost RSS / Atom Ingestion Provider (`RssFeedProvider`)**:
   - Uses `feedparser` to retrieve new feed items automatically during scheduled ingestion runs with zero API costs.
2. **Obsidian & Logseq Vault Compatibility**:
   - Formats local Markdown archive exports (`~/NotebookLM_Archives/`) with standard YAML Front Matter, tag structures, and wikilinks (`[[Source Title]]`).
3. **Rejection of Pre-Summarization**:
   - Explicitly omits local LLM pre-summarization to allow NotebookLM's native Gemini model to operate on uncompromised raw text.
4. **1-Click PII-Free Diagnostic Log Packager**:
   - Desktop GUI button generates `diagnostics.zip` containing scrubbed system metadata, `errors.log`, and sanitised config, strictly containing zero PII or private document text.

## Status
Accepted.

## Consequences
- **Positive**:
  - Free, automated tracking of RSS/Atom publications.
  - Seamless integration with Obsidian and Logseq personal knowledge management workflows.
  - Full source fidelity preserved for NotebookLM Gemini AI.
  - Hassle-free, privacy-safe bug reporting on GitHub.
- **Negative / Risks**:
  - RSS feeds with partial article summaries instead of full text will require following the article URL via the dynamic scraper (handled automatically by `DynamicWebScraper`).
