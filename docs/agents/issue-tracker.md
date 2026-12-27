# Issue tracker: GitHub Issues & Local Workspace

GitHub Issues (`markmaxey/notebookbridge`) is the canonical tracker for external bugs, feature requests, triage states, and author communication, orchestrated via `github-pr-issue-loop` (`~/.config/opencode/skills/github-pr-issue-loop/SKILL.md`). Local `.scratch/` directories remain reserved for internal agent sub-tickets, `map.md`, `egm_lite_checklist.md`, and session handoffs.

## Table of Contents

- [Conventions](#conventions)
- [When a skill says "publish to the issue tracker"](#when-a-skill-says-publish-to-the-issue-tracker)
- [When a skill says "fetch the relevant ticket"](#when-a-skill-says-fetch-the-relevant-ticket)
- [Wayfinding operations](#wayfinding-operations)

## Conventions

- **Canonical GitHub Issues:** User-facing bugs and feature requests live in GitHub Issues with canonical labels from [docs/agents/triage-labels.md](triage-labels.md) (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `awaiting-verification`, `wontfix`, `bug`, `enhancement`).
- **PR Linking & Author Verification:** By default, fix PRs reference issues with `Refs #<N>` (never `Fixes #<N>`/`Closes #<N>`), transition the issue to `awaiting-verification`, summarize the reproducing automated test (or explicit **Testability Explanation** if impossible locally), and close only after the author confirms. **Batched Bugfix Exception (`github-pr-issue-loop` Path C):** When the owner explicitly requests **unattended** execution on a batch of bugs folded into one `fix/batch-<slug>` PR, issues backed by a **Red -> Green** reproducing automated test and green blocking CI may use `Fixes #<N>` and auto-merge once blocking CI (`ubuntu-latest` and `windows-latest`) passes; issues without a faithful automated repro test remain `Refs #<N>` + `awaiting-verification`.
- **Defect Escape Ledger:** Batch bugfix retrospectives append per-bug escape tags (`analysis`, `design`, `implementation`, `testing`, `ci-parity`) to [docs/quality/defect-retrospectives.md](../quality/defect-retrospectives.md). When a failure class reaches `>= 2` in one batch or `>= 3` total, a background `research` subagent automatically proposes concrete SDLC/tooling/skill preventions as separate `enhancement` issues or ranked proposals.
- **Internal Agent Workspace (`.scratch/`):**
  - One feature per directory: `.scratch/<feature-slug>/`
  - Internal spec/handoff artifacts: `.scratch/<feature-slug>/spec.md`, `.scratch/handoff-<slug>.md`
  - Internal implementation sub-tickets: `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`

## When a skill says "publish to the issue tracker"

- For external bugs, feature intake, or PR-linked tracking: create or update the GitHub issue via `gh issue create` / `gh issue edit` / `gh issue comment` (including `<!-- opencode-agent-reply -->`).
- For internal Story decomposition or wayfinding sub-tasks: create a new file under `.scratch/<feature-slug>/` (creating the directory if needed).

## When a skill says "fetch the relevant ticket"

- For a GitHub issue/PR number (`#N`): fetch via `gh issue view <N> --json number,title,body,author,labels,comments` (or `gh pr view <N>`).
- For an internal `.scratch/` path: read the file at the referenced path.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per internal ticket:

- **Map**: `.scratch/<effort>/map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: `.scratch/<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `.scratch/<effort>/issues/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then append a context pointer (gist + link) to the map's Decisions-so-far in `map.md`.
