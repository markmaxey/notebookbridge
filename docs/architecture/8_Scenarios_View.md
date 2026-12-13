# 8. +1 Scenarios View

The +1 Scenarios View binds together the Logical, Process, Development, and Physical views through end-to-end user journeys, execution traces, audit metrics, and benchmark performance metrics. It validates that the overall system architecture satisfies functional requirements, performance targets, and operational constraints across Layers 0 to 3.

## 1. Comprehensive System Use-Case Model

```mermaid
flowchart LR
    User["Software Factory Operator"]
    Admin["System Administrator"]
    TargetWeb["External Web Server"]

    subgraph Layer0Cases ["Layer 0 Implemented Use Cases"]
        UC1("Run Pre-flight Environment Health Check")
        UC2("Validate User Registration Profile PII")
        UC3("Consolidate Documents into Capped Bundles")
        UC4("Compute SHA-256 Composite Content Hashes")
        UC5("Inspect & Update Atomic Ingestion State")
        UC6("Check Ethical Crawling Rate Limits")
    end

    subgraph Layer1Cases ["Layer 1 Implemented Use Cases"]
        UC7("Remote NotebookLM Upload & Auth via Playwright")
        UC8("Automated Retries via ResilientExecutionEngine")
        UC9("Headless Dynamic Web Scraping & HTML Cleaning")
    end

    subgraph Layer2Cases ["Layer 2 Implemented Use Cases"]
        UC10("Universal IMAP Code Verification")
        UC11("Multi-Format Extraction (PDF, Docx, Pptx, Xlsx)")
        UC12("Obsidian Markdown Vault Export")
        UC13("Desktop Setup Wizard & Help Linker")
        UC14("Tesseract OCR & Image Preprocessing")
    end

    subgraph Layer3Cases ["Layer 3 Implemented Use Cases"]
        UC15("System Tray Background Sync Scheduler")
        UC16("PII-Free Diagnostic Support Zip Export")
        UC17("Multi-Account Profile Isolation & Cloud Sync")
        UC18("PyInstaller Executable Spec Generation")
    end

    subgraph Layer18Cases ["Capability 18 Planned Use Cases"]
        UC33("Non-technical Visual Setup Wizard & Zero-PII Config UI [Planned]")
        UC34("Live System Tray Status Icons & Indicator Tooltips [Planned]")
    end

    subgraph Layer19Cases ["Capability 19 Planned Use Cases"]
        UC35("Run Synthetic Multi-Format Offline Batch Scale Tests [Planned]")
        UC36("Validate Multi-Backend Gateway Offline REST/WebSocket Contracts [Planned]")
        UC37("Fast HTTP Preflight Session Check & Tray Expiry Warning [Planned]")
        UC38("Execute Opt-In Multi-Source Live Google Canary Probe [Planned]")
    end

    subgraph Layer14Cases ["Capability 14 Use Cases"]
        UC30("Trigger Audio Overview & Host Profile Customization")
        UC31("Download Audio Studio MP3 & Transcript")
        UC32("Verify Citation Lineage Graph")
    end

    subgraph Cap25Cases ["Capability 25 Planned Use Cases"]
        UC39("Navigate 6-Workspace Flet GUI on Desktop and Mobile [Planned]")
        UC40("Run Setup, Bookmarks, Presets, Vault & Multi-Account Flows [Planned]")
        UC41("Ingest Multi-Format, OCR, Web, IMAP, Cloud & Media/STT via GUI [Planned]")
        UC42("Configure Pruning, Clustering, Compaction, Targets & Webhooks [Planned]")
        UC43("Monitor Live Progress, Tray, Extractor, State & Diagnostics + WebDashboard [Planned]")
        UC44("Verify Control-Tree BDD & Playwright Chromium Browser E2E [Planned]")
    end

    User --> UC1
    User --> UC39
    User --> UC40
    User --> UC41
    User --> UC42
    User --> UC43
    Admin --> UC44
    User --> UC2
    User --> UC3
    User --> UC5
    User --> UC7
    User --> UC9
    User --> UC10
    User --> UC11
    User --> UC13
    User --> UC15
    User --> UC17

    Admin --> UC1
    Admin --> UC14
    Admin --> UC16
    Admin --> UC18

    UC6 --> TargetWeb
    UC9 --> TargetWeb
```

---

## 2. End-to-End Execution Trace: Scenario 1 — Pre-flight System Health Check, Desktop GUI Setup Wizard & Profile Validation (Implemented Layer 0-2)

