# 4. Logical View

The Logical View describes the object-oriented and functional structure of the `notebooklm` system, illustrating domain entities, value objects, domain services, protocols (interfaces), exceptions, and infrastructure adapters.

## 1. Domain Class & Entity Model

The domain layer (`src/notebooklm/domain/`) contains pure domain models and aggregate roots with **zero external dependencies**.

```mermaid
classDiagram
    class ContentHash {
        +hash_value: str
        +from_payload(): ContentHash
        +from_string(): ContentHash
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
        +register_source(): StateEntry
        +is_present(): bool
        +has_source(): bool
        +get_entry(): StateEntry
        +is_synced(): bool
        +__contains__(): bool
    }

    class StateRepository {
        <<Protocol>>
        +load(): IngestionState
        +save(): None
    }

    class JsonStateRepository {
        +file_path: Path
        +load(): IngestionState
        +save(): None
    }

    SourceDocument *-- ContextMetadata
    SourceDocument *-- ContentHash
    ConsolidatedSource *-- ContentHash
    Notebook o-- ConsolidatedSource
    IngestionState *-- StateEntry
    StateEntry *-- ContentHash
    StateRepository <|.. JsonStateRepository : implements
    StateRepository ..> IngestionState : persistence

    class RecursiveUrlCrawler {
        +max_pages_per_domain: int
        +max_depth: int
        +crawl(root_url: str) list
    }

    class SemanticClusteringEngine {
        +similarity_threshold: float
        +cluster(documents: list) list
    }

    class WebhookRelayHub {
        +endpoints: list
        +dispatch_event(event_type: str, payload: dict) bool
    }

    class EncryptedVault {
        +encrypt_preset(preset_json: str, passphrase: str) bytes
        +decrypt_preset(vault_bytes: bytes, passphrase: str) str
    }

    class SourcePruningEngine {
        +min_relevance_score: float
        +prune_and_compact(documents: list, config: dict) list
    }

    class SessionCheckpoint {
        +session_id: str
        +config_hash: str
        +started_at: float
        +current_step: str
        +completed_source_ids: list
        +in_flight_source_id: str
        +ttl_timestamp: float
        +is_expired(): bool
    }

    class SessionRecoveryEngine {
        +file_path: Path
        +create_checkpoint(session_id: str, config_data: dict) SessionCheckpoint
        +record_progress(session_id: str, completed_id: str, step: str) None
        +load_checkpoint() SessionCheckpoint
        +is_resumable(config_data: dict) bool
        +purge_checkpoint() bool
    }

    SessionRecoveryEngine ..> SessionCheckpoint : manages
```

---

## 2. Service & Adapter Model

Services (`src/notebooklm/services/`) encapsulate business logic and orchestration rules. Adapters (`src/notebooklm/adapters/`) implement infrastructure protocols.

