# Gherkin Features: `processing_targets`

Boilerplate scrubbing, deduplication, bundling, pruning, compaction, clustering, [Playwright](https://playwright.dev) gateway, and TargetProvider contracts.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["processing_targets"]
    Dom --> F0["boilerplate_filter.feature"]
    Dom --> F1["bundle_optimizer.feature"]
    Dom --> F2["consolidation_modes.feature"]
    Dom --> F3["content_diff_delta_packaging.feature"]
    Dom --> F4["deduplication_service.feature"]
    Dom --> F5["external_interface_insulation.feature"]
    Dom --> F6["gateway_protocol.feature"]
    Dom --> F7["gui_processing_targets.feature"]
    Dom --> F8["local_notebook_source_extractor.feature"]
    Dom --> F9["multi_backend_contracts.feature"]
    Dom --> F10["non_notebooklm_contract_mocks.feature"]
    Dom --> F11["notebook_compaction.feature"]
    Dom --> F12["notebook_consolidation.feature"]
    Dom --> F13["notebooklm_change_summarization.feature"]
    Dom --> F14["obsidian_exporter.feature"]
    Dom --> F15["parallel_extraction_engine.feature"]
    Dom --> F16["payload_cache_index.feature"]
    Dom --> F17["playwright_gateway.feature"]
    Dom --> F18["pruning_content_loss_guardrail.feature"]
    Dom --> F19["pruning_service.feature"]
    Dom --> F20["resource_metadata_retention.feature"]
    Dom --> F21["resource_recommender.feature"]
    Dom --> F22["semantic_clustering.feature"]
    Dom --> F23["streaming_compaction_pipeline.feature"]
    Dom --> F24["target_engine.feature"]
    Dom --> F25["target_provider_domain.feature"]
    Dom --> F26["mutation_triggered_compaction.feature"]
    Dom --> F27["live_notebooklm_sync_and_merge.feature"]
    Dom --> F28["multi_notebook_sync_ledger.feature"]
    Dom --> F29["selective_source_pruning.feature"]
    Dom --> F30["lossless_roundtrip_compaction.feature"]
    Dom --> F31["pre_update_metadata_audit.feature"]
    Dom --> F32["notebooklm_real_gateway.feature"]
    Dom --> F33["cap42_bundle_capacity_and_warnings.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [boilerplate_filter.feature](boilerplate_filter.feature) | Automated Web Boilerplate & Noise Scrubber | 1 | Capability 9 (9.1), Capability 9 (9.1) | [test_boilerplate_filter.py](../../step_defs/processing_targets/test_boilerplate_filter.py) |
| [bundle_optimizer.feature](bundle_optimizer.feature) | Smart Notebook Bundle & Capacity Optimizer | 3 | Capability 9 (9.3), Capability 9 (9.3) | [test_bundle_optimizer.py](../../step_defs/processing_targets/test_bundle_optimizer.py) |
| [consolidation_modes.feature](consolidation_modes.feature) | Multi-Mode Consolidation Engine | 3 | Capability 11 (11.3), Capability 11 (11.3) | [test_consolidation_modes.py](../../step_defs/processing_targets/test_consolidation_modes.py) |
| [content_diff_delta_packaging.feature](content_diff_delta_packaging.feature) | 27.2 Content Diff Analyzer & Delta Digest Packaging | 3 | Capability 27 (27.2) — Completed | [test_content_diff_delta_packaging.py](../../step_defs/processing_targets/test_content_diff_delta_packaging.py) |
| [deduplication_service.feature](deduplication_service.feature) | Cross-Run Source Content Deduplication | 3 | Capability 9 (9.2), Capability 9 (9.2) | [test_deduplication_service.py](../../step_defs/processing_targets/test_deduplication_service.py) |
| [external_interface_insulation.feature](external_interface_insulation.feature) | 60.1 External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring | 3 | Capability 20 (20.5), Capability 20 (20.5) | [test_external_interface_insulation.py](../../step_defs/processing_targets/test_external_interface_insulation.py) |
| [gateway_protocol.feature](gateway_protocol.feature) | NotebookLM Gateway Protocol Definition | 1 | Capability 1 (1.2), Capability 1 (1.2) | [test_gateway_protocol.py](../../step_defs/processing_targets/test_gateway_protocol.py) |
| [gui_processing_targets.feature](gui_processing_targets.feature) | 25.4 Processing, Consolidation, Compaction & Multi-Target GUI Workspace | 5 | Capability 25 (25.4), Capability 25 (25.4) | [test_gui_processing_targets.py](../../step_defs/processing_targets/test_gui_processing_targets.py) |
| [local_notebook_source_extractor.feature](local_notebook_source_extractor.feature) | 58.1 Local Notebook Source Extractor & Offline Compaction Exporter | 3 | Capability 20 (20.3), Capability 20 (20.3) | [test_local_notebook_source_extractor.py](../../step_defs/processing_targets/test_local_notebook_source_extractor.py) |
| [multi_backend_contracts.feature](multi_backend_contracts.feature) | Multi-Backend Gateway Offline Contract Test Suite | 3 | Capability 19 (19.2), Capability 19 (19.2) | [test_multi_backend_contracts.py](../../step_defs/processing_targets/test_multi_backend_contracts.py) |
| [non_notebooklm_contract_mocks.feature](non_notebooklm_contract_mocks.feature) | 59.1 Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine | 3 | Capability 20 (20.4), Capability 20 (20.4) | [test_non_notebooklm_contract_mocks.py](../../step_defs/processing_targets/test_non_notebooklm_contract_mocks.py) |
| [notebook_compaction.feature](notebook_compaction.feature) | 16.3 Single-Notebook Resource Compaction Engine | 4 | Capability 16 (16.3), Capability 16 (16.3) | [test_notebook_compaction.py](../../step_defs/processing_targets/test_notebook_compaction.py) |
| [notebook_consolidation.feature](notebook_consolidation.feature) | 16.1 Multi-Notebook Consolidation & Compaction | 4 | Capability 16 (16.1), Capability 16 (16.1) | [test_notebook_consolidation.py](../../step_defs/processing_targets/test_notebook_consolidation.py) |
| [notebooklm_change_summarization.feature](notebooklm_change_summarization.feature) | 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts | 4 | Capability 27 (27.3) — Completed | [test_notebooklm_change_summarization.py](../../step_defs/processing_targets/test_notebooklm_change_summarization.py) |
| [obsidian_exporter.feature](obsidian_exporter.feature) | [Obsidian](https://obsidian.md) Vault Compatible Exporter | 4 | Capability 2 (2.2), Capability 2 (2.2) | [test_obsidian_exporter.py](../../step_defs/processing_targets/test_obsidian_exporter.py) |
| [parallel_extraction_engine.feature](parallel_extraction_engine.feature) | 21.1 Parallel Worker Pool & Async Extraction Engine | 3 | Capability 21 (21.1), Capability 21 (21.1) | [test_parallel_extraction_engine.py](../../step_defs/processing_targets/test_parallel_extraction_engine.py) |
| [payload_cache_index.feature](payload_cache_index.feature) | 21.2 Content-Addressed Payload Cache & Fast In-Memory Digest Index | 4 | Capability 21 (21.2), Capability 21 (21.2) | [test_payload_cache_index.py](../../step_defs/processing_targets/test_payload_cache_index.py) |
| [playwright_gateway.feature](playwright_gateway.feature) | Playwright NotebookLM Gateway Adapter | 3 | Capability 1 (1.2), Capability 1 (1.2) | [test_playwright_gateway.py](../../step_defs/processing_targets/test_playwright_gateway.py) |
| [pruning_content_loss_guardrail.feature](pruning_content_loss_guardrail.feature) | 56.1 Pruning Content Loss Guardrail & Key Fact Preservation Engine | 3 | Capability 20 (20.1), Capability 20 (20.1) | [test_pruning_content_loss_guardrail.py](../../step_defs/processing_targets/test_pruning_content_loss_guardrail.py) |
| [pruning_service.feature](pruning_service.feature) | 12.5 Source Pruning and Automatic Bundle Compaction Engine | 7 | Capability 12 (12.5), Capability 12 (12.5) | [test_pruning_service.py](../../step_defs/processing_targets/test_pruning_service.py) |
| [resource_metadata_retention.feature](resource_metadata_retention.feature) | Enriched Resource Metadata Retention & Header Injection | 6 | Capability 15 (15.5), Capability 15 (15.5) | [test_resource_metadata_retention.py](../../step_defs/processing_targets/test_resource_metadata_retention.py) |
| [resource_recommender.feature](resource_recommender.feature) | 16.2 Description & Context-Based Resource Recommender | 4 | Capability 16 (16.2), Capability 16 (16.2) | [test_resource_recommender.py](../../step_defs/processing_targets/test_resource_recommender.py) |
| [semantic_clustering.feature](semantic_clustering.feature) | Semantic Topic Clustering Pipeline | 5 | Capability 12 (12.2), Capability 12 (12.2) | [test_semantic_clustering.py](../../step_defs/processing_targets/test_semantic_clustering.py) |
| [streaming_compaction_pipeline.feature](streaming_compaction_pipeline.feature) | 21.3 Streaming Buffer & Zero-Copy Compaction Pipeline | 2 | Capability 21 (21.3), Capability 21 (21.3) | [test_streaming_compaction_pipeline.py](../../step_defs/processing_targets/test_streaming_compaction_pipeline.py) |
| [target_engine.feature](target_engine.feature) | Target Engine and Registry | 4 | Capability 11 (11.1), Capability 11 (11.1) | [test_target_engine.py](../../step_defs/processing_targets/test_target_engine.py) |
| [target_provider_domain.feature](target_provider_domain.feature) | TargetProvider Domain Protocol | 1 | Capability 11 (11.1), Capability 11 (11.1) | [test_target_provider_domain.py](../../step_defs/processing_targets/test_target_provider_domain.py) |
| [mutation_triggered_compaction.feature](mutation_triggered_compaction.feature) | 30.2 Mutation-Triggered Source Compaction and Capacity Re-Packing | 3 | Capability 30 (30.2) — Completed | [test_mutation_triggered_compaction.py](../../step_defs/processing_targets/test_mutation_triggered_compaction.py) |
| [live_notebooklm_sync_and_merge.feature](live_notebooklm_sync_and_merge.feature) | 31.1 Live NotebookLM Discovery, Single-Target Update and Multi-Notebook Merge | 4 | Capability 31 (31.1) — Completed | [test_live_notebooklm_sync_and_merge.py](../../step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py) |
| [multi_notebook_sync_ledger.feature](multi_notebook_sync_ledger.feature) | Multi-Notebook Compaction and Sync Mapping Ledger | 2 | Capability 33 (33.2) — Completed | [test_multi_notebook_sync_ledger.py](../../step_defs/processing_targets/test_multi_notebook_sync_ledger.py) |
| [selective_source_pruning.feature](selective_source_pruning.feature) | Selective Remote Removal and Safe Local Deletion | 2 | Capability 33 (33.3) — Completed | [test_selective_source_pruning.py](../../step_defs/processing_targets/test_selective_source_pruning.py) |
| [lossless_roundtrip_compaction.feature](lossless_roundtrip_compaction.feature) | 36.2 Lossless Compaction Framing and Round-Trip Verification | 2 | Capability 36 (36.2) — Implemented | [test_lossless_roundtrip_compaction.py](../../step_defs/processing_targets/test_lossless_roundtrip_compaction.py) |
| [pre_update_metadata_audit.feature](pre_update_metadata_audit.feature) | 36.3 Pre-Update Metadata Audit Gate | 1 | Capability 36 (36.3) — Implemented | [test_pre_update_metadata_audit.py](../../step_defs/processing_targets/test_pre_update_metadata_audit.py) |
| [notebooklm_real_gateway.feature](notebooklm_real_gateway.feature) | 36.4 Real Playwright NotebookLM Gateway | 1 | Capability 36 (36.4) — Implemented | [test_notebooklm_real_gateway.py](../../step_defs/processing_targets/test_notebooklm_real_gateway.py) |
| [cap42_bundle_capacity_and_warnings.feature](cap42_bundle_capacity_and_warnings.feature) | Bundle Capacity Overhead, Oversize Warnings, and Wikilink Precision | 3 | Capability 42 (42.2) — Planned | *Planned (Stage D)* |
