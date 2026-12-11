# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Context and Problem Statement
To execute development cleanly during EGM architecture and SuperPowers TDD, system capabilities and features must be prioritized strictly by **Prerequisite Dependency Capabilities** (so foundational components are built before dependent features), and then ranked by **Weighted Shortest Job First (WSJF)** within each capability.

## Requirements Hierarchy Alignment
Following `~/.config/opencode/AGENTS.md`, work is structured in a strict three-tier hierarchy:
- **Capability (Top-Level Phase):** Major functional outcome defining explicit **Capability Acceptance Criteria (AC)**.
- **Feature (Work Toward a Capability):** Cohesive deliverable with explicit **Feature AC** and executable **Gherkin Scenario Title(s)** (`Scenario: ...`).
- **User Story (Story):** Atomic TDD slice verifying the parent Feature's Gherkin scenarios.

## Dependency-First WSJF Formula
$$\text{WSJF} = \frac{\text{Cost of Delay}}{\text{Job Size (Implementation Complexity)}}$$
Where:
- $\text{Cost of Delay} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction / Opportunity Enablement}$
- **Gemini API Token Cost**: **$0.00** (Local execution + web automation; zero token charges on user Google account).

---

## Dependency-First Prioritized Roadmap

### Capability 0: Core Domain Models & Validation (v1.0.0 Completed)
*Must be implemented first to establish core domain contracts, schemas, and pre-flight health gates.*
- **Capability AC:** *Users and system modules can create, validate, and persist core ingestion domain models (notebooks, source documents, consolidated bundles) with zero-PII exposure and ethical crawling compliance.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **0.1** | **Consolidation Service & Idempotent State Store (`state.json`)** | Provides atomic document consolidation and idempotent state persistence to prevent duplicate ingestion. | `Scenario: Idempotent document consolidation and state persistence` | 34 | 3 | **11.33** | Completed (`feat/layer0-1-consolidation-state-store` @ `33f942f`) |
| **0.2** | **Pre-Flight Health & PII Format Validator** | Validates system readiness and sanitizes configuration files to prevent credential leakage. | `Scenario: Pre-flight validation of system environment and PII sanitization` | 26 | 3 | **8.67** | Completed (`feat/layer0-2-preflight-pii-validator` @ `9c3267a`) |
| **0.3** | **Ethical Crawling & Rate Throttling Policy (`robots.txt`)** | Respects remote site robots.txt directives and enforces polite request rate limits. | `Scenario: Enforce robots.txt rules and request throttling` | 21 | 2 | **10.50** | Completed (`feat/layer0-3-ethical-crawling-policy` @ `338ade4`) |

---

### Capability 1: Core Infrastructure & Gateway Engine (v1.0.0 Completed)
*Depends on Capability 0 domain contracts.*
- **Capability AC:** *System reliably executes web automation, Google authentication, and dynamic page scraping with exponential backoff fault tolerance.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **1.1** | **Fault Tolerance, Retries (`tenacity`) & Atomic Checkpoints** | Retries transient network failures automatically and records state checkpoints for recovery. | `Scenario: Retry failed network operations with exponential backoff and resume from checkpoint` | 34 | 3 | **11.33** | Completed (`feat/layer1-1-resilience-checkpoints` @ `e59def0`) |
| **1.2** | **Core Playwright Gateway Adapter (Google Auth & Uploads)** | Automates Google login authentication and source document uploads into NotebookLM. | `Scenario: Authenticate and upload sources into NotebookLM via Playwright` | 39 | 5 | **7.80** | Completed (`feat/layer1-2-playwright-gateway` @ `e86665f`) |
| **1.3** | **Dynamic Web Scraper (JS Rendering & Blog Feed Discovery)** | Renders JavaScript-heavy dynamic websites and auto-discovers embedded blog feed headers. | `Scenario: Scrape dynamic JavaScript web page and discover feed headers` | 26 | 3 | **8.67** | Completed (`feat/layer1-3-dynamic-web-scraper` @ `ab7db7c`) |

---

