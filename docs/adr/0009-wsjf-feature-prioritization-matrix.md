# ADR 9: Dependency-First WSJF Feature Prioritization Matrix

## Context and Problem Statement
To execute development cleanly during EGM architecture and SuperPowers TDD, features must be prioritized strictly by **Prerequisite Dependency Layers** (so foundational components are built before dependent features), and then ranked by **Weighted Shortest Job First (WSJF)** within each layer.

## Dependency-First WSJF Formula
$$\text{WSJF} = \frac{\text{Cost of Delay}}{\text{Job Size (Implementation Complexity)}}$$
Where:
- $\text{Cost of Delay} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction / Opportunity Enablement}$
- **Gemini API Token Cost**: **$0.00** (Local execution + web automation; zero token charges on user Google account).

---

## Dependency-First Prioritized Roadmap

### Layer 0: Core Domain Models & Validation (v1.0.0 Completed)
*Must be implemented first to establish domain contracts and schemas.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **0.1** | **Consolidation Service & Idempotent State Store (`state.json`)** | 34 | 3 | **11.33** | Completed (`feat/layer0-1-consolidation-state-store` @ `33f942f`) |
| **0.2** | **Pre-Flight Health & PII Format Validator** | 26 | 3 | **8.67** | Completed (`feat/layer0-2-preflight-pii-validator` @ `9c3267a`) |
| **0.3** | **Ethical Crawling & Rate Throttling Policy (`robots.txt`)** | 21 | 2 | **10.50** | Completed (`feat/layer0-3-ethical-crawling-policy` @ `338ade4`) |

---

### Layer 1: Core Infrastructure & Gateway Engine (v1.0.0 Completed)
*Depends on Layer 0 domain contracts.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **1.1** | **Fault Tolerance, Retries (`tenacity`) & Atomic Checkpoints** | 34 | 3 | **11.33** | Completed (`feat/layer1-1-resilience-checkpoints` @ `e59def0`) |
| **1.2** | **Core Playwright Gateway Adapter (Google Auth & Uploads)** | 39 | 5 | **7.80** | Completed (`feat/layer1-2-playwright-gateway` @ `e86665f`) |
| **1.3** | **Dynamic Web Scraper (JS Rendering & Blog Feed Discovery)** | 26 | 3 | **8.67** | Completed (`feat/layer1-3-dynamic-web-scraper` @ `ab7db7c`) |

---

### Layer 2: Universal Extractors, Parsers & Desktop UX (v1.0.0 Completed)
*Depends on Layer 1 infrastructure.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **2.1** | **Multi-Format Parsers (PDF, DOCX, PPTX, XLSX, HTML)** | 24 | 3 | **8.00** | Completed (`feat/layer2-1-multiformat-parsers` @ `4003a1f`) |
| **2.2** | **Obsidian Vault Compatible Archive Exporter** | 16 | 2 | **8.00** | Completed (`feat/layer2-2-obsidian-exporter` @ `0f9da35`) |
| **2.3** | **Desktop GUI & First-Run Setup Wizard** | 26 | 5 | **5.20** | Completed (`feat/layer2-3-desktop-gui-setup-wizard` @ `6cc750f`) |
| **2.4** | **GUI Help & Documentation Linker (`docs/USER_GUIDE.md`)** | 13 | 1 | **13.00** | Completed (`feat/layer2-4-gui-help-linker` @ `81b9fda`) |
| **2.5** | **Universal IMAP Adapter (Gmail, AOL, Outlook, Custom)** | 16 | 3 | **5.33** | Completed (`feat/layer2-5-universal-imap-adapter` @ `c6ec6e2`) |
| **2.6** | **Bundled Tesseract OCR & OpenCV Engine** | 21 | 5 | **4.20** | Completed (`feat/layer2-6-tesseract-ocr-adapter` @ `4b088a8`) |

---

### Layer 3: Background Operations, Observability & CI/CD Release (v1.0.0 Completed)
*Depends on Layer 2 adapters & GUI.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **3.1** | **1-Click PII-Free Diagnostic Support Exporter** | 13 | 2 | **6.50** | Completed (`feat/layer3-1-pii-free-diagnostics` @ `d73dd82`) |
| **3.2** | **System Tray Background Scheduler** | 13 | 3 | **4.33** | Completed (`feat/layer3-2-background-scheduler` @ `fdbc1ad`) |
| **3.3** | **PyInstaller & GitHub Actions CI/CD Pipeline** | 19 | 5 | **3.80** | Completed (`feat/layer3-3-pyinstaller-ci-cd` @ `c528e81`) |
| **3.4** | **Source Inspector & Sync History Dashboards** | 10 | 3 | **3.33** | Completed (`feat/layer3-4-source-inspector-dashboard` @ `cd0ad55`) |
| **3.5** | **Optional Cloud Sync & Multi-Account Switcher** | 7 | 3 | **2.33** | Completed (`feat/layer3-5-cloud-sync-multiaccount` @ `081620c`) |

