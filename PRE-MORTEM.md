# Pre-Mortem Report

**Scope:** `src/notebooklm/`
**Date:** December 9, 2026

## Table of Contents

- [Summary](#summary)
- [Post-Mortems](#post-mortems)
  - [1. Silent Bundle Overflow from Decoupled Header Formatting in Chunk Consolidation](#1-silent-bundle-overflow-from-decoupled-header-formatting-in-chunk-consolidation)
  - [2. Upstream Sync Failure via Unvalidated String Fallback in Content Hash Coercion](#2-upstream-sync-failure-via-unvalidated-string-fallback-in-content-hash-coercion)
  - [3. Total State Persistence Wipeout on Corrupted JSON Repository Load](#3-total-state-persistence-wipeout-on-corrupted-json-repository-load)
  - [4. Remote API Rejection from Token Window Spills via Whitespace Word-Count Assumptions](#4-remote-api-rejection-from-token-window-spills-via-whitespace-word-count-assumptions)
  - [5. Cross-Partition Disk Space Exhaustion Unnoticed by Preflight Validator](#5-cross-partition-disk-space-exhaustion-unnoticed-by-preflight-validator)
  - [6. Bundle ID Collisions Under Non-Unique Notebook Slugification](#6-bundle-id-collisions-under-non-unique-notebook-slugification)
- [Themes and Recommendations](#themes-and-recommendations)
  - [Systemic Patterns](#systemic-patterns)
  - [Architectural Recommendations](#architectural-recommendations)

## Summary

This pre-mortem analysis evaluates the production codebase in `src/notebooklm/` (`domain/`, `adapters/`, `services/`, and `cli.py`). The domain models and services are cleanly structured with high testability and strong typing. However, several implicit invariants, decoupled formatting calculations, silent error fallbacks, and storage assumptions create fragility against future maintenance edits. Across 6 fictional incident scenarios, the dominant themes center around **decoupled invariants between formatting and word-counting**, **silent fallback behavior when handling malformed inputs**, **broad exception suppression during state deserialization**, and **whitespace tokenization assumptions**.

---

## Post-Mortems

### 1. Silent Bundle Overflow from Decoupled Header Formatting in Chunk Consolidation

**Severity:** High
**Component:** [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py) (`ConsolidationService._split_document_content`, `consolidate`, `_format_doc_markdown`)
**Fragility type:** Invisible invariants

#### What happened

After a minor feature release adding source provenance footers and metadata headers to consolidated Markdown outputs, NotebookLM ingestion began failing with HTTP 400 Payload Too Large errors on long documents. Inspection showed that consolidated bundles produced by `ConsolidationService` were exceeding the `max_words` limit (500,000 words) by up to 2,500 words per chunk.

#### The change that caused it

A developer added source metadata (source URL, author, and timestamp) to the top of formatted markdown documents in `_format_doc_markdown`:

```python
@staticmethod
def _format_doc_markdown(doc: SourceDocument) -> str:
    return (
        f"# {doc.title}\n"
        f"**Source URL:** {doc.metadata.source_url}\n"
        f"**Author:** {doc.metadata.author}\n"
        f"**Created:** {doc.metadata.created_at}\n\n"
        f"{doc.content}"
    )
```

The change passed code review and unit tests because the developer updated `_format_doc_markdown` and its unit test without realizing that `_split_document_content` contained a separate, hardcoded header word-cost calculation.

#### Why it broke

In [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py), `_split_document_content` calculates word chunk size using an implicit, hardcoded formula:

```python
header_word_cost = len(doc.title.split()) + 3
effective_cap = max(1, cap - header_word_cost)
```

The constant `+ 3` assumed the header was strictly `"# {doc.title} (Part {chunk_idx})\n\n"`. When the metadata fields were added to document formatting, the actual header cost grew by 15–20 words per chunk, but `header_word_cost` in `_split_document_content` remained fixed at `len(doc.title.split()) + 3`. Consequently, `effective_cap` calculated an overly optimistic word capacity, causing every chunk to overflow the `max_words` boundary.

#### How it was caught

Unit tests for `_split_document_content` tested splitting logic in isolation against `doc.content` strings without checking the combined `word_count` of the resulting `ConsolidatedSource` aggregate. The issue was only discovered when NotebookLM's upstream ingestion API rejected the oversized payload in production.

#### Hardening suggestions

1. Unify formatting and word-count calculation into a single helper method (e.g. `_format_chunk(doc, chunk_text, chunk_idx)`) so formatting logic is never duplicated across methods.
2. Add an explicit assertion at the end of `consolidate()` verifying that every returned `ConsolidatedSource` satisfies `bundle.word_count <= cap`.

---

### 2. Upstream Sync Failure via Unvalidated String Fallback in Content Hash Coercion

**Severity:** High
**Component:** [src/notebooklm/domain/state.py](src/notebookbridge/domain/state.py) (`_coerce_content_hash`), `src/notebooklm/cli.py` (`handle_sync_state`)
**Fragility type:** Coincidental correctness / Load-bearing defaults

#### What happened

A CLI integration pipeline updating state entries via `notebooklm sync-state --content-hash <HASH>` reported 100% sync success, but subsequent `is_synced()` checks always returned `False`. Upstream systems re-uploaded duplicate documents on every pipeline run, generating unnecessary remote API calls and duplicate notebook entries.

#### The change that caused it

A developer integrated an external CI tool that computed SHA-256 hashes using uppercase hexadecimal formatting (e.g., `5F3A...`). The developer invoked the CLI with these hashes without converting them to lowercase first:

```bash
notebooklm sync-state --source-id doc_123 --content-hash 5F3A4B...
```

#### Why it broke

In [src/notebooklm/domain/state.py](src/notebookbridge/domain/state.py), `_coerce_content_hash` coerces strings into `ContentHash` instances:

```python
def _coerce_content_hash(val: ContentHash | str) -> ContentHash:
    if isinstance(val, ContentHash):
        return val
    if HASH_HEX_REGEX.match(val):
        return ContentHash.from_string(val)
    return ContentHash.from_payload(val)
```

`HASH_HEX_REGEX` is defined as `re.compile(r"^[0-9a-f]{64}$")` (strictly lowercase). When passed `5F3A...` (uppercase), `HASH_HEX_REGEX.match()` evaluated to `None`. Instead of raising a `ValidationError` or normalizing the hex string, `_coerce_content_hash` silently fell back to `ContentHash.from_payload("5F3A...")`, computing the SHA-256 hash of the 64-character uppercase ASCII string itself.

The state repository saved the SHA-256 hash of the hash string. When downstream code later queried `is_synced("doc_123", lowercase_hash)`, the stored hash (`hash("5F3A...")`) failed to match the actual document payload hash (`5f3a...`).

#### How it was caught

No error was raised during `sync-state` execution because the silent fallback returned a valid `ContentHash`. The bug manifested as continuous re-ingestion in production logs.

#### Hardening suggestions

1. Normalize input strings with `.strip().lower()` before testing `HASH_HEX_REGEX`.
2. Do not fall back to `from_payload()` if a string appears to be an attempted hex hash (e.g., 64 hex characters regardless of case, or if a dedicated flag/type indicates it is a hash string). Raise `ValidationError` for invalid hex strings instead of silently hashing them.

---

### 3. Total State Persistence Wipeout on Corrupted JSON Repository Load

**Severity:** Critical
**Component:** [src/notebooklm/adapters/json_state.py](src/notebookbridge/adapters/json_state.py) (`JsonStateRepository.load`, `JsonStateRepository.save`)
**Fragility type:** Non-atomic compound operations / Invisible invariants

#### What happened

During a cloud node restart, an in-flight write to `state.json` was interrupted, leaving a 0-byte truncated file on disk. Upon service recovery, `JsonStateRepository.load()` initialized an empty state, and the first subsequent `save()` call overwrote `state.json` with a single entry, permanently erasing state tracking for over 50,000 previously ingested documents.

#### The change that caused it

A developer added an automated background sync daemon that invoked `repo.load()`, registered new sources, and called `repo.save()` every 30 seconds.

#### Why it broke

In [src/notebooklm/adapters/json_state.py](src/notebookbridge/adapters/json_state.py), `JsonStateRepository.load()` suppresses all JSON parsing and OS errors:

```python
if not self.file_path.exists():
    return IngestionState()

try:
    with self.file_path.open(encoding="utf-8") as f:
        data = json.load(f)
except (json.JSONDecodeError, OSError):
    return IngestionState()
```

When `state.json` was truncated to 0 bytes by a disk interruption, `json.load(f)` raised `json.JSONDecodeError`. `load()` caught the exception and returned a brand-new, empty `IngestionState()`.

When the daemon called `state.register_source(...)` and `repo.save(state)`, `save()` atomically replaced `state.json` with a JSON file containing only the newly registered entry. The previous 50,000 entries were permanently destroyed because `load()` masked a missing/corrupted file as an empty state.

#### How it was caught

Users reported that NotebookLM began re-processing historical documents from scratch. Database inspection showed `state.json` size dropped from 8 MB to 150 bytes.

#### Hardening suggestions

1. Distinguish between a non-existent file (`not self.file_path.exists()`) and a corrupted file (`JSONDecodeError`). Raise `StateError` or crash when a state file exists but cannot be parsed.
2. Keep a backup copy (e.g., `state.json.bak`) during atomic writes and attempt recovery before falling back to empty state.

---

### 4. Remote API Rejection from Token Window Spills via Whitespace Word-Count Assumptions

**Severity:** Medium
**Component:** [src/notebooklm/domain/models.py](src/notebookbridge/domain/models.py) (`SourceDocument.word_count`, `ConsolidatedSource.word_count`), [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py) (`ConsolidationService`)
**Fragility type:** Assumptions baked into data transformations

#### What happened

Processing a collection of technical documentation containing base64-encoded inline images and large JSON benchmark dumps resulted in NotebookLM context window errors, despite `ConsolidationService` reporting word counts well under the 500,000 word limit.

#### The change that caused it

A user ingested API documentation containing embedded base64 data URIs (`data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA...`) spanning 2 MB of contiguous characters without whitespace.

#### Why it broke

In [src/notebooklm/domain/models.py](src/notebookbridge/domain/models.py) and [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py), document sizing relies exclusively on whitespace splitting:

```python
@property
def word_count(self) -> int:
    return len(self.content.split())
```

A 2 MB base64 string without spaces evaluates to a word count of `1`. However, LLM tokenizers (such as BPE) break a 2 MB base64 string into approximately 500,000 tokens. As a result, a document with a calculated "word count" of 1,000 words consumed over 600,000 LLM tokens, overflowing the NotebookLM context window.

#### How it was caught

NotebookLM ingestion failed with `context_length_exceeded` errors during remote source processing.

#### Hardening suggestions

1. Implement character-length safety caps alongside word counts (e.g., capping chunks at `min(max_words, max_chars // 5)`).
2. Strip or truncate long non-whitespace tokens (such as base64 URIs) during consolidation preprocessing.

---

### 5. Cross-Partition Disk Space Exhaustion Unnoticed by Preflight Validator

**Severity:** Medium
**Component:** [src/notebooklm/services/validation.py](src/notebookbridge/services/validation.py) (`PreflightValidator.check_environment_health`)
**Fragility type:** Load-bearing defaults / Assumptions baked into data transformations

#### What happened

A production worker process failed mid-job with `No space left on device` while writing temporary consolidation files to `/tmp/notebooklm_builds/`, despite `PreflightValidator.check_environment_health()` reporting 50 GB of available disk space at application startup.

#### The change that caused it

A deployment refactoring moved the application workspace to a secondary mount (`/var/app/` on `/dev/sdb1`), while the OS temporary directory (`/tmp`) remained on a small root partition (`/dev/sda1` with 500 MB free).

#### Why it broke

In [src/notebooklm/services/validation.py](src/notebookbridge/services/validation.py):

```python
def check_environment_health(
    self,
    path: str | Path = ".",
    min_disk_gb: float | None = None,
) -> ValidationResult:
```

The health check defaults `path` to `"."` (the current working directory). `PreflightValidator` checked the current working directory (`/var/app/`) which had 50 GB free, but did not check the path where temporary output files were actually created (`/tmp`).

#### How it was caught

The application crashed during peak load when `/tmp` ran out of disk space, while preflight health logs showed `check_environment_health: PASSED`.

#### Hardening suggestions

1. Allow passing a list of target paths (e.g., `paths=[workspace_dir, temp_dir]`) to `check_environment_health()`.
2. Inspect `tempfile.gettempdir()` as part of standard pre-flight validation.

---

### 6. Bundle ID Collisions Under Non-Unique Notebook Slugification

**Severity:** Medium
**Component:** [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py) (`ConsolidationService._slugify`, `consolidate`)
**Fragility type:** Stringly-typed contracts / Invisible invariants

#### What happened

When consolidating documents for two distinct notebooks named `"AI Safety & Alignment"` and `"AI Safety / Alignment"`, the generated bundle IDs collided (`ai_safety_alignment_bundle_1`). State tracking entries for the second notebook overwritten the entries of the first notebook.

#### The change that caused it

A team introduced multi-notebook batch processing where notebooks with human-entered titles were processed concurrently into a shared state repository.

#### Why it broke

In [src/notebooklm/services/consolidation.py](src/notebookbridge/services/consolidation.py):

```python
@staticmethod
def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[-\s]+", "_", cleaned).strip("_") or "notebook"
```

`_slugify` strips all punctuation (including `&` and `/`) and converts spaces/hyphens to underscores. Both `"AI Safety & Alignment"` and `"AI Safety / Alignment"` sanitize to the exact same slug: `"ai_safety_alignment"`.

The resulting bundle IDs (`f"{slug}_bundle_{bundle_idx}"`) matched identically across both notebooks. When registered in `IngestionState`, the state entries for the second notebook overwrote the state entries for the first.

#### How it was caught

State queries for `"AI Safety & Alignment"` documents returned NotebookLM IDs belonging to `"AI Safety / Alignment"`.

#### Hardening suggestions

1. Include a short hash of the raw `notebook_name` or unique notebook ID in `bundle_id` (e.g., `f"{slug}_{hash_prefix}_bundle_{bundle_idx}"`).
2. Require caller-provided unique notebook identifiers rather than deriving identifiers from display titles.

---

## Themes and Recommendations

### Systemic Patterns

1. **Silent Fallback Culture:** Multiple components (`_coerce_content_hash`, `JsonStateRepository.load`, `_slugify`) default to silent fallbacks when encountering unexpected or invalid inputs. Converting invalid inputs into plausible-looking defaults masks errors until they cause downstream state corruption.
2. **Decoupled Formatting and Sizing:** Formatting logic (`_format_doc_markdown`) and sizing logic (`_split_document_content`) are separated across static helper functions with implicit constants (`+ 3`). Changes to one do not trigger compiler or test failures in the other.
3. **Representation vs. Value Mismatch:** String coercions (such as `str(dataclass)`) assume string conversion produces raw values rather than Python repr strings.

### Architectural Recommendations

* **Enforce Strict Validation at Boundaries:** Replace silent fallback parsing in `_coerce_content_hash` and `JsonStateRepository.load` with explicit error propagation (`ValidationError`, `StateError`).
* **Implement Direct `__str__` Contracts on Value Objects:** Implement `__str__` on `ContentHash` returning `self.hash_value` to guarantee that string formatting yields hex strings across all serializations.
* **Encapsulate Invariants in Aggregates:** Validate bundle word limits inside `ConsolidatedSource.__post_init__` so invalid aggregates cannot be instantiated regardless of formatting changes in `ConsolidationService`.
