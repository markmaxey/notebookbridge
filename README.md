# NotebookLM Ingestion Software Factory

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebooklm-ingest/ci-cd.yml)](https://github.com/markmaxey/notebooklm-ingest/actions)

An automated, fault-tolerant, idempotent software factory for populating Google NotebookLM notebooks from local directories, browser bookmark HTML files, dynamic JS web pages, universal IMAP emails (Gmail, AOL, Outlook), YouTube/Podcast transcripts, and multi-format documents (PDF, DOCX, PPTX, XLSX, HTML, images).

---

## ⚡ Quick Features

- **$0.00 Gemini Token Cost**: Runs via local Playwright web automation on your machine.
- **Universal Inputs**: Recursively scans folders, parses bookmark `.html`, scrapes dynamic JS web pages, fetches IMAP emails, and extracts audio/video transcripts.
- **High-Fidelity Tesseract OCR**: Extracts text from images and embedded document figures using `tessdata_best` and OpenCV pre-processing.
- **Smart Boilerplate Cleaner**: Strips cookie notices, sidebars, headers, and ads via `trafilatura`.
- **Fault-Tolerant & Idempotent**: Atomic state checkpoints (`state.json`), exponential backoff (`tenacity`), and `errors.log` quarantine.
- **Obsidian & Logseq Compatible**: Generates local Markdown archives (`~/NotebookLM_Archives/`) formatted for knowledge vaults.
- **100% PII Safe**: Personal details remain strictly local; example templates (`examples/`) use placeholders (`YOUR_NAME`, `YOUR_EMAIL`).
- **Cross-Platform Executables**: Standalone binaries for Windows (`.exe`), macOS, and Linux built via GitHub Actions CI/CD.

---

## 📖 Documentation Quick Links

- [User Guide & Setup Manual](docs/USER_GUIDE.md)
- [Domain Glossary & Architecture](GLOSSARY.md)
- [Architectural Decision Records (ADRs)](docs/adr/)
- [Dependency-First WSJF Prioritization Matrix](docs/adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 🚀 Getting Started

### Standalone Binary (Non-Technical Users)
Download the latest executable for Windows (`.exe`), macOS, or Linux from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases) and double-click to launch the Desktop GUI.

### From Source (Developers)
```bash
git clone https://github.com/markmaxey/notebooklm-ingest.git
cd notebooklm-ingest
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install
```

---

## 🛠️ Diagnostics & Support

Found a bug or need help?
1. Open the Desktop GUI and click **Generate Support Bundle** (or run `notebooklm-ingest export-diagnostics`).
2. Attach the generated PII-free `diagnostics.zip` when opening an issue on [GitHub Issues](https://github.com/markmaxey/notebooklm-ingest/issues).

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
