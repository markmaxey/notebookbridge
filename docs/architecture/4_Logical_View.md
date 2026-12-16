# 4. Logical View

The Logical View describes the object-oriented and functional structure of the [src/notebookbridge/](../../src/notebookbridge/) system, illustrating domain entities, value objects, domain services, protocols (interfaces), exceptions, and infrastructure adapters.

## Table of Contents

- [1. Domain Class & Entity Model](#1-domain-class--entity-model)
- [2. Service, Adapter, Packaging & GUI Model](#2-service-adapter-packaging--gui-model)
  - [2.1 Capability 32 Planned Desktop & Isolation Contracts (`[Planned]`)](#21-capability-32-planned-desktop--isolation-contracts-planned)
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
        +title: str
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

### 2.1 Capability 32 Planned Desktop & Isolation Contracts (`[Planned]`)

To support standalone `flet-desktop` execution, minimal `config.json` onboarding, and strict per-notebook disk/state isolation without breaking existing services or callers, `[Planned - Cap 32]` introduces the contracts below:

```mermaid
classDiagram
    class UseCaseDestination {
        <<StrEnum - Planned>>
        IMPORT_PROCESS_EXPORT
        COMPACT_NOTEBOOK
        MERGE_NOTEBOOKS
        SETTINGS_TOOLS
    }

    class AppConfig {
        <<Planned>>
        +schema_version: int
        +setup_completed: bool
        +profile_name: str
        +workspace_dir: str
        +state_dir: str
        +downloads_dir: str
        +default_export_target: str
        +obsidian_vault_dir: str
        +cloud_backup_dir: str
        +target_endpoint: str
        +primary_email: str
    }

    class NotebookPathLayout {
        <<Planned>>
        +notebook_slug: str
        +workspace_dir: Path
        +notebook_dir: Path
        +state_file: Path
        +vault_dir: Path
    }

    class NotebookWorkspaceSession {
        <<Planned>>
        +notebook_slug: str
        +candidate_sources: list
        +extracted_documents: list
        +consolidated_bundles: list
        +ingestion_state: IngestionState
        +last_compaction_result: CompactionResult
    }

    class BookmarkSelectionItem {
        <<Planned>>
        +id: str
        +url: str
        +title: str
        +folder: str
        +selected: bool
    }

    GuiWorkspaceState *-- NotebookWorkspaceSession : sessions[slug]
    GuiWorkspaceState ..> UseCaseDestination : active_use_case
    NotebookWorkspaceSession ..> NotebookPathLayout : isolated_paths
```

---

## 3. State Entity Relationship (ER) Model

The state persistence schema represents the structure written to and loaded from `state.json` via `AtomicJsonStateRepository`.

```mermaid
erDiagram
    INGESTION_STATE ||--|{ STATE_ENTRY : contains
    STATE_ENTRY {
        string source_id PK "Unique identifier of input source document"
        string content_hash "SHA-256 hex string (64 characters)"
        string logical_hash "Logical whitespace/NFC-normalized SHA-256 hash"
        string notebooklm_id "Remote Target assigned source identifier"
        string url "Canonical source URL metadata (TD-022)"
        string last_synced_at "ISO-8601 UTC timestamp"
    }

    NOTEBOOK ||--|{ CONSOLIDATED_SOURCE : bundles
    NOTEBOOK {
        string id PK "Notebook topic identifier"
        string name "Topic name (e.g. Research, Kingdom Investing)"
        string description "Optional description text"
    }

    CONSOLIDATED_SOURCE ||--|{ SOURCE_DOCUMENT : composed_of
    CONSOLIDATED_SOURCE {
        string id PK "Bundle identifier"
        string title "Bundle title"
        string content "Aggregated Markdown text (<= 500k words)"
        string composite_hash "SHA-256 of full bundle text"
    }

    SOURCE_DOCUMENT {
        string id PK "Original document source identifier"
        string title "Original title"
        string content "Raw text payload"
        string content_hash "SHA-256 hash of single document"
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
| `IngestionState`, `StateRepository` | Domain (Cap 0) | `notebookbridge.domain.state` | Implemented | Idempotent state aggregate & persistence protocol |
| `NotebookLMGateway`, `SummarizationGatewayProtocol` | Domain (Cap 1/26/27) | `notebookbridge.domain.protocols` | Implemented | Remote NotebookLM gateway & change summarization protocols |
| `WatchlistEntry`, `ContentDelta`, `ChangeSummaryArtifact` | Domain (Cap 27) | `notebookbridge.domain.watchlist` | Implemented | Periodic watchlist entry, section diff delta & summary artifact models |
| `TargetProvider` | Domain (Cap 11) | `notebookbridge.domain.target` | Implemented | Multi-target backend protocol |
| `ConsolidationService`, `PreflightValidator`, `EthicalCrawlingPolicy` | Services (Cap 0/19) | `notebookbridge.services.*` | Implemented | Consolidation, disk/session preflight, `robots.txt` policy |
| `ContentDiffAnalyzer`, `WatchlistMonitorService` | Services (Cap 27) | `notebookbridge.services.diff_analyzer`, `watchlist_monitor` | Implemented | `difflib` section deltas, ETag/SHA-256 polling, archival & Tray/Webhook alerts |
| `AtomicJsonStateRepository` | Adapters (Cap 8) | `notebookbridge.adapters.atomic_json_state` | Implemented | Atomic temp-file replacement `state.json` store |
| `AtomicWatchlistRepository` | Adapters (Cap 27) | `notebookbridge.adapters.watchlist_store` | Implemented | Atomic `watchlist.json` & baseline snapshot store |
| `PlaywrightNotebookLMGateway` | Adapters (Cap 1/20/26/27) | `notebookbridge.adapters.playwright_gateway` | Implemented (`upload_media_source()`, audio download & `summarize_changes()`) | [Playwright](https://playwright.dev) browser automation with selector fallbacks & session guard |
| `OCREngineAdapter` | Adapters (Cap 2/26) | `notebookbridge.adapters.ocr_engine` | Implemented | [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR with `Pillow` preprocessing |
| `AudioSTTFallbackPipeline`, `FasterWhisperSTTEngine` | Services (Cap 14/15/26) | `notebookbridge.services.audio_downloader` | Implemented (`faster-whisper` & passthrough) | `$0.00` local STT & NotebookLM native media passthrough |
| `CISecurityGate`, `CVEAuditService`, `ASTSecurityService` | Services (Cap 22/26) | `notebookbridge.services.*` | Implemented | Real `pip-audit`, AST, and `bandit` security gate |
| `SPDXSBOMGenerator` | Packaging (Cap 11/26) | `notebookbridge.packaging.sbom` | Implemented | Full transitive `uv.lock` [SPDX](https://spdx.dev) 2.3 JSON SBOM generator |
| `CLI Dispatcher` | Application (Cap 0–27) | `notebookbridge.cli` | Implemented | 9 CLI subcommands (`test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, `gui`, `web-dashboard`, `auth`, `watch`) |
| `GuiWorkspaceState`, `PipelineCoordinator`, [`targets.py`](../../src/notebookbridge/gui/targets.py), `Workspace Builders (x6)` | GUI (Cap 25/26) | `notebookbridge.gui.*` | Implemented | Six [Flet](https://flet.dev) `1.1.4` workspaces, `REMOTE_SERVER`, error banner, `FilePicker`, & decoupled target providers |
| `NotebookBridgeUniversalApp`, `WebDashboard` | GUI (Cap 5/24/25/26) | `notebookbridge.gui.universal_app`, `web_dashboard` | Implemented | Adaptive Flet shell & [FastAPI](https://fastapi.tiangolo.com) + WebSocket server (`/api/v1/jobs/ingest`) |
| `OSSchedulerAdapter` | Adapters (Cap 31.4) | `notebookbridge.adapters.os_scheduler` | Implemented | Cross-platform OS background schedule installer (`crontab`, `launchd`, `schtasks`) |
