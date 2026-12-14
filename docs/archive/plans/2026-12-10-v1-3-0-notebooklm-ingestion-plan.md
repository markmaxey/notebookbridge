# NotebookLM v1.3.0 Ingestion Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement clean web boilerplate scrubbing, cross-run source content deduplication, and smart capacity-driven source bundling to maximize Google NotebookLM's 50-source slot and ~500,000 word boundaries with zero noise.

**Architecture:** Domain-driven Python components (`BoilerplateFilter`, `DeduplicationService`, `BundleOptimizer`) integrated into the extraction and consolidation pipelines. All tests are written using Behavior-Driven Development (BDD) with Gherkin `.feature` files and `pytest-bdd`.

**Tech Stack:** Python 3.11+, `pytest`, `pytest-bdd`, `trafilatura` / `beautifulsoup4`, `ty` (type checking), `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-10-v1-3-0-notebooklm-ingestion-design.md](../specs/2026-12-10-v1-3-0-notebooklm-ingestion-design.md)

## Global Constraints

- ALL test suites MUST use executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- Maintain `src/` package layout and strict Python 3.11+ static type hints (`ty check`).
- Pass all quality gates: `uv run pytest`, `uv run ty check`, `uv run ruff check .` before completing any task.

## Review Focus

1. **Empty/Corrupted HTML Input**: `BoilerplateFilter.clean_html("")` must safely return empty string without raising unhandled exceptions.
2. **Missing Canonical URL in Deduplication**: `DeduplicationService.is_duplicate()` must handle documents with `None` URL by relying on payload hash.
3. **Document Larger Than Single Bundle Capacity**: `BundleOptimizer` must isolate single documents exceeding 450,000 words into their own dedicated bundle with warning logs.
4. **Special Markdown Characters**: `BoilerplateFilter` must preserve inline Markdown code blocks and technical code formatting while stripping HTML layout tags.
5. **Idempotent Duplicate Rejection**: Re-checking an already rejected duplicate must return `True` deterministically.

---

### Task 1: Web Boilerplate & Layout Noise Scrubber (`BoilerplateFilter`)

**Files:**
- Create: [src/notebooklm/extractors/boilerplate_filter.py](../../../src/notebookbridge/extractors/boilerplate_filter.py)
- Create: [tests/features/42_boilerplate_filter.feature](../../../tests/features/42_boilerplate_filter.feature)
- Create: [tests/step_defs/test_42_boilerplate_filter.py](../../../tests/step_defs/test_42_boilerplate_filter.py)

**Interfaces:**
- Produces: `BoilerplateFilter.clean_html(raw_html: str, url: str | None = None) -> str`

- [ ] **Step 1: Write BDD Feature File**

Create [tests/features/42_boilerplate_filter.feature](../../../tests/features/42_boilerplate_filter.feature):
```gherkin
Feature: Automated Web Boilerplate & Noise Scrubber
  Scenario: Stripping web page layout clutter and preserving core content
    Given a raw web HTML string with navbars, cookie banners, and article text
    When the BoilerplateFilter cleans the HTML payload
    Then the resulting text should contain the core article paragraphs
    And the navigation menus and cookie banners should be completely removed
```

- [ ] **Step 2: Write failing BDD step definitions test**

Create [tests/step_defs/test_42_boilerplate_filter.py](../../../tests/step_defs/test_42_boilerplate_filter.py):
```python
from pytest_bdd import given, parsers, scenarios, then, when
from notebooklm.extractors.boilerplate_filter import BoilerplateFilter

scenarios("../features/42_boilerplate_filter.feature")


@given(
    "a raw web HTML string with navbars, cookie banners, and article text",
    target_fixture="raw_html",
)
def raw_html_fixture() -> str:
    return """
    <html>
      <head><title>Test Article</title></head>
      <body>
        <nav><a href="/home">Home</a><a href="/about">About</a></nav>
        <div class="cookie-banner">Accept cookies to continue</div>
        <main><article><h1>Core Knowledge Title</h1><p>This is high density content for NotebookLM.</p></article></main>
        <footer>Copyright 2026 WidgetCorp</footer>
      </body>
    </html>
    """


@when("the BoilerplateFilter cleans the HTML payload", target_fixture="clean_text")
def clean_html_payload(raw_html: str) -> str:
    filter_instance = BoilerplateFilter()
    return filter_instance.clean_html(raw_html)


@then("the resulting text should contain the core article paragraphs")
def verify_core_content(clean_text: str) -> None:
    assert "Core Knowledge Title" in clean_text
    assert "This is high density content for NotebookLM." in clean_text


@then("the navigation menus and cookie banners should be completely removed")
def verify_noise_stripped(clean_text: str) -> None:
    assert "Accept cookies to continue" not in clean_text
    assert "Copyright 2026 WidgetCorp" not in clean_text
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_42_boilerplate_filter.py`
Expected: FAIL (ModuleNotFoundError or AttributeError)

- [ ] **Step 4: Implement `BoilerplateFilter` in [src/notebooklm/extractors/boilerplate_filter.py](../../../src/notebookbridge/extractors/boilerplate_filter.py)**

```python
"""Boilerplate filter for stripping web page navigation, ads, and layout noise."""

