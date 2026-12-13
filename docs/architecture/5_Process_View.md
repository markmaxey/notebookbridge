# 5. Process View

The Process View captures the dynamic runtime behavior of the `notebooklm` system, illustrating concurrency models, process boundaries, state transitions, atomic persistence, fault isolation, and retry flows.

## 1. Document Ingestion & Synchronization State Transitions

The system manages document lifecycle transitions via the `IngestionState` aggregate root and `JsonStateRepository`.

```mermaid
stateDiagram-v2
    [*] --> Unsynced : Source Document Discovered

    state Unsynced {
        [*] --> ComputingHash
        ComputingHash --> PendingRegistration : Hash Computed
    }

    PendingRegistration --> SyncingRemote : Gateway Invoked [Planned]
    SyncingRemote --> Synced : Upload Success & ID Assigned [Planned]
    SyncingRemote --> Failed : Upload Error / Rate Limit [Planned]

    state Synced {
        [*] --> Idle
        Idle --> CheckingHash : Sync Verification Triggered
        CheckingHash --> UpToDate : Content Hash Matches
        CheckingHash --> ContentChanged : Content Hash Differs
    }

    ContentChanged --> SyncingRemote : Re-upload Delta Payload [Planned]
    UpToDate --> Idle : No Operation Needed

    Failed --> SyncingRemote : Retried via Exponential Backoff [Planned]
    Failed --> Quarantine : Exceeded Max Retries [Planned]

    state StatePersistence {
        [*] --> ReadFile
        ReadFile --> InMemoryMap : Load Valid JSON
        ReadFile --> CorruptedState : JSON Decode Error
        CorruptedState --> StateError : Raise StateError
        InMemoryMap --> TempFileWrite : Save Triggered
        TempFileWrite --> AtomicReplace : Write state.json.tmp.uuid
        AtomicReplace --> [*] : Replace state.json
    }
```

---

## 2. CLI Preflight Health Check Process Flow

When the user runs `notebooklm test-health --path . --min-disk-gb 1.0`, the system inspects system resources before allowing pipeline execution.

```mermaid
sequenceDiagram
    autonumber
    actor CLI User
    participant CLI as notebooklm CLI (cli.py)
    participant Val as PreflightValidator (services/validation.py)
    participant System as System (shutil.disk_usage)

    CLI User->>CLI: notebooklm test-health --path . --min-disk-gb 1.0
    CLI->>Val: check_environment_health(path=".", min_disk_gb=1.0)
    Val->>System: shutil.disk_usage(resolved_path)
    alt Disk Inspection Success
        System-->>Val: Usage(free, total, used)
        Val->>Val: Compute free_gb & compare with min_disk_gb
        alt free_gb >= min_disk_gb
            Val-->>CLI: ValidationResult(is_valid=True, metrics={...})
            CLI-->>CLI User: Return exit code 0 (Health check passed)
        else free_gb < min_disk_gb
            Val-->>CLI: ValidationResult(is_valid=False, errors=["Disk space below minimum..."])
            CLI-->>CLI User: Return exit code 1 (Health check failed error)
        end
    else OSError / Path Access Error
        System-->>Val: OSError exception
        Val-->>CLI: ValidationResult(is_valid=False, errors=["Failed to inspect disk..."])
        CLI-->>CLI User: Return exit code 1 (Print error to stderr)
    end
```

---

## 3. Document Consolidation & Composite Hashing Process Flow

When consolidating raw source documents via `ConsolidationService`, documents are bundled dynamically up to the `max_words` limit (~500k words) without breaking document boundaries unless a single document exceeds the cap.

```mermaid
sequenceDiagram
    autonumber
    actor CLI User
    participant CLI as notebooklm CLI (cli.py)
    participant CS as ConsolidationService (services/consolidation.py)
    participant Doc as SourceDocument (domain/models.py)
    participant CSrc as ConsolidatedSource (domain/models.py)
    participant Hash as ContentHash (domain/models.py)

    CLI User->>CLI: notebooklm consolidate --source-file docs.json --max-words 500000
    CLI->>CLI: Load & deserialize docs.json into list[SourceDocument]
    CLI->>CS: consolidate(documents, notebook_name="default", max_words=500000)
    loop For each SourceDocument
        CS->>Doc: word_count
        alt doc_words > max_words
            CS->>CS: Flush any active pending bundle
            CS->>CS: _split_document_content(doc, max_words)
            loop For each chunk
                CS->>Hash: from_payload(chunk_text)
                Hash-->>CS: ContentHash
                CS->>CSrc: Instantiate ConsolidatedSource(chunk_id, content, composite_hash)
            end
        else current_bundle_words + doc_words <= max_words
            CS->>CS: Append doc to active pending bundle
        else current_bundle_words + doc_words > max_words
            CS->>CS: Flush active pending bundle
            CS->>Hash: from_payload(bundle_content)
            Hash-->>CS: Composite ContentHash
            CS->>CSrc: Instantiate ConsolidatedSource(bundle_id, content, composite_hash)
            CS->>CS: Start new bundle with doc
        end
    end
    CS->>CS: Flush final bundle
    CS-->>CLI: list[ConsolidatedSource]
    CLI-->>CLI User: Print summary & Return exit code 0
```

