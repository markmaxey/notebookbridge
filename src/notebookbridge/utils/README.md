# Shared Utilities (`utils/`)

Cross-cutting utility helpers for PII-scrubbed diagnostic bundles, context metadata enrichment, and packaging resource paths.

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Package exports |
| [diagnostics.py](diagnostics.py) | `DiagnosticExporter` and `sanitize_pii` redaction utilities |
| [metadata.py](metadata.py) | Metadata normalization and frontmatter header injection helpers |
| [packaging.py](packaging.py) | [PyInstaller](https://pyinstaller.org) / frozen bundle resource path resolution |
