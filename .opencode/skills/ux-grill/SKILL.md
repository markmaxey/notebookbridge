---
name: ux-grill
description: Use when a capability, feature, or non-trivial fix touches src/notebookbridge/gui/ or user-facing desktop, auth, or import flows, before Stage B pre-mortem or Stage C EGM design.
---

# UX Grill — Mandatory Stage A.2 Gate

**Core principle:** Inspect the real view first, interrogate every UX ambiguity with concrete multiple-choice options, lock the contract into `.scratch/ux-spec-<slug>.md`, and **STOP** until the user replies `"UX APPROVED"`.

Synthesizes structured discovery (`elicit`), failure cataloging (`deliver-edge-cases`), multiple-choice decision framing (`to-questionnaire`), usability rules (`ux-heuristics`), M3 visual hierarchy (`refactoring-ui`), Material 3 surface/contrast/accessibility token validation (`ui-ux-pro-max`), plain-English copy (`ux-writing`), `impeccable` (`Operate` mode, `shape`, `harden`), and NotebookBridge lessons from Capabilities 32–39 and Issues #16–#19.

## Required Context & Mode Guardrail

Before running Step 1, read `PRODUCT.md` and `DESIGN.md` when present (single source of truth for Material 3 Light/Dark tokens and WCAG AA `4.5:1` pairings). Do **not** load `ui-ux-pro-max` during routine feature refinements; load it only when proposing new or changed design tokens in `DESIGN.md`.

- **`Operate` Mode & Refinement Law (`impeccable`):** NotebookBridge desktop/web surfaces operate strictly in **`Operate` mode** (task-completion utility, never `Persuade` marketing flair). Incremental refinements MUST preserve existing layout identity, confirmed copy, and out-of-scope controls—never silently redesign adjacent views. Do **not** invoke web-only `impeccable` commands (`live`, `generate`, `detect`, or `shot`) on Flet desktop surfaces.

## When This Gate Applies

Mandatory whenever a capability, feature, or non-trivial fix touches:
- `src/notebookbridge/gui/` (shell, views, wizard, dialogs, theme, state, coordinator)
- User-facing desktop packaging, startup, browser/auth selection, or import/export flows

Small copy-only typo fixes and internal refactors with zero behavior or layout change are exempt.

## Step 1: Inspect Existing Views First

Before asking a single question, map the target module(s) under `src/notebookbridge/gui/views/` (and `universal_app.py`, `wizard.py`, or `state.py` as needed) to ground every question in what actually exists. When `graphify-out/graph.json` exists, start with **`graphify` first**—run `graphify outline <view>`, `graphify callers <service_method>`, or `graphify query "<flow>" --budget 1500` to map handlers, services, and blast radius before reading raw monolith view files (`50–177 KB`). Then read only the targeted lines for:
- Current container hierarchy, scroll mode, and sticky vs. scrolling actions
- Existing controls, labels, `semantics_label` values, and `.update()` boundaries
- Headless service calls and background task wiring (`PipelineCoordinator.run_background_task`)
- Existing tests in `tests/e2e/gui/` or `tests/step_defs/` that bind to these labels

## Step 2: Interrogation Protocol (Ask Before Deciding)

Present **4–7 numbered multiple-choice questions**. Do NOT write open-ended walls of text and do NOT silently invent UX behavior.

**Required question format:**
```markdown
1. **<Dimension>: <Specific decision>?**
   - **A. <Option>** *(Recommended)* — <1-line rationale>
   - **B. <Option>** — <1-line rationale>
   - **C. <Option>** — <1-line rationale>
```

Cover all **five dimensions** whenever relevant to the touched flow (bundle related sub-choices cleanly to stay within 4–7 questions):

