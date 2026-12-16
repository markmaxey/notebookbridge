# Deterministic Multi-Format Test Corpus (`tests/fixtures/corpus/`)

Dynamic synthetic binary file builders for parser, extractor, and OCR integration test fixtures.

## Overview

This module provides deterministic Python builders that synthesize temporary binary test fixtures at test runtime:
- Portable Document Format (.pdf) with dynamically computed byte `xref` offsets
- Scanned OCR raster PDF rendered via [Pillow](https://python-pillow.org) at 300 DPI
- Microsoft Word Document (.docx)
- Microsoft Excel Spreadsheet (.xlsx)
- PCM audio (.wav) at 16kHz mono 16-bit

Synthesizing binary inputs dynamically into temporary directories keeps the Git repository clone size minimal while ensuring full multi-format test coverage.

## Files

- [__init__.py](__init__.py) — Package marker exporting builder interfaces
- [builders.py](builders.py) — Dynamic multi-format test corpus generator implementation
