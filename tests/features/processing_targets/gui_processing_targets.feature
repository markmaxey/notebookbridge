Feature: 25.4 Processing, Consolidation, Compaction & Multi-Target GUI Workspace

  Scenario: Configuring boilerplate scrubbing, content pruning rules, and content loss guardrail override
    Given extracted SourceDocuments containing HTML navigation boilerplate and unique named entities in "Import, Process & Export"
    When the user enables BoilerplateFilter, configures SourcePruningEngine rules, and runs pruning without force-prune
    Then ContentLossGuardrail should flag non-redundant entity loss unless explicit force-prune override is enabled

  Scenario: Clustering extracted sources semantically and selecting consolidation mode
    Given multiple extracted SourceDocuments across two distinct topics in "Import, Process & Export"
    When the user runs SemanticClusteringEngine and selects consolidation mode "fill_capacity"
    Then sources should group into topic clusters and consolidate under the configured max_words cap

  Scenario: Previewing dry-run single-notebook compaction and multi-notebook consolidation statistics
    Given a TargetProvider populated with redundant paragraphs across single and multiple notebooks
    When the user runs Dry-Run Single-Notebook Compaction and Dry-Run Multi-Notebook Consolidation in "Compact a Notebook" and "Merge Notebooks"
    Then the workspace should display projected word savings and bundle reduction without mutating remote target state

  Scenario: Selecting TargetProvider backend (NotebookLM, AnythingLLM, LocalRAG, Obsidian) and executing sync
    Given consolidated bundles and configured local targets for AnythingLLM HTTP mock, LocalRAG directory, and Obsidian vault
    When the user selects each TargetProvider backend in "Import, Process & Export" and runs sync
    Then TargetProviderRegistry or ObsidianExporter should persist or upload consolidated artifacts to the selected target

  Scenario: Configuring and testing HMAC-signed webhook relay endpoints from GUI
    Given a local HTTP webhook receiver endpoint in "Settings & Tools"
    When the user registers the webhook URL with an HMAC secret and clicks "Test Webhook Relay"
    Then WebhookRelayHub should dispatch a signed JSON payload passing HMAC-SHA256 verification
