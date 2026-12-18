---
name: notebookbridge-docs-standards
description: Use when creating or editing Markdown docs, README indexes, TOCs, or relative links verified by verify_docs_integrity.py.
---

# NotebookBridge Documentation & Link Integrity Standards (ADR 0015)

Run `uv run python scripts/verify_docs_integrity.py` (and `PYTHONIOENCODING=cp1252 uv run python scripts/verify_docs_integrity.py >/dev/null`) before committing documentation changes.

## Folder `README.md` Hierarchy

Every tracked functional directory (`docs/`, `src/`, `tests/`, `scripts/`, `packaging/`, `.github/`, and their subdirectories) MUST contain a `README.md` that explains the directory's purpose, indexes its files, and hyperlinks every immediate child folder `README.md`.

## Table of Contents Standard

Every active Markdown document outside `docs/archive/` with `>= 80` lines or `>= 4` subheadings (`##`/`###`) MUST include a `## Table of Contents` section containing a bulleted list of valid anchor links (`- [Title](#slug)`).

## Third-Party Product Link Integrity

Every active Markdown document (except `CHANGELOG.md`) MUST hyperlink the **first prose mention** of any registered third-party product to its official homepage as defined in `scripts/verify_docs_integrity.py` (`THIRD_PARTY_HOMEPAGES`, e.g., [Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com), [Flet](https://flet.dev), [Playwright](https://playwright.dev), [uv](https://docs.astral.sh/uv/), [Ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/), [pytest](https://docs.pytest.org), [pytest-bdd](https://pytest-bdd.readthedocs.io), [Mermaid](https://mermaid.js.org), [PyInstaller](https://pyinstaller.org), [GitHub Actions](https://github.com/features/actions)). Subsequent mentions or inline code spans are exempt.

## Document-Relative File Hyperlink & Artifact Rules

- **Real files/directories:** Format every reference to an existing repo file or directory in Markdown prose as a valid document-relative hyperlink (`[label](relative/path/to/file)` relative to the host doc's directory).
- **Virtual/runtime/build artifacts:** Never hyperlink `state.json`, `config.json`, `robots.txt`, `diagnostics.zip`, `requirements.txt`, executables, or installers — format them as plain back-ticked code spans.
- **Mermaid validation:** Validate any `.md` file containing ```mermaid blocks immediately (`validate-mermaid <file.md>` if installed, plus `scripts/verify_docs_integrity.py`). Avoid quotes inside `-->|label|`; use explicit IDs and quoted labels on subgraphs with special characters.
