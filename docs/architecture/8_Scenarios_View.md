# 8. +1 Scenarios View

The +1 Scenarios View binds together the Logical, Process, Development, and Physical views through end-to-end user journeys and execution traces. It validates that the overall system architecture satisfies functional requirements and operational constraints.

## 1. Comprehensive System Use-Case Model

```mermaid
flowchart LR
    actor User as "Software Factory Operator"
    actor Admin as "System Administrator"
    actor TargetWeb as "External Web Server"

    subgraph Layer0Cases ["Layer 0 Implemented Use Cases"]
        UC1("Run Pre-flight Environment Health Check")
        UC2("Validate User Registration Profile PII")
        UC3("Consolidate Documents into Capped Bundles")
        UC4("Compute SHA-256 Composite Content Hashes")
        UC5("Inspect & Update Atomic Ingestion State")
        UC6("Check Ethical Crawling Rate Limits")
    end

    subgraph Layer1Cases ["Layer 1+ Planned Use Cases"]
        UC7("[Planned] Remote NotebookLM Upload & Auth")
        UC8("[Planned] Automated Retries via Tenacity")
        UC9("[Planned] Headless Dynamic Web Scraping")
        UC10("[Planned] Universal IMAP Code Verification")
        UC11("[Planned] System Tray Background Sync")
        UC12("[Planned] Diagnostic Zip Export")
    end

    User --> UC1
    User --> UC2
    User --> UC3
    User --> UC5
    User -.-> UC7
    User -.-> UC9
    User -.-> UC10
    User -.-> UC11

    Admin --> UC1
    Admin -.-> UC12

    UC6 --> TargetWeb
    UC9 -.-> TargetWeb
```

---

## 2. End-to-End Execution Trace: Scenario 1 — Pre-flight System Health Check & Profile Validation (Implemented Layer 0)

**Context:** The operator executes a pre-flight system check before initiating a multi-gigabyte ingestion batch to ensure disk space (`>= 1GB`) and user profile PII formatting are valid.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant CLI as CLI Dispatcher (cli.py)
    participant Val as PreflightValidator (services/validation.py)
    participant Prof as GatedRegistrationProfile (domain/models.py)
    participant OS as Operating System (shutil)

    Operator->>CLI: notebooklm test-health --path . --min-disk-gb 1.0
    CLI->>Val: PreflightValidator(min_disk_gb=1.0)
    CLI->>Prof: GatedRegistrationProfile(name="Test User", primary_email="user@example.com")
    Prof->>Prof: Validate email regex & non-empty name
    Prof-->>CLI: Valid Profile Instance

    CLI->>Val: validate_all(profile=prof, path=".", min_disk_gb=1.0)
    Val->>OS: shutil.disk_usage(resolved_path)
    OS-->>Val: usage metrics (free_bytes, total_bytes)
    Val->>Val: Compare free_gb (e.g. 25.4 GB) vs threshold (1.0 GB)
    Val->>Val: Validate profile primary & secondary emails
    Val-->>CLI: ValidationResult(is_valid=True, metrics={free_disk_gb: 25.4, profile: {...}})

    CLI-->>Operator: Print "Health check passed: {...}" & exit code 0
```

---

## 3. End-to-End Execution Trace: Scenario 2 — Source Document Consolidation & Hashing (Implemented Layer 0)

**Context:** Raw document extracts are ingested, bundled into composite Markdown sources staying under 500,000 words, and assigned deterministic SHA-256 composite content hashes.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant CLI as CLI Dispatcher (cli.py)
    participant CS as ConsolidationService (services/consolidation.py)
    participant Doc as SourceDocument (domain/models.py)
    participant Hash as ContentHash (domain/models.py)
    participant CSrc as ConsolidatedSource (domain/models.py)

    Operator->>CLI: notebooklm consolidate --source-file docs.json --notebook-name "Bible" --max-words 500000
    CLI->>CLI: Read & deserialize docs.json
    loop For each item in docs.json
        CLI->>Hash: from_payload(content)
        Hash-->>CLI: ContentHash
        CLI->>Doc: SourceDocument(id, title, content, content_hash)
    end

    CLI->>CS: consolidate(documents, notebook_name="Bible", max_words=500000)
    loop Document Grouping Loop
        CS->>Doc: word_count
        CS->>CS: Check word count against 500k cap
        alt Accumulated size <= 500k words
            CS->>CS: Accumulate Markdown content
        else Exceeds 500k limit
            CS->>Hash: from_payload(accumulated_markdown)
            Hash-->>CS: Composite ContentHash
            CS->>CSrc: Instantiate ConsolidatedSource(id="bible_bundle_1", composite_hash)
            CS->>CS: Start new bundle
        end
    end
    CS->>CSrc: Instantiate final ConsolidatedSource(id="bible_bundle_2")
    CS-->>CLI: list[ConsolidatedSource]
    CLI-->>Operator: Print "Consolidated 15 document(s) into 2 bundle(s)." & exit code 0
```

