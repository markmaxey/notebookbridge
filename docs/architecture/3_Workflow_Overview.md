# 3. Workflow Overview

## Table of Contents

- [Core Ingestion & Sync Workflow (Baseline)](#core-ingestion--sync-workflow-baseline)
- [Capability 29 Pre-Implementation Docs-Only GitHub PR Review Gate](#capability-29-pre-implementation-docs-only-github-pr-review-gate)
- [Capability 32 Use-Case Desktop Pipeline & JIT Setup (Planned)](#capability-32-use-case-desktop-pipeline--jit-setup-planned)
- [Workflow Step Summary](#workflow-step-summary)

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

This sequence diagram illustrates how the [Flet](https://flet.dev) Universal GUI (`UseCaseDestination` shell) executes end-user workflows safely via `PipelineCoordinator`, either locally or via `REMOTE_SERVER` HTTP/WebSocket dispatch to `WebDashboard`.

```mermaid
sequenceDiagram
    autonumber
    actor User as GUI User
    participant UI as Flet Use-Case Shell
    participant Coord as PipelineCoordinator
    participant Hub as HardenedEventHub
    participant Web as WebDashboard
    participant Backend as Parsers / Pruning / Consolidation / TargetProvider

    User->>UI: Click Execute Ingestion Job
    alt LOCAL_ENGINE Mode
        UI->>Coord: run_background_task(run_ingestion)
        Coord->>Hub: publish_sync(stage_progress, 20%)
        Hub-->>Web: call_soon_threadsafe to WS JSON frame
        Coord->>Backend: Parse, Scrub, Prune, Cluster & Consolidate
        Backend-->>Coord: ConsolidatedSource bundles
        Coord->>Backend: Upload via wired TargetProvider & save state.json
        Coord->>Hub: publish_sync(pipeline_completed, 100%)
        Hub-->>UI: Update ProgressBar & Clear Error Banner
    else REMOTE_SERVER Mode
        UI->>Coord: run_remote_ingestion(workspace_state, endpoint)
        Coord->>Web: HTTP POST /api/v1/jobs/ingest
        Web->>Backend: Execute Consolidation + build_target_provider
        Web->>Hub: await publish_event(pipeline_completed, 100%)
        Web-->>Coord: JSON summary (or HTTP 400 on DomainError)
        Coord-->>UI: Update ProgressBar / Global Error Banner
    end
```

---

### Capability 26 `$0.00` Media STT Fallback & Native Passthrough Workflow

```mermaid
sequenceDiagram
    autonumber
    actor User as Sources & Discovery User
    participant Media as MediaTranscriptExtractor
    participant STT as AudioSTTFallbackPipeline
    participant Whisper as FasterWhisperSTTEngine
    participant PW as PlaywrightNotebookLMGateway

    User->>Media: Extract YouTube / Vimeo / Podcast URL
    alt Tier 1 Native Captions Available
        Media-->>User: Return clean transcript text (multi-target portable)
    else Native Captions Missing
        Media->>STT: process_audio_fallback(url, downloads_dir, passthrough_gateway, allow_local_stt)
        alt Local Cached Transcript Exists
            STT-->>User: Reuse cached transcript
        else Local faster-whisper Available & allow_local_stt=True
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

### Capability 29 Pre-Implementation Docs-Only GitHub PR Review Gate

This workflow details the Stage C documentation review loop introduced by [ADR 0015](../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md) so humans review rendered specs, C4+4+1 [Mermaid](https://mermaid.js.org) diagrams, plans, and planned `.feature` scenarios on GitHub before Stage D coding starts.

```mermaid
sequenceDiagram
    autonumber
    actor Human as Human Reviewer
    participant Agent as OpenCode Coordinator
    participant Goldfish as Zero Context Goldfish Reviewer
    participant GitHub as GitHub PR / CI Gate

    Human->>Agent: Propose new Capability or Feature
    Agent-->>Human: Run interview and register WSJF ADR 0009
    Agent->>Goldfish: Audit EGM Spec via Pre Mortem and Review
    Goldfish-->>Agent: Findings resolved
    Agent->>Agent: Update diagrams, Planned Gherkin files, and Plan
    Agent->>GitHub: Push review branch and open Docs Review PR
    GitHub-->>Human: Run offline CI checks and render Mermaid diffs
    Human->>GitHub: Review diffs, comment, Approve and Merge PR
    GitHub-->>Agent: Docs PR merged to master
    Agent->>Agent: Execute Stage D TDD implementation
```

---

## Capability 32 Use-Case Desktop Pipeline & JIT Setup (Planned)

Defined in [ADR 0016](../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md), `[Planned - Cap 32]` streamlines desktop onboarding via minimal `config.json` (`AppConfigStore`), routes primary workflows into **3 Use Cases** (`UC-1`–`UC-3`) + **`Settings & Tools`**, and runs heavy scans asynchronously via `PipelineCoordinator.run_background_task` into isolated `notebooks/<notebook_slug>/` directories.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User
    participant App as NotebookBridgeUniversalApp
    participant Cfg as AppConfigStore Planned
    participant Coord as PipelineCoordinator
    participant Session as NotebookWorkspaceSession Planned
    participant Target as TargetProvider / Exporters

    User->>App: Launch notebookbridge-gui (FLET_APP)
    App->>Cfg: load_config()
    alt config.json incomplete
        App-->>User: Open ST-1 Setup and Preferences (No Email Required)
        User->>Cfg: Save writable folders and default target
    end
    App-->>User: Open UC-1 Import, Process and Export
    User->>App: Select files, bookmarks, or URLs (Step 1)
    App->>Coord: run_background_task(scan_or_parse_bookmarks)
    Coord-->>Session: Stage candidate_sources for active notebook_slug
    User->>App: Process onto Isolated Disk (Step 2)
    App->>Session: Write notebooks/slug/ and scoped state.json
    User->>App: Export to 0, 1, or N targets (Step 3)
    opt Selected target lacks credentials or vault path
        App-->>User: Prompt specialized settings Just-In-Time
    end
    App->>Target: Export to Disk, Obsidian, NotebookLM, AnythingLLM, or Cloud
    Target-->>App: Update Unified Bottom Status and Activity Bar
```

---

## Workflow Step Summary

1. **Pre-Flight Environment & Session Health Check:** `PreflightValidator` checks disk space (>1GB), PII email format, and [Google NotebookLM](https://notebooklm.google.com) session cookies (`check_session_health` / `notebookbridge auth`).
2. **Ethical Crawl Verification:** `EthicalCrawlingPolicy` parses `robots.txt` and enforces polite rate throttling before web crawling.
3. **Document Consolidation & Media Transcription:** `ConsolidationService` bundles documents under ~500,000 words; uncaptioned media routes through Tier 1 captions, local `$0.00` `faster-whisper`, or `$0.00` NotebookLM native passthrough.
4. **Idempotent Delta Sync Check:** `AtomicJsonStateRepository` loads `state.json`, compares SHA-256 `ContentHash` values, and skips unchanged bundles.
5. **UI Synchronization & Atomic Persist:** Wired `TargetProvider` (`PlaywrightNotebookLMGateway`, `AnythingLLMProvider`, `LocalRAGProvider`, `ObsidianTargetProvider`) uploads bundles and updates `state.json` atomically while streaming `HardenedEventHub` telemetry.
