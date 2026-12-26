# NotebookBridge

[![Latest Release](https://img.shields.io/github/v/release/markmaxey/notebookbridge?label=download&color=2563eb)](https://github.com/markmaxey/notebookbridge/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml)](https://github.com/markmaxey/notebookbridge/actions)

**Stop copy-pasting scattered PDFs, notes, web pages, emails, and podcasts into your AI notebooks.**

NotebookBridge turns messy local folders and online sources into **clean, deduplicated, searchable Markdown** and syncs them directly into **[Google NotebookLM](https://notebooklm.google.com)**, **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**, **[AnythingLLM](https://anythingllm.com)**, or your own **Local RAG** — all locally at **$0.00 AI API cost**.

> **[Download Latest Release](https://github.com/markmaxey/notebookbridge/releases/latest)** · **[GUI Quick Start](docs/QUICKSTART_GUI.md)** · **[CLI Quick Start](docs/QUICKSTART_CLI.md)** · **[Target Import & Export Guide](docs/TARGET_IMPORT_EXPORT_GUIDE.md)**

---

## Table of Contents

- [Why Use NotebookBridge?](#why-use-notebookbridge)
- [Quick Install](#quick-install)
- [What You Can Do](#what-you-can-do)
- [Choose How You Run It](#choose-how-you-run-it)
- [Documentation & Guides](#documentation--guides)
- [For Contributors](#for-contributors)
- [Changelog](#changelog)

---

## Why Use NotebookBridge?

AI notebooks are great *after* your research is tidy. Getting everything there cleanly is the hard part. NotebookBridge handles the messy work before and around your tools:

- **Ingest almost anything:** PDFs, Word/Excel/PowerPoint files, Markdown folders, web pages, bookmarks, emails, and audio/podcasts (local transcription via `faster-whisper`, no cloud API bill).
- **Zero surprise token bills:** Deduplication, compaction, frontmatter cleanup, and OCR run locally on your machine at **$0.00 LLM token cost**.
- **Preview before you sync:** A Master-Detail Desktop File Explorer shows extracted text, low-yield PDF warnings, file metadata, and SHA-256 digests backed by a fast two-tier scan cache.
- **Sync once, use everywhere:** Keep a single local Markdown Source Library and push to 0, 1, or many destinations — or pull changes back to keep everything in sync.
- **Private & resilient:** No telemetry, no account required for local workflows, atomic file writes, and safe preview/confirm guards before modifying or merging notebooks.

---

## Quick Install

Grab the prebuilt app from **[GitHub Releases](https://github.com/markmaxey/notebookbridge/releases/latest)** — no Python setup required for desktop installers:

| Platform | Download / Install | Notes |
| :--- | :--- | :--- |
| **Windows** | [Download Windows Release (`releases/latest`)](https://github.com/markmaxey/notebookbridge/releases/latest) | Per-user installer (`.msi` / `.zip`). Signing via SignPath.io Foundation is in progress; until active, SmartScreen may show a warning. |
| **macOS** | [Download macOS Release (`releases/latest`)](https://github.com/markmaxey/notebookbridge/releases/latest) | Intel (`x86_64`) primary; Apple Silicon (`arm64`) best-effort. If unsigned, clear quarantine with `xattr -dr com.apple.quarantine ./notebookbridge`. |
| **Ubuntu / Debian** | [Download `.deb` (`releases/latest`)](https://github.com/markmaxey/notebookbridge/releases/latest) | Install with `sudo apt install ./notebookbridge-linux-x86_64.deb`. |
| **RHEL / Fedora** | [Download `.rpm` (`releases/latest`)](https://github.com/markmaxey/notebookbridge/releases/latest) | Install with `sudo dnf install ./notebookbridge-*.rpm`. |
| **Python ([uv](https://docs.astral.sh/uv/) / wheel)** | `uv tool install notebookbridge` *(or download the `.whl` from [Releases](https://github.com/markmaxey/notebookbridge/releases/latest))* | Verify with `notebookbridge --version`. |
| **[Docker](https://www.docker.com)** | `docker run -p 8000:8000 ghcr.io/markmaxey/notebookbridge` | Open `http://localhost:8000` in your browser. |

Need step-by-step screenshots and first-run setup? Jump to the **[GUI Quick Start Guide](docs/QUICKSTART_GUI.md)** or **[CLI Quick Start Guide](docs/QUICKSTART_CLI.md)**.

---

## What You Can Do

Every workflow is available in both the Desktop GUI and the CLI:

1. **Add & Sync Sources** — Guided 3-step wizard: **Choose Sources** → **Clean, Compact & Inspect** (with lossless round-trip verification) → **Choose Destinations & Sync**.
2. **Source Library & File Explorer** — Browse large local folders fast with a persisted two-tier scan cache, click any row to inspect full extracted **Content** and **Metadata** without losing your checkbox selection, pull from targets (`notebookbridge pull`), and run **Force Rescan** whenever files change in place.
3. **Compact a Notebook** — Shrink oversized notebooks in-place or into a new notebook with **Preview & Confirm**.
4. **Merge Notebooks** — Combine and deduplicate multiple notebooks safely with collision guards and optional export.
5. **Settings & Tools** — Manage presets, connections, activity logs, and one-click bug reports (including `Create GitHub Issue`).

---

## Choose How You Run It

- **Desktop App (Windows, macOS, Linux):** Native-feeling [Flet](https://flet.dev) GUI (`notebookbridge-gui`).
  - **Unsigned Desktop Downloads (Windows & macOS):** The downloadable Windows and macOS apps are not yet digitally signed. Because they don't carry a commercial publisher signature, your computer may show a standard warning the first time you open the app asking you to confirm you want to run it.
    - **Windows:** If you see *"Windows protected your PC"*, click **More info**, then **Run anyway**.
    - **macOS:** If you see a prompt saying the app can't be verified, open **System Settings → Privacy & Security** and click **Open Anyway**.
- **Web Dashboard:** Run `notebookbridge gui --web` to use the same interface in any browser.
- **CLI & Automation:** Scriptable subcommands including `auth`, `backup`, `bug-report`, `compact`, `consolidate`, `extract-notebook`, `gui`, `library`, `merge`, `pull`, `recommend`, `setup`, `sync-state`, `test-health`, `watch`, and `web-dashboard`.

---

## Documentation & Guides

- [GUI Quick Start Guide](docs/QUICKSTART_GUI.md) · [Desktop GUI Use-Case Guide](docs/USE_CASES_GUI.md)
- [CLI Quick Start Guide](docs/QUICKSTART_CLI.md) · [CLI Use-Case Guide](docs/USE_CASES_CLI.md)
- [Target Import & Export Guide](docs/TARGET_IMPORT_EXPORT_GUIDE.md) ([Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), Local RAG)
- [User Guide](docs/USER_GUIDE.md) · [Use-Case Traceability](docs/USE_CASE_TRACEABILITY.md) · [ADR 16](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)

---

## For Contributors

NotebookBridge uses [uv](https://docs.astral.sh/uv/), [pytest](https://docs.pytest.org) / [pytest-bdd](https://pytest-bdd.readthedocs.io), [Playwright](https://playwright.dev), [PyInstaller](https://pyinstaller.org), [Ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/), and [GitHub Actions](https://github.com/features/actions).

| Directory | Purpose |
| :--- | :--- |
| `docs/` | [docs/README.md](docs/README.md) — Architecture, ADRs, and design specs |
| `src/` | [src/README.md](src/README.md) — Core services, adapters, and GUI views |
| `tests/` | [tests/README.md](tests/README.md) — 100% Gherkin `.feature` BDD suites |
| `scripts/` | [scripts/README.md](scripts/README.md) — Validation (`validate_all.sh`), packaging, and doc checks |
| `packaging/` | [packaging/README.md](packaging/README.md) — PyInstaller `.spec` and Linux package definitions |
| `.github/` | [.github/INDEX.md](.github/INDEX.md) — CI/CD and release workflows |

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release history and notes.