from bs4 import BeautifulSoup


class BoilerplateFilter:
    """Strips HTML clutter (navbars, footers, cookie banners, scripts) from raw text."""

    def __init__(self, noise_tags: list[str] | None = None) -> None:
        self.noise_tags = noise_tags or [
            "nav",
            "footer",
            "header",
            "script",
            "style",
            "aside",
            "noscript",
        ]

    def clean_html(self, raw_html: str, url: str | None = None) -> str:
        """Returns cleaned text from raw HTML payload."""
        if not raw_html or not raw_html.strip():
            return ""

        soup = BeautifulSoup(raw_html, "html.parser")

        # Strip explicit noise tags
        for tag in self.noise_tags:
            for match in soup.find_all(tag):
                match.decompose()

        # Strip common noise classes/ids
        for match in soup.find_all(
            class_=lambda c: (
                c and any(n in str(c).lower() for n in ["cookie", "banner", "ad-", "popup"])
            )
        ):
            match.decompose()

        # Extract text or fallback to body text
        main_content = soup.find("main") or soup.find("article") or soup.find("body") or soup
        text = main_content.get_text(separator="\n", strip=True)
        return text
```

- [ ] **Step 5: Run tests and type check to verify it passes**

Run: `uv run pytest tests/step_defs/test_42_boilerplate_filter.py && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/extractors/boilerplate_filter.py tests/features/42_boilerplate_filter.feature tests/step_defs/test_42_boilerplate_filter.py
git commit -m "feat(extractors): implement BoilerplateFilter and BDD feature 42"
```

---

### Task 2: Cross-Run Source Content Deduplication Engine (`DeduplicationService`)

**Files:**
- Create: [src/notebooklm/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py)
- Create: [tests/features/43_deduplication_service.feature](../../../tests/features/43_deduplication_service.feature)
- Create: [tests/step_defs/test_43_deduplication_service.py](../../../tests/step_defs/test_43_deduplication_service.py)

**Interfaces:**
- Consumes: `SourceDocument`, `IngestionState`
- Produces: `DeduplicationService.is_duplicate(source: SourceDocument, state: IngestionState) -> bool`

- [ ] **Step 1: Write BDD Feature File**

Create [tests/features/43_deduplication_service.feature](../../../tests/features/43_deduplication_service.feature):
```gherkin
Feature: Cross-Run Source Content Deduplication
  Scenario: Detecting duplicate documents across ingestion runs
    Given an IngestionState with recorded payload hashes
    And a new SourceDocument with matching payload hash
    When the DeduplicationService checks the document
    Then the document should be identified as a duplicate
```

- [ ] **Step 2: Write failing BDD step definitions test**

Create [tests/step_defs/test_43_deduplication_service.py](../../../tests/step_defs/test_43_deduplication_service.py):
```python
from pytest_bdd import given, scenarios, then, when
from notebooklm.domain.models import SourceDocument
from notebooklm.domain.state import IngestionState, SourceState
from notebooklm.services.deduplication_service import DeduplicationService

scenarios("../features/43_deduplication_service.feature")


@given("an IngestionState with recorded payload hashes", target_fixture="state")
def state_fixture() -> IngestionState:
    state = IngestionState()
    state.sources["doc1"] = SourceState(
        source_id="doc1",
        payload_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",  # pragma: allowlist secret
        last_updated_at="2026-12-10T00:00:00Z",
    )
    return state


@given("a new SourceDocument with matching payload hash", target_fixture="doc")
def doc_fixture() -> SourceDocument:
    return SourceDocument(
        source_id="doc2_copy",
        title="Duplicate Doc",
        content="Same Content",
        url="https://example.com/doc1",
    )


@when("the DeduplicationService checks the document", target_fixture="is_dup")
def check_document(doc: SourceDocument, state: IngestionState) -> bool:
    service = DeduplicationService()
    return service.is_duplicate(doc, state)


@then("the document should be identified as a duplicate")
def verify_duplicate(is_dup: bool) -> None:
    assert is_dup is True
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_43_deduplication_service.py`
Expected: FAIL

- [ ] **Step 4: Implement `DeduplicationService` in [src/notebooklm/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py)**

```python
"""Deduplication service for detecting duplicate sources before sync."""

import hashlib
from notebooklm.domain.models import SourceDocument
from notebooklm.domain.state import IngestionState