### Capability 2: Universal Extractors, Parsers & Desktop UX (v1.0.0 Completed)
*Depends on Capability 1 infrastructure.*
- **Capability AC:** *Users can extract content across PDF, Word, Excel, PowerPoint, HTML, OCR images, and email formats via desktop GUI or CLI.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **2.1** | **Multi-Format Parsers (PDF, DOCX, PPTX, XLSX, HTML)** | Extracts clean text content and contextual origin metadata from multi-format files. | `Scenario: Parse multi-format document files into canonical source documents` | 24 | 3 | **8.00** | Completed (`feat/layer2-1-multiformat-parsers` @ `4003a1f`) |
| **2.2** | **Obsidian Vault Compatible Archive Exporter** | Exports local Markdown archives structured with frontmatter and wikilinks for Obsidian compatibility. | `Scenario: Export local markdown archive for Obsidian vault compatibility` | 16 | 2 | **8.00** | Completed (`feat/layer2-2-obsidian-exporter` @ `0f9da35`) |
| **2.3** | **Desktop GUI & First-Run Setup Wizard** | Guides non-technical users through initial pipeline setup and desktop configuration. | `Scenario: First-run desktop setup wizard configuration` | 26 | 5 | **5.20** | Completed (`feat/layer2-3-desktop-gui-setup-wizard` @ `6cc750f`) |
| **2.4** | **GUI Help & Documentation Linker (`docs/USER_GUIDE.md`)** | Connects desktop GUI directly to local user guide documentation and help topics. | `Scenario: Launch user documentation from GUI Help menu` | 13 | 1 | **13.00** | Completed (`feat/layer2-4-gui-help-linker` @ `81b9fda`) |
| **2.5** | **Universal IMAP Adapter (Gmail, AOL, Outlook, Custom)** | Ingests email messages and processes gated registration confirmation links via IMAP. | `Scenario: Retrieve email messages and verify registration links via IMAP` | 16 | 3 | **5.33** | Completed (`feat/layer2-5-universal-imap-adapter` @ `c6ec6e2`) |
| **2.6** | **Bundled Tesseract OCR & OpenCV Engine** | Extracts embedded text from scanned PDF documents and standalone image files. | `Scenario: Perform OCR text extraction on scanned document images` | 21 | 5 | **4.20** | Completed (`feat/layer2-6-tesseract-ocr-adapter` @ `4b088a8`) |

---

### Capability 3: Background Operations, Observability & CI/CD Release (v1.0.0 Completed)
*Depends on Capability 2 adapters & GUI.*
- **Capability AC:** *System provides background scheduled runs, system tray notifications, PII-free diagnostic bundle exporting, and multi-OS binary builds.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **3.1** | **1-Click PII-Free Diagnostic Support Exporter** | Packages sanitized execution logs and system diagnostics into zip files for bug reports. | `Scenario: Export PII-free diagnostic log package` | 13 | 2 | **6.50** | Completed (`feat/layer3-1-pii-free-diagnostics` @ `d73dd82`) |
| **3.2** | **System Tray Background Scheduler** | Runs recurring scheduled syncs in background system tray with OS notification popups. | `Scenario: Execute background scheduled ingestion and send desktop notifications` | 13 | 3 | **4.33** | Completed (`feat/layer3-2-background-scheduler` @ `fdbc1ad`) |
| **3.3** | **PyInstaller & GitHub Actions CI/CD Pipeline** | Automates building native single-file executables across Windows, macOS, and Linux. | `Scenario: Build cross-platform binary distributions via GitHub Actions` | 19 | 5 | **3.80** | Completed (`feat/layer3-3-pyinstaller-ci-cd` @ `c528e81`) |
| **3.4** | **Source Inspector & Sync History Dashboards** | Displays word count statistics, token estimates, and historical sync logs in GUI. | `Scenario: Inspect source document metadata and review sync history` | 10 | 3 | **3.33** | Completed (`feat/layer3-4-source-inspector-dashboard` @ `cd0ad55`) |
| **3.5** | **Optional Cloud Sync & Multi-Account Switcher** | Mirrors local archives to cloud paths and switches between multiple Google account profiles. | `Scenario: Mirror local archive to cloud storage and switch user profiles` | 7 | 3 | **2.33** | Completed (`feat/layer3-5-cloud-sync-multiaccount` @ `081620c`) |

---

