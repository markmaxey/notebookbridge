@planned @cap41 @feature_41_1 @core_domain
Feature: Canonical Journey Catalog, Glossary Alignment, and Coverage Gate
  As a NotebookBridge maintainer
  I want every GUI user journey in docs/USER_JOURNEYS_GUI.md mapped 1:1 to a pytest-bdd scenario
  So that no Primary Workflow, edge case, or bug regression ever lacks automated coverage

  Scenario: Validate canonical journey IDs and 1:1 @journey tag bindings under cp1252
    Given docs/USER_JOURNEYS_GUI.md defines journeys using the <WORKFLOW>-<CLASS><N> schema
    When scripts/verify_journey_coverage.py runs with PYTHONIOENCODING=cp1252
    Then every catalog journey maps to at least one @journey:<ID> pytest-bdd scenario
    And every regression row (class R) carries an @issue:<N> tag
    And output is ASCII-only with exit code 0

  Scenario: Reject missing, duplicate, malformed, or orphaned journey IDs
    Given a test catalog with a malformed ID, a duplicate ID, an unmapped journey, or an orphan @journey tag
    When scripts/verify_journey_coverage.py executes
    Then it exits non-zero with actionable ASCII-only diagnostics

  Scenario: Align USE_CASE_TRACEABILITY.md to Glossary Primary Workflow names
    Given docs/USE_CASE_TRACEABILITY.md is checked against GLOSSARY.md
    Then all active workflow rows use Add & Sync Sources, Source Library, Compact a Notebook, Merge Notebooks, and Settings & Tools
    And legacy UC-*, ST-*, and Update Notebook labels appear only in the retired alias note
