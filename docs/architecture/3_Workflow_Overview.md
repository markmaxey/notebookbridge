# 3. Workflow Overview

## Table of Contents

- [Core Ingestion & Sync Workflow (Baseline)](#core-ingestion--sync-workflow-baseline)
- [Capability 25 & 26 GUI-Orchestrated Local & REMOTE_SERVER Workflow](#capability-25--26-gui-orchestrated-local--remote_server-workflow)
- [Capability 26 $0.00 Media STT Fallback & Native Passthrough Workflow](#capability-26-000-media-stt-fallback--native-passthrough-workflow)
- [Capability 29 Pre-Implementation Docs-Only GitHub PR Review Gate](#capability-29-pre-implementation-docs-only-github-pr-review-gate)
- [Capability 32 Use-Case Desktop Pipeline & JIT Setup](#capability-32-use-case-desktop-pipeline--jit-setup)
- [Capability 33 Source Library Metadata Filtering, Reuse & CAS Storage Workflow](#capability-33-source-library-metadata-filtering-reuse--cas-storage-workflow)
- [Capability 33 Multi-Notebook Export-Time Compaction & Sync Ledger Workflow](#capability-33-multi-notebook-export-time-compaction--sync-ledger-workflow)
- [Capability 33 Two-Phase Selective Remote Pruning & Safe Local Deletion Workflow](#capability-33-two-phase-selective-remote-pruning--safe-local-deletion-workflow)
- [Capability 34 6-Probe Health Check & Zero-gh 2-Step Bug Reporting Workflow](#capability-34-6-probe-health-check--zero-gh-2-step-bug-reporting-workflow)
- [Capability 36–38 3-Screen Wizard, Lossless Verification & Metadata Audit Workflow](#capability-3638-3-screen-wizard-lossless-verification--metadata-audit-workflow)
- [Capability 37 Unified Connections & Bidirectional Target Pull Workflow](#capability-37-unified-connections--bidirectional-target-pull-workflow)
- [Capability 39 Transcription Waterfall, Background URL Crawl & JIT Browser Auth Workflow [Planned]](#capability-39-transcription-waterfall-background-url-crawl--jit-browser-auth-workflow-planned)
- [Capability 46 Add & Sync Redesign, Browse Local Library & Bundle Inspector Workflow [Planned]](#capability-46-add--sync-redesign-browse-local-library--bundle-inspector-workflow-planned)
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

## Capability 25 & 26 GUI-Orchestrated Local & REMOTE_SERVER Workflow

This sequence diagram illustrates how the [Flet](https://flet.dev) Universal GUI executes end-user workflows safely via `PipelineCoordinator`, either locally or via `REMOTE_SERVER` HTTP/WebSocket dispatch to `WebDashboard`.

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

## Capability 26 $0.00 Media STT Fallback & Native Passthrough Workflow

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

## Capability 29 Pre-Implementation Docs-Only GitHub PR Review Gate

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

## Capability 32 Use-Case Desktop Pipeline & JIT Setup

Defined in [ADR 0016](../adr/0016-use-case-driven-desktop-gui-and-cli-parity.md), Capability 32 streamlines desktop onboarding via minimal `config.json` (`AppConfigStore`), routes primary workflows into use-case views, and runs heavy scans asynchronously via `PipelineCoordinator.run_background_task` into isolated `notebooks/<notebook_slug>/` directories.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User
    participant App as NotebookBridgeUniversalApp
    participant Cfg as AppConfigStore
    participant Coord as PipelineCoordinator
    participant Session as NotebookWorkspaceSession
    participant Target as TargetProvider / Exporters

    User->>App: Launch notebookbridge-gui (FLET_APP)
    App->>Cfg: load_config()
    alt config.json incomplete
        App-->>User: Open Settings & Tools (No Email Required)
        User->>Cfg: Save writable folders and default target
    end
    App-->>User: Open Update Notebook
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

## Capability 33 Source Library Metadata Filtering, Reuse & CAS Storage Workflow

Under Capability 33, raw sources are kept uncompacted in the Source Library with full YAML frontmatter and content-addressed blobs (`.library/blobs/<sha256>` + `.meta.json`), enabling rich filtering and multi-notebook reuse without duplicating disk storage.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop / CLI User
    participant View as SourceLibraryView
    participant Lib as SourceLibraryService
    participant Ledger as SyncLedgerService
    participant FS as Local Filesystem & CAS Blobs

    User->>View: Open Source Library & enter filter criteria
    View->>Lib: scan_library(workspace_dir)
    Lib->>FS: Index .md files (excluding .library/ and dotdirs)
    FS-->>Lib: Raw markdown documents & YAML frontmatter
    Lib->>Ledger: get_linked_notebooks_for_sources(source_ids)
    Ledger-->>Lib: Dynamic mapping (derived in-memory)
    Lib->>Lib: filter_and_sort(criteria, sort_column)
    Lib-->>View: Filtered SourceLibraryEntry list
    User->>View: Select sources & click Stage for Notebook Sync
    View-->>User: Staged sources populated in Update Notebook with zero re-parsing
```

---

## Capability 33 Multi-Notebook Export-Time Compaction & Sync Ledger Workflow

When exporting uncompacted sources, `NotebookSyncCoordinator` compacts bundles per [Google NotebookLM](https://notebooklm.google.com) target dynamically while keeping raw local files uncompacted, committing bipartite ledger entries per target.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop / CLI Operator
    participant Coord as NotebookSyncCoordinator
    participant Lib as SourceLibraryService
    participant Engine as SingleNotebookCompactionEngine
    participant Ledger as SyncLedgerService
    participant Target as NotebookLM / Multi-Target Gateways

    User->>Coord: execute_export(sources, target_notebooks, non_nlm_targets)
    Coord->>Lib: persist_uncompacted(sources)
    Lib->>Lib: Write raw .md + .library/blobs/<sha256> + .meta.json
    loop For each NotebookLM notebook
        Coord->>Ledger: get_active_bundles(notebook_slug)
        Ledger-->>Coord: existing_bundles (available_slots = max(1, 45 - count))
        Coord->>Engine: pack_notebook_bundles(sources, available_slots)
        Engine-->>Coord: composite_bundles (<= 450,000 words each)
        Coord->>Target: upload_bundle(notebook_slug, bundle)
        Target-->>Coord: remote_source_id
        Coord->>Ledger: commit_export_mapping(notebook_slug, bundle, remote_source_id)
        Ledger->>Ledger: Atomic save sync_ledger.json & append ledger_audit.jsonl
    end
    opt Non-NotebookLM targets (Obsidian, AnythingLLM, LocalRAG)
        Coord->>Target: export_uncompacted_sources(target, sources)
        Coord->>Ledger: commit_target_entry(target_type, source_id)
    end
    Coord-->>User: Export complete (partial failures isolated with retry_failed_only)
```

---

## Capability 33 Two-Phase Selective Remote Pruning & Safe Local Deletion Workflow

When removing sources from a remote notebook, `NotebookSyncCoordinator` resolves surviving sibling sources, uploads the replacement bundle $B'$, and then deletes obsolete bundle $B$. If local deletion is requested, linked-notebook warnings guard active references and CAS blobs are retained until active refcounts reach zero.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop / CLI Operator
    participant Coord as NotebookSyncCoordinator
    participant Ledger as SyncLedgerService
    participant Lib as SourceLibraryService
    participant Target as NotebookLMTargetProvider

    alt Selective Remote Removal
        User->>Coord: remove_sources_from_notebook(notebook_slug, target_source_ids)
        Coord->>Ledger: find_affected_bundles(notebook_slug, target_source_ids)
        Coord->>Lib: resolve_surviving_siblings(bundle, surviving_ids)
        Note over Coord,Lib: Abort if sibling missing unless delete_full_bundle confirmed
        Coord->>Target: Phase 1 upload_source(B_prime) yields new_remote_id
        Coord->>Ledger: mark_pending_delete(old_bundle_id, new_remote_id)
        Coord->>Target: Phase 2: delete_source(old_remote_id)
        Coord->>Ledger: commit_bundle_replacement(old_bundle_id, B_prime)
        Coord->>Lib: vacuum(active_ledger)
    else Safe Local File Deletion
        User->>Coord: delete_local_sources(source_ids, remove_remote=False)
        Coord->>Ledger: get_linked_notebooks(source_ids)
        Note over User,Coord: Warn if sources linked to remote notebooks
        Coord->>Lib: unlink_source_markdown(source_ids)
        Note over Lib: Retain .library/blobs/<sha256> while active bundle refcount > 0
    end
    Coord-->>User: Operation completed safely
```

---

## Capability 34 6-Probe Health Check & Zero-gh 2-Step Bug Reporting Workflow

Capability 34 provides a synchronous 6-probe System Health Check and a guided 2-step browser/clipboard/zip GitHub Bug Reporter that functions with zero `gh` CLI dependencies.

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User
    participant View as SettingsToolsView
    participant Val as PreflightValidator
    participant Diag as DiagnosticExporter
    participant Bug as GitHubBugReporter
    participant OS as OS File Manager & Browser

    alt 6-Probe System Health Check
        User->>View: Click Run System Health Check
        View->>Val: run_health_check() [Synchronous pure I/O]
        Val->>Val: Probe 1: Disk space (<= 500ms)
        Val->>Val: Probe 2: Writable directories (workspace/state/downloads)
        Val->>Val: Probe 3: Playwright Chromium installation
        Val->>Val: Probe 4: Session cookie validity (<= 1.0s)
        Val->>Val: Probe 5: Tesseract OCR (guarded, WARN if missing)
        Val->>Val: Probe 6: Network reachability (notebooklm.google.com)
        Val-->>View: SystemHealthReport (Pass/Warn/Fail with fix hints)
    else Two-Step GitHub Bug Reporting
        User->>View: Request Bug Report
        View->>Diag: export_diagnostic_bundle(scrub_pii=True)
        Diag->>Diag: Scrub PII (<DATA_DIR>, <USER>, emails, tokens)
        Diag->>Diag: Cap errors.log to trailing 2MB / 5,000 lines
        Diag-->>View: diagnostics-timestamp.zip
        View->>Bug: build_github_issue_url(report_summary) [<= 1800 chars]
        Bug-->>View: Truncated issue URL
        View->>View: Copy unabridged scrubbed markdown to clipboard (ft.Clipboard)
        View->>OS: Reveal diagnostics zip in OS file manager
        View->>OS: Open browser to pre-populated GitHub issue URL
        Note over User,OS: Step 1: Paste clipboard into GitHub issue body
        Note over User,OS: Step 2: Drag and drop diagnostics zip into issue
    end
```

---

## Capability 36–38 3-Screen Wizard, Lossless Verification & Metadata Audit Workflow

Defined in [ADR 0017](../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md), `AddSyncWizardView` separates source intake (`Screen 1`), cleaning/lossless verification/inspection (`Screen 2`), and destination selection/Metadata Audit/sync (`Screen 3`).

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop / Web User
    participant Wiz as AddSyncWizardView
    participant Codec as LosslessBundleCodec
    participant Audit as MetadataAuditService
    participant Coord as NotebookSyncCoordinator
    participant Lib as SourceLibraryService
    participant GW as PlaywrightNotebookLMGateway

    User->>Wiz: Stage sources across wrapped chips in Screen 1
    User->>Wiz: Click Next Clean and Inspect
    Wiz->>Codec: consolidate and verify_lossless_roundtrip
    Codec-->>Wiz: LosslessVerificationReport and CompactionDiffSummary
    User->>Wiz: Inspect full bundle content and click Next
    User->>Wiz: Pick Library Folder and Destinations and click Sync
    Wiz->>Audit: audit candidate docs and sync_ledger.json v2
    alt Metadata discrepancies detected
        Audit-->>Wiz: MetadataAuditReport with blocking_count
        User->>Wiz: Choose Fix and Continue or Cancel
        opt Fix approved
            Wiz->>Audit: apply_audit_fixes
        end
    end
    Wiz->>Coord: execute_export with relative_subdir
    Coord->>Lib: write_source into user Library Folder
    Coord->>GW: select_notebook or create_notebook and upload_source
    GW-->>Coord: Verified remote_source_id
    Coord-->>User: Update sync_ledger.json v2 and finish
```

---

## Capability 37 Unified Connections & Bidirectional Target Pull Workflow

Users authenticate once via `AuthSessionManager` (or use detected OS cloud mounts), browse folders recursively with `CloudDriveBrowserService`, and pull remote collections back into the local Source Library via `TargetPullService` with automatic bundle uncompaction and 3-way conflict resolution (`remote_hash` vs `ledger_hash` vs `local_hash`).

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop / CLI User
    participant Auth as AuthSessionManager
    participant Pull as TargetPullService
    participant Target as TargetProvider
    participant Codec as LosslessBundleCodec
    participant Lib as SourceLibraryService

    User->>Auth: Check status or click 1-click Sign In
    Auth-->>User: Connected or OS local mount detected
    User->>Pull: preview_pull target_type and target_id
    Pull->>Target: pull_sources destination_id
    Target-->>Pull: Remote payloads
    opt Wrapped in nb-source markers
        Pull->>Codec: uncompact bundles to SourceDocuments
    end
    Pull-->>User: PullPreviewResult with 3-way PullConflictItems
    User->>Pull: execute_pull with conflict_policy
    Pull->>Lib: write_source into chosen Library Folder
    Pull-->>User: PullExecutionResult and sync_direction pull recorded
```

---

## Capability 39 Transcription Waterfall, Background URL Crawl & JIT Browser Auth Workflow [Planned]

In Capability 39 (`[Planned]`), `MediaDiscoveryService` searches public YouTube/Vimeo/Podcast feeds without API keys and expands playlists 1:1 per video/episode, while `MediaTranscriptionWaterfall` executes a 4-tier Google-preferred waterfall (`NATIVE_CAPTIONS -> GEMINI_API -> JIT_NOTEBOOKLM -> LOCAL_FASTER_WHISPER`) and records explicit **JIT Fallback Notices** when Google sign-in is skipped. System-browser resolution runs via `BrowserRuntimeResolver`.

```mermaid
sequenceDiagram
    autonumber
    actor User as Wizard Screen 1 User
    participant Wiz as AddSyncWizardView
    participant Disc as MediaDiscoveryService
    participant WF as MediaTranscriptionWaterfall
    participant Auth as AuthSessionManager
    participant RT as BrowserRuntimeResolver
    participant STT as FasterWhisperSTTEngine

    User->>Wiz: Search public media or paste playlist URL
    Wiz->>Disc: search_public_media or expand_playlist_or_feed
    Disc-->>Wiz: List of MediaDiscoveryItem
    User->>Wiz: Click Stage Selected
    Wiz->>WF: transcribe url with allow_jit_auth
    alt Tier 1 Native Captions Found
        WF-->>Wiz: TranscriptionWaterfallResult tier NATIVE_CAPTIONS
    else Tier 2 Optional Gemini API Key Configured
        WF-->>Wiz: TranscriptionWaterfallResult tier GEMINI_API
    else Tier 3 JIT Google Sign In
        WF->>Auth: ensure_authenticated(provider="notebooklm")
        Auth->>RT: launch_persistent_context msedge chrome or cache
        RT-->>Auth: BrowserContext
        Auth-->>WF: Signed in or Skipped
        alt Signed In
            WF-->>Wiz: TranscriptionWaterfallResult tier JIT_NOTEBOOKLM
        else Skipped and stt Extra Present
            WF->>STT: transcribe audio_path
            STT-->>WF: Transcript
            WF-->>Wiz: Result tier LOCAL_FASTER_WHISPER + JIT Fallback Notice
        else Skipped and stt Missing
            WF-->>Wiz: Raise MediaExtractionError with Sign In or uv sync --extra stt
        end
    end
```

---

## Capability 46 Add & Sync Redesign, Browse Local Library & Bundle Inspector Workflow [Planned]

In Capability 46 (`[Planned]`), `AddSyncWizardView` separates two non-destructive modes (`Add New Sources | Browse Local Library`): new imports use the custom in-app Mixed Files & Folders Browser dialog with async `500+`-capped counts and plain-English per-file skip reasons (`[Planned — Cap 46.1]`), while both newly built bundles and previously imported library bundles share the reusable two-column master-detail `BundleInspector` (`[Planned — Cap 46.3]`) with metadata filter chips and graphical auth recovery during re-sync (`[Planned — Cap 46.2]`).

```mermaid
sequenceDiagram
    autonumber
    actor User as Desktop User
    participant Wiz as AddSyncWizardView
    participant Picker as MixedBrowserDialog [Planned]
    participant Lib as SourceLibraryService
    participant Insp as BundleInspector [Planned]
    participant Coord as NotebookSyncCoordinator
    participant Auth as AuthSessionManager

    alt Add New Sources Mode
        User->>Wiz: Click Browse on Screen 1
        Wiz->>Picker: open mixed files and folders dialog
        Picker->>Picker: Async recursive folder count (500+ cap)
        Picker-->>Wiz: Return checked files and folders
        Wiz-->>User: Expandable amber banner with plain-English skip reasons
        Wiz->>Insp: Render newly built bundles (Details and ft.Markdown File Content)
    else Browse Local Library Mode
        User->>Wiz: Switch to Browse Local Library (staged imports preserved)
        Wiz->>Lib: Query bundles with date, origin, location, and type filter chips
        Lib-->>Insp: Render filtered library bundles
        User->>Insp: Inspect and check bundles for re-sync
        User->>Wiz: Click Sync Selected Bundles
        Wiz->>Coord: Re-sync selected bundles without re-importing
        opt NotebookLM Auth Expired
            Coord-->>User: Inline Sign in to NotebookLM recovery card
            User->>Auth: Complete graphical sign-in
            Auth-->>Coord: Auto-resume pending re-sync
        end
    end
```

---

## Workflow Step Summary

1. **Zero-Blocker Startup & Health Check:** Auto-initialized `platformdirs` storage launches immediately without setup gates; `PreflightValidator.run_health_check()` executes 6 bounded probes.
2. **Source Library Ingestion & Metadata Tagging:** Uncompacted Markdown sources are indexed with YAML frontmatter, body `ContentHash`, and CAS body blobs (`.library/blobs/<sha256>` + `.meta.json`).
3. **Export-Time Target-Specific Compaction:** `NotebookSyncCoordinator` preserves uncompacted local sources while delegating target-specific bundle packing (`<= 450,000` words) to `SingleNotebookCompactionEngine`.
4. **Bipartite Sync Mapping Persistence:** `SyncLedgerService` records `(source_id, part_index, target_type, notebook_slug)` and bundle manifests in atomic `sync_ledger.json` with an append-only `ledger_audit.jsonl` audit trail.
5. **Two-Phase Crash-Safe Pruning & Recovery:** Remote bundle pruning uploads replacement $B'$ before deleting $B$; `reconcile_pending_deletes()` guarantees crash recovery.
6. **Zero-`gh` Diagnostics & Issue Reporting:** 1-click bug report scrubs PII, copies Markdown to clipboard, reveals the diagnostic zip, and opens GitHub issue creation in the browser.
