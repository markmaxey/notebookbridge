# 4. Logical View

The Logical View describes the object-oriented and functional structure of the `notebooklm` system, illustrating domain entities, value objects, domain services, protocols (interfaces), exceptions, and infrastructure adapters.

## 1. Domain Class & Entity Model

The domain layer (`src/notebooklm/domain/`) contains pure domain models and aggregate roots with **zero external dependencies**.

```mermaid
classDiagram
    class ContentHash {
        +hash_value: str
        +from_payload(payload): ContentHash
        +from_string(hash_str: str): ContentHash
        +__str__(): str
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
        +notebooklm_id: str
        +last_synced_at: str
        +notebooklm_source_id: str
        +last_updated_at: str
    }

    class IngestionState {
        +entries: dict
        +register_source(source_id, content_hash, notebooklm_id, last_synced_at): StateEntry
        +is_present(source_id: str): bool
        +has_source(source_id: str): bool
        +get_entry(source_id: str): StateEntry
        +is_synced(source_id, content_hash): bool
        +__contains__(source_id: str): bool
    }

    class StateRepository {
        <<Protocol>>
        +load(): IngestionState
        +save(state: IngestionState): None
    }

    class JsonStateRepository {
        +file_path: Path
        +load(): IngestionState
        +save(state: IngestionState): None
    }

    SourceDocument *-- ContextMetadata
    SourceDocument *-- ContentHash
    ConsolidatedSource *-- ContentHash
    Notebook o-- ConsolidatedSource
    IngestionState *-- StateEntry
    StateEntry *-- ContentHash
    StateRepository <|.. JsonStateRepository : implements
    StateRepository ..> IngestionState : persistence
```

---

## 2. Service & Adapter Model

Services (`src/notebooklm/services/`) encapsulate business logic and orchestration rules. Adapters (`src/notebooklm/adapters/`) implement infrastructure protocols.

```mermaid
classDiagram
    class PreflightValidator {
        +min_disk_gb: float
        +validate_profile(profile): ValidationResult
        +check_environment_health(path, min_disk_gb): ValidationResult
        +validate_all(profile, path, min_disk_gb): ValidationResult
    }

    class ValidationResult {
        +is_valid: bool
        +errors: tuple
        +warnings: tuple
        +metrics: dict
        +success: bool
    }

    class ConsolidationService {
        +default_max_words: int
        +consolidate(documents, notebook_name, max_words): list
        +process_documents(documents, notebook_name, max_words): list
    }

    class EthicalCrawlingPolicy {
        +default_delay_seconds: float
        +user_agent: str
        +respect_robotstxt: bool
        +get_crawl_delay(url): float
        +can_fetch(url, user_agent): bool
        +get_headers(): dict
    }

    class CheckpointService {
        <<Planned>>
        +checkpoint_file: str
        +save_checkpoint(batch_id, status): None
        +resume_checkpoint(batch_id): dict
    }

    class PlaywrightNotebookLMGateway {
        <<Planned>>
        +login(credentials): None
        +upload_source(notebook_id, content): str
        +delete_source(notebook_id, source_id): None
    }

    class DynamicWebScraper {
        +policy: EthicalCrawlingPolicy
        +scrape_url(url): SourceDocument
        +discover_feeds(url): list
        +close(): None
        +__enter__(): DynamicWebScraper
        +__exit__(args): None
    }

    class HTMLCleaner {
        +clean_html_to_markdown(raw_html, url): str
        +discover_rss_feeds(raw_html, base_url): list
    }

    class BaseParser {
        <<Abstract>>
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class TextParser {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class HTMLParserStrategy {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class DocxParser {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class PptxParser {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class XlsxParser {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class PDFParser {
        +parse(source, metadata): SourceDocument
        +supports(fmt): bool
    }

    class CompositeDocumentParser {
        +register(parser): None
        +parse(source, format_hint, metadata): SourceDocument
        +supports(fmt): bool
    }

    PreflightValidator ..> ValidationResult : produces
    PreflightValidator ..> GatedRegistrationProfile : validates
    ConsolidationService ..> SourceDocument : consumes
    ConsolidationService ..> ConsolidatedSource : produces
    DynamicWebScraper ..> EthicalCrawlingPolicy : enforces
    DynamicWebScraper ..> SourceDocument : produces
    DynamicWebScraper ..> HTMLCleaner : uses
    BaseParser <|-- TextParser
    BaseParser <|-- HTMLParserStrategy
    BaseParser <|-- DocxParser
    BaseParser <|-- PptxParser
    BaseParser <|-- XlsxParser
    BaseParser <|-- PDFParser
    BaseParser <|-- CompositeDocumentParser
    CompositeDocumentParser o-- BaseParser
    BaseParser ..> SourceDocument : produces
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

    Exception <|-- DomainError
    DomainError <|-- ValidationError
    DomainError <|-- ConsolidationError
    DomainError <|-- StateError
    DomainError <|-- InfrastructureError
    InfrastructureError <|-- AuthenticationError
    DomainError <|-- ParserError
    ParserError <|-- UnsupportedFormatError
    ParserError <|-- DocumentCorruptedError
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
