# Layer 2.1: Multi-Format Parsers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement polymorphic document parsing strategies in [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py) supporting PDF (`pdfplumber`), DOCX (`python-docx`), PPTX (`python-pptx`), XLSX (`openpyxl`), HTML (`trafilatura`), and TXT/Markdown into clean `SourceDocument` domain entities with preserved `ContextMetadata`.

**Architecture:** A `CompositeDocumentParser` dispatches raw file content (bytes, str, or `Path`) to format-specific `BaseParser` implementations (`PDFParser`, `DocxParser`, `PptxParser`, `XlsxParser`, `HTMLParserStrategy`, `TextParser`). Formatted documents are cleaned of control characters, embedded base64 data URIs (preventing token window overflow per Pre-Mortem 4), and structured with origin URL, title, author, and breadcrumbs. Unsupported or corrupted files raise domain-specific exceptions (`UnsupportedFormatError`, `DocumentCorruptedError`) rather than silently failing (per Pre-Mortem 2).

**Tech Stack:** Python 3.11+, `pdfplumber`, `python-docx`, `python-pptx`, `openpyxl`, `trafilatura`, `beautifulsoup4`, `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md) (Layer 2.1 & ADR 0002)

## Global Constraints

- Manage dependencies strictly via `uv` (`uv add pdfplumber python-docx python-pptx openpyxl`).
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Extractors in `src/notebooklm/extractors/` may import parsing libraries.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **No Silent Error Swallowing (Pre-Mortem 2 Mitigation):** Corrupted or unparseable files must raise `DocumentCorruptedError` rather than returning empty/truncated content silently. Unsupported formats must raise `UnsupportedFormatError`.
- **Token Overflow / Data URI Stripping (Pre-Mortem 4 Mitigation):** Non-printable control characters and embedded base64 image strings must be stripped or sanitized so calculated word counts accurately reflect text length.
- **Context Metadata Preservation (Pre-Mortem 1 & ADR 0002):** Origin URL, title, author, creation date, and breadcrumbs/sheets/slides must be populated in `ContextMetadata`.
- **Sheet & Slide Formatting Integrity:** Excel tabular data must be formatted as Markdown tables or structured CSV, and slide headers must be preserved with slide order.
- **Polymorphic File Type Auto-Detection:** `CompositeDocumentParser` must correctly route by extension (`.pdf`, `.docx`, `.pptx`, `.xlsx`, `.html`, `.txt`, `.md`), MIME type, or explicit hint.

---

### Task 1: Add Parsing Dependencies, Implement Strategy Base, Exception Hierarchy & Base Text/HTML Parsers

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml)
- Modify: [src/notebooklm/extractors/__init__.py](../../../src/notebookbridge/extractors/__init__.py)
- Create: [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)
- Create: [tests/features/14_base_parsers.feature](../../../tests/features/14_base_parsers.feature)
- Create: [tests/step_defs/test_14_base_parsers.py](../../../tests/step_defs/test_14_base_parsers.py)

**Interfaces:**
- Produces: `ParserError(Exception)`, `UnsupportedFormatError(ParserError)`, `DocumentCorruptedError(ParserError)`
- Produces: `BaseParser(ABC)` with `parse(source: bytes | str | Path, metadata: ContextMetadata | None = None) -> SourceDocument` and `supports(fmt: str) -> bool`
- Produces: `TextParser(BaseParser)` and `HTMLParserStrategy(BaseParser)`

- [ ] **Step 1: Add document parsing dependencies via `uv`**

Run: `uv add pdfplumber python-docx python-pptx openpyxl`
Expected: Dependencies added to [pyproject.toml](../../../pyproject.toml) and `uv.lock`.

- [ ] **Step 2: Write failing BDD test feature for base parsers and text/HTML extraction**

Create [tests/features/14_base_parsers.feature](../../../tests/features/14_base_parsers.feature):
```gherkin
Feature: Base Document Parsing Strategies and Text/HTML Extraction
  Scenario: Parsing a plain text file into a SourceDocument
    Given a plain text file containing Markdown header and article paragraphs
    When parsed with TextParser
    Then the returned SourceDocument should contain the clean text payload and title metadata

  Scenario: Parsing an HTML string into a SourceDocument using HTMLParserStrategy
    Given an HTML document string with article title, body, and script tags
    When parsed with HTMLParserStrategy
    Then the returned SourceDocument should contain extracted article body text without script tags

  Scenario: Attempting to parse with unsupported format hint raises UnsupportedFormatError
    Given a file content buffer with format hint "unsupported_ext_xyz"
    When checking format support on TextParser
    Then it should return False
