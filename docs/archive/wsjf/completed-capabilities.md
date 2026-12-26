# ADR 9 Archive: Completed Capabilities 0–44 WSJF & Gherkin Traceability

This archive preserves the full Feature tables, Acceptance Criteria, Git tags, commit SHAs, and Gherkin Traceability Matrices for completed/implemented Capabilities **0–44** (moved out of [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) to keep the active roadmap lean).

---

### Capability 0: Core Domain Models & Validation (v1.0.0 Completed)
*Must be implemented first to establish core domain contracts, schemas, and pre-flight health gates.*
- **Capability AC:** *Users and system modules can create, validate, and persist core ingestion domain models (notebooks, source documents, consolidated bundles) with zero-PII exposure and ethical crawling compliance.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **0.1** | **Consolidation Service & Idempotent State Store (`state.json`)** | Provides atomic document consolidation and idempotent state persistence to prevent duplicate ingestion. | [tests/features/03_consolidation.feature](../../tests/features/03_consolidation.feature)<br>[tests/features/06_json_state.feature](../../tests/features/06_json_state.feature) | 34 | 3 | **11.33** | Completed (`feat/layer0-1-consolidation-state-store` @ `33f942f`) |
| **0.2** | **Pre-Flight Health & PII Format Validator** | Validates system readiness and sanitizes configuration files to prevent credential leakage. | [tests/features/04_validation.feature](../../tests/features/04_validation.feature)<br>[tests/features/01_domain_models.feature](../../tests/features/01_domain_models.feature) | 26 | 3 | **8.67** | Completed (`feat/layer0-2-preflight-pii-validator` @ `9c3267a`) |
| **0.3** | **Ethical Crawling & Rate Throttling Policy (`robots.txt`)** | Respects remote site robots.txt directives and enforces polite request rate limits. | [tests/features/05_policy.feature](../../tests/features/05_policy.feature) | 21 | 2 | **10.50** | Completed (`feat/layer0-3-ethical-crawling-policy` @ `338ade4`) |

#### Gherkin Traceability Matrix
- **Feature 0.1: Consolidation Service & Idempotent State Store (`state.json`)**
  - **File:** [tests/features/03_consolidation.feature](../../tests/features/03_consolidation.feature) (`Feature: Consolidation Domain Service`)
    - `Scenario: Bundling multiple source documents into a single consolidated source`
    - `Scenario: Splitting documents when word count cap is exceeded`
    - `Scenario: Handling empty document list`
    - `Scenario: Validating max word cap bounds`
    - `Scenario: Validating default max word cap constructor bounds`
    - `Scenario: Ensuring every consolidated bundle respects the word count cap strictly`
    - `Scenario: Preventing bundle ID collisions for notebooks with similar titles`
  - **File:** [tests/features/06_json_state.feature](../../tests/features/06_json_state.feature) (`Feature: Atomic State Store JSON Repository`)
    - `Scenario: Persisting IngestionState atomically to state.json`
    - `Scenario: Loading state repository when file does not exist`
    - `Scenario: Overwriting and updating existing state atomically`
    - `Scenario: Raising StateError when loading a corrupted state file`
    - `Scenario: Default file path initialization and Protocol compliance`
- **Feature 0.2: Pre-Flight Health & PII Format Validator**
  - **File:** [tests/features/04_validation.feature](../../tests/features/04_validation.feature) (`Feature: Pre-Flight Health & PII Validator`)
    - `Scenario: Validating valid PII registration profile`
    - `Scenario: Failing validation when disk space is below minimum threshold`
    - `Scenario: Passing environment health check when disk space is sufficient`
    - `Scenario: Validating both environment health and registration profile together`
    - `Scenario: Rejecting invalid minimum disk space threshold`
  - **File:** [tests/features/01_domain_models.feature](../../tests/features/01_domain_models.feature) (`Feature: Core Domain Models & Value Objects`)
    - `Scenario: Computing SHA-256 ContentHash from payload`
    - `Scenario: Validating gated registration profile emails`
    - `Scenario: Validating gated registration profile with valid email`
    - `Scenario: Creating a SourceDocument with metadata and content hash`
    - `Scenario: Instantiating ConsolidatedSource and Notebook models`
- **Feature 0.3: Ethical Crawling & Rate Throttling Policy (`robots.txt`)**
  - **File:** [tests/features/05_policy.feature](../../tests/features/05_policy.feature) (`Feature: Ethical Crawling & Rate Throttling Policy`)
    - `Scenario: Enforcing polite default crawl delay for web targets`
    - `Scenario: Custom User-Agent header generation`
    - `Scenario: Validation of non-negative crawl delay`
    - `Scenario: Checking URL fetch permission with robots.txt policy`
    - `Scenario: Handling invalid URL format for crawl delay`
    - `Scenario: Handling invalid URL format for fetch permission`


---

### Capability 1: Core Infrastructure & Gateway Engine (v1.0.0 Completed)
*Depends on Capability 0 domain contracts.*
- **Capability AC:** *System reliably executes web automation, Google authentication, and dynamic page scraping with exponential backoff fault tolerance.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **1.1** | **Fault Tolerance, Retries (`tenacity`) & Atomic Checkpoints** | Retries transient network failures automatically and records state checkpoints for recovery. | [tests/features/08_resilience.feature](../../tests/features/08_resilience.feature)<br>[tests/features/09_checkpoint.feature](../../tests/features/09_checkpoint.feature) | 34 | 3 | **11.33** | Completed (`feat/layer1-1-resilience-checkpoints` @ `e59def0`) |
| **1.2** | **Core Playwright Gateway Adapter (Google Auth & Uploads)** | Automates Google login authentication and source document uploads into NotebookLM. | [tests/features/10_gateway_protocol.feature](../../tests/features/10_gateway_protocol.feature)<br>[tests/features/11_playwright_gateway.feature](../../tests/features/11_playwright_gateway.feature) | 39 | 5 | **7.80** | Completed (`feat/layer1-2-playwright-gateway` @ `e86665f`) |
| **1.3** | **Dynamic Web Scraper (JS Rendering & Blog Feed Discovery)** | Renders JavaScript-heavy dynamic websites and auto-discovers embedded blog feed headers. | [tests/features/13_dynamic_scraper.feature](../../tests/features/13_dynamic_scraper.feature)<br>[tests/features/12_html_cleaner.feature](../../tests/features/12_html_cleaner.feature) | 26 | 3 | **8.67** | Completed (`feat/layer1-3-dynamic-web-scraper` @ `ab7db7c`) |

#### Gherkin Traceability Matrix
- **Feature 1.1: Fault Tolerance, Retries (`tenacity`) & Atomic Checkpoints**
  - **File:** [tests/features/08_resilience.feature](../../tests/features/08_resilience.feature) (`Feature: Resilient Execution Engine with Retries`)
    - `Scenario: Retrying transient errors until success`
    - `Scenario: Exhausting retries on persistent transient error`
  - **File:** [tests/features/09_checkpoint.feature](../../tests/features/09_checkpoint.feature) (`Feature: Batch Checkpoint Service`)
    - `Scenario: Committing progress atomically per document`
    - `Scenario: Resuming processing from last checkpoint`
- **Feature 1.2: Core Playwright Gateway Adapter (Google Auth & Uploads)**
  - **File:** [tests/features/10_gateway_protocol.feature](../../tests/features/10_gateway_protocol.feature) (`Feature: NotebookLM Gateway Protocol Definition`)
    - `Scenario: Verifying protocol implementation compliance`
  - **File:** [tests/features/11_playwright_gateway.feature](../../tests/features/11_playwright_gateway.feature) (`Feature: Playwright NotebookLM Gateway Adapter`)
    - `Scenario: Authenticating session and selecting a notebook`
    - `Scenario: Uploading a source document via Playwright gateway`
    - `Scenario: Deleting a source document via Playwright gateway`
- **Feature 1.3: Dynamic Web Scraper (JS Rendering & Blog Feed Discovery)**
  - **File:** [tests/features/13_dynamic_scraper.feature](../../tests/features/13_dynamic_scraper.feature) (`Feature: Dynamic Web Scraper with Ethical Crawl Policy`)
    - `Scenario: Scraping a web page allowed by ethical policy`
    - `Scenario: Rejecting invalid or disallowed URLs`
    - `Scenario: Discovering RSS feeds from a web page`
    - `Scenario: Cleaning up browser resources via context manager or close`
    - `Scenario: Handling page navigation timeouts or network failures`
  - **File:** [tests/features/12_html_cleaner.feature](../../tests/features/12_html_cleaner.feature) (`Feature: HTML Content Cleaning and RSS Feed Discovery`)
    - `Scenario: Extracting clean markdown text from raw HTML payload`
    - `Scenario: Auto-discovering RSS feed URLs from HTML head`


---

### Capability 2: Universal Extractors, Parsers & Desktop UX (v1.0.0 Completed)
*Depends on Capability 1 infrastructure.*
- **Capability AC:** *Users can extract content across PDF, Word, Excel, PowerPoint, HTML, OCR images, and email formats via desktop GUI or CLI.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **2.1** | **Multi-Format Parsers (PDF, DOCX, PPTX, XLSX, HTML)** | Extracts clean text content and contextual origin metadata from multi-format files. | [tests/features/14_base_parsers.feature](../../tests/features/14_base_parsers.feature)<br>[tests/features/15_office_parsers.feature](../../tests/features/15_office_parsers.feature)<br>[tests/features/16_composite_pdf_parsers.feature](../../tests/features/16_composite_pdf_parsers.feature) | 24 | 3 | **8.00** | Completed (`feat/layer2-1-multiformat-parsers` @ `4003a1f`) |
| **2.2** | **Obsidian Vault Compatible Archive Exporter** | Exports local Markdown archives structured with frontmatter and wikilinks for Obsidian compatibility. | [tests/features/17_obsidian_exporter.feature](../../tests/features/17_obsidian_exporter.feature) | 16 | 2 | **8.00** | Completed (`feat/layer2-2-obsidian-exporter` @ `0f9da35`) |
| **2.3** | **Desktop GUI & First-Run Setup Wizard** | Guides non-technical users through initial pipeline setup and desktop configuration. | [tests/features/18_gui_wizard.feature](../../tests/features/18_gui_wizard.feature) | 26 | 5 | **5.20** | Completed (`feat/layer2-3-desktop-gui-setup-wizard` @ `6cc750f`) |
| **2.4** | **GUI Help & Documentation Linker ([docs/USER_GUIDE.md](../USER_GUIDE.md))** | Connects desktop GUI directly to local user guide documentation and help topics. | [tests/features/20_gui_help_linker.feature](../../tests/features/20_gui_help_linker.feature) | 13 | 1 | **13.00** | Completed (`feat/layer2-4-gui-help-linker` @ `81b9fda`) |
| **2.5** | **Universal IMAP Adapter (Gmail, AOL, Outlook, Custom)** | Ingests email messages and processes gated registration confirmation links via IMAP. | [tests/features/21_imap_adapter.feature](../../tests/features/21_imap_adapter.feature) | 16 | 3 | **5.33** | Completed (`feat/layer2-5-universal-imap-adapter` @ `c6ec6e2`) |
| **2.6** | **Bundled Tesseract OCR & Pillow Engine** | Extracts embedded text from scanned PDF documents and standalone image files using `Pillow` preprocessing. | [tests/features/22_ocr_engine.feature](../../tests/features/22_ocr_engine.feature) | 21 | 5 | **4.20** | Completed (`feat/layer2-6-tesseract-ocr-adapter` @ `4b088a8`) |

#### Gherkin Traceability Matrix
- **Feature 2.1: Multi-Format Parsers (PDF, DOCX, PPTX, XLSX, HTML)**
  - **File:** [tests/features/14_base_parsers.feature](../../tests/features/14_base_parsers.feature) (`Feature: Base Document Parsing Strategies and Text/HTML Extraction`)
    - `Scenario: Parsing a plain text file into a SourceDocument`
    - `Scenario: Parsing an HTML string into a SourceDocument using HTMLParserStrategy`
    - `Scenario: Attempting to parse with unsupported format hint raises UnsupportedFormatError`
  - **File:** [tests/features/15_office_parsers.feature](../../tests/features/15_office_parsers.feature) (`Feature: Office Document Extraction (DOCX, PPTX, XLSX)`)
    - `Scenario: Parsing a Word DOCX document into Markdown headings and paragraphs`
    - `Scenario: Parsing a PowerPoint PPTX presentation into ordered slide content`
    - `Scenario: Parsing an Excel XLSX workbook into Markdown tables per worksheet`
    - `Scenario: Handling corrupted Office document bytes raises DocumentCorruptedError`
    - `Scenario: Office parsers handle file paths, format hints, corrupted files, and special shapes`
  - **File:** [tests/features/16_composite_pdf_parsers.feature](../../tests/features/16_composite_pdf_parsers.feature) (`Feature: PDF Extraction, Composite Parser Dispatch, and Artifact Sanitization`)
    - `Scenario: Parsing a PDF document using PDFParser`
    - `Scenario: Composite document parser auto-detects file format from file path extension`
    - `Scenario: Attempting to parse unknown file format via Composite parser raises UnsupportedFormatError`
    - `Scenario: Parsing text with embedded base64 data URIs and control characters sanitizes content`
    - `Scenario: PDFParser handles format detection, title fallbacks, and corrupt streams`
    - `Scenario: CompositeDocumentParser and parse_document helper handle custom parsers, formats, and errors`
- **Feature 2.2: Obsidian Vault Compatible Archive Exporter**
  - **File:** [tests/features/17_obsidian_exporter.feature](../../tests/features/17_obsidian_exporter.feature) (`Feature: Obsidian Vault Compatible Exporter`)
    - `Scenario: Exporting a SourceDocument into an Obsidian Markdown note with YAML front matter`
    - `Scenario: Converting document references and breadcrumbs into Obsidian wikilinks`
    - `Scenario: Exporting a batch of documents generates a valid vault index file`
    - `Scenario: Filename collisions on distinct notebooks generate unique filenames`
- **Feature 2.3: Desktop GUI & First-Run Setup Wizard**
  - **File:** [tests/features/18_gui_wizard.feature](../../tests/features/18_gui_wizard.feature) (`Feature: Desktop GUI First-Run Setup Wizard`)
    - `Scenario: Step-by-step wizard navigation and email configuration validation`
    - `Scenario: Wizard rejects invalid email address in configuration`
    - `Scenario: Finalizing setup runs environment preflight checks and outputs WizardConfiguration`
- **Feature 2.4: GUI Help & Documentation Linker ([docs/USER_GUIDE.md](../USER_GUIDE.md))**
  - **File:** [tests/features/20_gui_help_linker.feature](../../tests/features/20_gui_help_linker.feature) (`Feature: GUI Documentation & Help Linker`)
    - `Scenario: Resolving help topic codes to documentation URLs and Markdown sections`
    - `Scenario: Extracting help Markdown content for embedded modal dialogs`
    - `Scenario: Opening help topic triggers system browser launcher function`
- **Feature 2.5: Universal IMAP Adapter (Gmail, AOL, Outlook, Custom)**
  - **File:** [tests/features/21_imap_adapter.feature](../../tests/features/21_imap_adapter.feature) (`Feature: Universal IMAP Email Gateway Adapter`)
    - `Scenario: Parsing an email MIME message into EmailMessageSummary and SourceDocument`
    - `Scenario: Extracting magic link URL from registration verification email`
    - `Scenario: Searching inbox with mock IMAP client returns matching messages`
    - `Scenario: Failing to find verification code in message body raises VerificationCodeNotFoundError`
    - `Scenario: Connection or authentication failure raises appropriate exceptions`
    - `Scenario: Converting email summary with attachment to SourceDocument list`
- **Feature 2.6: Bundled Tesseract OCR & Pillow Engine**
  - **File:** [tests/features/22_ocr_engine.feature](../../tests/features/22_ocr_engine.feature) (`Feature: Bundled Tesseract OCR and OpenCV Engine`)
    - `Scenario: Checking OCR engine availability`
    - `Scenario: Preprocessing image bytes with grayscale and binarization`
    - `Scenario: Extracting scanned text into a SourceDocument`
    - `Scenario: Attempting OCR extraction when engine is unavailable raises OCREngineUnavailableError`
    - `Scenario: Sanitizing raw OCR text output with non-printable characters`
    - `Scenario: Handling PyTesseract extraction errors as OCRExtractionError`
    - `Scenario: Default metadata generation when extracting to SourceDocument`


---

### Capability 3: Background Operations, Observability & CI/CD Release (v1.0.0 Completed)
*Depends on Capability 2 adapters & GUI.*
- **Capability AC:** *System provides background scheduled runs, system tray notifications, PII-free diagnostic bundle exporting, and multi-OS binary builds.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **3.1** | **1-Click PII-Free Diagnostic Support Exporter** | Packages sanitized execution logs and system diagnostics into zip files for bug reports. | [tests/features/23_diagnostics.feature](../../tests/features/23_diagnostics.feature) | 13 | 2 | **6.50** | Completed (`feat/layer3-1-pii-free-diagnostics` @ `d73dd82`) |
| **3.2** | **System Tray Background Scheduler** | Runs recurring scheduled syncs in background system tray with OS notification popups. | [tests/features/24_tray_scheduler.feature](../../tests/features/24_tray_scheduler.feature) | 13 | 3 | **4.33** | Completed (`feat/layer3-2-background-scheduler` @ `fdbc1ad`) |
| **3.3** | **PyInstaller & GitHub Actions CI/CD Pipeline** | Automates building native single-file executables across Windows, macOS, and Linux. | [tests/features/26_ci_pyinstaller.feature](../../tests/features/26_ci_pyinstaller.feature) | 19 | 5 | **3.80** | Completed (`feat/layer3-3-pyinstaller-ci-cd` @ `c528e81`) |
| **3.4** | **Source Inspector & Sync History Dashboards** | Displays word count statistics, token estimates, and historical sync logs in GUI. | [tests/features/19_gui_dashboard.feature](../../tests/features/19_gui_dashboard.feature)<br>[tests/features/27_source_inspector_dashboard.feature](../../tests/features/27_source_inspector_dashboard.feature) | 10 | 3 | **3.33** | Completed (`feat/layer3-4-source-inspector-dashboard` @ `cd0ad55`) |
| **3.5** | **Optional Cloud Sync & Multi-Account Switcher** | Mirrors local archives to cloud paths and switches between multiple Google account profiles. | [tests/features/25_cloud_sync.feature](../../tests/features/25_cloud_sync.feature) | 7 | 3 | **2.33** | Completed (`feat/layer3-5-cloud-sync-multiaccount` @ `081620c`) |

#### Gherkin Traceability Matrix
- **Feature 3.1: 1-Click PII-Free Diagnostic Support Exporter**
  - **File:** [tests/features/23_diagnostics.feature](../../tests/features/23_diagnostics.feature) (`Feature: PII-Free Diagnostic Support Exporter`)
    - `Scenario: Exporting diagnostic bundle scrubs sensitive PII and creates zip archive`
    - `Scenario: Sanitizer scrubs quoted JSON passwords, macOS home paths, tagged emails, and base64 tokens`
    - `Scenario: Sanitizer scrubs passphrases, pin numbers, and private keys`
- **Feature 3.2: System Tray Background Scheduler**
  - **File:** [tests/features/24_tray_scheduler.feature](../../tests/features/24_tray_scheduler.feature) (`Feature: System Tray Adapter and Background Scheduler`)
    - `Scenario: Scheduler executes background sync callback periodically`
    - `Scenario: System tray notification dispatching with headless fallback`
    - `Scenario: System tray adapter falls back gracefully when handler is missing or throws error`
    - `Scenario: Trigger now uses execution mutex to prevent concurrent sync callback execution`
- **Feature 3.3: PyInstaller & GitHub Actions CI/CD Pipeline**
  - **File:** [tests/features/26_ci_pyinstaller.feature](../../tests/features/26_ci_pyinstaller.feature) (`Feature: PyInstaller Packaging and GitHub Actions Release Workflow`)
    - `Scenario: PyInstaller spec file generation and entrypoint resolution`
    - `Scenario: Root PyInstaller spec file generation`
    - `Scenario: PyInstaller build options retrieval`
    - `Scenario: PyInstaller binary executable compilation CLI command generation`
    - `Scenario: GitHub Actions release workflow validation`
- **Feature 3.4: Source Inspector & Sync History Dashboards**
  - **File:** [tests/features/19_gui_dashboard.feature](../../tests/features/19_gui_dashboard.feature) (`Feature: Source Inspector and Sync History Dashboard`)
    - `Scenario: Loading IngestionState into dashboard calculates total, synced, and pending source stats`
    - `Scenario: Filtering sources by sync status and search query`
    - `Scenario: Inspecting source metadata details returns formatted dictionary`
  - **File:** [tests/features/27_source_inspector_dashboard.feature](../../tests/features/27_source_inspector_dashboard.feature) (`Feature: Advanced Source Inspector and Sync History Dashboard`)
    - `Scenario: Detailed source content inspection and token estimation`
    - `Scenario: Sync audit timeline log retrieval`
    - `Scenario: Retrying a single failed source entry`
    - `Scenario: Batch retrying all failed source entries`
    - `Scenario: Exporting sync history log to formatted JSON`
- **Feature 3.5: Optional Cloud Sync & Multi-Account Switcher**
  - **File:** [tests/features/25_cloud_sync.feature](../../tests/features/25_cloud_sync.feature) (`Feature: Optional Cloud Sync and Multi-Account Profile Gateway`)
    - `Scenario: Cloud sync is disabled by default`
    - `Scenario: Enabling cloud sync copies local archive files to target directory`
    - `Scenario: Cloud sync ignores symlinks and prevents path traversal`
    - `Scenario: Registering multiple account profiles, listing profiles, and switching active profile`


---

### Capability 4: Vector Storage, Semantic Search & Local RAG Pipeline (v1.1.0 Superseded)
*Depends on Capability 0–3 core domain contracts (Superseded in v1.4.0).*
- **Capability AC:** *Provides local document chunking, vector indexing, and RAG context synthesis.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **4.1** | **Recursive Document Chunking & Vector Models (`domain/vector.py`)** | Chunks document payloads and builds vector embedding data structures. | `N/A (Subsystem Purged)` | 38 | 3 | **12.67** | Completed (`feat/layer4-1-vector-models` @ `c0516ef`) |
| **4.2** | **Local Vector Store & Similarity Search Engine (`services/vector_search.py`)** | Indexes chunk vectors for fast cosine similarity query matches. | `N/A (Subsystem Purged)` | 34 | 3 | **11.33** | Completed (`feat/layer4-2-vector-store-search` @ `e86665f`) |
| **4.3** | **Local RAG Context Builder & Synthesis Pipeline (`services/rag_service.py`)** | Assembles top vector matches into grounded synthesis contexts. | `N/A (Subsystem Purged)` | 31 | 3 | **10.33** | Completed (`feat/layer4-3-rag-pipeline` @ `2ef2822`) |

#### Gherkin Traceability Matrix
- **Feature 4.1: Recursive Document Chunking & Vector Models (`domain/vector.py`)**
  - *Subsystem vector store and local RAG code paths purged in v1.4.0.*
- **Feature 4.2: Local Vector Store & Similarity Search Engine (`services/vector_search.py`)**
  - *Subsystem vector store and local RAG code paths purged in v1.4.0.*
- **Feature 4.3: Local RAG Context Builder & Synthesis Pipeline (`services/rag_service.py`)**
  - *Subsystem vector store and local RAG code paths purged in v1.4.0.*


---

### Capability 5: Asynchronous FastAPI Web Dashboard & Real-Time Event Hub (v1.1.0 Completed)
*Depends on Capability 4 vector engine.*
- **Capability AC:** *Exposes asynchronous REST management API, WebSockets real-time status streams, and web dashboard.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **5.1** | **Async FastAPI REST Gateway & Control Router ([web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py))** | Exposes REST API endpoints to trigger ingestion runs and query status. | [tests/features/34_web_dashboard.feature](../../tests/features/34_web_dashboard.feature) | 34 | 3 | **11.33** | Completed (`feat/layer5-1-fastapi-dashboard` @ `a21d99d`) |
| **5.2** | **Real-Time WebSockets Status Stream & Event Hub ([routers/ws.py](../../src/notebookbridge/adapters/web/routers/ws.py))** | Streams real-time pipeline execution progress events over WebSockets. | [tests/features/37_web_sockets_event_stream.feature](../../tests/features/37_web_sockets_event_stream.feature) | 26 | 2 | **13.00** | Completed (`feat/layer5-2-websockets-event-hub` @ `cf2a40d`) |
| **5.3** | **Interactive Web Dashboard UI & System Benchmarks ([benchmarks.py](../../src/notebookbridge/services/benchmarks.py))** | Renders interactive web UI dashboard and system throughput benchmarks. | [tests/features/32_e2e_benchmarks.feature](../../tests/features/32_e2e_benchmarks.feature)<br>[tests/features/38_e2e_benchmarks.feature](../../tests/features/38_e2e_benchmarks.feature) | 28 | 4 | **7.00** | Completed (`feat/layer5-3-system-benchmarks` @ `59d093c`) |