---

### Layer 4: Vector Storage, Semantic Search & Local RAG Pipeline (v1.1.0 Completed)
*Depends on Layer 0–3 core domain contracts.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **4.1** | **Recursive Document Chunking & Vector Models (`domain/vector.py`)** | 38 | 3 | **12.67** | Completed (`feat/layer4-1-vector-models` @ `c0516ef`) |
| **4.2** | **Local Vector Store & Similarity Search Engine (`services/vector_search.py`)** | 34 | 3 | **11.33** | Completed (`feat/layer4-2-vector-store-search` @ `e86665f`) |
| **4.3** | **Local RAG Context Builder & Synthesis Pipeline (`services/rag_service.py`)** | 31 | 3 | **10.33** | Completed (`feat/layer4-3-rag-pipeline` @ `2ef2822`) |

---

### Layer 5: Asynchronous FastAPI Web Dashboard & Real-Time Event Hub (v1.1.0 Completed)
*Depends on Layer 4 vector engine.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **5.1** | **Async FastAPI REST Gateway & Control Router (`web_dashboard.py`)** | 34 | 3 | **11.33** | Completed (`feat/layer5-1-fastapi-dashboard` @ `a21d99d`) |
| **5.2** | **Real-Time WebSockets Status Stream & Event Hub (`routers/ws.py`)** | 26 | 2 | **13.00** | Completed (`feat/layer5-2-websockets-event-hub` @ `cf2a40d`) |
| **5.3** | **Interactive Web Dashboard UI & System Benchmarks (`benchmarks.py`)** | 28 | 4 | **7.00** | Completed (`feat/layer5-3-system-benchmarks` @ `59d093c`) |

---

### Layer 6: Disk-Backed Persistent Vector Store & Batch Ingestion (v1.2.0 Completed)
*Depends on Layer 4 vector models.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **6.1** | **Disk-Backed SQLite Vector Store (`sqlite_vector_store.py`)** | 36 | 3 | **12.00** | Completed (`feat/layer6-1-sqlite-vector-store` @ `5dd8e8e`) |
| **6.2** | **Vectorized Similarity Computation & Batch Ingestion** | 33 | 3 | **11.00** | Completed (`feat/layer6-2-batch-ingestion` @ `5dd8e8e`) |

---

### Layer 7: Hardened WebSockets Hub & Real-Time Metrics Gateway (v1.2.0 Completed)
*Depends on Layer 5 WebSockets hub.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **7.1** | **Hardened Async Subscriber Event Hub (`hardened_event_hub.py`)** | 30 | 2 | **15.00** | Completed (`feat/layer7-1-hardened-event-hub` @ `f2846f0`) |
| **7.2** | **System Metrics Collector & REST/WS Metrics Router (`routers/metrics.py`)** | 26 | 2 | **13.00** | Completed (`feat/layer7-2-system-metrics-router` @ `e4bc8a1`) |

---

### Layer 8: Infrastructure Resilience & Atomic State Hardening (v1.2.0 Completed)
*Depends on Layer 0 state store and Layer 2 OCR engine.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **8.1** | **Atomic File State Persistence (`atomic_json_state.py`)** | 32 | 2 | **16.00** | Completed (`feat/layer8-1-atomic-json-state` @ `e2974d8`) |
| **8.2** | **Subprocess Execution Guard with Timeouts (`ocr_engine.py`)** | 24 | 2 | **12.00** | Completed (`feat/layer8-2-subprocess-guard` @ `fa367d0`) |

---

### Layer 9: Optimal NotebookLM Ingestion & Source Preparation (v1.3.0 Completed)
*Refocused on core mission: optimal source preparation for NotebookLM.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **9.1** | **Automated Web Boilerplate & Noise Scrubber (`boilerplate_filter.py`)** | 36 | 2 | **18.00** | Completed (`feat/layer9-1-boilerplate-filter` @ `b14973f`) |
| **9.2** | **Cross-Run Source Content Deduplication Engine (`deduplication_service.py`)** | 32 | 2 | **16.00** | Completed (`feat/layer9-2-deduplication-service` @ `9433cd7`) |
| **9.3** | **Smart Notebook Bundle & Capacity Optimizer (`bundle_optimizer.py`)** | 30 | 2 | **15.00** | Completed (`feat/layer9-3-bundle-optimizer` @ `fca590e`) |

