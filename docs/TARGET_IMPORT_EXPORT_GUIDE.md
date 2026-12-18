<a id="target-import-export"></a>
# NotebookBridge Target Import & Export Guide

Step-by-step push and pull workflows for synchronizing your target-agnostic **Source Library** with **[Google NotebookLM](https://notebooklm.google.com)**, **[Obsidian](https://obsidian.md)** (and **[Logseq](https://logseq.com)**), **[AnythingLLM](https://anythingllm.com)**, and **Local RAG** using the **[Flet](https://flet.dev)** Desktop GUI (`Add & Sync Sources` 3-screen wizard) and the **[uv](https://docs.astral.sh/uv/)** CLI (`notebookbridge pull`, `notebookbridge consolidate`).

## Table of Contents

- [1. Target-Agnostic Source Library & Sync Ledger Overview](#1-target-agnostic-source-library--sync-ledger-overview)
- [2. Google NotebookLM (Push & Pull)](#2-google-notebooklm-push--pull)
- [3. Obsidian Vaults (Push & Pull)](#3-obsidian-vaults-push--pull)
- [4. AnythingLLM Workspaces (Push & Pull)](#4-anythingllm-workspaces-push--pull)
- [5. Local RAG Collections (Push & Pull)](#5-local-rag-collections-push--pull)
- [6. 3-Way Conflict Resolution & Metadata Audit](#6-3-way-conflict-resolution--metadata-audit)

---

## 1. Target-Agnostic Source Library & Sync Ledger Overview

NotebookBridge stores every ingested document once as uncompacted Markdown with YAML frontmatter in your user-chosen **Library Folder** inside `workspace_dir`, backed by content-addressed blobs (`.library/blobs/<sha256>`) and [`SyncLedgerService`](../src/notebookbridge/services/sync_ledger.py) (`sync_ledger.json` schema v2). You can push the same sources to one or multiple targets and pull changes back into your Source Library without duplicate local copies.

| Target | Auth / Connection Setup | Push Mechanism | Pull Mechanism |
| :--- | :--- | :--- | :--- |
| **Google NotebookLM** | **Settings & Tools -> Connections** (`Sign in with Browser`) or `notebookbridge auth` | 3-Screen Wizard (`Choose Sources` -> `Clean, Compact & Inspect` -> `Choose Destinations & Sync`) | Wizard **From Connected Apps** or `notebookbridge pull --target notebooklm` |
| **Obsidian** | Vault folder path (Screen 3 JIT or **Settings & Tools**) | Wizard Screen 3 (`Obsidian Vault`) or `notebookbridge consolidate --to-obsidian` | Wizard **From Connected Apps** or `notebookbridge pull --target obsidian` |
| **AnythingLLM** | Workspace endpoint URL & API key (Screen 3 JIT or **Connections**) | Wizard Screen 3 (`AnythingLLM`) or `notebookbridge consolidate --to-anythingllm` | Wizard **From Connected Apps** or `notebookbridge pull --target anythingllm` |
| **Local RAG** | Collection folder / endpoint (Screen 3 JIT or **Connections**) | Wizard Screen 3 (`Local RAG`) or `notebookbridge consolidate --to-local-rag` | Wizard **From Connected Apps** or `notebookbridge pull --target local_rag` |

---

<a id="google-notebooklm"></a>
## 2. Google NotebookLM (Push & Pull)

Powered by **[Playwright](https://playwright.dev)** browser automation in [`PlaywrightNotebookLMGateway`](../src/notebookbridge/adapters/playwright_gateway.py), NotebookBridge executes real NotebookLM browse, upload, and delete operations at `$0.00` API cost.

### Push Sources to Google NotebookLM

1. **Authenticate once:** Open **Settings & Tools -> Connections**, click **Sign in with Browser** next to **Google NotebookLM** (or run `uv run notebookbridge auth --timeout 120` in your terminal), and complete your Google sign-in.
2. **Screen 1 (`Choose Sources`):** Open **Add & Sync Sources**, select one or more source chips (`Local Files & Folders`, `Web URLs & Crawls`, `Browser Bookmarks`, `Cloud Drives`, `YouTube & Podcasts`, `IMAP Email`, `Discover Similar`, or `From Connected Apps`), stage your items, and click **Next: Clean & Inspect**.
3. **Screen 2 (`Clean, Compact & Inspect`):** Configure deduplication, boilerplate removal, and `Max words per bundle` (`500000`), click **Build & Verify Bundles** to run the lossless round-trip verification check (`uncompact(compact(docs)) == docs`), inspect full bundle content via **Inspect Compacted Content**, and click **Next: Choose Destinations & Sync**.
4. **Screen 3 (`Choose Destinations & Sync`):**
   - Pick an existing **Library Folder** or enter a **New or Custom Library Subfolder**.
   - Check **Google NotebookLM**, pick existing notebooks or click **+ Add Destination**, review the **Pre-Update Metadata Audit** (clicking **Auto-Fix Metadata** if prompted), and click **Sync to Targets**.

```bash
# Equivalent headless CLI push to Google NotebookLM
uv run notebookbridge consolidate \
  --notebook-name "Research Vault" \
  --source-file sources_batch.json \
  --max-words 500000
```

### Pull Sources from Google NotebookLM

NotebookBridge automatically uncompacts NotebookLM-packed bundles back into individual Markdown documents (and imports plain user-created sources verbatim) via [`TargetPullService`](../src/notebookbridge/services/target_pull.py):

1. **Via GUI:** In **Add & Sync Sources** (Screen 1), enable **From Connected Apps**, choose **Google NotebookLM**, pick your source notebook and target **Library Folder**, and click **Pull into Library**.
2. **Via CLI:**

```bash
uv run notebookbridge pull \
  --target notebooklm \
  --source "Research Vault" \
  --folder pulled/notebooklm \
  --conflict-policy keep_both \
  --auto-fix-metadata
```

---

<a id="obsidian"></a>
## 3. Obsidian Vaults (Push & Pull)

NotebookBridge exports Markdown files with YAML frontmatter and `[[Source Title]]` wikilinks compatible with Obsidian and Logseq via [`ObsidianTargetProvider`](../src/notebookbridge/gui/targets.py).

### Push Sources to Obsidian

1. **Via GUI:** On Wizard Screen 3 (**Choose Destinations & Sync**), check **Obsidian Vault**, enter or browse for your **Obsidian Vault Directory** (for example `~/Documents/Obsidian/ResearchVault`), and click **Sync to Targets**.
2. **Via CLI:**

```bash
uv run notebookbridge consolidate \
  --notebook-name "Research Vault" \
  --source-file sources_batch.json \
  --to-obsidian \
  --obsidian-vault ~/Documents/Obsidian/ResearchVault
```

### Pull Sources from Obsidian

Import Markdown notes non-destructively from any Obsidian vault folder into your Source Library:

1. **Via GUI:** On Wizard Screen 1, enable **From Connected Apps**, select **Obsidian**, specify your vault folder, and pull notes into your chosen **Library Folder**.
2. **Via CLI:**

```bash
uv run notebookbridge pull \
  --target obsidian \
  --source "ResearchVault" \
  --vault-dir ~/Documents/Obsidian/ResearchVault \
  --folder pulled/obsidian \
  --conflict-policy keep_both
```

---

<a id="anythingllm"></a>
## 4. AnythingLLM Workspaces (Push & Pull)

NotebookBridge integrates with AnythingLLM workspaces via [`AnythingLLMTargetProvider`](../src/notebookbridge/adapters/target_provider.py).

### Push Sources to AnythingLLM

1. **Via GUI:** On Wizard Screen 3 (**Choose Destinations & Sync**), check **AnythingLLM**, provide your **AnythingLLM Endpoint URL** (default `http://localhost:3001/api/v1`) and **AnythingLLM API Key**, select your destination workspace name, and click **Sync to Targets**.
2. **Via CLI:**

```bash
uv run notebookbridge consolidate \
  --notebook-name "engineering-docs" \
  --source-file sources_batch.json \
  --to-anythingllm \
  --target-endpoint http://localhost:3001/api/v1 \
  --target-api-key "$ANYTHINGLLM_API_KEY"
```

### Pull Sources from AnythingLLM

1. **Via GUI:** On Wizard Screen 1, enable **From Connected Apps**, select **AnythingLLM**, verify the endpoint/key, and click **Pull into Library**.
2. **Via CLI:**

```bash
uv run notebookbridge pull \
  --target anythingllm \
  --source "engineering-docs" \
  --endpoint http://localhost:3001/api/v1 \
  --api-key "$ANYTHINGLLM_API_KEY" \
  --folder pulled/anythingllm \
  --conflict-policy keep_both
```

---

<a id="local-rag"></a>
## 5. Local RAG Collections (Push & Pull)

NotebookBridge supports local folder/vector RAG collections via [`LocalRAGTargetProvider`](../src/notebookbridge/adapters/target_provider.py).

### Push Sources to Local RAG

1. **Via GUI:** On Wizard Screen 3 (**Choose Destinations & Sync**), check **Local RAG**, enter your **Local RAG Collection Folder** (for example `research_docs`), and click **Sync to Targets**.
2. **Via CLI:**

```bash
uv run notebookbridge consolidate \
  --notebook-name "research_docs" \
  --source-file sources_batch.json \
  --to-local-rag
```

### Pull Sources from Local RAG

1. **Via GUI:** On Wizard Screen 1, enable **From Connected Apps**, select **Local RAG**, choose the collection folder, and click **Pull into Library**.
2. **Via CLI:**

```bash
uv run notebookbridge pull \
  --target local_rag \
  --source "research_docs" \
  --folder pulled/local_rag \
  --conflict-policy keep_both
```

---

## 6. 3-Way Conflict Resolution & Metadata Audit

- **3-Way Pull Policies (`--conflict-policy`):** When pulling remote updates, NotebookBridge compares `remote_hash`, `ledger_hash`, and `local_hash`:
  - `keep_both` *(default)*: Saves modified remote documents alongside local copies without overwriting edits.
  - `overwrite`: Replaces the local Source Library copy with the remote version and updates `sync_ledger.json`.
  - `skip`: Leaves locally modified files untouched.
  - Add `--dry-run` to preview pull classifications before writing files.
- **Pre-Update Metadata Audit:** Before pushing to any target on Wizard Screen 3 (or via `--auto-fix-metadata` in CLI `consolidate` / `merge` / `pull`), NotebookBridge checks title, origin provenance, timestamps, and content hashes, highlighting mismatches and offering 1-click **Auto-Fix Metadata** repair.

For full GUI and CLI references, see [USER_GUIDE.md](USER_GUIDE.md), [USE_CASES_GUI.md](USE_CASES_GUI.md), and [USE_CASES_CLI.md](USE_CASES_CLI.md).