### Capability 4: Vector Storage, Semantic Search & Local RAG Pipeline (v1.1.0 Superseded)
*Depends on Capability 0–3 core domain contracts (Superseded in v1.4.0).*
- **Capability AC:** *Provides local document chunking, vector indexing, and RAG context synthesis.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **4.1** | **Recursive Document Chunking & Vector Models (`domain/vector.py`)** | Chunks document payloads and builds vector embedding data structures. | `Scenario: Chunk documents and generate vector embeddings` | 38 | 3 | **12.67** | Completed (`feat/layer4-1-vector-models` @ `c0516ef`) |
| **4.2** | **Local Vector Store & Similarity Search Engine (`services/vector_search.py`)** | Indexes chunk vectors for fast cosine similarity query matches. | `Scenario: Query local vector store for similar document chunks` | 34 | 3 | **11.33** | Completed (`feat/layer4-2-vector-store-search` @ `e86665f`) |
| **4.3** | **Local RAG Context Builder & Synthesis Pipeline (`services/rag_service.py`)** | Assembles top vector matches into grounded synthesis contexts. | `Scenario: Build grounded RAG context for prompt synthesis` | 31 | 3 | **10.33** | Completed (`feat/layer4-3-rag-pipeline` @ `2ef2822`) |

---

### Capability 5: Asynchronous FastAPI Web Dashboard & Real-Time Event Hub (v1.1.0 Completed)
*Depends on Capability 4 vector engine.*
- **Capability AC:** *Exposes asynchronous REST management API, WebSockets real-time status streams, and web dashboard.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **5.1** | **Async FastAPI REST Gateway & Control Router (`web_dashboard.py`)** | Exposes REST API endpoints to trigger ingestion runs and query status. | `Scenario: Trigger ingestion pipeline via FastAPI REST endpoint` | 34 | 3 | **11.33** | Completed (`feat/layer5-1-fastapi-dashboard` @ `a21d99d`) |
| **5.2** | **Real-Time WebSockets Status Stream & Event Hub (`routers/ws.py`)** | Streams real-time pipeline execution progress events over WebSockets. | `Scenario: Stream real-time status updates over WebSocket connection` | 26 | 2 | **13.00** | Completed (`feat/layer5-2-websockets-event-hub` @ `cf2a40d`) |
| **5.3** | **Interactive Web Dashboard UI & System Benchmarks (`benchmarks.py`)** | Renders interactive web UI dashboard and system throughput benchmarks. | `Scenario: Render system performance benchmarks on web dashboard` | 28 | 4 | **7.00** | Completed (`feat/layer5-3-system-benchmarks` @ `59d093c`) |

---

### Capability 6: Disk-Backed Persistent Vector Store & Batch Ingestion (v1.2.0 Superseded)
*Depends on Capability 4 vector models (Superseded in v1.4.0).*
- **Capability AC:** *Stores vector embeddings on disk in SQLite for batch document processing and query caching.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **6.1** | **Disk-Backed SQLite Vector Store (`sqlite_vector_store.py`)** | Persists document vectors to SQLite database tables for offline retrieval. | `Scenario: Save and retrieve vector embeddings in SQLite store` | 36 | 3 | **12.00** | Completed (`feat/layer6-1-sqlite-vector-store` @ `5dd8e8e`) |
| **6.2** | **Vectorized Similarity Computation & Batch Ingestion** | Computes similarity matrices across large document batches efficiently. | `Scenario: Compute batch document similarity matrix` | 33 | 3 | **11.00** | Completed (`feat/layer6-2-batch-ingestion` @ `5dd8e8e`) |

---

### Capability 7: Hardened WebSockets Hub & Real-Time Metrics Gateway (v1.2.0 Completed)
*Depends on Capability 5 WebSockets hub.*
- **Capability AC:** *Delivers high-concurrency WebSocket messaging with real-time system metrics collection.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **7.1** | **Hardened Async Subscriber Event Hub (`hardened_event_hub.py`)** | Manages multiple subscriber connections with automatic subscriber queue cleanup. | `Scenario: Broadcast events to subscriber queue with automatic cleanup` | 30 | 2 | **15.00** | Completed (`feat/layer7-1-hardened-event-hub` @ `f2846f0`) |
| **7.2** | **System Metrics Collector & REST/WS Metrics Router (`routers/metrics.py`)** | Gathers CPU, RAM, and sync rate metrics for REST and WebSocket consumers. | `Scenario: Query system runtime metrics via REST and WebSockets` | 26 | 2 | **13.00** | Completed (`feat/layer7-2-system-metrics-router` @ `e4bc8a1`) |

