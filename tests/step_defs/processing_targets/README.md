# Step Definitions: `processing_targets`

Boilerplate scrubbing, deduplication, bundling, pruning, compaction, clustering, [Playwright](https://playwright.dev) gateway, and TargetProvider contracts.

## Files

| File | Bound Gherkin Feature |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [conftest.py](conftest.py) | Shared domain step fixtures |
| [test_boilerplate_filter.py](test_boilerplate_filter.py) | [boilerplate_filter.feature](../../features/processing_targets/boilerplate_filter.feature) |
| [test_bundle_optimizer.py](test_bundle_optimizer.py) | [bundle_optimizer.feature](../../features/processing_targets/bundle_optimizer.feature) |
| [test_consolidation_modes.py](test_consolidation_modes.py) | [consolidation_modes.feature](../../features/processing_targets/consolidation_modes.feature) |
| [test_content_diff_delta_packaging.py](test_content_diff_delta_packaging.py) | [content_diff_delta_packaging.feature](../../features/processing_targets/content_diff_delta_packaging.feature) |
| [test_deduplication_service.py](test_deduplication_service.py) | [deduplication_service.feature](../../features/processing_targets/deduplication_service.feature) |
| [test_external_interface_insulation.py](test_external_interface_insulation.py) | [external_interface_insulation.feature](../../features/processing_targets/external_interface_insulation.feature) |
| [test_gateway_protocol.py](test_gateway_protocol.py) | [gateway_protocol.feature](../../features/processing_targets/gateway_protocol.feature) |
| [test_gui_processing_targets.py](test_gui_processing_targets.py) | [gui_processing_targets.feature](../../features/processing_targets/gui_processing_targets.feature) |
| [test_live_notebooklm_sync_and_merge.py](test_live_notebooklm_sync_and_merge.py) | [live_notebooklm_sync_and_merge.feature](../../features/processing_targets/live_notebooklm_sync_and_merge.feature) |
| [test_local_notebook_source_extractor.py](test_local_notebook_source_extractor.py) | [local_notebook_source_extractor.feature](../../features/processing_targets/local_notebook_source_extractor.feature) |
| [test_multi_backend_contracts.py](test_multi_backend_contracts.py) | [multi_backend_contracts.feature](../../features/processing_targets/multi_backend_contracts.feature) |
| [test_multi_notebook_sync_ledger.py](test_multi_notebook_sync_ledger.py) | [multi_notebook_sync_ledger.feature](../../features/processing_targets/multi_notebook_sync_ledger.feature) |
| [test_mutation_triggered_compaction.py](test_mutation_triggered_compaction.py) | [mutation_triggered_compaction.feature](../../features/processing_targets/mutation_triggered_compaction.feature) |
| [test_non_notebooklm_contract_mocks.py](test_non_notebooklm_contract_mocks.py) | [non_notebooklm_contract_mocks.feature](../../features/processing_targets/non_notebooklm_contract_mocks.feature) |
| [test_notebook_compaction.py](test_notebook_compaction.py) | [notebook_compaction.feature](../../features/processing_targets/notebook_compaction.feature) |
| [test_notebook_consolidation.py](test_notebook_consolidation.py) | [notebook_consolidation.feature](../../features/processing_targets/notebook_consolidation.feature) |
| [test_notebooklm_change_summarization.py](test_notebooklm_change_summarization.py) | [notebooklm_change_summarization.feature](../../features/processing_targets/notebooklm_change_summarization.feature) |
| [test_obsidian_exporter.py](test_obsidian_exporter.py) | [obsidian_exporter.feature](../../features/processing_targets/obsidian_exporter.feature) |
| [test_parallel_extraction_engine.py](test_parallel_extraction_engine.py) | [parallel_extraction_engine.feature](../../features/processing_targets/parallel_extraction_engine.feature) |
| [test_payload_cache_index.py](test_payload_cache_index.py) | [payload_cache_index.feature](../../features/processing_targets/payload_cache_index.feature) |
| [test_playwright_gateway.py](test_playwright_gateway.py) | [playwright_gateway.feature](../../features/processing_targets/playwright_gateway.feature) |
| [test_pruning_content_loss_guardrail.py](test_pruning_content_loss_guardrail.py) | [pruning_content_loss_guardrail.feature](../../features/processing_targets/pruning_content_loss_guardrail.feature) |
| [test_pruning_service.py](test_pruning_service.py) | [pruning_service.feature](../../features/processing_targets/pruning_service.feature) |
| [test_resource_metadata_retention.py](test_resource_metadata_retention.py) | [resource_metadata_retention.feature](../../features/processing_targets/resource_metadata_retention.feature) |
| [test_resource_recommender.py](test_resource_recommender.py) | [resource_recommender.feature](../../features/processing_targets/resource_recommender.feature) |
| [test_selective_source_pruning.py](test_selective_source_pruning.py) | [selective_source_pruning.feature](../../features/processing_targets/selective_source_pruning.feature) |
| [test_semantic_clustering.py](test_semantic_clustering.py) | [semantic_clustering.feature](../../features/processing_targets/semantic_clustering.feature) |
| [test_streaming_compaction_pipeline.py](test_streaming_compaction_pipeline.py) | [streaming_compaction_pipeline.feature](../../features/processing_targets/streaming_compaction_pipeline.feature) |
| [test_target_engine.py](test_target_engine.py) | [target_engine.feature](../../features/processing_targets/target_engine.feature) |
| [test_target_provider_domain.py](test_target_provider_domain.py) | [target_provider_domain.feature](../../features/processing_targets/target_provider_domain.feature) |
