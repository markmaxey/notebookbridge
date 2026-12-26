# NotebookBridge Desktop Help Guide

Welcome to **NotebookBridge**. This plain-English guide explains every screen, button, sign-in prompt, and troubleshooting step in the desktop app.

## Table of Contents

- [1. Getting Started & Trusting the Installer](#1-getting-started--trusting-the-installer)
- [2. Add & Sync Sources (3-Step Wizard)](#2-add--sync-sources-3-step-wizard)
- [3. Source Library](#3-source-library)
- [4. Compact a Notebook](#4-compact-a-notebook)
- [5. Merge Notebooks](#5-merge-notebooks)
- [6. Settings, Connections & Diagnostics](#6-settings-connections--diagnostics)
- [7. Automatic Transcription & OCR Fallback Notices](#7-automatic-transcription--ocr-fallback-notices)

---

<a id="getting-started"></a>
## 1. Getting Started & Trusting the Installer

NotebookBridge ships as a fast standalone desktop app (`.msi` / `.zip` on Windows, `.dmg` / `.tar.gz` on macOS, `.deb` / `.rpm` / `.tar.gz` on Linux) that launches directly without terminal setup.

Because the Windows and macOS downloads are not yet digitally signed, your computer may show a standard warning the first time you open the app asking you to confirm that you want to run it:

- **Windows SmartScreen Notice:** If Windows shows *"Windows protected your PC"*, click **More info** and then **Run anyway**.
- **macOS Gatekeeper Notice:** If macOS says the app can't be verified, open **System Settings -> Privacy & Security** and click **Open Anyway**.
- **Browser Sign-In Setup:** When you sign into [Google NotebookLM](https://notebooklm.google.com) or [Google Drive](https://drive.google.com), NotebookBridge uses your installed Microsoft Edge or Google Chrome automatically—or offers a 1-click browser component download saved in your local cache folder.

---

<a id="add-sync-sources"></a>
<a id="step-1-choose-sources"></a>
## 2. Add & Sync Sources (3-Step Wizard)

### Step 1: Choose Sources

Pick one source tab at a time. Every item you stage stays in your **Staged Sources** list even as you switch tabs:

- **Local Files & Folders:** Click **Select Files** or **Select Folder** to scan PDFs, Word/PowerPoint/Excel files, Markdown, HTML, and images automatically. Scanned image-only PDFs automatically run local [Tesseract](https://github.com/tesseract-ocr/tesseract) text recognition (OCR). If a [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) file is stored cloud-only and hasn't finished downloading, NotebookBridge lists it clearly with a **Download & Retry** option instead of importing an empty file.
- **URL:** Paste a webpage link to download clean readable text in the background (with live progress and a **Cancel** button). Public site `robots.txt` rules are always respected, and unreachable links show a plain-English explanation.
- **Browser Bookmarks:** Import an exported HTML or JSON bookmarks file. All bookmarks start unselected so you can check only the folders or pages you want. Checked links crawl only the bookmarked page by default.
- **Cloud Drives:** Browse [Google Drive](https://drive.google.com), OneDrive, or [Dropbox](https://www.dropbox.com) folders and stage checked files.
- **YouTube & Podcasts:** Search public YouTube, Vimeo, or podcast feeds without API keys, or paste a video/playlist/RSS link. Playlists expand into one staged source per video or episode, combining **Description** and **Transcript**.
- **IMAP Email & Discover Similar:** Pull email threads/attachments or preview recommended web links before choosing which ones to stage.
- **Import from NotebookLM, Obsidian & Connected Apps:** Pull existing sources from Google NotebookLM, [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), or Local RAG.

Click any item in the collapsible **Staged Sources** tree to read its full extracted text and provenance in the **Content Preview** pane before clicking **Next: Clean & Inspect**.

### Step 2: Clean, Compact & Inspect

- Clean extra web navigation clutter, remove duplicate paragraphs, and set your maximum words per bundle (`500,000` max for Google NotebookLM).
- Click **Build & Verify Bundles** to combine sources losslessly without dropping content.
- Use the **Bundle 1 .. N** selector to read every compacted bundle and its member sources. If you have more than 50 bundles, NotebookBridge alerts you before pushing to Google NotebookLM (which allows up to 50 sources per notebook).

### Step 3: Choose Destinations & Sync

- Pick your **Source Library Folder**, choose **Ingestion Mode** (`Full Sync`, `Incremental`, or `Dry Run Only`), and check one or more destinations (Local Source Library, Google NotebookLM, Obsidian, AnythingLLM, Local RAG, or Cloud Backup).
- If a cloud destination isn't signed in yet, click the inline **Sign In** prompt to connect and immediately see your live notebooks or folders.

---

<a id="source-library"></a>
## 3. Source Library

Browse, search, and filter all saved uncompacted documents across folders. Check the items you want and click **Stage Selected Sources** to send them into **Add & Sync Sources**, or safely remove items from a remote notebook or local folder.

---

<a id="compact-notebook"></a>
## 4. Compact a Notebook

Shrink an oversized notebook safely without losing unextractable files (such as audio overviews or locked PDFs):

1. Pick a notebook and click **Dry-Run Preview** to inspect projected word and bundle savings.
2. Choose **Create New Compacted Notebook** (safest default) or **Replace Original Notebook Resources In-Place** (creates a timestamped local backup first).

---

<a id="merge-notebooks"></a>
## 5. Merge Notebooks

Combine two or more notebooks into one clean destination:

1. Check 2 or more source notebooks, enter a destination name, and review **Preview Merge Plan (No Changes Saved)**.
2. Confirm to merge, deduplicate shared paragraphs, and optionally export to Obsidian or Cloud Backup.

---

<a id="settings-tools"></a>
## 6. Settings, Connections & Diagnostics

- **Setup & Preferences:** Choose Light/Dark theme, folder paths, **[Whisper](https://github.com/SYSTRAN/faster-whisper) Model Size** (`base`, `small`, `medium`), and an optional free Google AI Studio API key.
- **Connections & Auth:** Sign in or disconnect Google NotebookLM, Google Drive, OneDrive, Dropbox, Obsidian, AnythingLLM, and IMAP.
- **Diagnostics & Bug Report:** Run **Run Preflight Health Check**, export an anonymized `diagnostics.zip`, or click **Create GitHub Issue** from any error banner.

---

<a id="transcription-notices"></a>
## 7. Automatic Transcription & OCR Fallback Notices

When transcribing YouTube, Vimeo, or podcast items without captions, NotebookBridge tries the highest-accuracy source first:

1. **Native Captions / Transcripts** (YouTube captions, Vimeo WebVTT, podcast transcript tags)
2. **Optional Free Google AI Studio Key** (if configured in **Settings & Tools**)
3. **Google NotebookLM Sign-In** (prompts sign-in right when needed)
4. **Local Offline Fallback (`faster-whisper` / Tesseract OCR)**

If you skip Google sign-in and NotebookBridge falls back to local transcription or OCR, a clear **Fallback Notice** appears so you always know which method ran and can click **Sign in to Google** anytime for higher accuracy.