#### Gherkin Traceability Matrix
- **Feature 5.1: Async FastAPI REST Gateway & Control Router ([web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py))**
  - **File:** [tests/features/34_web_dashboard.feature](../../tests/features/34_web_dashboard.feature) (`Feature: FastAPI Web Dashboard & Event Hub Service`)
    - `Scenario: EventHub registers subscribers and broadcasts events`
    - `Scenario: Requesting health check endpoint`
    - `Scenario: Requesting pipeline status endpoint`
    - `Scenario: Publishing events via REST API endpoint and retrieving events`
    - `Scenario: Streaming real-time events over WebSocket`
    - `Scenario: Accessing dashboard HTML index page`
- **Feature 5.2: Real-Time WebSockets Status Stream & Event Hub ([routers/ws.py](../../src/notebookbridge/adapters/web/routers/ws.py))**
  - **File:** [tests/features/37_web_sockets_event_stream.feature](../../tests/features/37_web_sockets_event_stream.feature) (`Feature: WebSockets Event Stream Hub`)
    - `Scenario: Subscribing to live pipeline progress events via WebSocket`
    - `Scenario: Broadcast emitted events to multiple WebSocket clients`
    - `Scenario: Disconnect cleanup of WebSocket subscribers`
- **Feature 5.3: Interactive Web Dashboard UI & System Benchmarks ([benchmarks.py](../../src/notebookbridge/services/benchmarks.py))**
  - **File:** [tests/features/32_e2e_benchmarks.feature](../../tests/features/32_e2e_benchmarks.feature) (`Feature: NotebookLM End-to-End Performance Benchmarks and Audit Metrics`)
    - `Scenario: Benchmark document consolidation and composite SHA-256 hashing speed`
    - `Scenario: Benchmark state persistence throughput and state audit verification`
    - `Scenario: Benchmark HTML cleaning and diagnostic PII redaction speed`
  - **File:** [tests/features/38_e2e_benchmarks.feature](../../tests/features/38_e2e_benchmarks.feature) (`Feature: Feature 38 End-to-End System Benchmarks & Performance Audit Metrics`)
    - `Scenario: End-to-End Web Dashboard REST API and Event Emission Benchmarking`
    - `Scenario: System benchmark audit report generation`


---

### Capability 6: Disk-Backed Persistent Vector Store & Batch Ingestion (v1.2.0 Superseded)
*Depends on Capability 4 vector models (Superseded in v1.4.0).*
- **Capability AC:** *Stores vector embeddings on disk in SQLite for batch document processing and query caching.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **6.1** | **Disk-Backed SQLite Vector Store (`sqlite_vector_store.py`)** | Persists document vectors to SQLite database tables for offline retrieval. | `N/A (Subsystem Purged)` | 36 | 3 | **12.00** | Completed (`feat/layer6-1-sqlite-vector-store` @ `5dd8e8e`) |
| **6.2** | **Vectorized Similarity Computation & Batch Ingestion** | Computes similarity matrices across large document batches efficiently. | `N/A (Subsystem Purged)` | 33 | 3 | **11.00** | Completed (`feat/layer6-2-batch-ingestion` @ `5dd8e8e`) |

#### Gherkin Traceability Matrix
- **Feature 6.1: Disk-Backed SQLite Vector Store (`sqlite_vector_store.py`)**
  - *Subsystem vector store and local RAG code paths purged in v1.4.0.*
- **Feature 6.2: Vectorized Similarity Computation & Batch Ingestion**
  - *Subsystem vector store and local RAG code paths purged in v1.4.0.*


---

### Capability 7: Hardened WebSockets Hub & Real-Time Metrics Gateway (v1.2.0 Completed)
*Depends on Capability 5 WebSockets hub.*
- **Capability AC:** *Delivers high-concurrency WebSocket messaging with real-time system metrics collection.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **7.1** | **Hardened Async Subscriber Event Hub ([hardened_event_hub.py](../../src/notebookbridge/services/hardened_event_hub.py))** | Manages multiple subscriber connections with automatic subscriber queue cleanup. | [tests/features/40_hardened_event_hub.feature](../../tests/features/40_hardened_event_hub.feature) | 30 | 2 | **15.00** | Completed (`feat/layer7-1-hardened-event-hub` @ `f2846f0`) |
| **7.2** | **System Metrics Collector & REST/WS Metrics Router ([routers/metrics.py](../../src/notebookbridge/adapters/web/routers/metrics.py))** | Gathers CPU, RAM, and sync rate metrics for REST and WebSocket consumers. | [tests/features/43_system_metrics.feature](../../tests/features/43_system_metrics.feature) | 26 | 2 | **13.00** | Completed (`feat/layer7-2-system-metrics-router` @ `e4bc8a1`) |

#### Gherkin Traceability Matrix
- **Feature 7.1: Hardened Async Subscriber Event Hub ([hardened_event_hub.py](../../src/notebookbridge/services/hardened_event_hub.py))**
  - **File:** [tests/features/40_hardened_event_hub.feature](../../tests/features/40_hardened_event_hub.feature) (`Feature: Hardened Async WebSockets Subscriber Event Hub`)
    - `Scenario: Disconnect handling and subscriber auto-pruning`
    - `Scenario: Publishing synchronously from worker thread delivers event safely to async queue subscriber`
    - `Scenario: Async publish prunes failing coroutine and full queue subscribers`
    - `Scenario: Async subscribe and unsubscribe manage subscriber lifecycle cleanly`
    - `Scenario: Hub statistics report active subscribers, event history count, and max history limit`
- **Feature 7.2: System Metrics Collector & REST/WS Metrics Router ([routers/metrics.py](../../src/notebookbridge/adapters/web/routers/metrics.py))**
  - **File:** [tests/features/43_system_metrics.feature](../../tests/features/43_system_metrics.feature) (`Feature: System Metrics Collection and Observability Router`)
    - `Scenario: Collect system performance metrics`
    - `Scenario: Requesting system metrics via REST API endpoint`
    - `Scenario: Streaming real-time system metrics over WebSocket`


---

### Capability 8: Infrastructure Resilience & Atomic State Hardening (v1.2.0 Completed)
*Depends on Capability 0 state store and Capability 2 OCR engine.*
- **Capability AC:** *Guarantees atomic file persistence and guards subprocesses against timeouts and hangs.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **8.1** | **Atomic File State Persistence ([atomic_json_state.py](../../src/notebookbridge/adapters/atomic_json_state.py))** | Performs atomic JSON file writes using temporary files and atomic replace actions. | [tests/features/41_atomic_state_store.feature](../../tests/features/41_atomic_state_store.feature) | 32 | 2 | **16.00** | Completed (`feat/layer8-1-atomic-json-state` @ `e2974d8`) |
| **8.2** | **Subprocess Execution Guard with Timeouts ([ocr_engine.py](../../src/notebookbridge/adapters/ocr_engine.py))** | Enforces timeout guards and terminates hung sub-processes safely. | [tests/features/42_subprocess_guard.feature](../../tests/features/42_subprocess_guard.feature) | 24 | 2 | **12.00** | Completed (`feat/layer8-2-subprocess-guard` @ `fa367d0`) |

#### Gherkin Traceability Matrix
- **Feature 8.1: Atomic File State Persistence ([atomic_json_state.py](../../src/notebookbridge/adapters/atomic_json_state.py))**
  - **File:** [tests/features/41_atomic_state_store.feature](../../tests/features/41_atomic_state_store.feature) (`Feature: Atomic File Persistence State Store`)
    - `Scenario: Writing state safely using atomic file replacement`
    - `Scenario: AtomicJsonStateRepository satisfies StateRepository protocol with default path`
    - `Scenario: Loading from a non-existent state file returns an empty IngestionState`
    - `Scenario: Loading from a corrupt JSON state file raises StateError`
    - `Scenario: Save failure during fsync cleans up temporary files without creating state file`
    - `Scenario: Save failure during atomic replace cleans up temporary files without creating state file`
- **Feature 8.2: Subprocess Execution Guard with Timeouts ([ocr_engine.py](../../src/notebookbridge/adapters/ocr_engine.py))**
  - **File:** [tests/features/42_subprocess_guard.feature](../../tests/features/42_subprocess_guard.feature) (`Feature: Subprocess Execution Guard`)
    - `Scenario: Successfully running a command within timeout limits`
    - `Scenario: Enforcing timeout limits on slow subprocess commands`
    - `Scenario: Translating non-zero exit code failures into SubprocessExecutionError`
    - `Scenario: Translating missing executable errors into SubprocessExecutionError`
    - `Scenario: OCR engine adapter timeout enforcement using SubprocessGuard`
    - `Scenario: Rejecting non-positive default_timeout values when constructing SubprocessGuard`
    - `Scenario: Executing a fast callable via run_func returns its result`
    - `Scenario: Enforcing timeout limits on a slow callable via run_func`
    - `Scenario: Translating failing callable OS errors into SubprocessExecutionError`


---

### Capability 9: Optimal NotebookLM Ingestion & Source Preparation (v1.3.0 Completed)
*Refocused on core mission: optimal source preparation for NotebookLM.*
- **Capability AC:** *Removes boilerplate web clutter, deduplicates content, and optimizes bundle capacity for NotebookLM.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **9.1** | **Automated Web Boilerplate & Noise Scrubber ([boilerplate_filter.py](../../src/notebookbridge/extractors/boilerplate_filter.py))** | Filters headers, navigation bars, cookie banners, and footers from web HTML content. | [tests/features/42_boilerplate_filter.feature](../../tests/features/42_boilerplate_filter.feature) | 36 | 2 | **18.00** | Completed (`feat/layer9-1-boilerplate-filter` @ `b14973f`) |
| **9.2** | **Cross-Run Source Content Deduplication Engine ([deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))** | Detects duplicate document content across execution runs via payload hashing. | [tests/features/43_deduplication_service.feature](../../tests/features/43_deduplication_service.feature) | 32 | 2 | **16.00** | Completed (`feat/layer9-2-deduplication-service` @ `9433cd7`) |
| **9.3** | **Smart Notebook Bundle & Capacity Optimizer ([bundle_optimizer.py](../../src/notebookbridge/services/bundle_optimizer.py))** | Packages documents into optimal source bundles respecting target NotebookLM word count limits. | [tests/features/44_bundle_optimizer.feature](../../tests/features/44_bundle_optimizer.feature) | 30 | 2 | **15.00** | Completed (`feat/layer9-3-bundle-optimizer` @ `fca590e`) |

#### Gherkin Traceability Matrix
- **Feature 9.1: Automated Web Boilerplate & Noise Scrubber ([boilerplate_filter.py](../../src/notebookbridge/extractors/boilerplate_filter.py))**
  - **File:** [tests/features/42_boilerplate_filter.feature](../../tests/features/42_boilerplate_filter.feature) (`Feature: Automated Web Boilerplate & Noise Scrubber`)
    - `Scenario: Stripping web page layout clutter and preserving core content`
- **Feature 9.2: Cross-Run Source Content Deduplication Engine ([deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))**
  - **File:** [tests/features/43_deduplication_service.feature](../../tests/features/43_deduplication_service.feature) (`Feature: Cross-Run Source Content Deduplication`)
    - `Scenario: Detecting duplicate documents across ingestion runs`
    - `Scenario: Detecting duplicate documents by URL`
    - `Scenario: Allowing unique document content`
- **Feature 9.3: Smart Notebook Bundle & Capacity Optimizer ([bundle_optimizer.py](../../src/notebookbridge/services/bundle_optimizer.py))**
  - **File:** [tests/features/44_bundle_optimizer.feature](../../tests/features/44_bundle_optimizer.feature) (`Feature: Smart Notebook Bundle & Capacity Optimizer`)
    - `Scenario: Packaging multiple small documents into optimal capacity bundles`
    - `Scenario: Splitting documents across multiple capacity bundles when limit is exceeded`
    - `Scenario: Handling empty document list`


---

### Capability 10: Local Vector DB & RAG Subsystem Removal (v1.4.0 Completed)
*Pruned local LLM/RAG/Vector DB components to focus purely on NotebookLM source ingestion.*
- **Capability AC:** *Purges unused local vector DB and RAG components to optimize core NotebookLM source pipeline.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **10.1** | **Complete Removal of Local Vector DB, Vector Search & RAG Pipeline** | Completely removes legacy vector/RAG code paths and dependencies. | `tests/features/ (Purged)` | 40 | 2 | **20.00** | Completed (`feat/remove-local-vector-rag` @ `58a75b8`) |

#### Gherkin Traceability Matrix
- **Feature 10.1: Complete Removal of Local Vector DB, Vector Search & RAG Pipeline**
  - **Removal Verification:** `Scenario: Purge legacy local vector store and RAG dependencies`


---

### Capability 11: NotebookBridge Multi-Target Engine, Non-Tech Desktop UX & Package Matrix (v2.0.0 Completed)
*Extends NotebookBridge with multi-backend targets, non-technical OS installers, unmocked zero-PII live acceptance tests, cloud storage scrapers, and package matrix distribution.*
- **Capability AC:** *Enables multi-target backend providers, installer packages (.msi, .dmg), unmocked live acceptance tests, and cloud scrapers.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **11.1** | **TargetProvider Interface & Auto-Create Notebook Engine** | Extends pipeline to upload sources to NotebookLM, AnythingLLM, and LocalRAG backends. | [tests/features/target_provider_domain.feature](../../tests/features/target_provider_domain.feature)<br>[tests/features/target_engine.feature](../../tests/features/target_engine.feature) | 36 | 2 | **18.00** | Completed (`feat/layer11-1-target-provider-autocreate` @ `8491d6b`) |
| **11.2** | **Unmocked Live Acceptance Test Suite & Zero-PII Config Helper** | Runs unmocked acceptance tests using isolated zero-PII local configs generated from environment variables. | [tests/features/live_acceptance.feature](../../tests/features/live_acceptance.feature)<br>[tests/features/zero_pii_config.feature](../../tests/features/zero_pii_config.feature) | 34 | 2 | **17.00** | Completed (`feat/layer11-2-zero-pii-live-acceptance-tests` @ `5aa2182`) |
| **11.3** | **Multi-Mode Consolidation (`consolidate_only`, `fill_capacity`) & Gmail Sent/Attachment Scraper** | Provides fill_capacity consolidation and scrapes Gmail sent items and email attachments. | [tests/features/layer11_3_consolidation_modes.feature](../../tests/features/layer11_3_consolidation_modes.feature)<br>[tests/features/layer11_3_gmail_attachments.feature](../../tests/features/layer11_3_gmail_attachments.feature) | 32 | 2 | **16.00** | Completed (`feat/layer11-3-consolidation-modes-gmail-attachments` @ `64df829`) |
| **11.4** | **Non-Technical Desktop UX: OS Installers (.msi, .dmg), Desktop Icons & Visual Bookmark Wizard** | Packaging native OS desktop installers and visual bookmark ingestion setup wizards. | [tests/features/layer11_4_desktop_installer.feature](../../tests/features/layer11_4_desktop_installer.feature)<br>[tests/features/layer11_4_bookmark_wizard.feature](../../tests/features/layer11_4_bookmark_wizard.feature) | 30 | 2 | **15.00** | Completed (`feat/layer11-4-non-tech-desktop-ux-wizard` @ `9b83a6e`) |
| **11.5** | **Cloud Storage Scrapers (Google Drive, OneDrive, Dropbox)** | Scrapes and ingests files directly from cloud storage directory paths. | [tests/features/layer11_5_gdrive_scraper.feature](../../tests/features/layer11_5_gdrive_scraper.feature)<br>[tests/features/layer11_5_onedrive_dropbox.feature](../../tests/features/layer11_5_onedrive_dropbox.feature) | 28 | 2 | **14.00** | Completed (`feat/layer11-5-cloud-storage-scrapers` @ `d682399`) |
| **11.6** | **1-Click PII-Scrubbed GitHub Bug Reporter** | Generates pre-filled, PII-sanitized GitHub bug reporting URLs and diagnostic attachments. | [tests/features/layer11_6_bug_reporter.feature](../../tests/features/layer11_6_bug_reporter.feature) | 26 | 2 | **13.00** | Completed (`feat/layer11-6-one-click-github-bug-reporter` @ `0e66906`) |
| **11.7** | **Package Distribution Matrix (Docker, RPM, DEB, NPM) & SPDX SBOM Generation** | Builds multi-platform packages (Docker, DEB, RPM, NPM) and generates SPDX SBOM metadata. | [tests/features/layer11_7_package_matrix_sbom.feature](../../tests/features/layer11_7_package_matrix_sbom.feature) | 24 | 2 | **12.00** | Completed (`feat/layer11-7-package-matrix-sbom` @ `639cfd9`) |
| **11.8** | **NotebookBridge Presets Library & Virality Share Engine** | Allows 1-click importing and sharing of pre-configured pipeline template presets. | [tests/features/layer11_8_presets_virality.feature](../../tests/features/layer11_8_presets_virality.feature) | 22 | 2 | **11.00** | Completed (`feat/layer11-8-presets-virality-share-engine` @ `80e95b4`) |

#### Gherkin Traceability Matrix
- **Feature 11.1: TargetProvider Interface & Auto-Create Notebook Engine**
  - **File:** [tests/features/target_provider_domain.feature](../../tests/features/target_provider_domain.feature) (`Feature: TargetProvider Domain Protocol`)
    - `Scenario: TargetProvider compliance verification`
  - **File:** [tests/features/target_engine.feature](../../tests/features/target_engine.feature) (`Feature: Target Engine and Registry`)
    - `Scenario: Register and resolve NotebookLM target provider`
    - `Scenario: Auto-create notebook and upload document`
    - `Scenario: Requesting unregistered target provider`
    - `Scenario: NotebookLM target provider method delegation`
- **Feature 11.2: Unmocked Live Acceptance Test Suite & Zero-PII Config Helper**
  - **File:** [tests/features/live_acceptance.feature](../../tests/features/live_acceptance.feature) (`Feature: Live Acceptance Test Suite`)
    - `Scenario: Execute zero-PII live acceptance workflow`
  - **File:** [tests/features/zero_pii_config.feature](../../tests/features/zero_pii_config.feature) (`Feature: Zero-PII Test Config Automator`)
    - `Scenario: Generate template test configuration`
- **Feature 11.3: Multi-Mode Consolidation (`consolidate_only`, `fill_capacity`) & Gmail Sent/Attachment Scraper**
  - **File:** [tests/features/layer11_3_consolidation_modes.feature](../../tests/features/layer11_3_consolidation_modes.feature) (`Feature: Multi-Mode Consolidation Engine`)
    - `Scenario: Consolidation mode CONSOLIDATE_ONLY ignores remote network documents and packages local cached documents`
    - `Scenario: Consolidation mode FILL_CAPACITY truncates raw documents to target capacity`
    - `Scenario: Consolidation mode FULL_SYNC processes all provided local and remote documents`
  - **File:** [tests/features/layer11_3_gmail_attachments.feature](../../tests/features/layer11_3_gmail_attachments.feature) (`Feature: Gmail Sent Mail and Email Attachment Scraper`)
    - `Scenario: Selecting IMAP folders and labels`
    - `Scenario: Extracting email body and multipart attachments (PDF, DOCX, XLSX, PPTX, images)`
- **Feature 11.4: Non-Technical Desktop UX: OS Installers (.msi, .dmg), Desktop Icons & Visual Bookmark Wizard**
  - **File:** [tests/features/layer11_4_desktop_installer.feature](../../tests/features/layer11_4_desktop_installer.feature) (`Feature: Layer 11.4 OS Desktop Installer & Shortcut Generator`)
    - `Scenario: Generate Linux desktop entry file`
    - `Scenario: Generate Windows WiX MSI installer configuration`
    - `Scenario: Generate macOS create-dmg installer specification`
  - **File:** [tests/features/layer11_4_bookmark_wizard.feature](../../tests/features/layer11_4_bookmark_wizard.feature) (`Feature: Layer 11.4 Visual Bookmark Importer & Setup Wizard`)
    - `Scenario: Parse Netscape HTML browser bookmarks`
    - `Scenario: Parse Chrome JSON browser bookmarks`
    - `Scenario: Visual Setup Wizard non-technical guidance and bookmark ingestion workflow`
- **Feature 11.5: Cloud Storage Scrapers (Google Drive, OneDrive, Dropbox)**
  - **File:** [tests/features/layer11_5_gdrive_scraper.feature](../../tests/features/layer11_5_gdrive_scraper.feature) (`Feature: Google Drive Cloud Storage Scraper`)
    - `Scenario: Parsing a single Google Drive file URL`
    - `Scenario: Parsing a Google Drive shared folder URL`
    - `Scenario: Extracting content for Google Docs, Sheets, and Slides`
    - `Scenario: Handling invalid or inaccessible Google Drive URL`
  - **File:** [tests/features/layer11_5_onedrive_dropbox.feature](../../tests/features/layer11_5_onedrive_dropbox.feature) (`Feature: OneDrive and Dropbox Scrapers with CloudStorageFactory`)
    - `Scenario: Parsing OneDrive shared URL`
    - `Scenario: Parsing Dropbox shared folder URL`
    - `Scenario: Factory routes unknown or invalid URL to ValidationError`
- **Feature 11.6: 1-Click PII-Scrubbed GitHub Bug Reporter**
  - **File:** [tests/features/layer11_6_bug_reporter.feature](../../tests/features/layer11_6_bug_reporter.feature) (`Feature: 1-Click PII-Scrubbed GitHub Bug Reporter`)
    - `Scenario: Collect non-PII system context`
    - `Scenario: Generate bug report markdown scrubbing sensitive PII`
    - `Scenario: Build GitHub issue creation URL with URL-encoded parameters`
    - `Scenario: Export bug report file to disk`
    - `Scenario: Use create_bug_report helper function`
- **Feature 11.7: Package Distribution Matrix (Docker, RPM, DEB, NPM) & SPDX SBOM Generation**
  - **File:** [tests/features/layer11_7_package_matrix_sbom.feature](../../tests/features/layer11_7_package_matrix_sbom.feature) (`Feature: Layer 11.7 Package Distribution Matrix and SPDX SBOM Generator`)
    - `Scenario: Generate valid SPDX 2.3 JSON SBOM structure`
    - `Scenario: Export SPDX SBOM to a JSON file`
    - `Scenario: Inspect package distribution matrix`
    - `Scenario: Generate and validate distribution spec templates`
- **Feature 11.8: NotebookBridge Presets Library & Virality Share Engine**
  - **File:** [tests/features/layer11_8_presets_virality.feature](../../tests/features/layer11_8_presets_virality.feature) (`Feature: NotebookBridge Presets Library & Virality Share Engine`)
    - `Scenario: Retrieve built-in presets from library`
    - `Scenario: Register a new custom preset in library`
    - `Scenario: Export and import preset configuration via JSON`
    - `Scenario: Generate and decode share links for virality engine`
    - `Scenario: Generate custom URI scheme share link and decode`
    - `Scenario: Generate social share snippets for a preset`


---