| # | Dimension | What You Must Interrogate |
| :--- | :--- | :--- |
| **a** | **Zero-Blocker Flow & Layout** | Exact placement in the **5-destination M3 shell** or **3-screen wizard**; sticky vs. scrolling primary actions at `1280x720` and `960x640`; chip/input wrapping (`wrap=True`, no `expand=True` inside `Row(wrap=True)`); wrapper-control layout safety (`expand` lives on direct `ft.Row`/`ft.Column` children, including `ft.Semantics(..., expand=...)` / `with_semantics(...)`); explicit `scroll=ft.ScrollMode.ALWAYS` or `AUTO` on every `ft.ListView`; nested-scroll traps (`ListView(height=...)` inside `Column(scroll=...)`). |
| **b** | **The 6 View States** | 1) **Empty** (first-use & no-results guidance + CTA); 2) **Dirty/Typing** (exact focus-preservation boundary—which control updates without rebuilding the view?); 3) **In-Flight/Progress** (locked buttons, cancel behavior, explicit `ProgressBar(value=0.0)` reset on idle/done/error, async dispatch owner for every dialog/wizard glue callback); 4) **Preview & Confirm** (lossless content/word-count visibility before committing); 5) **Actionable Error + 1-Click Bug Report** (what failed, why, fix, diagnostic bundle trigger); 6) **High-Volume Overflow** (50+ files / 1,000+ bookmarks—pagination, virtualization, cap, or collapse). |
| **c** | **Cross-Control Reset Coupling** | *"When the user changes X (notebook, source type, step, profile), which confirmations, previews, error banners, or selections MUST clear?"* |
| **d** | **Hostile Real-World Inputs (`harden` check)** | Behavior for legacy/unsupported formats (`.doc`), cloud-hydrating stubs (OneDrive/Google Drive/Dropbox), macOS archive metadata (`__MACOSX/`, `._*` AppleDouble files), Windows reparse points/junctions & quoted paths, low-yield or scanned PDFs (Issue #18), rate-limited/blocked URLs, plus Impeccable `harden` extremes (long strings/filenames, empty/single-char inputs, emoji/RTL/non-ASCII, 1,000+ items, offline/timeout, permission errors, concurrent clicks). |
| **e** | **Windows & macOS Native Parity** | Browser selection (`UserChoice` default vs. explicit override), frozen `--onedir` startup behavior, and OS path/permission prompts. |

Before writing `.scratch/ux-spec-<slug>.md`, run a quick **`shape` + `harden` pre-code pass** (`.opencode/skills/impeccable/reference/shape.md` & `harden.md`): verify scope/non-goals ("what remains untouched?"), realistic min/typical/max data ranges, text overflow/wrapping behavior, error/timeout recovery, and WCAG AA (`4.5:1`) Light/Dark token pairing against `DESIGN.md` (`src/notebookbridge/gui/theme.py`).

If a question depends on an unverified assumption about Flet `1.1.4` APIs, check it via `flet-mcp` before recommending an option.

## Step 3: Deliverable — `.scratch/ux-spec-<slug>.md`

After the user answers, write `.scratch/ux-spec-<slug>.md` (included in **Cap 29.4 Docs-Only Review PRs**). Every section below is **REQUIRED**:

### 1. Decisions Log
Numbered record of the user's answers to Questions 1–N (including any rejected options that must not creep back in).

### 2. ASCII Wireframes (`1280x720` & `960x640`)
Side-by-side or stacked ASCII wireframes at both `1280x720` and `960x640` explicitly annotating:
- Scroll containers (`scroll=ft.ScrollMode.AUTO` / `ALWAYS`), bounded `expand=True` hosts, and any nested scroll containers (`ListView(height=...)` inside `Column(scroll=...)`)
- Sticky vs. scrolling header/footer action bars
- Focus-preservation boundary (region guaranteed NOT to rebuild while typing)
- Wrap behavior for chips, tags, and filter rows

### 3. Control, Semantics & Reset Contract Table

| `control_id` | Flet 1.1.4 Class *(verified via `flet-mcp`)* | Unique `semantics_label` | Layout / Width Rule | `disabled_when` | `resets_when` | Targeted `.update()` Target | User Action | Visible Effect (Sync / Async) | Persisted / Backend Effect | Error / Empty / Cancel Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `...` | `ft.FilledButton` | `"..."` | `4/8/16/24/32` M3 scale, wrap/width rule | condition or `never` | trigger or `none` | exact control/container | click / Enter / toggle / submit | exact UI state change, spinner → reset | `config.json` / `sync_ledger.json` / disk / session state, or `UI-only` | plain-English message, recovery, `ProgressBar(value=0.0)` |

Rules enforced in this table:
- Every **new or modified** interactive control (plus any touched sibling control in the same card/row) has a **unique** `semantics_label` (no collisions between a `TextField` label and its submit `Button`). Unrelated legacy rows do not require unrelated backfill in the same PR.
- No bare clickable `ft.Container(on_click=...)` without `semantics_label` and `tooltip`.
- Every `ft.ProgressBar` resets to `value=0.0` on idle, completion, error, and switch.
- No `expand=True` directly inside `ft.Row(wrap=True)`.

### 3a. State Transition & Navigation Matrix

| Transition Scenario | Expected UI & State Behavior | Guard / Reset Contract |
| :--- | :--- | :--- |
| Tab switch mid-flight (async task running → switch destination → return) | ... | Safe mounted `.update()` check; task completes cleanly without crashing or clobbering active view |
| Back/Next round-trip invalidation (Step 1 → 2 → 3 → Back → edit input → Next) | ... | Stale previews, confirmations, and error banners cleared when upstream input changes |
| Cancel / Dismiss / Retry recovery | ... | Buttons re-enabled; `ProgressBar(value=0.0)`; clear recovery state for clean retry |
| Restart persistence (save setting / create destination / sync → restart app) | ... | Exact persisted artifact reloaded from `config.json` / `sync_ledger.json` / disk |
| Double-click / Enter spam debounce | ... | In-flight guard ignores duplicate triggers; no duplicate rows, writes, or task collisions |

### 4. Plain-English Copy Table

| Location / State | Exact Copy | Notes (`ux-writing` check) |
| :--- | :--- | :--- |
| Primary CTA | `[Verb] [object]` (2–4 words, sentence case) | No `"Submit"` / `"OK"` |
| `(i)` Tooltip | Concise 1-line explanation | No internal `UC-*` / `ST-*` codes |
| Empty State | What's missing + clear next action | Encouraging, actionable |
| Error + Recovery | `[What failed]. [Why]. [How to fix].` + 1-click bug report CTA | Plain language, zero blame |
| Success / Confirmation | Past-tense specific result | Matches real outcome |

### 5. Hostile Input & OS Parity Matrix
Short table mapping `.doc` / unsupported, cloud-hydrating stubs, low-yield/scanned PDFs (Issue #18), rate-limited/blocked URLs, Windows `UserChoice` / `--onedir`, and macOS prompts to exact visible UX behavior and recovery path.

### 5a. Empty-State Gating & Dialog Callback Parity
- **Empty-State Gating (`disabled_when`):** Every action button depending on staged sources, bundles, or selections MUST specify its `disabled_when` condition explicitly (prevents `#71`-style dead buttons).
- **Dialog Callback Parity:** Every flag or selection field exposed on a dialog (e.g., `include_subfolders`, filter toggles) MUST be verified 1:1 against the receiver callback signature and forwarded without silent drops (prevents `#68`).

### 6. Approval Gate Stamp
```markdown
Status: PENDING UX APPROVAL
```

## Hard Gate

> **DO NOT proceed to Stage B (`pre-mortem`) or Stage C (`egm-draft`) until the user explicitly replies `"UX APPROVED"`.**

The gate is **fail-closed**: any conditional or partial approval (e.g., `"UX APPROVED except Q4"`) leaves status at `PENDING UX APPROVAL` until the spec is updated and re-confirmed with an unconditional `"UX APPROVED"`.

When presenting `.scratch/ux-spec-<slug>.md`, end with:
`Reply "UX APPROVED" to lock this UX contract and proceed to Stage B (pre-mortem), or specify changes.`

Once approved, update the stamp to `Status: UX APPROVED` (with date) and reference `.scratch/ux-spec-<slug>.md` in the Stage C EGM spec and Cap 29.4 Docs-Only Review PR.

## Rationalizations to Reject

| Rationalization | Reality |
| :--- | :--- |
| "The layout is obvious; I'll just draft the spec and they can tweak it later." | Silent UX defaults cause rework in Playwright E2E and post-merge bugfixes. Ask 4–7 targeted MCQs first. |
| "I'll ask open-ended questions so I don't bias the user." | Open-ended walls of text slow decisions and hide edge cases. Offer concrete options with a recommended default and 1-line rationale. |
| "This is just a small change to an existing view, no need for both `1280x720` and `960x640`." | Overflow, chip collapse, and hidden sticky buttons show up first at `960x640`. Draw both. |
| "I'll remember to update the `semantics_label` and reset coupling during coding." | Stage C Goldfish checks drift against `.scratch/ux-spec-<slug>.md`. Lock the contract before Stage B. |
| "The user needs a quick demo in 10 minutes, skip straight to Stage B/C." | Never bypass the gate under time pressure. Offer a fast-path `1A–6A` reply to confirm defaults quickly, or build a throwaway `prototype`. |
| "The user said 'looks good' or asked a follow-up, so I can start `pre-mortem`." | Only the exact unconditional phrase `"UX APPROVED"` clears the gate. |

## Red Flags — STOP Immediately

- Asking fewer than 4 or more than 7 questions (or omitting recommended defaults)
- Missing any of the 6 View States or Cross-Control Reset Coupling
- Using Flet classes or properties without verifying against `1.1.4` via `flet-mcp`
- Duplicate `semantics_label` values across sibling controls
- Proceeding to Stage B (`pre-mortem`) or Stage C (`egm-draft`) before `"UX APPROVED"`
