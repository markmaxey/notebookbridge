# ADR 16: Use-Case-Driven Standalone Desktop GUI, Just-In-Time Setup, and Full CLI Parity

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision](#decision)
- [Considered Options](#considered-options)
- [Consequences](#consequences)
- [Status](#status)

## Context and Problem Statement

[ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md) standardized on [Flet](https://flet.dev) across six technical workspaces (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`). Real-world UX review identified critical usability and product-scope defects:

1. **Browser fallback by default:** `flet-desktop` was omitted from [pyproject.toml](../../pyproject.toml) and [packaging/notebookbridge.spec](../../packaging/notebookbridge.spec), causing `notebookbridge-gui` to silently launch in a web browser instead of a standalone desktop window.
2. **Hidden navigation & fragmented layout:** Desktop mode hid workspaces behind a modal hamburger drawer (`ft.NavigationDrawer`), nested workflows across 17 sub-tabs, duplicated notebook/path inputs, and scattered 12+ italic status labels across forms.
3. **Architecture-first vs. use-case-first workflows:** End-user workflows were split across technical tabs—even though gathering sources, processing/saving them onto disk, and exporting to zero, one, or multiple destinations ([Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com), [Obsidian](https://obsidian.md), or cloud storage) is one 3-step **Import → Process → Export** pipeline. Meanwhile, `Audio Studio` proxied Google NotebookLM's own podcast generator rather than complementing it.
4. **Overwhelming upfront setup & developer jargon:** The setup tab rendered all fields simultaneously (`Profile Name` defaulted to `"User"`), forced `Primary Email` upfront even when unused, lacked persistent `config.json` completion tracking, omitted bookmark selection from the wizard, lacked incomplete-setup/abort warnings, and exposed unexplained terms (`Apply Setup Paths`, `1-Click Zero-PII Config`, `RBAC`, `Team Vault`).
5. **Compaction safety, disk isolation & CLI/doc gaps:** `SingleNotebookCompactionEngine` replaced remote sources in-place without asking confirmation or offering a "create new notebook" alternative with unextractable-source warnings; `LocalNotebookExporter`, `ObsidianExporter`, `state.json`, and GUI memory stored sources flat without per-notebook isolation (risking cross-notebook co-mingling); several GUI capabilities lacked CLI parity; and separate GUI vs. CLI flow diagrams did not exist.

## Decision

Superseding the 6-workspace IA and browser-default behavior of [ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md) while retaining Flet and the two-tier verification architecture:

1. **Standalone Desktop Window Default (`flet-desktop`):** Bundle `flet-desktop` (`1.1.4`) in [pyproject.toml](../../pyproject.toml) and [packaging/notebookbridge.spec](../../packaging/notebookbridge.spec) so `notebookbridge-gui` / `notebookbridge gui` opens a native standalone desktop window (`ft.AppView.FLET_APP`) by default, keeping `--web` strictly as an explicit flag or headless/no-display fallback and for [Playwright](https://playwright.dev) CI tests. Add platform-specific desktop CI checks covering [PyInstaller](https://pyinstaller.org) `flet_desktop` asset bundling, native window startup/teardown smoke on Windows and virtual X11 (`xvfb-run`) Linux + headless web fallback + macOS bundle checks, and Windows/POSIX `notebooks/<notebook_slug>/` path sanitization. Mobile (iOS/Android) builds are deferred.
2. **3 Primary Use Cases + 1 Consolidated `Settings & Tools` Menu:**
   - **Front-and-center persistent sidebar (`NavigationRail`):**
     1. **Import, Process & Export (`UC-1`)** — Unified 3-step workflow (*Step 1: Import* from local files/folders, URLs/crawls/RSS, browser bookmarks checklist, [Google Drive](https://drive.google.com)/[Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)/[Dropbox](https://www.dropbox.com), YouTube videos/playlists, podcast shows/episodes, IMAP email, *Discover Similar Resources*, and **1+ existing NotebookLM notebooks** → *Step 2: Process* on disk [clean, deduplicate, optional compaction] → *Step 3: Export* to **0** [keep on disk only], **1**, or **multiple** targets: NotebookLM, AnythingLLM/LocalRAG, Obsidian Vault, and/or Cloud Backup; plus OS-scheduled Auto-Updates via `OSSchedulerAdapter`).
     2. **Compact a Notebook (`UC-2`)** — Streamlined flow to extract an existing notebook onto disk, preview dry-run savings and content-loss guardrails, and explicitly choose between **replacing original extractable resources in-place (with confirmation + local backup)** or **creating a new compacted NotebookLM notebook** (with an explicit warning listing any unextractable items remaining only in the original), plus optional disk/Obsidian/cloud export.
     3. **Merge Notebooks (`UC-3`)** — Streamlined flow to extract 2+ existing notebooks onto disk, warn on any unextractable items, deduplicate/compact with destination overwrite confirmation, and export to a destination notebook plus optional disk/Obsidian/cloud targets.
   - **Single `Settings & Tools` utility menu (separated from primary use cases, plus a compact active-profile badge in the sidebar footer):**
     - **Setup & Preferences** (edit, switch profiles, or non-destructive *Delete & Recreate Setup* preserving `state.json`; Team Vault, role access, and preset sharing collapsed under *Advanced*)
     - **Activity Log & Metrics** (live progress history, sync metrics, and optional [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` launcher)
     - **Diagnostics & Bug Report** (preflight health checks, sync state inspection/retry, diagnostic ZIP export, and scrubbed GitHub bug reporter)
3. **Remove `Audio Studio` from GUI & User Workflows:** Remove `AudioStudioWorkspace` from the GUI navigation and user-facing use cases so NotebookBridge complements rather than proxies Google NotebookLM. Media/podcast *source ingestion* remains inside **Import, Process & Export (`UC-1`)**.
4. **Persistent Minimal `config.json`, Per-Notebook Disk Isolation & Just-In-Time (JIT) Setup:**
   - Persist global setup in `~/.notebookbridge/config.json` (overridable via env var), prompting **Setup & Preferences** inside the single GUI on launch only when incomplete.
   - Global setup collects **only** writable storage folders (with smart OS defaults), optional/blank `Profile Name` (or 1-click Anonymous Local Profile), and default export target—**removing mandatory `Primary Email` from initial setup**. Specialized settings (remote auth/API key, Obsidian vault folder, cloud backup folder, IMAP email credentials) prompt **Just-In-Time** only when used.
   - Enforce **strict per-notebook on-disk and state isolation** (`<workspace>/notebooks/<notebook_slug>/` for processed Markdown bundles, extracted sources, Obsidian exports `<vault>/<notebook_slug>/`, scoped `state.json` keys/stores, and partitioned GUI staged documents) so different notebooks never co-mingle on disk.
   - Render a 1-step-at-a-time wizard with contextual guidance, explicit impact warnings on incomplete `Complete Setup` or premature exit, plain-English labels with `?` tooltips, folder/item Select All/Deselect All bookmark checklist, and a unified bottom Status & Activity Bar.
5. **CLI Parity, High-Level `README.md`, Separate Guides & Phased Waves:** Support both single-command multi-target flags on `consolidate` (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`) and standalone CLI subcommands (`setup`, `recommend`, `merge`, `extract-notebook`, `backup`) documented with call sequences in separate GUI ([docs/USE_CASES_GUI.md](../USE_CASES_GUI.md)) and CLI ([docs/USE_CASES_CLI.md](../USE_CASES_CLI.md)) [Mermaid](https://mermaid.js.org) guides; slim root [README.md](../../README.md) down to a concise high-level overview linking into `docs/`; maintain [docs/USE_CASE_TRACEABILITY.md](../USE_CASE_TRACEABILITY.md); organize [tests/features/e2e/README.md](../../tests/features/e2e/README.md) into Tier 1 (`uc_*.feature`, single-pass full-flow E2E verifying 100% resource accounting and multi-notebook isolation) and Tier 2 (supporting infra/perf/smoke); migrate legacy 6-workspace GUI tests; and execute Stage D in 3 sequential verification waves.

## Considered Options

- **Keep `Primary Email` mandatory in initial setup and split `Update`, `Discover`, `Disk Export`, and `Cloud Backup` into separate screens:** Rejected because local/Obsidian/NotebookLM-cookie users need no email upfront, `Discover` is a resource picker, and disk/Obsidian/cloud/NotebookLM outputs are destination choices after local processing.
- **Rewrite GUI in a non-Flet toolkit (CustomTkinter / Qt / Electron):** Rejected because it requires a full UI/test rewrite and discards existing Flet control-tree and Playwright verification infrastructure.

## Consequences

- **Positive:** Standalone native desktop window with zero UI framework rewrite; friction-free onboarding (`config.json` without upfront email); genuine full-flow E2E coverage; clear separation between user use cases and internal tooling.
- **Negative:** Requires bundling `flet-desktop` (~50–80 MB), migrating legacy 6-workspace GUI tests (`test_gui_6workspace_*`, `test_gui_control_tree_*`, `test_gui_playwright_browser_e2e.py`, `test_affinity_docs_semver_mermaid.py`), and executing Stage D across 3 phased waves.

## Status

Accepted — supersedes the 6-workspace IA and browser-default behavior of [ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md); queued as Capability 32 in [ADR 9](0009-wsjf-feature-prioritization-matrix.md).
