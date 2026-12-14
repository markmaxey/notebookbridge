# Layer 2.2: Obsidian Vault Compatible Exporter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `ObsidianExporter` in [src/notebooklm/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) to format and export domain entities (`SourceDocument` and `ConsolidatedSource`) into an Obsidian-compatible Markdown vault featuring YAML front matter, sanitized filenames, Obsidian `[[wikilinks]]` conversion, and an index document.

**Architecture:** `ObsidianExporter` accepts `SourceDocument` and `ConsolidatedSource` instances, sanitizes file paths to prevent filesystem collisions (Pre-Mortem 6), formats metadata into valid YAML front matter, replaces internal document breadcrumbs and title cross-references with Obsidian `[[wikilinks]]`, strips oversized data URIs (Pre-Mortem 4), and writes organized `.md` files to a target vault directory along with an automatically generated index document (`_Vault_Index.md`).

**Tech Stack:** Python 3.11+, PyYAML / stdlib yaml parsing, `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md) (Layer 2.2)

## Global Constraints

- Manage dependencies strictly via `uv`.
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Extractors in `src/notebooklm/extractors/` handle vault export formatting.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **YAML Front Matter Validation:** Exported Markdown documents must begin with valid YAML front matter containing `title`, `author`, `source_url`, `created_at`, `tags`, `word_count`, and `content_hash`.
- **Filename Collision & Sanitization (Pre-Mortem 6):** Filenames must strip invalid OS characters (`:`, `/`, `\`, `?`, `*`, `"`, `<`, `>`, `|`) and append hash suffixes when titles collide.
- **Wikilink Syntax Formatting:** Document cross-references and breadcrumbs must be converted to Obsidian `[[Target Note Title]]` format.
- **Vault Index Generation:** `export_to_obsidian_vault` must generate `_Vault_Index.md` listing all exported notes with wikilinks and metadata summaries.
- **Token Overflow Protection (Pre-Mortem 4):** Embedded base64 data URIs in document content must be sanitized or truncated during export.

---

### Task 1: Implement `ObsidianExporter` Core, YAML Front Matter Formatter, and Vault Export Logic

**Files:**
- Create: [src/notebooklm/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py)
- Modify: [src/notebooklm/extractors/__init__.py](../../../src/notebookbridge/extractors/__init__.py)
- Create: [tests/features/17_obsidian_exporter.feature](../../../tests/features/17_obsidian_exporter.feature)
- Create: [tests/step_defs/test_17_obsidian_exporter.py](../../../tests/step_defs/test_17_obsidian_exporter.py)

**Interfaces:**
- Produces: `ObsidianExporter` class with `format_markdown(doc: SourceDocument | ConsolidatedSource) -> str`, `sanitize_filename(title: str, hash_prefix: str = "") -> str`, `export_document(doc: SourceDocument | ConsolidatedSource, vault_dir: Path | str) -> Path`, and `export_vault(documents: list[SourceDocument | ConsolidatedSource], vault_dir: Path | str, generate_index: bool = True) -> list[Path]`

- [ ] **Step 1: Write failing BDD test feature for Obsidian Vault Exporter**

Create [tests/features/17_obsidian_exporter.feature](../../../tests/features/17_obsidian_exporter.feature):
```gherkin
Feature: Obsidian Vault Compatible Exporter
  Scenario: Exporting a SourceDocument into an Obsidian Markdown note with YAML front matter
    Given a SourceDocument with title "AI & Safety / Alignment", author "Alice", URL "https://example.com/doc", and tags "ai, safety"
    When exported using ObsidianExporter to a vault directory
    Then the created Markdown file should contain valid YAML front matter and sanitized filename "ai_safety_alignment.md"

  Scenario: Converting document references and breadcrumbs into Obsidian wikilinks
    Given a SourceDocument containing text referencing "See Chapter 1" and breadcrumb "Section A > Topic B"
    When formatted with ObsidianExporter wikilink conversion enabled
    Then internal references should be transformed into Obsidian "[[Chapter 1]]" wikilinks

  Scenario: Exporting a batch of documents generates a valid vault index file
    Given a collection of 3 SourceDocument objects with distinct titles
    When exported as a vault with index generation enabled
    Then the vault directory should contain an "_Vault_Index.md" file linking all exported documents

  Scenario: Filename collisions on distinct notebooks generate unique filenames
    Given two documents titled "AI Safety & Alignment" and "AI Safety / Alignment"
    When sanitizing filenames with hash disambiguation
    Then the resulting filenames should be distinct and contain content hash prefixes
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_17_obsidian_exporter.py](../../../tests/step_defs/test_17_obsidian_exporter.py)**

Create [tests/step_defs/test_17_obsidian_exporter.py](../../../tests/step_defs/test_17_obsidian_exporter.py) defining steps for testing single document exports, YAML front matter parsing, wikilink formatting, vault index creation, and filename collision prevention using temporary directories (`tmp_path`).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_17_obsidian_exporter.py`
Expected: FAIL (module `notebooklm.extractors.obsidian` not found)

- [ ] **Step 4: Implement `ObsidianExporter` in [src/notebooklm/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py)**

```python
import re
from pathlib import Path
from typing import Any

from notebooklm.domain.models import ConsolidatedSource, SourceDocument


class ObsidianExporter:
    """Exporter for generating Obsidian-compatible Markdown files with YAML front matter and wikilinks."""

    def __init__(self, sanitize_wikilinks: bool = True) -> None:
        self.sanitize_wikilinks = sanitize_wikilinks

    def sanitize_filename(self, title: str, hash_prefix: str = "") -> str:
        """Sanitize title into filesystem and Obsidian safe note name."""
        cleaned = re.sub(r'[\\/*?:"<>|]', "", title)
        cleaned = re.sub(r"\s+", "_", cleaned).strip("_").lower()
        if not cleaned:
            cleaned = "untitled_note"
        if hash_prefix:
            cleaned = f"{cleaned}_{hash_prefix[:8]}"
        return f"{cleaned}.md"

    def format_front_matter(self, doc: SourceDocument | ConsolidatedSource) -> str:
        """Format document metadata into YAML front matter block."""
        ...

    def convert_wikilinks(self, text: str) -> str:
        """Convert breadcrumbs and chapter markers into Obsidian [[wikilink]] syntax."""
        ...

    def format_document(self, doc: SourceDocument | ConsolidatedSource) -> str:
        """Format complete Markdown document with front matter and body."""
        ...

    def export_document(
        self,
        doc: SourceDocument | ConsolidatedSource,
        vault_dir: Path | str,
    ) -> Path:
        """Export a single document to the specified vault directory."""
        ...

    def export_vault(
        self,
        documents: list[SourceDocument | ConsolidatedSource],
        vault_dir: Path | str,
        generate_index: bool = True,
    ) -> list[Path]:
        """Export multiple documents to vault directory and optionally generate index."""
        ...
```

- Update [src/notebooklm/extractors/__init__.py](../../../src/notebookbridge/extractors/__init__.py) to export `ObsidianExporter`.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/extractors/obsidian.py src/notebooklm/extractors/__init__.py tests/features/17_obsidian_exporter.feature tests/step_defs/test_17_obsidian_exporter.py
git commit -m "feat(extractors): add ObsidianExporter for vault markdown and wikilink exports"
```
