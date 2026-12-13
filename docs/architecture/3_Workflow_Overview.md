# 3. Workflow Overview

## Core Ingestion & Sync Workflow (Baseline)

This sequence diagram illustrates the lifecycle of document extraction, validation, consolidation, state store lookup, and state persistence during an ingestion run.

```mermaid
sequenceDiagram
    autonumber
    participant CLI as CLI / User Launcher
    participant Val as PreflightValidator
    participant Policy as EthicalCrawlingPolicy
    participant Cons as ConsolidationService
    participant State as AtomicJsonStateRepository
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
        PW-->>CLI: remote_source_id
        CLI->>State: register_source(source_id, content_hash, remote_source_id)
        CLI->>State: save(state) [Atomic rename]
    else Unchanged content hash
        CLI-->>CLI: Skip upload (Idempotent Delta Sync)
    end
```

---

### Capability 25 & 26 GUI-Orchestrated Local & `REMOTE_SERVER` Workflow

This sequence diagram illustrates how the 6-workspace Flet GUI executes end-user workflows safely via `PipelineCoordinator`, either locally or via `[Planned - Cap 26]` `REMOTE_SERVER` HTTP/WebSocket dispatch to `WebDashboard`.

```mermaid
sequenceDiagram
    autonumber
    actor User as GUI User (Desktop / Mobile)
    participant UI as Flet 6-Workspace Shell
    participant Coord as PipelineCoordinator
    participant Hub as HardenedEventHub
    participant Web as WebDashboard (POST /api/v1/jobs/ingest [Planned])
    participant Backend as Parsers / Pruning / Consolidation / TargetProvider

    User->>UI: Click Execute Ingestion Job
    alt LOCAL_ENGINE Mode
        UI->>Coord: run_background_task(run_ingestion)
        Coord->>Hub: publish_sync(stage_progress, 20%)
        Hub-->>Web: call_soon_threadsafe -> WS JSON frame
        Coord->>Backend: Parse, Scrub, Prune, Cluster & Consolidate
        Backend-->>Coord: ConsolidatedSource bundles
        Coord->>Backend: Upload via wired TargetProvider & save state.json
        Coord->>Hub: publish_sync(pipeline_completed, 100%)
        Hub-->>UI: Update ProgressBar & Clear Error Banner
    else REMOTE_SERVER Mode [Planned - Cap 26]
        UI->>Coord: run_remote_ingestion(workspace_state, endpoint)
        Coord->>Web: HTTP POST /api/v1/jobs/ingest
        Web->>Backend: Execute Consolidation + build_target_provider
        Web->>Hub: await publish_event(pipeline_completed, 100%)
        Web-->>Coord: JSON summary (or HTTP 400 on DomainError)
        Coord-->>UI: Update ProgressBar / Global Error Banner
    end
```

---

### Capability 26 `$0.00` Media STT Fallback & Native Passthrough Workflow `[Planned - Cap 26]`

```mermaid
sequenceDiagram
    autonumber
    actor User as Sources & Discovery User
    participant Media as MediaTranscriptExtractor
    participant STT as AudioSTTFallbackPipeline
    participant Whisper as FasterWhisperSTTEngine [Planned]
    participant PW as PlaywrightNotebookLMGateway [Planned]

    User->>Media: Extract YouTube / Vimeo / Podcast URL
    alt Tier 1 Native Captions Available
        Media-->>User: Return clean transcript text (multi-target portable)
    else Native Captions Missing
        Media->>STT: process_audio_fallback(url, downloads_dir, passthrough_gateway)
        alt Local Cached Transcript Exists
            STT-->>User: Reuse cached transcript
        else Local faster-whisper Available
            STT->>STT: _download_audio(url, audio_path)
            STT->>Whisper: transcribe(audio_path) [$0.00]
            Whisper-->>STT: Transcript text
            STT-->>User: Write transcript_path & return AudioFallbackResult
        else NotebookLM Native Passthrough Enabled
            STT->>PW: upload_media_source(notebook_id, media_url) [$0.00]
            PW-->>STT: remote_source_id (no local download / no cache write)
            STT-->>User: AudioFallbackResult(status=passthrough_notebooklm)
        else Neither Local STT Nor Passthrough Available
            STT-->>User: Raise MediaExtractionError (actionable guidance)
        end
    end
```

---

## Workflow Step Summary

1. **Pre-Flight Environment & Session Health Check:** `PreflightValidator` checks disk space (>1GB), PII email format, and Google NotebookLM session cookies (`check_session_health` / `notebookbridge auth` `[Planned]`).
2. **Ethical Crawl Verification:** `EthicalCrawlingPolicy` parses `robots.txt` and enforces polite rate throttling before web crawling.
3. **Document Consolidation & Media Transcription:** `ConsolidationService` bundles documents under ~500,000 words; uncaptioned media routes through Tier 1 captions, local `$0.00` `faster-whisper` (`[Planned]`), or `$0.00` NotebookLM native passthrough (`[Planned]`).
4. **Idempotent Delta Sync Check:** `AtomicJsonStateRepository` loads `state.json`, compares SHA-256 `ContentHash` values, and skips unchanged bundles.
5. **UI Synchronization & Atomic Persist:** Wired `TargetProvider` (`PlaywrightNotebookLMGateway`, `AnythingLLMProvider`, `LocalRAGProvider`, `ObsidianTargetProvider`) uploads bundles and updates `state.json` atomically while streaming `HardenedEventHub` telemetry.