### Capability 12: Recursive Scraping, Topic Clustering, Sync Webhooks, RBAC Vault & Pruning (v2.1.0 Completed)
*Extends NotebookBridge with document URL recursive link crawling, semantic topic clustering, multi-target webhooks, client-side encrypted vault sharing, and source pruning with compaction.*
- **Capability AC:** *Provides recursive link crawling, semantic clustering, webhook relays, encrypted team vaults, pruning, and resumable session checkpoints.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **12.1** | **Recursive Document URL Link Scraper & Loop Protection Engine ([recursive_url_crawler.py](../../src/notebookbridge/extractors/recursive_url_crawler.py))** | Recursively discovers embedded document hyperlinks while detecting infinite URL loops. | [tests/features/recursive_url_crawler.feature](../../tests/features/recursive_url_crawler.feature) | 38 | 2 | **19.00** | Completed (`feat/layer12-1-recursive-crawler` @ `7cae5ae`) |
| **12.2** | **Semantic Topic Clustering & Auto-Categorization Pipeline ([semantic_clustering.py](../../src/notebookbridge/services/semantic_clustering.py))** | Categorizes extracted documents semantically into thematic sub-bundles. | [tests/features/semantic_clustering.feature](../../tests/features/semantic_clustering.feature) | 36 | 2 | **18.00** | Completed (`feat/layer12-2-semantic-clustering` @ `b4c4e2c`) |
| **12.3** | **Bidirectional Multi-Target Sync & Webhook Relay Hub ([webhook_relay.py](../../src/notebookbridge/adapters/webhook_relay.py))** | Relays consolidation events and payload hashes to external webhook targets (Obsidian, Notion, GitHub). | [tests/features/webhook_relay.feature](../../tests/features/webhook_relay.feature) | 32 | 2 | **16.00** | Completed (`feat/layer12-3-webhook-relay` @ `a6e9ea3`) |
| **12.4** | **Encrypted Team Bundle Exporter & RBAC Workspace Vault ([encrypted_vault.py](../../src/notebookbridge/presets/encrypted_vault.py))** | Encrypts preset bundles and workspace configurations client-side with RBAC support. | [tests/features/encrypted_vault.feature](../../tests/features/encrypted_vault.feature) | 28 | 2 | **14.00** | Completed (`feat/layer12-4-encrypted-vault` @ `5208837`) |
| **12.5** | **Source Pruning & Automatic Bundle Compaction Engine ([pruning_service.py](../../src/notebookbridge/services/pruning_service.py))** | Filters low-quality documents by metadata/rules and re-compacts remaining source bundles. | [tests/features/pruning_service.feature](../../tests/features/pruning_service.feature) | 30 | 2 | **15.00** | Completed (`feat/layer12-5-source-pruning` @ `8ddb578`) |
| **12.6** | **Resumable Session Checkpoint & Interrupted Run Recovery Engine ([session_recovery.py](../../src/notebookbridge/services/session_recovery.py))** | Saves atomic processing checkpoints allowing interrupted runs to resume seamlessly. | [tests/features/session_recovery.feature](../../tests/features/session_recovery.feature) | 36 | 2 | **18.00** | Completed (`feat/layer12-6-session-recovery` @ `a379fef`) |

#### Gherkin Traceability Matrix
- **Feature 12.1: Recursive Document URL Link Scraper & Loop Protection Engine ([recursive_url_crawler.py](../../src/notebookbridge/extractors/recursive_url_crawler.py))**
  - **File:** [tests/features/recursive_url_crawler.feature](../../tests/features/recursive_url_crawler.feature) (`Feature: 12.1 Recursive Document URL Link Scraper`)
    - `Scenario: Recursive crawling within max depth and max pages limits`
    - `Scenario: Preventing infinite loop cycles when pages link back to each other`
    - `Scenario: Enforcing max pages per domain limit`
    - `Scenario: URL normalization and canonicalization during link extraction`
    - `Scenario: Invalid crawler configuration parameters raise validation error`
- **Feature 12.2: Semantic Topic Clustering & Auto-Categorization Pipeline ([semantic_clustering.py](../../src/notebookbridge/services/semantic_clustering.py))**
  - **File:** [tests/features/semantic_clustering.feature](../../tests/features/semantic_clustering.feature) (`Feature: Semantic Topic Clustering Pipeline`)
    - `Scenario: Grouping semantically related documents into a topic cluster`
    - `Scenario: Separating semantically distinct documents into separate clusters`
    - `Scenario: Customizing similarity threshold for tight clustering`
    - `Scenario: Handling empty document input`
    - `Scenario: Computing similarity score between two documents`
- **Feature 12.3: Bidirectional Multi-Target Sync & Webhook Relay Hub ([webhook_relay.py](../../src/notebookbridge/adapters/webhook_relay.py))**
  - **File:** [tests/features/webhook_relay.feature](../../tests/features/webhook_relay.feature) (`Feature: Multi-Target Webhook Relay Hub`)
    - `Scenario: Create and sign a structured JSON webhook event`
    - `Scenario: Register and list multiple webhook endpoints`
    - `Scenario: Synchronous dispatch of events to endpoints with HMAC signing`
    - `Scenario: Retry policy execution on server error`
    - `Scenario: Non-blocking background event dispatch`
    - `Scenario: HMAC signature verification`
    - `Scenario: Dispatching to a disabled webhook endpoint returns immediate failure`
    - `Scenario: Non-retryable 404 response halts retry attempts immediately`
    - `Scenario: Asynchronous webhook dispatch delivers events cleanly via dispatch_event_async`
    - `Scenario: Signature verification returns False when signature key is missing`
    - `Scenario: WebhookRelayHub context manager handles secret overrides, removals, and transport errors`
    - `Scenario: Non-blocking webhook dispatch invokes completion callback on success`
    - `Scenario: Non-blocking webhook dispatch handles callback exceptions gracefully`
- **Feature 12.4: Encrypted Team Bundle Exporter & RBAC Workspace Vault ([encrypted_vault.py](../../src/notebookbridge/presets/encrypted_vault.py))**
  - **File:** [tests/features/encrypted_vault.feature](../../tests/features/encrypted_vault.feature) (`Feature: Encrypted Team Bundle Exporter & RBAC Vault`)
    - `Scenario: Encrypt and decrypt a preset configuration with Fernet key derivation`
    - `Scenario: Fail decryption when providing an incorrect passphrase`
    - `Scenario: Validate RBAC permissions for allowed role and read-only mode`
    - `Scenario: Export and import encrypted team bundle via vault JSON file`
- **Feature 12.5: Source Pruning & Automatic Bundle Compaction Engine ([pruning_service.py](../../src/notebookbridge/services/pruning_service.py))**
  - **File:** [tests/features/pruning_service.feature](../../tests/features/pruning_service.feature) (`Feature: 12.5 Source Pruning and Automatic Bundle Compaction Engine`)
    - `Scenario: Metadata filtering by domain blacklist`
    - `Scenario: Metadata filtering by date bounds and word count limit`
    - `Scenario: Pattern scrubbing of regex noise from documents`
    - `Scenario: Semantic relevance threshold filtering against a target query`
    - `Scenario: Full pruning pipeline and post-pruning bundle compaction`
    - `Scenario: Boilerplate ratio filtering and input validation bounds`
    - `Scenario: Validation error handling for invalid pruning engine parameters`
- **Feature 12.6: Resumable Session Checkpoint & Interrupted Run Recovery Engine ([session_recovery.py](../../src/notebookbridge/services/session_recovery.py))**
  - **File:** [tests/features/session_recovery.feature](../../tests/features/session_recovery.feature) (`Feature: Resumable Session Checkpoint & Run Recovery`)
    - `Scenario: Create fresh checkpoint and append progress`
    - `Scenario: Invalidate checkpoint on configuration change`
    - `Scenario: Purge expired checkpoint after TTL`


---

### Capability 13: Web Resource Discovery & Logical Redundancy Pruning (v2.2.0 Completed)
*Extends NotebookBridge with web search resource candidate discovery, interactive URL checklist UI, near-duplicate document pruning, and paragraph-level redundancy removal.*
- **Capability AC:** *Discovers candidate web sources via web search APIs, presents interactive URL checklist UI, and eliminates paragraph-level redundant content across sources.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **13.1** | **Web Resource Discovery & Interactive Hyperlink Checklist Engine ([web_discovery.py](../../src/notebookbridge/services/web_discovery.py))** | Queries web search APIs for candidate source URLs and presents interactive checklists. | [tests/features/layer13_web_discovery_pruning.feature](../../tests/features/layer13_web_discovery_pruning.feature) | 38 | 2 | **19.00** | Completed (`feat/layer13-1-web-discovery-redundancy-pruning` @ `4f73abf`) |
| **13.2** | **Logical Redundancy & Paragraph-Level Deduplication Engine ([redundancy_pruning.py](../../src/notebookbridge/services/redundancy_pruning.py))** | Detects and purges duplicated paragraphs across multiple ingested source documents. | [tests/features/layer13_web_discovery_pruning.feature](../../tests/features/layer13_web_discovery_pruning.feature) | 36 | 2 | **18.00** | Completed (`feat/layer13-1-web-discovery-redundancy-pruning` @ `4f73abf`) |

#### Gherkin Traceability Matrix
- **Feature 13.1: Web Resource Discovery & Interactive Hyperlink Checklist Engine ([web_discovery.py](../../src/notebookbridge/services/web_discovery.py))**
  - **File:** [tests/features/layer13_web_discovery_pruning.feature](../../tests/features/layer13_web_discovery_pruning.feature) (`Feature: Layer 13 Web Resource Discovery & Logical Redundancy Pruning`)
    - `Scenario: Discover candidate web resources and filter by similarity threshold`
    - `Scenario: Prune near-duplicate documents`
    - `Scenario: Deduplicate repeated paragraphs across documents`
- **Feature 13.2: Logical Redundancy & Paragraph-Level Deduplication Engine ([redundancy_pruning.py](../../src/notebookbridge/services/redundancy_pruning.py))**
  - **File:** [tests/features/layer13_web_discovery_pruning.feature](../../tests/features/layer13_web_discovery_pruning.feature) (`Feature: Layer 13 Web Resource Discovery & Logical Redundancy Pruning`)
    - `Scenario: Discover candidate web resources and filter by similarity threshold`
    - `Scenario: Prune near-duplicate documents`
    - `Scenario: Deduplicate repeated paragraphs across documents`


---

### Capability 14: Audio Overview & Multimodal Studio Generation (v2.3.0 Completed)
*Depends on Capability 1, 9, and 11 source packaging and NotebookLM gateway engine.*
- **Capability AC:** *Users and background processes can programmatically trigger, customize, generate, download, and archive NotebookLM Audio Overviews and podcast studio transcripts with zero-PII source citation lineage and local audio asset backups.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **14.1** | **Audio Overview Generation & Custom Host Profile Adapter ([audio_studio.py](../../src/notebookbridge/domain/audio_studio.py))** | Triggers NotebookLM Audio Overview generation with customizable host focus prompts and audio length parameters. | [tests/features/layer14_1_audio_studio.feature](../../tests/features/layer14_1_audio_studio.feature) | 36 | 2 | **18.00** | Completed (`feat/layer14-1-audio-overview-generation` @ `ae1d4d9`) |
| **14.2** | **Multimodal Studio Audio & Transcript Downloader ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py))** | Downloads generated audio assets (MP3/WAV) and synchronized transcripts to local archives. | [tests/features/layer14_2_audio_downloader.feature](../../tests/features/layer14_2_audio_downloader.feature) | 32 | 2 | **16.00** | Completed (`feat/layer14-2-multimodal-studio-downloader` @ `fea4590`) |
| **14.3** | **Source Lineage & Citation Verification Graph ([citation_lineage.py](../../src/notebookbridge/domain/citation_lineage.py))** | Maps audio/transcript claims back to original ingested source document segments for citation verification. | [tests/features/layer14_3_citation_lineage.feature](../../tests/features/layer14_3_citation_lineage.feature) | 28 | 2 | **14.00** | Completed (`feat/layer14-3-citation-lineage` @ `2cf9564`) |

#### Gherkin Traceability Matrix
- **Feature 14.1: Audio Overview Generation & Custom Host Profile Adapter ([audio_studio.py](../../src/notebookbridge/domain/audio_studio.py))**
  - **File:** [tests/features/layer14_1_audio_studio.feature](../../tests/features/layer14_1_audio_studio.feature) (`Feature: Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter`)
    - `Scenario: Trigger Audio Overview generation with custom host profile parameters`
    - `Scenario: PlaywrightGateway exposes trigger_audio_overview method`
- **Feature 14.2: Multimodal Studio Audio & Transcript Downloader ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py))**
  - **File:** [tests/features/layer14_2_audio_downloader.feature](../../tests/features/layer14_2_audio_downloader.feature) (`Feature: Feature 14.2 Multimodal Studio Audio & Transcript Downloader`)
    - `Scenario: Download generated studio audio and synchronized transcript files`
- **Feature 14.3: Source Lineage & Citation Verification Graph ([citation_lineage.py](../../src/notebookbridge/domain/citation_lineage.py))**
  - **File:** [tests/features/layer14_3_citation_lineage.feature](../../tests/features/layer14_3_citation_lineage.feature) (`Feature: Feature 14.3 Source Lineage & Citation Verification Graph`)
    - `Scenario: Verify audio transcript citations against source document lineage graph`


---

### Capability 15: Enhanced Multi-Platform Media Scraping, Configurable Storage & Enriched Metadata Engine (v2.4.0 Completed)
*Depends on Capability 2, 6, and 14 media and desktop GUI adapters.*
- **Capability AC:** *Users can configure custom state and download directories via GUI/Wizard, scrape Apple Podcasts, YouTube, and Vimeo media (videos, shows, playlists, channels) with transcript-first priority and automatic speech-to-text fallback, and retain complete resource metadata (timestamps, dates, URLs/paths) formatted cleanly in all ingested sources.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **15.1** | **GUI Configurable State & Download Directories ([wizard.py](../../src/notebookbridge/gui/wizard.py))** | Desktop GUI and setup wizard allow non-technical users to select and validate separate target directories for state data persistence (`state.json`, session checkpoints) and downloaded media files (`downloads/`). | [tests/features/35_gui_storage_config.feature](../../tests/features/35_gui_storage_config.feature) | 21 | 2 | **10.50** | Completed (`feat/layer15-1-gui-storage-config` @ `7ee4c7e`) |
| **15.2** | **Apple Podcasts, YouTube & Vimeo Multi-Platform Scraper ([media.py](../../src/notebookbridge/extractors/media.py))** | Scrapes Apple Podcasts (episodes/shows), YouTube videos, and Vimeo videos/showcases, extracting existing native transcripts (captions, VTT, RSS transcript tags) directly. | [tests/features/36_multi_platform_media_scraper.feature](../../tests/features/36_multi_platform_media_scraper.feature) | 28 | 3 | **9.33** | Completed (`feat/layer15-2-multi-platform-media-scraper` @ `0739a99`) |
| **15.3** | **Playlist & Series Bulk Ingestion Expansion ([media.py](../../src/notebookbridge/extractors/media.py))** | Automatically resolves and expands YouTube playlists/channels, Apple Podcast show feeds, and Vimeo showcases into queued episode batches for bulk ingestion. | [tests/features/45_playlist_series_expansion.feature](../../tests/features/45_playlist_series_expansion.feature) | 24 | 3 | **8.00** | Completed (`feat/layer15-3-playlist-series-expansion` @ `4cffc80`) |
| **15.4** | **Audio Download & Local STT Fallback Engine ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py))** | When a podcast or video lacks a pre-existing native transcript, automatically downloads the audio file to `downloads_dir`, transcribes speech to text via local STT engine, and ingests the transcript. | [tests/features/46_audio_stt_fallback.feature](../../tests/features/46_audio_stt_fallback.feature) | 26 | 3 | **8.67** | Completed (`feat/layer15-4-audio-stt-fallback` @ `955ef32`) |
| **15.5** | **Enriched Resource Metadata Retention & Header Injection ([models.py](../../src/notebookbridge/domain/models.py))** | Captures scrape timestamp, creation/modification dates, source URL/file path, author/channel, duration, and format in `ContextMetadata`, injecting a standardized YAML metadata header into ingested Markdown documents. | [tests/features/47_resource_metadata_retention.feature](../../tests/features/47_resource_metadata_retention.feature) | 24 | 2 | **12.00** | Completed (`feat/layer15-5-resource-metadata` @ `503f2b5`) |

#### Gherkin Traceability Matrix
- **Feature 15.1: GUI Configurable State & Download Directories ([wizard.py](../../src/notebookbridge/gui/wizard.py))**
  - **File:** [tests/features/35_gui_storage_config.feature](../../tests/features/35_gui_storage_config.feature) (`Feature: Desktop GUI Configurable Storage Workspace`)
    - `Scenario: Selecting custom state data and media download directories in Setup Wizard`
    - `Scenario: Validating directory write permissions during desktop GUI setup`
    - `Scenario: Persisting configured state and download paths across application restarts`
- **Feature 15.2: Apple Podcasts, YouTube & Vimeo Multi-Platform Scraper ([media.py](../../src/notebookbridge/extractors/media.py))**
  - **File:** [tests/features/36_multi_platform_media_scraper.feature](../../tests/features/36_multi_platform_media_scraper.feature) (`Feature: Multi-Platform Media Extractor (Apple Podcasts, YouTube, Vimeo)`)
    - `Scenario: Extracting episode metadata and transcript from Apple Podcast URL or RSS feed`
    - `Scenario: Extracting WebVTT caption track from Vimeo video URL`
    - `Scenario: Extracting WebVTT caption track from Vimeo showcase playlist`
    - `Scenario: Extracting native captions from YouTube video URL`
- **Feature 15.3: Playlist & Series Bulk Ingestion Expansion ([media.py](../../src/notebookbridge/extractors/media.py))**
  - **File:** [tests/features/45_playlist_series_expansion.feature](../../tests/features/45_playlist_series_expansion.feature) (`Feature: Playlist and Series Bulk Ingestion Expansion`)
    - `Scenario: Expanding YouTube playlist URL into queued video batch`
    - `Scenario: Expanding Apple Podcast show feed into episode batch queue`
    - `Scenario: Expanding Vimeo showcase URL into video list queue`
    - `Scenario: Enforcing maximum episode cap during series expansion`
- **Feature 15.4: Audio Download & Local STT Fallback Engine ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py))**
  - **File:** [tests/features/46_audio_stt_fallback.feature](../../tests/features/46_audio_stt_fallback.feature) (`Feature: Audio Downloading and Local Speech-to-Text Fallback Engine`)
    - `Scenario: Triggering audio download and speech-to-text transcription when native transcript is missing`
    - `Scenario: Reusing cached transcript when audio file was previously transcribed`
    - `Scenario: Reporting error when audio download fails or media is unaccessible`
- **Feature 15.5: Enriched Resource Metadata Retention & Header Injection ([models.py](../../src/notebookbridge/domain/models.py))**
  - **File:** [tests/features/47_resource_metadata_retention.feature](../../tests/features/47_resource_metadata_retention.feature) (`Feature: Enriched Resource Metadata Retention & Header Injection`)
    - `Scenario: Preserving scrape timestamp, dates, and origin URL/path in ContextMetadata`
    - `Scenario: Formatting ContextMetadata as YAML header in consolidated Markdown documents`
    - `Scenario: Extracting resource creation and modification dates from web and local files`
    - `Scenario: Retaining extended duration and format fields on ContextMetadata domain model`
    - `Scenario: Extracting file metadata populates filename, size, local flag, and POSIX location`
    - `Scenario: Formatting consolidation Markdown ends with heading and body after YAML frontmatter`


---

### Capability 16: Notebook Consolidation, Resource Compaction & Semantic Discovery Engine (v2.5.0 Completed)
*Depends on Capability 9, 11, and 13 source optimization, TargetProvider, and web discovery engines.*
- **Capability AC:** *Users can consolidate multiple NotebookLM notebooks into target notebooks with inline compaction, generate contextual resource recommendations using notebook topic vectors and user descriptions, and execute single-notebook resource compaction with local backups and dry-run previews.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **16.1** | **Multi-Notebook Consolidation & Compaction Engine** | Merges 2 or more source notebooks into an existing or new target notebook with inline paragraph deduplication and capacity compaction. | [tests/features/48_notebook_consolidation.feature](../../tests/features/48_notebook_consolidation.feature) | 34 | 2 | **17.00** | Completed (`feat/layer16-1-multi-notebook-consolidation` @ `eeb6a7a`) |
| **16.2** | **Description & Context-Based Resource Recommender** | Discovers candidate web resources matching combined notebook topic vectors and user descriptions with relevance ranking and policy filtering. | [tests/features/49_resource_recommender.feature](../../tests/features/49_resource_recommender.feature) | 32 | 2 | **16.00** | Completed (`feat/layer16-2-resource-recommender` @ `e61f52c`) |
| **16.3** | **Single-Notebook Resource Compaction Engine** | Compacts all sources of an existing notebook to strip boilerplate noise and paragraph redundancy with local archive backups and dry-run previews. | [tests/features/50_notebook_compaction.feature](../../tests/features/50_notebook_compaction.feature) | 36 | 2 | **18.00** | Completed (`feat/layer16-3-single-notebook-compaction` @ `8b4aa72`) |

#### Gherkin Traceability Matrix
- **Feature 16.1: Multi-Notebook Consolidation & Compaction Engine**
  - **File:** [tests/features/48_notebook_consolidation.feature](../../tests/features/48_notebook_consolidation.feature) (`Feature: 16.1 Multi-Notebook Consolidation & Compaction`)
    - `Scenario: Merging multiple source notebooks into a new target notebook with compaction`
    - `Scenario: Merging multiple source notebooks into an existing target notebook`
    - `Scenario: Dry-run preview of multi-notebook merge and compaction stats`
    - `Scenario: Handling empty source notebooks during multi-notebook consolidation`
- **Feature 16.2: Description & Context-Based Resource Recommender**
  - **File:** [tests/features/49_resource_recommender.feature](../../tests/features/49_resource_recommender.feature) (`Feature: 16.2 Description & Context-Based Resource Recommender`)
    - `Scenario: Suggesting candidate web resources based on notebook topic vector and user description`
    - `Scenario: Filtering candidate recommendations against domain blacklist and ethical crawling policy`
    - `Scenario: Customizing max results and similarity threshold parameters for recommendation engine`
    - `Scenario: Handling notebook with no existing sources when generating resource suggestions`
- **Feature 16.3: Single-Notebook Resource Compaction Engine**
  - **File:** [tests/features/50_notebook_compaction.feature](../../tests/features/50_notebook_compaction.feature) (`Feature: 16.3 Single-Notebook Resource Compaction Engine`)
    - `Scenario: Compacting single notebook resources to eliminate paragraph redundancy and optimize capacity`
    - `Scenario: Creating local timestamped archive backup prior to notebook compaction`
    - `Scenario: Dry-run compaction preview of single notebook resources`
    - `Scenario: Compacting a notebook whose resources are already fully optimal`


---

### Capability 17: Hybrid Dual-Mode Smoke Suite & Real-World Resilience Engine (v2.6.0 Completed)
*Depends on Capability 7 CLI, Capability 11 TargetProvider, and Capability 15 metadata engine.*
- **Capability AC:** *Guarantees real-world reliability for non-technical users by running high-coverage offline CLI process smoke tests against nominal, edge, and exceptional input matrices, combined with an opt-in live Google NotebookLM canary probe.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **17.1** | **Hybrid Dual-Mode E2E Smoke Test Suite & Input Assertion Matrix** | Executes unmocked offline CLI process smoke tests (`pytest -m smoke`) covering nominal, edge, and exceptional input categories, paired with an opt-in live Google NotebookLM canary probe (`pytest -m live_smoke`). | [tests/features/51_hybrid_smoke_suite.feature](../../tests/features/51_hybrid_smoke_suite.feature) | 36 | 2 | **18.00** | Completed (`feat/hybrid-smoke-suite` @ `754e796`) |

#### Gherkin Traceability Matrix
- **Feature 17.1: Hybrid Dual-Mode E2E Smoke Test Suite & Input Assertion Matrix**
  - **File:** [tests/features/51_hybrid_smoke_suite.feature](../../tests/features/51_hybrid_smoke_suite.feature) (`Feature: 17.1 Hybrid Dual-Mode E2E Smoke Test Suite`)
    - `Scenario: Execute offline CLI smoke suite across nominal, edge, and exceptional input matrix`
    - `Scenario: Execute live Google NotebookLM canary probe with small data payload`
    - `Scenario: Capture scrubbed diagnostic bundle on live probe failure`


---

### Capability 18: Desktop GUI Non-Technical Wizard & System Tray Live Monitor (v2.7.0 Completed)
*Depends on Capability 2, 3, and 15 desktop GUI and background scheduler adapters.*
- **Capability AC:** *Provides a visual setup wizard for non-technical users with real-time progress bars, 1-click zero-PII config generator UI, and live system tray status icons.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **18.1** | **Visual Setup Wizard & 1-Click Zero-PII Config Generator** | Provides non-technical users with a visual step-by-step setup wizard, real-time stage progress bars, and 1-click zero-PII configuration generation. | [tests/features/52_gui_live_monitor.feature](../../tests/features/52_gui_live_monitor.feature) | 34 | 2 | **17.00** | Completed (`feat/visual-setup-wizard-zero-pii` @ `1cc715b`) |
| **18.2** | **System Tray Applet & Live Ingestion Status Monitor** | Displays live ingestion status icons, tooltips, sync counters, and desktop notification popups in the system tray during background operations. | [tests/features/52_gui_live_monitor.feature](../../tests/features/52_gui_live_monitor.feature) | 32 | 2 | **16.00** | Completed (`feat/system-tray-live-monitor` @ `b11fc37`) |

