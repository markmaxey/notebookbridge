# Two-Tier WSJF ADR & Gherkin Traceability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md) into a two-tier format (compact WSJF table + bulleted Gherkin scenario lists per Capability) and update [~/.config/opencode/AGENTS.md](~/.config/opencode/AGENTS.md) and repository [AGENTS.md](AGENTS.md) to enforce this rule globally.

**Architecture:** Option A Two-Tier Architecture. High-level roadmap planning and WSJF scoring remain compact and scannable in the main Capability tables, while exact Gherkin `Feature:` titles and `Scenario:` titles are presented in native Markdown bulleted lists in a dedicated subsection under each Capability.

**Tech Stack:** Markdown, Python (`uv run pytest`), OpenCode AGENTS.md standards.

**Spec:** Approved Option A design in conversation turn (Compact WSJF Table + Dedicated Gherkin Traceability Lists).

## Global Constraints
- Maintain 1:1 exact traceability between feature items in ADR 009 and `tests/features/*.feature`.
- Exact Gherkin `Feature:` titles and `Scenario:` titles must be preserved verbatim.
- All pytest tests must pass (`uv run pytest`).

---

### Task 1: Restructure ADR 009 into Two-Tier WSJF & Gherkin Traceability Format

**Files:**
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md)

- [ ] **Step 1: Write a Python script to parse `tests/features/*.feature` and generate the Option A Markdown sections**

Create a helper script [/tmp/format_option_a_adr.py](/tmp/format_option_a_adr.py) that:
1. Parses all `.feature` files to map file paths -> `Feature:` title -> `Scenario:` titles list.
2. Formats each Capability's table with compact columns: `| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |`.
3. Appends a `#### Gherkin Traceability Matrix` subsection under each Capability detailing:
   - Feature rank and title
   - Feature file path and `Feature:` title
   - Bulleted list of `Scenario:` titles

- [ ] **Step 2: Execute script and update [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md)**

Run: `uv run python /tmp/format_option_a_adr.py`
Expected: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md) updated cleanly with compact tables and readable scenario lists.

- [ ] **Step 3: Clean up script and verify file rendering**

Remove [/tmp/format_option_a_adr.py](/tmp/format_option_a_adr.py) and inspect [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md) lines to ensure no typos or syntax errors.

- [ ] **Step 4: Commit changes to ADR 009**

```bash
git add docs/adr/0009-wsjf-feature-prioritization-matrix.md
git commit -m "docs(adr): restructure ADR 009 into compact WSJF table + Gherkin traceability matrix"
```

---

### Task 2: Update Global and Repository AGENTS.md Standards

**Files:**
- Modify: [/home/markm/.config/opencode/AGENTS.md](/home/markm/.config/opencode/AGENTS.md)
- Modify: [AGENTS.md](AGENTS.md)

- [ ] **Step 1: Update Domain Taxonomy in [~/.config/opencode/AGENTS.md](~/.config/opencode/AGENTS.md) and [AGENTS.md](AGENTS.md)**

In Section 1 ("Domain Taxonomy & Requirements Hierarchy (Mandatory)"), update **Feature** definition to specify:
- Feature AC
- Gherkin Feature Title (`Feature: ...`)
- Gherkin Scenario Title(s) (`Scenario: ...`)

- [ ] **Step 2: Update Stage A (Intake) and Step 1 WSJF ADR Table Rules**

In Section 4 Stage A and Section 5 Step 1:
Define the mandatory two-tier WSJF ADR schema:
1. Compact WSJF Table: `| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |`
2. Dedicated Gherkin Traceability Matrix subsection under each Capability detailing `Feature:` title and bulleted `Scenario:` titles.

- [ ] **Step 3: Commit repo [AGENTS.md](AGENTS.md) update**

```bash
git add AGENTS.md
git commit -m "docs(agents): enforce two-tier WSJF ADR and Gherkin traceability schema"
```

---

### Task 3: Final System Verification

**Files:**
- Test: `tests/`

- [ ] **Step 1: Run full test suite**

Run: `uv run pytest`
Expected: All 256+ tests pass.

- [ ] **Step 2: Verify git status**

Run: `git status`
Expected: Clean working tree on master branch with all commits created.