```mermaid
classDiagram
    class PreflightValidator {
        +min_disk_gb: float
        +validate_profile(): ValidationResult
        +check_environment_health(): ValidationResult
        +validate_all(): ValidationResult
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
        +consolidate(): list
        +process_documents(): list
    }

    class EthicalCrawlingPolicy {
        +default_delay_seconds: float
        +user_agent: str
        +respect_robotstxt: bool
        +get_crawl_delay(): float
        +can_fetch(): bool
        +get_headers(): dict
    }

    class ObsidianExporter {
        +sanitize_wikilinks: bool
        +sanitize_filename(): str
        +format_front_matter(): str
        +convert_wikilinks(): str
        +format_document(): str
        +export_document(): Path
        +export_vault(): list
    }

    class SetupWizardController {
        +current_step: WizardStep
        +validator: PreflightValidator
        +validate_current_step(): tuple
        +next_step(): bool
        +previous_step(): bool
        +complete_setup(): WizardConfiguration
    }

    class SourceInspectorDashboard {
        +state: IngestionState
        +load_state(): None
        +get_stats(): DashboardStats
        +get_sources(): list
        +get_source_details(): dict
    }

    class HelpLinker {
        +docs_dir: Path
        +get_documentation_url(): str
        +get_help_markdown(): str
        +open_help_in_browser(): bool
    }

    class IMAPEmailAdapter {
        +username: str
        +provider: IMAPProvider
        +connect(): None
        +disconnect(): None
        +search_inbox(): list
        +extract_verification_code(): str
        +extract_magic_link(): str
        +convert_to_source_documents(): list
    }

    class OCREngineAdapter {
        +tesseract_cmd: str
        +is_available(): bool
        +preprocess_image(): bytes
        +extract_text(): str
        +extract_to_source_document(): SourceDocument
    }

    class PlaywrightNotebookLMGateway {
        +login(): None
        +upload_source(): str
        +delete_source(): None
    }

    class DynamicWebScraper {
        +policy: EthicalCrawlingPolicy
        +scrape_url(): SourceDocument
        +discover_feeds(): list
        +close(): None
        +__enter__(): DynamicWebScraper
        +__exit__(): None
    }

    class HTMLCleaner {
        +clean_html_to_markdown(): str
        +discover_rss_feeds(): list
    }

    class BaseParser {
        <<Abstract>>
        +parse(): SourceDocument
        +supports(): bool
    }

    class TextParser {
        +parse(): SourceDocument
        +supports(): bool
    }

    class HTMLParserStrategy {
        +parse(): SourceDocument
        +supports(): bool
    }

    class DocxParser {
        +parse(): SourceDocument
        +supports(): bool
    }

    class PptxParser {
        +parse(): SourceDocument
        +supports(): bool
    }

    class XlsxParser {
        +parse(): SourceDocument
        +supports(): bool
    }

    class PDFParser {
        +parse(): SourceDocument
        +supports(): bool
    }

    class CompositeDocumentParser {
        +register(): None
        +parse(): SourceDocument
        +supports(): bool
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
| `CheckpointService` | Services (Layer 1) | `notebooklm.services.checkpoint` | Implemented | Batch checkpoint & recovery manager |
| `NotebookLMGateway` | Domain (Layer 1) | `notebooklm.domain.protocols` | Implemented | Abstract protocol for NotebookLM remote gateways |
| `PlaywrightNotebookLMGateway` | Adapters (Layer 1) | `notebooklm.adapters.playwright_gateway` | Implemented | Playwright browser automation gateway |
| `DynamicWebScraper` | Adapters (Layer 1) | `notebooklm.adapters.dynamic_scraper` | Implemented | Headless DOM crawler & RSS scraper |
| `ObsidianExporter` | Extractors (Layer 2) | `notebooklm.extractors.obsidian` | Implemented | Obsidian Vault Markdown & Wikilink Exporter |
| `SetupWizardController` | GUI (Layer 2) | `notebooklm.gui.wizard` | Implemented | First-run setup wizard controller |
| `SourceInspectorDashboard` | GUI (Layer 2) | `notebooklm.gui.dashboard` | Implemented | Source inspector & sync history view model |
| `HelpLinker` | GUI (Layer 2) | `notebooklm.gui.help_linker` | Implemented | GUI help linker to documentation |
| `IMAPEmailAdapter` | Adapters (Layer 2) | `notebooklm.adapters.imap_adapter` | Implemented | Universal IMAP email gateway adapter |
| `OCREngineAdapter` | Adapters (Layer 2) | `notebooklm.adapters.ocr_engine` | Implemented | Tesseract OCR & OpenCV image preprocessor |
| `TrayScheduler` | Adapters (Layer 3) | `notebooklm.adapters.tray_scheduler` | Implemented | System tray background runner |
| `CloudSyncGateway` | Adapters (Layer 3) | `notebooklm.adapters.cloud_sync` | Implemented | Optional multi-account cloud sync |
| `EventHub` | Services (Layer 4) | `notebooklm.services.event_hub` | Implemented | Async/sync pipeline event distribution hub |
| `WebDashboard` | GUI (Layer 5) | `notebooklm.gui.web_dashboard` | Implemented | FastAPI Web Dashboard & WebSockets Event Stream |
| `WebSocketRouter` | Adapters (Layer 5) | `notebooklm.adapters.web.routers.ws` | Implemented | Asynchronous WebSockets Status Stream Endpoint |
| `BenchmarkResult` | Services (Layer 5) | `notebooklm.services.benchmarks` | Implemented | System benchmark execution metrics dataclass |
| `SystemBenchmarkRunner` | Services (Layer 5) | `notebooklm.services.benchmarks` | Implemented | End-to-end REST API & system benchmark runner |
| `HardenedEventHub` | Services (Layer 7) | `notebooklm.services.hardened_event_hub` | Implemented | Thread-safe async event hub with subscriber auto-pruning |
| `SystemMetricsCollector` | Services (Layer 7) | `notebooklm.services.metrics_service` | Implemented | CPU and RAM metrics collector |
| `MetricsRouter` | Adapters (Layer 7) | `notebooklm.adapters.web.routers.metrics` | Implemented | REST `/api/v1/metrics` & WebSockets `/ws/metrics` observability router |
| `AtomicJsonStateRepository` | Adapters (Layer 8) | `notebooklm.adapters.atomic_json_state` | Implemented | Atomic file replacement state repository |
| `SubprocessGuard` | Services (Layer 8) | `notebooklm.services.subprocess_guard` | Implemented | Thread-safe timeout guard and domain exception mapping for CLI tools |
| `BoilerplateFilter` | Extractors (Layer 9) | `notebooklm.extractors.boilerplate_filter` | Implemented | Automated web layout noise, navbar, footer & ad scrubber |
| `DeduplicationService` | Services (Layer 9) | `notebooklm.services.deduplication_service` | Implemented | Cross-run SHA-256 payload & canonical URL deduplication engine |
| `BundleOptimizer` | Services (Layer 9) | `notebooklm.services.bundle_optimizer` | Implemented | Smart NotebookLM capacity bundle optimizer (~450k words) |
| `TargetProvider` | Domain (Layer 11) | `notebooklm.domain.target` | Implemented | Multi-target backend protocol (`ensure_notebook_exists`, `upload_document`) |
| `NotebookLMTargetProvider` | Adapters (Layer 11) | `notebooklm.adapters.target_provider` | Implemented | Playwright-backed target provider adapter with auto-create capabilities |
| `TargetProviderRegistry` | Services (Layer 11) | `notebookbridge.services.target_engine` | Implemented | Dynamic target provider registry and auto-create dispatch service |
| `TestConfigAutomator` | Scripts (Layer 11) | `scripts.setup_test_config` | Implemented | Zero-PII `.env.test` configuration automator script |
| `GuiWorkspaceState` | GUI (Cap 25) | `notebookbridge.gui.state` | `[Planned]` | Synchronized cross-workspace state, `WorkspaceName`, `VIEW_ALIASES`, `FriendlyErrorTranslator` |
| `PipelineCoordinator` | GUI (Cap 25) | `notebookbridge.gui.pipeline` | `[Planned]` | Event-loop-safe background runner, `ObsidianTargetProvider`, `build_target_provider`, `uvicorn.Server` lifecycle |
| `Workspace Builders (x6)` | GUI (Cap 25) | `notebookbridge.gui.workspaces` | `[Planned]` | Six Flet 1.1.4 workspace modules (`setup_presets`, `sources_discovery`, `process_targets`, `audio_studio`, `monitor_extract`, `state_diagnostics`) |
| `NotebookBridgeUniversalApp` | GUI (Cap 24/25) | `notebookbridge.gui.universal_app` | Upgrading (`[Planned]` Cap 25) | Canonical Flet 6-workspace adaptive shell + `--web` launcher |
| `WebDashboard` | GUI (Cap 5/25) | `notebookbridge.gui.web_dashboard` | Upgrading (`[Planned]` Cap 25) | Live JS WebSocket/REST telemetry UI, dynamic `__version__`, localhost regex CORS |