---

### Capability 8: Infrastructure Resilience & Atomic State Hardening (v1.2.0 Completed)
*Depends on Capability 0 state store and Capability 2 OCR engine.*
- **Capability AC:** *Guarantees atomic file persistence and guards subprocesses against timeouts and hangs.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **8.1** | **Atomic File State Persistence (`atomic_json_state.py`)** | Performs atomic JSON file writes using temporary files and atomic replace actions. | `Scenario: Atomically save JSON state without file corruption` | 32 | 2 | **16.00** | Completed (`feat/layer8-1-atomic-json-state` @ `e2974d8`) |
| **8.2** | **Subprocess Execution Guard with Timeouts (`ocr_engine.py`)** | Enforces timeout guards and terminates hung sub-processes safely. | `Scenario: Terminate hanging subprocess on timeout expiration` | 24 | 2 | **12.00** | Completed (`feat/layer8-2-subprocess-guard` @ `fa367d0`) |

---

### Capability 9: Optimal NotebookLM Ingestion & Source Preparation (v1.3.0 Completed)
*Refocused on core mission: optimal source preparation for NotebookLM.*
- **Capability AC:** *Removes boilerplate web clutter, deduplicates content, and optimizes bundle capacity for NotebookLM.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **9.1** | **Automated Web Boilerplate & Noise Scrubber (`boilerplate_filter.py`)** | Filters headers, navigation bars, cookie banners, and footers from web HTML content. | `Scenario: Strip boilerplate web page noise from extracted HTML` | 36 | 2 | **18.00** | Completed (`feat/layer9-1-boilerplate-filter` @ `b14973f`) |
| **9.2** | **Cross-Run Source Content Deduplication Engine (`deduplication_service.py`)** | Detects duplicate document content across execution runs via payload hashing. | `Scenario: Detect and skip duplicate document payload across ingestion runs` | 32 | 2 | **16.00** | Completed (`feat/layer9-2-deduplication-service` @ `9433cd7`) |
| **9.3** | **Smart Notebook Bundle & Capacity Optimizer (`bundle_optimizer.py`)** | Packages documents into optimal source bundles respecting target NotebookLM word count limits. | `Scenario: Pack source documents into optimal size bundles` | 30 | 2 | **15.00** | Completed (`feat/layer9-3-bundle-optimizer` @ `fca590e`) |

---

### Capability 10: Local Vector DB & RAG Subsystem Removal (v1.4.0 Completed)
*Pruned local LLM/RAG/Vector DB components to focus purely on NotebookLM source ingestion.*
- **Capability AC:** *Purges unused local vector DB and RAG components to optimize core NotebookLM source pipeline.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **10.1** | **Complete Removal of Local Vector DB, Vector Search & RAG Pipeline** | Completely removes legacy vector/RAG code paths and dependencies. | `Scenario: Purge legacy local vector store and RAG dependencies` | 40 | 2 | **20.00** | Completed (`feat/remove-local-vector-rag` @ `58a75b8`) |

---

