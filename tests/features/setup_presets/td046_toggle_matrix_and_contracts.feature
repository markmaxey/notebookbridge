Feature: TD-046 Toggle Matrix and Cross-Layer Contracts

  Scenario: execute_target_pipeline routes auto_compaction False to run_ingestion with target_provider
    Given a workspace state with auto_compaction disabled and a custom target provider
    When PipelineCoordinator executes the target pipeline
    Then run_ingestion should be called with the forwarded target_provider
    And run_target_compaction should not be called

  Scenario: execute_target_pipeline routes auto_compaction True to run_target_compaction with target_provider
    Given a workspace state with auto_compaction enabled and a custom target provider
    When PipelineCoordinator executes the target pipeline
    Then run_target_compaction should be called with the forwarded target_provider
    And run_ingestion should not be called

  Scenario: build_target_provider for localrag with blank endpoint and vault_dir uses local directory fallback
    Given a localrag backend configuration with a blank endpoint and a vault directory
    When build_target_provider is invoked
    Then the returned provider should report target_name "localrag"
    And the provider should be a local directory fallback backed by the vault directory

  Scenario: build_target_provider for localrag with blank endpoint and no vault_dir defaults to localhost 8000
    Given a localrag backend configuration with a blank endpoint and no vault directory
    When build_target_provider is invoked
    Then the returned provider should be LocalRAGProvider targeting "http://localhost:8000"

  Scenario: build_target_provider for localrag with populated endpoint uses the configured URL
    Given a localrag backend configuration with endpoint "http://rag.internal:9100"
    When build_target_provider is invoked
    Then the returned provider should be LocalRAGProvider targeting "http://rag.internal:9100"

  Scenario: build_target_provider for anythingllm handles blank and populated endpoints
    Given an anythingllm backend configuration with blank endpoint
    When build_target_provider is invoked
    Then the returned provider should target "http://localhost:3001"
    Given an anythingllm backend configuration with endpoint "http://llm.internal:4000"
    When build_target_provider is invoked
    Then the returned provider should target "http://llm.internal:4000"

  Scenario: repeated web_url crawl preserves deterministic IDs and avoids duplicate candidates
    Given a mocked recursive crawler returning the same web URL twice across runs
    When AddSyncWizardView runs _crawl_web_worker twice for the same URL
    Then both runs should derive the same deterministic web_ hash ID
    And only one candidate entry should exist for that URL

  Scenario: _build_local_candidate_entry preserves required content and low_yield_pdf keys
    Given a normal parsed PDF document and a low-yield parsed PDF document
    When UniversalGuiApp builds local candidate entries for both
    Then both candidate dicts should contain "content" and "low_yield_pdf" keys
    And the low-yield PDF candidate should set "low_yield_pdf" to True
