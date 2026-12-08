# Glossary & Domain Model

## Bounded Context: NotebookLM Ingestion Software Factory

### Core Domain Concepts

#### Notebook (Aggregate Root)

A target topic collection in NotebookLM (e.g., `Bible`, `Kingdom Investing`, `Me`). Manages a set of Consolidated Sources and enforces capacity boundaries.

#### Source Document (Entity)

An individual item extracted from an external provider (e.g., a web article, an email message, an iPhone text thread, or a chapter of the Bible). Identified by a unique `SourceID` (typically derived from origin URI or unique identifier).

#### Consolidated Source (Entity / Aggregate)

A bundled Markdown file comprising multiple `Source Document`s packaged together to stay within NotebookLM's source size limit (e.g. max ~500,000 words or 200MB limit). Identified by a `ConsolidatedSourceID` and tracked via a content `ContentHash`.

#### Content Hash (Value Object)

An immutable SHA-256 hash calculated from the payload of a `Source Document` or `Consolidated Source`, used to determine whether content has changed and requires a sync.

#### Gated Registration Profile (Value Object)

An immutable value object containing credentials/contact info used by the automated registration service when encountering gated downloads. Supports primary (`Name`: Mark Maxey, `Email`: markmaxey@verizon.net) and secondary (`Email`: tammymaxey@verizon.net) profile configurations.

#### Ingestion State (Aggregate / State Store)

The persisted domain state (stored in `state.json`) recording the mapping between `Source Document`s, `Consolidated Source`s, their `Content Hash`es, and their corresponding NotebookLM internal IDs.

#### Delta Sync (Domain Service / Operation)

The process of comparing current extracted content hashes against the `Ingestion State`, identifying added/modified/deleted content, and executing incremental updates against NotebookLM.

### Dry-Run Execution (Domain Service / Diagnostic Mode)

A non-destructive test mode that verifies external integrations (Google auth, Playwright selectors, gated registration form filling, AOL IMAP verification polling, and document consolidation) and outputs diagnostic logs and screenshots without uploading files to NotebookLM or mutating `state.json`.

---

## Domain Architecture (DDD Contexts & Services)

### 1. Ingestion / Extractor Service (`Domain Service`)

Extracts raw content from specific data sources (Chrome Bookmarks, IMAP AOL Email, iPhone Exports, Web Pages, Bible API/HTML) and maps them into canonical `Source Document` domain entities.

### 2. Consolidation & Packaging Domain Service (`Domain Service`)

Aggregates `Source Document` entities into `Consolidated Source` files based on token/word count rules without splitting individual document boundaries.

### 3. NotebookLM Automation Gateway (`Infrastructure Adapter`)

A Playwright-backed adapter implementing the port to interact with NotebookLM web UI (authentication, notebook creation, source upload, source deletion).

### 4. Registration Automation Adapter (`Infrastructure Adapter`)

A Playwright + IMAP adapter that automates registration on gated websites using the `Gated Registration Profile` and verifies confirmation emails via AOL IMAP.
