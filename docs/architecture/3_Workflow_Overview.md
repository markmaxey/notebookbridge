# 3. Workflow Overview

## Core Ingestion & Sync Workflow (Layer 0 Baseline)

This sequence diagram illustrates the lifecycle of document extraction, validation, consolidation, state store lookup, and state persistence during an ingestion run.

```mermaid
sequenceDiagram
    autonumber
    participant CLI as CLI / User Launcher
    participant Val as PreflightValidator
    participant Policy as EthicalCrawlingPolicy
    participant Cons as ConsolidationService
    participant State as JsonStateRepository
    participant PW as PlaywrightNotebookLMGateway

    CLI->>Val: validate_environment(config, profile)
    Val-->>CLI: ValidationResult (OK)
    CLI->>Policy: check_crawl_allowed(target_url)
    Policy-->>CLI: Allowed (Delay 2s)
    CLI->>Cons: consolidate_documents(documents)
    Cons->>Cons: Compute composite SHA-256 ContentHash
    Cons-->>CLI: ConsolidatedSource bundle
    CLI->>State: load()
    State-->>CLI: IngestionState
    alt Hash changed or new source
        CLI->>PW: upload_source(notebook_id, consolidated_file)
        PW-->>CLI: notebooklm_source_id
        CLI->>State: update_entry(source_id, content_hash, notebooklm_source_id)
        CLI->>State: save(state) [Atomic rename]
    else Unchanged content hash
        CLI-->>CLI: Skip upload (Idempotent Delta Sync)
    end
```

---

### Capability 25 GUI-Orchestrated Pipeline Workflow `[Planned]`

This sequence diagram illustrates how the 6-workspace Flet GUI executes end-user workflows safely via `PipelineCoordinator` (`[Planned]`), streaming live updates through `HardenedEventHub` to both Flet and `WebDashboard`.

```mermaid
sequenceDiagram
    autonumber
    actor User as GUI User (Desktop / Mobile)
    participant UI as Flet 6-Workspace Shell
    participant Coord as PipelineCoordinator [Planned]
    participant Hub as HardenedEventHub
    participant Web as WebDashboard (WS /status)
    participant Backend as Parsers / Pruning / Consolidation / TargetProvider

    User->>UI: Click Execute Sync Pipeline
    UI->>Coord: run_background_task(run_ingestion)
    Coord->>Hub: publish_sync(stage_progress, 10%)
    Hub-->>Web: call_soon_threadsafe -> WS JSON frame
    Coord->>Backend: Parse, Scrub, Prune, Cluster & Consolidate
    Backend-->>Coord: ConsolidatedSource bundles
    Coord->>Backend: Upload via TargetProvider & save AtomicJsonStateRepository
    Coord->>Hub: publish_sync(stage_progress, 100%)
    Hub-->>UI: Update ProgressBar & Stage Status Label
    Hub-->>Web: Broadcast completion event to Chromium DOM
```

---

## Workflow Step Summary

1. **Pre-Flight Environment Check:** `PreflightValidator` checks disk space (>1GB), network reachability, Playwright browser status, and PII email format (`user@example.com`, `user2@example.com`).
2. **Ethical Crawl Verification:** `EthicalCrawlingPolicy` parses `robots.txt` and enforces polite rate throttling before web crawling.
3. **Document Consolidation:** `ConsolidationService` bundles individual source documents into composite Markdown files staying under ~500,000 words without splitting document boundaries.
4. **Idempotent Delta Sync Check:** `JsonStateRepository` loads `state.json`. The pipeline computes SHA-256 `ContentHash` for each consolidated bundle and compares it against saved state.
5. **UI Synchronization & Atomic Persist:** If modified or new, `PlaywrightNotebookLMGateway` uploads the source to NotebookLM. Upon success, `JsonStateRepository` atomically updates and persists `state.json`.
