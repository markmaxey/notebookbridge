# Feature 25.3: Sources, Discovery, Media & Recommender GUI Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire real multi-format/OCR local file scanning, ethical web crawling (`robots.txt`), cloud storage & Web Clipper ingestion, IMAP/Gmail attachment extraction, multi-platform media playlist expansion + local STT fallback, and contextual resource recommendations into the **Sources & Discovery** workspace ([src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py)) and `load_candidate_sources_from_path()` ([src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)), verified end-to-end with unmocked Flet `1.1.4` control trees and local HTTP/filesystem fixtures.

**Architecture:** Replace the unconditional `populate_mock_candidate_sources(3)` fallback in `NotebookBridgeUniversalApp.load_candidate_sources_from_path()` with real `CompositeDocumentParser`, `OCREngineAdapter`, and `extract_file_metadata` parsing backed by `GuiWorkspaceState.extracted_documents` and deduplicated `merge_candidates()`. Expand `SourcesDiscoveryWorkspace`'s four sub-tabs (`Source Checklist`, `Local & Cloud`, `Web Crawl & IMAP`, `Media & Recommender`) so every blocking/network operation runs through `PipelineCoordinator.run_background_task` and translates errors through `FriendlyErrorTranslator`.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `httpx>=0.29.0`, `pdfplumber`, `python-docx`, `openpyxl`, `python-pptx`, `pillow`, `pytesseract`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) (Feature 25.3, Section 3.3, Section 4.2) and [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md) (PM-2, PM-4, PM-7, PM-9).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`). Python 3.11+ idioms (`pathlib`, built-in generics).
- **BDD Mandate:** ALL new and updated tests MUST use executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Flet `1.1.4` APIs:** Use `ft.Tabs(length=N, content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `page.show_dialog()` / `page.pop_dialog()`, and `field.error` on `ft.TextField` (never Flet 0.x `Tabs(tabs=...)` or `field.error_text`).
- **Strict File Scope:** Only modify/create Feature 25.3 files (`docs/superpowers/plans/2026-12-13-cap25-3-sources-discovery-media.md`, `tests/fixtures/sample_sources/`, [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) `load_candidate_sources_from_path` only, [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), `tests/features/76_gui_sources_discovery_media.feature`, `tests/step_defs/test_76_gui_sources_discovery_media.py`, and aligning the single pre-PM-4 assertion in [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py)). Do not touch other workspaces (`setup_presets.py`, `process_targets.py`, `audio_studio.py`, `monitor_extract.py`, `state_diagnostics.py`).
- **Offline Determinism:** Never make live external SaaS network calls in tests; use real `tmp_path` multi-format files, real local `http.server` fixtures, and injectable IMAP/STT/search boundaries.

## Review Focus

1. **Missing/empty directories in `load_candidate_sources_from_path()` (PM-4):** Pointing `load_candidate_sources_from_path()` at a missing or empty directory must never synthesize `/mock/path/doc_1.txt` items; missing paths record a `ValidationError` via `FriendlyErrorTranslator` into `workspace_state.last_error`, and empty directories produce zero candidates (pinned in Task 1).
2. **`extract_file_metadata` preservation across `CompositeDocumentParser`:** `parsers.py` constructs a fresh `ContextMetadata` when `metadata.title != title` which drops `filename`, `file_size`, `creation_date`, and `is_local`; `load_candidate_sources_from_path()` must merge `extract_file_metadata(path)` with parsed document metadata so file size, timestamps, and `is_local=True` are preserved on every stored `SourceDocument` (pinned in Task 1).
3. **`EthicalCrawlingPolicy` `robots.txt` enforcement inside **Sources & Discovery**:** Because [src/notebookbridge/services/policy.py](../../../src/notebookbridge/services/policy.py) `can_fetch()` currently returns `True` without fetching `robots.txt`, `SourcesDiscoveryWorkspace` must wrap `EthicalCrawlingPolicy` with a `RobotFileParser` cache (`_RobotsAwareCrawlingPolicy`) and check `can_fetch(url)` inside both `DynamicWebScraper` and `RecursiveUrlCrawler`'s fetcher so disallowed paths from a local HTTP `robots.txt` are skipped (pinned in Task 2).
4. **Loop-safe `on_complete` / UI state retention across `_update_ui()` rebuilds (PM-7 & PM-9):** Running local scans, web crawls, IMAP fetches, media expansion, or recommendations via `coordinator.run_background_task` must run `update_ui=False` off-thread, refresh UI via `_update_ui()` on completion, preserve `active_subtabs` and status messages across rebuilds, and merge candidates without overwriting previously imported bookmarks or sources (pinned in Tasks 2 & 3).
5. **Cloud URL scraping and Playwright-free local HTTP fallback:** `CloudStorageFactory.get_scraper(url, fetcher=...)` (supporting custom `CloudStorageScraper` subclasses registered via `register_scraper` or injectable `_cloud_fetcher`) must extract `SourceDocument`s into `extracted_documents` and `merge_candidates()`, and `MediaTranscriptExtractor` + `AudioSTTFallbackPipeline` must expand local HTTP JSON/RSS feeds and transcribe audio-only episodes into `downloads_dir` without crashing when captions are missing (pinned in Tasks 2 & 3).

---

### Task 1: Real Sample Fixtures & Multi-Format/OCR `load_candidate_sources_from_path()` (Story 25.3.1a)

**Files:**
- Create: `tests/fixtures/sample_sources/sample.txt`, `tests/fixtures/sample_sources/sample.html`, `tests/fixtures/sample_sources/sample.md`
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`load_candidate_sources_from_path` ONLY)
- Modify: [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) (`test_load_candidate_sources_update_ui_false_and_typed_is_mock` aligned with PM-4)
- Create: `tests/features/76_gui_sources_discovery_media.feature` (all 5 scenarios from Spec Section 3.3)
- Create: `tests/step_defs/test_76_gui_sources_discovery_media.py` (Scenario 1 + shared Flet `Session`/`InMemoryConnection` helpers)

**Interfaces:**
- Produces on `NotebookBridgeUniversalApp`:
  - `load_candidate_sources_from_path(self, source_path: str, *, update_ui: bool = True) -> None`: Parses files via `CompositeDocumentParser` + `OCREngineAdapter` (for `.png`, `.jpg`, `.jpeg`, `.tiff`, `.tif`, `.bmp`) + `extract_file_metadata`, stores deduplicated `SourceDocument`s into `self.workspace_state.extracted_documents`, merges candidate dicts (`id`, `title`, `file_type`, `word_count`, `selected=True`, `path_or_url`, `content_preview`, `is_mock=False`) into `self.workspace_state.candidate_sources`, and handles missing/empty directories explicitly without calling `populate_mock_candidate_sources()`.

- [ ] **Step 1: Create the 3 fixture files in `tests/fixtures/sample_sources/` and write failing Scenario 1 test**

Create **exactly 3** real parseable files:
- `tests/fixtures/sample_sources/sample.txt`
- `tests/fixtures/sample_sources/sample.html`
- `tests/fixtures/sample_sources/sample.md`

Create `tests/features/76_gui_sources_discovery_media.feature` containing all 5 Gherkin scenarios verbatim from Spec Section 3.3, and implement Scenario 1 in `tests/step_defs/test_76_gui_sources_discovery_media.py` creating real `.txt`, `.html`, `.pdf`, `.docx`, `.xlsx`, `.pptx`, and `.png` files in `tmp_path` and clicking `"Scan Local Path"` in a mounted `NotebookBridgeUniversalApp` Flet `Session`.

- [ ] **Step 2: Run tests to verify Scenario 1 fails and `test_71` verifies 3 fixtures**

Run: `uv run pytest tests/step_defs/test_76_gui_sources_discovery_media.py -k "Scanning real local files" --no-cov -v`
Expected: FAIL because `load_candidate_sources_from_path()` uses raw `read_text` instead of `CompositeDocumentParser` / `OCREngineAdapter` and does not populate `extracted_documents`.

- [ ] **Step 3: Upgrade `load_candidate_sources_from_path` in [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) and align PM-4 test in [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py)**

In `load_candidate_sources_from_path(self, source_path: str, *, update_ui: bool = True) -> None`:
1. Resolve `path = Path(source_path)`. If `not path.exists()`: record `ValidationError(f"Source path does not exist: {source_path}")` via `FriendlyErrorTranslator.translate(exc)` onto `self.workspace_state.last_error`, refresh UI if `update_ui`, and return without synthesizing mock candidates.
2. Gather `files = [path] if path.is_file() else sorted((p for p in path.iterdir() if p.is_file()), key=lambda p: p.name)`.
3. For each `p` in `files`:
   - Extract `file_meta = extract_file_metadata(p)`.
   - If `p.suffix.lower()` is an image extension (`.png`, `.jpg`, `.jpeg`, `.tiff`, `.tif`, `.bmp`), parse via `OCREngineAdapter().extract_to_source_document(p, metadata=file_meta)`; otherwise parse via `CompositeDocumentParser().parse(p)`.
   - Merge `file_meta` with parsed `doc.metadata` so `filename`, `file_size`, `creation_date`, `modification_date`, `resource_location`, `file_format`, and `is_local=True` are preserved alongside `doc.title` and `source_url`.
   - Deduplicate/replace matching `id` in `self.workspace_state.extracted_documents` (matching by `id` or `resource_location`), and append candidate dict `{ "id": doc.id, "title": doc.title or p.name, "file_type": ..., "word_count": doc.word_count, "selected": True, "is_mock": False, "path_or_url": str(p), "content_preview": ... }` into `found_sources`.
   - Catch per-file `(ParserError, OCRError, OSError)` to record `self.workspace_state.last_error = FriendlyErrorTranslator.translate(exc)` and continue scanning remaining valid files.
4. Merge `found_sources` into `self.workspace_state.candidate_sources` via `self.workspace_state.merge_candidates(found_sources)` (replacing any existing entry with matching `path_or_url` or `id`).
5. Call `self._update_ui()` when `update_ui` is `True`.
6. Update `test_load_candidate_sources_update_ui_false_and_typed_is_mock` in [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) to write a real `.txt` file (`notes.txt`) and assert `missing_dir` adds 0 candidates (`is_mock` never synthesized) and populates `last_error`.

- [ ] **Step 4: Run verification tests for Task 1**

Run: `uv run pytest tests/step_defs/test_71_source_discovery_checklist.py tests/step_defs/test_70_universal_cross_platform_gui.py tests/step_defs/test_76_gui_sources_discovery_media.py -k "not Crawling and not IMAP and not media and not recommender" --no-cov -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/fixtures/sample_sources/ src/notebookbridge/gui/universal_app.py tests/step_defs/test_70_universal_cross_platform_gui.py tests/features/76_gui_sources_discovery_media.feature tests/step_defs/test_76_gui_sources_discovery_media.py
git commit -m "feat(cap25.3): real multi-format/OCR local source scanning and sample fixtures"
```

---

### Task 2: Local & Cloud (`CloudStorageFactory`, `WebClipperEndpoint`) + Web Crawl (`EthicalCrawlingPolicy`, `DynamicWebScraper`, `RecursiveUrlCrawler`) & IMAP (`IMAPEmailAdapter`, `GmailAttachmentScraper`) (Stories 25.3.1b & 25.3.2)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py)
- Modify: `tests/step_defs/test_76_gui_sources_discovery_media.py` (Scenarios 2 & 3)

**Interfaces:**
- Produces on `SourcesDiscoveryWorkspace`:
  - Helper `_store_documents(docs: Sequence[SourceDocument], *, file_type: str, default_url: str = "") -> int`: Deduplicates `docs` into `self.state.extracted_documents` and merges checklist dicts (`is_mock=False`) into `self.state.candidate_sources`.
  - `_RobotsAwareCrawlingPolicy(EthicalCrawlingPolicy)`: Fetches and caches `RobotFileParser` per origin and checks `can_fetch(url)` against `robots.txt`.
  - **Local & Cloud tab**: Local scan button `"Scan Local Path"`, `"Queue Cloud URL"` calling `CloudStorageFactory.get_scraper(url, fetcher=...)` via `coordinator.run_background_task`, and `WebClipperEndpoint` controls (`Start Web Clipper`, `Stop Web Clipper`, `Drain Web Clipper`).
  - **Web Crawl & IMAP tab**: Seed URL, Max Crawl Depth, Max Pages Per Domain, Dynamic Playwright toggle, `"Enforce robots.txt Ethical Policy"` checkbox, `"Run Web Crawl"` / `"Scrape Dynamic Page"` wired to `_RobotsAwareCrawlingPolicy` + `DynamicWebScraper` + `RecursiveUrlCrawler` via `coordinator.run_background_task`; IMAP Provider dropdown, Host, Port, Username, Password/Token, Folder, Subject Query, Extract Attachments checkbox, `"Fetch IMAP Emails"` wired to `IMAPEmailAdapter` / `GmailAttachmentScraper` (supporting `getattr(self.app, "_imap_factory", None)`) via `coordinator.run_background_task`.

- [ ] **Step 1: Write failing BDD steps for Scenarios 2 & 3 in `tests/step_defs/test_76_gui_sources_discovery_media.py`**

- Scenario 2: Start a real local `ThreadingHTTPServer` serving `/robots.txt` (`Disallow: /private/`), `/index.html` (linking to `/allowed.html` and `/private/secret.html`), `/allowed.html`, `/private/secret.html`, and `/dynamic.html`. Mount `NotebookBridgeUniversalApp` in Flet `Session`, attach a real-HTTP-backed `page_factory` onto `app._dynamic_page_factory`, navigate to `"Sources & Discovery"`, set Seed Web URL, and trigger both `"Run Web Crawl"` and `"Scrape Dynamic Page"`. Assert `/allowed.html` and `/dynamic.html` appear in `candidate_sources` & `extracted_documents` while `/private/secret.html` is skipped by `EthicalCrawlingPolicy`.
- Scenario 3: Start a local `ThreadingHTTPServer` serving JSON cloud folder data, register a local-HTTP `CloudStorageScraper` via `CloudStorageFactory.register_scraper` (cleaned up in `finally` / fixture), configure an injectable mock IMAP client via `app._imap_factory` returning a MIME message with a text attachment, trigger `"Fetch IMAP Emails"` and `"Queue Cloud URL"` in `"Sources & Discovery"`, and assert email body, attachment, and cloud documents appear in `candidate_sources` and `extracted_documents`. Also exercise `WebClipperEndpoint` start/drain controls.

- [ ] **Step 2: Run Scenarios 2 & 3 to verify they fail**

Run: `uv run pytest tests/step_defs/test_76_gui_sources_discovery_media.py -k "Crawling or IMAP" --no-cov -v`
Expected: FAIL because `SourcesDiscoveryWorkspace` does not yet wire `EthicalCrawlingPolicy` / `RecursiveUrlCrawler` / `DynamicWebScraper` / `IMAPEmailAdapter` / `GmailAttachmentScraper` / `CloudStorageFactory` / `WebClipperEndpoint`.

- [ ] **Step 3: Implement Local & Cloud and Web Crawl & IMAP tabs in [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py)**

Implement:
1. `_store_documents()` helper and `_refresh_after_task()` helper (calls `app._update_ui()` if available, else `self.update_page()`).
2. `_build_local_cloud_tab()`: Preserve `"Local Directory Path"`, `"Scan Local Path"` (including `"not available"` / `"Scanned sources from {target}"` / explicit missing-or-empty feedback), wire `"Queue Cloud URL"` to `CloudStorageFactory.get_scraper(url, fetcher=getattr(self.app, "_cloud_fetcher", None)).extract_sources(url)` via `coordinator.run_background_task`, and add `WebClipperEndpoint` controls (`Start Web Clipper`, `Stop Web Clipper`, `Drain Web Clipper`).
3. `_build_crawl_imap_tab()`: Wire `_RobotsAwareCrawlingPolicy(EthicalCrawlingPolicy)` + `RecursiveUrlCrawler` + `DynamicWebScraper` (`page_factory=getattr(self.app, "_dynamic_page_factory", None)`) with `field.error` validation on URL/depth/max_pages, and wire `IMAPEmailAdapter` / `GmailAttachmentScraper` with `getattr(self.app, "_imap_factory", None)` support, all executed through `coordinator.run_background_task`.

- [ ] **Step 4: Run Scenarios 2 & 3 + `test_74a` regression check**

Run: `uv run pytest tests/step_defs/test_76_gui_sources_discovery_media.py tests/step_defs/test_74a_gui_state_pipeline.py -k "not media and not recommender" --no-cov -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/workspaces/sources_discovery.py tests/step_defs/test_76_gui_sources_discovery_media.py
git commit -m "feat(cap25.3): wire CloudStorage, WebClipper, robots-aware Web Crawl, and IMAP/Gmail ingestion"
```

---

### Task 3: Media Expansion, Audio STT Fallback, Recommender & Source Checklist Flow (Story 25.3.3)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py)
- Modify: `tests/step_defs/test_76_gui_sources_discovery_media.py` (Scenarios 4 & 5)

**Interfaces:**
- Produces on `SourcesDiscoveryWorkspace`:
  - **Media & Recommender tab**:
    - Media URL, Media Source Type dropdown (`auto`, `youtube`, `vimeo`, `apple`, `rss`), Max Media Items (`ItemSelectionFilter.max_items`), Title Filter Pattern (`ItemSelectionFilter.title_pattern`), `"Enable Local Audio STT Fallback"` checkbox, `"Expand & Extract Media"` button wired via `coordinator.run_background_task` to `MediaTranscriptExtractor` + `AudioSTTFallbackPipeline(stt_engine=getattr(self.app, "_stt_engine", None), downloader=getattr(self.app, "_audio_downloader", None))` writing fallback audio/transcripts into `self.state.downloads_dir`.
    - `"Recommender Topic Prompt"`, Max Recommendations, Min Relevance fields, `"Recommend Resources"` button wired via `coordinator.run_background_task` to `ResourceRecommendationEngine(search_adapter=getattr(self.app, "_search_adapter", None))` + `WebResourceDiscoveryService`, merging ranked checklist items (`to_checklist_item()`, `is_mock=False`) into `self.state.candidate_sources` and refreshing the **Source Checklist** tab.

- [ ] **Step 1: Write failing BDD steps for Scenarios 4 & 5 in `tests/step_defs/test_76_gui_sources_discovery_media.py`**

- Scenario 4: Start a local `ThreadingHTTPServer` serving a Podcast RSS XML feed containing 3 episodes (2 matching title filter, 1 with captions/transcript and 1 audio-only episode linking to `/audio/ep2.mp3` served by the same local HTTP server with `Content-Type: audio/mpeg`). Mount `NotebookBridgeUniversalApp` with `downloads_dir = tmp_path / "downloads"`, configure max items + title pattern + STT fallback enabled, click `"Expand & Extract Media"`, and assert `MediaTranscriptExtractor` expands only the filtered episodes, `AudioSTTFallbackPipeline` downloads `ep2.mp3` and writes `ep2_transcript.txt` into `downloads_dir`, and extracted transcripts appear in `extracted_documents` & `candidate_sources`. Also verify YouTube/Vimeo showcase/Apple Podcast playlist expansion paths.
- Scenario 5: Populate `workspace_state.extracted_documents` with domain documents, attach a local HTTP search endpoint via `app._search_adapter` querying the local `ThreadingHTTPServer`, enter a topic description, click `"Recommend Resources"`, and verify `ResourceRecommendationEngine` populates ranked candidate items in **Source Checklist** that can be filtered (`set_search_filter` / `apply_category_filter`), toggled (`toggle_candidate_selection`), and previewed (`_show_preview_dialog` -> `page.pop_dialog()`).

- [ ] **Step 2: Run Scenarios 4 & 5 to verify they fail**

Run: `uv run pytest tests/step_defs/test_76_gui_sources_discovery_media.py -k "media or recommender" --no-cov -v`
Expected: FAIL because `SourcesDiscoveryWorkspace` does not yet wire `MediaTranscriptExtractor`, `ItemSelectionFilter`, `AudioSTTFallbackPipeline`, or `ResourceRecommendationEngine`.

- [ ] **Step 3: Implement Media & Recommender tab in [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py)**

Implement `_expand_and_extract_media()` and `_run_recommender()` using `MediaTranscriptExtractor`, `ItemSelectionFilter`, `AudioSTTFallbackPipeline`, `ResourceRecommendationEngine`, and `WebResourceDiscoveryService`, validating numeric inputs with `field.error`, storing `SourceDocument`s, merging deduplicated candidates, and updating UI via `_refresh_after_task()`.

- [ ] **Step 4: Run full Feature 25.3 verification & quality gates**

Run:
```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest tests/step_defs/test_76_gui_sources_discovery_media.py tests/step_defs/test_71_source_discovery_checklist.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_74a_gui_state_pipeline.py --no-cov -v
uv run pytest
```
Expected: All checks and full `pytest` (`>=80%` coverage) PASS with 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/workspaces/sources_discovery.py tests/step_defs/test_76_gui_sources_discovery_media.py
git commit -m "feat(cap25.3): wire MediaTranscriptExtractor, AudioSTTFallbackPipeline, and ResourceRecommendationEngine"
```
