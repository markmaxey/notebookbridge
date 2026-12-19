# 4. Logical View

The Logical View describes the object-oriented and functional structure of the [src/notebookbridge/](../../src/notebookbridge/) system, illustrating domain entities, value objects, domain services, protocols (interfaces), exceptions, and infrastructure adapters.

## Table of Contents

- [1. Domain Class & Entity Model](#1-domain-class--entity-model)
- [2. Service, Adapter, Packaging & GUI Model](#2-service-adapter-packaging--gui-model)
  - [2.1 Capability 32 Desktop & Isolation Contracts](#21-capability-32-desktop--isolation-contracts)
  - [2.2 Capability 33-35 Shared Source Library, Bipartite Sync Ledger & Material 3 Contracts](#22-capability-33-35-shared-source-library-bipartite-sync-ledger--material-3-contracts)
  - [2.3 Capability 36–38 Target-Agnostic Library, Audit, Pull & Wizard Contracts](#23-capability-3638-target-agnostic-library-audit-pull--wizard-contracts)
  - [2.4 Capability 39 Packaging, Discovery, Waterfall & Polish Contracts [Planned]](#24-capability-39-packaging-discovery-waterfall--polish-contracts-planned)
- [3. State Entity Relationship (ER) Model](#3-state-entity-relationship-er-model)
- [4. Exception Hierarchy](#4-exception-hierarchy)
- [5. Architectural Component Summary](#5-architectural-component-summary)

## 1. Domain Class & Entity Model

The domain layer ([src/notebookbridge/domain/](../../src/notebookbridge/domain/)) contains pure domain models and aggregate roots with **zero external dependencies**.

```mermaid
classDiagram
    class ContentHash {
        +hash_value: str
        +from_payload() ContentHash
        +from_string() ContentHash
        +from_logical_payload() ContentHash
        +__str__() str
    }

    class SourceCapacityMetric {
        +source_id: str
        +doc_title: str
        +word_count: int
        +byte_size: int
        +capacity_limit_words: int
        +capacity_used_pct: float
        +remaining_capacity_words: int
        +from_document() SourceCapacityMetric
    }

    class MutationMetrics {
        +added_count: int
        +updated_count: int
        +deleted_count: int
        +unchanged_skipped_count: int
        +superseded_skipped_count: int
        +unextractable_preserved_count: int
    }

    class ContextMetadata {
        +source_url: str
        +doc_title: str
        +author: str
        +created_at: str
        +breadcrumbs: tuple
    }

    class GatedRegistrationProfile {
        +name: str
        +primary_email: str
        +secondary_email: str
        +username: str
        +password: str
    }

    class SourceDocument {
        +id: str
        +doc_title: str
        +content: str
        +metadata: ContextMetadata
        +content_hash: ContentHash
        +word_count: int
    }

    class SourceLibraryEntry {
        +source_id: str
        +file_path: Path
        +content_hash: ContentHash
        +logical_hash: ContentHash
        +metadata: ContextMetadata
        +word_count: int
        +linked_notebooks: tuple
        +tombstoned: bool
        +refcount: int
    }

    class BlobMetadataRecord {
        +doc_title: str
        +source_url: str
        +author: str
        +created_at: str
        +filename: str
        +content_type: str
        +resource_location: str
    }

    class ConsolidatedSource {
        +id: str
        +doc_title: str
        +content: str
        +source_ids: tuple
        +composite_hash: ContentHash
        +word_count: int
    }

    class Notebook {
        +id: str
        +name: str
        +description: str
        +sources: tuple
    }

    class StateEntry {
        +source_id: str
        +content_hash: ContentHash
        +logical_hash: ContentHash
        +notebooklm_id: str
        +last_synced_at: str
        +url: str
        +notebooklm_source_id: str
        +last_updated_at: str
    }

    class IngestionState {
        +entries: dict
        +register_source() StateEntry
        +is_present() bool
        +has_source() bool
        +get_entry() StateEntry
        +is_synced() bool
        +__contains__() bool
    }

    class StateRepository {
        <<Protocol>>
        +load() IngestionState
        +save() None
    }

    class AtomicJsonStateRepository {
        +file_path: Path
        +load() IngestionState
        +save() None
    }

    class NotebookLMGateway {
        <<Protocol>>
        +authenticate() bool
        +list_notebooks() list
        +list_sources(notebook_id: str) list
        +select_notebook(name: str) str
        +upload_source(notebook_id: str, document: SourceDocument) str
        +delete_source(notebook_id: str, remote_source_id: str) bool
    }

    class SummarizationGatewayProtocol {
        <<Protocol>>
        +summarize_changes(notebook_id: str, delta_documents: list, prompt: str) str
    }

    class WatchlistEntry {
        +entry_id: str
        +target_uri: str
        +interval_seconds: int
        +etag: str
        +last_content_hash: str
    }

    class ContentDelta {
        +entry_id: str
        +change_status: str
        +added_sections: tuple
        +modified_sections: tuple
        +removed_sections: tuple
        +has_changes: bool
    }

    SourceDocument *-- ContextMetadata
    SourceDocument *-- ContentHash
    SourceLibraryEntry *-- ContextMetadata
    SourceLibraryEntry *-- ContentHash
    ConsolidatedSource *-- ContentHash
    Notebook o-- ConsolidatedSource
    IngestionState *-- StateEntry
    StateEntry *-- ContentHash
    StateRepository <|.. AtomicJsonStateRepository : implements
    StateRepository ..> IngestionState : persistence
```

---

## 2. Service, Adapter, Packaging & GUI Model

Services ([src/notebookbridge/services/](../../src/notebookbridge/services/)) encapsulate business logic and orchestration rules. Adapters ([src/notebookbridge/adapters/](../../src/notebookbridge/adapters/)) implement infrastructure protocols. Capability 26 components (`auth`, [`targets.py`](../../src/notebookbridge/gui/targets.py), `REMOTE_SERVER`, `CISecurityGate`, transitive `SPDXSBOMGenerator`, `FasterWhisperSTTEngine`, and `upload_media_source()`) are all implemented.

```mermaid
classDiagram
    class PreflightValidator {
        +min_disk_gb: float
        +validate_profile() ValidationResult
        +check_environment_health() ValidationResult
        +check_session_health() ValidationResult
        +run_health_check() SystemHealthReport
        +validate_all() ValidationResult
    }

    class ConsolidationService {
        +default_max_words: int
        +consolidate() list
        +process_documents() list
    }

    class CISecurityGate {
        +max_allowed_severity: str
        +evaluate_vulnerabilities() CISecurityReport
        +run_project_security_scan() CISecurityReport
    }

    class FasterWhisperSTTEngine {
        +model_size: str
        +is_available() bool
        +transcribe(audio_path: str) str
    }

    class AudioSTTFallbackPipeline {
        +process_audio_fallback() AudioFallbackResult
    }

    class PlaywrightNotebookLMGateway {
        +user_data_dir: Path
        +has_saved_session() bool
        +authenticate() bool
        +close() None
        +select_notebook() str
        +upload_source() str
        +upload_media_source() str
        +trigger_audio_overview() AudioOverviewArtifactHandle
        +download_audio_and_transcript() tuple
        +summarize_changes() str
    }

    class SPDXSBOMGenerator {
        +generate_spdx_sbom() dict
        +export_sbom_json() Path
    }

    class OCREngineAdapter {
        +tesseract_cmd: str
        +is_available() bool
        +preprocess_image() bytes
        +extract_text() str
        +extract_to_source_document() SourceDocument
    }

    class NotebookBridgeUniversalApp {
        +workspace_state: GuiWorkspaceState
        +coordinator: PipelineCoordinator
        +execute_ingestion_job_async() None
        +_sync_error_banner() None
    }

    class WebDashboard {
        +event_hub: EventHub
        +metrics_collector: SystemMetricsCollector
        +RemoteIngestRequest() dict
    }

    AudioSTTFallbackPipeline ..> FasterWhisperSTTEngine : local_stt
    AudioSTTFallbackPipeline ..> PlaywrightNotebookLMGateway : media_passthrough
    NotebookBridgeUniversalApp ..> WebDashboard : remote_server
    NotebookBridgeUniversalApp ..> PlaywrightNotebookLMGateway : default_wired
```

### 2.1 Capability 32 Desktop & Isolation Contracts

To support standalone `flet-desktop` execution, minimal `config.json` onboarding, and strict per-notebook disk/state isolation without breaking existing services or callers, Capability 32 introduces the contracts below:

```mermaid
classDiagram
    class UseCaseDestination {
        <<StrEnum>>
        UPDATE_NOTEBOOK
        SOURCE_LIBRARY
        COMPACT_NOTEBOOK
        MERGE_NOTEBOOKS
        SETTINGS_TOOLS
    }

    class AppConfig {
        +schema_version: int
        +theme_mode: str
        +profile_name: str
        +workspace_dir: str
        +state_dir: str
        +downloads_dir: str
        +obsidian_vault_dir: str
        +cloud_backup_dir: str
        +target_endpoint: str
        +primary_email: str
        +are_configured_paths_writable() bool
    }

    class NotebookPathLayout {
        +notebook_slug: str
        +workspace_dir: Path
        +notebook_dir: Path
        +state_file: Path
        +vault_dir: Path
    }

    class NotebookWorkspaceSession {
        +notebook_slug: str
        +candidate_sources: list
        +extracted_documents: list
        +consolidated_bundles: list
        +ingestion_state: IngestionState
        +last_compaction_result: CompactionResult
    }

    class BookmarkSelectionItem {
        +id: str
        +url: str
        +item_title: str
        +folder: str
        +selected: bool
    }

    GuiWorkspaceState *-- NotebookWorkspaceSession : sessions_by_slug
    GuiWorkspaceState ..> UseCaseDestination : active_use_case
    NotebookWorkspaceSession ..> NotebookPathLayout : isolated_paths
```

### 2.2 Capability 33-35 Shared Source Library, Bipartite Sync Ledger & Material 3 Contracts

Capabilities 33–35 introduce headless services, bipartite ledger persistence, Material 3 theme models, and system health check probe contracts:

```mermaid
classDiagram
    class SourceLibraryService {
        +workspace_dir: Path
        +scan_library() list
        +filter_and_sort() list
        +persist_uncompacted() list
        +vacuum() int
    }

    class SyncLedgerService {
        +state_dir: Path
        +load_ledger() SyncMappingLedger
        +commit_export_mapping() None
        +get_linked_notebooks() dict
        +reconcile_pending_deletes() None
    }

    class NotebookSyncCoordinator {
        +library_service: SourceLibraryService
        +ledger_service: SyncLedgerService
        +execute_export() ExportResult
        +remove_sources_from_notebook() None
        +delete_local_sources() None
    }

    class SyncMappingLedger {
        +schema_version: int
        +entries: dict
        +bundles: dict
    }

    class SyncLedgerEntry {
        +source_id: str
        +part_index: int
        +doc_title: str
        +content_hash: ContentHash
        +logical_hash: ContentHash
        +target_type: str
        +notebook_slug: str
        +bundle_id: str
        +remote_source_id: str
        +last_synced_at: str
        +locally_deleted: bool
    }

    class BundleManifest {
        +bundle_id: str
        +generation: int
        +remote_source_id: str
        +member_source_ids: list
        +member_content_hashes: dict
        +word_count: int
        +pending_delete: bool
    }

    class SemanticPalette {
        +surface: str
        +on_surface: str
        +primary: str
        +on_primary: str
        +error: str
        +on_error: str
        +container_low: str
        +get_semantic_palette(is_dark: bool) SemanticPalette
    }

    class HealthCheckProbe {
        +name: str
        +status: str
        +duration_ms: float
        +message: str
        +fix_hint: str
    }

    NotebookSyncCoordinator ..> SourceLibraryService : delegates
    NotebookSyncCoordinator ..> SyncLedgerService : commits
    SyncMappingLedger *-- SyncLedgerEntry
    SyncMappingLedger *-- BundleManifest
```

### 2.3 Capability 36–38 Target-Agnostic Library, Audit, Pull & Wizard Contracts

Per [ADR 0017](../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md), Capabilities `36`–`38` extend `SyncMappingLedger` to `schema_version = 2` (with `origin_provider`, `origin_uri`, `target_destination_id`, `target_destination_name`, and `sync_direction`), add lossless framing/verification (`LosslessBundleCodec`), introduce `MetadataAuditService`, `AuthSessionManager`, `CloudDriveBrowserService`, and `TargetPullService`, and split ingestion into `WizardState` / `AddSyncWizardView`:

```mermaid
classDiagram
    class LosslessBundleCodec {
        +pack_document(doc, part_index, total_parts) str
        +split_preserving_text(text, max_words) list
        +unpack_bundles(bundles) list
    }

    class MetadataAuditService {
        +audit(docs, ledger, target_type, target_destination_id) MetadataAuditReport
        +apply_audit_fixes(docs, report, ledger_service) list
    }

    class MetadataAuditReport {
        +passed: bool
        +issues: list
        +auto_fixable_count: int
        +blocking_count: int
    }

    class AuthSessionManager {
        +get_status(provider) ProviderConnectionStatus
        +authenticate_browser_provider(provider) ProviderConnectionStatus
        +detect_local_cloud_folders() dict
        +test_imap_connection() ProviderConnectionStatus
    }

    class CloudDriveBrowserService {
        +list_folder(provider, folder_id) CloudDrivePage
        +scan_folder_recursive(provider, folder_id) list
        +download_items(provider, items, dest_dir) list
    }

    class TargetPullService {
        +preview_pull(target_type, target_id, workspace_dir) PullPreviewResult
        +execute_pull(target_type, target_id, workspace_dir) PullExecutionResult
    }

    class WizardState {
        +current_step: int
        +enabled_source_types: list
        +library_folder: str
        +selected_destinations: dict
        +compacted_bundles: list
        +verification_report: LosslessVerificationReport
        +audit_report: MetadataAuditReport
    }

    MetadataAuditService ..> MetadataAuditReport : produces
    TargetPullService ..> LosslessBundleCodec : uncompacts
    TargetPullService ..> MetadataAuditService : audits
    CloudDriveBrowserService ..> AuthSessionManager : sessions
```

### 2.4 Capability 39 Packaging, Discovery, Waterfall & Polish Contracts [Planned]

Capability 39 extends `ContextMetadata` (`origin_group`, `ocr_applied`, `transcription_tier`, `jit_fallback_notice`), `AppConfig` (`gemini_api_key`, `whisper_model_size`), and `DomainError` (`BrowserRuntimeMissingError`, `NetworkError`), while introducing `BrowserRuntimeResolver`, `MediaDiscoveryService`, `MediaTranscriptionWaterfall`, `CrawlOutcome`/`CrawlErrorRecord`, and `FolderScanResult`:

```mermaid
classDiagram
    class BrowserRuntimeResolver {
        +resolve_browsers_dir() Path
        +detect_available_runtime() BrowserChannelCandidate
        +install_playwright_chromium(progress_callback) Path
        +launch_persistent_context(playwright_obj, user_data_dir) BrowserContext
    }

    class MediaDiscoveryService {
        +search_public_media(query, platform, max_results) list
        +expand_playlist_or_feed(url, max_items) list
    }

    class MediaTranscriptionWaterfall {
        +transcribe(url, title, description, allow_jit_auth) TranscriptionWaterfallResult
    }

    class TranscriptionWaterfallResult {
        +title: str
        +description: str
        +transcript: str
        +tier_used: TranscriptionTier
        +jit_fallback_notice: str
        +markdown_body: str
    }

    class CrawlOutcome {
        +documents: list
        +failures: list
        +cancelled: bool
    }

    class FolderScanResult {
        +candidates: list
        +skipped_placeholders: list
    }

    MediaTranscriptionWaterfall ..> TranscriptionWaterfallResult : returns
    BrowserRuntimeResolver ..> BrowserChannelCandidate : resolves
```

---

## 3. State Entity Relationship (ER) Model

The legacy state persistence schema represents `state.json` via `AtomicJsonStateRepository`, while Capability 33 introduces the bipartite `SyncMappingLedger` schema persisted in `sync_ledger.json` and CAS blob records in `.library/blobs/<sha256>.meta.json`.

```mermaid
erDiagram
    SYNC_MAPPING_LEDGER ||--|{ SYNC_LEDGER_ENTRY : contains
    SYNC_MAPPING_LEDGER ||--|{ BUNDLE_MANIFEST : tracks
    SOURCE_LIBRARY_ENTRY ||--o| BLOB_METADATA_RECORD : sidecar

    SYNC_LEDGER_ENTRY {
        string composite_key PK "source_id::part_index::target_type::target_destination_id"
        string source_id "Normalized document identifier"
        int part_index "0-based split index (0..N-1)"
        string title "Original title"
        string content_hash "SHA-256 of raw body bytes"
        string logical_hash "SHA-256 of normalized text"
        string origin_provider "v2: local, web, gdrive, notebooklm, etc."
        string origin_uri "v2: canonical origin URL or path"
        string target_type "notebooklm, obsidian, anythingllm, local_rag"
        string target_destination_id "v2: canonical remote ID or folder"
        string target_destination_name "v2: human-readable target name"
        string notebook_slug "Legacy v1 compatibility slug"
        string sync_direction "v2: push or pull"
        string remote_updated_at "v2: remote ISO-8601 timestamp"
        string bundle_id "Bundle ID or null"
        string remote_source_id "Remote source ID or null"
        string last_synced_at "ISO-8601 UTC timestamp"
        boolean locally_deleted "True if local file was removed"
    }

    BUNDLE_MANIFEST {
        string composite_key PK "target_type::notebook_slug::bundle_id"
        string bundle_id "Composite bundle identifier"
        int generation "Incremental bundle version"
        string remote_source_id "Remote NotebookLM source ID"
        string member_source_ids "JSON list of member source IDs"
        string member_content_hashes "JSON map of source ID to SHA-256"
        int word_count "Aggregated bundle word count <= 450k"
        boolean pending_delete "True during two-phase replacement"
    }

    SOURCE_LIBRARY_ENTRY {
        string source_id PK "Normalized relative path or slug"
        string file_path "Absolute path to local .md file"
        string content_hash "SHA-256 over raw body bytes"
        string logical_hash "SHA-256 over normalized text"
        int word_count "Computed word count"
        boolean tombstoned "True if local .md deleted but blob exists"
        int refcount "Active bundle reference count"
    }

    BLOB_METADATA_RECORD {
        string sha256 PK "Content-addressed blob SHA-256"
        string title "Original title preserved offline"
        string source_url "Original source URL"
        string author "Original author"
        string created_at "Creation timestamp"
        string filename "Original filename"
        string content_type "Original MIME type"
        string resource_location "Original disk or URL location"
    }
```

---

## 4. Exception Hierarchy

All custom exceptions inherit from `DomainError`, ensuring structured error handling across the application.

```mermaid
classDiagram
    class Exception
    class DomainError
    class ValidationError
    class ConsolidationError
    class CompactionIntegrityError
    class MetadataAuditError
    class StateError
    class InfrastructureError
    class AuthenticationError
    class ParserError
    class UnsupportedFormatError
    class DocumentCorruptedError
    class MediaExtractionError

    Exception <|-- DomainError
    DomainError <|-- ValidationError
    DomainError <|-- ConsolidationError
    ConsolidationError <|-- CompactionIntegrityError
    DomainError <|-- MetadataAuditError
    DomainError <|-- StateError
    DomainError <|-- InfrastructureError
    InfrastructureError <|-- AuthenticationError
    DomainError <|-- ParserError
    ParserError <|-- UnsupportedFormatError
    ParserError <|-- DocumentCorruptedError
    DomainError <|-- MediaExtractionError
```

---

## 5. Architectural Component Summary

| Component | Layer | Module Path | Status | Primary Responsibility |
|---|---|---|---|---|
| `ContentHash`, `ContextMetadata`, `SourceDocument`, `ConsolidatedSource`, `Notebook` | Domain (Cap 0) | `notebookbridge.domain.models` | Implemented | Pure domain entities & SHA-256 value objects |
| `SourceLibraryEntry`, `BlobMetadataRecord` | Domain (Cap 33) | `notebookbridge.domain.models` | Implemented | Source Library entity and CAS blob sidecar metadata models |
| `IngestionState`, `StateRepository` | Domain (Cap 0) | `notebookbridge.domain.state` | Implemented | Idempotent state aggregate & persistence protocol |
| `SyncMappingLedger`, `SyncLedgerEntry`, `BundleManifest` | Services (Cap 33) | `notebookbridge.services.sync_ledger` | Implemented | Bipartite sync ledger data models and atomic persistence |
| `NotebookLMGateway`, `SummarizationGatewayProtocol` | Domain (Cap 1/26/27) | `notebookbridge.domain.protocols` | Implemented | Remote NotebookLM gateway & change summarization protocols |
| `WatchlistEntry`, `ContentDelta`, `ChangeSummaryArtifact` | Domain (Cap 27) | `notebookbridge.domain.watchlist` | Implemented | Periodic watchlist entry, section diff delta & summary artifact models |
| `TargetProvider` | Domain (Cap 11) | `notebookbridge.domain.target` | Implemented | Multi-target backend protocol |
| `ConsolidationService`, `EthicalCrawlingPolicy` | Services (Cap 0/19) | `notebookbridge.services.*` | Implemented | Consolidation, disk/session preflight, `robots.txt` policy |
| `PreflightValidator` | Services (Cap 0/34) | `notebookbridge.services.validation` | Implemented | Preflight validation and 6-probe synchronous `run_health_check()` |
| `SourceLibraryService` | Services (Cap 33) | `notebookbridge.services.source_library` | Implemented | Uncompacted Markdown indexing, YAML frontmatter, CAS blobs, and refcount vacuum |
| `SyncLedgerService` | Services (Cap 33) | `notebookbridge.services.sync_ledger` | Implemented | Atomic `sync_ledger.json` + `ledger_audit.jsonl` store and one-way v1 migration |
| `NotebookSyncCoordinator` | Services (Cap 33) | `notebookbridge.services.notebook_sync_coordinator` | Implemented | Cross-notebook export fanout, two-phase selective pruning, and safe local deletion |
| `ContentDiffAnalyzer`, `WatchlistMonitorService` | Services (Cap 27) | `notebookbridge.services.diff_analyzer`, `watchlist_monitor` | Implemented | `difflib` section deltas, ETag/SHA-256 polling, archival & Tray/Webhook alerts |
| `AtomicJsonStateRepository` | Adapters (Cap 8) | `notebookbridge.adapters.atomic_json_state` | Implemented | Atomic temp-file replacement `state.json` store |
| `AtomicWatchlistRepository` | Adapters (Cap 27) | `notebookbridge.adapters.watchlist_store` | Implemented | Atomic `watchlist.json` & baseline snapshot store |
| `PlaywrightNotebookLMGateway` | Adapters (Cap 1/20/26/27) | `notebookbridge.adapters.playwright_gateway` | Implemented (`upload_media_source()`, audio download & `summarize_changes()`) | [Playwright](https://playwright.dev) browser automation with selector fallbacks & session guard |
| `OCREngineAdapter` | Adapters (Cap 2/26) | `notebookbridge.adapters.ocr_engine` | Implemented | [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR with `Pillow` preprocessing |
| `AudioSTTFallbackPipeline`, `FasterWhisperSTTEngine` | Services (Cap 14/15/26) | `notebookbridge.services.audio_downloader` | Implemented (`faster-whisper` & passthrough) | `$0.00` local STT & NotebookLM native media passthrough |
| `CISecurityGate`, `CVEAuditService`, `ASTSecurityService` | Services (Cap 22/26) | `notebookbridge.services.*` | Implemented | Real `pip-audit`, AST, and `bandit` security gate |
| `SPDXSBOMGenerator` | Packaging (Cap 11/26) | `notebookbridge.packaging.sbom` | Implemented | Full transitive `uv.lock` [SPDX](https://spdx.dev) 2.3 JSON SBOM generator |
| `CLI Dispatcher` | Application (Cap 0–34) | `notebookbridge.cli` | Implemented | CLI subcommands (`library`, `health`, `bug-report`, `consolidate`, `merge`, etc.) |
| `EncryptedTeamVault`, `ViralityShareEngine` | Presets (Cap 11/12) | `notebookbridge.presets.*` | Retired (Cap 34) | Removed in Capability 34 |
| `Material 3 Theme & SemanticPalette` | GUI (Cap 35) | `notebookbridge.gui.theme` | Implemented | Centralized Material 3 palette with WCAG AA token contrast and light/dark modes |
| `SourceLibraryView` | GUI (Cap 33) | `notebookbridge.gui.views.source_library` | Implemented | Passive view controller for metadata filtering, multi-column sorting, and reuse |
| `GuiWorkspaceState`, `PipelineCoordinator`, [`targets.py`](../../src/notebookbridge/gui/targets.py) | GUI (Cap 25/26/35) | `notebookbridge.gui.*` | Implemented | Thread-safe `run_background_task` returning pure I/O DTOs marshaled to UI loop |
| `Modular Workspace Builders (x6)` | GUI (Cap 25) | `notebookbridge.gui.workspaces` | Retired (Cap 35) | Removed in Capability 35 in favor of 5 destination views |
| `NotebookBridgeUniversalApp`, `WebDashboard` | GUI (Cap 5/24/25/35) | `notebookbridge.gui.universal_app`, `web_dashboard` | Implemented | 5-Destination Material 3 shell & [FastAPI](https://fastapi.tiangolo.com) ASGI server |
| `OSSchedulerAdapter` | Adapters (Cap 31.4) | `notebookbridge.adapters.os_scheduler` | Implemented | Cross-platform OS background schedule installer (`crontab`, `launchd`, `schtasks`) |
| `LosslessBundleCodec`, `MetadataAuditService` | Services (Cap 36) | `notebookbridge.services.consolidation`, `metadata_audit` | Implemented | Lossless `nb-source` bundle framing, round-trip verification & pre-update metadata audit |
| `AuthSessionManager`, `CloudDriveBrowserService`, `TargetPullService` | Services & Adapters (Cap 37) | `notebookbridge.services.auth_sessions`, `target_pull`, `adapters.cloud_storage` | Implemented | 1-click multi-provider auth, recursive cloud browsing & 3-way target pull |
| `AddSyncWizardView`, `WizardState` | GUI (Cap 38) | `notebookbridge.gui.views.add_sync_wizard`, `gui.state` | Implemented | 3-screen wizard (`Choose Sources` -> `Clean, Compact & Inspect` -> `Choose Destinations & Sync`) |
| `BrowserRuntimeResolver` | Services (Cap 39.1) | `notebookbridge.services.browser_runtime` | `[Planned]` | System Edge/Chrome `channel=` + persistent `platformdirs` Chromium fallback |
| `MediaDiscoveryService`, `MediaTranscriptionWaterfall` | Services (Cap 39.3) | `notebookbridge.services.media_discovery`, `transcription_waterfall` | `[Planned]` | Zero-key media search, playlist expansion & 4-tier Google-preferred waterfall |
| `cloud_placeholders` | Utils (Cap 39.2) | `notebookbridge.utils.cloud_placeholders` | `[Planned]` | OneDrive cloud-only placeholder detection & bounded hydration retry |
| `Synthetic Corpus Builders` | Testing (Cap 34) | `tests.fixtures.corpus.builders` | Implemented | Deterministic cross-OS PDF, OCR image, DOCX, XLSX, and WAV binary corpus generators |