#### Gherkin Traceability Matrix
- **Feature 18.1: Visual Setup Wizard & 1-Click Zero-PII Config Generator**
  - **File:** [tests/features/52_gui_live_monitor.feature](../../tests/features/52_gui_live_monitor.feature) (`Feature: 18.1 Visual Setup Wizard & 1-Click Zero-PII Config Generator`)
    - `Scenario: Non-technical visual setup wizard configures test environments`
- **Feature 18.2: System Tray Applet & Live Ingestion Status Monitor**
  - **File:** [tests/features/52_gui_live_monitor.feature](../../tests/features/52_gui_live_monitor.feature) (`Feature: 18.2 System Tray Applet & Live Ingestion Status Monitor`)
    - `Scenario: System tray applet displays live ingestion status`


---

### Capability 19: Production Operational Risk Mitigation Suite (v2.8.0 Completed)
*Provides comprehensive production operational risk mitigations across batch scaling, multi-backend API contract drift, browser session expiry, and live multi-file target uploads via synthetic offline batch tests, multi-target mock contract suites, fast preflight session health checking with system tray warnings, and opt-in multi-source live canary probes.*
- **Capability AC:** *Mitigates real-world production operational risks across scale ingestion, multi-backend API contract drift, browser session expiry, and live multi-file target uploads via high-capacity offline synthetic batch tests, multi-target mock contract suites, fast preflight session health checking with desktop system tray warnings, and opt-in multi-source live canary probes.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **19.1** | **Synthetic Multi-Format Offline Batch Scale Test Suite ([test_batch_scale.py](../../tests/e2e/test_batch_scale.py))** | Generates 50+ synthetic multi-format documents to validate pipeline throughput, memory management, SHA-256 deduplication, and non-crashing error quarantining within a strict <5 second performance budget. | [tests/features/53_synthetic_batch_scale.feature](../../tests/features/53_synthetic_batch_scale.feature) | 36 | 2 | **18.00** | Completed (`feat/synthetic-batch-scale` @ `e2474db`) |
| **19.2** | **Multi-Backend Gateway Offline Contract Test Suite ([test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py))** | Verifies REST/WebSocket API schema contracts and local filesystem vault structures for AnythingLLM, Local RAG, and Obsidian exporters against offline FastAPI mock endpoints. | [tests/features/54_multi_backend_contracts.feature](../../tests/features/54_multi_backend_contracts.feature) | 34 | 2 | **17.00** | Completed (`feat/multi-backend-contracts` @ `7d66591`) |
| **19.3** | **Fast Preflight Session Health Checker & System Tray Warning ([validation.py](../../src/notebookbridge/services/validation.py))** | Performs a fast HTTP preflight request (<500ms) against Google NotebookLM using persistent Chromium profile cookies to detect 302 login redirects before batch jobs start, notifying desktop users via OS system tray popups if session re-authentication is needed. | [tests/features/55_preflight_session_health.feature](../../tests/features/55_preflight_session_health.feature) | 36 | 2 | **18.00** | Completed (`feat/preflight-session-health` @ `7c86e4b`) |
| **19.4** | **Opt-In Multi-Source Live Canary Probe Scenario ([test_notebooklm_live_probe.py](../../tests/e2e/smoke/test_notebooklm_live_probe.py))** | Uploads a 3-file multi-format payload (PDF, HTML, TXT) to Google NotebookLM under `NOTEBOOKLM_LIVE_MULTI_SOURCE=true` to verify live multi-source upload and context metadata tag preservation before executing immediate teardown. | [tests/features/51_hybrid_smoke_suite.feature](../../tests/features/51_hybrid_smoke_suite.feature) | 32 | 2 | **16.00** | Completed (`feat/multi-source-live-canary` @ `cf5cde6`) |

#### Gherkin Traceability Matrix
- **Feature 19.1: Synthetic Multi-Format Offline Batch Scale Test Suite ([test_batch_scale.py](../../tests/e2e/test_batch_scale.py))**
  - **File:** [tests/features/53_synthetic_batch_scale.feature](../../tests/features/53_synthetic_batch_scale.feature) (`Feature: 19.1 Synthetic Multi-Format Offline Batch Scale Test Suite`)
    - `Scenario: Processing high-capacity multi-format synthetic document batch`
    - `Scenario: Enforcing batch performance budget under 5 seconds`
- **Feature 19.2: Multi-Backend Gateway Offline Contract Test Suite ([test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py))**
  - **File:** [tests/features/54_multi_backend_contracts.feature](../../tests/features/54_multi_backend_contracts.feature) (`Feature: 19.2 Multi-Backend Gateway Offline Contract Test Suite`)
    - `Scenario: Validating AnythingLLM REST API contract and workspace ingestion`
    - `Scenario: Validating Local RAG vector DB ingestion contract`
    - `Scenario: Validating Obsidian knowledge vault formatting and front-matter integrity`
- **Feature 19.3: Fast Preflight Session Health Checker & System Tray Warning ([validation.py](../../src/notebookbridge/services/validation.py))**
  - **File:** [tests/features/55_preflight_session_health.feature](../../tests/features/55_preflight_session_health.feature) (`Feature: 19.3 Fast Preflight Session Health Checker & System Tray Warning`)
    - `Scenario: Fast HTTP preflight check confirms active Google NotebookLM session`
    - `Scenario: Expired session triggers system tray alert popup`
- **Feature 19.4: Opt-In Multi-Source Live Canary Probe Scenario ([test_notebooklm_live_probe.py](../../tests/e2e/smoke/test_notebooklm_live_probe.py))**
  - **File:** [tests/features/51_hybrid_smoke_suite.feature](../../tests/features/51_hybrid_smoke_suite.feature) (`Feature: 17.1 Hybrid Dual-Mode E2E Smoke Test Suite`)
    - `Scenario: Execute live multi-source Google NotebookLM canary probe with metadata tag assertions`


---

### Capability 20: Advanced Reliability, Content Loss Safety & Interface Anti-Fragility (v2.9.0 Completed)
*Provides pruning content loss guardrails, live media acceptance tests with interactive and rule-based playlist/podcast item selection, local NotebookLM source extraction with compaction, non-NotebookLM contract test expansion, and external interface change insulation.*
- **Capability AC:** *System enforces content loss guardrails during pruning, provides interactive and rule-based playlist/podcast item selection for live media acceptance testing, extracts and compacts NotebookLM sources to local disk Markdown archives, expands non-NotebookLM contract test suites, and insulates against external interface/selector drifts.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **20.1** | **Pruning Content Loss Guardrail & Key Fact Preservation Engine ([pruning_service.py](../../src/notebookbridge/services/pruning_service.py))** | Computes named entity, topic, and unique fact retention scores prior to document pruning, quarantining documents or halting deletion if un-duplicated critical content would be lost without explicit user override. | [tests/features/56_pruning_content_loss_guardrail.feature](../../tests/features/56_pruning_content_loss_guardrail.feature) | 36 | 2 | **18.00** | Completed (`feat/pruning-content-loss-guardrail` @ `101dc7b`) |
| **20.2** | **Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection ([test_45_playlist_series_expansion.py](../../tests/step_defs/test_45_playlist_series_expansion.py))** | Updates live acceptance tests to process YouTube playlists and Podcast RSS feeds while enabling users to select specific items via interactive CLI/GUI prompts or pattern-based configuration rules (`max_items`, `date_after`, `include_episodes`). | [tests/features/57_playlist_podcast_item_selection.feature](../../tests/features/57_playlist_podcast_item_selection.feature) | 34 | 2 | **17.00** | Completed (`feat/playlist-podcast-item-selection` @ `aa94c46`) |
| **20.3** | **Local Notebook Source Extractor & Offline Compaction Exporter ([notebook_compaction.py](../../src/notebookbridge/services/notebook_compaction.py))** | Extracts all sources from a target NotebookLM notebook (or multi-backend target) into local disk Markdown files enriched with YAML frontmatter metadata, supporting an optional `--compact` flag to execute paragraph deduplication and bundle compaction during export. | [tests/features/58_local_notebook_source_extractor.feature](../../tests/features/58_local_notebook_source_extractor.feature) | 36 | 2 | **18.00** | Completed (`feat/local-notebook-source-extractor` @ `a1c36e8`) |
| **20.4** | **Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine ([test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py))** | Expands offline contract tests and BDD step definitions for non-NotebookLM targets (AnythingLLM, Local RAG, Obsidian Vault) to verify API schemas, payload formatting, and error handling without external dependencies. | [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature) | 32 | 2 | **16.00** | Completed (`feat/non-notebooklm-contract-mocks` @ `aebe7d1`) |
| **20.5** | **External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Protects the ingestion pipeline against Google NotebookLM UI changes and selector drifts using dynamic fallback selector chains, pre-flight DOM verification, and automated CI probe monitoring. | [tests/features/60_external_interface_insulation.feature](../../tests/features/60_external_interface_insulation.feature) | 38 | 2 | **19.00** | Completed (`feat/external-interface-insulation` @ `adb2077`) |

#### Gherkin Traceability Matrix
- **Feature 20.1: Pruning Content Loss Guardrail & Key Fact Preservation Engine ([pruning_service.py](../../src/notebookbridge/services/pruning_service.py))**
  - **File:** [tests/features/56_pruning_content_loss_guardrail.feature](../../tests/features/56_pruning_content_loss_guardrail.feature) (`Feature: 56.1 Pruning Content Loss Guardrail & Key Fact Preservation Engine`)
    - `Scenario: Detecting unique named entities and blocking accidental pruning of non-redundant content`
    - `Scenario: Bypassing content loss guardrail with explicit force-prune flag`
    - `Scenario: Logging content loss audit diagnostic reports when pruning is blocked`
- **Feature 20.2: Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection ([test_45_playlist_series_expansion.py](../../tests/step_defs/test_45_playlist_series_expansion.py))`**
  - **File:** [tests/features/57_playlist_podcast_item_selection.feature](../../tests/features/57_playlist_podcast_item_selection.feature) (`Feature: 57.1 Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection`)
    - `Scenario: Interactively selecting specific playlist videos via CLI interactive menu`
    - `Scenario: Filtering podcast show episodes using declarative date and episode number rules`
    - `Scenario: Running live acceptance tests against public YouTube playlist and Podcast RSS feeds`
- **Feature 20.3: Local Notebook Source Extractor & Offline Compaction Exporter ([notebook_compaction.py](../../src/notebookbridge/services/notebook_compaction.py))`**
  - **File:** [tests/features/58_local_notebook_source_extractor.feature](../../tests/features/58_local_notebook_source_extractor.feature) (`Feature: 58.1 Local Notebook Source Extractor & Offline Compaction Exporter`)
    - `Scenario: Extracting all notebook sources to local disk Markdown files with YAML frontmatter`
    - `Scenario: Exporting notebook sources with inline paragraph deduplication and compaction`
    - `Scenario: Handling missing or empty notebook during local source extraction`
- **Feature 20.4: Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine ([test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py))`**
  - **File:** [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature) (`Feature: 59.1 Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine`)
    - `Scenario: Executing AnythingLLM REST API contract verification with simulated network failures`
    - `Scenario: Verifying Local RAG filesystem directory ingestion contracts`
    - `Scenario: Validating Obsidian vault Markdown note formatting and wikilink integrity`
- **Feature 20.5: External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))`**
  - **File:** [tests/features/60_external_interface_insulation.feature](../../tests/features/60_external_interface_insulation.feature) (`Feature: 60.1 External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring`)
    - `Scenario: Falling back to secondary DOM selectors when primary NotebookLM web element changes`
    - `Scenario: Raising InterfaceDriftError with diagnostic DOM snapshot when all selector fallbacks fail`
    - `Scenario: Nightly CI probe workflow detects upstream selector drift and dispatches notification`


---

### Capability 21: Ethical Performance Acceleration Engine (v3.0.0 Completed)
*Depends on Capability 0–20 core ingestion, extraction, and target provider engines.*
- **Capability AC:** *System executes document parsing, web scraping, and notebook consolidation at maximum throughput via parallel worker pools, async streaming, payload caching, and zero-copy memory management while strictly adhering to ethical crawling policies (`robots.txt`, crawl delays, rate limits) and legal Fair Use bounds.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **21.1** | **Parallel Worker Pool & Async Extraction Engine** | Multi-worker batch parsing for heavy documents (PDF, DOCX, OCR) and async streaming HTTP fetching, constrained by domain rate limiters. | [tests/features/61_parallel_extraction_engine.feature](../../tests/features/61_parallel_extraction_engine.feature) | 36 | 2 | **18.00** | Completed (`feat/layer21-1-parallel-extraction-engine` @ `dcbd4cf`) |
| **21.2** | **Content-Addressed Payload Cache & Fast In-Memory Digest Index** | In-memory and disk-backed payload caching based on content SHA-256 digests to bypass duplicate parsing and fetching across execution runs. | [tests/features/62_payload_cache_index.feature](../../tests/features/62_payload_cache_index.feature) | 34 | 2 | **17.00** | Completed (`feat/layer21-2-payload-cache-index` @ `a214a72`) |
| **21.3** | **Streaming Buffer & Zero-Copy Compaction Pipeline** | Streams large document bundles through paragraph deduplication and boilerplate scrubbing filters without high memory usage spikes. | [tests/features/63_streaming_compaction_pipeline.feature](../../tests/features/63_streaming_compaction_pipeline.feature) | 32 | 2 | **16.00** | Completed (`feat/layer21-3-streaming-compaction-pipeline` @ `d757f4a`) |

#### Gherkin Traceability Matrix
- **Feature 21.1: Parallel Worker Pool & Async Extraction Engine**
  - **File:** [tests/features/61_parallel_extraction_engine.feature](../../tests/features/61_parallel_extraction_engine.feature) (`Feature: 21.1 Parallel Worker Pool & Async Extraction Engine`)
    - `Scenario: Parallel document parsing across multi-worker process pool`
    - `Scenario: Async web fetch streaming respecting domain crawl delay policy`
    - `Scenario: Handling worker pool exception isolates failed item without halting batch`
- **Feature 21.2: Content-Addressed Payload Cache & Fast In-Memory Digest Index**
  - **File:** [tests/features/62_payload_cache_index.feature](../../tests/features/62_payload_cache_index.feature) (`Feature: 21.2 Content-Addressed Payload Cache & Fast In-Memory Digest Index`)
    - `Scenario: Bypassing re-parsing for cached document matching content payload hash`
    - `Scenario: Cache invalidation on configuration or payload modification`
    - `Scenario: PayloadCache persists and reloads binary payloads on disk`
    - `Scenario: PayloadCache supports explicit invalidation by content, doc_id, and clear`
- **Feature 21.3: Streaming Buffer & Zero-Copy Compaction Pipeline**
  - **File:** [tests/features/63_streaming_compaction_pipeline.feature](../../tests/features/63_streaming_compaction_pipeline.feature) (`Feature: 21.3 Streaming Buffer & Zero-Copy Compaction Pipeline`)
    - `Scenario: Streaming large document bundle compaction under memory budget`
    - `Scenario: Preserving document boundary integrity during zero-copy streaming`


---

### Capability 22: Automated Security Vulnerability & CVE Remediation Build Engine (v3.0.0 Completed)
*Depends on Capability 3 CI/CD infrastructure and pyproject.toml audit/lint toolchains.*
- **Capability AC:** *Build process, local pre-commit hooks, and CI/CD pipelines automatically scan Python dependencies and repository code for CVEs and security flaws (`pip-audit`, `bandit`, `zizmor`, `detect-secrets`), auto-upgrading vulnerable packages via `uv` lock updates, and blocking insecure builds before merging.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **22.1** | **Automated Dependency CVE Audit & Auto-Upgrade Build Step** | Automatically audits dependencies with `pip-audit`, runs `uv lock --upgrade` on vulnerable packages, and re-verifies quality gates. | [tests/features/64_cve_audit_auto_upgrade.feature](../../tests/features/64_cve_audit_auto_upgrade.feature) | 38 | 2 | **19.00** | Completed (`feat/layer22-1-cve-audit-auto-upgrade` @ `42902e3`) |
| **22.2** | **AST Code Security Analysis & Remediation Engine (`bandit` & `ruff` S-rules)** | Integrates AST static security analysis (`bandit` and `ruff` security rule group `S`) to detect and auto-remediate AST code security warnings. | [tests/features/65_ast_security_analysis.feature](../../tests/features/65_ast_security_analysis.feature) | 36 | 2 | **18.00** | Completed (`feat/layer22-2-ast-security-analysis` @ `f440fbd`) |
| **22.3** | **CI Vulnerability Gate & Automated Security Patching Workflow** | Enforces a strict security vulnerability pass gate in GitHub Actions CI and build scripts ([scripts/build_packages.sh](../../scripts/build_packages.sh)), generating PII-scrubbed diagnostic remediation logs. | [tests/features/66_ci_security_vulnerability_gate.feature](../../tests/features/66_ci_security_vulnerability_gate.feature) | 34 | 2 | **17.00** | Completed (`feat/layer22-3-ci-security-vulnerability-gate` @ `59801e8`) |

#### Gherkin Traceability Matrix
- **Feature 22.1: Automated Dependency CVE Audit & Auto-Upgrade Build Step**
  - **File:** [tests/features/64_cve_audit_auto_upgrade.feature](../../tests/features/64_cve_audit_auto_upgrade.feature) (`Feature: 22.1 Automated Dependency CVE Audit & Auto-Upgrade Build Step`)
    - `Scenario: Automated CVE audit identifies vulnerable dependency and bumps package lock`
    - `Scenario: Halting build when dependency CVE upgrade causes quality gate failure`
- **Feature 22.2: AST Code Security Analysis & Remediation Engine (`bandit` & `ruff` S-rules)**
  - **File:** [tests/features/65_ast_security_analysis.feature](../../tests/features/65_ast_security_analysis.feature) (`Feature: 22.2 AST Code Security Analysis & Remediation Engine`)
    - `Scenario: Static AST security check detects unsafe file permission patterns`
    - `Scenario: Auto-fixing remediable AST security warnings in pre-commit and CI`
- **Feature 22.3: CI Vulnerability Gate & Automated Security Patching Workflow**
  - **File:** [tests/features/66_ci_security_vulnerability_gate.feature](../../tests/features/66_ci_security_vulnerability_gate.feature) (`Feature: 22.3 CI Vulnerability Gate & Automated Security Patching Workflow`)
    - `Scenario: CI security gate blocks build execution on un-remediated high CVE`
    - `Scenario: Build script generates sanitized security remediation log on security failure`


---

### Capability 23: Full Cross-Platform Non-Technical Desktop GUI Application Matrix (Superseded by Capability 24 / 25)
*Superseded by Capability 24 (`Flet` `universal_app.py`) and Capability 25 per [ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md). Historical CustomTkinter `desktop_app.py` specification preserved below for traceability.*
- **Capability AC:** *Superseded — consolidated into Capability 24 and Capability 25.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **23.1** | **Native Desktop GUI Window, Auto-Launch Dispatcher & Multi-Tab Navigation (`desktop_app.py`)** | Superseded by Capability 24 / 25 (`Flet` 6-workspace shell). | `tests/features/67_desktop_gui_window.feature` | 38 | 2 | **19.00** | Superseded by Cap 24/25 |
| **23.2** | **Non-Technical Asynchronous Progress Bar & Worker Engine (`desktop_app.py`)** | Superseded by Capability 24 / 25 (`Flet` real-backend worker engine). | `tests/features/68_desktop_gui_progress.feature` | 36 | 2 | **18.00** | Superseded by Cap 24/25 |
| **23.3** | **Cross-Platform PyInstaller Windowed Binary Distribution & Web Dashboard Launcher (`packaging/notebooklm.spec`)** | Superseded by Capability 25.1 (`Flet` + `WebDashboard` launcher and [packaging/notebookbridge.spec](../../packaging/notebookbridge.spec)). | `tests/features/69_desktop_gui_packaging.feature` | 34 | 2 | **17.00** | Superseded by Cap 24/25 |

#### Gherkin Traceability Matrix
- **Feature 23.1: Native Desktop GUI Window, Auto-Launch Dispatcher & Multi-Tab Navigation (`desktop_app.py`)**
  - **File (Superseded):** `tests/features/67_desktop_gui_window.feature` (`Feature: 23.1 Native Desktop GUI Window, Auto-Launch Dispatcher & Multi-Tab Navigation`)
    - `Scenario: Launching desktop app with no CLI args opens native window with all navigation tabs`
    - `Scenario: Navigating between Setup Wizard, Consolidator, Extractor, State Inspector, and Health tabs`
- **Feature 23.2: Non-Technical Asynchronous Progress Bar & Worker Engine (`desktop_app.py`)**
  - **File (Superseded):** `tests/features/68_desktop_gui_progress.feature` (`Feature: 23.2 Non-Technical Asynchronous Progress Bar & Worker Engine`)
    - `Scenario: Executing consolidation task asynchronously updates 0-100% progress bar and status labels`
    - `Scenario: Picking source files and export directories via native OS file dialogs`
    - `Scenario: Translating technical exception into friendly non-technical error guidance`
- **Feature 23.3: Cross-Platform PyInstaller Windowed Binary Distribution & Web Dashboard Launcher (`packaging/notebooklm.spec`)**
  - **File (Superseded):** `tests/features/69_desktop_gui_packaging.feature` (`Feature: 23.3 Cross-Platform PyInstaller Windowed Binary Distribution & Web Dashboard Launcher`)
    - `Scenario: Launching Web Dashboard from GUI starts embedded server and opens browser`
    - `Scenario: PyInstaller spec configuration builds windowed GUI executable and CLI binary`


---

### Capability 24: Universal Multi-Platform Cross-Device GUI Matrix (v3.2.0 Completed)
*Depends on Capability 2, 3, 5, 11, 18, and 23 GUI, Web, and CLI adapters.*
- **Capability AC:** *Users on iOS (iPhone), Android, Windows, and macOS can launch a Flet-powered universal GUI that adapts to mobile/desktop screens, provides an interactive source discovery checklist with individual and select-all controls, enables full user configuration and default parameter overrides, displays real-time progress bars (0-100%) and stage notifications without exposing CLI terminals or test commands, and supports both local execution and remote server connection modes.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **24.1** | **Flet Universal Cross-Platform App & Adaptive Navigation Shell ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Renders Flet application adapting between desktop side drawers and mobile bottom navigation bars across Windows, macOS, iOS, and Android. | [tests/features/70_universal_cross_platform_gui.feature](../../tests/features/70_universal_cross_platform_gui.feature) | 40 | 2 | **20.00** | Completed (`feat/universal-cross-platform-gui` @ `fa2bc3b`) |
| **24.2** | **Interactive Source Discovery, Filter Chips & Checklist Selection Matrix ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Scans candidate sources and renders a visual checklist with category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search bar, select/deselect toggles, and source content preview modals. | [tests/features/71_source_discovery_checklist.feature](../../tests/features/71_source_discovery_checklist.feature) | 38 | 2 | **19.00** | Completed (`feat/universal-cross-platform-gui` @ `422432b`) |
| **24.3** | **Universal Configuration Manager & Default Overrides Editor ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Exposes form controls for all user settings and pipeline parameters, enabling visual overrides and 1-click reset to defaults. | [tests/features/72_config_overrides_manager.feature](../../tests/features/72_config_overrides_manager.feature) | 36 | 2 | **18.00** | Completed (`feat/universal-cross-platform-gui` @ `2913358`) |
| **24.4** | **Dual-Mode Local/Remote Runtime & Live Progress Notifications ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Streams real-time 0–100% progress updates and stage status labels, supporting standalone local engine execution and remote FastAPI/WebSocket server connection modes. | [tests/features/73_dual_mode_runtime_progress.feature](../../tests/features/73_dual_mode_runtime_progress.feature) | 34 | 2 | **17.00** | Completed (`feat/universal-cross-platform-gui` @ `f645b25`) |

#### Gherkin Traceability Matrix
- **Feature 24.1: Flet Universal Cross-Platform App & Adaptive Navigation Shell ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/70_universal_cross_platform_gui.feature](../../tests/features/70_universal_cross_platform_gui.feature) (`Feature: 24.1 Flet Universal Cross-Platform App & Adaptive Navigation Shell`)
    - `Scenario: Launching universal GUI renders adaptive navigation layout based on screen form factor`
    - `Scenario: Navigating between canonical 6-workspace views on mobile form factor`
    - `Scenario: Legacy Capability 24 view names route via VIEW_ALIASES to canonical workspace and subtab`
    - `Scenario: Invalid form factor raises ValueError`
    - `Scenario: Invalid view name raises ValueError`
    - `Scenario: All legacy view aliases route cleanly to canonical workspaces and subtabs`
    - `Scenario: Desktop Flet UI layout builds drawer, appbar, tabs, and shutdown callbacks`
    - `Scenario: Mobile Flet UI layout builds navigation bar and routing callbacks`
    - `Scenario: Source preview dialog opens via show_dialog and dismisses via pop_dialog`
    - `Scenario: Desktop AppBar menu button opens drawer on a real Flet session loop`
    - `Scenario: run_universal_app dispatches desktop, browser, and web app views accurately`
    - `Scenario: load_candidate_sources_from_path respects update_ui flag and typed candidates are marked mock`
    - `Scenario: Real non-mock ingestion delegates to PipelineCoordinator and persists state.json`