**Context:** The operator executes a pre-flight system health check via CLI or Desktop Setup Wizard to ensure disk space (`>= 1GB`) and user profile PII formatting are valid prior to batch ingestion.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant GUI as Desktop Setup Wizard
    participant CLI as CLI Dispatcher
    participant Val as PreflightValidator
    participant Prof as GatedRegistrationProfile
    participant OS as Operating System

    alt CLI Execution Mode
        Operator->>CLI: notebooklm test-health --path . --min-disk-gb 1.0
        CLI->>Val: PreflightValidator(min_disk_gb=1.0)
        CLI->>Val: check_environment_health(path='.', min_disk_gb=1.0)
        Val->>OS: shutil.disk_usage(resolved_path)
        OS-->>Val: usage metrics (free_bytes, total_bytes)
        Val-->>CLI: ValidationResult(is_valid=True)
        CLI-->>Operator: Print success message & exit code 0
    else GUI First-Run Setup Wizard Mode
        Operator->>GUI: Launch SetupWizardController
        GUI->>Prof: GatedRegistrationProfile(name='Test User', primary_email='user@example.com')
        Prof->>Prof: Validate email regex & non-empty name
        Prof-->>GUI: Valid Profile Instance
        GUI->>Val: check_environment_health(workspace_dir)
        Val->>OS: shutil.disk_usage(workspace_dir)
        OS-->>Val: free_disk_gb
        Val-->>GUI: ValidationResult(is_valid=True)
        GUI->>GUI: complete_setup() returns WizardConfiguration
        GUI-->>Operator: Setup Complete Notification
    end
```

---

## 3. End-to-End Execution Trace: Scenario 2 — Multi-Format Extraction, Document Consolidation & SHA-256 Hashing (Implemented Layer 0-2)

**Context:** Multi-format documents (Text, HTML, PDF, Docx, Media Transcripts, Tables) are extracted, cleaned, bundled into composite Markdown sources staying under 500,000 words, and assigned deterministic SHA-256 composite content hashes.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant CLI as CLI Dispatcher
    participant Parser as CompositeDocumentParser
    participant HTML as HTMLCleaner
    participant Table as MarkdownTableConverter
    participant CS as ConsolidationService
    participant Hash as ContentHash
    participant CSrc as ConsolidatedSource

    Operator->>CLI: notebooklm consolidate --source-file docs.json --notebook-name Research --max-words 500000
    CLI->>CLI: Read & deserialize docs.json
    loop For each input file
        CLI->>Parser: parse(file_path)
        Parser-->>CLI: SourceDocument instance
        opt Raw HTML Content
            CLI->>HTML: clean_html_to_markdown(raw_html)
            HTML-->>CLI: Cleaned Markdown text
        end
        opt Tabular Data
            CLI->>Table: matrix_to_markdown(headers, rows)
            Table-->>CLI: GFM Markdown Table
        end
        CLI->>Hash: from_payload(content)
        Hash-->>CLI: ContentHash (64-char hex string)
    end

    CLI->>CS: consolidate(documents, notebook_name='Research', max_words=500000)
    loop Document Grouping & Word Count Checking
        CS->>CS: Accumulate Markdown content until 500k word limit
        alt Limit Exceeded
            CS->>Hash: from_payload(accumulated_markdown)
            Hash-->>CS: Composite ContentHash
            CS->>CSrc: Instantiate ConsolidatedSource(id='bundle_1', hash)
            CS->>CS: Start new bundle
        end
    end
    CS->>CSrc: Instantiate final ConsolidatedSource(id='bundle_N')
    CS-->>CLI: list[ConsolidatedSource]
    CLI-->>Operator: Print consolidation summary & exit code 0
```

---

## 4. End-to-End Execution Trace: Scenario 3 — Delta State Tracking, GUI Source Inspector & Atomic JSON State Persistence (Implemented Layer 0-3)

**Context:** The system inspects current ingestion state in `state.json`, registers new source upload deltas, renders updates in the GUI Source Inspector Dashboard, and atomically persists state updates to disk.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant GUI as SourceInspectorDashboard
    participant CLI as CLI Dispatcher
    participant Repo as JsonStateRepository
    participant State as IngestionState
    participant FS as Local File System

    Operator->>CLI: notebooklm sync-state --state-file state.json --source-id doc_101 --notebooklm-id nlm_999
    CLI->>Repo: JsonStateRepository(state.json)
    CLI->>Repo: load()
    Repo->>FS: Read state.json
    FS-->>Repo: Raw JSON text
    Repo->>State: Instantiate IngestionState(entries)
    Repo-->>CLI: IngestionState instance

    CLI->>State: register_source(source_id='doc_101', content_hash=hash, notebooklm_id='nlm_999')
    State->>State: Create & store StateEntry
    State-->>CLI: StateEntry registered

    CLI->>Repo: save(state)
    Repo->>FS: Write to temporary file
    Repo->>FS: Atomic replace to state.json
    FS-->>Repo: Atomic write complete
    Repo-->>CLI: Save success

    CLI->>GUI: load_state(state)
    GUI->>GUI: Compute DashboardStats(total=N, synced=M, pending=P)
    GUI-->>Operator: Render Dashboard View & Display Sync Metrics
