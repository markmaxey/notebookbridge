# WSJF Reorganization and Context Hygiene Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganize `0009-wsjf-feature-prioritization-matrix.md` and move historical archives into `docs/archive/wsjf/`, update context hygiene instructions across system and project `AGENTS.md`, enable `pytest-xdist` for 3x–6x faster test runs, and update test suite references.

**Architecture:** Create `docs/archive/` directory structure (`wsjf/`, `specs/`, `plans/`), move the 1,057-line `docs/adr/0009-wsjf-archive.md` out of `docs/adr/` to prevent ADR scan bloat, update global/local `AGENTS.md` instructions with strict context subagent guardrails, add `pytest-xdist` to `pyproject.toml`, and update test suite file path assertions.

**Tech Stack:** Python 3.11+, `uv`, `pytest-xdist`, Markdown, Mermaid.

**Spec:** Agreed grilling design tree rounds 1–3.

## Global Constraints

- Active WSJF matrix `docs/adr/0009-wsjf-feature-prioritization-matrix.md` MUST remain under 100 lines containing only active and immediate next capabilities.
- All completed capability archives MUST reside in `docs/archive/wsjf/completed-capabilities.md`.
- No files under `docs/archive/` may be loaded by subagents unless explicitly conducting historical audits.
- Verification commands in subagents MUST use `uv run pytest -q --tb=short --no-cov`.
- All documentation file hyperlinks MUST be document-relative and resolve cleanly.

## Review Focus

1. Broken hyperlinks in `docs/adr/0009-wsjf-feature-prioritization-matrix.md` after archive relocation — verify all document-relative links resolve.
2. Test failures in `tests/step_defs/test_85_affinity_docs_semver_mermaid.py` due to hardcoded `0009-wsjf-archive.md` paths — verify test suite passes after updating file paths.
3. `uv.lock` desynchronization after adding `pytest-xdist` to `pyproject.toml` — run `uv sync --all-groups`.
4. Formatting or linting errors in modified files — run `uv run ruff check .` and `uv run ruff format --check .`.
5. Mermaid validation errors in doc diagrams — run `validate-mermaid docs/architecture/*.md`.

---

### Task 1: Create `docs/archive/` Directory Structure & Migrate Historical Archive

**Files:**
- Create: `docs/archive/wsjf/completed-capabilities.md`
- Create: `docs/archive/wsjf/future-backlog.md`
- Create: `docs/archive/wsjf/removed-capabilities.md`
- Create: `docs/archive/specs/README.md`
- Create: `docs/archive/plans/README.md`
- Remove: `docs/adr/0009-wsjf-archive.md`

**Interfaces:**
- Consumes: `docs/adr/0009-wsjf-archive.md` (content to move)
- Produces: `docs/archive/wsjf/completed-capabilities.md` (1,057-line historical capability archive)

- [ ] **Step 1: Create `docs/archive/` directory structure and placeholders**

Create the directories `docs/archive/wsjf/`, `docs/archive/specs/`, `docs/archive/plans/`.
Write `docs/archive/specs/README.md`:
```markdown
# Historical Feature Specifications Archive

This directory stores completed, implemented feature specifications transferred out of active development paths.
```

Write `docs/archive/plans/README.md`:
```markdown
# Historical Implementation Plans Archive

This directory stores completed implementation plans transferred out of active development paths.
```

Write `docs/archive/wsjf/future-backlog.md`:
```markdown
# Future Capabilities & Unscheduled Backlog

This file tracks long-term, unscheduled capabilities that are not yet prioritized in the active WSJF matrix.
```

Write `docs/archive/wsjf/removed-capabilities.md`:
```markdown
# Deprecated & Removed Capabilities

This file records capabilities or features that were implemented and later deprecated or removed.
```

- [ ] **Step 2: Move `docs/adr/0009-wsjf-archive.md` to `docs/archive/wsjf/completed-capabilities.md` and update internal links**

Move content from `docs/adr/0009-wsjf-archive.md` to `docs/archive/wsjf/completed-capabilities.md`.
Update title and header link in `docs/archive/wsjf/completed-capabilities.md` to point to `../../adr/0009-wsjf-feature-prioritization-matrix.md`.
Remove `docs/adr/0009-wsjf-archive.md`.

- [ ] **Step 3: Verify move**

Run: `ls -l docs/archive/wsjf/completed-capabilities.md`
Expected: File exists, ~1,057 lines. `docs/adr/0009-wsjf-archive.md` no longer exists.

- [ ] **Step 4: Commit**

```bash
git add docs/archive/
git rm docs/adr/0009-wsjf-archive.md
git commit -m "docs(adr): relocate historical WSJF archive to docs/archive/wsjf/completed-capabilities.md"
```

---

### Task 2: Re-link & Update Active WSJF Matrix `0009-wsjf-feature-prioritization-matrix.md`

**Files:**
- Modify: `docs/adr/0009-wsjf-feature-prioritization-matrix.md`

**Interfaces:**
- Consumes: `docs/archive/wsjf/completed-capabilities.md`
- Produces: Lean active WSJF matrix (< 100 lines) pointing to `[docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)`

