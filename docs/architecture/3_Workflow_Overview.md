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

## Workflow Step Summary

1. **Pre-Flight Environment Check:** `PreflightValidator` checks disk space (>1GB), network reachability, Playwright browser status, and PII email format (`user@example.com`, `user2@example.com`).
2. **Ethical Crawl Verification:** `EthicalCrawlingPolicy` parses [robots.txt](robots.txt) and enforces polite rate throttling before web crawling.
3. **Document Consolidation:** `ConsolidationService` bundles individual source documents into composite Markdown files staying under ~500,000 words without splitting document boundaries.
4. **Idempotent Delta Sync Check:** `JsonStateRepository` loads [state.json](state.json). The pipeline computes SHA-256 `ContentHash` for each consolidated bundle and compares it against saved state.
5. **UI Synchronization & Atomic Persist:** If modified or new, `PlaywrightNotebookLMGateway` uploads the source to NotebookLM. Upon success, `JsonStateRepository` atomically updates and persists [state.json](state.json).
