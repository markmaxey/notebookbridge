# NotebookBridge Documentation Hub

Central documentation directory covering user guides, acceptance testing, Architectural Decision Records (ADRs), C4 + 4+1 architecture views, agent standards, backlog registers, and active design specs/plans.

```mermaid
flowchart TB
    Docs["docs/README.md"] --> User["USER_GUIDE.md, Quick Starts & ACCEPTANCE_TESTING.md"]
    Docs --> ADR["adr/README.md (Decisions & WSJF)"]
    Docs --> Arch["architecture/README.md (C4 + 4+1 Views)"]
    Docs --> Agents["agents/README.md (Repo Agent Standards)"]
    Docs --> Backlog["backlog/README.md (Tech Debt)"]
    Docs --> Quality["quality/README.md (Defect Retrospectives)"]
    Docs --> SP["superpowers/README.md (Active Specs & Plans)"]
    Docs --> Archive["archive/README.md (Completed History)"]
```

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [adr/README.md](adr/README.md) | Architectural Decision Records (`0001`–`0017`) and WSJF Capability/Feature matrix |
| [agents/README.md](agents/README.md) | Repository-local agent conventions for issue tracking, triage labels, and domain docs |
| [architecture/README.md](architecture/README.md) | C4 (`1`–`3`) and Kruchten 4+1 (`4`–`8`) architecture documentation and [Mermaid](https://mermaid.js.org) views |
| [archive/README.md](archive/README.md) | Archived WSJF Capabilities (`0`–`38`), completed specs, and completed plans |
| [backlog/README.md](backlog/README.md) | Deferred non-blocking technical debt register (`TD-xxx`) |
| [quality/README.md](quality/README.md) | Defect escape ledger and recurring-theme SDLC retrospectives |
| [superpowers/README.md](superpowers/README.md) | Active pre-code design specs and implementation plans |

## Key Guides

| File | Description |
| :--- | :--- |
| [QUICKSTART_GUI.md](QUICKSTART_GUI.md) | 5-minute visual walkthrough for desktop packages (`.msi`, `.dmg`, `.deb`, `.rpm`, `.tar.gz`/`.zip`) and WSL |
| [HELP_GUI.md](HELP_GUI.md) | Plain-English in-app desktop Help Guide referenced by `Help` and `(i)` tooltips |
| [QUICKSTART_CLI.md](QUICKSTART_CLI.md) | Quick start guide for developers, [uv](https://docs.astral.sh/uv/) environment setup, and CLI automation subcommands |
| [USE_CASES_GUI.md](USE_CASES_GUI.md) | Standalone Desktop GUI use-case flows (`Add & Sync Sources`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`) with [Mermaid](https://mermaid.js.org) diagrams |
| [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) | Canonical GUI user journey catalog (`<WORKFLOW>-<CLASS><N>`) mapped 1:1 to `@journey:*` tests and many-to-one to strict visual snapshots |
| [USE_CASES_CLI.md](USE_CASES_CLI.md) | CLI subcommands, chained `consolidate` flags, `pull` workflows, and call-sequence Mermaid diagrams |
| [TARGET_IMPORT_EXPORT_GUIDE.md](TARGET_IMPORT_EXPORT_GUIDE.md) | Step-by-step push & pull workflows for [Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), and Local RAG |
| [USER_GUIDE.md](USER_GUIDE.md) | End-user installation, CLI subcommands, and GUI setup manual |
| [USE_CASE_TRACEABILITY.md](USE_CASE_TRACEABILITY.md) | Master Capability & Feature (`0`–`32`) to Use-Case (`UC-1`–`UC-3`, `Settings & Tools`) traceability matrix and diagram |
| [ACCEPTANCE_TESTING.md](ACCEPTANCE_TESTING.md) | Zero-PII acceptance testing scope, hybrid smoke suite, and execution guide |
