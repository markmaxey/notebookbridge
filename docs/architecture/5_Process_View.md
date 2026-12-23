# 5. Process View

The Process View captures the dynamic runtime behavior of the [src/notebookbridge/](../../src/notebookbridge/) system, illustrating concurrency models, process boundaries, state transitions, atomic persistence, fault isolation, and retry flows.

## Table of Contents

- [1. Document Ingestion & Synchronization State Transitions](#1-document-ingestion--synchronization-state-transitions)
- [2. CLI Preflight Health, Session Authentication & 6-Probe Health Check Flow](#2-cli-preflight-health-session-authentication--6-probe-health-check-flow)
- [3. Document Consolidation & Composite Hashing Process Flow](#3-document-consolidation--composite-hashing-process-flow)
- [4. Atomic State Repository Persistence Flow](#4-atomic-state-repository-persistence-flow)
- [5. Resumable Session Checkpoint & Recovery Process Flow](#5-resumable-session-checkpoint--recovery-process-flow)
- [6. Ethical Crawling Policy & Fault Tolerance Flow](#6-ethical-crawling-policy--fault-tolerance-flow)
- [7. Thread-Safe Background Execution, Pure I-O DTO Marshaling & UI Loop Updates (Cap 25, 26 & 35)](#7-thread-safe-background-execution-pure-i-o-dto-marshaling--ui-loop-updates-cap-25-26--35)
- [8. Per-Session Flet Web Isolation & Spawn Parity (Capability 28)](#8-per-session-flet-web-isolation--spawn-parity-capability-28)
- [9. Watchlist Conditional Change-Detection & Summarization Flow (Capability 27)](#9-watchlist-conditional-change-detection--summarization-flow-capability-27)
- [10. Two-Phase Selective Pruning, Quota Preflight & Crash Reconciliation (Cap 30, 31 & 33)](#10-two-phase-selective-pruning-quota-preflight--crash-reconciliation-cap-30-31--33)
- [11. Standalone Desktop Launch, Zero-Blocker Defaults and 5-Destination Shell (Cap 32–35)](#11-standalone-desktop-launch-zero-blocker-defaults-and-5-destination-shell-cap-3235)
- [12. 3-Screen Wizard State Invalidation, Metadata Audit & 3-Way Pull State Machine (Cap 36–38)](#12-3-screen-wizard-state-invalidation-metadata-audit--3-way-pull-state-machine-cap-3638)
- [13. Centralized Modal Lifecycle, Background URL Crawl & OneDrive Hydration Flow (Cap 39) [Planned]](#13-centralized-modal-lifecycle-background-url-crawl--onedrive-hydration-flow-cap-39-planned)
- [14. Two-Tier Scan Cache, Desktop File Explorer & Daily Update Checker (Cap 43–44) [Planned]](#14-two-tier-scan-cache-desktop-file-explorer--daily-update-checker-cap-4344-planned)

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

## 2. CLI Preflight Health, Session Authentication & 6-Probe Health Check Flow

When running health checks or authentication, `PreflightValidator` executes synchronous pure-I/O probes verifying disk space, writable paths, Chromium session cookies, optional [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR, and network reachability.

```mermaid
sequenceDiagram
    autonumber
    actor User as CLI / GUI User
    participant CLI as notebookbridge CLI / GUI
    participant Val as PreflightValidator
    participant PW as PlaywrightNotebookLMGateway
    participant System as Local System & Chromium Profile

    alt 6-Probe Health Check
        User->>CLI: notebookbridge health / Click Run Health Check
        CLI->>Val: run_health_check() [Synchronous pure I/O]
        Val->>System: Probe 1 Disk space (<= 500ms)
        Val->>System: Probe 2 Writable storage paths (workspace/state/downloads)
        Val->>System: Probe 3 Playwright Chromium profile installation
        Val->>System: Probe 4 Session cookie health (<= 1.0s)
        Val->>System: Probe 5 Tesseract OCR subprocess guard (WARN if absent)
        Val->>System: Probe 6 Network reachability (notebooklm.google.com)
        Val-->>CLI: SystemHealthReport(probes, overall_status, fix_hints)
    else Persistent Authentication
        User->>CLI: notebookbridge auth
        CLI->>PW: authenticate(timeout_ms=120000)
        PW->>System: Open interactive Chromium context & persist session
        System-->>PW: Saved cookies in user_data_dir
        PW->>PW: close()
        PW-->>CLI: True
        CLI-->>User: Authentication verified (Exit code 0)
    end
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

## 7. Thread-Safe Background Execution, Pure I-O DTO Marshaling & UI Loop Updates (Cap 25, 26 & 35)

Under Capability 35, `PipelineCoordinator.run_background_task` dispatches worker functions into `asyncio.to_thread` performing pure I/O and returning plain DTOs without touching [Flet](https://flet.dev) controls. Completion callbacks execute on the UI loop and guard control updates with `getattr(ctrl, "page", None) is not None`.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop GUI User
    participant View as Flet View Controller
    participant Coord as PipelineCoordinator
    participant Worker as Background Worker Thread
    participant State as GuiWorkspaceState
    participant UI as Flet UI Controls

    User->>View: Click Action (Scan / Export / Compact / Merge)
    View->>View: Set in-flight busy lock & disable trigger button
    View->>Coord: run_background_task(pure_io_fn, on_complete, on_error)
    Coord->>Worker: Dispatch pure_io_fn() [Zero ft.Control touches]
    Worker->>Worker: Execute I/O, parsing, or network calls
    Worker-->>Coord: Return plain ResultDTO (or raise Exception)
    alt Worker Succeeds
        Coord->>Coord: Marshal to UI event loop
        Coord->>View: on_complete(result_dto)
        View->>State: Update workspace state
        opt Control is still mounted
            View->>UI: Check getattr(ctrl, page, None) is not None
            UI->>UI: Update progress bar (0.0) & enable buttons
            UI->>UI: ctrl.update()
        end
    else Worker Raises Exception
        Coord->>Coord: Marshal to UI event loop
        Coord->>View: on_error(exc)
        View->>UI: Render FriendlyErrorTranslator card & reset progress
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
    ClientA->>AppA: Navigate views & mutate state
    ClientA->>FletWeb: Disconnect
    FletWeb->>AppA: page_a.on_disconnect invokes _shutdown_session()

    ClientB->>FletWeb: WebSocket Connect
    FletWeb->>AppB: Instantiate fresh NotebookBridgeUniversalApp & main(page_b)
    AppB-->>ClientB: Starts cleanly on Update Notebook with active Coordinator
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

## 10. Two-Phase Selective Pruning, Quota Preflight & Crash Reconciliation (Cap 30, 31 & 33)

Under Capability 33, selective remote pruning executes a safe two-phase upload-before-delete cycle. If interrupted, `reconcile_pending_deletes()` guarantees crash reconciliation by completing Phase 2 deletions and running CAS vacuuming.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as GUI / CLI Operator
    participant Coord as NotebookSyncCoordinator
    participant Ledger as SyncLedgerService
    participant Target as NotebookLMTargetProvider
    participant Lib as SourceLibraryService

    opt Startup or CLI Reconcile Check
        Coord->>Ledger: reconcile_pending_deletes()
        loop For each bundle with pending_delete=True
            Coord->>Target: delete_source(old_remote_id) [404 treated as clean]
            Coord->>Ledger: clear_pending_delete(bundle_id)
            Coord->>Lib: vacuum(active_ledger)
        end
    end

    Operator->>Coord: remove_sources_from_notebook(slug, target_source_ids)
    Coord->>Ledger: find_affected_bundles(slug, target_source_ids)
    Coord->>Lib: resolve_surviving_siblings(bundle)
    Coord->>Target: Preflight quota check (< 50 sources)
    Coord->>Target: Phase 1 upload_source(replacement_bundle) yields new_remote_id
    Coord->>Ledger: mark_pending_delete(old_bundle_id, new_remote_id)
    Ledger->>Ledger: Persist sync_ledger.json & audit.jsonl
    Coord->>Target: Phase 2 delete_source(old_remote_id)
    Coord->>Ledger: commit_bundle_replacement(old_bundle_id, replacement_bundle)
    Coord->>Lib: vacuum(active_ledger)
    Coord-->>Operator: Selective pruning completed safely
```

---

## 11. Standalone Desktop Launch, Zero-Blocker Defaults and 5-Destination Shell (Cap 32–35)

Under Capabilities 32–35, launching `notebookbridge-gui` resolves storage paths via `platformdirs` (detecting legacy `~/.notebookbridge/` profiles first), auto-initializes folders without setup screens, lands immediately on `Update Notebook`, and renders the 5-destination Material 3 shell.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User / CI Runner
    participant CLI as notebookbridge gui
    participant Cfg as AppConfigStore
    participant App as NotebookBridgeUniversalApp
    participant Shell as Material 3 Shell

    User->>CLI: Launch notebookbridge-gui
    CLI->>Cfg: load_config()
    Cfg->>Cfg: Resolve platformdirs (user_data_dir & user_downloads_dir)
    Cfg->>Cfg: Detect legacy ~/.notebookbridge/ if present
    Cfg->>Cfg: Auto-create writable workspace/, state/, downloads/
    CLI->>App: run_universal_app(view=FLET_APP)
    App->>Shell: Mount 5-destination NavigationRail / NavigationBar
    Shell-->>User: Land directly on Update Notebook (Zero setup blocker)
```

---

## 12. 3-Screen Wizard State Invalidation, Metadata Audit & 3-Way Pull State Machine (Cap 36–38)

In Capabilities `36`–`38`, mutating Screen 1 staged sources invalidates `WizardState.compacted_bundles` and `verification_report` so Screen 2 enforces fresh lossless round-trip verification before advancing to Screen 3, while `MetadataAuditService` blocks sync whenever `blocking_count > 0` (`"Sync Anyway"` allowed only for warnings).

```mermaid
stateDiagram-v2
    [*] --> Screen1ChooseSources
    Screen1ChooseSources --> Screen2CleanInspect : Next clicked
    Screen2CleanInspect --> Screen1ChooseSources : Back clicked
    Screen2CleanInspect --> Screen2Verified : Lossless roundtrip passed
    Screen1ChooseSources --> Screen2CleanInspect : Staged mutation clears bundles
    Screen2Verified --> Screen3Destinations : Next enabled and clicked
    Screen3Destinations --> Screen2Verified : Back clicked
    Screen3Destinations --> MetadataAuditGate : Sync clicked
    MetadataAuditGate --> SyncBlocked : blocking_count > 0
    SyncBlocked --> MetadataAuditGate : Fix and Continue approved
    MetadataAuditGate --> ExecutingTargets : Passed or warning only Sync Anyway
    ExecutingTargets --> [*] : Sync complete and ProgressBar reset
```

---

## 13. Centralized Modal Lifecycle, Background URL Crawl & OneDrive Hydration Flow (Cap 39) [Planned]

In Capability `39` (`[Planned]`), every dialog opens and closes exclusively through `NotebookBridgeUniversalApp.open_dialog` / `close_dialog` (chained `on_dismiss` cleanup on `ESC`/scrim/button close with zero leaked `page.overlay` layers), while `URL` crawls and `Local Files & Folders` scans run asynchronously via `PipelineCoordinator.run_background_task` with cancellation, OneDrive cloud placeholder detection (`Download & Retry`), and structured plain-English error reporting:

```mermaid
stateDiagram-v2
    [*] --> DialogClosed
    DialogClosed --> DialogOpen : app.open_dialog(dlg, modal, on_dismiss)
    DialogOpen --> DialogClosing : Done or Cancel clicked or ESC pressed
    DialogClosing --> DialogClosed : Reentrancy guard pops dialog & prunes overlay

    [*] --> BackgroundCrawlIdle
    BackgroundCrawlIdle --> CrawlingInFlight : Start URL crawl (action button locked)
    CrawlingInFlight --> CrawlingCancelled : Cancel clicked (cancel_event.set)
    CrawlingInFlight --> CrawlSucceeded : documents > 0 (stage under origin_group)
    CrawlingInFlight --> CrawlFailed : 0 pages & DNS/HTTP/robots error
    CrawlingCancelled --> BackgroundCrawlIdle : Partial cleanup + ProgressBar(0.0)
    CrawlSucceeded --> BackgroundCrawlIdle : ProgressBar(0.0, visible=False)
    CrawlFailed --> BackgroundCrawlIdle : FriendlyErrorTranslator banner + ProgressBar(0.0)
```

---

## 14. Two-Tier Scan Cache, Desktop File Explorer & Daily Update Checker (Cap 43–44) [Planned]

In Capability `43` (`[Planned]`), `SourceLibrary` layers an atomic persisted two-tier scan cache (`mtime_ns + size` fast-path + SHA-256 verification) behind a Master-Detail Split Pane Explorer where row selection updates the tabbed **Content** / **Metadata** inspector without toggling batch-selection checkboxes. In Capability `44` (`[Planned]`), a daily background update checker queries GitHub Releases via an injected HTTP client and clock, verifies the SHA-256 checksum of any downloaded `.msi`, and invokes `msiexec /i <path> /passive` only after verification succeeds:

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User
    participant Explorer as Desktop File Explorer [Planned]
    participant Cache as Two-Tier Scan Cache [Planned]
    participant FS as Local Corpus FS
    participant Updater as UpdateChecker [Planned]
    participant GH as GitHub Releases API

    User->>Explorer: Open Library or Click Force Rescan
    Explorer->>Cache: scan(path, force_rescan)
    alt Corrupt JSON or schema mismatch
        Cache->>Cache: Log warning & fall back to fresh scan
    end
    Cache->>FS: stat(mtime_ns, size)
    alt Fast-path hit and not force_rescan
        Cache-->>Explorer: Return cached entry (hit)
    else Cache miss or force_rescan
        Cache->>FS: Read bytes & compute SHA-256
        Cache->>Cache: Atomic write scan_cache.json
        Cache-->>Explorer: Return updated entry (miss)
    end
    User->>Explorer: Click row filename
    Explorer-->>User: Update Content & Metadata tabs (checkbox unchanged)

    Note over Updater,GH: Daily background check (Cap 44.2 [Planned])
    activate Updater
    Updater->>GH: GET /releases/latest (injected clock + HTTP client)
    GH-->>Updater: Release JSON + SHA-256 digest
    alt Newer semver detected
        Updater->>GH: Download .msi asset
        Updater->>Updater: Verify SHA-256 checksum
        alt Checksum matches
            Updater-->>User: Prompt upgrade (msiexec /i <path> /passive)
        else Checksum mismatch or truncated
            Updater-->>User: Reject download & log error
        end
    end
    deactivate Updater
```