### Capability 11: NotebookBridge Multi-Target Engine, Non-Tech Desktop UX & Package Matrix (v2.0.0 Completed)
*Extends NotebookBridge with multi-backend targets, non-technical OS installers, unmocked zero-PII live acceptance tests, cloud storage scrapers, and package matrix distribution.*
- **Capability AC:** *Enables multi-target backend providers, installer packages (.msi, .dmg), unmocked live acceptance tests, and cloud scrapers.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **11.1** | **TargetProvider Interface & Auto-Create Notebook Engine** | Extends pipeline to upload sources to NotebookLM, AnythingLLM, and LocalRAG backends. | `Scenario: Auto-create target notebook via TargetProvider interface` | 36 | 2 | **18.00** | Completed (`feat/layer11-1-target-provider-autocreate` @ `8491d6b`) |
| **11.2** | **Unmocked Live Acceptance Test Suite & Zero-PII Config Helper** | Runs unmocked acceptance tests using isolated zero-PII local configs generated from environment variables. | `Scenario: Run unmocked live acceptance tests using zero-PII config helper` | 34 | 2 | **17.00** | Completed (`feat/layer11-2-zero-pii-live-acceptance-tests` @ `5aa2182`) |
| **11.3** | **Multi-Mode Consolidation (`consolidate_only`, `fill_capacity`) & Gmail Sent/Attachment Scraper** | Provides fill_capacity consolidation and scrapes Gmail sent items and email attachments. | `Scenario: Consolidate content in fill_capacity mode with Gmail attachments` | 32 | 2 | **16.00** | Completed (`feat/layer11-3-consolidation-modes-gmail-attachments` @ `64df829`) |
| **11.4** | **Non-Technical Desktop UX: OS Installers (.msi, .dmg), Desktop Icons & Visual Bookmark Wizard** | Packaging native OS desktop installers and visual bookmark ingestion setup wizards. | `Scenario: Build OS installer packages and execute visual bookmark wizard` | 30 | 2 | **15.00** | Completed (`feat/layer11-4-non-tech-desktop-ux-wizard` @ `9b83a6e`) |
| **11.5** | **Cloud Storage Scrapers (Google Drive, OneDrive, Dropbox)** | Scrapes and ingests files directly from cloud storage directory paths. | `Scenario: Scrape and parse document files from cloud storage providers` | 28 | 2 | **14.00** | Completed (`feat/layer11-5-cloud-storage-scrapers` @ `d682399`) |
| **11.6** | **1-Click PII-Scrubbed GitHub Bug Reporter** | Generates pre-filled, PII-sanitized GitHub bug reporting URLs and diagnostic attachments. | `Scenario: Generate PII-scrubbed GitHub issue report` | 26 | 2 | **13.00** | Completed (`feat/layer11-6-one-click-github-bug-reporter` @ `0e66906`) |
| **11.7** | **Package Distribution Matrix (Docker, RPM, DEB, NPM) & SPDX SBOM Generation** | Builds multi-platform packages (Docker, DEB, RPM, NPM) and generates SPDX SBOM metadata. | `Scenario: Generate distribution packages and SPDX SBOM document` | 24 | 2 | **12.00** | Completed (`feat/layer11-7-package-matrix-sbom` @ `639cfd9`) |
| **11.8** | **NotebookBridge Presets Library & Virality Share Engine** | Allows 1-click importing and sharing of pre-configured pipeline template presets. | `Scenario: Export and import preset pipeline templates` | 22 | 2 | **11.00** | Completed (`feat/layer11-8-presets-virality-share-engine` @ `80e95b4`) |

---

### Capability 12: Recursive Scraping, Topic Clustering, Sync Webhooks, RBAC Vault & Pruning (v2.1.0 Completed)
*Extends NotebookBridge with document URL recursive link crawling, semantic topic clustering, multi-target webhooks, client-side encrypted vault sharing, and source pruning with compaction.*
- **Capability AC:** *Provides recursive link crawling, semantic clustering, webhook relays, encrypted team vaults, pruning, and resumable session checkpoints.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **12.1** | **Recursive Document URL Link Scraper & Loop Protection Engine (`recursive_url_crawler.py`)** | Recursively discovers embedded document hyperlinks while detecting infinite URL loops. | `Scenario: Crawl embedded URLs recursively with loop cycle protection` | 38 | 2 | **19.00** | Completed (`feat/layer12-1-recursive-crawler` @ `7cae5ae`) |
| **12.2** | **Semantic Topic Clustering & Auto-Categorization Pipeline (`semantic_clustering.py`)** | Categorizes extracted documents semantically into thematic sub-bundles. | `Scenario: Cluster documents semantically into thematic sub-bundles` | 36 | 2 | **18.00** | Completed (`feat/layer12-2-semantic-clustering` @ `b4c4e2c`) |
| **12.3** | **Bidirectional Multi-Target Sync & Webhook Relay Hub (`webhook_relay.py`)** | Relays consolidation events and payload hashes to external webhook targets (Obsidian, Notion, GitHub). | `Scenario: Relay sync events to external webhook targets` | 32 | 2 | **16.00** | Completed (`feat/layer12-3-webhook-relay` @ `a6e9ea3`) |
| **12.4** | **Encrypted Team Bundle Exporter & RBAC Workspace Vault (`encrypted_vault.py`)** | Encrypts preset bundles and workspace configurations client-side with RBAC support. | `Scenario: Encrypt and decrypt team workspace preset bundle` | 28 | 2 | **14.00** | Completed (`feat/layer12-4-encrypted-vault` @ `5208837`) |
| **12.5** | **Source Pruning & Automatic Bundle Compaction Engine (`pruning_service.py`)** | Filters low-quality documents by metadata/rules and re-compacts remaining source bundles. | `Scenario: Prune low-quality content and compact source bundles` | 30 | 2 | **15.00** | Completed (`feat/layer12-5-source-pruning` @ `8ddb578`) |
| **12.6** | **Resumable Session Checkpoint & Interrupted Run Recovery Engine (`session_recovery.py`)** | Saves atomic processing checkpoints allowing interrupted runs to resume seamlessly. | `Scenario: Save execution checkpoint and resume interrupted run` | 36 | 2 | **18.00** | Completed (`feat/layer12-6-session-recovery` @ `a379fef`) |