### Layer 10: Local Vector DB & RAG Subsystem Removal (v1.4.0 Completed)
*Pruned local LLM/RAG/Vector DB components to focus purely on NotebookLM source ingestion.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **10.1** | **Complete Removal of Local Vector DB, Vector Search & RAG Pipeline** | 40 | 2 | **20.00** | Completed (`feat/remove-local-vector-rag` @ `58a75b8`) |

---

### Layer 11: NotebookBridge Multi-Target Engine, Non-Tech Desktop UX & Package Matrix (v2.0.0 Planned)
*Extends NotebookBridge with multi-backend targets, non-technical OS installers, unmocked zero-PII live acceptance tests, cloud storage scrapers, and package matrix distribution.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **11.1** | **TargetProvider Interface & Auto-Create Notebook Engine** | 36 | 2 | **18.00** | Completed (`feat/layer11-1-target-provider-autocreate` @ `8491d6b`) |
| **11.2** | **Unmocked Live Acceptance Test Suite & Zero-PII Config Helper** | 34 | 2 | **17.00** | Completed (`feat/layer11-2-zero-pii-live-acceptance-tests` @ `5aa2182`) |
| **11.3** | **Multi-Mode Consolidation (`consolidate_only`, `fill_capacity`) & Gmail Sent/Attachment Scraper** | 32 | 2 | **16.00** | Completed (`feat/layer11-3-consolidation-modes-gmail-attachments` @ `64df829`) |
| **11.4** | **Non-Technical Desktop UX: OS Installers (.msi, .dmg), Desktop Icons & Visual Bookmark Wizard** | 30 | 2 | **15.00** | Completed (`feat/layer11-4-non-tech-desktop-ux-wizard` @ `9b83a6e`) |
| **11.5** | **Cloud Storage Scrapers (Google Drive, OneDrive, Dropbox)** | 28 | 2 | **14.00** | Completed (`feat/layer11-5-cloud-storage-scrapers` @ `d682399`) |
| **11.6** | **1-Click PII-Scrubbed GitHub Bug Reporter** | 26 | 2 | **13.00** | Completed (`feat/layer11-6-one-click-github-bug-reporter` @ `0e66906`) |
| **11.7** | **Package Distribution Matrix (Docker, RPM, DEB, NPM) & SPDX SBOM Generation** | 24 | 2 | **12.00** | Completed (`feat/layer11-7-package-matrix-sbom` @ `639cfd9`) |
| **11.8** | **NotebookBridge Presets Library & Virality Share Engine** | 22 | 2 | **11.00** | Completed (`feat/layer11-8-presets-virality-share-engine` @ `80e95b4`) |

---

### Layer 12: Recursive Scraping, Topic Clustering, Sync Webhooks, RBAC Vault & Pruning (v2.1.0 Completed)
*Extends NotebookBridge with document URL recursive link crawling, semantic topic clustering, multi-target webhooks, client-side encrypted vault sharing, and source pruning with compaction.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Status |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **12.1** | **Recursive Document URL Link Scraper & Loop Protection Engine (`recursive_url_crawler.py`)** | 38 | 2 | **19.00** | Completed (`feat/layer12-1-recursive-crawler` @ `7cae5ae`) |
| **12.2** | **Semantic Topic Clustering & Auto-Categorization Pipeline (`semantic_clustering.py`)** | 36 | 2 | **18.00** | Completed (`feat/layer12-2-semantic-clustering` @ `b4c4e2c`) |
| **12.3** | **Bidirectional Multi-Target Sync & Webhook Relay Hub (`webhook_relay.py`)** | 32 | 2 | **16.00** | Completed (`feat/layer12-3-webhook-relay` @ `a6e9ea3`) |
| **12.4** | **Encrypted Team Bundle Exporter & RBAC Workspace Vault (`encrypted_vault.py`)** | 28 | 2 | **14.00** | Completed (`feat/layer12-4-encrypted-vault` @ `5208837`) |
| **12.5** | **Source Pruning & Automatic Bundle Compaction Engine (`pruning_service.py`)** | 30 | 2 | **15.00** | Completed (`feat/layer12-5-source-pruning` @ `8ddb578`) |
| **12.6** | **Resumable Session Checkpoint & Interrupted Run Recovery Engine (`session_recovery.py`)** | 36 | 2 | **18.00** | Completed (`feat/layer12-6-session-recovery` @ `a379fef`) |

## Status
Accepted (Updated for v2.1.0 Layer 12 implemented features).
