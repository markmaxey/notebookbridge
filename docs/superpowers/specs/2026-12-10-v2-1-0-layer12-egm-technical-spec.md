# Technical Specification: Layer 12 Net-New Features (v2.1.0)

## Overview & Objectives

Layer 12 introduces four major features to NotebookBridge:
1. **Recursive Document URL Link Scraper & Loop Protection (`12.1`)**: Automatically extracts embedded web links from processed documents, recursively crawls discovered pages, prevents infinite loops via canonicalization and visited graph tracking, and enforces configurable `max_pages_per_domain` caps.
2. **Semantic Topic Clustering & Auto-Categorization Pipeline (`12.2`)**: Groups extracted `SourceDocument` entities into thematic sub-bundles based on term-frequency vector similarity before consolidation into target notebooks.
3. **Bidirectional Multi-Target Sync & Webhook Relay Hub (`12.3`)**: Dispatches async webhooks and sync events to remote endpoints (Obsidian, Notion, GitHub, custom HTTP webhooks) on source consolidation.
4. **Encrypted Team Bundle Exporter & RBAC Workspace Vault (`12.4`)**: Client-side AES-256 / Fernet encrypted packaging for preset bundles and shared team workspace configurations with role-based access control metadata.

---

## Technical Architecture & Module Design

### 12.1 Recursive URL Link Crawler (`src/notebooklm/extractors/recursive_url_crawler.py`)

- **Domain Responsibilities**:
  - Extract HTML anchor `<a href="...">` links from scraped/parsed document bodies.
  - Normalize and canonicalize URLs (strip query params where configured, resolve relative URLs against base domain).
  - Track visited graph (`Set[str]`) across traversal depths.
  - Enforce per-domain page limits (`max_pages_per_domain: int = 10`) and maximum crawl depth (`max_depth: int = 2`).
  - Integrate with `DynamicWebScraper` and `EthicalCrawlingPolicy`.

### 12.2 Semantic Topic Clustering (`src/notebooklm/services/semantic_clustering.py`)

- **Domain Responsibilities**:
  - Calculate term frequency & document frequency (TF-IDF vector representation) for `SourceDocument` text bodies.
  - Compute cosine similarity matrix between document vectors.
  - Group documents into cluster sub-bundles (`TopicCluster`) based on configurable similarity threshold (`threshold: float = 0.3`).
  - Provide fallback for unassigned documents.

### 12.3 Webhook Relay Hub (`src/notebooklm/adapters/webhook_relay.py`)

- **Domain Responsibilities**:
  - Accept `ConsolidatedSource` batch events and construct structured JSON webhook payloads containing `bundle_id`, `source_ids`, `content_hash`, and timestamp.
  - Dispatch async/sync HTTP POST notifications to registered webhook URLs with signature verification (HMAC-SHA256 headers).
  - Handle exponential backoff retries on 5xx responses.

### 12.4 Encrypted Team Vault & RBAC (`src/notebooklm/presets/encrypted_vault.py`)

- **Domain Responsibilities**:
  - Encrypt preset pipeline configurations and consolidated archive bundles using `Fernet` / `AES-256` key derivation (PBKDF2 HMAC SHA-256).
  - Embed RBAC permissions metadata (`owner`, `read_only`, `allowed_roles`) into the `.vault` envelope header.
  - Provide safe decrypt and load methods with passkey validation.

---

## Pre-Mortem Audit & Hardening Actions

| Module | Potential Failure Mode | Hardening Action |
| :--- | :--- | :--- |
| **`recursive_url_crawler`** | Runaway link crawling causing OOM or IP ban | Strict per-domain page cap (`max_pages_per_domain`), visited set, and ethical crawl policy checking before each fetch |
| **`semantic_clustering`** | Sparse text causing zero vector magnitude (division by zero) | Zero-vector fallback handling returning single-document clusters |
| **`webhook_relay`** | Webhook target server down causing blocked execution | Non-blocking background dispatch with timeout guard |
| **`encrypted_vault`** | Passkey mismatch throwing cryptic decryption errors | Decryption exception mapping (`VaultDecryptionError`) with explicit PII-scrubbed validation messages |

---

## Verification & Quality Gates

All modules must meet the standard verification rules:
- Executable Gherkin `.feature` BDD tests under `tests/features/` with step definitions in `tests/step_defs/`.
- Zero-context Goldfish review compliance.
- `uv run pytest` (100% passing).
- `uv run ty check` (zero type errors).
- `uv run ruff check .` (zero lint issues).
