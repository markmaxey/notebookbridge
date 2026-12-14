# Implementation Plan: Feature 20.3 Local Notebook Source Extractor & Offline Compaction Exporter

## 1. Plan Overview
Implement the `LocalNotebookExporter` service class in `[src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)`, step definitions for `[tests/features/58_local_notebook_source_extractor.feature](../../../tests/features/58_local_notebook_source_extractor.feature)` in `[tests/step_defs/test_50_notebook_compaction.py](../../../tests/step_defs/test_50_notebook_compaction.py)`, and CLI subcommand `extract-notebook` in `[src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)` per specification `[docs/specs/58_local_notebook_source_extractor.md](../../specs/58_local_notebook_source_extractor.md)`.

---

## 2. Proposed Changes & Implementation Tasks

### Task 1: Step Definitions for Feature 58 Gherkin Scenarios
- Update `[tests/step_defs/test_50_notebook_compaction.py](../../../tests/step_defs/test_50_notebook_compaction.py)`:
  - Bind `scenarios("../features/58_local_notebook_source_extractor.feature")`.
  - Add Given/When/Then step definitions for:
    1. `Scenario: Extracting all notebook sources to local disk Markdown files with YAML frontmatter`
    2. `Scenario: Exporting notebook sources with inline paragraph deduplication and compaction`
    3. `Scenario: Handling missing or empty notebook during local source extraction`

### Task 2: Service Implementation (`LocalNotebookExporter`)
- Add `LocalNotebookExporter` to `[src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)`:
  - Constructor `__init__(compaction_engine=None, target_provider=None)`
  - `format_yaml_frontmatter(doc: SourceDocument) -> str` formatting standard YAML frontmatter blocks (`--- ... ---`).
  - `extract_notebook_sources(notebook_name_or_id: str, output_dir: Path | str, compact: bool = False, max_words: int | None = None, sources: Sequence[SourceDocument] | None = None) -> list[Path]`:
    - Handles fetching/registering sources.
    - Raises `ValidationError` if notebook contains no sources.
    - Processes sources (uncompacted or compacted via `SingleNotebookCompactionEngine`) and writes Markdown files with YAML frontmatter to `output_dir`.

### Task 3: CLI Subcommand `extract-notebook`
- Update `[src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)`:
  - Add `extract-notebook` subcommand to `build_parser()`.
  - Arguments: `--notebook` / `--notebook-name`, `--output-dir`, `--compact`, `--max-words`.
  - Implement handler `handle_extract_notebook(args: argparse.Namespace) -> int`.
  - Register in `COMMAND_HANDLERS`.

---

## 3. Verification & Quality Gates
- `uv run pytest`
- `uv run ty check`
- `uv run ruff check . && uv run ruff format --check .`
