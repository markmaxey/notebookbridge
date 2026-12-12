Feature: 56.1 Pruning Content Loss Guardrail & Key Fact Preservation Engine

  Scenario: Detecting unique named entities and blocking accidental pruning of non-redundant content
    Given a list of source documents containing unique named entities and non-redundant facts
    When pruning content using the pruning service with content loss guardrail enabled
    Then it should flag potential content loss and block pruning unless force-prune is set

  Scenario: Bypassing content loss guardrail with explicit force-prune flag
    Given a document flagged for potential content loss during pruning
    When executing pruning with the force-prune parameter set to true
    Then it should proceed with pruning and log a diagnostic warning

  Scenario: Logging content loss audit diagnostic reports when pruning is blocked
    Given a pruning run where unique facts were preserved from deletion
    When inspecting the pruning execution results
    Then it should output a detailed content loss audit report
