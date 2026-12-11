# Implementation Plan: Layer 11.5 Cloud Storage Scrapers

## Overview
Implement cloud storage scrapers ([cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)) for Google Drive, OneDrive, and Dropbox shared folders and files.

## User Requirements & Standards
- BDD standard: Must use Gherkin `.feature` files and `pytest-bdd` step definitions.
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: Base Cloud Storage Adapter & Google Drive Scraper
- File: [src/notebooklm/adapters/cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)
- Tests: [tests/features/layer11_5_gdrive_scraper.feature](../../../tests/features/layer11_5_gdrive_scraper.feature), [tests/step_defs/test_layer11_5_gdrive_scraper.py](../../../tests/step_defs/test_layer11_5_gdrive_scraper.py)
- Requirements:
  - Create base `CloudStorageScraper` class with abstract methods `extract_sources(url: str) -> list[SourceDocument]`.
  - Implement `GoogleDriveScraper`:
    - Parse Google Drive shared folder and file URLs (`drive.google.com/drive/folders/...`, `drive.google.com/file/d/...`).
    - Extract file metadata and document contents (supporting Google Docs, Sheets, Slides, and binary PDFs).

## Task 2: OneDrive & Dropbox Scrapers with Unified Factory
- File: [src/notebooklm/adapters/cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)
- Tests: [tests/features/layer11_5_onedrive_dropbox.feature](../../../tests/features/layer11_5_onedrive_dropbox.feature), [tests/step_defs/test_layer11_5_onedrive_dropbox.py](../../../tests/step_defs/test_layer11_5_onedrive_dropbox.py)
- Requirements:
  - Implement `OneDriveScraper`: parse OneDrive / SharePoint shared links (`1drv.ms/...`, `onedrive.live.com/...`), extract file items into `SourceDocument` objects.
  - Implement `DropboxScraper`: parse Dropbox shared links (`dropbox.com/s/...`, `dropbox.com/sh/...`), extract file items into `SourceDocument` objects.
  - Implement `CloudStorageFactory`: `get_scraper(url: str) -> CloudStorageScraper` routing URLs based on domain/format.
