# Architectural Decision Records (ADRs)

Records irreversible or high-tradeoff architectural and workflow decisions for NotebookBridge, plus the active Dependency-First WSJF roadmap.

```mermaid
flowchart LR
    Core["0001-0008: Core, OCR, Scraper, Sync"] --> Gov["0009: WSJF Matrix & 0010-0011: Governance"]
    Gov --> Multi["0012-0014: WebDashboard, Rebrand, Flet GUI"]
    Multi --> DocsGate["0015: Docs Navigation, 9-Domain Gherkin & PR Gate"]
    DocsGate --> UCGui["0016: Use-Case Desktop GUI, JIT Setup & CLI Parity"]
    UCGui --> Bidir["0017: Target-Agnostic Library, Bidirectional Sync & Wizard GUI"]
```

## Files

| ADR | Summary |
| :--- | :--- |
| [0001-notebooklm-ingestion-architecture.md](0001-notebooklm-ingestion-architecture.md) | Core ingestion software factory and [Playwright](https://playwright.dev) gateway architecture |
| [0002-document-parsing-ocr-binary-packaging.md](0002-document-parsing-ocr-binary-packaging.md) | Multi-format document parsing, [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR, and binary packaging |
| [0003-fault-tolerance-js-scraping-config-wizard.md](0003-fault-tolerance-js-scraping-config-wizard.md) | Retries, dynamic JS scraping, and guided setup wizard |
| [0004-boilerplate-filtering-presets-autoupdate-local-export.md](0004-boilerplate-filtering-presets-autoupdate-local-export.md) | Boilerplate filtering, presets, auto-update, and local Markdown export |
| [0005-source-inspector-optional-plugins-cloud-sync.md](0005-source-inspector-optional-plugins-cloud-sync.md) | Source inspector, optional plugins, and cloud storage sync |
| [0006-media-transcripts-system-tray-multi-account-tables.md](0006-media-transcripts-system-tray-multi-account-tables.md) | Media transcripts, system tray scheduler, multi-account profiles, and tables |
| [0007-rss-obsidian-support-bundle.md](0007-rss-obsidian-support-bundle.md) | RSS feed ingestion, [Obsidian](https://obsidian.md) export, and diagnostic bundles |
| [0008-preflight-validator-history-config-portability.md](0008-preflight-validator-history-config-portability.md) | Preflight health validator, sync history, and config portability |
| [0009-wsjf-feature-prioritization-matrix.md](0009-wsjf-feature-prioritization-matrix.md) | Active Dependency-First WSJF Capability & Feature prioritization matrix |
| [0010-legal-ethical-compliance-and-universal-imap.md](0010-legal-ethical-compliance-and-universal-imap.md) | Legal/ethical crawling policy, universal IMAP, and GUI help linker |
| [0011-open-source-licensing-repository-governance.md](0011-open-source-licensing-repository-governance.md) | Open-source licensing, repository governance, and CI/CD automation |
| [0012-vector-embeddings-web-dashboard.md](0012-vector-embeddings-web-dashboard.md) | Removal of local vector/RAG engine in favor of [FastAPI](https://fastapi.tiangolo.com) WebDashboard |
| [0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md](0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md) | NotebookBridge rebranding, multi-target providers, and zero-PII testing |
| [0014-unified-flet-gui-and-e2e-verification-architecture.md](0014-unified-flet-gui-and-e2e-verification-architecture.md) | Unified [Flet](https://flet.dev) GUI and two-tier automated E2E verification |
| [0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md](0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md) | Folder navigation, 9-domain Gherkin taxonomy, and Docs-Only PR review gate |
| [0016-use-case-driven-desktop-gui-and-cli-parity.md](0016-use-case-driven-desktop-gui-and-cli-parity.md) | Standalone `flet-desktop` GUI, 6-use-case sidebar + `Settings & Tools` menu, JIT setup, and CLI parity |
| [0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) | Target-agnostic Source Library, bidirectional sync, lossless round-trip verification, metadata audit, and 3-screen wizard GUI |
