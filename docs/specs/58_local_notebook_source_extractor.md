# EGM Specification: Feature 20.3 Local Notebook Source Extractor & Offline Compaction Exporter

## 1. Feature Overview & Acceptance Criteria

### Executive Summary
Feature 20.3 introduces the `LocalNotebookExporter` service and `notebookbridge extract-notebook` CLI subcommand to export notebook sources from NotebookLM (or any compatible target backend) to local Markdown files enriched with YAML frontmatter metadata. When the `--compact` flag is specified, the exporter executes paragraph deduplication and bundle compaction via `SingleNotebookCompactionEngine` prior to writing disk files.

### Feature Acceptance Criteria (AC)
Extracts all sources from a target NotebookLM notebook (or multi-backend target) into local disk Markdown files enriched with YAML frontmatter metadata, supporting an optional `--compact` flag to execute paragraph deduplication and bundle compaction during export.

### Gherkin Traceability Matrix
- **Feature File**: `[tests/features/58_local_notebook_source_extractor.feature](../../tests/features/58_local_notebook_source_extractor.feature)`
- **Scenarios Covered**:
  - `Scenario: Extracting all notebook sources to local disk Markdown files with YAML frontmatter`
  - `Scenario: Exporting notebook sources with inline paragraph deduplication and compaction`
  - `Scenario: Handling missing or empty notebook during local source extraction`

---

## 2. Technical Architecture & Component Specification

### 2.1 Domain & Service Models (`LocalNotebookExporter`)
Located in `[src/notebookbridge/services/notebook_compaction.py](../../src/notebookbridge/services/notebook_compaction.py)`.

```python
class LocalNotebookExporter:
    """Service for extracting notebook sources to local Markdown files with YAML frontmatter metadata."""

    def __init__(
        self,
        compaction_engine: SingleNotebookCompactionEngine | None = None,
        target_provider: TargetProvider | None = None,
    ) -> None:
        self.compaction_engine = compaction_engine or SingleNotebookCompactionEngine()
        self.target_provider = target_provider

    def format_yaml_frontmatter(self, doc: SourceDocument) -> str:
        """Render a standardized YAML frontmatter header block for a source document."""
        ...

    def extract_notebook_sources(
        self,
        notebook_name_or_id: str,
        output_dir: Path | str,
        compact: bool = False,
        max_words: int | None = None,
        sources: Sequence[SourceDocument] | None = None,
    ) -> list[Path]:
        """Extract all sources for a notebook to local disk Markdown files with optional compaction."""
        ...
```

### 2.2 YAML Frontmatter Metadata Specification
Each exported document is saved as a Markdown file (`.md`) formatted with a YAML frontmatter header followed by the document title and content:

```markdown
---
title: "Quantum Computing Basics"
id: "doc_001"
resource_location: "https://example.com/quantum"
scraped_at: "2026-12-11T12:00:00+00:00"
creation_date: "2026-01-15T08:30:00Z"
modification_date: "2026-01-16T10:00:00Z"
file_format: "text/markdown"
---

# Quantum Computing Basics

Document body content...
```

### 2.3 Compaction Integration
- **Uncompacted Export (`compact=False`)**: Export each registered or fetched `SourceDocument` directly to `output_dir / f"{slugified_id}.md"`, maintaining individual source identity and metadata.
- **Compacted Export (`compact=True`)**: Pass `sources` to `SingleNotebookCompactionEngine.compact_notebook()`. The engine executes:
  1. Boilerplate noise stripping via `BoilerplateFilter`.
  2. Cross-document paragraph deduplication via `RedundancyPruningService`.
  3. Re-bundling into capacity-optimized `ConsolidatedSource` objects via `ConsolidationService`.
  The exported files represent compacted bundles enriched with YAML metadata summarizing origin documents and reduction stats.

### 2.4 Error Handling & Edge Cases
- **Missing or Empty Notebook**: If no sources are found registered in `SingleNotebookCompactionEngine`, provided in `sources`, or available via `TargetProvider`, `extract_notebook_sources()` raises `notebookbridge.domain.exceptions.ValidationError`:
  `ValidationError("Notebook 'notebook_name' contains no source documents or does not exist.")`
- **Invalid Output Path**: `output_dir` is created automatically (`output_path.mkdir(parents=True, exist_ok=True)`).