```

---

## 5. End-to-End Execution Trace: Scenario 4 — Dynamic Web Scraping, Ethical Crawling & Playwright Remote Ingestion Gateway (Implemented Layer 1-3)

**Context:** The ingestion engine dynamically crawls external feeds under ethical rate limits, handles transient errors via tenacity backoff retries, and uploads documents to Google NotebookLM via Playwright browser automation.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant Engine as Ingestion Engine
    participant Policy as EthicalCrawlingPolicy
    participant Scraper as DynamicWebScraper
    participant GW as PlaywrightNotebookLMGateway
    participant Remote as Google NotebookLM Web App

    Operator->>Engine: Trigger web crawl & remote upload
    Engine->>Policy: can_fetch(url)
    Policy-->>Engine: True (Allowed by robots.txt)
    Engine->>Policy: get_crawl_delay(url)
    Policy-->>Engine: 0.1 seconds delay

    Engine->>Engine: sleep(0.1)
    Engine->>Scraper: crawl(url)
    Scraper->>Scraper: DOM extraction & content cleaning
    Scraper-->>Engine: SourceDocument instance

    loop Resilient Execution with Exponential Backoff
        Engine->>GW: upload_source(notebook_id='nb_123', document=doc)
        GW->>Remote: Interact with Playwright DOM elements
        alt Transient Network Error
            Remote-->>GW: Timeout / Network Disconnect
            GW-->>Engine: Raise Transient Network Exception
            Engine->>Engine: Wait exponential backoff delay & retry attempt
        else Upload Success
            Remote-->>GW: Source upload success (remote_id='src_456')
            GW-->>Engine: remote_id='src_456'
        end
    end

    Engine->>Engine: Register remote_source_id in IngestionState
```

---

## 6. End-to-End Execution Trace: Scenario 5 — Gated Registration, Universal IMAP Verification & Cloud Sync / Tray Scheduling (Implemented Layer 2-3)

**Context:** For gated sources requiring email verification, the system submits registration profiles, polls IMAP mailboxes for codes, and updates periodic background sync status via TrayScheduler and CloudSyncGateway.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant Scraper as DynamicWebScraper
    participant IMAP as IMAPEmailAdapter
    participant Cloud as CloudSyncGateway
    participant Tray as TrayScheduler
    participant GatedSite as External Gated Web Server

    Operator->>Tray: TrayScheduler.start()
    Tray->>Tray: Set status to RUNNING

    Scraper->>GatedSite: Submit registration form with primary email
    GatedSite-->>Scraper: Verification code sent confirmation

    loop Poll Mailbox (max_attempts=5, interval=2s)
        Scraper->>IMAP: fetch_verification_code(sender='noreply@gatedsite.com')
        IMAP->>IMAP: Connect to IMAP server over TLS & parse unread emails
        alt Verification Code Found
            IMAP-->>Scraper: Code 849201
        else Code Not Yet Received
            IMAP-->>Scraper: None
            Scraper->>Scraper: Sleep 2.0s
        end
    end

    Scraper->>GatedSite: Submit verification code 849201
    GatedSite-->>Scraper: Access Granted & Session Cookie set

    Scraper->>Cloud: sync_archive_to_cloud(account_id='acc1')
    Cloud->>Cloud: Backup local ingestion state to cloud target
    Cloud-->>Scraper: CloudSyncResult(status='SUCCESS')

    Tray->>Tray: Increment sync_count and return to IDLE
```

---

## 7. System Performance Audit Metrics & Benchmark Results

The end-to-end audit test suite ([tests/e2e/test_system_flow.py](../../tests/e2e/test_system_flow.py) and [tests/e2e/test_e2e_benchmarks.py](../../tests/e2e/test_e2e_benchmarks.py)) measures system throughput, hashing determinism, state persistence latency, and PII sanitization performance.

| Audit Metric / Benchmark Scenario | Target Benchmark Threshold | Measured Performance | Pass / Fail Status |
| :--- | :--- | :--- | :--- |
| **Document Consolidation & SHA-256 Hashing** | 50 docs / 50k words < 1.00s | **0.0842s** | **PASS** |
| **Sequential Atomic State Persistence** | 100 save/load ops < 1.00s | **0.0519s** | **PASS** |
| **HTML Cleaning & PII Redaction Speed** | 100KB payload (500 PII patterns x 20) < 1.00s | **0.3120s** | **PASS** |
| **PII Redaction Accuracy** | 0 unredacted email/token/path strings | **100.0% Redacted (0 Leaks)** | **PASS** |
| **BDD Executable Test Suite Coverage** | 100% features passing | **131 / 131 Scenarios (100%)** | **PASS** |
| **Static Type Safety (`ty check`)** | 0 type errors | **0 Errors** | **PASS** |
| **Code Formatting & Linting (`ruff check`)** | 0 lint violations | **0 Violations** | **PASS** |
