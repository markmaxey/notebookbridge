# ADR 5: Source Inspector Dashboard, Modular Low-Complexity Plugins, and Optional Cloud Sync

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
To maximize DevX, user control, and flexibility without introducing unnecessary complexity, the tool needs a visual inspection mechanism for non-technical users to preview consolidated sources before upload. It also requires optional, modular plugins for custom tagging, language detection, browser clipping, and cloud storage archive sync (which can be disabled).

## Decision Drivers
- **Low Complexity Core**: Advanced features (tagging, language detection, web clipping) must be modular, lightweight, and optional so core simplicity is preserved.
- **User Control & Visibility**: Users must be able to inspect source sizes, word counts, and metadata before syncing.
- **Flexible Backup Options**: Cloud storage synchronization must be entirely opt-in and disabled by default.

## Decision Outcome
Chosen Options:
1. **Interactive Source Inspector Dashboard**:
   - Built into the Desktop GUI to show source text previews, word count breakdowns, metadata inspection, and capacity indicators.
2. **Modular Low-Complexity Extenders (Opt-in)**:
   - **Language Detection**: Lightweight `langdetect` call in `DocumentParsingStrategy` adding `language: <code>` to YAML front matter if enabled.
   - **Custom Tagging**: Configurable array of string tags per pipeline (e.g., `tags: ["#theology", "#research"]`) embedded into YAML metadata headers.
   - **Lightweight Web Clipper Endpoint**: Background HTTP listener endpoint (`/api/clip`) that accepts URL payloads from optional browser extensions or bookmarklets.
3. **Optional Cloud Archive Sync (Disabled by Default)**:
   - GUI toggle allowing users to enable sync of `~/NotebookLM_Archives/` to a target cloud folder ([Google Drive](https://drive.google.com), OneDrive, or custom directory).

## Status
Accepted.

## Consequences
- **Positive**:
  - Clear visual feedback for non-technical users.
  - Zero performance overhead for core runs when optional features are disabled.
  - Flexibility for power users who want browser clipping or cloud backup.
- **Negative / Risks**:
  - Adds minor UI surface area to Desktop GUI (mitigated by clean tabbed UI layout).