- **Feature 24.2: Interactive Source Discovery, Filter Chips & Checklist Selection Matrix ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/71_source_discovery_checklist.feature](../../tests/features/71_source_discovery_checklist.feature) (`Feature: 24.2 Interactive Source Discovery, Filter Chips & Checklist Selection Matrix`)
    - `Scenario: Scanning candidate sources displays item checklist with word estimates`
    - `Scenario: Toggling individual source selections and Select All / Deselect All controls`
    - `Scenario: Filtering candidate sources with search query and category filter chips`
- **Feature 24.3: Universal Configuration Manager & Default Overrides Editor ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/72_config_overrides_manager.feature](../../tests/features/72_config_overrides_manager.feature) (`Feature: 24.3 Universal Configuration Manager & Default Overrides Editor`)
    - `Scenario: Updating user settings overrides pipeline default parameters`
    - `Scenario: Resetting configuration settings restores default parameters`
- **Feature 24.4: Dual-Mode Local/Remote Runtime & Live Progress Notifications ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/73_dual_mode_runtime_progress.feature](../../tests/features/73_dual_mode_runtime_progress.feature) (`Feature: 24.4 Dual-Mode Local/Remote Runtime & Live Progress Notifications`)
    - `Scenario: Executing ingestion job streams real-time progress updates and completion notifications`
    - `Scenario: Switching runtime execution mode between local embedded engine and remote server`


---

### Capability 25: Full-Capability Universal GUI Parity & Automated E2E Verification Suite (v3.3.0 Completed)
*Depends on Capability 0–22 backend/CLI engines, Capability 24 Flet Universal GUI shell, and [ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md).*
- **Capability AC:** *End-users on desktop and mobile can execute 100% of NotebookBridge's functional capabilities (setup, bookmarks, presets, encrypted vault, multi-account switching, multi-format/OCR/web/IMAP/cloud/media ingestion, semantic discovery/recommender, pruning/clustering/consolidation/compaction, multi-target providers & webhooks, Audio Studio & citation lineage, live progress/checkpoint/tray/extractor monitoring, and state inspection/config portability/preflight/diagnostics/help) through the 6-workspace Flet Universal GUI ([universal_app.py](../../src/notebookbridge/gui/universal_app.py)) and live [web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py), verified end-to-end by unmocked Flet control-tree BDD tests and Playwright rendered-browser E2E tests (`@pytest.mark.gui_e2e`).*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **25.1** | **Universal GUI 6-Workspace Shell, Packaging Cleanup & Live `WebDashboard` UI ([universal_app.py](../../src/notebookbridge/gui/universal_app.py), [web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py))** | Replaces placeholder views with the 6-workspace adaptive shell, removes dead `desktop_app` hiddenimport from [packaging.py](../../src/notebookbridge/utils/packaging.py), upgrades `WebDashboard` (`GET /`) with live JS WebSocket/metrics rendering and dynamic `NotebookBridge` versioning, and adds `web-dashboard` CLI/GUI launcher support. | [tests/features/74_gui_6workspace_web_dashboard.feature](../../tests/features/74_gui_6workspace_web_dashboard.feature) | 40 | 2 | **20.00** | Completed (`feat/cap25-1-shell-web-dashboard` @ `c3191cb`) |
| **25.2** | **Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Wires `VisualSetupWizard`, `BookmarkImporter`, `PresetLibrary` / Virality share links, `EncryptedTeamVault`, `MultiAccountGateway`, custom `state_dir`/`downloads_dir` selection, and 1-Click Zero-PII Config into the **Setup & Presets** workspace. | [tests/features/75_gui_setup_presets_vault.feature](../../tests/features/75_gui_setup_presets_vault.feature) | 36 | 2 | **18.00** | Completed (`feat/cap25-2-setup-presets-vault` @ `0779d21`) |
| **25.3** | **Sources, Discovery, Media & Recommender GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Wires multi-format/OCR file parsing, `DynamicWebScraper` & `RecursiveURLCrawler`, `CloudStorageFactory`, `UniversalIMAPAdapter` / Gmail attachments, multi-platform media/playlist extraction + STT fallback, `ResourceRecommender`, and real `SourceChecklist` into the **Sources & Discovery** workspace. | [tests/features/76_gui_sources_discovery_media.feature](../../tests/features/76_gui_sources_discovery_media.feature) | 38 | 3 | **12.67** | Completed (`feat/cap25-3-sources-discovery-media` @ `b368ffa`) |
| **25.4** | **Processing, Consolidation, Compaction & Multi-Target GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Wires `BoilerplateFilter`, `PruningService` + `ContentLossGuardrail`, `SemanticClustering`, consolidation modes (`full_sync`, `consolidate_only`, `fill_capacity`), multi-notebook consolidation, single-notebook compaction + dry-run preview, `TargetProvider` (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), and `WebhookRelay` into **Process & Targets**. | [tests/features/77_gui_processing_targets.feature](../../tests/features/77_gui_processing_targets.feature) | 38 | 3 | **12.67** | Completed (`feat/cap25-4-processing-targets` @ `a8ca4fd`) |
| **25.5** | **Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))** | Wires `AudioStudio` + `AudioDownloader` + `CitationLineage`, `SessionRecovery`, `TrayScheduler`, `LocalNotebookExporter`, `SourceInspectorDashboard` + retry/history export, PII-scrubbed config import/export, `PreflightValidator` + session health, `DiagnosticExporter` + `GitHubBugReporter`, and `HelpLinker` across **Audio Studio**, **Monitor & Extract**, and **State, Settings & Diagnostics**. | [tests/features/78_gui_studio_monitor_diagnostics.feature](../../tests/features/78_gui_studio_monitor_diagnostics.feature) | 36 | 3 | **12.00** | Completed (`feat/cap25-5-studio-monitor-diagnostics` @ `3d44626`) |
| **25.6** | **Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix** | Instantiates real Flet control trees across all 6 workspaces and invokes real widget callbacks wired to real `notebookbridge` services (using deterministic local I/O boundaries only for external SaaS/network gateways) to verify every end-user Capability & Feature in `uv run pytest`. | [tests/features/79_gui_control_tree_e2e_matrix.feature](../../tests/features/79_gui_control_tree_e2e_matrix.feature) | 40 | 3 | **13.33** | Completed (`feat/cap25-6-control-tree-e2e` @ `68e100d`) |
| **25.7** | **Playwright Rendered-UI E2E Verification Suite (`@pytest.mark.gui_e2e`)** | Drives rendered `Flet --web` (`AppView.WEB_BROWSER`) and `WebDashboard` UI in headless Chromium via Playwright across desktop and mobile viewports end-to-end, executed unconditionally in CI. | [tests/features/80_gui_playwright_browser_e2e.feature](../../tests/features/80_gui_playwright_browser_e2e.feature) | 38 | 3 | **12.67** | Completed (`feat/cap25-7-playwright-browser-e2e` @ `1a80748`) |

#### Gherkin Traceability Matrix
- **Feature 25.1: Universal GUI 6-Workspace Shell, Packaging Cleanup & Live `WebDashboard` UI ([universal_app.py](../../src/notebookbridge/gui/universal_app.py), [web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py))**
  - **File:** [tests/features/74_gui_6workspace_web_dashboard.feature](../../tests/features/74_gui_6workspace_web_dashboard.feature) (`Feature: 25.1 Universal GUI 6-Workspace Shell and Live WebDashboard UI`)
    - `Scenario: Rendering 6-workspace adaptive navigation shell on desktop and mobile form factors`
    - `Scenario: Navigating across all 6 workspaces without placeholder stub views`
    - `Scenario: Launching WebDashboard via CLI subcommand and GUI Monitor button`
    - `Scenario: WebDashboard HTML page renders live WebSocket status, metrics, and NotebookBridge version`
    - `Scenario: PyInstaller packaging hiddenimports exclude superseded desktop_app module`
  - **File:** [tests/features/74a_gui_state_pipeline.feature](../../tests/features/74a_gui_state_pipeline.feature) (`Feature: 25.1a Shared GUI State, Error Translation, PipelineCoordinator, and 6-Workspace Builders`)
    - `Scenario: WorkspaceName taxonomy and VIEW_ALIASES resolve all 6 canonical workspaces and legacy aliases`
    - `Scenario: GuiWorkspaceState synchronizes state_dir from state.json and deduplicates merged candidates`
    - `Scenario: FriendlyErrorTranslator scrubs PII and translates domain and generic exceptions`
    - `Scenario: ObsidianTargetProvider, build_target_provider, and Unconfigured Audio Gateways enforce target contracts`
    - `Scenario: PipelineCoordinator executes background tasks, real ingestion pipeline, and in-process WebDashboard lifecycle`
    - `Scenario: All 6 workspace builders mount on a real Flet 1.1.4 Session without placeholder stubs`
    - `Scenario: MonitorExtractWorkspace preserves live endpoint and runtime mode across sequential callbacks`
    - `Scenario: SourcesDiscoveryWorkspace async scan updates UI thread and falls back cleanly on minimal host`
    - `Scenario: MonitorExtractWorkspace executes fallback coordinator ingestion and live async loop ingestion`
- **Feature 25.2: Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/75_gui_setup_presets_vault.feature](../../tests/features/75_gui_setup_presets_vault.feature) (`Feature: 25.2 Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace`)
    - `Scenario: Completing step-by-step setup wizard with custom state and download directories`
    - `Scenario: Generating 1-click zero-PII configuration profile from Setup workspace`
    - `Scenario: Importing Netscape HTML and Chrome JSON bookmarks into queued sources`
    - `Scenario: Selecting preset pipeline templates and generating share links`
    - `Scenario: Exporting and importing encrypted team vault bundles with passphrase and RBAC role`
    - `Scenario: Registering and switching active multi-account profiles in Setup workspace`
- **Feature 25.3: Sources, Discovery, Media & Recommender GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/76_gui_sources_discovery_media.feature](../../tests/features/76_gui_sources_discovery_media.feature) (`Feature: 25.3 Sources, Discovery, Media & Recommender GUI Workspace`)
    - `Scenario: Scanning real local files (TXT, HTML, PDF, DOCX, XLSX, PPTX, OCR image) into candidate checklist`
    - `Scenario: Crawling web URLs dynamically and recursively while enforcing robots.txt ethical policy`
    - `Scenario: Ingesting sources from IMAP email attachments and cloud storage URLs`
    - `Scenario: Expanding media playlists (YouTube, Vimeo, Apple Podcasts) and triggering STT fallback`
    - `Scenario: Running contextual resource recommender and toggling discovered candidate checklist items`
- **Feature 25.4: Processing, Consolidation, Compaction & Multi-Target GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/77_gui_processing_targets.feature](../../tests/features/77_gui_processing_targets.feature) (`Feature: 25.4 Processing, Consolidation, Compaction & Multi-Target GUI Workspace`)
    - `Scenario: Configuring boilerplate scrubbing, content pruning rules, and content loss guardrail override`
    - `Scenario: Clustering extracted sources semantically and selecting consolidation mode`
    - `Scenario: Previewing dry-run single-notebook compaction and multi-notebook consolidation statistics`
    - `Scenario: Selecting TargetProvider backend (NotebookLM, AnythingLLM, LocalRAG, Obsidian) and executing sync`
    - `Scenario: Configuring and testing HMAC-signed webhook relay endpoints from GUI`
- **Feature 25.5: Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace ([universal_app.py](../../src/notebookbridge/gui/universal_app.py))**
  - **File:** [tests/features/78_gui_studio_monitor_diagnostics.feature](../../tests/features/78_gui_studio_monitor_diagnostics.feature) (`Feature: 25.5 Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace`)
    - `Scenario: Triggering Audio Overview generation with custom host profile and inspecting citation lineage`
    - `Scenario: Streaming real ingestion progress (0-100%), resuming session checkpoint, and controlling tray scheduler`
    - `Scenario: Extracting remote notebook sources to local Markdown archive with inline compaction`
    - `Scenario: Filtering State Inspector entries, retrying failed sources, and exporting sync history JSON`
    - `Scenario: Exporting/importing PII-scrubbed config overrides and running preflight session health check`
    - `Scenario: Generating 1-click PII-scrubbed diagnostic bundle, GitHub bug report, and context help modal`
- **Feature 25.6: Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix**
  - **File:** [tests/features/79_gui_control_tree_e2e_matrix.feature](../../tests/features/79_gui_control_tree_e2e_matrix.feature) (`Feature: 25.6 Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix`)
    - `Scenario: Driving Flet control-tree widgets end-to-end from Setup through LocalRAG/Obsidian export`
    - `Scenario: Driving Flet control-tree widgets through media, pruning, compaction, and Audio Studio flows`
    - `Scenario: Driving Flet control-tree widgets through checkpoint recovery, state retry, and diagnostics export`
- **Feature 25.7: Playwright Rendered-UI E2E Verification Suite (`@pytest.mark.gui_e2e`)**
  - **File:** [tests/features/80_gui_playwright_browser_e2e.feature](../../tests/features/80_gui_playwright_browser_e2e.feature) (`Feature: 25.7 Playwright Rendered-UI E2E Verification Suite`)
    - `Scenario: Navigating all 6 workspaces and submitting interactive forms in rendered Flet web UI (desktop viewport)`
    - `Scenario: Navigating adaptive bottom navigation bar and toggling source checklist in rendered Flet web UI (mobile viewport)`
    - `Scenario: Verifying live WebSocket status, metrics, and event feed updates in rendered WebDashboard browser UI`


---