---

## 4. End-to-End Execution Trace: Scenario 3 — Delta State Tracking & Atomic JSON Save (Implemented Layer 0)

**Context:** The system inspects current ingestion state in `state.json`, registers a new source upload delta, and atomically persists the updated state repository.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant CLI as CLI Dispatcher (cli.py)
    participant Repo as JsonStateRepository (adapters/json_state.py)
    participant State as IngestionState (domain/state.py)
    participant FS as Local File System

    Operator->>CLI: notebooklm sync-state --state-file state.json --source-id "doc_101" --content-hash "a"*64 --notebooklm-id "nlm_999"
    CLI->>Repo: JsonStateRepository("state.json")
    CLI->>Repo: load()
    Repo->>FS: Check state.json exists & read JSON
    FS-->>Repo: JSON content
    Repo->>State: Instantiate IngestionState(entries)
    Repo-->>CLI: IngestionState instance

    CLI->>State: register_source(source_id="doc_101", content_hash=..., notebooklm_id="nlm_999")
    State->>State: Create StateEntry & store in entries dict
    State-->>CLI: StateEntry registered

    CLI->>Repo: save(state)
    Repo->>FS: Write to state.json.tmp.uuid4
    Repo->>FS: Atomic replace(state.json.tmp.uuid4 -> state.json)
    FS-->>Repo: Replace complete
    Repo-->>CLI: Save success
    CLI-->>Operator: Print "Saved state entry for source_id=doc_101" & exit code 0
```

---

## 5. End-to-End Execution Trace: Scenario 4 — Dynamic Web Scraping & Remote NotebookLM Ingestion (Layer 1 Planned)

**Context:** The engine dynamically crawls a blog feed, enforces rate limits, extracts clean text, and syncs the new document to Google NotebookLM using Playwright.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Factory Operator
    participant Engine as Ingestion Engine [Planned]
    participant Policy as EthicalCrawlingPolicy (services/policy.py)
    participant Scraper as DynamicWebScraper [Planned]
    participant GW as PlaywrightGateway [Planned]
    participant Remote as Google NotebookLM Web App

    Operator->>Engine: Trigger batch crawl & sync
    Engine->>Policy: can_fetch("https://example.com/blog/article1")
    Policy-->>Engine: True (Allowed by robots.txt)
    Engine->>Policy: get_crawl_delay("https://example.com/blog/article1")
    Policy-->>Engine: 2.0 seconds delay

    Engine->>Engine: sleep(2.0)
    Engine->>Scraper: crawl("https://example.com/blog/article1")
    Scraper->>Scraper: Extract text & DOM cleaning
    Scraper-->>Engine: SourceDocument instance

    Engine->>GW: upload_source(notebook_id="nlm_folder_1", content=doc.content)
    GW->>Remote: Interact with Playwright DOM elements (File upload modal)
    Remote-->>GW: Source upload success (remote_source_id="src_456")
    GW-->>Engine: remote_source_id="src_456"

    Engine->>Engine: Update IngestionState with remote_source_id
```

---

## 6. End-to-End Execution Trace: Scenario 5 — Gated Registration & Universal IMAP Verification (Layer 2 Planned)

**Context:** When accessing gated web content requiring email verification, the system registers using a profile, polls the IMAP mailbox for the verification code, and completes registration automatically.

```mermaid
sequenceDiagram
    autonumber
    participant Scraper as DynamicWebScraper [Planned]
    participant Val as PreflightValidator (services/validation.py)
    participant Prof as GatedRegistrationProfile (domain/models.py)
    participant IMAP as UniversalIMAPAdapter [Planned]
    participant GatedSite as External Gated Web Server

    Scraper->>Prof: Load GatedRegistrationProfile(primary_email="user@example.com")
    Scraper->>Val: validate_profile(prof)
    Val-->>Scraper: ValidationResult(is_valid=True)

    Scraper->>GatedSite: Submit registration form with primary_email
    GatedSite-->>Scraper: "Verification code sent to user@example.com"

    loop Poll mailbox (interval=5s, max_attempts=6)
        Scraper->>IMAP: fetch_verification_code(sender="noreply@gatedsite.com")
        IMAP->>IMAP: Connect to imap.gmail.com:993 over TLS & parse unread emails
        alt Code Found
            IMAP-->>Scraper: "849201" (6-digit code)
        else Not Yet Received
            IMAP-->>Scraper: None
            Scraper->>Scraper: Wait 5s
        end
    end

    Scraper->>GatedSite: Submit code "849201"
    GatedSite-->>Scraper: Access Granted & Session Cookie set
```
