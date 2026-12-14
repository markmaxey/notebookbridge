Feature: 25.6 Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix

  Scenario: Driving Flet control-tree widgets end-to-end from Setup through LocalRAG/Obsidian export
    Given an unmocked NotebookBridgeUniversalApp mounted on a real Flet control tree
    When tests traverse real Flet widgets to complete Setup, scan local documents, consolidate, and export to LocalRAG and Obsidian
    Then real ConsolidatedSource bundles and Obsidian Markdown notes should exist on disk with updated state.json

  Scenario: Driving Flet control-tree widgets through media, pruning, compaction, and Audio Studio flows
    Given an unmocked NotebookBridgeUniversalApp with local media, pruning, and mock studio gateway boundaries
    When tests invoke real Flet widget callbacks for media STT fallback, pruning guardrail override, dry-run compaction, and Audio Studio
    Then extracted transcripts, compacted bundle metrics, and verified citation lineage results should render in the control tree

  Scenario: Driving Flet control-tree widgets through checkpoint recovery, state retry, and diagnostics export
    Given an unmocked NotebookBridgeUniversalApp with an interrupted session checkpoint and failed state entry
    When tests invoke real Flet widget callbacks to resume the checkpoint, retry the failed state entry, and export diagnostics
    Then checkpoint should purge on completion, state.json should record the synced entry, and diagnostics.zip should pass PII scrubbing