- [ ] **Step 1: Update links in `docs/adr/0009-wsjf-feature-prioritization-matrix.md`**

Update the header link in `docs/adr/0009-wsjf-feature-prioritization-matrix.md`:
Replace `[0009-wsjf-archive.md](0009-wsjf-archive.md)` with `[docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)`.
Update table links for completed capabilities (Capabilities 0–26) to point to `../archive/wsjf/completed-capabilities.md#capability-x...`.

- [ ] **Step 2: Verify line count and link resolution**

Run: `wc -l docs/adr/0009-wsjf-feature-prioritization-matrix.md`
Expected: Under 100 lines.

- [ ] **Step 3: Commit**

```bash
git add docs/adr/0009-wsjf-feature-prioritization-matrix.md
git commit -m "docs(adr): update 0009-wsjf links to point to docs/archive/wsjf/completed-capabilities.md"
```

---

### Task 3: Update System & Project `AGENTS.md` Context Hygiene Rules

**Files:**
- Modify: `/home/markm/.config/opencode/AGENTS.md`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: Agreed context hygiene rules from Grilling Rounds 1–3
- Produces: Updated `AGENTS.md` instructions with strict subagent rules, archive paths, architecture view scoping, and quiet test outputs

- [ ] **Step 1: Update `/home/markm/.config/opencode/AGENTS.md` and `AGENTS.md`**

Update Section 4 & 5 in `/home/markm/.config/opencode/AGENTS.md` and `AGENTS.md`:
1. Add rule: **WSJF Archiving & Lean Active Matrix**: `docs/adr/0009-wsjf-feature-prioritization-matrix.md` must stay under 100 lines. Archived completed capabilities live in `docs/archive/wsjf/completed-capabilities.md`.
2. Add rule: **Forbidden Subagent Archive Scans**: Subagents are strictly forbidden from loading files under `docs/archive/` unless explicitly instructed to conduct a historical audit.
3. Add rule: **Scoped Architecture Reading**: `writing-plans` must read `docs/architecture/1_Project_Overview.md` plus ONLY the specific view file(s) relevant to the feature being designed, rather than reading all 8 architecture files.
4. Add rule: **Post-Completion Archiving**: Upon feature completion, finished specs (`docs/superpowers/specs/`) and plans (`docs/superpowers/plans/`) are moved to `docs/archive/specs/` and `docs/archive/plans/`.
5. Add rule: **Quiet Test Command Standard**: Subagents must use `uv run pytest -q --tb=short --no-cov` for execution verification. Full coverage testing is reserved for `./scripts/validate_all.sh`.

- [ ] **Step 2: Verify `AGENTS.md` updates**

Run: `git diff AGENTS.md`
Expected: Diff shows new context hygiene rules and archive path references.

- [ ] **Step 3: Commit**

```bash
git add AGENTS.md
git commit -m "docs(agents): update context hygiene, architecture scoping, and archive rules in AGENTS.md"
```

---

### Task 4: Add `pytest-xdist` to `pyproject.toml` & Synchronize `uv.lock`

**Files:**
- Modify: `pyproject.toml`
- Modify: `uv.lock`

**Interfaces:**
- Consumes: `pyproject.toml` `[dependency-groups.test]`
- Produces: Parallel pytest capability via `pytest-xdist`

- [ ] **Step 1: Add `pytest-xdist>=3.6.0` to `pyproject.toml`**

In `pyproject.toml`, add `"pytest-xdist>=3.6.0"` to `[dependency-groups.test]`.

- [ ] **Step 2: Run `uv sync --all-groups`**

Run: `uv sync --all-groups`
Expected: `pytest-xdist` installed successfully and `uv.lock` updated.

- [ ] **Step 3: Test parallel execution**

Run: `uv run pytest -n auto -q --tb=short`
Expected: Pytest executes in parallel across CPU workers and passes cleanly.

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "build(deps): add pytest-xdist to test dependency group for parallel test execution"
```

---

### Task 5: Update Test Suite References & Full Validation Gate

**Files:**
- Modify: `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`

**Interfaces:**
- Consumes: `docs/archive/wsjf/completed-capabilities.md`
- Produces: 100% passing test suite and validation scripts

- [ ] **Step 1: Update `test_85_affinity_docs_semver_mermaid.py`**

In `tests/step_defs/test_85_affinity_docs_semver_mermaid.py`, update file path references:
Replace `"docs/adr/0009-wsjf-archive.md"` with `"docs/archive/wsjf/completed-capabilities.md"`.

- [ ] **Step 2: Run full quality gates**

Run: `./scripts/validate_all.sh`
Expected: All steps pass (uv sync, sync_version, ruff check, ruff format, ty check, pytest, security gate, mermaid validation, published packages probe).

- [ ] **Step 3: Commit**

```bash
git add tests/step_defs/test_85_affinity_docs_semver_mermaid.py
git commit -m "test: update WSJF archive path in affinity docs semver mermaid test suite"
```
