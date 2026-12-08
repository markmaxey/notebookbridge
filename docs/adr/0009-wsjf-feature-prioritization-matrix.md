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

### Layer 0: Core Domain Models & Validation (Foundational Prerequisites)
*Must be implemented first to establish domain contracts and schemas.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **0.1** | **Consolidation Service & Idempotent State Store (`state.json`)** | 34 | 3 | **11.33** | All Ingestion & Scraper Adapters |
| **0.2** | **Pre-Flight Health & PII Format Validator** | 26 | 3 | **8.67** | All GUI & Pipeline Execution |
| **0.3** | **Ethical Crawling & Rate Throttling Policy (`robots.txt`)** | 21 | 2 | **10.50** | Scrapers & Web Extractors |

---

### Layer 1: Core Infrastructure & Gateway Engine
*Depends on Layer 0 domain contracts.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **1.1** | **Fault Tolerance, Retries (`tenacity`) & Atomic Checkpoints** | 34 | 3 | **11.33** | Dynamic Scrapers & Playwright Gateway |
| **1.2** | **Core Playwright Gateway Adapter (Google Auth & Uploads)** | 39 | 5 | **7.80** | NotebookLM Operations |
| **1.3** | **Dynamic Web Scraper (JS Rendering & Blog Feed Discovery)** | 26 | 3 | **8.67** | Universal Data Providers |

---

### Layer 2: Universal Extractors, Parsers & Desktop UX
*Depends on Layer 1 infrastructure.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **2.1** | **Multi-Format Parsers (PDF, DOCX, PPTX, XLSX, HTML)** | 24 | 3 | **8.00** | Tesseract OCR & Consolidation |
| **2.2** | **Obsidian Vault Compatible Archive Exporter** | 16 | 2 | **8.00** | Local Archive Storage |
| **2.3** | **Desktop GUI & First-Run Setup Wizard** | 26 | 5 | **5.20** | User Interaction & Help Linker |
| **2.4** | **GUI Help & Documentation Linker (`docs/USER_GUIDE.md`)** | 13 | 1 | **13.00** | GUI Documentation Integration |
| **2.5** | **Universal IMAP Adapter (Gmail, AOL, Outlook, Custom)** | 16 | 3 | **5.33** | Gated Site Email Verification |
| **2.6** | **Bundled Tesseract OCR & OpenCV Engine** | 21 | 5 | **4.20** | Embedded Document Figure Parsing |

---

### Layer 3: Background Operations, Observability & CI/CD Release
*Depends on Layer 2 adapters & GUI.*

| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **3.1** | **1-Click PII-Free Diagnostic Support Exporter** | 13 | 2 | **6.50** | GitHub Bug Reporting |
| **3.2** | **System Tray Background Scheduler** | 13 | 3 | **4.33** | Background Execution |
| **3.3** | **PyInstaller & GitHub Actions CI/CD Pipeline** | 19 | 5 | **3.80** | Distribution Releases (`https://github.com/markmaxey`) |
| **3.4** | **Source Inspector & Sync History Dashboards** | 10 | 3 | **3.33** | GUI Observability |
| **3.5** | **Optional Cloud Sync & Multi-Account Switcher** | 7 | 3 | **2.33** | Opt-in Multi-Cloud Sync |

## Status
Accepted.
