# ADR 6: Media Transcripts, System Tray Integration, Multi-Account Profiles, and Table Extraction

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
To maximize the tool's versatility across diverse media types and user workflows, users need the ability to extract text from video/audio sources (YouTube, Podcasts), run background syncs unobtrusively in the system tray, switch between work and personal Google accounts, and preserve structured tabular data from web pages, PDFs, and spreadsheets.

## Decision Drivers
- **Expanded Media Scope**: Audio and video transcripts (YouTube, Podcasts) represent high-value sources for NotebookLM.
- **Unobtrusive Background Operations**: Users prefer a system tray icon over keeping full windows open.
- **Multi-Tenant / Account Flexibility**: Separate Google accounts for work vs personal knowledge bases.
- **Tabular Data Fidelity**: Preserving tables in Markdown format enhances AI analytical capabilities.

## Decision Outcome
Chosen Options:
1. **Media Transcript Provider (`MediaTranscriptProvider`)**:
   - Uses YouTube transcript APIs and RSS feed enclosure parsers to fetch video/audio text transcripts.
2. **System Tray Integration (`pystray` + `plyer`)**:
   - Runs background auto-sync in the OS system tray (Windows notification area / macOS Menu Bar) with native desktop notifications.
3. **Multi-Account Profile Gateway**:
   - Maintains isolated [Playwright](https://playwright.dev) storage state files (`storageState_personal.json`, `storageState_work.json`) for effortless switching.
4. **Table-to-Markdown Extraction Strategy**:
   - Extracts HTML, PDF (`pdfplumber`), and Excel tables, formatting them into standard Markdown table syntax.

## Status
Accepted.

## Consequences
- **Positive**:
  - Full support for multimedia learning sources (YouTube/Podcasts).
  - Unobtrusive system tray operation.
  - Seamless support for multiple Google accounts.
  - High AI querying quality on structured tables.
- **Negative / Risks**:
  - YouTube videos without uploaded or auto-generated captions cannot be transcribed without a local whisper fallback (mitigated by reporting uncaptioned media in `errors.log`).
