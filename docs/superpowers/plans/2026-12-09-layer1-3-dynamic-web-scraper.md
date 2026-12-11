# Layer 1.3: Dynamic Web Scraper & RSS Discovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `DynamicWebScraper` to provide headless SPA web crawling, DOM cleaning, boilerplate removal, RSS feed discovery, and integration with `EthicalCrawlingPolicy`.

**Architecture:** A `DynamicWebScraper` adapter leverages `PlaywrightNotebookLMGateway` or Playwright page contexts to load dynamic JS-rendered web pages, clean HTML DOM structures via `trafilatura`/`beautifulsoup4`, auto-discover RSS/Atom feed links, and produce clean `SourceDocument` domain entities while strictly obeying `EthicalCrawlingPolicy`.

**Tech Stack:** Python 3.11+, `playwright`, `trafilatura`, `beautifulsoup4`, `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md)

## Global Constraints

- Manage dependencies strictly via `uv` (`uv add trafilatura beautifulsoup4`).
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Adapters in `src/notebooklm/adapters/` may import `trafilatura` and `bs4`.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Robots.txt Policy Enforcement:** Crawl attempts on disallowed URLs or failing crawl delay checks must be rejected with `ValidationError` before network calls.
- **Boilerplate Stripping Quality:** Scraped HTML must strip navbars, footers, scripts, and advertisements, preserving core article text.
- **Malformed Feed Links:** RSS/Atom feed discovery must handle relative URLs and malformed `<link rel="alternate">` tags without crashing.
- **Timeout & Error Handling:** Headless page navigation timeouts must raise clean domain errors.

---

### Task 1: Add HTML Extraction Dependencies & Implement DOM Cleaner

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml)
- Create: [src/notebooklm/extractors/html_cleaner.py](../../../src/notebookbridge/extractors/html_cleaner.py)
- Create: [tests/features/12_html_cleaner.feature](../../../tests/features/12_html_cleaner.feature)
- Create: [tests/step_defs/test_12_html_cleaner.py](../../../tests/step_defs/test_12_html_cleaner.py)

**Interfaces:**
- Produces: `clean_html_to_markdown(raw_html: str, url: str = "") -> str` and `discover_rss_feeds(raw_html: str, base_url: str = "") -> list[str]`.

- [ ] **Step 1: Add `trafilatura` and `beautifulsoup4` dependencies via `uv`**

Run: `uv add trafilatura beautifulsoup4`
Expected: Dependencies added to [pyproject.toml](../../../pyproject.toml).

- [ ] **Step 2: Write failing BDD test feature for HTML cleaner & feed discovery**

Create [tests/features/12_html_cleaner.feature](../../../tests/features/12_html_cleaner.feature):
```gherkin
Feature: HTML Content Cleaning and RSS Feed Discovery
  Scenario: Extracting clean markdown text from raw HTML payload
    Given a raw HTML payload containing headers, article text, and footer ads
    When cleaning the HTML to markdown
    Then the resulting text should contain the article body and exclude header nav and ads

  Scenario: Auto-discovering RSS feed URLs from HTML head
    Given an HTML document with RSS and Atom link tags in the head
    When scanning for RSS feeds with base URL "https://example.com/blog/"
    Then it should return a list containing absolute feed URLs
```

- [ ] **Step 3: Implement step definitions in [tests/step_defs/test_12_html_cleaner.py](../../../tests/step_defs/test_12_html_cleaner.py)**

Create [tests/step_defs/test_12_html_cleaner.py](../../../tests/step_defs/test_12_html_cleaner.py).

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_12_html_cleaner.py`
Expected: FAIL (module `notebooklm.extractors.html_cleaner` not found)

- [ ] **Step 5: Implement `clean_html_to_markdown` and `discover_rss_feeds` in [src/notebooklm/extractors/html_cleaner.py](../../../src/notebookbridge/extractors/html_cleaner.py)**

Implement using `trafilatura` and `beautifulsoup4`.

- [ ] **Step 6: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock src/notebooklm/extractors/html_cleaner.py tests/features/12_html_cleaner.feature tests/step_defs/test_12_html_cleaner.py
git commit -m "feat(extractors): add HTML DOM cleaner and RSS feed discoverer"
```

---

### Task 2: Implement `DynamicWebScraper` Adapter

**Files:**
- Create: [src/notebooklm/adapters/dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py)
- Create: [tests/features/13_dynamic_scraper.feature](../../../tests/features/13_dynamic_scraper.feature)
- Create: [tests/step_defs/test_13_dynamic_scraper.py](../../../tests/step_defs/test_13_dynamic_scraper.py)

**Interfaces:**
- Consumes: `EthicalCrawlingPolicy` ([src/notebooklm/services/policy.py](../../../src/notebookbridge/services/policy.py)), `SourceDocument` ([src/notebooklm/domain/models.py](../../../src/notebookbridge/domain/models.py)), `clean_html_to_markdown` ([src/notebooklm/extractors/html_cleaner.py](../../../src/notebookbridge/extractors/html_cleaner.py))
- Produces: `DynamicWebScraper(policy: EthicalCrawlingPolicy | None = None, page_factory: Callable[[], Any] | None = None)` with `scrape_url(url: str) -> SourceDocument` and `discover_feeds(url: str) -> list[str]`.

- [ ] **Step 1: Write failing BDD feature for `DynamicWebScraper`**

Create [tests/features/13_dynamic_scraper.feature](../../../tests/features/13_dynamic_scraper.feature):
```gherkin
Feature: Dynamic Web Scraper with Ethical Crawl Policy
  Scenario: Scraping a web page allowed by ethical policy
    Given a DynamicWebScraper configured with an EthicalCrawlingPolicy and mock page
    When scraping URL "https://example.com/posts/article-1"
    Then it should return a SourceDocument containing cleaned article text

  Scenario: Rejecting invalid or disallowed URLs
    Given a DynamicWebScraper configured with an EthicalCrawlingPolicy
    When attempting to scrape invalid URL "ftp://invalid-url"
    Then a ValidationError should be raised
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_13_dynamic_scraper.py](../../../tests/step_defs/test_13_dynamic_scraper.py)**

Create [tests/step_defs/test_13_dynamic_scraper.py](../../../tests/step_defs/test_13_dynamic_scraper.py).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_13_dynamic_scraper.py`
Expected: FAIL (module `notebooklm.adapters.dynamic_scraper` not found)

- [ ] **Step 4: Implement `DynamicWebScraper` in [src/notebooklm/adapters/dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py)**

Implement `DynamicWebScraper` enforcing `policy.can_fetch(url)` and utilizing `clean_html_to_markdown`.

- [ ] **Step 5: Run full verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/dynamic_scraper.py tests/features/13_dynamic_scraper.feature tests/step_defs/test_13_dynamic_scraper.py
git commit -m "feat(adapters): implement DynamicWebScraper with ethical crawl policy enforcement"
```
