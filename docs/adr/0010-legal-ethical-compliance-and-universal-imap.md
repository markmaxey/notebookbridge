# ADR 10: Legal & Ethical Compliance, Universal IMAP, and Documentation Help Links

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
The NotebookLM ingestion tool must comply with legal, ethical, and privacy standards when scraping web pages, extracting documents, and automating email verification. Additionally, users need universal email provider support (Gmail, Outlook, AOL, Yahoo) and direct 1-click access to the user guide from within the Desktop GUI.

## Decision Drivers
- **Legal & Ethical Guardrails**: Ensure operations respect web scraping ethics (`robots.txt`, rate limiting), copyright laws (Fair Use for personal study), and privacy regulations (GDPR/CCPA/PII protection).
- **Universal Email Compatibility**: Extend email support beyond AOL to include Gmail, Outlook/Office365, Yahoo, and custom IMAP servers.
- **In-App User Help**: Non-technical users should be able to click a "Help & User Guide" link in the GUI to open documentation instantly.

## Decision Outcome
Chosen Options:
1. **Ethical Crawling & Rate Throttling Policy (`EthicalCrawlingPolicy`)**:
   - Parses and respects `robots.txt` directives (`respect_robotstxt: true`).
   - Implements polite request delay throttling (`crawl_delay_seconds: 1.5`).
   - Uses a transparent User-Agent string (`NotebookLM-Ingest-Tool/1.0 (+https://github.com/markmaxey/notebooklm-ingest)`).
2. **Personal Fair Use Protection (17 U.S.C. § 107)**:
   - Tool is architected strictly for private personal study, research, and knowledge synthesis without commercial redistribution.
3. **Universal IMAP Provider Adapter (`UniversalImapAdapter`)**:
   - Built-in provider presets for **Gmail** (`imap.gmail.com`:993 via App Passwords), **AOL** (`imap.aol.com`:993), **Outlook/Office365** (`outlook.office365.com`:993), **Yahoo**, and custom IMAP hosts.
4. **GUI Documentation Linker**:
   - Adds a clickable "Help / User Guide" button in the Desktop GUI header/menu that invokes `webbrowser.open()` to launch [docs/USER_GUIDE.md](../USER_GUIDE.md) or online docs in the user's default browser.

## Status
Accepted.

## Consequences
- **Positive**:
  - Full ethical compliance and protection against aggressive crawling blocks.
  - Seamless Gmail & universal email support for all users.
  - Zero PII leaks; local-first privacy.
  - Instant in-app access to documentation.
- **Negative / Risks**:
  - Sites blocking all automated scraping via `robots.txt` will be skipped (handled gracefully with logging).