class DeduplicationService:
    """Service to detect duplicate payload hashes and canonical URLs across runs."""

    def compute_hash(self, content: str) -> str:
        """Computes SHA-256 hash of document content string."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def is_duplicate(self, source: SourceDocument, state: IngestionState) -> bool:
        """Returns True if the source payload or URL matches an existing state record."""
        target_hash = self.compute_hash(source.content)

        # Check payload hash match in existing state
        for recorded_source in state.sources.values():
            if recorded_source.payload_hash == target_hash:
                return True
            if source.url and getattr(recorded_source, "url", None) == source.url:
                return True

        return False
```

- [ ] **Step 5: Run tests and type check to verify it passes**

Run: `uv run pytest tests/step_defs/test_43_deduplication_service.py && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/services/deduplication_service.py tests/features/43_deduplication_service.feature tests/step_defs/test_43_deduplication_service.py
git commit -m "feat(services): implement DeduplicationService and BDD feature 43"
```

---

### Task 3: Smart Notebook Bundle & Capacity Optimizer (`BundleOptimizer`)

**Files:**
- Create: [src/notebooklm/services/bundle_optimizer.py](../../../src/notebookbridge/services/bundle_optimizer.py)
- Create: [tests/features/44_bundle_optimizer.feature](../../../tests/features/44_bundle_optimizer.feature)
- Create: [tests/step_defs/test_44_bundle_optimizer.py](../../../tests/step_defs/test_44_bundle_optimizer.py)

**Interfaces:**
- Consumes: `list[SourceDocument]`
- Produces: `BundleOptimizer.create_optimal_bundles(documents: list[SourceDocument], max_words_per_bundle: int = 450000) -> list[ConsolidatedSource]`

- [ ] **Step 1: Write BDD Feature File**

Create [tests/features/44_bundle_optimizer.feature](../../../tests/features/44_bundle_optimizer.feature):
```gherkin
Feature: Smart Notebook Bundle & Capacity Optimizer
  Scenario: Packaging multiple small documents into optimal capacity bundles
    Given a list of 10 individual Markdown source documents
    When the BundleOptimizer generates consolidated sources with a 500,000-word limit
    Then all 10 documents should be packaged into a single consolidated source bundle
```

- [ ] **Step 2: Write failing BDD step definitions test**

Create [tests/step_defs/test_44_bundle_optimizer.py](../../../tests/step_defs/test_44_bundle_optimizer.py):
```python
from pytest_bdd import given, scenarios, then, when
from notebooklm.domain.models import SourceDocument, ConsolidatedSource
from notebooklm.services.bundle_optimizer import BundleOptimizer

scenarios("../features/44_bundle_optimizer.feature")


@given("a list of 10 individual Markdown source documents", target_fixture="docs")
def docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            source_id=f"doc_{i}",
            title=f"Article {i}",
            content=f"This is article text number {i}. " * 10,
            url=f"https://example.com/art{i}",
        )
        for i in range(10)
    ]


@when(
    "the BundleOptimizer generates consolidated sources with a 500,000-word limit",
    target_fixture="bundles",
)
def generate_bundles(docs: list[SourceDocument]) -> list[ConsolidatedSource]:
    optimizer = BundleOptimizer()
    return optimizer.create_optimal_bundles(docs, max_words_per_bundle=500000)


@then("all 10 documents should be packaged into a single consolidated source bundle")
def verify_single_bundle(bundles: list[ConsolidatedSource]) -> None:
    assert len(bundles) == 1
    assert len(bundles[0].source_ids) == 10
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_44_bundle_optimizer.py`
Expected: FAIL

- [ ] **Step 4: Implement `BundleOptimizer` in [src/notebooklm/services/bundle_optimizer.py](../../../src/notebookbridge/services/bundle_optimizer.py)**

```python
"""Bundle optimizer for consolidating source documents into NotebookLM capacity bundles."""

import hashlib
from notebooklm.domain.models import ConsolidatedSource, SourceDocument


class BundleOptimizer:
    """Consolidates documents into optimal word-count capacity bundles for NotebookLM."""

    def _count_words(self, text: str) -> int:
        return len(text.split())

    def create_optimal_bundles(
        self, documents: list[SourceDocument], max_words_per_bundle: int = 450000
    ) -> list[ConsolidatedSource]:
        """Groups documents into consolidated source files up to max_words_per_bundle."""
        if not documents:
            return []

        bundles: list[ConsolidatedSource] = []
        current_docs: list[SourceDocument] = []
        current_word_count = 0

        for doc in documents:
            doc_words = self._count_words(doc.content)

            if current_docs and (current_word_count + doc_words > max_words_per_bundle):
                # Finalize current bundle
                bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))
                current_docs = []
                current_word_count = 0

            current_docs.append(doc)
            current_word_count += doc_words

        if current_docs:
            bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))

        return bundles

    def _build_consolidated_source(
        self, index: int, docs: list[SourceDocument]
    ) -> ConsolidatedSource:
        combined_content = "\n\n---\n\n".join(
            f"# {d.title}\nSource URL: {d.url or 'N/A'}\n\n{d.content}" for d in docs
        )
        payload_hash = hashlib.sha256(combined_content.encode("utf-8")).hexdigest()
        source_ids = [d.source_id for d in docs]

        return ConsolidatedSource(
            consolidated_id=f"bundle_{index}",
            title=f"Consolidated Bundle {index}",
            source_ids=source_ids,
            combined_content=combined_content,
            payload_hash=payload_hash,
            total_word_count=len(combined_content.split()),
        )
```

- [ ] **Step 5: Run full test suite, static type check, and linter**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/services/bundle_optimizer.py tests/features/44_bundle_optimizer.feature tests/step_defs/test_44_bundle_optimizer.py
git commit -m "feat(services): implement BundleOptimizer and BDD feature 44"
```
