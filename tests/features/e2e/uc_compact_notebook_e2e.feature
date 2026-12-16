Feature: UC-2 End-to-End Compact a Notebook Workflows
  As a NotebookBridge user
  I want to extract an existing notebook onto disk, preview compaction savings, and either replace the original notebook (with permission) or create a new compacted notebook
  So that existing notebooks stay within capacity limits safely

  Scenario: End-to-end Dry-Run Compaction extracts existing notebook to disk and previews savings without mutating targets
    Given an existing remote NotebookLM notebook with redundant or boilerplate-heavy sources
    When the user selects the notebook in "Compact a Notebook" and runs Dry-Run Preview
    Then sources are extracted onto disk for analysis, projected word and bundle reductions display, and neither the remote notebook nor sync state is mutated

  Scenario: End-to-end Compact an existing notebook by replacing original resources in-place with user confirmation and local backup
    Given an oversized existing NotebookLM notebook containing both extractable sources and unextractable items
    When the user runs compaction, reviews the preview, and explicitly confirms "Replace Original Notebook Resources In-Place"
    Then a timestamped local backup is saved on disk, extractable sources are pruned and re-packed into fewer bundles replacing the original extractable items, unextractable items remain untouched, and optional disk/cloud exports succeed

  Scenario: End-to-end Compact an existing notebook into a brand-new NotebookLM notebook with unextractable-source warning
    Given an existing NotebookLM notebook containing extractable sources and unextractable items
    When the user chooses "Create New Compacted Notebook", reviews the warning listing unextractable items that remain only in the original notebook, and executes compaction
    Then pruned and re-packed bundles are written on disk and uploaded to the new NotebookLM notebook while leaving the original notebook completely untouched

  Scenario: End-to-end Content Loss Guardrail blocks destructive compaction unless explicitly confirmed
    Given pruning rules that would drop high-value unique entities from an extracted notebook
    When the user runs compaction without force-prune confirmation
    Then the guardrail halts remote replacement or creation and explains the exact entities at risk