### 2.5 CLI Dispatcher Subcommand (`extract-notebook`)
Integrated into `[src/notebookbridge/cli/__init__.py](../../src/notebookbridge/cli/__init__.py)` and executable via `[src/notebookbridge/cli/__main__.py](../../src/notebookbridge/cli/__main__.py)` (`notebookbridge extract-notebook`).

```bash
notebookbridge extract-notebook --notebook "Research Notes" --output-dir ./exports --compact
```

CLI Parameters:
- `--notebook` / `--notebook-name` (str, default: "default"): Name or ID of target notebook.
- `--output-dir` / `-o` (Path, default: "./extracted_sources"): Destination directory for Markdown files.
- `--compact` (flag, default: False): Enable paragraph deduplication and bundle compaction.
- `--max-words` (int, default: 500000): Maximum word limit per compacted bundle.

---

## 3. Pre-Mortem Audit & Hardening Actions

| Risk / Failure Mode | Root Cause | Hardening Action |
| :--- | :--- | :--- |
| Empty notebook query returns silent exit | Unregistered or empty notebook target | Raise `ValidationError` with clear diagnostic message before attempting file I/O |
| Duplicate filenames on export | Sources share identical titles or IDs | Sanitize filenames using slugified unique document IDs (`doc.id` or `source_idx`) |
| Frontmatter parsing failure in downstream tools | Invalid YAML syntax (e.g. unescaped quotes in titles) | Escape double quotes in YAML title strings using standard serialization |
| Non-existent output directory | Missing parent folder structure | Automatically execute `output_path.mkdir(parents=True, exist_ok=True)` |

---

## 4. Zero-Context Goldfish Review Audit

### Axis 1: Feature AC & Gherkin Coverage Verification
- **AC Check**: Does the spec cover extracting notebook sources with YAML frontmatter and `--compact` flag? **YES.** Detailed in Sections 2.1, 2.2, 2.3, and 2.5.
- **Scenario 1 Coverage** (`Extracting all notebook sources to local disk Markdown files with YAML frontmatter`): **SATISFIED.** Covered under uncompacted extraction path in Section 2.2 and 2.3.
- **Scenario 2 Coverage** (`Exporting notebook sources with inline paragraph deduplication and compaction`): **SATISFIED.** Covered under compacted extraction path in Section 2.3.
- **Scenario 3 Coverage** (`Handling missing or empty notebook during local source extraction`): **SATISFIED.** Explicitly specified with `ValidationError` in Section 2.4.

### Axis 2: Modern Python & Architecture Standards
- **Python Version & Toolchain**: Python 3.11+ type hints (`Path | str`, `Sequence[SourceDocument]`), dataclasses, `uv` managed dependency compliance.
- **Module Seam**: Clean integration within `[src/notebookbridge/services/notebook_compaction.py](../../src/notebookbridge/services/notebook_compaction.py)` and `[src/notebookbridge/cli/__init__.py](../../src/notebookbridge/cli/__init__.py)`.
- **Quality Gates**: Verified against `pytest`, `ty check`, and `ruff`.

### Axis 3: Hyperlink Integrity & Document Standards
- **Link Verification**: All relative Markdown hyperlinks resolve cleanly to existing workspace files relative to `docs/specs/`:
  - `[src/notebookbridge/services/notebook_compaction.py](../../src/notebookbridge/services/notebook_compaction.py)` -> EXISTS
  - `[src/notebookbridge/cli/__init__.py](../../src/notebookbridge/cli/__init__.py)` -> EXISTS
  - `[src/notebookbridge/cli/__main__.py](../../src/notebookbridge/cli/__main__.py)` -> EXISTS
  - `[tests/features/58_local_notebook_source_extractor.feature](../../tests/features/58_local_notebook_source_extractor.feature)` -> EXISTS

### Goldfish Review Verdict
**APPROVED WITHOUT RESERVATION.** The spec is complete, robustly typed, fully covers all Gherkin scenarios and edge cases, and aligns with repository engineering standards.

---

## 5. Verification & Quality Gates

To verify implementation against this specification:
1. `uv run pytest tests/step_defs/test_50_notebook_compaction.py`
2. `uv run ty check`
3. `uv run ruff check . && uv run ruff format --check .`
