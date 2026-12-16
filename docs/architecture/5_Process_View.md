# 5. Process View

The Process View captures the dynamic runtime behavior of the [src/notebookbridge/](../../src/notebookbridge/) system, illustrating concurrency models, process boundaries, state transitions, atomic persistence, fault isolation, and retry flows.

## Table of Contents

- [1. Document Ingestion & Synchronization State Transitions](#1-document-ingestion--synchronization-state-transitions)
- [2. CLI Preflight Health & Session Authentication Process Flow](#2-cli-preflight-health--session-authentication-process-flow)
- [3. Document Consolidation & Composite Hashing Process Flow](#3-document-consolidation--composite-hashing-process-flow)
- [4. Atomic State Repository Persistence Flow](#4-atomic-state-repository-persistence-flow)
- [5. Resumable Session Checkpoint & Recovery Process Flow](#5-resumable-session-checkpoint--recovery-process-flow)
- [6. Ethical Crawling Policy & Fault Tolerance Flow](#6-ethical-crawling-policy--fault-tolerance-flow)
- [7. Event-Loop-Safe Flet GUI Execution, Global Error Sync & `REMOTE_SERVER` Dispatch (Cap 25 & 26)](#7-event-loop-safe-flet-gui-execution-global-error-sync--remote_server-dispatch-cap-25--26)
- [8. Per-Session Flet Web Isolation & Spawn Parity (Capability 28)](#8-per-session-flet-web-isolation--spawn-parity-capability-28)
- [9. Watchlist Conditional Change-Detection & Summarization Flow (Capability 27)](#9-watchlist-conditional-change-detection--summarization-flow-capability-27)
- [10. Logical Idempotency, Version Replacement & Two-Phase Mutation Compaction (Cap 30 & 31)](#10-logical-idempotency-version-replacement--two-phase-mutation-compaction-cap-30--31)
- [11. Standalone Desktop Launch, Minimal Config and Async UC-1 Scan (Cap 32 Planned)](#11-standalone-desktop-launch-minimal-config-and-async-uc-1-scan-cap-32-planned)

## 1. Document Ingestion & Synchronization State Transitions

The system manages document lifecycle transitions via `IngestionState` and `AtomicJsonStateRepository`.

```mermaid
stateDiagram-v2
    [*] --> Unsynced : Source Document Discovered

    state Unsynced {
        [*] --> ComputingHash
        ComputingHash --> PendingRegistration : Hash Computed
    }

    PendingRegistration --> SyncingRemote : TargetProvider Invoked
    SyncingRemote --> Synced : Upload Success & ID Assigned
    SyncingRemote --> Failed : Upload Error / Rate Limit

    state Synced {
        [*] --> Idle
        Idle --> CheckingHash : Sync Verification Triggered
        CheckingHash --> UpToDate : Content Hash Matches
        CheckingHash --> ContentChanged : Content Hash Differs
    }

    ContentChanged --> SyncingRemote : Reupload Delta Payload
    UpToDate --> Idle : No Operation Needed

    Failed --> SyncingRemote : Retried via Exponential Backoff
    Failed --> Quarantine : Exceeded Max Retries

    state StatePersistence {
        [*] --> ReadFile
        ReadFile --> InMemoryMap : Load Valid JSON
        ReadFile --> CorruptedState : JSON Decode Error
        CorruptedState --> StateError : Raise StateError
        InMemoryMap --> TempFileWrite : Save Triggered
        TempFileWrite --> AtomicReplace : Write temporary file
        AtomicReplace --> [*] : Replace target file
    }
```

---

## 2. CLI Preflight Health & Session Authentication Process Flow

When the operator runs `notebookbridge test-health` or `notebookbridge auth`, the CLI validates environment readiness and [Google NotebookLM](https://notebooklm.google.com) persistent Chromium cookies.

```mermaid
sequenceDiagram
    autonumber
    actor CLIUser as CLI User
    participant CLI as notebookbridge CLI
    participant Val as PreflightValidator
    participant PW as PlaywrightNotebookLMGateway
    participant System as System Chromium Profile

    CLIUser->>CLI: notebookbridge test-health --path . --min-disk-gb 1.0
    CLI->>Val: check_environment_health(path=".", min_disk_gb=1.0)
    Val->>System: shutil.disk_usage(resolved_path)
    System-->>Val: Usage(free, total, used)
    Val-->>CLI: ValidationResult(is_valid=True/False)
    CLI-->>CLIUser: Exit code 0 or 1

    CLIUser->>CLI: notebookbridge auth --user-data-dir ~/.config/notebooklm/playwright
    CLI->>PW: authenticate(timeout_ms=120000)
    PW->>System: Open interactive Chromium context & wait for session
    System-->>PW: Saved cookies in user_data_dir
    PW->>PW: close()
    PW-->>CLI: True
    CLI-->>CLIUser: Authentication verified (Exit code 0)
```

---

## 3. Document Consolidation & Composite Hashing Process Flow

When consolidating raw source documents via `ConsolidationService`, documents are bundled dynamically up to the `max_words` limit (~500k words) without breaking document boundaries unless a single document exceeds the cap.

```mermaid
sequenceDiagram
    autonumber
    actor CLIUser as CLI User
    participant CLI as notebookbridge CLI
    participant CS as ConsolidationService
    participant Doc as SourceDocument
    participant CSrc as ConsolidatedSource
    participant Hash as ContentHash

    CLIUser->>CLI: notebookbridge consolidate --source-file docs.json --max-words 500000
    CLI->>CLI: Load & deserialize docs.json into list[SourceDocument]
    CLI->>CS: consolidate(documents, notebook_name="default", max_words=500000)
    loop For each SourceDocument
        CS->>Doc: word_count
        alt doc_words > max_words
            CS->>CS: Flush pending bundle & split content
            CS->>Hash: from_payload(chunk_text)
            Hash-->>CS: ContentHash
            CS->>CSrc: Instantiate ConsolidatedSource
        else current_bundle_words + doc_words <= max_words
            CS->>CS: Append doc to active pending bundle
        else current_bundle_words + doc_words > max_words
            CS->>Hash: from_payload(bundle_content)
            Hash-->>CS: Composite ContentHash
            CS->>CSrc: Instantiate ConsolidatedSource & start new bundle
        end
    end
    CS-->>CLI: list[ConsolidatedSource]
    CLI-->>CLIUser: Print summary & Return exit code 0
```

---

## 4. Atomic State Repository Persistence Flow

To prevent state file corruption during abrupt shutdowns or system crashes, `AtomicJsonStateRepository` enforces atomic temporary file writes followed by file replacements.

```mermaid
sequenceDiagram
    autonumber
    participant Client as Service / CLI / GUI Coordinator
    participant Repo as AtomicJsonStateRepository
    participant FS as Local File System

    Client->>Repo: save(ingestion_state)
    Repo->>FS: mkdir(parents=True, exist_ok=True)
    Repo->>Repo: Generate temp filename (state.json.tmp.<uuid4>)
    Repo->>FS: Open temp_path for writing
    alt Successful Write
        Repo->>FS: json.dump(state_dict, temp_file, indent=2)
        Repo->>FS: temp_path.replace(target_file_path)
        FS-->>Repo: Atomic file replace completed
        Repo-->>Client: Save completed cleanly
    else Exception during write/flush
        opt temp_path exists
            Repo->>FS: temp_path.unlink()
        end
        Repo-->>Client: Re-raise StateError / OSError
    end
```

---

## 5. Resumable Session Checkpoint & Recovery Process Flow

`SessionRecoveryEngine` saves atomic checkpoints during document ingestion runs and recovers execution state after network drops or crashes.

```mermaid
sequenceDiagram
    autonumber
    actor User as CLI / GUI Launcher
    participant Engine as SessionRecoveryEngine
    participant FS as Local session_checkpoint.json
    participant Pipeline as Batch Ingestion Pipeline

    User->>Engine: load_checkpoint()
    Engine->>FS: Read session_checkpoint.json
    alt Checkpoint exists & unexpired (TTL <= 24h) & config_hash matches
        Engine-->>User: Return active SessionCheckpoint
        User->>Pipeline: Resume run skipping completed_source_ids
    else Checkpoint missing, expired, or config_hash mismatch
        Engine->>FS: Purge invalid/expired checkpoint if exists
        Engine-->>User: Return None (Start Fresh Run)
        User->>Engine: create_checkpoint(session_id, config_data)
        Engine->>FS: Atomic write session_checkpoint.json (.tmp -> replace)
    end
    loop For each source document
        Pipeline->>Pipeline: Process SourceDocument
        Pipeline->>Engine: record_progress(session_id, source_id, step="parsed")
        Engine->>FS: Atomic write session_checkpoint.json
    end
    Pipeline->>Engine: purge_checkpoint()
    Engine->>FS: Unlink session_checkpoint.json
```

---

## 6. Ethical Crawling Policy & Fault Tolerance Flow

`EthicalCrawlingPolicy` enforces rate limits and domain politeness before dynamic web scraping requests are issued, and transient gateway errors are retried with exponential backoff.

```mermaid
sequenceDiagram
    autonumber
    participant Scraper as DynamicWebScraper
    participant Policy as EthicalCrawlingPolicy
    participant Robot as RobotFileParser
    participant Target as External Web Server

    Scraper->>Policy: can_fetch(target_url)
    Policy->>Policy: Parse scheme & netloc from target_url
    alt Invalid Scheme / URL Syntax
        Policy-->>Scraper: Return False (Reject crawl)
    else Respect robots.txt Enabled
        Policy->>Robot: Check cached robots.txt for domain
        alt Crawl Disallowed by robots.txt
            Robot-->>Policy: Disallowed
            Policy-->>Scraper: Return False
        else Crawl Allowed
            Robot-->>Policy: Allowed
            Policy-->>Scraper: Return True
        end
    end

    Scraper->>Policy: get_crawl_delay(target_url)
    Policy-->>Scraper: Return crawl_delay
    Scraper->>Target: Issue HTTP Request with Policy headers
```

---

## 7. Event-Loop-Safe Flet GUI Execution, Global Error Sync & `REMOTE_SERVER` Dispatch (Cap 25 & 26)

Because `DynamicWebScraper` and `PlaywrightNotebookLMGateway` use `sync_playwright()` while [Flet](https://flet.dev) runs an active `asyncio` event loop, `PipelineCoordinator` offloads blocking actions to worker threads, bridges `HardenedEventHub` events to `WebDashboard`, and syncs `_error_banner_container` across all 6 workspaces.

```mermaid
sequenceDiagram
    autonumber
    actor User as Flet Desktop/Web User
    participant WS as Workspace Control Callback
    participant App as NotebookBridgeUniversalApp
    participant Coord as PipelineCoordinator
    participant Hub as HardenedEventHub
    participant Web as WebDashboard ASGI Server

    User->>WS: Click Action (Crawl / Prune / Sync / Studio)
    WS->>Coord: run_background_task(fn)
    alt Active Flet Event Loop (LOCAL_ENGINE)
        Coord->>Hub: publish_sync(PipelineEvent)
        Hub->>Web: loop.call_soon_threadsafe(queue.put_nowait, event)
        Coord-->>WS: Complete or call BaseWorkspace.record_error()
        WS->>App: _sync_error_banner()
    else REMOTE_SERVER Mode
        Coord->>Web: HTTP POST /api/v1/jobs/ingest
        Web-->>Coord: JSON result or HTTP 400 error
        Coord-->>App: Update ProgressBar / Global Error Banner
    end
```

---

## 8. Per-Session Flet Web Isolation & Spawn Parity (Capability 28)

When `run_universal_app(web=True)` serves multiple browser connections, `build_web_session_entrypoint(form_factor)` creates an isolated `NotebookBridgeUniversalApp` and `PipelineCoordinator` per WebSocket client so disconnecting one session never resets or terminates another session. Additionally, `ParallelExtractor(..., mp_start_method="spawn")` validates start methods and passes explicit `mp_context` instances for macOS/Windows process-pool parity on Linux.

```mermaid
sequenceDiagram
    autonumber
    actor ClientA as Browser Client A
    actor ClientB as Browser Client B
    participant FletWeb as ft_app.run Session Entrypoint
    participant AppA as Session A App
    participant AppB as Session B App

    ClientA->>FletWeb: WebSocket Connect
    FletWeb->>AppA: Instantiate NotebookBridgeUniversalApp & main(page_a)
    ClientA->>AppA: Navigate workspaces & mutate state
    ClientA->>FletWeb: Disconnect
    FletWeb->>AppA: page_a.on_disconnect invokes _shutdown_session()

    ClientB->>FletWeb: WebSocket Connect
    FletWeb->>AppB: Instantiate fresh NotebookBridgeUniversalApp & main(page_b)
    AppB-->>ClientB: Starts cleanly on Setup & Presets with active Coordinator
```

---

## 9. Watchlist Conditional Change-Detection & Summarization Flow (Capability 27)

`WatchlistMonitorService` runs on `TrayScheduler` ticks or CLI/GUI requests, checks `ETag` / `Last-Modified` and SHA-256 hashes, computes `ContentDelta` via `ContentDiffAnalyzer`, uploads `"What's New"` bundles, invokes `PlaywrightNotebookLMGateway.summarize_changes()`, archives Markdown summaries, and dispatches Tray + HMAC Webhook alerts.

```mermaid
sequenceDiagram
    autonumber
    actor Trigger as TrayScheduler / CLI / GUI
    participant Mon as WatchlistMonitorService
    participant Store as AtomicWatchlistRepository
    participant Dedup as DeduplicationService
    participant Diff as ContentDiffAnalyzer
    participant GW as PlaywrightNotebookLMGateway
    participant Alert as Tray & WebhookRelayHub

    Trigger->>Mon: run_cycle()
    Mon->>Store: load_entries() & load_baseline(entry_id)
    Mon->>Mon: Conditional HTTP GET (If-None-Match / If-Modified-Since)
    alt HTTP 304 or Hash Unchanged
        Mon-->>Trigger: SourceChangeStatus.UNCHANGED (skip upload)
    else Content Added or Modified
        Mon->>Dedup: classify_source_change(doc, state)
        Mon->>Diff: compute_delta(baseline, current) & package_delta_bundles()
        Mon->>GW: upload_source(nb_id, delta_doc) & summarize_changes(nb_id, delta_docs)
        Mon->>Store: save_summary_markdown() & update_baseline()
        Mon->>Alert: notify() & dispatch_event(summary_generated)
    end
```

---

## 10. Logical Idempotency, Version Replacement & Two-Phase Mutation Compaction (Cap 30 & 31)

When any source is added, version-upgraded, or deleted, `DeduplicationService` computes `Logical Content Hash` values and `DocumentVersionInfo` (strictly skipping annual/quarterly reports), and `SingleNotebookCompactionEngine` executes a pre-mutation backup followed by two-phase upload-then-prune across under-capacity bundles.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as GUI / CLI Operator
    participant Dedup as DeduplicationService
    participant Compact as SingleNotebookCompactionEngine
    participant Target as TargetProvider
    participant Repo as AtomicJsonStateRepository

    Operator->>Dedup: classify_source_change(doc, state)
    alt Whitespace/CRLF-only edit matching logical_hash
        Dedup-->>Operator: UNCHANGED (skip upload)
    else Annual/Quarterly periodic report
        Dedup-->>Operator: NEW or MODIFIED (preserve all periods)
    else Non-periodic newer version or mutation
        Dedup-->>Operator: VERSION_UPGRADE / ADD / DELETE
        Operator->>Compact: apply_source_mutations(notebook, mutations)
        Compact->>Compact: create_local_backup() & bin-pack under-capacity bundles
        Compact->>Target: Phase 1 upload_document(bundle) -> remote_source_id
        alt All Phase 1 uploads succeed
            Compact->>Target: Phase 2 delete_source(notebook_id, obsolete_id)
            Compact->>Repo: save(state with logical_hash, url, remote_source_id)
        else Any Phase 1 upload fails
            Compact-->>Operator: Abort safely (existing remote bundles untouched)
        end
    end
```

---

## 11. Standalone Desktop Launch, Minimal Config and Async UC-1 Scan (Cap 32 Planned)

Under `[Planned - Cap 32]`, launching `notebookbridge-gui` mounts `ft.AppView.FLET_APP` via `flet-desktop` (falling back to `--web` only on headless/WSL or explicit `--web` flag; CI probes native window startup with `--desktop-smoke-timeout`), routes first-run users with incomplete `config.json` to `ST-1`, and offloads folder/bookmark scans through `PipelineCoordinator.run_background_task` into isolated `NotebookWorkspaceSession` storage.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User / CI Runner
    participant CLI as notebookbridge gui
    participant App as NotebookBridgeUniversalApp
    participant Cfg as AppConfigStore Planned
    participant Coord as PipelineCoordinator
    participant Session as NotebookWorkspaceSession Planned

    User->>CLI: Launch notebookbridge-gui
    alt Display active and flet_desktop installed
        CLI->>App: run_universal_app(view=FLET_APP)
    else Headless / WSL or --web
        CLI->>App: run_universal_app(view=WEB_BROWSER)
    end
    App->>Cfg: load_config()
    alt Incomplete config.json
        App-->>User: Open ST-1 Setup and Preferences (No Email Gate)
    else Completed config.json
        App-->>User: Open UC-1 Import, Process and Export
    end
    User->>App: Select folder or bookmark export in Step 1
    App->>Coord: run_background_task(load_candidate_sources_or_bookmarks)
    Coord-->>Session: Isolate staged sources in sessions[notebook_slug]
    Session-->>App: Update Unified Bottom Status and Activity Bar
```
