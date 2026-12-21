# EGM Design Specification: Capability 42 — Core Reliability & Performance Hygiene

**Date:** 2026-12-20
**Status:** Stage C Draft (Docs-Only Review PR on `docs/cap42-review`)
**Source Register:** [tech-debt-register.md](../../backlog/tech-debt-register.md)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & WSJF Breakdown](#features--wsjf-breakdown)
- [Stage B Pre-Mortem Fragility Summary](#stage-b-pre-mortem-fragility-summary)
- [Module Boundaries & Implementation Contracts](#module-boundaries--implementation-contracts)
- [Tech Debt & P3 Triage Matrix](#tech-debt--p3-triage-matrix)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 42:** *Core Reliability & Performance Hygiene*
- **Capability AC:** *Core ingestion, bundling, scraping, indexing, and monitoring paths enforce ethical per-domain crawl delays, pack bundles strictly within `max_words_per_bundle` (logging oversized documents), keep `10,000+` Markdown workspace refreshes incremental and off the UI thread, surface web dashboard network rejections cleanly, and achieve 80%+ line coverage on `domain/state.py`.*

## Features & WSJF Breakdown

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **42.1** Domain State Coverage & Probe Hygiene | Close `domain/state.py` line coverage gap (`78%` -> `80%+`, `TD-004`) and remove transient dirs created by `_probe_writable_paths` (`TD-033`) | [cap42_domain_state_coverage.feature](../../../tests/features/core_domain/cap42_domain_state_coverage.feature) | 6 | 1 | **6.00** | Planned |
| 2 | **42.5** Dashboard Emit & Watchlist Webhook Persistence | Wrap `#emit-event-form` `fetch("/api/v1/events/emit", ...)` in `try...catch` (`TD-011`) and persist `webhook_url`/`webhook_secret_ref` (`TD-026`) | [cap42_dashboard_emit_error_handling.feature](../../../tests/features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature) | 6 | 1 | **6.00** | Planned |
| 3 | **42.2** Bundle Capacity, Oversize Warnings, Lossless Packing & Wikilinks | Account for header/separator word overhead, emit `WARNING` on oversized single docs (`TD-009`, `TD-010`), guarantee lossless preservation of extracted tables/headings/speaker notes/transcripts during bundling, and gate broad `"See ..."` wikilink matching behind `auto_link_phrases` (`TD-025`) | [cap42_bundle_capacity_and_warnings.feature](../../../tests/features/processing_targets/cap42_bundle_capacity_and_warnings.feature) | 8 | 2 | **4.00** | Planned |
| 4 | **42.3** Ethical Crawl Delay Throttling | Track per-domain last-nav timestamp in `DynamicWebScraper`, enforce `policy.get_crawl_delay(url)` before `page.goto(url)` in `scrape_url` and `discover_feeds` via injectable clock/waiter (`TD-006`, `TD-013`), and preserve full rendered page context without truncation | [cap42_scraper_crawl_delay_throttling.feature](../../../tests/features/sources_discovery/cap42_scraper_crawl_delay_throttling.feature) | 8 | 2 | **4.00** | Planned |
| 5 | **42.4** Incremental Source Library Index & Off-Thread GUI Refresh | Cache parsed `SourceLibraryEntry` metadata (including extraction-quality/fidelity warnings) by `(st_mtime_ns, st_size)` with fresh ledger enrichment, always dispatch GUI refresh off-thread, and compare ISO-8601 dates via `datetime.fromisoformat` (`TD-037`, `TD-031`) | [cap42_source_library_incremental_index.feature](../../../tests/features/sources_discovery/cap42_source_library_incremental_index.feature) | 9 | 3 | **3.00** | Planned |

## Stage B Pre-Mortem Fragility Summary

Target modules were inspected before drafting this spec via `graphify outline` / `graphify callers` and targeted source reads:

1. **Non-cancellable sleep in scrapers (`PM-42-01`, High — `TD-006`):** Calling `time.sleep(delay)` directly inside [dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py) would violate the repo's zero-`time.sleep` convention (`TD-021`/`TD-023`) and slow down unit tests by `2.0s` per call (`DEFAULT_CRAWL_DELAY_SECONDS`). **Hardening:** Inject optional `clock: Callable[[], float] = time.monotonic` and `waiter: Callable[[float], Any]` defaulting to `threading.Event().wait`; key last-request timestamps by `urlparse(url).netloc.lower()`.
2. **Stale `linked_notebooks` inside cached entries (`PM-42-02`, High — `TD-037`):** Caching full `SourceLibraryEntry` objects including `linked_notebooks` would return stale notebook links whenever the ledger changes without touching the `.md` file. **Hardening:** Store immutable base metadata (or replace `linked_notebooks` via `dataclasses.replace`) keyed by `(str(file_path), st_mtime_ns, st_size)`, and **always** recompute `linked_notebooks` from the current `ledger` argument on every `index_workspace` call. Prune deleted file keys at the end of each walk.
3. **Sync fallback on UI thread (`PM-42-03`, Medium — `TD-037`):** In [source_library.py](../../../src/notebookbridge/gui/views/source_library.py) (`_on_refresh_clicked`, lines `884–898`), when `getattr(self.app, "coordinator", None)` is `None`, `_worker()` runs synchronously on the UI thread, freezing the [Flet](https://flet.dev) window on `10,000+` file workspaces. **Hardening:** Spawn a daemon `threading.Thread(target=..., daemon=True)` fallback when `coordinator` is `None`.
4. **Separator token drift in bundle counting (`PM-42-04`, Medium — `TD-009`):** `_build_consolidated_source` joins entries with `"\n\n---\n\n"` (`1` whitespace-delimited token `"---"` between each adjacent pair of docs). If `create_optimal_bundles` omits the separator word when adding a 2nd+ doc, bundles still overflow by `len(docs) - 1` tokens on tight limits. **Hardening:** Add a single `_format_entry(doc)` helper shared by both `create_optimal_bundles` and `_build_consolidated_source`, and account for `separator_words = 1` when `current_docs` is non-empty.
5. **Silent network rejection on dashboard emit (`PM-42-05`, Low — `TD-011`):** In [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) (lines `231–240`), `hydrateInitialState()` wraps all three `fetch(...)` calls in `try...catch`, whereas `#emit-event-form` does not. **Hardening:** Mirror the same `try...catch` pattern and write `"Publish failed (network error)"` to `emitFeedbackEl.textContent`.

## Module Boundaries & Implementation Contracts

- **[src/notebookbridge/domain/state.py](../../../src/notebookbridge/domain/state.py) & [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py) (`42.1`):** No production change required in `domain/state.py`; add BDD scenarios covering `_coerce_content_hash(ContentHash(...))`, `is_synced("missing", ...)`, and `"path" in state`. In `_probe_writable_paths`, record which directories did not exist before `p.mkdir(parents=True, exist_ok=True)` and remove empty newly created transient directories after the write probe (`TD-033`; note `help_linker.py` already uses `tempfile.NamedTemporaryFile`).
- **[src/notebookbridge/services/bundle_optimizer.py](../../../src/notebookbridge/services/bundle_optimizer.py) & [src/notebookbridge/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py) (`42.2`):** Extract `_format_document_entry(doc: SourceDocument) -> str`; count words on the formatted entry (plus `1` word for `---` separator when `current_docs` is non-empty); emit `logger.warning(...)` via `logging.getLogger(__name__)` whenever a single formatted document exceeds `max_words_per_bundle`. In `ObsidianExporter.convert_wikilinks`, keep `Chapter N`/`Section N` linking active by default and gate arbitrary capitalized `"See ..."` phrase auto-linking behind `auto_link_phrases: bool = False` (`TD-025`).
- **[src/notebookbridge/adapters/dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py) (`42.3`):** Add optional `clock` and `waiter` constructor parameters (defaulting to `time.monotonic` and `threading.Event().wait`), add `_apply_crawl_delay(url: str) -> None` invoked right before `page.goto(url)` in both `scrape_url` and `discover_feeds`, and update `_last_request_by_domain[domain] = self._clock()` immediately after navigation begins. Document `_parser_cache` ownership in [src/notebookbridge/services/policy.py](../../../src/notebookbridge/services/policy.py) (`TD-013`).
- **[src/notebookbridge/services/source_library.py](../../../src/notebookbridge/services/source_library.py) & [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py) (`42.4`):** Add in-memory `self._index_cache: dict[str, tuple[int, int, SourceLibraryEntry]]` on `SourceLibraryService` keyed by absolute path storing `(st_mtime_ns, st_size, base_entry)`. Recompute `linked_notebooks` freshly when `ledger is not None`, and evict keys not seen in the current walk. Replace `_is_before` / `_is_after` prefix slicing with `datetime.fromisoformat` comparison (gracefully falling back to string comparison for unparseable values, `TD-031`). In `SourceLibraryView._on_refresh_clicked`, replace the synchronous `else:` call with a daemon `threading.Thread`.
- **[src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [src/notebookbridge/domain/watchlist.py](../../../src/notebookbridge/domain/watchlist.py) & [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`42.5`):** Wrap `await fetch("/api/v1/events/emit", ...)` in `try { ... } catch (_err) { emitFeedbackEl.textContent = "Publish failed (network error)"; }`. Persist `webhook_url: str = ""` and `webhook_secret_ref: str = ""` on `WatchlistEntry` (never plaintext `webhook_secret`) and forward them in `GuiWorkspaceState.register_watchlist_entry` so webhook settings survive `sync_state_dir` reloads (`TD-026`).

## Tech Debt & P3 Triage Matrix

| Disposition | IDs | Rationale |
| :--- | :--- | :--- |
| **Promoted to Cap 42 (Core P2)** | `TD-004` (`42.1`), `TD-009` & `TD-010` (`42.2`), `TD-006` (`42.3`), `TD-037` (`42.4`), `TD-011` (`42.5`) | Requested scope for core reliability and performance hygiene |
| **Promoted to Cap 42 (P3 Reliability/Fidelity)** | `TD-033` (`validation.py` probe cleanup, `42.1`), `TD-025` (`obsidian.py` wikilink regex, `42.2`), `TD-013` (`policy.py` docstring, `42.3`), `TD-031` (`source_library.py` ISO-8601 comparison, `42.4`), `TD-026` (`watchlist.py`/`gui/state.py` webhook persistence, `42.5`) | Real runtime reliability, persistence, and content-fidelity fixes folded into matching Cap 42 features |
| **Reserved for Cap 40 + 41 Joint Plan** | `TD-007`, `TD-008` (`parsers.py`), `TD-024` (`universal_app.py`), `TD-041` (`scripts/validate_all.sh`) | Intentionally excluded from Cap 42; piggyback during joint Cap 40 + 41 `writing-plans` |
| **External Provisioning (Blocked)** | `TD-039` (`.github/workflows/release.yml`) | Requires paid EV/OV Authenticode & Apple Developer ID notarization certificates |
| **Deferred P3 Backlog (Keep Unassigned)** | `TD-012`, `TD-014`, `TD-015`, `TD-016`, `TD-017`, `TD-018`, `TD-019`, `TD-020`, `TD-034`, `TD-038`, `TD-040` | Low-risk polish, test harness cleanup, `parsers.py` refactors (better alongside `TD-007`/`TD-008`), or standalone features (`TD-040` SAX bookmark parser) |

## Automated Verification & Testing Mandate

- **No `src/` modifications in this Stage C PR:** Only docs, WSJF ADR, tech-debt register, architecture sync, and planned `.feature` files.
- **100% Gherkin BDD:** Stage D step definitions under `tests/step_defs/{core_domain,processing_targets,sources_discovery,monitoring_diagnostics}/test_cap42_*.py` with zero standalone `def test_*` functions.
- **Determinism:** `uv run pytest -p randomly --count=5 <touched_tests>` on all new/modified tests.
- **Docs & Static Gates:** `uv run python scripts/verify_docs_integrity.py` (plus `PYTHONIOENCODING=cp1252`), `uv run python scripts/measure_lloc.py --check-docs`, and `validate-mermaid` on modified Markdown files with [Mermaid](https://mermaid.js.org) blocks.
