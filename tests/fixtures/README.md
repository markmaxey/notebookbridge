# Shared Test Fixtures (`tests/fixtures/`)

Repository-wide static sample inputs used across parser, consolidation, and GUI E2E tests.

## Fixture Data Directories

- [corpus/README.md](corpus/README.md) — Dynamic Python synthetic multi-format test corpus builders
- [external_corpus/README.md](external_corpus/README.md) — Manifest-driven real-world External Golden Corpus (fetched on demand outside git)
- [faults/README.md](faults/README.md) — Deterministic offline fault fixture manifest for Capability 41 suites
- [fidelity/README.md](fidelity/README.md) — Golden fidelity corpus fixtures for NotebookLM-parity extraction (`41.2`)
- [messy_corpus/README.md](messy_corpus/README.md) — Tiny synthetic problem-file fixtures (missing PDF MIME, cross-doc duplicate paragraphs, Unicode/space filename)
- [workspaces_compat/README.md](workspaces_compat/README.md) — Test-only workspace shims for legacy test compatibility
- `sample_sources/` *(scanned directly by source-discovery & GUI E2E tests — kept free of extra Markdown files)*:
  - [sample.html](sample_sources/sample.html) — Sample HTML document with article structure
  - [sample.md](sample_sources/sample.md) — Sample Markdown source document
  - [sample.txt](sample_sources/sample.txt) — Sample plain-text source document
