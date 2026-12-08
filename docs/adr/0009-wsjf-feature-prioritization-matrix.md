# ADR 9: Weighted Shortest Job First (WSJF) Feature Prioritization Matrix

## Context and Problem Statement
With 12 rounds of feature specifications complete, the project requires a disciplined prioritization framework (Weighted Shortest Job First - WSJF) to sequence implementation epics for EGM architecture and SuperPowers TDD development.

## Financial & Cost Dimension Clarification
- **Google Account Gemini Costs**: Using NotebookLM via Playwright web automation incurs **$0.00 in Gemini API token charges** on your Google account.
- **Local Infrastructure Costs**: Document extraction, Tesseract OCR, dynamic Playwright rendering, and Markdown consolidation run 100% locally on your computer with zero external API billing.
- **WSJF Formula**:
  $$\text{WSJF} = \frac{\text{Cost of Delay}}{\text{Job Size (Implementation Complexity)}}$$
  where $\text{Cost of Delay} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction / Opportunity Enablement}$.
  (Evaluated using standard SAFe Fibonacci scale: 1, 2, 3, 5, 8, 13).

---

## WSJF Feature Prioritization Table

| Epic / Feature | User Value (1-13) | Time Criticality (1-13) | Risk Reduction & Opp. (1-13) | Cost of Delay (CoD) | Job Size / Effort (1-13) | WSJF Score | Implementation Rank |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Core Ingestion Engine & Playwright Adapter** | 13 | 13 | 13 | **39** | 5 | **7.80** | 🥇 **Rank 1** |
| **Consolidation Service & Idempotent State Store** | 13 | 13 | 8 | **34** | 3 | **11.33** | 🥇 **Rank 1 (Fast Follow)** |
| **Fault Tolerance, Retries & Atomic Checkpoints** | 13 | 8 | 13 | **34** | 3 | **11.33** | 🥇 **Rank 1 (Core Guardrail)** |
| **Multi-Format Parsers (PDF, DOCX, PPTX, HTML)** | 8 | 8 | 8 | **24** | 3 | **8.00** | 🥈 **Rank 2** |
| **Desktop GUI & First-Run Setup Wizard** | 13 | 5 | 8 | **26** | 5 | **5.20** | 🥈 **Rank 2** |
| **Pre-Flight Health & PII Validator** | 8 | 5 | 13 | **26** | 3 | **8.67** | 🥈 **Rank 2** |
| **Bundled Tesseract OCR & OpenCV Engine** | 8 | 5 | 8 | **21** | 5 | **4.20** | 🥉 **Rank 3** |
| **Obsidian Vault Compatible Archive Exporter** | 8 | 3 | 5 | **16** | 2 | **8.00** | 🥉 **Rank 3** |
| **System Tray Background Scheduler** | 5 | 3 | 5 | **13** | 3 | **4.33** | 🥉 **Rank 3** |
| **AOL IMAP Email & Gated Registration Adapter** | 5 | 3 | 5 | **13** | 3 | **4.33** | 🥉 **Rank 3** |
| **PyInstaller & GitHub Actions CI/CD Release** | 8 | 3 | 8 | **19** | 5 | **3.80** | 🏅 **Rank 4** |
| **Source Inspector & Sync History Dashboards** | 5 | 2 | 3 | **10** | 3 | **3.33** | 🏅 **Rank 4** |
| **1-Click PII-Free Diagnostic Support Exporter** | 3 | 2 | 8 | **13** | 2 | **6.50** | 🏅 **Rank 4** |
| **Optional Cloud Sync & Multi-Account Switcher** | 3 | 1 | 3 | **7** | 3 | **2.33** | 🏅 **Rank 5 (Optional)** |

---

## Sequencing Recommendation for EGM & SuperPowers TDD

1. **Phase 1 (Core Foundational MVP)**:
   - Core Ingestion Engine + Playwright Gateway Adapter
   - Consolidation Service & JSON State Store
   - Fault Tolerance, Retries (`tenacity`), and Atomic Checkpointing
   - Pre-Flight Health & PII Validator

2. **Phase 2 (Extensible Content Parsers & Desktop UX)**:
   - Multi-Format Document Parsing (PDF, DOCX, PPTX, XLSX, HTML)
   - Desktop GUI First-Run Setup Wizard
   - Bundled Tesseract OCR (`tessdata_best` + OpenCV)
   - Obsidian Vault Archive Exporter

3. **Phase 3 (Background Operations & Advanced Adapters)**:
   - System Tray Background Scheduler
   - AOL IMAP Email & Gated Registration Form Automation
   - PyInstaller Packaging & GitHub Actions CI/CD Pipeline (`https://github.com/markmaxey`)

4. **Phase 4 (Diagnostics, History & Modular Add-ons)**:
   - Source Inspector & Sync History Dashboards
   - 1-Click Diagnostic Support Bundle Exporter
   - Optional Cloud Sync & Multi-Account Profile Switcher

## Status
Accepted.
