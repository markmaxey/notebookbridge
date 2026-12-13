# Feature 26.5: Affinity Documentation, Complete CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganize `README.md`, `docs/USER_GUIDE.md`, and `docs/ACCEPTANCE_TESTING.md` around NotebookBridge's 6 functional affinities with complete CLI+GUI examples for all 8 real CLI commands and 6 workspaces, fix false `OpenCV` claims to `Pillow`, document all 3rd-party dependencies & consuming tools, harden `HelpLinker`, backfill `CHANGELOG.md`, enforce SemVer 2.0.0 + active-doc integrity in `scripts/sync_version.py`, and sync all `docs/architecture/*.md` C4/4+1 views + Mermaid atlas.

**Architecture:** Harden `HelpLinker.get_help_markdown()` anchor/slug/subset matching and subsection boundary detection first so affinity headings in `docs/USER_GUIDE.md` resolve reliably; reorganize `README.md`, `docs/USER_GUIDE.md`, `docs/ACCEPTANCE_TESTING.md`, `GLOSSARY.md`, and `CHANGELOG.md`; upgrade `scripts/sync_version.py` with strict SemVer 2.0.0 validation, historical changelog completeness (`1.0.0`–`3.3.0`), affinity heading matching, and active-doc phantom-CLI/link checks (excluding historical `CHANGELOG.md`); and update `docs/architecture/*.md` + validate every diagram with `validate-mermaid`.