### Capability 26: Production GUI Parity, Full BDD/Security Hardening, Transitive SBOM & Affinity Documentation (v3.4.0 Completed)
*Depends on Capability 0–25 core engines, [universal_app.py](../../src/notebookbridge/gui/universal_app.py), [sbom.py](../../src/notebookbridge/packaging/sbom.py), [scripts/validate_all.sh](../../scripts/validate_all.sh), and [ADR 14](0014-unified-flet-gui-and-e2e-verification-architecture.md).*
- **Capability AC:** *End-users on Windows, macOS, Linux, and mobile viewports can authenticate and operate 100% of NotebookBridge workflows out of the box (including production `PlaywrightNotebookLMGateway`, Audio Studio gateways, `REMOTE_SERVER` dispatch, real `$0.00` `faster-whisper` / NotebookLM native media STT fallback, and UX enhancements); 100% of automated tests strictly use executable Gherkin BDD and pass a 3-OS CI matrix + real offline/live security & package probes in [scripts/validate_all.sh](../../scripts/validate_all.sh); [sbom.py](../../src/notebookbridge/packaging/sbom.py) emits the full transitive Python dependency closure from [uv.lock](../../uv.lock); SemVer 2.0.0 is enforced; and affinity-organized documentation with validated Mermaid diagrams accurately documents every CLI command, GUI workspace, 3rd-party dependency, and consuming tool.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **26.1** | **Production GUI Gateway Wiring, `auth` Flow, `REMOTE_SERVER` Dispatch & UX Parity ([universal_app.py](../../src/notebookbridge/gui/universal_app.py), [pipeline.py](../../src/notebookbridge/gui/pipeline.py))** | Adds `notebookbridge auth` CLI/GUI login flow, auto-wires `PlaywrightNotebookLMGateway` & Audio Studio gateways in `run_universal_app()`, implements real `REMOTE_SERVER` dispatch to `WebDashboard`, exposes `decode_share_link` preset import and `get_detailed_source_inspection()` modal, adds `FilePicker` browse buttons on Local Scan/Config/Extractor paths, and surfaces a global error/toast banner across all 6 workspaces. | [tests/features/81_gui_production_parity_ux.feature](../../tests/features/81_gui_production_parity_ux.feature) | 40 | 3 | **13.33** | Completed (`feat/cap26-1-gui-production-parity-ux` @ `edfe701`) |
| **26.2** | **100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification ([.github/workflows/ci.yml](../../.github/workflows/ci.yml))** | Converts all 14 standalone non-BDD test files and 36 plain `def test_*` functions to Gherkin `.feature` + `pytest-bdd` scenarios, expands Tier 1 & Tier 2 Playwright browser E2E across all 6 workspaces, dialogs, error branches, and GUI-launched `WebDashboard`, and adds a 3-OS CI matrix (`ubuntu`, `windows`, `macos`) with PyInstaller binary startup smoke verification. | [tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature](../../tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature)<br>[tests/features/82a_packaging_ci_version_bdd.feature](../../tests/features/82a_packaging_ci_version_bdd.feature)<br>[tests/features/82b_smoke_fixtures_and_package_probes.feature](../../tests/features/82b_smoke_fixtures_and_package_probes.feature) | 38 | 3 | **12.67** | Completed (`feat/cap26-2-bdd-e2e-3os-ci` @ `366666c`) |
| **26.3** | **Real Security Gates (`pip-audit`/`bandit`) & Unmocked Live Probes ([scripts/validate_all.sh](../../scripts/validate_all.sh))** | Wires real `CVEAuditService` (`pip-audit`) + `ASTSecurityService` (`bandit`) execution into [scripts/validate_all.sh](../../scripts/validate_all.sh) Step 6 via `CISecurityGate`, removes `MagicMock` shortcuts from [test_notebooklm_live_probe.py](../../tests/e2e/smoke/test_notebooklm_live_probe.py) under `--live`, and includes `test_published_packages_probe_live` in `--live` verification. | [tests/features/83_validate_all_security_live_gates.feature](../../tests/features/83_validate_all_security_live_gates.feature) | 36 | 2 | **18.00** | Completed (`feat/cap26-3-security-live-gates` @ `6878e7e`) |
| **26.4** | **Transitive Python Dependency SPDX 2.3 SBOM Generator ([sbom.py](../../src/notebookbridge/packaging/sbom.py))** | Rewrites `SPDXSBOMGenerator` to resolve the full transitive closure of Python runtime and `dev`/`test`/`lint`/`audit` dependencies from [uv.lock](../../uv.lock) and `importlib.metadata` (real pinned versions, SHA-256 checksums, PURLs, SPDX licenses, and `DEPENDS_ON`/`TEST_DEPENDENCY_OF` edges), strictly excluding external SaaS web interfaces. | [tests/features/84_transitive_sbom_generator.feature](../../tests/features/84_transitive_sbom_generator.feature) | 34 | 2 | **17.00** | Completed (`feat/cap26-4-transitive-sbom` @ `bf75f23`) |
| **26.5** | **Affinity Documentation, Complete CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas ([README.md](../../README.md), [docs/USER_GUIDE.md](../USER_GUIDE.md))** | Replaces phantom CLI commands, aligns [README.md](../../README.md), [docs/USER_GUIDE.md](../USER_GUIDE.md), [help_linker.py](../../src/notebookbridge/gui/help_linker.py), [GLOSSARY.md](../../GLOSSARY.md), and [docs/architecture/](../architecture/) to real CLI + 6-workspace GUI workflows organized by functional affinity with complete CLI+GUI examples, documents all 3rd-party deps (`Pillow` vs `OpenCV`) & consuming tools, enforces SemVer 2.0.0 + [CHANGELOG.md](../../CHANGELOG.md) backfill via [scripts/sync_version.py](../../scripts/sync_version.py), and adds `validate-mermaid`-verified Capability→Feature diagrams. | [tests/features/85_affinity_docs_semver_mermaid.feature](../../tests/features/85_affinity_docs_semver_mermaid.feature) | 36 | 3 | **12.00** | Completed (`feat/cap26-5-affinity-docs-semver-mermaid` @ `f1065e5`) |
| **26.6** | **Real `$0.00` Audio/Video STT Fallback & NotebookLM Native Media Passthrough ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py), [playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Replaces the `AudioSTTFallbackPipeline` placeholder stub with a real pluggable `$0.00` local `faster-whisper` transcription fallback (keeping native captions Tier 1 for multi-target portability) plus an optional `$0.00` NotebookLM native YouTube/audio upload passthrough mode without paid Google Cloud APIs. | [tests/features/86_media_stt_google_passthrough.feature](../../tests/features/86_media_stt_google_passthrough.feature) | 32 | 2 | **16.00** | Completed (`feat/cap26-6-media-stt-passthrough` @ `19f334f`) |

#### Gherkin Traceability Matrix
- **Feature 26.1: Production GUI Gateway Wiring, `auth` Flow, `REMOTE_SERVER` Dispatch & UX Parity ([universal_app.py](../../src/notebookbridge/gui/universal_app.py), [pipeline.py](../../src/notebookbridge/gui/pipeline.py))**
  - **File:** [tests/features/81_gui_production_parity_ux.feature](../../tests/features/81_gui_production_parity_ux.feature) (`Feature: 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity`)
    - `Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button`
    - `Scenario: Executing NotebookLM sync and Audio Studio generation with default wired gateways`
    - `Scenario: Dispatching ingestion jobs and streaming telemetry in REMOTE_SERVER mode`
    - `Scenario: Importing preset share links, inspecting detailed source tokens, and viewing global error banner`
    - `Scenario: Selecting paths with FilePicker browse buttons on Local Scan, Config, and Extractor tabs`
- **Feature 26.2: 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification ([.github/workflows/ci.yml](../../.github/workflows/ci.yml))**
  - **File:** [tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature](../../tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature) (`Feature: 26.2 100% Gherkin BDD Migration, Full GUI E2E Matrix & 3-OS CI Verification`)
    - `Scenario: Auditing repository test suite confirms 100 percent Gherkin BDD compliance with zero unstructured tests`
    - `Scenario: Driving Process & Targets, Audio Studio, Checkpoint, Tray, Extractor, and Diagnostics in Playwright browser E2E`
    - `Scenario: Launching WebDashboard from Flet Monitor workspace and verifying live browser telemetry`
    - `Scenario: Verifying unconfigured error banners, Help dialog Close button, and untested Tier 1 widget callbacks`
    - `Scenario: Verifying packaged PyInstaller binary startup smoke probe across target OS builds`
  - **File:** [tests/features/82a_packaging_ci_version_bdd.feature](../../tests/features/82a_packaging_ci_version_bdd.feature) (`Feature: 26.2a Packaging, CI Workflow, Documentation, CLI Init, and Version Synchronization`)
    - `Scenario: GitHub Actions CI workflow defines required test job and uv quality steps`
    - `Scenario: Dockerfile defines uv toolchain stage and NotebookBridge entrypoint`
    - `Scenario: RPM specfile and package build script exist with required metadata`
    - `Scenario: Published package verifier returns structured metadata in mock mode`
    - `Scenario: Package version is synchronized to 3.4.0`
    - `Scenario: Package main entrypoint prints CLI usage help and exits cleanly`
    - `Scenario: README reflects NotebookBridge rebranding, badges, and live version`
    - `Scenario: README contains Quick Start installation matrix for APT, YUM/DNF, pip wheel, and container`
    - `Scenario: ACCEPTANCE_TESTING documentation contains Quick Start package matrix`
    - `Scenario: ACCEPTANCE_TESTING documentation describes published package verification probe`
    - `Scenario: README references published package verification probe`
  - **File:** [tests/features/82b_smoke_fixtures_and_package_probes.feature](../../tests/features/82b_smoke_fixtures_and_package_probes.feature) (`Feature: 26.2b Smoke Fixtures and Published Package Probe Verification`)
    - `Scenario: Local HTTP fixture server exposes expected deterministic smoke test files`
    - `Scenario: Published package probe succeeds in mock mode for the resolved release tag`
    - `Scenario: Published package live probe verifies GitHub release assets when opted in`
- **Feature 26.3: Real Security Gates (`pip-audit`/`bandit`) & Unmocked Live Probes ([scripts/validate_all.sh](../../scripts/validate_all.sh))**
  - **File:** [tests/features/83_validate_all_security_live_gates.feature](../../tests/features/83_validate_all_security_live_gates.feature) (`Feature: 26.3 Real Security Gates & Unmocked Live Probes in validate_all.sh`)
    - `Scenario: Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate`
    - `Scenario: Executing validate_all.sh --live runs unmocked Google NotebookLM canary probes without MagicMock`
    - `Scenario: Executing validate_all.sh --live includes published release package availability verification`
- **Feature 26.4: Transitive Python Dependency SPDX 2.3 SBOM Generator ([sbom.py](../../src/notebookbridge/packaging/sbom.py))**
  - **File:** [tests/features/84_transitive_sbom_generator.feature](../../tests/features/84_transitive_sbom_generator.feature) (`Feature: 26.4 Transitive Python Dependency SPDX 2.3 SBOM Generator`)
    - `Scenario: Generating SPDX 2.3 SBOM from uv.lock includes full transitive closure of runtime and test dependencies`
    - `Scenario: SBOM packages include real pinned versions, SHA-256 checksums, PURLs, and SPDX license identifiers`
    - `Scenario: SBOM strictly excludes external SaaS web interfaces such as NotebookLM and IMAP hosts`
- **Feature 26.5: Affinity Documentation, Complete CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas ([README.md](../../README.md), [docs/USER_GUIDE.md](../USER_GUIDE.md))**
  - **File:** [tests/features/85_affinity_docs_semver_mermaid.feature](../../tests/features/85_affinity_docs_semver_mermaid.feature) (`Feature: 26.5 Affinity Documentation, CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas`)
    - `Scenario: Verifying CLI and GUI documentation covers all real subcommands and 6 workspaces with examples`
    - `Scenario: Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md sections`
    - `Scenario: Validating all 3rd-party dependencies and consuming target tools are documented accurately`
    - `Scenario: Enforcing SemVer 2.0.0 rules and CHANGELOG completeness in sync_version audit`
    - `Scenario: Validating Capability and Feature affinity Mermaid diagrams with validate-mermaid`
- **Feature 26.6: Real `$0.00` Audio/Video STT Fallback & NotebookLM Native Media Passthrough ([audio_downloader.py](../../src/notebookbridge/services/audio_downloader.py), [playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** [tests/features/86_media_stt_google_passthrough.feature](../../tests/features/86_media_stt_google_passthrough.feature) (`Feature: 26.6 Real $0.00 Audio/Video STT Fallback & NotebookLM Native Media Passthrough`)
    - `Scenario: Transcribing audio without native captions via local faster-whisper fallback at zero API cost`
    - `Scenario: Delegating YouTube or audio source directly to NotebookLM native transcription when passthrough is enabled`
    - `Scenario: Reporting actionable error when neither local STT model nor passthrough target is available`


---

### Capability 28: Nightly MacBook Pro / macOS CI, Cross-Platform Linux Parity & Deterministic E2E Hardening (v3.4.1 Completed)
*Depends on Capability 26 (`v3.4.0`) CI/GUI/E2E baseline; prerequisite stability & MacBook Pro verification gate ahead of Capability 27.*
- **Capability AC:** *MacBook Pro (`macos-latest` Apple Silicon `arm64`) and Intel Mac (`macos-15-intel` `x86_64`) builds and full quality gates run automatically every night at 07:00 UTC without `continue-on-error` (triggering GitHub failure emails without impacting `master`'s CI badge); [release.yml](../../../.github/workflows/release.yml) produces properly named `arm64` and `x86_64` macOS binaries; Playwright GUI E2E and BDD suites pass `-p randomly --count=5` deterministically via per-session `NotebookBridgeUniversalApp` isolation and condition-based waits; and Linux CI locally verifies `multiprocessing` `spawn`, symlinked `/private/var` `tmp_path` resolution, mocked `darwin`/`win32` branches, and multi-viewport Playwright sweeps.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **28.1** | **Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment ([ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml))** | Adds scheduled `0 7 * * *` + `workflow_dispatch` macOS CI matrix (`macos-latest` Apple Silicon + `macos-15-intel` `x86_64`, `fail-fast: false`, no `continue-on-error`, diagnostics upload) and aligns [release.yml](../../../.github/workflows/release.yml) to emit `notebookbridge-macos-arm64` and `notebookbridge-macos-x86_64`. | [tests/features/90_macos_nightly_ci_workflow.feature](../../../tests/features/90_macos_nightly_ci_workflow.feature) | 40 | 1 | **40.00** | Completed (`feat/cap28-macos-nightly-ci` @ `98f2d5e`) |
| **28.2** | **Deterministic Flet Web Session Isolation & Wait Hardening ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [tests/e2e/gui/](../../../tests/e2e/gui/))** | Isolates per-WebSocket-session `NotebookBridgeUniversalApp` instances in `run_universal_app(web=True)`, hardens `test_80`/`test_82` tab & session isolation, fixes [test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py) `.resolve()`, and replaces fixed `time.sleep`/`wait_for_timeout` calls with condition-based waits so `-p randomly --count=5` passes cleanly. | [tests/features/91_gui_session_determinism.feature](../../../tests/features/91_gui_session_determinism.feature) | 42 | 2 | **21.00** | Completed (`fix/cap28-e2e-determinism` @ `d596b36`) |
| **28.3** | **Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps ([parallel_extractor.py](../../../src/notebookbridge/services/parallel_extractor.py), [test_92_gui_viewport_sweep_e2e.py](../../../tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py))** | Adds `mp_start_method` (`spawn`) support to `ParallelExtractor`, normalizes `.resolve()` across 4 flagged `tmp_path` test files, adds `/private/var` symlink simulation & mocked `darwin`/`win32` BDD scenarios, and sweeps desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) Playwright viewports. | [tests/features/92_cross_platform_linux_parity.feature](../../../tests/features/92_cross_platform_linux_parity.feature) | 38 | 2 | **19.00** | Completed (`feat/cap28-cross-platform-parity` @ `b0c2a78`) |

#### Gherkin Traceability Matrix
- **Feature 28.1: Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment**
  - **File:** [tests/features/90_macos_nightly_ci_workflow.feature](../../../tests/features/90_macos_nightly_ci_workflow.feature) (`Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture`)
    - `Scenario: Nightly macOS CI triggers at 07:00 UTC on Apple Silicon and Intel without continue-on-error`
    - `Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries`
- **Feature 28.2: Deterministic Flet Web Session Isolation & Wait Hardening**
  - **File:** [tests/features/91_gui_session_determinism.feature](../../../tests/features/91_gui_session_determinism.feature) (`Feature: 28.2 Deterministic Flet Web Session Isolation and Wait Hardening`)
    - `Scenario: Separate Flet web client connections receive isolated NotebookBridgeUniversalApp sessions`
    - `Scenario: Background scheduler and dashboard shutdown verification use condition-based waits`
- **Feature 28.3: Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps**
  - **File:** [tests/features/92_cross_platform_linux_parity.feature](../../../tests/features/92_cross_platform_linux_parity.feature) (`Feature: 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps`)
    - `Scenario: ParallelExtractor executes batch parsing cleanly under multiprocessing spawn context`
    - `Scenario: Symlinked temporary directory paths simulate macOS /private/var resolution parity`
    - `Scenario: Mocked darwin and win32 platform branches produce valid diagnostics, regex, and installer outputs`
    - `Scenario: Playwright Chromium renders all desktop and mobile viewports without horizontal overflow`


---

### Capability 29: Repository Documentation Navigation, Gherkin Domain Organization & Pre-Implementation PR Review Gate (Completed)
*Depends on Capability 26 affinity documentation (`scripts/sync_version.py`, `validate-mermaid`, `docs/architecture/8_Scenarios_View.md`) and `.github/workflows/ci.yml`.*
- **Capability AC:** *Developers and AI agents can navigate every tracked functional directory via parent-linked `README.md` indexes and purposeful Mermaid diagrams, jump inside any non-trivial active Markdown document (`>= 80` lines or `>= 4` headings) via a Table of Contents, reach official 3rd-party product homepages from first-mention hyperlinks, trace every Capability and Feature directly to domain-organized Gherkin `.feature` files and 1:1 `pytest-bdd` step definitions protected by CI guardrails, and review/approve all architecture, spec, plan, and Gherkin test design artifacts via a dedicated Docs-Only GitHub PR before Stage D implementation begins.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **29.1** | **Folder `README.md` Hierarchy, TOCs & Third-Party Product Hyperlinks (`scripts/verify_docs_integrity.py`)** | Generates parent-linked `README.md` indexes (with purposeful Mermaid diagrams on architectural hubs) across all tracked non-archive functional folders plus `docs/archive/README.md`, adds `## Table of Contents` to all active Markdown docs (`>= 80` lines or `>= 4` headings), and enforces first-mention homepage hyperlinks for registered 3rd-party products. | [tests/features/packaging_ci/docs_navigation_and_toc_gate.feature](../../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature) | 34 | 2 | **17.00** | Completed (`feat/cap29-docs-nav-gherkin-review-gate`) |
| **29.2** | **Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails (`tests/features/`, `tests/step_defs/`)** | Organizes all `.feature` files and `tests/step_defs/` into 9 canonical domain subfolders using `<snake_case>.feature` and strict 1:1 `test_<snake_case>.py` parity (splitting 4 multi-feature step files, normalizing `tests/e2e/gui/` filenames, supporting `conftest.py` per domain), and enforces zero root-level test files plus `Planned`-aware binding checks in `scripts/validate_all.sh` and `.github/workflows/ci.yml`. | [tests/features/packaging_ci/gherkin_domain_organization_guard.feature](../../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) | 38 | 3 | **12.67** | Completed (`feat/cap29-docs-nav-gherkin-review-gate`) |
| **29.3** | **Capability-to-Feature-to-Gherkin Traceability Atlas & Verification (`8_Scenarios_View.md`)** | Links every Capability (0–29) and Feature AC directly to its domain `.feature` file(s), `Scenario:` titles, and `test_*.py` / E2E runners via `8_Scenarios_View.md` and `tests/features/README.md` (+ per-domain `README.md` Mermaid diagrams), verified automatically in `scripts/validate_all.sh` and `.github/workflows/ci.yml`. | [tests/features/packaging_ci/requirements_gherkin_traceability.feature](../../../tests/features/packaging_ci/requirements_gherkin_traceability.feature) | 32 | 2 | **16.00** | Completed (`feat/cap29-docs-nav-gherkin-review-gate`) |
| **29.4** | **Pre-Implementation Docs-Only GitHub PR Review Gate (`AGENTS.md`, `.github/workflows/ci.yml`)** | Updates repo `AGENTS.md` (and global `~/.config/opencode/AGENTS.md` + workflow skills upon merge) to mandate a dedicated Docs-Only Review PR (`docs/<slug>-review` → `master`) at the end of Stage C containing specs, ADRs, C4+4+1 diagrams, planned `.feature` files, and plans, halting Stage D coding until manual GitHub PR approval and merge (exempting small `fix/<slug>` bugfixes). | [tests/features/packaging_ci/docs_pr_review_gate_workflow.feature](../../../tests/features/packaging_ci/docs_pr_review_gate_workflow.feature) | 35 | 2 | **17.50** | Completed (`feat/cap29-docs-nav-gherkin-review-gate`) |

#### Gherkin Traceability Matrix
- **Feature 29.1: Folder `README.md` Hierarchy, TOCs & Third-Party Product Hyperlinks**
  - **File:** [tests/features/packaging_ci/docs_navigation_and_toc_gate.feature](../../../tests/features/packaging_ci/docs_navigation_and_toc_gate.feature) (`Feature: 29.1 Folder README Hierarchy, Table of Contents & Third-Party Product Hyperlinks`)
    - `Scenario: Every tracked functional directory has a README.md linked from its parent README`
    - `Scenario: Every non-trivial active Markdown document includes a Table of Contents`
    - `Scenario: First mentions of registered third-party products hyperlink to official homepages`
    - `Scenario: Verification script fails cleanly when a folder README, TOC, or relative link is missing`
- **Feature 29.2: Gherkin Feature & Step-Definition Domain Reorganization & Drift Guardrails**
  - **File:** [tests/features/packaging_ci/gherkin_domain_organization_guard.feature](../../../tests/features/packaging_ci/gherkin_domain_organization_guard.feature) (`Feature: 29.2 Gherkin Domain Organization & Structural Drift Guardrails`)
    - `Scenario: All Gherkin feature files and step definitions reside in approved domain subfolders with canonical names`
    - `Scenario: Every non-E2E domain feature file has a strict 1-to-1 step definition module without cross-file test imports`
    - `Scenario: Adding or deleting a test file without updating traceability or placing files at root fails CI guardrails`
    - `Scenario: Planned WSJF feature files pass Docs-Only Review PR checks before step definitions exist`
- **Feature 29.3: Capability-to-Feature-to-Gherkin Traceability Atlas & Verification**
  - **File:** [tests/features/packaging_ci/requirements_gherkin_traceability.feature](../../../tests/features/packaging_ci/requirements_gherkin_traceability.feature) (`Feature: 29.3 Capability, Feature & Gherkin Traceability Verification`)
    - `Scenario: Every Capability and Feature in active and archived WSJF ADRs maps to documented Gherkin feature files`
    - `Scenario: Traceability diagrams in Scenarios View and tests/features/README.md validate with validate-mermaid`
    - `Scenario: Removing or renaming a mapped feature file without updating traceability fails verification`
- **Feature 29.4: Pre-Implementation Docs-Only GitHub PR Review Gate**
  - **File:** [tests/features/packaging_ci/docs_pr_review_gate_workflow.feature](../../../tests/features/packaging_ci/docs_pr_review_gate_workflow.feature) (`Feature: 29.4 Pre-Implementation Docs-Only GitHub PR Review Gate`)
    - `Scenario: Stage C workflow documentation mandates a Docs-Only Review PR before Stage D implementation`
    - `Scenario: Docs-Only Review PR artifact bundle passes offline CI doc, TOC, Mermaid, and Planned-feature checks`
    - `Scenario: Small fix branches without architecture or new feature additions are exempt from Docs-Only PR gating`


---

### Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (v3.5.0 Completed)
*Depends on Capability 1 [Playwright](https://playwright.dev) gateway, Capability 3 `TrayScheduler`, Capability 9–13 deduplication/hash state, and Capability 26 production GUI gateway wiring.*
- **Capability AC:** *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via Playwright with Tray and Webhook notifications.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **27.1** | **Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py), [watchlist_monitor.py](../../../src/notebookbridge/services/watchlist_monitor.py), [watchlist_store.py](../../../src/notebookbridge/adapters/watchlist_store.py))** | Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI. | [source_watchlist_change_detection.feature](../../../tests/features/sources_discovery/source_watchlist_change_detection.feature) | 38 | 2 | **19.00** | Completed (`feat/cap27-watchlist-diff-summarization`) |
| **27.2** | **Content Diff Analyzer & Delta Digest Packaging ([diff_analyzer.py](../../../src/notebookbridge/services/diff_analyzer.py))** | Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused "What's New" delta `ConsolidatedSource` bundles for NotebookLM and local [Obsidian](https://obsidian.md) archives. | [content_diff_delta_packaging.feature](../../../tests/features/processing_targets/content_diff_delta_packaging.feature) | 36 | 2 | **18.00** | Completed (`feat/cap27-watchlist-diff-summarization`) |
| **27.3** | **NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py))** | Extends `NotebookLMGateway` via `SummarizationGatewayProtocol` and `PlaywrightNotebookLMGateway.summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown "What's New" summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI. | [notebooklm_change_summarization.feature](../../../tests/features/processing_targets/notebooklm_change_summarization.feature) | 36 | 3 | **12.00** | Completed (`feat/cap27-watchlist-diff-summarization`) |

#### Gherkin Traceability Matrix
- **Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py), [watchlist_monitor.py](../../../src/notebookbridge/services/watchlist_monitor.py))**
  - **File:** [tests/features/sources_discovery/source_watchlist_change_detection.feature](../../../tests/features/sources_discovery/source_watchlist_change_detection.feature) (`Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine`)
    - `Scenario: Registering monitored sources with polling schedule in persistent watchlist`
    - `Scenario: Detecting modified content at an existing URL instead of skipping as duplicate`
    - `Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks`
    - `Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources`
- **Feature 27.2: Content Diff Analyzer & Delta Digest Packaging ([diff_analyzer.py](../../../src/notebookbridge/services/diff_analyzer.py))**
  - **File:** [tests/features/processing_targets/content_diff_delta_packaging.feature](../../../tests/features/processing_targets/content_diff_delta_packaging.feature) (`Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging`)
    - `Scenario: Computing structured added, modified, and removed section diffs for updated sources`
    - `Scenario: Packaging detected changes into a focused What's New delta bundle`
    - `Scenario: Reporting zero changes when monitored sources match prior baseline`
- **Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** [tests/features/processing_targets/notebooklm_change_summarization.feature](../../../tests/features/processing_targets/notebooklm_change_summarization.feature) (`Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts`)
    - `Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway`
    - `Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail`
    - `Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications`
    - `Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI`


---

