# Feature 25.4: Processing, Consolidation, Compaction & Multi-Target GUI Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the complete document processing, pruning/guardrail, semantic clustering, consolidation, single/multi-notebook compaction, multi-target provider sync (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), and HMAC-SHA256 webhook relay workflows into [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py) (`ProcessTargetsWorkspace`), verified by unmocked Flet `Session`/`InMemoryConnection`/`Page` BDD tests.

**Architecture:** `ProcessTargetsWorkspace` (extending [BaseWorkspace](../../../src/notebookbridge/gui/workspaces/_base.py)) binds three Flet `1.1.4` sub-tabs (**Clean, Prune & Cluster**, **Compact & Merge**, **Targets & Webhooks**) to shared [GuiWorkspaceState](../../../src/notebookbridge/gui/state.py) and [PipelineCoordinator](../../../src/notebookbridge/gui/pipeline.py). All blocking or network-bound actions execute via `coordinator.run_background_task(...)` so both synchronous headless/Tier 1 control-tree sessions and live async Flet event loops stay deadlock-free, while all domain/validation errors route through `self.record_error(...)` (`FriendlyErrorTranslator`) and `field.error`.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `httpx`, `beautifulsoup4`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) (Feature 25.4, Section 3.4, Section 4.2) and [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md) (PM-2, PM-7, PM-8, PM-9).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run`). Python 3.11+ idioms (`pathlib`, `list[str]`, `X | Y`). Pass `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, and `uv run pytest` (coverage >= 80%).
- **Strict Scope:** Only modify [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py) and create `docs/superpowers/plans/2026-12-13-cap25-4-processing-targets.md`, `tests/features/77_gui_processing_targets.feature`, and `tests/step_defs/test_77_gui_processing_targets.py`.
- **BDD Mandate:** All tests MUST use executable Gherkin scenarios (`tests/features/77_gui_processing_targets.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_77_gui_processing_targets.py`) driving real Flet control trees (`InMemoryConnection` + `Session` + `Page`) and real local `http.server` / filesystem fixtures.
- **Flet `1.1.4` APIs:** Use `ft.Tabs(length=..., content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `field.error`, and normalize `ft.Dropdown` `on_select` with `getattr(e, "data", None) or e.control.value`.
- **Backwards Compatibility:** Preserve `"Preview Compaction"` and `"Execute Sync Pipeline"` button labels and non-crashing empty-state behavior required by [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py).

## Review Focus

1. **`ContentLossGuardrail` surfacing (`Story 25.4.1`):** When `SourcePruningEngine.prune_with_guardrail(..., force_prune=False)` raises `ContentLossBlockedError`, `ProcessTargetsWorkspace` must catch it cleanly, preserve `self.state.extracted_documents`, and invoke `self.record_error(exc, status_text)` so `self.state.last_error` captures the PII-safe `FriendlyErrorReport`. When `force_prune=True`, pruning completes and updates `self.state.extracted_documents`.
2. **Dry-run non-mutation (`Story 25.4.2`):** Running Single-Notebook Compaction or Multi-Notebook Consolidation with `dry_run=True` must project `original_word_count`, `compacted_word_count`, `word_count_savings`, and `bundle_count_reduction` without creating backup files or invoking remote `TargetProvider` upload methods (and must not crash when `target_backend == "NotebookLM"` with no gateway).
3. **Loop-safe `Execute Sync Pipeline` & pre-consolidated fallback (`Story 25.4.3`):** Clicking `"Execute Sync Pipeline"` invokes `coordinator.run_background_task(coordinator.run_ingestion, ...)` when raw `extracted_documents` or selected non-mock `candidate_sources` exist, and cleanly uploads pre-consolidated `self.state.consolidated_bundles` via `build_target_provider` + `TargetProviderRegistry` + `AtomicJsonStateRepository` when only `consolidated_bundles` are present.
4. **HMAC-SHA256 webhook verification (`Story 25.4.3`):** Registering a webhook URL and secret via [WebhookRelayHub](../../../src/notebookbridge/adapters/webhook_relay.py) and clicking `"Test Webhook Relay"` dispatches a JSON payload signed with HMAC-SHA256 (`signature` + `X-Hub-Signature-256`) verified by a real local `http.server` receiver.

---

### Task 1: Author Failing Feature 25.4 BDD Suite (Stories 25.4.1–25.4.3)

**Files:**
- Create: `tests/features/77_gui_processing_targets.feature`
- Create: `tests/step_defs/test_77_gui_processing_targets.py`

**Interfaces Consumed:**
- `NotebookBridgeUniversalApp` and `ProcessTargetsWorkspace` mounted on real `InMemoryConnection` / `Session` / `Page` (matching [tests/step_defs/test_74a_gui_state_pipeline.py](../../../tests/step_defs/test_74a_gui_state_pipeline.py)).
- Real `SourceDocument`, `ConsolidatedSource`, `BoilerplateFilter`, `SourcePruningEngine`, `ContentLossGuardrail`, `SemanticClusteringEngine`, `ConsolidationMode`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `TargetProviderRegistry`, `ObsidianTargetProvider`, `WebhookRelayHub`, and `verify_signature`.

- [ ] **Step 1: Create `tests/features/77_gui_processing_targets.feature` with all 5 scenarios from Cap 25 Spec Section 3.4**

Include verbatim:
1. `Scenario: Configuring boilerplate scrubbing, content pruning rules, and content loss guardrail override`
2. `Scenario: Clustering extracted sources semantically and selecting consolidation mode`
3. `Scenario: Previewing dry-run single-notebook compaction and multi-notebook consolidation statistics`
4. `Scenario: Selecting TargetProvider backend (NotebookLM, AnythingLLM, LocalRAG, Obsidian) and executing sync`
5. `Scenario: Configuring and testing HMAC-signed webhook relay endpoints from GUI`

- [ ] **Step 2: Create `tests/step_defs/test_77_gui_processing_targets.py` with unmocked Flet control-tree walkers and real local HTTP fixtures**

Implement:
- `InMemoryConnection`, `_create_real_flet_session()`, `_walk_controls()`, button/checkbox/textfield/dropdown interaction helpers.
- Local `ThreadingHTTPServer` fixtures on ephemeral `127.0.0.1:0` ports for:
  - AnythingLLM REST mock (`/api/v1/workspace/new`, `/api/v1/workspace/<slug>/upload`, bearer auth capture)
  - LocalRAG REST mock (`/api/v1/rag/collections`, `/api/v1/rag/collections/<id>/ingest`)
  - HMAC-SHA256 Webhook receiver verifying both `verify_signature(body_json, secret)` and `X-Hub-Signature-256` header
- In-memory `NotebookLMGateway` double for `NotebookLM` backend verification + real `tmp_path` Obsidian vault verification + real non-mutating `TargetProvider` double for dry-run compaction/merge assertion.

- [ ] **Step 3: Run `test_77_gui_processing_targets.py` to verify it fails (Red)**

Run: `uv run pytest tests/step_defs/test_77_gui_processing_targets.py --no-cov -v`
Expected: FAIL because `ProcessTargetsWorkspace` currently lacks Clean/Prune/Cluster/Consolidate, Multi-Notebook Merge, and Webhook registration/test controls.

---

### Task 2: Implement Clean, Prune & Cluster Tab in `ProcessTargetsWorkspace` (Story 25.4.1)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)

**Interfaces Consumed & Produced:**
- Consumes [BoilerplateFilter](../../../src/notebookbridge/extractors/boilerplate_filter.py), [DeduplicationService](../../../src/notebookbridge/services/deduplication_service.py), [RedundancyPruningService](../../../src/notebookbridge/services/redundancy_pruning.py), [SourcePruningEngine](../../../src/notebookbridge/services/pruning_service.py), `ContentLossGuardrail`, `ContentLossBlockedError`, [SemanticClusteringEngine](../../../src/notebookbridge/services/semantic_clustering.py), `ConsolidationMode`, [ConsolidationService](../../../src/notebookbridge/services/consolidation.py), [BundleOptimizer](../../../src/notebookbridge/services/bundle_optimizer.py), and [StreamingCompactor](../../../src/notebookbridge/services/streaming_compactor.py).
- Updates `self.state.extracted_documents`, `self.state.consolidation_mode`, `self.state.max_words`, `self.state.consolidated_bundles`, `self.state.last_error`, and renders topic cluster + word/bundle metrics.

- [ ] **Step 1: Wire Clean, Prune & Cluster controls and handlers**

In `_build_clean_prune_tab()`:
- Boilerplate & Deduplication controls:
  - `Enable Boilerplate Filter` checkbox (`True`), `Deduplicate Near-Duplicates & Paragraphs` checkbox (`True`), `"Scrub & Deduplicate"` button applying `BoilerplateFilter.clean_html` (for HTML payloads), `DeduplicationService.is_duplicate` against `self.state.ingestion_state`, and `RedundancyPruningService` (`prune_near_duplicates`, `deduplicate_paragraphs_across_documents`).
- Pruning Rules & Content Loss Guardrail controls:
  - `Domain Blacklist (comma-separated)`, `Min Word Count`, `Max Boilerplate Ratio (0.0-1.0)`, `Noise Regex Patterns (comma-separated)`, `Min Relevance Score (0.0-1.0)`, `Pruning Topic Query`, and `Force Prune (override ContentLossGuardrail)` checkbox.
  - Validate numeric inputs with `field.error`.
  - `"Apply Pruning & Guardrail"` button running `SourcePruningEngine(..., enable_guardrail=True).prune_with_guardrail(docs, query=query, force_prune=force_prune)` via `coordinator.run_background_task`, catching `ContentLossBlockedError` via `self.record_error(...)` without losing existing `extracted_documents`.
- Semantic Clustering & Consolidation controls:
  - `Cluster Similarity Threshold` text field (`"0.3"`), `"Cluster Sources"` button invoking `SemanticClusteringEngine(similarity_threshold=...).cluster_documents(docs)` and rendering cluster titles + source IDs.
  - `Consolidation Mode` dropdown (`full_sync`, `consolidate_only`, `fill_capacity`), `Max Words Cap` text field (`str(self.state.max_words)` with positive-int `field.error`), `Target Capacity (Sources)` text field (`"50"`), `Use Streaming Compactor` checkbox, `Use Bundle Optimizer` checkbox, and `"Consolidate Bundles"` button updating `self.state.consolidated_bundles` and displaying total words, bundle count, and per-bundle summary.

- [ ] **Step 2: Verify Scenarios 1 & 2 pass**

Run: `uv run pytest tests/step_defs/test_77_gui_processing_targets.py -k "boilerplate or clustering" --no-cov -v`
Expected: PASS

---

### Task 3: Implement Compact & Merge Tab in `ProcessTargetsWorkspace` (Story 25.4.2)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)

**Interfaces Consumed & Produced:**
- Consumes [SingleNotebookCompactionEngine](../../../src/notebookbridge/services/notebook_compaction.py) and [MultiNotebookConsolidationEngine](../../../src/notebookbridge/services/notebook_consolidation.py).
- Exposes `register_notebook_sources(notebook_name: str, sources: Sequence[SourceDocument]) -> None` and persists `compaction_engine` + `_notebook_groups` across `build()` refreshes.

- [ ] **Step 1: Wire Single-Notebook Compaction & Multi-Notebook Consolidation controls**

In `_build_compact_merge_tab()`:
- **Single-Notebook Compaction**:
  - `Target Notebook Title` text field (default `"NotebookBridge Default"`).
  - `Dry-Run Preview Only` checkbox (default `True`).
  - `"Preview Compaction"` button (runs `SingleNotebookCompactionEngine.compact_notebook(...)` with `dry_run=bool(dry_run_chk.value)`, `archive_dir=self.state.downloads_dir / "backups"`, `max_words=self.state.max_words`) and `"Execute Compaction"` button (forces `dry_run=False`).
  - Renders `original_word_count`, `compacted_word_count`, `word_count_savings`, `bundle_count_reduction`, `compacted_bundle_count`, and backup path / `remote_synced`.
- **Multi-Notebook Consolidation**:
  - `Source Notebooks (comma-separated)` text field and `Destination Notebook Title` text field (default `"Merged Notebook"`).
  - `"Preview Multi-Notebook Merge"` button (uses `dry_run=bool(dry_run_chk.value)`) and `"Execute Multi-Notebook Merge"` button (`dry_run=False`), invoking `MultiNotebookConsolidationEngine.consolidate_multi_notebooks(...)`.
  - Validates `>= 2` source notebooks and renders `word_count_savings`, `bundle_count_reduction`, bundle count, and word stats without mutating remote targets on dry-run.

- [ ] **Step 2: Verify Scenario 3 passes**

Run: `uv run pytest tests/step_defs/test_77_gui_processing_targets.py -k "compaction" --no-cov -v`
Expected: PASS

---

### Task 4: Implement Targets & Webhooks Tab and Full Verification (Story 25.4.3)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)

**Interfaces Consumed & Produced:**
- Consumes `build_target_provider` ([src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py)), [TargetProviderRegistry](../../../src/notebookbridge/services/target_engine.py), [AtomicJsonStateRepository](../../../src/notebookbridge/adapters/atomic_json_state.py), and [WebhookRelayHub](../../../src/notebookbridge/adapters/webhook_relay.py).

- [ ] **Step 1: Wire TargetProvider backends, `Execute Sync Pipeline`, and `WebhookRelayHub` controls**

In `_build_targets_webhooks_tab()`:
- Target Backend controls:
  - `Target Backend` dropdown (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), `Target Endpoint URL`, `Target API Key` (password), `Obsidian Vault Directory` (default `str(self.state.downloads_dir / "obsidian_vault")`).
  - `"Execute Sync Pipeline"` button running `self.coordinator.run_background_task(self.coordinator.run_ingestion, ...)` when raw documents/candidates exist, or uploading pre-consolidated `self.state.consolidated_bundles` via `build_target_provider` + `TargetProviderRegistry` + `AtomicJsonStateRepository` when only `consolidated_bundles` exist.
- Webhook Relay controls:
  - `Webhook Relay Endpoint URL` text field, `Webhook HMAC Secret` password text field, `"Register Webhook"` button (validating HTTP/HTTPS URL with `field.error` and calling `self._webhook_hub.add_endpoint(url, secret=secret or None)`), `"Test Webhook Relay"` button (creating signed `WebhookEvent` and dispatching via `self.coordinator.run_background_task` + `self._webhook_hub.dispatch_event`), and live delivery status display.

- [ ] **Step 2: Run targeted Feature 25.4 + 25.1 tests, linters, type checks, and full test suite**

Run:
```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest tests/step_defs/test_77_gui_processing_targets.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_74a_gui_state_pipeline.py --no-cov -v
uv run pytest
```
Expected: ALL checks pass and full `pytest` coverage >= 80%.

- [ ] **Step 3: Commit implementation and BDD suite cleanly**

```bash
git add src/notebookbridge/gui/workspaces/process_targets.py tests/features/77_gui_processing_targets.feature tests/step_defs/test_77_gui_processing_targets.py
git commit -m "feat(cap25.4): wire processing, compaction, multi-target sync, and webhook relay workspace"
```
