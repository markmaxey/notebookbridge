# NotebookLM Ingestion Software Factory — User Guide & Setup Manual

Welcome to the **NotebookLM Ingestion Software Factory**! This guide walks you through installing the application, setting up your configuration, connecting email providers (Gmail, AOL, Outlook), and running automated, idempotent ingestion pipelines for NotebookLM.

---

## 📋 Table of Contents
1. [Overview & Key Features](#-overview--key-features)
2. [Installation Guide](#-installation-guide)
   - [Windows (Executable)](#windows-standalone-exe)
   - [macOS (Standalone Binary/App)](#macos-standalone-binaryapp)
   - [Linux (Executable Binary)](#linux-executable-binary)
   - [Python Source Installation](#python-source-installation)
3. [First-Run Setup Wizard & Configuration](#-first-run-setup-wizard--configuration)
   - [Configuring Personal Details & PII Safety](#configuring-personal-details--pii-safety)
   - [Setting Up Email Verification (Gmail, AOL, Outlook)](#setting-up-email-verification)
   - [Adding Input Sources (Bookmarks, Directories, URLs)](#adding-input-sources)
4. [Using the Desktop GUI & Pre-Flight Check](#-using-the-desktop-gui--pre-flight-check)
5. [Command Line Interface (CLI) Examples](#-command-line-interface-cli-examples)
6. [Local Markdown Archive & Obsidian Vault Compatibility](#-local-markdown-archive--obsidian-vault-compatibility)
7. [Legal, Ethical & Privacy Compliance](#-legal-ethical--privacy-compliance)
8. [Troubleshooting & Diagnostic Log Exporter](#-troubleshooting--diagnostic-log-exporter)

---

## 🚀 Overview & Key Features

- **Automated NotebookLM Ingestion**: Uploads web pages, documents, podcasts, and emails directly to NotebookLM notebooks without manual copying and pasting.
- **Zero Gemini API Costs**: Runs via local Playwright web automation—incurs **$0.00** in token charges on your Google account.
- **Universal Input Extraction**:
  - Local folders scanned recursively for files (PDF, DOCX, PPTX, XLSX, HTML, TXT, MD).
  - Chrome / Firefox browser bookmark export HTML files.
  - Seed URLs with dynamic JavaScript/CSS rendering and automatic blog feed detection.
  - Universal IMAP email servers (Gmail, AOL, Outlook, Yahoo) for Sent emails and gated site verification.
  - YouTube & Podcast audio transcripts.
- **Tesseract OCR Integration**: High-fidelity text extraction from images and embedded document figures using `tessdata_best` and OpenCV.
- **Smart Boilerplate Removal**: Strips cookie banners, headers, sidebars, and ads via `trafilatura`.
- **Fault-Tolerant & Idempotent**: Atomic state checkpoints (`state.json`) and exponential backoff retries (`tenacity`) ensure crashed or interrupted runs resume seamlessly without duplicating content.
- **Obsidian & Logseq Compatible**: Generates clean local Markdown archives (`~/NotebookLM_Archives/`) formatted for Obsidian and Logseq knowledge vaults.
- **100% PII Safe**: Personal information stays local; anonymized example templates (`examples/*.json`) ensure zero PII is ever committed or shared.

---

## 📦 Installation Guide

### Windows (Standalone Executable)
1. Download `notebooklm-ingest-windows-x64.exe` from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Double-click `notebooklm-ingest-windows-x64.exe` to launch the Desktop GUI.
   *(No Python or Tesseract installation required! All dependencies and OCR engines are pre-packaged).*

### macOS (Standalone Binary/App)
1. Download `notebooklm-ingest-macos.dmg` or binary from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Move the application to your `Applications` folder and open it.

### Linux (Executable Binary)
1. Download `notebooklm-ingest-linux-x64` from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Make it executable and run:
   ```bash
   chmod +x notebooklm-ingest-linux-x64
   ./notebooklm-ingest-linux-x64
   ```

### Python Source Installation
If you prefer running from source:
```bash
git clone https://github.com/markmaxey/notebooklm-ingest.git
cd notebooklm-ingest
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install
```

---

## ⚙️ First-Run Setup Wizard & Configuration

When you open the application for the first time, the **First-Run Setup Wizard** guides you through creating your `config.json` profile.

### Configuring Personal Details & PII Safety
Enter your primary name and email address for automated registration on gated download websites:
- **Primary Name**: `Mark Maxey`
- **Primary Email**: `markmaxey@verizon.net`
- **Secondary Email**: `tammymaxey@verizon.net`

> **Note on PII Safety**: Your credentials and personal info are saved strictly to your local `config.json` file. When using the "Export Configuration" feature to share setups with colleagues, all PII fields are automatically scrubbed and replaced with placeholders (`YOUR_NAME`, `YOUR_EMAIL`).

---

### Setting Up Email Verification

#### 🟢 Connecting Gmail (`imap.gmail.com`:993)
To fetch sent emails or automate email confirmation links via Gmail:
1. Enable 2-Step Verification in your [Google Account Security Settings](https://myaccount.google.com/security).
2. Navigate to **App Passwords** and generate a new 16-character App Password (select App: *Other / Custom* -> name it `NotebookLM Ingest`).
3. In the Setup Wizard, select Provider: **Gmail**, enter your Gmail address, and paste the 16-character App Password.

#### 🟡 Connecting AOL Email (`imap.aol.com`:993)
1. Log into your AOL Account Security page.
2. Generate an **AOL App Password**.
3. In the Setup Wizard, select Provider: **AOL**, enter `markmaxey@verizon.net`, and paste your AOL App Password.

---

### Adding Input Sources

You can add four types of input providers to your notebooks:

1. **Local File Directory**: Select any folder on your computer (e.g., `C:\Documents\MyTexts` or `/home/user/iPhoneDump`). The crawler scans all subdirectories recursively.
2. **Browser Bookmarks HTML**: Export your bookmarks from Chrome or Firefox (`bookmarks.html`) and select the file in the GUI.
3. **Seed URLs / Blogs**: Enter website URLs (e.g., `https://example.com/blog`). The dynamic Playwright scraper renders JavaScript/CSS and auto-detects embedded blog feeds.
4. **RSS / Atom Feeds**: Enter public blog feed URLs for automatic zero-cost background tracking.

---

## 🖥️ Using the Desktop GUI & Pre-Flight Check

1. **Pre-Flight Check**: Click the **Run Pre-Flight Check** button before starting. Green checkmarks verify:
   - ✅ Network connectivity & Google reachability
   - ✅ Playwright browser engine initialization
   - ✅ Tesseract OCR & OpenCV readiness
   - ✅ IMAP server credentials & email format validation
   - ✅ Disk space availability
2. **Source Inspector**: Preview consolidated text, word counts, token estimates, and metadata headers before syncing to NotebookLM.
3. **Start Sync**: Click **Start Ingestion Sync**. Playwright opens an automated browser session to log into Google and sync your sources idempotently.
4. **System Tray Mode**: Enable **Run in System Tray** to minimize the app to your taskbar/menu bar for automated background syncs.

---

## 💻 Command Line Interface (CLI) Examples

### Run Full Sync
```bash
notebooklm-ingest sync --config config.json --notebook bible
```

### Dry-Run Test (Non-Destructive Inspection)
```bash
notebooklm-ingest sync --config config.json --dry-run
```

### Run Specific Diagnostic Tests
```bash
# Test Google NotebookLM Login
notebooklm-ingest test auth

# Test Gated Website Registration & IMAP Verification
notebooklm-ingest test gated --url "https://example.com/gated-whitepaper"

# Test Universal IMAP Connection
notebooklm-ingest test imap --provider gmail
```

---

## 📁 Local Markdown Archive & Obsidian Vault Compatibility

Every ingestion run automatically packages clean Markdown files into your local archive directory (`~/NotebookLM_Archives/`).

### Opening in Obsidian or Logseq
1. Open **Obsidian** or **Logseq**.
2. Select **Open folder as vault**.
3. Choose `~/NotebookLM_Archives/`.
4. Browse your fully tagged, metadata-rich Markdown documents complete with inter-document wikilinks (`[[Source Title]]`) and YAML Front Matter!

---

## ⚖️ Legal, Ethical & Privacy Compliance

- **Robots.txt Respect**: Automatically checks and honors `robots.txt` web crawler rules.
- **Polite Crawling Throttling**: Throttles web requests with a default 1.5-second crawl delay.
- **Fair Use Protection (17 U.S.C. § 107)**: Strictly intended for private personal study, research, and non-commercial knowledge synthesis.
- **Local-First Privacy**: Email credentials, texts, and personal files remain 100% local on your computer.

---

## 🛠️ Troubleshooting & Diagnostic Log Exporter

If you encounter an error during ingestion:
1. Click the **Generate Support Bundle** button in the Desktop GUI header (or run `notebooklm-ingest export-diagnostics`).
2. The tool creates a `diagnostics.zip` file containing sanitised `errors.log` and environment checks (strictly scrubbed of all PII, emails, and personal document text).
3. Attach `diagnostics.zip` when creating an issue at [https://github.com/markmaxey/notebooklm-ingest/issues](https://github.com/markmaxey/notebooklm-ingest/issues).

---

*Enjoy building your automated NotebookLM knowledge factory!*
