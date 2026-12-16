# NotebookBridge CLI Use-Case Guide

This guide documents all command-line workflows in `notebookbridge` (`src/notebookbridge/cli/__init__.py`) and demonstrates how every GUI primary use case (`UC-1`–`UC-3`) and `Settings & Tools` helper (`ST-1`–`ST-3`) has full CLI parity ([ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)).

> *Implementation Status:* New verbs (`setup`, `recommend`, `merge`, `backup`) and chained `consolidate` flags (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`) are `Planned` under Feature `32.4` ([cli_use_case_parity.feature](../tests/features/core_domain/cli_use_case_parity.feature)).

## Table of Contents

- [1. CLI Use-Case & Command Parity Map](#1-cli-use-case--command-parity-map)
- [2. UC-1 CLI Flows: Import, Process & Export (Chained `consolidate`, `recommend`, `extract-notebook`, `backup`, `watch`)](#2-uc-1-cli-flows-import-process--export-chained-consolidate-recommend-extract-notebook-backup-watch)
- [3. UC-2 CLI Flow: Compact a Notebook (`consolidate --compact`)](#3-uc-2-cli-flow-compact-a-notebook-consolidate---compact)
- [4. UC-3 CLI Flow: Merge Notebooks (`merge`)](#4-uc-3-cli-flow-merge-notebooks-merge)
- [5. ST-1 to ST-3 CLI Flows: Setup, Metrics & Diagnostics](#5-st-1-to-st-3-cli-flows-setup-metrics--diagnostics)

---

## 1. CLI Use-Case & Command Parity Map

| Use Case / Tool | CLI Command(s) | Key Flags | Canonical Feature Spec |
| :--- | :--- | :--- | :--- |
| **UC-1 Import, Process & Export** | `consolidate`, `recommend`, `extract-notebook`, `backup`, `watch` | `--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`, `--install-schedule` | [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature), [cli_use_case_parity.feature](../tests/features/core_domain/cli_use_case_parity.feature) |
| **UC-2 Compact a Notebook** | `consolidate --compact` | `--replace-in-place`, `--new-notebook`, `--confirm`, `--dry-run` | [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature) |
| **UC-3 Merge Notebooks** | `merge` | `--source` (2+), `--dest`, `--allow-overwrite`, `--to-disk`, `--to-obsidian` | [uc_merge_notebooks_e2e.feature](../tests/features/e2e/uc_merge_notebooks_e2e.feature) |
| **ST-1 Setup & Auth** | `setup`, `auth` | `--zero-pii`, `--show`, `--reset`, `--workspace-dir`, `--default-target` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |
| **ST-2 Activity & Metrics** | `web-dashboard` | `--host`, `--port`, `--no-browser` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |
| **ST-3 Diagnostics & State** | `test-health`, `sync-state`, `bug-report` | `--path`, `--state-file`, `--out` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |

```mermaid
flowchart LR
    CLI["notebookbridge CLI"] --> Setup["setup / auth (ST-1)"]
    CLI --> UC1["consolidate / recommend / extract-notebook / backup / watch (UC-1)"]
    CLI --> UC2["consolidate --compact (UC-2)"]
    CLI --> UC3["merge (UC-3)"]
    CLI --> Ops["web-dashboard / test-health / sync-state / bug-report (ST-2 & ST-3)"]
    UC1 --> Disk["notebooks/<notebook_slug>/ + state.json"]
    UC2 --> Disk
    UC3 --> Disk
```

---

## 2. UC-1 CLI Flows: Import, Process & Export (Chained `consolidate`, `recommend`, `extract-notebook`, `backup`, `watch`)

Run the full 3-step pipeline in a single command or inspect similar resources before consolidating:

```bash
# 1. Discover similar resources by topic or seed URL
uv run notebookbridge recommend --topic "distributed consensus" --seed-url https://example.com/raft --max-results 10

# 2. Import bookmarks + local JSON, process onto isolated disk, export to Obsidian, and create backup
uv run notebookbridge consolidate \
  --notebook-name "Distributed Systems" \
  --bookmarks ~/Downloads/bookmarks.html \
  --source-file ./sources.json \
  --to-disk ~/NotebookBridge/workspace \
  --to-obsidian ~/ObsidianVault \
  --backup-dir ~/NotebookBridge/backups

# 3. Create an isolated local backup & Obsidian mirror for an existing notebook workspace
uv run notebookbridge backup \
  --notebook "Distributed Systems" \
  --source-dir ~/NotebookBridge/workspace/notebooks/distributed_systems \
  --backup-dir ~/NotebookBridge/backups \
  --to-obsidian ~/ObsidianVault

# 4. Schedule OS background auto-updates (cron / launchd / Task Scheduler)
uv run notebookbridge watch --install-schedule --schedule-frequency daily --notebook "Distributed Systems"
```

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant CLI as notebookbridge consolidate
    participant BM as BookmarkImporter
    participant Cons as ConsolidationService
    participant Exp as LocalNotebookExporter / ObsidianExporter
    participant State as AtomicJsonStateRepository

    Operator->>CLI: consolidate --notebook-name X --bookmarks ... --to-disk ... --to-obsidian ... --backup-dir ...
    CLI->>BM: Parse & validate bookmark export (exit 1 if missing)
    BM-->>CLI: Selected SourceDocuments
    CLI->>Cons: Consolidate & deduplicate into word-capped bundles
    Cons-->>CLI: ConsolidatedSource bundles
    CLI->>Exp: Write notebooks/<notebook_slug>/ + <vault>/<notebook_slug>/ + backup
    CLI->>State: Persist isolated notebooks/<notebook_slug>/state.json
    CLI-->>Operator: Exit 0 with resource accounting summary
```

---

## 3. UC-2 CLI Flow: Compact a Notebook (`consolidate --compact`)

Preview compaction savings first, then choose explicit in-place replacement (with confirmation + backup) or creation of a brand-new compacted notebook ([Google NotebookLM](https://notebooklm.google.com) / [Obsidian](https://obsidian.md) / [AnythingLLM](https://anythingllm.com)):

```bash
# Dry-run preview (no remote mutation)
uv run notebookbridge consolidate --notebook-name "Research Vault" --source-file ./sources.json --compact

# Confirmed in-place replacement (always creates local backup first)
uv run notebookbridge consolidate --notebook-name "Research Vault" --compact --replace-in-place --confirm --backup-dir ./backups

# Create a brand-new compacted notebook (lists any unextractable items kept only in original)
uv run notebookbridge consolidate --notebook-name "Research Vault" --compact --new-notebook "Research Vault (Compacted)"
```

---

## 4. UC-3 CLI Flow: Merge Notebooks (`merge`)

Combine 2 or more notebooks with automatic deduplication, unextractable warnings, and overwrite protection:

```bash
uv run notebookbridge merge \
  --source ./notebooks/notebook_a \
  --source ./notebooks/notebook_b \
  --dest "Unified Research" \
  --to-disk ~/NotebookBridge/workspace \
  --to-obsidian ~/ObsidianVault
```

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant CLI as notebookbridge merge
    participant Merge as MultiNotebookConsolidationEngine
    participant Exp as Disk & Obsidian Exporters

    Operator->>CLI: merge --source nb_a --source nb_b --dest "Unified"
    CLI->>Merge: validate_merge_destination_name() + check unextractable items
    alt Collision and no --allow-overwrite
        Merge-->>CLI: Collision detected (suggest dated name)
        CLI-->>Operator: Exit 1 with explicit overwrite guidance
    else Valid Destination
        Merge-->>CLI: Deduplicated bundles + word savings
        CLI->>Exp: Write notebooks/unified/ + optional Obsidian vault
        CLI-->>Operator: Exit 0 with merge summary
    end
```

---

## 5. ST-1 to ST-3 CLI Flows: Setup, Metrics & Diagnostics

```bash
# ST-1: Initialize minimal zero-PII config.json (no email required), inspect, or non-destructively reset
uv run notebookbridge setup --zero-pii --workspace-dir ~/NotebookBridge --default-target disk_only
uv run notebookbridge setup --show
uv run notebookbridge setup --reset   # Resets config.json only; preserves state.json and notebooks/

# ST-1: Authenticate Playwright browser session when targeting Google NotebookLM
uv run notebookbridge auth --timeout 120

# ST-2: Launch FastAPI WebDashboard for live WebSocket telemetry
uv run notebookbridge web-dashboard --host 127.0.0.1 --port 8000 --no-browser

# ST-3: Health check, state inspection, and PII-scrubbed GitHub bug report
uv run notebookbridge test-health --path . --min-disk-gb 1.0
uv run notebookbridge sync-state --state-file state.json
uv run notebookbridge bug-report --message "Sync issue" --out ./bug_report.md
```