```

- [ ] **Step 3: Implement step definitions in [tests/step_defs/test_14_base_parsers.py](../../../tests/step_defs/test_14_base_parsers.py)**

Create [tests/step_defs/test_14_base_parsers.py](../../../tests/step_defs/test_14_base_parsers.py) defining steps for `given_plain_text_file`, `when_parsed_with_text_parser`, `then_check_text_doc`, `given_html_doc_string`, `when_parsed_with_html_parser`, `then_check_html_doc`, and `then_check_unsupported_format`.

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_14_base_parsers.py`
Expected: FAIL (module `notebooklm.extractors.parsers` not found or classes missing)

- [ ] **Step 5: Implement `ParserError`, `UnsupportedFormatError`, `DocumentCorruptedError`, `BaseParser`, `TextParser`, and `HTMLParserStrategy` in [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)**

```python
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from notebooklm.domain.models import ContextMetadata, SourceDocument
from notebooklm.extractors.html_cleaner import clean_html_to_markdown


class ParserError(Exception):
    """Base exception for all document parser errors."""


class UnsupportedFormatError(ParserError):
    """Raised when an unsupported file format or extension is encountered."""


class DocumentCorruptedError(ParserError):
    """Raised when a document cannot be parsed due to corruption or syntax errors."""


class BaseParser(ABC):
    """Abstract base class for document parsing strategies."""

    @abstractmethod
    def parse(
        self,
        source: bytes | str | Path,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        """Parse source content into a SourceDocument."""

    @abstractmethod
    def supports(self, fmt: str) -> bool:
        """Check if this parser supports the given format extension or mime type."""


class TextParser(BaseParser):
    """Parser for plain text and Markdown files."""

    ...


class HTMLParserStrategy(BaseParser):
    """Parser strategy for HTML documents utilizing HTMLCleaner."""

    ...
```

- [ ] **Step 6: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock src/notebooklm/extractors/parsers.py src/notebooklm/extractors/__init__.py tests/features/14_base_parsers.feature tests/step_defs/test_14_base_parsers.py
git commit -m "feat(extractors): add base parser hierarchy and text/HTML parser strategies"
```

---

### Task 2: Implement Office Document Parsers (`DocxParser`, `PptxParser`, `XlsxParser`)

**Files:**
- Modify: [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)
- Create: [tests/features/15_office_parsers.feature](../../../tests/features/15_office_parsers.feature)
- Create: [tests/step_defs/test_15_office_parsers.py](../../../tests/step_defs/test_15_office_parsers.py)

**Interfaces:**
- Consumes: `BaseParser`, `ParserError`, `DocumentCorruptedError`, `SourceDocument`, `ContextMetadata`
- Produces: `DocxParser(BaseParser)`, `PptxParser(BaseParser)`, `XlsxParser(BaseParser)`

- [ ] **Step 1: Write failing BDD test feature for Office parsers**

Create [tests/features/15_office_parsers.feature](../../../tests/features/15_office_parsers.feature):
```gherkin
Feature: Office Document Extraction (DOCX, PPTX, XLSX)
  Scenario: Parsing a Word DOCX document into Markdown headings and paragraphs
    Given a Word document (.docx) containing a title, heading, and body text
    When parsed with DocxParser
    Then the resulting SourceDocument should contain formatted headings and body text

  Scenario: Parsing a PowerPoint PPTX presentation into ordered slide content
    Given a PowerPoint presentation (.pptx) with two slides containing slide titles and bullet points
    When parsed with PptxParser
    Then the resulting SourceDocument content should include slide numbers and slide bullet points

  Scenario: Parsing an Excel XLSX workbook into Markdown tables per worksheet
    Given an Excel workbook (.xlsx) with sheets "Sheet1" and "Summary" containing tabular data
    When parsed with XlsxParser
    Then the resulting SourceDocument content should include Markdown tables with sheet titles

  Scenario: Handling corrupted Office document bytes raises DocumentCorruptedError
    Given corrupted binary content for a DOCX file
    When parsing with DocxParser
    Then it should raise DocumentCorruptedError
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_15_office_parsers.py](../../../tests/step_defs/test_15_office_parsers.py)**

