# 4. Logical View

The Logical View describes the object-oriented and functional structure of the `notebooklm` system, illustrating domain entities, value objects, domain services, protocols (interfaces), exceptions, and infrastructure adapters.

## 1. Domain Class & Entity Model

The domain layer (`src/notebooklm/domain/`) contains pure domain models and aggregate roots with **zero external dependencies**.

```mermaid
classDiagram
    class ContentHash {
        +str hash_value
        +from_payload(payload: str|bytes) ContentHash$
        +from_string(hash_str: str) ContentHash$
        +__str__() str
    }

    class ContextMetadata {
        +str source_url
        +str title
        +str author
        +str created_at
        +tuple[str, ...] breadcrumbs
    }

    class GatedRegistrationProfile {
        +str name
        +str primary_email
        +str|None secondary_email
        +str|None username
        +str|None password
    }

    class SourceDocument {
        +str id
        +str title
        +str content
        +ContextMetadata metadata
        +ContentHash content_hash
        +int word_count
    }

    class ConsolidatedSource {
        +str id
        +str title
        +str content
        +tuple[str, ...] source_ids
        +ContentHash composite_hash
        +int word_count
    }

    class Notebook {
        +str id
        +str name
        +str description
        +tuple[ConsolidatedSource, ...] sources
    }

    class StateEntry {
        +str source_id
        +ContentHash content_hash
        +str notebooklm_id
        +str last_synced_at
        +str notebooklm_source_id
        +str last_updated_at
    }

    class IngestionState {
        +dict~str, StateEntry~ entries
        +register_source(source_id: str, content_hash: ContentHash|str, notebooklm_id: str, last_synced_at: str|None) StateEntry
        +is_present(source_id: str) bool
        +has_source(source_id: str) bool
        +get_entry(source_id: str) StateEntry|None
        +is_synced(source_id: str, content_hash: ContentHash|str) bool
        +__contains__(source_id: str) bool
    }

    class StateRepository {
        <<Protocol>>
        +load() IngestionState
        +save(state: IngestionState) None
    }

    class JsonStateRepository {
        +Path file_path
        +load() IngestionState
        +save(state: IngestionState) None
    }

    SourceDocument *-- ContextMetadata
    SourceDocument *-- ContentHash
    ConsolidatedSource *-- ContentHash
    Notebook o-- ConsolidatedSource
    IngestionState *-- StateEntry
    StateEntry *-- ContentHash
    StateRepository <|.. JsonStateRepository : implements
    StateRepository ..> IngestionState : loads/saves
```

---

## 2. Service & Adapter Model

Services (`src/notebooklm/services/`) encapsulate business logic and orchestration rules. Adapters (`src/notebooklm/adapters/`) implement infrastructure protocols.

```mermaid
classDiagram
    class PreflightValidator {
        +float min_disk_gb
        +validate_profile(profile: GatedRegistrationProfile) ValidationResult
        +check_environment_health(path: str|Path, min_disk_gb: float|None) ValidationResult
        +validate_all(profile: GatedRegistrationProfile|None, path: str|Path, min_disk_gb: float|None) ValidationResult
    }

    class ValidationResult {
        +bool is_valid
        +tuple[str, ...] errors
        +tuple[str, ...] warnings
        +dict~str, Any~ metrics
        +bool success
    }

    class ConsolidationService {
        +int default_max_words
        +consolidate(documents: Sequence[SourceDocument], notebook_name: str, max_words: int|None) list[ConsolidatedSource]
        +process_documents(documents: Sequence[SourceDocument], notebook_name: str, max_words: int|None) list[ConsolidatedSource]
    }

    class EthicalCrawlingPolicy {
        +float default_delay_seconds
        +str user_agent
        +bool respect_robotstxt
        +get_crawl_delay(url: str) float
        +can_fetch(url: str, user_agent: str|None) bool
        +get_headers() dict~str, str~
    }

    class CheckpointService {
        <<[Planned]>>
        +str checkpoint_file
        +save_checkpoint(batch_id: str, status: str) None
        +resume_checkpoint(batch_id: str) dict
    }

    class PlaywrightNotebookLMGateway {
        <<[Planned]>>
        +login(credentials: dict) None
        +upload_source(notebook_id: str, content: str) str
        +delete_source(notebook_id: str, source_id: str) None
    }

    class DynamicWebScraper {
        +EthicalCrawlingPolicy policy
        +scrape_url(url: str) SourceDocument
        +discover_feeds(url: str) list[str]
        +close() None
        +__enter__() DynamicWebScraper
        +__exit__(*args) None
    }

    class HTMLCleaner {
        +clean_html_to_markdown(raw_html: str, url: str) str$
        +discover_rss_feeds(raw_html: str, base_url: str) list[str]$
    }

    class UniversalIMAPAdapter {
        <<[Planned]>>
        +connect(host: str, port: int) None
        +fetch_verification_code(sender: str) str
    }

    PreflightValidator ..> ValidationResult : produces
    PreflightValidator ..> GatedRegistrationProfile : validates
    ConsolidationService ..> SourceDocument : consumes
    ConsolidationService ..> ConsolidatedSource : produces
    DynamicWebScraper ..> EthicalCrawlingPolicy : enforces
    DynamicWebScraper ..> SourceDocument : produces
    DynamicWebScraper ..> HTMLCleaner : uses
```

