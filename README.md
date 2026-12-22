# NotebookBridge: Universal Knowledge Ingestion Software Factory

[![Release](https://img.shields.io/badge/version-3.12.0-blue.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml)](https://github.com/markmaxey/notebookbridge/actions)

**Turn scattered files, links, podcasts, emails, and bookmarks into clean, AI-ready knowledge—without copy-paste chaos or `$` API bills.**

NotebookBridge **complements—and never duplicates or proxies—**[Google NotebookLM](https://notebooklm.google.com), **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**, **[AnythingLLM](https://anythingllm.com)**, and **Local RAG**. Those tools shine once your sources are clean and inside them; NotebookBridge bridges the messy gap *before* and *around* them at **$0.00 LLM token cost**.

**Run it your way:** Standalone Desktop GUI (**Windows**, **macOS**, **Linux**), **Web/Browser UI** (`--web` & `WebDashboard`), **Headless Browser** automation, and full **CLI**.

> **🚀 Get Started in 2 Minutes:**
>
> - **Desktop App Users:** [GUI Quick Start Guide](docs/QUICKSTART_GUI.md) · [Desktop GUI Use-Case Guide](docs/USE_CASES_GUI.md)
> - **CLI & Automation Users:** [CLI Quick Start Guide](docs/QUICKSTART_CLI.md)
> - **Target Push & Pull Workflows:** [Target Import & Export Guide](docs/TARGET_IMPORT_EXPORT_GUIDE.md) (Google NotebookLM, Obsidian, AnythingLLM, Local RAG)
> - **Full Architecture & Use-Case Map:** [User Guide](docs/USER_GUIDE.md) · [Use-Case Traceability](docs/USE_CASE_TRACEABILITY.md) · [ADR 16](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)

---

## Table of Contents

- [Key Features (v3.12.0)](#-key-features-v3120)
- [Workflows by Functional Affinity (GUI & CLI)](#-workflows-by-functional-affinity-gui--cli)
- [Repository Navigation](#-repository-navigation)
- [Installation & Setup](#-installation--setup)
- [3rd-Party Dependencies & Consuming Target Tools](#-3rd-party-dependencies--consuming-target-tools)
- [Changelog (v3.12.0)](#-changelog-v3120)

---

## ⚡ Key Features (v3.12.0)

NotebookBridge streamlines ingestion into 3 core capabilities, backed by OS-native schedulers, local Playwright headless scraping, and $0.00 cost inference via bundled tools.

---

## 🧭 Workflows by Functional Affinity (GUI & CLI)

NotebookBridge workflows are structured around **5 Primary Destinations** and consolidated settings.

- **Add & Sync Sources**: 3-screen standalone wizard (**Choose Sources** -> **Clean, Compact & Inspect** with lossless round-trip verification -> **Choose Destinations & Sync** to target-agnostic Source Library folders and 0, 1, or N targets).
- **Source Library**: Search, filter, pull from targets (`notebookbridge pull`), and organize local uncompacted Markdown sources tracked in `sync_ledger.json`.
- **Compact a Notebook**: Shrink oversized notebooks in-place or via a new target with **Preview & Confirm** and lossless verification.
- **Merge Notebooks**: Deduplicate and unify multiple notebooks with **Preview & Confirm** collision guards and optional export.
- **Settings & Tools**: Zero-PII **Setup & Preferences**, unified **Connections & Auth**, **Activity Log & Metrics**, and **Diagnostics & Bug Report** (including 1-click **`Create GitHub Issue`**).

**CLI Subcommands (`notebookbridge <cmd>`):** `auth`, `backup`, `bug-report`, `compact`, `consolidate`, `extract-notebook`, `gui`, `library`, `merge`, `pull`, `recommend`, `setup`, `sync-state`, `test-health`, `watch`, `web-dashboard` (see [CLI Use-Case Guide](docs/USE_CASES_CLI.md) and [Target Import & Export Guide](docs/TARGET_IMPORT_EXPORT_GUIDE.md)).

For full workflow diagrams and step-by-step details, see:
- [docs/USE_CASES_GUI.md](docs/USE_CASES_GUI.md) (Desktop GUI)
- [docs/USE_CASES_CLI.md](docs/USE_CASES_CLI.md) (CLI & Headless Automation)

---

## 🗂️ Repository Navigation

| Directory | Purpose & Documentation |
| :--- | :--- |
| `docs/` | [docs/README.md](docs/README.md) — Architecture (`smart-docs` C4 / 4+1 views), ADRs (`WSJF 0009`), and EGM designs |
| `src/` | [src/README.md](src/README.md) — Core domain entities, adapters, and Flet GUI views |
| `tests/` | [tests/README.md](tests/README.md) — BDD Gherkin `.feature` specifications (`pytest-bdd`) |
| `scripts/` | [scripts/README.md](scripts/README.md) — Bash validation (`validate_all.sh`), packaging, and CI hooks |
| `packaging/` | [packaging/README.md](packaging/README.md) — PyInstaller `.spec` and Linux `.deb`/`.rpm` definitions |
| `.github/` | [.github/README.md](.github/README.md) — [GitHub Actions](https://github.com/features/actions) CI/CD and release pipelines |

---

## 📦 Installation & Setup

### Quick Start Package Installation Matrix

| OS | Format | Install Command | Verify Integrity |
| :--- | :--- | :--- | :--- |
| **Ubuntu / Debian** | `.deb` | `curl -L <url> -o notebookbridge_3.12.0-1_all.deb && sudo apt install ./notebookbridge_3.12.0-1_all.deb` | `dpkg -l | grep notebookbridge` |
| **RHEL / Fedora** | `.rpm` | `curl -L <url> -o notebookbridge-3.12.0-1.x86_64.rpm && sudo yum install ./notebookbridge-3.12.0-1.x86_64.rpm` (or `dnf`) | `rpm -qa | grep notebookbridge` |
| **macOS / Windows** | GUI App | Download latest v3.12.0 executable or --tag v3.12.0 and run. | See GUI Diagnostics. |
| **Any (Python)** | `.whl` / `uv` | `pip install notebookbridge-3.12.0-py3-none-any.whl` (or `pipx`) | `notebookbridge --version` |
| **Any (Container)** | [Docker](https://www.docker.com) | `docker run -p 8000:8000 ghcr.io/markmaxey/notebookbridge` (or `podman`) | Navigate to `http://localhost:8000` |

> **macOS Support Tier (Best-Effort / Unsigned):** macOS builds are currently unsigned (`APPLE_DEVELOPER_ID` not configured). If Gatekeeper quarantines a downloaded binary, clear the quarantine attribute before running: `xattr -dr com.apple.quarantine ./dist/notebookbridge` (or the extracted app folder).

> *Developers:* Use `verify_published_packages.py` or `test_published_packages_probe.py` to validate distribution artifacts locally.

---

## 🧱 3rd-Party Dependencies & Consuming Target Tools

**Consuming Target Tools:** Google NotebookLM, Obsidian, Logseq, AnythingLLM, LocalRAG, Playwright.

**Core 3rd-Party Dependencies (Python):** beautifulsoup4, cryptography, fastapi, [Flet](https://flet.dev), flet-desktop, flet-web, httpx, openpyxl, pdfplumber, pillow (bundled for OCR, no heavy computer vision libraries required), platformdirs, [Playwright](https://playwright.dev), [PyInstaller](https://pyinstaller.org), pysocks, pytesseract, python-docx, python-pptx, pyyaml, tenacity, trafilatura, uvicorn, websockets, faster-whisper.

---

## 📝 Changelog (v3.12.0)

See [CHANGELOG.md](CHANGELOG.md) for full historical release notes.