Create [tests/step_defs/test_15_office_parsers.py](../../../tests/step_defs/test_15_office_parsers.py) generating in-memory sample `.docx`, `.pptx`, `.xlsx` files using `docx.Document`, `pptx.Presentation`, `openpyxl.Workbook`, and testing parsing outputs and error handling.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_15_office_parsers.py`
Expected: FAIL (classes `DocxParser`, `PptxParser`, `XlsxParser` not implemented)

- [ ] **Step 4: Implement `DocxParser`, `PptxParser`, and `XlsxParser` in [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)**

- `DocxParser`: Reads docx paragraphs and tables, converts heading styles (`Heading 1` -> `#`, `Heading 2` -> `##`), formats tables as Markdown tables. Wraps `docx` exception into `DocumentCorruptedError`.
- `PptxParser`: Iterates slides, extracts slide titles (`# Slide {idx}: {title}`), body text boxes, and table shapes. Wraps `pptx` exceptions into `DocumentCorruptedError`.
- `XlsxParser`: Iterates visible sheets, extracts headers and non-empty rows, converts sheet tables into Markdown tabular format (`| Col1 | Col2 |`). Wraps `openpyxl` exceptions into `DocumentCorruptedError`.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/extractors/parsers.py tests/features/15_office_parsers.feature tests/step_defs/test_15_office_parsers.py
git commit -m "feat(extractors): implement DocxParser, PptxParser, and XlsxParser"
```

---

### Task 3: Implement `PDFParser`, `CompositeDocumentParser`, Auto-Detection & Control-Char/Artifact Hardening

**Files:**
- Modify: [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)
- Modify: [src/notebooklm/extractors/__init__.py](../../../src/notebookbridge/extractors/__init__.py)
- Create: [tests/features/16_composite_pdf_parsers.feature](../../../tests/features/16_composite_pdf_parsers.feature)
- Create: [tests/step_defs/test_16_composite_pdf_parsers.py](../../../tests/step_defs/test_16_composite_pdf_parsers.py)

**Interfaces:**
- Consumes: `BaseParser`, `TextParser`, `HTMLParserStrategy`, `DocxParser`, `PptxParser`, `XlsxParser`
- Produces: `PDFParser(BaseParser)`, `CompositeDocumentParser`, `parse_document(source: bytes | str | Path, format_hint: str | None = None, metadata: ContextMetadata | None = None) -> SourceDocument`

- [ ] **Step 1: Write failing BDD test feature for PDFParser, Composite auto-detection, and artifact cleaning**

Create [tests/features/16_composite_pdf_parsers.feature](../../../tests/features/16_composite_pdf_parsers.feature):
```gherkin
Feature: PDF Extraction, Composite Parser Dispatch, and Artifact Sanitization
  Scenario: Parsing a PDF document using PDFParser
    Given a PDF document with multiple pages of text
    When parsed with PDFParser
    Then the resulting SourceDocument should contain text from all pages

  Scenario: Composite document parser auto-detects file format from file path extension
    Given a file path ending in ".docx"
    When parsing via CompositeDocumentParser
    Then it should select DocxParser and parse successfully

  Scenario: Attempting to parse unknown file format via Composite parser raises UnsupportedFormatError
    Given a file buffer with extension ".unknown_format"
    When parsing via CompositeDocumentParser
    Then it should raise UnsupportedFormatError

  Scenario: Parsing text with embedded base64 data URIs and control characters sanitizes content
    Given a raw document containing base64 data URIs "data:image/png;base64,iVBORw0K..." and null control chars
    When parsed through any parser strategy
    Then the returned SourceDocument content should have non-printable control chars and large base64 data URIs stripped
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_16_composite_pdf_parsers.py](../../../tests/step_defs/test_16_composite_pdf_parsers.py)**

Create [tests/step_defs/test_16_composite_pdf_parsers.py](../../../tests/step_defs/test_16_composite_pdf_parsers.py) testing PDF extraction (using `pdfplumber` or mock/sample pdf bytes), auto-dispatch logic in `CompositeDocumentParser`, unsupported format errors, and control char / base64 data URI stripping.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_16_composite_pdf_parsers.py`
Expected: FAIL (`PDFParser`, `CompositeDocumentParser`, `parse_document` missing)

- [ ] **Step 4: Implement `PDFParser`, `CompositeDocumentParser`, `parse_document`, and `_sanitize_extracted_text` in [src/notebooklm/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)**

- `PDFParser`: Uses `pdfplumber` to extract text page-by-page. Formats output with page markers. Wraps `pdfplumber` errors in `DocumentCorruptedError`.
- `_sanitize_extracted_text(text: str) -> str`: Removes null bytes `\x00` and non-printable control characters (except `\n`, `\r`, `\t`), and replaces embedded base64 data URIs (`data:image/...;base64,...`) with `[Embedded Image Omitted]` to prevent token window overflow (Pre-Mortem 4).
- `CompositeDocumentParser`: Registers default parsers (`TextParser`, `HTMLParserStrategy`, `DocxParser`, `PptxParser`, `XlsxParser`, `PDFParser`). Auto-detects format from `Path` extension, format hint, or MIME type string. Raises `UnsupportedFormatError` if no parser matches.
- `parse_document(...)`: Module-level helper function instantiating `CompositeDocumentParser().parse(...)`.
- Update [src/notebooklm/extractors/__init__.py](../../../src/notebookbridge/extractors/__init__.py) to export parser classes and `parse_document`.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/extractors/parsers.py src/notebooklm/extractors/__init__.py tests/features/16_composite_pdf_parsers.feature tests/step_defs/test_16_composite_pdf_parsers.py
git commit -m "feat(extractors): add PDFParser, CompositeDocumentParser, and text sanitization"
```
