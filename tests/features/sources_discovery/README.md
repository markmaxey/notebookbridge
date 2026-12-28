# Gherkin Features: `sources_discovery`

Multi-format parsers, HTML cleaning, dynamic web scraping, OCR, IMAP/Gmail, cloud scrapers, media playlists, and web discovery.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["sources_discovery"]
    Dom --> F0["base_parsers.feature"]
    Dom --> F1["composite_pdf_parsers.feature"]
    Dom --> F2["dynamic_scraper.feature"]
    Dom --> F3["gdrive_scraper.feature"]
    Dom --> F4["gmail_attachments.feature"]
    Dom --> F5["gui_sources_discovery_media.feature"]
    Dom --> F6["html_cleaner.feature"]
    Dom --> F7["imap_adapter.feature"]
    Dom --> F8["multi_platform_media_scraper.feature"]
    Dom --> F9["ocr_engine.feature"]
    Dom --> F10["office_parsers.feature"]
    Dom --> F11["onedrive_dropbox.feature"]
    Dom --> F12["playlist_podcast_item_selection.feature"]
    Dom --> F13["playlist_series_expansion.feature"]
    Dom --> F14["recursive_url_crawler.feature"]
    Dom --> F15["source_discovery_checklist.feature"]
    Dom --> F16["source_watchlist_change_detection.feature"]
    Dom --> F17["table_extractor.feature"]
    Dom --> F18["web_clipper.feature"]
    Dom --> F19["web_discovery_pruning.feature"]
    Dom --> F20["source_library_metadata.feature"]
    Dom --> F21["cloud_drive_browser.feature"]
    Dom --> F22["bidirectional_target_pull.feature"]
    Dom --> F23["wizard_source_gathering_and_crawls.feature"]
    Dom --> F24["cap40_doc_and_onedrive_hydration.feature"]
    Dom --> F25["cap40_pdf_preview_and_low_yield_guard.feature"]
    Dom --> F26["cap41_fault_fixtures_and_parity_corpus.feature"]
    Dom --> F27["cap42_scraper_crawl_delay_throttling.feature"]
    Dom --> F28["cap42_source_library_incremental_index.feature"]
    Dom --> F29["cap46_mixed_file_folder_browser.feature"]
    Dom --> F30["ocr_unavailable_graceful_skip.feature"]
    Dom --> F31["pdf_ocr_friendly_warning.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [base_parsers.feature](base_parsers.feature) | Base Document Parsing Strategies and Text/HTML Extraction | 3 | Capability 2 (2.1), Capability 2 (2.1) | [test_base_parsers.py](../../step_defs/sources_discovery/test_base_parsers.py) |
| [composite_pdf_parsers.feature](composite_pdf_parsers.feature) | PDF Extraction, Composite Parser Dispatch, and Artifact Sanitization | 6 | Capability 2 (2.1), Capability 2 (2.1) | [test_composite_pdf_parsers.py](../../step_defs/sources_discovery/test_composite_pdf_parsers.py) |
| [dynamic_scraper.feature](dynamic_scraper.feature) | Dynamic Web Scraper with Ethical Crawl Policy | 5 | Capability 1 (1.3), Capability 1 (1.3) | [test_dynamic_scraper.py](../../step_defs/sources_discovery/test_dynamic_scraper.py) |
| [gdrive_scraper.feature](gdrive_scraper.feature) | [Google Drive](https://drive.google.com) Cloud Storage Scraper | 4 | Capability 11 (11.5), Capability 11 (11.5) | [test_gdrive_scraper.py](../../step_defs/sources_discovery/test_gdrive_scraper.py) |
| [gmail_attachments.feature](gmail_attachments.feature) | Gmail Sent Mail and Email Attachment Scraper | 2 | Capability 11 (11.3), Capability 11 (11.3) | [test_gmail_attachments.py](../../step_defs/sources_discovery/test_gmail_attachments.py) |
| [gui_sources_discovery_media.feature](gui_sources_discovery_media.feature) | 25.3 Sources, Discovery, Media & Recommender GUI Workspace | 5 | Capability 25 (25.3), Capability 25 (25.3) | [test_gui_sources_discovery_media.py](../../step_defs/sources_discovery/test_gui_sources_discovery_media.py) |
| [html_cleaner.feature](html_cleaner.feature) | HTML Content Cleaning and RSS Feed Discovery | 2 | Capability 1 (1.3), Capability 1 (1.3) | [test_html_cleaner.py](../../step_defs/sources_discovery/test_html_cleaner.py) |
| [imap_adapter.feature](imap_adapter.feature) | Universal IMAP Email Gateway Adapter | 6 | Capability 2 (2.5), Capability 2 (2.5) | [test_imap_adapter.py](../../step_defs/sources_discovery/test_imap_adapter.py) |
| [multi_platform_media_scraper.feature](multi_platform_media_scraper.feature) | Multi-Platform Media Extractor (Apple Podcasts, YouTube, Vimeo) | 4 | Capability 15 (15.2), Capability 15 (15.2) | [test_multi_platform_media_scraper.py](../../step_defs/sources_discovery/test_multi_platform_media_scraper.py) |
| [ocr_engine.feature](ocr_engine.feature) | Bundled [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR and OpenCV Engine | 7 | Capability 2 (2.6), Capability 2 (2.6) | [test_ocr_engine.py](../../step_defs/sources_discovery/test_ocr_engine.py) |
| [office_parsers.feature](office_parsers.feature) | Office Document Extraction (DOCX, PPTX, XLSX) | 5 | Capability 2 (2.1), Capability 2 (2.1) | [test_office_parsers.py](../../step_defs/sources_discovery/test_office_parsers.py) |
| [onedrive_dropbox.feature](onedrive_dropbox.feature) | OneDrive and [Dropbox](https://www.dropbox.com) Scrapers with CloudStorageFactory | 3 | Capability 11 (11.5), Capability 11 (11.5) | [test_onedrive_dropbox.py](../../step_defs/sources_discovery/test_onedrive_dropbox.py) |
| [playlist_podcast_item_selection.feature](playlist_podcast_item_selection.feature) | 57.1 Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection | 3 | Capability 20 (20.2), Capability 20 (20.2) | [test_playlist_podcast_item_selection.py](../../step_defs/sources_discovery/test_playlist_podcast_item_selection.py) |
| [playlist_series_expansion.feature](playlist_series_expansion.feature) | Playlist and Series Bulk Ingestion Expansion | 4 | Capability 15 (15.3), Capability 15 (15.3) | [test_playlist_series_expansion.py](../../step_defs/sources_discovery/test_playlist_series_expansion.py) |
| [recursive_url_crawler.feature](recursive_url_crawler.feature) | 12.1 Recursive Document URL Link Scraper | 5 | Capability 12 (12.1), Capability 12 (12.1) | [test_recursive_url_crawler.py](../../step_defs/sources_discovery/test_recursive_url_crawler.py) |
| [source_discovery_checklist.feature](source_discovery_checklist.feature) | 24.2 Interactive Source Discovery, Filter Chips & Checklist Selection Matrix | 3 | Capability 24 (24.2), Capability 24 (24.2) | [test_source_discovery_checklist.py](../../step_defs/sources_discovery/test_source_discovery_checklist.py) |
| [source_library_metadata.feature](source_library_metadata.feature) | Source Library Metadata Filtering and Sorting | 2 | Capability 33 (33.1) — Completed | [test_source_library_metadata.py](../../step_defs/sources_discovery/test_source_library_metadata.py) |
| [source_watchlist_change_detection.feature](source_watchlist_change_detection.feature) | 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine | 4 | Capability 27 (27.1) — Completed | [test_source_watchlist_change_detection.py](../../step_defs/sources_discovery/test_source_watchlist_change_detection.py) |
| [table_extractor.feature](table_extractor.feature) | Markdown Table Converter and HTML Table Extraction | 2 | Capability 6 (6.x) | [test_table_extractor.py](../../step_defs/sources_discovery/test_table_extractor.py) |
| [web_clipper.feature](web_clipper.feature) | Lightweight Web Clipper Endpoint | 5 | Capability 3 (3.6) | [test_web_clipper.py](../../step_defs/sources_discovery/test_web_clipper.py) |
| [web_discovery_pruning.feature](web_discovery_pruning.feature) | Layer 13 Web Resource Discovery & Logical Redundancy Pruning | 3 | Capability 13 (13.1), Capability 13 (13.1), Capability 13 (13.2), Capability 13 (13.2) | [test_web_discovery_pruning.py](../../step_defs/sources_discovery/test_web_discovery_pruning.py) |
| [cloud_drive_browser.feature](cloud_drive_browser.feature) | 37.2 Interactive Cloud Drive Browser | 2 | Capability 37 (37.2) — Implemented | [test_cloud_drive_browser.py](../../step_defs/sources_discovery/test_cloud_drive_browser.py) |
| [bidirectional_target_pull.feature](bidirectional_target_pull.feature) | 37.3 Bidirectional Target Pull | 3 | Capability 37 (37.3) — Implemented | [test_bidirectional_target_pull.py](../../step_defs/sources_discovery/test_bidirectional_target_pull.py) |
| [wizard_source_gathering_and_crawls.feature](wizard_source_gathering_and_crawls.feature) | Single-Select Source Gathering, OneDrive/OCR Parsing, Bookmarks & Background URL Crawls | 3 | Capability 39 (39.2) — Planned | *Planned (Stage D)* |
| [cap40_doc_and_onedrive_hydration.feature](cap40_doc_and_onedrive_hydration.feature) | Legacy .doc Magic-Byte Routing and Off-Thread OneDrive Hydration | 3 | Capability 40 (40.1) — Planned | *Planned (Stage D)* |
| [cap40_pdf_preview_and_low_yield_guard.feature](cap40_pdf_preview_and_low_yield_guard.feature) | Full Source Content Preservation and Low-Yield PDF Guard | 4 | Capability 40 (40.2) — Planned | *Planned (Stage D)* |
| [cap41_fault_fixtures_and_parity_corpus.feature](cap41_fault_fixtures_and_parity_corpus.feature) | Shared Fault-Injection Fixture Library and GUI-CLI Parity Corpus | 2 | Capability 41 (41.2) — Planned | *Planned (Stage D)* |
| [cap42_scraper_crawl_delay_throttling.feature](cap42_scraper_crawl_delay_throttling.feature) | Ethical Crawl Delay Throttling | 4 | Capability 42 (42.3) — Planned | *Planned (Stage D)* |
| [cap42_source_library_incremental_index.feature](cap42_source_library_incremental_index.feature) | Incremental Source Library Index and Off-Thread GUI Refresh | 4 | Capability 42 (42.4) — Planned | *Planned (Stage D)* |
| [cap46_mixed_file_folder_browser.feature](cap46_mixed_file_folder_browser.feature) | Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons | 7 | Capability 46 (46.1) — Implemented | *Implemented* |
| [ocr_unavailable_graceful_skip.feature](ocr_unavailable_graceful_skip.feature) | Graceful Skip When OCR Engine Is Unavailable | 3 | Bugfix (#64) — Implemented | [test_ocr_unavailable_graceful_skip.py](../../step_defs/sources_discovery/test_ocr_unavailable_graceful_skip.py) |
| [pdf_ocr_friendly_warning.feature](pdf_ocr_friendly_warning.feature) | Friendly Scanned PDF OCR Fallback Warning Copy | 1 | Enhancement (#77) — Implemented | [test_pdf_ocr_friendly_warning.py](../../step_defs/sources_discovery/test_pdf_ocr_friendly_warning.py) |