---

### Capability 13: Web Resource Discovery & Logical Redundancy Pruning (v2.2.0 Completed)
*Extends NotebookBridge with web search resource candidate discovery, interactive URL checklist UI, near-duplicate document pruning, and paragraph-level redundancy removal.*
- **Capability AC:** *Discovers candidate web sources via web search APIs, presents interactive URL checklist UI, and eliminates paragraph-level redundant content across sources.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **13.1** | **Web Resource Discovery & Interactive Hyperlink Checklist Engine (`web_discovery.py`)** | Queries web search APIs for candidate source URLs and presents interactive checklists. | `Scenario: Discover web resource candidates and render interactive URL checklist` | 38 | 2 | **19.00** | Completed (`feat/layer13-1-web-discovery-redundancy-pruning` @ `4f73abf`) |
| **13.2** | **Logical Redundancy & Paragraph-Level Deduplication Engine (`redundancy_pruning.py`)** | Detects and purges duplicated paragraphs across multiple ingested source documents. | `Scenario: Detect and purge paragraph-level redundant content across documents` | 36 | 2 | **18.00** | Completed (`feat/layer13-1-web-discovery-redundancy-pruning` @ `4f73abf`) |

---

### Capability 14: Audio Overview & Multimodal Studio Generation (v2.3.0 Completed)
*Depends on Capability 1, 9, and 11 source packaging and NotebookLM gateway engine.*
- **Capability AC:** *Users and background processes can programmatically trigger, customize, generate, download, and archive NotebookLM Audio Overviews and podcast studio transcripts with zero-PII source citation lineage and local audio asset backups.*

| Rank | Feature | Feature AC | Gherkin Scenario Title(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **14.1** | **Audio Overview Generation & Custom Host Profile Adapter (`audio_studio.py`)** | Triggers NotebookLM Audio Overview generation with customizable host focus prompts and audio length parameters. | `Scenario: Trigger Audio Overview generation with custom host profile parameters` | 36 | 2 | **18.00** | Completed (`feat/layer14-1-audio-overview-generation` @ `ae1d4d9`) |
| **14.2** | **Multimodal Studio Audio & Transcript Downloader (`audio_downloader.py`)** | Downloads generated audio assets (MP3/WAV) and synchronized transcripts to local archives. | `Scenario: Download generated studio audio and synchronized transcript files` | 32 | 2 | **16.00** | Completed (`feat/layer14-2-multimodal-studio-downloader` @ `fea4590`) |
| **14.3** | **Source Lineage & Citation Verification Graph (`citation_lineage.py`)** | Maps audio/transcript claims back to original ingested source document segments for citation verification. | `Scenario: Verify audio transcript citations against source document lineage graph` | 28 | 2 | **14.00** | Completed (`feat/layer14-3-citation-lineage` @ `2cf9564`) |

## Status
Accepted (Updated for Capabilities 0 through 14 alignment with Domain Taxonomy & Requirements Hierarchy).
