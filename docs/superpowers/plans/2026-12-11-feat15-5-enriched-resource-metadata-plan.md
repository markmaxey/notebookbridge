# Feature 15.5 Implementation Plan: Enriched Resource Metadata Retention & Header Injection

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Capture, retain, and format full resource origin metadata (scrape timestamps, creation/modification dates, location URLs/paths, format, duration) in `ContextMetadata` and inject a standard YAML frontmatter header block into consolidated Markdown documents.

**Architecture:** Extend frozen `ContextMetadata` in `src/notebookbridge/domain/models.py`, create a filesystem metadata extraction helper in `src/notebookbridge/utils/metadata.py`, and update `ConsolidationService._format_doc_markdown` in `src/notebookbridge/services/consolidation.py` to prepend YAML frontmatter metadata. Behavior is verified via BDD step definitions in `tests/step_defs/test_resource_metadata.py` targeting `tests/features/47_resource_metadata_retention.feature`.

**Tech Stack:** Python 3.11+, `dataclasses`, `datetime`, `pathlib`, `pytest`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-11-feat15-5-enriched-resource-metadata-design.md](../../specs/2026-12-11-feat15-5-enriched-resource-metadata-design.md)

## Global Constraints

- PEP 735 dependency groups and `uv` execution (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- Immutable frozen dataclasses for `ContextMetadata`.
- Standard document-relative GitHub Markdown file links across all documentation.
- 100% executable Gherkin BDD test coverage in `tests/step_defs/test_resource_metadata.py`.

## Review Focus

1. **Empty / Partial Metadata Fields:** Documents with missing optional metadata fields must omit those empty keys from the rendered YAML frontmatter header without throwing `AttributeError` or rendering `None` values.
2. **Missing Filesystem Metadata:** When a local file path does not exist or raises `OSError`, `extract_file_metadata` must return a valid `ContextMetadata` object fallback without crashing.
3. **YAML Formatting Escaping:** Titles or URLs containing quotes, colons, or special YAML characters must be quoted or sanitized in the YAML frontmatter block.
4. **Oversized Chunk Headers:** Splitting oversized documents must preserve the YAML frontmatter header in the first chunk while appending clear chunk title headers.
5. **Backwards Compatibility:** Existing `ContextMetadata` consumers creating instances without the new optional fields must continue to work seamlessly.

---

### Task 1: Domain Model Metadata Extension (`src/notebookbridge/domain/models.py`)

**Files:**
- Modify: `src/notebookbridge/domain/models.py`
- Test: `tests/test_domain_models_metadata.py`

**Interfaces:**
- Consumes: Existing `ContextMetadata` dataclass in `src/notebookbridge/domain/models.py`.
- Produces: Enhanced `ContextMetadata` with fields `scraped_at`, `creation_date`, `modification_date`, `resource_location`, `duration_seconds`, `file_format`.

- [ ] **Step 1: Write failing unit test for extended `ContextMetadata`**

```python
def test_context_metadata_extended_fields():
    meta = ContextMetadata(
        source_url="https://example.com/article",
        scraped_at="2026-12-11T12:00:00+00:00",
        creation_date="2026-01-15T08:30:00Z",
        modification_date="2026-01-16T10:00:00Z",
        resource_location="https://example.com/article",
        duration_seconds=120,
        file_format="text/html",
    )
    assert meta.scraped_at == "2026-12-11T12:00:00+00:00"
    assert meta.creation_date == "2026-01-15T08:30:00Z"
    assert meta.resource_location == "https://example.com/article"
    assert meta.duration_seconds == 120
    assert meta.file_format == "text/html"
```

- [ ] **Step 2: Run test to verify failure**

Run: `uv run pytest tests/test_domain_models_metadata.py -v`
Expected: FAIL with `TypeError: ContextMetadata got unexpected keyword argument 'scraped_at'`

- [ ] **Step 3: Update `ContextMetadata` in `src/notebookbridge/domain/models.py`**

Add frozen dataclass fields with default values:
```python
scraped_at: str = ""
creation_date: str = ""
modification_date: str = ""
resource_location: str = ""
duration_seconds: int = 0
file_format: str = ""
```
In `__post_init__`, if `not self.scraped_at`: default to `datetime.now(UTC).isoformat()`. If `not self.resource_location`: default to `self.source_url or self.filename`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_domain_models_metadata.py -v`
Expected: PASS

- [ ] **Step 5: Commit changes**

```bash
git add src/notebookbridge/domain/models.py tests/test_domain_models_metadata.py
git commit -m "feat(domain): extend ContextMetadata with origin metadata fields"
```

---

### Task 2: Filesystem Metadata Extraction Utility (`src/notebookbridge/utils/metadata.py`)

**Files:**
- Create: `src/notebookbridge/utils/metadata.py`
- Test: `tests/test_metadata_utils.py`

**Interfaces:**
- Consumes: `ContextMetadata` from `src/notebookbridge/domain/models.py`.
- Produces: `extract_file_metadata(path: Path | str) -> ContextMetadata`.

- [ ] **Step 1: Write failing unit test for `extract_file_metadata`**

```python
def test_extract_file_metadata_existing_file(tmp_path):
    test_file = tmp_path / "sample.txt"
    test_file.write_text("Hello World")
    meta = extract_file_metadata(test_file)
    assert meta.filename == "sample.txt"
    assert meta.file_size > 0
    assert meta.creation_date != ""
    assert meta.modification_date != ""
    assert meta.is_local is True
```

- [ ] **Step 2: Run test to verify failure**

Run: `uv run pytest tests/test_metadata_utils.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'notebookbridge.utils.metadata'`

- [ ] **Step 3: Implement `extract_file_metadata` in `src/notebookbridge/utils/metadata.py`**

Inspect `Path.stat()`, handling `OSError` cleanly. Populate `creation_date`, `modification_date`, `file_size`, `filename`, `resource_location` (as posix path), and `is_local=True`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_metadata_utils.py -v`
Expected: PASS

- [ ] **Step 5: Commit changes**

```bash
git add src/notebookbridge/utils/metadata.py tests/test_metadata_utils.py
git commit -m "feat(utils): add extract_file_metadata utility for filesystem resource metadata"
```

---

### Task 3: YAML Frontmatter Injection in Consolidation Service (`src/notebookbridge/services/consolidation.py`)

**Files:**
- Modify: `src/notebookbridge/services/consolidation.py:170-175`
- Test: `tests/test_consolidation_yaml_metadata.py`

**Interfaces:**
- Consumes: `SourceDocument` and `ContextMetadata` from `src/notebookbridge/domain/models.py`.
- Produces: Formatted Markdown string with YAML frontmatter header in `ConsolidationService._format_doc_markdown`.

- [ ] **Step 1: Write failing unit test for YAML frontmatter rendering**

```python
def test_consolidation_formats_yaml_frontmatter():
    meta = ContextMetadata(
        source_url="https://example.com/item",
        title="Sample Item",
        author="Jane Author",
        creation_date="2026-01-10",
        file_format="text/html",
    )
    doc = SourceDocument(id="doc1", title="Sample Item", content="Body text", metadata=meta)
    service = ConsolidationService()
    formatted = service._format_doc_markdown(doc)
    assert formatted.startswith("---\n")
    assert "title: Sample Item" in formatted
    assert "source_url: https://example.com/item" in formatted
    assert "author: Jane Author" in formatted
    assert "creation_date: 2026-01-10" in formatted
    assert "file_format: text/html" in formatted
    assert formatted.endswith("# Sample Item\n\nBody text")
```

- [ ] **Step 2: Run test to verify failure**

Run: `uv run pytest tests/test_consolidation_yaml_metadata.py -v`
Expected: FAIL with `AssertionError: assert False` (current format only outputs `# Title\n\nContent`)

- [ ] **Step 3: Update `_format_doc_markdown` in `src/notebookbridge/services/consolidation.py`**

Implement YAML frontmatter block builder:
```python
@staticmethod
def _format_doc_markdown(doc: SourceDocument) -> str:
    meta = doc.metadata
    yaml_lines = ["---"]
    yaml_lines.append(f"title: {doc.title or (meta.title if meta else '')}")
    if meta:
        if meta.resource_location or meta.source_url:
            yaml_lines.append(f"resource_location: {meta.resource_location or meta.source_url}")
        if meta.scraped_at:
            yaml_lines.append(f"scraped_at: {meta.scraped_at}")
        if meta.creation_date:
            yaml_lines.append(f"creation_date: {meta.creation_date}")
        if meta.modification_date:
            yaml_lines.append(f"modification_date: {meta.modification_date}")
        if meta.author:
            yaml_lines.append(f"author: {meta.author}")
        if meta.file_format:
            yaml_lines.append(f"file_format: {meta.file_format}")
    yaml_lines.append("---\n")
    header = "\n".join(yaml_lines)
    return f"{header}\n# {doc.title}\n\n{doc.content}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_consolidation_yaml_metadata.py -v`
Expected: PASS

- [ ] **Step 5: Commit changes**

```bash
git add src/notebookbridge/services/consolidation.py tests/test_consolidation_yaml_metadata.py
git commit -m "feat(consolidation): inject YAML frontmatter metadata header block"
```

---

### Task 4: Gherkin BDD Step Definitions & Quality Gate Verification

**Files:**
- Create: `tests/step_defs/test_resource_metadata.py`
- Test: `tests/features/47_resource_metadata_retention.feature`

**Interfaces:**
- Consumes: [tests/features/47_resource_metadata_retention.feature](../../../tests/features/47_resource_metadata_retention.feature).
- Produces: Executable `pytest-bdd` step definitions.

- [ ] **Step 1: Implement step definitions in `tests/step_defs/test_resource_metadata.py`**

Implement steps for:
- `Given a scraped web resource with URL "https://example.com/article" and creation date "2026-01-15"`
- `When ContextMetadata is populated during extraction`
- `Then it should record scraped_at timestamp, creation_date, modification_date, and resource location URL`
- `Given a SourceDocument with populated ContextMetadata including dates, author, and location`
- `When rendering the source document into Markdown format`
- `Then it should prepend a YAML frontmatter metadata header containing all metadata attributes`
- `Given a local file path "/tmp/documents/report.pdf" with filesystem timestamps`
- `When extracting file metadata for ContextMetadata`
- `Then it should populate creation_date and modification_date from filesystem metadata`

- [ ] **Step 2: Run BDD feature tests**

Run: `uv run pytest tests/step_defs/test_resource_metadata.py -v`
Expected: PASS (all 3 scenarios)

- [ ] **Step 3: Run full quality gates**

Run: `uv run pytest && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: All tests pass, type check passes, ruff passes.

- [ ] **Step 4: Commit step definitions and final checkpoint**

```bash
git add tests/step_defs/test_resource_metadata.py
git commit -m "test(bdd): add step definitions for Feature 15.5 resource metadata retention"
```