**Tech Stack:** Python 3.11+, `uv`, Markdown, Mermaid (`validate-mermaid`), `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)

## Global Constraints

- Exclusive `uv` usage (`uv run pytest`, `uv run python scripts/sync_version.py`, `validate-mermaid docs/architecture/*.md`).
- 100% Gherkin BDD: all new tests live in `tests/features/85_affinity_docs_semver_mermaid.feature` and `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`.
- Every file/directory hyperlink across all Markdown docs must follow the Document-Relative GitHub File Hyperlink Rule in [AGENTS.md](../../../AGENTS.md); ephemeral runtime files (`state.json`, `config.json`, `diagnostics.zip`, `session_checkpoint.json`) must be formatted as code spans, never hyperlinked.
- Exclude historical [CHANGELOG.md](../../../CHANGELOG.md) from phantom-CLI checks in [scripts/sync_version.py](../../../scripts/sync_version.py).
- Keep [tests/test_quickstart_docs.py](../../../tests/test_quickstart_docs.py), [tests/test_package_probe_docs.py](../../../tests/test_package_probe_docs.py), and [tests/test_readme_rebranding.py](../../../tests/test_readme_rebranding.py) passing (update `test_readme_rebranding.py` line 14 to `notebookbridge.__version__` if `2.3.0` is removed from `README.md`, before Feature 26.2 migrates it to BDD in Wave 3).
- Never use quotes inside Mermaid pipe-delimited edge labels (`-->|label|`) and always give multi-word/special-character subgraphs explicit IDs (`subgraph SubId["Label"]`).

## Review Focus

- `HelpLinker.get_help_markdown()` encountering generic tokens like `"state"` or `"auth"` must match explicit `<a id="...">` anchors, exact slugified headings, or full-token-subset headings before partial-token matches, and stop at `heading_level <= matched_level` -> pinned in Task 1.
- `scripts/sync_version.py` `validate_semver()` must accept valid SemVer 2.0.0 (`3.4.0`, `3.4.0-rc.1+build.42`) and reject malformed versions (`v3.4.0`, `3.4`, `03.4.0`, `3.4.0.1`) -> pinned in Task 2.
- `scripts/sync_version.py` phantom-CLI and relative-link checks must flag `"notebooklm sync"`, `"notebookbridge ingest"`, `"notebookbridge doctor"`, or broken relative Markdown file targets in `README.md` / `docs/USER_GUIDE.md` while ignoring historical `CHANGELOG.md` entries -> pinned in Task 2.
- All 5 `HelpTopic` enum members (`SETUP_GATED_AUTH`, `STATE_STORAGE`, `SYNC_ERRORS`, `OBSIDIAN_EXPORT`, `PREFLIGHT_HEALTH`) must resolve to non-empty affinity sections in `docs/USER_GUIDE.md` -> pinned in Task 1.
- Every `.md` file in `docs/architecture/` must pass `validate-mermaid` with exit code `0` and contain zero `src/notebooklm/` strings -> pinned in Task 3.

---

### Task 1: Story 26.5.1 — Affinity Docs (`README.md`, `USER_GUIDE.md`, `ACCEPTANCE_TESTING.md`) & `HelpLinker` Hardening

**Files:**
- Modify: [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py)
- Modify: [README.md](../../../README.md)
- Modify: [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md)
- Modify: [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md)
- Modify: [tests/test_readme_rebranding.py](../../../tests/test_readme_rebranding.py) (use `notebookbridge.__version__` if `2.3.0` removed from `README.md`)
- Create: `tests/features/85_affinity_docs_semver_mermaid.feature` (Scenarios 1 & 2)
- Create: `tests/step_defs/test_85_affinity_docs_semver_mermaid.py` (Scenarios 1 & 2 bindings)

**Interfaces:**
- Consumes: `WorkspaceName` in [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py); CLI subcommands in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py); `HelpTopic` in [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py).
- Produces: Affinity-organized documentation and hardened `HelpLinker.get_help_markdown(self, topic: HelpTopic | str) -> str`.

- [ ] **Step 1: Write failing Scenarios 1 & 2 in `tests/features/85_affinity_docs_semver_mermaid.feature` and `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`**

Verify:
  - All 8 real CLI subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`) and all 6 `WorkspaceName` titles appear in `README.md` and `docs/USER_GUIDE.md` organized by the 6 functional affinities with CLI+GUI examples.
  - Zero phantom CLI commands (`notebooklm sync`, `notebooklm test auth`, `notebookbridge ingest`, `notebookbridge doctor`) exist in `README.md`, `docs/USER_GUIDE.md`, or `docs/ACCEPTANCE_TESTING.md`.
  - `HelpLinker(docs_dir=Path("docs")).get_help_markdown(topic)` returns non-empty matching sections for every `HelpTopic` member, and prefers explicit `<a id="...">` / exact slug / full-token-subset headings while capturing subsections cleanly.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py -k "subcommands or HelpLinker" -v`
Expected: FAIL (phantom CLI commands present / missing `auth` / `HelpLinker` captures wrong heading or stops early on subsections).

- [ ] **Step 3: Harden `HelpLinker` and reorganize `README.md`, `docs/USER_GUIDE.md`, and `docs/ACCEPTANCE_TESTING.md` by functional affinity**

1. Update `HelpLinker.get_help_markdown()` in [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) to scan headings with priority order: explicit `<a id="{anchor}">`, exact slug match, full-token subset (`anchor_tokens <= header_tokens`), partial-token fallback; capture until next heading with `level <= matched_level`.
2. Reorganize [README.md](../../../README.md) and [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md) around the 6 functional affinities matching `WorkspaceName`, add copy-pasteable CLI + GUI examples for all 8 subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`) and all 6 workspaces, include explicit `<a id="...">` anchors for all 5 `HelpTopic` anchors, preserve APT/YUM/DNF/pip/Docker quickstart + `verify_published_packages.py` references, and remove every phantom CLI command.
3. Clean phantom commands and update [docs/ACCEPTANCE_TESTING.md](../../../docs/ACCEPTANCE_TESTING.md) to reflect real CLI + GUI E2E + `--live` probes (`NOTEBOOKLM_CHECK_PUBLISHED=true`, `test_published_packages_probe.py`, `verify_published_packages.py`).

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py tests/step_defs/test_20_gui_help_linker.py tests/test_quickstart_docs.py tests/test_package_probe_docs.py tests/test_readme_rebranding.py -v && uv run ty check && uv run ruff check src/notebookbridge/gui/help_linker.py tests/step_defs/test_85_affinity_docs_semver_mermaid.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/help_linker.py README.md docs/USER_GUIDE.md docs/ACCEPTANCE_TESTING.md tests/test_readme_rebranding.py tests/features/85_affinity_docs_semver_mermaid.feature tests/step_defs/test_85_affinity_docs_semver_mermaid.py
git commit -m "docs(cap26.5): reorganize README/USER_GUIDE/ACCEPTANCE_TESTING by affinity and harden HelpLinker"
```

---

### Task 2: Story 26.5.2 — 3rd-Party Dependency Matrix, `Pillow` Fix, SemVer 2.0.0 & `CHANGELOG.md` Backfill

**Files:**
- Modify: [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) (replace `OpenCV` docstring claim with `Pillow`)
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../../docs/adr/0009-wsjf-feature-prioritization-matrix.md) (update Feature 2.6 `OpenCV` references to `Pillow` where describing current implementation / historical alignment note)
- Modify: [README.md](../../../README.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md), [GLOSSARY.md](../../../GLOSSARY.md) (3rd-party dependency matrix, consuming tools `Google NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`, accurate `Pillow` OCR description)
- Modify: [CHANGELOG.md](../../../CHANGELOG.md) (backfill `1.1.0`–`2.6.0` aligned to ADR 0009 Capabilities 4–17)
- Modify: [scripts/sync_version.py](../../../scripts/sync_version.py) (`validate_semver`, `CHANGELOG` milestone completeness audit, affinity heading patterns, active-doc phantom-CLI & relative-link verification)
- Modify: `tests/features/85_affinity_docs_semver_mermaid.feature` (Scenarios 3 & 4)
- Modify: `tests/step_defs/test_85_affinity_docs_semver_mermaid.py` (Scenarios 3 & 4 bindings)

**Interfaces:**
- Consumes: `pyproject.toml` dependencies + `[project.optional-dependencies] stt`; `CHANGELOG.md`.
- Produces:
  - `validate_semver(version: str) -> bool` in [scripts/sync_version.py](../../../scripts/sync_version.py)
  - Updated `audit_or_sync_versions(version: str, apply_fixes: bool = False) -> list[str]` in [scripts/sync_version.py](../../../scripts/sync_version.py)

- [ ] **Step 1: Append Scenarios 3 & 4 to `tests/features/85_affinity_docs_semver_mermaid.feature` and bindings in `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`**

Verify:
  - Zero false `OpenCV` implementation claims in `src/notebookbridge/adapters/ocr_engine.py`, `README.md`, and `docs/USER_GUIDE.md`; `Pillow` and every runtime/optional dependency (`flet`, `playwright`, `fastapi`, `uvicorn`, `trafilatura`, `beautifulsoup4`, `pdfplumber`, `python-docx`, `python-pptx`, `openpyxl`, `pytesseract`, `pillow`, `cryptography`, `tenacity`, `faster-whisper`) + consuming tools (`Google NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`) are documented.
  - `validate_semver()` accepts valid SemVer 2.0.0 strings (`3.4.0`, `3.4.0-rc.1+build.42`) and rejects invalid strings (`v3.4.0`, `3.4`, `03.4.0`, `3.4.0.1`).
  - `CHANGELOG.md` contains headings for all milestone releases `1.0.0` through `3.3.0`, and `scripts/sync_version.py` flags missing changelog milestones, phantom CLI commands, or broken document-relative links in active docs (excluding `CHANGELOG.md`).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py -k "3rd-party or SemVer" -v`
Expected: FAIL (`validate_semver` missing / `CHANGELOG.md` missing `1.1.0`–`2.6.0` / `OpenCV` claims still present).

- [ ] **Step 3: Fix `OpenCV`->`Pillow`, document 3rd-party deps & consuming tools, backfill `CHANGELOG.md`, and upgrade `scripts/sync_version.py`**

1. Update docstring in [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) (`Pillow` instead of `OpenCV`); verify `README.md`, `docs/USER_GUIDE.md`, `GLOSSARY.md` document all 3rd-party dependencies + consuming tools accurately; update Feature 2.6 label in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../../docs/adr/0009-wsjf-feature-prioritization-matrix.md) (`Pillow` instead of `OpenCV`).
2. Backfill `1.1.0` through `2.6.0` sections in [CHANGELOG.md](../../../CHANGELOG.md) matching ADR 0009 Capabilities 4–17.
3. In [scripts/sync_version.py](../../../scripts/sync_version.py):
   - Add `validate_semver(version: str) -> bool` using strict SemVer 2.0.0 regex and enforce it in `audit_or_sync_versions()` / `main()`.
   - Update `README.md` and `docs/USER_GUIDE.md` target regexes to match the new affinity headings while still verifying canonical `version`.
   - Audit `CHANGELOG.md` milestone completeness (`1.0.0`..`3.3.0` + canonical version).
   - Add active-doc scan across `README.md`, `docs/USER_GUIDE.md`, `docs/ACCEPTANCE_TESTING.md`, and `docs/architecture/*.md` (explicitly excluding `CHANGELOG.md`) rejecting phantom CLI commands and broken relative file hyperlinks.

- [ ] **Step 4: Run tests and `sync_version.py` audit**

Run: `uv run python scripts/sync_version.py && uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py -v && uv run ty check && uv run ruff check scripts/sync_version.py src/notebookbridge/adapters/ocr_engine.py tests/step_defs/test_85_affinity_docs_semver_mermaid.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/adapters/ocr_engine.py docs/adr/0009-wsjf-feature-prioritization-matrix.md README.md docs/USER_GUIDE.md GLOSSARY.md CHANGELOG.md scripts/sync_version.py tests/features/85_affinity_docs_semver_mermaid.feature tests/step_defs/test_85_affinity_docs_semver_mermaid.py
git commit -m "docs(cap26.5): add dependency matrix, Pillow fix, CHANGELOG backfill, and SemVer/link audit in sync_version"
```

---

### Task 3: Story 26.5.3 — Sync `docs/architecture/*.md` & Validated Capability→Feature Mermaid Atlas

**Files:**
- Modify: `docs/architecture/2_Architecture_Overview.md` through `docs/architecture/8_Scenarios_View.md` (and `1_Project_Overview.md` if needed)
- Modify: `tests/features/85_affinity_docs_semver_mermaid.feature` (Scenario 5)
- Modify: `tests/step_defs/test_85_affinity_docs_semver_mermaid.py` (Scenario 5 bindings)

**Interfaces:**
- Consumes: `docs/adr/0009-wsjf-feature-prioritization-matrix.md`, `src/notebookbridge/` package tree, `validate-mermaid`.
- Produces: Synchronized C4 + 4+1 architecture views with `0` `src/notebooklm/` strings and a validated Capability→Feature affinity Mermaid atlas.

- [ ] **Step 1: Append Scenario 5 to `tests/features/85_affinity_docs_semver_mermaid.feature` and bindings in `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`**

Verify:
  - `validate-mermaid` passes across every `.md` file in `docs/architecture/*.md`.
  - Zero `src/notebooklm/` or `notebooklm ` CLI command strings appear in `docs/architecture/*.md`.
  - Capability→Feature affinity Mermaid diagram covering all 6 functional affinities exists in `docs/architecture/` and passes `validate-mermaid`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py -k "Mermaid" -v`
Expected: FAIL (`src/notebooklm/` strings present in `docs/architecture/` or missing Capability→Feature affinity Mermaid atlas).

- [ ] **Step 3: Sync `docs/architecture/*.md`, add Capability→Feature affinity Mermaid atlas, and run `validate-mermaid`**

Update `docs/architecture/2_Architecture_Overview.md`–`8_Scenarios_View.md` replacing stale `src/notebooklm/` and `notebooklm` CLI references with `src/notebookbridge/` and `notebookbridge`, add the Capability→Feature affinity Mermaid atlas (without quotes in edge labels and with explicit subgraph IDs), ensure all relative hyperlinks resolve, and run `validate-mermaid docs/architecture/*.md`.

- [ ] **Step 4: Run verification**

Run: `validate-mermaid docs/architecture/*.md && uv run python scripts/sync_version.py && uv run pytest tests/step_defs/test_85_affinity_docs_semver_mermaid.py -v`
Expected: PASS, 0 Mermaid parse errors, 0 broken links.

- [ ] **Step 5: Commit**

```bash
git add docs/architecture/ tests/features/85_affinity_docs_semver_mermaid.feature tests/step_defs/test_85_affinity_docs_semver_mermaid.py
git commit -m "docs(cap26.5): purge stale notebooklm references and add validated Capability-to-Feature Mermaid atlas"
```