---

## 4. Atomic State Repository Persistence Flow

To prevent state file corruption during abrupt shutdowns or system crashes, `JsonStateRepository` enforces atomic temporary file writes followed by file replacements.

```mermaid
sequenceDiagram
    autonumber
    participant Client as Service / CLI Handler
    participant Repo as JsonStateRepository (adapters/json_state.py)
    participant FS as Local File System

    Client->>Repo: save(ingestion_state)
    Repo->>FS: mkdir(parents=True, exist_ok=True)
    Repo->>Repo: Generate temp filename (state.json.tmp.<uuid4>)
    Repo->>FS: Open temp_path for writing
    alt Successful Write
        Repo->>FS: json.dump(state_dict, temp_file, indent=2)
        Repo->>FS: Close temp_file
        Repo->>FS: temp_path.replace(target_file_path)
        FS-->>Repo: Atomic file replace completed
        Repo-->>Client: Save completed cleanly
    else Exception during write/flush
        Repo->>FS: Check if temp_path exists
        opt temp_path exists
            Repo->>FS: temp_path.unlink() (Cleanup partial temp file)
        end
        Repo-->>Client: Re-raise exception
    end
```

---

## 6. Resumable Session Checkpoint & Recovery Process Flow

`SessionRecoveryEngine` saves atomic checkpoints during document ingestion runs and recovers execution state after network drops or crashes.

```mermaid
sequenceDiagram
    autonumber
    actor User as CLI / GUI Launcher
    participant Engine as SessionRecoveryEngine (services/session_recovery.py)
    participant FS as Local File System (session_checkpoint.json)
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

## 5. Ethical Crawling Policy & Throttling Process Flow

`EthicalCrawlingPolicy` enforces rate limits and domain politeness before dynamic web scraping requests are issued.

```mermaid
sequenceDiagram
    autonumber
    participant Scraper as DynamicWebScraper [Planned]
    participant Policy as EthicalCrawlingPolicy (services/policy.py)
    participant Robot as RobotsParser [Planned]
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
    Policy-->>Scraper: Return crawl_delay (>= default_delay_seconds e.g. 2.0s)
    Scraper->>Scraper: sleep(crawl_delay)
    Scraper->>Target: Issue HTTP Request with Policy headers (User-Agent)
```

---

## 6. Fault Tolerance & Retry Flow [Planned - Layer 1]

When interacting with external NotebookLM Playwright sessions, transient network errors or rate limits are retried using Tenacity exponential backoff.

```mermaid
sequenceDiagram
    autonumber
    participant Engine as CheckpointService [Planned]
    participant GW as PlaywrightGateway [Planned]
    participant Remote as NotebookLM Remote Web App

    Engine->>GW: upload_source(notebook_id, content)
    loop Retry Loop (Tenacity: max_attempts=5, exponential_backoff)
        GW->>Remote: Playwright file upload interaction
        alt Remote Success
            Remote-->>GW: Source created (remote_source_id)
            GW-->>Engine: Return remote_source_id
        else Transient Network Error / Rate Limit (429)
            Remote-->>GW: Exception / Timeout
            GW->>GW: Compute exponential backoff delay (2s, 4s, 8s, 16s)
            GW->>GW: Wait delay
        end
    end
    alt Max Retries Exceeded
        GW-->>Engine: Raise MaxRetriesExceededError
        Engine->>Engine: Record checkpoint error & mark source failed
    end
```

---

## 7. Event-Loop-Safe Flet GUI Background Execution & Thread-Safe Event Bridge `[Planned - Cap 25]`

Because `DynamicWebScraper` and `PlaywrightNotebookLMGateway` use `sync_playwright()` while Flet runs an active `asyncio` event loop, `PipelineCoordinator` offloads all blocking workspace actions to worker threads and bridges `HardenedEventHub` events safely back to `WebDashboard` WebSocket queues.

```mermaid
sequenceDiagram
    autonumber
    actor User as Flet Desktop/Web User
    participant WS as Workspace Control Callback
    participant Coord as PipelineCoordinator [Planned]
    participant Worker as Worker Thread (asyncio.to_thread)
    participant Hub as HardenedEventHub [Planned Bridge]
    participant WSQ as WebDashboard WS Queue

    User->>WS: Click Action (Crawl / Prune / Sync / Studio)
    WS->>Coord: run_background_task(fn)
    alt Active Flet Event Loop
        Coord->>Worker: Schedule via page.run_task + asyncio.to_thread
        Worker->>Hub: publish_sync(PipelineEvent)
        Hub->>WSQ: loop.call_soon_threadsafe(queue.put_nowait, event)
        Worker-->>Coord: Return result or DomainError
        Coord->>WS: Update Flet controls or FriendlyErrorTranslator banner
    else Headless / Synchronous Tier 1 Test
        Coord->>Coord: Execute fn inline deterministically
        Coord->>Hub: publish_sync(PipelineEvent)
        Coord-->>WS: Return result immediately
    end
```