### Capability 30: Logical Idempotency, Version Replacement, Mutation Compaction, Cross-OS Resilience & Tech Debt Hardening (v3.6.0 Completed)
*Depends on Cap 0–29. Promoted `TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022` from [tech-debt-register.md](../../backlog/tech-debt-register.md).*
- **Capability AC:** *Users avoid redundant uploads on whitespace-only edits via `Logical Content Hash` tracking, automatically replace older versions of non-periodic documents while preserving every annual/quarterly report, keep notebook sources compacted and bin-packed whenever any source is added, updated, or deleted, run reliably on Windows and WSL/headless Linux, and rely on hardened HTML/DOCX parsers, zero-PII wizards, condition-based `TrayScheduler` waits, and full `StateEntry.url` persistence.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **30.1** | **Logical Idempotency, Versioned Replacement & `StateEntry.url` Persistence (`TD-022`)** | Computes case-sensitive, code-fence-safe `logical_hash`, persists `logical_hash` and `url` in `state.json`, replaces older versions locally & remotely, and strictly exempts annual/quarterly/monthly/weekly/daily reports. | [logical_idempotency_and_versioning.feature](../../../tests/features/core_domain/logical_idempotency_and_versioning.feature) | 40 | 3 | **13.33** | Completed (`feat/cap30-wave1` / `v3.6.0`) |
| **30.2** | **Mutation-Triggered Source Compaction, Capacity Re-Packing & Metrics** | Compacts and re-packs under-capacity `ConsolidatedSource` bundles on every source add/update/delete, prunes obsolete remote bundles after verified upload, and reports before/after + per-source size & capacity metrics. | [mutation_triggered_compaction.feature](../../../tests/features/processing_targets/mutation_triggered_compaction.feature) | 38 | 3 | **12.67** | Completed (`feat/cap30-wave1` / `v3.6.0`) |
| **30.3** | **Cross-Platform, WSL & Windows Resilience Hardening** | Resolves OS-native Playwright profiles, falls back to `gui --web` on WSL/headless displays, kills Windows child process trees on timeout, auto-discovers Windows [Tesseract](https://github.com/tesseract-ocr/tesseract), and normalizes cross-OS `SourceID` paths. | [cross_os_wsl_hardening.feature](../../../tests/features/security_resilience/cross_os_wsl_hardening.feature) | 39 | 3 | **13.00** | Completed (`feat/cap30-wave1` / `v3.6.0`) |
| **30.4** | **Extractor, Zero-PII Wizard & `TrayScheduler` Hardening (`TD-001`, `TD-002`, `TD-003`, `TD-021`)** | Adds [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) fallback on empty HTML clean (`TD-001`), returns `(text, "")` for DOCX body text (`TD-002`), scrubs `secondary_email` (`TD-003`), and converts `TrayScheduler` polling to `Event.wait` (`TD-021`). | [tech_debt_extractor_wizard_tray_fixes.feature](../../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature) | 34 | 2 | **17.00** | Completed (`feat/cap30-wave1` / `v3.6.0`) |

#### Gherkin Traceability Matrix
- **Feature 30.1:** [logical_idempotency_and_versioning.feature](../../../tests/features/core_domain/logical_idempotency_and_versioning.feature)
  - `Scenario: Skipping re-upload when only whitespace or line endings change`
  - `Scenario: Preserving semantic differences inside fenced code blocks and case changes`
  - `Scenario: Replacing an older versioned document locally and remotely when a newer version arrives`
  - `Scenario: Preserving annual, quarterly, monthly, weekly, and daily reports without cross-period version replacement`
  - `Scenario: Persisting StateEntry url and backfilling logical_hash across state.json round-trips`
- **Feature 30.2:** [mutation_triggered_compaction.feature](../../../tests/features/processing_targets/mutation_triggered_compaction.feature)
  - `Scenario: Compacting and combining a newly added source into an existing under-capacity bundle`
  - `Scenario: Re-compacting and re-packing remaining sources after version replacement or deletion`
  - `Scenario: Preserving existing remote bundles if compacted replacement upload fails`
- **Feature 30.3:** [cross_os_wsl_hardening.feature](../../../tests/features/security_resilience/cross_os_wsl_hardening.feature)
  - `Scenario: Selecting OS-native Playwright profile directories with legacy fallback`
  - `Scenario: Falling back to web GUI mode automatically on WSL or headless displays`
  - `Scenario: Terminating child process trees on Windows subprocess timeout`
  - `Scenario: Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths`
- **Feature 30.4:** [tech_debt_extractor_wizard_tray_fixes.feature](../../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature)
  - `Scenario: HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty`
  - `Scenario: DOCX body paragraphs preceding headings do not populate first_heading metadata`
  - `Scenario: Zero-PII wizard config generation explicitly scrubs secondary_email`
  - `Scenario: TrayScheduler waits on condition Event with pause awareness instead of polling sleep`

---

### Capability 31: Live NotebookLM Workspace Sync, GUI Parity, User-First Quick Start Docs & LLOC Telemetry (v3.7.0 Completed)
*Depends on Cap 30.*
- **Capability AC:** *Human users can browse all existing [Google NotebookLM](https://notebooklm.google.com) notebooks directly in the [Flet](https://flet.dev) GUI, target an individual notebook for updates/compaction or merge multiple notebooks into a new compacted notebook safely, access all CLI-equivalent workflows plus Quick Ingest and Diff Preview in the GUI, onboard effortlessly via a user-first [README.md](../../../README.md) and platform GUI/CLI Quick Start guides, and track Python LLOC separately for source and tests.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **31.1** | **Live NotebookLM Discovery, Single-Target Update, Merge & Metrics** | Implements `list_notebooks()` and `list_sources()` in [Playwright](https://playwright.dev) gateway, supports single-notebook update/compaction (preserving unextractable media/PDFs), merges multiple notebooks collision-safely, and displays CLI/GUI before/after + per-source size/capacity metrics. | [live_notebooklm_sync_and_merge.feature](../../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature) | 40 | 3 | **13.33** | Completed (`feat/cap31-wave2` / `v3.7.0`) |
| **31.2** | **CLI-to-GUI Parity, Quick Ingest & Dry-Run Diff Preview** | Adds GUI controls for JSON `--source-file` consolidate, per-entry `watch` CRUD, `sync-state` upsert, `auth` timeout/headless options, shared active-notebook context, Quick Ingest banner, Diff Preview, and 1-click re-auth. | [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature) | 36 | 3 | **12.00** | Completed (`feat/cap31-wave2` / `v3.7.0`) |
| **31.3** | **User-First `README.md`, GUI/CLI Quick Starts & LLOC Telemetry** | Rewrites [README.md](../../../README.md) for new users with emphasized GUI Quick Start link (`docs/QUICKSTART_GUI.md`), separates CLI onboarding (`docs/QUICKSTART_CLI.md`), and adds `scripts/measure_lloc.py` updating [6_Development_View.md](../../architecture/6_Development_View.md). | [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature) | 32 | 2 | **16.00** | Completed (`feat/cap31-wave2` / `v3.7.0`) |
| **31.4** | **Cross-Platform OS Background Scheduling & GUI Schedule Controls** | Installs/removes marker-scoped `crontab` (Linux), `launchd` plist (macOS), or `schtasks` (Windows) jobs via `watch` CLI and a non-technical GUI schedule toggle/frequency picker. | [os_scheduled_background_sync.feature](../../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature) | 35 | 2 | **17.50** | Completed (`feat/cap31-wave2` / `v3.7.0`) |

#### Gherkin Traceability Matrix
- **Feature 31.1:** [live_notebooklm_sync_and_merge.feature](../../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature)
  - `Scenario: Refreshing and listing all existing NotebookLM notebooks in the GUI`
  - `Scenario: Targeting a single existing notebook for source additions and compaction with metrics feedback`
  - `Scenario: Merging multiple selected notebooks with compaction into a unique new notebook`
  - `Scenario: Preserving unextractable remote sources untouched during live compaction`
- **Feature 31.2:** [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature)
  - `Scenario: Importing JSON source-file payloads and upserting state entries directly in the GUI`
  - `Scenario: Managing individual watchlist entries and auth timeout settings in the GUI`
  - `Scenario: Running Quick Ingest with shared active-notebook context and dry-run diff preview`
- **Feature 31.3:** [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature)
  - `Scenario: Measuring Python LLOC separately for source, tests, and scripts ignoring whitespace and docstrings`
  - `Scenario: Verifying user-first README, GUI Quick Start, CLI Quick Start, and LLOC metrics integrity`
- **Feature 31.4:** [os_scheduled_background_sync.feature](../../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature)
  - `Scenario: Installing and uninstalling a non-destructive Linux crontab schedule via CLI`
  - `Scenario: Scheduling background sync from the GUI without manual crontab syntax`
  - `Scenario: Generating OS-native schedules on Windows schtasks, macOS launchd, and WSL`

---

### Capability 32: Use-Case-Driven Standalone Desktop GUI, Just-In-Time Setup & Full CLI Parity (v3.8.0 Completed)
*Depends on Cap 31.*
- **Capability AC:** *End users launch NotebookBridge as a standalone native desktop window (`flet-desktop`, outside any browser), navigate 3 plain-English **Primary Use Cases** (`UC-1 Import, Process & Export`, `UC-2 Compact a Notebook`, `UC-3 Merge Notebooks`) from a persistent sidebar (with `Audio Studio` removed and internal operations separated into `Settings & Tools`), complete minimal global `config.json` setup (no upfront email) + Just-In-Time prompts with warnings and bookmark checklists, and verify every variation via CLI parity, diagrammed docs, and Tier 1 full-flow E2E BDD suites across 3 Stage D waves.* *(Tag: `feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **32.1** | **Standalone `flet-desktop` Window & GUI `Audio Studio` Removal** | `notebookbridge-gui` opens a native desktop window by default (`--web` fallback for headless/CI); `Audio Studio` is removed from GUI while media ingestion remains in `UC-1`. | [standalone_flet_desktop_launch.feature](../../../tests/features/packaging_ci/standalone_flet_desktop_launch.feature) | 21 | 2 | **10.50** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |
| **32.2** | **3-Use-Case Sidebar, Per-Notebook Disk Isolation, Unified Status Bar & `Settings & Tools` Menu** | Persistent desktop sidebar exposes `UC-1`–`UC-3` + profile badge; `Settings & Tools` houses Setup, Activity/Metrics, and Diagnostics; `notebooks/<slug>/` + scoped `state.json` isolate notebooks; `UC-2` supports confirmed in-place vs. new-notebook compaction with unextractable warnings. | [use_case_gui_shell_layout.feature](../../../tests/features/setup_presets/use_case_gui_shell_layout.feature) | 24 | 3 | **8.00** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |
| **32.3** | **Minimal `config.json` + JIT Setup, Delete/Recreate, Incomplete Warnings, Tooltips & Bookmark Checklist** | First-run prompts minimal `config.json` setup (blank Profile Name, no mandatory email); specialized fields prompt JIT; incomplete exit warns; tooltips + bookmark Select All/item checklist added. | [jit_setup_wizard_and_bookmarks.feature](../../../tests/features/setup_presets/jit_setup_wizard_and_bookmarks.feature) | 23 | 3 | **7.67** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |
| **32.4** | **CLI Use-Case Parity (`setup`, `recommend`, `merge`, `backup`, `consolidate` chaining)** | Every use case works via standalone CLI verbs (`setup`, `recommend`, `merge`, `backup`) and chained `consolidate` flags (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`). | [cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature) | 18 | 3 | **6.00** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |
| **32.5** | **High-Level `README.md` + Separate GUI & CLI Use-Case Guides with [Mermaid](https://mermaid.js.org) Diagrams** | Root `README.md` stays high-level linking to `docs/`; separate GUI (`USE_CASES_GUI.md`) and CLI (`USE_CASES_CLI.md`) guides with Mermaid diagrams cross-link with [USE_CASE_TRACEABILITY.md](../../USE_CASE_TRACEABILITY.md) and GUI `[? Guide]` buttons. | [use_case_docs_and_diagrams.feature](../../../tests/features/packaging_ci/use_case_docs_and_diagrams.feature) | 15 | 2 | **7.50** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |
| **32.6** | **Tier 1 Full-Flow Per-Use-Case E2E Suites & Legacy GUI Test Migration** | Single canonical E2E `.feature` per use case + `Settings & Tools` runs full start-to-finish journeys; legacy 6-workspace GUI tests migrate cleanly. | [uc_import_process_export_e2e.feature](../../../tests/features/e2e/uc_import_process_export_e2e.feature), [uc_compact_notebook_e2e.feature](../../../tests/features/e2e/uc_compact_notebook_e2e.feature), [uc_merge_notebooks_e2e.feature](../../../tests/features/e2e/uc_merge_notebooks_e2e.feature), [uc_settings_tools_e2e.feature](../../../tests/features/e2e/uc_settings_tools_e2e.feature) | 20 | 3 | **6.67** | Completed (`feat/cap32-use-case-gui-cli` @ `48a19dc` / `v3.8.0`) |

#### Gherkin Traceability Matrix
- **Feature 32.1:** [standalone_flet_desktop_launch.feature](../../../tests/features/packaging_ci/standalone_flet_desktop_launch.feature)
  - `Scenario: Launch standalone native desktop window when display is available and flet-desktop is installed`
  - `Scenario: Bundle flet_desktop assets in PyInstaller and verify native window startup smoke on Windows and X11 Linux`
  - `Scenario: Sanitize notebooks/<slug>/ paths across Windows and POSIX`
  - `Scenario: Fall back to web mode only on headless environments or explicit --web flag`
  - `Scenario: Remove Audio Studio from GUI navigation while keeping media ingestion in Import, Process and Export`
- **Feature 32.2:** [use_case_gui_shell_layout.feature](../../../tests/features/setup_presets/use_case_gui_shell_layout.feature)
  - `Scenario: Display three primary use cases in persistent sidebar separated from Settings and Tools menu`
  - `Scenario: Replace nested tabs and scattered status text with progressive cards and unified status bar`
  - `Scenario: Support confirmed in-place replacement or new-notebook compaction with unextractable warnings`
- **Feature 32.3:** [jit_setup_wizard_and_bookmarks.feature](../../../tests/features/setup_presets/jit_setup_wizard_and_bookmarks.feature)
  - `Scenario: Step through minimal config.json setup without mandatory email and blank default Profile Name`
  - `Scenario: Warn user about impact before completing or leaving setup prematurely`
  - `Scenario: Prompt specialized settings Just-In-Time and support non-destructive Delete and Recreate Setup`
  - `Scenario: Import browser bookmarks with Select All, Deselect All, and per-item checklist preview`
  - `Scenario: Display plain-English labels, tooltips, and collapsed Advanced Team Sharing controls`
- **Feature 32.4:** [cli_use_case_parity.feature](../../../tests/features/core_domain/cli_use_case_parity.feature)
  - `Scenario: Initialize, inspect, reset, and configure zero-PII setup via notebookbridge setup`
  - `Scenario: Chain consolidate destination flags and run recommend, merge, and backup CLI commands`
  - `Scenario: Safely handle malformed config, non-UTF-8 input files, traversal paths, and non-ASCII recommend output`
- **Feature 32.5:** [use_case_docs_and_diagrams.feature](../../../tests/features/packaging_ci/use_case_docs_and_diagrams.feature)
  - `Scenario: Separate GUI and CLI use-case guides include Mermaid flow diagrams and parameter sequences`
  - `Scenario: Traceability matrix and relationship diagram map every Capability to driving use cases`
- **Feature 32.6:**
  - [uc_import_process_export_e2e.feature](../../../tests/features/e2e/uc_import_process_export_e2e.feature): 100% resource accounting + per-notebook disk isolation (`Notebook A` vs `Notebook B`); files/URLs -> [Google NotebookLM](https://notebooklm.google.com); bookmarks -> disk only; cloud/YouTube/podcasts -> [Obsidian](https://obsidian.md); Discover Similar -> multi-target; IMAP JIT -> [AnythingLLM](https://anythingllm.com); aggregate 1+ notebooks + files; Step 3 auth JIT; OS-scheduled auto-update.
  - [uc_compact_notebook_e2e.feature](../../../tests/features/e2e/uc_compact_notebook_e2e.feature): dry-run preview; confirmed in-place replacement with backup; create new compacted notebook with unextractable warning; content loss guardrail block.
  - [uc_merge_notebooks_e2e.feature](../../../tests/features/e2e/uc_merge_notebooks_e2e.feature): merge into new notebook; overwrite confirmation on existing destination; merge + Obsidian/cloud export.
  - [uc_settings_tools_e2e.feature](../../../tests/features/e2e/uc_settings_tools_e2e.feature): standalone launch + incomplete setup prompt; minimal `config.json` setup without email; premature exit warning; profile badge switch & non-destructive Delete/Recreate; activity/health/bug report menu; headless/`--web` fallback.

---

### Capability 33: Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger (v3.9.0 Completed)
*Depends on Cap 32.*
- **Capability AC:** *Users filter/sort uncompacted local sources by rich metadata, push subsets to multiple [Google NotebookLM](https://notebooklm.google.com) notebooks with export-time compaction, create missing destinations inline, and selectively remove remote sources or delete local files with full provenance mapping.* *(Tag: `feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **33.4** JIT Destination Picker & Inline Creation | Prompt export destinations JIT and create missing targets inline | [jit_destination_creation.feature](../../../tests/features/setup_presets/jit_destination_creation.feature) | 21 | 2 | **10.50** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 2 | **33.2** Multi-Notebook Compaction & Sync Ledger | Compact per NotebookLM target and record bipartite ledger | [multi_notebook_sync_ledger.feature](../../../tests/features/processing_targets/multi_notebook_sync_ledger.feature) | 27 | 3 | **9.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 3 | **33.1** Source Library & Metadata Filtering/Sorting | List, filter, and sort local sources by timestamps, location, and type | [source_library_metadata.feature](../../../tests/features/sources_discovery/source_library_metadata.feature) | 24 | 3 | **8.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 4 | **33.3** Selective Remote Pruning & Safe Local Deletion | Remove from NotebookLM (re-packing bundles) or delete locally safely | [selective_source_pruning.feature](../../../tests/features/processing_targets/selective_source_pruning.feature) | 24 | 3 | **8.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |

#### Gherkin Traceability Matrix
- **Feature 33.1:** [source_library_metadata.feature](../../../tests/features/sources_discovery/source_library_metadata.feature) (`Source Library Metadata Filtering and Sorting`)
  - `Scenario: Filter local sources by original timestamp range, processed timestamp range, location, and content type`
  - `Scenario: Sort matching source subset by metadata columns and reuse items linked to other notebooks`
- **Feature 33.2:** [multi_notebook_sync_ledger.feature](../../../tests/features/processing_targets/multi_notebook_sync_ledger.feature) (`Multi-Notebook Compaction and Sync Mapping Ledger`)
  - `Scenario: Keep local disk sources uncompacted while packing bundles per NotebookLM target on sync`
  - `Scenario: Update multiple NotebookLM notebooks from one subset and record bipartite ledger mappings`
- **Feature 33.3:** [selective_source_pruning.feature](../../../tests/features/processing_targets/selective_source_pruning.feature) (`Selective Remote Removal and Safe Local Deletion`)
  - `Scenario: Remove a source subset from one NotebookLM notebook and immediately re-pack affected composite bundles`
  - `Scenario: Delete local sources with linked-notebook warning and opt-in remote removal checkbox`
- **Feature 33.4:** [jit_destination_creation.feature](../../../tests/features/setup_presets/jit_destination_creation.feature) (`Just-In-Time Destination Selection and Inline Creation`)
  - `Scenario: Create a missing NotebookLM notebook, local/Obsidian folder, workspace, or cloud folder inline during export`

---

### Capability 34: Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics (v3.9.0 Completed)
*Depends on Cap 32–33.*
- **Capability AC:** *Users launch immediately with OS-standard defaults, jargon-free workflows, working vertical scroll/Help/Switch Notebook controls, expanded System Health Check, zero-`gh` GitHub Bug Reporting, and a Git-optimal static + builder test corpus.* *(Tag: `feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **34.4** GUI Fixes: Help URI, Scrollbar & Switch Notebook | Valid Help link, main-pane vertical scroll, and idle progress bar | [gui_navigation_scroll_and_help_e2e.feature](../../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature) | 24 | 1 | **24.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 2 | **34.1** Rebrand Update Notebook & Retire Legacy Clutter | Remove `UC`, Quick Ingest, Team Vault/RBAC, and Default Target | [gui_streamlining_and_rebrand.feature](../../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature) | 24 | 2 | **12.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 3 | **34.2** Zero-Blocker `platformdirs` Defaults & JIT Prompts | Auto-init storage paths and prompt missing values only JIT | [zero_blocker_jit_defaults.feature](../../../tests/features/setup_presets/zero_blocker_jit_defaults.feature) | 24 | 2 | **12.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 4 | **34.3** System Health Check & Non-`gh` Bug Report | Full preflight health check + browser/clipboard/zip bug reporter | [consolidated_health_and_bug_report.feature](../../../tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature) | 21 | 2 | **10.50** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 5 | **34.5** Git-Optimal Static & Deterministic Binary Corpus | Commit small text/DOM fixtures; synthesize binary inputs in Python | [git_optimal_test_corpus.feature](../../../tests/features/packaging_ci/git_optimal_test_corpus.feature) | 18 | 2 | **9.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |

#### Gherkin Traceability Matrix
- **Feature 34.1:** [gui_streamlining_and_rebrand.feature](../../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature) (`GUI Workflow Rebrand and Legacy Surface Removal`)
  - `Scenario: Rebrand Import Process and Export to Update Notebook and purge UC labels from GUI`
  - `Scenario: Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI`
- **Feature 34.2:** [zero_blocker_jit_defaults.feature](../../../tests/features/setup_presets/zero_blocker_jit_defaults.feature) (`Zero-Blocker Default Directories and True JIT Prompts`)
  - `Scenario: Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker`
  - `Scenario: Prompt only for the specific missing credential or path at the moment an action needs it`
- **Feature 34.3:** [consolidated_health_and_bug_report.feature](../../../tests/features/monitoring_diagnostics/consolidated_health_and_bug_report.feature) (`System Health Check and Non-gh GitHub Bug Reporting`)
  - `Scenario: System Health Check validates disk, writable paths, Playwright, session, OCR, and network`
  - `Scenario: Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, and opens browser without gh`
- **Feature 34.4:** [gui_navigation_scroll_and_help_e2e.feature](../../../tests/features/e2e/gui_navigation_scroll_and_help_e2e.feature) (`GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix`)
  - `Scenario: Help button opens valid docs URI and anchor, main pane scrolls vertically, and Switch Notebook ends with idle progress`
- **Feature 34.5:** [git_optimal_test_corpus.feature](../../../tests/features/packaging_ci/git_optimal_test_corpus.feature) (`Git-Optimal Multi-Format Test Corpus`)
  - `Scenario: Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots`

---

### Capability 35: Material 3 Visual System, Form Ergonomics & Thread-Safe Views (v3.9.0 Completed)
*Depends on Cap 33–34. Resolved `TD-023`, `TD-027`, `TD-028`, `TD-029`, `TD-030`.*
- **Capability AC:** *Users navigate a 5-destination Material 3 Light/Dark shell with WCAG contrast, keyboard-friendly forms, plain-language feedback, Undo/confirmation safeguards, and thread-safe non-blocking updates.* *(Tag: `feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **35.1** M3 Theme Parity, Hierarchy & 5-Dest Nav | Live System/Light/Dark theme, M3 scale, 5 primary nav items | [gui_theme_and_navigation.feature](../../../tests/features/setup_presets/gui_theme_and_navigation.feature) | 21 | 2 | **10.50** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 2 | **35.2** Form Ergonomics, Plain Copy & Safeguards | Keyboard submit, Undo/confirmations, plain-language copy | [gui_ergonomics_and_copy.feature](../../../tests/features/setup_presets/gui_ergonomics_and_copy.feature) | 21 | 2 | **10.50** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |
| 3 | **35.3** Thread-Safe Updates & Thin View Services | UI-loop marshaling, busy locks, decoupled view services | [gui_async_and_service_boundaries.feature](../../../tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature) | 24 | 3 | **8.00** | Completed (`feat/cap33-35-source-library-ux-m3` @ `1a39f90` / `v3.9.0`) |

#### Gherkin Traceability Matrix
- **Feature 35.1:** [gui_theme_and_navigation.feature](../../../tests/features/setup_presets/gui_theme_and_navigation.feature) (`Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation`)
  - `Scenario: Switch between System, Light, and Dark themes with live WCAG-compliant token parity`
  - `Scenario: Navigate all five primary destinations with clear active indicators and accessible semantic labels`
- **Feature 35.2:** [gui_ergonomics_and_copy.feature](../../../tests/features/setup_presets/gui_ergonomics_and_copy.feature) (`Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards`)
  - `Scenario: Submit forms with Enter, browse Preferences paths, click inline help, and consolidate compaction controls`
  - `Scenario: Guard invalid merges, undo Clear Staged, confirm Reset Preferences, and show plain-language errors`
- **Feature 35.3:** [gui_async_and_service_boundaries.feature](../../../tests/features/monitoring_diagnostics/gui_async_and_service_boundaries.feature) (`Thread-Safe Targeted Updates, Busy States, and Thin View Services`)
  - `Scenario: Dispatch background refreshes, scans, compactions, and merges without worker-thread UI crashes or double-click races`
  - `Scenario: Delegate compaction and merge orchestration from views to headless services with isolated notebook fallbacks`

---

### Capability 36: Target-Agnostic Source Library, Lossless Compaction Verification, Metadata Audit & Real NotebookLM Gateway (v3.10.0 Completed)
*Depends on Cap 33–35. Resolved `TD-032`.*
- **Capability AC:** *Store one shared local Source Library with origin + target-usage metadata, verify lossless bundle round-trips (`uncompact(compact(docs)) == docs`), audit metadata before any target update, and execute real [Google NotebookLM](https://notebooklm.google.com) browser operations.* *(Tag: `feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **36.1** Target-Agnostic Library & Ledger | Retire per-notebook disk dirs; track origin + destination metadata in `sync_ledger.json` | [target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature) | 10 | 2 | **5.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 2 | **36.2** Lossless Compaction & Round-Trip Tests | Assert full content + metadata pre-upload and `uncompact(compact(docs)) == docs` | [lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature) | 10 | 2 | **5.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 3 | **36.3** Pre-Update Metadata Audit Gate | Audit metadata before syncing targets; show mismatches & prompt to fix | [pre_update_metadata_audit.feature](../../../tests/features/processing_targets/pre_update_metadata_audit.feature) | 9 | 2 | **4.50** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 4 | **36.4** Real [Playwright](https://playwright.dev) NotebookLM Gateway | Real browse, create, upload, delete & post-upload remote source verification | [notebooklm_real_gateway.feature](../../../tests/features/processing_targets/notebooklm_real_gateway.feature) | 10 | 3 | **3.30** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |

#### Gherkin Traceability Matrix
- **Feature 36.1:** [target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature) (`Feature 36.1: Target-Agnostic Library & Ledger`)
  - `Scenario: Persist sources into user Library Folder without per-notebook disk folders`
  - `Scenario: Track origin provenance and multi-target usage across NotebookLM, Obsidian, AnythingLLM, and Local RAG`
  - `Scenario: Migrate legacy per-notebook directories to target-agnostic folders on first run`
- **Feature 36.2:** [lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature) (`Feature 36.2: Lossless Compaction & Round-Trip Verification`)
  - `Scenario: Assert compacted bundle preserves all input content and metadata prior to upload`
  - `Scenario: Round-trip compact and uncompact restores original source content and metadata verbatim`
  - `Scenario: Export oversized lossless document without word-join loss and round-trip restore`
- **Feature 36.3:** [pre_update_metadata_audit.feature](../../../tests/features/processing_targets/pre_update_metadata_audit.feature) (`Feature 36.3: Pre-Update Metadata Audit Gate`)
  - `Scenario: Pre-update audit detects stale hashes or target mismatches and offers interactive repair`
  - `Scenario: CLI consolidate and merge enforce blocking metadata audit before target sync`
- **Feature 36.4:** [notebooklm_real_gateway.feature](../../../tests/features/processing_targets/notebooklm_real_gateway.feature) (`Feature 36.4: Real Playwright NotebookLM Gateway`)
  - `Scenario: List, create, upload bundles, and verify remote NotebookLM sources without stub hashes`
  - `Scenario: Execute upload, verification, and deletion flows cleanly against real DOM selectors`

---

### Capability 37: Easy Multi-Provider Auth, Interactive Cloud Drives & Bidirectional Target Pull (v3.10.0 Completed)
*Depends on Cap 36.*
- **Capability AC:** *Connect effortlessly to [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), NotebookLM, [AnythingLLM](https://anythingllm.com), and [Obsidian](https://obsidian.md); browse cloud folders recursively; and pull external sources into the local Source Library.* *(Tag: `feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 5 | **37.1** Easy Unified Connections & Auth | 1-click sign-in, OS cloud folder detection & Connections status panel | [unified_connections_auth.feature](../../../tests/features/setup_presets/unified_connections_auth.feature) | 9 | 2 | **4.50** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 6 | **37.2** Interactive Cloud Drive Browser | Browse Drive, Dropbox & OneDrive files/folders with recursive folder scan | [cloud_drive_browser.feature](../../../tests/features/sources_discovery/cloud_drive_browser.feature) | 9 | 3 | **3.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 7 | **37.3** Bidirectional Target Pull | Populate Source Library from NotebookLM, Obsidian, AnythingLLM & Local RAG | [bidirectional_target_pull.feature](../../../tests/features/sources_discovery/bidirectional_target_pull.feature) | 10 | 3 | **3.30** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |

#### Gherkin Traceability Matrix
- **Feature 37.1:** [unified_connections_auth.feature](../../../tests/features/setup_presets/unified_connections_auth.feature) (`Feature 37.1: Easy Unified Connections & Auth`)
  - `Scenario: Authenticate providers inline or via Settings Connections without developer API setup`
  - `Scenario: Detect OS cloud sync folders, persist session expiry cleanly, and isolate Playwright auth failures`
- **Feature 37.2:** [cloud_drive_browser.feature](../../../tests/features/sources_discovery/cloud_drive_browser.feature) (`Feature 37.2: Interactive Cloud Drive Browser`)
  - `Scenario: Browse Google Drive, Dropbox, or OneDrive and recursively ingest selected folder`
  - `Scenario: Resolve Markdown MIME types deterministically when host OS registry lacks .md mapping`
- **Feature 37.3:** [bidirectional_target_pull.feature](../../../tests/features/sources_discovery/bidirectional_target_pull.feature) (`Feature 37.3: Bidirectional Target Pull`)
  - `Scenario: Pull NotebookLM notebook into Source Library with automatic bundle uncompaction`
  - `Scenario: Pull Obsidian vault, AnythingLLM workspace, or Local RAG collection non-destructively`
  - `Scenario: Round-trip pull and re-push NotebookLM sources created both with and without NotebookBridge`
  - `Scenario: CLI pull surfaces HTTP API failures cleanly with non-zero exit code`
  - `Scenario: Repeated same-day KEEP_BOTH pulls generate unique ledger source IDs`

---

### Capability 38: 3-Screen Wizard GUI, Layout/Scroll Fixes, Error-to-Issue & Documentation Refresh (v3.10.0 Completed)
*Depends on Cap 36–37.*
- **Capability AC:** *Make every GUI workflow effortless and reliable with a 3-screen wizard, editable inputs, live NotebookLM browsing, preview-before-commit, 1-click GitHub issue reporting, real Playwright + screenshot checks, and complete user/target guides.* *(Tag: `feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 8 | **38.1** 3-Screen Wizard & No Active Notebook | Remove Active Notebook default; 3 standalone Back/Next screens + scrollbars | [wizard_navigation_and_scroll.feature](../../../tests/features/e2e/wizard_navigation_and_scroll.feature) | 10 | 2 | **5.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 9 | **38.2** Wrapped Multi-Select & Input Fixes | Fix all grey collapsed inputs, wrap multi-select sources, unify FilePicker & reader | [gui_inputs_and_layout_parity.feature](../../../tests/features/e2e/gui_inputs_and_layout_parity.feature) | 10 | 2 | **5.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 10 | **38.3** Live Browser, Preview & Error Issue | Live NotebookLM picker, Preview & Confirm, Merge cleanup & 1-click Bug Issue | [gui_notebooklm_preview_and_issues.feature](../../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature) | 9 | 2 | **4.50** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |
| 11 | **38.4** Real Playwright E2E & User Guides | Real typing/screenshot Playwright gates + refreshed README, User & Target Guides | [docs_guides_and_real_e2e.feature](../../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature) | 8 | 2 | **4.00** | Completed (`feat/cap36-38-target-library-and-wizard-gui` @ `9d84653` / `v3.10.0`) |

#### Gherkin Traceability Matrix
- **Feature 38.1:** [wizard_navigation_and_scroll.feature](../../../tests/features/e2e/wizard_navigation_and_scroll.feature) (`Navigate 3-screen Add & Sync Sources wizard with Back/Next and visible scrollbars`)
- **Feature 38.2:** [gui_inputs_and_layout_parity.feature](../../../tests/features/e2e/gui_inputs_and_layout_parity.feature) (`Type into Web, Media, IMAP & Source Library fields and pick folders across views`)
- **Feature 38.3:** [gui_notebooklm_preview_and_issues.feature](../../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature) (`Browse NotebookLM, inspect Preview & Confirm with overwrite prompt, and report errors to GitHub` + `Switching selected notebook in Compact a Notebook clears in-place replacement confirmation`)
- **Feature 38.4:** [docs_guides_and_real_e2e.feature](../../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature) (`Verify real-input Playwright screenshots and user/target import-export documentation`)

---

### Capability 39: Fast Installer Packaging, Non-Technical Wizard UX, JIT Transcription Waterfall & Behavioral GUI QA (Implemented)
*Depends on Cap 38.*
- **Capability AC:** *Non-technical users launch the standalone app in ~2–3s without missing-browser errors, gather/preview local, OneDrive, bookmark, URL, media, and connected-app sources through single-select JIT flows with transparent fallback notices, operate all 5 views without stuck modals or jargon, and verify every workflow via click-every-action GUI/CLI parity and visual QA gates.* *(Branch: `feat/cap39-impl`.)*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **39.5** Behavioral GUI/CLI Parity & Visual QA Gate | Click-every-CTA [Playwright](https://playwright.dev) journeys, negative/modal invariants, frozen-binary probe & `1280x720` AI visual audit | [gui_behavioral_parity_and_visual_qa.feature](../../../tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature) | 9 | 2 | **4.50** | Implemented |
| 2 | **39.1** Fast Installer & System-Browser JIT Auth | `--onedir` installers, lazy imports, system Edge/Chrome `channel=` + persistent Chromium cache & unblock docs | [fast_installer_and_system_browser_auth.feature](../../../tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature) | 10 | 3 | **3.33** | Implemented |
| 3 | **39.2** Single-Select Sources, OneDrive & Crawls | Single-select panel, `Select Files`/auto-scan, OneDrive/OCR, hierarchical Depth-0 bookmarks & background `URL` crawls | [wizard_source_gathering_and_crawls.feature](../../../tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature) | 10 | 3 | **3.33** | Implemented |
| 4 | **39.4** Origin-Tree Preview, All-View Polish & Help | Collapsible origin tree + preview pane, unified modals, Step 2 cleanup, 5-view async locks, `(i)` tips & `Help` docs | [gui_staged_tree_and_all_view_polish.feature](../../../tests/features/e2e/gui_staged_tree_and_all_view_polish.feature) | 10 | 3 | **3.33** | Implemented |
| 5 | **39.3** Media Search, Playlists & Transcription Waterfall | Zero-key YouTube/Vimeo/Podcast browse, 1 source/video, description+transcript, Google-preferred waterfall & JIT notices | [media_browse_and_transcription_waterfall.feature](../../../tests/features/audio_studio/media_browse_and_transcription_waterfall.feature) | 9 | 3 | **3.00** | Implemented |

#### Gherkin Traceability Matrix
- **Feature 39.1:** [fast_installer_and_system_browser_auth.feature](../../../tests/features/packaging_ci/fast_installer_and_system_browser_auth.feature)
  - `Scenario: Launch standalone desktop installer package via lazy imports without single-file extraction`
  - `Scenario: Authenticate Google and cloud providers JIT using system Edge or Chrome with persistent Chromium cache fallback`
- **Feature 39.2:** [wizard_source_gathering_and_crawls.feature](../../../tests/features/sources_discovery/wizard_source_gathering_and_crawls.feature)
  - `Scenario: Switch single-select source panels while staging local files, OneDrive placeholders, and OCR PDFs with progress`
  - `Scenario: Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners`
  - `Scenario: Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0`
- **Feature 39.3:** [media_browse_and_transcription_waterfall.feature](../../../tests/features/audio_studio/media_browse_and_transcription_waterfall.feature)
  - `Scenario: Search public YouTube, Vimeo, and Podcast feeds without API keys and expand playlists per video`
  - `Scenario: Unify media description and transcript via Google-preferred waterfall with explicit JIT fallback notice`
- **Feature 39.4:** [gui_staged_tree_and_all_view_polish.feature](../../../tests/features/e2e/gui_staged_tree_and_all_view_polish.feature)
  - `Scenario: Browse origin-grouped staged tree with content preview, reliable modal Done/Cancel/ESC close, and Step 2 multi-bundle reader`
  - `Scenario: Enforce empty/in-flight button guards, JIT notebook picker, plain-English error recovery, and Help/(i) guidance across all 5 views`
- **Feature 39.5:** [gui_behavioral_parity_and_visual_qa.feature](../../../tests/features/e2e/gui_behavioral_parity_and_visual_qa.feature)
  - `Scenario: Verify click-every-CTA GUI journeys, GUI-CLI parity, frozen-binary functional probe, and desktop screenshot layout`

---

### Capability 40: Windows App, Ingestion Fidelity & GUI Hardening (Implemented)
*Depends on Cap 39. UX contract locked in [2026-12-20-cap40-ux-contract.md](../../superpowers/specs/2026-12-20-cap40-ux-contract.md) (`UX APPROVED`).*
- **Capability AC:** *Desktop users open [NotebookBridge](../../../README.md) with zero [Flet](https://flet.dev) `1.1.4` API errors, inspect full extracted content with low-yield PDF raw-upload guidance, recover cleanly from legacy `.doc` and OneDrive placeholders off-thread, sign in via their real default system browser, experience WCAG AA Light/Dark parity and zero static UX AST violations, and verify every finding via Gherkin BDD + [Playwright](https://playwright.dev) E2E gates.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **40.2** Full Source Content, Extraction Fidelity & Low-Yield PDF Guard | Preserve full `"content"` vs `[:280]` preview; NotebookLM-parity extraction for PDF/DOCX/PPTX/XLSX/podcast/video; low-yield PDF warning & raw-PDF/URL passthrough (`#18`) | [cap40_pdf_preview_and_low_yield_guard.feature](../../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature) | 10 | 2 | **5.00** | Implemented (`v3.12.1`) |
| 2 | **40.1** `.doc` Magic-Byte Routing & OneDrive Hydration | OLE2 magic-byte routing + cancellable off-thread OneDrive hydration (`#16`, `NF-01`) | [cap40_doc_and_onedrive_hydration.feature](../../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature) | 9 | 2 | **4.50** | Implemented (`v3.12.1`) |
| 3 | **40.4** Flet `1.1.4` API, Services & AST Gate Zero | Replace removed Flet APIs, `ft.Semantics`, clear all 10 `audit_ux_patterns.py` violations, harden `config.json` & modal stack | [cap40_flet_api_and_service_boundaries.feature](../../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature) | 10 | 3 | **3.33** | Implemented (`v3.12.1`) |
| 4 | **40.3** Windows `UserChoice` Browser & Non-Automated Auth | Detect Windows `UserChoice` `ProgId`, `preferred_browser`, strip Linux sandbox flags, real subprocess sign-in (`#19`) | [cap40_browser_runtime_selection.feature](../../../tests/features/security_resilience/cap40_browser_runtime_selection.feature) | 9 | 3 | **3.00** | Implemented (`v3.12.1`) |
| 5 | **40.5** All-View Hardening, Dark Mode & Live E2E Parity | Migrate ~65+ light tokens to `SemanticPalette`, cross-notebook resets, fix `R8-04`, strict snapshots & Vision Goldfish | [cap40_gui_hardening_and_e2e_parity.feature](../../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature) | 10 | 4 | **2.50** | Implemented (`v3.12.1`) |

#### Gherkin Traceability Matrix
- **40.1** ([cap40_doc_and_onedrive_hydration.feature](../../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature)): `Route legacy OLE2 .doc files away from python-docx by magic bytes`; `Distinguish empty and truncated .docx streams from legacy .doc files`; `Hydrate OneDrive cloud-only placeholders off the UI thread with bounded cancellation`.
- **40.2** ([cap40_pdf_preview_and_low_yield_guard.feature](../../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature)): `Preserve full extracted content separately from 280-character content_preview across all producers`; `Filter collect_documents against selected and removed candidate IDs`; `Trigger per-page OCR fallback and offer raw-PDF passthrough for low-yield PDFs`; `Preserve NotebookLM-parity structure across PDF tables, DOCX notes/lists, PPTX speaker notes, and XLSX comments`; `Extract Podcasting 2.0 transcripts and preserve structured paragraphs and speaker labels in media transcripts`; `Validate cloud storage URLs and mark queued items as unresolved remote refs`.
- **40.3** ([cap40_browser_runtime_selection.feature](../../../tests/features/security_resilience/cap40_browser_runtime_selection.feature)): `Detect Windows UserChoice default HTTPS browser with preferred_browser override`; `Strip Linux-only sandbox launch flags on Windows and macOS`; `Launch non-automated system browser subprocess with single-flight guard and clean cleanup`; `Validate destination preferences and label AnythingLLM API keys accurately`.
- **40.4** ([cap40_flet_api_and_service_boundaries.feature](../../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature)): `Clear all static UX AST violations across src/notebookbridge/gui/`; `Use Flet 1.1.4 compliant Semantics, Container padding, Dialog sizing, Clipboard, UrlLauncher, and SnackBar APIs`; `Harden cold-start config loading, ordered modal stack, status clamping, Help HTML escaping, and update batching`; `Enforce worker-thread UI isolation, atomic cloud backup, safe gh reporting, and reveal path guards`.
- **40.5** ([cap40_gui_hardening_and_e2e_parity.feature](../../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature)): `Enforce cross-notebook destructive checkbox resets and case-insensitive Merge/Create guards`; `Migrate hardcoded light-mode colors to SemanticPalette and re-sync banners on theme toggle`; `Harden Add & Sync Wizard, Source Library, Settings, and Diagnostics interactions`; `Pass stale E2E import fix, strict snapshots, Vision Goldfish rubric, and Tier 1 persistence assertions`.

---

### Capability 41: Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates (Implemented)
*Depends on Cap 40. Catalog in [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md); spec in [2026-12-20-cap41-exhaustive-journey-verification-design.md](../../superpowers/specs/2026-12-20-cap41-exhaustive-journey-verification-design.md).*
- **Capability AC:** *Every GUI Primary Workflow is enumerated under `<WORKFLOW>-<CLASS><N>`, mapped 1:1 to offline `@journey:*` tests enforced by `scripts/verify_journey_coverage.py` (`cp1252`), backed by shared fault fixtures and GUI-CLI parity assertions, reinforced with stateful fuzzing and journey-aware bug reports, and gated in [GitHub Actions](https://github.com/features/actions) with failure evidence bundles and path-filtered strict snapshots.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **41.1** Canonical Catalog & Coverage Gate | `USER_JOURNEYS_GUI.md`, Glossary-aligned `USE_CASE_TRACEABILITY.md`, `verify_journey_coverage.py` (`cp1252`) | [cap41_journey_coverage_gate.feature](../../../tests/features/core_domain/cap41_journey_coverage_gate.feature) | 10 | 2 | **5.00** | Implemented (`v3.12.1`) |
| 2 | **41.2** Fault & Fidelity Golden Corpus + Parity | Deterministic fault + NotebookLM-parity golden fixtures (PDF/DOCX/PPTX/XLSX/podcast/video) + GUI-CLI identical full-content & state assertions | [cap41_fault_fixtures_and_parity_corpus.feature](../../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature) | 9 | 2 | **4.50** | Implemented (`v3.12.1`) |
| 3 | **41.3** Tier 1 `@journey:*` & Regression Backfill | 5-dimension offline Tier 1 click-through across all workflows; backfill `#16`, `#18`, `#19` (split into `41.3a`–`41.3e`) | [cap41_tier1_gui_journeys_and_regressions.feature](../../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Implemented (`v3.12.1`, split `41.3a`–`41.3e`) |
| 4 | **41.4** Tier 2 Matrix, Fuzzing & Issue Context | Fold all `R` triggers into invariant fuzzing + journey-aware `Create GitHub Issue` body | [cap41_tier2_fuzzing_and_issue_context.feature](../../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature) | 8 | 3 | **2.67** | Implemented (`v3.12.1`) |
| 5 | **41.5** CI Evidence, Snapshots & `cp1252` Gate | Upload `trace.zip`/logs on failure, path-filtered strict snapshots, `cp1252` smoke checks | [cap41_ci_evidence_and_snapshot_gate.feature](../../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature) | 8 | 3 | **2.67** | Implemented (`v3.12.1`) |

#### Gherkin Traceability Matrix
- **41.1** ([cap41_journey_coverage_gate.feature](../../../tests/features/core_domain/cap41_journey_coverage_gate.feature)): `Validate canonical journey IDs and 1:1 @journey tag bindings under cp1252`; `Reject missing, duplicate, malformed, or orphaned journey IDs`; `Align USE_CASE_TRACEABILITY.md to Glossary Primary Workflow names`.
- **41.2** ([cap41_fault_fixtures_and_parity_corpus.feature](../../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature)): `Build deterministic fault fixtures for corrupted, empty, non-UTF8, and low-yield inputs`; `Verify NotebookLM-parity extraction fidelity across golden PDF, DOCX, PPTX, XLSX, podcast, and video fixtures`; `Verify identical persisted state between CLI and GUI parity corpus journeys`.
- **41.3** ([cap41_tier1_gui_journeys_and_regressions.feature](../../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature)): `Execute Tier 1 happy, edge, and exception journeys with persisted-state assertions`; `Backfill Issue 16 regression for legacy .doc routing and OneDrive placeholder hydration`; `Backfill Issue 18 regression for full Source Preview and low-yield PDF toggle`; `Backfill Issue 19 regression for Windows Edge browser selection and non-automated sign-in`.
- **41.4** ([cap41_tier2_fuzzing_and_issue_context.feature](../../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature)): `Fold every R regression trigger into the stateful GUI invariant fuzzer`; `Attach redacted journey context to Create GitHub Issue reports`.
- **41.5** ([cap41_ci_evidence_and_snapshot_gate.feature](../../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature)): `Upload Playwright evidence bundles on @pytest.mark.gui_e2e failure in CI`; `Run path-filtered strict GUI snapshot verification on GUI changes`; `Enforce PYTHONIOENCODING=cp1252 on coverage gate and CLI smoke journeys`.

---

### Capability 42: Core Reliability & Performance Hygiene (Implemented)
*Independent P2 tech-debt bundle; spec in [2026-12-20-cap42-core-reliability-performance-hygiene-design.md](../../superpowers/specs/2026-12-20-cap42-core-reliability-performance-hygiene-design.md).*
- **Capability AC:** *Core scraping, bundling, indexing, state coverage, and dashboard paths enforce per-domain crawl delays, respect `max_words_per_bundle` including header/separator overhead (logging oversized docs), keep `10,000+` Markdown workspace refreshes incremental and off-thread, catch dashboard fetch rejections, and hit 80%+ line coverage on `domain/state.py`.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **42.1** Domain State Coverage & Probe Hygiene | Close `domain/state.py` coverage (`78%` -> `80%+`, `TD-004`) and clean up transient dirs in `_probe_writable_paths` (`TD-033`) | [cap42_domain_state_coverage.feature](../../../tests/features/core_domain/cap42_domain_state_coverage.feature) | 6 | 1 | **6.00** | Implemented (`v3.12.1`) |
| 2 | **42.5** Dashboard Emit & Webhook Persistence | Wrap `#emit-event-form` fetch in `try...catch` (`TD-011`) and persist `webhook_url`/`webhook_secret_ref` (`TD-026`) | [cap42_dashboard_emit_error_handling.feature](../../../tests/features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature) | 6 | 1 | **6.00** | Implemented (`v3.12.1`) |
| 3 | **42.2** Bundle Capacity, Warnings & Lossless Wikilinks | Header/separator word overhead, oversize `WARNING` (`TD-009`, `TD-010`), lossless content packing, opt-in `"See ..."` wikilinks (`TD-025`) | [cap42_bundle_capacity_and_warnings.feature](../../../tests/features/processing_targets/cap42_bundle_capacity_and_warnings.feature) | 8 | 2 | **4.00** | Implemented (`v3.12.1`) |
| 4 | **42.3** Ethical Crawl Delay Throttling | Enforce per-domain `policy.get_crawl_delay(url)` via injectable clock/waiter before navigation (`TD-006`, `TD-013`) | [cap42_scraper_crawl_delay_throttling.feature](../../../tests/features/sources_discovery/cap42_scraper_crawl_delay_throttling.feature) | 8 | 2 | **4.00** | Implemented (`v3.12.1`) |
| 5 | **42.4** Incremental Index & Off-Thread GUI | `(st_mtime_ns, st_size)` cache, off-thread GUI refresh fallback, `datetime.fromisoformat` bounds (`TD-037`, `TD-031`) | [cap42_source_library_incremental_index.feature](../../../tests/features/sources_discovery/cap42_source_library_incremental_index.feature) | 9 | 3 | **3.00** | Implemented (`v3.12.1`) |

#### Gherkin Traceability Matrix
- **42.1** ([cap42_domain_state_coverage.feature](../../../tests/features/core_domain/cap42_domain_state_coverage.feature)): `Coerce an existing ContentHash instance without re-hashing`; `Report is_synced as False for an unregistered source identifier`; `Check source membership using the Python in operator`; `Clean up transient directories created by _probe_writable_paths`.
- **42.2** ([cap42_bundle_capacity_and_warnings.feature](../../../tests/features/processing_targets/cap42_bundle_capacity_and_warnings.feature)): `Include formatted entry header and separator word counts when packing bundles`; `Emit a warning log when a single document exceeds max_words_per_bundle`; `Preserve extracted Markdown tables, headings, speaker notes, and transcripts losslessly during bundling`; `Avoid wrapping arbitrary capitalized prose after See in wikilinks by default`.
- **42.3** ([cap42_scraper_crawl_delay_throttling.feature](../../../tests/features/sources_discovery/cap42_scraper_crawl_delay_throttling.feature)): `Wait the remaining crawl delay before consecutive navigations to the same domain`; `Do not delay consecutive navigations across different domains`; `Enforce crawl delay throttling in discover_feeds before navigating`; `Document EthicalCrawlingPolicy parser cache ownership`.
- **42.4** ([cap42_source_library_incremental_index.feature](../../../tests/features/sources_discovery/cap42_source_library_incremental_index.feature)): `Reuse cached SourceLibraryEntry metadata when mtime_ns and size are unchanged`; `Invalidate cached metadata when a file changes and prune deleted files`; `Always dispatch GUI SourceLibraryView refresh off the UI thread`; `Compare ISO-8601 date boundaries using datetime.fromisoformat`.
- **42.5** ([cap42_dashboard_emit_error_handling.feature](../../../tests/features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature)): `Catch fetch rejections in emit-event-form submit handler`; `Persist watchlist webhook_url and secret reference across state reloads`.

---

### Capability 43: Desktop File Explorer & Persisted Two-Tier Scan Cache (Implemented)
*Depends on Cap 42 and PR #29 (`fix/gui-audit-and-export-ux` — extends `tests/fixtures/messy_corpus/`, builds on `v{__version__}` footer, unified `Browse...` menu, and silent metadata auto-fix). Spec in [2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md](../../superpowers/specs/2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md).*
- **Capability AC:** *Desktop users browse large local corpora in a Master-Detail Split Pane [Flet](https://flet.dev) `1.1.4` Explorer backed by an atomic persisted two-tier scan cache (`mtime_ns + size` fast-path + SHA-256 verification), inspect full extracted content and metadata without toggling selection checkboxes, and recover cleanly from same-timestamp overwrites, corrupt caches, and missing symlinks.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **43.1** Persisted Two-Tier Scan Cache | Atomic normalized-path cache `(mtime_ns, size, sha256, metadata, schema_version)`; `force_rescan=True` bypass; corrupt/schema-mismatch fallback; extends `messy_corpus/` | [cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | 9 | 2 | **4.50** | Implemented (`feat/cap43-44`) |
| 2 | **43.2** Desktop File Explorer (Master-Detail Split Pane) | Scrollable left file list with checkboxes decoupled from click-to-preview; `Force Rescan` action; tabbed **Content** / **Metadata** inspector; [Playwright](https://playwright.dev) E2E via stable selectors | [cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature) | 9 | 3 | **3.00** | Implemented (`feat/cap43-44`) |

#### Gherkin Traceability Matrix
- **43.1** ([cap43_two_tier_scan_cache.feature](../../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature)): `Reuse persisted scan cache entry when mtime_ns and size are unchanged`; `Recompute SHA-256 and metadata when force_rescan bypasses same-timestamp overwrite`; `Degrade cleanly to fresh scan on corrupt JSON or mismatched cache schema version`; `Prune deleted files and handle missing symlinks and Unicode filenames safely`; `Persist scan cache atomically across restarts without leaving partial temp files`.
- **43.2** ([cap43_desktop_file_explorer.feature](../../../tests/features/e2e/cap43_desktop_file_explorer.feature)): `Clicking a file row updates Content and Metadata tabs without toggling selection checkbox`; `Toggling selection checkboxes preserves scroll position and active preview inspector`; `Force Rescan refreshes cache status and updates Metadata SHA-256 via UI action`; `Display low-yield PDF warning and full extracted content in the Content inspector tab`.

---

### Capability 44: Windows Signed MSI, Daily Update Checker, macOS Notarization & CI Parity (Implemented)
*Depends on Cap 42 and `fix/ci-stability-and-nav-x1`. Spec in [2026-12-23-cap44-windows-msi-signing-updater-and-ci-design.md](../../superpowers/specs/2026-12-23-cap44-windows-msi-signing-updater-and-ci-design.md).*
- **Capability AC:** *Windows users install and upgrade [NotebookBridge](../../../README.md) via a per-user WiX `.msi` with `MajorUpgrade` signed via SignPath.io Foundation and verified by `signtool verify /pa`, receive daily SHA-256-verified GitHub Releases update checks (`msiexec /passive` after checksum verification), and ship reliably on [GitHub Actions](https://github.com/features/actions) with `macos-15-intel` primary builds, isolated best-effort `arm64`, optional `notarytool` + `stapler`, and workflow parity tests.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **44.3** macOS `notarytool`, Runner Parity & Windows Teardown | Primary `macos-15-intel`, isolated best-effort `macos-latest` (`arm64`), `concurrency` group, optional `notarytool` + `stapler`, YAML parity BDD tests, Windows `taskkill /T /F /PID` E2E teardown | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | 9 | 2 | **4.50** | Implemented (`feat/cap43-44`) |
| 2 | **44.1** Compiled Windows `.msi` + SignPath.io & `signtool` | Per-user WiX `.msi` (`MajorUpgrade`, shortcuts), SignPath.io target, `signtool verify /pa` gate, packaging-only lifecycle test | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | 10 | 3 | **3.33** | Implemented (`feat/cap43-44`) |
| 3 | **44.2** Daily GitHub Releases Update Checker | Injected clock/HTTP daily check, semver compare, SHA-256 verification before `msiexec /i <path> /passive` upgrade | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | 8 | 3 | **2.67** | Implemented (`feat/cap43-44`) |

#### Gherkin Traceability Matrix
- **44.1** ([cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature)): `Generate per-user WiX .wxs manifest with MajorUpgrade and shortcuts`; `Enforce signtool verify /pa gate when signing secrets are configured`; `Skip Authenticode signing gracefully when signing secrets are absent`; `Verify .msi install, upgrade, and uninstall lifecycle in packaging CI`.
- **44.2** ([cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature)): `Detect newer semver release once per day using injected clock and HTTP client`; `Ignore equal or downgrade releases and handle offline or 403 rate-limited responses`; `Reject downloaded installer when SHA-256 checksum mismatches or file is truncated`; `Construct Windows msiexec /passive upgrade command only after SHA-256 verification`.
- **44.3** ([cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature)): `Promote macos-15-intel as primary runner and isolate arm64 macos-latest best-effort job`; `Skip macOS notarytool submission gracefully when Apple credentials are absent`; `Run notarytool submit and stapler staple strictly when release credentials exist`; `Enforce concurrency group and artifact verification invariants across macOS workflows`; `Terminate Windows E2E subprocess tree via taskkill during teardown`.