---

## 3. State Entity Relationship (ER) Model

The state persistence schema represents the structure written to and loaded from `state.json` via `JsonStateRepository`.

```mermaid
erDiagram
    INGESTION_STATE ||--|{ STATE_ENTRY : contains
    STATE_ENTRY {
        string source_id PK "Unique identifier of input source document"
        string content_hash "SHA-256 hex string (64 characters)"
        string notebooklm_id "Remote NotebookLM assigned source identifier"
        string last_synced_at "ISO-8601 UTC timestamp"
    }

    NOTEBOOK ||--|{ CONSOLIDATED_SOURCE : bundles
    NOTEBOOK {
        string id PK "Notebook topic identifier"
        string name "Topic name (e.g. Bible, Kingdom Investing)"
        string description "Optional description text"
    }

    CONSOLIDATED_SOURCE ||--|{ SOURCE_DOCUMENT : composed_of
    CONSOLIDATED_SOURCE {
        string id PK "Bundle identifier (e.g., bible_bundle_1)"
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
    class Exception {
        <<Python Base>>
    }

    class DomainError {
        <<Base Domain Exception>>
    }

    class ValidationError {
        <<Raised on invalid entity or config data>>
    }

    class ConsolidationError {
        <<Raised on document bundling failure>>
    }

    class StateError {
        <<Raised on state file corruption or atomic save error>>
    }

    class InfrastructureError {
        <<[Planned] Base for gateway/scraping errors>>
    }

    class AuthenticationError {
        <<[Planned] Raised on Playwright session auth failure>>
    }

    Exception <|-- DomainError
    DomainError <|-- ValidationError
    DomainError <|-- ConsolidationError
    DomainError <|-- StateError
    DomainError <|-- InfrastructureError : [Planned]
    InfrastructureError <|-- AuthenticationError : [Planned]
```

---

## 5. Architectural Component Summary

| Component | Layer | Module Path | Status | Primary Responsibility |
|---|---|---|---|---|
| `ContentHash` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | SHA-256 hex validation & generation |
| `ContextMetadata` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | Source document metadata tracking |
| `GatedRegistrationProfile` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | User profile & email validation |
| `SourceDocument` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | Raw document entity & word counter |
| `ConsolidatedSource` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | Bundled source aggregate root |
| `Notebook` | Domain (Layer 0) | `notebooklm.domain.models` | Implemented | Topic collection aggregate root |
| `IngestionState` | Domain (Layer 0) | `notebooklm.domain.state` | Implemented | State repository aggregate root |
| `StateRepository` | Domain (Layer 0) | `notebooklm.domain.state` | Implemented | Abstract state persistence protocol |
| `ConsolidationService` | Services (Layer 0) | `notebooklm.services.consolidation` | Implemented | Document packaging & size capping |
| `PreflightValidator` | Services (Layer 0) | `notebooklm.services.validation` | Implemented | Health & disk space validation |
| `EthicalCrawlingPolicy` | Services (Layer 0) | `notebooklm.services.policy` | Implemented | Rate throttling & crawl policy |
| `JsonStateRepository` | Adapters (Layer 0) | `notebooklm.adapters.json_state` | Implemented | Atomic file-backed state repository |
| `CLI Dispatcher` | Application | `notebooklm.cli` | Implemented | Entrypoint CLI subcommands |
| `CheckpointService` | Services (Layer 1) | `notebooklm.services.checkpoint` | `[Planned]` | Batch checkpoint & recovery manager |
| `NotebookLMGateway` | Domain (Layer 1) | `notebooklm.domain.protocols` | Implemented | Abstract protocol for NotebookLM remote gateways |
| `PlaywrightNotebookLMGateway` | Adapters (Layer 1) | `notebooklm.adapters.playwright_gateway` | Implemented | Playwright browser automation gateway |
| `DynamicWebScraper` | Adapters (Layer 1) | `notebooklm.adapters.dynamic_scraper` | `[Planned]` | Headless DOM crawler & RSS scraper |
| `UniversalIMAPAdapter` | Adapters (Layer 2) | `notebooklm.adapters.imap_adapter` | `[Planned]` | Email verification code extractor |
| `OCREngine` | Adapters (Layer 2) | `notebooklm.adapters.ocr_engine` | `[Planned]` | Tesseract & OpenCV document parser |
| `TrayScheduler` | Adapters (Layer 3) | `notebooklm.adapters.tray_scheduler` | `[Planned]` | System tray background runner |
| `CloudSyncGateway` | Adapters (Layer 3) | `notebooklm.adapters.cloud_sync` | `[Planned]` | Optional multi-account cloud sync |
