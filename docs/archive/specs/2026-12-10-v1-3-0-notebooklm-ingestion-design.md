# NotebookLM v1.3.0 Optimal Ingestion & Source Preparation Technical Specification

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this technical spec task-by-task. All test suites MUST strictly adhere to the project-wide Behavior-Driven Development (BDD) standard using executable Gherkin `.feature` files (`tests/features/`) and `pytest-bdd` step definitions (`tests/step_defs/`).

**Target Release:** NotebookLM v1.3.0
**Date:** 2026-12-10
**Status:** Approved Architectural Design Specification
**ADR Reference:** [docs/adr/0001-notebooklm-ingestion-architecture.md](../../adr/0001-notebooklm-ingestion-architecture.md) & [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 1. Executive Summary & Intent (The "Why")

The primary purpose of NotebookLM Ingest is to **optimally prepare, clean, deduplicate, format, and upload external knowledge sources into Google NotebookLM**.

Google NotebookLM provides industry-leading AI synthesis, grounded Q&A, and audio overview features powered by Gemini. However, NotebookLM enforces strict capacity boundaries:
- **Maximum 50 sources** per notebook.
- **Maximum ~500,000 words** (or ~200MB) per consolidated source file.

To maximize NotebookLM's utility, the ingestion engine must ensure that every uploaded source contains 100% high-density, noise-free knowledge text, with zero duplicates, zero web layout clutter, and maximum capacity utilization per source slot.

NotebookLM v1.3.0 refocuses the platform exclusively on **Ingestion Excellence**, discarding local LLM and local vector database scope creep in favor of three core domain services:
1. **Automated Web Boilerplate & Noise Scrubber (`BoilerplateFilter`)**
2. **Cross-Run Source Deduplication Engine (`DeduplicationService`)**
3. **Smart Notebook Bundle & Capacity Optimizer (`BundleOptimizer`)**

---

## 2. NotebookLM Constraints & Capacity Boundaries

| Boundary | Limit | System Rule |
| :--- | :--- | :--- |
| **Notebook Source Quota** | Max 50 sources | Multi-document bundling combines smaller articles/chapters into consolidated Markdown files to avoid exceeding 50 sources. |
| **Source Word Count** | ~500,000 words / file | Bundles pack up to 450,000 words per file with a safety buffer, without splitting individual document boundaries. |
| **Source Noise Tolerance** | Zero HTML/Ad clutter | Web pages are cleaned to remove headers, sidebars, cookie banners, ad scripts, and navigation links prior to bundling. |
| **Content Uniqueness** | Zero duplicate content | Duplicate web clips, repeated RSS articles, or re-downloaded documents are identified and skipped before sync. |

---

## 3. Domain-Driven Design (DDD) Module Architecture

```
src/notebooklm/
├── extractors/
│   └── boilerplate_filter.py  # BoilerplateFilter: Strips HTML clutter, navbars, and ads
├── services/
│   ├── deduplication_service.py # DeduplicationService: SHA-256 & canonical URL deduplication
│   └── bundle_optimizer.py     # BundleOptimizer: Optimal source grouping up to 500k words
```

### Component Details

#### 1. `BoilerplateFilter` ([src/notebooklm/extractors/boilerplate_filter.py](../../../src/notebookbridge/extractors/boilerplate_filter.py))
- **Responsibility:** Parses raw HTML extracted from web pages, blogs, and RSS feeds; identifies and strips main-content noise (navigation menus, cookie banners, sidebar widgets, footer links, inline scripts).
- **Public Interface:**
  ```python
  class BoilerplateFilter:
      def clean_html(self, raw_html: str, url: str | None = None) -> str:
          """Returns cleaned Markdown text stripped of boilerplate layout clutter."""
  ```

#### 2. `DeduplicationService` ([src/notebooklm/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py))
- **Responsibility:** Maintains content fingerprints (SHA-256 payload hash, normalized canonical URL, title similarity) against `state.json`. Identifies duplicate documents across multiple ingestion runs and marks them as redundant.
- **Public Interface:**
  ```python
  class DeduplicationService:
      def is_duplicate(self, source: SourceDocument, state: IngestionState) -> bool:
          """Checks if the document payload or canonical URL has already been ingested."""
  ```

#### 3. `BundleOptimizer` ([src/notebooklm/services/bundle_optimizer.py](../../../src/notebookbridge/services/bundle_optimizer.py))
- **Responsibility:** Groups un-bundled `SourceDocument` entities into `ConsolidatedSource` aggregates up to ~450,000 words per bundle. Enforces logical document boundaries (never splits a single article/chapter mid-file) while maximizing source density across NotebookLM's 50-source slot quota.
- **Public Interface:**
  ```python
  class BundleOptimizer:
      def create_optimal_bundles(
          self, documents: list[SourceDocument], max_words_per_bundle: int = 450000
      ) -> list[ConsolidatedSource]:
          """Packages documents into optimal consolidated Markdown files."""
  ```

---

## 4. Behavior-Driven Development (BDD) Test Plan

All features will be tested using executable Gherkin `.feature` files (`tests/features/`) and matching `pytest-bdd` step definitions (`tests/step_defs/`).

### Feature 42: [tests/features/42_boilerplate_filter.feature](../../../tests/features/42_boilerplate_filter.feature)
```gherkin
Feature: Automated Web Boilerplate & Noise Scrubber
  Scenario: Stripping web page layout clutter and preserving core content
    Given a raw web HTML string containing navigation menus, cookie consent banners, and article text
    When the BoilerplateFilter cleans the HTML payload
    Then the resulting text should contain the core article paragraphs
    And the navigation menus, cookie banners, and script tags should be completely removed
```

### Feature 43: [tests/features/43_deduplication_service.feature](../../../tests/features/43_deduplication_service.feature)
```gherkin
Feature: Cross-Run Source Content Deduplication
  Scenario: Detecting duplicate documents across ingestion runs
    Given an IngestionState recording previously ingested payload hashes
    And a new SourceDocument with matching payload hash
    When the DeduplicationService checks the new document
    Then the document should be flagged as a duplicate and excluded from sync
```

### Feature 44: [tests/features/44_bundle_optimizer.feature](../../../tests/features/44_bundle_optimizer.feature)
```gherkin
Feature: Smart Notebook Bundle & Capacity Optimizer
  Scenario: Packaging multiple small documents into optimal capacity bundles
    Given a list of 10 individual Markdown source documents totaling 100,000 words
    When the BundleOptimizer generates consolidated sources with a 500,000-word limit
    Then all 10 documents should be packaged into a single consolidated source bundle
    And no individual document boundary should be split across files
```

---

## 5. Verification & Quality Gates

Before completing implementation, all quality gates must pass:
1. `uv run pytest` (100% test pass across all BDD step definitions)
2. `uv run ty check` (0 type errors)
3. `uv run ruff check .` && `uv run ruff format --check .` (0 lint/formatting errors)
