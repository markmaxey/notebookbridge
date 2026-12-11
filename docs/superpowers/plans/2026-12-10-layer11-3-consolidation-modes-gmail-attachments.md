# Implementation Plan: Layer 11.3 Multi-Mode Consolidation & Gmail Sent/Attachment Scraper

## Overview
Implement multi-mode consolidation control (`CONSOLIDATE_ONLY`, `FILL_CAPACITY`) in `ConsolidationService` and dedicated Gmail Sent mail and email attachment extraction in `GmailAttachmentScraper`.

## User Requirements & Standards
- BDD standard: Must use Gherkin `.feature` files and `pytest-bdd` step definitions.
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: Multi-Mode Consolidation Engine
- File: [src/notebooklm/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py)
- Tests: [tests/features/layer11_3_consolidation_modes.feature](../../../tests/features/layer11_3_consolidation_modes.feature), [tests/step_defs/test_layer11_3_consolidation_modes.py](../../../tests/step_defs/test_layer11_3_consolidation_modes.py)
- Requirements:
  - Add `ConsolidationMode` enum: `CONSOLIDATE_ONLY`, `FILL_CAPACITY`, `FULL_SYNC`.
  - Update `ConsolidationService.consolidate()` to accept `mode: ConsolidationMode = ConsolidationMode.FULL_SYNC`.
  - In `CONSOLIDATE_ONLY`, skip any network/remote source scraping and consolidate only cached/local `SourceDocument` items into notebooks.
  - In `FILL_CAPACITY`, accept `target_capacity: int = 50` (or max token/char limit) and consolidate only up to `target_capacity` sources, ignoring surplus raw items.

## Task 2: Gmail Sent Mail & Attachment Scraper
- File: [src/notebooklm/adapters/gmail_scraper.py](../../../src/notebookbridge/adapters/gmail_scraper.py)
- Tests: [tests/features/layer11_3_gmail_attachments.feature](../../../tests/features/layer11_3_gmail_attachments.feature), [tests/step_defs/test_layer11_3_gmail_attachments.py](../../../tests/step_defs/test_layer11_3_gmail_attachments.py)
- Requirements:
  - Create `GmailAttachmentScraper` class wrapping IMAP/Gmail API logic.
  - Support selecting folders/labels: `[Gmail]/Sent Mail`, `[Gmail]/All Mail`, or custom label names.
  - Extract email body text and multipart attachments (PDF, DOCX, XLSX, PPTX, images).
  - Return extracted attachments as `SourceDocument` objects with metadata (`filename`, `content_type`, `file_size`, `sender`, `subject`, `date`, `is_attachment=True`).
