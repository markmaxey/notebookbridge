# ADR 2: Document Parsing, Tesseract OCR, and Binary Packaging Architecture

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Considered Options](#considered-options)
- [Decision Outcome](#decision-outcome)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement
The NotebookLM ingestion tool must process multiple document formats (PDFs, Word `.docx`, PowerPoint `.pptx`, Excel `.xlsx`, HTML, text, and images) while discovering direct document links on web pages. It needs to preserve detailed context metadata (source URL, breadcrumbs, title, date, doc type) in the consolidated Markdown output. Furthermore, the tool will be published to GitHub (`https://github.com/markmaxey`) as a standalone cross-platform distribution for non-technical users on Windows, macOS, and Linux without requiring them to install Python, [Tesseract](https://github.com/tesseract-ocr/tesseract), or external system dependencies.

## Decision Drivers
- **Fidelity & Extraction Quality**: Achieve highest accuracy extracting text from complex document formats and embedded images.
- **Context Preservation**: Preserve origin URLs, page titles, breadcrumbs, and timestamps for every extracted block.
- **Ease of Use for Non-Technical Users**: Zero-dependency single-executable binary with desktop GUI launcher.
- **Automated CI/CD**: Seamless [GitHub Actions](https://github.com/features/actions) release automation.

## Considered Options
1. **OCR Engine**: Tesseract with `tessdata_best` vs RapidOCR vs Cloud OCR APIs.
2. **Document Extraction Stack**: Python document parsers (`pypdf`, `python-docx`, `python-pptx`, `openpyxl`, `beautifulsoup4`) vs external command-line converters.
3. **Packaging Strategy**: [PyInstaller](https://pyinstaller.org) multi-platform CI build bundling native Tesseract binaries + Desktop GUI vs raw Python script distribution.

## Decision Outcome
Chosen Options:
1. **Bundled Tesseract OCR (`tessdata_best` + OpenCV)**: Native Tesseract binary bundled inside PyInstaller executable with high-fidelity `tessdata_best` models and OpenCV image pre-processing (binarization, deskewing).
2. **Polymorphic Document Parsing (`DocumentParsingStrategy`)**: Dedicated extractors for PDFs, DOCX, PPTX, XLSX, HTML, and images, extracting both text payload and structured `Context Metadata`.
3. **YAML Front Matter Context Retention**: Every document block in Consolidated Markdown files includes YAML metadata headers (URL, Title, Breadcrumbs, Date, Doc Type).
4. **PyInstaller + GitHub Actions CI/CD Release Pipeline**:
   - Compiles native binaries for Windows (`.exe`), macOS, and Linux on tag push.
   - Bundles a lightweight desktop GUI launcher (`customtkinter` / `Gooey`) for non-technical users.
   - Auto-publishes release assets to `https://github.com/markmaxey`.

## Status
Accepted.

## Consequences
- **Positive**:
  - Highest quality local OCR text extraction.
  - Zero manual dependency installation for non-technical users on Windows/macOS/Linux.
  - Fully retained document context in NotebookLM uploaded sources.
- **Negative / Risks**:
  - Binary file size will be larger (~100-200MB) due to bundling Tesseract binaries and language models.
