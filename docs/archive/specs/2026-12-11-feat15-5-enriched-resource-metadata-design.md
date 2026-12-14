# Feature 15.5 Design Spec: Enriched Resource Metadata Retention & Header Injection

## Intent & Purpose
To preserve complete resource origin lineage across all scraped web articles, local files, emails, and media items, `ContextMetadata` must systematically record scrape timestamps (`scraped_at`), creation/modification dates, origin URLs or filesystem paths (`resource_location`), duration, and format attributes. During document consolidation, this metadata is rendered as a clean YAML frontmatter header block at the top of every generated Markdown source.

---

## Requirements & Scope

### 1. Pure Domain Model Enhancement (`ContextMetadata` in `src/notebookbridge/domain/models.py`)
Extend `ContextMetadata` with frozen dataclass fields:
- `scraped_at: str = ""` (Defaults to `datetime.now(UTC).isoformat()`)
- `creation_date: str = ""` (ISO 8601 string or date string)
- `modification_date: str = ""` (ISO 8601 string or date string)
- `resource_location: str = ""` (Full origin URL or absolute file path)
- `duration_seconds: int = 0` (Media duration in seconds)
- `file_format: str = ""` (MIME type or file extension e.g., `.pdf`, `text/html`, `audio/mp3`)

Post-initialization logic will ensure `resource_location` defaults to `source_url` or `filename` if not explicitly set, and `scraped_at` defaults to UTC timestamp if empty.

### 2. Standardized YAML Frontmatter Header Injection (`ConsolidationService` in `src/notebookbridge/services/consolidation.py`)
Update `ConsolidationService._format_doc_markdown(doc: SourceDocument) -> str`:
Render a structured YAML frontmatter block (`--- ... ---`) containing non-empty metadata fields before the `# Title` heading:

```markdown
---
title: "Article Title"
resource_location: "https://example.com/article"
scraped_at: "2026-12-11T12:00:00+00:00"
creation_date: "2026-01-15T08:30:00Z"
modification_date: "2026-01-16T10:00:00Z"
author: "John Doe"
file_format: "text/html"
---

# Article Title

Article body text content goes here...
```

### 3. Filesystem & Web Metadata Helper (`src/notebookbridge/utils/metadata.py`)
Provide a helper function `extract_file_metadata(path: Path | str) -> ContextMetadata` that reads filesystem `st_ctime` and `st_mtime` to populate `creation_date`, `modification_date`, `file_format`, `file_size`, and `resource_location` automatically for local document parsers.

---

## Approaches Considered

1. **Approach A: Integrated YAML Frontmatter Block (Selected)**
   - *Pros:* Standardized Markdown schema natively indexed by NotebookLM, Obsidian, AnythingLLM, and vector search systems.
   - *Cons:* Adds a few extra lines of structured metadata to consolidated Markdown files.
2. **Approach B: Plain Text Bullet List Below Title**
   - *Pros:* Human-readable inline.
   - *Cons:* Mixes metadata into the main document body text.
3. **Approach C: HTML Comment Block**
   - *Pros:* Hidden when rendered in basic Markdown viewers.
   - *Cons:* Harder for LLMs to extract reliably.

---

## Verification & Quality Gates
- `uv run pytest tests/features/47_resource_metadata_retention.feature`
- `uv run ty check`
- `uv run ruff check . && uv run ruff format --check .`
- `validate-mermaid docs/architecture/*.md`
